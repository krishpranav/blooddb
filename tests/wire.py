"""Send unusual HTTP requests to Qdrant and BloodDB, byte by byte, and compare what comes back.

    python3 tests/wire.py record    # ask Qdrant, and keep its answers
    python3 tests/wire.py check     # ask BloodDB, and compare
    python3 tests/wire.py show      # print the kept answers

tests/twin.py compares what answers say. This is about how they get there: questions of browsers, compressed
bodies, bodies that are too long, old versions of HTTP, clients that stop in the middle, and closed connections.
"""

import gzip
import json
import os
import re
import socket
import sys
import time
import zlib
from pathlib import Path

from conformance import HTTP_PORT, ROOT, start

KEPT = Path(__file__).parent / "twin" / "answers" / "wire.json"
FOLDER = ROOT / ".data" / "twin" / "wire"
LIMIT_MB = 1
LIMIT = LIMIT_MB * 1024 * 1024
JSON = "content-type: application/json\r\n"
PAGE = "origin: http://page.example\r\n"
ASKED = "access-control-request-method: "
QUERY = b'{"limit": 2}'
SCROLL = "POST /collections/c/points/scroll"
# Longer than any of the times after which a server closes a quiet connection.
LONG_S = 12

# Where BloodDB answers differently on purpose, and why.
MEANT = {
    "broken gzip body": "the words for a broken body: what isn't gzip at all is called corrupt, not cut off",
    "expects to go on": "nobody has to be told to go on who has already sent everything",
    "http 1.0": "says that it closes the connection",
    "too long in chunks": "closes the connection instead of reading the rest",
}


def request(line: str, more: str = "", body: bytes = b"", has_length: bool = True) -> bytes:
    size = f"content-length: {len(body)}\r\n" if body and has_length else ""
    return f"{line} HTTP/1.1\r\nhost: 127.0.0.1\r\n{more}{size}\r\n".encode() + body


def chunked(line: str, parts: list[bytes]) -> bytes:
    body = b"".join(f"{len(p):x}\r\n".encode() + p + b"\r\n" for p in [*parts, b""])
    return request(line, JSON + "transfer-encoding: chunked\r\n", body, False)


def questions_of_browsers() -> dict[str, bytes]:
    asked_headers = "access-control-request-headers: "
    return {
        "preflight": request("OPTIONS /collections", f"{PAGE}{ASKED}POST\r\n"),
        "preflight with headers": request("OPTIONS /collections/c/points/query", f"{PAGE}{ASKED}POST\r\n{asked_headers}content-type, Api-Key\r\n"),
        "preflight, no such address": request("OPTIONS /nowhere", f"{PAGE}{ASKED}PUT\r\n"),
        "preflight, strange method": request("OPTIONS /collections", f"{PAGE}{ASKED}BREW\r\n"),
        "preflight, no method word": request("OPTIONS /collections", f"{PAGE}{ASKED}a b\r\n"),
        "preflight, strange headers": request("OPTIONS /collections", f"{PAGE}{ASKED}GET\r\n{asked_headers}a b, ;\r\n"),
        "preflight, empty headers": request("OPTIONS /collections", f"{PAGE}{ASKED}GET\r\n{asked_headers}\r\n"),
        "preflight with gzip": request("OPTIONS /collections", f"{PAGE}{ASKED}POST\r\naccept-encoding: gzip\r\n"),
        "options without method": request("OPTIONS /collections", PAGE),
        "options without origin": request("OPTIONS /collections", f"{ASKED}POST\r\n"),
        "options alone": request("OPTIONS /collections"),
        "options star": request("OPTIONS *"),
        "get with origin": request("GET /collections", PAGE),
        "get with null origin": request("GET /collections", "origin: null\r\n"),
        "get with empty origin": request("GET /collections", "origin: \r\n"),
        "get with strange origin": request("GET /collections", "origin: a b\r\n"),
        "missing with origin": request("GET /collections/x", PAGE),
        "nowhere with origin": request("GET /nowhere", PAGE),
        "wrong method with origin": request("DELETE /collections", PAGE),
        "head with origin": request("HEAD /collections", PAGE),
        "head without a coding": request("HEAD /collections", "accept-encoding: identity;q=0\r\n"),
        "head of a good answer": request("HEAD /healthz"),
    }


def wishes_for_codings() -> dict[str, bytes]:
    codings = [
        "gzip", "deflate", "*", "identity", "gzip, deflate", "deflate, gzip;q=0.5", "gzip;q=0", "identity;q=0", "identity;q=0, gzip",
        "x-gzip", "foo", "foo, gzip", "", "gzip;q=x", "GZIP", "*;q=0", "identity, gzip;q=0.9", "identity;q=0.5, gzip",
    ]  # fmt: skip
    paths = ["/collections", "/collections/c/points/1", "/nowhere", "/collections/x"]
    return {f"accept {c!r} {path}": request(f"GET {path}", f"accept-encoding: {c}\r\n") for c in codings for path in paths}


def bodies() -> dict[str, bytes]:
    packed = {
        "gzip body": ("gzip", gzip.compress(QUERY)),
        "deflate body": ("deflate", zlib.compress(QUERY)),
        "broken gzip body": ("gzip", b"nothing"),
        "cut gzip body": ("gzip", gzip.compress(QUERY)[:-12]),
        "raw deflate body": ("deflate", zlib.compress(QUERY)[2:-4]),
        "gzip body called GZIP": ("GZIP", gzip.compress(QUERY)),
        "empty gzip body": ("gzip", gzip.compress(b"")),
        "plain body called identity": ("identity", QUERY),
        "plain body called foo": ("foo", QUERY),
        "too long when unpacked": ("gzip", gzip.compress(QUERY + b" " * (LIMIT + 1))),
    }
    spaces = b" " * 0x10000
    return {
        **{name: request(SCROLL, f"{JSON}content-encoding: {coding}\r\n", body) for name, (coding, body) in packed.items()},
        "chunked body": chunked(SCROLL, [QUERY[:5], QUERY[5:]]),
        "expects to go on": request(SCROLL, f"{JSON}expect: 100-continue\r\n", QUERY),
        "said too long": request(SCROLL, f"{JSON}content-length: {LIMIT + 1}\r\n"),
        "just fits": request(SCROLL, JSON, QUERY.ljust(LIMIT)),
        "too long": request(SCROLL, JSON, QUERY.ljust(LIMIT + 1)),
        "much too long": request(SCROLL, JSON, QUERY.ljust(LIMIT * 2)),
        "too long in chunks": chunked(SCROLL, [spaces] * (LIMIT // len(spaces) + 2)),
        "too long for a get": request("GET /collections", JSON, b" " * (LIMIT + 1)),
        "too long for nowhere": request("POST /nowhere", JSON, b" " * (LIMIT + 1)),
    }


def connections() -> dict[str, bytes]:
    return {
        "no host": b"GET /collections HTTP/1.1\r\n\r\n",
        "http 1.0": b"GET /collections HTTP/1.0\r\n\r\n",
        "http 1.0 keep": b"GET /collections HTTP/1.0\r\nconnection: keep-alive\r\n\r\n",
        "close": request("GET /collections", "connection: close\r\n"),
        "whole address": request(f"GET http://127.0.0.1:{HTTP_PORT}/collections"),
        "two at once": request("GET /collections") * 2,
        "nonsense": b"hello\r\n\r\n",
        "bad header": request("GET /collections", "a b: c\r\n"),
        "http 3.1": b"GET /collections HTTP/3.1\r\nhost: a\r\n\r\n",
        "long address": request("GET /collections/" + "a" * 70000),
        "100 headers": request("GET /collections", "".join(f"x{i}: 1\r\n" for i in range(99))),
    }


def unfinished() -> dict[str, bytes]:
    """What a client sends before it goes quiet for a long time."""
    return {
        "half a head": b"GET /collections HTTP/1.1\r\nhost: ",
        "half a body": f"{SCROLL} HTTP/1.1\r\nhost: a\r\n{JSON}content-length: 12\r\n\r\n{{".encode(),
        "nothing at all": b"",
        "quiet after an answer": request("GET /collections"),
    }


def talk(data: bytes, wait_s: float) -> tuple[bytes, bool]:
    """What comes back, until nothing has come for `wait_s` or the server closes. And whether it closed."""
    got = b""
    with socket.create_connection(("127.0.0.1", HTTP_PORT), timeout=10) as s:
        s.sendall(data)
        s.settimeout(wait_s)
        while True:
            try:
                more = s.recv(1 << 20)
            except TimeoutError:
                return got, False
            except OSError:
                return got, True
            if not more:
                return got, True
            got += more


def without_chunks(body: bytes) -> bytes:
    out, at = b"", 0
    while True:
        line = body.index(b"\r\n", at)
        size = int(body[at:line], 16)
        if size == 0:
            return out
        out += body[line + 2 : line + 2 + size]
        at = line + 4 + size


def shown(raw: bytes, is_closed: bool) -> dict:
    """An answer without what doesn't matter: the time, the order of its first lines, and how its body travelled."""
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    headers = {}
    for name, _, value in (line.partition(": ") for line in lines[1:]):
        # A header that comes twice means the same as one with both values.
        headers[name.lower()] = f"{headers[name.lower()]}, {value}" if name.lower() in headers else value
    if headers.pop("transfer-encoding", "") == "chunked":
        body = without_chunks(body)
    coding = headers.pop("content-encoding", "")
    body = {"gzip": gzip.decompress, "deflate": zlib.decompress}.get(coding, bytes)(body)
    headers = {name: value for name, value in headers.items() if name not in ("date", "content-length")}
    vary = sorted(x for x in re.split(", *", headers.pop("vary", "")) if x not in ("", "accept-encoding"))
    allowed = sorted(re.split(", *", headers.pop("access-control-allow-methods", "")))
    text = re.sub(r'"time":[0-9.e-]+', '"time":0', body.decode("latin-1"))
    # An answer that follows in the same body has its own first lines.
    text = re.sub(r"\r\n\r\n", "\n", re.sub(r"(content-length|date|content-type|vary): [^\r]*\r\n", "", text))
    return {"first": lines[0], "headers": dict(sorted(headers.items())), "vary": vary, "methods": allowed, "body": text[:600], "closed": is_closed}


def ask_all() -> dict[str, dict]:
    talk(request("PUT /collections/c", JSON, b'{"vectors": {"size": 2, "distance": "Dot"}}'), 0.5)
    point = {"id": 1, "vector": [1, 2], "payload": {"text": "word " * 3000}}
    talk(request("PUT /collections/c/points?wait=true", JSON, json.dumps({"points": [point]}).encode()), 0.5)
    answers = {}
    for name, data in {**questions_of_browsers(), **wishes_for_codings(), **bodies(), **connections()}.items():
        answers[name] = shown(*talk(data, 1.0 if len(data) > 100_000 else 0.2))
    for name, data in unfinished().items():
        begin = time.monotonic()
        answers[name] = {**shown(*talk(data, LONG_S)), "seconds": time.monotonic() - begin}
    return answers


def is_same(theirs: dict, ours: dict) -> bool:
    """Whether two answers are the same. A connection may close some moments earlier or later."""
    if abs(theirs.get("seconds", 0) - ours.get("seconds", 0)) > 1.5:
        return False
    # Qdrant says that it closes the connection after a body that was too long, but waits for the client to do so.
    skipped = {"seconds", "closed"} if "larger than allowed" in theirs["body"] or theirs["headers"].get("connection") == "close" else {"seconds"}
    return {k: v for k, v in theirs.items() if k not in skipped} == {k: v for k, v in ours.items() if k not in skipped}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ("record", "check", "show"):
        print(__doc__)
        return 2
    if sys.argv[1] == "show":
        for name, answer in json.loads(KEPT.read_text()).items():
            print(f"{name}: {json.dumps(answer)}")
        return 0
    os.environ["QDRANT__SERVICE__MAX_REQUEST_SIZE_MB"] = str(LIMIT_MB)
    server = start("qdrant" if sys.argv[1] == "record" else "blooddb", FOLDER)
    try:
        answers = ask_all()
    finally:
        server.terminate()
        server.wait()
    if sys.argv[1] == "record":
        KEPT.write_text(json.dumps(answers, indent=1) + "\n")
        print(f"{len(answers)} answers kept")
        return 0
    kept = json.loads(KEPT.read_text())
    different = [name for name in kept if not is_same(kept[name], answers[name])]
    for name in different:
        if name not in MEANT:
            print(f"{name}\n  Qdrant:  {json.dumps(kept[name])[:600]}\n  BloodDB: {json.dumps(answers[name])[:600]}")
    missed = [name for name in different if name not in MEANT]
    print(f"{len(kept)} requests, {len(missed)} different, {len(different) - len(missed)} on purpose")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
