# usage: registered as job type "annotation.sequence_refresh"
"""The sequence refresh handler: rerun a propagation where a keyframe correction changed it.

Its own job type rather than a propose payload with a flag: the payload is a
``RefreshSequenceRequest`` (the run being corrected and the keyframes read after the
correction), the result a ``SequenceRefreshResult``, and ``SequenceLabeling.run`` reads
either from its row by type. The work is one call, ``SequenceLabeling.refresh``.

**Idempotent because it writes nothing to the dataset.** The rerun's proposals, the
carried ones and the superseded ids are the row's result, and only a person's
acceptance stores a proposal. A run whose keyframes move while it runs fails with
``PROPOSAL_STALE``; one cancelled before it starts answers ``{}``.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import JsonValue

from visionset.inference import SequenceLabeling
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import SEQUENCE_REFRESH_JOB_TYPE, SEQUENCE_REFRESH_RESULT_KEY
from visionset.kernel.ports import ProgressReporter

JOB_TYPE = SEQUENCE_REFRESH_JOB_TYPE

HANDLER = register(HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True))


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Refresh the payload's run; the result is the ``SequenceRefreshResult``.

    Progress counts the frames rerun. Cancellation is read between answers.
    """
    if reporter.is_cancelled():
        return {}
    result = SequenceLabeling(workspace_for(workspace_root)).refresh(
        payload,
        on_progress=lambda progress: reporter.report(processed=progress.done, total=progress.total),
        should_stop=reporter.is_cancelled,
    )
    return {SEQUENCE_REFRESH_RESULT_KEY: result.model_dump(mode="json")}
