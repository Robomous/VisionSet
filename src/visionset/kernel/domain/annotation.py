# usage: from visionset.kernel.domain import Annotation
from __future__ import annotations

import math
import re
from collections.abc import Sequence
from enum import StrEnum
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.offers import ModelCapability, ServedCapability
from visionset.kernel.domain.schema import AttributeValue
from visionset.kernel.errors import InvalidAnnotation

if TYPE_CHECKING:
    from visionset.kernel.domain.inference import InferenceConnection

Provenance = Literal["human", "model", "import"]

#: The ``InferenceProvenance.runtime`` of a model a client says it ran in its own
#: browser. Reserved: no inference driver may take it as its id.
BROWSER_RUNTIME = "browser"


class ComponentRole(StrEnum):
    """What one model of a composite pipeline contributed to a label."""

    DETECTOR = "detector"
    SEGMENTER = "segmenter"
    POSE_ESTIMATOR = "pose_estimator"


ParameterValue = bool | int | float | str

_PARAMETER_KEY = re.compile(r"[a-z][a-z0-9_]{0,39}")
_PARAMETER_TEXT = re.compile(r"[A-Za-z0-9._-]{1,32}")
_FORBIDDEN_KEY_PARTS = (
    "prompt",
    "phrase",
    "text",
    "query",
    "token",
    "secret",
    "credential",
    "password",
    "authorization",
    "api_key",
    "secret_key",
    "private_key",
    "access_key",
)
MAX_COMPONENT_PARAMETERS = 16


def _whole_floats_as_ints(value: dict[str, ParameterValue]) -> dict[str, ParameterValue]:
    return {
        key: int(item)
        if isinstance(item, float) and math.isfinite(item) and item.is_integer()
        else item
        for key, item in value.items()
    }


def _require_replayable(parameters: dict[str, ParameterValue]) -> None:
    if len(parameters) > MAX_COMPONENT_PARAMETERS:
        raise ValueError(f"at most {MAX_COMPONENT_PARAMETERS} parameters are recorded")
    for key, value in parameters.items():
        if not _PARAMETER_KEY.fullmatch(key) or any(p in key for p in _FORBIDDEN_KEY_PARTS):
            raise ValueError(f"parameter {key!r} is not a recordable name")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"parameter {key!r} is not a finite number")
        if isinstance(value, str) and not _PARAMETER_TEXT.fullmatch(value):
            raise ValueError(f"parameter {key!r} must be a short token, not free text")


class InferenceComponent(BaseModel):
    """One stage of a composite pipeline, recorded as a value like ``InferenceProvenance``.

    ``parameters`` hold only what changes the answer and can be replayed: a
    threshold, a limit, a precision. Never a prompt's contents, a credential or
    free text; the keys and values are checked for it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    role: ComponentRole
    model_id: str = Field(min_length=1)
    model_revision: str = Field(min_length=1)
    task: Task | None = None
    prompt: ModelCapability | None = None
    runtime: str | None = None
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)

    @field_validator("parameters", mode="after")
    @classmethod
    def _whole_floats_are_ints(cls, value: dict[str, ParameterValue]) -> dict[str, ParameterValue]:
        return _whole_floats_as_ints(value)

    @model_validator(mode="after")
    def _parameters_are_replayable(self) -> InferenceComponent:
        _require_replayable(self.parameters)
        return self


class InferenceProvenance(BaseModel):
    """How a model produced a label: which checkpoint, asked for what, how, and run by what.

    A value, not a reference: the connection that ran the model may be renamed,
    re-pointed or deleted afterwards, and none of that rewrites how an existing
    label was made. ``None`` on any optional field means it was not recorded,
    never "none". The prompt's *contents* (the phrases, the points) are not
    part of it; only the kind of prompt is.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The connection's configured checkpoint and its exact revision when it answered.
    model_id: str = Field(min_length=1)
    model_revision: str = Field(min_length=1)
    #: The task whose offer produced the region, or ``None`` when the model's
    #: offers could not attribute its shape to exactly one task.
    task: Task | None = None
    prompt: ModelCapability | None = None
    #: The inference driver that ran it (``sam``, ``grounding-dino``, ``http``, …),
    #: or :data:`BROWSER_RUNTIME` for a client's unverified claim of a browser run.
    runtime: str | None = None
    #: The score floor this label cleared when a pre-label run or a proposal
    #: acceptance wrote it: the floor of its class if the request set one, else the
    #: run's own. A cut on an uncalibrated model score, never a probability.
    #: On the scale of the label's ``confidence``: for one ranked by reviewed
    #: examples it is the least similarity kept, and ``derivation`` names the rule.
    #: ``None`` when not recorded.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: The stages of a composite pipeline, in the order they ran, the last being
    #: the one whose output is the label and so matching ``model_id`` and
    #: ``model_revision``. Empty for a single model, and for every label written
    #: before pipelines existed.
    components: tuple[InferenceComponent, ...] = ()

    @model_validator(mode="after")
    def _components_are_a_pipeline(self) -> InferenceProvenance:
        if not self.components:
            return self
        if len(self.components) < 2:
            raise ValueError("a composite record names at least two components")
        roles = [component.role for component in self.components]
        if len(set(roles)) != len(roles):
            raise ValueError("each role appears once in a composite record")
        last = self.components[-1]
        if (last.model_id, last.model_revision, last.runtime) != (
            self.model_id,
            self.model_revision,
            self.runtime,
        ):
            raise ValueError("the last component must be the model that produced the label")
        return self


class OriginComponent(BaseModel):
    """A pipeline stage and the connection that ran it, so staleness is checked per stage."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    connection_id: UUID
    component: InferenceComponent


class SuggestionSource(BaseModel):
    """What a client says about the model behind a label it is writing.

    A claim, not a record: the connection is named, never its model, and the
    server reads the model, its revision and its driver from the stored
    connection. Only the kind of prompt is named, never what it said.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    connection_id: UUID
    prompt: ModelCapability
    #: ``None`` asks for the one task whose offers under ``prompt`` produce the
    #: label's shape, and records none when that is not exactly one.
    task: Task | None = None
    #: A composite pipeline's stages in run order, as its proposal origin named
    #: them, the last run by ``connection_id``. Each stage's model, revision and
    #: driver must still be what its stored connection runs. Empty for one model.
    components: tuple[OriginComponent, ...] = ()

    @model_validator(mode="after")
    def _components_end_at_the_named_connection(self) -> SuggestionSource:
        if self.components:
            last = self.components[-1]
            if last.connection_id != self.connection_id:
                raise ValueError("the last stage must run on the claim's connection_id")
            InferenceProvenance(
                model_id=last.component.model_id,
                model_revision=last.component.model_revision,
                runtime=last.component.runtime,
                components=tuple(stage.component for stage in self.components),
            )
        return self


class BrowserSuggestionSource(BaseModel):
    """A client's claim that the model behind a label ran in its own browser.

    No connection is named and the server cannot verify any of it: the model and
    revision are read from the label's own ``model_ref``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt: ModelCapability
    task: Task | None = None


class ConflictingSources(BaseModel):
    """Both claims made for one label, carried so the write can refuse that item."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    connection: SuggestionSource
    browser: BrowserSuggestionSource


LabelSource = SuggestionSource | BrowserSuggestionSource | ConflictingSources


def label_source(
    connection: SuggestionSource | None, browser: BrowserSuggestionSource | None
) -> LabelSource | None:
    """The one claim a label's ``suggested_by`` and ``suggested_in_browser`` add up to."""
    if connection is not None and browser is not None:
        return ConflictingSources(connection=connection, browser=browser)
    return connection if connection is not None else browser


REVISION_PATTERN = r"^[0-9a-f]{64}$"


class DerivationKind(StrEnum):
    """What turned a proposal into a stored label."""

    #: A model's proposal for one image, accepted through ``ProposalService``.
    MODEL_PROPOSAL = "model_proposal"
    #: A box of a detector's proposed track, accepted through ``TrackService``.
    TRACK_PROPOSAL = "track_proposal"
    #: Geometry interpolated between two keyframes, accepted by a person.
    INTERPOLATION = "interpolation"
    #: A model's answer carried from confirmed keyframes, accepted through ``PropagationService``.
    PROPAGATION = "propagation"


#: Kinds a model answered for, whose model revision and runtime are the label's
#: ``inference`` record.
MODEL_DERIVATIONS: frozenset[DerivationKind] = frozenset(
    {DerivationKind.MODEL_PROPOSAL, DerivationKind.TRACK_PROPOSAL, DerivationKind.PROPAGATION}
)


class DerivationSeed(BaseModel):
    """An annotation a derived label was made from, as it read when it was used."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation_id: UUID
    #: Where in its sequence the seed was read, or ``None`` when it was not read at one.
    occurrence_id: UUID | None = None
    #: ``annotation_revision`` of the seed then, so a later edit is visible.
    revision: str = Field(pattern=REVISION_PATTERN)


class Derivation(BaseModel):
    """How an accepted label was derived: a value written with the label, never rewritten.

    Model revision and runtime are not repeated here: a kind in
    :data:`MODEL_DERIVATIONS` requires the label's ``inference`` record, which
    holds them by value. ``revision`` is the label's own ``annotation_revision``
    as it was stored, so an edit since is visible without rewriting the record.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    kind: DerivationKind
    #: The proposal the label was accepted from.
    proposal_id: UUID
    #: The frame occurrence the label was derived at, or ``None`` for a single image.
    occurrence_id: UUID | None = None
    seeds: tuple[DerivationSeed, ...] = ()
    #: The rule that derived it (``linear_v1``, ``greedy_iou_v1``), or ``None`` for a model alone.
    algorithm: str | None = Field(default=None, min_length=1, max_length=64)
    #: The algorithm's configuration, replayable values only, as a component's are.
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)
    revision: str = Field(pattern=REVISION_PATTERN)

    @field_validator("parameters", mode="after")
    @classmethod
    def _whole_floats_are_ints(cls, value: dict[str, ParameterValue]) -> dict[str, ParameterValue]:
        return _whole_floats_as_ints(value)

    @model_validator(mode="after")
    def _well_formed(self) -> Derivation:
        _require_replayable(self.parameters)
        keys = [(seed.annotation_id, seed.occurrence_id) for seed in self.seeds]
        if len(set(keys)) != len(keys):
            raise ValueError("a seed is named once")
        if self.kind is not DerivationKind.MODEL_PROPOSAL and self.occurrence_id is None:
            raise ValueError(f"a {self.kind.value} derivation names its occurrence")
        if self.kind is DerivationKind.INTERPOLATION and len(self.seeds) != 2:
            raise ValueError("an interpolation is derived from exactly two keyframes")
        if self.kind is DerivationKind.PROPAGATION and not self.seeds:
            raise ValueError("a propagation is derived from at least one keyframe")
        return self


class AnnotationTotals(BaseModel):
    """Two counts over a project's labels, taken together because they share a scan.

    They are one model rather than two port methods because they are one
    aggregate: both fall out of the same join between annotations and the assets
    that carry them, and asking separately would walk it twice to learn two
    numbers a single ``SELECT`` already has.

    The pairing is also what keeps a definition from forking. ``annotated_assets``
    is the numerator of ``ProjectStats.annotated_fraction``, so any surface
    reporting how far along a project is derives it from here rather than from a
    convenient nearby number. The tempting substitute — assets a job has marked
    settled — is a **different** quantity: a skipped frame is settled and carries
    no labels, so the two disagree exactly where somebody would notice and have
    no way to tell which screen was right.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Every annotation drawn on any asset in the project.
    annotations: int = Field(ge=0)
    #: Assets carrying at least one, which is never more than the project's
    #: asset count and is what a completion share divides by.
    annotated_assets: int = Field(ge=0)


class AnnotationSummary(BaseModel):
    """One asset's labels in two numbers: how many, and the weakest the model wrote.

    ``min_model_confidence`` reads only ``provenance="model"`` rows carrying a
    score, because that is the number a reviewer orders by; a person's label is
    already judged and must not pull a frame forward in the queue.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    count: int = Field(ge=0)
    min_model_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: Labels a model wrote, whether or not they carry a score.
    model_count: int = Field(default=0, ge=0)
    #: Labels a model wrote with no score. ``min_model_confidence`` cannot show them,
    #: so a frame can read high-scoring while holding an unscored model label.
    unscored_model_count: int = Field(default=0, ge=0)
    #: Distinct classes on the asset, sorted; ``model_classes`` is the subset a model wrote.
    classes: tuple[str, ...] = ()
    model_classes: tuple[str, ...] = ()


class Annotation(BaseModel):
    """A single annotation on an Asset.

    Identity is the mandatory ``id`` UUID, generated at creation — annotations
    are NEVER addressed by array index.

    Coordinates are ALWAYS stored in the asset's native reference frame
    (pixels for a 2D geometry; metres in the camera's sensor frame or the scan's
    declared frame for a 3D one). Normalization is the exporter's concern, never
    the domain's.

    Per-value rules are enforced here and are therefore unskippable: a
    ``provenance='model'`` annotation with no ``model_ref``, or a ``confidence``
    outside [0, 1], cannot be constructed at all — which is why no service
    re-checks either one. Rules that need the *schema* — is this class in it, is
    this the geometry it declared, are these the attributes it asks for — belong
    to ``AnnotationService``, because a model does not know which schema version
    it belongs to.
    """

    id: UUID = Field(default_factory=uuid4)
    asset_id: UUID
    label_class: str
    schema_version: int = Field(ge=1)
    geometry: Geometry
    #: Attribute values, keyed by ``Attribute.name`` **exactly** — which is why
    #: that field is stored stripped (see ``domain/schema.py``): a trailing space
    #: would be a second attribute nobody can see. Empty is the ordinary state;
    #: whether a missing key is allowed is the schema's answer, given at write
    #: time by ``AnnotationService`` against the version the batch pinned.
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)
    provenance: Provenance
    model_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: The job this label was written in — which round of work produced it.
    #:
    #: Not to be confused with ``provenance``, which says *what kind of thing*
    #: made the annotation (a person, a model). This says *when in the project's
    #: history*, and the two are independent: a model's output and a human's
    #: correction of it can come from the same round or from two.
    #:
    #: An annotation hangs off its ``asset_id`` and nothing else, so this had no
    #: answer anywhere before — the batch id travelled only on a transient event.
    #: A correction batch produces a second set of labels over the same asset,
    #: and telling the rounds apart afterwards is the whole question.
    #:
    #: ``None`` means genuinely **unknown**, and there are two ways to get one: a
    #: label written before this field existed whose asset belonged to more than
    #: one job, so the migration could not attribute it; or a caller that did not
    #: supply it. It is optional rather than required because making it required
    #: would mean every existing row is invalid, which is a statement about this
    #: schema rather than about the data.
    job_id: UUID | None = None
    #: How the model that made this label was run. ``None`` means not recorded:
    #: every label written before the record existed, and every one a client
    #: wrote through the annotation endpoints without saying which model run it came
    #: from (``SuggestionSource``, ``BrowserSuggestionSource``).
    inference: InferenceProvenance | None = None
    #: How the label was derived from a proposal. ``None`` means it was not
    #: accepted from one, or was written before the record existed.
    derivation: Derivation | None = None

    @model_validator(mode="after")
    def _model_provenance_requires_ref(self) -> Annotation:
        if self.provenance == "model" and self.model_ref is None:
            raise ValueError("provenance='model' requires model_ref")
        if self.inference is not None and self.provenance != "model":
            raise ValueError("only a provenance='model' annotation carries an inference record")
        if self.derivation is not None:
            if self.provenance == "import":
                raise ValueError("an imported annotation carries no derivation record")
            if self.derivation.kind in MODEL_DERIVATIONS and self.inference is None:
                raise ValueError(
                    f"a {self.derivation.kind.value} derivation needs the inference record"
                )
        return self


class AnnotationReplacement(BaseModel):
    """What an edit to a stored annotation says, addressed by ``id``.

    Not an ``Annotation``: who made a label belongs to the stored row, so
    ``model_ref`` and ``confidence`` may be left out and are then kept from it.
    A ``provenance='model'`` edit therefore does not need a ``model_ref``, which
    an ``Annotation`` cannot express. Sent values must equal the stored ones;
    ``AnnotationService.update`` refuses any other.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str
    geometry: Geometry
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)
    provenance: Provenance
    model_ref: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


def suggestion_inference(
    annotation: Annotation,
    source: SuggestionSource,
    connection: InferenceConnection,
    offers: Sequence[ServedCapability],
    stages: Sequence[InferenceConnection] = (),
) -> InferenceProvenance:
    """The record of how ``connection`` made ``annotation``, or the refusal saying why not.

    ``offers`` are what the connection's model declares. The label must be a
    model's and name exactly the connection's model and revision, so a
    connection re-pointed since the suggestion was made is refused rather than
    recorded as a model that never saw the image.

    ``stages`` are the stored connections ``source.components`` name, in order.
    Each must still run the model, revision and driver its stage claims, as an
    accepted proposal's origin is checked, so a pipeline is never recorded with
    a stage that did not run.

    Raises:
        InvalidAnnotation: the label is not a model's, names another model,
            claims a prompt or task the connection does not offer, or names a
            pipeline stage its connection no longer runs.
    """
    configured = f"{connection.model_id}@{connection.model_revision}"
    if annotation.provenance != "model":
        raise InvalidAnnotation(
            "suggested_by is only for a provenance='model' label; leave it out for any other"
        )
    if annotation.model_ref != configured:
        raise InvalidAnnotation(
            f"connection {connection.name!r} runs {configured}, and this label names "
            f"{annotation.model_ref}; suggest again, or leave suggested_by out"
        )
    asked = [offer for offer in offers if offer.prompt is source.prompt]
    if not asked:
        raise InvalidAnnotation(
            f"connection {connection.name!r} is not asked with {source.prompt.value}"
        )
    shape = annotation.geometry.type
    if source.task is not None:
        if not any(offer.task is source.task and shape in offer.produces for offer in asked):
            raise InvalidAnnotation(
                f"connection {connection.name!r} does not answer {source.task.value} "
                f"in {shape} when asked with {source.prompt.value}"
            )
        task: Task | None = source.task
    else:
        tasks = {offer.task for offer in asked if shape in offer.produces}
        task = next(iter(tasks)) if len(tasks) == 1 else None
    if len(stages) != len(source.components):
        raise ValueError("stages must name one connection per claimed component")
    for stage, ran in zip(source.components, stages, strict=True):
        claimed = stage.component
        if (ran.model_id, ran.model_revision, ran.recorded_runtime) != (
            claimed.model_id,
            claimed.model_revision,
            claimed.runtime,
        ):
            raise InvalidAnnotation(
                f"connection {ran.name!r} no longer runs the {claimed.role.value} this label "
                f"came from ({claimed.model_id}@{claimed.model_revision}); suggest again, "
                "or leave suggested_by out"
            )
    return InferenceProvenance(
        model_id=connection.model_id,
        model_revision=connection.model_revision,
        task=task,
        prompt=source.prompt,
        runtime=connection.recorded_runtime,
        components=tuple(stage.component for stage in source.components),
    )


def browser_inference(
    annotation: Annotation, source: BrowserSuggestionSource
) -> InferenceProvenance:
    """The record of a browser run as the client claims it, or the refusal saying why not.

    Nothing here is verified: the server did not run the model and holds nothing
    to check it against. ``model_ref`` is split at its last ``@`` and kept as is.

    Raises:
        InvalidAnnotation: the label is not a model's, or its ``model_ref`` is
            not ``model_id@revision``.
    """
    if annotation.provenance != "model":
        raise InvalidAnnotation(
            "suggested_in_browser is only for a provenance='model' label; "
            "leave it out for any other"
        )
    model_id, _, revision = (annotation.model_ref or "").rpartition("@")
    if not model_id or not revision:
        raise InvalidAnnotation(
            "suggested_in_browser needs model_ref written as model_id@revision, and this "
            f"label names {annotation.model_ref}; name the revision that ran, or leave "
            "suggested_in_browser out"
        )
    return InferenceProvenance(
        model_id=model_id,
        model_revision=revision,
        task=source.task,
        prompt=source.prompt,
        runtime=BROWSER_RUNTIME,
    )
