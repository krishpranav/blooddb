"""Load a dataset into BloodDB or Qdrant and measure searches over the network.

    uv run --project bench bench/run.py blooddb|qdrant DATASET [--setup NAME ...] [--ef N ...] [--seconds N]

DATASET is a folder in .data with base.f32, query.f32 and truth.u32. A file `metric` in it names the
distance, or else it's Cosine. Both servers get the same requests from the same client. One line per
setup and search effort is added to results/SERVER-DATASET.jsonl.
"""

import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import psutil
from qdrant_client import QdrantClient

import data
import load
from qdrant_baseline import SETUPS

BINARIES = {"qdrant": data.DATA / "qdrant-bin" / "x" / "qdrant", "blooddb": data.ROOT / "build" / "blooddb"}
PORTS = {"qdrant": 6433, "blooddb": 6443}
RESULTS = Path(__file__).resolve().parent / "results"
COLLECTION = "bench"
LIMIT = 10
# Nothing has to be left to do for so many looks, each so many seconds after the one before.
LOOKS, LOOK = 10, 0.25


def read_dataset(name):
    folder = data.DATA / name
    queries_by = np.fromfile(folder / "truth.u32", dtype="<u4").reshape(-1, 100)
    queries = np.fromfile(folder / "query.f32", dtype="<f4").reshape(len(queries_by), -1)
    base = np.memmap(folder / "base.f32", dtype="<f4", mode="r").reshape(-1, queries.shape[1])
    metric = folder / "metric"
    return data.Dataset(name, folder, base, queries, queries_by), metric.read_text().strip() if metric.exists() else "Cosine"


class Server:
    """A server that was started for this run, with an empty folder of its own."""

    def __init__(self, kind, folder):
        self.kind, self.port, self.folder = kind, PORTS[kind], folder
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)
        env = {
            **os.environ,
            "QDRANT__STORAGE__STORAGE_PATH": str(folder / "storage"),
            "QDRANT__STORAGE__SNAPSHOTS_PATH": str(folder / "snapshots"),
            "QDRANT__SERVICE__HOST": "127.0.0.1",
            "QDRANT__SERVICE__HTTP_PORT": str(self.port),
            "QDRANT__SERVICE__GRPC_PORT": str(self.port + 1),
            "QDRANT__TELEMETRY_DISABLED": "true",
            "QDRANT__LOG_LEVEL": "WARN",
        }
        log = open(folder / "server.log", "w")
        self.process = subprocess.Popen([str(BINARIES[kind])], cwd=folder, env=env, stdout=log, stderr=log)
        for _ in range(300):
            if self.process.poll() is not None:
                raise RuntimeError(f"{kind} stopped at start, see {folder / 'server.log'}")
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/readyz", timeout=1).read()
                return
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"{kind} did not start within 30 seconds")

    def ask(self, method, path, body=None):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.load(response)["result"]

    def wait_until_calm(self, count):
        """Wait until nothing is left to do for the `count` points of the collection."""
        calm = 0
        while calm < LOOKS:
            info = self.ask("GET", f"/collections/{COLLECTION}")
            # Servers may leave a few vectors without an index.
            is_done = info["status"] == "green" and info["optimizer_status"] == "ok" and info["indexed_vectors_count"] > count / 2
            calm = calm + 1 if is_done else 0
            time.sleep(LOOK)
        there = self.ask("POST", f"/collections/{COLLECTION}/points/count", {"exact": True})["count"]
        if there != count:
            raise RuntimeError(f"{self.kind} holds {there} points, expected {count}")
        return info

    def stop(self):
        self.process.terminate()
        try:
            self.process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def fill(server, dataset, metric, setup, indexes=None, payload=None):
    """Create the collection, upload every vector, and wait until the server has nothing left to do.
    `indexes`: the schema of each payload field that gets one. `payload`: what each point has."""
    body = {"vectors": {"size": dataset.base.shape[1], "distance": metric}}
    if "optimizers" in setup:
        body["optimizers_config"] = setup["optimizers"].model_dump(exclude_none=True)
    if "quantization" in setup:
        config = setup["quantization"]
        body["quantization_config"] = config if isinstance(config, dict) else config.model_dump(exclude_none=True, mode="json")
    server.ask("PUT", f"/collections/{COLLECTION}", body)
    for name, schema in (indexes or {}).items():
        server.ask("PUT", f"/collections/{COLLECTION}/index?wait=true", {"field_name": name, "field_schema": schema})
    client = QdrantClient(
        host="127.0.0.1", port=server.port, grpc_port=server.port + 1,
        prefer_grpc=server.kind == "qdrant", timeout=300, check_compatibility=False,
    )
    began = time.perf_counter()
    client.upload_collection(
        COLLECTION, vectors=dataset.base, payload=payload, ids=range(len(dataset.base)), batch_size=256, parallel=4, wait=True
    )
    uploaded = time.perf_counter() - began
    info = server.wait_until_calm(len(dataset.base))
    ready = time.perf_counter() - began - LOOKS * LOOK
    return uploaded, ready, info["segments_count"]


def usage_of(pid: int) -> list[int]:
    """What macOS counts for a process (`rusage_info_v4`, without the 16 bytes that identify the program)."""
    room = (ctypes.c_uint64 * 64)()
    if ctypes.CDLL(None, use_errno=True).proc_pid_rusage(pid, 4, ctypes.byref(room)) != 0:
        raise OSError(ctypes.get_errno(), f"no numbers for process {pid}")
    return room[2:]


# Places in these numbers: the memory that's the process's own, and the most that it ever was.
FOOTPRINT, MOST_FOOTPRINT = 7, 28


def memory_of(pid: int) -> tuple[int, int]:
    """What is in memory for a process, and how much of that is its own: what is left without the parts
    of files, which the system can drop at any time."""
    resident = psutil.Process(pid).memory_info().rss
    if sys.platform == "darwin":
        return resident, usage_of(pid)[FOOTPRINT]
    status = Path(f"/proc/{pid}/status").read_text()
    return resident, int(re.search(r"RssAnon:\s+(\d+) kB", status).group(1)) * 1024


def measure(server, dataset, params, seconds, clients=16):
    requests = load.build_requests(server.port, COLLECTION, dataset.queries, LIMIT, params)
    return load.measure(requests, dataset.truth, LIMIT, server.process.pid, port=server.port, clients=clients, seconds=seconds)


def measured(kind, dataset, metric, setup_name, efforts, seconds):
    """Give a new server the dataset, and yield one row of results for each search effort."""
    setup = SETUPS[setup_name]
    server = Server(kind, data.DATA / "run" / f"{kind}-{dataset.name}-{setup_name}")
    try:
        uploaded, ready, segments = fill(server, dataset, metric, setup)
        memory, own = memory_of(server.process.pid)
        used = psutil.Process(server.process.pid).cpu_times()
        work = used.user + used.system
        print(f"{kind} {dataset.name} {setup_name}: uploaded in {uploaded:.1f} s, ready after {ready:.1f} s, "
              f"{work:.1f} s of processor time, {segments} segments, {memory / 1e9:.2f} GB in memory, {own / 1e9:.2f} GB of them its own", flush=True)
        for ef in efforts:
            params = {"hnsw_ef": ef, **({"quantization": setup["search"]} if "search" in setup else {})}
            # A short run first, so that caches are warm.
            measure(server, dataset, params, 1.0)
            result = measure(server, dataset, params, seconds)
            alone = measure(server, dataset, params, 2.0, clients=1)
            print(f"  ef {ef:4}  recall {result.recall:.4f}  {result.qps:9,.0f}/s  p50 {result.p50_ms:.2f} ms  p99 {result.p99_ms:.2f} ms"
                  f"  cpu {result.server_cpu_us:.0f} us  alone {alone.p50_ms:.3f} ms, p99 {alone.p99_ms:.3f} ms", flush=True)
            yield {
                **load.as_row(setup_name, result), "ef": ef, "alone_p50_ms": round(alone.p50_ms, 4), "alone_p99_ms": round(alone.p99_ms, 4),
                "uploaded_s": round(uploaded, 1), "ready_s": round(ready, 1), "segments": segments, "memory_bytes": memory,
                "own_memory_bytes": own, "processor_s": round(work, 1),
            }
    finally:
        server.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("server", choices=BINARIES)
    parser.add_argument("dataset")
    parser.add_argument("--setup", nargs="+", default=["default"], choices=SETUPS)
    parser.add_argument("--ef", nargs="+", type=int, default=[32, 64, 128, 256, 512])
    parser.add_argument("--seconds", type=float, default=5.0)
    options = parser.parse_args()
    dataset, metric = read_dataset(options.dataset)
    out = RESULTS / f"{options.server}-{dataset.folder.name}.jsonl"
    for setup_name in options.setup:
        for row in measured(options.server, dataset, metric, setup_name, options.ef, options.seconds):
            with open(out, "a") as f:
                f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
