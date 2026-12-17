# usage: from visionset.server.near_duplicate_models import NearDuplicateBody, NearDuplicatesOut
"""Near-duplicate evidence on the wire: what to compare, and the exact and near groups found.

A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    NEAR_DUPLICATE_MAX_CANDIDATES,
    NEAR_DUPLICATE_MAX_LIMIT,
    NEAR_DUPLICATE_MIN_THRESHOLD,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingSubjectKind,
    NearDuplicateQuery,
    NearDuplicateReport,
)
from visionset.server.embedding_evidence_models import RegionExtractionOut
from visionset.server.embedding_models import EmbeddingModelOut, RegionExtractionFields
from visionset.server.similarity_models import SimilarityScopeOut

_FORBID = ConfigDict(extra="forbid")


class NearDuplicateBody(RegionExtractionFields):
    """Compare the dataset's images, or its regions, by their current stored vectors."""

    #: `asset` compares whole images; `region` compares 2D labels' regions.
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET
    #: Compare this release's images instead of the dataset's trunk. Images only.
    release_id: UUID | None = None
    #: The lowest cosine two vectors may have and be near duplicates: 0.5 to 1.
    threshold: float = Field(
        default=NEAR_DUPLICATE_DEFAULT_THRESHOLD, ge=NEAR_DUPLICATE_MIN_THRESHOLD, le=1.0
    )
    #: How many nearest vectors each vector retrieves.
    candidates: int = Field(
        default=NEAR_DUPLICATE_DEFAULT_CANDIDATES, ge=1, le=NEAR_DUPLICATE_MAX_CANDIDATES
    )
    #: The most exact groups, near groups and bridges returned, each.
    limit: int = Field(default=NEAR_DUPLICATE_DEFAULT_LIMIT, ge=1, le=NEAR_DUPLICATE_MAX_LIMIT)

    def to_query(self) -> NearDuplicateQuery:
        return NearDuplicateQuery(
            kind=self.kind,
            scope=None
            if self.release_id is None
            else AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=self.release_id),
            threshold=self.threshold,
            candidates=self.candidates,
            extraction=self.extraction(),
            limit=self.limit,
        )


class NearDuplicateSubjectOut(BaseModel):
    """One compared vector: an image, or a region on a frame occurrence when it names one."""

    model_config = _FORBID

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None


class NearDuplicatePairOut(BaseModel):
    """Two compared vectors and their cosine."""

    model_config = _FORBID

    left: NearDuplicateSubjectOut
    right: NearDuplicateSubjectOut
    score: float


class NearDuplicateGroupOut(BaseModel):
    """Subjects every pair of which is at least the threshold, and each pair's score."""

    model_config = _FORBID

    members: list[NearDuplicateSubjectOut]
    pairs: list[NearDuplicatePairOut]
    min_score: float
    max_score: float
    #: A bridge touches a member: something near one member is not near them all.
    chained: bool


class ExactDuplicateGroupOut(BaseModel):
    """Members holding identical bytes."""

    model_config = _FORBID

    content_hash: str
    asset_ids: list[UUID]


class NearDuplicatesOut(BaseModel):
    """Exact duplicates by content digest and near duplicates by cosine. Changes nothing."""

    model_config = _FORBID

    version: int
    #: The identity of the index the candidates came from.
    identity: str
    index_version: int
    metric: str
    score: str
    model: EmbeddingModelOut
    extraction: RegionExtractionOut | None
    subject_kind: str
    scope: SimilarityScopeOut
    evidence_revision: str
    threshold: float
    candidates: int
    #: Current vectors compared, and the scope's subjects holding none.
    vectors: int
    unembedded: int
    #: Vectors whose last retrieved candidate still cleared the threshold.
    saturated: int
    exact: list[ExactDuplicateGroupOut]
    exact_total: int
    groups: list[NearDuplicateGroupOut]
    groups_total: int
    #: Pairs at least the threshold that are not inside one group.
    bridges: list[NearDuplicatePairOut]
    bridges_total: int
    truncated: bool

    @classmethod
    def of(cls, report: NearDuplicateReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))
