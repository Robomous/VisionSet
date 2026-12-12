# usage: registered as job type "annotation.sequence_proposal"
"""The sequence propose handler: carry one object from confirmed keyframes through a range.

A background job for the reason tracking is one: a run is one session answer per
frame of the range. The work is one call, ``SequenceLabeling.propose``, the same
contract every surface asks; the payload is its ``ProposeSequenceRequest``.

**Idempotent because it writes nothing to the dataset.** The proposals are the
row's result and only a person's acceptance stores them. A run cancelled while
it runs keeps the answered frames' proposals in its result; one cancelled before
it starts answers ``{}``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import JsonValue

from visionset.inference import SequenceLabeling
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import SEQUENCE_PROPOSAL_JOB_TYPE, SEQUENCE_PROPOSALS_RESULT_KEY
from visionset.kernel.ports import ProgressReporter

JOB_TYPE = SEQUENCE_PROPOSAL_JOB_TYPE

HANDLER = register(HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True))


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Propose over the payload's range; the result is the ``SequenceProposalResult``.

    Progress counts frames. Cancellation is read between answers.
    """
    if reporter.is_cancelled():
        return {}
    result = SequenceLabeling(workspace_for(workspace_root)).propose(
        payload,
        on_progress=lambda progress: reporter.report(processed=progress.done, total=progress.total),
        should_stop=reporter.is_cancelled,
    )
    return {SEQUENCE_PROPOSALS_RESULT_KEY: result.model_dump(mode="json")}
