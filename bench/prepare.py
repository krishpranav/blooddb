"""Turn a downloaded Parquet dataset into flat files both databases can load.

Writes, next to the Parquet files:
  base.f32    N x dim little-endian float32, in the order the points are inserted
  query.f32   Q x dim
  truth.u32   Q x 100 ids of the true nearest points by cosine, nearest first
  meta.json   sizes, and how the result compares with the publisher's answers

A point's id is its row in base.f32. The true neighbours are computed here by comparing every
query with every point, then checked against the answers published with the dataset.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

TOP = 100
BLOCK_ROWS = 100_000


def vector_column(table):
    """The embedding column as a 2-D float32 array."""
    column = table.column("emb").combine_chunks()
    return np.asarray(column.flatten(), dtype=np.float32).reshape(len(column), -1)


def unit(rows):
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.all(norms > 0):
        raise SystemExit("the dataset has a zero vector, which has no cosine similarity")
    return rows / norms


def merge_top(best_scores, best_ids, scores, ids):
    """Keep the TOP best of what we had and a new block, ties broken by the lower id."""
    all_scores = np.concatenate([best_scores, scores], axis=1)
    all_ids = np.concatenate([best_ids, np.broadcast_to(ids, scores.shape)], axis=1)
    order = np.lexsort((all_ids, -all_scores), axis=1)[:, :TOP]
    return np.take_along_axis(all_scores, order, 1), np.take_along_axis(all_ids, order, 1)


def main():
    folder = Path(sys.argv[1])
    queries_table = pq.read_table(folder / "test.parquet")
    queries = vector_column(queries_table)
    unit_queries = unit(queries)
    count, dim = 0, queries.shape[1]
    best_scores = np.full((len(queries), TOP), -np.inf, dtype=np.float32)
    best_ids = np.full((len(queries), TOP), 2**32 - 1, dtype=np.int64)
    original_ids = []

    with open(folder / "base.f32", "wb") as out:
        for batch in pq.ParquetFile(folder / "shuffle_train.parquet").iter_batches(BLOCK_ROWS):
            rows = np.asarray(batch.column("emb").flatten(), dtype=np.float32).reshape(-1, dim)
            if not np.isfinite(rows).all():
                raise SystemExit("the dataset has a value that is not a number")
            out.write(rows.astype("<f4").tobytes())
            original_ids.append(np.asarray(batch.column("id"), dtype=np.int64))
            scores = unit_queries @ unit(rows).T
            ids = np.arange(count, count + len(rows), dtype=np.int64)
            keep = np.argpartition(-scores, TOP, axis=1)[:, :TOP]
            best_scores, best_ids = merge_top(
                best_scores, best_ids, np.take_along_axis(scores, keep, 1), ids[keep]
            )
            count += len(rows)

    queries.astype("<f4").tofile(folder / "query.f32")
    best_ids.astype("<u4").tofile(folder / "truth.u32")

    published = pq.read_table(folder / "neighbors.parquet").column("neighbors_id").to_pylist()
    ours = np.concatenate(original_ids)[best_ids]
    agree = np.mean([len(set(a[:10]) & set(b[:10])) / 10 for a, b in zip(ours.tolist(), published)])
    meta = {"count": count, "dim": dim, "queries": len(queries), "agrees_with_published_top10": float(agree)}
    (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
