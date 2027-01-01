"""Compare BloodDB with Qdrant at the same recall, measured in turns.

    uv run --project bench bench/compare.py [DATASET] [--rounds N] [--seconds N] [--least SHARE] [--show]

In every round each setup gets a new server, loads the dataset and answers searches at several efforts.
So whatever else the computer is doing meets all of them alike. For each setup the fastest effort counts
that finds at least so large a share of the true ten nearest vectors. Numbers are medians of the rounds.

Every row goes to results/compare-DATASET.jsonl, in place of the rows of the last comparison. `--show`
only prints the table for those.
"""

import argparse
import json
import os
from collections import defaultdict
from statistics import median

from run import RESULTS, measured, read_dataset

# Qdrant as it comes, and the two of its compressed setups that were fastest at high recall
# (see results/qdrant-*.jsonl). Efforts are those around the point where each reaches it.
SETUPS = [
    ("blooddb", "default", (32, 40, 48, 64, 96)),
    ("qdrant", "default", (96, 128, 160, 192, 256)),
    ("qdrant", "int8", (160, 192, 256, 320, 384)),
    ("qdrant", "turbo4", (160, 192, 256, 320, 384)),
]
SHOWN = ("recall", "qps", "p99_ms", "alone_p50_ms", "ready_s", "load")


def compare(name, rounds, seconds, out):
    dataset, metric = read_dataset(name)
    with open(out, "w") as f:
        for n in range(1, rounds + 1):
            # Back and forth, so that none of them always comes after the same other one.
            for kind, setup, efforts in SETUPS if n % 2 else reversed(SETUPS):
                for row in measured(kind, dataset, metric, setup, efforts, seconds):
                    f.write(json.dumps({"server": kind, "round": n, "load": round(os.getloadavg()[0], 1), **row}) + "\n")
                    f.flush()


def medians(rows):
    """Per server, setup and effort: the median of each number."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["server"], row["setup"], row["ef"]].append(row)
    return {key: {field: median(row[field] for row in group) for field in SHOWN} for key, group in groups.items()}


def show(rows, least):
    found = medians(rows)
    print("| | `hnsw_ef` | recall | searches/s | p99, 16 clients | p50, one client | ready after |\n|---|--:|--:|--:|--:|--:|--:|")
    for kind, setup, _ in SETUPS:
        good = [(r["qps"], ef, r) for (k, s, ef), r in found.items() if (k, s) == (kind, setup) and r["recall"] >= least]
        if not good:
            print(f"| {kind}, {setup} | never found {least:.1%} | | | | | |")
            continue
        _, ef, r = max(good, key=lambda x: x[0])
        print(f"| {kind}, {setup} | {ef} | {r['recall']:.2%} | {r['qps']:,.0f} | {r['p99_ms']:.1f} ms | {r['alone_p50_ms']:.2f} ms | {r['ready_s']:.1f} s |")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dataset", nargs="?", default="cohere100k")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=5.0)
    parser.add_argument("--least", type=float, default=0.995)
    parser.add_argument("--show", action="store_true")
    options = parser.parse_args()
    out = RESULTS / f"compare-{options.dataset}.jsonl"
    if not options.show:
        compare(options.dataset, options.rounds, options.seconds, out)
    show([json.loads(line) for line in open(out)], options.least)


if __name__ == "__main__":
    main()
