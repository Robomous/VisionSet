# usage: from visionset.inference.vector_blocks import vector_block_comparer
"""Blocks of vectors compared with numpy, which is present wherever the model runtime is."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Final

from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.domain.vector_similarity import is_near
from visionset.kernel.ports import VectorBlockComparer

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

BLOCK_SIZE: Final = 512


def score_margin(dimension: int) -> float:
    """More than a float64 matrix product and the kernel's ``dot`` can differ by for unit vectors.

    With ``u = 2**-53``, a product summed in any order, fused or not, is within ``n * u`` of the
    exact one, and ``dot``, which rounds each term and then the sum, within ``2 * u``; both to
    first order and times the two lengths, which are 1 within a few ``u``. This is ``8 * n * u``.
    """
    return 4 * dimension * 2.0**-52


class NumpyBlockComparer:
    """A :class:`~visionset.kernel.ports.VectorBlockComparer` over float64 matrix products.

    A pair whose product is within :func:`score_margin` of the threshold is judged again by the
    kernel's ``is_near``, so the answer is that of ``ExactBlockComparer`` for every pair.
    """

    def __init__(self, block_size: int = BLOCK_SIZE) -> None:
        self._block_size = block_size

    @property
    def block_size(self) -> int:
        return self._block_size

    def load(self, units: Sequence[Sequence[float]]) -> NDArray[np.float64]:
        import numpy as np

        return np.array(units, dtype=np.float64)

    def within(self, block: NDArray[np.float64], threshold: float) -> list[int]:
        import numpy as np

        near, close = self._judged(block, block, threshold)
        for i, j in zip(*np.nonzero(np.triu(close, 1)), strict=True):
            near[i, j] = near[j, i] = _is_near(block[i], block[j], threshold)
        np.fill_diagonal(near, False)
        return _rows(near)

    def between(
        self, left: NDArray[np.float64], right: NDArray[np.float64], threshold: float
    ) -> tuple[list[int], list[int]]:
        import numpy as np

        near, close = self._judged(left, right, threshold)
        for i, j in zip(*np.nonzero(close), strict=True):
            near[i, j] = _is_near(left[i], right[j], threshold)
        return _rows(near), _rows(near.T)

    def _judged(
        self, left: NDArray[np.float64], right: NDArray[np.float64], threshold: float
    ) -> tuple[NDArray[np.bool_], NDArray[np.bool_]]:
        """Which pairs reach the threshold, and which are too close to it to say."""
        scores = self._products(left, right)
        return scores >= threshold, abs(scores - threshold) <= score_margin(left.shape[1])

    def _products(
        self, left: NDArray[np.float64], right: NDArray[np.float64]
    ) -> NDArray[np.float64]:
        products: NDArray[np.float64] = left @ right.T
        return products


def vector_block_comparer() -> VectorBlockComparer:
    """The fastest comparer this environment has. Every one gives the same answer."""
    try:
        import numpy  # noqa: F401
    except ImportError:
        return ExactBlockComparer()
    return NumpyBlockComparer()


def _is_near(left: NDArray[np.float64], right: NDArray[np.float64], threshold: float) -> bool:
    return is_near(left.tolist(), right.tolist(), threshold)


def _rows(near: NDArray[Any]) -> list[int]:
    import numpy as np

    packed = np.packbits(near, axis=1, bitorder="little")
    return [int.from_bytes(row.tobytes(), "little") for row in packed]
