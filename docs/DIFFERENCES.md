# Where BloodDB differs from Qdrant on purpose

BloodDB gives the same answers as Qdrant 1.21.0. Where it doesn't, it's either listed here or a mistake. What is
still missing is in [PROGRESS.md](PROGRESS.md).

## Qdrant leaves it to chance

| | Qdrant | BloodDB |
|---|---|---|
| Points with equal scores | In any order | By id, the larger one first where higher scores are better |
| Groups that are equally good | In any order | The one that was found first comes first |
| Points with equal `order_by` values | In any order | By id |
| Named vectors of a point | In any order | By name |
| An upload in which one point has a vector with a wrong name or of a wrong kind | Some of the other points are stored | Nothing is stored |
| Two names of vectors that don't exist | Either of them is named in the error | The first one |
| Several fields lack an index that strict mode asks for | Any of them is named | The first one |
| Several mistakes in the points or defaults of a formula | Any of them is named | The first one |

## Qdrant isn't exact

- **Scores** are always exact, also with quantization and with `rescore: false`.
- **Counts** are exact, also with `exact: false`, and so are facets.
- **Sparse vectors** keep their weights as they came, whatever the index settings say, and their scores are added
  up in a fixed order.
- **BM25** never counts texts that are deleted.
- **Dates** are compared to the microsecond, with an index and without. A leap second (`23:59:60`) is the start of
  the next minute.
- **Groups** read their values from the whole payload, also if the path has the index of a list.

## Qdrant closes the connection

- A query to a collection with custom sharding that has no shards yet finds nothing, instead of ending in a crash.
- `discover` with a pair of examples, one of which doesn't have the vector, answers
  `404 Vector with name "x" for point not found`.

## Requests

- **A list isn't taken for an object.** Qdrant also accepts the fields of an object as a list, which nobody uses
  but which has a price: it reads the multivector `[[1, 2], [3, 4]]` as a sparse vector with the indices 1 and 2.
  BloodDB reads it as a multivector.
- **`GET /`** says `blooddb - vector search engine`. The version is that of the Qdrant whose API it speaks, so that
  clients know what they can use. There's no `commit`.
- **`PATCH /debugger`** answers `false`, because there is no profiler to switch on. Qdrant does the same on macOS.

## Connections and compression

- **Answers under 4 KiB aren't compressed,** unless the client refuses plain ones. Qdrant compresses even 20 bytes,
  which takes longer than sending them as they are.
- **If a client likes several codings equally,** it gets gzip, zstd, deflate or brotli, in this order. Qdrant prefers
  brotli, the slowest one.
- **Compressed answers have a `content-length`.** Qdrant sends them in chunks.
- **A body may pause for 60 seconds,** and then the connection is closed. Qdrant goes on waiting. The limits for the head
  of a request and for idle connections are those of the settings, as in Qdrant.
- **A body in chunks that gets too long** ends the connection after the same answer that Qdrant gives. Qdrant reads
  the rest of it and goes on.
- **`expect: 100-continue`** isn't answered with `100 Continue` if the whole body is there already.
- **Clients with HTTP 1.0** are told that the connection closes. Qdrant closes it without a word.
- **A body that claims to be gzip and isn't** is called `corrupt gzip stream`. In Qdrant the words depend on where the
  reading stopped.

## Keys and tokens

- **Each entry of `access` in a token has to be an object,** as in Qdrant's documentation. Qdrant also takes a list with the same
  values in the right order.
- **`alg` in the head of a token has to be a text.** Qdrant also takes `{"HS256": null}`.
- **The warning about a token without `access`** shows line breaks in its `subject` as `\u{a}`, so that nobody can write
  lines into the log.

## Settings and files

- **Nothing is ever sent** to anybody. There's no usage report to switch off.
- **Names of settings:** `BLOODDB__A__B` works in the environment as well as `QDRANT__A__B`. If both are there,
  BloodDB's own counts.
- **Files** have their own format, and the folders of collections have numbers instead of names. So BloodDB can't
  open a folder of Qdrant's. Importing snapshots is planned.

## What a collection says about itself

- The status is never `grey`.
- `segments_count` is at least as high as Qdrant's would be. Inside, there are usually fewer pieces.
- Once vectors have links, a few new ones without any get some in a calm moment, from an eighth of
  `indexing_threshold` on. So `indexed_vectors_count` can be higher than Qdrant's.
- `full_scan_threshold` is compared with all vectors of a name in a shard, not with those of one segment.

## Telemetry and metrics

`/telemetry` and `/metrics` have the same names, labels and levels of detail as Qdrant's, so that dashboards and alerts
keep working. `app` is called `qdrant` there as well. Some numbers mean something else, because the two programs work
in different ways:

- **Segments** are the pieces that BloodDB really has. Nothing is ever added to a piece, so `is_appendable` is always
  `false`. Only a shard without points shows an empty one that is appendable. An index of a field is listed once the piece has a file for it, which small pieces don't get, and has no
  `histogram_bucket_size`.
- **`collection_hardware_metric_cpu`** is the time that requests took, in microseconds, whoever did the work. What was
  written counts as the bytes of the vectors and payloads that came in. Reading isn't counted.
- **Memory** is what the operating system and its allocator say. There's no number for `metadata`.
- **`search_pool`** tells the number of threads that answer requests. There are no others that wait for the disk.
- **`runtime_features`** are all off. They are switches of Qdrant's for parts that BloodDB doesn't have, or not as an
  option.
- **With `anonymize=true`**, the numbers that stand for names are made with a key that's drawn at each start. Qdrant
  always makes the same ones, so whoever guesses a name can check it.
- **Searches of segments** have the names of what was really done. New sparse vectors have no index yet and are
  counted as `plain`, where Qdrant always has one. Every query counts, also those that came together in a batch.

`/collections/NAME/optimizations` and `/collections/NAME/memory` are about those pieces as well:

- A collection without points has no idle segments. Qdrant always keeps a few.
- The steps `wait_cpu_permit`, `populate_vector_storages` and `quantization` don't exist. Work never waits for a
  processor, and vectors and sketches are written together with the rest. There's no `done` or `total`.
- New points are only in the log and in memory until they are saved, and count as `ram_bytes`. The log itself isn't in
  the report, just like Qdrant's.
- `quantized` is the part of the index file that has the sketches. It's only shown if the settings ask for quantization,
  although there are always some for larger vectors.

`/profiler/slow_requests` and `/issues` are about whole requests, not about the work of a single shard:

- `duration` is the time of the whole request, from its last byte to the answer. A batch is one request.
- `request_body` is the body that the client sent, in the client's own words. As in Qdrant, vectors are replaced by
  their lengths, payloads by the names of their fields, and lists are cut after 64 items. Requests without a body
  have `null`.
- The hints in `/issues` come in the order in which they were found, and at most 1,000 are kept. If several indexes
  would help, they always come in the same order.

## The log

`log_level`, `logger` and `POST /logger` work as in Qdrant, and the lines look the same. But they come from other parts of a
program, so a rule for some of them has other names: `blooddb::access` for answered requests (Qdrant has
`actix_web::middleware::logger`), `blooddb::requests` for those that failed because of the server, `blooddb::collections`,
`blooddb::background` and `blooddb`.

- In JSON, a line has the fields `timestamp`, `level`, `fields.message` and `target`.
- Characters that could move the cursor or start a new line are written like `\n` or `\x1b`, so that no client can fake
  a line.
- `span_events` and `buffer_size_bytes` are kept and shown, but change nothing: there are no spans, and lines are written
  within 20 ms.
- Work in the background that fails again and again for the same reason is told once.

## Strict mode

- Limits on the size of a collection count at once. Qdrant looks at the size again after every 32 checks.
- If the budget of one shard refuses a change, no shard changes anything.
- What a change by filter costs is guessed like in Qdrant. Only for conditions on ranges, texts, places and lists
  whose field has an index, BloodDB takes the real number of points.
- Payloads count by their size as plain JSON text. Qdrant counts them compressed.
