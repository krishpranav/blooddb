"""Names of collections and vectors in addresses: too long ones, odd ones, and both at once."""

from urllib.parse import quote

VECTORS = {"size": 2, "distance": "Dot"}
LONG, TOO_LONG = "a" * 255, "a" * 256
# 255 characters, but more bytes.
ACCENTS = quote("é" * 255)
BOTH = "a" * 256 + "%2F"

# Every kind of address with a collection in it, with a body that is right where there has to be one.
ADDRESSES = [
    ("GET", "", None), ("PATCH", "", {}), ("DELETE", "", None), ("GET", "/exists", None), ("GET", "/aliases", None), ("GET", "/cluster", None),
    ("POST", "/cluster", {"drop_replica": {"shard_id": 0, "peer_id": 1}}), ("GET", "/optimizations", None), ("PUT", "/index", {"field_name": "a", "field_schema": "keyword"}), ("DELETE", "/index/a", None),
    ("PUT", "/vectors/x", {"dense": VECTORS}), ("DELETE", "/vectors/x", None), ("GET", "/shards", None), ("PUT", "/shards", {"shard_key": "a"}), ("POST", "/shards/delete", {"shard_key": "a"}),
    ("GET", "/points/1", None), ("POST", "/points", {"ids": [1]}), ("PUT", "/points", {"points": [{"id": 1, "vector": [1, 2]}]}), ("POST", "/points/delete", {"points": [1]}),
    ("PUT", "/points/vectors", {"points": [{"id": 1, "vector": [1, 2]}]}), ("POST", "/points/vectors/delete", {"points": [1], "vector": ["a"]}), ("POST", "/points/payload", {"payload": {}, "points": [1]}),
    ("PUT", "/points/payload", {"payload": {}, "points": [1]}), ("POST", "/points/payload/delete", {"keys": ["a"], "points": [1]}), ("POST", "/points/payload/clear", {"points": [1]}), ("POST", "/points/batch", {"operations": []}),
    ("POST", "/points/scroll", {}), ("POST", "/points/count", {}), ("POST", "/facet", {"key": "a"}), ("POST", "/points/search", {"vector": [1, 2], "limit": 1}), ("POST", "/points/search/batch", {"searches": []}),
    ("POST", "/points/search/groups", {"vector": [1, 2], "limit": 1, "group_by": "a", "group_size": 1}), ("POST", "/points/search/matrix/pairs", {}), ("POST", "/points/search/matrix/offsets", {}),
    ("POST", "/points/recommend", {"positive": [1], "limit": 1}), ("POST", "/points/recommend/batch", {"searches": []}), ("POST", "/points/recommend/groups", {"positive": [1], "limit": 1, "group_by": "a", "group_size": 1}),
    ("POST", "/points/discover", {"target": [1, 2], "limit": 1}), ("POST", "/points/discover/batch", {"searches": []}), ("POST", "/points/query", {}), ("POST", "/points/query/batch", {"searches": []}), ("POST", "/points/query/groups", {"group_by": "a"}),
    ("GET", "/snapshots", None), ("GET", "/shards/0/snapshots", None), ("POST", "/shards/0/points", {"ids": [1]}), ("POST", "/shards/0/points/scroll", {}), ("POST", "/shards/0/points/count", {}),
]

REQUESTS = [(method, f"/collections/{TOO_LONG}{rest}", body) for method, rest, body in ADDRESSES]
REQUESTS += [(method, f"/collections/{BOTH}{rest}", body) for method, rest, body in ADDRESSES]
REQUESTS += [
    # Creating one, where more characters are refused.
    ("PUT", f"/collections/{TOO_LONG}", {"vectors": VECTORS}), ("PUT", f"/collections/{BOTH}", {"vectors": VECTORS}), ("PUT", f"/collections/{TOO_LONG}%3A", {"vectors": VECTORS}), ("PUT", f"/collections/{TOO_LONG}%3A", "no json"),
    ("PUT", f"/collections/{'é' * 64}{'a' * 192}".replace("é", "%C3%A9"), {"vectors": VECTORS}),
    # As long as they may be.
    ("GET", f"/collections/{LONG}", None), ("GET", f"/collections/{ACCENTS}", None), ("GET", f"/collections/{ACCENTS}a", None), ("GET", f"/collections/{LONG}/points/1", None),
    # What comes first, a wrong name or a wrong body?
    ("POST", f"/collections/{TOO_LONG}/points/query", "no json"), ("POST", f"/collections/{TOO_LONG}/points/query", {"limit": 0}), ("POST", f"/collections/{TOO_LONG}/points/query?timeout=0", {}), ("PUT", f"/collections/{TOO_LONG}/points", "no json"),
    ("DELETE", f"/collections/{TOO_LONG}?timeout=0", None), ("DELETE", f"/collections/{TOO_LONG}/index/a%5B", None), ("GET", f"/collections/{TOO_LONG}/points/x", None), ("GET", f"/collections/{TOO_LONG}/shards/x/snapshots", None),
    # Names of vectors.
    ("PUT", f"/collections/{TOO_LONG}/vectors/{'v' * 201}", {"dense": VECTORS}), ("PUT", f"/collections/a%2Fb/vectors/{'v' * 201}", {"dense": VECTORS}), ("DELETE", f"/collections/a%2Fb/vectors/{'v' * 201}", None),
    ("PUT", f"/collections/nope/vectors/{'v' * 200}", {"dense": VECTORS}), ("PUT", "/collections/nope/vectors/%2E%2E", {"dense": VECTORS}), ("PUT", "/collections/nope/vectors/a%3A", {"dense": VECTORS}),
]
