# usage: from visionset.inference import pre_label
"""Labeling a job nobody has opened — the orchestration behind the background job.

**Here rather than in a handler, because every surface would need the same
thing.** A route, a command and a tool would each have to resolve a connection,
derive the prompt from a pinned schema, collect the untouched assets and write
what came back; that is four steps of policy, and policy shared by surfaces moves
down. It cannot move into ``visionset.kernel`` — running a model means torch —
so it lives here beside the adapters, exactly as ``suggest`` does.

**The schema is the prompt.** The phrases are the pinned schema's own class names,
so a phrase a detector answers with is one a class was asked under — but a
text-prompted detector decodes token spans, not a choice from the phrase list, and
a span crossing a phrase boundary answers with text nobody asked for. That answer
is matched back case-insensitively and discarded when it names no phrase; it is
not written under either half. The cost is that class names have to be words a
zero-shot model understands, and that is the honest constraint rather than a
defect: a schema of opaque codes is refused up front instead of quietly returning
nothing.

**One asset is one transaction.** ``enter_unreviewed`` commits an asset's labels
and its move to ``pre_labeled`` together, so a run that dies has either not
touched an asset or fully entered it. That is also what makes a second run safe:
it collects the untouched assets again, and the ones already entered are no longer
among them. Asked to replace, it also reaches the frames it entered before and
supersedes them the same way, one frame per transaction, and nothing anybody
judged in this batch.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final
from uuid import UUID

from pydantic import JsonValue

from visionset.inference.families import WORDS
from visionset.inference.names import colliding_names
from visionset.inference.prelabel_statistics import PreLabelStatistics, StatisticsTally
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    OPEN_JOB_STATES,
    PRE_LABEL_FINGERPRINT_KEY,
    PRE_LABELABLE_STATES,
    RASTER_TASKS,
    TASK_GEOMETRIES,
    Annotation,
    AnnotationJob,
    AnnotationSchema,
    AssetPrediction,
    AssetProgress,
    AssetRecognition,
    AttributeValue,
    Batch,
    BatchState,
    ClassificationGeometry,
    ClassListPrompt,
    CompatibilityQuestion,
    Geometry,
    GeometryType,
    InferenceConnection,
    InferenceProvenance,
    KeypointsGeometry,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    NoPrompt,
    PredictedRegion,
    PredictionRequest,
    PredictionTarget,
    PreLabelFingerprint,
    PreLabelRange,
    Prompt,
    RunFence,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    TextSpec,
    assets_in_range,
    compatible_offers,
    media_type_of,
    shapes_of,
    window_digest,
)
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.domain.pre_label_resume import PRE_LABEL_WRITES_KEY
from visionset.kernel.domain.vocabulary import OpenVocabulary
from visionset.kernel.errors import (
    AssetNotWritable,
    BatchNotFound,
    BatchNotInAnnotation,
    DuplicateClassificationTag,
    GeometryNotProduced,
    InvalidConfidenceFloor,
    LabelClassNotInSchema,
    PreLabelInputsStale,
    SchemaHasNoDetectableClass,
    UnsupportedPrompt,
    UnsupportedTask,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import ModelProvider, TextRecognizer
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    InferenceConnectionService,
    IngestService,
    JobService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)
from visionset.kernel.services.annotation_service import confirmed_elsewhere
from visionset.kernel.services.dataset_service import member_asset_ids_of

DEFAULT_MINIMUM_CONFIDENCE: Final = 0.35
"""The floor a run applies unless somebody sets one.

Read off the observed range for this kind of model rather than chosen for
roundness: a text-prompt detector scores *prompt affinity*, and on-domain that
score has been seen between 0.37 and 0.78. Sitting just under the observed floor
makes a first run recall-shaped, which is what shows somebody what the model
actually sees instead of an empty batch that reads as a broken feature. It is a
different scale from a point-prompted segmenter's mask quality, and the two must
never share a threshold.
"""

DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE: Final = 0.001
"""The floor a run applies when somebody sets none and the run only classifies.

A zero-shot classifier's tag score is a raw image-text similarity squashed into
``[0, 1]``, not a calibrated probability, and it lives on another scale from a
detector's prompt affinity. On SigLIP 2 base over six COCO photographs and twelve
class names, every image's right class scored between 0.0024 and 0.96, while no
absent class scored above 0.00034; 0.001 sits near the geometric middle of that
gap. :data:`DEFAULT_MINIMUM_CONFIDENCE` would have dropped five of the six right
answers.
"""


def minimum_confidence_for(requested: float | None, tasks: Iterable[Task]) -> float:
    """The floor a run applies: the one asked for, else the default for what it asks.

    The classification default applies only when every task the run asks is
    ``classify``; anything that also finds regions keeps the detector default.
    """
    if requested is not None:
        return requested
    asked = set(tasks)
    if asked and asked <= {Task.CLASSIFY}:
        return DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE
    return DEFAULT_MINIMUM_CONFIDENCE


def checked_class_floors(floors: Mapping[str, float] | None) -> dict[str, float] | None:
    """A per-class floor map as a run carries it: finite scores in [0, 1]; empty is ``None``.

    A floor is a cut on an uncalibrated model score, never a probability. A
    score equal to its floor is kept, as with the run-wide floor.

    Raises:
        InvalidConfidenceFloor: a value is not a finite number in [0, 1].
    """
    if not floors:
        return None
    for name, value in floors.items():
        if isinstance(value, bool) or not isinstance(value, int | float) or not 0.0 <= value <= 1.0:
            raise InvalidConfidenceFloor(
                f"the confidence floor for class {name!r} is {value!r}; a floor is a cut on an "
                "uncalibrated model score and must be a finite number in [0, 1]"
            )
    return {name: float(value) for name, value in floors.items()}


def floor_for(label_class: str | None, floor: float, floors: Mapping[str, float] | None) -> float:
    """The floor a region of ``label_class`` must clear: its class's own, else the run's."""
    if label_class is None or not floors:
        return floor
    return floors.get(label_class, floor)


def lowest_floor(floor: float, floors: Mapping[str, float] | None) -> float:
    """The floor a model is asked at: the lowest in play, so no class floor is starved."""
    return min([floor, *(floors or {}).values()])


def require_class_floors(
    schema: AnnotationSchema, plan: PreLabelPlan, floors: Mapping[str, float] | None
) -> None:
    """Refuse a floor naming a class the schema lacks or this run does not write.

    Raises:
        LabelClassNotInSchema: a named class is not in the pinned schema version.
        InvalidConfidenceFloor: a named class is declared but left out of this run.
    """
    if not floors:
        return
    declared = {one.name for one in schema.classes}
    for name in floors:
        if name not in declared:
            known = ", ".join(repr(one.name) for one in schema.classes) or "no classes at all"
            raise LabelClassNotInSchema(
                f"class {name!r} has a confidence floor but is not in schema version "
                f"{schema.version}, which declares {known}"
            )
        if name not in plan.asked:
            raise InvalidConfidenceFloor(
                f"class {name!r} has a confidence floor but this run does not write it, so the "
                "floor would change nothing; leave it out"
            )


def held_to_policy(
    regions: Sequence[PredictedRegion], policy: LabelPolicy
) -> tuple[PredictedRegion, ...]:
    """``regions`` with at most one whole-image tag under ``SINGLE_LABEL``: the top-scoring one.

    Ties go to the tag answered first. A model that ignored the policy it was
    sent is held to it here, as it is to the floor.
    """
    if policy is not LabelPolicy.SINGLE_LABEL:
        return tuple(regions)
    tagged = [region for region in regions if isinstance(region.geometry, ClassificationGeometry)]
    if len(tagged) <= 1:
        return tuple(regions)
    top = max(tagged, key=lambda region: region.confidence)
    return tuple(
        region
        for region in regions
        if region is top or not isinstance(region.geometry, ClassificationGeometry)
    )


def tag_already_carried(
    geometry: Geometry, label_class: str, carried: set[str], policy: LabelPolicy
) -> bool:
    """Whether a whole-image tag is redundant beside the tags carried; otherwise records it.

    A class already tagged is never tagged twice, and under ``SINGLE_LABEL`` an
    asset carrying any tag takes no other. ``carried`` grows as tags are kept,
    so a duplicate within one answer is dropped too. Shared by proposals and
    the batch run so the two apply one rule.
    """
    if not isinstance(geometry, ClassificationGeometry):
        return False
    if label_class in carried or (carried and policy is LabelPolicy.SINGLE_LABEL):
        return True
    carried.add(label_class)
    return False


@dataclass(frozen=True, slots=True)
class PreLabelOutcome:
    """What one run did, in the terms a job row publishes."""

    assets_considered: int
    assets_labeled: int
    annotations_written: int
    #: What actually answered. ``None`` when nothing was asked.
    model_ref: str | None = None
    stopped_early: bool = False
    #: Untouched at the run's snapshot, but worked by somebody before this run
    #: reached them. Passed over rather than an error, on the same idempotency
    #: argument that makes a second run safe. A point-cloud asset, which no
    #: detector reads, is passed over and counted here too.
    assets_skipped: int = 0
    #: Regions that could not be written as the class they named — a label
    #: naming no phrase asked for, or a shape the class does not admit or the
    #: model never declared. Discarded before an annotation is built rather
    #: than written and refused, so a run that drops a meaningful share of the
    #: model's output says so instead of reporting a clean success. A
    #: whole-image tag the asset already carries is counted here too.
    regions_discarded: int = 0
    #: Regions whose geometry has no overlap with a measured asset. Kept
    #: separate from unmappable labels because their class mapping succeeded.
    regions_out_of_bounds: int = 0
    #: Model labels a replacing run superseded — rows that went so this run's
    #: could land. Zero for a run that was not asked to replace.
    annotations_replaced: int = 0
    #: Frames passed over because of what another batch judged: ``pre_labeled``
    #: ones a replacing run may not touch, and, on any run, bare ones
    #: ``confirmed_elsewhere`` protects from a first write. Not counted in
    #: ``assets_considered``.
    assets_protected: int = 0
    #: Per-class breakdown of the annotations this run committed. ``None`` for an
    #: outcome read from a row written before statistics were recorded, which is
    #: not the same as a run that wrote nothing (empty ``classes``).
    statistics: PreLabelStatistics | None = None
    #: The inputs the run recorded before its first forward pass; ``None`` for
    #: a row written before inputs were recorded.
    fingerprint: PreLabelFingerprint | None = None


def unsupported_prompt_message(
    connection_name: str, accepted: tuple[ModelCapability, ...] | None = None
) -> str:
    """The sentence a connection whose model answers places, not words, gets.

    A function rather than a literal, so the route that refuses before
    enqueueing and the orchestration that refuses inside the job raise the
    identical sentence without either retyping the other's copy. ``accepted`` is
    what the refusing gate takes, :data:`SCHEMA_PROMPTS` when it is not given.
    """
    *others, last = [kind.value for kind in accepted or SCHEMA_PROMPTS]
    named = f"{', '.join(others)} or {last}" if others else last
    return (
        f"connection {connection_name!r} runs a model that answers places rather than "
        "words, so it cannot be asked what is in a picture; use a connection whose "
        f"model declares {named}"
    )


def pose_needs_a_detector_message(connection_name: str) -> str:
    """The sentence a pose model asked to label from a schema gets."""
    return (
        f"connection {connection_name!r} runs a pose model, which estimates the joints of a "
        "person inside a box it is given and finds nobody by itself, so it cannot pre-label "
        "or propose from a schema alone. Pose labels come from a detector and "
        "pose model pair, one asset at a time: ask for proposals with a detector as the "
        "connection and this one as the pose model (pose_connection_id over REST, pose in "
        "MCP, --pose in the CLI), then accept the people to keep"
    )


def shapes_prose(produces: frozenset[GeometryType]) -> str:
    """``a box``, ``a polygon``, ``a box or a polygon`` — the shapes, for a sentence."""
    names = {
        GeometryType.BBOX: "a box",
        GeometryType.OBB: "a rotated box",
        GeometryType.POLYGON: "a polygon",
        GeometryType.POLYLINE: "a polyline",
        GeometryType.MASK: "a mask",
        GeometryType.KEYPOINTS: "keypoints",
        GeometryType.CLASSIFICATION_TAG: "a tag",
        GeometryType.CUBOID_3D: "a 3D cuboid",
        GeometryType.POLYLINE_3D: "a 3D polyline",
    }
    return " or ".join(
        names.get(shape, shape.value) for shape in sorted(produces, key=lambda shape: shape.value)
    )


def no_detectable_class_message(schema_version: int, produces: frozenset[GeometryType]) -> str:
    """The sentence a schema with no class this model's answer can land on gets.

    True of both reasons :func:`detectable_classes` excludes a class — no shape
    the model produces or a required attribute a prediction cannot supply —
    because it describes the outcome rather than either cause.
    """
    shapes = shapes_prose(produces)
    return (
        f"schema version {schema_version} declares no class that {shapes} can be written "
        f"as, so this model has nowhere to put what it finds; add a class whose "
        f"geometries include one of those, or pre-label a batch pinned to one that has"
    )


def effective_produces(
    declared: frozenset[GeometryType], selection: frozenset[GeometryType] | None
) -> frozenset[GeometryType]:
    """The shapes a run writes: the declaration, or the selection when it names a subset.

    The one narrowing site. Every reader of what a run writes — the schema
    gate, the plan, the per-class admission — takes this result, so a selection
    cannot reach one of them and miss another. ``None`` is the whole declared
    set, which is what every caller asked before a selection existed.

    Raises:
        GeometryNotProduced: the selection names a shape outside the
            declaration, or names no shape at all — either would be a run
            writing nothing and reporting success.
    """
    if selection is None:
        return declared
    shapes = shapes_prose(declared)
    if not selection:
        raise GeometryNotProduced(
            f"no shape selected for this run; choose at least one of {shapes}, or omit the "
            "selection to write every shape the model produces"
        )
    outside = selection - declared
    if outside:
        raise GeometryNotProduced(
            f"this model does not answer in {shapes_prose(frozenset(outside))}, only "
            f"{shapes}; choose from those, or omit the selection to write every shape "
            "the model produces"
        )
    return selection


class PreLabelExclusionReason(OpenVocabulary):
    """Why a schema's class is not among the words a run asks for.

    Open because it travels as a list a client renders member by member rather
    than switches on: a release that finds a third way a class cannot hold a
    detection must not cost an older client the whole plan, and the class it
    names is visibly left out whether or not that client can word the reason.
    """

    #: The class admits no shape the model produces, so an answer has nowhere to land.
    NO_PRODUCIBLE_GEOMETRY = "no_producible_geometry"
    #: The class declares a required attribute. A model's answer carries no
    #: attribute values, so a bare prediction has nothing to satisfy it with.
    REQUIRED_ATTRIBUTE = "required_attribute"
    #: A zero-shot classifier reads the class names as words, and another class
    #: reads as the same word, so an answer could not say which one it meant.
    #: Every class of the group is left out, each naming the others.
    NAME_COLLISION = "name_collision"
    #: A pose model answers a fixed set of joints in a fixed order, and the class's
    #: keypoint spec names other joints, another number of them, another order, or
    #: none at all. Joints are never reordered onto a spec.
    INCOMPATIBLE_SKELETON = "incompatible_skeleton"
    #: A recognition run writes a transcription, and the class designates none, so a
    #: string has no attribute to land in.
    NOT_A_TEXT_CLASS = "not_a_text_class"


@dataclass(frozen=True, slots=True)
class PreLabelExcludedClass:
    """One class a run will not ask for, and every reason it will not.

    ``reasons`` is a sequence rather than a single value because both can hold
    at once, and a caller told only the first would add the shape to a class
    and watch it stay silently absent.
    """

    name: str
    reasons: tuple[PreLabelExclusionReason, ...]
    #: The classes whose names read as this one's, set with ``NAME_COLLISION``.
    conflicts_with: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PreLabelClassGeometry:
    """One asked class, and the shapes a run writes it in."""

    name: str
    geometries: frozenset[GeometryType]


@dataclass(frozen=True, slots=True)
class PreLabelPlan:
    """What a run over this schema would ask for, and what it would leave out.

    The two halves are derived together so they cannot disagree: every class the
    schema declares appears in exactly one of them, and the version they came
    from travels with them so a surface reporting the plan need not resolve the
    pin a second time.
    """

    #: The schema version both halves were derived from. A re-pin changes both.
    schema_version: int
    #: The prompt, in the schema's own declaration order.
    asked: tuple[str, ...]
    #: The shapes the model answers in — what the plan was derived against, and
    #: what a run writes.
    produces: frozenset[GeometryType]
    #: The rest, each with why — empty when the whole schema is askable.
    excluded: tuple[PreLabelExcludedClass, ...]
    #: The prompt kind the asked classes are sent as.
    prompt: ModelCapability = ModelCapability.TEXT_DETECT
    #: The tasks of the offers the run asks, sorted. Empty for a plan derived
    #: from shapes alone, with no model's offers behind it.
    tasks: tuple[Task, ...] = ()
    #: Each asked class with the shapes a region under it may be written as, in
    #: the order of ``asked``. A region in any other shape is discarded.
    class_geometries: tuple[PreLabelClassGeometry, ...] = ()
    #: ``False`` for a draft batch's plan: no version is pinned yet, so
    #: ``schema_version`` is the project's active one and approval may pin another.
    schema_pinned: bool = True


def _exclusions(
    label_class: LabelClass, produces: frozenset[GeometryType], *, recognizing: bool = False
) -> tuple[PreLabelExclusionReason, ...]:
    """Every reason a bare prediction could not be written as this class.

    A recognition run fills the designated transcription and legibility, so only
    another required attribute is left unsatisfied, and a class designating no
    transcription is left out.
    """
    reasons: list[PreLabelExclusionReason] = []
    if recognizing and label_class.text is None:
        reasons.append(PreLabelExclusionReason.NOT_A_TEXT_CLASS)
    if not (set(label_class.geometries) & produces):
        reasons.append(PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY)
    filled = (
        {label_class.text.transcription, label_class.text.legibility}
        if recognizing and label_class.text is not None
        else set()
    )
    if any(
        attribute.required and attribute.name not in filled for attribute in label_class.attributes
    ):
        reasons.append(PreLabelExclusionReason.REQUIRED_ATTRIBUTE)
    return tuple(reasons)


def prompt_plan(
    schema: AnnotationSchema,
    produces: frozenset[GeometryType],
    *,
    prompt: ModelCapability = ModelCapability.TEXT_DETECT,
    tasks: tuple[Task, ...] = (),
    per_class: Mapping[str, frozenset[GeometryType]] | None = None,
) -> PreLabelPlan:
    """Split a schema into the classes a run asks for and the ones it cannot.

    The prompt on its own is not enough to work from: both exclusions are
    invisible in the result of a run, so somebody whose ``vehicle`` class
    requires a ``color`` finds no vehicles labeled and nothing saying why. Naming
    the left-out classes beside the asked-for ones puts the reason where the
    absence is, and it is derived here so every surface says the same thing.

    ``per_class`` narrows a named class to some of its shapes; a class it does
    not name keeps every shape it admits of ``produces``. It is validated by
    :func:`per_class_selection` before it reaches here.

    A classifier reads each name as a prompt word, so classes whose names read
    the same (``traffic_light`` and ``traffic light``) are all left out, each
    naming the others, rather than one being asked under a guess. Only classes
    a whole-image tag can be written as are judged, so a connection that also
    detects keeps the box classes whose names happen to collide.
    """
    recognizing = prompt is RECOGNITION_PROMPT or Task.TEXT_RECOGNIZE in tasks
    asked: list[str] = []
    excluded: list[PreLabelExcludedClass] = []
    writes: list[PreLabelClassGeometry] = []
    allowed_for: dict[str, frozenset[GeometryType]] = {}
    reasons_for: dict[str, tuple[PreLabelExclusionReason, ...]] = {}
    for label_class in schema.classes:
        allowed = produces
        if per_class is not None and label_class.name in per_class:
            allowed = produces & per_class[label_class.name]
        allowed_for[label_class.name] = allowed
        reasons_for[label_class.name] = _exclusions(label_class, allowed, recognizing=recognizing)
    collisions = (
        colliding_names(
            label_class.name
            for label_class in schema.classes
            if not reasons_for[label_class.name]
            and GeometryType.CLASSIFICATION_TAG
            in set(label_class.geometries) & allowed_for[label_class.name]
        )
        if Task.CLASSIFY in tasks
        else {}
    )
    for label_class in schema.classes:
        allowed = allowed_for[label_class.name]
        reasons = reasons_for[label_class.name]
        if label_class.name in collisions:
            reasons = (PreLabelExclusionReason.NAME_COLLISION,)
        if reasons:
            excluded.append(
                PreLabelExcludedClass(
                    name=label_class.name,
                    reasons=reasons,
                    conflicts_with=collisions.get(label_class.name, ()),
                )
            )
        else:
            asked.append(label_class.name)
            writes.append(
                PreLabelClassGeometry(
                    name=label_class.name, geometries=frozenset(label_class.geometries) & allowed
                )
            )
    return PreLabelPlan(
        schema_version=schema.version,
        asked=tuple(asked),
        produces=produces,
        excluded=tuple(excluded),
        prompt=prompt,
        tasks=tasks,
        class_geometries=tuple(writes),
    )


def per_class_selection(
    schema: AnnotationSchema,
    produces: frozenset[GeometryType],
    selection: Mapping[str, frozenset[GeometryType]] | None,
) -> Mapping[str, frozenset[GeometryType]] | None:
    """A per-class shape choice, refused unless each names a class and shapes it can be written in.

    Raises:
        GeometryNotProduced: a named class is not in the schema, or is given no
            shape, or a shape the class does not admit or the run does not write.
    """
    if selection is None:
        return None
    declared = {label_class.name: label_class for label_class in schema.classes}
    for name, shapes in selection.items():
        label_class = declared.get(name)
        if label_class is None:
            raise GeometryNotProduced(
                f"schema version {schema.version} declares no class {name!r}; choose shapes "
                "only for classes it declares"
            )
        possible = frozenset(label_class.geometries) & produces
        if not shapes or not shapes <= possible:
            writable = shapes_prose(possible) or "nothing"
            raise GeometryNotProduced(
                f"class {name!r} can be written by this run as {writable}; choose from those, "
                "or leave the class out to write every one"
            )
    return selection


def detectable_classes(
    schema: AnnotationSchema,
    produces: frozenset[GeometryType],
    tasks: tuple[Task, ...] = (),
) -> tuple[str, ...]:
    """The class names a shape the model produces can be written as, which are also the prompt.

    Public because the route asks it to refuse before enqueueing anything, and a
    second implementation of "which classes can hold a detection" is how a
    request that was accepted comes to fail inside a worker. It reads
    :func:`prompt_plan` for the same reason: the list a dialog shows and the
    list a run prompts with are one derivation, never two.
    """
    return prompt_plan(schema, produces, tasks=tasks).asked


def require_detectable_schema(
    workspace: WorkspaceService,
    batch: Batch,
    produces: frozenset[GeometryType],
    tasks: tuple[Task, ...] = (),
) -> AnnotationSchema:
    """The pinned schema of a batch already established as pre-labelable, or the refusal.

    The one read the route and the orchestration both need before they can go
    on — resolved here once so neither repeats the other's guard or drifts from
    it. ``batch`` is expected to have already passed
    :meth:`BatchService.require_pre_labelable`, which is what makes a ``None``
    pin unreachable rather than merely unlikely.

    Raises:
        WorkspaceCorrupt: the batch is open but pinned no schema version — a
            broken invariant, since approval is what pins one and it is never
            unset.
        SchemaHasNoDetectableClass: the pinned schema holds no class a
            detection could be written as.
    """
    schema = _pinned_schema(workspace, batch)
    _require_asked(prompt_plan(schema, produces, tasks=tasks))
    return schema


def _pinned_schema(workspace: WorkspaceService, batch: Batch) -> AnnotationSchema:
    if batch.schema_version is None:
        raise WorkspaceCorrupt(
            f"batch {batch.name!r} is {batch.state.value!r} but pinned no schema version; "
            "approval is what pins one, and it is never unset"
        )
    return SchemaService(workspace).get(batch.project_id, batch.schema_version)


def _plannable_schema(workspace: WorkspaceService, batch: Batch) -> AnnotationSchema:
    """The schema a plan of ``batch`` is derived from: its pin, or for a draft the active one.

    ``batch`` is expected to have passed :meth:`BatchService.require_plannable`.
    A draft pins nothing until approval, so its plan reads the project's active
    version and is provisional: a later version published before approval is
    what approval pins instead.

    Raises:
        SchemaNotFound: a draft's project has no schema yet.
        WorkspaceCorrupt: an approved or open batch pinned no schema version.
    """
    if batch.state is BatchState.DRAFT:
        return SchemaService(workspace).get_active(batch.project_id)
    return _pinned_schema(workspace, batch)


def select_pre_labelable(
    workspace: WorkspaceService,
    project_id: UUID,
    produces: frozenset[GeometryType],
    batch_ids: Sequence[UUID] | None = None,
    tasks: tuple[Task, ...] = (),
) -> list[Batch]:
    """The batches a project-wide run fans out over, or the refusal.

    ``batch_ids`` absent means every batch of the project that is open for
    annotation, in listing order; present means exactly those, in the order
    given. Refusals are whole: a named batch outside the project, a named
    batch not open, a project with no open batch, or any selected batch whose
    pin holds no class a shape the model produces can be written as — each
    refused up front, naming the batch, so a caller that got a list got one
    every surface can run as is.

    Raises:
        ProjectNotFound: no such project in this workspace.
        BatchNotFound: a named batch is not in this project.
        BatchNotInAnnotation: a named batch is not ``in_annotation``, the
            project has no open batch at all, or ``batch_ids`` is an empty list.
        WorkspaceCorrupt: an open batch pinned no schema version.
        SchemaHasNoDetectableClass: a selected batch's pinned schema holds no
            class a shape this model produces could be written as.
    """
    project = ProjectService(workspace).get(project_id)
    if batch_ids is not None and not batch_ids:
        raise BatchNotInAnnotation(
            f"no batch named for project {project.name!r}; pass at least one batch id, "
            "or omit batch_ids to run every batch open for annotation"
        )
    batches = BatchService(workspace)
    if batch_ids is None:
        selected = [one for one in batches.list(project_id) if one.state in PRE_LABELABLE_STATES]
    else:
        selected = []
        for batch_id in dict.fromkeys(batch_ids):
            batch = batches.get(batch_id)
            if batch.project_id != project_id:
                raise BatchNotFound(f"no batch {batch_id} in project {project.name!r}")
            selected.append(batches.require_pre_labelable(batch_id))
    if not selected:
        raise BatchNotInAnnotation(
            f"project {project.name!r} has no batch open for annotation; "
            "approve and start one, then ask again"
        )
    for batch in selected:
        try:
            require_detectable_schema(workspace, batch, produces, tasks)
        except SchemaHasNoDetectableClass as refusal:
            raise SchemaHasNoDetectableClass(f"batch {batch.name!r}: {refusal}") from refusal
    return selected


def open_jobs_of(workspace: WorkspaceService, batch_id: UUID) -> list[AnnotationJob]:
    """The batch's jobs a run may still be asked over, in segment order.

    What every fan-out iterates: a batch launch is one launch per open job,
    and a finished job is passed over rather than refused, because a batch
    finished half in the annotator is the ordinary case.
    """
    return [job for job in BatchService(workspace).jobs(batch_id) if job.state in OPEN_JOB_STATES]


RECOGNITION_PROMPT: Final = ModelCapability.TEXT_RECOGNIZE
"""The prompt kind of a recognition run: nothing is asked, and each region comes back read."""

SCHEMA_PROMPTS: Final = (
    ModelCapability.TEXT_DETECT,
    ModelCapability.CLASS_LIST,
    ModelCapability.UNPROMPTED,
)
"""The prompt kinds a schema can be turned into, in the order one is chosen when none is named.

``text_detect`` first, so a selection naming nothing asks exactly what a run
always asked.
"""


@dataclass(frozen=True, slots=True)
class OutputSelection:
    """What a caller asks a run for. Every field ``None`` is the run that always existed."""

    task: Task | None = None
    prompt: ModelCapability | None = None
    geometries: frozenset[GeometryType] | None = None
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL


@dataclass(frozen=True, slots=True)
class ResolvedOffers:
    """The offers a run asks, the prompt kind it asks them with, and the shapes it writes."""

    prompt: ModelCapability
    offers: tuple[ServedCapability, ...]
    produces: frozenset[GeometryType]

    @property
    def tasks(self) -> tuple[Task, ...]:
        return tuple(sorted({offer.task for offer in self.offers}, key=lambda task: task.value))

    def task_of(self, shape: GeometryType) -> Task | None:
        """The one task whose offers produce ``shape``, or ``None`` when it is not one."""
        tasks = {offer.task for offer in self.offers if shape in offer.produces}
        return next(iter(tasks)) if len(tasks) == 1 else None


def resolve_offers(
    declared: ServedFamily, selection: OutputSelection, *, connection_name: str
) -> ResolvedOffers:
    """The offers that answer ``selection``, or the refusal naming the axis that does not.

    Pure: ``declared`` is what the connection's family declares, read without
    building anything, so every refusal here arrives before a model is loaded.
    The task is judged first, then the prompt, then the shapes. Among prompt
    kinds that answer, one whose offers produce a selected shape is preferred.

    Raises:
        UnsupportedTask: the task is not one a model may be asked for, this
            model has no offer for it, or ``single_label`` is asked of offers
            that do not only classify.
        UnsupportedPrompt: the prompt kind cannot be derived from a schema, or no
            offer answers the task with a prompt a schema can be turned into.
        GeometryNotProduced: the selection names a shape the chosen offers do not
            produce, or no shape at all.
    """
    task = selection.task
    if task in RASTER_TASKS:
        raise UnsupportedTask(
            f"{task.value} is answered with a depth map attached to each image, never with "
            "annotations, so a pre-label run does not ask for it"
        )
    labelling = tuple(offer for offer in declared.offers if offer.task not in RASTER_TASKS)
    if not labelling:
        raise UnsupportedTask(
            f"connection {connection_name!r} runs a model that answers only "
            f"{', '.join(sorted({offer.task.value for offer in declared.offers}))}, which is "
            "attached as a depth map and never pre-labeled as annotations"
        )
    declared = ServedFamily(offers=labelling)
    if selection.prompt is not None and selection.prompt not in (
        *SCHEMA_PROMPTS,
        RECOGNITION_PROMPT,
    ):
        hint = (
            "a visual prompt is asked with a class's reviewed examples, one image at a time"
            if selection.prompt is ModelCapability.VISUAL_PROMPT
            else "a point prompt is answered one click at a time by suggest"
        )
        raise UnsupportedPrompt(
            f"a schema-prompted run asks with text_detect, class_list or unprompted, not "
            f"{selection.prompt.value}; {hint}"
        )
    if task is not None:
        if task not in TASK_GEOMETRIES:
            raise UnsupportedTask(f"{task.value!r} is not a task a model may be asked for")
        if not compatible_offers(declared, CompatibilityQuestion(task=task)):
            answered = ", ".join(sorted({offer.task.value for offer in declared.offers}))
            raise UnsupportedTask(
                f"connection {connection_name!r} runs a model that does not answer "
                f"{task.value}; it answers {answered}"
            )
    if task is Task.TEXT_RECOGNIZE:
        if selection.prompt not in (None, RECOGNITION_PROMPT):
            raise UnsupportedPrompt(
                f"text_recognize is asked with the text_recognize prompt, not "
                f"{selection.prompt.value if selection.prompt else 'nothing'}; text_detect "
                "only finds regions and reads no string"
            )
        kinds: tuple[ModelCapability, ...] = (RECOGNITION_PROMPT,)
    elif selection.prompt is not None:
        kinds = (selection.prompt,)
    else:
        kinds = SCHEMA_PROMPTS
    answering = [
        (kind, offers)
        for kind in kinds
        if (offers := compatible_offers(declared, CompatibilityQuestion(task=task, prompt=kind)))
    ]
    if not answering:
        if task is Task.POSE or (
            task is None
            and declared.offers
            and all(offer.task is Task.POSE for offer in declared.offers)
        ):
            raise UnsupportedPrompt(pose_needs_a_detector_message(connection_name))
        if task is None and selection.prompt is None:
            raise UnsupportedPrompt(unsupported_prompt_message(connection_name))
        asked = selection.prompt.value if selection.prompt is not None else "a schema"
        raise UnsupportedPrompt(
            f"connection {connection_name!r} runs a model that cannot be asked with {asked}"
            f"{'' if task is None else f' for {task.value}'}; {_prompts_by_task(declared, task)}"
        )
    wanted = selection.geometries
    kind, offers = next(
        (pair for pair in answering if wanted is None or shapes_of(pair[1]) & wanted),
        answering[0],
    )
    produces = effective_produces(shapes_of(offers), wanted)
    resolved = ResolvedOffers(
        prompt=kind,
        offers=tuple(offer for offer in offers if offer.produces & produces),
        produces=produces,
    )
    if selection.label_policy is LabelPolicy.SINGLE_LABEL and set(resolved.tasks) != {
        Task.CLASSIFY
    }:
        raise UnsupportedTask(
            f"single_label asks for at most one whole-image tag per image, and connection "
            f"{connection_name!r} is asked here for {', '.join(t.value for t in resolved.tasks)}; "
            "ask a model for classify only, or leave label_policy at multi_label"
        )
    return resolved


def _prompts_by_task(declared: ServedFamily, task: Task | None) -> str:
    """What the model is asked with, never pairing a prompt with a task it does not serve."""
    by_task: dict[Task, set[str]] = {}
    for offer in declared.offers:
        if task is None or offer.task is task:
            by_task.setdefault(offer.task, set()).add(offer.prompt.value)
    if task is not None:
        return f"it is asked for {task.value} with {', '.join(sorted(by_task[task]))}"
    return "it is asked " + "; ".join(
        f"for {one.value} with {', '.join(sorted(prompts))}"
        for one, prompts in sorted(by_task.items(), key=lambda item: item[0].value)
    )


def named_task(value: str | None) -> Task | None:
    """A caller's task, as spelled on a surface, or the refusal naming it.

    Raises:
        UnsupportedTask: no such task.
    """
    if value is None:
        return None
    try:
        return Task(value)
    except ValueError:
        known = ", ".join(task.value for task in TASK_GEOMETRIES)
        raise UnsupportedTask(f"{value!r} is not a task; ask for one of {known}") from None


def named_prompt(value: str | None) -> ModelCapability | None:
    """A caller's prompt kind, as spelled on a surface, or the refusal naming it.

    Raises:
        UnsupportedPrompt: no such prompt kind.
    """
    if value is None:
        return None
    try:
        return ModelCapability(value)
    except ValueError:
        known = ", ".join(kind.value for kind in SCHEMA_PROMPTS)
        raise UnsupportedPrompt(
            f"{value!r} is not a prompt kind; ask with one of {known}"
        ) from None


def prompt_for(kind: ModelCapability, asked: tuple[str, ...]) -> Prompt:
    """The request prompt a schema-prompted run sends: the asked classes, as ``kind`` says."""
    if kind is ModelCapability.CLASS_LIST:
        return ClassListPrompt(classes=asked)
    if kind in (ModelCapability.UNPROMPTED, RECOGNITION_PROMPT):
        return NoPrompt()
    return TextPrompt(phrases=asked)


def served_for(
    workspace: WorkspaceService, connection_id: UUID, *, pool: ProviderPool | None = None
) -> ServedFamily:
    """The connection's model narrowed to what it answers words with, refused if nothing.

    The one read a caller that must know the shapes before it runs anything
    makes — the plan, and the project-wide launch deciding which batches it can
    fan out over. Resolved, never built.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedPrompt: that connection's model answers places, not words.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    declared = (resident() if pool is None else pool).served(
        connection, workspace_root=workspace.root
    )
    words = compatible_offers(declared, WORDS)
    if not words:
        raise UnsupportedPrompt(
            unsupported_prompt_message(connection.name, (ModelCapability.TEXT_DETECT,))
        )
    return ServedFamily(offers=words)


def resolved_for(
    workspace: WorkspaceService,
    connection_id: UUID,
    selection: OutputSelection,
    *,
    pool: ProviderPool | None = None,
) -> ResolvedOffers:
    """What the connection's model is asked and writes for ``selection``. Resolved, never built.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedTask: the model has no offer for the selected task.
        UnsupportedPrompt: no offer answers with a prompt a schema can be turned into.
        GeometryNotProduced: the selection names a shape the offers do not produce.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    declared = (resident() if pool is None else pool).served(
        connection, workspace_root=workspace.root
    )
    return resolve_offers(declared, selection, connection_name=connection.name)


def _require_asked(plan: PreLabelPlan) -> None:
    if plan.asked:
        return
    message = no_detectable_class_message(plan.schema_version, plan.produces)
    collided = [one for one in plan.excluded if one.conflicts_with]
    if collided:
        names = ", ".join(repr(one.name) for one in collided)
        message += f"; the names {names} read as the same prompt word, so rename them apart"
    raise SchemaHasNoDetectableClass(message)


def plan_for(
    schema: AnnotationSchema,
    offers: ResolvedOffers,
    per_class: Mapping[str, frozenset[GeometryType]] | None = None,
    classes: Collection[str] | None = None,
) -> PreLabelPlan:
    """The plan a run over ``schema`` asks ``offers`` with — the one derivation plan and run share.

    ``classes`` asks only the classes it names. The rest are in neither ``asked`` nor
    ``excluded``, which holds only classes the model could not be asked for.

    Raises:
        LabelClassNotInSchema: ``classes`` names a class the schema does not declare.
        GeometryNotProduced: ``per_class`` names a class or a shape it cannot hold, or a
            class ``classes`` leaves out.
        SchemaHasNoDetectableClass: no class is left to ask.
    """
    chosen = per_class_selection(schema, offers.produces, per_class)
    if classes is not None:
        declared = {label_class.name for label_class in schema.classes}
        for name in classes:
            if name not in declared:
                raise LabelClassNotInSchema(
                    f"schema version {schema.version} declares no class {name!r}; ask only "
                    "for classes it declares"
                )
        for name in per_class or ():
            if name not in classes:
                raise GeometryNotProduced(
                    f"shapes are chosen for class {name!r}, which is not among the classes "
                    "asked for; ask for it too, or leave its shapes out"
                )
        schema = schema.model_copy(
            update={"classes": tuple(one for one in schema.classes if one.name in classes)}
        )
    plan = prompt_plan(
        schema, offers.produces, prompt=offers.prompt, tasks=offers.tasks, per_class=chosen
    )
    if classes is not None and not plan.asked:
        reasons = "; ".join(
            f"{one.name!r}: {', '.join(reason.value for reason in one.reasons)}"
            for one in plan.excluded
        )
        raise SchemaHasNoDetectableClass(
            f"this run writes {shapes_prose(offers.produces)} and can ask for none of the "
            f"classes named ({reasons or 'none were'}); name others, or leave classes out to "
            "ask every class it can"
        )
    _require_asked(plan)
    return plan


def planned(
    workspace: WorkspaceService,
    *,
    batch_id: UUID,
    connection_id: UUID,
    geometries: frozenset[GeometryType] | None = None,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    pool: ProviderPool | None = None,
) -> PreLabelPlan:
    """The plan a run of that connection over that batch would prompt with, without running it.

    A read: it writes nothing, queues nothing, pins nothing and loads no model.
    It is answered for a batch that is ``draft``, ``approved`` or
    ``in_annotation`` — wider than a run, which needs ``in_annotation``. A draft
    has no pin, so its plan is derived from the project's active schema and
    carries ``schema_pinned`` ``False``: provisional, not a promise about the
    version approval will pin or the assets the batch will hold.

    The batch and its schema are read before the connection, so a refusal about
    the batch never waits on a connection's setup. The connection is then
    resolved through the pool's ``served`` — the same admission a run passes,
    which needs the connection set up (a local one's weights downloaded) but
    builds nothing. A plan is not proof a run will succeed.

    ``geometries`` narrows the plan to those of the model's shapes, exactly as
    it narrows the run; ``None`` is every shape the model produces. ``task`` and
    ``prompt`` choose among the model's offers as :func:`resolve_offers` does;
    ``None`` asks what a run always asked.

    Raises:
        BatchNotFound: no such batch in this workspace.
        BatchNotInAnnotation: the batch is ``completed``, so no run could enter it.
        SchemaNotFound: a draft's project has no schema yet.
        WorkspaceCorrupt: an approved or open batch pinned no schema version — a
            broken invariant, since approval is what pins one.
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedTask: the model has no offer for ``task``.
        UnsupportedPrompt: that connection's model answers places, not words.
        GeometryNotProduced: ``geometries`` names a shape the model does not
            produce, or no shape at all.
        SchemaHasNoDetectableClass: the schema holds no class a shape this
            model produces could be written as.
    """
    batch = BatchService(workspace).require_plannable(batch_id)
    schema = _plannable_schema(workspace, batch)
    offers = resolved_for(
        workspace,
        connection_id,
        OutputSelection(task=task, prompt=prompt, geometries=geometries),
        pool=pool,
    )
    _require_asked(prompt_plan(schema, offers.produces, tasks=offers.tasks))
    plan = plan_for(schema, offers)
    if batch.state is BatchState.DRAFT:
        return replace(plan, schema_pinned=False)
    return plan


@dataclass(frozen=True, slots=True)
class PreLabelParameters:
    """What a caller asks a run for, as asked: the execution parameters of one launch.

    ``minimum_confidence`` ``None`` is resolved against the offers by
    :func:`prepare_connection`; everything else is carried as given.
    ``class_minimum_confidence`` maps a schema class name to the floor that
    replaces the run-wide one for that class alone; a class it omits keeps the
    run-wide floor, and an empty map is ``None``. ``asset_range`` narrows the run
    to a window of the job's assets; ``None`` is the whole job.
    """

    connection_id: UUID
    minimum_confidence: float | None = None
    replace_model_labels: bool = False
    geometries: frozenset[GeometryType] | None = None
    task: Task | None = None
    prompt: ModelCapability | None = None
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL
    class_minimum_confidence: Mapping[str, float] | None = None
    asset_range: PreLabelRange | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "class_minimum_confidence", checked_class_floors(self.class_minimum_confidence)
        )

    @property
    def selection(self) -> OutputSelection:
        return OutputSelection(
            task=self.task,
            prompt=self.prompt,
            geometries=self.geometries,
            label_policy=self.label_policy,
        )


@dataclass(frozen=True, slots=True)
class PreparedConnection:
    """A connection whose model can be asked what a launch asks, and the floor it applies.

    ``declared`` is what its family declares, kept so another selection can be
    resolved against the same model without asking the pool again.
    """

    connection: InferenceConnection
    offers: ResolvedOffers
    minimum_confidence: float
    declared: ServedFamily | None = None


@dataclass(frozen=True, slots=True)
class PreLabelTarget:
    """One job a launch will run over, with the schema and plan its batch pins.

    ``index`` is the job's place among its batch's open jobs.
    """

    batch: Batch
    job: AnnotationJob
    index: int
    schema: AnnotationSchema
    plan: PreLabelPlan


def pool_of(pool: ProviderPool | None) -> ProviderPool:
    """``pool``, or the process's resident one, looked up when asked rather than at import."""
    return resident() if pool is None else pool


def prepare_connection(
    workspace: WorkspaceService,
    parameters: PreLabelParameters,
    *,
    pool: ProviderPool | None = None,
) -> PreparedConnection:
    """The connection and the offers it answers ``parameters`` with. Resolved, never built.

    The pool's ``served`` is the gate every run passes: it refuses a connection
    that is not set up, a runtime that is missing, unsupported or under
    advisory, a device that is not here and damaged weights, and loads nothing.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: its weights are not here, or its endpoint
            has not been asked what it answers.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        LocalInferenceUnavailable: a local connection on a machine without the
            optional runtime.
        InferenceDeviceUnavailable: a local connection whose device is not here.
        UnsupportedTask: the model has no offer for the task, or ``single_label``
            is asked of offers that do not only classify.
        UnsupportedPrompt: no offer answers with a prompt a schema can be turned into.
        GeometryNotProduced: the selection names a shape the model does not produce.
    """
    connection = InferenceConnectionService(workspace).get(parameters.connection_id)
    declared = pool_of(pool).served(connection, workspace_root=workspace.root)
    offers = resolve_offers(declared, parameters.selection, connection_name=connection.name)
    return PreparedConnection(
        connection,
        offers,
        minimum_confidence_for(parameters.minimum_confidence, offers.tasks),
        declared,
    )


def target_for(
    workspace: WorkspaceService,
    prepared: PreparedConnection,
    job_id: UUID,
    *,
    index: int = 0,
    class_minimum_confidence: Mapping[str, float] | None = None,
) -> PreLabelTarget:
    """The job, if a run of ``prepared`` may enter it now, with its schema and plan.

    Raises:
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation.
        JobFinished: the job is completed.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: the pinned schema holds no class a shape
            this model produces could be written as.
        LabelClassNotInSchema, InvalidConfidenceFloor: ``class_minimum_confidence``
            names a class the schema lacks or this run does not write.
    """
    job, batch = JobService(workspace).require_pre_labelable(job_id)
    schema = require_detectable_schema(
        workspace, batch, prepared.offers.produces, prepared.offers.tasks
    )
    plan = plan_for(schema, prepared.offers)
    require_class_floors(schema, plan, class_minimum_confidence)
    return PreLabelTarget(batch, job, index, schema, plan)


def fingerprint_of(
    workspace: WorkspaceService,
    prepared: PreparedConnection,
    parameters: PreLabelParameters,
    schema: AnnotationSchema,
    job: AnnotationJob,
) -> PreLabelFingerprint:
    """What a run of ``job`` under ``parameters`` is made against, read now.

    Raises:
        InvalidPreLabelRange: the range starts past the job's last position.
    """
    window = assets_in_range(tuple(job.progress), parameters.asset_range)
    with workspace.unit_of_work() as uow:
        contents = []
        for asset_id in window:
            asset = uow.assets.get(asset_id)
            contents.append((asset_id, "" if asset is None else asset.content_hash))
    connection = prepared.connection
    return PreLabelFingerprint(
        schema_version=schema.version,
        connection_id=connection.id,
        model_id=connection.model_id,
        model_revision=connection.model_revision,
        minimum_confidence=prepared.minimum_confidence,
        class_minimum_confidence=(
            None
            if parameters.class_minimum_confidence is None
            else dict(sorted(parameters.class_minimum_confidence.items()))
        ),
        tasks=prepared.offers.tasks,
        prompt=prepared.offers.prompt,
        geometries=tuple(sorted(prepared.offers.produces)),
        label_policy=parameters.label_policy,
        replace_model_labels=parameters.replace_model_labels,
        asset_range=parameters.asset_range,
        assets=window_digest(contents),
    )


def require_fresh_inputs(
    workspace: WorkspaceService,
    job_id: UUID,
    fingerprint: PreLabelFingerprint,
    *,
    replace_model_labels: bool,
) -> None:
    """Refuse a run that would resume this job's interrupted run under other inputs.

    A replacing run is exempt: it supersedes the unreviewed labels the
    interrupted run left, so nothing of two runs' answers is mixed, and what a
    person judged stays untouched either way. The flag is part of the
    fingerprint, so an interrupted replacing run is resumed only by another.

    Raises:
        PreLabelInputsStale: the job's latest run that recorded its inputs did
            not succeed, and recorded others than ``fingerprint``.
    """
    if replace_model_labels:
        return
    interrupted = JobService(workspace).interrupted_pre_label_run(job_id)
    if interrupted is None:
        return
    run_id, recorded = interrupted
    differing = recorded.differences(fingerprint)
    if not differing:
        return
    there, here = recorded.to_json(), fingerprint.to_json()
    details = "; ".join(
        "the assets in its range, or their content, changed"
        if key == "assets"
        else f"{key} {there[key]!r} there, {here[key]!r} here"
        for key in differing
    )
    raise PreLabelInputsStale(
        f"job {job_id}'s pre-label run {run_id} stopped part-way, and this run is not "
        f"made against what it was ({details}); ask as that run was asked to resume it, "
        "or ask with replace_model_labels to supersede its unreviewed labels"
    )


def require_resumable(
    workspace: WorkspaceService,
    prepared: PreparedConnection,
    parameters: PreLabelParameters,
    target: PreLabelTarget,
) -> PreLabelFingerprint:
    """``target``'s inputs, once a run of them may resume whatever its job left part-way.

    Raises:
        InvalidPreLabelRange: as :func:`fingerprint_of`.
        PreLabelInputsStale: as :func:`require_fresh_inputs`.
    """
    fingerprint = fingerprint_of(workspace, prepared, parameters, target.schema, target.job)
    require_fresh_inputs(
        workspace,
        target.job.id,
        fingerprint,
        replace_model_labels=parameters.replace_model_labels,
    )
    return fingerprint


def pre_label(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    minimum_confidence: float | None = None,
    replace_model_labels: bool = False,
    geometries: frozenset[GeometryType] | None = None,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    asset_range: PreLabelRange | None = None,
    on_plan: Callable[[PreLabelPlan], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    pool: ProviderPool | None = None,
    fence: RunFence | None = None,
) -> PreLabelOutcome:
    """Ask a model about every untouched asset in a job, and enter what it finds.

    The order of the lookups is the order of the refusals a caller most needs:
    the connection first, because "this build cannot run that kind" is an answer
    about a setup somebody is part-way through, then the job's own state and its
    batch's, then the schema, because a batch with nowhere to write what the
    model produces is refused before a single image is read.

    An asset untouched when the run started but worked by somebody before the
    run reaches it is passed over, not fatal — the batch is open for
    annotation, so that is the normal case rather than a race. The run keeps
    going and ``PreLabelOutcome.assets_skipped`` says how many.

    A region that could not be written as the class it named is passed over
    the same way — a label naming no phrase asked for, or a shape the class does
    not admit or the model never declared. A text-prompted detector answers
    with decoded text, not a choice from the phrase list, and a merged answer
    is discarded rather than guessed onto either half; a model declaring two
    shapes may answer in the one its class does not take.
    ``PreLabelOutcome.regions_discarded`` says how many.

    A region whose mapped geometry has no overlap with a measured asset is also
    passed over before the atomic write. ``PreLabelOutcome.regions_out_of_bounds``
    says how many; unmeasured assets remain eligible.

    ``replace_model_labels`` widens the run from untouched frames to every frame
    still ``pre_labeled`` — labels a model wrote and nobody has judged — and
    supersedes those labels with this run's answer, one frame per transaction.
    A frame anyone edited, confirmed or skipped in this batch is never touched,
    flagged or not, and neither is one in the dataset or confirmed in another
    batch (``PreLabelOutcome.assets_protected``). Even on a run that does not
    replace, so is a bare frame confirmed in another batch that is still open, or
    completed while the frame is not in the dataset. A frame the model now finds
    nothing on loses its stale labels and reads untouched again;
    ``PreLabelOutcome.annotations_replaced`` says how many labels went.

    ``geometries`` narrows what the run writes to those of the shapes the model
    declares: a region in any other shape is discarded and counted, and a class
    is asked for only when it admits one of the selected shapes. ``None`` is
    every shape the model produces. The selection is per run, not per class —
    a model answering both a box and a polygon for one region writes both
    unless one is left out here.

    ``task`` and ``prompt`` choose among the model's offers, as for
    :func:`planned`, and are judged against the family's declaration before a
    runner is built, so a question the model cannot answer loads nothing. The
    plan this run asks under is :func:`plan_for` over the same resolution
    :func:`planned` reads, so the two cannot differ.

    ``minimum_confidence`` ``None`` is :func:`minimum_confidence_for` the
    resolved offers' tasks. ``label_policy`` ``single_label`` writes at most one
    whole-image tag per frame and is refused unless every resolved offer
    classifies. A model that ignores either is held to it here.

    ``class_minimum_confidence`` gives named schema classes a floor of their own,
    replacing ``minimum_confidence`` for that class alone. Every floor is a cut on
    an uncalibrated model score, not a probability, and a score equal to its floor
    is kept. Nothing is accepted by it: what clears a floor lands ``pre_labeled``
    for review, and each label's provenance records the floor it cleared. A name
    the pinned schema lacks, or a class this run does not write, is refused before
    any model loads.

    ``on_plan`` is handed the prompt and the classes left out of it, once, after
    every refusal has passed and before the first forward pass — what a surface
    needs to say which classes a run will and will not ask for.

    ``asset_range`` narrows the run to that window of the job's assets, in the
    job's order; inside it the entry rule is unchanged.

    ``fence`` is the queue row this run executes under, as for
    :func:`execute_pre_label`.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedTask: the model has no offer for ``task``, or ``single_label``
            is asked of offers that do not only classify.
        UnsupportedPrompt: that connection's model answers places, not words.
        GeometryNotProduced: ``geometries`` names a shape the model does not
            produce, or no shape at all.
        JobNotFound: no such job in this workspace.
        BatchNotInAnnotation: the job's batch is not open for annotation, so a
            model cannot pre-label it.
        JobFinished: the job is completed.
        WorkspaceCorrupt: the batch is open but pinned no schema version — a
            broken invariant, since approval is what pins one.
        SchemaHasNoDetectableClass: the pinned schema holds no class a shape
            this model produces could be written as.
        PreLabelRunSuperseded: ``fence``'s row was settled under this run.
        InvalidConfidenceFloor: a per-class floor is not a finite score in [0, 1],
            or names a class this run does not write.
        LabelClassNotInSchema: a per-class floor names a class the schema lacks.
        InvalidPreLabelRange: ``asset_range`` starts past the job's last position.
        PreLabelInputsStale: the job's last run stopped part-way under other inputs.
    """
    parameters = PreLabelParameters(
        connection_id=connection_id,
        minimum_confidence=minimum_confidence,
        replace_model_labels=replace_model_labels,
        geometries=geometries,
        task=task,
        prompt=prompt,
        label_policy=label_policy,
        class_minimum_confidence=class_minimum_confidence,
        asset_range=asset_range,
    )
    prepared = prepare_connection(workspace, parameters, pool=pool)
    target = target_for(
        workspace,
        prepared,
        job_id,
        class_minimum_confidence=parameters.class_minimum_confidence,
    )
    if on_plan is not None:
        on_plan(target.plan)
    return execute_pre_label(
        workspace,
        parameters,
        prepared,
        target,
        on_progress=on_progress,
        should_stop=should_stop,
        pool=pool,
        fence=fence,
    )


def execute_pre_label(
    workspace: WorkspaceService,
    parameters: PreLabelParameters,
    prepared: PreparedConnection,
    target: PreLabelTarget,
    *,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    pool: ProviderPool | None = None,
    fence: RunFence | None = None,
) -> PreLabelOutcome:
    """Run an already prepared target: build the runner, then enter what it finds.

    The job and its batch are read again here, so a job finished or a batch
    closed between the preparation and this run is refused before a forward pass.

    ``fence`` is the row this run executes under. Every frame's write checks it
    first, so once the row is settled under the run — abandoned, say — the run
    stops at its next write with nothing more written. Before the first forward
    pass the run's inputs are recorded on that row, so a run that stops or dies
    part-way leaves what it was made against for the run that resumes it.

    Raises:
        InferenceConnectionNotRunnable: nothing here runs that kind.
        UnsupportedPrompt: the built runner answers places, not words.
        JobNotFound, BatchNotInAnnotation, JobFinished: as :func:`target_for`.
        InvalidPreLabelRange, PreLabelInputsStale: as :func:`require_resumable`.
        PreLabelRunSuperseded: ``fence``'s row was settled under this run.
    """
    connection = prepared.connection
    offers = prepared.offers
    floor = prepared.minimum_confidence
    class_floors = parameters.class_minimum_confidence or {}
    request_floor = lowest_floor(floor, class_floors)
    plan = target.plan
    schema = target.schema
    task = parameters.task
    geometries = parameters.geometries
    label_policy = parameters.label_policy
    replace_model_labels = parameters.replace_model_labels
    runner = pool_of(pool).get(connection, workspace_root=workspace.root)
    recognizing = plan.prompt is RECOGNITION_PROMPT
    if recognizing:
        if not isinstance(runner, TextRecognizer):
            raise UnsupportedTask(
                f"connection {connection.name!r} declares text_recognize but its driver built "
                "no text recognizer for it"
            )
    elif not isinstance(runner, ModelProvider):
        # Refused here rather than inside the adapter, because the adapter it
        # would reach has no `predict` to refuse from. The split between the two
        # ports is what makes this checkable before anything loads.
        raise UnsupportedPrompt(unsupported_prompt_message(connection.name))
    job, batch = JobService(workspace).require_pre_labelable(target.job.id)
    asked = prompt_for(plan.prompt, plan.asked)
    classes = class_by_answer({phrase: phrase for phrase in plan.asked})
    admits = {one.name: one.geometries for one in plan.class_geometries}
    slots = keypoint_slots(schema)
    text_classes = {one.name: one.text for one in schema.classes if one.text is not None}
    string_required = frozenset(
        one.name
        for one in schema.classes
        if one.text is not None
        and any(a.name == one.text.transcription and a.required for a in one.attributes)
    )
    runtime = connection.recorded_runtime

    def floor_of(label_class: str | None) -> float:
        return floor_for(label_class, floor, class_floors)

    def admitted(annotations: list[Annotation]) -> list[Annotation]:
        return [
            one.model_copy(
                update={
                    "inference": None
                    if one.inference is None
                    else one.inference.model_copy(
                        update={"minimum_confidence": floor_of(one.label_class)}
                    )
                }
            )
            for one in annotations
            if one.confidence is None or one.confidence >= floor_of(one.label_class)
        ]

    def inference_of(shape: GeometryType) -> InferenceProvenance:
        return InferenceProvenance(
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            task=offers.task_of(shape),
            prompt=plan.prompt,
            runtime=runtime,
        )

    fingerprint = require_resumable(
        workspace, prepared, parameters, replace(target, job=job, batch=batch)
    )
    if fence is not None:
        workspace.job_queue.record_result(
            fence.job_id,
            {PRE_LABEL_FINGERPRINT_KEY: fingerprint.to_json(), PRE_LABEL_WRITES_KEY: False},
            worker=fence.worker,
        )
    targets, protected = _targets(
        workspace,
        job,
        batch_id=batch.id,
        project_id=batch.project_id,
        replace_model_labels=replace_model_labels,
        within=frozenset(assets_in_range(tuple(job.progress), parameters.asset_range)),
    )
    total = len(targets)
    annotations_service = AnnotationService(workspace)
    ingest = IngestService(workspace)

    considered = labeled = written = skipped = discarded = out_of_bounds = replaced = 0
    stopped_early = False
    model_ref: str | None = None
    tally = StatisticsTally()
    for asset_id, replacing in targets:
        # Between assets: the last asset is committed and the next has not been
        # touched.
        if should_stop is not None and should_stop():
            stopped_early = True
            break

        asset = ingest.asset(batch.project_id, asset_id)
        if asset.modality != "image":
            # A detector reads pixels, and a scan has none.
            skipped += 1
            if on_progress is not None:
                on_progress(considered, total)
            continue
        with ingest.open_content(asset) as handle:
            content = handle.read()
        request = PredictionRequest(
            targets=(
                PredictionTarget(
                    asset_id=asset.id, content=content, media_type=media_type_of(asset.format)
                ),
            ),
            prompt=asked,
            minimum_confidence=request_floor,
            task=task,
            geometries=geometries,
            label_policy=LabelPolicy.MULTI_LABEL if class_floors else label_policy,
        )
        considered += 1
        in_bounds: list[Annotation] = []
        proposed: list[Annotation] | None = None
        if isinstance(runner, TextRecognizer) and recognizing:
            heard = next(iter(runner.recognize(request)), None)
            if heard is not None:
                model_ref = heard.model_ref
                proposed, dropped = recognized_annotations(
                    heard.model_copy(
                        update={
                            "texts": tuple(
                                one for one in heard.texts if one.confidence >= request_floor
                            )
                        }
                    ),
                    asset_id=asset_id,
                    schema_version=schema.version,
                    text_classes=text_classes,
                    string_required=string_required,
                    admits=admits,
                    inference_of=inference_of,
                )
                discarded += dropped
        elif isinstance(runner, ModelProvider):
            answer = next(iter(runner.predict(request)), None)
            if answer is not None:
                model_ref = answer.model_ref
                proposed, dropped = _annotations_from(
                    answer.model_copy(
                        update={
                            "regions": held_to_policy(
                                [
                                    one
                                    for one in answer.regions
                                    if one.confidence >= floor_of(classes.get(one.label.casefold()))
                                ],
                                label_policy,
                            )
                        }
                    ),
                    asset_id=asset_id,
                    schema_version=schema.version,
                    class_by_answer=classes,
                    admits=admits,
                    slots=slots,
                    inference_of=inference_of,
                )
                discarded += dropped
        if proposed is not None:
            proposed = admitted(proposed)
            in_bounds = [
                annotation
                for annotation in proposed
                if geometry_intersects_asset(
                    annotation.geometry, width=asset.width, height=asset.height
                )
            ]
            out_of_bounds += len(proposed) - len(in_bounds)
            if any(isinstance(one.geometry, ClassificationGeometry) for one in in_bounds):
                carried = {
                    stored.label_class
                    for stored in annotations_service.for_asset(job.id, asset_id)
                    if isinstance(stored.geometry, ClassificationGeometry)
                    and not (replacing and stored.provenance == "model")
                }
                kept = [
                    one
                    for one in in_bounds
                    if not tag_already_carried(one.geometry, one.label_class, carried, label_policy)
                ]
                if replacing and len(kept) < len(in_bounds):
                    # Somebody tagged this frame since the run began; replacing
                    # would wipe the model's labels for a partial answer.
                    skipped += 1
                    if on_progress is not None:
                        on_progress(considered, total)
                    continue
                discarded += len(in_bounds) - len(kept)
                in_bounds = kept
        if in_bounds or replacing:
            # A replacing frame goes through the door even with nothing to land:
            # the stale labels have to go, and only the door may take them.
            superseded = (
                sum(
                    1
                    for annotation in annotations_service.for_asset(job.id, asset_id)
                    if annotation.provenance == "model"
                )
                if replacing
                else 0
            )
            try:
                annotations_service.enter_unreviewed(
                    job.id, in_bounds, replacing={asset_id} if replacing else (), fence=fence
                )
            except (AssetNotWritable, DuplicateClassificationTag):
                # A tag a person added to this asset in another batch since the
                # run began is the same kind of move: pass over the frame.
                # The batch is `in_annotation`, so somebody working in it
                # while this run is in flight is the normal case, not a
                # race to report as a failure. Passing over an asset that
                # moved underneath is the same decision as never having
                # selected it — the run's own idempotency already makes
                # that call for a second run; this is the first run
                # discovering it needed to make the call too.
                skipped += 1
            else:
                replaced += superseded
                if in_bounds:
                    labeled += 1
                    written += len(in_bounds)
                    tally.add(in_bounds)
        if on_progress is not None:
            on_progress(considered, total)

    return PreLabelOutcome(
        considered,
        labeled,
        written,
        model_ref,
        stopped_early=stopped_early,
        assets_skipped=skipped,
        regions_discarded=discarded,
        regions_out_of_bounds=out_of_bounds,
        annotations_replaced=replaced,
        assets_protected=protected,
        statistics=tally.result(),
        fingerprint=fingerprint,
    )


def outcome_result(
    outcome: PreLabelOutcome, *, job_id: UUID, batch_id: UUID
) -> dict[str, JsonValue]:
    """A run's outcome as the job row's ``result``.

    One spelling for both writers of that row: the dispatcher's handler and
    :func:`pre_label_recorded`. ``PreLabelRun.of`` reads these keys back, so two
    copies would be two places for the reader's keys to drift from.
    """
    result: dict[str, JsonValue] = {
        "annotation_job_id": str(job_id),
        "batch_id": str(batch_id),
        "assets_considered": outcome.assets_considered,
        "assets_labeled": outcome.assets_labeled,
        "annotations_written": outcome.annotations_written,
        "model_ref": outcome.model_ref,
        "stopped_early": outcome.stopped_early,
        "assets_skipped": outcome.assets_skipped,
        "regions_discarded": outcome.regions_discarded,
        "regions_out_of_bounds": outcome.regions_out_of_bounds,
        "annotations_replaced": outcome.annotations_replaced,
        "assets_protected": outcome.assets_protected,
    }
    if outcome.statistics is not None:
        result["statistics"] = outcome.statistics.to_json()
    if outcome.fingerprint is not None:
        result[PRE_LABEL_FINGERPRINT_KEY] = outcome.fingerprint.to_json()
    return result


def outcome_of(result: Mapping[str, JsonValue]) -> PreLabelOutcome | None:
    """The outcome a settled row's ``result`` records; ``None`` when it records none.

    :func:`outcome_result` read back, for a caller reporting a run it joined
    rather than ran. A count a row written before it existed omits reads as 0.
    """
    if "assets_considered" not in result:
        return None

    def count(key: str) -> int:
        value = result.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    model_ref = result.get("model_ref")
    return PreLabelOutcome(
        count("assets_considered"),
        count("assets_labeled"),
        count("annotations_written"),
        model_ref if isinstance(model_ref, str) else None,
        stopped_early=result.get("stopped_early") is True,
        assets_skipped=count("assets_skipped"),
        regions_discarded=count("regions_discarded"),
        regions_out_of_bounds=count("regions_out_of_bounds"),
        annotations_replaced=count("annotations_replaced"),
        assets_protected=count("assets_protected"),
        statistics=PreLabelStatistics.of(result.get("statistics")),
        fingerprint=PreLabelFingerprint.read(result),
    )


def geometry_selection(
    geometries: Iterable[GeometryType] | None,
) -> frozenset[GeometryType] | None:
    """A caller's repeated shape choice as the selection a run takes; unset, every shape."""
    return None if geometries is None else frozenset(geometries)


def _targets(
    workspace: WorkspaceService,
    job: AnnotationJob,
    *,
    batch_id: UUID,
    project_id: UUID,
    replace_model_labels: bool,
    within: frozenset[UUID],
) -> tuple[tuple[tuple[UUID, bool], ...], int]:
    """Every ``(asset, replacing)`` this run will reach, in a stable order, and
    how many frames it passes over as confirmed in another batch.

    Read off the job's own progress rather than off its batch's membership: a
    batch of any size is partitioned into several jobs, and only the one asked
    about is this run's to write into. Only the assets ``within`` the run's
    range are candidates.

    Progress alone does not prove untouched: ``annotated -> skipped ->
    unannotated`` is legal and deletes no labels, so an asset can read
    ``unannotated`` while a person's boxes still sit on it. Checking that it
    also carries no annotations is what makes this filter the same rule
    ``enter_unreviewed`` enforces, so such an asset is passed over silently
    here rather than reaching the run as a refusal.

    A ``pre_labeled`` asset is a target only when the run was asked to replace,
    and is marked so: it goes through the door's replacing path, which is the
    only path that may remove what an earlier run wrote.

    **A replacing target is never in the trunk, nor confirmed in another
    batch**, completed or still open. A batch cut over such an asset opens it
    ``pre_labeled`` — every label on it is a model's, whoever confirmed it — so
    this job's progress cannot tell an unjudged guess from a box a person in
    another batch confirmed. Replacing them would delete that work; such an
    asset is passed over, as ``enter_unreviewed`` would refuse it, and counted
    as protected. Labels this job's own earlier run wrote there stay
    replaceable only if they came after that confirmation
    (:func:`confirmed_elsewhere`).

    A bare frame is passed over and counted by the same function's first-write
    question, the one the door asks.
    """
    candidates = [
        (asset_id, progress is AssetProgress.PRE_LABELED)
        for asset_id, progress in job.progress.items()
        if asset_id in within
        and (
            progress is AssetProgress.UNANNOTATED
            or (replace_model_labels and progress is AssetProgress.PRE_LABELED)
        )
    ]
    with workspace.unit_of_work() as uow:
        dataset = ProjectService(workspace).require_dataset(uow, project_id)
        replacing_ids = [asset_id for asset_id, replacing in candidates if replacing]
        protected = (
            member_asset_ids_of(uow, dataset)
            .intersection(replacing_ids)
            .union(confirmed_elsewhere(uow, job, batch_id, replacing_ids))
        )
        fresh_ids = [
            asset_id
            for asset_id, replacing in candidates
            if not replacing and not uow.annotations.list(asset_id)
        ]
        protected = protected.union(
            confirmed_elsewhere(uow, job, batch_id, fresh_ids, first_write_into=dataset)
        )
        targets = tuple(
            (asset_id, replacing)
            for asset_id, replacing in candidates
            if asset_id not in protected and (replacing or not uow.annotations.list(asset_id))
        )
        return targets, len(protected)


def class_by_answer(phrases: Mapping[str, str]) -> dict[str, str]:
    """The casefolded form of each phrase asked for, to the class it was asked for.

    ``prompt_text`` casefolds every phrase into the prompt, so the answer arrives
    casefolded too; this is the one place both sides are compared, and it maps
    the match back to what a person actually named the class. Keyed by phrase,
    because a run asks each class under its own name while an interactive
    detection may ask one class under a phrase somebody typed.
    """
    return {phrase.casefold(): label_class for phrase, label_class in phrases.items()}


class RegionDrop(OpenVocabulary):
    """Why a region a model answered with cannot be written as any class asked for."""

    #: The label names no phrase that was asked for.
    UNMAPPED_LABEL = "unmapped_label"
    #: The matched class does not admit the region's shape, or the model never declared it,
    #: or a keypoints region's point count is not the class's keypoint spec's.
    INCOMPATIBLE_GEOMETRY = "incompatible_geometry"


def keypoint_slots(schema: AnnotationSchema) -> dict[str, int]:
    """The point count each class with a keypoint spec takes, by class name."""
    return {
        one.name: len(one.keypoints.names) for one in schema.classes if one.keypoints is not None
    }


def mapped_class(
    region: PredictedRegion,
    *,
    classes: Mapping[str, str],
    admits: Mapping[str, frozenset[GeometryType]],
    slots: Mapping[str, int] | None = None,
) -> str | RegionDrop:
    """The class a region is written as, or why it is dropped. Never widened or relabeled.

    ``classes`` is :func:`class_by_answer`'s mapping; ``admits`` is each class's
    geometries narrowed to what the model produces; ``slots`` is
    :func:`keypoint_slots`. A keypoints region is never padded, truncated or
    reordered onto a spec it does not fit: it is dropped, so one malformed pose
    cannot refuse the write of everything else answered beside it.
    """
    label_class = classes.get(region.label.casefold())
    if label_class is None:
        return RegionDrop.UNMAPPED_LABEL
    if region.geometry.type not in admits.get(label_class, frozenset()):
        return RegionDrop.INCOMPATIBLE_GEOMETRY
    expected = (slots or {}).get(label_class)
    if (
        expected is not None
        and isinstance(region.geometry, KeypointsGeometry)
        and len(region.geometry.points) != expected
    ):
        return RegionDrop.INCOMPATIBLE_GEOMETRY
    return label_class


def recognized_annotations(
    answer: AssetRecognition,
    *,
    asset_id: UUID,
    schema_version: int,
    text_classes: Mapping[str, TextSpec],
    string_required: frozenset[str] = frozenset(),
    admits: Mapping[str, frozenset[GeometryType]],
    inference_of: Callable[[GeometryType], InferenceProvenance],
) -> tuple[list[Annotation], int]:
    """Texts a recognizer read, written as regions of the one text class that admits their shape.

    The transcription lands in the class's designated transcription attribute, and
    the legibility attribute is false for a text the model reports unreadable, which
    carries no transcription, unless its class requires one and an empty string is
    written: what a model guessed at an unreadable region is not a reading. A
    text is discarded, and counted, when no class asked admits its shape or more
    than one does (which class it belongs to is not the model's to say), and when
    it is unreadable and its class designates no legibility attribute to say so.
    A text below the floor never reaches here: it is dropped like any other
    answer under it.
    """
    annotations = []
    discarded = 0
    for read in answer.texts:
        owners = [name for name in text_classes if read.geometry.type in admits.get(name, ())]
        if len(owners) != 1:
            discarded += 1
            continue
        spec = text_classes[owners[0]]
        attributes: dict[str, AttributeValue] = {}
        if read.legible:
            attributes[spec.transcription] = read.text
        elif owners[0] in string_required:
            attributes[spec.transcription] = ""
        if spec.legibility is not None:
            attributes[spec.legibility] = read.legible
        elif not read.legible:
            discarded += 1
            continue
        annotations.append(
            Annotation(
                asset_id=asset_id,
                label_class=owners[0],
                schema_version=schema_version,
                geometry=read.geometry,
                attributes=attributes,
                provenance="model",
                model_ref=answer.model_ref,
                confidence=read.confidence,
                inference=inference_of(read.geometry.type),
            )
        )
    return annotations, discarded


def _annotations_from(
    answer: AssetPrediction,
    *,
    asset_id: UUID,
    schema_version: int,
    class_by_answer: Mapping[str, str],
    admits: Mapping[str, frozenset[GeometryType]],
    slots: Mapping[str, int],
    inference_of: Callable[[GeometryType], InferenceProvenance],
) -> tuple[list[Annotation], int]:
    """Regions mapped onto a class that was asked for, and how many could not be.

    A region's label is text a detector decoded from spans over the prompt
    string, not a choice from the phrases asked for — so a span crossing a
    phrase boundary answers with text that names no class. Matching is
    case-insensitive, against the same casefolding the prompt applied, and a
    match is written under the schema's spelling rather than the model's. A
    label matching nothing is dropped here, before an annotation is built:
    writing it under either half of a merged answer would be inventing an
    attribution nobody can check.

    A region whose shape the matched class does not admit, or the model never
    declared, is dropped the same way. A model declaring both a box and a
    polygon may answer either for a class that takes only one, and a model
    that declares only one shape has nowhere to land a region of the other,
    even for a class that would otherwise admit it.

    ``schema_version`` is supplied because ``Annotation`` requires one; the
    service stamps the pinned value over it, which is what keeps a caller from
    claiming a version it does not get to choose.
    """
    annotations = []
    discarded = 0
    for region in answer.regions:
        label_class = mapped_class(region, classes=class_by_answer, admits=admits, slots=slots)
        if isinstance(label_class, RegionDrop):
            discarded += 1
            continue
        annotations.append(
            Annotation(
                asset_id=asset_id,
                label_class=label_class,
                schema_version=schema_version,
                geometry=region.geometry,
                provenance="model",
                model_ref=answer.model_ref,
                confidence=region.confidence,
                inference=inference_of(region.geometry.type),
            )
        )
    return annotations, discarded
