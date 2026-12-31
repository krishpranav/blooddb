"""Send searches to a running database and measure speed and accuracy.

BloodDB and Qdrant are both tested through this file, with byte-for-byte identical requests in
Qdrant's REST format. Requests are built before the clock starts and answers are checked after it
stops, so the tester's own work isn't counted.
"""

import json
import multiprocessing as mp
import socket
import time
from dataclasses import asdict, dataclass

import numpy as np
import psutil


@dataclass(frozen=True)
class Result:
    recall: float
    qps: float
    p50_ms: float
    p99_ms: float
    server_cpu_us: float
    searches: int


def build_requests(host, port, collection, queries, limit, params, query_filter=None):
    requests = []
    for query in queries:
        body = {"query": [float(x) for x in query], "limit": limit, "with_payload": False}
        if params:
            body["params"] = params
        if query_filter:
            body["filter"] = query_filter
        payload = json.dumps(body).encode()
        head = (
            f"POST /collections/{collection}/points/query HTTP/1.1\r\nHost: {host}:{port}\r\n"
            f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n"
        )
        requests.append(head.encode() + payload)
    return requests


def read_response(sock, buffer):
    """One HTTP response's body. Raises unless the status is 200."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(buffer)
        if not chunk:
            raise ConnectionError("the server closed the connection")
        data += chunk
    head, body = data.split(b"\r\n\r\n", 1)
    lines = head.split(b"\r\n")
    length = next(int(l.split(b":")[1]) for l in lines if l.lower().startswith(b"content-length:"))
    while len(body) < length:
        body += sock.recv(buffer)
    if b" 200 " not in lines[0] + b" ":
        raise RuntimeError(f"{lines[0].decode()}: {body[:500].decode(errors='replace')}")
    return body


def worker(host, port, requests, offset, seconds, ready, start, out):
    sock = socket.create_connection((host, port))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    latencies, answers, total = [], {}, len(requests)
    try:
        ready.release()
        start.wait()
        deadline = time.perf_counter() + seconds
        i = offset
        while time.perf_counter() < deadline:
            index = i % total
            began = time.perf_counter_ns()
            sock.sendall(requests[index])
            body = read_response(sock, 65536)
            latencies.append(time.perf_counter_ns() - began)
            answers.setdefault(index, body)
            i += 1
        out.put(("ok", latencies, answers))
    except Exception as error:  # reported to the parent, which stops the run
        out.put(("error", repr(error), None))
    finally:
        sock.close()


def ids_in(body):
    return [point["id"] for point in json.loads(body)["result"]["points"]]


def measure(requests, truth, limit, server_pid, host="127.0.0.1", port=6333, clients=16, seconds=5.0):
    """Run `clients` connections for `seconds` and return a Result."""
    ctx = mp.get_context("fork")
    ready, start, out = ctx.Semaphore(0), ctx.Event(), ctx.Queue()
    step = max(1, len(requests) // clients)
    workers = [
        ctx.Process(target=worker, args=(host, port, requests, n * step, seconds, ready, start, out))
        for n in range(clients)
    ]
    for w in workers:
        w.start()
    for _ in workers:
        if not ready.acquire(timeout=30):
            raise RuntimeError("a client could not connect")
    server = psutil.Process(server_pid)
    cpu_before = sum(server.cpu_times()[:2])
    began = time.perf_counter()
    start.set()
    reports = [out.get(timeout=seconds + 60) for _ in workers]
    elapsed = time.perf_counter() - began
    cpu_used = sum(server.cpu_times()[:2]) - cpu_before
    for w in workers:
        w.join()
    failures = [report[1] for report in reports if report[0] == "error"]
    if failures:
        raise RuntimeError(f"{len(failures)} clients failed, first: {failures[0]}")

    latencies = np.concatenate([np.array(r[1], dtype=np.int64) for r in reports]) / 1e6
    answers = {}
    for report in reports:
        answers.update(report[2])
    hits = [len(set(ids_in(b)[:limit]) & set(truth[i][:limit].tolist())) for i, b in answers.items()]
    return Result(
        recall=float(np.mean(hits)) / limit,
        qps=len(latencies) / min(elapsed, seconds + 1),
        p50_ms=float(np.percentile(latencies, 50)),
        p99_ms=float(np.percentile(latencies, 99)),
        server_cpu_us=cpu_used * 1e6 / len(latencies),
        searches=len(latencies),
    )


def as_row(name, result):
    return {"setup": name, **{k: round(v, 4) for k, v in asdict(result).items()}}
