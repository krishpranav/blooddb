"""BloodDB's banner: blood cells as linked vectors, and three of them stacked up as a database.

A drop falls onto the stack. A ring runs over the upper cell, and signals run along the links from
neighbour to neighbour, as when a new vector finds its place.
"""

from functools import lru_cache

import numpy as np

from letters import LOW, TALL, big_b, big_d, small, small_d, small_l
from pixels import BACKS, CELLS, FACES, INK, SIDE, UNDER, WHITE, around, dithered, dot, line, moved, paint, rgb, shaded, sprite
from shapes import KEY, Cell, Drop, render, single, unit

W, H = 400, 128
FRAMES, FRAME_MS, STILL = 48, 80, 8           # STILL is the frame for the picture that doesn't move
LOOK, LOOK_AT_O = 28, 62                      # from how many degrees above things are seen
LAMP = 3.3                                    # the lamp's distance, in radiuses of what it shines on

STACK, RADIUS, GAP, ROOM = (318, 75), 46, 23.2, 132
SINKS = {0: 1.5, 1: 2.5, 2: 1.5, 4: -1}       # by how much the upper cell gives way, by frames since the drop landed
DROP_ROOM = 34
LANDS, SURFACE = 13, 49                       # the frame in which the drop touches the stack, and the line at which it does
THROWN = ((-5.2, 7.0), (-3.1, 9.2), (-1.2, 7.8), (0.8, 10.0), (2.7, 8.2), (4.9, 7.4))   # droplets: to the side and up, per frame

# x, y, radius, first tilt, half turns in one round (0: it only sways), steps darker
AROUND = [
    (17, 15, 6, (55, -25), 0, 3), (126, 15, 7, (75, -35), 0, 3), (229, 16, 8, (60, -30), 0, 2),
    (62, 112, 7, (35, -30), 0, 3), (168, 111, 7, (70, -20), 0, 3), (390, 64, 7, (50, -35), 0, 2),
    (253, 36, 14, (30, -25), 1, 1), (247, 99, 17, (70, -30), -1, 0), (383, 22, 12, (100, -35), -1, 1), (379, 105, 15, (0, -30), 1, 0),
]
FROM_STACK = {6: (296, 52), 7: (294, 92), 8: (345, 47), 9: (348, 94)}   # cells linked to the stack, and where on it
LINKS = [(6, 2), (2, 1), (1, 0), (7, 4), (4, 3), (8, 5), (9, 5), (6, 7)]
PACE, FIRST_SIGNAL = 4, 3                     # pixels a signal moves per frame, and frames from the landing to the first one

DEEP = 4                                      # how many pixels deep the letters are
WORDS, WORDS_AT = "THE VECTOR DATABASE WRITTEN IN BLOOD", (22, 88)


def background(since):
    """A glow behind the stack, and a grid whose points light up as the wave of the splash passes."""
    y, x = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((x - STACK[0]) / 108) ** 2 + ((y - STACK[1]) / 64) ** 2))
    floor = np.exp(-(((x - 110) / 220) ** 2 + ((y - 150) / 58) ** 2))
    img = BACKS[dithered(0.07 + 0.90 * glow + 0.34 * floor, len(BACKS))].copy()
    for gy in range(8, H, 16):
        for gx in range(8, W, 16):
            off = abs(np.hypot(gx - STACK[0], (gy - SURFACE) * 1.6) - since * 15)
            img[gy, gx] = rgb("#f4434a" if off < 9 else "#a3162a" if off < 20 else "#571527")
    return img


def middle_of(i, frame):
    """Where a cell is: they all float up and down a little."""
    return AROUND[i][0], AROUND[i][1] + int(round(1.5 * np.sin(2 * np.pi * (frame / FRAMES + i * 0.37))))


@lru_cache(None)
def reached(i):
    """How many frames after the landing the first signal arrives at a cell. It then goes on from there."""
    def way(x, y):
        return int(np.hypot(AROUND[i][0] - x, AROUND[i][1] - y) // PACE)
    if i in FROM_STACK:
        return FIRST_SIGNAL + way(*FROM_STACK[i])
    return min(reached(a) + way(*AROUND[a][:2]) for a, to in LINKS if to == i)


def later(since, start):
    """How many frames ago a signal started. Those that are still on their way go on in the next round."""
    return (since - start) % FRAMES


@lru_cache(None)
def cell_picture(radius, tilt, size):
    return single(lambda middle: Cell(middle, radius, tilt), size, LOOK, radius * LAMP)


def cell(img, i, frame):
    _, _, radius, (a, b), turns, dim = AROUND[i]
    x, y = middle_of(i, frame)
    size = 2 * radius + 6
    sway = 0 if turns else 22 * np.sin(2 * np.pi * (frame / FRAMES + i * 0.21))
    tilt = (round(a + sway + 180 * turns * frame / FRAMES, 3), b)
    lift = 2 if later(frame - LANDS, reached(i)) < 4 else 0
    sprite(img, cell_picture(radius, tilt, size), y - size // 2, x - size // 2, lift - dim)


def link(img, a, b, started, color):
    """A dotted line from a to b, and on it the signal that started so many frames ago."""
    for n, (x, y) in enumerate(line(a, b)):
        behind = started * PACE - n
        if 0 <= behind < 9:
            dot(img, x, y, CELLS[9 if behind < 3 else 7])
        elif n % 3 == 0:
            dot(img, x, y, rgb(color))


@lru_cache(None)
def stack_picture(sinks):
    middle = np.array([ROOM / 2, -ROOM / 2 / np.cos(np.radians(LOOK)), 0])
    lifts = (-GAP, -sinks / 2, GAP - sinks)
    return render([Cell(middle + [0, lift, 0], RADIUS, dent=0.42) for lift in lifts], ROOM, ROOM, LOOK, middle + unit(KEY) * RADIUS * LAMP)


def stack(img, since):
    picture = stack_picture(SINKS.get(since, 0))
    light = picture.light
    if 0 <= since < 11:
        across, high, deep = np.moveaxis(picture.spot, -1, 0)
        ring = np.exp(-((np.hypot(across - ROOM / 2, deep) - 4 - since * 4.4) / 2.6) ** 2)
        light = light + ring * (high > GAP - ROOM / 2 / np.cos(np.radians(LOOK))) * (0.55 - since * 0.04)
    left, top = STACK[0] - ROOM // 2, STACK[1] - ROOM // 2
    on = np.pad(picture.cover >= 0.5, 1)
    paint(img, around(on) & ~on, rgb(INK), top - 1, left - 1)
    paint(img, on[1:-1, 1:-1], shaded(light), top, left)


@lru_cache(None)
def drop_picture():
    return single(lambda middle: Drop(middle - [0, 6, 0], 7, 16), DROP_ROOM, LOOK, 30)


def drop(img, y, until=H):
    """A drop whose middle is at line y. Nothing of it is drawn from line `until` on."""
    layer = img.copy()
    sprite(layer, drop_picture(), y - DROP_ROOM // 2, STACK[0] - DROP_ROOM // 2)
    for dy, dx, step in ((3, -3, 9), (4, -4, 9), (5, -4, 9), (6, -4, 8), (2, -3, 8)):
        dot(layer, STACK[0] + dx, y + dy, CELLS[step])
    img[:until] = layer[:until]


def droplet(img, x, y, size):
    mask = np.zeros((size + 2, size + 2), bool)
    mask[1:-1, 1:-1] = True
    if size == 3:
        mask[1, 1] = mask[1, 3] = mask[3, 1] = mask[3, 3] = False
    paint(img, around(mask) & ~mask, rgb(INK), y - 1, x - 1)
    paint(img, mask, CELLS[7], y - 1, x - 1)
    dot(img, x + (size == 3), y, CELLS[9])


def falling(img, since):
    """The drop's way down, how it sinks in, and the splash."""
    if since < 0:
        drop(img, int(round(-22 + 62 * (1 + since / (LANDS + 3)) ** 2)))
    elif since < 2:
        drop(img, 46 + 7 * since, SURFACE + 1)
    for k, (aside, up) in enumerate(THROWN):
        x, y = STACK[0] + aside * since, SURFACE - up * since + since * since
        if 1 <= since < 10 and y < SURFACE:
            droplet(img, int(round(x)), int(round(y)), 3 if k % 2 == 0 and since < 6 else 2)


def depth(face):
    """A letter with its depth, and which part of the depth is its right side rather than its underside."""
    soft = face.astype(float)
    for _ in range(3):
        soft = sum(np.roll(soft, (dy, dx), (0, 1)) for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9
    looks_right = (np.roll(soft, 1, 1) - np.roll(soft, -1, 1)) > (np.roll(soft, 1, 0) - np.roll(soft, -1, 0))
    solid, side = face.copy(), np.zeros_like(face)
    for i in range(1, DEEP + 1):
        new = moved(face, i, i) & ~solid
        side |= new & moved(looks_right, i, i)
        solid |= new
    return solid, side


def body(img, face, left, top, side_color, under_color):
    """All of a letter but its face: the depth, and a dark line around it that is thicker below."""
    solid, side = depth(face)
    edge = around(solid)
    paint(img, (edge | moved(edge, 1, 0) | moved(edge, 0, 1)) & ~solid, rgb(INK), top, left)
    paint(img, solid & ~face, rgb(under_color), top, left)
    paint(img, side, rgb(side_color), top, left)


def with_room(mask):
    return np.pad(mask, ((1, DEEP + 2), (1, DEEP + 2)))


def across(shape, left, top, glint):
    """How far each pixel is behind the front of the light that runs over the letters."""
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    return left + x + (top + y) * 0.6 - glint


def letter(img, mask, left, top, glint):
    body(img, with_room(mask), left - 1, top - 1, SIDE, UNDER)
    h, w = mask.shape
    down = (np.arange(TALL - h, TALL)[:, None] / (TALL - 1)).repeat(w, 1)
    paint(img, mask, FACES[dithered(down ** 1.3, len(FACES))], top, left)
    upper, left_edge = mask & ~moved(mask, 1, 0), mask & ~moved(mask, 0, 1)
    paint(img, upper | (left_edge & (down < 0.8)), rgb(WHITE), top, left)
    far = across(mask.shape, left, top, glint)
    paint(img, mask & (((far > 0) & (far < 7)) | ((far > 10) & (far < 12))), rgb(WHITE), top, left)


@lru_cache(None)
def o_picture(size):
    return single(lambda middle: Cell(middle, 15.2, height=0.5, dent=0.3), size, LOOK_AT_O, 44, 5)


def letter_o(img, left, top, glint):
    """An o is a cell seen from above, with the same depth as the other letters."""
    size, left, top = LOW + 9, left - 4, top - 4
    picture = o_picture(size)
    face = picture.cover >= 0.5
    body(img, with_room(face), left - 1, top - 1, UNDER, "#4b0a18")
    far = across(face.shape, left, top, glint)
    paint(img, face, shaded(picture.light + 0.20 * ((far > 0) & (far < 8))), top, left)


def title(img, left, top, since):
    glint = 6 + (since - 15) * 16
    for mask in (big_b(), small_l(), None, None, small_d(), big_d(), big_b()):
        if mask is None:
            letter_o(img, left, top + TALL - LOW, glint)
        else:
            letter(img, mask, left, top, glint)
        left += (28 if mask is None else mask.shape[1]) + 5


def draw(frame):
    since = frame - LANDS
    img = background(since)
    for a, b in LINKS:
        link(img, middle_of(a, frame), middle_of(b, frame), later(since, reached(a)), "#5c1426")
    for to, at in FROM_STACK.items():
        link(img, at, middle_of(to, frame), later(since, FIRST_SIGNAL), "#a3162a")
    for i in range(len(AROUND)):
        cell(img, i, frame)
    stack(img, since)
    falling(img, since)
    title(img, 22, 31, since)
    paint(img, small(WORDS), rgb("#ff9c86"), WORDS_AT[1], WORDS_AT[0])
    return img
