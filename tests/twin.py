"""Ask Qdrant and BloodDB the same questions and compare the answers.

    python3 tests/twin.py record wrong_requests   # ask Qdrant, and keep its answers
    python3 tests/twin.py check wrong_requests    # ask BloodDB, and compare
    python3 tests/twin.py check wrong_requests qdrant   # what does Qdrant answer differently now?
    python3 tests/twin.py show wrong_requests     # print the kept answers

Each file in tests/twin has a list REQUESTS of (method, path, body). They are sent in this order. A
body that is text is sent as it is, anything else as JSON. The answers of Qdrant are in
tests/twin/answers. What can't be the same is left out: the time taken, `usage`, and what Qdrant
leaves to chance. A file may also have a dictionary MEANT: for the places of questions that BloodDB
answers differently on purpose, the reason.
"""

import datetime
import http.client
import importlib.util
import json
import re
import sys
from pathlib import Path

from conformance import HTTP_PORT, ROOT, start
from ties import says_the_same

FOLDER = Path(__file__).parent / "twin"
# The asked server keeps its files here. Answers name it SERVER, because it is elsewhere on every computer.
SERVER_FOLDER = ROOT / ".data" / "twin" / "server"


def question_file(name):
    spec = importlib.util.spec_from_file_location(name, FOLDER / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def questions(name):
    return question_file(name).REQUESTS


def meant(name):
    return getattr(question_file(name), "MEANT", {})


def same_text(text):
    """An error message in one form: Rust lists several problems in a random order."""
    start, _, rest = text.partition(": [")
    if not text.startswith("Validation error in") or not rest.endswith("]"):
        return text
    problems = [re.sub(r"\[\{(.+)\}\]$", lambda m: "[{" + ", ".join(sorted(m[1].split(", "))) + "}]", p) for p in rest[:-1].split("; ")]
    return f"{start}: [{'; '.join(sorted(problems))}]"


def is_recent(text):
    """Whether this is the time of a moment ago, written like Qdrant does it."""
    try:
        then = datetime.datetime.strptime(str(text), "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return False
    return abs((datetime.datetime.now(datetime.timezone.utc) - then).total_seconds()) < 3600


def steady(info):
    """What doesn't depend on the moment in a collection's info: not how far the optimizer is."""
    kept = {key: value for key, value in info.items() if key not in ("segments_count", "indexed_vectors_count")}
    if is_recent(info.get("created_at")):
        kept["created_at"] = "now"
    if info["status"] in ("green", "yellow", "grey"):
        kept["status"] = "fine"
    kept["update_queue"] = {**info.get("update_queue", {}), "length": 0}
    return kept


def steady_segments(result):
    """How many points wait for nothing. In how many segments they are depends on the server and the moment."""
    kept = {**result, "summary": {**result["summary"], "idle_segments": "some"}}
    if "idle_segments" in result:
        kept["idle_segments"] = sum(segment["points_count"] for segment in result["idle_segments"])
    return kept


def without_sizes(report):
    """What a report about memory is about. How many bytes that takes depends on the server."""
    if isinstance(report, dict):
        return {key: without_sizes(value) for key, value in report.items()}
    if isinstance(report, list):
        return sorted((without_sizes(value) for value in report), key=lambda value: value["name"])
    return "some" if isinstance(report, int) else report


def some_percentage(value):
    """How full the disk or the memory is depends on the day."""
    return "some" if isinstance(value, int) and 0 <= value <= 100 else value


def without_noise(answer):
    """What can be compared: all but the time taken, the usage, and when a collection was made."""
    if not isinstance(answer, dict):
        return answer
    kept = {key: value for key, value in answer.items() if key not in ("time", "usage")}
    result = kept.get("result")
    if isinstance(result, dict) and "optimizer_status" in result:
        kept["result"] = steady(result)
    if isinstance(result, dict) and isinstance(result.get("summary"), dict) and "idle_segments" in result["summary"]:
        kept["result"] = steady_segments(result)
    if isinstance(result, dict) and "total" in result and "payload_index" in result:
        kept["result"] = without_sizes(result)
    if isinstance(result, dict) and "peer_id" in result:
        kept["result"] = {**result, "peer_id": "some"}
    if isinstance(result, dict) and isinstance(result.get("usage"), dict):
        kept["result"] = {**result, "usage": {name: some_percentage(value) for name, value in result["usage"].items()}}
    status = kept.get("status")
    if isinstance(status, dict) and isinstance(status.get("error"), str):
        kept["status"] = {**status, "error": same_text(status["error"])}
    return kept


def ask(connection, method, path, body):
    data = body if body is None or isinstance(body, str) else json.dumps(body)
    headers = {"Content-Type": "application/json"} if data is not None else {}
    connection.request(method, path, data.encode() if data is not None else None, headers)
    answer = connection.getresponse()
    text = answer.read().decode(errors="replace").replace(str(SERVER_FOLDER), "SERVER")
    try:
        content = without_noise(json.loads(text))
    except ValueError:
        content = text
    said = {"status": answer.status, "type": answer.getheader("content-type"), "body": content}
    if (wait := answer.getheader("retry-after")) is not None:
        said["retry_after"] = wait
    return said


def ask_all(server, name):
    process = start(server, SERVER_FOLDER)
    try:
        connection = http.client.HTTPConnection("127.0.0.1", HTTP_PORT, timeout=60)
        return [ask(connection, *question) for question in questions(name)]
    finally:
        process.terminate()
        process.wait(timeout=30)


def main():
    command, name = sys.argv[1], sys.argv[2]
    server = sys.argv[3] if len(sys.argv) > 3 else "blooddb"
    kept = FOLDER / "answers" / f"{name}.json"
    if command == "record":
        answers = ask_all("qdrant", name)
        kept.write_text("[\n" + ",\n".join(json.dumps(a, ensure_ascii=False) for a in answers) + "\n]\n")
        print(f"{len(answers)} answers kept in {kept.relative_to(ROOT)}")
        return
    wanted = [{**answer, "body": without_noise(answer["body"])} for answer in json.loads(kept.read_text())]
    if command == "show":
        for (method, path, body), answer in zip(questions(name), wanted, strict=True):
            said = answer["body"]
            said = said["status"].get("error", said) if isinstance(said, dict) and isinstance(said.get("status"), dict) else said
            print(f"{method} {path} {body if isinstance(body, str) else json.dumps(body)}\n    {answer['status']} {said if isinstance(said, str) else json.dumps(said)}")
        return
    different, known = 0, meant(name)
    for place, (question, want, got) in enumerate(zip(questions(name), wanted, ask_all(server, name), strict=True)):
        if says_the_same(question, want, got) or place in known:
            continue
        different += 1
        print(f"#{place} ", end="")
        print(f"{question[0]} {question[1]} {json.dumps(question[2])}\n    wanted {json.dumps(want, ensure_ascii=False)}\n    got    {json.dumps(got, ensure_ascii=False)}")
    print(f"{len(wanted)} questions, {different} different answers, {len(known)} meant to differ")
    raise SystemExit(1 if different else 0)


if __name__ == "__main__":
    main()
