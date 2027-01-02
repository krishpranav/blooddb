"""Compare BloodDB with Qdrant on searches with several vectors per point (MaxSim), in turns.

    uv run --project bench bench/multi.py [DATASET] [--rounds N] [--seconds N] [--least SHARE] [--only WORD ...] [--server NAME] [--show]

DATASET is a folder in .data made by texts.py, with one vector for each token of each text. The true best points
come from comparing everything. For each kind of request and each setup, the table shows the fastest way that finds
at least `--least` of them, as the median of the rounds. Every row goes to results/multi-DATASET.jsonl. `--show` only
prints the table for the last rows.
"""

import argparse
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from qdrant_client import QdrantClient, models

import data
import load
from filtered import show
from run import COLLECTION, LOOK, LOOKS, RESULTS, Server, memory_of

NAME = "tokens"
VALUES = {"kind": 10, "team": 100}
GIVEN = 100
EFFORTS = (16, 32, 64, 128, 256, 512)
# Qdrant's own tuning advice for quick searches: numbers of 8 bits, and everything in one segment.
INT8 = {
    "quantization_config": {"scalar": {"type": "int8", "always_ram": True}},
    "optimizers_config": {"default_segment_number": 1, "max_segment_size": 100_000_000},
}
# Per setup: the collection's settings, and the search parameters besides the effort.
SETUPS = {
    ("blooddb", "default"): ({}, {}),
    ("qdrant", "default"): ({}, {}),
    ("qdrant", "int8"): (INT8, {"quantization": {"rescore": True, "oversampling": 2.0}}),
}


@dataclass(frozen=True)
class Texts:
    """All vectors of all texts, one after the other, and those of the queries."""

    ends: np.ndarray
    vectors: np.ndarray
    queries: np.ndarray

    def __len__(self) -> int:
        return len(self.ends)

    def text(self, i: int) -> np.ndarray:
        return self.vectors[int(self.ends[i - 1]) if i else 0 : int(self.ends[i])]


@dataclass(frozen=True)
class Asked:
    """One kind of request, and the true best points for each of them."""

    bodies: list[dict]
    truth: list[np.ndarray]
    limit: int


def read_texts(folder: Path) -> Texts:
    meta = json.loads((folder / "meta.json").read_text())
    dim = meta["dim"]
    return Texts(
        np.fromfile(folder / "ends.u64", dtype="<u8"),
        np.memmap(folder / "base.f32", dtype="<f4", mode="r").reshape(-1, dim),
        np.fromfile(folder / "query.f32", dtype="<f4").reshape(-1, meta["query_vectors"], dim),
    )


def scores_of(texts: Texts, query: np.ndarray) -> np.ndarray:
    """What every text scores: for each vector of the query the best match, added up."""
    starts = np.concatenate([[0], texts.ends[:-1]]).astype(np.int64)
    return np.maximum.reduceat(texts.vectors @ query.T, starts).sum(1)


def best_of(scores: np.ndarray, ids: np.ndarray, limit: int) -> np.ndarray:
    return ids[np.argsort(-scores[ids], kind="stable")[:limit]]


def by_examples(vectors: list[list], scores: np.ndarray, i: int) -> dict[str, tuple[dict, np.ndarray]]:
    """Queries with the query number `i` and the ones after it as examples, and what every text scores."""
    some = [(i + k) % len(vectors) for k in range(5)]
    a, b, c, d, e = (vectors[k] for k in some)
    near = scores[some].astype(np.float64)
    good, bad = np.maximum(near[0], near[1]), near[2]
    pairs = np.sign(near[1] - near[2]) + np.sign(near[3] - near[4])
    return {
        "3 good examples": ({"recommend": {"positive": [a, b, c], "strategy": "best_score"}}, near[:3].max(0)),
        "2 good examples, 1 bad": ({"recommend": {"positive": [a, b], "negative": [c], "strategy": "best_score"}}, np.where(good > bad, 1e6 + good, -bad)),
        "1 bad example": ({"recommend": {"negative": [a], "strategy": "best_score"}}, -near[0]),
        "discovery, 2 pairs": ({"discover": {"target": a, "context": [{"positive": b, "negative": c}, {"positive": d, "negative": e}]}}, 1e6 * pairs + near[0]),
    }


def questions(texts: Texts, fields: dict[str, np.ndarray], folder: Path, count: int) -> dict[str, Asked]:
    """The best 10 and 100 of all texts, the best 10 with filters, of some that are given, and for several examples."""
    out = {"best 10": Asked([], [], 10), "best 100": Asked([], [], 100)}
    out |= {f"best 10, {100 / most:g}% fit": Asked([], [], 10) for most in VALUES.values()}
    out[f"best 10 of {GIVEN} given"] = Asked([], [], 10)
    rng, everyone = np.random.default_rng(2), np.arange(len(texts))
    kept = folder / "scores.npy"
    if not kept.exists():
        np.save(kept, np.stack([scores_of(texts, q) for q in texts.queries]).astype(np.float32))
    everything, vectors = np.load(kept), [[[float(x) for x in v] for v in query] for query in texts.queries]
    for i, (query, scores) in enumerate(zip(vectors[:count], everything, strict=False)):
        body = {"query": query, "using": NAME, "with_payload": False}
        for title, limit in (("best 10", 10), ("best 100", 100)):
            out[title].bodies.append({**body, "limit": limit})
            out[title].truth.append(best_of(scores, everyone, limit))
        for name, most in VALUES.items():
            value, asked = int(rng.integers(0, most)), out[f"best 10, {100 / most:g}% fit"]
            asked.bodies.append({**body, "limit": 10, "filter": {"must": [{"key": name, "match": {"value": f"{name}-{value}"}}]}})
            asked.truth.append(best_of(scores, np.flatnonzero(fields[name] == value), 10))
        # As after a first search for something else, whose results are ranked again.
        given = np.concatenate([best_of(scores, everyone, 20), rng.choice(len(texts), GIVEN - 20, replace=False)])
        asked = out[f"best 10 of {GIVEN} given"]
        asked.bodies.append({**body, "limit": 10, "filter": {"must": [{"has_id": given.tolist()}]}})
        asked.truth.append(best_of(scores, np.unique(given), 10))
        for title, (by, scored) in by_examples(vectors, everything, i).items():
            asked = out.setdefault(title, Asked([], [], 10))
            asked.bodies.append({**body, "query": by, "limit": 10})
            asked.truth.append(best_of(scored, everyone, 10))
    return out


def fill(server: Server, texts: Texts, fields: dict[str, np.ndarray], settings: dict) -> tuple[float, float]:
    """Uploads everything, and waits until the server has nothing left to do."""
    vector = {"size": texts.vectors.shape[1], "distance": "Cosine", "multivector_config": {"comparator": "max_sim"}}
    server.ask("PUT", f"/collections/{COLLECTION}", {"vectors": {NAME: vector}, **settings})
    for name in fields:
        server.ask("PUT", f"/collections/{COLLECTION}/index?wait=true", {"field_name": name, "field_schema": "keyword"})
    client = QdrantClient(
        host="127.0.0.1", port=server.port, grpc_port=server.port + 1,
        prefer_grpc=server.kind == "qdrant", timeout=600, check_compatibility=False,
    )
    points = (
        models.PointStruct(id=i, vector={NAME: texts.text(i).tolist()}, payload={name: f"{name}-{values[i]}" for name, values in fields.items()})
        for i in range(len(texts))
    )
    began = time.perf_counter()
    client.upload_points(COLLECTION, points, batch_size=16, parallel=4, wait=True)
    uploaded, calm = time.perf_counter() - began, 0
    while calm < LOOKS:
        info = server.ask("GET", f"/collections/{COLLECTION}")
        calm = calm + 1 if info["status"] == "green" and info["optimizer_status"] == "ok" else 0
        time.sleep(LOOK)
    there = server.ask("POST", f"/collections/{COLLECTION}/points/count", {"exact": True})["count"]
    if there != len(texts):
        raise RuntimeError(f"{server.kind} holds {there} points, expected {len(texts)}")
    return uploaded, time.perf_counter() - began - LOOKS * LOOK


def rows_of(key: tuple[str, str], dataset: str, texts: Texts, fields: dict[str, np.ndarray], asked: dict[str, Asked], seconds: float) -> Iterator[dict]:
    """Gives a new server the points, and yields one row per kind of request and effort."""
    kind, setup = key
    settings, params = SETUPS[key]
    server = Server(kind, data.DATA / "run" / f"{kind}-{dataset}-multi")
    try:
        uploaded, ready = fill(server, texts, fields, settings)
        memory, own = memory_of(server.process.pid)
        print(f"{kind}, {setup}: uploaded in {uploaded:.1f} s, ready after {ready:.1f} s,"
              f" {memory / 1e9:.2f} GB in memory, {own / 1e9:.2f} GB of them its own", flush=True)
        for title, a in asked.items():
            for effort in EFFORTS if "given" not in title else (None,):
                chosen = {**params, **({"hnsw_ef": effort} if effort else {})}
                requests = [load.request(server.port, f"/collections/{COLLECTION}/points/query", {**b, "params": chosen}) for b in a.bodies]
                load.send(requests, server.process.pid, server.port, seconds=0.5)
                busy = load.measure(requests, a.truth, a.limit, server.process.pid, server.port, seconds=seconds)
                alone = load.measure(requests, a.truth, a.limit, server.process.pid, server.port, clients=1, seconds=1.0)
                way = f"ef {effort}" if effort else "as it is"
                print(f"  {title:24} {way:9} recall {busy.recall:.4f} {busy.qps:10,.1f}/s  p99 {busy.p99_ms:8.2f} ms  cpu {busy.server_cpu_us:8.0f} us"
                      f"  alone {alone.p50_ms:8.3f} ms", flush=True)
                yield {
                    "server": kind, "request": title, "way": way, **load.as_row(setup, busy), "alone_p50_ms": round(alone.p50_ms, 4),
                    "ready_s": round(ready, 1), "uploaded_s": round(uploaded, 1), "memory_bytes": memory, "own_memory_bytes": own,
                }
    finally:
        server.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="marco")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--least", type=float, default=0.99)
    parser.add_argument("--queries", type=int, default=500, help="how many different ones to ask")
    parser.add_argument("--only", nargs="+", default=[], help="only the kinds of requests with one of these words; no row is kept")
    parser.add_argument("--server", choices=["blooddb", "qdrant"], help="only this one; no row is kept")
    parser.add_argument("--show", action="store_true")
    options = parser.parse_args()
    out = RESULTS / f"multi-{options.dataset}.jsonl"
    if options.show:
        show([json.loads(line) for line in open(out)], options.least, "request")
        return
    folder = data.DATA / options.dataset
    texts, rng = read_texts(folder), np.random.default_rng(1)
    fields = {name: rng.integers(0, most, len(texts)) for name, most in VALUES.items()}
    asked = questions(texts, fields, folder, options.queries)
    asked = {title: a for title, a in asked.items() if not options.only or any(word in title for word in options.only)}
    keys = [key for key in SETUPS if options.server in (None, key[0])]
    rows = []
    for n in range(options.rounds):
        for key in keys if n % 2 == 0 else reversed(keys):
            rows += [{"round": n + 1, **row} for row in rows_of(key, options.dataset, texts, fields, asked, options.seconds)]
    if not options.server and not options.only:
        out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    show(rows, options.least, "request")


if __name__ == "__main__":
    main()
