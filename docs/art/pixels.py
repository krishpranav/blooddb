"""The colours, and what is needed to put things onto the pixel grid and into files."""

import numpy as np
from PIL import Image

CELL = ["#16040b", "#2b0610", "#4b0a18", "#740f20", "#a3162a", "#d22235", "#f4434a", "#ff7c6c", "#ffb89c", "#ffeeda"]
BACK = ["#0d0307", "#15050b", "#1f0711", "#2c0a17", "#3d0e1d", "#521326"]
FACE = ["#fff6e6", "#ffe3cc", "#ffc8ad", "#ffa78f"]
INK, WHITE, SIDE, UNDER = "#0d0307", "#ffffff", "#a3162a", "#740f20"
ZOOM = 4                                      # how many pixels of the file one pixel of a drawing covers, each way
PATTERN = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + 1 / 32


def rgb(color):
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], np.uint8)


def table(colors):
    return np.array([rgb(c) for c in colors])


CELLS, BACKS, FACES = table(CELL), table(BACK), table(FACE)


def dithered(value, steps, strength=1.0):
    """Which of the steps each pixel gets for a value from 0 to 1: in-between values mix two steps."""
    h, w = value.shape
    pattern = np.tile(PATTERN, (h // 4 + 1, w // 4 + 1))[:h, :w]
    mixed = np.floor(np.clip(value, 0, 1) * (steps - 1) + 0.5 + (pattern - 0.5) * strength)
    return np.clip(mixed, 0, steps - 1).astype(int)


def moved(mask, dy, dx):
    out = np.zeros_like(mask)
    h, w = mask.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = mask[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def around(mask):
    return moved(mask, 1, 0) | moved(mask, -1, 0) | moved(mask, 0, 1) | moved(mask, 0, -1)


def paint(img, mask, color, top, left):
    """Colour the pixels of a mask that are inside the picture. `color` is one colour or one per pixel."""
    ys, xs = np.nonzero(mask)
    inside = (ys + top >= 0) & (ys + top < img.shape[0]) & (xs + left >= 0) & (xs + left < img.shape[1])
    ys, xs = ys[inside], xs[inside]
    img[ys + top, xs + left] = color if np.ndim(color) == 1 else color[ys, xs]


def shaded(light, lift=0):
    """The colours of a lit shape; `lift` makes it that many steps brighter, or darker if negative."""
    return CELLS[np.clip(dithered(light ** 0.92, len(CELL), 0.85) + lift, 0, len(CELL) - 1)]


def sprite(img, picture, top, left, lift=0):
    """A lit shape with a dark line around it."""
    on = np.pad(picture.cover >= 0.5, 1)
    paint(img, around(on) & ~on, rgb(INK), top - 1, left - 1)
    paint(img, on[1:-1, 1:-1], shaded(picture.light, lift), top, left)


def line(a, b):
    """The pixels from a to b, both (x, y)."""
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1]), 1))
    return [(int(round(a[0] + (b[0] - a[0]) * i / n)), int(round(a[1] + (b[1] - a[1]) * i / n))) for i in range(n + 1)]


def dot(img, x, y, color):
    if 0 <= y < img.shape[0] and 0 <= x < img.shape[1]:
        img[y, x] = color


def corners(shape):
    """The pixels that are left out so that a picture's corners are round."""
    out = np.zeros(shape, bool)
    for y, inset in enumerate((6, 4, 3, 2, 1, 1)):
        for row in (y, shape[0] - 1 - y):
            out[row, :inset] = out[row, shape[1] - inset:] = True
    return out


def numbered(frames, hidden):
    """Frames as numbers of colours, and the colours. Number 0 is see-through: the `hidden` pixels."""
    flat = np.stack(frames).astype(np.uint32)
    codes = (flat[..., 0] << 16) | (flat[..., 1] << 8) | flat[..., 2]
    colors, numbers = np.unique(codes, return_inverse=True)
    if len(colors) > 255:
        raise ValueError(f"{len(colors)} colours are too many for one picture")
    numbers = numbers.reshape(codes.shape).astype(np.uint8) + 1
    numbers[:, hidden] = 0
    return numbers, [0, 0, 0] + [int(c) >> shift & 255 for c in colors for shift in (16, 8, 0)]


def enlarged(numbers, colors):
    img = Image.fromarray(numbers.repeat(ZOOM, 0).repeat(ZOOM, 1), "P")
    img.putpalette(colors)
    return img


def save_still(path, img, hidden):
    numbers, colors = numbered([img], hidden)
    enlarged(numbers[0], colors).save(path, optimize=True, transparency=0)


def save_moving(path, frames, hidden, frame_ms):
    """After the first frame only what changes is stored: the rest is see-through."""
    numbers, colors = numbered(frames, hidden)
    changes = [np.where(now == before, 0, now) for before, now in zip(numbers, numbers[1:], strict=False)]
    first, *rest = (enlarged(n, colors) for n in [numbers[0], *changes])
    first.save(path, save_all=True, append_images=rest, duration=frame_ms, loop=0, disposal=1, transparency=0, optimize=False)
