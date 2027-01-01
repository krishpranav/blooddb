"""How many of the nearest vectors a server finds on many kinds of data.

    uv run --project bench bench/kinds.py PORT [--examples] [WORD ...]

Each kind is a collection with the usual settings, except that all vectors are in few segments and have
an index. With words, only the kinds whose names contain one of them are tried. An answer counts as found
if its score is as good as that of the last one that should be there.

With --examples, the requests are those of examples.py, such as recommendations, with the default effort.
"""

import http.client
import json
import sys
import time
from collections.abc import Callable

import numpy as np

import examples

COUNT, QUERIES, LIMIT = 20_000, 200, 10
EFFORTS = (64, None, 256, 512)
# Scores are sums of sums: the same points in another order give another last digit.
SLACK = 1e-5

Make = Callable[[np.random.Generator], np.ndarray]


def clusters(dim: int, groups: int, spread: float, uneven: bool = False, positive: bool = False, scale: float = 1.0) -> Make:
    """Vectors around some centres. Uneven ones differ in length, by up to four times."""

    def make(random: np.random.Generator) -> np.ndarray:
        centres = random.normal(size=(groups, dim))
        if positive:
            centres = np.abs(centres) + 0.5
        n = COUNT + QUERIES
        vectors = centres[random.integers(groups, size=n)] + spread * random.normal(size=(n, dim))
        if uneven:
            vectors = vectors * random.uniform(0.5, 2.0, size=(n, 1))
        return vectors * scale

    return make


def planes(dim: int, inner: int) -> Make:
    """Vectors that really have only a few dimensions, as most embeddings do."""

    def make(random: np.random.Generator) -> np.ndarray:
        n = COUNT + QUERIES
        return random.normal(size=(n, inner)) @ random.normal(size=(inner, dim)) + 0.05 * random.normal(size=(n, dim))

    return make


def popular(dim: int, groups: int, spread: float, tail: float) -> Make:
    """Vectors whose lengths differ a lot, as in recommendations: popular items have the longest."""

    def make(random: np.random.Generator) -> np.ndarray:
        vectors = clusters(dim, groups, spread)(random)
        return vectors * np.exp(random.normal(size=(len(vectors), 1)) * tail)

    return make


def outliers(dim: int, groups: int, spread: float, count: int, factor: float) -> Make:
    """A few vectors are much longer than all others."""

    def make(random: np.random.Generator) -> np.ndarray:
        vectors = clusters(dim, groups, spread)(random)
        vectors[random.integers(COUNT, size=count)] *= factor
        return vectors

    return make


KINDS = {
    "no clusters, 100d, Cosine": (clusters(100, 1, 1.0), "Cosine", None),
    "no clusters, 32d, Euclid": (clusters(32, 1, 1.0), "Euclid", None),
    "no clusters, 3d, Euclid": (clusters(3, 1, 1.0), "Euclid", None),
    "plane, 384d, Cosine": (planes(384, 24), "Cosine", None),
    "plane, 384d, Dot": (planes(384, 24), "Dot", None),
    "plane, 128d, Manhattan": (planes(128, 16), "Manhattan", None),
    "100 clusters, 100d, Cosine": (clusters(100, 100, 0.8), "Cosine", None),
    "100 clusters, 100d, Dot": (clusters(100, 100, 0.8), "Dot", None),
    "100 tight clusters, 100d, Cosine": (clusters(100, 100, 0.02), "Cosine", None),
    "5 tight clusters, 100d, Euclid": (clusters(100, 5, 0.002), "Euclid", None),
    "uneven, 100d, Dot": (clusters(100, 100, 0.8, uneven=True), "Dot", None),
    "uneven, 24d, Dot": (clusters(24, 30, 0.2, uneven=True), "Dot", None),
    "uneven positive, 24d, Dot": (clusters(24, 30, 0.2, True, True), "Dot", None),
    "uneven positive, tight, 24d, Dot": (clusters(24, 30, 0.015, True, True), "Dot", None),
    "uneven positive, 100d, Dot": (clusters(100, 50, 0.8, True, True), "Dot", None),
    "uneven positive, less spread, 100d, Dot": (clusters(100, 50, 0.2, True, True), "Dot", None),
    "uneven positive, tight, 100d, Dot": (clusters(100, 50, 0.015, True, True), "Dot", None),
    "uneven positive, 300d, Dot": (clusters(300, 200, 0.2, True, True), "Dot", None),
    "whole numbers, 24d, Dot": (clusters(24, 30, 0.02, True, True, 40), "Dot", "uint8"),
    "whole numbers, 128d, Cosine": (clusters(128, 100, 0.4, False, True, 50), "Cosine", "uint8"),
    "whole numbers, 128d, Euclid": (clusters(128, 100, 0.4, False, True, 50), "Euclid", "uint8"),
    "half precision, 100d, Cosine": (clusters(100, 100, 0.8), "Cosine", "float16"),
    "popular, 64d, Dot": (popular(64, 50, 0.8, 0.7), "Dot", None),
    "popular, 64d, no clusters, Dot": (popular(64, 1, 1.0, 0.5), "Dot", None),
    "popular, 200d, Dot": (popular(200, 50, 0.8, 0.7), "Dot", None),
    "3 outliers, 100d, Dot": (outliers(100, 50, 0.8, 3, 50.0), "Dot", None),
}


class Server:
    def __init__(self, port: int) -> None:
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=600)

    def ask(self, method: str, path: str, body: dict | None = None) -> dict:
        self.connection.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        answer = json.loads(self.connection.getresponse().read())
        if "result" not in answer:
            raise SystemExit(f"{method} {path}: {answer}")
        return answer["result"]

    def fill(self, vectors: np.ndarray, distance: str, datatype: str | None) -> int:
        params = {"size": vectors.shape[1], "distance": distance}
        if datatype:
            params["datatype"] = datatype
        self.ask("DELETE", "/collections/kinds")
        self.ask("PUT", "/collections/kinds", {
            "vectors": params,
            "hnsw_config": {"full_scan_threshold": 10},
            "optimizers_config": {"default_segment_number": 1, "indexing_threshold": 10},
        })
        for start in range(0, len(vectors), 500):
            some = vectors[start:start + 500]
            points = [{"id": start + i, "vector": v.tolist()} for i, v in enumerate(some)]
            self.ask("PUT", "/collections/kinds/points?wait=true", {"points": points})
        for _ in range(3000):
            info = self.ask("GET", "/collections/kinds")
            if info["status"] == "green" and info["indexed_vectors_count"] >= len(vectors):
                return info["segments_count"]
            time.sleep(0.1)
        return info["segments_count"]

    def scores(self, queries: np.ndarray, params: dict) -> list[list[float]]:
        out = []
        for query in queries:
            result = self.ask("POST", "/collections/kinds/points/query", {"query": query.tolist(), "limit": LIMIT, "params": params})
            out.append([p["score"] for p in result["points"]])
        return out


def recall(found: list[list[float]], exact: list[list[float]], is_far_better_low: bool) -> float:
    good = 0
    for some, best in zip(found, exact, strict=True):
        last = best[-1]
        slack = 1e-6 * max(abs(last), 1e-30)
        good += sum(s <= last + slack if is_far_better_low else s >= last - slack for s in some)
    return good / (LIMIT * len(exact))


def by_examples(server: Server, vectors: np.ndarray, queries: np.ndarray) -> list[float]:
    """How good the results of each kind of request with examples are, compared with those of an exact search."""
    random, shares = np.random.default_rng(4), []

    def ask(body: dict, params: dict) -> list[float]:
        result = server.ask("POST", "/collections/kinds/points/query", {**body, "params": params})
        return [p["score"] for p in result["points"]]

    near = [[p["id"] for p in server.ask("POST", "/collections/kinds/points/query", {
        "query": q.tolist(), "limit": examples.NEAR, "params": {"exact": True}})["points"]] for q in queries]
    for kind in examples.KINDS.values():
        found = 0
        for i, q in enumerate(queries):
            count = kind.good + kind.bad
            places = random.integers(len(queries), size=count) if kind.is_spread else np.full(count, i)
            chosen = vectors[[near[p][k] for p, k in zip(places, random.choice(examples.NEAR, count, replace=False), strict=True)]]
            body = {"query": kind.query(q, chosen[:kind.good], chosen[kind.good:]), "limit": LIMIT}
            best = ask(body, {"exact": True})
            found += sum(score >= best[-1] - SLACK * max(abs(best[-1]), 1e-30) for score in ask(body, {}))
        shares.append(found / (LIMIT * len(queries)))
    return shares


def main() -> None:
    server, words = Server(int(sys.argv[1])), [word for word in sys.argv[2:] if word != "--examples"]
    has_examples = "--examples" in sys.argv
    if has_examples:
        print("\n".join(f"{i:2} {title}" for i, title in enumerate(examples.KINDS)))
    titles = range(len(examples.KINDS)) if has_examples else [f"ef {ef}" if ef else "default" for ef in EFFORTS]
    print(f"{'':42} " + " ".join(f"{title:>8}" for title in titles))
    for number, (name, (make, distance, datatype)) in enumerate(KINDS.items()):
        if words and not any(word in name for word in words):
            continue
        vectors = make(np.random.default_rng(number)).astype(np.float32)
        if datatype == "uint8":
            vectors = np.clip(np.round(vectors), 0, 255)
        segments = server.fill(vectors[:COUNT], distance, datatype)
        queries = vectors[COUNT:]
        if has_examples:
            cells = by_examples(server, vectors, queries)
        else:
            exact = server.scores(queries, {"exact": True})
            cells = [recall(server.scores(queries, {"hnsw_ef": ef} if ef else {}), exact, distance in ("Euclid", "Manhattan")) for ef in EFFORTS]
        print(f"{name:42} " + " ".join(f"{100 * c:8.1f}" for c in cells) + f"  {segments} segments", flush=True)


if __name__ == "__main__":
    main()
