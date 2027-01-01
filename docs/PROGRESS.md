# Progress

What works, what was measured, and what comes next. Keep this file true: it is where work is picked up again.

The target is Qdrant 1.21.0 (`../reference/qdrant`, commit 59dc45d): 71 REST endpoints, 431 schemas, the gRPC API, clustering, and the dashboard.

## State

| Part | State |
|---|---|
| Search core (sketches, graph builder, walk, exact check) | works, 29 tests pass |
| Storage, segments, optimizers | not started |
| Payload indexes, filters, full text | not started |
| REST server | not started |
| Compression options, sparse, multivector, hybrid, recommend, facets | not started |
| gRPC, snapshots, API keys, JWT, TLS, metrics | not started |
| Dashboard | not started |
| Clustering | not started |
| Client libraries | not started |
| Comparison with other databases | only Qdrant's baseline measured |

## Measured

Apple M2 Pro, 16 GB, Cohere embeddings with 768 dimensions, top 10.

BloodDB's core **without network or JSON**, 1M vectors, degree 48, spreads 10/3, near 6, reserve 2, slack 1.2, built in 26 s:

| recall@10 | searches/s on all cores | one search alone |
|---|---|---|
| 0.967 | 125,841 | 61 us |
| 0.983 | 102,628 | 73 us |
| 0.992 | 70,377 | 107 us |
| 0.995 | 49,726 | 145 us |

Qdrant **over HTTP**, 1M vectors: default setup about 4,200/s at 0.95 and 1,700/s at 0.99; one segment 3,602/s at 0.981 and 1,606/s at 0.993. Raw results are in `bench/results/`.

These two tables can't be compared with each other: the second includes HTTP and JSON. A fair comparison needs BloodDB's server.

## Lessons

- A graph built by adding points one by one levelled off near 0.979 recall at 1M. The PiPNN-style builder doesn't.
- Waiting for memory dominates. Asking for all neighbours' sketches before scoring any roughly doubled the speed.
- Stopping by distance (`reach`) beats a fixed number of candidates: about twice as fast at equal recall.
- Blood 0.0.28 refuses `view [u32]` as a struct field once it is captured by a parallel closure ("invalid_bir rule 33"). Write `[u32]`.
