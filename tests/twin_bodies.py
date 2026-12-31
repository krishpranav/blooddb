"""Compares what BloodDB says about the bodies of requests with Qdrant's answers, without a server.

    blood build blooddb.tools.requests.main -o build/request_echo
    python3 tests/twin_bodies.py wrong_requests

Uses the answers that `tests/twin.py record` kept.
"""

import json
import re
import subprocess
import sys
import tempfile

from twin import FOLDER, ROOT, questions, same_text

KINDS = [
    (r"points/query$", "query"), (r"points/query/batch", "query/batch"), (r"points/query/groups", "query/groups"), (r"points/scroll", "scroll"), (r"points/count", "count"), (r"/facet", "facet"),
    (r"matrix/", "matrix"), (r"points/search$", "search"), (r"points/search/batch", "search/batch"), (r"points/search/groups", "search/groups"), (r"points/recommend$", "recommend"),
    (r"points/recommend/groups", "recommend/groups"), (r"points/discover$", "discover"), (r"PUT .*points$", "upsert"), (r"POST .*points$", "points"), (r"points/delete|payload/clear", "selector"),
    (r"points/payload$", "payload"), (r"payload/delete", "payload/delete"), (r"points/batch", "batch"), (r"points/vectors$", "vectors"), (r"vectors/delete", "vectors/delete"), (r"/index$", "index"),
    (r"PUT /collections/[^/]+$", "create"), (r"PATCH /collections/[^/]+$", "update"), (r"/aliases", "aliases"), (r"/shards$", "shards"), (r"/cluster$", "cluster"), (r"snapshots/recover", "recover"), (r"/vectors/[^/]+$", "vector"),
]  # fmt: skip


def is_expected(mine, theirs):
    """Whether BloodDB means to differ here: serde also takes a list of values for an object.

    Nobody writes objects like that, and it makes Qdrant take the multivector [[1,2],[3,4]] for a
    sparse vector with the indices 1 and 2.
    """
    if "expected struct" in mine and "sequence" in mine:
        return True
    return ".data: all vectors must" in mine and ".values: Validation error: must be the same length as indices" in theirs


def main():
    name = sys.argv[1]
    answers = json.loads((FOLDER / "answers" / f"{name}.json").read_text())
    asked = []
    for (method, path, body), answer in zip(questions(name), answers, strict=True):
        kind = next((kind for pattern, kind in KINDS if re.search(pattern, f"{method} {path.split('?')[0]}")), None)
        if kind and body is not None:
            asked.append((kind, body if isinstance(body, str) else json.dumps(body), answer))
    with tempfile.NamedTemporaryFile("w") as file:
        file.writelines(f"{kind} {json.dumps(text)}\n" for kind, text, _ in asked)
        file.flush()
        done = subprocess.run([str(ROOT / "build/request_echo"), file.name], capture_output=True, text=True, check=True)
    said = [json.loads(line) for line in done.stdout.split("\n") if line]
    different = expected = 0
    for (kind, text, answer), mine in zip(asked, said, strict=True):
        status = answer["body"]["status"] if isinstance(answer["body"], dict) else answer["body"]
        theirs = status["error"] if isinstance(status, dict) else str(status)
        about_body = theirs.startswith(("Format error in JSON", "Validation error in JSON"))
        if same_text(mine) == same_text(theirs) or (not about_body and mine.startswith("fine")):
            continue
        if is_expected(mine, theirs):
            expected += 1
            continue
        different += 1
        print(f"{kind} {text[:300]}\n    qdrant {theirs[:400]}\n    blooddb {mine[:400]}")
    print(f"{len(asked)} bodies, {different} different answers, and {expected} that are meant to differ")
    raise SystemExit(1 if different else 0)


if __name__ == "__main__":
    main()
