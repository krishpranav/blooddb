"""Points: putting them in, reading them, and changing their payloads and vectors."""

C = "/collections/p"
P = f"{C}/points"
W = "?wait=true"
U1, U2 = "550e8400-e29b-41d4-a716-446655440000", "0a0b0c0d-0000-0000-0000-000000000001"

ALL = [("POST", f"{P}/scroll", {"limit": 100, "with_vector": True})]


def then_all(*requests):
    """Each request, and everything there is after it."""
    return [x for request in requests for x in (request, *ALL)]


PUT_IN = [
    ("PUT", C, {"vectors": {"size": 4, "distance": "Dot"}}),
    *ALL,
    *then_all(
        ("PUT", P + W, {"points": [{"id": 1, "vector": [1, 2, 3, 4], "payload": {"z": 1, "a": {"b": [1, 2.5, None, "x"]}, "n": None}}]}),
        ("PUT", P + W, {"points": [{"id": 5, "vector": [0.1, 0.2, 0.3, 0.4]}, {"id": 3, "vector": [1e10, 1e-10, -0.0, 1.0000001], "payload": None}, {"id": 4, "vector": [0, 0, 0, 0], "payload": {}}]}),
        ("PUT", P + W, {"points": [{"id": U1, "vector": [1, 1, 1, 1], "payload": {"u": 1}}, {"id": U2.upper(), "vector": [1, 1, 1, 2]}, {"id": 18446744073709551615, "vector": [1, 1, 1, 3]}]}),
        ("PUT", P + W, {"points": [{"id": 7, "vector": [1, 1, 1, 1], "payload": {"first": True}}, {"id": 7, "vector": [2, 2, 2, 2], "payload": {"first": False}}]}),
        ("PUT", P + W, {"batch": {"ids": [10, 11], "vectors": [[1, 0, 0, 0], [0, 1, 0, 0]], "payloads": [{"x": 1}, None]}}),
        ("PUT", P + W, {"batch": {"ids": [12], "vectors": [[1, 0, 0, 0]]}}),
        ("PUT", P + W, {"batch": {"ids": [12, 13], "vectors": [[1, 0, 0, 0]]}}),
        ("PUT", P + W, {"batch": {"ids": [], "vectors": []}}),
        ("PUT", P + W, {"points": [{"id": 1, "vector": [9, 9, 9, 9]}]}),
        ("PUT", P + W, {"points": [{"id": 20, "vector": {"": [9, 9, 9, 9]}}]}),
        ("PUT", P + W, {"points": [{"id": 21, "vector": {}}]}),
        ("PUT", P + W, {"points": [{"id": 22, "vector": {"x": [1]}}]}),
        ("PUT", P + W, {"points": [{"id": 23, "vector": [1, 2, 3, 4, 5]}]}),
        ("PUT", P + W, {"points": [{"id": 24, "vector": {"indices": [1], "values": [1]}}]}),
        ("PUT", P + W, {"points": [{"id": 25, "vector": [[1, 2, 3, 4]]}]}),
        ("PUT", P + W, {"points": [{"id": 26, "vector": [[1, 2, 3, 4], [1, 2, 3, 5]]}]}),
        ("PUT", P, {"points": [{"id": 27, "vector": [1, 2, 3]}]}),
        ("PUT", P + "?wait=false", {"points": [{"id": 28, "vector": {"x": [1, 2, 3, 4]}}]}),
    ),
]

READ = [
    ("GET", f"{P}/1", None),
    ("GET", f"{P}/5", None),
    ("GET", f"{P}/{U1}", None),
    ("GET", f"{P}/{U1.replace('-', '')}", None),
    ("GET", f"{P}/2", None),
    ("GET", f"{P}/{U2[:-1]}7", None),
    ("GET", f"{P}/-1", None),
    ("GET", f"{P}/1.5", None),
    ("GET", f"{P}/18446744073709551615", None),
    ("GET", f"{P}/18446744073709551616", None),
    ("GET", f"{P}/01", None),
    ("POST", P, {"ids": [5, 1, 3]}),
    ("POST", P, {"ids": [5, 1, 5, 2, U1]}),
    ("POST", P, {"ids": []}),
    ("POST", P, {"ids": [5, 1, 3], "with_payload": True, "with_vector": True}),
    ("POST", P, {"ids": [5, 1, 3], "with_payload": False, "with_vectors": [""]}),
    ("POST", P, {"ids": [5, 1, 3], "with_payload": ["a.b", "z"], "with_vectors": ["x"]}),
    ("POST", P, {"ids": [7, 1, U1], "with_payload": {"exclude": ["first"]}}),
    ("POST", P, {"ids": [7, 1, U1], "with_payload": {"include": []}}),
    ("POST", P, {"ids": [7, 1, U1], "with_payload": []}),
    ("POST", P, {"ids": [7, 1, U1], "with_vector": []}),
    ("POST", "/collections/nope/points", {"ids": [1]}),
    ("GET", "/collections/nope/points/1", None),
    ("POST", f"{P}/scroll", {}),
    ("POST", f"{P}/scroll", {"limit": 2}),
    ("POST", f"{P}/scroll", {"limit": 2, "offset": 4}),
    ("POST", f"{P}/scroll", {"limit": 2, "offset": 6}),
    ("POST", f"{P}/scroll", {"limit": 2, "offset": U2}),
    ("POST", f"{P}/scroll", {"limit": 200, "offset": 18446744073709551615}),
    ("POST", f"{P}/scroll", {"limit": 3, "with_payload": False}),
    ("POST", f"{P}/scroll", {"limit": 3, "filter": {"must": [{"has_id": [3, 5, U1]}]}}),
    ("POST", f"{P}/count", {}),
    ("POST", f"{P}/count", {"exact": False}),
    ("POST", f"{P}/count", {"filter": {"must": [{"key": "x", "match": {"value": 1}}]}}),
    ("POST", f"{P}/count", {"filter": {"must": [{"key": "x", "match": {"value": 1}}]}, "exact": False}),
    ("GET", C, None),
]

PAYLOAD = then_all(
    ("POST", f"{P}/payload{W}", {"payload": {"p": 1}, "points": [1, 3]}),
    ("POST", f"{P}/payload{W}", {"payload": {"p": {"q": 2}}, "points": [1, 2, 3]}),
    ("POST", f"{P}/payload{W}", {"payload": {"r": 3}, "points": [1], "key": "p"}),
    ("POST", f"{P}/payload{W}", {"payload": {"r": 4}, "points": [1], "key": "p.new.deep"}),
    ("POST", f"{P}/payload{W}", {"payload": {"r": 5}, "filter": {"must": [{"key": "x", "match": {"value": 1}}]}}),
    ("POST", f"{P}/payload{W}", {"payload": {"both": 5}, "points": [4], "filter": {"must": [{"key": "x", "match": {"value": 1}}]}}),
    ("POST", f"{P}/payload{W}", {"payload": {"none": None}, "points": [4]}),
    ("POST", f"{P}/payload{W}", {"payload": {"none": None}, "points": []}),
    ("PUT", f"{P}/payload{W}", {"payload": {"only": 1}, "points": [1]}),
    ("PUT", f"{P}/payload{W}", {"payload": {"only": 2}, "points": [1], "key": "only"}),
    ("PUT", f"{P}/payload{W}", {"payload": {}, "points": [4]}),
    ("POST", f"{P}/payload/delete{W}", {"keys": ["first", "nope"], "points": [7]}),
    ("POST", f"{P}/payload/delete{W}", {"keys": ["p.q", "r"], "filter": {"must": [{"has_id": [3, 10]}]}}),
    ("POST", f"{P}/payload/clear{W}", {"points": [3, 99]}),
    ("POST", f"{P}/payload/clear{W}", {"filter": {"must": [{"has_id": [10]}]}}),
    ("POST", f"{P}/payload", {"payload": {"later": 1}, "points": [1]}),
    ("POST", "/collections/nope/points/payload", {"payload": {"later": 1}, "points": [1]}),
)

DELETE = then_all(
    ("POST", f"{P}/delete{W}", {"points": [1, 99]}),
    ("POST", f"{P}/delete{W}", {"points": []}),
    ("POST", f"{P}/delete{W}", {"filter": {"must": [{"has_id": [3, U1]}]}}),
    ("POST", f"{P}/delete{W}", {"filter": {}}),
    ("PUT", P + W, {"points": [{"id": 1, "vector": [1, 2, 3, 4]}]}),
)

M = "/collections/m"
MP = f"{M}/points"
MALL = [("POST", f"{MP}/scroll", {"limit": 100, "with_vector": True})]


def then_mall(*requests):
    return [x for request in requests for x in (request, *MALL)]


VECTORS = [
    ("PUT", M, {"vectors": {"d": {"size": 2, "distance": "Cosine"}, "m": {"size": 2, "distance": "Euclid", "multivector_config": {"comparator": "max_sim"}}, "b": {"size": 3, "distance": "Dot", "datatype": "uint8"}, "h": {"size": 2, "distance": "Manhattan", "datatype": "float16"}}, "sparse_vectors": {"s": {}, "t": {"index": {"datatype": "uint8"}}}}),
    *then_mall(
        ("PUT", MP + W, {"points": [{"id": 1, "vector": {"d": [3, 4], "m": [[1.5, 2], [3, 4.5]], "b": [1, 255, 300], "h": [0.1, 1000.5], "s": {"indices": [9, 2, 5], "values": [0.9, 0.2, 0.5]}, "t": {"indices": [1], "values": [2.5]}}}]}),
        ("PUT", MP + W, {"points": [{"id": 2, "vector": {"d": [0, 0], "m": [1, 2], "s": {"indices": [], "values": []}}}]}),
        ("PUT", MP + W, {"points": [{"id": 3, "vector": {"d": [0.6, 0.8]}}, {"id": 4, "vector": {}}, {"id": 5, "vector": {"b": [1.7, -5, 2]}}]}),
        ("PUT", MP + W, {"batch": {"ids": [6, 7], "vectors": {"d": [[1, 0], [0, 1]], "s": [{"indices": [1], "values": [1]}, {"indices": [2], "values": [2]}]}}}),
        ("PUT", MP + W, {"batch": {"ids": [6, 7], "vectors": {"d": [[1, 0]]}}}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"nope": [3, 4]}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": [3, 4]}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"d": [3, 4, 5]}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"s": [3, 4, 5]}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"d": {"indices": [1], "values": [1]}}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"m": [[1.5, 2], [1, 2, 3]]}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"m": [[1.5, 2, 3], [1, 2, 3]]}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"m": []}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"d": []}}]}),
        ("PUT", MP + W, {"points": [{"id": 8, "vector": {"d": [[1.5, 2]]}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"d": [1, 0]}}, {"id": 2, "vector": {"s": {"indices": [3], "values": [3]}}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"d": [1, 0]}}, {"id": 1, "vector": {"d": [0, 1], "h": [1, 1]}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"d": [5, 0]}}, {"id": 99, "vector": {"d": [0, 1]}}, {"id": 3, "vector": {"d": [0, 1]}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"nope": [5, 0]}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"d": [5, 0, 1]}}]}),
        ("PUT", f"{MP}/vectors{W}", {"points": [{"id": 1, "vector": {"d": [7, 7]}}, {"id": 3, "vector": {"d": [7, 7]}}], "update_filter": {"must": [{"has_id": [3]}]}}),
        ("POST", f"{MP}/vectors/delete{W}", {"points": [1, 3], "vector": ["d"]}),
        ("POST", f"{MP}/vectors/delete{W}", {"points": [1, 99], "vector": ["s", "h"]}),
        ("POST", f"{MP}/vectors/delete{W}", {"points": [1], "vector": ["nope"]}),
        ("POST", f"{MP}/vectors/delete{W}", {"filter": {"must": [{"has_id": [6]}]}, "vector": ["d"]}),
        ("POST", f"{MP}/vectors/delete{W}", {"filter": {"must": [{"has_id": [6]}]}, "points": [7], "vector": ["s"]}),
        ("POST", f"{MP}/vectors/delete{W}", {"vector": ["s"]}),
    ),
    ("POST", MP, {"ids": [1, 2, 7], "with_vector": ["d", "s"]}),
    ("POST", MP, {"ids": [1, 2, 7], "with_vector": ["nope"]}),
    ("POST", f"{MP}/count", {"filter": {"must": [{"has_vector": "d"}]}}),
    ("POST", f"{MP}/count", {"filter": {"must": [{"has_vector": "nope"}]}}),
]

BATCH = [
    ("PUT", "/collections/b", {"vectors": {"size": 2, "distance": "Dot"}}),
    ("POST", "/collections/b/points/batch?wait=true", {"operations": [
        {"upsert": {"points": [{"id": i, "vector": [i, i], "payload": {"n": i}} for i in range(1, 9)]}},
        {"delete": {"points": [2]}},
        {"set_payload": {"payload": {"s": 1}, "points": [1, 3]}},
        {"overwrite_payload": {"payload": {"o": 1}, "points": [4]}},
        {"delete_payload": {"keys": ["n"], "points": [5]}},
        {"clear_payload": {"points": [6]}},
        {"update_vectors": {"points": [{"id": 7, "vector": [70, 70]}]}},
        {"delete_vectors": {"points": [8], "vector": [""]}},
    ]}),
    ("POST", "/collections/b/points/scroll", {"with_vector": True}),
    ("POST", "/collections/b/points/batch?wait=true", {"operations": []}),
    ("POST", "/collections/b/points/batch?wait=true", {"operations": [{"delete": {"points": [1]}}, {"set_payload": {"payload": {"s": 1}, "points": [2]}}, {"delete": {"points": [3]}}]}),
    ("POST", "/collections/b/points/batch", {"operations": [{"delete": {"filter": {"must": [{"has_id": [4]}]}}}, {"clear_payload": {"filter": {}}}]}),
    ("POST", "/collections/b/points/scroll?wait=true", {"with_vector": True}),
    ("PUT", "/collections/b/points?wait=true", {"points": [{"id": i, "vector": [1, 1], "payload": {"m": i}} for i in (5, 50)], "update_mode": "insert_only"}),
    ("PUT", "/collections/b/points?wait=true", {"points": [{"id": i, "vector": [2, 2], "payload": {"m": i}} for i in (5, 51)], "update_mode": "update_only"}),
    ("PUT", "/collections/b/points?wait=true", {"points": [{"id": i, "vector": [3, 3], "payload": {"m": i}} for i in (5, 52, 50)], "update_filter": {"must": [{"key": "m", "match": {"value": 5}}]}}),
    ("PUT", "/collections/b/points?wait=true", {"points": [{"id": i, "vector": [4, 4], "payload": {"m": i}} for i in (5, 53, 50)], "update_filter": {"must": [{"key": "m", "match": {"value": 5}}]}, "update_mode": "update_only"}),
    ("PUT", "/collections/b/points?wait=true", {"points": [{"id": i, "vector": [5, 5], "payload": {"m": i}} for i in (5, 54, 50)], "update_filter": {"must": [{"key": "m", "match": {"value": 5}}]}, "update_mode": "insert_only"}),
    ("POST", "/collections/b/points/scroll", {"with_vector": True}),
    ("POST", "/collections/b/points/query", {"query": [1, 0], "with_payload": True, "with_vector": True}),
]

SEVERAL = [
    ("PUT", "/collections/three", {"vectors": {"size": 2, "distance": "Dot"}, "shard_number": 3}),
    ("PUT", "/collections/three/points?wait=true", {"points": [{"id": i, "vector": [i, i]} for i in range(40)]}),
    ("POST", "/collections/three/points/scroll", {"limit": 5}),
    ("POST", "/collections/three/points/scroll", {"limit": 5, "offset": 33}),
    ("POST", "/collections/three/points", {"ids": [30, 2, 11, 7]}),
    ("POST", "/collections/three/points/count", {}),
    ("POST", "/collections/three/points/delete?wait=true", {"points": [3, 4]}),
    ("POST", "/collections/three/points/query", {"query": [1, 0], "limit": 4}),
    ("PUT", "/collections/three/points?wait=true", {"points": [{"id": 100, "vector": [1, 0]}]}),
]

REQUESTS = PUT_IN + READ + PAYLOAD + DELETE + VECTORS + BATCH + SEVERAL

MEANT = {
    28: "Of two names that don't exist, Qdrant tells one by chance. BloodDB tells the first one.",
    72: "BloodDB also counts exactly if an estimate would do.",
}
