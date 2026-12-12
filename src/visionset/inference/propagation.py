# usage: from visionset.inference import propose_propagation, refresh_propagation
"""One object carried from confirmed keyframes by a sequence session, proposed and never written.

Every refusal of :meth:`~visionset.kernel.services.propagation_service.PropagationService.plan`
comes before a runner is built. The runner is built through the provider pool, so the
runtime gate holds, and is then negotiated as a sequence session. Nothing is stored until
:meth:`~visionset.kernel.services.propagation_service.PropagationService.accept` is called
with the proposals a person selected.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import UUID

from visionset.inference.providers import ProviderPool, resident
from visionset.inference.sequence import propagate_sequence, require_sequence_segmenter
from visionset.kernel.domain import (
    InferenceConnection,
    Keyframe,
    OccurrencePrediction,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    PropagationRefresh,
    SequenceFrame,
    SequenceRange,
    SequenceRequest,
    SequenceSeed,
    media_type_of,
    seed_object_id,
)
from visionset.kernel.errors import ProposalStale
from visionset.kernel.services import InferenceConnectionService, IngestService, WorkspaceService
from visionset.kernel.services.propagation_service import PropagationPlan, PropagationService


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
    answers = _run(workspace, service, plan, connection, pool, on_progress, should_stop)
    if answers is None:
        return None
    model_ref = answers[0].model_ref if answers else ""
    return service.proposals(plan, service.origin(plan, connection, model_ref), answers)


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
    answers = _run(workspace, service, refresh.plan, connection, pool, on_progress, should_stop)
    if answers is None:
        return None
    model_ref = answers[0].model_ref if answers else refresh.model_ref
    return service.refreshed(refresh, service.origin(refresh.plan, connection, model_ref), answers)


def _run(
    workspace: WorkspaceService,
    service: PropagationService,
    plan: PropagationPlan,
    connection: InferenceConnection,
    pool: ProviderPool | None,
    on_progress: Callable[[int, int], None] | None,
    should_stop: Callable[[], bool] | None,
) -> list[OccurrencePrediction] | None:
    running = plan.running_seeds
    if not running:
        return []

    resolved = pool or resident()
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
        superseded = not stopped and service.superseded(plan)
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
    if stopped and len(answers) < total:
        return None
    return answers
