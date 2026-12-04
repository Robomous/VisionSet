# usage: from visionset.kernel.domain import Annotation
from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.offers import ModelCapability
from visionset.kernel.domain.schema import AttributeValue

Provenance = Literal["human", "model", "import"]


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
    #: The inference driver that ran it (``sam``, ``grounding-dino``, ``http``, …).
    runtime: str | None = None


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
    #: wrote through the annotation endpoints, which take ``model_ref`` alone.
    inference: InferenceProvenance | None = None

    @model_validator(mode="after")
    def _model_provenance_requires_ref(self) -> Annotation:
        if self.provenance == "model" and self.model_ref is None:
            raise ValueError("provenance='model' requires model_ref")
        if self.inference is not None and self.provenance != "model":
            raise ValueError("only a provenance='model' annotation carries an inference record")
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
