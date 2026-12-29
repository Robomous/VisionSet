# usage: from visionset.kernel.services import AnalyticsRefreshService
"""Compute a dataset's default analytics answers once and keep them, as derived results.

``AnalyticsService.query`` answers from what is kept here, for the dataset as it is now and no
other, and measures when nothing is. Reading never writes: only
:meth:`AnalyticsRefreshService.refresh` keeps anything, all of it at once, at the end.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_REFRESH_JOB_TYPE,
    AnalyticsRefreshRun,
    AnalyticsRefreshStatus,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    BackgroundJob,
    BackgroundJobState,
    Dataset,
    PublishOutcome,
)
from visionset.kernel.errors import AnalyticsRefreshSuperseded, WorkspaceBusy, WorkspaceCorrupt
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services._analytics_answers import (
    KEPT_QUERIES,
    Kept,
    KeptAnswer,
    KeptAnswers,
    KeptEvidence,
    flags_of,
    kept_query,
    measure_of,
    oldest,
)
from visionset.kernel.services._analytics_composition import AnswerTable
from visionset.kernel.services._scope_evidence import Evidence, ScopeEvidence
from visionset.kernel.services.dataset_service import DatasetService
from visionset.kernel.services.workspace_service import WorkspaceService

DATASET_KEY: Final = "dataset_id"
MARK_KEY: Final = "mark"


class _Stopped(Exception):
    """The run was asked to stop just before its answers were stored."""


class AnalyticsRefreshService:
    """Kept analytics answers of one workspace: make them, queue making them, and count them."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._datasets = DatasetService(workspace)
        self._scopes = ScopeEvidence(workspace)
        self._kept = KeptAnswers(workspace)

    def status(self, dataset_id: UUID) -> AnalyticsRefreshStatus:
        """How many answers are kept for the dataset as it is now, and its latest background run.

        Reads neither members nor labels, and writes nothing.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: the dataset's project is not stored.
        """
        with self._workspace.unit_of_work() as uow:
            dataset, mark = self._seen(uow, dataset_id)
        revision = self._kept.revision(dataset, mark)
        kept = {} if revision is None else self._kept.answers(dataset, revision)
        jobs = self._workspace.job_queue.list(types={ANALYTICS_REFRESH_JOB_TYPE})
        return AnalyticsRefreshStatus(
            dataset_id=dataset_id,
            answers=len(KEPT_QUERIES),
            kept=len(kept),
            current=revision is not None,
            computed_at=oldest(kept.values()),
            job=next(
                (one for one in jobs if one.payload.get(DATASET_KEY) == str(dataset_id)), None
            ),
        )

    def launch(self, dataset_id: UUID) -> BackgroundJob:
        """Queue a refresh of the dataset's answers, or answer a live one that will do.

        A queued one will do whatever changed since, because it reads the dataset when it
        starts; a running one only while the dataset is as it was when that was queued. One asked
        to stop does not count. The look and the insert hold the workspace's write lock, so two
        callers get one row. Reads neither members nor labels.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: the dataset's project is not stored.
        """
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            _, mark = self._seen(uow, dataset_id)
            for job in uow.jobs.list():
                if (
                    job.type == ANALYTICS_REFRESH_JOB_TYPE
                    and job.payload.get(DATASET_KEY) == str(dataset_id)
                    and not job.cancel_requested
                    and (
                        job.state is BackgroundJobState.QUEUED
                        or (
                            job.state is BackgroundJobState.RUNNING
                            and mark is not None
                            and job.payload.get(MARK_KEY) == mark
                        )
                    )
                ):
                    return job
            return uow.jobs.add(
                BackgroundJob(
                    type=ANALYTICS_REFRESH_JOB_TYPE,
                    payload={DATASET_KEY: str(dataset_id), MARK_KEY: mark},
                    idempotent=True,
                )
            )

    def refresh(
        self,
        dataset_id: UUID,
        *,
        on_progress: Callable[[int, int], None] | None = None,
        should_stop: Callable[[], bool] = lambda: False,
        still_held: Callable[[], bool] = lambda: True,
    ) -> AnalyticsRefreshRun:
        """Compute each default answer that is not kept for the dataset as it is now, and keep it.

        The members and labels are read once, and not at all when every answer is kept. All
        answers are stored together, after the dataset's mark and ``still_held`` are read again; a
        run that is stopped, fails or is killed keeps nothing. ``should_stop`` is asked between
        answers and just before they are stored. ``on_progress`` is told how many answers are
        there and how many there will be.

        Raises:
            AnalyticsRefreshSuperseded: the dataset changed during the run, or ``still_held``
                said no.
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceBusy: the answers could not be stored, twice in a row.
            WorkspaceCorrupt: a member names an asset that is not stored, or the dataset has no
                mark to keep an answer by.
        """
        total = len(KEPT_QUERIES)
        with self._workspace.unit_of_work() as uow:
            dataset, mark = self._seen(uow, dataset_id)
        revision = self._kept.revision(dataset, mark)
        kept = {} if revision is None else self._kept.answers(dataset, revision)
        fresh: dict[Kept, KeptAnswer] = {}

        def report() -> None:
            if on_progress is not None:
                on_progress(len(kept) + len(fresh), total)

        def run(digest: str, *, too_large: int = 0, stopped: bool = False) -> AnalyticsRefreshRun:
            return AnalyticsRefreshRun(
                dataset_id=dataset_id,
                revision=digest,
                answers=total,
                reused=len(kept),
                computed=len(fresh),
                too_large=too_large,
                stopped_early=stopped,
            )

        report()
        if revision is not None and len(kept) == total:
            return run(revision)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset_id)
        evidence = self._scopes.of(scope)
        if evidence.mark is None:
            raise WorkspaceCorrupt(
                f"dataset {dataset_id} has no evidence mark, so its answers cannot be kept"
            )
        if evidence.revision != revision:
            kept = self._kept.answers(dataset, evidence.revision)
        computed_at = datetime.now(UTC)
        for one in KEPT_QUERIES:
            if one in kept:
                continue
            if should_stop():
                return run(evidence.revision, stopped=True)
            fresh[one] = KeptAnswer(
                computed_at=computed_at, table=_measured(evidence, dataset_id, one)
            )
            report()

        def current() -> bool:
            if should_stop():
                raise _Stopped
            with self._workspace.unit_of_work() as uow:
                now = uow.evidence_mark(dataset_id)
            return still_held() and now == evidence.mark

        try:
            too_large = self._keep(dataset, evidence, evidence.mark, fresh, current)
        except _Stopped:
            return run(evidence.revision, stopped=True)
        return run(evidence.revision, too_large=too_large)

    def _keep(
        self,
        dataset: Dataset,
        evidence: Evidence,
        mark: str,
        fresh: dict[Kept, KeptAnswer],
        current: Callable[[], bool],
    ) -> int:
        """Store the answers and what finds them. Says how many were too large to be stored."""
        store = self._workspace.derived_results
        found = KeptEvidence(revision=evidence.revision)
        # First, so that it is evicted before the answers stored with it.
        marked = (self._kept.evidence_key(dataset, mark), found.model_dump_json().encode())
        answers = sorted(
            (
                (self._kept.answer_key(dataset, evidence.revision, one), body.model_dump_json())
                for one, body in fresh.items()
            ),
            key=lambda entry: len(entry[1]),
        )
        entries = [marked, *((key, body.encode()) for key, body in answers)]
        offered = len(entries)
        outcome = store.publish_many(entries, still_current=current)
        while outcome is PublishOutcome.TOO_LARGE and len(entries) > 1:
            entries.pop()
            outcome = store.publish_many(entries, still_current=current)
        if outcome is PublishOutcome.UNAVAILABLE:
            outcome = store.publish_many(entries, still_current=current)
        if outcome is PublishOutcome.SUPERSEDED:
            raise AnalyticsRefreshSuperseded(
                f"dataset {dataset.id} changed while its answers were computed, or the job that "
                "computed them was settled; nothing was kept, so start the refresh again"
            )
        if outcome is not PublishOutcome.STORED:
            raise WorkspaceBusy(
                f"the analytics answers could not be stored ({outcome}); check the free space in "
                "the workspace folder and start the refresh again"
            )
        return offered - len(entries)

    def _seen(self, uow: UnitOfWork, dataset_id: UUID) -> tuple[Dataset, str | None]:
        dataset = self._datasets.require_dataset(uow, dataset_id)
        return dataset, uow.evidence_mark(dataset.id)


def _measured(evidence: Evidence, dataset_id: UUID, kept: Kept) -> AnswerTable:
    query = kept_query(dataset_id, kept)
    measure = measure_of(kept[0], flags_of(kept[1], query.geometry_thresholds))
    assert measure is not None
    return AnswerTable.of(measure(evidence.members, query.filters, kept[1], query.bins))
