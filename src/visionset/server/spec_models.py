# usage: from visionset.server.spec_models import KeypointSpecBody, TextSpecBody
"""The per-class designations of a schema: a keypoint spec and a text designation.

Beside ``models.py`` rather than in it, for the reason ``inference_models.py`` is: the
module is at its size ceiling. Same rules as there: a class docstring ships verbatim in
``openapi.json``.
"""

from __future__ import annotations

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain import (
    DraftKeypointIndex,
    DraftKeypointSpec,
    DraftTextSpec,
    KeypointSpec,
    TextSpec,
)

# Strict like the domain's own index, so `true` and `1.0` are refused rather than
# read as 1 and 1.
KeypointIndexBody = Annotated[int, Field(strict=True, ge=0)]


# Request and response: one model, so the two cannot drift.
class KeypointSpecBody(BaseModel):
    """The named points of a keypoints class, in order, and the edges joining them.

    `names[i]` names point `i` of every keypoints annotation of the class, so an
    annotation carries exactly one point per name, in this order. Names are
    stripped, never blank, and unique ignoring case. `skeleton` lists undirected
    edges as pairs of indices into `names`: an edge joins two different points
    and no pair appears twice in either order. It says how the points are drawn
    and constrains no coordinate.
    """

    model_config = ConfigDict(extra="forbid")

    names: tuple[str, ...] = Field(min_length=1)
    skeleton: tuple[tuple[KeypointIndexBody, KeypointIndexBody], ...] = ()

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        # Parsing-time construction, as ``AttributeBody._the_domain_accepts_it`` does.
        self.to_domain()
        return self

    def to_domain(self) -> KeypointSpec:
        return KeypointSpec(names=self.names, skeleton=self.skeleton)

    @classmethod
    def of(cls, spec: KeypointSpec) -> Self:
        return cls(names=spec.names, skeleton=spec.skeleton)


# Request and response: one model, so the two cannot drift.
class TextSpecBody(BaseModel):
    """Which attributes of a text class are its transcription, legibility and reading order.

    Each name is an attribute declared on the same class. `transcription` names a
    `string` attribute holding what the region reads; an empty string is a valid
    reading. `legibility` names a `boolean` or `select` attribute saying whether
    the region could be read, which is how an unreadable or ignore-in-training
    region is expressed, never an empty transcription. `reading_order` names a
    `number` attribute. The three names are different attributes. Nothing reads
    this designation yet.
    """

    model_config = ConfigDict(extra="forbid")

    transcription: str
    legibility: str | None = None
    reading_order: str | None = None

    @model_validator(mode="after")
    def _the_domain_accepts_it(self) -> Self:
        self.to_domain()
        return self

    def to_domain(self) -> TextSpec:
        return TextSpec(
            transcription=self.transcription,
            legibility=self.legibility,
            reading_order=self.reading_order,
        )

    @classmethod
    def of(cls, spec: TextSpec) -> Self:
        return cls(
            transcription=spec.transcription,
            legibility=spec.legibility,
            reading_order=spec.reading_order,
        )


class DraftKeypointSpecBody(BaseModel):
    """A keypoint spec somebody is still writing: names may be blank and edges may dangle.

    Every rule `KeypointSpecBody` states is checked when the draft is published.
    """

    model_config = ConfigDict(extra="forbid")

    names: tuple[str, ...] = ()
    skeleton: tuple[tuple[DraftKeypointIndex, DraftKeypointIndex], ...] = ()

    def to_domain(self) -> DraftKeypointSpec:
        return DraftKeypointSpec(names=self.names, skeleton=self.skeleton)

    @classmethod
    def of(cls, spec: DraftKeypointSpec) -> Self:
        return cls(names=spec.names, skeleton=spec.skeleton)


class DraftTextSpecBody(BaseModel):
    """A text designation somebody is still writing: the transcription may be unnamed yet.

    Every rule `TextSpecBody` states is checked when the draft is published.
    """

    model_config = ConfigDict(extra="forbid")

    transcription: str = ""
    legibility: str | None = None
    reading_order: str | None = None

    def to_domain(self) -> DraftTextSpec:
        return DraftTextSpec(
            transcription=self.transcription,
            legibility=self.legibility,
            reading_order=self.reading_order,
        )

    @classmethod
    def of(cls, spec: DraftTextSpec) -> Self:
        return cls(
            transcription=spec.transcription,
            legibility=spec.legibility,
            reading_order=spec.reading_order,
        )
