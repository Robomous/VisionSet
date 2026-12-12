# usage: from visionset.kernel.ports import SequenceSegmenter, SequenceSession
"""Asking a model to carry reviewed seeds through an ordered run of frames.

A runner offers a session by satisfying :class:`SequenceSegmenter`; callers negotiate with
``isinstance``. Leaving the ``with`` block releases what entering loaded, on every path.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import TracebackType
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import OccurrencePrediction, SequenceRequest


@runtime_checkable
class SequenceSession(Protocol):
    """One open session over one request; only :meth:`cancel` is thread-safe."""

    def __enter__(self) -> SequenceSession:
        """Acquire what propagation needs."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Release everything held, on every path, suppressing nothing."""
        ...

    @property
    def cancelled(self) -> bool:
        """Whether :meth:`cancel` was called since opening or the last reset."""
        ...

    def propagate(self) -> Iterator[OccurrencePrediction]:
        """Answer once per frame in the request's order, about seeded objects only.

        Stops yielding without raising once :attr:`cancelled` is set.

        Raises:
            VisionSetError: the session cannot serve this request; never a library's own exception.
        """
        ...

    def reset(self) -> None:
        """Drop accumulated state and lift a cancellation; not during :meth:`propagate`."""
        ...

    def cancel(self) -> None:
        """Ask :meth:`propagate` to stop at the next frame; idempotent, releases nothing."""
        ...


@runtime_checkable
class SequenceSegmenter(Protocol):
    """Something that can open a bounded session over an ordered run of frames."""

    def open_session(self, request: SequenceRequest) -> SequenceSession:
        """A session over this request, holding nothing until entered.

        Raises:
            VisionSetError: this runner cannot serve this request, raised before anything loads.
        """
        ...
