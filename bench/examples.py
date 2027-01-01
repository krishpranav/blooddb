"""Compare BloodDB with Qdrant on searches by examples, at the same quality and in turns.

    uv run --project bench bench/examples.py [DATASET] [--rounds N] [--seconds N] [--least SHARE] [--only WORD ...]
                                             [--server NAME] [--show]

Each request has good and bad examples: recommendations, discoveries and context searches. The examples are points
near a query, as if somebody had looked at its first results and liked some of them. What's truly best is worked
out here, by comparing everything. Many points can be equally good, so what counts is how many of the results are as
good as the true best ones. For each kind of request and each setup the fastest effort counts that is good enough.
Numbers are medians of the rounds.

Every row goes to results/examples-DATASET.jsonl. `--show` only prints the table for the last rows.
"""

import argparse
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

import numpy as np

import data
import load
from filtered import show, unit
from qdrant_baseline import SETUPS
from run import COLLECTION, LIMIT, RESULTS, Server, fill, read_dataset

QUERIES = 1000
# The examples are some of so many points next to a query.
NEAR = 200
# Scores that differ by less are the same.
SLACK = 1e-5
RUNS = [
    ("blooddb", "default", [{"hnsw_ef": ef} for ef in (32, 64, 128, 256)]),
    ("qdrant", "default", [{"hnsw_ef": ef} for ef in (64, 128, 256, 512)]),
    ("qdrant", "int8", [{"hnsw_ef": ef, "quantization": SETUPS["int8"]["search"]} for ef in (128, 256, 512)]),
]


@dataclass(frozen=True)
class Kind:
    """A kind of request: its query for a target and some examples, and the scores of points whose likenesses to them are known."""

    query: Callable[[np.ndarray, np.ndarray, np.ndarray], dict]
    scores: Callable[[np.ndarray, np.ndarray, np.ndarray], np.ndarray]
    good: int = 3
    bad: int = 2
    # Whether each example is near to another query, and not all to the same one.
    is_spread: bool = False


@dataclass(frozen=True)
class Asked:
    """The requests of a kind, and for each one a bit per point: whether it's as good as the true best ones."""

    bodies: list[dict]
    fine: list[np.ndarray]


def squeezed(x: np.ndarray) -> np.ndarray:
    return x / (1 + np.abs(x))


def share(x: np.ndarray) -> np.ndarray:
    return 0.5 * (squeezed(x) + 1)


def best_score(good: np.ndarray, bad: np.ndarray) -> np.ndarray:
    """The best example decides, whether it's a good or a bad one."""
    most_good, most_bad = (x.max(axis=0) if len(x) else np.float32(-np.inf) for x in (good, bad))
    with np.errstate(invalid="ignore"):
        return np.where(most_good > most_bad, share(most_good), -share(most_bad))


def recommend(strategy: str) -> Callable[[np.ndarray, np.ndarray, np.ndarray], dict]:
    return lambda _, good, bad: {"recommend": {"positive": good.tolist(), "negative": bad.tolist(), "strategy": strategy}}


def pairs_of(good: np.ndarray, bad: np.ndarray) -> list[dict]:
    return [{"positive": g.tolist(), "negative": b.tolist()} for g, b in zip(good, bad, strict=True)]


def discover(target: np.ndarray, good: np.ndarray, bad: np.ndarray) -> dict:
    return {"discover": {"target": target.tolist(), "context": pairs_of(good, bad)}}


def discovered(target: np.ndarray, good: np.ndarray, bad: np.ndarray) -> np.ndarray:
    return np.sign(good - bad).sum(axis=0) + share(target)


def context(_: np.ndarray, good: np.ndarray, bad: np.ndarray) -> dict:
    return {"context": pairs_of(good, bad)}


def in_context(_: np.ndarray, good: np.ndarray, bad: np.ndarray) -> np.ndarray:
    return squeezed(np.minimum(good - bad - np.finfo(np.float32).eps, 0)).sum(axis=0)


BEST = Kind(recommend("best_score"), lambda _, good, bad: best_score(good, bad))
SUM = Kind(recommend("sum_scores"), lambda _, good, bad: good.sum(axis=0) - bad.sum(axis=0))
DISCOVERY, CONTEXT = Kind(discover, discovered, 2, 2), Kind(context, in_context, 2, 2)
KINDS = {
    "3 good, best score": replace(BEST, bad=0),
    "3 good and 2 bad, best score": BEST,
    "3 good and 2 bad from all over, best score": replace(BEST, is_spread=True),
    "2 bad, best score": replace(BEST, good=0),
    "3 good and 2 bad, sum of scores": SUM,
    "discovery, 2 pairs": DISCOVERY,
    "discovery, 2 pairs from all over": replace(DISCOVERY, is_spread=True),
    "discovery, 8 pairs": replace(DISCOVERY, good=8, bad=8),
    "context, 2 pairs": CONTEXT,
    "context, 8 pairs": replace(CONTEXT, good=8, bad=8),
}


def questions(dataset: data.Dataset, metric: str, wanted: list[str]) -> dict[str, Asked]:
    """The requests of each kind."""
    if metric != "Cosine":
        raise SystemExit("this benchmark only knows Cosine")
    base, queries, rng = unit(dataset.base).astype(np.float32), unit(dataset.queries[:QUERIES]).astype(np.float32), np.random.default_rng(4)
    kinds = {title: kind for title, kind in KINDS.items() if not wanted or any(word in title for word in wanted)}
    out = {title: Asked([], []) for title in kinds}
    near = np.empty((len(queries), NEAR), np.int64)
    for i, q in enumerate(queries):
        near[i] = np.argpartition(-(base @ q), NEAR)[:NEAR]
    for i, q in enumerate(queries):
        target = base @ q
        for title, kind in kinds.items():
            places = rng.integers(len(queries), size=kind.good + kind.bad) if kind.is_spread else np.full(kind.good + kind.bad, i)
            chosen = near[places, rng.choice(NEAR, kind.good + kind.bad, replace=False)]
            likenesses = base[chosen] @ base.T
            scores = kind.scores(target, likenesses[: kind.good], likenesses[kind.good :]).astype(np.float32)
            query = kind.query(q, base[chosen[: kind.good]], base[chosen[kind.good :]])
            out[title].bodies.append({"query": query, "limit": LIMIT, "with_payload": False})
            out[title].fine.append(np.packbits(scores >= np.partition(scores, -LIMIT)[-LIMIT] - SLACK))
    return out


def quality(asked: Asked, answers: dict[int, bytes]) -> float:
    """How many of the results are as good as the true best ones."""
    return float(np.mean([np.unpackbits(asked.fine[i])[load.ids_in(body)].sum() / LIMIT for i, body in answers.items()]))


def rows_of(kind: str, setup_name: str, variants: list[dict], dataset: data.Dataset, metric: str, asked: dict[str, Asked], seconds: float) -> Iterator[dict]:
    """Fills a new server, and yields one row per kind of request and effort."""
    server = Server(kind, data.DATA / "run" / f"{kind}-{dataset.name}-{setup_name}-examples")
    pid, port, address = server.process.pid, server.port, f"/collections/{COLLECTION}/points/query"
    try:
        _, ready, _ = fill(server, dataset, metric, SETUPS[setup_name])
        print(f"{kind}, {setup_name}: ready after {ready:.1f} s", flush=True)
        for title, a in asked.items():
            for params in variants:
                requests = [load.request(port, address, {**body, "params": params}) for body in a.bodies]
                load.send(requests, pid, port, seconds=0.5)
                busy, alone = load.send(requests, pid, port, seconds=seconds), load.send(requests, pid, port, clients=1, seconds=1.0)
                row = {
                    "server": kind, "setup": setup_name, "request": title, "way": f"ef {params['hnsw_ef']}",
                    "recall": round(quality(a, busy.answers), 4), "qps": round(len(busy.times) / busy.elapsed, 1),
                    "p50_ms": round(float(np.percentile(busy.times, 50)) / 1e6, 4), "p99_ms": round(float(np.percentile(busy.times, 99)) / 1e6, 4),
                    "server_cpu_us": round(busy.cpu * 1e6 / len(busy.times), 1), "alone_p50_ms": round(float(np.percentile(alone.times, 50)) / 1e6, 4),
                    "ready_s": round(ready, 1),
                }
                print(f"  {title:44} {row['way']:8} {row['recall']:.4f} {row['qps']:10,.0f}/s  p99 {row['p99_ms']:7.2f} ms"
                      f"  cpu {row['server_cpu_us']:6.0f} us  alone {row['alone_p50_ms']:7.3f} ms", flush=True)
                yield row
    finally:
        server.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="cohere100k")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--least", type=float, default=0.99)
    parser.add_argument("--only", nargs="+", default=[], help="only the kinds of requests with one of these words; no row is kept")
    parser.add_argument("--server", choices=["blooddb", "qdrant"], help="only this one; no row is kept")
    parser.add_argument("--show", action="store_true")
    options = parser.parse_args()
    out = RESULTS / f"examples-{options.dataset}.jsonl"
    if options.show:
        show([json.loads(line) for line in open(out)], options.least, "request")
        return
    dataset, metric = read_dataset(options.dataset)
    asked, rows = questions(dataset, metric, options.only), []
    runs = [run for run in RUNS if options.server in (None, run[0])]
    for n in range(options.rounds):
        for run in runs if n % 2 == 0 else reversed(runs):
            rows += [{"round": n + 1, **row} for row in rows_of(*run, dataset, metric, asked, options.seconds)]
    if not options.server and not options.only:
        out.write_text("".join(json.dumps(row) + "\n" for row in rows))
    show(rows, options.least, "request")


if __name__ == "__main__":
    main()
