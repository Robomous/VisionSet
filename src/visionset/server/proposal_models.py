# usage: from visionset.server.proposal_models import ProposalRequest, ProposalSetOut
"""A single-image proposal on the wire: the request, the set proposed and the acceptance request.

Beside ``models.py`` rather than in it, for the reason ``sequence_models.py`` is: that
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, model_validator

from visionset.inference import ProposalSet
from visionset.kernel.domain import (
    AcceptIntent,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    OriginComponent,
    Proposal,
    ProposalOrigin,
    Task,
)
from visionset.server.models import (
    GeometryBody,
    InferenceComponentBody,
    OriginComponentBody,
    PreLabelPlanOut,
    geometry_of,
)


class ProposalRequest(BaseModel):
    """Which model to ask about one asset of a job, and what to ask it for."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    #: A second connection whose model outlines each box the first one finds:
    #: `connection_id` is then the detector, asked for `detect` with
    #: `text_detect`, and this the segmenter, asked for `segment` with
    #: `box_suggest`. Absent: one model, as always. The same connection twice is
    #: 422 `PIPELINE_CONNECTION_REUSED`; either one without that offer is 422
    #: `UNSUPPORTED_PROMPT` or `UNSUPPORTED_TASK`.
    segmenter_connection_id: UUID | None = None
    #: A second connection whose model estimates the joints of each person the
    #: first one finds: `connection_id` is then the detector, asked for `detect`
    #: with the schema's keypoints classes, and this the pose model, asked for
    #: `pose` with `box_suggest`. Not with `segmenter_connection_id` (422
    #: `UNSUPPORTED_TASK`). A schema with no keypoints class whose keypoint spec
    #: names the model's joints in its order is 409 `KEYPOINT_SKELETON_MISMATCH`.
    pose_connection_id: UUID | None = None
    #: A pipeline specification, `{"stages": [...]}`, read by `PipelineSpec.read`:
    #: its stages say what runs, `connection_id` must be its first stage's, and
    #: neither second connection above may be named beside it. Anything that is not
    #: a specification is 422 `INVALID_PIPELINE`; see `POST /inference/pipelines/validate`.
    pipeline: Any = None
    #: The task to ask among the model's offers, a `Task` member. Absent: what
    #: a run has always asked. One the model has no offer for is 422 `UNSUPPORTED_TASK`.
    task: str | None = None
    #: The prompt kind the schema's classes are sent as: `text_detect`,
    #: `class_list` or `unprompted`. Absent: the first the model answers, in
    #: that order. Any other is 422 `UNSUPPORTED_PROMPT`.
    prompt: str | None = None

    #: Which of the model's shapes to keep; `PreLabelRequest.geometries`.
    geometries: list[GeometryType] | None = Field(default=None, min_length=1)
    #: The only classes to ask for; the rest are not in the prompt, the plan or the
    #: answer. Absent: every class the run can write. Naming one the pinned schema
    #: does not declare is 422 `LABEL_CLASS_NOT_IN_SCHEMA`.
    classes: list[str] | None = Field(default=None, min_length=1)
    #: Per class, which of its shapes to keep. A class not named keeps every
    #: shape it admits of the run's. Naming a class the pinned schema does not
    #: declare, or a shape it cannot be written in, is 422 `GEOMETRY_NOT_PRODUCED`.
    class_geometries: dict[str, list[GeometryType]] | None = None
    #: Regions scored below this are not proposed. Absent or `null`: the
    #: pre-label default, `PreLabelRequest.minimum_confidence`.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: `PreLabelRequest.class_minimum_confidence`; a pipeline's detector takes it.
    class_minimum_confidence: dict[str, StrictFloat] | None = None
    phrases: dict[str, str] | None = None
    #: `PreLabelRequest.label_policy`.
    label_policy: LabelPolicy | None = None


class ProposalOriginBody(BaseModel):
    """What a proposal set was made against. Sent back unchanged to accept from it."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    asset_id: UUID
    content_hash: str
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    #: A `ModelCapability` member.
    prompt: str
    #: A `Task` member, or null when the request named none.
    task: str | None
    #: The inference driver that answered, or null when the connection recorded none.
    runtime: str | None
    #: The stages of a composite pipeline in run order; empty for one model.
    components: list[OriginComponentBody] = Field(default_factory=list)
    #: One model's run-wide floor; null for a pipeline (its detector stage records it).
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    class_minimum_confidence: dict[str, float] | None = None
    #: Each phrase a `text_detect` model was asked, to its class; a class given no
    #: phrase appears under its own name. Null when the request gave no phrases.
    phrases: dict[str, str] | None = None

    @classmethod
    def of(cls, origin: ProposalOrigin) -> Self:
        return cls(
            job_id=origin.job_id,
            asset_id=origin.asset_id,
            content_hash=origin.content_hash,
            schema_version=origin.schema_version,
            connection_id=origin.connection_id,
            model_id=origin.model_id,
            model_revision=origin.model_revision,
            model_ref=origin.model_ref,
            prompt=origin.prompt.value,
            task=None if origin.task is None else origin.task.value,
            runtime=origin.runtime,
            components=[
                OriginComponentBody(
                    connection_id=one.connection_id,
                    component=InferenceComponentBody.of(one.component),
                )
                for one in origin.components
            ],
            minimum_confidence=origin.minimum_confidence,
            class_minimum_confidence=origin.class_minimum_confidence,
            phrases=origin.phrases,
        )

    def to_domain(self) -> ProposalOrigin:
        return ProposalOrigin(
            job_id=self.job_id,
            asset_id=self.asset_id,
            content_hash=self.content_hash,
            schema_version=self.schema_version,
            connection_id=self.connection_id,
            model_id=self.model_id,
            model_revision=self.model_revision,
            model_ref=self.model_ref,
            prompt=ModelCapability(self.prompt),
            task=None if self.task is None else Task(self.task),
            runtime=self.runtime,
            components=tuple(
                OriginComponent(
                    connection_id=one.connection_id,
                    component=one.component.to_domain(),
                )
                for one in self.components
            ),
            minimum_confidence=self.minimum_confidence,
            class_minimum_confidence=self.class_minimum_confidence,
            phrases=self.phrases,
        )


class ProposalBody(BaseModel):
    """One proposal selected for acceptance, exactly as it was proposed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    label_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: GeometryBody
    #: A `Task` member, or null; part of what is checked.
    task: str | None
    #: Echoed from the proposal so it can be sent back whole; not part of what is checked.
    label: str | None = None
    #: Echoed from the proposal so it can be sent back whole; not part of what is checked.
    mask_confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Parsing-time construction, for the reason in ``AttributeBody``.
        self.to_domain()
        return self

    def to_domain(self) -> Proposal:
        return Proposal(
            id=self.id,
            label_class=self.label_class,
            confidence=self.confidence,
            geometry=self.geometry.to_domain(),
            task=None if self.task is None else Task(self.task),
        )


class ProposalOut(BaseModel):
    """One region the model proposed, as the class it would be written as. Not stored."""

    #: Derived from the proposal and its origin; the annotation's id once accepted.
    id: UUID
    label_class: str
    #: What the model answered with, before mapping onto the class.
    label: str | None
    confidence: float
    #: In the asset's native pixel frame.
    geometry: GeometryBody
    #: A `Task` member: the task whose offer produced this shape, or null when no
    #: single one did. Recorded on the label when it is accepted.
    task: str | None
    #: A pipeline's segmenter's own score for the mask, beside `confidence`,
    #: which is the detector's. Null for a single model.
    mask_confidence: float | None = None


class ProposalSetOut(BaseModel):
    """What a model proposed for one asset. Nothing is written; accept to store some of it.

    `plan` is the plan a pre-label run with the same connection and selection
    over the job's batch asks under.
    """

    origin: ProposalOriginBody
    proposals: list[ProposalOut]
    plan: PreLabelPlanOut
    #: Regions whose label names no asked class, or whose shape the class does not take.
    regions_discarded: int
    #: Regions with no overlap with the asset.
    regions_out_of_bounds: int
    #: Whole-image tags not proposed because the asset already carries that tag,
    #: or, under `single_label`, any tag.
    regions_already_tagged: int
    #: A pipeline's detections the segmenter gave no usable outline for. 0 for one model.
    instances_unsegmented: int = 0
    #: Ids of the proposals that restate a label already on the asset: same class and
    #: shape type, overlapping by at least 0.95, or equal where overlap is not measured.
    #: They are in `proposals` too, and accepting one stores a second label.
    already_labeled: list[UUID]

    @classmethod
    def of(cls, proposed: ProposalSet) -> Self:
        return cls(
            origin=ProposalOriginBody.of(proposed.origin),
            proposals=[
                ProposalOut(
                    id=one.id,
                    label_class=one.label_class,
                    label=one.label,
                    confidence=one.confidence,
                    geometry=geometry_of(one.geometry),
                    task=None if one.task is None else one.task.value,
                    mask_confidence=one.mask_confidence,
                )
                for one in proposed.proposals
            ],
            plan=PreLabelPlanOut.of(proposed.plan),
            regions_discarded=proposed.regions_discarded,
            regions_out_of_bounds=proposed.regions_out_of_bounds,
            regions_already_tagged=proposed.regions_already_tagged,
            instances_unsegmented=proposed.instances_unsegmented,
            already_labeled=list(proposed.already_labeled),
        )


class ProposalAcceptRequest(BaseModel):
    """The proposals to store, the origin they were made against, and who stands behind them."""

    model_config = ConfigDict(extra="forbid")

    origin: ProposalOriginBody
    proposals: list[ProposalBody] = Field(min_length=1)
    #: `reviewed`: a person accepts them and the asset lands `annotated`.
    #: `unreviewed` (default): nobody judged them, and they enter an untouched
    #: asset at `pre_labeled`. Neither replaces a stored label.
    intent: AcceptIntent = AcceptIntent.UNREVIEWED
