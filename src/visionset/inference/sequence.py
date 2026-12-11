# usage: from visionset.inference import require_sequence_segmenter, propagate_sequence
"""Negotiating a sequence session with a built runner, and holding it to its port.

A runner offers a session by satisfying ``SequenceSegmenter``; nothing in a
family's offers says so, so the negotiation is an ``isinstance`` on the built
thing and a typed refusal when it fails. :func:`propagate_sequence` then owns the
session's lifetime and checks every answer against the request, so a driver that
answers out of step is refused before anything downstream pairs an answer with
the wrong frame.

It proposes and never writes: admitting a model to this path and turning its
answers into labels both happen elsewhere, under their own gates.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

from visionset.kernel.domain import OccurrencePrediction, SequenceRequest
from visionset.kernel.errors import SequenceAnswerMisaligned, SequenceSessionUnsupported
from visionset.kernel.ports import Runner, SequenceSegmenter


def require_sequence_segmenter(runner: Runner) -> SequenceSegmenter:
    """The runner, as something that opens sequence sessions.

    Raises:
        SequenceSessionUnsupported: the runner answers one image at a time only.
    """
    if not isinstance(runner, SequenceSegmenter):
        raise SequenceSessionUnsupported(
            "this connection's model answers one image at a time and opens no sequence "
            "session, so it cannot carry a seeded mask or box through a sequence"
        )
    return runner


def propagate_sequence(
    runner: Runner,
    request: SequenceRequest,
    *,
    should_stop: Callable[[], bool] | None = None,
) -> Iterator[OccurrencePrediction]:
    """Open a session over ``request``, yield its answers, and release it on every path.

    ``should_stop`` is asked between answers; once it says so the session is
    cancelled and nothing more is yielded. Closing this iterator early releases
    the session too.

    Raises:
        SequenceSessionUnsupported: the runner opens no sequence session.
        SequenceAnswerMisaligned: the session answered a frame out of order, twice,
            not at all, or about an object no seed names.
    """
    segmenter = require_sequence_segmenter(runner)
    objects = request.object_ids
    with segmenter.open_session(request) as session:
        answered = 0
        for answer in session.propagate():
            if answered >= len(request.frames):
                raise SequenceAnswerMisaligned(
                    f"the session answered more than the request's {len(request.frames)} frames"
                )
            expected = request.frames[answered].occurrence
            if answer.occurrence_id != expected.id or answer.asset_id != expected.asset_id:
                raise SequenceAnswerMisaligned(
                    f"answer {answered + 1} is for occurrence {answer.occurrence_id}, not "
                    f"{expected.id} at position {expected.position}; a session answers each "
                    "frame once, in the request's order"
                )
            strangers = {one.object_id for one in answer.regions} - objects
            if strangers:
                raise SequenceAnswerMisaligned(
                    f"occurrence {answer.occurrence_id} answers about {len(strangers)} "
                    "object(s) no seed names"
                )
            answered += 1
            yield answer
            if should_stop is not None and should_stop():
                session.cancel()
                return
        if answered != len(request.frames) and not session.cancelled:
            raise SequenceAnswerMisaligned(
                f"the session answered {answered} of the request's {len(request.frames)} frames "
                "and was not cancelled"
            )
