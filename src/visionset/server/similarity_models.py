# usage: from visionset.server.similarity_models import SimilaritySearchBody, SimilaritySearchOut
"""Similarity search on the wire: a search by an embedded asset or region, and one page of it.

Beside ``embedding_models.py`` rather than in it, because it reuses the analytics filter body,
which itself imports ``embedding_models``. A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    SIMILARITY_DEFAULT_LIMIT,
    SIMILARITY_MAX_LIMIT,
    AnalyticsFilters,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingSubjectKind,
    SimilarityQuery,
    SimilarityResult,
)
from visionset.server.analytics_models import AnalyticsFiltersBody
from visionset.server.embedding_evidence_models import RegionExtractionOut
from visionset.server.embedding_models import EmbeddingModelOut, RegionExtractionFields

_FORBID = ConfigDict(extra="forbid")


class SimilaritySearchBody(RegionExtractionFields):
    """Search by an asset or an annotation's region that has a current vector, or by text."""

    #: The asset whose whole-image vector to search with. Name this or `annotation_id`.
    asset_id: UUID | None = None
    #: The annotation whose region vector to search with; regions are searched by regions.
    annotation_id: UUID | None = None
    #: A check: the frame occurrence the annotation is observed at now.
    occurrence_id: UUID | None = None
    #: Search by this English description instead of an asset or annotation.
    text: str | None = None
    #: What a text search ranks, `asset` (default) or `region`. Text only.
    kind: EmbeddingSubjectKind | None = None
    #: Search this release's images instead of the dataset's trunk. Asset searches only.
    release_id: UUID | None = None
    filters: AnalyticsFiltersBody = AnalyticsFiltersBody()
    #: Leave the subject's own asset, or its own region, out of the results.
    exclude_self: bool = True
    limit: int = Field(default=SIMILARITY_DEFAULT_LIMIT, ge=1, le=SIMILARITY_MAX_LIMIT)
    #: The previous page's `next_cursor`.
    cursor: str | None = None

    def to_query(self) -> SimilarityQuery:
        return SimilarityQuery.checked(
            asset_id=self.asset_id,
            annotation_id=self.annotation_id,
            occurrence_id=self.occurrence_id,
            text=self.text,
            kind=self.kind,
            scope=None
            if self.release_id is None
            else AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=self.release_id),
            filters=AnalyticsFilters.model_validate(self.filters.model_dump()),
            exclude_self=self.exclude_self,
            extraction=self.extraction(),
            limit=self.limit,
            cursor=self.cursor,
        )


class SimilarityScopeOut(BaseModel):
    """What was searched: the project's dataset trunk or one of its releases."""

    model_config = _FORBID

    kind: AnalyticsScopeKind
    id: UUID


class SimilarityHitOut(BaseModel):
    """A candidate and its score; a region on a frame occurrence names it."""

    model_config = _FORBID

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    score: float


class TextQueryOut(BaseModel):
    """The text searched with, the text side that encoded it, and the limits it is read under."""

    model_config = _FORBID

    text: str
    model: EmbeddingModelOut
    #: The one language evaluated: `en`.
    language: str
    limits: str


class SimilaritySearchOut(BaseModel):
    """One page of the candidates nearest the subject, best first. Changes nothing."""

    model_config = _FORBID

    #: The identity of the index that ranked them: its spec and every vector it held.
    identity: str
    version: int
    #: `cosine`.
    metric: str
    #: What `score` means: cosine in [-1, 1], higher is closer.
    score: str
    model: EmbeddingModelOut
    #: The region rule, for a region search; null for an asset search.
    extraction: RegionExtractionOut | None
    #: `asset` or `region`.
    subject_kind: str
    #: The text query, for a text search; null otherwise.
    text: TextQueryOut | None
    scope: SimilarityScopeOut
    evidence_revision: str
    #: Current vectors the index held; `considered` passed the scope, filters and `exclude_self`.
    size: int
    considered: int
    #: Ties fall by asset id, annotation id, occurrence id, then key.
    hits: list[SimilarityHitOut]
    next_cursor: str | None

    @classmethod
    def of(cls, result: SimilarityResult) -> Self:
        return cls.model_validate(result.model_dump(mode="json"))
