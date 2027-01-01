"""Run Qdrant's own API tests, unchanged, against Qdrant or BloodDB.

    python3 tests/conformance.py qdrant            # what passes on this machine at all
    python3 tests/conformance.py blooddb            # how BloodDB compares
    python3 tests/conformance.py blooddb -k facets  # further arguments go to pytest

A full run is saved in tests/results/openapi-<server>.json. A BloodDB run is then compared with
Qdrant's saved one: a test that passes there and not here is a difference to fix.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ElementTree
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QDRANT_SOURCE = ROOT.parent / "reference" / "qdrant"
BINARIES = {
    "qdrant": ROOT / ".data" / "qdrant-bin" / "x" / "qdrant",
    "blooddb": ROOT / "build" / "blooddb",
}
RESULTS = ROOT / "tests" / "results"
HTTP_PORT, GRPC_PORT = 6533, 6534
START_SECONDS = 30


def start(server, folder, keep=False):
    """Start the server and wait until it answers. Its storage folder is empty then, unless `keep`."""
    if not keep:
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
    env = {
        **os.environ,
        "QDRANT__STORAGE__STORAGE_PATH": str(folder / "storage"),
        "QDRANT__STORAGE__SNAPSHOTS_PATH": str(folder / "snapshots"),
        "QDRANT__SERVICE__HOST": "127.0.0.1",
        "QDRANT__SERVICE__HTTP_PORT": str(HTTP_PORT),
        "QDRANT__SERVICE__GRPC_PORT": str(GRPC_PORT),
        "QDRANT__TELEMETRY_DISABLED": "true",
        "QDRANT__LOG_LEVEL": "WARN",
    }
    log = open(folder / "server.log", "wb")
    process = subprocess.Popen([str(BINARIES[server])], cwd=folder, env=env, stdout=log, stderr=log)
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise SystemExit(f"{server} stopped at once: see {folder / 'server.log'}")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{HTTP_PORT}/collections", timeout=1):
                return process
        except OSError:
            time.sleep(0.1)
    process.kill()
    raise SystemExit(f"{server} did not answer within {START_SECONDS} seconds")


def run_tests(report, arguments):
    """Run pytest in its own environment. Nothing is written to Qdrant's folder."""
    env = {
        **os.environ,
        "UV_PROJECT_ENVIRONMENT": str(ROOT / ".data" / "qdrant-tests-venv"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "QDRANT_HOST": f"http://127.0.0.1:{HTTP_PORT}",
    }
    command = [
        "uv", "run", "--frozen", "--project", str(QDRANT_SOURCE / "tests"),
        "pytest", str(QDRANT_SOURCE / "tests" / "openapi"),
        "-p", "no:cacheprovider", "-q", "--timeout=120", f"--junitxml={report}", *arguments,
    ]  # fmt: skip
    return subprocess.run(command, cwd=ROOT / ".data", env=env).returncode


def outcomes(report):
    found = {}
    for case in ElementTree.parse(report).iter("testcase"):
        name = f"{case.get('classname').split('.')[-1]}::{case.get('name')}"
        tags = {child.tag for child in case}
        found[name] = "failed" if tags & {"failure", "error"} else "skipped" if "skipped" in tags else "passed"
    return found


def compare(found):
    saved = RESULTS / "openapi-qdrant.json"
    if not saved.exists():
        return
    expected = json.loads(saved.read_text())
    different = [name for name, outcome in found.items() if expected.get(name) == "passed" and outcome != "passed"]
    same = sum(1 for name, outcome in found.items() if expected.get(name) == outcome == "passed")
    print(f"\n{same} tests pass on both, {len(different)} pass on Qdrant only")
    for name in different:
        print("  ", name)


def main():
    server, arguments = sys.argv[1], sys.argv[2:]
    folder = ROOT / ".data" / "run" / f"conformance-{server}"
    process = start(server, folder)
    report = folder / "report.xml"
    try:
        run_tests(report, arguments)
    finally:
        process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
    found = outcomes(report)
    counts = {kind: sum(1 for o in found.values() if o == kind) for kind in ("passed", "failed", "skipped")}
    print(f"{server}: {counts}")
    if not arguments:
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / f"openapi-{server}.json").write_text(json.dumps(found, indent=1, sort_keys=True) + "\n")
    if server != "qdrant":
        compare(found)


if __name__ == "__main__":
    main()
