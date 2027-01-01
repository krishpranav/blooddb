"""Compare BloodDB with Qdrant on vector searches with filters, at the same recall and in turns.

    uv run --project bench bench/filtered.py [DATASET] [--rounds N] [--seconds N] [--least SHARE] [--only WORD ...]
                                             [--server NAME] [--show]

The points get made-up payloads, and every field has an index before the first point comes. Each query has
a filter of its own. What's truly nearest among the points that fit is worked out here, by comparing all of
them. For each kind of filter and each setup the fastest effort counts that finds at least so large a share
of that. Numbers are medians of the rounds.

Every row goes to results/filtered-DATASET.jsonl. `--show` only prints the table for the last rows.
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Callable, Iterator
from statistics import median

import numpy as np

import data
import load
from qdrant_baseline import SETUPS
from run import COLLECTION, LIMIT, RESULTS, Server, fill, read_dataset

# For a query: its filter, and which points that lets through.
FilterOf = Callable[[int], tuple[dict, np.ndarray]]
PRICES, AREAS = 1_000_000, 20
VALUES = {"user": 1000, "team": 100, "kind": 10, "half": 2}
INDEXES = {**dict.fromkeys(VALUES, "keyword"), "area": "keyword", "price": "integer"}
ACORN = {"acorn": {"enable": True}}
# Per setup: the parameters it searches with. Of Qdrant's compressed setups, int8 is the one that is fast
# without filters and also ready early.
RUNS = [
    ("blooddb", "default", [{"hnsw_ef": ef} for ef in (32, 64, 128, 256)]),
    ("qdrant", "default", [{"hnsw_ef": ef} for ef in (64, 128, 256, 512)] + [{"hnsw_ef": ef, **ACORN} for ef in (64, 128)]),
    ("qdrant", "int8", [{"hnsw_ef": ef, "quantization": SETUPS["int8"]["search"]} for ef in (128, 256, 512)]),
]


def unit(vectors: np.ndarray) -> np.ndarray:
    return np.asarray(vectors) / np.linalg.norm(vectors, axis=1, keepdims=True)


def centres_of(vectors: np.ndarray) -> np.ndarray:
    """The centres of groups of near vectors, by k-means from a fixed start."""
    rng = np.random.default_rng(3)
    some = unit(vectors[np.sort(rng.choice(len(vectors), min(20_000, len(vectors)), replace=False))])
    centres = some[:AREAS].copy()
    for _ in range(15):
        nearest = (some @ centres.T).argmax(axis=1)
        centres = unit(np.stack([some[nearest == k].mean(axis=0) if (nearest == k).any() else centres[k] for k in range(AREAS)]))
    return centres


class Points:
    """What the points have, and which area each query is in."""

    def __init__(self, dataset: data.Dataset) -> None:
        rng, count = np.random.default_rng(1), len(dataset.base)
        centres = centres_of(dataset.base)
        self.fields = {name: rng.integers(0, most, count) for name, most in {**VALUES, "price": PRICES}.items()}
        self.fields["area"] = (np.asarray(dataset.base) @ centres.T).argmax(axis=1)
        self.query_areas = (dataset.queries @ centres.T).argmax(axis=1)

    def payloads(self) -> Iterator[dict]:
        names = list(self.fields)
        for values in zip(*(self.fields[name].tolist() for name in names), strict=True):
            yield {name: v if name == "price" else f"{name}-{v}" for name, v in zip(names, values, strict=True)}


def equal(field: str, value: int) -> dict:
    return {"key": field, "match": {"value": f"{field}-{value}"}}


def below(share: float) -> dict:
    return {"key": "price", "range": {"lt": int(PRICES * share)}}


def kinds(points: Points) -> dict[str, FilterOf]:
    """Per kind of filter: for query `i`, the filter and which points it lets through."""
    rng, f, n = np.random.default_rng(2), points.fields, len(points.query_areas)
    some = {name: rng.integers(0, most, n).tolist() for name, most in {**VALUES, "area": AREAS}.items()}
    near = points.query_areas.tolist()

    def one(field: str, values: list[int]) -> FilterOf:
        return lambda i: ({"must": [equal(field, values[i])]}, f[field] == values[i])

    def part(share: float) -> FilterOf:
        return lambda i: ({"must": [below(share)]}, f["price"] < PRICES * share)

    def both(i: int) -> tuple[dict, np.ndarray]:
        kind, half = some["kind"][i], some["half"][i]
        return {"must": [equal("kind", kind), equal("half", half)]}, (f["kind"] == kind) & (f["half"] == half)

    def others(i: int) -> tuple[dict, np.ndarray]:
        areas = [(near[i] + k) % AREAS for k in range(1, 7)]
        return {"must": [{"key": "area", "match": {"any": [f"area-{a}" for a in areas]}}]}, np.isin(f["area"], areas)

    return {
        "0.1%, one value": one("user", some["user"]),
        "1%, one value": one("team", some["team"]),
        "3%, a range": part(0.03),
        "5%, two conditions": both,
        "about 5%, near the query": one("area", near),
        "about 5%, far from the query": one("area", some["area"]),
        "10%, one value": one("kind", some["kind"]),
        "25%, a range": part(0.25),
        "about 30%, far from the query": others,
        "50%, one value": one("half", some["half"]),
        "90%, all but one value": lambda i: ({"must_not": [equal("kind", some["kind"][i])]}, f["kind"] != some["kind"][i]),
    }


def truth_of(dataset: data.Dataset, metric: str, asked: dict[str, FilterOf]) -> dict[str, list[np.ndarray]]:
    """Per kind of filter: the nearest points that fit, for every query."""
    if metric != "Cosine":
        raise SystemExit("this benchmark only knows Cosine")
    base, queries, out = unit(dataset.base), unit(dataset.queries), defaultdict(list)
    for start in range(0, len(queries), 100):
        for i, scores in enumerate(queries[start : start + 100] @ base.T, start):
            for title, filter_of in asked.items():
                ids = np.flatnonzero(filter_of(i)[1])
                fitting = scores[ids]
                best = np.argpartition(-fitting, LIMIT)[:LIMIT] if len(ids) > LIMIT else np.arange(len(ids))
                out[title].append(ids[best[np.argsort(-fitting[best])]])
    return out


def rows_of(
    kind: str, setup_name: str, variants: list[dict], dataset: data.Dataset, metric: str, points: Points, asked: dict[str, FilterOf],
    truth: dict[str, list[np.ndarray]], seconds: float,
) -> Iterator[dict]:
    """Gives a new server the points, and yields one row per kind of filter and way to search."""
    server = Server(kind, data.DATA / "run" / f"{kind}-{dataset.name}-{setup_name}-filtered")
    address = f"/collections/{COLLECTION}/points/query"
    try:
        _, ready, _ = fill(server, dataset, metric, SETUPS[setup_name], INDEXES, points.payloads())
        print(f"{kind}, {setup_name}: ready after {ready:.1f} s", flush=True)
        for title, filter_of in asked.items():
            bodies = [{"query": q.tolist(), "limit": LIMIT, "with_payload": False, "filter": filter_of(i)[0]} for i, q in enumerate(dataset.queries)]
            for params in variants:
                requests = [load.request(server.port, address, {**body, "params": params}) for body in bodies]
                load.send(requests, server.process.pid, server.port, seconds=0.5)
                busy = load.measure(requests, truth[title], LIMIT, server.process.pid, server.port, seconds=seconds)
                alone = load.measure(requests, truth[title], LIMIT, server.process.pid, server.port, clients=1, seconds=1.0)
                way = f"ef {params['hnsw_ef']}" + (", acorn" if "acorn" in params else "")
                print(f"  {title:30} {way:14} recall {busy.recall:.4f} {busy.qps:10,.0f}/s  p99 {busy.p99_ms:7.2f} ms"
                      f"  cpu {busy.server_cpu_us:6.0f} us  alone {alone.p50_ms:7.3f} ms", flush=True)
                measured = {**load.as_row(setup_name, busy), "alone_p50_ms": round(alone.p50_ms, 4), "ready_s": round(ready, 1)}
                yield {"server": kind, "filter": title, "way": way, **measured}
    finally:
        server.stop()


def cell(ways: dict[str, dict], least: float) -> str:
    """The fastest way of a setup that finds enough, in words."""
    good = [(r["qps"], way, r) for way, r in ways.items() if r["recall"] >= least]
    if not good:
        return f"at most {max(r['recall'] for r in ways.values()):.1%}"
    _, way, r = max(good, key=lambda x: x[0])
    return f"{r['qps']:,.0f}/s, p99 {r['p99_ms']:.1f} ms, alone {r['alone_p50_ms']:.2f} ms ({way}, {r['recall']:.1%})"


def show(rows: list[dict], least: float, kind: str = "filter") -> None:
    """One line per kind of filter, or of whatever `kind` says, with the fastest way of each setup that finds enough."""
    groups = defaultdict(list)
    for row in rows:
        groups[row[kind], row["server"], row["setup"], row["way"]].append(row)
    found = defaultdict(dict)
    for (title, server, setup, way), group in groups.items():
        found[title, server, setup][way] = {f: median(r[f] for r in group) for f in ("recall", "qps", "p99_ms", "alone_p50_ms")}
    setups = list(dict.fromkeys((r["server"], r["setup"]) for r in rows))
    print(f"| {kind} | " + " | ".join(f"{a}, {b}" for a, b in setups) + " |\n|---|" + "---|" * len(setups))
    for title in dict.fromkeys(row[kind] for row in rows):
        print(f"| {title} | " + " | ".join(cell(found[title, *s], least) for s in setups) + " |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="cohere100k")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--least", type=float, default=0.99)
    parser.add_argument("--only", nargs="+", default=[], help="only the kinds of filters with one of these words; no row is kept")
    parser.add_argument("--server", choices=["blooddb", "qdrant"], help="only this one; no row is kept")
    parser.add_argument("--show", action="store_true")
    options = parser.parse_args()
    out = RESULTS / f"filtered-{options.dataset}.jsonl"
    if options.show:
        show([json.loads(line) for line in open(out)], options.least)
        return
    dataset, metric = read_dataset(options.dataset)
    points = Points(dataset)
    asked = {title: f for title, f in kinds(points).items() if not options.only or any(word in title for word in options.only)}
    truth, rows = truth_of(dataset, metric, asked), []
    runs = [run for run in RUNS if options.server in (None, run[0])]
    for n in range(options.rounds):
        for run in runs if n % 2 == 0 else reversed(runs):
            rows += [{"round": n + 1, **row} for row in rows_of(*run, dataset, metric, points, asked, truth, options.seconds)]
    if not options.server and not options.only:
        out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    show(rows, options.least)


if __name__ == "__main__":
    main()
