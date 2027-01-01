"""Compare BloodDB with Qdrant on requests about payload fields: counts, pages, orders, facets and words.

    uv run --project bench bench/fields.py [DATASET] [--rounds N] [--seconds N] [--only WORD ...]

Every point of the dataset gets the same made-up payload on both servers, and every field has an index from
the start. In every round each server starts anew, and answers each kind of request for a while. The first
answer to each request has to be the same on both. Numbers are medians of the rounds.

Every row goes to results/fields-DATASET.jsonl.
"""

import argparse
import json
from collections import defaultdict
from statistics import median

import numpy as np
from qdrant_client import QdrantClient

import data
import load
from run import COLLECTION, RESULTS, Server, read_dataset

INDEXES = {
    "kind": "keyword", "user": "keyword", "tags": "keyword", "price": "integer", "weight": "float",
    "text": {"type": "text", "tokenizer": "word", "scoring": True},
}
KINDS, USERS, TAGS, PRICES, WORDS = 10, 1000, 100, 1_000_000, 20_000
# How many different requests there are of each kind.
VARIETY = 200


def payloads(count):
    """What the points have. `user` is as good as random, and so are the prices."""
    rng = np.random.default_rng(1)
    kinds, users, prices = rng.integers(0, KINDS, count), rng.integers(0, USERS, count), rng.integers(0, PRICES, count)
    weights, tags = rng.random(count).round(6), rng.integers(0, TAGS, (count, 3))
    # A few words are in many texts, most of them in hardly any.
    words = np.minimum(rng.zipf(1.3, (count, 12)), WORDS)
    for i in range(count):
        yield {
            "kind": f"kind-{kinds[i]}", "user": f"user-{users[i]}", "tags": [f"tag-{t}" for t in sorted(set(tags[i].tolist()))],
            "price": int(prices[i]), "weight": float(weights[i]), "text": " ".join(f"w{w}" for w in words[i]),
        }


def matches(key, value):
    return {"must": [{"key": key, "match": {"value": value}}]}


def below(share):
    """Lets this share of the points through."""
    return {"must": [{"key": "price", "range": {"lt": int(PRICES * share)}}]}


def questions():
    """Per kind of request: where it goes, and the bodies."""
    rng = np.random.default_rng(2)
    some = lambda most: [int(x) for x in rng.integers(0, most, VARIETY)]  # noqa: E731
    return {
        "count, 0.1% match": ("count", [{"filter": matches("user", f"user-{u}"), "exact": True} for u in some(USERS)]),
        "count, 10% match": ("count", [{"filter": matches("kind", f"kind-{k}"), "exact": True} for k in some(KINDS)]),
        "count, two conditions": ("count", [
            {"filter": {"must": [*matches("kind", f"kind-{k}")["must"], *below(0.3)["must"]]}, "exact": True} for k in some(KINDS)
        ]),
        "page of 10, 0.1% match": ("scroll", [{"filter": matches("user", f"user-{u}"), "limit": 10, "with_payload": False} for u in some(USERS)]),
        "page of 10 in order": ("scroll", [
            {"order_by": {"key": "price", "start_from": p}, "limit": 10, "with_payload": False} for p in some(PRICES)
        ]),
        "page of 10 in order, 10% match": ("scroll", [
            {"filter": matches("kind", f"kind-{k}"), "order_by": {"key": "weight", "direction": "desc"}, "limit": 10, "with_payload": False}
            for k in some(KINDS)
        ]),
        "facet of 100 values": ("facet", [{"key": "tags", "limit": 10}] * VARIETY),
        "facet of 100 values, exact": ("facet", [{"key": "tags", "limit": 10, "exact": True}] * VARIETY),
        "facet, 10% match": ("facet", [{"key": "tags", "limit": 10, "filter": matches("kind", f"kind-{k}")} for k in some(KINDS)]),
        "facet, 10% match, exact": ("facet", [{"key": "tags", "limit": 10, "filter": matches("kind", f"kind-{k}"), "exact": True} for k in some(KINDS)]),
        "best texts for 2 words": ("points/query", [
            {"query": {"text": f"w{a + 3} w{b + 50}"}, "using": "text", "limit": 10, "with_payload": False} for a, b in zip(some(40), some(2000), strict=True)
        ]),
    }


def address(kind):
    return f"/collections/{COLLECTION}/{kind if kind in ('facet', 'points/query') else 'points/' + kind}"


def fill(server, dataset, metric):
    server.ask("PUT", f"/collections/{COLLECTION}", {"vectors": {"size": dataset.base.shape[1], "distance": metric}})
    for name, schema in INDEXES.items():
        server.ask("PUT", f"/collections/{COLLECTION}/index?wait=true", {"field_name": name, "field_schema": schema})
    client = QdrantClient(host="127.0.0.1", port=server.port, timeout=300, check_compatibility=False)
    client.upload_collection(
        COLLECTION, vectors=dataset.base, payload=payloads(len(dataset.base)), ids=range(len(dataset.base)), batch_size=256, parallel=4, wait=True
    )
    server.wait_until_calm(len(dataset.base))


def what_it_says(kind, body, asked):
    """What two servers have to agree on. Points with the same score come in any order, and may be cut off.
    Qdrant only estimates facets unless they have to be exact."""
    result = json.loads(body)["result"]
    if kind == "facet" and "exact" not in asked:
        return None
    return [round(p["score"], 4) for p in result["points"]] if kind == "points/query" else result


def rows_of(name, dataset, metric, asked, seconds):
    """One row for each kind of request, and the answers."""
    server = Server(name, data.DATA / "run" / f"{name}-{dataset.name}-fields")
    try:
        fill(server, dataset, metric)
        for title, (kind, bodies) in asked.items():
            requests = [load.request(server.port, address(kind), body) for body in bodies]
            load.send(requests, server.process.pid, server.port, seconds=0.5)
            busy = load.send(requests, server.process.pid, server.port, seconds=seconds)
            alone = load.send(requests, server.process.pid, server.port, clients=1, seconds=1.0)
            row = {
                "server": name, "request": title, "qps": round(len(busy.times) / busy.elapsed, 1),
                "p99_ms": round(float(np.percentile(busy.times, 99)) / 1e6, 4),
                "alone_p50_ms": round(float(np.percentile(alone.times, 50)) / 1e6, 4),
            }
            print(f"  {name:8} {title:32} {row['qps']:10,.0f}/s  p99 {row['p99_ms']:8.2f} ms  alone {row['alone_p50_ms']:8.3f} ms", flush=True)
            yield row, {i: what_it_says(kind, answer, bodies[i]) for i, answer in {**alone.answers, **busy.answers}.items()}
    finally:
        server.stop()


def disagreements(title, all_answers):
    """Says so if the servers gave different answers."""
    one, other = all_answers
    both = sorted(one.keys() & other.keys())
    wrong = [i for i in both if one[i] != other[i]]
    if wrong:
        print(f"  {title}: {len(wrong)} of {len(both)} answers differ, such as that to request {wrong[0]}:\n    {one[wrong[0]]}\n    {other[wrong[0]]}")
    return len(wrong)


def show(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["request"], row["server"]].append(row)
    found = {key: {f: median(r[f] for r in group) for f in ("qps", "p99_ms", "alone_p50_ms")} for key, group in groups.items()}
    print("| | BloodDB per second | Qdrant per second | BloodDB, one client | Qdrant, one client |\n|---|--:|--:|--:|--:|")
    for title in dict.fromkeys(row["request"] for row in rows):
        ours, theirs = found[title, "blooddb"], found[title, "qdrant"]
        print(f"| {title} | {ours['qps']:,.0f} | {theirs['qps']:,.0f} | {ours['alone_p50_ms']:.3f} ms | {theirs['alone_p50_ms']:.3f} ms |")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="cohere100k")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=3.0)
    parser.add_argument("--only", nargs="+", default=[], help="only the kinds of requests with one of these words")
    options = parser.parse_args()
    dataset, metric = read_dataset(options.dataset)
    asked = {title: q for title, q in questions().items() if not options.only or any(word in title for word in options.only)}
    rows, wrong = [], 0
    for n in range(options.rounds):
        answers = defaultdict(list)
        for name in ("blooddb", "qdrant") if n % 2 == 0 else ("qdrant", "blooddb"):
            for row, said in rows_of(name, dataset, metric, asked, options.seconds):
                rows.append({"round": n + 1, **row})
                answers[row["request"]].append(said)
        wrong += sum(disagreements(title, both) for title, both in answers.items())
    with open(RESULTS / f"fields-{options.dataset}.jsonl", "w") as f:
        f.writelines(json.dumps(row) + "\n" for row in rows)
    show(rows)
    print(f"{wrong} answers differ" if wrong else "All answers are the same on both.")


if __name__ == "__main__":
    main()
