# Design

How BloodDB works inside, and why it differs from Qdrant where it does. The API is Qdrant's; the engine is not.

## One idea: data that is written never changes

Qdrant guards each segment with a lock, so a write makes searches wait and a search makes writes wait. Here every write creates new read-only data and then publishes a new **view** of the shard. A search takes the current view (one atomic step) and works on it undisturbed. Writers never wait for searches, and searches never wait for writers.

- **Segment**: rows with everything about them: ids, vectors, payloads, indexes. A single upsert makes a tiny segment; merging makes large ones. There is only one kind.
- **View**: the list of segments, and the number of the last operation in it.
- **Gone marks**: the one thing in a segment that changes. Each row has the number of the operation that replaced or deleted it, 0 while it lives. A search sees a row unless its mark is at or below the search's own view. So a search sees exactly one version of each point, also while it is being replaced.
- **Overlay**: changed payloads of rows that stay where they are. Setting a payload never moves vectors or touches the graph. (Qdrant copies the whole point to another segment when an indexed field changes.)

## Writing

1. Outside any lock: parse, check, normalize, encode, and build the new segment.
2. Under the shard's writer lock: give it the next operation number, append it to the log, mark replaced rows, publish the new view.
3. Later, by a background worker: merge small segments, build graphs, drop gone rows, fold overlays in.

A merge works from a view. When it is done, rows that went away meanwhile are marked in the new segment too, under the writer lock, before it is published.

## Files

```
storage/
  collections/NAME/config.json
  collections/NAME/SHARD/manifest.json     which segments exist, and the last operation they contain
  collections/NAME/SHARD/log/*.log         operations since then
  collections/NAME/SHARD/segments/ID/*     read-only files, mapped into memory
```

Segment files are written under a temporary name, synced, renamed, and only then listed in the manifest, which is itself replaced in one step. After a crash the manifest is loaded and the log is replayed from the operation it names.

## Searching

- A graph is walked with 1-bit sketches (`src/sketch`), then about 100 candidates are compared in full. The walk stops by distance, not after a fixed count.
- Segments without a graph are scanned: sketches first when they are large, exact when small.
- Filters use the payload indexes to find out how many rows match. Few matches: score just those. Many: walk the graph and skip the others.

## Serving

Plain threads each take one connection, answer its requests until it goes quiet, and then hand it to a single thread that watches all quiet ones. A slow request occupies one thread and nobody else waits. HTTP parsing is Blood's `http.Conn`.

## Payloads

Kept as JSON text, in the order the keys came in, as Qdrant returns them. Returning one is a copy.
