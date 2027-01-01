"""Strict mode: many kinds of requests, sent to collections that each forbid something else."""

W = "?wait=true"
UID = "6f9619ff-8b86-d011-b42d-00c04fc964ff"


def field(key, **condition):
    return {"key": key, **condition}


def value(key, x):
    return field(key, match={"value": x})


def must(*conditions):
    return {"must": list(conditions)}


POINTS = [
    {"id": i, "vector": {"a": [i / 4, 1], "many": [[i, 1.5], [0.5, 2]], "words": {"indices": [1, i + 2], "values": [1, 0.5]}},
     "payload": {"city": ["Rome", "Oslo"][i % 2], "count": i, "price": i * 1.5, "tenant": f"t{i % 3}", "url": f"http://x/{i}", "text": "red green blue",
                 "raw": i, "flag": i % 2 == 0, "uid": UID, "when": "2024-01-02T03:04:05Z", "place": {"lon": 1, "lat": 2}, "offers": [{"price": i, "shop": "s"}]}}
    for i in range(1, 7)
]

INDEXES = [
    ("city", "keyword"),
    ("count", {"type": "integer", "lookup": False, "range": True}),
    ("seen", {"type": "integer", "lookup": True, "range": False}),
    ("price", "float"),
    ("tenant", {"type": "keyword", "is_tenant": True}),
    ("url", {"type": "keyword", "prefix": True}),
    ("text", {"type": "text", "phrase_matching": True, "scoring": {"type": "bm25"}}),
    ("plain", "text"),
    ("flag", "bool"),
    ("uid", "uuid"),
    ("when", "datetime"),
    ("place", "geo"),
    ("offers[].price", "integer"),
    ("owner", {"type": "uuid", "is_tenant": True}),
]


def collection(name, strict, indexes=INDEXES, **more):
    path = f"/collections/{name}"
    return [
        ("PUT", path, {"vectors": {"a": {"size": 2, "distance": "Dot"}, "many": {"size": 2, "distance": "Dot", "multivector_config": {"comparator": "max_sim"}}},
                       "sparse_vectors": {"words": {}}, **more}),
        ("PUT", f"{path}/points{W}", {"points": POINTS}),
        *[("PUT", f"{path}/index{W}", {"field_name": name, "field_schema": schema}) for name, schema in indexes],
        ("PATCH", path, {"strict_mode_config": {"enabled": True, **strict}}),
        ("GET", path, None),
    ]


CENTER = {"lon": 1.0, "lat": 2.0}
SQUARE = {"exterior": {"points": [{"lon": 0, "lat": 0}, {"lon": 0, "lat": 5}, {"lon": 5, "lat": 5}, {"lon": 0, "lat": 0}]}}

FILTERS = [
    must(value("city", "Rome")),
    must(value("raw", 1)),
    must(value("raw", "x")),
    must(value("raw", UID)),
    must(value("raw", True)),
    must(value("count", 1)),
    must(value("seen", 1)),
    must(field("count", range={"gt": 1})),
    must(field("seen", range={"gt": 1})),
    must(field("city", range={"gt": 1})),
    must(field("raw", range={"gt": "2024-01-01"})),
    must(field("when", range={"gt": "2024-01-01"})),
    must(value("city", 5)),
    must(value("uid", UID)),
    must(value("uid", "x")),
    must(value("flag", True)),
    must(value("flag", "x")),
    must(field("city", match={"any": ["Rome", UID]})),
    must(field("raw", match={"any": [UID, UID.upper()]})),
    must(field("raw", match={"any": []})),
    must(field("raw", match={"any": [1, 2, 3, 4, 5]})),
    must(field("raw", match={"except": ["a", "b", "c"]})),
    must(field("raw", match={"except": [1]})),
    must(field("raw", match={"text": "red"})),
    must(field("text", match={"text": "red"})),
    must(field("plain", match={"text_any": "red"})),
    must(field("raw", match={"phrase": "red green"})),
    must(field("plain", match={"phrase": "red green"})),
    must(field("text", match={"phrase": "red green"})),
    must(field("url", match={"prefix": "http"})),
    must(field("city", match={"prefix": "http"})),
    must(field("url", match={"substring": "http"})),
    must(field("raw", match={"substring": "http"})),
    must(field("place", geo_radius={"center": CENTER, "radius": 100})),
    must(field("raw", geo_radius={"center": CENTER, "radius": 100})),
    must(field("raw", geo_bounding_box={"top_left": {"lon": 0, "lat": 5}, "bottom_right": {"lon": 5, "lat": 0}})),
    must(field("raw", geo_polygon=SQUARE)),
    must(field("raw", values_count={"gt": 1})),
    must(field("city", values_count={"gt": 1})),
    must(field("raw", is_empty=True)),
    must(field("raw", is_null=False)),
    must({"is_empty": {"key": "raw"}}),
    must({"is_null": {"key": "raw"}}),
    must({"is_null": {"key": "city"}}),
    must({"has_id": [1, 2, 3]}),
    must({"has_vector": "a"}),
    must({"nested": {"key": "offers", "filter": must(value("price", 1))}}),
    must({"nested": {"key": "offers[]", "filter": must(value("shop", "s"))}}),
    must({"nested": {"key": "offers", "filter": {"should": [value("price", 1), field("price", match={"any": [1, 2, 3, 4]})]}}}),
    must(must(must(value("raw", 1)))),
    must(must(value("city", "Rome"), must(value("count", 1)))),
    {"should": [value("city", "Rome"), value("raw", 1)]},
    {"must_not": [value("raw", 1)], "must": [value("city", "Rome")]},
    {"should": [value("count", 1)], "must_not": [value("raw", 1)]},
    {"min_should": {"conditions": [value("city", "Rome"), value("raw", 1)], "min_count": 1}},
    {"should": [value("city", "Rome")], "min_should": {"conditions": [value("raw", "a")], "min_count": 1}, "must_not": [value("raw", 1.5 > 1)]},
    must(value("tenant", "t1")),
    must(field("tenant", match={"any": ["t1", "t2"]})),
    must(field("tenant", match={"except": ["t1"]})),
    must(must(value("tenant", "t1"))),
    {"should": [value("tenant", "t1")]},
    must(value("owner", UID)),
    must(value("city", "Rome"), value("tenant", "t1")),
    must(*[value("city", "Rome")] * 5),
    {},
]

NEAR = {"query": [1, 2], "using": "a"}


def asked(root):
    """Every kind of request to read."""
    p = f"{root}/points"
    raw = must(value("raw", 1))
    return [
        ("POST", f"{p}/query", {**NEAR}),
        ("POST", f"{p}/query", {**NEAR, "limit": 4}),
        ("POST", f"{p}/query", {**NEAR, "limit": 5, "filter": raw}),
        ("POST", f"{p}/query", {}),
        ("POST", f"{p}/query", {"limit": 3, "query": {"order_by": "count"}}),
        ("POST", f"{p}/query", {"limit": 3, "filter": raw}),
        ("POST", f"{p}/query", {**NEAR, "limit": 3, "params": {"exact": True}}),
        ("POST", f"{p}/query", {**NEAR, "limit": 3, "params": {"hnsw_ef": 100}}),
        ("POST", f"{p}/query", {**NEAR, "limit": 3, "params": {"hnsw_ef": 101, "exact": True}}),
        ("POST", f"{p}/query", {**NEAR, "limit": 3, "params": {"quantization": {"oversampling": 2.5}, "hnsw_ef": 101}}),
        ("POST", f"{p}/query", {"query": {"indices": [1], "values": [1]}, "using": "words", "limit": 3}),
        ("POST", f"{p}/query", {"query": {"indices": [1], "values": [1]}, "using": "words", "limit": 3, "params": {"idf": {"corpus": raw}}}),
        ("POST", f"{p}/query", {"query": [[1, 2.5]], "using": "many", "limit": 3}),
        ("POST", f"{p}/query", {"query": [1, 2], "using": "none", "limit": 3}),
        ("POST", f"{p}/query", {"query": 99, "using": "a", "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"fusion": "rrf"}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR}], "query": {"fusion": "rrf"}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3, "filter": raw}], "query": {"fusion": "rrf"}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{"prefetch": [{**NEAR, "limit": 3, "params": {"exact": True}}], **NEAR, "limit": 3}], **NEAR, "limit": 30}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"sum": ["$score", "price"]}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"sum": ["$score", "raw"]}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"mult": [{"datetime_key": "raw"}, 2]}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"mult": [{"geo_distance": {"origin": CENTER, "to": "raw"}}, 2]}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"mult": [value("raw", "x"), 2]}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"gauss_decay": {"x": "price", "target": "raw"}}}, "limit": 3}),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "limit": 3}], "query": {"formula": {"sum": ["$score", "city"]}}, "limit": 3}),
        ("POST", f"{p}/query", {"query": {"text": "red"}, "using": "text", "limit": 3}),
        ("POST", f"{p}/query", {"query": {"text": "red"}, "using": "text", "limit": 4, "filter": raw}),
        ("POST", f"{p}/query/batch", {"searches": [{**NEAR, "limit": 2}] * 2}),
        ("POST", f"{p}/query/batch", {"searches": [{**NEAR, "limit": 2}] * 3}),
        ("POST", f"{p}/query/batch", {"searches": [{**NEAR, "limit": 2}, {**NEAR, "limit": 2, "filter": raw}]}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "city"}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "city", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "raw", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "count", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "price", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "when", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "text", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {**NEAR, "group_by": "flag", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/query/groups", {"prefetch": [{**NEAR, "limit": 30}], **NEAR, "group_by": "city", "limit": 1, "group_size": 3}),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3}),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 4}),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "filter": raw, "params": {"exact": True}}),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "params": {"exact": True}}),
        ("POST", f"{p}/search/batch", {"searches": [{"vector": {"name": "a", "vector": [1, 2]}, "limit": 3}] * 3}),
        ("POST", f"{p}/search/batch", {"searches": [{"vector": {"name": "a", "vector": [1, 2]}, "limit": 4}] * 2}),
        ("POST", f"{p}/search/groups", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 2, "group_size": 2, "group_by": "city"}),
        ("POST", f"{p}/search/groups", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 1, "group_size": 2, "group_by": "raw"}),
        ("POST", f"{p}/search/matrix/pairs", {"using": "a"}),
        ("POST", f"{p}/search/matrix/pairs", {"using": "a", "limit": 4}),
        ("POST", f"{p}/search/matrix/pairs", {"using": "a", "sample": 4}),
        ("POST", f"{p}/search/matrix/offsets", {"using": "a", "sample": 2, "limit": 2}),
        ("POST", f"{p}/search/matrix/offsets", {"using": "a", "sample": 2, "limit": 1, "filter": raw}),
        ("POST", f"{p}/recommend", {"positive": [1], "using": "a", "limit": 3}),
        ("POST", f"{p}/recommend", {"positive": [1], "using": "a", "limit": 4, "filter": raw}),
        ("POST", f"{p}/recommend", {"positive": [99], "using": "a", "limit": 3, "filter": raw}),
        ("POST", f"{p}/recommend/batch", {"searches": [{"positive": [1], "using": "a", "limit": 3}] * 3}),
        ("POST", f"{p}/recommend/groups", {"positive": [1], "using": "a", "limit": 1, "group_size": 3, "group_by": "raw"}),
        ("POST", f"{p}/recommend/groups", {"positive": [1], "using": "a", "limit": 2, "group_size": 3, "group_by": "city"}),
        ("POST", f"{p}/discover", {"target": 1, "using": "a", "limit": 4}),
        ("POST", f"{p}/discover", {"target": 1, "using": "a", "limit": 3, "params": {"exact": True}}),
        ("POST", f"{p}/discover/batch", {"searches": [{"target": 1, "using": "a", "limit": 3}] * 3}),
        ("POST", f"{root}/facet", {"key": "city"}),
        ("POST", f"{root}/facet", {"key": "city", "limit": 4}),
        ("POST", f"{root}/facet", {"key": "city", "exact": True}),
        ("POST", f"{root}/facet", {"key": "raw"}),
        ("POST", f"{root}/facet", {"key": "raw", "filter": raw}),
        ("POST", f"{p}/scroll", {"with_payload": False}),
        ("POST", f"{p}/scroll", {"with_payload": False, "limit": 3}),
        ("POST", f"{p}/scroll", {"with_payload": False, "limit": 4, "filter": raw}),
        ("POST", f"{p}/scroll", {"with_payload": False, "limit": 3, "filter": raw}),
        ("POST", f"{p}/scroll", {"with_payload": False, "limit": 0}),
        ("POST", f"{p}/count", {}),
        ("POST", f"{p}/count", {"exact": False, "filter": must({"has_id": []})}),
        ("POST", f"{p}/count", {"filter": raw}),
        ("POST", f"{p}", {"ids": [1, 2, 3, 4, 5, 6], "with_payload": False}),
        ("GET", f"{p}/1", None),
        ("GET", f"{p}/1?timeout=6", None),
        ("POST", f"{p}?timeout=6", {"ids": [1], "with_payload": False}),
        ("POST", f"{p}/query?timeout=5", {**NEAR, "limit": 2}),
        ("POST", f"{p}/query?timeout=6", {**NEAR, "limit": 3}),
        ("POST", f"{p}/query?timeout=6", {**NEAR, "limit": 40}),
        ("POST", f"{p}/count?timeout=6", {}),
        ("POST", f"{root}/shards/0/points", {"ids": [1, 2], "with_payload": False}),
        ("POST", f"{root}/shards/0/points/scroll", {"limit": 4, "with_payload": False}),
        ("POST", f"{root}/shards/0/points/scroll?timeout=6", {"limit": 3, "with_payload": False}),
        ("POST", f"{root}/shards/0/points/count", {"filter": raw}),
    ]


def changed(root):
    """Every kind of change."""
    p = f"{root}/points"
    raw = must(value("raw", 77))
    new = {"id": 1, "vector": {"a": [1, 1]}}
    many = {"id": 1, "vector": {"many": [[1, 2.5]] * 3}}
    words = {"id": 1, "vector": {"words": {"indices": [1, 2, 3], "values": [1, 2, 3]}}}
    wrong = {"id": 1, "vector": {"none": [1, 1]}}
    return [
        ("PUT", f"{p}{W}", {"points": [new] * 2}),
        ("PUT", f"{p}{W}", {"points": [new] * 3}),
        ("PUT", f"{p}{W}", {"points": [wrong] * 3}),
        ("PUT", f"{p}{W}", {"points": [many, words]}),
        ("PUT", f"{p}{W}", {"points": [words]}),
        ("PUT", f"{p}{W}", {"points": [{"id": 1, "vector": {"words": {"indices": [1, 2], "values": [1, 2]}}}], "update_filter": raw}),
        ("PUT", f"{p}{W}", {"batch": {"ids": [1, 2, 3], "vectors": {"a": [[1, 1]] * 3}}}),
        ("PUT", f"{p}{W}", {"batch": {"ids": [1], "vectors": {"many": [[[1, 2.5]] * 3]}}}),
        ("PUT", f"{p}{W}", {"batch": {"ids": [1], "vectors": {"words": [{"indices": [1, 2, 3], "values": [1, 2, 3]}]}}}),
        ("PUT", f"{p}?timeout=6", {"points": [new]}),
        ("PUT", f"{p}/vectors{W}", {"points": [new] * 3}),
        ("PUT", f"{p}/vectors{W}", {"points": [many]}),
        ("PUT", f"{p}/vectors{W}", {"points": [words]}),
        ("PUT", f"{p}/vectors{W}", {"points": [new], "update_filter": raw}),
        ("POST", f"{p}/vectors/delete{W}", {"filter": raw, "vector": ["a"]}),
        ("POST", f"{p}/vectors/delete{W}", {"points": [1], "vector": ["many"]}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": raw}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "points": [1], "filter": raw}),
        ("PUT", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": raw}),
        ("POST", f"{p}/payload/delete{W}", {"keys": ["new"], "filter": raw}),
        ("POST", f"{p}/payload/clear{W}", {"filter": raw}),
        ("POST", f"{p}/delete{W}", {"filter": raw}),
        ("POST", f"{p}/delete{W}", {"filter": must(value("city", "nowhere"))}),
        ("POST", f"{p}/delete{W}", {"points": [99]}),
        ("POST", f"{p}/batch{W}", {"operations": [{"upsert": {"points": [new]}}, {"upsert": {"points": [new] * 3}}]}),
        ("POST", f"{p}/batch{W}", {"operations": [{"delete": {"points": [99]}}, {"delete": {"filter": raw}}]}),
        ("POST", f"{p}/batch{W}", {"operations": [{"set_payload": {"payload": {"q": 1}, "filter": raw}}]}),
        ("POST", f"{p}/batch{W}", {"operations": [{"clear_payload": {"filter": raw}}, {"delete_vectors": {"filter": raw, "vector": ["a"]}}]}),
        ("POST", f"{p}/batch{W}", {"operations": [{"delete": {"points": [99]}}] * 3}),
        ("POST", f"{p}/batch?timeout=6", {"operations": [{"delete": {"points": [99]}}]}),
        ("PUT", f"{root}/index{W}", {"field_name": "city", "field_schema": "keyword"}),
        ("PUT", f"{root}/index{W}", {"field_name": "city", "field_schema": "text"}),
        ("PUT", f"{root}/index{W}", {"field_name": "more", "field_schema": "keyword"}),
        ("PUT", f"{root}/index{W}&timeout=6", {"field_name": "more", "field_schema": "keyword"}),
        ("PUT", f"{root}/index{W}", {"field_name": "x"}),
        ("DELETE", f"{root}/index/more{W}", None),
        ("DELETE", f"{root}/index/more{W}&timeout=6", None),
        ("PUT", f"{root}/vectors/extra{W}", {"dense": {"size": 2, "distance": "Dot"}}),
        ("PUT", f"{root}/vectors/extra{W}&timeout=6", {"dense": {"size": 2, "distance": "Dot"}}),
        ("DELETE", f"{root}/vectors/extra{W}", None),
    ]


CONFIGS = {
    "off": {"enabled": False, "max_query_limit": 1, "unindexed_filtering_retrieve": False, "unindexed_filtering_update": False, "max_points_count": 1, "read_rate_limit": 1, "write_rate_limit": 1},
    "limit": {"max_query_limit": 3, "max_timeout": 5},
    "index": {"unindexed_filtering_retrieve": False, "unindexed_filtering_update": False},
    "allowed": {"unindexed_filtering_retrieve": True, "unindexed_filtering_update": True, "search_allow_exact": True, "require_tenant_filter": False},
    "exact": {"search_allow_exact": False, "search_max_hnsw_ef": 100, "search_max_oversampling": 2.0},
    "tenant": {"require_tenant_filter": True},
    "batch": {"upsert_max_batchsize": 2, "search_max_batchsize": 2},
    "sizes": {"filter_max_conditions": 3, "condition_max_size": 2},
    "vectors": {"multivector_config": {"many": {"max_vectors": 2}, "other": {}}, "sparse_config": {"words": {"max_length": 2}}},
    "indexes": {"max_payload_index_count": len(INDEXES)},
    "no_index": {"max_payload_index_count": 0},
    "all": {"max_query_limit": 3, "max_timeout": 5, "unindexed_filtering_retrieve": False, "unindexed_filtering_update": False, "search_allow_exact": False, "require_tenant_filter": True,
            "upsert_max_batchsize": 2, "search_max_batchsize": 2, "filter_max_conditions": 1, "condition_max_size": 1, "max_payload_index_count": 3, "search_max_hnsw_ef": 100, "search_max_oversampling": 2.0,
            "multivector_config": {"many": {"max_vectors": 2}}, "sparse_config": {"words": {"max_length": 2}}},
}


def under(name, config, **more):
    """A collection with this strict mode, and all kinds of requests to it."""
    root = f"/collections/{name}"
    return [*collection(name, config, **more), *asked(root), *changed(root), ("DELETE", root, None)]


def filtered(name, config):
    root = f"/collections/{name}"
    return [
        *collection(name, config),
        *[("POST", f"{root}/points/count", {"filter": f}) for f in FILTERS],
        *[("POST", f"{root}/points/delete{W}", {"filter": {"must": [{"has_id": [99]}, f]}}) for f in FILTERS[:60:3]],
        ("DELETE", root, None),
    ]


def without_graphs(name, hnsw, a=None, many=None, indexes=()):
    """Searches that have to look at all points, as there's no index for the vectors."""
    root = f"/collections/{name}"
    vectors = {"a": {"size": 2, "distance": "Dot", "hnsw_config": a}, "many": {"size": 2, "distance": "Dot", "multivector_config": {"comparator": "max_sim"}, "hnsw_config": many}}
    return [
        *collection(name, {"search_allow_exact": False}, list(indexes), vectors=vectors, hnsw_config=hnsw),
        *asked(root)[:45],
        ("POST", f"{root}/points/query", {**NEAR, "filter": must(value("tenant", "t1"))}),
        ("POST", f"{root}/points/query", {**NEAR, "filter": must(value("city", "Rome"))}),
        ("POST", f"{root}/points/query", {**NEAR, "filter": {"should": [value("tenant", "t1")]}}),
        ("POST", f"{root}/points/query", {**NEAR, "filter": must(must(value("tenant", "t1")))}),
        ("POST", f"{root}/points/query", {**NEAR, "filter": must({"is_empty": {"key": "tenant"}})}),
        ("POST", f"{root}/points/query", {"query": {"recommend": {"positive": [1]}}, "using": "many", "filter": must(field("tenant", match={"except": ["t1"]}))}),
        ("POST", f"{root}/points/query", {"query": {"nearest": [1, 2], "mmr": {}}, "using": "a"}),
        ("POST", f"{root}/points/query", {"query": {"context": []}, "using": "a"}),
        ("POST", f"{root}/points/query", {"query": {"discover": {"target": 1, "context": []}}, "using": "a"}),
        ("DELETE", root, None),
    ]


def unnamed():
    """The vector without a name isn't mentioned in the message."""
    root = "/collections/unnamed"
    return [
        ("PUT", root, {"vectors": {"size": 2, "distance": "Dot"}, "hnsw_config": {"m": 0}, "strict_mode_config": {"enabled": True, "search_allow_exact": False, "multivector_config": {"": {"max_vectors": 1}}}}),
        ("PUT", f"{root}/points{W}", {"points": [{"id": 1, "vector": [1, 2]}]}),
        ("PUT", f"{root}/points{W}", {"points": [{"id": 1, "vector": [[1, 2.5], [3, 4]]}]}),
        ("PUT", f"{root}/points{W}", {"batch": {"ids": [1], "vectors": [[[1, 2.5], [3, 4]]]}}),
        ("PUT", f"{root}/points/vectors{W}", {"points": [{"id": 1, "vector": [[1, 2.5], [3, 4]]}]}),
        ("POST", f"{root}/points/query", {"query": [1, 2]}),
        ("POST", f"{root}/points/query", {"prefetch": {"query": [1, 2]}, "query": [1, 2]}),
        ("POST", f"{root}/points/search", {"vector": [1, 2], "limit": 1}),
        ("DELETE", root, None),
    ]


def rate_limited():
    """Requests until no more are allowed for a while."""
    root, p = "/collections/rate", "/collections/rate/points"
    both = must(value("city", "Rome"), value("raw", 1))

    def renew(**limits):
        return ("PATCH", root, {"strict_mode_config": {"enabled": True, **limits}})

    return [
        *collection("rate", {"read_rate_limit": 3, "write_rate_limit": 4}),
        ("POST", f"{p}/count", {"filter": both}),
        ("POST", f"{p}/count", {"filter": both}),
        ("POST", f"{p}/count", {"filter": must(*[value("raw", 1)] * 3)}),
        ("GET", root, None),
        ("GET", "/collections/rate/cluster", None),
        renew(read_rate_limit=3),
        ("POST", f"{p}", {"ids": [1, 2], "with_payload": False}),
        ("POST", f"{p}", {"ids": [1, 2], "with_payload": False}),
        ("POST", f"{p}", {"ids": [1, 2, 3, 4], "with_payload": False}),
        ("GET", f"{p}/1", None),
        ("GET", f"{p}/1", None),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query/batch", {"searches": [{**NEAR, "filter": both}, {**NEAR}, {"limit": 1}]}),
        ("POST", f"{p}/query/batch", {"searches": [{**NEAR, "filter": both}, {**NEAR}, {"limit": 1, "filter": both}]}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query", {"prefetch": [{**NEAR, "filter": both}, {"query": {"sample": "random"}}], "query": {"order_by": "count"}}),
        ("POST", f"{p}/query", {**NEAR}),
        ("POST", f"{p}/query", {**NEAR}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query", {"query": [[1, 2.5], [3, 4], [5, 6]], "using": "many"}),
        ("POST", f"{p}/query", {"query": [[1, 2.5], [3, 4], [5, 6]], "using": "many"}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query", {"query": {"recommend": {"positive": [[1, 2], [3, 4]], "negative": [[5, 6]], "strategy": "best_score"}}, "using": "a"}),
        ("POST", f"{p}/query", {"query": {"recommend": {"positive": [[1, 2], [3, 4]], "negative": [[5, 6]], "strategy": "sum_scores"}}, "using": "a"}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query", {"query": {"recommend": {"positive": [[1, 2], [3, 4]], "negative": [[5, 6]]}}, "using": "a"}),
        ("POST", f"{p}/query", {"query": {"discover": {"target": [1, 2], "context": [{"positive": [3, 4], "negative": [5, 6]}]}}, "using": "a"}),
        ("POST", f"{p}/query", {"query": {"context": [{"positive": [3, 4], "negative": [5, 6]}]}, "using": "a"}),
        renew(read_rate_limit=5),
        ("POST", f"{root}/facet", {"key": "city", "filter": both}),
        ("POST", f"{root}/facet", {"key": "city", "filter": both}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/scroll", {"with_payload": False, "filter": both}),
        ("POST", f"{p}/scroll", {"with_payload": False, "filter": both}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "filter": both}),
        ("POST", f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "filter": both}),
        renew(read_rate_limit=5),
        ("POST", f"{p}/query", {"query": {"text": "red"}, "using": "text", "filter": both}),
        ("POST", f"{p}/query", {"query": {"text": "red"}, "using": "text", "filter": both}),
        renew(read_rate_limit=3),
        ("POST", f"{p}/query", {"query": 1, "using": "a"}),
        ("POST", f"{p}/query", {"query": 1, "using": "a"}),
        renew(read_rate_limit=4),
        ("POST", f"{p}/recommend", {"positive": [1, 2], "using": "a", "limit": 1}),
        renew(read_rate_limit=3),
        ("POST", f"{p}/recommend", {"positive": [1, 2], "using": "a", "limit": 1}),
        renew(read_rate_limit=5),
        ("PUT", f"{p}{W}", {"points": POINTS[:2]}),
        ("PUT", f"{p}{W}", {"points": POINTS[:3]}),
        ("PUT", f"{p}{W}", {"points": POINTS[:5]}),
        ("PUT", f"{root}/index{W}", {"field_name": "city", "field_schema": "keyword"}),
        ("PUT", f"{root}/index{W}", {"field_name": "another", "field_schema": "keyword"}),
        ("POST", f"{p}/delete{W}", {"points": [99]}),
        ("POST", f"{p}/delete{W}", {"points": [99]}),
        renew(write_rate_limit=4),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": must(value("city", "Rome"))}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": must(value("city", "Rome"))}),
        renew(write_rate_limit=4),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": must(value("city", "nowhere"))}),
        ("POST", f"{p}/batch{W}", {"operations": [{"upsert": {"points": POINTS[:2]}}, {"delete": {"points": [97, 98]}}]}),
        ("POST", f"{p}/batch?wait=false", {"operations": [{"upsert": {"points": POINTS[:2]}}]}),
        renew(write_rate_limit=10),
        ("PATCH", root, {"strict_mode_config": {"enabled": False}}),
        ("GET", root, None),
        *[("POST", f"{p}/count", {"filter": both})] * 4,
        ("DELETE", root, None),
    ]


# So many tokens there are. Asking for as many points, or deleting as many, tells how many are left.
# With more of them too many would come back while a request is carried out.
TOKENS = 20


def costs():
    """What every kind of request costs."""
    root, p, other = "/collections/costs", "/collections/costs/points", "/collections/cost_lookup"
    both = must(value("city", "Rome"), value("raw", 1))
    deep = {"must": [must(value("city", "Rome"), value("raw", 1))], "should": [value("city", "Rome"), {"nested": {"key": "offers", "filter": both}}], "must_not": [{"has_id": [1, 2, 3]}],
            "min_should": {"conditions": [value("raw", 1), value("raw", 2)], "min_count": 1}}
    lookup = {"lookup_from": {"collection": "cost_lookup", "vector": "a"}}
    reads = [
        (f"{p}/count", {}),
        (f"{p}/count", {"filter": {}}),
        (f"{p}/count", {"filter": deep}),
        (f"{p}/count", {"exact": False, "filter": must(value("city", "Rome"))}),
        (f"{p}/scroll", {"limit": 2}),
        (f"{p}/scroll", {"limit": 2, "filter": deep}),
        (f"{p}/scroll", {"limit": 2, "order_by": "count", "filter": both}),
        (f"{p}/scroll", {"limit": 0}),
        (f"{p}", {"ids": []}),
        (f"{p}", {"ids": [1, 1, 99]}),
        (f"{root}/facet", {"key": "city", "filter": deep}),
        (f"{root}/facet", {"key": "raw"}),
        (f"{p}/query", {}),
        (f"{p}/query", {"limit": 0}),
        (f"{p}/query", {**NEAR, "limit": 0}),
        (f"{p}/query", {**NEAR, "filter": deep}),
        (f"{p}/query", {**NEAR, "filter": deep, "offset": 2, "with_payload": True, "with_vector": True}),
        (f"{p}/query", {"query": [1, 2], "using": "none"}),
        (f"{p}/query", {"query": {"order_by": "count"}, "filter": both}),
        (f"{p}/query", {"query": {"order_by": "raw"}, "filter": both}),
        (f"{p}/query", {"query": {"sample": "random"}, "filter": both}),
        (f"{p}/query", {"query": {"text": "red green"}, "using": "text", "filter": both}),
        (f"{p}/query", {"query": {"indices": [1], "values": [1]}, "using": "words"}),
        (f"{p}/query", {"query": {"indices": list(range(64)), "values": [1] * 64}, "using": "words"}),
        (f"{p}/query", {"query": {"indices": list(range(65)), "values": [1] * 65}, "using": "words", "filter": both}),
        (f"{p}/query", {"query": {"indices": [], "values": []}, "using": "words"}),
        (f"{p}/query", {"query": [[1, 2.5], [3, 4], [5, 6]], "using": "many", "filter": both}),
        (f"{p}/query", {"query": 1, "using": "many"}),
        (f"{p}/query", {"query": {"nearest": [1, 2], "mmr": {"candidates_limit": 5}}, "using": "a"}),
        (f"{p}/query", {"query": {"nearest": 1, "mmr": {}}, "using": "a", "filter": both}),
        (f"{p}/query", {"query": {"recommend": {"positive": [1, 2], "negative": [3]}}, "using": "a"}),
        (f"{p}/query", {"query": {"recommend": {"positive": [1, 2], "negative": [3], "strategy": "best_score"}}, "using": "a", "filter": both}),
        (f"{p}/query", {"query": {"recommend": {"positive": [1, 2], "strategy": "sum_scores"}}, "using": "many"}),
        (f"{p}/query", {"query": {"recommend": {"positive": [1, 99]}}, "using": "a"}),
        (f"{p}/query", {"query": {"recommend": {"positive": [1, 2]}}, "using": "a", **lookup}),
        (f"{p}/query", {"query": {"discover": {"target": 1, "context": [{"positive": 2, "negative": 3}, {"positive": 1, "negative": [5, 6]}]}}, "using": "a"}),
        (f"{p}/query", {"query": {"context": [{"positive": 2, "negative": 3}]}, "using": "a", "filter": both}),
        (f"{p}/query", {"query": {"relevance_feedback": {"target": 1, "feedback": [{"example": 2, "score": 0.5}, {"example": [3, 4], "score": 0.1}], "strategy": {"naive": {"a": 1, "b": 1, "c": 1}}}}, "using": "a"}),
        (f"{p}/query", {"prefetch": [{**NEAR, "filter": both}, {"query": {"sample": "random"}}], "query": {"order_by": "count"}}),
        (f"{p}/query", {"prefetch": [{**NEAR, "filter": both}, {"query": {"sample": "random"}}], "query": {"order_by": "count"}, "filter": both}),
        (f"{p}/query", {"prefetch": {"prefetch": [{**NEAR}, {**NEAR, "filter": both}], **NEAR, "filter": both}, **NEAR, "filter": both}),
        (f"{p}/query", {"prefetch": {**NEAR}, "query": {"formula": {"sum": ["$score", "price", value("raw", 1)]}}}),
        (f"{p}/query", {"prefetch": {**NEAR}, "query": [[1, 2.5], [3, 4]], "using": "many"}),
        (f"{p}/query/batch", {"searches": []}),
        (f"{p}/query/batch", {"searches": [{**NEAR}, {**NEAR, "filter": both}, {"limit": 1}, {"query": 1, "using": "a"}]}),
        (f"{p}/query/batch", {"searches": [{"query": 1, "using": "a"}, {"query": 2, "using": "a"}, {"query": 1, "using": "many"}]}),
        (f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "filter": both}),
        (f"{p}/search", {"vector": {"name": "words", "vector": {"indices": list(range(70)), "values": [1] * 70}}, "limit": 3}),
        (f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 3, "with_payload": True}),
        (f"{p}/search", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 0}),
        (f"{p}/search/batch", {"searches": [{"vector": {"name": "a", "vector": [1, 2]}, "limit": 3}] * 3}),
        (f"{p}/recommend", {"positive": [1, 2], "negative": [3], "using": "a", "limit": 3}),
        (f"{p}/recommend", {"positive": [1, 2], "negative": [3], "using": "a", "limit": 3, "strategy": "best_score", "filter": both}),
        (f"{p}/recommend", {"positive": [1, 99], "using": "a", "limit": 3}),
        (f"{p}/recommend", {"positive": [1, 2], "using": "a", "limit": 3, **lookup}),
        (f"{p}/recommend/batch", {"searches": [{"positive": [1, 2], "using": "a", "limit": 3}, {"positive": [1], "using": "a", "limit": 1, "filter": both}]}),
        (f"{p}/discover", {"target": 1, "context": [{"positive": 2, "negative": 3}], "using": "a", "limit": 3}),
        (f"{p}/discover", {"context": [{"positive": 2, "negative": 3}], "using": "a", "limit": 3, "filter": both}),
        (f"{p}/search/matrix/pairs", {"using": "a", "sample": 4, "limit": 2}),
        (f"{p}/search/matrix/pairs", {"using": "a", "sample": 3, "limit": 2, "filter": both}),
        (f"{p}/search/matrix/offsets", {"using": "a", "sample": 50, "limit": 2, "filter": must(value("city", "Rome"))}),
        (f"{p}/search/matrix/offsets", {"using": "a", "sample": 2, "limit": 2, "filter": must(value("city", "nowhere"))}),
        (f"{p}/query/groups", {**NEAR, "group_by": "city", "limit": 2, "group_size": 1}),
        (f"{p}/query/groups", {**NEAR, "group_by": "city", "limit": 2, "group_size": 3, "filter": both}),
        (f"{p}/query/groups", {**NEAR, "group_by": "city", "limit": 1, "group_size": 1, "with_payload": True}),
        (f"{p}/query/groups", {"query": 1, "using": "a", "group_by": "raw", "limit": 3, "group_size": 1}),
        (f"{p}/query/groups", {**NEAR, "group_by": "tenant", "limit": 3, "group_size": 2, "with_lookup": "cost_lookup"}),
        (f"{p}/query/groups", {**NEAR, "group_by": "nothing", "limit": 3, "group_size": 2}),
        (f"{p}/search/groups", {"vector": {"name": "a", "vector": [1, 2]}, "limit": 2, "group_size": 1, "group_by": "city"}),
        (f"{p}/recommend/groups", {"positive": [1, 2], "using": "a", "limit": 2, "group_size": 1, "group_by": "city"}),
        (f"{root}/shards/0/points", {"ids": [1, 2, 3]}),
        (f"{root}/shards/0/points/scroll", {"filter": both}),
        (f"{root}/shards/0/points/count", {"filter": both}),
    ]
    writes = [
        ("PUT", f"{p}{W}", {"points": POINTS[:2]}),
        ("PUT", f"{p}{W}", {"points": [POINTS[0]] * 3}),
        ("PUT", f"{p}{W}", {"points": []}),
        ("PUT", f"{p}{W}", {"points": [{"id": 1, "vector": {"none": [1]}}, {"id": 2, "vector": {"none": [1, 2]}}]}),
        ("PUT", f"{p}{W}", {"points": [{"id": 1, "vector": {"a": [1, 2, 3]}}]}),
        ("PUT", f"{p}{W}", {"batch": {"ids": [1, 2, 3], "vectors": {"a": [[1, 1]] * 3}}}),
        ("PUT", f"{p}{W}", {"points": POINTS[:3], "update_filter": value_filter("city", "nowhere")}),
        ("PUT", f"{p}/vectors{W}", {"points": [{"id": 1, "vector": {"a": [1, 1]}}, {"id": 99, "vector": {"a": [1, 1]}}]}),
        ("POST", f"{p}/vectors/delete{W}", {"points": [1, 2, 97], "vector": ["words"]}),
        ("POST", f"{p}/vectors/delete{W}", {"points": [1, 2, 97], "filter": value_filter("city", "Rome"), "vector": ["words"]}),
        ("POST", f"{p}/vectors/delete{W}", {"points": [1, 2, 97], "vector": ["none"]}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "points": [1, 2], "filter": value_filter("city", "Rome")}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "filter": value_filter("city", "Rome")}),
        ("POST", f"{p}/payload{W}", {"payload": {"new": 1}, "points": [99]}),
        ("PUT", f"{p}/payload{W}", {"payload": {"city": "Rome"}, "filter": value_filter("city", "nowhere")}),
        ("POST", f"{p}/payload/delete{W}", {"keys": ["new"], "points": [1, 2, 3]}),
        ("POST", f"{p}/payload/clear{W}", {"points": [99, 98]}),
        ("POST", f"{p}/delete{W}", {"points": [99, 98, 99]}),
        ("POST", f"{p}/delete{W}", {"filter": value_filter("city", "nowhere")}),
        ("POST", f"{p}/batch{W}", {"operations": [{"delete": {"points": [99, 98]}}, {"upsert": {"points": POINTS[:3]}}, {"set_payload": {"payload": {"new": 1}, "points": [1]}}]}),
        ("PUT", f"{root}/index{W}", {"field_name": "new", "field_schema": "keyword"}),
        ("DELETE", f"{root}/index/new{W}", None),
        ("PUT", f"{root}/vectors/extra{W}", {"dense": {"size": 2, "distance": "Dot"}}),
        ("DELETE", f"{root}/vectors/extra{W}", None),
    ]
    renew = ("PATCH", root, {"strict_mode_config": {"enabled": True, "read_rate_limit": TOKENS, "write_rate_limit": TOKENS}})
    left = ("POST", p, {"ids": list(range(100, 100 + TOKENS)), "with_payload": False})
    room = ("POST", f"{p}/delete{W}", {"points": list(range(100, 100 + TOKENS))})
    return [
        *collection("cost_lookup", {"read_rate_limit": TOKENS, "write_rate_limit": TOKENS}),
        *collection("costs", {"read_rate_limit": TOKENS, "write_rate_limit": TOKENS}),
        *[q for path, body in reads for q in [renew, ("POST", path, body), left]],
        *[q for path, body in reads if "cost_lookup" in str(body) for q in [("PATCH", other, renew[2]), ("POST", path, body), ("POST", f"{other}/points", left[2])]],
        *[q for change in writes for q in [renew, change, room]],
        ("DELETE", root, None),
        ("DELETE", other, None),
    ]


def value_filter(key, x):
    return must(value(key, x))


REQUESTS = [
    ("POST", "/collections/nowhere/points/count", {}),
    *[q for name, config in CONFIGS.items() for q in under(name, config)],
    *under("all_bare", CONFIGS["all"], indexes=[]),
    *filtered("filters", {"unindexed_filtering_retrieve": False, "unindexed_filtering_update": False}),
    *filtered("filter_sizes", {"filter_max_conditions": 2, "condition_max_size": 3}),
    *filtered("filter_any", {}),
    *filtered("filter_tenant", {"require_tenant_filter": True}),
    *without_graphs("graphs", None),
    *without_graphs("no_graphs", {"m": 0}, indexes=INDEXES),
    *without_graphs("no_graph_a", None, a={"m": 0}, many={"m": 0, "payload_m": 0}, indexes=INDEXES),
    *without_graphs("part_graphs", {"m": 0, "payload_m": 4}, many={"m": 16}, indexes=INDEXES),
    *without_graphs("no_part_graphs", {"m": 0, "payload_m": 0}, a={"payload_m": 8}, indexes=INDEXES),
    *unnamed(),
    *rate_limited(),
    *costs(),
]

MEANT = {
    place: "Of two fields that both lack an index, Qdrant tells one by chance. BloodDB tells the first one."
    for place, (_, path, body) in enumerate(REQUESTS)
    if path.startswith("/collections/all_bare/") and "gauss_decay" in str(body)
}
