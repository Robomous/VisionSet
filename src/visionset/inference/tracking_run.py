# usage: from visionset.inference import record_tracking_run
"""A tracking run executed inline, recorded as the row REST would have queued.

REST queues an ``annotation.track_proposal`` row for its dispatcher. A caller with
no dispatcher (an MCP server over stdio) runs the same work here, on a row it
writes ``running`` with its process named in ``worker``, the inline pre-label
run's convention. The proposals therefore outlive the call that asked for them:
``TrackService.proposals`` reads either kind of row by its id, or the job's
newest. Nothing is written to the dataset in either case.

Every refusal of :func:`plan_tracks` comes before the row is written, so a refused
run leaves no row. A cancel request on the row (``POST /background-jobs/{id}/cancel``)
or the caller's own ``should_stop`` settles it ``cancelled``; a failure settles it
``failed`` with its error code and propagates; a process that dies leaves the row
``running``, which a read reports as never going to propose anything.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import suppress
from datetime import UTC, datetime
from uuid import UUID

from pydantic import JsonValue

from visionset.inference.prelabel_run import INLINE_WORKER
from visionset.inference.providers import ProviderPool, resident
from visionset.inference.tracking import plan_tracks, propose_tracks
from visionset.kernel.adapters.process_owner import owner_tag
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    TRACK_PROPOSAL_JOB_TYPE,
    TRACK_PROPOSALS_RESULT_KEY,
    AssociationParameters,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    Keyframe,
    ModelCapability,
    SequenceRange,
    TrackingMode,
    TrackProposalSet,
    track_proposal_job_payload,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import VisionSetError, WorkspaceBusy
from visionset.kernel.services import WorkspaceService


def track_proposals_result(proposed: TrackProposalSet | None) -> dict[str, JsonValue]:
    """A tracking run's row result: the proposal set, or nothing for a stopped run."""
    if proposed is None:
        return {}
    return {TRACK_PROPOSALS_RESULT_KEY: proposed.model_dump(mode="json")}


def record_tracking_run(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    sequence: SequenceRange,
    parameters: AssociationParameters | None = None,
    mode: TrackingMode = TrackingMode.DETECTION_ASSOCIATION,
    prompt: ModelCapability | None = None,
    minimum_confidence: float | None = None,
    pool: ProviderPool | None = None,
    on_recorded: Callable[[UUID], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    seeds: Sequence[Keyframe] = (),
) -> tuple[UUID, TrackProposalSet | None]:
    """Run :func:`propose_tracks` here on a row of its own; the run's id and its proposals.

    ``on_recorded`` is told the run's id once its row exists, before the first
    forward pass. The proposals are ``None`` when the run was stopped, by a cancel
    request on its row or by ``should_stop``.

    Raises:
        Every refusal of :func:`propose_tracks`, before the row is written when
        :func:`plan_tracks` raises it, and after the row is settled ``failed``
        otherwise.
    """
    chosen = parameters or AssociationParameters()
    resolved = resident() if pool is None else pool
    plan_tracks(
        workspace,
        job_id=job_id,
        connection_id=connection_id,
        sequence=sequence,
        mode=mode,
        prompt=prompt,
        pool=resolved,
        seeds=seeds,
        parameters=chosen,
    )
    queue = workspace.job_queue
    row = queue.add_live(
        BackgroundJob(
            type=TRACK_PROPOSAL_JOB_TYPE,
            payload=track_proposal_job_payload(
                job_id,
                connection_id,
                sequence,
                parameters=chosen,
                mode=mode,
                prompt=prompt,
                minimum_confidence=minimum_confidence,
                seeds=seeds,
            ),
            state=BackgroundJobState.RUNNING,
            # Not idempotent: a server's start-up sweep must settle a dead process's
            # row rather than re-run work nobody is waiting for.
            idempotent=False,
            attempt=1,
            worker=owner_tag(INLINE_WORKER),
            started_at=datetime.now(UTC),
        )
    )
    if row is None:
        raise WorkspaceBusy(f"job {job_id}'s tracking run could not be recorded; ask again")
    reporter = SqliteProgressReporter(workspace.metadata_store, row.id)
    if on_recorded is not None:
        on_recorded(row.id)

    def progress(done: int, total: int) -> None:
        reporter.report(processed=done, total=total)
        if on_progress is not None:
            on_progress(done, total)

    def stop() -> bool:
        return reporter.is_cancelled() or (should_stop is not None and should_stop())

    def settle(outcome: BackgroundJobOutcome) -> None:
        # A row settled underneath this run (a sweep that took it for dead) must
        # not cost the caller the answer it is already holding.
        with suppress(VisionSetError):
            queue.finish(row.id, outcome)

    try:
        proposed = propose_tracks(
            workspace,
            job_id=job_id,
            connection_id=connection_id,
            sequence=sequence,
            parameters=chosen,
            mode=mode,
            prompt=prompt,
            minimum_confidence=minimum_confidence,
            pool=resolved,
            on_progress=progress,
            should_stop=stop,
            seeds=seeds,
        )
    except BaseException as exc:
        settle(
            BackgroundJobOutcome(
                state=BackgroundJobState.FAILED,
                error=str(exc) or type(exc).__name__,
                error_code=error_code(exc),
                processed=reporter.reported_processed,
                total=reporter.reported_total,
            )
        )
        raise
    settle(
        BackgroundJobOutcome(
            state=(
                BackgroundJobState.CANCELLED if proposed is None else BackgroundJobState.SUCCEEDED
            ),
            result=track_proposals_result(proposed),
            processed=reporter.reported_processed,
            total=reporter.reported_total,
        )
    )
    return row.id, proposed
