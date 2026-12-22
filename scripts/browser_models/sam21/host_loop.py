"""The part of SAM 2.1 tracking that is not in a graph: what the host keeps and passes per frame.

A reference for a later port to another language, and the loop `parity.py` measures. It needs
numpy only; `run` is whatever executes a graph by name and returns its outputs in order.

One object, one seeded frame. Upstream also attends to further seeded frames; that is not
implemented here, so no parity claim covers it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import numpy as np

NUM_MEMORIES = 7  # the seeded frame and up to six tracked ones
MAX_POINTERS = 16  # the seeded frame and up to fifteen tracked ones
SEED_SCORE = 10.0  # upstream's object score for a frame whose mask was given

IMAGE_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGE_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

Run = Callable[..., list[np.ndarray]]


@dataclass(frozen=True)
class Seed:
    """A mask, or points (label 1 positive, 0 negative; a box is its corners labelled 2, 3)."""

    mask: np.ndarray | None = None  # (1024, 1024) bool
    points: tuple[tuple[float, float], ...] = ()  # in 1024 px coordinates
    labels: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if (self.mask is None) == (not self.points):
            raise ValueError("a seed is either a mask or points")
        if len(self.points) != len(self.labels):
            raise ValueError("a seed needs one label per point")
        if self.mask is not None and not self.mask.any():
            raise ValueError("a seed mask must not be empty")

    def mask_input(self) -> np.ndarray:
        assert self.mask is not None
        return self.mask[None, None].astype(np.float32)

    def point_inputs(self) -> tuple[np.ndarray, np.ndarray]:
        return (
            np.array([self.points], dtype=np.float32),
            np.array([self.labels], dtype=np.float32),
        )


@dataclass(frozen=True)
class FrameResult:
    low_res_mask: np.ndarray
    object_pointer: np.ndarray
    object_score_logits: np.ndarray
    memory_features: np.ndarray


def preprocess(image: np.ndarray) -> np.ndarray:
    """A 1024 x 1024 RGB uint8 frame as `pixel_values`."""
    scaled = (image / 255 - IMAGE_MEAN) / IMAGE_STD
    return np.ascontiguousarray(scaled.transpose(2, 0, 1)[None], dtype=np.float32)


def tracking_order(seed_frame: int, num_frames: int, reverse: bool) -> range:
    return range(seed_frame, -1, -1) if reverse else range(seed_frame, num_frames)


def select_memories(
    frame: int, seed_frame: int, tracked: Iterable[int]
) -> tuple[list[int], np.ndarray]:
    """The frames whose memory is attended to, and `memory_slots` for them.

    The seeded frame is always there, in slot 0. A tracked frame at distance d takes slot 7 - d.
    Only frames that exist are listed: padding the bank by repeating one changes the answer.
    """
    near = [f for f in tracked if 1 <= abs(frame - f) < NUM_MEMORIES]
    near.sort(key=lambda f: abs(frame - f), reverse=True)
    slots = [0, *(NUM_MEMORIES - abs(frame - f) for f in near)]
    return [seed_frame, *near], np.array(slots, dtype=np.int64)


def select_pointers(
    frame: int, seed_frame: int, tracked: Iterable[int], num_frames: int
) -> tuple[list[int], np.ndarray]:
    """The frames whose object pointer is attended to, and `object_pointer_offsets` for them."""
    furthest = min(num_frames, MAX_POINTERS) - 1
    near = sorted(
        (f for f in tracked if 1 <= abs(frame - f) <= furthest), key=lambda f: abs(frame - f)
    )
    frames = [seed_frame, *near]
    offsets = np.array([abs(frame - f) for f in frames], dtype=np.float32) / np.float32(furthest)
    return frames, offsets


def _flag(value: bool) -> np.ndarray:
    return np.array([float(value)], dtype=np.float32)


def track(
    run: Run, frames: list[np.ndarray], seed: Seed, seed_frame: int, reverse: bool = False
) -> dict[int, FrameResult]:
    """Seed `seed_frame` and carry the object to the end of the clip, or back to its start."""
    no_mask = np.zeros((1, 1, 256, 256), dtype=np.float32)
    no_point = np.zeros((1, 1, 2), dtype=np.float32), np.full((1, 1), -1, dtype=np.float32)
    results: dict[int, FrameResult] = {}

    for frame in tracking_order(seed_frame, len(frames), reverse):
        embeddings, no_memory, *high_res = run("vision_encoder", frames[frame])

        if frame == seed_frame and seed.mask is not None:
            mask_prompt, mask = run("mask_prompt", seed.mask_input())
            _, _, pointer, _ = run(
                "mask_decoder",
                embeddings,
                *high_res,
                *no_point,
                mask_prompt,
                _flag(True),
                _flag(False),
            )
            score = np.array([[SEED_SCORE]], dtype=np.float32)
        elif frame == seed_frame:
            mask, _, pointer, score = run(
                "mask_decoder",
                no_memory,
                *high_res,
                *seed.point_inputs(),
                no_mask,
                _flag(False),
                _flag(len(seed.points) == 1),
            )
        else:
            tracked = [f for f in results if f != seed_frame]
            memory_frames, slots = select_memories(frame, seed_frame, tracked)
            pointer_frames, offsets = select_pointers(frame, seed_frame, tracked, len(frames))
            (conditioned,) = run(
                "memory_attention",
                embeddings,
                np.concatenate([results[f].memory_features for f in memory_frames]),
                slots,
                np.concatenate([results[f].object_pointer for f in pointer_frames]),
                offsets,
            )
            mask, _, pointer, score = run(
                "mask_decoder",
                conditioned,
                *high_res,
                *no_point,
                no_mask,
                _flag(False),
                _flag(True),
            )

        (memory,) = run("memory_encoder", embeddings, mask, score, _flag(frame == seed_frame))
        results[frame] = FrameResult(mask, pointer, score, memory)
    return results
