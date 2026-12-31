"""Letters made for these pictures, as masks on the pixel grid."""

import numpy as np

# Small capitals, five wide and seven high.
SMALL = {
    "A": "01110 10001 10001 11111 10001 10001 10001", "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110", "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111", "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01110", "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110", "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001", "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001", "N": "10001 11001 11001 10101 10011 10011 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110", "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101", "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110", "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110", "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001", "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100", "Z": "11111 00001 00010 00100 01000 10000 11111",
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00110 01000 10000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    ".": "0 0 0 0 0 0 1", ",": "00 00 00 00 01 01 10", "'": "1 1 0 0 0 0 0", ":": "0 0 1 0 0 1 0", "-": "000 000 000 111 000 000 000",
    "%": "11001 11010 00010 00100 01000 01011 10011", "/": "00001 00010 00010 00100 01000 01000 10000", " ": "000 000 000 000 000 000 000",
}


def small(text, gap=1):
    parts = []
    for c in text.upper():
        rows = [[int(x) for x in row] for row in SMALL[c].split()]
        parts += [np.array(rows, bool), np.zeros((7, gap), bool)]
    return np.hstack(parts[:-1])


def corner(radius):
    """How far each row of a round corner is set in, from its outermost row."""
    return [int(round(radius - np.sqrt(radius ** 2 - (radius - i - 0.5) ** 2))) for i in range(radius)]


def block(h, w, tl=0, tr=0, bl=0, br=0):
    """A rectangle with round corners of these radii."""
    m = np.ones((h, w), bool)
    for radius, top, left in ((tl, True, True), (tr, True, False), (bl, False, True), (br, False, False)):
        for i, inset in enumerate(corner(radius) if radius else []):
            y = i if top else h - 1 - i
            if inset:
                m[y, :inset] &= not left
                m[y, w - inset:] &= left
    return m


def put(m, part, y, x, value=True):
    h, w = part.shape
    m[y:y + h, x:x + w][part] = value


TALL, LOW = 38, 27          # height of capitals and of small letters
STEM, BAR = 9, 7


def big_b():
    m = np.zeros((TALL, 29), bool)
    put(m, block(21, 27, tr=10, br=9), 0, 0)
    put(m, block(21, 29, tr=9, br=10), TALL - 21, 0)
    put(m, block(9, 9, tr=4, br=4), BAR, STEM, False)
    put(m, block(9, 11, tr=4, br=4), TALL - BAR - 9, STEM, False)
    return m


def big_d():
    m = block(TALL, 31, tr=15, br=15)
    put(m, block(TALL - 2 * BAR, 31 - 2 * STEM, tr=7, br=7), BAR, STEM, False)
    return m


def small_l():
    return np.ones((TALL, STEM), bool)


def small_d():
    m = np.zeros((TALL, 28), bool)
    put(m, block(LOW, 28, tl=11, bl=11), TALL - LOW, 0)
    put(m, np.ones((TALL, STEM), bool), 0, 28 - STEM)
    put(m, block(LOW - 2 * BAR, 28 - 2 * STEM, tl=4, bl=4), TALL - LOW + BAR, STEM, False)
    return m
