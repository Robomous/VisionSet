# usage: from visionset.inference import propose_tracks, plan_tracks
"""Detection-based tracking over a sequence range, proposed and never written.

The detector is asked about each occurrence's asset once per distinct asset,
exactly as a single-image proposal asks it, and the boxes are linked by the
kernel's deterministic :func:`~visionset.kernel.domain.associate`. What comes
back is a :class:`~visionset.kernel.domain.TrackProposalSet`; nothing is stored
until :meth:`~visionset.kernel.services.TrackService.accept_proposals` is called
with the tracks a person selected. A run that stops part-way therefore leaves
the workspace exactly as it found it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from uuid import UUID

from visionset.inference.prelabel import (
    OutputSelection,
    PreLabelPlan,
    RegionDrop,
    ResolvedOffers,
    class_by_answer,
    mapped_class,
    minimum_confidence_for,
    plan_for,
    prompt_for,
    require_detectable_schema,
    resolve_offers,
    unsupported_prompt_message,
)
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    Asset,
    AssetProgress,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    FrameOccurrence,
    GeometryType,
    InferenceConnection,
    Keyframe,
    ModelCapability,
    ObservationState,
    PredictionRequest,
    PredictionTarget,
    SequenceRange,
    SourceKind,
    Task,
    TrackingMode,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalGap,
    TrackProposalOrigin,
    TrackProposalSet,
    TrackSeed,
    associate_with_gaps,
    association_algorithm,
    media_type_of,
    occurrences_in,
    open_run,
    require_image,
    require_seeds_reach,
    require_supported_mode,
    seeded_after,
    track_frame_annotation_id,
    track_proposal_id,
)
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.errors import (
    SourceNotFound,
    SourceNotSequence,
    UnsupportedMedia,
    UnsupportedPrompt,
)
from visionset.kernel.ports import ModelProvider
from visionset.kernel.services import (
    InferenceConnectionService,
    IngestService,
    JobService,
    SourceService,
    TrackService,
    WorkspaceService,
)

_BOXES = frozenset({GeometryType.BBOX})

Appearance = Callable[[Asset, bytes, Sequence[BboxGeometry]], Sequence[Sequence[float]]]
"""Embeds an asset's boxes: the asset, its bytes, the boxes; one vector per box, in order."""


@dataclass(frozen=True, slots=True)
class TrackingPlan:
    """Everything a run needs, resolved and refused before a model is built."""

    connection: InferenceConnection
    offers: ResolvedOffers
    plan: PreLabelPlan
    job_id: UUID
    project_id: UUID
    sequence: SequenceRange
    frames: tuple[FrameOccurrence, ...]
    assets: dict[UUID, Asset]
    stopped_at: int | None
    stopped_progress: AssetProgress | None
    seeds: tuple[TrackSeed, ...] = ()


def plan_tracks(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    sequence: SequenceRange,
    mode: TrackingMode = TrackingMode.DETECTION_ASSOCIATION,
    prompt: ModelCapability | None = None,
    pool: ProviderPool | None = None,
    seeds: Sequence[Keyframe] = (),
    parameters: AssociationParameters | None = None,
) -> TrackingPlan:
    """What a tracking run of that connection over that range would ask, refused up front.

    The run starts at ``start`` and stops before the first occurrence whose asset
    the job does not carry at ``unannotated``, or that carries any label: work
    somebody did, or a model's
    unjudged labels, are a boundary association never crosses.

    ``seeds`` are reviewed keyframes inside the range, of classes the run asks,
    read as :meth:`~visionset.kernel.services.TrackService.seeds` reads them. A
    seeded run starts after its last seed instead, and each seed must lie within
    ``parameters.max_gap`` of the run's first frame.

    Raises:
        TrackingModeUnsupported: ``mode`` is named but not served.
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedTask: the model does not detect.
        UnsupportedPrompt: no detect offer answers with a prompt a schema can be turned into.
        GeometryNotProduced: the model's detect offers do not answer in boxes.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        SourceNotFound: no such source in the job's project.
        SourceNotSequence: the source is not a sequence.
        UnsupportedMedia: the source is a point-cloud sequence, which has no pixels.
        InvalidSequenceRange: an end is not a held position, the range is too
            long, or a seed is outside it, too far before the run's first frame,
            or one too many.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: no class of the pinned schema can be asked.
        Every refusal of :meth:`~visionset.kernel.services.TrackService.seeds`.
    """
    require_supported_mode(mode)
    connection = InferenceConnectionService(workspace).get(connection_id)
    resolved = resident() if pool is None else pool
    offers = resolve_offers(
        resolved.served(connection, workspace_root=workspace.root),
        OutputSelection(task=Task.DETECT, prompt=prompt, geometries=_BOXES),
        connection_name=connection.name,
    )
    jobs = JobService(workspace)
    job, batch = jobs.require_pre_labelable(job_id)
    sources = SourceService(workspace)
    source = sources.get(sequence.source_id)
    if source.project_id != batch.project_id:
        raise SourceNotFound(f"no source {sequence.source_id} in project {batch.project_id}")
    if source.kind is SourceKind.POINT_CLOUD_SEQUENCE:
        raise UnsupportedMedia(
            f"source {source.id} is a point-cloud sequence, and a detector reads pixels"
        )
    if source.kind not in (SourceKind.VIDEO, SourceKind.IMAGE_SEQUENCE):
        raise SourceNotSequence(
            f"source {source.id} is a {source.kind.value}, and only a video or an image "
            f"sequence has ordered frames to track through"
        )
    occurrences = occurrences_in(sources.occurrences(source.id), sequence)
    schema = require_detectable_schema(workspace, batch, offers.produces, offers.tasks)
    plan = plan_for(schema, offers)
    read = (
        TrackService(workspace).seeds(job.id, sequence, seeds, classes=plan.asked) if seeds else ()
    )
    after = seeded_after(read)
    if after is not None:
        occurrences = tuple(one for one in occurrences if one.position > after)
    with workspace.unit_of_work() as uow:
        labeled = {one.asset_id for one in occurrences if uow.annotations.list(one.asset_id)}
    run = open_run(occurrences, jobs.get(job.id).progress, labeled)
    require_seeds_reach(
        read, run.frames[0].position if run.frames else None, parameters or AssociationParameters()
    )
    ingest = IngestService(workspace)
    assets: dict[UUID, Asset] = {}
    for occurrence in run.frames:
        if occurrence.asset_id not in assets:
            assets[occurrence.asset_id] = require_image(
                ingest.asset(batch.project_id, occurrence.asset_id)
            )
    return TrackingPlan(
        connection=connection,
        offers=offers,
        plan=plan,
        job_id=job.id,
        project_id=batch.project_id,
        sequence=sequence,
        frames=run.frames,
        assets=assets,
        stopped_at=run.stopped_at,
        stopped_progress=run.stopped_progress,
        seeds=read,
    )


def propose_tracks(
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
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    seeds: Sequence[Keyframe] = (),
    appearance: Appearance | None = None,
) -> TrackProposalSet | None:
    """Tracks the connection's detector finds through the range, linked and written nowhere.

    ``seeds`` are reviewed keyframes the run continues: each is opened as a track
    before the first frame after the last seed, and a track continuing one names
    it and observes only frames after it. The origin records every seed.

    ``appearance`` embeds the boxes the detector kept on one asset, one vector per
    box in order, and is asked once per distinct asset, only when
    ``parameters.gating`` is set; without it, gated association uses motion and
    overlap alone. The origin does not record which model embedded.

    Every refusal of :func:`plan_tracks` comes before a runner is built. Each
    occurrence is reported as it is answered; ``should_stop`` is read between
    occurrences, and a run told to stop answers ``None`` having written nothing.
    Identical inputs, model revision and ``parameters`` answer identical tracks
    and ids.

    Raises:
        Every refusal of :func:`plan_tracks`, and those of building the runner:
        LocalInferenceUnavailable, UnsupportedPlatform, UnsupportedRuntimeVersion,
        BrokenRuntimeDependency, InferenceSecurityRestricted,
        InferenceDeviceUnavailable.
        ValueError: ``appearance`` answered another number of vectors than boxes,
            or a vector :func:`~visionset.kernel.domain.associate` refuses.
    """
    chosen = parameters or AssociationParameters()
    resolved = resident() if pool is None else pool
    planned = plan_tracks(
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
    floor = minimum_confidence_for(minimum_confidence, planned.offers.tasks)
    connection = planned.connection
    total = len(planned.frames)
    if on_progress is not None:
        on_progress(0, total)

    def origin(model_ref: str) -> TrackProposalOrigin:
        return TrackProposalOrigin(
            job_id=planned.job_id,
            sequence=sequence,
            schema_version=planned.plan.schema_version,
            connection_id=connection.id,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            model_ref=model_ref,
            prompt=planned.plan.prompt,
            runtime=connection.recorded_runtime,
            mode=mode,
            algorithm=association_algorithm(chosen),
            parameters=chosen,
            minimum_confidence=floor,
            seeds=planned.seeds,
        )

    if not planned.frames:
        return _empty(planned, origin(""))

    runner = resolved.get(connection, workspace_root=workspace.root)
    if not isinstance(runner, ModelProvider):
        raise UnsupportedPrompt(unsupported_prompt_message(connection.name))
    ingest = IngestService(workspace)
    request_prompt = prompt_for(planned.plan.prompt, planned.plan.asked)
    classes = class_by_answer({name: name for name in planned.plan.asked})
    admits = {one.name: one.geometries for one in planned.plan.class_geometries}
    answered: dict[UUID, tuple[list[Candidate], list[str | None], int, int]] = {}
    model_refs: list[str] = []
    discarded = out_of_bounds = 0
    frames: list[tuple[int, list[Candidate]]] = []
    labels: list[list[str | None]] = []
    for done, occurrence in enumerate(planned.frames):
        if should_stop is not None and should_stop():
            return None
        if occurrence.asset_id not in answered:
            asset = planned.assets[occurrence.asset_id]
            with ingest.open_content(asset) as handle:
                content = handle.read()
            answer = next(
                iter(
                    runner.predict(
                        PredictionRequest(
                            targets=(
                                PredictionTarget(
                                    asset_id=asset.id,
                                    content=content,
                                    media_type=media_type_of(asset.format),
                                ),
                            ),
                            prompt=request_prompt,
                            minimum_confidence=floor,
                            task=Task.DETECT,
                            geometries=_BOXES,
                        )
                    )
                ),
                None,
            )
            kept: list[Candidate] = []
            said: list[str | None] = []
            dropped = outside = 0
            if answer is not None:
                model_refs.append(answer.model_ref)
                for region in answer.regions:
                    if region.confidence < floor:
                        continue
                    label_class = mapped_class(region, classes=classes, admits=admits)
                    if isinstance(label_class, RegionDrop) or not isinstance(
                        region.geometry, BboxGeometry
                    ):
                        dropped += 1
                        continue
                    if not geometry_intersects_asset(
                        region.geometry, width=asset.width, height=asset.height
                    ):
                        outside += 1
                        continue
                    kept.append(Candidate(label_class, region.geometry, region.confidence))
                    said.append(region.label)
            if appearance is not None and chosen.gating is not None and kept:
                kept = _embedded(kept, appearance(asset, content, [one.box for one in kept]))
            answered[occurrence.asset_id] = (kept, said, dropped, outside)
        kept, said, dropped, outside = answered[occurrence.asset_id]
        discarded += dropped
        out_of_bounds += outside
        frames.append((occurrence.position, kept))
        labels.append(said)
        if on_progress is not None:
            on_progress(done + 1, total)

    model_ref = model_refs[0] if model_refs else str(getattr(runner, "model_ref", ""))
    made = origin(model_ref)
    continued, unseeded = associate_with_gaps(
        [
            (seed.keyframe.position, Candidate(seed.keyframe.label_class, seed.geometry, 1.0))
            for seed in planned.seeds
        ],
        frames,
        chosen,
    )
    linked = [
        (seed.keyframe.annotation_id, seed.keyframe.label_class, one)
        for seed, one in zip(planned.seeds, continued, strict=True)
        if one.links
    ] + [(None, frames[one.links[0][0]][1][one.links[0][1]].label_class, one) for one in unseeded]
    tracks = []
    for seed_id, label_class, associated in linked:
        proposed = []
        for frame_index, index in associated.links:
            occurrence = planned.frames[frame_index]
            candidate = frames[frame_index][1][index]
            content_hash = planned.assets[occurrence.asset_id].content_hash
            proposed.append(
                TrackProposalFrame(
                    occurrence_id=occurrence.id,
                    position=occurrence.position,
                    asset_id=occurrence.asset_id,
                    content_hash=content_hash,
                    annotation_id=track_frame_annotation_id(
                        made,
                        label_class=label_class,
                        occurrence_id=occurrence.id,
                        position=occurrence.position,
                        asset_id=occurrence.asset_id,
                        content_hash=content_hash,
                        geometry=candidate.box,
                        confidence=candidate.confidence,
                    ),
                    geometry=candidate.box,
                    confidence=candidate.confidence,
                    label=labels[frame_index][index],
                )
            )
        gaps = tuple(
            TrackProposalGap(
                occurrence_id=planned.frames[frame_index].id,
                position=planned.frames[frame_index].position,
                state=ObservationState.MISSING if predicted is None else ObservationState.OCCLUDED,
                predicted=predicted,
            )
            for frame_index, predicted in associated.gaps
        )
        tracks.append(
            TrackProposal(
                id=track_proposal_id(
                    made,
                    label_class=label_class,
                    annotation_ids=[one.annotation_id for one in proposed],
                    seed=seed_id,
                    gaps=gaps,
                ),
                label_class=label_class,
                frames=tuple(proposed),
                seed=seed_id,
                gaps=gaps,
            )
        )
    linked_count = sum(len(track.frames) for track in tracks)
    found = sum(len(_unique(candidates)) for _, candidates in frames)
    return TrackProposalSet(
        origin=made,
        tracks=tuple(tracks),
        frames_run=total,
        stopped_at=planned.stopped_at,
        stopped_progress=planned.stopped_progress,
        detections_discarded=discarded,
        detections_out_of_bounds=out_of_bounds,
        detections_unlinked=found - linked_count,
    )


def _embedded(candidates: list[Candidate], vectors: Sequence[Sequence[float]]) -> list[Candidate]:
    if len(vectors) != len(candidates):
        raise ValueError(
            f"appearance answered {len(vectors)} embeddings for {len(candidates)} boxes"
        )
    return [
        Candidate(one.label_class, one.box, one.confidence, tuple(float(v) for v in vector))
        for one, vector in zip(candidates, vectors, strict=True)
    ]


def _unique(candidates: list[Candidate]) -> set[tuple[str, float, float, float, float, float]]:
    return {
        (one.label_class, one.confidence, one.box.x, one.box.y, one.box.width, one.box.height)
        for one in candidates
    }


def _empty(planned: TrackingPlan, origin: TrackProposalOrigin) -> TrackProposalSet:
    return TrackProposalSet(
        origin=origin,
        tracks=(),
        frames_run=0,
        stopped_at=planned.stopped_at,
        stopped_progress=planned.stopped_progress,
    )
