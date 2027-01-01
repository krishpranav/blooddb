"""What changes by filter cost. Qdrant doesn't count the points that a filter lets through, it guesses.

Each question is followed by one that is too expensive, whose answer tells how much is left.
"""

import random

ROOT, P, W = "/collections/guesses", "/collections/guesses/points", "?wait=true"
COUNT = 30
INDEXES = {"city": "keyword", "count": "integer", "price": "float", "flag": "bool", "uid": "uuid", "day": "datetime", "offers[].size": "integer"}
UID = "6f9619ff-8b86-d011-b42d-00c04fc964f"


def point(i):
    return {"id": i, "vector": {"a": [i, 1], **({"b": [1, i]} if i % 3 == 0 else {})}, "payload": {
        "city": ["Rome", "Oslo", "Lima", "Oslo"][i % 4], "count": i, "price": i / 2, "flag": i % 3 == 0, "uid": UID + "0123456789abcdef"[i % 5], "day": f"2024-01-{i + 1:02}",
        "raw": i % 2, "offers": [{"size": i % 4, "shop": "x"}, {"size": 9}], **({"rare": None} if i % 5 == 0 else {})}}


def field(key, **condition):
    return {"key": key, **condition}


def value(key, x):
    return field(key, match={"value": x})


# Conditions whose numbers Qdrant knows exactly, or doesn't know at all. Ranges, texts and places with
# an index are in between: Qdrant has histograms for them, while BloodDB counts.
SINGLE = [
    value("city", "Oslo"), value("city", "Rome"), value("city", "nowhere"), value("count", 7), value("flag", True), value("flag", False),
    value("uid", UID + "1"), value("raw", 1), value("city", 5), value("nothing", "x"), field("raw", range={"gt": 0}), field("raw", is_empty=True),
    {"has_id": [1, 2, 3, 99]}, {"has_id": []}, {"has_vector": "a"}, {"has_vector": "b"}, {"has_vector": "none"}, {"slice": {"total": 4, "index": 1}}, {"slice": {"total": 7, "index": 1}},
    field("city", match={"any": ["Oslo", "nowhere", "Oslo"]}), field("city", match={"except": ["Oslo", "Lima"]}), field("city", match={"except": []}), field("city", match={"any": []}),
    field("count", match={"any": [1, 2, 3]}), field("count", match={"except": [1, 2, 3]}), field("price", range={"gt": 100}), field("uid", match={"except": [UID + "1"]}), value("offers[].size", 9),
    field("city", is_empty=True), field("city", is_empty=False), field("city", is_null=True), field("count", values_count={"gt": 0}), field("city", match={"prefix": "Os"}),
    {"is_empty": {"key": "raw"}}, {"is_null": {"key": "rare"}}, field("city", match={"any": ["Oslo"]}), field("raw", match={"any": [1, 2]}),
    {"nested": {"key": "offers", "filter": {"must": [value("size", 1)]}}}, {"nested": {"key": "offers", "filter": {"must": [value("size", 1), value("shop", "x")]}}},
    {"nested": {"key": "offers", "filter": {"must_not": [value("size", 9)], "should": [value("shop", "x"), {"has_id": [1]}]}}},
]


def combined(rng, depth=0):
    """A filter of several conditions."""
    some = lambda most: [{**combined(rng, depth + 1)} if depth < 2 and rng.random() < 0.2 else rng.choice(SINGLE) for _ in range(rng.randrange(most + 1))]
    out = {}
    for name in ("must", "should", "must_not"):
        if rng.random() < 0.5:
            out[name] = some(3)
    if rng.random() < 0.3:
        conditions = some(4)
        out["min_should"] = {"conditions": conditions, "min_count": rng.randrange(len(conditions) + 2)}
    return out


def filters():
    rng = random.Random(7)
    return [{"must": [c]} for c in SINGLE] + [{"must_not": [c]} for c in SINGLE] + [combined(rng) for _ in range(200)]


def questions():
    strict = {"strict_mode_config": {"enabled": True, "write_rate_limit": COUNT}}
    yield ("PUT", ROOT, {"vectors": {n: {"size": 2, "distance": "Dot"} for n in "ab"}, "optimizers_config": {"default_segment_number": 1}})
    yield ("PUT", f"{P}{W}", {"points": [point(i) for i in range(COUNT)]})
    for key, kind in INDEXES.items():
        yield ("PUT", f"{ROOT}/index{W}", {"field_name": key, "field_schema": kind})
    for f in filters():
        yield ("PATCH", ROOT, strict)
        yield ("POST", f"{P}/payload/delete{W}", {"keys": ["none"], "filter": f})
        yield ("POST", f"{P}/delete{W}", {"points": list(range(100, 100 + COUNT))})
    yield ("DELETE", ROOT, None)


REQUESTS = list(questions())
