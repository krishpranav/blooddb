"""Send searches to a running database and measure speed and accuracy.

BloodDB and Qdrant are both tested through this file, with byte-for-byte identical requests in
Qdrant's REST format. Requests are built before the clock starts and answers are checked after it
stops. In between, a small program (src/tools/send.blood) does the sending: it needs far less of the
machine than Python would, so more is left for the database being tested.
"""

import json
import struct
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import psutil

SENDER = Path(__file__).resolve().parent.parent / "build" / "send"


@dataclass(frozen=True)
class Result:
    recall: float
    qps: float
    p50_ms: float
    p99_ms: float
    server_cpu_us: float
    searches: int


@dataclass(frozen=True)
class Sent:
    """What came of sending requests for a while."""

    elapsed: float
    times: np.ndarray
    answers: dict
    cpu: float


def request(port, path, body):
    """The bytes of one request."""
    payload = json.dumps(body).encode()
    head = f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
    return head.encode() + payload


def build_requests(port, collection, queries, limit, params, query_filter=None):
    requests = []
    for query in queries:
        body = {"query": [float(x) for x in query], "limit": limit, "with_payload": False}
        if params:
            body["params"] = params
        if query_filter:
            body["filter"] = query_filter
        requests.append(request(port, f"/collections/{collection}/points/query", body))
    return requests


def write_requests(requests, path):
    """The format is described in src/tools/send.blood."""
    with open(path, "wb") as f:
        f.write(struct.pack("<I", len(requests)))
        for request in requests:
            f.write(struct.pack("<I", len(request)))
            f.write(request)


def read_answers(path):
    """The time the whole run took, the time of each search, and the first answer to each request."""
    blob = Path(path).read_bytes()
    elapsed, count = struct.unpack_from("<QI", blob, 0)
    times = np.frombuffer(blob, dtype="<u8", count=count, offset=12)
    at = 12 + count * 8
    answers = {}
    (left,) = struct.unpack_from("<I", blob, at)
    at += 4
    for _ in range(left):
        index, length = struct.unpack_from("<II", blob, at)
        answers[index] = blob[at + 8 : at + 8 + length]
        at += 8 + length
    return elapsed / 1e9, times, answers


def ids_in(body):
    return [point["id"] for point in json.loads(body)["result"]["points"]]


def send(requests, server_pid, port=6333, clients=16, seconds=5.0):
    """Send the requests over and over on `clients` connections."""
    if not SENDER.exists():
        raise RuntimeError(f"build the sender first: blood build blooddb.tools.send.main -o {SENDER}")
    server = psutil.Process(server_pid)
    with tempfile.TemporaryDirectory() as folder:
        requests_file, answers_file = Path(folder) / "requests", Path(folder) / "answers"
        write_requests(requests, requests_file)
        cpu_before = sum(server.cpu_times()[:2])
        subprocess.run(
            [SENDER, str(port), str(clients), str(round(seconds * 1000)), requests_file, answers_file],
            check=True, timeout=seconds + 60,
        )
        cpu_used = sum(server.cpu_times()[:2]) - cpu_before
        elapsed, times, answers = read_answers(answers_file)
    return Sent(elapsed, times, answers, cpu_used)


def measure(requests, truth, limit, server_pid, port=6333, clients=16, seconds=5.0):
    """Run `clients` connections for `seconds` and return a Result."""
    sent = send(requests, server_pid, port, clients, seconds)
    hits = [len(set(ids_in(b)[:limit]) & set(truth[i][:limit].tolist())) for i, b in sent.answers.items()]
    return Result(
        recall=float(np.mean(hits)) / limit,
        qps=len(sent.times) / sent.elapsed,
        p50_ms=float(np.percentile(sent.times, 50)) / 1e6,
        p99_ms=float(np.percentile(sent.times, 99)) / 1e6,
        server_cpu_us=sent.cpu * 1e6 / len(sent.times),
        searches=len(sent.times),
    )


def as_row(name, result):
    return {"setup": name, **{k: round(v, 4) for k, v in asdict(result).items()}}
