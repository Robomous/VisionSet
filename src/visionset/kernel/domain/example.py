# usage: from visionset.kernel.domain import AnnotationExample, ExampleSet, NegativeExample
"""Positive and negative examples of one class in one sequence source.

An example is derived, never stored. A positive is a judged annotation of the
class at a frame occurrence, read as a keyframe is. A negative is a person's
explicit statement, made in the request, that a region of a judged frame, or
the whole frame, holds no object of the class. Nothing absent is a negative: a
frame without a label of the class says nothing about the class.
"""

from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from visionset.kernel.domain.geometry import Geometry


class ExamplePolarity(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"


class PositiveExampleRef(BaseModel):
    """An annotation named as a positive example at one occurrence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    annotation_id: UUID


class NegativeExample(BaseModel):
    """A region of a frame with no object of the class; the whole frame if ``geometry`` is None."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    geometry: Geometry | None = None


class AnnotationExample(BaseModel):
    """One example of a class at one occurrence of a sequence source.

    A positive is keyed by ``occurrence_id`` and ``annotation_id``, and its
    ``revision`` is the annotation's (``annotation_revision``). A negative has no
    annotation, is keyed by ``occurrence_id`` and ``revision``, and its
    ``geometry`` is ``None`` when the whole frame is background.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    polarity: ExamplePolarity
    source_id: UUID
    occurrence_id: UUID
    position: int
    asset_id: UUID
    annotation_id: UUID | None
    label_class: str
    schema_version: int
    geometry: Geometry | None
    revision: str

    @model_validator(mode="after")
    def _polarity_shape(self) -> AnnotationExample:
        if self.polarity is ExamplePolarity.POSITIVE:
            if self.annotation_id is None or self.geometry is None:
                raise ValueError("a positive example names its annotation and carries its geometry")
        elif self.annotation_id is not None:
            raise ValueError("a negative example names no annotation")
        return self

    @property
    def key(self) -> tuple[UUID, str]:
        """What identifies the example within its set."""
        if self.annotation_id is not None:
            return self.occurrence_id, str(self.annotation_id)
        return self.occurrence_id, self.revision


def negative_revision(label_class: str, schema_version: int, geometry: Geometry | None) -> str:
    """The sha256 hex digest of what a negative example states.

    Covers the polarity, so it never equals an annotation's revision, the class,
    the schema version and the geometry.
    """
    canonical = json.dumps(
        {
            "polarity": ExamplePolarity.NEGATIVE.value,
            "label_class": label_class,
            "schema_version": schema_version,
            "geometry": None if geometry is None else geometry.model_dump(mode="json"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def example_order(example: AnnotationExample) -> tuple[int, str, str]:
    """Position, then the example's key: the one order every set is listed in."""
    _, discriminator = example.key
    return example.position, str(example.occurrence_id), discriminator


class ExampleSet(BaseModel):
    """The examples of one class in one source, as one job read them from one snapshot.

    ``exhaustive`` says the positives are every judged annotation of the class
    the job offered, not ones the caller named. ``revision`` is a digest of
    everything else, so two selections of the same evidence compare equal.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    source_id: UUID
    label_class: str
    schema_version: int
    exhaustive: bool
    positives: tuple[AnnotationExample, ...]
    negatives: tuple[AnnotationExample, ...]
    revision: str


def example_set_revision(
    *,
    source_id: UUID,
    label_class: str,
    schema_version: int,
    exhaustive: bool,
    positives: tuple[AnnotationExample, ...],
    negatives: tuple[AnnotationExample, ...],
) -> str:
    """The sha256 hex digest of a set's scope and of each example's key and revision."""

    def entries(examples: tuple[AnnotationExample, ...]) -> list[list[str]]:
        return [
            [str(one.occurrence_id), str(one.annotation_id or ""), one.revision]
            for one in sorted(examples, key=example_order)
        ]

    canonical = json.dumps(
        {
            "source_id": str(source_id),
            "label_class": label_class,
            "schema_version": schema_version,
            "exhaustive": exhaustive,
            "positives": entries(positives),
            "negatives": entries(negatives),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ExampleChangeKind(StrEnum):
    """How an example held by a caller differs from what the store says now.

    ``added``: a judged annotation of the class an exhaustive set did not hold.
    ``edited``: the revision changed - the label's content, or for a negative the pinned version.
    ``deleted``: the annotation or the occurrence is gone.
    ``withdrawn``: the frame no longer qualifies - its asset is not judged in the job, or the
    pinned version no longer declares the class or the negative's geometry.
    ``contradicted``: a negative now coincides with a label of the class.
    """

    ADDED = "added"
    EDITED = "edited"
    DELETED = "deleted"
    WITHDRAWN = "withdrawn"
    CONTRADICTED = "contradicted"


class ExampleChange(BaseModel):
    """One example whose evidence moved, with the revision held and the one read now."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: ExampleChangeKind
    polarity: ExamplePolarity
    occurrence_id: UUID
    position: int
    annotation_id: UUID | None
    held: str | None
    current: str | None


class ExampleCheck(BaseModel):
    """Every change to a held set's evidence, in position order; empty when it still stands."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    changes: tuple[ExampleChange, ...]

    @property
    def current(self) -> bool:
        return not self.changes
