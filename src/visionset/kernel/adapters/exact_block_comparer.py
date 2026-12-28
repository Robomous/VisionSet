"""Blocks of vectors compared in pure Python, the reference every other comparer must equal."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations, product

from visionset.kernel.domain.vector_similarity import is_near

_Block = tuple[tuple[float, ...], ...]


class ExactBlockComparer:
    """A :class:`~visionset.kernel.ports.VectorBlockComparer` that needs nothing installed."""

    def __init__(self, block_size: int = 64) -> None:
        self._block_size = block_size

    @property
    def block_size(self) -> int:
        return self._block_size

    def load(self, units: Sequence[Sequence[float]]) -> _Block:
        return tuple(tuple(one) for one in units)

    def within(self, block: _Block, threshold: float) -> list[int]:
        rows = [0] * len(block)
        for (i, one), (j, other) in combinations(enumerate(block), 2):
            if is_near(one, other, threshold):
                rows[i] |= 1 << j
                rows[j] |= 1 << i
        return rows

    def between(self, left: _Block, right: _Block, threshold: float) -> tuple[list[int], list[int]]:
        ours, theirs = [0] * len(left), [0] * len(right)
        for (i, one), (j, other) in product(enumerate(left), enumerate(right)):
            if is_near(one, other, threshold):
                ours[i] |= 1 << j
                theirs[j] |= 1 << i
        return ours, theirs
