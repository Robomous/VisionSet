# usage: from visionset.kernel.services._job_start import JobStart
"""The state behind :meth:`JobService.starting_on_write`, kept apart so the commit can confirm it.

``WorkspaceService.unit_of_work`` reports every clean commit here, and
``JobService`` records which transaction wrote a start. The two meet in this
module rather than in either service because ``job_service`` already imports
``workspace_service``.

A ``ContextVar`` rather than a parameter on every writer: the start has to ride
inside whichever writer's transaction holds the job, and there are six of them
across four services. It is per thread and per asyncio task, so one caller's
seam never reaches another's write.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from uuid import UUID


@dataclass(eq=False, slots=True)
class JobStart:
    """What :meth:`JobService.starting_on_write` hands back.

    ``started`` is ``True`` only once the transaction that moved the job from
    ``pending`` to ``in_progress`` has committed; a write refused or rolled
    back after making the move leaves it ``False``, because the move went with it.
    """

    job_id: UUID
    started: bool = False
    _written_in: object | None = field(default=None, repr=False)


ACTIVE: ContextVar[JobStart | None] = ContextVar("visionset_job_start", default=None)


def claim_for(job_id: UUID) -> JobStart | None:
    """The active seam, when it names this job."""
    claim = ACTIVE.get()
    return claim if claim is not None and claim.job_id == job_id else None


def wrote_start(claim: JobStart, uow: object) -> None:
    """``uow`` moved the claimed job to ``in_progress``; true once it commits."""
    claim._written_in = uow


def committed(uow: object) -> None:
    """Called once ``uow`` has committed: a start it wrote is now a fact."""
    claim = ACTIVE.get()
    if claim is not None and claim._written_in is uow:
        claim.started = True
        claim._written_in = None
