# usage: from visionset.wire.inputs import AnnotationEdit, AnnotationInput
"""The annotation payloads a surface accepts: what a label is when it is *sent*.

Shared by the CLI and MCP, which both take a list of these and hand the domain
models to ``AnnotationService``. ``schema_version`` is absent from both: the
service overwrites it with the version the batch pinned, and a required field
whose value is discarded is a lie in the input schema. ``AnnotationCreate`` omits
it on the REST wire for the same reason, and the geometry is the domain's own union.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain import (
    Annotation,
    AnnotationReplacement,
    AttributeValue,
    BrowserSuggestionSource,
    Geometry,
    LabelSource,
    ModelCapability,
    OriginComponent,
    Provenance,
    SuggestionSource,
    Task,
    label_source,
)

__all__ = [
    "AnnotationEdit",
    "AnnotationInput",
    "InferenceComponentInput",
    "OriginComponentInput",
    "SuggestedBy",
    "SuggestedInBrowser",
]


class InferenceComponentInput(BaseModel):
    """One stage of a composite pipeline, as it came."""

    model_config = ConfigDict(extra="forbid")

    role: str
    model_id: str
    model_revision: str
    task: str | None = None
    prompt: str | None = None
    runtime: str | None = None
    parameters: dict[str, bool | int | float | str] = Field(default_factory=dict)


class OriginComponentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: UUID
    component: InferenceComponentInput


class SuggestedBy(BaseModel):
    """Which connection suggested a model's label, and how it was asked."""

    model_config = ConfigDict(extra="forbid")

    connection_id: UUID = Field(
        description=(
            "The inference connection that produced the label. Its model, revision and "
            "driver are recorded from the stored connection; model_ref must name its model."
        )
    )
    prompt: str = Field(
        description=(
            "The kind of prompt it was asked with: point_suggest, text_detect, class_list, "
            "unprompted or box_suggest. Never the prompt itself."
        )
    )
    task: str | None = Field(
        default=None,
        description=(
            "The task asked for. Leave out to record the one task whose offers produce "
            "this label's shape, or none."
        ),
    )
    components: list[OriginComponentInput] = Field(
        default_factory=list,
        description=(
            "For a detect-and-outline or detect-and-pose label: the pipeline's stages in run "
            "order, exactly as the proposal origin's components named them; the last runs on "
            "connection_id. Each stage's connection must still run the model, revision and "
            "runtime it names, or the write is refused. Leave out for one model."
        ),
    )

    @field_validator("prompt")
    @classmethod
    def _is_a_prompt_kind(cls, value: str) -> str:
        return ModelCapability(value).value

    @field_validator("task")
    @classmethod
    def _is_a_task(cls, value: str | None) -> str | None:
        return None if value is None else Task(value).value

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> SuggestionSource:
        return SuggestionSource(
            connection_id=self.connection_id,
            prompt=ModelCapability(self.prompt),
            task=None if self.task is None else Task(self.task),
            components=tuple(
                OriginComponent.model_validate(stage.model_dump()) for stage in self.components
            ),
        )


class SuggestedInBrowser(BaseModel):
    """A claim, unverifiable by the server, that the label's model ran in the client's browser."""

    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(
        description=(
            "The kind of prompt it was asked with: point_suggest, text_detect, class_list, "
            "unprompted or box_suggest. Never the prompt itself."
        )
    )
    task: str | None = Field(default=None, description="The task asked for, or none.")

    @field_validator("prompt")
    @classmethod
    def _is_a_prompt_kind(cls, value: str) -> str:
        return ModelCapability(value).value

    @field_validator("task")
    @classmethod
    def _is_a_task(cls, value: str | None) -> str | None:
        return None if value is None else Task(value).value

    def to_domain(self) -> BrowserSuggestionSource:
        return BrowserSuggestionSource(
            prompt=ModelCapability(self.prompt),
            task=None if self.task is None else Task(self.task),
        )


class AnnotationInput(BaseModel):
    """One label to write. ``schema_version`` is absent: the batch's pin is stamped in."""

    model_config = ConfigDict(extra="forbid")

    asset_id: UUID = Field(description="The asset this label is on. Must belong to the job.")
    label_class: str = Field(description="A class name the batch's pinned schema declares.")
    geometry: Geometry = Field(
        description=(
            "The shape, in the asset's own pixel coordinates — never normalized — "
            "or, for polyline_3d and cuboid_3d, metres in its camera's sensor frame on "
            "an image, or, on a point-cloud scan, the source's declared frame in the "
            "scan's own units. A scan "
            "takes only polyline_3d, cuboid_3d and classification_tag. "
            "Its 'type' field is required and selects the variant. A polyline's "
            "optional 'visibility' is one integer per point (0 unlabeled, 1 occluded, "
            "2 visible); omit it when unknown. An obb is 'cx', 'cy' (its centre), "
            "'width', 'height' and 'angle' in radians, and is stored canonical. "
            "A mask is 'size' [height, width], equal to the asset's, and 'counts', "
            "the COCO compressed RLE string (column-major), stored canonical. "
            "Keypoints are 'points' in order with the polyline's optional "
            "'visibility'; when the class declares a keypoint spec, send exactly one "
            "point per name, in the spec's order."
        )
    )
    attributes: dict[str, AttributeValue] = Field(
        default_factory=dict,
        description="Values keyed by the attribute names the class declares.",
    )
    provenance: Provenance = Field(
        description="Who produced it. Use 'model' for anything you inferred."
    )
    model_ref: str | None = Field(
        default=None,
        description="Which model produced it. Required when provenance is 'model'.",
    )
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Optional confidence between 0 and 1."
    )
    suggested_by: SuggestedBy | None = Field(
        default=None,
        description=(
            "For a model label: the connection that suggested it, so the label records the "
            "model's exact revision, task, prompt kind and driver, read from the connection. "
            "model_ref must be that connection's model_id@model_revision and the prompt one it "
            "offers, or the write is refused. Leave out when unknown; the label records none."
        ),
    )

    suggested_in_browser: SuggestedInBrowser | None = Field(
        default=None,
        description=(
            "For a model label whose model ran in the client's browser, instead of "
            "suggested_by. An unverified claim: the label records model_ref split at its last "
            "'@' as model and revision, with runtime 'browser'."
        ),
    )

    def to_domain(self) -> Annotation:
        """The domain model, with a placeholder version the service replaces."""
        return Annotation(
            asset_id=self.asset_id,
            label_class=self.label_class,
            # Any value ≥ 1 does; `AnnotationService` stamps the batch's pin over
            # it before anything is stored. `1` is what the REST body passes for
            # the same reason.
            schema_version=1,
            geometry=self.geometry,
            attributes=self.attributes,
            provenance=self.provenance,
            model_ref=self.model_ref,
            confidence=self.confidence,
        )

    def source(self) -> LabelSource | None:
        """The claim about the model behind this label, for the service to judge."""
        return label_source(
            None if self.suggested_by is None else self.suggested_by.to_domain(),
            None if self.suggested_in_browser is None else self.suggested_in_browser.to_domain(),
        )


class AnnotationEdit(BaseModel):
    """One label to replace, addressed by id.

    Do not send ``asset_id``: an annotation cannot move to another asset, and a call
    that sends it is refused.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="The annotation to replace, by id.")
    label_class: str = Field(description="A class name the batch's pinned schema declares.")
    geometry: Geometry = Field(
        description=(
            "The replacement shape, in the asset's own pixel coordinates. It replaces "
            "the stored geometry whole: a polyline's 'visibility' left out is cleared."
        )
    )
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)
    provenance: Provenance = Field(
        description="Must equal the stored annotation's provenance; an edit cannot change it."
    )
    model_ref: str | None = Field(
        default=None,
        description=(
            "Leave out to keep the stored one; anything else must equal it, since an edit "
            "cannot change which model made a label."
        ),
    )
    confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Leave out to keep the stored one; anything else must equal it.",
    )

    def to_domain(self) -> AnnotationReplacement:
        """The edit as the service takes it; the stored asset and the batch's pin are kept."""
        return AnnotationReplacement(
            id=self.id,
            label_class=self.label_class,
            geometry=self.geometry,
            attributes=self.attributes,
            provenance=self.provenance,
            model_ref=self.model_ref,
            confidence=self.confidence,
        )
