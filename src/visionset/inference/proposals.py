# usage: from visionset.inference import propose
"""Asking a model about one image and returning what it proposes, writing nothing.

The single-image twin of a pre-label run, and the same plan: the job's pinned
schema is the prompt, the offers are resolved by :func:`resolve_offers` before a
runner is built, and each region is mapped onto a class by the rule a run writes
by. The difference is the last step. A run enters what it finds; this returns it
as :class:`~visionset.kernel.domain.Proposal` values and forgets it, so nothing
is stored until :meth:`~visionset.kernel.services.ProposalService.accept` is
called with the ones somebody selected.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from uuid import UUID

from visionset.inference.prelabel import (
    OutputSelection,
    PreLabelPlan,
    RegionDrop,
    checked_class_floors,
    class_by_answer,
    floor_for,
    held_to_policy,
    keypoint_slots,
    lowest_floor,
    mapped_class,
    minimum_confidence_for,
    plan_for,
    prompt_for,
    require_class_floors,
    require_detectable_schema,
    resolve_offers,
    tag_already_carried,
    unsupported_prompt_message,
)
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    ClassificationGeometry,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    PredictionRequest,
    PredictionTarget,
    Proposal,
    ProposalOrigin,
    Task,
    TextPrompt,
    media_type_of,
    phrase_classes,
    proposal_id,
    require_image,
)
from visionset.kernel.domain.already_labeled import matching_stored_labels
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.errors import AssetNotInJob, UnsupportedPrompt
from visionset.kernel.ports import ModelProvider
from visionset.kernel.services import (
    AnnotationService,
    InferenceConnectionService,
    IngestService,
    JobService,
    WorkspaceService,
)


@dataclass(frozen=True, slots=True)
class ProposalSet:
    """What a model proposed for one image, what it was made against, and what was dropped."""

    origin: ProposalOrigin
    proposals: tuple[Proposal, ...]
    #: The plan the model was asked under: the same one a pre-label run of this
    #: connection and selection over the job's batch would ask under.
    plan: PreLabelPlan
    #: Regions whose label names no asked class, or whose shape the class does
    #: not take under the plan.
    regions_discarded: int = 0
    #: Regions with no overlap with a measured asset.
    regions_out_of_bounds: int = 0
    #: Whole-image tags not proposed because the asset already carries a tag they
    #: would duplicate or, under ``single_label``, compete with.
    regions_already_tagged: int = 0
    #: A pipeline's detections the segmenter gave no usable outline for: below its
    #: floor, an empty or wrongly sized mask, or one no outline could be traced
    #: from. Always 0 for a single model.
    instances_unsegmented: int = 0
    #: Ids of the proposals that restate a label the asset already carries, in
    #: proposal order: same class and shape type, nearly or exactly the same place
    #: (:mod:`~visionset.kernel.domain.already_labeled`). They stay in ``proposals``,
    #: and accepting one stores a second label.
    already_labeled: tuple[UUID, ...] = ()


def require_phrases_alone(phrases: Mapping[str, str] | None, *, composed: bool) -> None:
    """Phrases ask one text-prompted model; a pipeline or second stage takes none.

    Raises:
        UnsupportedPrompt: phrases are given beside a pipeline or a second stage.
    """
    if phrases and composed:
        raise UnsupportedPrompt(
            "phrases ask one text-prompted model; leave them out of a pipeline or a run "
            "with a second stage"
        )


def propose(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    asset_id: UUID,
    connection_id: UUID,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    geometries: frozenset[GeometryType] | None = None,
    classes: Collection[str] | None = None,
    class_geometries: Mapping[str, frozenset[GeometryType]] | None = None,
    minimum_confidence: float | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    phrases: Mapping[str, str] | None = None,
    pool: ProviderPool | None = None,
) -> ProposalSet:
    """What the connection's model proposes for one asset of a job, written nowhere.

    Every refusal but the runner's own comes before a runner is built: the
    connection and its offers, then the job, the asset, the schema and
    ``class_geometries``. The plan is the one a pre-label run would use, unless
    ``classes`` is given: it asks only the classes it names and leaves the
    rest out of the plan. ``class_geometries``
    narrows named classes to some of their shapes; the rest keep every shape the
    run writes. ``minimum_confidence``, ``class_minimum_confidence`` and
    ``label_policy`` are :func:`pre_label`'s: the model is asked at the lowest floor
    in play, each region is cut at its class's floor after mapping, a score equal
    to a floor is kept, and both floors are recorded in the origin. A floor is a
    cut on an uncalibrated score; clearing one accepts nothing.

    ``phrases`` maps an open-vocabulary phrase to the class it asks for, held to the
    pinned schema by :func:`~visionset.kernel.domain.phrase_classes`; a class asked
    with no phrase keeps its own name, and a proposal's ``label`` is the phrase
    the model answered under. Only a ``text_detect`` run takes phrases.

    A whole-image tag is never proposed where accepting it would make a second
    tag of its class on the asset, whoever wrote the first. Under
    ``single_label`` an asset already carrying any tag gets none: a competing
    tag would make it a two-tag image. Both are counted in
    ``regions_already_tagged``. A proposal that restates a stored label is still
    proposed, and named in ``already_labeled``: whether to accept it is the caller's.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        LocalInferenceUnavailable: the optional runtime is not installed.
        UnsupportedPlatform: no inference runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported pair.
        BrokenRuntimeDependency: a runtime package is missing or will not import.
        InferenceSecurityRestricted: the runtime carries a model-loading advisory, or
            the cached snapshot holds no safetensors weights.
        InferenceDeviceUnavailable: the connection's device is not on this machine.
        UnsupportedTask: the model has no offer for ``task``, or ``single_label``
            is asked of offers that do not only classify.
        UnsupportedPrompt: no offer answers with a prompt a schema can be turned into,
            or ``phrases`` is given to a run not asked with ``text_detect``, holds a
            blank phrase, or reads one phrase as two classes.
        GeometryNotProduced: ``geometries`` or ``class_geometries`` names a shape
            the run cannot write, or a class the schema does not declare, or
            ``phrases`` names a class the run does not ask.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        AssetNotInJob: the asset is not one the job carries.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: no class of the pinned schema can be asked.
        UnsupportedMedia: the asset is a point cloud, which has no pixels to read.
        InvalidConfidenceFloor: a per-class floor is not a finite score in [0, 1],
            or names a class the plan does not write.
        LabelClassNotInSchema: a per-class floor, a phrase or ``classes`` names a class
            the schema lacks.
    """
    class_floors = checked_class_floors(class_minimum_confidence)
    connection = InferenceConnectionService(workspace).get(connection_id)
    resolved = resident() if pool is None else pool
    offers = resolve_offers(
        resolved.served(connection, workspace_root=workspace.root),
        OutputSelection(task=task, prompt=prompt, geometries=geometries, label_policy=label_policy),
        connection_name=connection.name,
    )
    floor = minimum_confidence_for(minimum_confidence, offers.tasks)
    job, batch = JobService(workspace).require_pre_labelable(job_id)
    if asset_id not in job.progress:
        raise AssetNotInJob(f"asset {asset_id} is not in job {job.id}; propose for one it carries")
    schema = require_detectable_schema(workspace, batch, offers.produces, offers.tasks)
    plan = plan_for(schema, offers, class_geometries, classes)
    require_class_floors(schema, plan, class_floors)
    asked = {name: name for name in plan.asked}
    if phrases:
        if offers.prompt is not ModelCapability.TEXT_DETECT:
            raise UnsupportedPrompt(
                f"phrases are asked of a text_detect run, and this one is asked with "
                f"{offers.prompt.value}; leave phrases out, or ask with text_detect"
            )
        asked = phrase_classes(phrases, schema, plan.asked)
    ingest = IngestService(workspace)
    asset = require_image(ingest.asset(batch.project_id, asset_id))

    # Built last: every refusal above is answered without loading a model.
    runner = resolved.get(connection, workspace_root=workspace.root)
    if not isinstance(runner, ModelProvider):
        raise UnsupportedPrompt(unsupported_prompt_message(connection.name))
    with ingest.open_content(asset) as handle:
        content = handle.read()
    request = PredictionRequest(
        targets=(
            PredictionTarget(
                asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
            ),
        ),
        prompt=TextPrompt(phrases=tuple(asked)) if phrases else prompt_for(plan.prompt, plan.asked),
        minimum_confidence=lowest_floor(floor, class_floors),
        task=task,
        geometries=geometries,
        label_policy=LabelPolicy.MULTI_LABEL if class_floors else label_policy,
    )
    answer = next(iter(runner.predict(request)), None)
    origin = ProposalOrigin(
        job_id=job.id,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        schema_version=schema.version,
        connection_id=connection.id,
        model_id=connection.model_id,
        model_revision=connection.model_revision,
        model_ref=(
            answer.model_ref if answer is not None else str(getattr(runner, "model_ref", ""))
        ),
        prompt=plan.prompt,
        task=task,
        runtime=connection.recorded_runtime,
        minimum_confidence=floor,
        class_minimum_confidence=class_floors,
        phrases=dict(asked) if phrases else None,
    )
    if answer is None:
        return ProposalSet(origin=origin, proposals=(), plan=plan)

    classes = class_by_answer(asked)
    admits = {one.name: one.geometries for one in plan.class_geometries}
    slots = keypoint_slots(schema)
    stored = AnnotationService(workspace).for_asset(job.id, asset.id)
    tagged = {one.label_class for one in stored if isinstance(one.geometry, ClassificationGeometry)}
    proposals: dict[UUID, Proposal] = {}
    discarded = out_of_bounds = already_tagged = 0
    cleared = [
        region
        for region in answer.regions
        if region.confidence >= floor_for(classes.get(region.label.casefold()), floor, class_floors)
    ]
    for region in held_to_policy(cleared, label_policy):
        label_class = mapped_class(region, classes=classes, admits=admits, slots=slots)
        if isinstance(label_class, RegionDrop):
            discarded += 1
            continue
        if not geometry_intersects_asset(region.geometry, width=asset.width, height=asset.height):
            out_of_bounds += 1
            continue
        if tag_already_carried(region.geometry, label_class, tagged, label_policy):
            already_tagged += 1
            continue
        produced_by = offers.task_of(region.geometry.type)
        identity = proposal_id(
            origin,
            label_class=label_class,
            confidence=region.confidence,
            geometry=region.geometry,
            task=produced_by,
        )
        # Two identical regions would be one stored annotation under one id, so
        # they are proposed once.
        proposals.setdefault(
            identity,
            Proposal(
                id=identity,
                label_class=label_class,
                confidence=region.confidence,
                geometry=region.geometry,
                task=produced_by,
                label=region.label,
            ),
        )
    return ProposalSet(
        origin=origin,
        proposals=tuple(proposals.values()),
        plan=plan,
        regions_discarded=discarded,
        regions_out_of_bounds=out_of_bounds,
        regions_already_tagged=already_tagged,
        already_labeled=matching_stored_labels(proposals.values(), stored),
    )
