"""Read the files that prepare.py writes."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / ".data"


@dataclass(frozen=True)
class Dataset:
    name: str
    folder: Path
    base: np.ndarray
    queries: np.ndarray
    truth: np.ndarray


def load(name):
    folder = DATA / name
    meta = json.loads((folder / "meta.json").read_text())
    dim = meta["dim"]
    return Dataset(
        name=name,
        folder=folder,
        base=np.memmap(folder / "base.f32", dtype="<f4", mode="r").reshape(-1, dim),
        queries=np.fromfile(folder / "query.f32", dtype="<f4").reshape(-1, dim),
        truth=np.fromfile(folder / "truth.u32", dtype="<u4").reshape(meta["queries"], -1),
    )
