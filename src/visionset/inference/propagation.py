# usage: from visionset.inference import SequenceLabeling, propose_propagation
"""One object carried from confirmed keyframes by a sequence session, proposed and never written.

Every refusal of :meth:`~visionset.kernel.services.propagation_service.PropagationService.plan`
comes before a runner is built. The runner is built through the provider pool, so the
runtime gate holds, and is then negotiated as a sequence session. Nothing is stored until
:meth:`~visionset.kernel.services.propagation_service.PropagationService.accept` is called
with the proposals a person selected. :class:`SequenceLabeling` asks every operation in
one typed contract (:mod:`visionset.kernel.domain.sequence_labeling`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from visionset.inference.providers import ProviderPool, resident
from visionset.inference.readiness import ready_connection
from visionset.inference.sequence import propagate_sequence, require_sequence_segmenter
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_PROPOSALS_RESULT_KEY,
    SEQUENCE_REFRESH_JOB_TYPE,
    SEQUENCE_REFRESH_RESULT_KEY,
    AcceptSequenceRequest,
    BackgroundJob,
    InferenceConnection,
    Keyframe,
    OccurrencePrediction,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    PropagationRefresh,
    ProposeSequenceRequest,
    RefreshSequenceRequest,
    ReviewSequenceRequest,
    SequenceFrame,
    SequenceOutcome,
    SequenceProgress,
    SequenceProposalResult,
    SequenceProposalState,
    SequenceRange,
    SequenceRefreshResult,
    SequenceRequest,
    SequenceRun,
    SequenceSeed,
    media_type_of,
    seed_object_id,
    sequence_request,
)
from visionset.kernel.errors import BackgroundJobNotFound, ProposalStale
from visionset.kernel.services import InferenceConnectionService, IngestService, WorkspaceService
from visionset.kernel.services.propagation_service import (
    PropagationAcceptance,
    PropagationPlan,
    PropagationRefreshPlan,
    PropagationService,
)


def propose_propagation(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    seeds: Sequence[Keyframe],
    sequence: SequenceRange,
    direction: PropagationDirection,
    pool: ProviderPool | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> PropagationProposalSet | None:
    """What the connection's sequence session proposes for one object; nothing is written.

    ``should_stop`` is read between answers; a run told to stop cancels its session and
    answers ``None`` having written nothing. Between answers the run also reads its seeds
    again, and a run whose seed was edited, deleted or unjudged meanwhile is cancelled and
    refused. When no seed reaches an occurrence that takes
    a label, no runner is built and the set is empty.

    Raises:
        InferenceConnectionNotFound: no such connection.
        Every refusal of ``PropagationService.plan``; those of building the runner:
        InferenceConnectionNotSetUp, InferenceConnectionNotRunnable,
        LocalInferenceUnavailable, UnsupportedPlatform, UnsupportedRuntimeVersion,
        BrokenRuntimeDependency, InferenceSecurityRestricted, InferenceDeviceUnavailable;
        SequenceSessionUnsupported: the model opens no sequence session;
        SequenceAnswerMisaligned: the session answered out of order or about a stranger;
        ProposalStale: a seed changed while the run was in progress;
        and the session's own refusals.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    service = PropagationService(workspace)
    plan = service.plan(job_id, seeds, sequence, direction)
    run = _run(workspace, service, plan, connection, pool, on_progress, should_stop)
    if run.unanswered:
        return None
    return _proposed(service, plan, connection, run.answers)


def refresh_propagation(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    origin: PropagationOrigin,
    proposals: Sequence[PropagationProposal],
    seeds: Sequence[Keyframe],
    pool: ProviderPool | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> PropagationRefresh | None:
    """``origin`` rerun after a keyframe correction, only where it changed; nothing is written.

    ``seeds`` are the object's keyframes after the correction. The session runs on
    ``origin``'s connection and is asked only from the seeds reaching an affected
    occurrence; every other proposal is carried unchanged under the new origin.
    When nothing is affected, no runner is built. A run told to stop answers ``None``.

    Raises:
        Every refusal of ``PropagationService.plan_refresh``, and those of
        :func:`propose_propagation` from building the runner onwards.
    """
    connection = InferenceConnectionService(workspace).get(origin.connection_id)
    service = PropagationService(workspace)
    refresh = service.plan_refresh(job_id, origin, proposals, seeds)
    run = _run(workspace, service, refresh.plan, connection, pool, on_progress, should_stop)
    if run.unanswered:
        return None
    return _refreshed(service, refresh, connection, run.answers)


class SequenceLabeling:
    """Sequence auto-labeling, asked in one typed contract for every operation.

    Each method passes its request through :func:`sequence_request` and then
    through the same ``PropagationService`` calls :func:`propose_propagation` and
    :func:`refresh_propagation` make, so the refusals and the transaction
    boundary are theirs: every read comes from one snapshot, nothing is written
    until :meth:`accept`, which writes all or none. Every refusal is a kernel
    error with a stable code.
    """

    def __init__(self, workspace: WorkspaceService, *, pool: ProviderPool | None = None) -> None:
        self._workspace = workspace
        self._pool = pool
        self._service = PropagationService(workspace)

    def propose(
        self,
        request: ProposeSequenceRequest | Mapping[str, Any],
        *,
        on_progress: Callable[[SequenceProgress], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> SequenceProposalResult:
        """Run ``request``; a cancelled run keeps the answered frames' proposals.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``ProposeSequenceRequest``.
            ProposalStale: a seed changed before or during the run, a cancelled
                one included; or, once the plan holds, the connection records another
                driver than ``runtime``.
            SequenceSessionUnsupported: the connection's model opens no sequence session.
            Every other refusal of :func:`propose_propagation`.
        """
        asked, connection, plan = self._planned(request)
        run = self._run(plan, connection, on_progress, should_stop)
        return SequenceProposalResult(
            outcome=_outcome(run),
            proposals=_proposed(self._service, plan, connection, run.answers),
            unanswered=run.unanswered,
        )

    def check(self, request: ProposeSequenceRequest | Mapping[str, Any]) -> ProposeSequenceRequest:
        """``request`` validated and planned as :meth:`propose` would, without running anything.

        A caller that queues the run refuses here what the run would refuse before it
        builds a runner, and a connection that is not set up to run here.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``ProposeSequenceRequest``.
            InferenceConnectionNotFound: no such connection.
            Every refusal of :func:`~visionset.inference.readiness.ready_connection`.
            ProposalStale: a seed changed since it was read, or the connection records
                another driver than ``runtime``.
            Every refusal of ``PropagationService.plan``.
        """
        asked = sequence_request(ProposeSequenceRequest, request)
        ready_connection(self._workspace, asked.connection_id)
        return self._planned(asked)[0]

    def run(self, job_id: UUID, run_id: UUID) -> SequenceRun:
        """Where the queued propose or refresh run ``run_id`` of ``job_id`` stands.

        Nothing is written. A refresh run's ``refresh`` is set once it has a result.

        Raises:
            BackgroundJobNotFound: ``run_id`` is not a propose or refresh run of this job.
        """
        row = self._row(job_id, run_id)
        proposed: SequenceProposalResult | None = None
        changes = None
        if row.type == SEQUENCE_REFRESH_JOB_TYPE:
            found = row.result.get(SEQUENCE_REFRESH_RESULT_KEY)
            if found is not None:
                refreshed = SequenceRefreshResult.model_validate(found)
                proposed, changes = refreshed.proposed(), refreshed.changes()
        else:
            found = row.result.get(SEQUENCE_PROPOSALS_RESULT_KEY)
            if found is not None:
                proposed = SequenceProposalResult.model_validate(found)
        return SequenceRun(
            id=row.id,
            state=row.state,
            progress=(
                None
                if row.total is None
                else SequenceProgress(done=min(row.processed, row.total), total=row.total)
            ),
            error_code=row.error_code,
            result=proposed,
            refresh=changes,
        )

    def cancel(self, job_id: UUID, run_id: UUID) -> SequenceRun:
        """Ask the propose or refresh run ``run_id`` of ``job_id`` to stop; where it stands then.

        The queue's own cancel, as ``POST /background-jobs/{id}/cancel`` asks it: a
        queued run is cancelled outright, a running one - queued or run inline, in
        any process - stops at its next answer and keeps the answered frames'
        proposals, and a settled one is left as it is. Nothing is written to the dataset.

        Raises:
            BackgroundJobNotFound: ``run_id`` is not a propose or refresh run of this job.
        """
        self._row(job_id, run_id)
        self._workspace.job_queue.request_cancel(run_id)
        return self.run(job_id, run_id)

    def _row(self, job_id: UUID, run_id: UUID) -> BackgroundJob:
        row = self._workspace.job_queue.get(run_id)
        if (
            row is None
            or row.type not in (SEQUENCE_PROPOSAL_JOB_TYPE, SEQUENCE_REFRESH_JOB_TYPE)
            or row.payload.get("job_id") != str(job_id)
        ):
            raise BackgroundJobNotFound(f"no sequence run {run_id} of job {job_id}")
        return row

    def refresh(
        self,
        request: RefreshSequenceRequest | Mapping[str, Any],
        *,
        on_progress: Callable[[SequenceProgress], None] | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> SequenceRefreshResult:
        """Rerun ``request``'s affected window; a cancelled run keeps what it answered.

        Nothing is written to the dataset. When no occurrence is affected no runner is
        built, and every proposal not yet accepted is carried under the new origin.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``RefreshSequenceRequest``.
            Every refusal of :func:`refresh_propagation`.
        """
        asked = sequence_request(RefreshSequenceRequest, request)
        connection = InferenceConnectionService(self._workspace).get(asked.origin.connection_id)
        refresh = self._service.plan_refresh(
            asked.job_id, asked.origin, asked.proposals, asked.seeds
        )
        run = self._run(refresh.plan, connection, on_progress, should_stop)
        return SequenceRefreshResult(
            outcome=_outcome(run),
            refresh=_refreshed(self._service, refresh, connection, run.answers),
            unanswered=run.unanswered,
        )

    def check_refresh(
        self, request: RefreshSequenceRequest | Mapping[str, Any]
    ) -> RefreshSequenceRequest:
        """``request`` validated and planned as :meth:`refresh` would, without running anything.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``RefreshSequenceRequest``.
            InferenceConnectionNotFound: the origin's connection is gone.
            Every refusal of :func:`~visionset.inference.readiness.ready_connection`.
            Every refusal of ``PropagationService.plan_refresh``.
        """
        asked = sequence_request(RefreshSequenceRequest, request)
        ready_connection(self._workspace, asked.origin.connection_id)
        self._service.plan_refresh(asked.job_id, asked.origin, asked.proposals, asked.seeds)
        return asked

    def review(
        self, request: ReviewSequenceRequest | Mapping[str, Any]
    ) -> tuple[SequenceProposalState, ...]:
        """Each distinct proposal with its status, in input order; nothing is written.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``ReviewSequenceRequest``.
            Every refusal of ``PropagationService.review``.
        """
        asked = sequence_request(ReviewSequenceRequest, request)
        verdicts = self._service.review(asked.job_id, asked.origin, asked.proposals, asked.rejected)
        by_id = {one.id: one for one in asked.proposals}
        return tuple(
            SequenceProposalState(
                proposal=by_id[one.proposal_id], status=one.status, reasons=one.reasons
            )
            for one in verdicts
        )

    def accept(self, request: AcceptSequenceRequest | Mapping[str, Any]) -> PropagationAcceptance:
        """Store the selected proposals, all or none.

        Raises:
            InvalidSequenceRequest: ``request`` is not a valid ``AcceptSequenceRequest``.
            Every refusal of ``PropagationService.accept``.
        """
        asked = sequence_request(AcceptSequenceRequest, request)
        return self._service.accept(asked.job_id, asked.origin, asked.proposals)

    def _planned(
        self, request: ProposeSequenceRequest | Mapping[str, Any]
    ) -> tuple[ProposeSequenceRequest, InferenceConnection, PropagationPlan]:
        asked = sequence_request(ProposeSequenceRequest, request)
        connection = InferenceConnectionService(self._workspace).get(asked.connection_id)
        plan = self._service.plan(asked.job_id, asked.seeds, asked.sequence, asked.direction)
        # Not _require_model_current: that holds a stored origin to its connection, and a
        # request has no origin yet, only the driver its caller read.
        if asked.runtime is not None and connection.recorded_runtime != asked.runtime:
            raise ProposalStale(
                f"the connection records driver {connection.recorded_runtime!r}, not "
                f"{asked.runtime!r}; read the connection again"
            )
        return asked, connection, plan

    def _run(
        self,
        plan: PropagationPlan,
        connection: InferenceConnection,
        on_progress: Callable[[SequenceProgress], None] | None,
        should_stop: Callable[[], bool] | None,
    ) -> _Answers:
        def report(done: int, total: int) -> None:
            if on_progress is not None:
                on_progress(SequenceProgress(done=done, total=total))

        return _run(
            self._workspace, self._service, plan, connection, self._pool, report, should_stop
        )


def _outcome(run: _Answers) -> SequenceOutcome:
    return SequenceOutcome.CANCELLED if run.unanswered else SequenceOutcome.COMPLETED


def _proposed(
    service: PropagationService,
    plan: PropagationPlan,
    connection: InferenceConnection,
    answers: Sequence[OccurrencePrediction],
) -> PropagationProposalSet:
    model_ref = answers[0].model_ref if answers else ""
    return service.proposals(plan, service.origin(plan, connection, model_ref), answers)


def _refreshed(
    service: PropagationService,
    refresh: PropagationRefreshPlan,
    connection: InferenceConnection,
    answers: Sequence[OccurrencePrediction],
) -> PropagationRefresh:
    model_ref = answers[0].model_ref if answers else refresh.model_ref
    return service.refreshed(refresh, service.origin(refresh.plan, connection, model_ref), answers)


@dataclass(frozen=True, slots=True)
class _Answers:
    answers: list[OccurrencePrediction]
    #: Frames a stopped run was asked about and never answered.
    unanswered: int


def _run(
    workspace: WorkspaceService,
    service: PropagationService,
    plan: PropagationPlan,
    connection: InferenceConnection,
    pool: ProviderPool | None,
    on_progress: Callable[[int, int], None] | None,
    should_stop: Callable[[], bool] | None,
) -> _Answers:
    running = plan.running_seeds
    if not running:
        return _Answers([], 0)

    resolved = resident() if pool is None else pool
    segmenter = require_sequence_segmenter(resolved.get(connection, workspace_root=workspace.root))
    ingest = IngestService(workspace)
    contents: dict[UUID, bytes] = {}
    frames: list[SequenceFrame] = []
    for occurrence in plan.frames:
        asset = plan.assets[occurrence.asset_id]
        if asset.id not in contents:
            with ingest.open_content(asset) as handle:
                contents[asset.id] = handle.read()
        width, height = plan.sizes[asset.id]
        frames.append(
            SequenceFrame(
                occurrence=occurrence,
                content=contents[asset.id],
                media_type=media_type_of(asset.format),
                width=width,
                height=height,
            )
        )
    request = SequenceRequest(
        frames=tuple(frames),
        seeds=tuple(
            SequenceSeed(
                object_id=seed_object_id(seed),
                occurrence_id=seed.occurrence_id,
                label=plan.label_class,
                geometry=plan.seed_geometries[seed_object_id(seed)],
            )
            for seed in running
        ),
    )

    total = len(frames)
    if on_progress is not None:
        on_progress(0, total)
    stopped = superseded = False

    def stop() -> bool:
        nonlocal stopped, superseded
        stopped = should_stop is not None and should_stop()
        superseded = service.superseded(plan)
        return stopped or superseded

    answers: list[OccurrencePrediction] = []
    for answer in propagate_sequence(segmenter, request, should_stop=stop):
        answers.append(answer)
        if on_progress is not None:
            on_progress(len(answers), total)
    if superseded:
        raise ProposalStale(
            "a keyframe this run was seeded from changed while it ran, so its answers are "
            "superseded; read the keyframes again and recompute"
        )
    return _Answers(answers, total - len(answers) if stopped else 0)
