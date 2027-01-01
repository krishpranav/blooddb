"""How many of the nearest vectors a server finds on many kinds of data.

    uv run --project bench bench/kinds.py PORT [WORD ...]

Each kind is a collection with the usual settings, except that all vectors are in few segments and have
an index. With words, only the kinds whose names contain one of them are tried. An answer counts as found
if its score is as good as that of the last one that should be there.
"""

import http.client
import json
import sys
import time

import numpy as np

COUNT, QUERIES, LIMIT = 20_000, 200, 10
EFFORTS = (64, None, 256, 512)


def clusters(dim, groups, spread, uneven=False, positive=False, scale=1.0):
    """Vectors around some centres. Uneven ones differ in length, by up to four times."""

    def make(random):
        centres = random.normal(size=(groups, dim))
        if positive:
            centres = np.abs(centres) + 0.5
        n = COUNT + QUERIES
        vectors = centres[random.integers(groups, size=n)] + spread * random.normal(size=(n, dim))
        if uneven:
            vectors = vectors * random.uniform(0.5, 2.0, size=(n, 1))
        return vectors * scale

    return make


def planes(dim, inner):
    """Vectors that really have only a few dimensions, as most embeddings do."""

    def make(random):
        n = COUNT + QUERIES
        return random.normal(size=(n, inner)) @ random.normal(size=(inner, dim)) + 0.05 * random.normal(size=(n, dim))

    return make


def popular(dim, groups, spread, tail):
    """Vectors whose lengths differ a lot, as in recommendations: popular items have the longest."""

    def make(random):
        vectors = clusters(dim, groups, spread)(random)
        return vectors * np.exp(random.normal(size=(len(vectors), 1)) * tail)

    return make


def outliers(dim, groups, spread, count, factor):
    """A few vectors are much longer than all others."""

    def make(random):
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
    def __init__(self, port):
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=600)

    def ask(self, method, path, body=None):
        self.connection.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
        answer = json.loads(self.connection.getresponse().read())
        if "result" not in answer:
            raise SystemExit(f"{method} {path}: {answer}")
        return answer["result"]

    def fill(self, vectors, distance, datatype):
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

    def scores(self, queries, params):
        out = []
        for query in queries:
            result = self.ask("POST", "/collections/kinds/points/query", {"query": query.tolist(), "limit": LIMIT, "params": params})
            out.append([p["score"] for p in result["points"]])
        return out


def recall(found, exact, is_far_better_low):
    good = 0
    for some, best in zip(found, exact):
        last = best[-1]
        slack = 1e-6 * max(abs(last), 1e-30)
        good += sum(s <= last + slack if is_far_better_low else s >= last - slack for s in some)
    return good / (LIMIT * len(exact))


def main():
    server = Server(int(sys.argv[1]))
    print(f"{'':42} " + " ".join(f"{'ef ' + str(ef) if ef else 'default':>8}" for ef in EFFORTS))
    for number, (name, (make, distance, datatype)) in enumerate(KINDS.items()):
        if len(sys.argv) > 2 and not any(word in name for word in sys.argv[2:]):
            continue
        vectors = make(np.random.default_rng(number)).astype(np.float32)
        if datatype == "uint8":
            vectors = np.clip(np.round(vectors), 0, 255)
        segments = server.fill(vectors[:COUNT], distance, datatype)
        queries = vectors[COUNT:]
        exact = server.scores(queries, {"exact": True})
        cells = []
        for ef in EFFORTS:
            found = server.scores(queries, {"hnsw_ef": ef} if ef else {})
            cells.append(recall(found, exact, distance in ("Euclid", "Manhattan")))
        print(f"{name:42} " + " ".join(f"{100 * c:8.1f}" for c in cells) + f"  {segments} segments", flush=True)


if __name__ == "__main__":
    main()
