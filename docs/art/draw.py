# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow"]
# ///
"""Draw the README's pictures into this folder: uv run docs/art/draw.py

They are drawn by these scripts pixel by pixel, so that they stay sharp, and enlarged four times. Shown
at half their width, each pixel of a drawing covers exactly two of the page.
"""

from pathlib import Path

import banner
from chart import chart
from how import how
from icons import ICONS, icon
from pixels import corners, save_moving, save_still

HERE = Path(__file__).parent


def main():
    frames = [banner.draw(frame) for frame in range(banner.FRAMES)]
    hidden = corners(frames[0].shape[:2])
    save_moving(HERE / "banner.gif", frames, hidden, banner.FRAME_MS)
    save_still(HERE / "banner.png", frames[banner.STILL], hidden)
    for name, picture in (("speed", chart()), ("how", how())):
        save_still(HERE / f"{name}.png", picture, corners(picture.shape[:2]))
    for name in ICONS:
        save_still(HERE / f"{name}.png", *icon(name))


if __name__ == "__main__":
    main()
