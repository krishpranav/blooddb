"""Queries over several shards, groups and facets of odd values, and batches in which a query fails."""

import uuid

from twin_data import Data

DATA = Data(11)
R, vec, sparse = DATA.random, DATA.vec, DATA.sparse
W = "?wait=true"
S = "/collections/s"
O = "/collections/odd"
E = "/collections/empty"


def point(i):
    vectors = {"cos": vec(5), "euc": vec(5), "dot": vec(5), "sp": sparse(R.randint(1, 5)), "idf": sparse(R.randint(1, 5))}
    if i % 11 == 0:
        del vectors["euc"]
    payload = {"g": R.choice("abcdef"), "n": R.randrange(10**6), "f": round(R.uniform(-5, 5), 4), "t": DATA.text(), "in": [{"t": DATA.text(4), "x": R.randrange(5)} for _ in range(R.randint(0, 3))], "half": i % 2}
    return {"id": i if i % 3 else str(uuid.UUID(int=i * 7919)), "vector": vectors, "payload": payload}


VECTORS = {"cos": {"size": 5, "distance": "Cosine"}, "euc": {"size": 5, "distance": "Euclid"}, "dot": {"size": 5, "distance": "Dot"}}
SPARSE = {"sp": {}, "idf": {"modifier": "idf"}}
TEXT_INDEX = {"type": "text", "scoring": {"type": "bm25"}}
A, B = vec(5), vec(5)
AN_ID, OTHER_ID = str(uuid.UUID(int=3 * 7919)), str(uuid.UUID(int=6 * 7919))

ODD_VALUES = [
    "a", "b", 1, 2, -3, 0, -0.0, 1.0, 1.5, 1e2, True, False, None, [], ["a", "b"], ["a", "a"], ["a", 1], ["a", 1.5], ["a", None], ["a", True], [["a"]], {}, {"a": 1}, [1, 2, 3], "", " a", "A",
    AN_ID, AN_ID.upper(), AN_ID.replace("-", ""), "{" + AN_ID + "}", "urn:uuid:" + AN_ID, 2**63 - 1, 2**63, 2**64 - 1, -(2**63), 3, [-3, -3], ["x", -3], "\u00e4\"\\\n",
]

MAKE = [
    ("PUT", S, {"vectors": VECTORS, "sparse_vectors": SPARSE, "shard_number": 3}),
    ("PUT", f"{S}/points{W}", {"points": [point(i) for i in range(1, 71)]}),
    *[("PUT", f"{S}/index{W}", {"field_name": name, "field_schema": schema}) for name, schema in [("g", "keyword"), ("n", "integer"), ("f", "float"), ("t", TEXT_INDEX), ("in[].t", TEXT_INDEX), ("half", "integer")]],
    ("PUT", O, {"vectors": {"size": 2, "distance": "Euclid"}}),
    ("PUT", f"{O}/points{W}", {"points": [{"id": i, "vector": [i, 0], "payload": {"v": v, "w": {"v": [v]}, "l": [{"v": v}, {"v": "z"}]}} for i, v in enumerate(ODD_VALUES)]}),
    ("PUT", f"{O}/points{W}", {"points": [{"id": 100, "vector": [100, 0]}, {"id": 101, "vector": [101, 0], "payload": {"v": "a"}}]}),
    ("PUT", "/collections/names", {"vectors": {"x": {"size": 2, "distance": "Dot"}}}),
    ("PUT", f"/collections/names/points{W}", {"points": [{"id": x, "vector": {"x": [i, 1]}, "payload": {"name": str(x), "more": {"a": i}}} for i, x in enumerate([0, 1, 2, 3, AN_ID, 2**63 - 1, 2**63, 2**64 - 1])]}),
    ("PUT", E, {"vectors": {"size": 2, "distance": "Dot"}}),
]


def ask(where=S, **body):
    return ("POST", f"{where}/points/query", body)


def batch(*searches, **more):
    return ("POST", f"{S}/points/query/batch", {"searches": list(searches), **more})


TWO = [{"query": A, "using": "cos", "limit": 9}, {"query": B, "using": "euc", "limit": 7}]
ONLY_A = {"must": [{"key": "g", "match": {"value": "a"}}]}
SHARDS = [
    *[ask(query=A, using=name, limit=15) for name in ("cos", "euc", "dot")],
    ask(query=sparse(), using="sp", limit=40),
    ask(query=sparse(), using="idf", limit=40),
    ask(query=A, using="cos", limit=5, offset=7, with_payload=["g", "in[].x"], with_vector=["cos", "sp"]),
    ask(query={"nearest": A, "mmr": {"diversity": 0.6, "candidates_limit": 25}}, using="cos", limit=6),
    ask(query={"nearest": A, "mmr": {"diversity": 0.6, "candidates_limit": 25}}, using="euc", limit=6, offset=2),
    ask(query={"nearest": A, "mmr": {"diversity": 0.6, "candidates_limit": 25}}, prefetch=TWO, using="dot", limit=6),
    ask(query={"fusion": "rrf"}, prefetch=TWO, limit=20, with_prefetch_scores=True),
    ask(query={"fusion": "dbsf"}, prefetch=TWO, limit=20, with_prefetch_scores=True),
    ask(query={"rrf": {"k": 9, "weights": [1, 2]}}, prefetch=TWO, limit=20),
    ask(query={"fusion": "rrf"}, prefetch=[{"prefetch": TWO, "query": {"fusion": "dbsf"}, "limit": 6}, *TWO], limit=20, with_prefetch_scores=True),
    ask(query={"formula": {"sum": ["$score", {"mult": [0.1, "f"]}]}}, prefetch=TWO, limit=20),
    ask(query={"formula": {"sum": ["$score[0]", {"mult": [2, "$score[1]"]}]}, "defaults": {"$score[0]": -1, "$score[1]": 3}}, prefetch=TWO, limit=20),
    ask(query=A, using="dot", prefetch=TWO, limit=20, with_prefetch_scores=True),
    ask(query={"order_by": "f"}, limit=12, with_payload=["f"]),
    ask(query={"order_by": {"key": "f", "direction": "desc"}}, prefetch=TWO, limit=12),
    ask(limit=12),
    ask(limit=12, offset=30),
    ask(query={"recommend": {"positive": [1, AN_ID], "negative": [B], "strategy": "best_score"}}, using="cos"),
    ask(query={"discover": {"target": 1, "context": [{"positive": 2, "negative": 4}]}}, using="euc"),
    ask(query={"context": [{"positive": 2, "negative": 4}]}, using="euc"),
    ask(query=A, using="cos", shard_key="a"),
    ask(query=A, using="cos", shard_key=["a", 1]),
    ("POST", f"{S}/points/scroll", {"order_by": "f", "limit": 12}),
    ("POST", f"{S}/points/scroll", {"order_by": {"key": "f", "direction": "desc", "start_from": 1}, "limit": 12, "filter": {"must": [{"key": "half", "match": {"value": 1}}]}}),
    ("POST", f"{S}/points/scroll", {"order_by": {"key": "f", "direction": "asc", "start_from": 1}, "limit": 0}),
    ("POST", f"{S}/points/scroll", {"order_by": "f", "limit": 0, "offset": 3}),
    ("POST", f"{S}/points/scroll", {"order_by": {"key": "f"}, "offset": 99}),
    ("POST", f"{S}/points/scroll", {"order_by": "nope", "offset": 99}),
    ("POST", f"{S}/points/scroll", {"order_by": "f", "with_vector": ["nope"]}),
    ("POST", f"{S}/facet", {"key": "g"}),
    ("POST", f"{S}/facet", {"key": "g", "limit": 3, "filter": {"must": [{"key": "half", "match": {"value": 1}}]}}),
    ("POST", f"{S}/facet", {"key": "half", "exact": True}),
    ("POST", f"{S}/points/search/matrix/pairs", {"using": "euc", "sample": 90, "limit": 3, "filter": {"must": [{"has_id": [1, 2, 4, 5, 7, 8, AN_ID, OTHER_ID]}]}}),
    ("POST", f"{S}/points/search/matrix/offsets", {"using": "dot", "sample": 90, "limit": 3, "filter": {"must": [{"has_id": [1, 2, 4, 5, 7, 8, AN_ID, OTHER_ID]}]}}),
    ("POST", f"{S}/points/search/matrix/offsets", {"using": "dot", "limit": 3}),
    ("POST", f"{S}/points/search/matrix/offsets", {"limit": 3}),
    ("POST", f"{S}/points/search/matrix/offsets", {"using": "dot", "limit": 3, "sample": 1}),
]

TEXT = [
    *[ask(query={"text": words}, using="t", limit=70) for words in ("red", "red blue", "Cold cold")],
    *[ask(query={"text": words}, using="in[].t", limit=70) for words in ("red", "red blue", "old round")],
    ask(query={"text": "red blue"}, using="in.t"),
    ask(query={"text": "red blue"}, using="t", limit=70, filter=ONLY_A),
    ask(query={"text": "red blue"}, using="t", limit=70, filter=ONLY_A, params={"idf": "global"}),
    ask(query={"text": "red blue"}, using="t", limit=70, params={"idf": {"corpus": ONLY_A}}),
    ask(query={"text": "red blue"}, using="t", limit=70, filter=ONLY_A, params={"idf": {"corpus": {"must": [{"key": "half", "match": {"value": 1}}]}}}),
    ask(query={"text": {"query": "red blue", "scoring": {"bm25": {"k": 0.5, "b": 1}}}}, using="t", limit=70, score_threshold=0.5),
    ask(query=sparse(), using="idf", limit=70, params={"idf": {"corpus": ONLY_A}}),
    ask(query=sparse(), using="idf", limit=70, params={"idf": "global"}),
    ask(query=sparse(), using="sp", limit=70, params={"idf": {"corpus": ONLY_A}}),
    ask(query=sparse(), using="idf", limit=70, params={"idf": {"corpus": {"must": [{"key": "g", "match": {"value": "zzz"}}]}}}),
    ask(query=sparse(), using="idf", limit=70, params={"idf": "x"}),
    ask(query=sparse(6), using="sp", limit=70, params={"max_sparse_dims": 2}),
    ask(query=A, using="cos", limit=7, params={"quantization": {"ignore": True, "rescore": False, "oversampling": 2.0}, "acorn": {"enable": True, "max_selectivity": 0.3}}),
    ask(query=A, using="cos", limit=7, params={"idf": "global"}),
]

GOOD, MISSING, WRONG_NAME, WRONG_SIZE = {"query": A, "using": "cos", "limit": 2}, {"query": 999, "using": "cos", "limit": 2}, {"query": A, "using": "nope", "limit": 2}, {"query": A[:2], "using": "cos", "limit": 2}
BATCHES = [
    *[batch(GOOD, bad, GOOD, **more) for bad in (MISSING, WRONG_NAME, WRONG_SIZE) for more in ({}, {"on_error": "fail_batch"}, {"on_error": "fail_query"})],
    batch(MISSING, MISSING, on_error="fail_query"),
    batch(GOOD, {"query": {"text": "red"}, "using": "g"}, {"query": {"text": "red"}, "using": "t", "limit": 2}, on_error="fail_query"),
    batch(GOOD, {"query": {"text": "red"}, "using": "g"}, {"query": {"text": "red"}, "using": "t", "limit": 2}),
    batch(GOOD, {"query": sparse(), "using": "cos"}, on_error="fail_query"),
    batch(GOOD, {"query": 11, "using": "euc"}, on_error="fail_query"),
    batch(GOOD, {"query": 1, "using": "cos", "lookup_from": {"collection": "nope"}}, on_error="fail_query"),
    batch(GOOD, {"query": {"fusion": "rrf"}}, on_error="fail_query"),
    batch(GOOD, {"query": {"recommend": {"positive": []}}, "using": "cos"}, on_error="fail_query"),
    batch(GOOD, {"query": {"formula": "a["}, "prefetch": TWO}, on_error="fail_query"),
    batch(GOOD, {"query": {"order_by": "nope"}}, on_error="fail_query"),
    batch(GOOD, {**GOOD, "with_vector": ["nope"]}, on_error="fail_query"),
    batch({**GOOD, "limit": 0}, {**GOOD, "limit": 0}),
    batch({**WRONG_NAME, "limit": 0}, {**GOOD, "limit": 0}),
    batch({**WRONG_NAME, "limit": 0}, GOOD),
    batch(GOOD, {**GOOD, "shard_key": "a"}, {**GOOD, "offset": 2}),
    batch({"query": {"fusion": "rrf"}, "prefetch": TWO, "with_prefetch_scores": True, "limit": 3}, GOOD),
]


def groups(field, where=O, **more):
    return ("POST", f"{where}/points/query/groups", {"query": [0, 0], "group_by": field, "limit": 50, "group_size": 50, **more})


GROUPS = [
    groups("v"),
    groups("v", group_size=1),
    groups("v", limit=3, group_size=2),
    groups("w.v"),
    groups("w.v[]"),
    groups("w.v[0]"),
    groups("l[].v"),
    groups("l.v"),
    groups("w"),
    groups("v.a"),
    groups("v", with_lookup="names"),
    groups("v", with_lookup={"collection": "names"}),
    groups("v", with_lookup={"collection": "names", "with_payload": False, "with_vectors": ["x"]}),
    groups("v", with_lookup={"collection": "names", "with_payload": None}),
    groups("v", with_lookup={"collection": "names", "with_payload": {"exclude": ["more"]}, "with_vectors": True}),
    groups("v", with_lookup={"collection": "names", "with_vectors": ["nope"]}),
    groups("v", with_lookup="nope"),
    groups("nope", with_lookup="nope"),
    groups("nope", with_lookup={"collection": "names", "with_vectors": ["nope"]}),
    groups("v", query=None),
    groups("v", query={"sample": "random"}, limit=1, group_size=1, filter={"must": [{"has_id": [4]}]}),
    groups("v", using="nope"),
    groups("v", query={"nearest": [0, 0], "mmr": {"diversity": 0.1}}, using="nope"),
    groups("v", query={"recommend": {"positive": [1]}}, using="nope"),
    groups("v", query={"recommend": {"positive": [1], "strategy": "best_score"}}, using="nope"),
    groups("v", query=[0, 0, 0]),
    groups("v", query=999),
    groups("v", query=0, limit=2),
    groups("v", limit=0),
    groups("v", group_size=0),
    groups("v", with_vector=["nope"]),
    groups("nope", with_vector=["nope"]),
    groups("v", score_threshold=5),
    groups("v", filter={"must_not": [{"has_id": [1, 3]}]}, with_payload=["v"], with_vector=True),
    groups("g", S, query=A, using="cos", limit=3, group_size=4),
    groups("g", S, query=A, using="euc", limit=3, group_size=4),
    groups("g", S, query={"fusion": "rrf"}, prefetch=TWO, limit=3, group_size=4),
    groups("g", S, query={"fusion": "dbsf"}, prefetch=TWO, limit=3, group_size=2),
    groups("g", S, query={"order_by": "f"}, limit=3, group_size=4),
    groups("g", S, query={"order_by": {"key": "f", "direction": "desc"}}, limit=3, group_size=4),
    groups("g", S, query={"formula": {"sum": ["$score", "f"]}}, prefetch=TWO, limit=3, group_size=2),
    groups("g", S, query={"text": "red blue"}, using="t", limit=3, group_size=2),
    groups("g", S, query={"nearest": A, "mmr": {"diversity": 0.5, "candidates_limit": 20}}, using="cos", limit=3, group_size=2),
    groups("g", S, query={"context": [{"positive": 1, "negative": 2}]}, using="cos", limit=3, group_size=2),
    groups("g", S, query=A, using="cos", prefetch=TWO, limit=3, group_size=2),
    groups("in[].x", S, query=A, using="cos", limit=5, group_size=6),
    groups("half", S, query=sparse(), using="sp", limit=5, group_size=6),
    groups("n", S, query=A, using="cos", limit=5, group_size=6),
    groups("g", S, query=A, using="cos", limit=3, group_size=2, shard_key="a"),
    groups("g", S, query=None, limit=3, group_size=2),
]

ODD_KINDS = {"v": None, "k": "keyword", "i": "integer", "b": "bool", "u": "uuid", "fl": "float", "it": {"type": "integer", "lookup": False, "range": True}, "il": {"type": "integer", "lookup": True, "range": False}}
F = "/collections/facets"
FACETS = [
    ("PUT", F, {"vectors": {"size": 1, "distance": "Dot"}, "shard_number": 2}),
    ("PUT", f"{F}/points{W}", {"points": [{"id": i, "vector": [1], "payload": {**{name: v for name in ODD_KINDS}, "w": [{"v": v}]}} for i, v in enumerate(ODD_VALUES)]}),
    *[("PUT", f"{F}/index{W}", {"field_name": name, "field_schema": schema}) for name, schema in ODD_KINDS.items() if schema],
    ("PUT", f"{F}/index{W}", {"field_name": "w[].v", "field_schema": "keyword"}),
    *[("POST", f"{F}/facet", {"key": name, "limit": 100}) for name in [*ODD_KINDS, "w[].v", "w.v"]],
    ("POST", f"{F}/facet", {"key": "k", "limit": 100, "filter": {"must": [{"has_id": [0, 14, 15, 16]}]}}),
    ("POST", f"{F}/facet", {"key": "k", "limit": 0}),
    ("POST", f"{F}/facet", {"key": "k", "limit": 1}),
    ("POST", f"{F}/facet", {"key": "k", "shard_key": "x"}),
    ("POST", f"{E}/facet", {"key": "k"}),
    ("POST", f"{E}/facet", {"key": "k", "exact": True}),
    ("POST", f"{E}/facet", {"key": "a["}),
    ("POST", "/collections/nope/facet", {"key": "k"}),
    ("PUT", f"{E}/facet", {"key": "k"}),
]

C1 = {"name": "cos", "vector": A}
OLD = [
    ("POST", f"{S}/points/search", {"vector": C1, "limit": 0}),
    ("POST", f"{S}/points/search", {"vector": {"name": "nope", "vector": A}, "limit": 0}),
    ("POST", f"{S}/points/search", {"vector": C1, "limit": 2, "with_vector": ["nope"]}),
    ("POST", f"{S}/points/search", {"vector": C1, "limit": 12, "filter": ONLY_A, "params": {"exact": True}}),
    ("POST", f"{S}/points/search", {"vector": C1, "limit": 3, "shard_key": "a"}),
    ("POST", f"{S}/points/search/batch", {"searches": [{"vector": C1, "limit": 0}, {"vector": {"name": "nope", "vector": A}, "limit": 0}]}),
    ("POST", f"{S}/points/search/batch", {"searches": [{"vector": C1, "limit": 0}, {"vector": C1, "limit": 2}]}),
    ("POST", f"{S}/points/search/batch", {"searches": [{"vector": C1, "limit": 3}, {"vector": {"name": "sp", "vector": sparse()}, "limit": 9, "score_threshold": 0.5}, {"vector": {"name": "euc", "vector": A}, "limit": 3, "score_threshold": 1.2}]}),
    ("POST", f"{S}/points/recommend", {"positive": [], "using": "cos", "limit": 0}),
    ("POST", f"{S}/points/recommend", {"positive": [11], "using": "euc", "limit": 3}),
    ("POST", f"{S}/points/recommend", {"positive": [11, 1], "using": "euc", "limit": 3}),
    ("POST", f"{S}/points/recommend", {"positive": [1], "negative": [11], "using": "euc", "limit": 3, "strategy": "sum_scores", "offset": 1}),
    ("POST", f"{S}/points/recommend", {"positive": [1], "using": "nope", "limit": 3}),
    ("POST", f"{S}/points/recommend", {"positive": [1], "limit": 3}),
    ("POST", f"{S}/points/recommend", {"positive": [1, 2], "negative": [sparse()], "using": "sp", "limit": 3}),
    ("POST", f"{S}/points/recommend", {"positive": [AN_ID, 2], "using": "cos", "limit": 3, "filter": ONLY_A, "score_threshold": 0.1, "with_payload": ["g"]}),
    ("POST", f"{S}/points/recommend", {"positive": [1, 2], "using": "cos", "limit": 3, "lookup_from": {"collection": "s", "vector": "dot"}}),
    ("POST", f"{S}/points/recommend", {"positive": [1, 2], "using": "cos", "limit": 3, "lookup_from": {"collection": "nope"}}),
    ("POST", f"{S}/points/recommend", {"positive": [1, 2], "using": "cos", "limit": 3, "lookup_from": {"collection": "names", "vector": "x"}}),
    ("POST", f"{S}/points/recommend/batch", {"searches": []}),
    ("POST", f"{S}/points/recommend/batch", {"searches": [{"positive": [1], "using": "cos", "limit": 2}, {"positive": [999], "using": "cos", "limit": 2}]}),
    ("POST", f"{S}/points/recommend/batch", {"searches": [{"positive": [999], "using": "cos", "limit": 2}, {"positive": [], "using": "cos", "limit": 2}]}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [], "using": "cos", "group_by": "g", "limit": 2, "group_size": 2}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [], "using": "cos", "group_by": "g", "limit": 2, "group_size": 2, "strategy": "best_score"}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [1, 2], "negative": [4], "using": "cos", "group_by": "g", "limit": 2, "group_size": 2, "with_payload": ["g"], "with_lookup": "nope"}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [999], "using": "cos", "group_by": "g", "limit": 2, "group_size": 2}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [1], "using": "cos", "group_by": "g", "limit": 2, "group_size": 0}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [1], "using": "cos", "group_by": "g", "limit": 0, "group_size": 2}),
    ("POST", f"{S}/points/recommend/groups", {"positive": [1], "using": "nope", "group_by": "g", "limit": 0, "group_size": 2}),
    ("POST", f"{S}/points/search/groups", {"vector": C1, "group_by": "g", "limit": 0, "group_size": 2}),
    ("POST", f"{S}/points/search/groups", {"vector": {"name": "nope", "vector": A}, "group_by": "g", "limit": 2, "group_size": 2}),
    ("POST", f"{S}/points/search/groups", {"vector": {"name": "idf", "vector": sparse()}, "group_by": "g", "limit": 2, "group_size": 2, "score_threshold": 0.4}),
    ("POST", f"{S}/points/discover", {"target": A, "using": "cos", "limit": 0}),
    ("POST", f"{S}/points/discover", {"using": "cos", "limit": 0}),
    ("POST", f"{S}/points/discover", {"target": 1, "context": [], "using": "cos", "limit": 3, "offset": 2, "with_payload": ["g"]}),
    ("POST", f"{S}/points/discover", {"target": 11, "context": [{"positive": 1, "negative": 2}], "using": "euc", "limit": 3}),
    ("POST", f"{S}/points/discover", {"target": 11, "using": "euc", "limit": 3}),
    ("POST", f"{S}/points/discover", {"target": 999, "using": "euc", "limit": 3}),
    ("POST", f"{S}/points/discover", {"target": 1, "using": "nope", "limit": 3}),
    ("POST", f"{S}/points/discover", {"target": 1, "using": "cos", "limit": 3, "filter": ONLY_A, "lookup_from": {"collection": "s", "vector": "dot"}}),
    ("POST", f"{S}/points/discover/batch", {"searches": []}),
    ("POST", f"{S}/points/discover/batch", {"searches": [{"target": A, "using": "cos", "limit": 2}, {"context": [{"positive": B, "negative": A}], "using": "cos", "limit": 2}]}),
    ("GET", f"{S}/points/search", None),
    ("GET", f"{S}/points/query", None),
    ("GET", f"{S}/points/query/batch", None),
    ("PUT", f"{S}/points/query", {}),
    ("POST", f"{S}/points/query/x", {}),
    ("POST", f"{S}/points/search/x", {}),
    ("POST", f"{S}/points/search/matrix", {}),
    ("POST", f"{S}/points/search/matrix/x", {}),
    ("GET", f"{S}/points/search/matrix/pairs", None),
    ("POST", f"{S}/points/discover/groups", {}),
]



def nested(depth):
    """A formula with `depth` levels below its first one."""
    formula = 1.0
    for _ in range(depth):
        formula = {"neg": formula}
    return formula


AGAIN = [
    *[("POST", f"{S}/points/recommend/groups", {"positive": ids, "using": name, "group_by": "g", "limit": 50, "group_size": 50, "strategy": how}) for how in ("best_score", "sum_scores") for name, ids in (("cos", []), ("sp", []), ("euc", [11]))],
    *[("POST", f"{S}/points/recommend", {"positive": [11], "using": "euc", "limit": 100, "strategy": how}) for how in ("best_score", "sum_scores", "average_vector")],
    *[groups("g", S, query=query, using="euc", limit=3) for query in ({"recommend": {"positive": [11]}}, {"recommend": {"positive": [999], "strategy": "best_score"}}, {"discover": {"target": 999, "context": []}}, {"context": [{"positive": 999, "negative": 1}]})],
    *[("POST", f"{S}/points", {"ids": ids, "with_vector": ["nope"]}) for ids in ([999], [1], [])],
    *[("POST", f"{S}/points/scroll", {"filter": {"must": [{"has_id": ids}]}, "with_vector": ["cos", "nope", "x"]}) for ids in ([999], [1])],
    *[("POST", f"{S}/points/scroll", {"order_by": "f", "filter": {"must": [{"has_id": ids}]}, "with_vector": ["nope"]}) for ids in ([999], [1])],
    *[ask(query={"formula": nested(depth)}, prefetch=TWO, limit=2) for depth in (64, 65)],
    batch(GOOD, {"query": {"formula": nested(65)}, "prefetch": TWO}, on_error="fail_query"),
    ("POST", "/collections/nope/points/query", {"query": {"formula": nested(65)}, "prefetch": TWO}),
    ("POST", "/collections/nope/points/query", {"query": {"formula": "a["}, "prefetch": TWO}),
    batch(GOOD, {"query": {"formula": {"max": []}}, "prefetch": {"query": 999, "using": "cos"}}, on_error="fail_query"),
]

REQUESTS = MAKE + SHARDS + TEXT + BATCHES + GROUPS + FACETS + OLD + AGAIN
