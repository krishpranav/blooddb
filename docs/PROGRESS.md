# Progress

What works, what was measured, and what comes next. Keep this file true: it is where work is picked up again.

The target is Qdrant 1.21.0 (commit 59dc45d): 71 REST endpoints, 431 schemas, the gRPC API, clustering and the
dashboard. What is meant to be different is in [DIFFERENCES.md](DIFFERENCES.md).

## State

| Part | State |
|---|---|
| Search along links: sketches, graphs, exact comparison, every metric and number type | works |
| Storage: log, pieces, merging and linking in the background, crash safety | works |
| Collections, named vectors, aliases, points, payloads, batches | works |
| Queries: every kind, with any nesting, groups, facets, distance matrices | works. Only nearest neighbours of single dense vectors follow links, everything else looks at all vectors |
| Filters: every condition | works. Payload indexes serve filters, counts, pages, orders, facets and BM25. A search along links still skips what doesn't fit, one vector at a time |
| Full text: word, space, prefix and code splitters, stop words, BM25 | works. Missing: folding accents, stemming, the multilingual splitter |
| Strict mode, rate limits, quotas | works |
| Service, cluster and shard addresses | works for a single server. Missing: `/telemetry`, `/metrics`, `/collections/NAME/memory` |
| Snapshots | only the lists |
| Quantization settings | accepted and shown. Searches use sketches instead, and scores are always exact |
| gRPC, API keys, JWT, TLS, CORS, compressed answers, inference | not started |
| Dashboard, clustering, client libraries, comparison with other databases | not started |
| Linux | not tried |

## Tests

| Command | What it does |
|---|---|
| `blood check`, `blood test` | Compiles everything and runs the unit tests. A few of them take minutes, because they cut the power at every write |
| `python3 tests/twin.py check NAME` | Asks BloodDB the questions in `tests/twin/NAME.py` and compares the answers with Qdrant's. Needs `build/blooddb` |
| `python3 tests/conformance.py blooddb` | Runs Qdrant's own API tests against BloodDB. Needs Qdrant's sources in `../reference/qdrant` |
| `python3 tests/crash.py 12` | Kills the server twelve times while it's being written to, and checks what is left |
| `python3 tests/serde/compare.py 200000 1` | Reads random broken texts with BloodDB and with Rust's `serde_json`. Needs `build/json_echo` and Rust |
| `uv run --project bench bench/compare.py` | Measures BloodDB and Qdrant in turns |
| `uv run --project bench bench/fields.py` | Measures requests about payload fields on both in turns, and compares the answers |
| `uv run --project bench bench/kinds.py PORT` | How much searches find on 22 kinds of made-up data, on a running server |

On 2027-01-01, with the code of phase 19:

- 280 unit tests pass.
- Recorded answers: 5,673 of 5,709 are the same, 13 differ on purpose. The other 23 are about `/telemetry`, `/metrics`,
  `/memory` and snapshots.
- Qdrant's own API tests: 1,241 of the 1,319 that pass on Qdrant itself. The others need snapshots, metrics, telemetry,
  inference, `prevent_unoptimized` or real entries in `/optimizations`. One insists on Qdrant's name.
- Killing the server twelve times in the middle of uploads loses nothing. It's ready again after about 0.2 s.
- 200,173 random texts give the same values and the same errors as `serde_json`.

## Measured

Apple M2 Pro, embeddings of texts from a Cohere model (768 numbers, cosine), the 10 nearest.

Over REST with 16 clients, 100,000 vectors, medians of three rounds in turns, each setup with the fastest `hnsw_ef` that
finds 99.5% (`bench/compare.py`, results in `bench/results/compare-cohere100k.jsonl`):

| | Searches per second | p99 | p50 with one client | Ready after |
|---|--:|--:|--:|--:|
| BloodDB | 27,955 | 2.3 ms | 0.24 ms | 7.0 s |
| Qdrant, turbo4 | 11,925 | 7.4 ms | 0.49 ms | 13.0 s |
| Qdrant, int8 | 11,745 | 8.3 ms | 0.53 ms | 8.5 s |
| Qdrant, default | 2,105 | 29.8 ms | 0.94 ms | 6.8 s |

That is with the code of phase 18. Phase 19 searches as fast, within the spread of the rounds.

Requests about payload fields, every field with an index, 100,000 points with made-up payloads (`bench/fields.py`, results
in `bench/results/fields-cohere100k.jsonl`). All answers are the same on both servers, except for Qdrant's facets without
`exact`, which are estimates:

| | BloodDB per second | Qdrant per second | BloodDB, one client | Qdrant, one client |
|---|--:|--:|--:|--:|
| count, 0.1% match | 119,490 | 9,314 | 0.021 ms | 0.073 ms |
| count, 10% match | 119,726 | 2,551 | 0.020 ms | 0.398 ms |
| count, two conditions | 99,150 | 4,797 | 0.055 ms | 0.451 ms |
| page of 10, 0.1% match | 115,526 | 10,298 | 0.023 ms | 0.104 ms |
| page of 10 in order | 117,801 | 17,661 | 0.023 ms | 0.081 ms |
| page of 10 in order, 10% match | 113,082 | 7,338 | 0.033 ms | 0.117 ms |
| facet of 100 values | 116,556 | 4,690 | 0.028 ms | 0.149 ms |
| facet of 100 values, exact | 116,622 | 78 | 0.028 ms | 13.059 ms |
| facet, 10% match | 49,047 | 176 | 0.130 ms | 1.328 ms |
| facet, 10% match, exact | 48,378 | 44 | 0.130 ms | 14.883 ms |
| best texts for 2 words | 58,151 | 11,767 | 0.085 ms | 0.157 ms |

The six indexes take 20 MB.

Without the server, one thread (`blooddb.tools.main`, `hnsw_ef` 128): 99.8% in 0.14 ms with 100,000 vectors, 99.5% in
0.17 ms with a million. Linking a million takes 28 s.

## Lessons

- A graph built by adding points one by one levelled off near 0.979 recall at one million vectors. Building it from
  overlapping groups doesn't.
- Waiting for memory dominates. Asking for all neighbours' sketches before scoring any roughly doubled the speed.
- Stopping by distance beats a fixed number of candidates: about twice as fast at equal recall.
- Parts of files have to start at multiples of 128 bytes, the size of a cache line on Apple's processors. At multiples of
  64, searches were 20% slower.
- On macOS, `madvise(WILLNEED)` on a private writable mapping copies every page into the program's own memory. Files are
  read ahead while they are mapped read-only, and mapped writable afterwards.
- One data set says nothing about recall. Tight groups, vectors of different lengths and copies each broke something that
  embeddings of texts didn't show. `bench/kinds.py` and `src/index/kinds_tests.blood` have them all.
- Blood 0.0.28 refuses `view [u32]` as a struct field once it is captured by a parallel closure ("invalid_bir rule 33").
  Write `[u32]`.

## Next

1. A shard usually has a few pieces, and each is searched with full effort. One search over all of them together should
   cost hardly more than over one.
2. Searches with filters that stay fast whatever share of the points fits, and sparse vectors without looking at
   everything.
3. `/metrics`, `/telemetry`, `/memory`, snapshots, and then all of Qdrant's own tests.
4. gRPC, API keys, TLS and inference.
5. Clustering, client libraries, the dashboard, Linux, and the comparison with other databases.
