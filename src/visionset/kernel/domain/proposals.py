# usage: from visionset.kernel.domain import Proposal, ProposalOrigin, proposal_id
"""What a model proposed for one image, held as values until somebody accepts some of it.

**A proposal is not an annotation.** Nothing here is stored: a proposal set is
returned to the caller and forgotten, so abandoning one, or a request cancelled
part-way, writes nothing by construction.

**The proposal carries its own proof.** Each id is derived from what the
proposal says and from :class:`ProposalOrigin` — the job, the asset's content,
the pinned schema version, the exact model revision, the score floors and the
phrases it was made against. An acceptance sends the proposals back with their
origin, the id is derived again, and a proposal that was edited or made against
another state does not match.
What the origin names is then compared with what is stored *now*, which is what
refuses a stale proposal. The digest is not a signature: any client can already
write a model-provenance label through the ordinary write, so it proves
integrity and freshness, never authorship.

The derived id becomes the accepted annotation's id, so accepting the same
proposal twice finds it already there.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Annotated, Any, Final
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.annotation import (
    ComponentRole,
    InferenceProvenance,
    OriginComponent,
)
from visionset.kernel.domain.export_target import Task
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.offers import ModelCapability
from visionset.kernel.errors import ProposalMismatch

PROPOSAL_NAMESPACE: Final = UUID("6f1c9a52-37d4-5b8e-9a41-0c2d7e5b3f18")
"""The UUIDv5 namespace a proposal id is derived in. Changing it orphans every proposal."""


class AcceptIntent(StrEnum):
    """Who stands behind an acceptance, which decides where the labels land."""

    #: A person looked at these and accepts them: written as an ordinary edit,
    #: landing at ``annotated``.
    REVIEWED = "reviewed"
    #: Nobody judged them: entered through the unattended door, landing at
    #: ``pre_labeled``, on an asset nothing has touched.
    UNREVIEWED = "unreviewed"


class ProposalOrigin(BaseModel):
    """Everything a proposal was made against. A change to any of it makes the proposal stale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    asset_id: UUID
    #: The asset's stored content hash, so a proposal names the pixels it saw.
    content_hash: str
    #: The schema version the job's batch was pinned to.
    schema_version: int = Field(ge=1)
    connection_id: UUID
    #: The connection's model and revision when it answered.
    model_id: str
    model_revision: str
    #: What actually answered, as an annotation records it.
    model_ref: str
    prompt: ModelCapability
    #: The task the caller asked for, or ``None`` when it named none.
    task: Task | None = None
    #: The inference driver that answered, or ``None`` when none was recorded.
    runtime: str | None = None
    #: The stages of a composite pipeline in run order; empty for one model. The
    #: last is the one named by ``connection_id`` and ``model_id`` above.
    components: tuple[OriginComponent, ...] = ()
    #: The run-wide score floor one model's answer was cut at: a cut on an
    #: uncalibrated score, never a probability. ``None`` for a pipeline, whose
    #: detector stage's ``minimum_confidence`` parameter records it, and in an
    #: origin made before floors were recorded.
    minimum_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: Floors replacing the run-wide one for the classes named; ``None`` when the
    #: request set none.
    class_minimum_confidence: dict[str, Annotated[float, Field(ge=0.0, le=1.0)]] | None = None
    #: Each phrase a ``text_detect`` model was asked, to the class it asks for, as
    #: :func:`~visionset.kernel.domain.phrase_classes` resolved them; a class given no
    #: phrase appears under its own name. ``None`` when the request gave no phrases.
    phrases: dict[str, str] | None = None

    @property
    def run_floor(self) -> float | None:
        """The run-wide floor, wherever the origin records it; ``None`` when it does not."""
        if self.minimum_confidence is not None:
            return self.minimum_confidence
        for stage in self.components:
            if stage.component.role is ComponentRole.DETECTOR:
                value = stage.component.parameters.get("minimum_confidence")
                if isinstance(value, int | float) and not isinstance(value, bool):
                    return float(value)
        return None

    def floor_of(self, label_class: str) -> float | None:
        """The floor a proposal of ``label_class`` cleared, or ``None`` when none was recorded."""
        if self.class_minimum_confidence and label_class in self.class_minimum_confidence:
            return self.class_minimum_confidence[label_class]
        return self.run_floor

    @classmethod
    def read(cls, raw: Mapping[str, Any]) -> ProposalOrigin:
        """An origin sent back for acceptance, parsed.

        Raises:
            ProposalMismatch: it does not parse, for instance a prompt or task
                this build does not know: it is not an origin that was proposed.
        """
        try:
            return cls.model_validate(raw)
        except ValueError as exc:
            raise ProposalMismatch(f"the origin is not one that was proposed: {exc}") from None

    @model_validator(mode="after")
    def _phrases_ask_one_text_prompted_model(self) -> ProposalOrigin:
        if self.phrases is not None and (
            not self.phrases or self.prompt is not ModelCapability.TEXT_DETECT or self.components
        ):
            raise ValueError("phrases are recorded only for one model asked with text_detect")
        return self

    @model_validator(mode="after")
    def _components_end_at_the_answering_model(self) -> ProposalOrigin:
        if self.components:
            InferenceProvenance(
                model_id=self.model_id,
                model_revision=self.model_revision,
                runtime=self.runtime,
                components=tuple(item.component for item in self.components),
            )
            if self.components[-1].connection_id != self.connection_id:
                raise ValueError("the last component must run on the origin's connection")
        return self


class SimilarityScoring(BaseModel):
    """The rule behind a ``confidence`` that is a similarity, and the least score it kept.

    Such a score is not on the proposing model's scale, so the origin's floors do not
    apply to it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    algorithm: str = Field(min_length=1, max_length=64)
    min_score: float = Field(ge=0.0, le=1.0)


class Proposal(BaseModel):
    """One region a model proposed, mapped onto a class of the pinned schema."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    #: In the asset's native pixel frame, like every stored geometry.
    geometry: Geometry
    #: The task whose offer produced this shape, or ``None`` when no single one did.
    task: Task | None = None
    #: What the model answered with, before mapping. Informational, outside the id.
    label: str | None = None
    #: A pipeline's segmenter's own score for the mask, beside ``confidence``, which
    #: is the detector's claim about the class. Informational, outside the id;
    #: ``None`` for a single model.
    mask_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    #: What ``confidence`` measures when it is not the model's own score, and part of
    #: the id; ``None`` when it is.
    scoring: SimilarityScoring | None = None

    def floor_in(self, origin: ProposalOrigin) -> float | None:
        """The floor ``confidence`` cleared, on its own scale; ``None`` when not recorded."""
        if self.scoring is not None:
            return self.scoring.min_score
        return origin.floor_of(self.label_class)


def proposal_id(
    origin: ProposalOrigin,
    *,
    label_class: str,
    confidence: float,
    geometry: Geometry,
    task: Task | None = None,
    scoring: SimilarityScoring | None = None,
) -> UUID:
    """The id a proposal with this content, made against this origin, has."""
    origin_content = origin.model_dump(mode="json")
    # Fields an older origin lacks stay out of the digest when unset, so its ids still derive.
    if not origin.components:
        del origin_content["components"]
    for optional in ("minimum_confidence", "class_minimum_confidence", "phrases"):
        if origin_content[optional] is None:
            del origin_content[optional]
    content = {
        "origin": origin_content,
        "label_class": label_class,
        "confidence": confidence,
        "geometry": geometry.model_dump(mode="json"),
        "task": None if task is None else task.value,
    }
    if scoring is not None:
        content["scoring"] = scoring.model_dump(mode="json")
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":"))
    return uuid5(PROPOSAL_NAMESPACE, canonical)


def proposal_matches(origin: ProposalOrigin, proposal: Proposal) -> bool:
    """Whether ``proposal`` is, unchanged, one that was proposed against ``origin``."""
    return proposal.id == proposal_id(
        origin,
        label_class=proposal.label_class,
        confidence=proposal.confidence,
        geometry=proposal.geometry,
        task=proposal.task,
        scoring=proposal.scoring,
    )
