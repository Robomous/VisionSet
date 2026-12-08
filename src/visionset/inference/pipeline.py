# usage: from visionset.inference import propose_pipeline
"""Words to boxes to outlines: a detector's boxes prompting a segmenter, writing nothing.

:func:`propose`'s two-model twin. The job's pinned schema is the detector's text
prompt and its classes are mapped exactly as a single model's are; each kept box
is then handed to a segmenter as a box prompt, and each mask it answers becomes
one proposal through the same mask pipeline a click uses. Every refusal about
either connection, the job, the asset and the schema comes before a runner is
built, and nothing is stored until :class:`~visionset.kernel.services.ProposalService`
accepts what somebody selected.

**Two numbers, never one.** A proposal's ``confidence`` is the detector's, because
it is the claim that the thing is of that class; the segmenter's score for the
mask travels beside it as ``mask_confidence``. Combining them would invent a
number neither model expressed.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final
from uuid import UUID

from visionset.inference.masks import shapes_from
from visionset.inference.prelabel import (
    OutputSelection,
    RegionDrop,
    ResolvedOffers,
    class_by_answer,
    effective_produces,
    mapped_class,
    minimum_confidence_for,
    plan_for,
    require_detectable_schema,
    resolve_offers,
    shapes_prose,
)
from visionset.inference.proposals import ProposalSet
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    DEFAULT_TOLERANCE,
    BboxGeometry,
    BoxPrompt,
    CompatibilityQuestion,
    ComponentRole,
    GeometryType,
    InferenceComponent,
    InferenceConnection,
    LabelPolicy,
    ModelCapability,
    OriginComponent,
    PredictionRequest,
    PredictionTarget,
    Proposal,
    ProposalOrigin,
    SegmentedMask,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    compatible_offers,
    media_type_of,
    proposal_id,
    require_boxes_on_asset,
    require_image,
    shapes_of,
)
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.errors import (
    AssetNotInJob,
    GeometryNotProduced,
    PipelineConnectionReused,
    SegmenterAnswerMisaligned,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.ports import ModelProvider, PointSegmenter
from visionset.kernel.services import (
    InferenceConnectionService,
    IngestService,
    JobService,
    WorkspaceService,
)

DETECTOR_OFFER = CompatibilityQuestion(
    task=Task.DETECT,
    prompt=ModelCapability.TEXT_DETECT,
    geometries=frozenset({GeometryType.BBOX}),
)
"""What a pipeline's detector must answer: boxes, for words."""

SEGMENTER_OFFER = CompatibilityQuestion(task=Task.SEGMENT, prompt=ModelCapability.BOX_SUGGEST)
"""What a pipeline's segmenter must answer: an outline, for a box."""

MAX_SEGMENTED_DETECTIONS: Final = 100
"""The most detections one proposal sends to the segmenter.

A provider holds a full-frame mask for every box it is asked about, so a detector
answering without limit would be unbounded in memory. The most confident are kept;
the rest are counted in ``instances_unsegmented``.
"""


def propose_pipeline(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    asset_id: UUID,
    detector_connection_id: UUID,
    segmenter_connection_id: UUID,
    task: Task | None = Task.SEGMENT,
    prompt: ModelCapability | None = None,
    geometries: frozenset[GeometryType] | None = None,
    class_geometries: Mapping[str, frozenset[GeometryType]] | None = None,
    minimum_confidence: float | None = None,
    segmenter_minimum_confidence: float = 0.0,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    pool: ProviderPool | None = None,
) -> ProposalSet:
    """What a detector finds on one asset of a job, outlined by a segmenter, written nowhere.

    One proposal per detection the segmenter outlined, in the detector's order,
    each separately acceptable. ``minimum_confidence`` is the detector's floor
    (the pre-label default when ``None``); ``segmenter_minimum_confidence`` is the
    segmenter's own. A detection the segmenter could not outline is counted in
    ``instances_unsegmented``; none found means the segmenter is never asked.

    At most :data:`MAX_SEGMENTED_DETECTIONS` detections are sent: the most
    confident, ties keeping the detector's order. The rest are counted in
    ``instances_unsegmented``. Detections with the same class, confidence and
    outline are folded into one proposal, as a single model's are, and are not
    counted.

    The origin names the segmenter, whose output is the label, and carries both
    stages in ``components``, so a proposal is stale when either connection's
    model, revision or driver changes or either connection is removed.

    Raises:
        PipelineConnectionReused: one connection was named for both stages.
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        LocalInferenceUnavailable: the optional runtime is not installed.
        UnsupportedPlatform: no inference runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported pair.
        BrokenRuntimeDependency: a runtime package is missing or will not import.
        InferenceSecurityRestricted: the runtime carries a model-loading advisory, or
            the cached snapshot holds no safetensors weights.
        InferenceDeviceUnavailable: a connection's device is not on this machine.
        InferenceOutOfMemory: the device ran out of memory loading or running a model.
        InferenceEndpointUnavailable: an ``http`` connection's endpoint did not answer.
        UnsupportedTask: ``task`` is not ``segment``, the detector has no detect
            offer, or ``label_policy`` is ``single_label``.
        UnsupportedPrompt: ``prompt`` is not ``text_detect``, the detector does not
            find boxes for words, or the segmenter does not outline a box.
        GeometryNotProduced: ``geometries`` or ``class_geometries`` names a shape
            the segmenter does not answer a box in, or a class the schema does
            not declare.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        AssetNotInJob: the asset is not one the job carries.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: no class of the pinned schema takes an outline.
        UnsupportedMedia: the asset is a point cloud, which has no pixels to read.
        SegmenterAnswerMisaligned: the segmenter did not answer one segment per box.
    """
    if detector_connection_id == segmenter_connection_id:
        raise PipelineConnectionReused(
            f"connection {detector_connection_id} was named as both the detector and the "
            "segmenter; a pipeline runs two models, so name a different connection for one "
            "of them, or ask the one model alone"
        )
    if task is not None and task is not Task.SEGMENT:
        raise UnsupportedTask(
            f"a detector-and-segmenter pipeline answers segment, not {task.value}; ask the "
            "detector alone for boxes"
        )
    if prompt is not None and prompt is not ModelCapability.TEXT_DETECT:
        raise UnsupportedPrompt(
            f"a detector-and-segmenter pipeline asks its detector with text_detect, not "
            f"{prompt.value}; omit the prompt or ask with text_detect"
        )
    connections = InferenceConnectionService(workspace)
    detector = connections.get(detector_connection_id)
    segmenter = connections.get(segmenter_connection_id)
    resolved = pool or resident()
    detecting = resolve_offers(
        resolved.served(detector, workspace_root=workspace.root),
        OutputSelection(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT,
            geometries=frozenset({GeometryType.BBOX}),
            label_policy=label_policy,
        ),
        connection_name=detector.name,
    )
    outlining = _segmenter_offers(
        resolved.served(segmenter, workspace_root=workspace.root), segmenter.name
    )
    produces = _produced(shapes_of(outlining), geometries)
    composite = ResolvedOffers(
        prompt=ModelCapability.TEXT_DETECT,
        offers=(
            ServedCapability(
                task=Task.SEGMENT, prompt=ModelCapability.TEXT_DETECT, produces=produces
            ),
        ),
        produces=produces,
    )
    floor = minimum_confidence_for(minimum_confidence, detecting.tasks)
    job, batch = JobService(workspace).require_pre_labelable(job_id)
    if asset_id not in job.progress:
        raise AssetNotInJob(f"asset {asset_id} is not in job {job.id}; propose for one it carries")
    schema = require_detectable_schema(workspace, batch, produces, composite.tasks)
    plan = plan_for(schema, composite, class_geometries)
    ingest = IngestService(workspace)
    asset = require_image(ingest.asset(batch.project_id, asset_id))

    # Built last: every refusal above is answered without loading a model.
    finder = resolved.get(detector, workspace_root=workspace.root)
    if not isinstance(finder, ModelProvider):
        raise UnsupportedPrompt(
            f"connection {detector.name!r} runs a model that answers places rather than words, "
            "so it cannot be a pipeline's detector"
        )
    outliner = resolved.get(segmenter, workspace_root=workspace.root)
    if not isinstance(outliner, PointSegmenter):
        raise UnsupportedPrompt(
            f"connection {segmenter.name!r} runs a model that answers words rather than "
            "places, so it cannot be a pipeline's segmenter"
        )
    with ingest.open_content(asset) as handle:
        content = handle.read()
    target = PredictionTarget(
        asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
    )
    found = next(
        iter(
            finder.predict(
                PredictionRequest(
                    targets=(target,),
                    prompt=TextPrompt(phrases=plan.asked),
                    minimum_confidence=floor,
                    task=Task.DETECT,
                    geometries=frozenset({GeometryType.BBOX}),
                    label_policy=label_policy,
                )
            )
        ),
        None,
    )

    classes = class_by_answer({name: name for name in plan.asked})
    boxes_only = {name: frozenset({GeometryType.BBOX}) for name in plan.asked}
    kept: list[tuple[str, float, str, BboxGeometry]] = []
    discarded = out_of_bounds = 0
    for region in () if found is None else found.regions:
        if region.confidence < floor:
            continue
        label_class = mapped_class(region, classes=classes, admits=boxes_only)
        if isinstance(label_class, RegionDrop) or not isinstance(region.geometry, BboxGeometry):
            discarded += 1
            continue
        box = clipped_to_asset(region.geometry, width=asset.width, height=asset.height)
        if box is None:
            out_of_bounds += 1
            continue
        kept.append((label_class, region.confidence, region.label, box))

    capped = max(0, len(kept) - MAX_SEGMENTED_DETECTIONS)
    if capped:
        keep = sorted(range(len(kept)), key=lambda index: -kept[index][1])
        keep = sorted(keep[:MAX_SEGMENTED_DETECTIONS])
        kept = [kept[index] for index in keep]

    segments: tuple[SegmentedMask, ...] = ()
    model_ref = str(getattr(outliner, "model_ref", ""))
    if kept:
        boxes = BoxPrompt(boxes=tuple((b.x, b.y, b.width, b.height) for *_, b in kept))
        require_boxes_on_asset(boxes, width=asset.width, height=asset.height)
        answer = next(
            iter(
                outliner.segment(
                    PredictionRequest(
                        targets=(target,),
                        prompt=boxes,
                        minimum_confidence=segmenter_minimum_confidence,
                        task=Task.SEGMENT,
                    )
                )
            ),
            None,
        )
        if answer is None or len(answer.segments) != len(kept):
            given = 0 if answer is None else len(answer.segments)
            raise SegmenterAnswerMisaligned(
                f"connection {segmenter.name!r} answered {given} segment(s) for {len(kept)} "
                "box(es); a segmenter answers one per box, in box order, so these cannot be "
                "matched to the detections and nothing was proposed"
            )
        segments, model_ref = answer.segments, answer.model_ref

    origin = ProposalOrigin(
        job_id=job.id,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        schema_version=schema.version,
        connection_id=segmenter.id,
        model_id=segmenter.model_id,
        model_revision=segmenter.model_revision,
        model_ref=model_ref,
        prompt=ModelCapability.BOX_SUGGEST,
        task=Task.SEGMENT,
        runtime=segmenter.recorded_runtime,
        components=(
            pipeline_stage(
                detector,
                role=ComponentRole.DETECTOR,
                task=Task.DETECT,
                prompt=ModelCapability.TEXT_DETECT,
                minimum_confidence=floor,
            ),
            pipeline_stage(
                segmenter,
                role=ComponentRole.SEGMENTER,
                task=Task.SEGMENT,
                prompt=ModelCapability.BOX_SUGGEST,
                minimum_confidence=segmenter_minimum_confidence,
            ),
        ),
    )

    admits = {one.name: one.geometries for one in plan.class_geometries}
    proposals: dict[UUID, Proposal] = {}
    unsegmented = capped
    for (label_class, confidence, label, box), segment in zip(kept, segments, strict=True):
        shaped = (
            shapes_from(
                segment.mask,
                allowed=tuple(admits[label_class]),
                tolerance=DEFAULT_TOLERANCE,
                at=((box.x + box.width / 2, box.y + box.height / 2),),
            )
            if segment.score >= segmenter_minimum_confidence
            and _fits(segment, width=asset.width, height=asset.height)
            else []
        )
        if not shaped:
            unsegmented += 1
            continue
        geometry = shaped[0].geometry
        identity = proposal_id(
            origin,
            label_class=label_class,
            confidence=confidence,
            geometry=geometry,
            task=Task.SEGMENT,
        )
        proposals.setdefault(
            identity,
            Proposal(
                id=identity,
                label_class=label_class,
                confidence=confidence,
                geometry=geometry,
                task=Task.SEGMENT,
                label=label,
                mask_confidence=min(1.0, max(0.0, segment.score)),
            ),
        )
    return ProposalSet(
        origin=origin,
        proposals=tuple(proposals.values()),
        plan=plan,
        regions_discarded=discarded,
        regions_out_of_bounds=out_of_bounds,
        instances_unsegmented=unsegmented,
    )


def _segmenter_offers(declared: ServedFamily, connection_name: str) -> tuple[ServedCapability, ...]:
    offers = compatible_offers(declared, SEGMENTER_OFFER)
    if not offers:
        raise UnsupportedPrompt(
            f"connection {connection_name!r} runs a model that cannot outline what is inside a "
            "box, so it cannot be a pipeline's segmenter; use a connection whose model is "
            "asked for segment with box_suggest"
        )
    return offers


def _produced(
    declared: frozenset[GeometryType], selection: frozenset[GeometryType] | None
) -> frozenset[GeometryType]:
    if selection is not None and selection - declared:
        raise GeometryNotProduced(
            f"a detector-and-segmenter pipeline writes {shapes_prose(declared)}, not "
            f"{shapes_prose(frozenset(selection - declared))}; ask the detector alone for "
            "boxes, or omit the selection"
        )
    return effective_produces(declared, selection)


def clipped_to_asset(
    box: BboxGeometry, *, width: int | None, height: int | None
) -> BboxGeometry | None:
    """The part of the box on the asset, or ``None`` when no area of it is."""
    if not geometry_intersects_asset(box, width=width, height=height):
        return None
    if width is None or height is None:
        return box
    left, top = max(0.0, box.x), max(0.0, box.y)
    right, bottom = min(float(width), box.x + box.width), min(float(height), box.y + box.height)
    if right <= left or bottom <= top:
        return None
    return BboxGeometry(x=left, y=top, width=right - left, height=bottom - top)


def _fits(segment: SegmentedMask, *, width: int | None, height: int | None) -> bool:
    """Whether the mask has rows, and is the asset's own size where that is recorded."""
    mask = segment.mask
    if not mask:
        return False
    if width is None or height is None:
        return True
    return len(mask) == height and all(len(row) == width for row in mask)


def pipeline_stage(
    connection: InferenceConnection,
    *,
    role: ComponentRole,
    task: Task,
    prompt: ModelCapability,
    minimum_confidence: float,
) -> OriginComponent:
    """One stage of a two-model pipeline, as the origin's ``components`` records it."""
    return OriginComponent(
        connection_id=connection.id,
        component=InferenceComponent(
            role=role,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            task=task,
            prompt=prompt,
            runtime=connection.recorded_runtime,
            parameters={"minimum_confidence": minimum_confidence},
        ),
    )
