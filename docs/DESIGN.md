# Design

How BloodDB works inside, and why it differs from Qdrant where it does. The API is Qdrant's, the engine is not.

## One idea: written data never changes

Qdrant guards each segment with a lock, so a write makes searches wait and a search makes writes wait. Here every
change makes new read-only data and then publishes a new **view** of the shard. A search takes the current view
and works on it undisturbed. Writers never wait for searches, and searches never wait for writers.

- **Segment** (`src/segment`): points sorted by id, with payloads and vectors, as numbered parts of one file. A single
  point makes a tiny segment, and merging makes large ones. There is only one kind.
- **Piece** (`src/shard/view.blood`): a segment and what was built for it, above all the links between its vectors.
- **View**: the list of pieces, the schema, and the number of the last change that it shows. Whoever reads a view keeps
  everything in it alive.
- **Gone marks**: the one thing that does change. Each row has the number of the change that replaced or deleted it.
  A search ignores marks that are newer than its view, so it sees exactly one version of every point, also while the
  point is being replaced.

## Writing

1. Without any lock, parse the request, check it and convert it (`src/rest`, `src/strict`, `src/store`).
2. As the shard's only writer: find the rows that it's about, make a segment of the new ones, add it to the log, mark
   the old rows, and publish the new view (`src/shard/shard.blood`).
3. With `wait=true`, bring the log to the disk before the answer. Threads that wait at the same time share one trip
   (`src/disk/log_sync.blood`).

The bytes in the log are the bytes of the new segment, so reading the log after a crash needs no work that could go
differently the second time.

## Files

```
storage/
  .blooddb.lock                  held while a server uses the folder
  state.json                     what the server has to remember about itself
  aliases/data.json
  collections/N/collection.json  settings. Folders have numbers, because names can be too long for a file
  collections/N/M/               the shard with the number M:
    manifest.json                which of the other files count, and the last change they have
    X.rows                       the rows of a piece
    X.graph                      the links between its vectors, and their sketches; with several vectors per point, their index
    X.field                      the index of one payload field for the rows of a piece
    X.sparse                     the index of the sparse vectors of a piece, for one vector name
    X.gone                       which rows are gone
    X.log                        changes that the pieces don't know of yet
```

New files are written and brought to the disk first. Then the manifest is replaced in one step, and from that moment
on they count. After a crash the manifest is read, then the logs that are newer. Files that the manifest doesn't name
are removed.

## Background work

A search looks into every piece, so there should be few. But each merge writes all rows again and links them anew. So a
piece takes in those smaller than itself once they have become a fair share of its size (`src/shard/plan.blood`). Then
there are only ever a few pieces, and a row is written again only a few times, however slowly a collection grows.

Work is done from a fixed view. When it's finished, rows that were replaced or deleted meanwhile are marked in the new
piece too, and then it takes the place of the old ones (`src/shard/improve.blood`). If there's a lot to do, it starts at
once, otherwise when nobody changes anything (`src/shard/pulse.blood`). One thread does only small jobs, so they never
wait for a large one.

## Links

Qdrant adds vectors to its graph one by one, and each of them has to search for its neighbours. BloodDB builds all links
of a piece at once (`src/graph`), much like the PiPNN method:

1. Split the vectors into small overlapping groups of near ones, at most 1,024 each.
2. In each group, compare everything with everything, by 8-bit copies. That's what processors are fastest at.
3. For each vector, keep the best candidates in each direction, and link those that lead somewhere new.
4. Make smaller layers above, each with one of 16 vectors, until 512 are left. Searches start by looking at those.

Then the weak spots that real data has:

- Groups that no link leads to are lifted into the upper layers (`rescue.blood`).
- Vectors that look the same once they are rounded are compared exactly (`exact.blood`).
- With the dot product, a few long vectors are the answer to many queries. The best answers to sample queries are
  linked with each other (`together.blood`).

The same vectors always get the same links, on any number of processors.

## Searching

Each vector also has a **sketch**: its direction from the centre of the data, with one bit per number (`src/sketch`, after
RaBitQ). Comparing two of them takes a few instructions, and it's known how wrong the result can be.

1. Walk along the links, comparing sketches. Stop by distance: when what's left is so far behind that it can't matter.
2. Compare the candidates in full, best estimate first, until no other one can still be better.
3. If the vectors are so close together that sketches can't tell them apart, walk on from the best ones with exact
   comparisons.

So scores are always exact. One number sets the effort, `hnsw_ef` (`src/index/near.blood`).

Pieces without links, and everything that asks for more than the nearest few, are searched by looking at all vectors.
[Several vectors per point](#several-vectors-per-point) and [sparse ones](#sparse-vectors) have indexes of other kinds.

### With a filter

There are two ways to find the nearest vectors that fit, and each piece takes the better one (`src/query/linked.blood`):

- **Look at all that fit.** The indexes of the payload fields list them, and their sketches are compared one after the
  other, without any links. That takes about 9 ns for each, and hardly ever misses one.
- **Walk.** The links between all vectors are followed, also over those that don't fit. That takes about as long as looking
  at 10,000 to 40,000 sketches, more with more vectors and more effort, whatever share of them fits.

So small shares are looked at and large ones are walked. To know the share, 128 points are tried: an index alone only
knows how many fit at most, and two conditions together may let far fewer through. If a field has no index, listing means
reading payloads, which takes much longer, so only rare ones are listed then.

A walk with a filter keeps two lists: the nearest vectors, and the nearest that fit. Both lead it. With only the first,
it would end among the nearest vectors even if none of them fits, and never come to the place where those are that do. For
example, somebody looks for texts like one about cats, but only among those about cars.

### By examples

Recommendations, discoveries, contexts and relevance feedback have several examples instead of one query. Their scores can
jump: one more bad example that's a little nearer, and a good point is a bad one. A walk that follows such a score gets
lost easily. So these requests are turned into searches for near vectors wherever that's possible
(`src/query/examples.blood`):

- **Sums** of likenesses to examples are the likeness to one vector, the weighted sum of the examples. Its nearest
  vectors are the answer. That covers `sum_scores` and relevance feedback, but not Manhattan distances, and not bytes, which
  such a sum doesn't fit into.
- **The best example decides** (`best_score`): the best points are among the nearest of each good example, without those that
  are nearer to a bad one.
- **Discoveries** want the points nearest to the target among those on the right side of all pairs, which means nearer to
  the good example of a pair than to its bad one. **Contexts** take any points on the right sides.

Being on the right side is a filter, and one that sketches can check without reading a vector (`src/index/examples.blood`).
The difference of a good and a bad example is one vector, and the sign of its product with a point says which of the two
is nearer. One estimate per pair is enough, and where it's too close to tell, the vectors themselves are compared. If few
points are on the right sides, all sketches are looked at instead of walking, as with other filters.

Sometimes there aren't enough points on the right sides, for example with eight pairs, or there are only bad examples. Then the
others count too, with their mixed scores (`src/index/mixed.blood`). The sketches guess the score of every point, and the best
guesses are compared exactly. How many is measured anew for each request: 64 points show how far off its guesses are, and
the comparing goes on until no remaining guess comes near the best scores any more. A fixed number was wrong for tight
groups, where all guesses of a group are off in the same direction. That's the slowest way, 12 to 15 ms with 100,000
vectors of 768 numbers. Small vectors are all compared exactly instead, which takes no longer. And where looking at all
sketches would take over 20 ms, a walk led by the guessed scores finds the candidates.

## Several vectors per point

Some models make a vector for every word of a text instead of one for all of it. A query then has several vectors too. For
each of them, the nearest vector of a point counts, and these likenesses are added up ("MaxSim"). One score for a query with
32 vectors and a text with 85 takes 2,720 comparisons, so links between whole points would be expensive to follow.

BloodDB looks for near vectors first, and only then at whole points (`src/many`, after ideas from PLAID, WARP and RaBitQ). All
vectors of a piece are grouped around centres, about four times as many as the root of their number. What's kept of each
vector is its difference to its centre, rotated, with one bit per number. There are two copies, one in the order of the
centres and one in the order of the points. Both together need about a tenth of the memory of the vectors. A search has three
steps, and each looks at fewer points, but more closely:

1. **Look around each vector of the query.** The groups near to it are gone through, the nearest pair of a query's vector and
   a centre first, until a set number of vectors has been seen. Sixteen of them are compared at once, by looking up sums of
   four bits in tables that fit into a register. Every point gets a first guess from what was found near to it. Where nothing
   was found, it's taken to be as far away as the last group that was looked at.
2. **Guess again.** The best of these points get a second guess from all of their vectors.
3. **Compare in full**, best guess first. Each comparison also shows how far off the guesses are for this query. It goes on
   until no remaining point is likely to be among the best.

So scores are always exact, and `hnsw_ef` sets the effort here too (`Effort.of` in `src/many/near.blood`).

With a filter, each point is checked in step 1 before its guess counts, and more vectors are looked at the fewer points fit. If
so few fit that it's quicker, all of them get the second guess at once. With several pieces, the largest one comes first, each
gets its share of the effort, and the others only have to beat what has been found.

**By examples** (`src/many/mixed.blood`), each point has a likeness to every example, and each likeness can be guessed in the same
two ways. What's known about a guess is its middle and its slack, learnt from the points that were compared so far
(`trend.blood`). That gives every point the best score that it can still hope for. The point with the highest hope is always
next, and only the likeness that makes it most uncertain is found out more precisely. When the points with the highest hopes are
all exact, they are the answer.

## Sparse vectors

A sparse vector has a number for each of a few dimensions, for example for each word of a text, and there may be billions
of dimensions. A score only adds up what the dimensions that are also in the query bring. Usually such vectors are
searched by going through lists: for each dimension of the query, all vectors that have it. But with the 50 dimensions of a
text, these lists together can have more entries than there are vectors.

So BloodDB doesn't ask how good a vector is, but how good it can be (`src/sparse`, after "block-max pruning"). Four
vectors in a row are a block. For each dimension, the index knows the largest value that each block has, in one byte and
rounded up. A search then has three steps:

1. **Add up the bounds.** For each block, the largest values times the query's weights give a score that none of its four
   vectors can exceed. 16 blocks are done at once, so this takes about 1 ns for 16 blocks and one dimension.
2. **Look at the best blocks.** Their vectors are compared in full, the most promising block first.
3. **Stop** as soon as the next block can't be better than the worst of the results.

That finds exactly the same vectors with exactly the same scores as a comparison of all of them. For the best 10 of 100,000
texts, about 125 are compared.

Values less than 0 have bounds of their own, for weights that are less than 0 as well. Where the bounds can't tell, all
vectors are compared after all: if fewer vectors than wanted have a score above 0 while others may have one below, or if
numbers are too large or too small to be added up safely.

With a filter, each vector is checked before it's compared. If only a few points fit, they are listed and compared one by
one (`src/query/sparse.blood`). If there are several pieces, the largest one comes first, and the others only have to beat
what it has found.

For `idf`, the index also knows how many vectors have each dimension. Vectors that are gone are subtracted, so the
weights are always those of the points that are there.

## Payloads and filters

Payloads stay JSON text, with their keys in the order they came in, as Qdrant returns them. Returning one is a copy.

A filter is first turned into a rule that is quick to check (`src/filter/rule.blood`). Some conditions mean something
slightly different in Qdrant if the field has an index, so both meanings are there (`src/filter/way.blood`).

## Indexes of payload fields

All eight types of index have one form (`src/terms`). Each piece has one file for each indexed field, and like
everything else it never changes:

- **Keys:** all different values, sorted. Numbers, dates, ids and places are turned into bytes that sort the same way, so
  a range of values is a range of keys. Places are numbered along a curve, so a shape on the map is a few ranges. For
  texts, the keys are the words.
- **Holders:** for each key, the rows that have it, in order.
- **Terms:** for each row, which keys it has. So one row can be checked without reading its payload.
- **Marks:** which rows have no value, a null, or one of the index's type. For texts also the order of the words, how
  often each comes, and how long the text is.

If the objects of a list are indexed one by one, all of this is kept for each object.

With that, every condition can do three things (`src/filter/answer.blood`): say how many rows pass at most, list them, and
check one row. A filter starts from its strictest condition and checks the others on those rows only
(`src/filter/rows.blood`). A count that one condition decides needs no row at all. Facets count keys
(`src/query/tally.blood`), and an order walks along the sorted keys until the page is full (`src/query/ordered.blood`).

BM25 goes through the lists of the query's words (`src/query/ranked.blood`). A word that most texts have adds little to a
score. So once there are enough good texts, those that have only such words can't be among the best any more, and nobody
looks at them. How rare a word is comes from the lengths of the lists, less the texts that are deleted. With a filter that
lets few points through, it's the other way round: their texts are looked up in the lists.

Points that are only in memory and in the log have no index. Their payloads are read, which gives the same answers, and
there are never many of them. The file is written together with the rows when they are saved. When an index is created for
points that are there already, one piece after the other gets it in the background. An index file that is lost, damaged
or belongs to another field is made again.

## Requests

Types say what JSON they stand for, and the code that reads, checks and writes them is made while compiling
(`src/json/derive.blood`). It behaves like Rust's serde, down to the text and the place of an error. `src/api` has the
types of the whole REST API.

All addresses are in one table, in Qdrant's order, so a wrong one is refused the same way (`src/rest/routes.blood`).

## Serving

A thread takes one client and answers its requests for as long as they keep coming. A client that goes quiet is handed to
the one thread that watches all quiet ones, and comes back when it speaks again (`src/net/serve.blood`). A slow request
holds up nobody else, and idle clients cost no thread.

That thread also ends connections on which nothing comes any more: 5 seconds for a request's head, 60 between two parts of
a body, and as long as `http_keep_alive_timeout_sec` says between two requests (`src/net/patience.blood`).

Answers of 4 KiB and more are compressed if the client takes that (`src/rest/coding.blood`). On the same computer that costs more
time than it saves, so it's only done for those who ask for it, at the fastest level of each method.

## Who may do what

If a server has keys, every request first turns into a visitor with rights, before anybody looks at its body (`src/access`). A key gives
rights for everything or for reading. A token is a text that says what its owner may do, signed with a secret of the server; the
signature is checked before anything that the token says is believed.

A handler gets a collection only for a `Pass`, and it gets that only by asking the visitor's rights. So a handler that forgets to ask
doesn't compile, and a test walks through all addresses with every kind of rights. Lists leave out what the
visitor may not see.

## Telling how it goes

Each thread that answers requests counts them in a table of its own, by address, status and collection, with the time they took
(`src/watch/tally.blood`). So counting never makes one thread wait for another. Only who asks for `/telemetry` or `/metrics` adds
up the tables.

Everything else is looked up when somebody asks, and not before: sizes and numbers of points come from the pieces, memory from the
allocator and the operating system. The names of both answers are the ones that Qdrant uses, so that dashboards made for it
work here as well. What means something else is in [DIFFERENCES.md](DIFFERENCES.md#telemetry-and-metrics).

Background work notes each of its steps with the time at which it began and ended: writing the rows, each index of a field, each
index of vectors. `/collections/NAME/optimizations` shows them, together with the work that the same rules would choose next.

Every part of a file knows how many of its bytes are in the system's cache, as the system can tell that for mapped pages
(`mincore`). `/collections/NAME/memory` adds them up for vectors, indexes, payloads and ids.

Requests that take 50 ms or longer are remembered, the 32 slowest of each kind (`src/watch/slow.blood`). Their bodies are shortened
first: a vector becomes its length, and a payload the names of its fields. So the same search with other vectors is one entry with
a count. If a search takes longer than `service.slow_query_secs`, its filters are compared with the indexes of the
collection, by the same rules that strict mode uses, and `/issues` tells which ones are missing.

Lines of the log only go into memory at first (`src/log/log.blood`). A thread writes what has gathered when its client has nothing more
to ask, or after 20 ms, or once there are 64 KiB. So a client never waits for the terminal, and many requests share one write. What
is told about a server that stops is written before it ends. If the machine loses its power, the last lines can be missing.
