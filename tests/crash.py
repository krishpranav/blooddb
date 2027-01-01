"""Kill the server in the middle of parallel uploads, again and again, and check what is left.

    python3 tests/crash.py [rounds] [server]

Every change that was answered has to be there after the next start, and every batch has to be there
completely or not at all. The server keeps its folder from round to round, so each start also has to
deal with what all the crashes before it left behind. `server` is blooddb (usual) or qdrant.
"""
import http.client
import json
import random
import signal
import sys
import threading
import time

from conformance import HTTP_PORT, ROOT, start

WRITERS = 8
IDS_PER_WRITER = 400
DIM = 32
COLLECTIONS = {"one": 1, "four": 4}


class Client:
    """One connection that is used again and again."""

    def __init__(self):
        self.connection = http.client.HTTPConnection("127.0.0.1", HTTP_PORT, timeout=30)

    def ask(self, method, path, body=None):
        self.connection.request(method, path, None if body is None else json.dumps(body), {"content-type": "application/json"})
        answer = self.connection.getresponse()
        text = answer.read()
        return answer.status, json.loads(text) if text else None


def vector(point, version):
    """The vector that belongs to a version of a point."""
    mix = random.Random(point * 1_000_003 + version)
    return [mix.randint(-50, 50) for _ in range(DIM)]


class Writer(threading.Thread):
    """Changes its own points, one request after the other, until the server is gone."""

    def __init__(self, number, collection, known, seed):
        super().__init__()
        self.collection, self.known = collection, known
        self.first = number * IDS_PER_WRITER
        self.random = random.Random(seed)
        self.pending = {}
        self.answered = 0

    def change(self):
        """A random change: what to ask for, and what its points are afterwards. None: gone."""
        ids = self.random.sample(range(self.first, self.first + IDS_PER_WRITER), self.random.choice([1, 3, 40]))
        wait = self.random.choice(["true", "false"])
        kind = self.random.randrange(6)
        if kind == 0:
            return "POST", f"/collections/{self.collection}/points/delete?wait={wait}", {"points": ids}, {i: None for i in ids}
        after = {i: (self.known.get(i) or (0, 0))[0] + 1 for i in ids}
        if kind == 1:
            # Only points that are there, as nobody can change the payload of others.
            there = [i for i in ids if self.known.get(i)]
            if there:
                stamp = self.random.randrange(1_000_000)
                return ("POST", f"/collections/{self.collection}/points/payload?wait={wait}", {"points": there, "payload": {"stamp": stamp}},
                        {i: (self.known[i][0], stamp) for i in there})
        points = [{"id": i, "vector": vector(i, v), "payload": {"v": v, "stamp": 0}} for i, v in after.items()]
        return "PUT", f"/collections/{self.collection}/points?wait={wait}", {"points": points}, {i: (v, 0) for i, v in after.items()}

    def run(self):
        client = Client()
        while True:
            method, path, body, after = self.change()
            self.pending = after
            try:
                status, answer = client.ask(method, path, body)
            except (OSError, http.client.HTTPException, ValueError):
                return
            if status != 200:
                raise SystemExit(f"{method} {path}: {status} {answer}")
            self.known.update(after)
            self.pending = {}
            self.answered += 1


def read_all(collection):
    """Every point of a collection: its version and stamp. Checks the vectors."""
    client, out, offset = Client(), {}, None
    while True:
        status, answer = client.ask("POST", f"/collections/{collection}/points/scroll", {"limit": 1000, "with_vector": True, "offset": offset})
        assert status == 200, answer
        for p in answer["result"]["points"]:
            version = p["payload"]["v"]
            assert p["vector"] == [float(x) for x in vector(p["id"], version)], f"point {p['id']} has a vector of another version"
            out[p["id"]] = (version, p["payload"]["stamp"])
        offset = answer["result"]["next_page_offset"]
        if offset is None:
            return out


def check(collection, known, writers, is_atomic):
    """Compares what is there with what was answered. Takes over what came of the last requests."""
    there = read_all(collection)
    for w in writers:
        landed = [there.get(i) == state for i, state in w.pending.items() if known.get(i) != state]
        if is_atomic and any(landed) and not all(landed):
            raise SystemExit(f"{collection}: a batch was applied only in part: {sum(landed)} of {len(landed)} points")
        for i, state in w.pending.items():
            if there.get(i) == state:
                known[i] = state
    wrong = [(i, known.get(i), there.get(i)) for i in set(known) | set(there) if known.get(i) != there.get(i)]
    if wrong:
        raise SystemExit(f"{collection}: {len(wrong)} points aren't as they were answered, like {wrong[:5]}")
    return len(there)


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    server = sys.argv[2] if len(sys.argv) > 2 else "blooddb"
    folder = ROOT / ".data" / "crash" / server
    process = start(server, folder)
    client = Client()
    for name, shards in COLLECTIONS.items():
        assert client.ask("PUT", f"/collections/{name}", {"vectors": {"size": DIM, "distance": "Dot"}, "shard_number": shards, "optimizers_config": {"flush_interval_sec": 1}})[0] == 200
        assert client.ask("PUT", f"/collections/{name}/index?wait=true", {"field_name": "v", "field_schema": "integer"})[0] == 200
    known = {name: {} for name in COLLECTIONS}
    dice = random.Random(7)
    for n in range(rounds):
        writers = [Writer(i, name, known[name], n * 100 + i + 50 * k) for k, name in enumerate(COLLECTIONS) for i in range(WRITERS // 2)]
        for w in writers:
            w.start()
        time.sleep(dice.uniform(0.3, 4.0))
        process.send_signal(signal.SIGKILL)
        process.wait()
        for w in writers:
            w.join()
        begin = time.monotonic()
        process = start(server, folder, keep=True)
        ready = time.monotonic() - begin
        counts = {name: check(name, known[name], [w for w in writers if w.collection == name], COLLECTIONS[name] == 1) for name in COLLECTIONS}
        print(f"round {n + 1}: {sum(w.answered for w in writers)} changes answered, {counts} points right, ready again after {ready:.2f} s", flush=True)
    process.terminate()
    process.wait()


if __name__ == "__main__":
    main()
