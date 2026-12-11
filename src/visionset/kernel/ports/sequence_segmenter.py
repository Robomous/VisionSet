# usage: from visionset.kernel.ports import SequenceSegmenter, SequenceSession
"""Asking a model to carry reviewed seeds through an ordered run of frames.

The sibling of ``PointSegmenter`` and not a widening of it. A single-image port
is asked about each image on its own; a video model keeps memory from one frame
to the next, so what it is asked is a *session* — opened over one
:class:`~visionset.kernel.domain.SequenceRequest`, propagated, and closed.

**Negotiated, never assumed.** A runner offers a session by satisfying
:class:`SequenceSegmenter`, and a caller asks with ``isinstance``; one that does
not is refused with ``SequenceSessionUnsupported`` before anything loads. The
single-image ports are untouched, so a runner offering both answers one image at a
time exactly as it did.

**Resources belong to the ``with`` block.** Opening a session reserves nothing;
entering it may load weights and features; leaving it releases them on every path
— a normal end, a cancellation, or an exception raised by the session or by the
caller between answers. A session not entered holds nothing to release.

**Proposals only.** Answers are
:class:`~visionset.kernel.domain.OccurrencePrediction` values stamped with the
``model_ref`` that produced them. A session reads its seeds and writes nothing:
turning an answer into a label is the write gate's job, under the same review a
single-image proposal gets.

The dual test ``ModelProvider`` states holds here too — bytes rather than paths,
an iterator rather than a list — and ``tests/architecture/test_model_provider_port.py``
checks the mechanical half.
"""

from __future__ import annotations

from collections.abc import Iterator
from types import TracebackType
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import OccurrencePrediction, SequenceRequest


@runtime_checkable
class SequenceSession(Protocol):
    """One open session over one request: propagate, reset, cancel, close.

    Not thread-safe except :meth:`cancel`, which another thread may call while
    :meth:`propagate` is being iterated.
    """

    def __enter__(self) -> SequenceSession:
        """Acquire what propagation needs, and return the session."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Release everything the session holds, on every path, and suppress nothing.

        Closing is terminal: afterwards :meth:`propagate` yields nothing.
        """
        ...

    @property
    def cancelled(self) -> bool:
        """Whether :meth:`cancel` was called since the session opened or last reset."""
        ...

    def propagate(self) -> Iterator[OccurrencePrediction]:
        """Carry the seeds through the frames, one answer per frame, in the request's order.

        Ascending position, exactly once per frame, about objects the seeds name
        and no others. A frame where no object is found answers with empty
        ``regions``. Each call starts again from the seeds.

        Checks :attr:`cancelled` between frames and stops yielding once it is
        set, so a cancelled run ends early without raising.

        Raises:
            VisionSetError: the session cannot serve this request. It **must**
                raise from this tree rather than let an implementation library's
                own exception out.
        """
        ...

    def reset(self) -> None:
        """Drop what propagation accumulated and lift a cancellation, keeping the session open.

        The next :meth:`propagate` starts again from the request's seeds. Not to be
        called while :meth:`propagate` is being iterated.
        """
        ...

    def cancel(self) -> None:
        """Ask a running or next :meth:`propagate` to stop at the next frame.

        Cooperative and idempotent, and safe from another thread. It releases
        nothing itself; leaving the ``with`` block does.
        """
        ...


@runtime_checkable
class SequenceSegmenter(Protocol):
    """Something that can open a bounded session over an ordered run of frames."""

    def open_session(self, request: SequenceRequest) -> SequenceSession:
        """A session over this request, not yet entered and holding nothing.

        Raises:
            VisionSetError: this runner cannot serve this request — more frames or
                seeds than it can hold, a seed shape it does not take, a model that
                is not present. Raised here, before anything loads, wherever it can
                be known here.
        """
        ...
