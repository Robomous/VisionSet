# usage: from visionset.kernel.domain import AnalyticsComparisonQuery, AnalyticsComparison
"""Two analytics sides measured by one metric, and what differs between them.

A side is a dataset's trunk, a release, or a selection token, which narrows its own scope to
the assets the token resolves to. Each side is answered by the ordinary query unchanged, and the
comparison then says whether the two answers can be compared at all, which bucket values moved,
and which assets the two sides share. An incompatibility is reported, never smoothed over.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.kernel.domain.analytics import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_MAX_BINS,
    ANALYTICS_MIN_BINS,
    ANALYTICS_SCHEMA_VERSION,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    GeometryThresholds,
    SelectionRef,
    decode_token,
    encode_token,
)
from visionset.kernel.domain.embedding import EmbeddingModel


class AnalyticsComparisonSide(BaseModel):
    """One side: a scope (a dataset's trunk or a release), or a selection token. Exactly one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: AnalyticsScopeRef | None = None
    selection: str | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> AnalyticsComparisonSide:
        if (self.scope is None) == (self.selection is None):
            raise ValueError("a comparison side names exactly one of a scope or a selection")
        return self


class AnalyticsComparisonQuery(BaseModel):
    """One metric over two sides, with the knobs both sides share."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    baseline: AnalyticsComparisonSide
    proposed: AnalyticsComparisonSide
    metric: AnalyticsMetric
    filters: AnalyticsFilters = AnalyticsFilters()
    group_by: AnalyticsGroupBy | None = None
    bins: int = Field(default=ANALYTICS_DEFAULT_BINS, ge=ANALYTICS_MIN_BINS, le=ANALYTICS_MAX_BINS)
    mode: AnalyticsMode = AnalyticsMode.READ
    embedding_model: EmbeddingModel | None = None
    geometry_thresholds: GeometryThresholds = GeometryThresholds()
    #: The project both sides must belong to, for a caller that named one.
    project: UUID | None = None


class AnalyticsIncompatibility(BaseModel):
    """One reason the two sides cannot be compared bucket for bucket, as each side has it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field: str
    baseline: str | None
    proposed: str | None


class AnalyticsDelta(BaseModel):
    """One bucket on both sides, by key and facet: ``delta`` is proposed minus baseline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    facet: str | None = None
    baseline: int | float | None
    proposed: int | float | None
    delta: int | float | None


class AnalyticsOverlap(BaseModel):
    """The assets the two sides hold in common, and those only one of them holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    shared: SelectionRef
    only_baseline: SelectionRef
    only_proposed: SelectionRef


class AnalyticsComparison(BaseModel):
    """Both sides' unchanged answers, whether they compare, the bucket deltas, and the overlap."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int = ANALYTICS_SCHEMA_VERSION
    metric: AnalyticsMetric
    baseline: AnalyticsResult
    proposed: AnalyticsResult
    compatible: bool
    incompatibilities: tuple[AnalyticsIncompatibility, ...] = ()
    deltas: tuple[AnalyticsDelta, ...] = ()
    overlap: AnalyticsOverlap


class OverlapPart(StrEnum):
    SHARED = "shared"
    ONLY = "only"


class ComparisonSideRef(BaseModel):
    """A side's population inside an overlap token: its scope, revision, and narrowing token."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: AnalyticsScopeKind
    id: UUID
    revision: str
    within: str | None = Field(default=None, exclude_if=lambda value: value is None)


class OverlapPayload(BaseModel):
    """What an overlap token carries: ``side``'s assets that ``other`` holds, or does not."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    v: int = 1
    overlap: OverlapPart
    side: ComparisonSideRef
    other: ComparisonSideRef


def overlap_token(payload: OverlapPayload) -> str:
    return encode_token(payload.model_dump(mode="json"))


def read_overlap(token: str) -> OverlapPayload | None:
    document = decode_token(token)
    if not isinstance(document, dict) or "overlap" not in document:
        return None
    try:
        return OverlapPayload.model_validate(document)
    except ValidationError:
        return None
