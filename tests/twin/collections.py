"""Collections: creating, changing, listing and deleting them, their settings, names and aliases."""

V = {"size": 4, "distance": "Dot"}


def C(name):
    return f"/collections/{name}"


def both(method, name, body=None):
    """A request, and what the collection is like afterwards."""
    return [(method, C(name), body), ("GET", C(name), None)]


CREATE = [
    *both("PUT", "plain", {"vectors": V}),
    *both("PUT", "plain", {"vectors": V}),
    *both("PUT", "none", {}),
    *both("PUT", "empty_names", {"vectors": {}}),
    *both("PUT", "sparse_only", {"sparse_vectors": {"s": {}, "idf": {"modifier": "idf"}, "i": {"index": {"on_disk": True, "full_scan_threshold": 7, "datatype": "uint8"}}}}),
    *both("PUT", "named", {"vectors": {"b": {"size": 2, "distance": "Cosine"}, "a": {"size": 3, "distance": "Euclid", "on_disk": True}, "c": {"size": 1, "distance": "Manhattan", "datatype": "uint8"}}}),
    *both("PUT", "named_default", {"vectors": {"": {"size": 2, "distance": "Cosine"}}}),
    *both("PUT", "multi", {"vectors": {"size": 2, "distance": "Dot", "multivector_config": {"comparator": "max_sim"}, "datatype": "float16"}}),
    *both("PUT", "vector_all", {"vectors": {**V, "hnsw_config": {"m": 8, "payload_m": 4}, "quantization_config": {"scalar": {"type": "int8", "quantile": 0.9, "always_ram": True}}, "on_disk": False}}),
    *both("PUT", "hnsw", {"vectors": V, "hnsw_config": {"m": 0, "ef_construct": 5, "full_scan_threshold": 11, "max_indexing_threads": 2, "on_disk": True, "payload_m": 16, "inline_storage": True}}),
    *both("PUT", "hnsw_memory", {"vectors": V, "hnsw_config": {"memory": "pinned", "indexing_effort": "high", "indexing_algorithm": "hnsw"}}),
    *both("PUT", "optimizers", {"vectors": V, "optimizers_config": {"deleted_threshold": 0.5, "vacuum_min_vector_number": 200, "default_segment_number": 3, "max_segment_size": 1000, "memmap_threshold": 900, "indexing_threshold": 800, "flush_interval_sec": 9, "max_optimization_threads": 2, "prevent_unoptimized": True}}),
    *both("PUT", "optimizers_auto", {"vectors": V, "optimizers_config": {"max_optimization_threads": "auto", "indexing_threshold": 0, "memmap_threshold": 0}}),
    *both("PUT", "wal", {"vectors": V, "wal_config": {"wal_capacity_mb": 1, "wal_segments_ahead": 2, "wal_retain_closed": 3}}),
    *both("PUT", "wal_none", {"vectors": V, "wal_config": {}, "optimizers_config": {}, "hnsw_config": {}}),
    *both("PUT", "shards", {"vectors": V, "shard_number": 3, "replication_factor": 2, "write_consistency_factor": 2, "sharding_method": "auto"}),
    *both("PUT", "custom", {"vectors": V, "sharding_method": "custom"}),
    *both("PUT", "payload_ram", {"vectors": V, "on_disk_payload": False}),
    *both("PUT", "payload_memory", {"vectors": V, "payload": {"memory": "cached"}, "id_tracker": {"memory": "cold"}}),
    *both("PUT", "product", {"vectors": V, "quantization_config": {"product": {"compression": "x16"}}}),
    *both("PUT", "binary", {"vectors": V, "quantization_config": {"binary": {"always_ram": True, "encoding": "two_bits", "query_encoding": "scalar8bits"}}}),
    *both("PUT", "turbo", {"vectors": V, "quantization_config": {"turbo": {"bits": "bits1_5"}}}),
    *both("PUT", "strict", {"vectors": V, "strict_mode_config": {"enabled": True, "max_query_limit": 5, "multivector_config": {"x": {"max_vectors": 2}}, "sparse_config": {"y": {"max_length": 3}}, "search_max_oversampling": 1.5}}),
    *both("PUT", "strict_empty", {"vectors": V, "strict_mode_config": {}}),
    *both("PUT", "metadata", {"vectors": V, "metadata": {"b": 1, "a": {"x": None, "y": [1, 2]}, "n": None}}),
    *both("PUT", "metadata_empty", {"vectors": V, "metadata": {}}),
    *both("PUT", "rescoring", {"vectors": V, "rescoring_strategy": "by_shard"}),
    *both("PUT", "uuid", {"vectors": V, "uuid": "550e8400-e29b-41d4-a716-446655440000", "created_at": "2024-05-06T07:08:09Z"}),
    *both("PUT", "wrong_uuid", {"vectors": V, "uuid": "x"}),
    ("PUT", "/collections/a%20b", {"vectors": V}),
    ("PUT", "/collections/%C3%A9", {"vectors": V}),
    *both("PUT", "clash", {"vectors": {"a": V}, "sparse_vectors": {"a": {}}}),
    ("GET", "/collections", None),
]

READ = [
    ("GET", C("nope"), None),
    ("GET", C("nope") + "/exists", None),
    ("GET", C("plain") + "/exists", None),
    ("GET", C("shards") + "/cluster", None),
    ("GET", C("plain") + "/cluster", None),
    ("GET", C("nope") + "/cluster", None),
    ("GET", C("plain") + "/optimizations", None),
    ("GET", C("plain") + "/snapshots", None),
    ("GET", C("plain") + "/shards", None),
    ("GET", "/aliases", None),
    ("GET", C("plain") + "/aliases", None),
    ("GET", C("nope") + "/aliases", None),
    ("GET", "/cluster", None),
    ("GET", "/healthz", None),
    ("GET", "/livez", None),
    ("GET", "/readyz", None),
    ("GET", "/collections/", None),
    ("GET", "/issues", None),
    ("GET", "/snapshots", None),
]

ALIASES = [
    ("POST", "/collections/aliases", body)
    for body in [
        {"actions": []},
        {"actions": [{"create_alias": {"collection_name": "plain", "alias_name": "other"}}]},
        {"actions": [{"create_alias": {"collection_name": "nope", "alias_name": "x"}}]},
        {"actions": [{"create_alias": {"collection_name": "plain", "alias_name": "named"}}]},
        {"actions": [{"create_alias": {"collection_name": "named", "alias_name": "other"}}]},
        {"actions": [{"create_alias": {"collection_name": "named", "alias_name": "z"}}, {"rename_alias": {"old_alias_name": "z", "new_alias_name": "y"}}]},
        {"actions": [{"rename_alias": {"old_alias_name": "nope", "new_alias_name": "x"}}]},
        {"actions": [{"delete_alias": {"alias_name": "nope"}}]},
        {"actions": [{"rename_alias": {"old_alias_name": "y", "new_alias_name": "other"}}]},
        {"actions": [{"create_alias": {"collection_name": "plain", "alias_name": "p2"}}, {"create_alias": {"collection_name": "nope", "alias_name": "p3"}}]},
    ]
] + [
    ("GET", "/aliases", None),
    ("GET", C("plain") + "/aliases", None),
    ("GET", C("named") + "/aliases", None),
    ("GET", C("other") + "/aliases", None),
    ("GET", C("other"), None),
    ("GET", C("other") + "/exists", None),
    ("PUT", C("other"), {"vectors": V}),
    ("DELETE", C("other"), None),
    ("GET", "/collections", None),
    ("GET", "/aliases", None),
]

UPDATE = [
    *both("PATCH", "plain", {}),
    *both("PATCH", "nope", {}),
    *both("PATCH", "plain", {"optimizers_config": {"indexing_threshold": 5, "deleted_threshold": 0.3, "max_optimization_threads": 3}}),
    *both("PATCH", "plain", {"optimizers_config": {"max_optimization_threads": "auto"}}),
    *both("PATCH", "plain", {"optimizers_config": {"vacuum_min_vector_number": 5}}),
    *both("PATCH", "plain", {"hnsw_config": {"m": 20, "ef_construct": 50, "payload_m": 3}}),
    *both("PATCH", "plain", {"params": {"replication_factor": 3, "write_consistency_factor": 2, "read_fan_out_factor": 4, "read_fan_out_delay_ms": 6, "on_disk_payload": False}}),
    *both("PATCH", "plain", {"params": {"payload": {"memory": "cached"}, "id_tracker": {"memory": "pinned"}}}),
    *both("PATCH", "plain", {"vectors": {"": {"hnsw_config": {"m": 7}, "on_disk": True}}}),
    *both("PATCH", "plain", {"vectors": {"": {"hnsw_config": {"ef_construct": 77}, "quantization_config": {"binary": {}}}}}),
    *both("PATCH", "plain", {"vectors": {"": {"quantization_config": "Disabled"}}}),
    *both("PATCH", "plain", {"vectors": {"x": {"on_disk": True}}}),
    *both("PATCH", "named", {"vectors": {"a": {"on_disk": False}, "b": {"hnsw_config": {"m": 3}}}}),
    *both("PATCH", "named", {"vectors": {"": {"on_disk": False}}}),
    *both("PATCH", "plain", {"quantization_config": {"scalar": {"type": "int8"}}}),
    *both("PATCH", "plain", {"quantization_config": "Disabled"}),
    *both("PATCH", "sparse_only", {"sparse_vectors": {"s": {"index": {"on_disk": True}}, "i": {"modifier": "idf", "index": {"full_scan_threshold": 9}}}}),
    *both("PATCH", "sparse_only", {"sparse_vectors": {"x": {}}}),
    *both("PATCH", "plain", {"sparse_vectors": {"x": {}}}),
    *both("PATCH", "plain", {"strict_mode_config": {"enabled": False, "max_timeout": 6}}),
    *both("PATCH", "plain", {"strict_mode_config": {"max_query_limit": 7}}),
    *both("PATCH", "strict", {"strict_mode_config": {"multivector_config": {"z": {"max_vectors": 9}}}}),
    *both("PATCH", "metadata", {"metadata": {"b": None, "c": [3], "a": 5}}),
    *both("PATCH", "plain", {"metadata": {"b": None, "c": [3], "a": 5}}),
    *both("PATCH", "plain", {"rescoring_strategy": "by_segment"}),
    *both("PATCH", "plain", {"rescoring_strategy": "auto"}),
    *both("PATCH", "plain", {"hnsw_config": {"m": 99}, "vectors": {"x": {"on_disk": True}}}),
]

VECTOR_NAMES = [
    ("PUT", "/collections/named/vectors/new", {"dense": {"size": 5, "distance": "Dot"}}),
    ("PUT", "/collections/named/vectors/new", {"dense": {"size": 6, "distance": "Dot"}}),
    ("PUT", "/collections/named/vectors/sp", {"sparse": {"modifier": "idf"}}),
    ("PUT", "/collections/named/vectors/a", {"sparse": {}}),
    ("PUT", "/collections/plain/vectors/second", {"dense": {"size": 5, "distance": "Dot"}}),
    ("PUT", "/collections/none/vectors/first", {"dense": {"size": 5, "distance": "Cosine", "datatype": "uint8", "multivector_config": {"comparator": "max_sim"}}}),
    ("PUT", "/collections/nope/vectors/first", {"dense": {"size": 5, "distance": "Dot"}}),
    ("GET", C("named"), None),
    ("GET", C("plain"), None),
    ("GET", C("none"), None),
    ("DELETE", "/collections/named/vectors/new", None),
    ("DELETE", "/collections/named/vectors/new", None),
    ("DELETE", "/collections/named/vectors/nope", None),
    ("DELETE", "/collections/named/vectors/sp", None),
    ("DELETE", "/collections/plain/vectors/second", None),
    ("GET", C("named"), None),
    ("GET", C("plain"), None),
]

INDEXES = [
    (method, "/collections/multi/index" + rest, body)
    for method, rest, body in [
        ("PUT", "?wait=true", {"field_name": "k", "field_schema": "keyword"}),
        ("PUT", "?wait=true", {"field_name": "k", "field_schema": "keyword"}),
        ("PUT", "?wait=true", {"field_name": "k", "field_schema": {"type": "keyword", "is_tenant": True, "on_disk": True}}),
        ("PUT", "", {"field_name": "i", "field_schema": "integer"}),
        ("PUT", "?wait=true", {"field_name": "i2", "field_schema": {"type": "integer", "lookup": True, "range": False}}),
        ("PUT", "?wait=true", {"field_name": "f", "field_schema": "float"}),
        ("PUT", "?wait=true", {"field_name": "g", "field_schema": "geo"}),
        ("PUT", "?wait=true", {"field_name": "b", "field_schema": "bool"}),
        ("PUT", "?wait=true", {"field_name": "d", "field_schema": "datetime"}),
        ("PUT", "?wait=true", {"field_name": "u", "field_schema": "uuid"}),
        ("PUT", "?wait=true", {"field_name": "t", "field_schema": "text"}),
        ("PUT", "?wait=true", {"field_name": "t2", "field_schema": {"type": "text", "tokenizer": "prefix", "min_token_len": 2, "max_token_len": 9, "lowercase": False, "stopwords": "english", "stemmer": {"type": "snowball", "language": "english"}, "phrase_matching": True}}),
        ("PUT", "?wait=true", {"field_name": "n.x[].y", "field_schema": "keyword"}),
        ("PUT", "?wait=true", {"field_name": "no"}),
        ("DELETE", "/k?wait=true", None),
        ("DELETE", "/k?wait=true", None),
        ("DELETE", "/nope", None),
        ("DELETE", "/n.x[].y?wait=true", None),
    ]
] + [("GET", C("multi"), None)]

DELETE = [
    ("DELETE", C("plain"), None),
    ("DELETE", C("plain"), None),
    ("GET", C("plain"), None),
    ("GET", "/collections", None),
    ("GET", "/aliases", None),
    ("PUT", C("plain") + "?timeout=5", {"vectors": V}),
    ("DELETE", C("plain") + "?timeout=5", None),
]

REQUESTS = CREATE + READ + ALIASES + UPDATE + VECTOR_NAMES + INDEXES + DELETE
