"""Blood cells and drops in three dimensions, lit and brought onto the pixel grid.

Each pixel's brightness is found by following rays until they hit a shape. x points to the right, y up
and z to the viewer, who looks down a little.
"""

from dataclasses import dataclass

import numpy as np

AHEAD, TOO_FAR = 400, 800
KEY, FILL, RIM = (-0.55, 0.95, 0.60), (0.25, -0.55, 0.80), (0.95, 0.25, -0.35)


def unit(v):
    return np.asarray(v, float) / np.linalg.norm(v)


def smooth_min(a, b, soft):
    share = np.clip(0.5 + 0.5 * (b - a) / soft, 0, 1)
    return b * (1 - share) + a * share - soft * share * (1 - share)


def box_edge(dx, dy):
    """How far a point is from a rectangle, given how far it is beyond each side."""
    return np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0)


class Cell:
    """A red blood cell: a disc with a thick round rim and a dent on both sides."""

    def __init__(self, at, radius, tilt=(0, 0), height=0.44, dent=0.5):
        self.at, self.radius = np.asarray(at, float), radius
        half = height * radius / 2
        self.round, self.ring = half * 0.82, radius * 0.72
        self.wide, self.flat, self.thin = radius * 0.28 - self.round, half - self.round, half * dent
        a, b = np.radians(tilt)
        about_x = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
        about_z = np.array([[np.cos(b), -np.sin(b), 0], [np.sin(b), np.cos(b), 0], [0, 0, 1]])
        self.turn = about_z @ about_x

    def far(self, p):
        q = (p - self.at) @ self.turn
        out, high = np.hypot(q[..., 0], q[..., 2]) - self.ring, np.abs(q[..., 1])
        rim = box_edge(np.abs(out) - self.wide, high - self.flat) - self.round
        return smooth_min(rim, box_edge(out, high - self.thin), self.radius * 0.12)


class Drop:
    """A ball that runs out into a point."""

    def __init__(self, at, radius, height):
        self.at, self.radius, self.height = np.asarray(at, float), radius, height

    def far(self, p):
        q = p - self.at
        out, high = np.hypot(q[..., 0], q[..., 2]), q[..., 1]
        slope = self.radius / self.height
        rise = np.sqrt(1 - slope * slope)
        along = high * rise - out * slope
        side = out * rise + high * slope - self.radius
        return np.where(along < 0, np.hypot(out, high) - self.radius, np.where(along > rise * self.height, np.hypot(out, high - self.height), side))


@dataclass
class Picture:
    light: np.ndarray   # brightness of each pixel, 0 to 1
    cover: np.ndarray   # which share of each pixel the shapes cover
    spot: np.ndarray    # where in the scene each pixel's middle hits them


def nearest(shapes, p):
    return np.min([s.far(p) for s in shapes], axis=0)


def follow(shapes, start, ahead):
    """How far each ray goes until it hits something."""
    t, going = np.zeros(len(start)), np.arange(len(start))
    for _ in range(90):
        step = nearest(shapes, start[going] + ahead * t[going, None])
        t[going] += step
        going = going[(step > 0.01) & (t[going] < TOO_FAR)]
        if not len(going):
            break
    return t


def shadow(shapes, p, n, to_light):
    lit, s = np.ones(len(p)), np.ones(len(p))
    for _ in range(28):
        d = nearest(shapes, p + n * 0.3 + to_light * s[:, None])
        lit = np.minimum(lit, np.clip(6 * d / s + 0.15, 0, 1))
        s += np.clip(d, 0.4, 6)
    return lit


def crevice(shapes, p, n):
    """Darker where other surfaces are close."""
    near = sum((i * 1.6 - np.clip(nearest(shapes, p + n * i * 1.6), 0, i * 1.6)) / (2 ** i * i * 1.6) for i in range(1, 5))
    return np.clip(1 - 1.1 * near, 0, 1)


def brightness(shapes, p, ahead, lamp):
    n = np.stack([nearest(shapes, p + d) - nearest(shapes, p - d) for d in np.eye(3) * 0.05], -1)
    n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)
    key = lamp - p
    key /= np.linalg.norm(key, axis=-1, keepdims=True)
    half = key - ahead
    half /= np.linalg.norm(half, axis=-1, keepdims=True)
    lit = shadow(shapes, p, n, key)
    diffuse = np.clip((n * key).sum(-1), 0, 1) * lit
    shine = np.clip((n * half).sum(-1), 0, 1) ** 70 * lit
    below, behind = np.clip(n @ unit(FILL), 0, 1), np.clip(n @ unit(RIM), 0, 1) ** 1.5
    return crevice(shapes, p, n) * (0.14 + 0.60 * diffuse + 0.16 * below + 0.30 * behind) + 0.62 * shine


def render(shapes, width, height, looks_down, lamp_at, fine=4):
    """The shapes as seen on width x height pixels, whose upper left corner is the scene's (0, 0)."""
    a = np.radians(looks_down)
    ahead, up = np.array([0, -np.sin(a), -np.cos(a)]), np.array([0, np.cos(a), -np.sin(a)])
    gx, gy = np.meshgrid((np.arange(width * fine) + 0.5) / fine, (np.arange(height * fine) + 0.5) / fine)
    start = (gx[..., None] * np.array([1.0, 0, 0]) - gy[..., None] * up - ahead * AHEAD).reshape(-1, 3)
    t = follow(shapes, start, ahead)
    hit, p = t < TOO_FAR, start + ahead * t[:, None]
    light = np.zeros(len(start))
    if hit.any():
        light[hit] = brightness(shapes, p[hit], ahead, np.asarray(lamp_at, float))
    grid = (height, fine, width, fine)
    cover, total = hit.reshape(grid).mean(axis=(1, 3)), light.reshape(grid).sum(axis=(1, 3))
    middle = p.reshape(height * fine, width * fine, 3)[fine // 2::fine, fine // 2::fine]
    return Picture(np.where(cover > 0, total / np.maximum(cover * fine * fine, 1e-9), 0), cover, middle)


def single(shape_at, size, looks_down, reach, fine=4):
    """One shape in the middle of a square. The lamp is near, so that flat sides aren't lit evenly."""
    middle = np.array([size / 2, -size / 2 / np.cos(np.radians(looks_down)), 0.0])
    return render([shape_at(middle)], size, size, looks_down, middle + unit(KEY) * reach, fine)
