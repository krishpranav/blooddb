"""Kill the server in the middle of parallel uploads, again and again, and check what is left.

    python3 tests/crash.py [rounds] [server]

Every change that was answered has to be there after the next start, and every batch has to be there
completely or not at all. The server keeps its folder from round to round, so each start also has to
deal with what all the crashes before it left behind. `server` is blooddb (usual) or qdrant.

One of the collections gets links between near vectors as soon as it has a few points. So servers are
also killed while they write those or replace them, and searches along them are checked after each start.
"""
import http.client
import json
import random
import signal
import sys
import threading
import time

from conformance import HTTP_PORT, ROOT, start

WRITERS_EACH = 4
IDS_PER_WRITER = 400
DIM = 48
COLLECTIONS = {"one": {"shard_number": 1}, "four": {"shard_number": 4}, "linked": {"shard_number": 1, "hnsw_config": {"full_scan_threshold": 10}}}
OPTIMIZERS = {"flush_interval_sec": 1}
EARLY = {**OPTIMIZERS, "indexing_threshold": 10}
SEARCHES, LIMIT = 40, 10
LEAST_FOUND = {"blooddb": 0.98, "qdrant": 0.9}
# Seconds of work, and of work and rest together.
WORK, ROUND_OF_WORK = 0.9, 1.9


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
            # All writers of a collection rest at the same time: that's when servers link vectors.
            while time.monotonic() % ROUND_OF_WORK > WORK:
                time.sleep(0.02)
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


def check_searches(collection, known, seed, least):
    """Searches along the links have to find nearly all of what a look at all vectors finds."""
    client, mix, good, wanted = Client(), random.Random(seed), 0, 0
    for _ in range(SEARCHES):
        query = {"query": [mix.randint(-50, 50) for _ in range(DIM)], "limit": LIMIT}
        quick = client.ask("POST", f"/collections/{collection}/points/query", query)[1]["result"]["points"]
        exact = client.ask("POST", f"/collections/{collection}/points/query", {**query, "params": {"exact": True}})[1]["result"]["points"]
        scores = [p["score"] for p in exact]
        for p in quick:
            assert known.get(p["id"]), f"a search found point {p['id']}, which is gone"
            own = sum(a * b for a, b in zip(query["query"], vector(p["id"], known[p["id"]][0])))
            assert p["score"] == own, f"point {p['id']} has score {p['score']} instead of {own}"
        good += sum(p["score"] >= scores[-1] for p in quick)
        wanted += len(exact)
    if good < wanted * least:
        raise SystemExit(f"{collection}: searches find only {good} of {wanted}")


class Server:
    """The server under test. It keeps its folder from one start to the next."""

    def __init__(self, kind):
        self.kind, self.folder = kind, ROOT / ".data" / "crash" / kind
        self.process = start(kind, self.folder)

    def kill(self):
        self.process.send_signal(signal.SIGKILL)
        self.process.wait()

    def start_again(self):
        """Seconds until it answers."""
        begin = time.monotonic()
        self.process = start(self.kind, self.folder, keep=True)
        return time.monotonic() - begin

    def stop(self):
        self.process.terminate()
        self.process.wait()


def make_collections():
    client = Client()
    for name, settings in COLLECTIONS.items():
        optimizers = EARLY if "hnsw_config" in settings else OPTIMIZERS
        made = {"vectors": {"size": DIM, "distance": "Dot"}, "optimizers_config": optimizers, **settings}
        assert client.ask("PUT", f"/collections/{name}", made)[0] == 200
        assert client.ask("PUT", f"/collections/{name}/index?wait=true", {"field_name": "v", "field_schema": "integer"})[0] == 200


def play_round(server, known, number, seconds):
    """Writes for some seconds, kills the server, starts it again, and looks at what is left."""
    writers = [Writer(i, name, known[name], number * 100 + i + 30 * k) for k, name in enumerate(COLLECTIONS) for i in range(WRITERS_EACH)]
    for w in writers:
        w.start()
    time.sleep(seconds)
    server.kill()
    for w in writers:
        w.join()
    ready = server.start_again()
    counts = {}
    for name, settings in COLLECTIONS.items():
        own = [w for w in writers if w.collection == name]
        counts[name] = check(name, known[name], own, settings["shard_number"] == 1)
    linked = Client().ask("GET", "/collections/linked")[1]["result"]["indexed_vectors_count"]
    for name in COLLECTIONS:
        check_searches(name, known[name], number, LEAST_FOUND[server.kind])
    answered = sum(w.answered for w in writers)
    print(f"round {number + 1}: {answered} changes answered, {counts} points right, {linked} linked, ready again after {ready:.2f} s", flush=True)


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    server = Server(sys.argv[2] if len(sys.argv) > 2 else "blooddb")
    try:
        make_collections()
        known = {name: {} for name in COLLECTIONS}
        dice = random.Random(7)
        for number in range(rounds):
            play_round(server, known, number, dice.uniform(0.3, 4.0))
    finally:
        server.stop()


if __name__ == "__main__":
    main()
