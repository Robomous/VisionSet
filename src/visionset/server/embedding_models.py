# usage: from visionset.server.embedding_models import EmbeddingRunOut, AssetEmbedRequest
"""Dataset embeddings on the wire: the requests that compute vectors and what they report.

Beside ``models.py`` rather than in it, for the reason ``signal_models.py`` is: the
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
Request bodies become the kernel's own values unchanged, so the kernel's validation
is the one that refuses them. The vectors themselves are never served: a descriptor
names its stored blob by content hash.
"""

from __future__ import annotations

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    EmbeddingListing,
    EmbeddingModel,
    EmbeddingOutcome,
    EmbeddingReport,
    RegionExtraction,
)
from visionset.kernel.domain.embedding_region import MAX_CONTEXT_MARGIN, MAX_MIN_SIDE

_FORBID = ConfigDict(extra="forbid")


class RegionExtractionFields(BaseModel):
    """How a region becomes model input; part of every region vector's key."""

    model_config = _FORBID

    #: Share of a region's width and height added on each side of its window.
    context_margin: float = Field(
        default=DEFAULT_REGION_EXTRACTION.context_margin, ge=0.0, le=MAX_CONTEXT_MARGIN
    )
    #: The smallest side, in pixels, of a window.
    min_side: int = Field(default=DEFAULT_REGION_EXTRACTION.min_side, ge=1, le=MAX_MIN_SIDE)
    #: Grow the window to a square.
    square: bool = DEFAULT_REGION_EXTRACTION.square
    #: Hide the pixels of the window outside the region.
    mask_outside: bool = DEFAULT_REGION_EXTRACTION.mask_outside

    def extraction(self) -> RegionExtraction:
        return RegionExtraction(
            context_margin=self.context_margin,
            min_side=self.min_side,
            square=self.square,
            mask_outside=self.mask_outside,
        )


class AssetEmbedRequest(BaseModel):
    """Embed each whole image named; a vector already stored under its key is reused."""

    model_config = _FORBID

    #: At most 10,000 images; more is `EMBEDDING_INVALID`.
    asset_ids: list[UUID]


class RegionEmbedRequest(RegionExtractionFields):
    """Embed the 2D regions of the confirmed assets of a batch, or of assets named."""

    #: Every image of this batch. Name this or `asset_ids`, not both.
    batch_id: UUID | None = None
    #: At least one image. The regions to embed number at most 10,000, or `EMBEDDING_INVALID`.
    asset_ids: list[UUID] | None = None


class EmbeddingModelOut(BaseModel):
    """What produced a vector: the model, its pinned revision and its preprocessing hash."""

    model_config = _FORBID

    model_id: str
    revision: str
    preprocessing_hash: str

    @classmethod
    def of(cls, model: EmbeddingModel) -> Self:
        return cls.model_validate(model.model_dump())


class EmbeddingOutcomeOut(BaseModel):
    """What became of one subject: `computed`, `reused` or `excluded`, and why when excluded."""

    model_config = _FORBID

    kind: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    #: Absent for an excluded subject: nothing was stored for it.
    key: str | None
    status: str
    #: Set only when excluded; here that is `no_pixels`, a region with nothing to crop.
    reason: str | None

    @classmethod
    def of(cls, outcome: EmbeddingOutcome) -> Self:
        subject = outcome.subject
        return cls(
            kind=subject.kind.value,
            asset_id=outcome.asset_id,
            annotation_id=subject.annotation_id,
            occurrence_id=subject.occurrence_id,
            key=outcome.key,
            status=outcome.status.value,
            reason=None if outcome.reason is None else outcome.reason.value,
        )


class EmbeddingRunOut(BaseModel):
    """What an embedding request did, per subject in the order asked, with the counts."""

    model_config = _FORBID

    model: EmbeddingModelOut
    computed: int
    reused: int
    excluded: int
    outcomes: list[EmbeddingOutcomeOut]

    @classmethod
    def of(cls, model: EmbeddingModel, report: EmbeddingReport) -> Self:
        return cls(
            model=EmbeddingModelOut.of(model),
            computed=report.computed,
            reused=report.reused,
            excluded=report.excluded,
            outcomes=[EmbeddingOutcomeOut.of(one) for one in report.outcomes],
        )


class EmbeddingOut(BaseModel):
    """The descriptor of one stored vector and whether it is still the one its subject gets now."""

    model_config = _FORBID

    key: str
    kind: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    model_id: str
    revision: str
    preprocessing_hash: str
    dimension: int
    content_hash: str
    created_at: datetime
    current: bool

    @classmethod
    def of(cls, listing: EmbeddingListing) -> Self:
        held = listing.embedding
        return cls(
            **held.model_dump(exclude={"kind"}), kind=held.kind.value, current=listing.current
        )


class EmbeddingListOut(BaseModel):
    """The vectors an asset carries, judged against the model and region rule asked."""

    model_config = _FORBID

    model: EmbeddingModelOut
    items: list[EmbeddingOut]

    @classmethod
    def of(cls, model: EmbeddingModel, found: list[EmbeddingListing]) -> Self:
        return cls(model=EmbeddingModelOut.of(model), items=[EmbeddingOut.of(one) for one in found])
