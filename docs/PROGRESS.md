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
| Queries: every kind, with any nesting, groups, facets, distance matrices | works. Searches with single dense vectors follow links, and those with sparse vectors or several per point use an index, also by examples. Sparse vectors by examples are all compared |
| Filters: every condition | works. Payload indexes serve filters, counts, pages, orders, facets and BM25. A vector search looks at all sketches of what fits, or walks, whichever is better |
| Sparse vectors | works, exactly: an index with bounds for blocks of four vectors, in files, also for `idf` |
| Several vectors per point | works: an index of all their vectors around centres, in files, also with filters and by examples |
| Full text: word, space, prefix and code splitters, stop words, BM25 | works. Missing: folding accents, stemming, the multilingual splitter |
| Strict mode, rate limits, quotas | works |
| Service, cluster and shard addresses | works for a single server |
| Telemetry and metrics | works, with Qdrant's names and levels of detail |
| Slow requests, and hints at missing indexes | works |
| Log on the terminal and in a file, with a line for each request | works, and can be changed while the server runs |
| What the optimizers do, where memory goes, how segments are searched | works, for the real pieces |
| Snapshots | only the lists |
| Quantization settings | accepted and shown. Searches use sketches instead, and scores are always exact |
| CORS, compressed answers and requests, limits for slow and silent clients | works: gzip, deflate, brotli and zstd |
| API keys, and tokens (JWT) with rights for everything or for single collections | works |
| gRPC, TLS, the audit log, inference | not started |
| Dashboard, clustering, client libraries, comparison with other databases | not started |
| Linux | not tried |

## Tests

| Command | What it does |
|---|---|
| `blood check`, `blood test` | Compiles everything and runs the unit tests. A few of them take minutes, because they cut the power at every write |
| `python3 tests/twin.py check NAME` | Asks BloodDB the questions in `tests/twin/NAME.py` and compares the answers with Qdrant's. Needs `build/blooddb` |
| `python3 tests/wire.py check` | Sends 128 unusual requests, like broken headers or compressed bodies, byte for byte, and compares the answers with Qdrant's |
| `python3 tests/access.py check` | Sends 339 requests with every kind of key and token, and a few with more than 100 odd tokens, and compares the 9,348 answers with Qdrant's |
| `python3 tests/conformance.py blooddb` | Runs Qdrant's own API tests against BloodDB. Needs Qdrant's sources in `../reference/qdrant` |
| `python3 tests/crash.py 12` | Kills the server twelve times while it's being written to, and checks what is left |
| `python3 tests/serde/compare.py 200000 1` | Reads random broken texts with BloodDB and with Rust's `serde_json`. Needs `build/json_echo` and Rust |
| `uv run --project bench bench/compare.py` | Measures BloodDB and Qdrant in turns |
| `uv run --project bench bench/filtered.py` | Measures vector searches with eleven kinds of filters on both in turns, at equal recall. Takes half an hour |
| `uv run --project bench bench/examples.py` | Measures recommendations, discoveries and context searches on both in turns, at equal quality. Takes 40 minutes |
| `uv run --project bench bench/sparse.py splade100k` | Measures searches with sparse vectors on both in turns. Takes ten minutes |
| `uv run --project bench bench/multi.py` | Measures searches with several vectors per point on both in turns, at equal recall. Takes two hours, mostly because Qdrant needs ten minutes for each index. `uv run bench/texts.py` makes the vectors |
| `uv run --project bench bench/fields.py` | Measures requests about payload fields on both in turns, and compares the answers |
| `uv run --project bench bench/kinds.py PORT` | How much searches find on 26 kinds of made-up data, on a running server. With `--examples`, searches by examples |

On 2027-01-02, with the code of phase 29:

- 462 unit tests pass.
- Recorded answers: 5,677 of 5,709 are the same, 13 differ on purpose. The other 19 are about snapshots.
- Qdrant's own API tests: 1,261 of the 1,319 that pass on Qdrant itself. The others need snapshots, inference
  or `prevent_unoptimized`. One insists on Qdrant's name.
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

That is with the code of phase 18. Phase 20 is about 5% faster: in turns with phase 19, it did 34,078 instead of 32,912
searches per second at `hnsw_ef` 40, and 25,526 instead of 24,192 at 128, with the same recall.

With filters (`bench/filtered.py`, results in `bench/results/filtered-cohere100k.jsonl`), medians of three rounds, each
setup with the fastest way that finds at least 99%. Qdrant's turbo4 wasn't measured here:

| Points that fit | BloodDB per second | Qdrant, int8 | Qdrant, default | BloodDB, one client | Faster Qdrant, one client |
|---|--:|--:|--:|--:|--:|
| 0.1%, one value | **79,467** | 10,456 | 8,903 | **0.07 ms** | 0.15 ms |
| 1%, one value | **56,895** | 11,707 | 10,121 | **0.10 ms** | 0.19 ms |
| 3%, a range of numbers | **49,937** | 13,385 | 10,852 | **0.12 ms** | 0.30 ms |
| 5%, two conditions | **33,140** | finds at most 95.6% | 4,190 | **0.18 ms** | 0.78 ms |
| 5%, near the query | **36,277** | 10,587 | 4,911 | **0.17 ms** | 0.51 ms |
| 5%, far from the query | **34,769** | 10,637 | 5,171 | **0.17 ms** | 0.53 ms |
| 10%, one value | **26,806** | 10,281 | 4,116 | **0.25 ms** | 0.47 ms |
| 25%, a range of numbers | **19,776** | 9,413 | 5,204 | **0.34 ms** | 0.48 ms |
| 30%, far from the query | **12,330** | 2,555 | 1,714 | **0.61 ms** | 2.08 ms |
| 50%, one value | **21,616** | 7,748 | 3,027 | **0.31 ms** | 0.59 ms |
| 90%, all but one value | **28,325** | 7,729 | 2,683 | **0.24 ms** | 0.55 ms |

Before phase 20, BloodDB did 2,300 to 12,300 of these per second, and with "5%, far from the query" it found at most 97.7%.

By examples (`bench/examples.py`, results in `bench/results/examples-cohere100k.jsonl`), medians of three rounds, each setup
with the fastest `hnsw_ef` that finds at least 99% of what's as good as the true best ten. Qdrant was tried with up to 512:

| Examples | BloodDB per second | Qdrant, int8 | Qdrant, default | BloodDB, one client | Faster Qdrant, one client |
|---|--:|--:|--:|--:|--:|
| 3 good ones, `best_score` | **13,254** | finds at most 98.9% | 648 | **0.54 ms** | 4.13 ms |
| 3 good and 2 bad ones, `best_score` | **8,580** | finds at most 98.6% | 544 | **0.81 ms** | 4.93 ms |
| The same, about 5 different subjects | **8,534** | finds at most 87.5% | finds at most 95.6% | **0.80 ms** | – |
| 2 bad ones, `best_score` | **1,986** | finds at most 37.9% | finds at most 42.3% | **3.68 ms** | – |
| 3 good and 2 bad ones, `sum_scores` | **9,695** | 3,416 | 904 | **0.70 ms** | 2.16 ms |
| Discovery with 2 pairs | **4,647** | finds at most 89.2% | finds at most 97.3% | **1.02 ms** | – |
| The same, about 4 different subjects | **3,868** | finds at most 78.7% | finds at most 89.8% | **1.20 ms** | – |
| Discovery with 8 pairs | **329** | finds at most 52.5% | finds at most 81.2% | **14.17 ms** | – |
| Context with 2 pairs | **7,404** | 6,930 | 2,598 | **0.58 ms** | 0.95 ms |
| Context with 8 pairs | **455** | finds at most 86.1% | finds at most 90.5% | **12.79 ms** | – |

Before phase 22, BloodDB compared all vectors and did 174 to 250 of these per second. On the 26 kinds of
made-up data of `bench/kinds.py`, with 20,000 vectors each and the default effort, it finds 99.8% on average over all ten kinds
of requests, and Qdrant 78.8%. It's at least as good in each of the 260 combinations. The lowest is 81.5%, for a context with
eight pairs and long vectors of very different lengths, where Qdrant finds 14.4%.

With sparse vectors (`bench/sparse.py`, results in `bench/results/sparse-splade100k.jsonl` and `sparse-splade1m.jsonl`),
medians of three rounds. The data is that of the sparse track of the BigANN benchmark 2023: texts from MS MARCO as SPLADE
vectors. BloodDB and Qdrant's default setup find 100% of the best, Qdrant with `uint8` and one segment 99.4% to 99.8%:

| 100,000 texts | BloodDB per second | Qdrant, default | Qdrant, uint8 | One client: BloodDB | Qdrant, default | Qdrant, uint8 |
|---|--:|--:|--:|--:|--:|--:|
| best 10 | 46,432 | 11,127 | 14,975 | 0.13 ms | 0.27 ms | 0.38 ms |
| best 100 | 21,944 | 9,692 | 14,145 | 0.31 ms | 0.35 ms | 0.43 ms |
| best 10, 50% fit | 43,401 | 8,563 | 13,603 | 0.14 ms | 0.28 ms | 0.39 ms |
| best 10, 10% fit | 41,279 | 1,296 | 13,693 | 0.15 ms | 2.21 ms | 0.41 ms |
| best 10, 1% fit | 30,786 | 4,086 | 4,158 | 0.22 ms | 0.74 ms | 1.77 ms |
| best 10, 0.1% fit | 91,279 | 8,682 | 11,415 | 0.06 ms | 0.32 ms | 0.54 ms |

| A million texts | BloodDB per second | Qdrant, default | Qdrant, uint8 | One client: BloodDB | Qdrant, default | Qdrant, uint8 |
|---|--:|--:|--:|--:|--:|--:|
| best 10 | 7,424 | 2,285 | 2,356 | 0.75 ms | 0.98 ms | 2.83 ms |
| best 100 | 6,549 | 2,201 | 2,501 | 1.05 ms | 1.06 ms | 2.83 ms |
| best 10, 50% fit | 8,984 | 2,263 | 2,512 | 0.77 ms | 1.00 ms | 2.82 ms |
| best 10, 10% fit | 8,165 | 2,166 | 2,412 | 0.82 ms | 1.03 ms | 2.86 ms |
| best 10, 1% fit | 4,280 | 386 | 2,272 | 1.16 ms | 5.49 ms | 3.14 ms |
| best 10, 0.1% fit | 16,394 | 1,195 | 1,319 | 0.41 ms | 1.74 ms | 5.20 ms |

Everything is uploaded and indexed after 2.5 s and 23.6 s, with Qdrant's default setup after 5.2 s and 49.8 s. BloodDB then
holds 0.19 GB and 0.75 GB of memory of its own, and Qdrant 0.59 GB and 2.24 GB. Before phase 21, BloodDB compared all
vectors and did 223 searches per second with 100,000 texts.

With several vectors per point (`bench/multi.py`, results in `bench/results/multi-marco.jsonl`), medians of three rounds, each
setup with the fastest `hnsw_ef` that finds at least 99%. Qdrant was tried with up to 512. The data is 20,000 texts from MS MARCO
as 1,690,400 vectors of 128 numbers from ColBERTv2, and 500 questions with 32 vectors each:

| Request | BloodDB per second | Qdrant, int8 | Qdrant, default | BloodDB, one client | Faster Qdrant, one client |
|---|--:|--:|--:|--:|--:|
| The best 10 | **3,476** | 94 | 65 | **1.56 ms** | 56.69 ms |
| The best 100 | **429** | finds at most 96.7% | finds at most 98.4% | **15.02 ms** | – |
| The best 10, 10% of the points fit | **2,034** | 298 | 201 | **3.22 ms** | 23.49 ms |
| The best 10, 1% fit | **3,743** | 1,760 | 1,595 | **1.89 ms** | 3.30 ms |
| The best 10 of 100 given ones | **5,675** | 2,881 | 2,829 | **1.20 ms** | 1.83 ms |
| 3 good examples, `best_score` | **1,629** | finds at most 97.6% | finds at most 98.4% | **4.16 ms** | – |
| 2 good examples and 1 bad one | **1,761** | finds at most 98.0% | finds at most 98.5% | **3.77 ms** | – |
| 1 bad example | **70** | finds at most 94.0% | finds at most 97.6% | **102.21 ms** | – |
| Discovery with 2 pairs | **117** | finds at most 88.8% | finds at most 95.0% | **55.87 ms** | – |

Everything is uploaded and indexed after 18 s, with Qdrant after 806 s (int8) and 531 s (default). BloodDB then uses
1.60 GB of memory, 0.72 GB of them its own, and Qdrant 1.29 GB (int8) and 1.24 GB (default), with 2.6 GB in one
round of each. BloodDB may need 25% more at most, so this has to become less. Before phase 23, BloodDB compared all vectors
and found the best 10 for 13 questions per second, and the best for three examples for 4.

The computer had other work to do for some of that time: while Qdrant built its indexes in rounds 2 and 3, so the times above
are the shortest of the three rounds and not their medians, and during a part of the searches of Qdrant's default setup in
round 2.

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
- Following links with a filter needs the nearest points that fit as leaders, too. Otherwise a walk ends among the nearest
  points, none of which may fit. With filters against the query and 100,000 vectors it found 59% to 95%, and now it
  finds over 99%. With a million it's 97.6% to 99.6% at `hnsw_ef` 128.
- Branches that nobody can foresee are expensive in the innermost loops. Writing them as arithmetic made searches about
  8% faster, without the server (`Walker.meet` and `insert` in `src/graph/walk.blood`).
- Waiting for memory dominates. Asking for all neighbours' sketches before scoring any roughly doubled the speed.
- Stopping by distance beats a fixed number of candidates: about twice as fast at equal recall.
- Parts of files have to start at multiples of 128 bytes, the size of a cache line on Apple's processors. At multiples of
  64, searches were 20% slower.
- Sparse vectors: blocks of four are better than blocks of eight, although their bounds take twice the space. And in a loop
  that compares dimensions, `if a == b { … }` is a branch that nobody can foresee. Noting down all of them and moving on
  only after those that are equal took a fifth off the time to find the best 100.
- A walk that is led by a score with jumps in it, like that of a recommendation with bad examples, gets lost. Asking for near
  vectors among those on the right side is quicker and finds more.
- How many candidates have to be compared can't be a constant. In tight groups, all estimates are off in the same direction. A
  sample of 64 shows how far off they are, for each request.
- `@inline` is a hint. A small function in the innermost loop that got a second caller wasn't merged into the loop any more,
  which made plain searches 3% slower. `@inline(always)` keeps it there.
- With several vectors per point, no number of points to compare is right for every query. What the first comparisons say about
  the guesses tells when to stop.
- In Blood, `for x in p.list` copies every element if `p` is itself the variable of a loop or lives in a closure. With whole
  indexes in the list, that took 30 GB for a moment. A small function that gets `p` as a parameter and goes through the list by
  numbers copies nothing, and `std.perf.heap_bytes()` in a test keeps it that way.
- Sizes read from a file have to be multiplied with care. A damaged index whose numbers overflowed stopped the server instead of
  being made again.
- On macOS, `madvise(WILLNEED)` on a private writable mapping copies every page into the program's own memory. Files are
  read ahead while they are mapped read-only, and mapped writable afterwards.
- One data set says nothing about recall. Tight groups, vectors of different lengths and copies each broke something that
  embeddings of texts didn't show. `bench/kinds.py` and `src/index/kinds_tests.blood` have them all.
- Blood 0.0.28 refuses `view [u32]` as a struct field once it is captured by a parallel closure ("invalid_bir rule 33").
  Write `[u32]`.

## Next

1. A shard usually has a few pieces, and each is searched with full effort. One search over all of them together should
   cost hardly more than over one.
2. Less memory with several vectors per point. Today it's 29% more than Qdrant's default setup takes.
3. With a million sparse vectors, 80% of the time goes into adding up the bounds of all blocks. Bounds for larger groups of
   blocks, with similar vectors next to each other, could spare most of that.
4. Snapshots, and then all of Qdrant's own tests.
5. gRPC, API keys, TLS and inference.
6. Clustering, client libraries, the dashboard, Linux, and the comparison with other databases.
