"""The speed comparison as a picture, in the style of the banner."""

import numpy as np

from letters import block, small
from pixels import BACKS, dithered, moved, paint, rgb

W, H = 400, 116
TITLE = "SEARCHES PER SECOND AT 99.5% RECALL"
ABOUT = "100,000 VECTORS OF 768 NUMBERS, 16 CLIENTS, APPLE M2 PRO"
# What bench/compare.py shows: medians of three rounds, each setup with the fastest effort that finds so much.
ROWS = [("BLOODDB", 27_955), ("QDRANT, TURBO4", 11_925), ("QDRANT, INT8", 11_745), ("QDRANT, DEFAULT", 2_105)]
LEFT, BARS, LONGEST, FIRST, STEP, THICK = 16, 116, 232, 46, 17, 9
TEXT, QUIET = "#ffe3cc", "#b9a0a4"


def write(img, text, left, top, color):
    mask = small(text)
    paint(img, mask, rgb(color), top, left)
    return mask.shape[1]


def bar(img, top, length, colors):
    """A bar that starts straight at the base line and ends round, lighter above and darker below."""
    light, plain, dark = colors
    mask = block(THICK, length, tr=3, br=3)
    paint(img, mask, rgb(plain), top, BARS)
    paint(img, mask & ~moved(mask, 1, 0), rgb(light), top, BARS)
    paint(img, mask & ~moved(mask, -1, 0), rgb(dark), top, BARS)


def chart():
    y, x = np.mgrid[0:H, 0:W]
    img = BACKS[dithered(0.05 + 0.33 * (x / W) * (y / H), len(BACKS))].copy()
    write(img, TITLE, LEFT, 14, TEXT)
    write(img, ABOUT, LEFT, 26, QUIET)
    most = max(value for _, value in ROWS)
    for i, (name, value) in enumerate(ROWS):
        top, length = FIRST + i * STEP, max(4, round(LONGEST * value / most))
        first = i == 0
        write(img, name, LEFT, top + 1, TEXT if first else QUIET)
        bar(img, top, length, ("#ff8f7d", "#f4434a", "#a3162a") if first else ("#a08a90", "#7d6a70", "#57474d"))
        write(img, f"{value:,}", BARS + length + 5, top + 1, TEXT if first else QUIET)
    img[FIRST - 4:FIRST + len(ROWS) * STEP - 4, BARS - 2] = rgb("#57474d")
    return img
