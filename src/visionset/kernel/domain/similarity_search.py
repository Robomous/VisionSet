# usage: from visionset.kernel.domain import SimilarityQuery, SimilarityResult, SimilaritySubject
"""Similarity search: the dataset images or regions nearest one that is already embedded.

A query names its subject by reference, an asset or an annotation of the project, never by
bytes: the subject's own current stored vector is the query vector. An asset is compared with
asset vectors and a region with region vectors, never across. The ranking is the exact vector
index's (``vector_index``): cosine in ``[-1, 1]``, higher is closer, ties by asset, annotation,
occurrence and key. Filters narrow the candidates before anything is ranked.
"""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.analytics import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    AnalyticsFilters,
    AnalyticsScopeRef,
)
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_region import DEFAULT_REGION_EXTRACTION, RegionExtraction
from visionset.kernel.domain.vector_index import VectorHit, VectorMetric
from visionset.kernel.errors import EmbeddingInvalid

SIMILARITY_DEFAULT_LIMIT: Final = ANALYTICS_DEFAULT_LIMIT
SIMILARITY_MAX_LIMIT: Final = ANALYTICS_MAX_LIMIT
#: The deepest rank a search pages to; a page that reaches it carries no cursor.
SIMILARITY_MAX_DEPTH: Final = 1000
SIMILARITY_SCORE: Final = (
    "cosine of the stored vectors, from -1 to 1; higher is closer, 1 is the same direction"
)


class SimilaritySubject(BaseModel):
    """What a search is like: one asset, or one annotation's region.

    ``occurrence_id`` is a consistency check on a region: the frame occurrence its annotation
    is observed at now.

    Raises:
        EmbeddingInvalid: both or neither of ``asset_id`` and ``annotation_id``, or an
            ``occurrence_id`` without an annotation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID | None = None
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None

    def model_post_init(self, __context: object) -> None:
        if (self.asset_id is None) == (self.annotation_id is None):
            raise EmbeddingInvalid("a search names one asset or one annotation, not both or none")
        if self.occurrence_id is not None and self.annotation_id is None:
            raise EmbeddingInvalid("an occurrence narrows an annotation's region, not an asset")

    @property
    def kind(self) -> EmbeddingSubjectKind:
        if self.asset_id is not None:
            return EmbeddingSubjectKind.ASSET
        return EmbeddingSubjectKind.REGION


class SimilarityQuery(BaseModel):
    """One search: its subject, the scope and filters candidates must pass, and a page.

    ``scope`` is the project's dataset trunk when omitted. ``exclude_self`` drops the subject's
    own asset from an asset search, and the subject's own vector from a region search.
    ``extraction`` is the region rule, read only for a region subject.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: SimilaritySubject
    scope: AnalyticsScopeRef | None = None
    filters: AnalyticsFilters = AnalyticsFilters()
    exclude_self: bool = True
    extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION
    limit: int = Field(default=SIMILARITY_DEFAULT_LIMIT, ge=1, le=SIMILARITY_MAX_LIMIT)
    cursor: str | None = None

    @classmethod
    def checked(
        cls,
        asset_id: UUID | None = None,
        annotation_id: UUID | None = None,
        occurrence_id: UUID | None = None,
        **fields: Any,
    ) -> SimilarityQuery:
        """A query validated in the order every surface refuses in: its knobs, then its subject.

        Raises:
            ValidationError: a knob out of range or of the wrong shape.
            EmbeddingInvalid: what :class:`SimilaritySubject` refuses.
        """
        knobs = cls.model_validate({"subject": _ANY_SUBJECT, **fields})
        subject = SimilaritySubject(
            asset_id=asset_id, annotation_id=annotation_id, occurrence_id=occurrence_id
        )
        return knobs.model_copy(update={"subject": subject})

    def params(self, scope: AnalyticsScopeRef, model: EmbeddingModel) -> dict[str, Any]:
        """Everything that shapes the ranking and the pages, ``scope`` as resolved."""
        region = self.subject.kind is EmbeddingSubjectKind.REGION
        return {
            "subject": self.subject.model_dump(mode="json"),
            "scope": scope.model_dump(mode="json"),
            "filters": self.filters.model_dump(mode="json"),
            "exclude_self": self.exclude_self,
            "extraction": self.extraction.model_dump(mode="json") if region else None,
            "model": model.model_dump(mode="json"),
            "limit": self.limit,
        }


_ANY_SUBJECT: Final = SimilaritySubject(asset_id=UUID(int=0))


class SimilarityResult(BaseModel):
    """One page of the candidates nearest the subject, best first.

    ``identity`` and ``version`` name the index that ranked them; ``size`` counts its
    vectors, all current, and ``considered`` those the scope, the filters and ``exclude_self``
    let through. ``evidence_revision`` is the scope's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    identity: str
    version: int
    metric: VectorMetric
    score: str = SIMILARITY_SCORE
    model: EmbeddingModel
    extraction: RegionExtraction | None
    subject_kind: EmbeddingSubjectKind
    scope: AnalyticsScopeRef
    evidence_revision: str
    size: int = Field(ge=0)
    considered: int = Field(ge=0)
    hits: tuple[VectorHit, ...]
    next_cursor: str | None = None
