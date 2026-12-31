"""How BloodDB works, as a picture in the style of the banner: writing, background work and searching."""

import numpy as np

from letters import block, small
from pixels import BACKS, CELLS, INK, around, dithered, dot, line, moved, paint, rgb
from shapes import Drop, single

W, H = 400, 186
TEXT, QUIET = "#ffe3cc", "#b9a0a4"
FRAME, LIT, INSIDE = "#740f20", "#f4434a", "#1f0711"
LANE, FIRST, MIDDLE, CAPTION = 56, 14, 18, 40     # a lane's height, the first one's top, and where things are in it
COLUMN, COLUMNS = 78, 88

# A blood cell in miniature. Digits are steps of the cells' colours.
SMALL_CELL = ["..788..", ".77766.", "7765566", "7654456", "6655455", ".65554.", "..544.."]
TINY_CELL = [".77.", "7656", "6455", ".54."]


def write(img, text, x, y, color, centred=False):
    mask = small(text)
    paint(img, mask, rgb(color), y, x - mask.shape[1] // 2 if centred else x)


def cell(img, x, y, rows=SMALL_CELL, lift=0):
    """A cell with its middle at x, y, and a dark line around it."""
    steps = np.array([[-1 if c == "." else int(c) for c in row] for row in rows])
    top, left = y - len(rows) // 2, x - len(rows[0]) // 2
    on = np.pad(steps >= 0, 1)
    paint(img, around(on) & ~on, rgb(INK), top - 1, left - 1)
    paint(img, steps >= 0, CELLS[np.clip(steps + lift, 0, len(CELLS) - 1)], top, left)


def box(img, x, y, w, h, color=FRAME):
    """A piece: a frame with round corners, with its middle at x, y."""
    mask = block(h, w, 3, 3, 3, 3)
    inner = mask & moved(mask, 1, 0) & moved(mask, -1, 0) & moved(mask, 0, 1) & moved(mask, 0, -1)
    top, left = y - h // 2, x - w // 2
    paint(img, mask & ~inner, rgb(color), top, left)
    paint(img, inner, rgb(INSIDE), top, left)


def arrow(img, x, y):
    for i in range(9):
        dot(img, x - 5 + i, y, rgb(LIT))
    for i in range(1, 4):
        dot(img, x + 3 - i, y - i, rgb(LIT))
        dot(img, x + 3 - i, y + i, rgb(LIT))


def links(img, spots, pairs, color, every):
    for a, b in pairs:
        for n, (x, y) in enumerate(line(spots[a], spots[b])):
            if n % every == 0:
                dot(img, x, y, rgb(color))


def piece(img, x, y, color=FRAME):
    """A small piece with three cells."""
    box(img, x, y, 20, 18, color)
    for dx, dy in ((-4, -3), (4, -2), (-1, 4)):
        cell(img, x + dx, y + dy, TINY_CELL)


SPOTS = [(-18, -7), (-8, 6), (-3, -8), (7, 1), (17, -7), (18, 8)]
PAIRS = [(0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (3, 4), (3, 5), (4, 5)]
WAY = [(0, 2), (2, 3), (3, 5)]


def big_piece(img, x, y, linked=False, way=False):
    box(img, x, y, 52, 32, LIT if linked else FRAME)
    spots = [(x + dx, y + dy) for dx, dy in SPOTS]
    if linked:
        links(img, spots, PAIRS, "#a3162a", 2)
    if way:
        links(img, spots, WAY, "#ffeeda", 1)
    for i, (at, down) in enumerate(spots):
        passed = not way or any(i in pair for pair in WAY)
        cell(img, at, down, lift=0 if passed else -3)


def change(img, x, y):
    size = 30
    picture = single(lambda middle: Drop(middle - [0, 4, 0], 6, 14), size, 28, 26)
    on = np.pad(picture.cover >= 0.5, 1)
    paint(img, around(on) & ~on, rgb(INK), y - size // 2 - 1, x - size // 2 - 1)
    paint(img, on[1:-1, 1:-1], CELLS[dithered(picture.light ** 0.92, len(CELLS), 0.85)], y - size // 2, x - size // 2)


def log(img, x, y):
    """A list of changes that grows. The newest one is at its end."""
    box(img, x, y, 32, 30)
    for i, length in enumerate((20, 15, 22, 17, 21)):
        newest = i == 4
        paint(img, np.ones((2, length), bool), rgb(LIT if newest else "#7d6a70"), y - 11 + 5 * i, x - 11)


def view(img, x, y):
    """What searches see: all pieces, and the new one among them."""
    for dx, dy, color in ((-16, -5, FRAME), (16, -5, FRAME), (0, 5, LIT)):
        piece(img, x + dx, y + dy, color)


def few(img, x, y):
    for dx, dy in ((-17, 5), (1, -6), (18, 5)):
        piece(img, x + dx, y + dy)


def query(img, x, y):
    """A new vector, somewhere among the others."""
    for turn in range(40):
        angle = 2 * np.pi * turn / 40
        if turn % 4 < 2:
            dot(img, x + round(11 * np.cos(angle)), y + round(11 * np.sin(angle)), rgb("#ff7c6c"))
    cell(img, x, y, lift=2)


def compare(img, x, y):
    """Candidates and how near they really are. The best ones are kept."""
    for i, length in enumerate((38, 33, 29, 17, 12)):
        kept = i < 3
        bar = block(4, length, tr=2, br=2)
        paint(img, bar, rgb(LIT if kept else "#57474d"), y - 15 + 6 * i, x - 19)
        paint(img, bar & ~moved(bar, 1, 0), rgb("#ff8f7d" if kept else "#7d6a70"), y - 15 + 6 * i, x - 19)


def answer(img, x, y):
    for i in range(3):
        write(img, str(i + 1), x - 12, y - 15 + 11 * i, TEXT)
        cell(img, x + 4, y - 12 + 11 * i, lift=1 - i)


LANES = [
    ("WRITING", [("CHANGE", change), ("LOG ON DISK", log), ("NEW PIECE", lambda img, x, y: piece(img, x, y, LIT)), ("NEW VIEW", view)]),
    ("BACKGROUND", [("SMALL PIECES", few), ("MERGED", big_piece), ("LINKED", lambda img, x, y: big_piece(img, x, y, True))]),
    ("SEARCHING", [("QUERY", query), ("FOLLOW LINKS", lambda img, x, y: big_piece(img, x, y, True, True)), ("COMPARE", compare), ("ANSWER", answer)]),
]


def how():
    y, x = np.mgrid[0:H, 0:W]
    img = BACKS[dithered(0.05 + 0.33 * (x / W) * (y / H), len(BACKS))].copy()
    for n, (name, steps) in enumerate(LANES):
        top = FIRST + n * (LANE + 2)
        write(img, name, 16, top + MIDDLE - 3, TEXT)
        for i, (caption, draw) in enumerate(steps):
            middle = COLUMNS + COLUMN // 2 + i * COLUMN
            draw(img, middle, top + MIDDLE)
            write(img, caption, middle, top + CAPTION, QUIET, centred=True)
            if i > 0:
                arrow(img, middle - COLUMN // 2, top + MIDDLE)
        if n > 0:
            for at in range(16, W - 16, 4):
                dot(img, at, top - 6, rgb("#571527"))
    return img
