# usage: from visionset.inference import keyframe_propose_request, record_sequence_run
"""A sequence propose run executed inline, recorded as the row REST would have queued.

REST queues an ``annotation.sequence_proposal`` row for its dispatcher. A caller with
no dispatcher (the CLI, an MCP server over stdio) runs the same
:meth:`~visionset.inference.propagation.SequenceLabeling.propose` here, on a row it
writes ``running`` with its process named in ``worker``, as :func:`record_tracking_run`
does. The run therefore has an id :meth:`SequenceLabeling.run` reads back and
:meth:`SequenceLabeling.cancel` stops, from this process or another one.

Every refusal of :meth:`SequenceLabeling.check` comes before the row is written, so a
refused request leaves no row. A cancel request on the row, or the caller's own
``should_stop``, ends the run ``cancelled`` with the answered frames' proposals kept
in its result; a failure settles it ``failed`` with its error code and propagates.
Nothing is written to the dataset in any case.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from visionset.inference.prelabel_run import INLINE_WORKER
from visionset.inference.propagation import SequenceLabeling
from visionset.inference.providers import ProviderPool
from visionset.inference.readiness import ready_connection
from visionset.kernel.adapters.process_owner import owner_tag
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_PROPOSALS_RESULT_KEY,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    PropagationDirection,
    ProposeSequenceRequest,
    SequenceOutcome,
    SequenceProgress,
    SequenceRun,
    sequence_request,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import VisionSetError
from visionset.kernel.services import WorkspaceService
from visionset.kernel.services.keyframe_service import KeyframeService


def keyframe_propose_request(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    source_id: UUID,
    start: int,
    end: int,
    seeds: Sequence[tuple[UUID, UUID]],
    direction: PropagationDirection | str,
    runtime: str | None = None,
) -> ProposeSequenceRequest:
    """The propose request for ``seeds``, each an ``(occurrence_id, annotation_id)`` pair.

    The connection is asked whether it can run here first, then each seed is read as
    ``KeyframeService.resolve`` reads it against ``source_id``: the REST route's order.

    Raises:
        Every refusal of :func:`ready_connection`, then of ``KeyframeService.resolve``.
        InvalidSequenceRequest: the request is not a valid ``ProposeSequenceRequest``.
        InvalidSequenceRange: the range starts after its end.
    """
    ready_connection(workspace, connection_id)
    keyframes = KeyframeService(workspace)
    resolved = [
        keyframes.resolve(job_id, occurrence_id, annotation_id, source_id=source_id)
        for occurrence_id, annotation_id in seeds
    ]
    return sequence_request(
        ProposeSequenceRequest,
        {
            "job_id": job_id,
            "connection_id": connection_id,
            "seeds": resolved,
            "sequence": {"source_id": source_id, "start": start, "end": end},
            "direction": direction,
            "runtime": runtime,
        },
    )


def record_sequence_run(
    workspace: WorkspaceService,
    request: ProposeSequenceRequest | Mapping[str, Any],
    *,
    pool: ProviderPool | None = None,
    on_recorded: Callable[[UUID], None] | None = None,
    on_progress: Callable[[SequenceProgress], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> SequenceRun:
    """Run ``request`` here on a row of its own; the run as it settled, with what it proposed.

    ``on_recorded`` is told the run's id once its row exists, before the runner is
    built. A run stopped by a cancel request on its row or by ``should_stop`` answers
    ``outcome: cancelled`` with the answered frames' proposals. The answer is built from
    the result this call holds, so a settling write the store refused does not lose it.

    Raises:
        Every refusal of ``SequenceLabeling.check``, before the row is written;
        every other refusal of ``SequenceLabeling.propose``, and anything raised by
        ``on_recorded``, ``on_progress`` or ``should_stop``, after the row is settled
        ``failed``.
    """
    labeling = SequenceLabeling(workspace, pool=pool)
    asked = labeling.check(request)
    queue = workspace.job_queue
    row = queue.add_live(
        BackgroundJob(
            type=SEQUENCE_PROPOSAL_JOB_TYPE,
            payload=asked.model_dump(mode="json"),
            state=BackgroundJobState.RUNNING,
            # Not idempotent: a server's start-up sweep must settle a dead process's
            # row rather than re-run work nobody is waiting for.
            idempotent=False,
            attempt=1,
            worker=owner_tag(INLINE_WORKER),
            started_at=datetime.now(UTC),
        )
    )
    # The store refuses a second live row only for pre-label runs.
    assert row is not None
    reporter: SqliteProgressReporter | None = None

    def settle(outcome: BackgroundJobOutcome) -> None:
        # A row settled underneath this run (a sweep that took it for dead) must
        # not cost the caller the answer it is already holding.
        with suppress(VisionSetError):
            queue.finish(row.id, outcome)

    try:
        live = reporter = SqliteProgressReporter(workspace.metadata_store, row.id)
        if on_recorded is not None:
            on_recorded(row.id)

        def progress(value: SequenceProgress) -> None:
            live.report(processed=value.done, total=value.total)
            if on_progress is not None:
                on_progress(value)

        def stop() -> bool:
            return live.is_cancelled() or (should_stop is not None and should_stop())

        result = labeling.propose(asked, on_progress=progress, should_stop=stop)
    except BaseException as exc:
        settle(
            BackgroundJobOutcome(
                state=BackgroundJobState.FAILED,
                error=str(exc) or type(exc).__name__,
                error_code=error_code(exc),
                processed=0 if reporter is None else reporter.reported_processed,
                total=None if reporter is None else reporter.reported_total,
            )
        )
        raise
    state = (
        BackgroundJobState.CANCELLED
        if result.outcome is SequenceOutcome.CANCELLED
        else BackgroundJobState.SUCCEEDED
    )
    settle(
        BackgroundJobOutcome(
            state=state,
            result={SEQUENCE_PROPOSALS_RESULT_KEY: result.model_dump(mode="json")},
            processed=live.reported_processed,
            total=live.reported_total,
        )
    )
    total = live.reported_total
    return SequenceRun(
        id=row.id,
        state=state,
        progress=(
            None
            if total is None
            else SequenceProgress(done=min(live.reported_processed, total), total=total)
        ),
        result=result,
    )
