# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["huggingface-hub>=0.30", "numpy>=2.1,<3", "pyarrow>=18", "safetensors>=0.5", "torch>=2.6", "transformers>=4.50,<6"]
# ///
"""Turn passages of MS MARCO into ColBERT vectors: one for each token, so about 85 per passage.

    uv run bench/texts.py [PASSAGES] [QUERIES]

Needs .data/marco/validation.parquet, and downloads the model on the first run. Writes to .data/marco:
  base.f32    all vectors of all passages, 128 little-endian float32 each
  ends.u64    for each passage, how many vectors there are up to its last one
  query.f32   all vectors of all queries, 32 for each
  truth.u32   for each query, the 100 passages with the highest sum of best matches, best first
  meta.json   sizes

A passage's id is its place in ends.u64. The true best ones are computed here by comparing everything.
"""

import json
import string
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import torch
from huggingface_hub import hf_hub_download
from safetensors.torch import load_file
from transformers import AutoTokenizer, BertModel

FOLDER = Path(__file__).resolve().parent.parent / ".data" / "marco"
MODEL = "colbert-ir/colbertv2.0"
TOP = 100
BATCH = 64
# How ColBERT marks queries and passages, and how long they may be, as its artifact.metadata says.
QUERY_MARK, PASSAGE_MARK = "[unused0]", "[unused1]"
QUERY_TOKENS, PASSAGE_TOKENS = 32, 180


class ColBert:
    """The model: BERT, and a layer that makes 128 numbers of its 768."""

    def __init__(self) -> None:
        self.device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL)
        self.bert = BertModel.from_pretrained(MODEL, add_pooling_layer=False).to(self.device).eval()
        self.linear = load_file(hf_hub_download(MODEL, "model.safetensors"))["linear.weight"].to(self.device)
        marks = self.tokenizer(list(string.punctuation), add_special_tokens=False)["input_ids"]
        self.punctuation = np.array(sorted({ids[0] for ids in marks}))

    def embed(self, tokens: torch.Tensor, is_read: torch.Tensor) -> np.ndarray:
        """Unit vectors for all tokens. Those that aren't read only see the others."""
        with torch.inference_mode():
            hidden = self.bert(tokens.to(self.device), attention_mask=is_read.to(self.device)).last_hidden_state
            return torch.nn.functional.normalize(hidden @ self.linear.T, dim=-1).float().cpu().numpy()

    def marked(self, texts: list[str], mark: str, length: int, padding: str) -> tuple[torch.Tensor, torch.Tensor]:
        """Tokens with the mark after the first one."""
        out = self.tokenizer(texts, truncation=True, max_length=length - 1, padding=padding, return_tensors="pt")
        tokens, is_read = out["input_ids"], out["attention_mask"]
        marks = torch.full((len(texts), 1), self.tokenizer.convert_tokens_to_ids(mark))
        return torch.cat([tokens[:, :1], marks, tokens[:, 1:]], 1), torch.cat([is_read[:, :1], is_read[:, :1], is_read[:, 1:]], 1)

    def passages(self, texts: list[str]) -> list[np.ndarray]:
        """The vectors of each passage, without those of punctuation."""
        tokens, is_read = self.marked(texts, PASSAGE_MARK, PASSAGE_TOKENS, "longest")
        vectors = self.embed(tokens, is_read)
        is_kept = is_read.numpy().astype(bool) & ~np.isin(tokens.numpy(), self.punctuation)
        return [v[kept] for v, kept in zip(vectors, is_kept, strict=True)]

    def queries(self, texts: list[str]) -> np.ndarray:
        """Always 32 vectors: short queries are filled up with masks, and the model guesses what could be there."""
        tokens, is_read = self.marked(texts, QUERY_MARK, QUERY_TOKENS, "max_length")
        return self.embed(torch.where(is_read.bool(), tokens, self.tokenizer.mask_token_id), is_read)


def read_texts(passages: int, queries: int) -> tuple[list[str], list[str]]:
    """The first different passages, and the first questions that some of them were found for."""
    texts: dict[str, None] = {}
    asked: list[str] = []
    for row in pq.read_table(FOLDER / "validation.parquet", columns=["query", "passages"]).to_pylist():
        if len(texts) >= passages:
            break
        asked.append(row["query"])
        texts.update(dict.fromkeys(row["passages"]["passage_text"]))
    return list(texts)[:passages], asked[:queries]


def write_passages(model: ColBert, texts: list[str]) -> np.ndarray:
    """Writes the vectors of all passages one after the other, and returns where each passage ends."""
    lengths = np.zeros(len(texts), dtype=np.int64)
    with open(FOLDER / "base.f32", "wb") as out:
        for start in range(0, len(texts), BATCH):
            for i, rows in enumerate(model.passages(texts[start : start + BATCH]), start):
                out.write(rows.astype("<f4").tobytes())
                lengths[i] = len(rows)
            if start % (BATCH * 50) == 0:
                print(f"{start} passages, {lengths.sum()} vectors", flush=True)
    ends = np.cumsum(lengths)
    ends.astype("<u8").tofile(FOLDER / "ends.u64")
    return ends


def best_passages(query: np.ndarray, base: np.ndarray, starts: np.ndarray) -> np.ndarray:
    """The passages with the highest sum of the best match for each vector of the query."""
    scores = np.maximum.reduceat(query @ base.T, starts, axis=1).sum(axis=0)
    return np.lexsort((np.arange(len(scores)), -scores))[:TOP]


def main() -> None:
    passages = int(sys.argv[1]) if len(sys.argv) > 1 else 20_000
    queries = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    texts, asked = read_texts(passages, queries)
    model = ColBert()
    probes = np.concatenate([model.queries(asked[i : i + BATCH]) for i in range(0, len(asked), BATCH)])
    probes.astype("<f4").tofile(FOLDER / "query.f32")
    ends = write_passages(model, texts)
    base = np.fromfile(FOLDER / "base.f32", dtype="<f4").reshape(int(ends[-1]), -1)
    starts = np.concatenate([[0], ends[:-1]])
    truth = np.stack([best_passages(p, base, starts) for p in probes]).astype("<u4")
    truth.tofile(FOLDER / "truth.u32")
    meta = {
        "model": MODEL,
        "passages": len(texts),
        "vectors": len(base),
        "dim": base.shape[1],
        "queries": len(asked),
        "query_vectors": probes.shape[1],
    }
    (FOLDER / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
