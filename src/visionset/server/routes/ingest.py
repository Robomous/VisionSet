# usage: from visionset.server.routes import ingest
"""Ingest jobs: the polling half of the launch-and-poll contract.

A job is addressed on its own rather than under the source that produced it,
because that is how a client reaches it: the launch handed back an id and a
`Location`, and nothing else about the run is needed to ask after it. Listing a
source's runs stays with the source, in ``routes/sources.py``.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query, Response, status

from visionset.jobs.ingest import HANDLER as ingest_handler
from visionset.jobs.ingest import JOB_TYPE as ingest_job_type
from visionset.jobs.ingest import payload_for as ingest_payload_for
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    BackgroundJobSpec,
    IngestEntryOutcome,
)
from visionset.kernel.services import IngestProfileService, IngestService
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.ingest_profile_models import IngestAttemptProfileOut, IngestInputPageOut
from visionset.server.models import IngestJobOut, OffsetQuery

router = protected_router(prefix="/ingest-jobs", tags=["ingest"])
attempts_router = protected_router(prefix="/ingest-attempts", tags=["ingest"])


@router.get("/{job_id}", responses=documented(404))
def get_ingest_job(workspace: WorkspaceDep, job_id: UUID) -> IngestJobOut:
    """Where a run is now.

    `processed` and `total` are written as the run goes, so this answers "where
    is it" rather than "where did it end". `total` is null until the run has
    counted what it has to read.

    Terminal states are `completed` and `failed`. A `failed` job keeps its
    counters exactly where they stopped, and `error` says why; unreadable
    individual items are in `failures` and never fail a run on their own.
    """
    return IngestJobOut.of(IngestService(workspace).get(job_id))


@router.post(
    "/{job_id}/resume",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def resume_ingest(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    job_id: UUID,
) -> IngestJobOut:
    """Run a failed job again, on the same row and into the same batch.

    A redo, not a skip: the whole source is read again. That creates nothing it
    created before — content is addressed by hash and assets are deduplicated —
    so the cost is re-reading and the gain is that resume has no second code path.

    A `completed` job cannot be resumed, and neither can one stuck at `running`:
    that is a process that died without reporting, so ingest the source again
    instead, which creates nothing and leaves the stuck row as the record it is.
    Both answer 409 `INVALID_TRANSITION`.
    """
    # ``resumable``, not ``get``: a completed job must be 409 *here*, because a
    # 202 followed by a refusal only the worker ever saw gives a client no way
    # to tell a redo from a no-op. It reads the same table the run will.
    job = IngestService(workspace).resumable(job_id)
    workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=ingest_job_type,
            payload=ingest_payload_for(job.id),
            idempotent=ingest_handler.idempotent,
        )
    )
    runner.wake()
    response.headers["Location"] = f"/ingest-jobs/{job.id}"
    return IngestJobOut.of(job)


@attempts_router.get("/{attempt_id}/profile", responses=documented(404))
def get_ingest_profile(workspace: WorkspaceDep, attempt_id: UUID) -> IngestAttemptProfileOut:
    """What one ingest attempt was offered, read and added. Read-only.

    The id is an ingest job's or a video import's. A count that was not recorded is `null`,
    never zero.
    """
    return IngestAttemptProfileOut.of(IngestProfileService(workspace).attempt(attempt_id))


@attempts_router.get("/{attempt_id}/inputs", responses=documented(404))
def list_ingest_inputs(
    workspace: WorkspaceDep,
    attempt_id: UUID,
    outcome: Annotated[
        IngestEntryOutcome | None, Query(description="Keep one kind of input.")
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=ANALYTICS_MAX_LIMIT, description="How many inputs to return.")
    ] = ANALYTICS_DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> IngestInputPageOut:
    """What an attempt read, in order, then the entries it could not. Read-only."""
    page = IngestProfileService(workspace).inputs(
        attempt_id, outcome=outcome, limit=limit, offset=offset
    )
    return IngestInputPageOut.of(page)
