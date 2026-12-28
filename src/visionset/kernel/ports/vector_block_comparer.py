# usage: from visionset.kernel.ports import VectorBlockComparer
"""The port that says which vectors of two blocks are near each other.

The kernel decides which blocks meet, so that every pair is compared once; an adapter judges
one meeting. Whatever its arithmetic, it must answer what :func:`~visionset.kernel.domain.\
vector_similarity.is_near` answers for every pair, a pair exactly at the threshold included.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class VectorBlockComparer(Protocol):
    """Judges blocks of unit vectors of one dimension.

    A row is an integer whose bit ``j`` is set when the vector is near the other block's
    vector ``j``.
    """

    @property
    def block_size(self) -> int:
        """The most vectors of a block. A cancel waits for one meeting of two blocks."""
        ...

    def load(self, units: Sequence[Sequence[float]]) -> Any:
        """A block of these unit vectors, in whatever form the adapter compares them."""
        ...

    def within(self, block: Any, threshold: float) -> Sequence[int]:
        """A row per vector over its own block, each pair judged once and no vector near itself."""
        ...

    def between(
        self, left: Any, right: Any, threshold: float
    ) -> tuple[Sequence[int], Sequence[int]]:
        """The rows of ``left`` over ``right``, and the same pairs as rows of ``right``."""
        ...
