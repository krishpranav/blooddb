"""Ask every address of Qdrant and BloodDB with every kind of key and token, and compare who may do what.

python3 tests/access.py record    # ask Qdrant, and keep its answers
python3 tests/access.py check     # ask BloodDB, and compare
python3 tests/access.py show      # print the kept answers
"""

import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import sys
import time
from pathlib import Path

from conformance import HTTP_PORT, ROOT, start

KEPT = Path(__file__).parent / "twin" / "answers" / "access.json"
SERVICE = Path(__file__).parent / "twin" / "service_requests.json"
FOLDER = ROOT / ".data" / "twin" / "access"
JSON = {"content-type": "application/json"}
KEY, ALT_KEY, READ_KEY, SECRET = "the-key", "the-other-key", "the-key-for-reading", "the-secret"
# The settings that servers are started with.
SETUPS = {
    "all keys": {"API_KEY": KEY, "ALT_API_KEY": ALT_KEY, "READ_ONLY_API_KEY": READ_KEY, "JWT_RBAC": "true"},
    "one key": {"API_KEY": KEY, "JWT_RBAC": "true"},
    "own secret": {"API_KEY": KEY, "ALT_JWT_SECRET": SECRET, "JWT_RBAC": "true", "JWT_REQUIRE_ACCESS_CLAIM": "true"},
    "two secrets": {"API_KEY": KEY, "JWT_SECRET": ALT_KEY, "ALT_JWT_SECRET": SECRET, "JWT_RBAC": "true"},
    "no tokens": {"API_KEY": KEY, "READ_ONLY_API_KEY": READ_KEY},
    "only for reading": {"READ_ONLY_API_KEY": READ_KEY, "JWT_RBAC": "true"},
    "secrets without keys": {"JWT_SECRET": SECRET, "JWT_RBAC": "true"},
    "empty keys": {"API_KEY": "", "READ_ONLY_API_KEY": "", "JWT_RBAC": "true"},
}


def coded(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def part(x: object) -> str:
    return coded(x if isinstance(x, bytes) else json.dumps(x).encode())


def token(claims: object, secret: str = KEY, alg: str = "HS256", head: object = None) -> str:
    """A JSON web token."""
    signed = f"{part({'alg': alg, 'typ': 'JWT'} if head is None else head)}.{part(claims)}"
    method = {"HS256": hashlib.sha256, "HS512": hashlib.sha512}.get(alg)
    return f"{signed}.{coded(hmac.new(secret.encode(), signed.encode(), method).digest()) if method else ''}"


def with_other_last_bits(text: str) -> str:
    """The same bytes, but the bits that are left over in the last letter aren't zero."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    return text[:-1] + letters[letters.index(text[-1]) + 1]


def to(name: str, access: str) -> dict:
    return {"access": [{"collection": name, "access": access}]}


# Where BloodDB answers differently on purpose: who asks, how the question begins, and why.
MEANT = [
    ("access by lists", "", "an entry of `access` has to be an object, like in Qdrant's documentation"),
    ("method of a wrong kind", "", "the method in the head has to be a text, as the standard says"),
    ("", "GET / ", "the version is BloodDB's own"),
]
# Addresses that BloodDB doesn't have yet. Nobody gets anything there.
NOT_YET = re.compile(r"/snapshots/|/snapshot/")

# For these, every address is asked.
PEOPLE = {
    "nobody": {},
    "wrong key": {"api-key": "nope"},
    "key": {"api-key": KEY},
    "key for reading": {"api-key": READ_KEY},
    "token m": {"authorization": f"Bearer {token({'access': 'm'})}"},
    "token r": {"authorization": f"Bearer {token({'access': 'r'})}"},
    "token c:r": {"authorization": f"Bearer {token(to('c', 'r'))}"},
    "token c:rw": {"authorization": f"Bearer {token(to('c', 'rw'))}"},
    "token c:prw": {"authorization": f"Bearer {token(to('c', 'prw'))}"},
    "token d:rw": {"authorization": f"Bearer {token(to('d', 'rw'))}"},
    "token other:rw": {"authorization": f"Bearer {token(to('also', 'rw'))}"},
    "token nothing": {"authorization": f"Bearer {token({'access': []})}"},
}


def claims() -> dict[str, dict]:
    """Headers that are only tried with a few addresses."""
    now = int(time.time())
    exists = {"collection": "c", "matches": [{"key": "city", "value": "x"}]}
    bearer = {
        "other key": ALT_KEY,
        "key as token": KEY,
        "key for reading as token": READ_KEY,
        "signed with the other key": token({"access": "r"}, ALT_KEY),
        "signed with the key for reading": token({"access": "r"}, READ_KEY),
        "signed with the secret": token({"access": "r"}, SECRET),
        "signed with the secret, no access": token({}, SECRET),
        "signed with the secret, a subject": token({"subject": "me", "sub": "x"}, SECRET),
        "signed with another secret": token({"access": "r"}, "secret"),
        "no access, signed with the other key": token({}, ALT_KEY),
        "expired": token({"access": "m", "exp": now - 60}),
        "expired, a few seconds ago": token({"access": "m", "exp": now - 10}),
        "expired and wrongly signed": token({"access": "m", "exp": now - 60}, "secret"),
        "not expired": token({"access": "m", "exp": now + 600}),
        "expires at a fraction": token({"access": "m", "exp": now + 600.5}),
        "expires at a text": token({"access": "m", "exp": str(now + 600)}),
        "expires at null": token({"access": "m", "exp": None}),
        "expires before 1970": token({"access": "m", "exp": -5}),
        "not valid yet": token({"access": "m", "nbf": now + 600}),
        "for somebody else": token({"access": "m", "aud": "x", "iss": "y", "iat": now + 600, "more": [1]}),
        "another method": token({"access": "m"}, alg="HS512"),
        "no method": token({"access": "m"}, alg="none"),
        "no access": token({}),
        "no access, with a subject": token({"sub": "inference", "subject": "me"}),
        "access null": token({"access": None}),
        "access unknown": token({"access": "w"}),
        "access to nothing": token({"access": []}),
        "access unknown for one": token({"access": [{"collection": "c", "access": "m"}]}),
        "access without a kind": token({"access": [{"collection": "c"}]}),
        "access with more": token({"access": [{"collection": "c", "access": "r", "more": 1}]}),
        "access twice": token({"access": [{"collection": "c", "access": "r"}, {"collection": "c", "access": "rw"}]}),
        "access with payload": token({"access": [{"collection": "c", "access": "r", "payload": {"a": 1}}]}),
        "access with payload null": token({"access": [{"collection": "c", "access": "r", "payload": None}]}),
        "two problems": token({"access": [{"collection": "c", "access": "r", "payload": {}}, {"collection": "c", "access": "r", "payload": {}}]}),
        "a value that exists": token({"access": "r", "value_exists": exists}),
        "a value that doesn't exist": token({"access": "r", "value_exists": {**exists, "matches": [{"key": "city", "value": "z"}]}}),
        "a number that exists": token({"access": "r", "value_exists": {**exists, "matches": [{"key": "n", "value": 1}, {"key": "city", "value": "x"}]}}),
        "values that don't exist together": token(
            {"access": "r", "value_exists": {**exists, "matches": [{"key": "n", "value": 2}, {"key": "city", "value": "x"}]}}
        ),
        "no values have to exist": token({"access": "r", "value_exists": {**exists, "matches": []}}),
        "a value in no collection": token({"access": "r", "value_exists": {**exists, "collection": "gone"}}),
        "a value without a collection": token({"access": "r", "value_exists": {"matches": []}}),
        "a value of no kind": token({"access": "r", "value_exists": {**exists, "matches": [{"key": "n", "value": 1.5}]}}),
        "value null": token({"access": "r", "value_exists": None}),
        "subject of a wrong kind": token({"access": "r", "subject": 1}),
        "claims are a list": token(["m"]),
        "claims are a text": token("m"),
        "two parts": token({"access": "m"}).rsplit(".", 1)[0],
        "four parts": token({"access": "m"}) + ".x",
        "small method": token({"access": "m"}, head={"alg": "hs256"}),
        "only a method": token({"access": "m"}, head={"alg": "HS256"}),
        "another type": token({"access": "m"}, head={"alg": "HS256", "typ": "x"}),
        "type of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "typ": 1}),
        "more in the head": token({"access": "m"}, head={"alg": "HS256", "kid": "a", "more": [1], "cty": "x"}),
        "kid of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "kid": 1}),
        "crit": token({"access": "m"}, head={"alg": "HS256", "crit": ["x"]}),
        "crit of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "crit": "x"}),
        "b64": token({"access": "m"}, head={"alg": "HS256", "b64": False}),
        "b64, true": token({"access": "m"}, head={"alg": "HS256", "b64": True}),
        "b64 of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "b64": 1}),
        "b64 null": token({"access": "m"}, head={"alg": "HS256", "b64": None}),
        "crit about b64": token({"access": "m"}, head={"alg": "HS256", "b64": True, "crit": ["b64"]}),
        "crit about b64, which isn't there": token({"access": "m"}, head={"alg": "HS256", "crit": ["b64"]}),
        "crit about b64 twice": token({"access": "m"}, head={"alg": "HS256", "b64": True, "crit": ["b64", "b64"]}),
        "crit about b64 and false": token({"access": "m"}, head={"alg": "HS256", "b64": False, "crit": ["b64"]}),
        "crit about nothing": token({"access": "m"}, head={"alg": "HS256", "crit": []}),
        "crit null": token({"access": "m"}, head={"alg": "HS256", "crit": None}),
        "x5c": token({"access": "m"}, head={"alg": "HS256", "x5c": ["a"], "x5t#S256": "b", "jku": "c", "url": "d"}),
        "x5c of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "x5c": "a"}),
        "x5t of a wrong kind": token({"access": "m"}, head={"alg": "HS256", "x5t#S256": 1}),
        "nonce, zip and enc": token({"access": "m"}, head={"alg": "HS256", "nonce": "a", "zip": "DEF", "enc": "A128GCM"}),
        "an unknown enc": token({"access": "m"}, head={"alg": "HS256", "enc": "x"}),
        "an unknown zip": token({"access": "m"}, head={"alg": "HS256", "zip": "x"}),
        "a key in the head": token({"access": "m"}, head={"alg": "HS256", "jwk": {"kty": "oct", "k": "AAAA"}}),
        "a bad key in the head": token({"access": "m"}, head={"alg": "HS256", "jwk": {"kty": "x"}}),
        "a key that's no object in the head": token({"access": "m"}, head={"alg": "HS256", "jwk": "x"}),
        "type null": token({"access": "m"}, head={"alg": "HS256", "typ": None, "kid": None}),
        "method twice": token({"access": "m"}, head=b'{"alg":"HS256","alg":"HS256"}'),
        "more twice": token({"access": "m"}, head=b'{"alg":"HS256","a":1,"a":2}'),
        "more behind the head": token({"access": "m"}, head=b'{"alg":"HS256"} x'),
        "method null": token({"access": "m"}, head={"alg": None}),
        "method of a wrong kind": token({"access": "m"}, head={"alg": {"HS256": None}}),
        "expires at 1e10": token(b'{"access":"m","exp":1e10}'),
        "expires at 99999999999.0": token(b'{"access":"m","exp":99999999999.0}'),
        "expires twice": token(b'{"access":"m","exp":99999999999,"exp":99999999999}'),
        "no method in the head": token({"access": "m"}, head={"typ": "JWT"}),
        "head is a list": token({"access": "m"}, head=["JWT", "HS256"]),
        "head isn't json": token({"access": "m"}, head=b"{"),
        "claims aren't json": token(b"{"),
        "claims with more behind": token(b'{"access":"m"} x'),
        "claims with spaces": token(b' {"access": "m"}\n'),
        "claims aren't text": token(b'{"access":"m","subject":"\xff"}'),
        "access twice in the claims": token(b'{"access":"m","access":"r"}'),
        "no claims": token(b""),
        "expired, signed with the other key": token({"access": "m", "exp": now - 60}, ALT_KEY),
        "expires with a big number": token({"access": "m", "exp": 1 << 63}),
        "expires with a number that's too big": token({"access": "m", "exp": 1 << 64}),
        "not valid yet, as a text": token({"access": "m", "nbf": "x"}),
        "issuer of a wrong kind": token({"access": "m", "iss": 1, "aud": 2, "sub": None}),
        "sub of a wrong kind": token({"access": "m", "sub": 1}),
        "access as an object": token({"access": {"collection": "c", "access": "r"}}),
        "access to a list of texts": token({"access": ["r"]}),
        "access with big letters": token({"access": "R"}),
        "access by lists": token({"access": [["c", "r"]]}),
        "access to an empty name": token({"access": [{"collection": "", "access": "r"}]}),
        "signature with other last bits": with_other_last_bits(token({"access": "m"})),
        "claims with other last bits": ".".join(with_other_last_bits(x) if i == 1 else x for i, x in enumerate(token({"access": "m", "a": 1}).split("."))),
        "slashes and plus": token({"access": "m", "subject": "???>>>"}).replace("_", "/").replace("-", "+"),
        "only dots": "..",
        "one dot": "a.b",
        "a space in it": token({"access": "m"}).replace(".", " .", 1),
        "a value at a bad path": token({"access": "r", "value_exists": {**exists, "matches": [{"key": "a[", "value": 1}]}}),
        "a value that's true": token({"access": "r", "value_exists": {**exists, "matches": [{"key": "city", "value": True}]}}),
        "a value and no access": token({"value_exists": {**exists, "matches": [{"key": "city", "value": "z"}]}}),
        "a value, by another name": token({"access": "r", "value_exists": {**exists, "collection": "also"}}),
        "padded": token({"access": "m"}) + "=",
        "a letter more": token({"access": "m"}) + "A",
        "spaces after it": token({"access": "m"}) + "  ",
        "nothing": "",
    }
    found = {name: {"authorization": f"Bearer {value}"} for name, value in bearer.items()}
    good = token({"access": "m"})
    return {
        **found,
        "small letters": {"authorization": f"bearer {good}"},
        "two spaces": {"authorization": f"Bearer  {good}"},
        "no kind": {"authorization": good},
        "basic": {"authorization": "Basic dGhlLWtleTo="},
        "token as key": {"api-key": good},
        "empty key": {"api-key": ""},
        "empty key and a token": {"api-key": "", "authorization": f"Bearer {good}"},
        "wrong key and a token": {"api-key": "nope", "authorization": f"Bearer {good}"},
        "key and a wrong token": {"api-key": KEY, "authorization": "Bearer nope"},
        "key with big letters": {"api-key": KEY.upper()},
        "key and more": {"api-key": KEY + "x"},
        "part of the key": {"api-key": KEY[:-1]},
        "key not in ascii": {"api-key": "caf\u00e9"},
        "key not in ascii and a token": {"api-key": "caf\u00e9", "authorization": f"Bearer {good}"},
    }


A_FEW = [
    ("GET", "/collections", None),
    ("GET", "/collections/c/exists", None),
    ("PUT", "/collections/c/points?wait=true", {"points": [{"id": 1, "vector": [1, 2], "payload": {"city": "x", "n": 1}}]}),
    ("GET", "/quotas", None),
    ("GET", "/healthz", None),
]

V = {"size": 2, "distance": "Dot"}
LOOKUP = {"collection": "d", "vector": None}
IN = "/collections/{}"
READS = {
    "points": {"ids": [1]}, "points/scroll": {"limit": 1}, "points/count": {}, "facet": {"key": "city"},
    "points/search": {"vector": [1, 2], "limit": 1}, "points/search/batch": {"searches": [{"vector": [1, 2], "limit": 1}]},
    "points/search/groups": {"vector": [1, 2], "limit": 1, "group_by": "city", "group_size": 1},
    "points/search/matrix/pairs": {"sample": 2, "limit": 1}, "points/search/matrix/offsets": {"sample": 2, "limit": 1},
    "points/recommend": {"positive": [1], "limit": 1}, "points/recommend/batch": {"searches": [{"positive": [1], "limit": 1}]},
    "points/recommend/groups": {"positive": [1], "limit": 1, "group_by": "city", "group_size": 1},
    "points/discover": {"target": 1, "limit": 1}, "points/discover/batch": {"searches": [{"target": 1, "limit": 1}]},
    "points/query": {"limit": 1}, "points/query/batch": {"searches": [{"limit": 1}]},
    "points/query/groups": {"query": [1, 2], "group_by": "city", "limit": 1, "group_size": 1},
}  # fmt: skip
# The same with another collection that's looked into.
ELSEWHERE = {
    "points/recommend": {"positive": [1], "limit": 1, "lookup_from": LOOKUP},
    "points/recommend/batch": {"searches": [{"positive": [1], "limit": 1}, {"positive": [1], "limit": 1, "lookup_from": LOOKUP}]},
    "points/recommend/groups": {"positive": [1], "limit": 1, "group_by": "city", "group_size": 1, "with_lookup": "d"},
    "points/discover": {"target": 1, "limit": 1, "lookup_from": LOOKUP},
    "points/query": {"query": 1, "limit": 1, "lookup_from": LOOKUP},
    "points/query/batch": {"searches": [{"prefetch": {"query": 1, "lookup_from": LOOKUP}, "query": [1, 2], "limit": 1}]},
    "points/query/groups": {"query": [1, 2], "group_by": "city", "limit": 1, "group_size": 1, "with_lookup": {"collection": "d"}},
    "points/search/groups": {"vector": [1, 2], "limit": 1, "group_by": "city", "group_size": 1, "with_lookup": {"collection": "gone"}},
}
CHANGES = [
    ("PUT", "points", {"points": [{"id": 1, "vector": [1, 2], "payload": {"city": "x", "n": 1}}]}), ("POST", "points/delete", {"points": [99]}), ("PUT", "points/vectors", {"points": [{"id": 1, "vector": [1, 2]}]}),
    ("POST", "points/vectors/delete", {"points": [99], "vector": [""]}), ("POST", "points/payload", {"payload": {"m": 1}, "points": [1]}), ("PUT", "points/payload", {"payload": {"city": "x", "n": 1}, "points": [1]}),
    ("POST", "points/payload/delete", {"keys": ["m"], "points": [1]}), ("POST", "points/payload/clear", {"points": [99]}), ("PUT", "index", {"field_name": "city", "field_schema": "keyword"}), ("DELETE", "index/nope", None),
    ("POST", "points/batch", {"operations": [{"delete": {"points": [99]}}]}), ("PUT", "vectors/v", {"dense": {"size": 2, "distance": "Dot"}}), ("DELETE", "vectors/v", None),
]  # fmt: skip


def about_one(name: str) -> list[tuple]:
    """Everything that can be asked about a collection, without losing anything that matters."""
    at = IN.format(name)
    return [
        *(
            ("GET", f"{at}{x}", None)
            for x in (
                "",
                "/exists",
                "/aliases",
                "/cluster",
                "/optimizations",
                "/memory",
                "/shards",
                "/snapshots",
                "/snapshots/x",
                "/shards/0/snapshots",
                "/shards/0/snapshots/x",
            )
        ),
        *(("POST", f"{at}/{x}", body) for x, body in READS.items()),
        *(("POST", f"{at}/shards/0/{x}", body) for x, body in list(READS.items())[:3]),
        *((method, f"{at}/{x}?wait=true", body) for method, x, body in CHANGES),
        ("PATCH", at, {}),
        ("PUT", at, {"vectors": V}),
        ("POST", f"{at}/cluster", {"replicate_shard": {"shard_id": 0, "to_peer_id": 1, "from_peer_id": 2}}),
        ("PUT", f"{at}/shards", {"shard_key": "a"}),
        ("POST", f"{at}/shards/delete", {"shard_key": "a"}),
        ("POST", f"{at}/shards/0/cleanup", None),
        ("POST", f"{at}/truncate_unapplied_wal", None),
        ("DELETE", f"{at}/snapshots/x", None),
        ("PUT", f"{at}/snapshots/recover", {"location": "file:///nope"}),
        ("PUT", f"{at}/shards/0/snapshots/recover", {"location": "file:///nope"}),
        ("DELETE", f"{at}/shards/0/snapshots/x", None),
        ("GET", f"{at}/shards/0/snapshot/partial/manifest", None),
    ]


def about_the_server(how: str) -> list[tuple]:
    """Requests that aren't about a collection: method, address and body."""
    return [tuple(q) for q in json.loads(SERVICE.read_text())[how]]


def nested(depth: int) -> dict:
    x: dict = {"query": [1, 2]}
    for _ in range(depth):
        x = {"prefetch": x}
    return x


def with_trouble() -> list[tuple]:
    """Questions that have something else wrong with them. What is looked at first: who asks, or what?"""
    at, words = "/collections/c", {"text": "red cat", "model": "m"}
    deep: dict = {"a": 1}
    for _ in range(200):
        deep = {"a": deep}
    broken = [(method, path.split("?")[0], "{") for method, path, body in about_one("c") if body is not None]
    odd = [(method, path.split("?")[0] + "?timeout=x&wait=maybe&with=x&completed_limit=x", body) for method, path, body in about_one("c")]
    return [
        *broken, *odd,
        *about_the_server("with something wrong"),
        ("POST", f"{at}/points/scroll", {"limit": 0}), ("GET", "/collections/a%2Fb", None), ("POST", f"{at}/points/query?timeout=0", {}), ("DELETE", "/collections/a%2Fb", None), ("PUT", "/collections/a%2Fb", {}), ("DELETE", f"{at}?timeout=0", None),
        ("PUT", at, {"vectors": {"size": 0, "distance": "Dot"}}), ("PATCH", at, {"vectors": {"x": {"hnsw_config": {"m": 4}}}}), ("PATCH", at, {"optimizers_config": {"deleted_threshold": 7}}),
        ("POST", "/collections/aliases", {"actions": [{"delete_alias": {"alias_name": "nope"}}]}), ("PUT", f"{at}/index", {"field_name": "a", "field_schema": "nope"}), ("DELETE", f"{at}/index/a%5B", None), ("PUT", f"{at}/vectors/v%2Fv", {"dense": V}),
        ("PUT", f"{at}/points", {"points": [{"id": 1, "vector": words}]}), ("PUT", f"{at}/points", {"points": [{"id": 1, "vector": [1, 2], "payload": deep}]}), ("PUT", f"{at}/points", {"points": [{"id": 1, "vector": [1]}]}),
        ("PUT", f"{at}/points/vectors", {"points": [{"id": 1, "vector": words}]}), ("POST", f"{at}/points/batch", {"operations": [{"upsert": {"points": [{"id": 1, "vector": words}]}}]}),
        ("POST", f"{at}/points/batch", {"operations": [{"upsert": {"points": [{"id": 1, "vector": [1, 2], "payload": deep}]}}]}),
        ("POST", f"{at}/points/batch", {"operations": []}), ("POST", "/collections/gone/points/batch", {"operations": []}), ("POST", "/collections/gone/points/query/batch", {"searches": []}),
        ("POST", f"{at}/points/delete", {"points": [1], "shard_key": "a"}), ("PUT", f"{at}/points/payload", {"payload": {"a": 1}}),
        ("POST", f"{at}/points/query", {"query": words}), ("POST", f"{at}/points/query", nested(70)), ("POST", f"{at}/points/query", {"prefetch": {"query": words}}), ("POST", f"{at}/points/query", {"query": 77}),
        ("POST", f"{at}/points/query", {"query": [1]}), ("POST", f"{at}/points/query", {"using": "x"}),
        ("POST", f"{at}/points/query", {"query": {"fusion": "rrf"}}), ("POST", f"{at}/points/query/batch", {"searches": [{"query": words}]}), ("POST", f"{at}/points/query/batch", {"searches": []}), ("POST", f"{at}/points/query/groups", {"query": words, "group_by": "city"}),
        ("POST", f"{at}/points/scroll", {"order_by": "n", "offset": 1}), ("POST", f"{at}/points/scroll", {"order_by": "n"}), ("POST", f"{at}/points/scroll", {"shard_key": "a"}), ("GET", f"{at}/points/x", None), ("GET", f"{at}/points/1", None), ("GET", f"{at}/points/1?timeout=0", None),
        ("POST", f"{at}/points/recommend", {"limit": 1}), ("POST", f"{at}/points/recommend", {"positive": [77], "limit": 1}), ("POST", f"{at}/points/recommend/batch", {"searches": []}), ("POST", f"{at}/points/discover", {"limit": 1}), ("POST", f"{at}/points/search", {"vector": [1], "limit": 1}),
        ("POST", f"{at}/points/search/matrix/pairs", {"sample": 1}), ("POST", f"{at}/facet", {"key": "n"}), ("POST", f"{at}/shards/x/points", {"ids": [1]}), ("POST", f"{at}/shards/7/points/count", {}), ("POST", f"{at}/shards/7/cleanup", None),
        ("GET", f"{at}/shards/x/snapshots", None), ("GET", f"{at}/shards/7/snapshots", None),
        ("GET", f"{at}/optimizations?with=x", None), ("POST", f"{at}/truncate_unapplied_wal?wait=false", None), ("POST", f"{at}/cluster", {}),
    ]  # fmt: skip


def questions() -> list[tuple]:
    elsewhere = [("POST", f"/collections/c/{x}", body) for x, body in ELSEWHERE.items()]
    others = [
        *(("GET", f"/collections/also{x}", None) for x in ("", "/aliases", "/exists", "/cluster", "/shards")), ("POST", "/collections/also/points/scroll", {"limit": 1}),
        ("PUT", "/collections/also/index", {"field_name": "city", "field_schema": "keyword"}), ("POST", "/collections/also/points/query", {"query": 1, "lookup_from": {"collection": "also"}}),
        ("POST", "/collections/c/points/query/groups", {"query": [1, 2], "group_by": "city", "limit": 1, "group_size": 1, "with_lookup": "d2"}),
    ]  # fmt: skip
    gone = [q for q in about_one("gone") if q[0] != "PUT" or q[1] != "/collections/gone"]
    return [*about_the_server("as they should be"), *others, *about_one("c"), *gone, *elsewhere, *with_trouble()]


def outline(x: dict) -> str:
    """Which parts of a report there are, and which collections are in it."""
    found = x["collections"]
    names = [c.get("id", "-") for c in found.get("collections") or []]
    return json.dumps([sorted(x), found["number_of_collections"], sorted(names)])


class Client:
    """Keeps its connection: with a new one for each of so many requests, the system would run out of ports."""

    def __init__(self, port: int) -> None:
        self.connection = http.client.HTTPConnection("127.0.0.1", port, timeout=60)

    def ask(self, method: str, path: str, body: object, headers: dict[str, str]) -> list:
        """The status, the kind and the text of an answer, without numbers that are always different."""
        data = None if body is None else body.encode() if body == "{" else json.dumps(body).encode()
        raw = {name: value.encode() for name, value in headers.items()}
        self.connection.request(method, path, data, {**(JSON if data is not None else {}), **raw})
        r = self.connection.getresponse()
        # Folders have other names here and there.
        text = r.read().decode(errors="replace").replace(str(FOLDER), "FOLDER")
        if text.startswith("access["):
            text = "".join(sorted(re.split(r"(?=access\[)", text)))
        for name in ("time", "operation_id", "resident_memory_percent", "disk_usage_percent", "peer_id", "version", "idle_segments"):
            text = re.sub(rf'"{name}":[0-9.e-]+', f'"{name}":0', text)
        if r.status == 200 and path.startswith("/profiler/slow_requests"):
            text = "…"
        # There's never anything to clean up or to drop. Qdrant says how far it is with that.
        if r.status == 200 and "/cleanup" in path:
            text = text.replace("acknowledged", "completed")
        if r.status == 200 and "/truncate_unapplied_wal" in path:
            text = re.sub(r'"result":\d+', '"result":0', text)
        if r.status == 200 and path.startswith("/telemetry"):
            text = outline(json.loads(text)["result"])
        return [r.status, r.headers.get("content-type"), text if r.status >= 300 or len(text) < 400 else "…"]


def fill(c: Client) -> None:
    for name in ("c", "d"):
        for method, path, body in (
            ("PUT", "", {"vectors": V}),
            ("PUT", "/index?wait=true", {"field_name": "city", "field_schema": "keyword"}),
            (
                "PUT",
                "/points?wait=true",
                {"points": [{"id": 1, "vector": [1, 2], "payload": {"city": "x", "n": 1}}, {"id": 2, "vector": [2, 1], "payload": {"city": "y", "n": 2}}]},
            ),
        ):
            answer = c.ask(method, f"/collections/{name}{path}", body, {"api-key": KEY})
            assert answer[0] == 200, answer
    c.ask(
        "POST",
        "/collections/aliases",
        {"actions": [{"create_alias": {"collection_name": "c", "alias_name": "also"}}, {"create_alias": {"collection_name": "d", "alias_name": "d2"}}]},
        {"api-key": KEY},
    )


def ask_all(setup: str) -> dict[str, dict[str, list]]:
    """What everybody gets for every question."""
    c, answers = Client(HTTP_PORT), {}
    asked = [(who, h, questions()) for who, h in PEOPLE.items()] if setup == "all keys" else []
    for who, headers, all_questions in [*asked, *((who, h, A_FEW) for who, h in claims().items())]:
        for method, path, body in all_questions:
            question = f"{method} {path}" + ("" if body is None else f" {json.dumps(body)}")
            answers.setdefault(question, {})[who] = c.ask(method, path, body, headers)
    return answers


def run(server: str) -> dict[str, dict]:
    found = {}
    for setup, settings in SETUPS.items():
        os.environ.update({f"QDRANT__SERVICE__{name}": value for name, value in settings.items()})
        process = start(server, FOLDER)
        try:
            if "API_KEY" in settings or "READ_ONLY_API_KEY" not in settings:
                fill(Client(HTTP_PORT))
            found[setup] = ask_all(setup)
        finally:
            process.terminate()
            process.wait()
            for name in settings:
                del os.environ[f"QDRANT__SERVICE__{name}"]
    return found


def packed(answers: dict[str, dict[str, list]]) -> dict[str, list]:
    """Every different answer to a question once, with everybody who gets it."""
    out = {}
    for question, by_person in answers.items():
        groups: dict[str, list[str]] = {}
        for who, answer in by_person.items():
            groups.setdefault(json.dumps(answer), []).append(who)
        out[question] = [[json.loads(answer), people] for answer, people in groups.items()]
    return out


def unpacked(kept: dict[str, list]) -> dict[str, dict[str, list]]:
    return {question: {who: answer for answer, people in groups for who in people} for question, groups in kept.items()}


def is_meant(who: str, question: str) -> bool:
    return any(who.startswith(w) and f"{question} ".startswith(q) for w, q, _ in MEANT)


def compare(kept: dict[str, dict], found: dict[str, dict]) -> int:
    asked = missed = meant = missing = 0
    for setup, questions_kept in kept.items():
        for question, by_person in unpacked(questions_kept).items():
            for who, theirs in by_person.items():
                ours = found[setup][question][who]
                asked += 1
                if theirs == ours:
                    continue
                if is_meant(who, question):
                    meant += 1
                    continue
                if NOT_YET.search(question) and ours == [404, None, ""]:
                    missing += 1
                    continue
                missed += 1
                print(f"{setup} | {who} | {question}\n  Qdrant:  {json.dumps(theirs)[:400]}\n  BloodDB: {json.dumps(ours)[:400]}")
    print(f"{asked} requests, {missed} different, {meant} on purpose, {missing} about parts that are still missing")
    return missed


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("record", "check", "show"):
        print(__doc__)
        return 2
    if sys.argv[1] == "show":
        for setup, answers in json.loads(KEPT.read_text()).items():
            for question, groups in answers.items():
                for answer, people in groups:
                    print(f"{setup} | {question} | {answer[0]} {answer[2]} | {', '.join(people)}")
        return 0
    found = run("qdrant" if sys.argv[1] == "record" else "blooddb")
    if sys.argv[1] == "check":
        return 1 if compare(json.loads(KEPT.read_text()), found) else 0
    KEPT.write_text(json.dumps({setup: packed(answers) for setup, answers in found.items()}, separators=(",", ":")).replace('],"', '],\n"') + "\n")
    print(f"{sum(len(people) for answers in found.values() for people in answers.values())} answers kept")
    return 0


if __name__ == "__main__":
    sys.exit(main())
