"""Load a dataset into the real Qdrant in several setups and measure each one.

    uv run python qdrant_baseline.py cohere100k [setup ...]

Results go to results/qdrant-<dataset>.jsonl, one line per setup and search effort.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil
from qdrant_client import QdrantClient, models

import data
import load

BINARY = data.DATA / "qdrant-bin" / "x" / "qdrant"
PORT, GRPC_PORT = 6433, 6434
COLLECTION = "bench"
LIMIT = 10
ONE_SEGMENT = models.OptimizersConfigDiff(default_segment_number=1, max_segment_size=100_000_000)


def quantized(config, **search):
    return {"optimizers": ONE_SEGMENT, "quantization": config, "search": search}


# "default" is what someone gets without changing anything. The rest are Qdrant's own tuning
# options, so that BloodDB is compared with the best Qdrant can do and not only its defaults.
# Compressed setups re-check extra candidates with the full vectors ("oversampling"): without
# that their accuracy stalls below 98%, and beating them would prove nothing.
SETUPS = {
    "default": {},
    "one-segment": {"optimizers": ONE_SEGMENT},
    "int8": quantized(
        models.ScalarQuantization(
            scalar=models.ScalarQuantizationConfig(type=models.ScalarType.INT8, always_ram=True)
        ),
        rescore=True,
        oversampling=2.0,
    ),
    "turbo4": quantized({"turbo": {"bits": "bits4", "always_ram": True}}, rescore=True, oversampling=2.0),
    "turbo2": quantized({"turbo": {"bits": "bits2", "always_ram": True}}, rescore=True, oversampling=4.0),
    "turbo1": quantized({"turbo": {"bits": "bits1", "always_ram": True}}, rescore=True, oversampling=8.0),
    "binary": quantized(
        models.BinaryQuantization(binary=models.BinaryQuantizationConfig(always_ram=True)),
        rescore=True,
        oversampling=8.0,
    ),
}
EFFORTS = (16, 32, 64, 128, 256, 512)


def http(method, path, body=None):
    request = urllib.request.Request(
        f"http://127.0.0.1:{PORT}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def start_server(storage):
    env = {
        **os.environ,
        "QDRANT__STORAGE__STORAGE_PATH": str(storage / "storage"),
        "QDRANT__STORAGE__SNAPSHOTS_PATH": str(storage / "snapshots"),
        "QDRANT__SERVICE__HOST": "127.0.0.1",
        "QDRANT__SERVICE__HTTP_PORT": str(PORT),
        "QDRANT__SERVICE__GRPC_PORT": str(GRPC_PORT),
        "QDRANT__TELEMETRY_DISABLED": "true",
        "QDRANT__LOG_LEVEL": "WARN",
    }
    log = open(storage / "server.log", "w")
    server = subprocess.Popen([str(BINARY)], cwd=storage, env=env, stdout=log, stderr=log)
    for _ in range(300):
        if server.poll() is not None:
            raise RuntimeError(f"Qdrant stopped at start, see {storage / 'server.log'}")
        try:
            urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/readyz", timeout=1
            ).read()
            return server
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Qdrant did not start within 30 seconds")


def fill(dataset, setup):
    """Create the collection, upload every vector, and wait until indexing is finished."""
    body = {"vectors": {"size": dataset.base.shape[1], "distance": "Cosine"}}
    if "optimizers" in setup:
        body["optimizers_config"] = setup["optimizers"].model_dump(exclude_none=True)
    if "quantization" in setup:
        config = setup["quantization"]
        body["quantization_config"] = config if isinstance(config, dict) else config.model_dump(
            exclude_none=True, mode="json"
        )
    http("PUT", f"/collections/{COLLECTION}", body)
    client = QdrantClient(host="127.0.0.1", port=PORT, grpc_port=GRPC_PORT, prefer_grpc=True, timeout=300)
    began = time.perf_counter()
    client.upload_collection(
        COLLECTION, vectors=dataset.base, ids=range(len(dataset.base)), batch_size=256, parallel=4, wait=True
    )
    uploaded = time.perf_counter() - began
    calm = 0
    while calm < 3:
        info = http("GET", f"/collections/{COLLECTION}")["result"]
        settled = (
            info["status"] == "green"
            and info["optimizer_status"] == "ok"
            and info["indexed_vectors_count"] >= len(dataset.base) * 0.98
        )
        calm = calm + 1 if settled else 0
        time.sleep(0.5)
    ready = time.perf_counter() - began
    count = http("POST", f"/collections/{COLLECTION}/points/count", {"exact": True})["result"]["count"]
    if count != len(dataset.base):
        raise RuntimeError(f"Qdrant holds {count} points, expected {len(dataset.base)}")
    return uploaded, ready, info["segments_count"]


def check_answers(dataset, server):
    """An exact search must find every true neighbour. If not, the test itself is broken."""
    requests = load.build_requests(
        "127.0.0.1", PORT, COLLECTION, dataset.queries[:100], LIMIT, {"exact": True}
    )
    exact = load.measure(requests, dataset.truth, LIMIT, server.pid, port=PORT, clients=4, seconds=1.0)
    if exact.recall < 0.999:
        raise RuntimeError(f"exact search found only {exact.recall:.1%} of the true neighbours")


def run_setup(dataset, name, busy_seconds, out):
    storage = data.DATA / "run" / f"qdrant-{dataset.name}-{name}"
    if storage.exists():
        shutil.rmtree(storage)
    storage.mkdir(parents=True)
    setup = SETUPS[name]
    server = start_server(storage)
    try:
        uploaded, ready, segments = fill(dataset, setup)
        check_answers(dataset, server)
        for effort in EFFORTS:
            params = {"hnsw_ef": effort}
            if "search" in setup:
                params["quantization"] = setup["search"]
            requests = load.build_requests("127.0.0.1", PORT, COLLECTION, dataset.queries, LIMIT, params)
            load.measure(requests, dataset.truth, LIMIT, server.pid, port=PORT, seconds=busy_seconds / 4)
            busy = load.measure(requests, dataset.truth, LIMIT, server.pid, port=PORT, seconds=busy_seconds)
            alone = load.measure(requests, dataset.truth, LIMIT, server.pid, port=PORT, clients=1, seconds=busy_seconds / 2)
            row = {
                "database": "qdrant", "dataset": dataset.name, "effort": effort, **load.as_row(name, busy),
                "alone_p50_ms": round(alone.p50_ms, 4), "alone_p99_ms": round(alone.p99_ms, 4),
                "segments": segments, "upload_s": round(uploaded, 1), "ready_s": round(ready, 1),
                "memory_mb": round(psutil.Process(server.pid).memory_info().rss / 2**20),
            }
            out.write(json.dumps(row) + "\n")
            out.flush()
            print(
                f"{name:12} ef={effort:<4} recall={busy.recall:.4f} qps={busy.qps:8.0f} "
                f"cpu={busy.server_cpu_us:7.0f}us p99={busy.p99_ms:6.2f}ms alone={alone.p50_ms:.3f}ms "
                f"ready={ready:.0f}s mem={row['memory_mb']}MB seg={segments}",
                flush=True,
            )
    finally:
        server.terminate()
        server.wait(timeout=60)
        shutil.rmtree(storage)


def main():
    dataset = data.load(sys.argv[1])
    names = sys.argv[2:] or list(SETUPS)
    busy_seconds = float(os.environ.get("BENCH_SECONDS", "4"))
    results = Path(__file__).parent / "results"
    results.mkdir(exist_ok=True)
    with open(results / f"qdrant-{dataset.name}.jsonl", "a") as out:
        for name in names:
            run_setup(dataset, name, busy_seconds, out)


if __name__ == "__main__":
    main()
