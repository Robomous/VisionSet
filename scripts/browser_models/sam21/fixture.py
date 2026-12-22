"""The synthetic clip `parity.py` tracks: 12 RGB frames, 1024 x 1024, and the object's true mask.

A red ellipse moves right and grows over a gradient, in front of a green square moving the other
way. `ABSENT_FRAMES` can also be drawn without it, for an object that leaves and returns. The
ellipse is one plain colour so that a single click selects all of it: an IoU gate says little
about a mask of a hundred pixels. Integer arithmetic throughout, so the same formula in another
language draws the same bytes; `CLIP_SHA256` is what says so.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

SIZE = 1024
NUM_FRAMES = 12
ABSENT_FRAMES = range(4, 8)

CLIP_SHA256 = "7a9c3e87aa9fa503ce095de28433b9a3d993b96b59a78e1a6a3cdeab84dc2db8"


@dataclass(frozen=True)
class Frame:
    image: np.ndarray  # (1024, 1024, 3) uint8
    mask: np.ndarray  # (1024, 1024) bool, the ellipse


def frame(index: int, *, absent: bool = False) -> Frame:
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.int64)
    image = np.stack([x * 255 // 1023, y * 255 // 1023, np.full_like(x, 64)], axis=-1)
    image = image.astype(np.uint8)

    square = (abs(x - (800 - 30 * index)) < 70) & (abs(y - (700 - 15 * index)) < 70)
    image[square] = (30, 200, 90)
    if absent:
        return Frame(image=image, mask=np.zeros((SIZE, SIZE), dtype=bool))

    radius_x, radius_y = 144 + 5 * index, 112 + 3 * index
    dx, dy = x - (200 + 45 * index), y - (350 + 6 * index)
    ellipse = (dx * radius_y) ** 2 + (dy * radius_x) ** 2 <= (radius_x * radius_y) ** 2
    image[ellipse] = (230, 40, 40)
    return Frame(image=image, mask=ellipse)


def clips() -> tuple[list[Frame], list[Frame]]:
    """The clip, and the same one with the object gone from `ABSENT_FRAMES`.

    The two share every other frame. Refused if the drawing no longer matches `CLIP_SHA256`.
    """
    present = [frame(index) for index in range(NUM_FRAMES)]
    leaving = list(present)
    for index in ABSENT_FRAMES:
        leaving[index] = frame(index, absent=True)
    digest = clip_sha256(present + leaving)
    if digest != CLIP_SHA256:
        raise AssertionError(f"clip sha256: got {digest}, expected {CLIP_SHA256}")
    return present, leaving


def clip_sha256(frames: list[Frame]) -> str:
    digest = hashlib.sha256()
    for item in frames:
        digest.update(item.image.tobytes())
        digest.update(item.mask.astype(np.uint8).tobytes())
    return digest.hexdigest()
