"""Which shard a point goes to, and collections with shard keys, which a single server can't have.

A query without a shard key isn't asked here: Qdrant drops the connection if there are no shards."""

import uuid

W = "?wait=true"
IDS = [*range(60), 2**63, 2**64 - 1, *(str(uuid.uuid5(uuid.NAMESPACE_URL, str(i))) for i in range(30))]


def spread(count):
    name = f"/collections/of{count}"
    return [
        ("PUT", name, {"vectors": {"size": 1, "distance": "Dot"}, "shard_number": count}),
        ("PUT", f"{name}/points{W}", {"points": [{"id": i, "vector": [1]} for i in IDS]}),
        *[("POST", f"{name}/shards/{shard}/points/scroll", {"limit": 200, "with_payload": False}) for shard in range(count)],
        ("POST", f"{name}/shards/{count}/points/scroll", {"limit": 200}),
        ("GET", f"{name}/cluster", None),
        ("POST", f"{name}/points/scroll", {"limit": 200, "with_payload": False}),
    ]


K = "/collections/keyed"
KEYED = [
    ("PUT", K, {"vectors": {"size": 1, "distance": "Dot"}, "sharding_method": "custom", "shard_number": 2}),
    ("GET", K, None),
    ("GET", f"{K}/shards", None),
    ("PUT", f"{K}/points{W}", {"points": [{"id": 1, "vector": [1]}]}),
    ("PUT", f"{K}/points{W}", {"points": [{"id": 1, "vector": [1]}], "shard_key": "a"}),
    ("PUT", f"{K}/shards", {"shard_key": "a"}),
    ("PUT", f"{K}/shards", {"shard_key": "a"}),
    ("PUT", f"{K}/shards", {"shard_key": 5, "shards_number": 1, "replication_factor": 1}),
    ("PUT", f"{K}/shards", {"shard_key": "b", "shards_number": 0}),
    ("PUT", f"{K}/shards", {"shard_key": "b", "placement": [77]}),
    ("GET", f"{K}/shards", None),
    ("GET", K, None),
    ("PUT", f"{K}/points{W}", {"points": [{"id": i, "vector": [i]} for i in IDS[:10]], "shard_key": "a"}),
    ("PUT", f"{K}/points{W}", {"points": [{"id": i, "vector": [i + 100]} for i in IDS[5:15]], "shard_key": 5}),
    ("PUT", f"{K}/points{W}", {"points": [{"id": 1, "vector": [1]}]}),
    ("PUT", f"{K}/points{W}", {"points": [{"id": 1, "vector": [1]}], "shard_key": "nope"}),
    ("PUT", f"{K}/points{W}", {"points": [{"id": 77, "vector": [77]}], "shard_key": ["a", 5]}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": "a"}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": 5}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": [5, "a"]}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": "nope"}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": {"target": "nope", "fallback": "a"}}),
    ("POST", f"{K}/points/query", {"query": [1], "limit": 5, "shard_key": "a"}),
    ("POST", f"{K}/points/count", {"shard_key": 5}),
    ("POST", f"{K}/points/count", {}),
    ("POST", f"{K}/points", {"ids": [1, 6, 12], "shard_key": 5}),
    ("POST", f"{K}/points", {"ids": [1, 6, 12]}),
    ("GET", f"{K}/points/6", None),
    ("POST", f"{K}/points/delete{W}", {"points": [6], "shard_key": 5}),
    ("POST", f"{K}/points/delete{W}", {"points": [7]}),
    ("POST", f"{K}/points/delete{W}", {"filter": {"must": [{"has_id": [8]}]}}),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False, "shard_key": 5}),
    ("PUT", f"{K}/index{W}", {"field_name": "x", "field_schema": "keyword"}),
    ("POST", f"{K}/shards/delete", {"shard_key": "nope"}),
    ("POST", f"{K}/shards/delete", {"shard_key": 5}),
    ("GET", f"{K}/shards", None),
    ("POST", f"{K}/points/scroll", {"limit": 100, "with_payload": False}),
    ("GET", f"{K}/cluster", None),
    ("PUT", "/collections/of3/shards", {"shard_key": "a"}),
    ("PUT", "/collections/of3/points", {"points": [{"id": 1, "vector": [1]}], "shard_key": "a"}),
    ("POST", "/collections/of3/points/scroll", {"shard_key": "a"}),
    ("GET", "/collections/of3/shards", None),
    ("PUT", "/collections/nope/shards", {"shard_key": "a"}),
]

REQUESTS = [*spread(1), *spread(2), *spread(3), *spread(5), *KEYED]
