"""Compare BloodDB with Qdrant on searches with sparse vectors, in turns.

    uv run --project bench bench/sparse.py [DATASET] [--rounds N] [--seconds N] [--only WORD ...] [--server NAME] [--show]

DATASET is a folder in .data with base.csr, queries.csr and truth.gt in the form of the sparse track of the
BigANN benchmark 2023, whose files are at https://storage.googleapis.com/ann-challenge-sparse-vectors/csr/.
Both servers find exactly the best points, except for Qdrant with a smaller datatype. The share of the true
best ones is shown all the same. Numbers are medians of the rounds.

Every row goes to results/sparse-DATASET.jsonl. `--show` only prints the table for the last rows.
"""

import argparse
import json
import time
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import numpy as np
from qdrant_client import QdrantClient, models

import data
import load
from run import COLLECTION, LOOK, LOOKS, RESULTS, Server, memory_of

NAME = "text"
QUERIES = 1000
VALUES = {"user": 1000, "team": 100, "kind": 10, "half": 2}
# Per setup: the settings of the index, and those of the optimizers.
SETUPS = {
    ("blooddb", "default"): ({}, {}),
    ("qdrant", "default"): ({}, {}),
    ("qdrant", "one segment, uint8"): ({"datatype": "uint8"}, {"default_segment_number": 1, "max_segment_size": 100_000_000}),
}


@dataclass(frozen=True)
class Rows:
    """Sparse vectors, one after the other."""

    ends: np.ndarray
    dims: np.ndarray
    values: np.ndarray

    def __len__(self) -> int:
        return len(self.ends) - 1

    def row(self, i: int) -> tuple[np.ndarray, np.ndarray]:
        part = slice(self.ends[i], self.ends[i + 1])
        return self.dims[part], self.values[part]


@dataclass(frozen=True)
class Asked:
    """One kind of request, and the true best points for each of them."""

    bodies: list[dict]
    truth: list[np.ndarray]
    limit: int


def read_rows(path: Path) -> Rows:
    count, _, numbers = np.fromfile(path, dtype="<i8", count=3).tolist()
    ends = np.fromfile(path, dtype="<i8", count=count + 1, offset=24)
    at = 24 + 8 * (count + 1)
    dims, values = np.fromfile(path, dtype="<i4", count=numbers, offset=at), np.fromfile(path, dtype="<f4", count=numbers, offset=at + 4 * numbers)
    return Rows(ends, dims, values)


@dataclass(frozen=True)
class Lists:
    """For each dimension the rows that have it, one after the other, and their values."""

    count: int
    starts: np.ndarray
    rows: np.ndarray
    values: np.ndarray

    @staticmethod
    def of(base: Rows) -> "Lists":
        order = np.argsort(base.dims, kind="stable")
        starts = np.concatenate([[0], np.cumsum(np.bincount(base.dims))])
        return Lists(len(base), starts, np.repeat(np.arange(len(base), dtype=np.int32), np.diff(base.ends))[order], base.values[order])

    def scores(self, dims: np.ndarray, weights: np.ndarray) -> np.ndarray:
        """What every row scores for a query."""
        known = [(slice(self.starts[d], self.starts[d + 1]), w) for d, w in zip(dims, weights, strict=True) if d + 1 < len(self.starts)]
        rows = np.concatenate([self.rows[part] for part, _ in known])
        return np.bincount(rows, np.concatenate([self.values[part] * w for part, w in known]), self.count).astype(np.float32)


def questions(base: Rows, queries: Rows, fields: dict[str, np.ndarray]) -> dict[str, Asked]:
    """The best 10 and 100 of all points, and the best 10 with filters that let less and less through."""
    rng, lists = np.random.default_rng(2), Lists.of(base)
    bodies = [
        {"query": {"indices": d.tolist(), "values": [float(x) for x in v]}, "using": NAME, "with_payload": False}
        for d, v in (queries.row(i) for i in range(QUERIES))
    ]
    out = {"best 10": Asked([], [], 10), "best 100": Asked([], [], 100)}
    out |= {f"best 10, {100 / most:g}% fit": Asked([], [], 10) for most in reversed(VALUES.values())}
    for i, body in enumerate(bodies):
        scores = lists.scores(*queries.row(i))
        for title, limit in (("best 10", 10), ("best 100", 100)):
            out[title].bodies.append({**body, "limit": limit})
            out[title].truth.append(best_of(scores, np.arange(len(base)), limit))
        for name, most in VALUES.items():
            value, asked = int(rng.integers(0, most)), out[f"best 10, {100 / most:g}% fit"]
            asked.bodies.append({**body, "limit": 10, "filter": {"must": [{"key": name, "match": {"value": f"{name}-{value}"}}]}})
            asked.truth.append(best_of(scores, np.flatnonzero(fields[name] == value), 10))
    return out


def best_of(scores: np.ndarray, ids: np.ndarray, limit: int) -> np.ndarray:
    some = scores[ids]
    best = np.argpartition(-some, limit)[:limit] if len(ids) > limit else np.arange(len(ids))
    return ids[best[np.argsort(-some[best])]]


def check_truth(folder: Path, asked: Asked) -> None:
    """Compares the best points worked out here with those that were published."""
    count, each = np.fromfile(folder / "truth.gt", dtype="<u4", count=2).tolist()
    published = np.fromfile(folder / "truth.gt", dtype="<u4", count=count * each, offset=8).reshape(count, each)
    same = np.mean([len(set(a[:each].tolist()) & set(b.tolist())) / each for a, b in zip(asked.truth, published, strict=False)])
    if same < 0.999:
        raise SystemExit(f"only {same:.2%} of the best points are the published ones")


def fill(server: Server, base: Rows, fields: dict[str, np.ndarray], setup: tuple[dict, dict]) -> tuple[float, float]:
    """Uploads everything, and waits until the server has nothing left to do."""
    index, optimizers = setup
    server.ask("PUT", f"/collections/{COLLECTION}", {"sparse_vectors": {NAME: {"index": index}}, "optimizers_config": optimizers})
    for name in fields:
        server.ask("PUT", f"/collections/{COLLECTION}/index?wait=true", {"field_name": name, "field_schema": "keyword"})
    client = QdrantClient(
        host="127.0.0.1", port=server.port, grpc_port=server.port + 1,
        prefer_grpc=server.kind == "qdrant", timeout=300, check_compatibility=False,
    )
    vectors = ({NAME: models.SparseVector(indices=d.tolist(), values=v.tolist())} for d, v in (base.row(i) for i in range(len(base))))
    payloads = ({name: f"{name}-{values[i]}" for name, values in fields.items()} for i in range(len(base)))
    began = time.perf_counter()
    client.upload_collection(COLLECTION, vectors=vectors, payload=payloads, ids=range(len(base)), batch_size=256, parallel=4, wait=True)
    uploaded, calm = time.perf_counter() - began, 0
    while calm < LOOKS:
        info = server.ask("GET", f"/collections/{COLLECTION}")
        calm = calm + 1 if info["status"] == "green" and info["optimizer_status"] == "ok" else 0
        time.sleep(LOOK)
    there = server.ask("POST", f"/collections/{COLLECTION}/points/count", {"exact": True})["count"]
    if there != len(base):
        raise RuntimeError(f"{server.kind} holds {there} points, expected {len(base)}")
    return uploaded, time.perf_counter() - began - LOOKS * LOOK


def rows_of(key: tuple[str, str], dataset: str, base: Rows, fields: dict[str, np.ndarray], asked: dict[str, Asked], seconds: float) -> Iterator[dict]:
    """Gives a new server the points, and yields one row per kind of request."""
    kind, setup = key
    server = Server(kind, data.DATA / "run" / f"{kind}-{dataset}-sparse")
    try:
        uploaded, ready = fill(server, base, fields, SETUPS[key])
        memory, own = memory_of(server.process.pid)
        print(f"{kind}, {setup}: uploaded in {uploaded:.1f} s, ready after {ready:.1f} s,"
              f" {memory / 1e9:.2f} GB in memory, {own / 1e9:.2f} GB of them its own", flush=True)
        for title, a in asked.items():
            requests = [load.request(server.port, f"/collections/{COLLECTION}/points/query", body) for body in a.bodies]
            load.send(requests, server.process.pid, server.port, seconds=0.5)
            busy = load.measure(requests, a.truth, a.limit, server.process.pid, server.port, seconds=seconds)
            alone = load.measure(requests, a.truth, a.limit, server.process.pid, server.port, clients=1, seconds=1.0)
            print(f"  {title:22} recall {busy.recall:.4f} {busy.qps:10,.0f}/s  p99 {busy.p99_ms:7.2f} ms  cpu {busy.server_cpu_us:6.0f} us"
                  f"  alone {alone.p50_ms:7.3f} ms, p99 {alone.p99_ms:7.3f} ms", flush=True)
            yield {
                "server": kind, "request": title, **load.as_row(setup, busy), "alone_p50_ms": round(alone.p50_ms, 4),
                "alone_p99_ms": round(alone.p99_ms, 4), "ready_s": round(ready, 1), "own_memory_bytes": own,
            }
    finally:
        server.stop()


def show(rows: list[dict]) -> None:
    groups = defaultdict(list)
    for row in rows:
        groups[row["request"], row["server"], row["setup"]].append(row)
    setups = list(dict.fromkeys((r["server"], r["setup"]) for r in rows))
    print("| request | " + " | ".join(f"{a}, {b}" for a, b in setups) + " |\n|---|" + "---|" * len(setups))
    for title in dict.fromkeys(row["request"] for row in rows):
        cells = []
        for s in setups:
            m = {f: median(r[f] for r in groups[title, *s]) for f in ("recall", "qps", "p99_ms", "alone_p50_ms")}
            cells.append(f"{m['qps']:,.0f}/s, p99 {m['p99_ms']:.1f} ms, alone {m['alone_p50_ms']:.2f} ms ({m['recall']:.1%})")
        print(f"| {title} | " + " | ".join(cells) + " |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="splade100k")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--only", nargs="+", default=[], help="only the kinds of requests with one of these words; no row is kept")
    parser.add_argument("--server", choices=["blooddb", "qdrant"], help="only this one; no row is kept")
    parser.add_argument("--show", action="store_true")
    options = parser.parse_args()
    out = RESULTS / f"sparse-{options.dataset}.jsonl"
    if options.show:
        show([json.loads(line) for line in open(out)])
        return
    folder = data.DATA / options.dataset
    base, queries = read_rows(folder / "base.csr"), read_rows(folder / "queries.csr")
    rng = np.random.default_rng(1)
    fields = {name: rng.integers(0, most, len(base)) for name, most in VALUES.items()}
    asked = questions(base, queries, fields)
    check_truth(folder, asked["best 10"])
    asked = {title: a for title, a in asked.items() if not options.only or any(word in title for word in options.only)}
    keys = [key for key in SETUPS if options.server in (None, key[0])]
    rows = []
    for n in range(options.rounds):
        for key in keys if n % 2 == 0 else reversed(keys):
            rows += [{"round": n + 1, **row} for row in rows_of(key, options.dataset, base, fields, asked, options.seconds)]
    if not options.server and not options.only:
        out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    show(rows)


if __name__ == "__main__":
    main()
