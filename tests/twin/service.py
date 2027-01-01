"""The server itself: its state, its cluster, and what it tells about collections besides their points."""

C = "/collections/a"
W = "?wait=true"
MAKE = [
    ("PUT", C, {"vectors": {"size": 2, "distance": "Dot"}, "shard_number": 2}),
    ("PUT", f"{C}/points{W}", {"points": [{"id": i, "vector": [i, 1], "payload": {"n": i, "t": "x" * i}} for i in range(1, 9)]}),
    ("PUT", f"{C}/index{W}", {"field_name": "n", "field_schema": "integer"}),
    ("PUT", "/collections/custom", {"vectors": {"size": 2, "distance": "Dot"}, "sharding_method": "custom"}),
]

STATE = [
    ("GET", "/", None),
    ("GET", "/healthz", None),
    ("GET", "/livez", None),
    ("GET", "/readyz", None),
    ("GET", "/issues", None),
    ("DELETE", "/issues", None),
    ("GET", "/stacktrace", None),
    ("GET", "/logger", None),
    ("POST", "/logger", {}),
    ("POST", "/logger", {"log_level": "warn", "on_disk": {"enabled": False, "log_file": "x"}}),
    ("GET", "/logger", None),
    ("POST", "/logger", {"log_level": "info"}),
    ("POST", "/logger", {"default": {"span_events": ["new"]}, "log_level": "debug,x=trace"}),
    ("GET", "/logger", None),
    ("POST", "/logger", {"nope": 1}),
    ("POST", "/logger", {"log_level": 3}),
    ("POST", "/logger", "x"),
    ("GET", "/debugger", None),
    ("PATCH", "/debugger", {}),
    ("PATCH", "/debugger", {"x": 1}),
    ("PATCH", "/debugger", {"pyroscope": {"url": "http://localhost:1", "identifier": "a", "user": "b", "password": "c", "sampling_rate": 3}}),
    ("GET", "/debugger", None),
    ("GET", "/quotas", None),
    ("PUT", "/quotas", {}),
    ("PUT", "/quotas", {"enabled": True, "max_disk_usage_percent": 99, "max_resident_memory_percent": 99}),
    ("GET", "/quotas", None),
    ("PUT", "/quotas?wait=true", {"enabled": False}),
    ("GET", "/quotas", None),
    ("PUT", "/quotas", {"enabled": 1}),
    ("PUT", "/quotas", {"enabled": True, "max_disk_usage_percent": 101}),
    ("PUT", "/quotas", {"enabled": True, "max_disk_usage_percent": 0}),
    ("PUT", "/quotas", {"enable": True, "x": 3}),
    ("PUT", "/quotas", {"enable": True, "enabled": True}),
    ("PUT", "/quotas", []),
    ("PUT", "/quotas?wait=3", {}),
    ("POST", "/audit/logs", {}),
    ("POST", "/audit/logs", {"limit": 0}),
    ("POST", "/audit/logs", {"limit": 10001}),
    ("POST", "/audit/logs", {"time_from": "x"}),
    ("POST", "/audit/logs", {"time_from": "2024-01-01T00:00:00Z", "filters": {"a": 1}}),
    ("POST", "/audit/logs?timeout=0", {}),
    ("GET", "/profiler/slow_requests?limit=3&request=x", None),
    ("GET", "/profiler/slow_requests?limit=x", None),
    ("GET", "/profiler/consensus_lag", None),
    ("GET", "/profiler/consensus_lag?timeout=0", None),
]

CLUSTER = [
    ("GET", "/cluster", None),
    ("POST", "/cluster/recover", None),
    ("DELETE", "/cluster/peer/1", None),
    ("DELETE", "/cluster/peer/1?force=true", None),
    ("DELETE", "/cluster/peer/1?force=x", None),
    ("DELETE", "/cluster/peer/1?timeout=0", None),
    ("DELETE", "/cluster/peer/-1", None),
    ("GET", "/cluster/metadata/keys", None),
    ("GET", "/cluster/metadata/keys/x", None),
    ("PUT", "/cluster/metadata/keys/x", {"a": 1}),
    ("PUT", "/cluster/metadata/keys/x?wait=true", "3"),
    ("PUT", "/cluster/metadata/keys/x", "nope"),
    ("DELETE", "/cluster/metadata/keys/x", None),
    ("GET", "/cluster/telemetry", None),
    ("GET", "/cluster/telemetry?details_level=5&timeout=3", None),
    ("GET", "/cluster/telemetry?timeout=0", None),
    ("GET", "/cluster/consensus_state", None),
    ("PATCH", "/cluster/consensus_state", {}),
    ("PATCH", "/cluster/consensus_state?dry_run=x", {}),
    ("GET", "/cluster/settings/shared_indexing", None),
    ("PUT", "/cluster/settings/shared_indexing", {"enabled": True}),
    ("PUT", "/cluster/settings/shared_indexing", {}),
    ("GET", f"{C}/cluster", None),
    ("GET", "/collections/custom/cluster", None),
    ("GET", "/collections/nope/cluster", None),
]

KEY = {"shard_id": 0, "to_peer_id": 2, "from_peer_id": 1}
CHANGES = [
    ("POST", f"{C}/cluster", body)
    for body in [{"move_shard": KEY}, {"replicate_shard": KEY}, {"replicate_shard": {**KEY, "method": "snapshot"}}, {"abort_transfer": KEY}, {"restart_transfer": {**KEY, "method": "stream_records"}}, {"drop_replica": {"shard_id": 0, "peer_id": 1}},
                 {"create_sharding_key": {"shard_key": "x"}}, {"drop_sharding_key": {"shard_key": "x"}}, {"start_resharding": {"direction": "up"}}, {"abort_resharding": {}}, {"replicate_points": {"from_shard_key": "a", "to_shard_key": "b"}}, {}, {"x": 1}, {"move_shard": {}}]
]

COLLECTIONS = [
    ("GET", f"{C}/optimizations", None),
    ("GET", f"{C}/optimizations?with=queued,completed,idle_segments", None),
    ("GET", f"{C}/optimizations?with=queued&completed_limit=1", None),
    ("GET", f"{C}/optimizations?with=x", None),
    ("GET", f"{C}/optimizations?with=", None),
    ("GET", f"{C}/optimizations?with=queued,,completed", None),
    ("GET", "/collections/nope/optimizations", None),
    ("GET", f"{C}/memory", None),
    ("GET", "/collections/nope/memory", None),
    ("POST", f"{C}/truncate_unapplied_wal", None),
    ("POST", f"{C}/truncate_unapplied_wal?wait=false", None),
    ("POST", f"{C}/truncate_unapplied_wal?wait=x", None),
    ("POST", "/collections/nope/truncate_unapplied_wal", None),
    ("GET", f"{C}/shards", None),
    ("GET", "/collections/custom/shards", None),
    ("GET", "/collections/nope/shards", None),
    ("PUT", f"{C}/shards", {"shard_key": "x"}),
    ("PUT", "/collections/custom/shards?timeout=0", {"shard_key": "x"}),
    ("PUT", "/collections/custom/shards", {"shard_key": "x", "shards_number": 0}),
    ("POST", "/collections/custom/shards/delete", {"shard_key": "x"}),
    ("POST", "/collections/custom/shards/delete", {}),
]

SHARDS = [
    ("POST", f"{C}/shards/0/points", {"ids": list(range(1, 9)), "with_vector": True}),
    ("POST", f"{C}/shards/1/points", {"ids": list(range(1, 9)), "with_payload": ["n"]}),
    ("POST", f"{C}/shards/7/points", {"ids": [1]}),
    ("POST", f"{C}/shards/7/points", {"ids": []}),
    ("POST", f"{C}/shards/x/points", {"ids": []}),
    ("POST", f"{C}/shards/-1/points", {"ids": []}),
    ("POST", "/collections/nope/shards/0/points", {"ids": [1]}),
    ("POST", f"{C}/shards/0/points", {}),
    ("POST", f"{C}/shards/0/points", {"ids": [1], "shard_key": "x"}),
    ("POST", f"{C}/shards/0/points/scroll", {}),
    ("POST", f"{C}/shards/1/points/scroll", {"limit": 2, "with_payload": False}),
    ("POST", f"{C}/shards/1/points/scroll", {"order_by": {"key": "n", "direction": "desc"}, "limit": 2}),
    ("POST", f"{C}/shards/1/points/scroll", {"filter": {"must": [{"key": "n", "range": {"gt": 3}}]}}),
    ("POST", f"{C}/shards/1/points/scroll", {"limit": 0}),
    ("POST", f"{C}/shards/1/points/scroll", {"hash_ring_filter": {"expected_shard_id": 1}}),
    ("POST", f"{C}/shards/1/points/scroll", {"hash_ring_filter": {"expected_shard_id": 0}}),
    ("POST", f"{C}/shards/1/points/scroll", {"hash_ring_filter": {"expected_shard_id": 9}}),
    ("POST", f"{C}/shards/1/points/scroll", {"hash_ring_filter": {}}),
    ("POST", f"{C}/shards/1/points/scroll", {"shard_key": "x"}),
    ("POST", f"{C}/shards/9/points/scroll", {}),
    ("POST", f"{C}/shards/0/points/count", {}),
    ("POST", f"{C}/shards/1/points/count", {"exact": True, "filter": {"must": [{"key": "n", "range": {"gt": 3}}]}}),
    ("POST", f"{C}/shards/1/points/count", {"hash_ring_filter": {"expected_shard_id": 0}}),
    ("POST", f"{C}/shards/9/points/count", {}),
    ("POST", f"{C}/shards/0/cleanup", None),
    ("POST", f"{C}/shards/0/cleanup?wait=true", None),
    ("POST", f"{C}/shards/9/cleanup", None),
    ("POST", f"{C}/shards/0/cleanup?timeout=0", None),
    ("POST", "/collections/nope/shards/0/cleanup", None),
]

SNAPSHOTS = [
    ("GET", "/snapshots", None),
    ("GET", f"{C}/snapshots", None),
    ("GET", "/collections/nope/snapshots", None),
    ("GET", f"{C}/shards/0/snapshots", None),
    ("GET", f"{C}/shards/9/snapshots", None),
    ("GET", "/snapshots/x", None),
    ("DELETE", "/snapshots/x", None),
    ("GET", f"{C}/shards/0/snapshots/x", None),
    ("DELETE", f"{C}/shards/0/snapshots/x", None),
    ("GET", f"{C}/shards/9/snapshots/x", None),
    ("DELETE", "/collections/nope/snapshots/x", None),
    ("PUT", f"{C}/snapshots/recover", {}),
    ("PUT", f"{C}/snapshots/recover", {"location": "x"}),
    ("PUT", f"{C}/snapshots/recover", {"location": "file:///nope"}),
    ("PUT", f"{C}/snapshots/recover", {"location": "ftp://x/y"}),
    ("PUT", f"{C}/shards/0/snapshots/recover", {"location": "file:///nope"}),
    ("GET", f"{C}/shards/0/snapshot/partial/manifest", None),
]

METHODS = [
    (method, path, None)
    for path in ["/", "/telemetry", "/metrics", "/healthz", "/logger", "/debugger", "/issues", "/quotas", "/cluster", "/cluster/recover", "/cluster/peer/1", "/cluster/metadata/keys", "/cluster/metadata/keys/x", "/cluster/settings/shared_indexing", "/cluster/consensus_state", "/audit/logs",
                 "/aliases", "/collections", "/collections/aliases", C, f"{C}/exists", f"{C}/index", f"{C}/index/x", f"{C}/vectors/x", f"{C}/points", f"{C}/points/1", f"{C}/points/search", f"{C}/points/search/batch", f"{C}/points/payload", f"{C}/points/vectors", f"{C}/points/vectors/delete", f"{C}/points/x/y",
                 f"{C}/shards", f"{C}/shards/delete", f"{C}/shards/0", f"{C}/shards/0/points", f"{C}/shards/0/snapshot", f"{C}/shards/0/snapshots/x", f"{C}/snapshots/recover", f"{C}/snapshots/upload", f"{C}/facet", f"{C}/x", "/x", "/cluster/x", "/snapshots"]
    for method in ("PUT", "POST", "PATCH", "DELETE", "GET")
    if (method, path) in {("PATCH", "/"), ("POST", "/telemetry"), ("PUT", "/metrics"), ("POST", "/healthz"), ("PUT", "/logger"), ("DELETE", "/debugger"), ("PUT", "/issues"), ("POST", "/quotas")}
    or path.startswith(C) and method in ("PATCH",) and path != C
    or path in ("/x", "/cluster/x", f"{C}/x", f"{C}/points/x/y", f"{C}/shards/0")
    or path in ("/cluster/peer/1", "/cluster/recover", "/audit/logs") and method == "GET"
    or path in ("/snapshots", "/cluster/metadata/keys", "/cluster/settings/shared_indexing", "/cluster/consensus_state", "/aliases", "/collections") and method == "DELETE"
]

REQUESTS = MAKE + STATE + CLUSTER + CHANGES + COLLECTIONS + SHARDS + SNAPSHOTS + METHODS

MEANT = {4: "The server says its own name.", 89: "The ids of segments are random."}
