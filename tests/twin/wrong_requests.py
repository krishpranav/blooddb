"""Requests that are refused, one way or another, before anything is done."""

C = "/collections/t"
QUERY, SCROLL, POINTS = f"{C}/points/query", f"{C}/points/scroll", f"{C}/points"
V = [0.1, 0.2, 0.3, 0.4]

BASE = [
    ("PUT", C, {"vectors": {"": {"size": 4, "distance": "Dot"}, "m": {"size": 2, "distance": "Cosine", "multivector_config": {"comparator": "max_sim"}}}, "sparse_vectors": {"s": {}}}),
    ("PUT", f"{POINTS}?wait=true", {"points": [{"id": 1, "vector": {"": V, "m": [[1, 0]], "s": {"indices": [1], "values": [1]}}, "payload": {"a": 1}}, {"id": 2, "vector": {"": V}}]}),
]

BROKEN_JSON = [
    ("POST", QUERY, text)
    for text in ["", "{", "[]", "5", "null", '{"limit":}', '{"limit":1,}', '{"limit":1}x', '{"limit":"a"}', '{"limit":-1}', '{"limit":1.5}', '{"limit":1,"limit":2}',
                 '{"score_threshold":"x"}', '{"with_payload":5}', '{"with_vector":5}', '{"query":{"nope":1}}', '{"query":true}', '{"query":{"nearest":{"a":1}}}',
                 '{"filter":5}', '{"filter":{"nope":1}}', '{"filter":{"must":5}}', '{"filter":{"must":{"key":5}}}', '{"filter":{"must":{"key":"a","match":5}}}',
                 '{"filter":{"must":[{"key":"a","match":{"value":1.5}}]}}', '{"filter":{"must":[{"key":"a[","match":{"value":1}}]}}', '{"filter":{"must":[{"nope":1}]}}',
                 '{"filter":{"must":[{"key":"a","range":{"gt":"x"}}]}}', '{"filter":{"must":[{"key":"a","range":{"gt":true}}]}}', '{"filter":{"must":[{"key":"a","range":5}]}}',
                 '{"filter":{"must":[{"match":{"value":1}}]}}', '{"filter":{"must":[{"key":"a","is_null":5}]}}', '{"filter":{"must":[{"key":"a","values_count":{"gt":-1}}]}}',
                 '{"filter":{"must":[{"key":"a","geo_radius":{"center":{"lon":200,"lat":0},"radius":1}}]}}', '{"filter":{"must":[{"key":"a","geo_radius":{"center":{"lon":0},"radius":1}}]}}',
                 '{"filter":{"must":[{"key":"a","geo_polygon":{"exterior":{"points":[{"lon":0,"lat":0}]}}}]}}', '{"filter":{"must":[{"has_id":["x"]}]}}', '{"filter":{"must":[{"has_id":5}]}}',
                 '{"filter":{"must":[{"slice":{"total":0,"index":0}}]}}', '{"filter":{"min_should":{"conditions":[]}}}', '{"filter":{"min_should":{"conditions":{},"min_count":1}}}',
                 '{"prefetch":5}', '{"prefetch":{"limit":"x"}}', '{"prefetch":[{"limit":"x"}]}', '{"params":{"hnsw_ef":"x"}}', '{"params":{"exact":1}}', '{"params":{"quantization":{"ignore":1}}}',
                 '{"using":5}', '{"lookup_from":{"vector":"x"}}', '{"shard_key":true}', '{"shard_key":{"target":1}}', '{"shard_key":["a",true]}', '{"with_payload":{"include":["a"],"exclude":["b"]}}',
                 '{"with_payload":["a["]}', '{"query":{"order_by":{"key":"a","direction":"up"}}}', '{"query":{"text":{"nope":1}}}']
]

BROKEN_POINTS = [
    ("PUT", POINTS, text)
    for text in ["{}", "[]", '{"points":5}', '{"points":[{}]}', '{"points":[{"id":1}]}', '{"points":[{"id":-1,"vector":[1]}]}', '{"points":[{"id":1.5,"vector":[1]}]}', '{"points":[{"id":"x","vector":[1]}]}',
                 '{"points":[{"id":null,"vector":[1]}]}', '{"points":[{"id":[1],"vector":[1]}]}', '{"points":[{"id":{"a":1},"vector":[1]}]}', '{"points":[{"id":true,"vector":[1]}]}',
                 '{"points":[{"id":1,"vector":5}]}', '{"points":[{"id":1,"vector":["a"]}]}', '{"points":[{"id":1,"vector":[1,2,3,4],"payload":5}]}', '{"points":[{"id":1,"vector":[1,2,3,4],"payload":[]}]}',
                 '{"batch":5}', '{"batch":{"ids":[1]}}', '{"batch":{"ids":[1],"vectors":5}}', '{"points":[{"id":1,"vector":[1,2,3,4]}],"update_mode":"x"}', '{"points":[{"id":1,"vectors":[1,2,3]}]}']
] + [
    ("POST", f"{POINTS}/delete", text) for text in ["{}", '{"points":5}', '{"points":["x"]}', '{"filter":5}', '{"filter":{"must":[{"nope":1}]}}']
] + [
    ("POST", f"{POINTS}/payload", text) for text in ["{}", '{"payload":{}}', '{"payload":5,"points":[1]}', '{"payload":{},"points":[1],"key":"a["}', '{"payload":null,"points":[1]}']
] + [
    ("POST", f"{POINTS}/payload/delete", text) for text in ["{}", '{"keys":[]}', '{"keys":["a["],"points":[1]}']
] + [
    ("POST", f"{POINTS}/batch", text) for text in ["{}", '{"operations":[{}]}', '{"operations":[{"upsert":{}}]}', '{"operations":[{"delete":{"points":["x"]}}]}']
] + [("POST", POINTS, text) for text in ["{}", '{"ids":[1,"x"]}', '{"ids":5}']]

NOT_ALLOWED = [
    ("POST", QUERY, body)
    for body in [
        {"limit": 0}, {"query": V, "limit": 0}, {"query": V, "params": {"hnsw_ef": 0}}, {"query": V, "params": {"quantization": {"oversampling": 0.5}}}, {"query": V, "params": {"exact": True, "max_sparse_dims": 5}},
        {"query": V, "params": {"max_sparse_dims": 0}}, {"query": V, "params": {"acorn": {"enable": True, "max_selectivity": 1.5}}},
        {"prefetch": {"query": V, "limit": 0}, "query": V}, {"prefetch": [{"query": V}, {"query": V, "limit": 0}], "query": V}, {"prefetch": [{"prefetch": [{"limit": 0}]}], "query": V},
        {"filter": {"must": [{"key": "a"}]}}, {"filter": {"must": [{"key": "a", "match": {"value": 1}}, {"key": "a"}]}}, {"filter": {"must": {"key": "a"}}}, {"filter": {"should": {"must_not": [{"key": "a"}]}}},
        {"filter": {"must": [{"nested": {"key": "a", "filter": {"must": [{"key": "a"}]}}}]}}, {"filter": {"min_should": {"conditions": [], "min_count": 0}}}, {"filter": {"min_should": {"conditions": [{"key": "a"}], "min_count": 1}}},
        {"filter": {"must": [{"slice": {"total": 2, "index": 2}}]}},
        {"query": {"nearest": V, "mmr": {"diversity": 1.5}}}, {"query": {"nearest": V, "mmr": {"candidates_limit": 16385}}}, {"query": {"nearest": {"indices": [1, 2], "values": [1]}}}, {"query": {"indices": [1, 1], "values": [1, 2]}},
        {"query": {"indices": [1, 2], "values": [1]}}, {"query": []}, {"query": [[]]}, {"query": [[1, 2], [1]]}, {"query": [[1, 2], []]}, {"query": {"text": "a", "model": ""}}, {"query": {"image": "a", "model": ""}}, {"query": {"object": 1, "model": ""}},
        {"query": {"recommend": {}}}, {"query": {"recommend": {"positive": []}}}, {"query": {"recommend": {"positive": [1, [[1, 2], [1]]]}}}, {"query": {"recommend": {"positive": [{"text": "a", "model": ""}]}}},
        {"query": {"discover": {"target": [[1, 2], [1]], "context": []}}}, {"query": {"discover": {"target": 1, "context": [{"positive": 1, "negative": [[1, 2], [1]]}]}}},
        {"query": {"context": {"positive": 1, "negative": [[1, 2], [1]]}}}, {"query": {"context": [{"positive": 1, "negative": 2}, {"positive": 1, "negative": {"indices": [1, 1], "values": [1, 2]}}]}},
        {"query": {"rrf": {"k": 0}}, "prefetch": {"query": V}}, {"query": {"relevance_feedback": {"target": V, "feedback": [], "strategy": {"naive": {"a": 1, "b": 1, "c": 1}}}}},
        {"query": {"relevance_feedback": {"target": V, "feedback": [{"example": V, "score": 1}] * 101, "strategy": {"naive": {"a": 1, "b": 1, "c": 1}}}}},
        {"query": {"relevance_feedback": {"target": V, "feedback": [{"example": V, "score": 1}], "strategy": {"naive": {"a": 1, "b": -1, "c": 1}}}}},
        {"query": {"relevance_feedback": {"target": V, "feedback": [{"example": [[]], "score": 1}], "strategy": {"naive": {"a": 1, "b": 1, "c": 1}}}}},
        {"query": {"formula": {"mult": [1, {"key": "a"}]}}, "prefetch": {"query": V}}, {"query": {"formula": {"pow": {"base": {"key": "a"}, "exponent": 1}}}, "prefetch": {"query": V}},
        {"query": {"formula": "$score", "defaults": {"$nope": 1}}, "prefetch": {"query": V}}, {"query": {"formula": "$score", "defaults": {"$score": "x"}}, "prefetch": {"query": V}},
        {"query": {"formula": {"exp_decay": {"x": {"key": "a"}, "target": {"key": "a"}}}}, "prefetch": {"query": V}},
        {"query": {"text": {"query": "a", "scoring": {"bm25": {"k": -1}}}}}, {"query": {"text": {"query": "a", "scoring": {"bm25": {"b": 2}}}}},
    ]
] + [
    ("POST", f"{QUERY}/batch", body) for body in [{"searches": [{"limit": 0}]}, {"searches": [{"query": V}, {"query": V, "limit": 0}]}, {"searches": [{"filter": {"must": [{"key": "a"}]}}]}]
] + [
    ("POST", f"{QUERY}/groups", body)
    for body in [{}, {"group_by": "a", "limit": 0}, {"group_by": "a", "group_size": 0}, {"group_by": "a", "prefetch": {"limit": 0}}, {"group_by": "a["}, {"group_by": "a", "filter": {"must": [{"key": "a"}]}}]
] + [
    ("POST", SCROLL, body) for body in [{"limit": 0}, {"limit": "x"}, {"offset": "x"}, {"filter": {"must": [{"key": "a"}]}}, {"order_by": 5}, {"order_by": {"key": "a", "start_from": True}}]
] + [
    ("POST", f"{POINTS}/count", {"filter": {"must": [{"key": "a"}]}}), ("POST", f"{POINTS}/count", {"exact": 5}),
    ("POST", f"{C}/facet", {}), ("POST", f"{C}/facet", {"key": "a", "limit": 0}), ("POST", f"{C}/facet", {"key": "a", "filter": {"must": [{"key": "a"}]}}),
    ("POST", f"{POINTS}/search/matrix/pairs", {"sample": 1}), ("POST", f"{POINTS}/search/matrix/offsets", {"limit": 0}),
    ("POST", f"{POINTS}/search", {"vector": V, "limit": 0}), ("POST", f"{POINTS}/search", {"vector": V}), ("POST", f"{POINTS}/search", {"vector": V, "top": 0}), ("POST", f"{POINTS}/search/batch", {"searches": [{"vector": V, "limit": 0}]}),
    ("POST", f"{POINTS}/search/groups", {"vector": V, "limit": 0, "group_size": 1, "group_by": "a"}), ("POST", f"{POINTS}/search/groups", {"vector": V, "limit": 1, "group_size": 0, "group_by": "a"}),
    ("POST", f"{POINTS}/recommend", {"positive": [1], "limit": 0}), ("POST", f"{POINTS}/recommend/groups", {"positive": [1], "limit": 0, "group_size": 1, "group_by": "a"}), ("POST", f"{POINTS}/recommend/groups", {"positive": [1], "limit": 1, "group_size": 1}),
    ("POST", f"{POINTS}/recommend", {"positive": [{"indices": [1, 1], "values": [1, 2]}], "limit": 1}), ("POST", f"{POINTS}/discover", {"target": {"indices": [1, 1], "values": [1, 2]}, "limit": 1}),
    ("POST", f"{POINTS}/discover", {"target": 1, "limit": 0}), ("POST", f"{POINTS}/discover", {"target": 1, "context": [{"positive": 1, "negative": {"indices": [1, 1], "values": [1, 2]}}], "limit": 1}),
]

CHANGES = [
    ("PUT", POINTS, body)
    for body in [
        {"points": [{"id": 1, "vector": []}]}, {"points": [{"id": 1, "vector": {"": []}}]}, {"points": [{"id": 1, "vector": {"a": [], "": [1]}}]}, {"points": [{"id": 1, "vector": [[]]}]}, {"points": [{"id": 1, "vector": [[1, 2], [1]]}]},
        {"points": [{"id": 1, "vector": {"s": {"indices": [1, 2], "values": [1]}}}]}, {"points": [{"id": 1, "vector": {"s": {"indices": [1, 1], "values": [1, 2]}}}]}, {"points": [{"id": 1, "vector": V}, {"id": 2, "vector": []}]},
        {"points": [{"id": 1, "vector": {"text": "a", "model": ""}}]}, {"points": [{"id": 1, "vector": {"m": [[1, 2], []]}}]}, {"points": [], "update_filter": {"must": [{"key": "a"}]}},
        {"batch": {"ids": [1, 2], "vectors": [V]}}, {"batch": {"ids": [1], "vectors": [V], "payloads": []}}, {"batch": {"ids": [1], "vectors": [[]]}}, {"batch": {"ids": [1], "vectors": {"": [V, V]}}}, {"batch": {"ids": [1], "vectors": {"": [[]]}}},
        {"batch": {"ids": [1, 2], "vectors": {"": [[], []]}}}, {"batch": {"ids": [1], "vectors": [[[1, 2], [1]]]}},
    ]
] + [
    ("PUT", POINTS, '{"points":[{"id":1,"vector":[1e39,1,1,1]}]}'), ("PUT", POINTS, '{"points":[{"id":1,"vector":{"":[1e39,1,1,1]}}]}'), ("PUT", POINTS, '{"batch":{"ids":[1],"vectors":[[1e39,1,1,1]]}}'),
    ("PUT", f"{POINTS}/vectors", {"points": []}), ("PUT", f"{POINTS}/vectors", {"points": [{"id": 1, "vector": {}}]}), ("PUT", f"{POINTS}/vectors", {"points": [{"id": 1, "vector": []}]}), ("PUT", f"{POINTS}/vectors", {"points": [{"id": 1, "vector": {"s": {"indices": [1, 1], "values": [1, 2]}}}]}),
    ("POST", f"{POINTS}/vectors/delete", {"points": [1], "vector": []}), ("POST", f"{POINTS}/vectors/delete", {"points": [1]}), ("POST", f"{POINTS}/delete", {"filter": {"must": [{"key": "a"}]}}),
    ("POST", f"{POINTS}/payload", {"payload": {}, "filter": {"must": [{"key": "a"}]}}), ("POST", f"{POINTS}/payload/clear", {"filter": {"must": [{"key": "a"}]}}),
    ("POST", f"{POINTS}/batch", {"operations": [{"upsert": {"points": [{"id": 1, "vector": []}]}}]}), ("POST", f"{POINTS}/batch", {"operations": [{"delete": {"points": [1]}}, {"update_vectors": {"points": []}}]}), ("POST", f"{POINTS}/batch", {"operations": [{"delete_vectors": {"points": [1], "vector": []}}]}),
    ("PUT", f"{C}/index", {}), ("PUT", f"{C}/index", {"field_name": "a", "field_schema": "nope"}), ("PUT", f"{C}/index", {"field_name": "a", "field_schema": {"type": "integer", "lookup": False, "range": False}}),
    ("PUT", f"{C}/index", {"field_name": "a", "field_schema": {"type": "text", "min_token_len": 5, "max_token_len": 2}}), ("PUT", f"{C}/index", {"field_name": "a["}), ("PUT", f"{C}/index", {"field_name": "a", "field_schema": {"type": "nope"}}),
    ("PUT", f"{C}/index", {"field_name": "a", "field_schema": {"type": "text", "scoring": 5}}), ("PUT", f"{C}/index", {"field_name": "a", "field_schema": {"type": "integer", "nested": "a[].b[]"}}),
]

NEW = "/collections/n"
VECTORS = {"size": 4, "distance": "Dot"}
COLLECTIONS = [
    ("PUT", NEW, body)
    for body in [
        {"vectors": {"size": 0, "distance": "Dot"}}, {"vectors": {"size": 65537, "distance": "Dot"}}, {"vectors": {"size": -1, "distance": "Dot"}}, {"vectors": {"size": 4, "distance": "dot"}}, {"vectors": {"size": 4}}, {"vectors": 5}, "{", "[]",
        {"vectors": {"a": {"size": 65537, "distance": "Dot"}}}, {"vectors": {"a": VECTORS, "b": {**VECTORS, "hnsw_config": {"ef_construct": 1}}}}, {"vectors": {"a/b": VECTORS}}, {"vectors": {"a" * 201: VECTORS}},
        {"vectors": {**VECTORS, "hnsw_config": {"ef_construct": 3}}}, {"vectors": {**VECTORS, "hnsw_config": {"full_scan_threshold": 9}}}, {"vectors": {**VECTORS, "memory": "pinned"}}, {"vectors": {**VECTORS, "memory": "x"}},
        {"vectors": {**VECTORS, "quantization_config": {"scalar": {"type": "int8", "quantile": 0.2}}}}, {"vectors": {**VECTORS, "quantization_config": {}}}, {"vectors": {**VECTORS, "quantization_config": {"scalar": {"type": "int4"}}}},
        {"vectors": VECTORS, "shard_number": 0}, {"vectors": VECTORS, "replication_factor": 0}, {"vectors": VECTORS, "write_consistency_factor": 0}, {"vectors": VECTORS, "shard_number": "x"},
        {"vectors": VECTORS, "hnsw_config": {"ef_construct": 1}}, {"vectors": VECTORS, "wal_config": {"wal_capacity_mb": 0}}, {"vectors": VECTORS, "payload": {"memory": "pinned"}},
        {"vectors": VECTORS, "optimizers_config": {"deleted_threshold": 2}}, {"vectors": VECTORS, "optimizers_config": {"vacuum_min_vector_number": 1}}, {"vectors": VECTORS, "optimizers_config": {"max_segment_size": 0}}, {"vectors": VECTORS, "optimizers_config": {"max_optimization_threads": "x"}},
        {"vectors": VECTORS, "optimizers_config": {"deleted_threshold": 2, "vacuum_min_vector_number": 100}, "hnsw_config": {"m": 4, "ef_construct": 100}},
        {"vectors": VECTORS, "sparse_vectors": {"s": {"index": {"datatype": "turbo4"}}}}, {"vectors": VECTORS, "sparse_vectors": {"s": {"modifier": "x"}}}, {"vectors": VECTORS, "sparse_vectors": {"": {}}}, {"vectors": {"a": VECTORS}, "sparse_vectors": {"a": {}}},
        {"vectors": VECTORS, "strict_mode_config": {"max_query_limit": 0}}, {"vectors": VECTORS, "strict_mode_config": {"max_resident_memory_percent": 101}}, {"vectors": VECTORS, "strict_mode_config": {"multivector_config": {"a": {"max_vectors": 0}}}}, {"vectors": VECTORS, "strict_mode_config": {"sparse_config": {"a": {"max_length": 0}}}},
        {"vectors": VECTORS, "metadata": 5}, {"vectors": VECTORS, "quantization_config": {"product": {"compression": "x5"}}}, {"vectors": VECTORS, "sharding_method": "x"},
    ]
] + [
    ("PUT", f"/collections/{name}", {"vectors": VECTORS}) for name in ["a%2Fb", "a%3Cb", "%2E", "%2E%2E", "a" * 256, "a%22", "a%3Ab", "a%5Cb", "a%1Fb", "a%2Ab"]
] + [
    ("PATCH", C, body)
    for body in [{"optimizers_config": {"deleted_threshold": 2}}, {"vectors": {"": {"hnsw_config": {"ef_construct": 1}}}}, {"vectors": {"": {"memory": "pinned"}}}, {"params": {"replication_factor": 0}}, {"quantization_config": {"scalar": {"type": "int8", "quantile": 5}}}, {"vectors": 5}, {"hnsw_config": {"ef_construct": 1}}, {"strict_mode_config": {"max_timeout": 0}}]
] + [
    ("POST", "/collections/aliases", body) for body in [{}, {"actions": 5}, {"actions": [{}]}, {"actions": [{"create_alias": {}}]}, {"actions": [{"create_alias": {"collection_name": "t", "alias_name": "a/b"}}]}]
] + [
    ("PUT", f"{C}/shards", {}), ("PUT", f"{C}/shards", {"shard_key": "a", "shards_number": 0}), ("POST", f"{C}/cluster", {}), ("POST", f"{C}/cluster", {"move_shard": {"shard_id": 0, "to_peer_id": 1, "from_peer_id": 1}}),
    ("PUT", f"{C}/snapshots/recover", {}), ("PUT", f"{C}/snapshots/recover", {"location": "x"}), ("PUT", f"{C}/snapshots/recover", {"location": "file:///x", "checksum": "x"}), ("PUT", f"{C}/snapshots/recover", {"location": "file:///x", "checksum": "g" * 64}),
    ("PUT", f"{C}/vectors/x", {}), ("PUT", f"{C}/vectors/x", {"dense": {"size": 0, "distance": "Dot"}}), ("PUT", f"{C}/vectors/x", {"sparse": {"datatype": "turbo4"}}), ("PUT", f"{C}/vectors/a%2Fb", {"dense": VECTORS}),
]

PATHS = [
    ("GET", f"{POINTS}/x", None), ("GET", f"{POINTS}/-1", None), ("GET", f"{POINTS}/1?timeout=0", None), ("GET", f"{POINTS}/1?timeout=x", None), ("GET", f"{POINTS}/1?consistency=0", None), ("GET", f"{POINTS}/1?consistency=x", None),
    ("GET", f"{POINTS}/1?consistency=-1", None), ("GET", f"{POINTS}/7", None), ("PUT", f"{POINTS}?wait=x", {"points": []}), ("PUT", f"{POINTS}?ordering=x", {"points": []}), ("PUT", f"{POINTS}?timeout=0", {"points": []}), ("PUT", f"{POINTS}?timeout=x", {"points": []}),
    ("GET", "/collections/nope", None), ("GET", "/nope", None), ("POST", "/collections", {}), ("DELETE", "/collections/nope", None), ("GET", "/collections/a%2Fb", None), ("GET", "/collections/a%3Cb", None), ("DELETE", "/collections/a%2Fb", None),
    ("GET", f"{C}/shards/x/snapshots", None), ("GET", f"{C}/optimizations?completed_limit=x", None), ("GET", f"{C}/optimizations?with=x", None), ("DELETE", "/cluster/peer/x", None), ("GET", "/telemetry?details_level=x", None), ("GET", "/metrics?anonymize=x", None),
    ("DELETE", f"{C}/index/a%5B", None), ("POST", "/collections/nope/points/query", {"limit": 1}), ("POST", "/collections/nope/points/query", {"limit": 0}), ("PATCH", "/collections/nope", {}), ("PUT", C, {"vectors": VECTORS}), ("PUT", f"{POINTS}/1", {}),
    ("GET", f"{C}/snapshots/x", None), ("GET", f"{C}/snapshots/..%2Fx", None), ("DELETE", f"{C}/snapshots/x", None),
]

REQUESTS = BASE + BROKEN_JSON + BROKEN_POINTS + NOT_ALLOWED + CHANGES + COLLECTIONS + PATHS

AS_SPARSE = "Qdrant takes lists of whole numbers for a sparse vector here, because serde also reads an object from a list of its values."
MEANT = {place: AS_SPARSE for place in (123, 124, 130, 132, 133, 134, 192)} | {231: "A list isn't taken for an object."}
