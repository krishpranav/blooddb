"""Every kind of query over a few points whose scores are all different."""

import random

R = random.Random(7)
C = "/collections/q"
Q = f"{C}/points/query"
W = "?wait=true"


def vec(n, digits=3):
    return [round(R.uniform(-1, 1), digits) for _ in range(n)]


def sparse(n=4):
    return {"indices": sorted(R.sample(range(12), n)), "values": [round(R.uniform(0.1, 2), 3) for _ in range(n)]}


WORDS = "red green blue dark light warm cold old new small large round flat".split()


def point(i):
    vectors = {"cos": vec(4), "euc": vec(4), "man": vec(4), "dot": vec(4), "f16": vec(4), "u8": [R.randrange(256) for _ in range(4)], "multi": [vec(3) for _ in range(R.randint(1, 4))], "sp": sparse(R.randint(1, 5)), "idf": sparse(R.randint(1, 5))}
    if i % 7 == 0:
        del vectors["cos"]
    payload = {"n": R.randrange(1000), "f": round(R.uniform(-5, 5), 3), "g": R.choice("abcd"), "gs": R.sample("wxyz", R.randint(0, 3)), "at": f"2024-0{R.randint(1, 9)}-1{R.randint(0, 9)}T0{R.randint(0, 9)}:00:00Z",
               "loc": {"lon": round(R.uniform(-180, 180), 3), "lat": round(R.uniform(-90, 90), 3)}, "t": " ".join(R.choices(WORDS, k=R.randint(1, 9))), "num": R.randrange(4), "ref": R.randrange(6)}
    if i % 5 == 0:
        del payload["g"]
    if i % 9 == 0:
        payload["n"] = [payload["n"], payload["n"] + 1]
    return {"id": i, "vector": vectors, "payload": payload}


POINTS = [point(i) for i in range(1, 41)]
A, B, D = vec(4), vec(4), vec(4)

MAKE = [
    ("PUT", C, {"vectors": {"cos": {"size": 4, "distance": "Cosine"}, "euc": {"size": 4, "distance": "Euclid"}, "man": {"size": 4, "distance": "Manhattan"}, "dot": {"size": 4, "distance": "Dot"},
                            "f16": {"size": 4, "distance": "Cosine", "datatype": "float16"}, "u8": {"size": 4, "distance": "Euclid", "datatype": "uint8"}, "multi": {"size": 3, "distance": "Cosine", "multivector_config": {"comparator": "max_sim"}}},
                "sparse_vectors": {"sp": {}, "idf": {"modifier": "idf"}}}),
    ("PUT", f"{C}/points{W}", {"points": POINTS}),
    *[("PUT", f"{C}/index{W}", {"field_name": name, "field_schema": schema}) for name, schema in [("n", "integer"), ("f", "float"), ("at", "datetime"), ("g", "keyword"), ("gs", "keyword"), ("num", "integer"), ("loc", "geo"),
                                                                                                    ("t", {"type": "text", "scoring": {"type": "bm25"}})]],
    ("PUT", "/collections/other", {"vectors": {"size": 4, "distance": "Dot"}}),
    ("PUT", f"/collections/other/points{W}", {"points": [{"id": i, "vector": vec(4), "payload": {"name": f"o{i}"}} for i in range(6)]}),
    ("PUT", "/collections/one", {"vectors": {"size": 4, "distance": "Dot"}}),
    ("PUT", f"/collections/one/points{W}", {"points": [{"id": i, "vector": vec(4), "payload": {"g": i % 3}} for i in range(1, 12)]}),
]


def ask(**body):
    return ("POST", Q, body)


NEAREST = [
    *[ask(query=A, using=name) for name in ("cos", "euc", "man", "dot", "f16")],
    ask(query=[1, 200, 30, 4], using="u8"),
    ask(query=[1.9, 200.5, -30, 400], using="u8"),
    ask(query=[vec(3), vec(3)], using="multi"),
    ask(query=vec(3), using="multi"),
    ask(query=sparse(), using="sp"),
    ask(query=sparse(), using="idf"),
    ask(query={"indices": [11, 3], "values": [1, 0.5]}, using="sp"),
    ask(query={"indices": [100], "values": [1]}, using="sp"),
    ask(query={"indices": [], "values": []}, using="sp"),
    ask(query=A, using="cos", limit=3, offset=2, with_payload=True, with_vector=["cos"]),
    ask(query=A, using="cos", limit=3, offset=38),
    ask(query=A, using="cos", limit=300, with_payload=["n", "loc.lon"]),
    ask(query=A, using="cos", score_threshold=0.5),
    ask(query=A, using="euc", score_threshold=1.0),
    ask(query=A, using="cos", params={"exact": True}),
    ask(query=A, using="cos", params={"hnsw_ef": 10}),
    ask(query=A, using="cos", params={"indexed_only": True}),
    ask(query=A, using="cos", filter={"must": [{"key": "g", "match": {"value": "a"}}]}),
    ask(query=A, using="cos", filter={"must_not": [{"key": "n", "range": {"gt": 500}}]}, limit=4),
    ask(query=3, using="cos"),
    ask(query=3, using="multi"),
    ask(query=3, using="sp"),
    ask(query=7, using="cos"),
    ask(query=99, using="cos"),
    ask(query={"nearest": 3}, using="dot", with_vector=True, limit=1),
    ask(query=3, using="cos", lookup_from={"collection": "other"}),
    ask(query=3, using="cos", lookup_from={"collection": "other", "vector": "x"}),
    ask(query=3, using="cos", lookup_from={"collection": "nope"}),
    ask(query=30, using="cos", lookup_from={"collection": "other"}),
    ask(query=3, using="cos", lookup_from={"collection": "q", "vector": "euc"}),
    ask(query=A),
    ask(query=A, using="nope"),
    ask(query=A[:3], using="cos"),
    ask(query=sparse(), using="cos"),
    ask(query=A, using="sp"),
    ask(query=[vec(3), vec(3)], using="cos"),
    ask(query=[vec(4), vec(4)], using="multi"),
    ask(query=A, using="multi"),
    ask(query=[0, 0, 0, 0], using="cos", limit=2),
    ask(),
    ask(limit=3, offset=5),
    ask(filter={"must": [{"key": "g", "match": {"value": "a"}}]}, with_payload=["g"]),
    ask(score_threshold=0.5),
    ("POST", "/collections/one/points/query", {"query": A}),
    ("POST", "/collections/one/points/query", {"query": 5, "limit": 3}),
    ("POST", "/collections/one/points/query", {"query": A, "using": "x"}),
    ("POST", "/collections/nope/points/query", {"query": A}),
]

MMR = [
    ask(query={"nearest": A, "mmr": {}}, using="cos", limit=5),
    ask(query={"nearest": A, "mmr": {"diversity": 0.9, "candidates_limit": 20}}, using="cos", limit=5),
    ask(query={"nearest": A, "mmr": {"diversity": 0.0}}, using="euc", limit=5),
    ask(query={"nearest": A, "mmr": {"diversity": 1.0, "candidates_limit": 30}}, using="euc", limit=5),
    ask(query={"nearest": 4, "mmr": {"diversity": 0.7, "candidates_limit": 30}}, using="dot", limit=5, offset=2),
    ask(query={"nearest": sparse(), "mmr": {"diversity": 0.7, "candidates_limit": 30}}, using="sp", limit=5),
    ask(query={"nearest": [vec(3), vec(3)], "mmr": {"diversity": 0.7, "candidates_limit": 30}}, using="multi", limit=5, with_vector=True),
    ask(query={"nearest": A, "mmr": {"diversity": 0.7, "candidates_limit": 10}}, using="cos", limit=5, score_threshold=0.4, with_payload=True),
    ask(query={"nearest": A, "mmr": {"diversity": 0.7, "candidates_limit": 10}}, prefetch={"query": B, "using": "euc", "limit": 12}, using="cos", limit=5),
]

EXAMPLES = [
    ask(query={"recommend": {"positive": [1, 2], "negative": [3]}}, using="cos"),
    ask(query={"recommend": {"positive": [1, 2]}}, using="cos"),
    ask(query={"recommend": {"positive": [1, A], "negative": [B, 5]}}, using="euc"),
    ask(query={"recommend": {"negative": [3]}}, using="cos"),
    ask(query={"recommend": {"negative": [3], "strategy": "best_score"}}, using="cos"),
    ask(query={"recommend": {"positive": [1, A], "negative": [3], "strategy": "best_score"}}, using="cos"),
    ask(query={"recommend": {"positive": [1, A], "negative": [3], "strategy": "best_score"}}, using="euc"),
    ask(query={"recommend": {"positive": [1, A], "negative": [3], "strategy": "sum_scores"}}, using="dot"),
    ask(query={"recommend": {"positive": [1, A], "negative": [3], "strategy": "sum_scores"}}, using="man"),
    ask(query={"recommend": {"positive": [1, A], "negative": [3], "strategy": "sum_scores"}}, using="dot", score_threshold=0.1),
    ask(query={"recommend": {"positive": [1], "negative": [3]}}, using="sp"),
    ask(query={"recommend": {"positive": [1, 2], "negative": [3]}}, using="multi"),
    ask(query={"recommend": {"positive": [1, 2], "negative": [3], "strategy": "best_score"}}, using="multi"),
    ask(query={"recommend": {"positive": [1, 2], "negative": [3], "strategy": "sum_scores"}}, using="sp"),
    ask(query={"recommend": {"positive": [1, sparse()]}}, using="cos"),
    ask(query={"recommend": {"positive": [1, 99]}}, using="cos"),
    ask(query={"recommend": {"positive": [1, 7]}}, using="cos"),
    ask(query={"recommend": {"positive": []}}, using="cos"),
    ask(query={"recommend": {"positive": [], "strategy": "best_score"}}, using="cos"),
    ask(query={"recommend": {"positive": [1, 2]}}, using="cos", lookup_from={"collection": "other"}),
    ask(query={"discover": {"target": A, "context": [{"positive": 1, "negative": 2}, {"positive": 3, "negative": 4}]}}, using="cos"),
    ask(query={"discover": {"target": 9, "context": [{"positive": 1, "negative": 2}, {"positive": 3, "negative": 4}]}}, using="euc"),
    ask(query={"discover": {"target": A, "context": []}}, using="cos"),
    ask(query={"discover": {"target": sparse(), "context": {"positive": 1, "negative": 2}}}, using="sp"),
    ask(query={"context": [{"positive": 1, "negative": 2}, {"positive": 3, "negative": 4}]}, using="cos"),
    ask(query={"context": {"positive": B, "negative": 2}}, using="euc", limit=40),
    ask(query={"context": []}, using="cos", limit=3),
    ask(query={"relevance_feedback": {"target": A, "feedback": [{"example": 1, "score": 0.9}, {"example": 2, "score": 0.3}, {"example": B, "score": 0.1}], "strategy": {"naive": {"a": 1.0, "b": 0.8, "c": 0.5}}}}, using="cos"),
    ask(query={"relevance_feedback": {"target": 5, "feedback": [{"example": 1, "score": 0.9}, {"example": 2, "score": 0.9}], "strategy": {"naive": {"a": 1.0, "b": 0.8, "c": 0.5}}}}, using="euc"),
    ask(query={"relevance_feedback": {"target": 5, "feedback": [{"example": 1, "score": 0.9}, {"example": 2, "score": 0.1}], "strategy": {"naive": {"a": 0.3, "b": 2, "c": 1}}}}, using="sp"),
]

ORDER = [
    ask(query={"order_by": "f"}, with_payload=["f"]),
    ask(query={"order_by": {"key": "f", "direction": "desc"}}, limit=5, offset=3),
    ask(query={"order_by": {"key": "f", "direction": "desc", "start_from": 1.5}}, limit=5),
    ask(query={"order_by": {"key": "f", "start_from": 1.5}}, limit=5),
    ask(query={"order_by": "n"}, limit=50),
    ask(query={"order_by": {"key": "n", "direction": "desc"}}, limit=5),
    ask(query={"order_by": {"key": "at", "start_from": "2024-05-01"}}, limit=5, with_payload=["at"]),
    ask(query={"order_by": "num"}, limit=3),
    ask(query={"order_by": "g"}),
    ask(query={"order_by": "ref"}),
    ask(query={"order_by": "f"}, score_threshold=1),
    ask(query={"order_by": "f"}, prefetch={"query": A, "using": "cos", "limit": 5}),
    ("POST", f"{C}/points/scroll", {"order_by": "f", "limit": 5}),
    ("POST", f"{C}/points/scroll", {"order_by": {"key": "f", "direction": "desc"}, "limit": 5}),
    ("POST", f"{C}/points/scroll", {"order_by": {"key": "n", "start_from": 300}, "limit": 50}),
    ("POST", f"{C}/points/scroll", {"order_by": {"key": "at", "direction": "desc"}, "limit": 5}),
    ("POST", f"{C}/points/scroll", {"order_by": "f", "limit": 5, "offset": 3}),
    ("POST", f"{C}/points/scroll", {"order_by": "f", "limit": 5, "filter": {"must": [{"key": "g", "match": {"value": "b"}}]}}),
    ("POST", f"{C}/points/scroll", {"order_by": "g"}),
    ("POST", f"{C}/points/scroll", {"order_by": "ref"}),
]

TWO = [{"query": A, "using": "cos", "limit": 8}, {"query": B, "using": "euc", "limit": 6}]
FUSION = [
    ask(query={"fusion": "rrf"}, prefetch=TWO),
    ask(query={"fusion": "dbsf"}, prefetch=TWO),
    ask(query={"rrf": {}}, prefetch=TWO),
    ask(query={"rrf": {"k": 60}}, prefetch=TWO, limit=20),
    ask(query={"rrf": {"k": 5, "weights": [3, 1]}}, prefetch=TWO, limit=20),
    ask(query={"rrf": {"weights": [0, 1]}}, prefetch=TWO, limit=20),
    ask(query={"rrf": {"weights": [1]}}, prefetch=TWO),
    ask(query={"dbsf": {"weights": [3, 1]}}, prefetch=TWO, limit=20),
    ask(query={"dbsf": {"weights": [3]}}, prefetch=TWO, limit=20),
    ask(query={"fusion": "rrf"}, prefetch=TWO, limit=4, offset=3, with_payload=["n"]),
    ask(query={"fusion": "rrf"}, prefetch=TWO, score_threshold=0.2),
    ask(query={"fusion": "rrf"}, prefetch=TWO, using="cos"),
    ask(query={"fusion": "rrf"}),
    ask(query={"fusion": "dbsf"}, prefetch=[{"query": A, "using": "cos", "limit": 1}, {"query": B, "using": "dot", "limit": 2}]),
    ask(query={"fusion": "rrf"}, prefetch=[{"filter": {"must": [{"key": "g", "match": {"value": "a"}}]}, "limit": 3}, {"query": {"order_by": "f"}, "limit": 3}]),
    ask(query={"fusion": "rrf"}, prefetch=[*TWO, {"prefetch": TWO, "query": {"fusion": "dbsf"}, "limit": 3}], with_prefetch_scores=True),
    ask(query=A, using="dot", prefetch=TWO, limit=20),
    ask(query=A, using="dot", prefetch={"prefetch": TWO, "query": B, "using": "man", "limit": 5}, with_prefetch_scores=True),
    ask(query=A, using="dot", prefetch=TWO, limit=5, score_threshold=0.1, filter={"must": [{"key": "num", "match": {"any": [1, 2]}}]}),
    ask(query=sparse(), using="sp", prefetch=TWO),
    ask(prefetch=TWO),
    ask(query=3, using="cos", prefetch={"query": 4, "using": "euc", "limit": 10}, limit=20),
    ask(query={"recommend": {"positive": [3], "strategy": "best_score"}}, using="cos", prefetch={"query": 4, "using": "euc", "limit": 10}, limit=20),
    ask(query={"order_by": "ref"}, prefetch=TWO),
    ask(query={"fusion": "rrf"}, prefetch=[{"query": A, "using": "nope"}]),
    ask(query={"fusion": "rrf"}, prefetch=[{"query": A, "using": "cos", "score_threshold": 0.3, "limit": 20}, {"query": B, "using": "cos", "score_threshold": 0.3, "limit": 20}], limit=30),
]

PRE = {"query": A, "using": "cos", "limit": 6}


def formula(expression, defaults=None, prefetch=PRE, **more):
    return ask(query={"formula": expression, **({"defaults": defaults} if defaults is not None else {})}, prefetch=prefetch, limit=6, **more)


FORMULA = [
    formula(1.5),
    formula("$score"),
    formula("$score[1]"),
    formula("$score[1]", {"$score[1]": 7}),
    formula("num"),
    formula("nope"),
    formula("nope", {"nope": 3}),
    formula("g", {"g": 3}),
    formula({"sum": ["$score", {"mult": [2, "num"]}, {"neg": "f"}]}),
    formula({"sum": []}),
    formula({"mult": []}),
    formula({"max": []}),
    formula({"max": ["$score", 0.5, "f"]}),
    formula({"min": ["$score", 0.5, "f"]}),
    formula({"div": {"left": "num", "right": "ref", "by_zero_default": 9}}),
    formula({"div": {"left": 1, "right": 0}}),
    formula({"div": {"left": 0, "right": 0}}),
    formula({"sqrt": {"abs": "f"}}),
    formula({"sqrt": -1}),
    formula({"pow": {"base": 2, "exponent": "num"}}),
    formula({"exp": "num"}),
    formula({"exp": 1000}),
    formula({"log10": {"sum": ["num", 1]}}),
    formula({"ln": {"sum": ["num", 1]}}),
    formula({"ln": 0}),
    formula({"acosh": {"sum": ["num", 1]}}),
    formula({"abs": "f"}),
    formula({"key": "g", "match": {"value": "a"}}),
    formula({"sum": ["$score", {"mult": [0.5, {"key": "num", "match": {"any": [1, 2]}}]}]}),
    formula({"must": [{"key": "num", "match": {"any": [1, 2]}}, {"key": "g", "match": {"value": "b"}}]}),
    formula({"geo_distance": {"origin": {"lon": 10, "lat": 20}, "to": "loc"}}),
    formula({"geo_distance": {"origin": {"lon": 10, "lat": 20}, "to": "nope"}}),
    formula({"geo_distance": {"origin": {"lon": 10, "lat": 20}, "to": "nope"}}, {"nope": {"lon": 11, "lat": 21}}),
    formula({"datetime": "2024-01-01T00:00:00Z"}),
    formula({"datetime": "x"}),
    formula({"datetime_key": "at"}),
    formula({"datetime_key": "g"}, {"g": "2024-01-01"}),
    formula({"lin_decay": {"x": "f"}}),
    formula({"exp_decay": {"x": "f", "target": 1, "scale": 2, "midpoint": 0.3}}),
    formula({"gauss_decay": {"x": {"datetime_key": "at"}, "target": {"datetime": "2024-05-01T00:00:00Z"}, "scale": 864000}}),
    formula({"gauss_decay": {"x": "f", "midpoint": 1.0}}),
    formula({"lin_decay": {"x": "f", "midpoint": 1.5}}),
    formula({"lin_decay": {"x": "f", "scale": 0}}),
    formula("$nope"),
    formula("$score[x]"),
    formula("a["),
    formula("$score", {"a[": 1}),
    formula("$score", prefetch=None),
    formula("$score", using="cos"),
    formula("num", prefetch=TWO, score_threshold=1.5),
    formula({"sum": ["$score[0]", "$score[1]"]}, {"$score[0]": -1, "$score[1]": -10}, prefetch=TWO),
    formula("n"),
    formula("gs"),
    formula({"sum": [0.1, 0.2]}),
]

TEXT = [
    ask(query={"text": "red"}, using="t"),
    ask(query={"text": "red green"}, using="t", limit=20),
    ask(query={"text": {"query": "red Blue", "scoring": {"bm25": {"k": 2, "b": 0}}}}, using="t", limit=20),
    ask(query={"text": "nothing"}, using="t"),
    ask(query={"text": ""}, using="t"),
    ask(query={"text": "red"}),
    ask(query={"text": "red"}, using="g"),
    ask(query={"text": "red"}, using="nope"),
    ask(query={"text": "red old"}, using="t", filter={"must": [{"key": "num", "match": {"value": 1}}]}),
    ask(query={"fusion": "rrf"}, prefetch=[{"query": {"text": "red"}, "using": "t", "limit": 5}, *TWO]),
]

G = f"{C}/points/query/groups"
GROUPS = [
    ("POST", G, {"query": A, "using": "cos", "group_by": "g"}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "g", "group_size": 2, "limit": 2, "with_payload": True}),
    ("POST", G, {"query": A, "using": "euc", "group_by": "gs", "group_size": 1, "limit": 10}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "num", "group_size": 5}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "f"}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "nope"}),
    ("POST", G, {"query": {"fusion": "rrf"}, "prefetch": TWO, "group_by": "g", "group_size": 2}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "ref", "with_lookup": "other", "group_size": 1}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "ref", "with_lookup": {"collection": "other", "with_payload": ["name"], "with_vectors": True}, "group_size": 1}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "ref", "with_lookup": "nope", "group_size": 1}),
    ("POST", G, {"query": A, "using": "cos", "group_by": "g", "filter": {"must": [{"key": "num", "match": {"value": 1}}]}, "with_vector": ["cos"]}),
    ("POST", G, {"group_by": "g", "limit": 2, "group_size": 2}),
    ("POST", f"{C}/points/search/groups", {"vector": {"name": "cos", "vector": A}, "group_by": "g", "limit": 3, "group_size": 2}),
    ("POST", f"{C}/points/recommend/groups", {"positive": [1], "using": "cos", "group_by": "g", "limit": 3, "group_size": 2}),
]

OLD = [
    ("POST", f"{C}/points/search", {"vector": {"name": "cos", "vector": A}, "limit": 3}),
    ("POST", f"{C}/points/search", {"vector": {"name": "cos", "vector": A}, "limit": 3, "offset": 2, "with_payload": True, "with_vector": True, "score_threshold": 0.1}),
    ("POST", f"{C}/points/search", {"vector": {"name": "sp", "vector": sparse()}, "limit": 3}),
    ("POST", f"{C}/points/search", {"vector": A, "limit": 3}),
    ("POST", f"{C}/points/search", {"vector": {"name": "nope", "vector": A}, "limit": 3}),
    ("POST", f"{C}/points/search", {"vector": {"name": "cos", "vector": A[:2]}, "limit": 3}),
    ("POST", f"{C}/points/search/batch", {"searches": [{"vector": {"name": "cos", "vector": A}, "limit": 3}, {"vector": {"name": "euc", "vector": A}, "limit": 2}]}),
    ("POST", f"{C}/points/search/batch", {"searches": []}),
    ("POST", f"{C}/points/recommend", {"positive": [1, 2], "negative": [3], "using": "cos", "limit": 4}),
    ("POST", f"{C}/points/recommend", {"positive": [1, A], "negative": [3], "using": "cos", "limit": 4, "strategy": "best_score"}),
    ("POST", f"{C}/points/recommend", {"positive": [], "using": "cos", "limit": 4}),
    ("POST", f"{C}/points/recommend", {"positive": [], "using": "cos", "limit": 4, "strategy": "best_score"}),
    ("POST", f"{C}/points/recommend", {"positive": [99], "using": "cos", "limit": 4}),
    ("POST", f"{C}/points/recommend", {"positive": [1, 2], "using": "cos", "limit": 4, "lookup_from": {"collection": "other"}}),
    ("POST", f"{C}/points/recommend/batch", {"searches": [{"positive": [1, 2], "using": "cos", "limit": 2}, {"positive": [1], "using": "euc", "limit": 1}]}),
    ("POST", f"{C}/points/discover", {"target": A, "context": [{"positive": 1, "negative": 2}], "using": "cos", "limit": 4}),
    ("POST", f"{C}/points/discover", {"context": [{"positive": 1, "negative": 2}], "using": "cos", "limit": 4}),
    ("POST", f"{C}/points/discover", {"using": "cos", "limit": 4}),
    ("POST", f"{C}/points/discover/batch", {"searches": [{"target": 5, "using": "cos", "limit": 2}]}),
    ("POST", f"{C}/points/query/batch", {"searches": [{"query": A, "using": "cos", "limit": 2}, {"query": 5, "using": "euc", "limit": 2}, {"limit": 1}]}),
    ("POST", f"{C}/points/query/batch", {"searches": []}),
    ("POST", f"{C}/points/query/batch", {"searches": [{"query": A, "using": "cos", "limit": 2}, {"query": A, "using": "nope", "limit": 2}]}),
    ("POST", f"{C}/points/query/batch", {"searches": [{"query": A, "using": "cos", "limit": 2}, {"query": A, "using": "nope", "limit": 2}, {"query": 99, "using": "cos"}], "on_error": "fail_query"}),
]

FACETS = [
    ("POST", f"{C}/facet", body)
    for body in [{"key": "g"}, {"key": "gs", "limit": 2}, {"key": "num", "exact": True}, {"key": "g", "filter": {"must": [{"key": "num", "match": {"value": 1}}]}}, {"key": "g", "filter": {"must": [{"key": "num", "match": {"value": 1}}]}, "exact": True},
                 {"key": "ref"}, {"key": "f"}, {"key": "t"}, {"key": "nope"}, {"key": "at"}, {"key": "loc"}]
]

ALL_IDS = {"must": [{"has_id": list(range(1, 7))}]}
MATRIX = [
    ("POST", f"{C}/points/search/matrix/pairs", {"using": "cos", "sample": 40, "limit": 2, "filter": ALL_IDS}),
    ("POST", f"{C}/points/search/matrix/offsets", {"using": "cos", "sample": 40, "limit": 2, "filter": ALL_IDS}),
    ("POST", f"{C}/points/search/matrix/offsets", {"using": "euc", "sample": 40, "limit": 9, "filter": ALL_IDS}),
    ("POST", f"{C}/points/search/matrix/pairs", {"using": "sp", "sample": 40, "limit": 9, "filter": ALL_IDS}),
    ("POST", f"{C}/points/search/matrix/pairs", {"using": "nope", "sample": 40, "limit": 9}),
    ("POST", f"{C}/points/search/matrix/pairs", {"using": "cos", "sample": 40, "filter": {"must": [{"has_id": [1]}]}}),
    ("POST", f"{C}/points/search/matrix/offsets", {"using": "cos", "sample": 40, "filter": {"must": [{"has_id": [1]}]}}),
]

REQUESTS = MAKE + NEAREST + MMR + EXAMPLES + ORDER + FUSION + FORMULA + TEXT + GROUPS + OLD + FACETS + MATRIX
