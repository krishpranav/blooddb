"""How changes are counted, also those that go wrong.

If only some points of a change are wrong, it's a matter of luck which of the others Qdrant changes.
BloodDB changes none, so there are no such questions here.
"""

C = "/collections/p"
P = f"{C}/points"
W = "?wait=true"
ALL = ("POST", f"{P}/scroll", {"limit": 200, "with_vector": True})


def pt(i, vector, **payload):
    return {"id": i, "vector": vector, "payload": payload}


def then_all(*requests):
    return [x for request in requests for x in (request, ALL)]


V = "/collections/v/vectors"
REQUESTS = [
    ("PUT", C, {"vectors": {"a": {"size": 2, "distance": "Dot"}}}),
    *then_all(
        ("PUT", P + W, {"points": [pt(2, {"x": [1, 1]})]}),
        ("PUT", P + W, {"points": [pt(1, {"a": [1, 1]}), pt(3, {"a": [3, 3]})]}),
        ("PUT", P + W, {"points": [pt(1, {"a": [1, 2, 3]}), pt(3, {"a": [4, 4]})]}),
        ("PUT", f"{P}/vectors{W}", {"points": [{"id": 3, "vector": {"x": [5, 5]}}]}),
        ("PUT", f"{P}/vectors{W}", {"points": [{"id": 1, "vector": {}}]}),
        ("PUT", f"{P}/vectors{W}", {"points": []}),
        ("POST", f"{P}/vectors/delete{W}", {"points": [1], "vector": ["x"]}),
        ("POST", f"{P}/vectors/delete{W}", {"points": [777], "vector": ["x"]}),
        ("POST", f"{P}/vectors/delete{W}", {"filter": {"must": [{"has_id": [777]}]}, "vector": ["x"]}),
        ("PUT", f"{P}/payload{W}", {"payload": {"q": 1}, "filter": {"must": [{"has_id": [777]}]}}),
        ("POST", f"{P}/payload{W}", {"payload": {"q": 1}, "points": [777]}),
        ("POST", f"{P}/payload{W}", {"payload": {"q": 1}, "points": [1, 1, 1]}),
        ("POST", f"{P}/payload/delete{W}", {"keys": ["q"], "points": [1]}),
        ("POST", f"{P}/payload/delete{W}", {"keys": ["q", "a[]"], "points": [777]}),
    ),
    ("PUT", "/collections/v", {"vectors": {"a": {"size": 2, "distance": "Dot"}}}),
    ("PUT", f"{V}/b{W}", {"dense": {"size": 5, "distance": "Dot"}}),
    ("PUT", f"{V}/b{W}", {"dense": {"size": 5, "distance": "Dot"}}),
    ("PUT", f"{V}/a{W}", {"dense": {"size": 2, "distance": "Dot"}}),
    ("PUT", f"{V}/s{W}", {"sparse": {}}),
    ("PUT", f"{V}/s{W}", {"sparse": {}}),
    ("PUT", f"{V}/s{W}", {"sparse": {"modifier": "idf"}}),
    ("PUT", f"{V}/s{W}", {"dense": {"size": 2, "distance": "Dot"}}),
    ("PUT", f"/collections/v/points{W}", {"points": [pt(1, {"a": [1, 1], "b": [1, 2, 3, 4, 5], "s": {"indices": [1], "values": [1]}})]}),
    ("DELETE", f"{V}/b{W}", None),
    ("POST", "/collections/v/points/scroll", {"with_vector": True}),
    ("PUT", f"{V}/b{W}", {"dense": {"size": 1, "distance": "Dot"}}),
    ("POST", "/collections/v/points/scroll", {"with_vector": True}),
    ("DELETE", f"{V}/a{W}", None),
    ("DELETE", f"{V}/s{W}", None),
    ("DELETE", f"{V}/b{W}", None),
    ("DELETE", f"{V}/b{W}", None),
    ("GET", "/collections/v", None),
    ("POST", "/collections/v/points/scroll", {"with_vector": True}),
    ("PUT", f"{V}/%20{W}", {"dense": {"size": 1, "distance": "Dot"}}),
    ("PUT", f"/collections/v/points{W}", {"points": [pt(2, {" ": [1]})]}),
    ("POST", "/collections/v/points/query", {"query": [1], "using": " "}),
    ("PUT", f"/collections/v/index{W}", {"field_name": "x", "field_schema": "keyword"}),
    ("PUT", f"/collections/v/index{W}", {"field_name": "x", "field_schema": {"type": "keyword"}}),
    ("PUT", f"/collections/v/index{W}", {"field_name": "x", "field_schema": "integer"}),
    ("GET", "/collections/v", None),
]
