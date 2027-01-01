"""Searches that refer to other collections, some of which don't exist."""

C = "/collections/l"
NEAR = {"query": [1, 2], "limit": 3}


def gone(name="gone", **more):
    return {"lookup_from": {"collection": name, **more}}


def point(i):
    return {"id": i, "vector": [i, 1.5], "payload": {"group": i % 2}}


def ask(path, **body):
    return ("POST", f"{C}/points/{path}", body)


def group(**body):
    return ask("query/groups", group_by="group", limit=2, group_size=1, **body)


REQUESTS = [
    ("PUT", C, {"vectors": {"size": 2, "distance": "Dot"}}),
    ("PUT", "/collections/other", {"vectors": {"size": 2, "distance": "Dot"}}),
    ("POST", "/collections/aliases", {"actions": [{"create_alias": {"collection_name": "other", "alias_name": "second"}}]}),
    ("PUT", f"{C}/points?wait=true", {"points": [point(i) for i in range(1, 6)]}),
    ("PUT", "/collections/other/points?wait=true", {"points": [point(i) for i in range(1, 4)]}),
    # Nothing is looked up in these, but the collection has to exist all the same.
    ask("query", **NEAR, **gone()),
    ask("query", **NEAR, **gone(vector="x")),
    ask("query", **NEAR, **gone("other")),
    ask("query", **NEAR, **gone("second")),
    ask("query", limit=2, **gone()),
    ask("query", query={"order_by": "group"}, **gone()),
    ask("query", query=99, **gone()),
    ask("query", query={"text": "x"}, using="none", **gone()),
    ask("query", prefetch={**NEAR, **gone()}, query={"fusion": "rrf"}),
    ask("query", prefetch=[{**NEAR, **gone("first")}, {**NEAR, **gone("last")}], query={"fusion": "rrf"}),
    ask("query", prefetch=[{**NEAR, **gone("first")}, {**NEAR, **gone("other")}], query={"fusion": "rrf"}),
    ask("query", prefetch=[{**NEAR, "prefetch": [{**NEAR, **gone("deep")}, {**NEAR, **gone("deeper")}]}, {**NEAR}], query={"fusion": "rrf"}),
    ask("query", prefetch=[{**NEAR, **gone("first"), "prefetch": {**NEAR, **gone("deep")}}, {**NEAR, "prefetch": {**NEAR, **gone("deeper")}}], query={"fusion": "rrf"}),
    ask("query", prefetch={**NEAR, **gone("inner")}, query=[1, 2], **gone("outer")),
    ask("query", prefetch={**NEAR, **gone("other")}, query=[1, 2], **gone("outer")),
    ask("query/batch", searches=[NEAR, {**NEAR, **gone()}]),
    ask("query/batch", searches=[NEAR, {**NEAR, **gone()}], on_error="fail_query"),
    ask("query/batch", searches=[{**NEAR, "using": "none"}, {**NEAR, **gone()}]),
    ask("query/batch", searches=[{"query": 99}, {**NEAR, **gone("a")}, {**NEAR, **gone("b")}]),
    ask("query/batch", searches=[]),
    group(query=[1, 2], **gone()),
    group(query=[1, 2], **gone("second")),
    group(query=[1, 2], using="none", **gone()),
    group(query=[1, 2], prefetch=[{**NEAR, **gone("a")}, {**NEAR, **gone("b")}]),
    group(query={"recommend": {"positive": [[1, 2]]}}, **gone()),
    group(query=[1, 2], with_lookup="gone"),
    group(query=[1, 2], with_lookup="gone", **gone("away")),
    ask("recommend", positive=[[1, 2]], limit=2, **gone()),
    ask("recommend", positive=[1], limit=2, **gone()),
    ask("recommend", positive=[], limit=2, **gone()),
    ask("recommend", positive=[], limit=2, **gone("other")),
    ask("recommend", positive=[[1, 2]], limit=2, **gone("second")),
    ask("recommend/batch", searches=[{"positive": [99], "limit": 2}, {"positive": [[1, 2]], "limit": 2, **gone()}]),
    ask("recommend/groups", positive=[[1, 2]], limit=2, group_size=1, group_by="group", **gone()),
    ask("recommend/groups", positive=[], limit=2, group_size=1, group_by="group", **gone()),
    ask("recommend/groups", positive=[[1, 2]], limit=0, group_size=1, group_by="group", **gone()),
    ask("discover", target=[1, 2], limit=2, **gone()),
    ask("discover", target=1, limit=2, **gone()),
    ask("discover", limit=2, **gone()),
    ask("discover/batch", searches=[{"target": [1, 2], "limit": 2}, {"target": [1, 2], "limit": 2, **gone()}]),
    ("POST", "/collections/none/points/query", {**NEAR, **gone()}),
    ("DELETE", C, None),
    ("DELETE", "/collections/other", None),
]
