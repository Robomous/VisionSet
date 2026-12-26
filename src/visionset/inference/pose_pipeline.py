# usage: from visionset.inference import propose_pose_pipeline
"""Words to boxes to joints: a detector's person boxes prompting a top-down pose model.

:func:`~visionset.inference.pipeline.propose_pipeline`'s pose twin. The job's
pinned schema decides which classes a pose may be written as — those that take
keypoints and whose keypoint spec names exactly the estimator's joints, in its
order — and the detector is asked for those classes alone. Each kept box is then
handed to the estimator, and each pose it answers becomes one proposal. Nothing
is stored until :class:`~visionset.kernel.services.ProposalService` accepts what
somebody selected, so each person is accepted, corrected or left on its own.

**The skeleton is matched, never mapped.** A spec matches when its names equal
the estimator's one for one, in order, after a documented normalisation:
surrounding space dropped, case folded, and each run of spaces, ``-`` or ``_``
read as one ``_`` (``Left Shoulder`` is ``left_shoulder``). Nothing is reordered,
mirrored or dropped, and a class whose spec names other joints, or none, is left
out with ``incompatible_skeleton``; when no class is left the request is refused
with ``KeypointSkeletonMismatch``.

**A confidence is not a visibility.** A proposal's ``confidence`` is the
detector's score, because it is the claim that a person of that class is there.
The estimator's per-joint scores are neither probabilities nor COCO's visibility
states, so they are not written and no joint is dropped or marked for scoring
low: ``visibility`` is left unset, which every exporter reads as each point
labelled and visible, and a reviewer marks the occluded ones.

**A joint past the frame is not a labelled joint.** A point the model places
outside the picture is moved onto its edge, so the label stays in frame, and
marked ``UNLABELED``: COCO and YOLO pose write it ``0 0 0``, and it is left out
of the box both derive. The pose's other joints are then written ``VISIBLE``,
which is what an unset visibility reads as. A point on the edge itself is in
the frame.

**A turned photograph is refused.** Ingest measures a picture after applying
its EXIF orientation and RTMPose applies it too, but not every detector this
pipeline can run does, so on a picture whose EXIF says it is turned or mirrored
the boxes and the joints would be in different frames. Such an asset is refused
with ``UnsupportedMedia`` before any model runs.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from io import BytesIO
from typing import Final
from uuid import UUID

from PIL import Image, UnidentifiedImageError

from visionset.inference.pipeline import pipeline_stage
from visionset.inference.pipeline_specs import KEYPOINTS_ONLY, validate_pipeline
from visionset.inference.prelabel import (
    PreLabelClassGeometry,
    PreLabelExcludedClass,
    PreLabelExclusionReason,
    PreLabelPlan,
    RegionDrop,
    checked_class_floors,
    class_by_answer,
    floor_for,
    lowest_floor,
    mapped_class,
    minimum_confidence_for,
    plan_for,
    prompt_for,
    require_class_floors,
    require_detectable_schema,
)
from visionset.inference.proposals import ProposalSet
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    AnnotationSchema,
    BboxGeometry,
    BoxPrompt,
    ComponentRole,
    EstimatedPose,
    GeometryType,
    KeypointsGeometry,
    LabelPolicy,
    ModelCapability,
    PipelineSpec,
    PredictionRequest,
    PredictionTarget,
    Proposal,
    ProposalOrigin,
    Task,
    VertexVisibility,
    media_type_of,
    proposal_id,
    require_boxes_on_asset,
    require_image,
)
from visionset.kernel.domain.already_labeled import matching_stored_labels
from visionset.kernel.domain.geometry import clipped_to_asset
from visionset.kernel.errors import (
    AssetNotInJob,
    KeypointSkeletonMismatch,
    PipelineConnectionReused,
    PoseAnswerMisaligned,
    UnsupportedMedia,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.ports import KeypointEstimator, ModelProvider
from visionset.kernel.services import (
    AnnotationService,
    IngestService,
    JobService,
    WorkspaceService,
)

MAX_POSE_DETECTIONS: Final = 100
"""The most detections one proposal sends to the estimator.

The most confident are kept, ties keeping the detector's order; the rest are
counted in ``instances_unsegmented``.
"""

_SEPARATORS: Final = re.compile(r"[\s_\-]+")
_ORIENTATION_TAG: Final = 0x0112
_TURNED: Final = frozenset(range(2, 9))


def require_one_second_stage(segmenter: object | None, pose: object | None) -> None:
    """Refuse a request naming both a segmenter and a pose model as a pipeline's second stage.

    Raises:
        UnsupportedTask: both are named; a pipeline answers segment or pose, not both.
    """
    if segmenter is not None and pose is not None:
        raise UnsupportedTask(
            "a pipeline runs one second model, and this request names both a segmenter and a "
            "pose model; ask for segment with the segmenter, or for pose with the pose model"
        )


def joint_name(name: str) -> str:
    """A joint or keypoint name as the skeleton match compares it."""
    return _SEPARATORS.sub("_", name.strip().casefold()).strip("_")


def skeleton_matches(names: Sequence[str] | None, joints: Sequence[str]) -> bool:
    """Whether a keypoint spec names exactly ``joints``, one for one, in order."""
    if names is None or len(names) != len(joints):
        return False
    return all(joint_name(a) == joint_name(b) for a, b in zip(names, joints, strict=True))


def pose_plan(schema: AnnotationSchema, plan: PreLabelPlan, joints: Sequence[str]) -> PreLabelPlan:
    """``plan`` with every asked class whose spec does not name ``joints`` moved to excluded.

    Raises:
        KeypointSkeletonMismatch: no asked class names the estimator's joints.
    """
    specs = {one.name: one.keypoints for one in schema.classes}
    asked: list[str] = []
    writes: list[PreLabelClassGeometry] = []
    excluded = list(plan.excluded)
    for name, write in zip(plan.asked, plan.class_geometries, strict=True):
        spec = specs.get(name)
        if skeleton_matches(None if spec is None else spec.names, joints):
            asked.append(name)
            writes.append(write)
        else:
            excluded.append(
                PreLabelExcludedClass(
                    name=name, reasons=(PreLabelExclusionReason.INCOMPATIBLE_SKELETON,)
                )
            )
    if not asked:
        raise KeypointSkeletonMismatch(
            f"schema version {schema.version} has no keypoints class whose keypoint spec names "
            f"the {len(joints)} joints this pose model answers, in its order "
            f"({', '.join(joints)}); {', '.join(repr(name) for name in plan.asked)} "
            "name other joints, another order, or none. Joints are never reordered onto a "
            "spec: give a class exactly these names in this order, or use another model"
        )
    order = {one.name: index for index, one in enumerate(schema.classes)}
    excluded.sort(key=lambda one: order.get(one.name, len(order)))
    return PreLabelPlan(
        schema_version=plan.schema_version,
        asked=tuple(asked),
        produces=plan.produces,
        excluded=tuple(excluded),
        prompt=plan.prompt,
        tasks=plan.tasks,
        class_geometries=tuple(writes),
        schema_pinned=plan.schema_pinned,
    )


def propose_pose_pipeline(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    asset_id: UUID,
    detector_connection_id: UUID,
    pose_connection_id: UUID,
    task: Task | None = Task.POSE,
    prompt: ModelCapability | None = None,
    geometries: frozenset[GeometryType] | None = None,
    class_geometries: Mapping[str, frozenset[GeometryType]] | None = None,
    minimum_confidence: float | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    pool: ProviderPool | None = None,
) -> ProposalSet:
    """Who a detector finds on one asset of a job, with each one's joints, written nowhere.

    One proposal per detection the estimator answered, in the detector's order.
    ``prompt`` is the kind the detector is asked with (``text_detect``,
    ``class_list`` or ``unprompted``; the first it answers when ``None``) and
    ``minimum_confidence`` its floor (the pre-label default when ``None``), which
    ``class_minimum_confidence`` replaces for the classes named, as
    :func:`~visionset.inference.propose`'s does.
    ``class_geometries`` and ``label_policy`` are :func:`propose`'s; keypoints are
    the only shape written, so the first can only name classes to keep in it.

    Boxes are clipped to the frame first, and one with no area on it is counted
    in ``regions_out_of_bounds``. At most :data:`MAX_POSE_DETECTIONS` are sent:
    the most confident, ties keeping the detector's order. The rest, and any
    pose whose points are not finite numbers, are counted in
    ``instances_unsegmented``. Detections with the same class, confidence and
    pose are folded into one proposal, as a single model's are.

    The origin names the estimator, whose output is the label, and carries both
    stages in ``components``, so a proposal is stale when either connection's
    model, revision or driver changes or either connection is removed.

    Raises:
        PipelineConnectionReused: one connection was named for both stages.
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        LocalInferenceUnavailable: an optional runtime is not installed.
        UnsupportedPlatform: no inference runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported pair.
        BrokenRuntimeDependency: a runtime package is missing or will not import.
        InferenceSecurityRestricted: the runtime carries a model-loading advisory, or
            the cached snapshot holds no safetensors weights.
        InferenceDeviceUnavailable: a connection's device is not on this machine.
        InferenceOutOfMemory: the device ran out of memory loading or running a model.
        InferenceEndpointUnavailable: an ``http`` connection's endpoint did not answer.
        UnsupportedTask: ``task`` is not ``pose``, the detector has no detect offer,
            or ``label_policy`` is ``single_label``.
        UnsupportedPrompt: ``prompt`` is not a kind a schema can be turned into, the
            detector does not find boxes, or the estimator does not answer a box.
        GeometryNotProduced: ``geometries`` or ``class_geometries`` names a shape
            other than keypoints, or a class the schema does not declare.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        AssetNotInJob: the asset is not one the job carries.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: no class of the pinned schema takes keypoints.
        KeypointSkeletonMismatch: no keypoints class names the estimator's joints.
        UnsupportedMedia: the asset is a point cloud, which has no pixels to read, or
            a picture whose EXIF orientation turns or mirrors it.
        PoseAnswerMisaligned: the estimator did not answer one pose per box, or one
            point per joint.
        InvalidConfidenceFloor: a per-class floor is not a finite score in [0, 1],
            or names a class the plan does not write.
        LabelClassNotInSchema: a per-class floor names a class the schema lacks.
    """
    if detector_connection_id == pose_connection_id:
        raise PipelineConnectionReused(
            f"connection {detector_connection_id} was named as both the detector and the pose "
            "model; a pipeline runs two models, so name a different connection for one of them"
        )
    return run_pose_pipeline(
        workspace,
        PipelineSpec.detector_and_pose(detector_connection_id, pose_connection_id),
        job_id=job_id,
        asset_id=asset_id,
        task=task,
        prompt=prompt,
        geometries=geometries,
        class_geometries=class_geometries,
        minimum_confidence=minimum_confidence,
        label_policy=label_policy,
        class_minimum_confidence=class_minimum_confidence,
        pool=pool,
    )


def run_pose_pipeline(
    workspace: WorkspaceService,
    spec: PipelineSpec,
    *,
    job_id: UUID,
    asset_id: UUID,
    task: Task | None,
    prompt: ModelCapability | None,
    geometries: frozenset[GeometryType] | None,
    class_geometries: Mapping[str, frozenset[GeometryType]] | None,
    minimum_confidence: float | None,
    label_policy: LabelPolicy,
    pool: ProviderPool | None,
    class_minimum_confidence: Mapping[str, float] | None = None,
) -> ProposalSet:
    """:func:`propose_pose_pipeline` for a detector-and-pose ``spec``, validated here first.

    Raises:
        InvalidPipeline: ``spec`` is not one chain of typed stages.
        PipelineStageUnsupported: ``spec`` is not a composition this build runs.
        PipelineRevisionMismatch: a stage's connection no longer runs its pin.
        Every other error :func:`propose_pose_pipeline` raises, in the same order.
    """
    class_floors = checked_class_floors(class_minimum_confidence)
    resolved = resident() if pool is None else pool
    validated = validate_pipeline(
        workspace,
        spec,
        task=task,
        prompt=prompt,
        geometries=geometries,
        label_policy=label_policy,
        pool=resolved,
    )
    detector, estimator_connection = validated.connections
    detecting, composite = validated.detecting, validated.composite
    floor = minimum_confidence_for(minimum_confidence, detecting.tasks)
    job, batch = JobService(workspace).require_pre_labelable(job_id)
    if asset_id not in job.progress:
        raise AssetNotInJob(f"asset {asset_id} is not in job {job.id}; propose for one it carries")
    schema = require_detectable_schema(workspace, batch, KEYPOINTS_ONLY, composite.tasks)
    schema_plan = plan_for(schema, composite, class_geometries)
    require_class_floors(schema, schema_plan, class_floors)
    ingest = IngestService(workspace)
    asset = require_image(ingest.asset(batch.project_id, asset_id))
    with ingest.open_content(asset) as handle:
        content = handle.read()
    _require_upright(content, asset_id)

    # Built last: every refusal above is answered without loading a model. Building
    # an estimator loads nothing, so its joints are read before the detector runs.
    finder = resolved.get(detector, workspace_root=workspace.root)
    if not isinstance(finder, ModelProvider):
        raise UnsupportedPrompt(
            f"connection {detector.name!r} runs a model that answers places rather than a "
            "schema, so it cannot be a pipeline's detector"
        )
    estimator = resolved.get(estimator_connection, workspace_root=workspace.root)
    if not isinstance(estimator, KeypointEstimator):
        raise UnsupportedPrompt(
            f"connection {estimator_connection.name!r} runs a model that does not estimate "
            "joints inside a box, so it cannot be a pipeline's pose model"
        )
    joints = tuple(estimator.joints)
    plan = pose_plan(schema, schema_plan, joints)
    require_class_floors(schema, plan, class_floors)

    target = PredictionTarget(
        asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
    )
    found = next(
        iter(
            finder.predict(
                PredictionRequest(
                    targets=(target,),
                    prompt=prompt_for(plan.prompt, plan.asked),
                    minimum_confidence=lowest_floor(floor, class_floors),
                    task=Task.DETECT,
                    geometries=frozenset({GeometryType.BBOX}),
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
        if region.confidence < floor_for(classes.get(region.label.casefold()), floor, class_floors):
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

    capped = max(0, len(kept) - MAX_POSE_DETECTIONS)
    if capped:
        keep = sorted(range(len(kept)), key=lambda index: -kept[index][1])
        kept = [kept[index] for index in sorted(keep[:MAX_POSE_DETECTIONS])]

    poses: tuple[EstimatedPose, ...] = ()
    model_ref = str(getattr(estimator, "model_ref", ""))
    if kept:
        boxes = BoxPrompt(boxes=tuple((b.x, b.y, b.width, b.height) for *_, b in kept))
        require_boxes_on_asset(boxes, width=asset.width, height=asset.height)
        answer = next(
            iter(
                estimator.estimate(
                    PredictionRequest(
                        targets=(target,),
                        prompt=boxes,
                        task=Task.POSE,
                        geometries=KEYPOINTS_ONLY,
                    )
                )
            ),
            None,
        )
        given = () if answer is None else answer.poses
        if len(given) != len(kept) or any(
            len(pose.points) != len(joints) or len(pose.scores) != len(joints) for pose in given
        ):
            raise PoseAnswerMisaligned(
                f"connection {estimator_connection.name!r} answered {len(given)} pose(s) for "
                f"{len(kept)} box(es), each meant to hold {len(joints)} points; a pose model "
                "answers one pose per box in box order and one point per joint, so these "
                "cannot be matched to the detections and nothing was proposed"
            )
        if answer is not None:
            poses, model_ref = answer.poses, answer.model_ref

    origin = ProposalOrigin(
        job_id=job.id,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        schema_version=schema.version,
        connection_id=estimator_connection.id,
        model_id=estimator_connection.model_id,
        model_revision=estimator_connection.model_revision,
        model_ref=model_ref,
        prompt=ModelCapability.BOX_SUGGEST,
        task=Task.POSE,
        runtime=estimator_connection.recorded_runtime,
        class_minimum_confidence=class_floors,
        components=(
            pipeline_stage(
                detector,
                role=ComponentRole.DETECTOR,
                task=Task.DETECT,
                prompt=plan.prompt,
                minimum_confidence=floor,
            ),
            pipeline_stage(
                estimator_connection,
                role=ComponentRole.POSE_ESTIMATOR,
                task=Task.POSE,
                prompt=ModelCapability.BOX_SUGGEST,
                minimum_confidence=0.0,
            ),
        ),
    )

    proposals: dict[UUID, Proposal] = {}
    unestimated = capped
    for (label_class, confidence, label, _), pose in zip(kept, poses, strict=True):
        geometry = _keypoints(pose, width=asset.width, height=asset.height)
        if geometry is None:
            unestimated += 1
            continue
        identity = proposal_id(
            origin,
            label_class=label_class,
            confidence=confidence,
            geometry=geometry,
            task=Task.POSE,
        )
        proposals.setdefault(
            identity,
            Proposal(
                id=identity,
                label_class=label_class,
                confidence=confidence,
                geometry=geometry,
                task=Task.POSE,
                label=label,
            ),
        )
    return ProposalSet(
        origin=origin,
        proposals=tuple(proposals.values()),
        plan=plan,
        regions_discarded=discarded,
        regions_out_of_bounds=out_of_bounds,
        instances_unsegmented=unestimated,
        already_labeled=matching_stored_labels(
            proposals.values(), AnnotationService(workspace).for_asset(job.id, asset.id)
        ),
    )


def _require_upright(content: bytes, asset_id: UUID) -> None:
    try:
        with Image.open(BytesIO(content)) as image:
            orientation = image.getexif().get(_ORIENTATION_TAG)
    except UnidentifiedImageError:
        # Not a format Pillow reads, so there is no orientation to disagree about;
        # whether the bytes are a picture at all is the detector's to answer.
        return
    if orientation in _TURNED:
        raise UnsupportedMedia(
            f"asset {asset_id} carries EXIF orientation {orientation}, which turns or mirrors "
            "the picture. The pose model applies it, but not every detector does, so the "
            "detector's boxes and the pose model's joints could be in different frames, and "
            "nothing was proposed. Save the picture with the turn applied to its pixels and "
            "the orientation tag removed, and ingest that file",
            name=str(asset_id),
        )


def _keypoints(
    pose: EstimatedPose, *, width: int | None, height: int | None
) -> KeypointsGeometry | None:
    """The pose as a label's points; ``None`` when one is not a number.

    A point past the frame is moved onto its edge and marked ``UNLABELED``; the
    rest are ``VISIBLE`` only when some point is past it, and unset otherwise.
    """
    if not all(math.isfinite(x) and math.isfinite(y) for x, y in pose.points):
        return None
    right = math.inf if width is None else float(width)
    bottom = math.inf if height is None else float(height)
    points = [(min(max(x, 0.0), right), min(max(y, 0.0), bottom)) for x, y in pose.points]
    inside = [0.0 <= x <= right and 0.0 <= y <= bottom for x, y in pose.points]
    if all(inside):
        return KeypointsGeometry(points=points)
    return KeypointsGeometry(
        points=points,
        visibility=tuple(
            VertexVisibility.VISIBLE if within else VertexVisibility.UNLABELED for within in inside
        ),
    )
