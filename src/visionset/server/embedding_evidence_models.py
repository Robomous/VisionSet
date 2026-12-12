# usage: from visionset.server.embedding_evidence_models import EmbeddingEvidenceOut
"""Embedding evidence on the wire: what a dataset's stored vectors cover, and which are stale.

Beside ``embedding_models.py`` rather than in it, for the reason that module gives. A class
docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain import EmbeddingEvidence
from visionset.server.embedding_models import EmbeddingModelOut

_FORBID = ConfigDict(extra="forbid")


class RegionExtractionOut(BaseModel):
    """The region extraction rule the evidence was judged under."""

    model_config = _FORBID

    context_margin: float
    min_side: int
    square: bool
    mask_outside: bool


class EmbeddingProvenanceOut(BaseModel):
    """How many stored vectors one model, revision and preprocessing produced."""

    model_config = _FORBID

    model_id: str
    revision: str
    preprocessing_hash: str
    vectors: int


class StaleEmbeddingOut(BaseModel):
    """A stored vector whose key no subject would get now, and why."""

    model_config = _FORBID

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    kind: str
    #: `model_changed`, `annotation_gone`, `occurrence_changed`, `region_changed` or
    #: `content_changed`.
    reason: str


class EmbeddingEvidenceOut(BaseModel):
    """The trunk's stored vectors judged against one model and region rule. Changes nothing."""

    model_config = _FORBID

    version: int
    subject_id: str
    model: EmbeddingModelOut
    extraction: RegionExtractionOut
    #: Members; `assets_current`, `assets_stale_only` and `assets_without` partition them.
    assets: int
    assets_current: int
    assets_stale_only: int
    assets_without: int
    #: 2D regions of confirmed images with pixels to crop: what embedding would compute today.
    regions_eligible: int
    regions_current: int
    vectors_stored: int
    vectors_stale: int
    provenance: list[EmbeddingProvenanceOut]
    #: At most 20, by asset id then key; `stale_total` is the true count.
    stale: list[StaleEmbeddingOut]
    stale_total: int
    truncated: bool

    @classmethod
    def of(cls, evidence: EmbeddingEvidence) -> Self:
        return cls.model_validate(evidence.model_dump(mode="json"))
