"""The synthetic clip `parity.py` tracks: 12 RGB frames, 1024 x 1024, and the object's true mask.

A striped ellipse moves right and grows over a gradient while a green square, a distractor, moves
the other way below it. The object is never hidden. Integer arithmetic throughout, so the same
formula in another language draws the same bytes; `CLIP_SHA256` is what says so.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

SIZE = 1024
NUM_FRAMES = 12

CLIP_SHA256 = "c48f7e914719f2b00f20b70f0884a930623c2dfa5120c96f908a53d2f746706f"


@dataclass(frozen=True)
class Frame:
    image: np.ndarray  # (1024, 1024, 3) uint8
    mask: np.ndarray  # (1024, 1024) bool, the ellipse


def frame(index: int) -> Frame:
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.int64)
    image = np.stack([x * 255 // 1023, y * 255 // 1023, np.full_like(x, 64)], axis=-1)
    image = image.astype(np.uint8)

    radius_x, radius_y = 90 + 3 * index, 70 + 2 * index
    dx, dy = x - (200 + 45 * index), y - (350 + 6 * index)
    ellipse = (dx * radius_y) ** 2 + (dy * radius_x) ** 2 <= (radius_x * radius_y) ** 2
    stripe = (x // 16) % 2 == 0
    image[ellipse & stripe] = (230, 40, 40)
    image[ellipse & ~stripe] = (250, 200, 60)

    square = (abs(x - (800 - 30 * index)) < 70) & (abs(y - (700 - 15 * index)) < 70)
    image[square] = (30, 200, 90)
    return Frame(image=image, mask=ellipse)


def clip() -> list[Frame]:
    """Every frame, refused if the drawing no longer matches `CLIP_SHA256`."""
    frames = [frame(index) for index in range(NUM_FRAMES)]
    digest = clip_sha256(frames)
    if digest != CLIP_SHA256:
        raise AssertionError(f"clip sha256: got {digest}, expected {CLIP_SHA256}")
    return frames


def clip_sha256(frames: list[Frame]) -> str:
    digest = hashlib.sha256()
    for item in frames:
        digest.update(item.image.tobytes())
        digest.update(item.mask.astype(np.uint8).tobytes())
    return digest.hexdigest()
