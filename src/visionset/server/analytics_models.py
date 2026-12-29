# usage: from visionset.server.analytics_models import AnalyticsQueryBody, AnalyticsResultOut
"""Dataset analytics queries, results and selections on the wire.

Beside ``models.py`` rather than in it, for the reason ``signal_models.py`` is: the
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_BINS,
    ANALYTICS_MAX_FILTER_CLASSES,
    ANALYTICS_MAX_LIMIT,
    ANALYTICS_MIN_BINS,
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsComparisonSide,
    AnalyticsEmbeddingModel,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMetricInfo,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsRefreshStatus,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    CorrectionLeftOut,
    CorrectionLeftOutReason,
    CorrectionPlan,
    EmbeddingModel,
    GeometryThresholds,
    GeometryType,
    OccurrencePage,
    SplitFold,
    VectorComparisonStatus,
)
from visionset.server.embedding_models import EmbeddingModelOut
from visionset.server.models import WIRE_TEXT_MAX_LENGTH, BackgroundJobOut, BatchOut
from visionset.server.page import Page

_FLAGS = GeometryThresholds()
ClassName = Annotated[str, Field(min_length=1, max_length=WIRE_TEXT_MAX_LENGTH)]


class AnalyticsFiltersBody(BaseModel):
    """Narrow what is counted. An empty list does not filter."""

    model_config = ConfigDict(extra="forbid")

    classes: list[ClassName] = Field(default=[], max_length=ANALYTICS_MAX_FILTER_CLASSES)
    geometry_kinds: list[GeometryType] = Field(default=[], max_length=len(GeometryType))
    splits: list[SplitFold] = Field(default=[], max_length=3)


class GeometryThresholdsBody(BaseModel):
    """What `geometry_anomaly` flags. Any other grouping ignores it."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    min_relative_area: float = Field(default=_FLAGS.min_relative_area, ge=0.0, le=1.0)
    max_aspect_ratio: float = Field(default=_FLAGS.max_aspect_ratio, ge=1.0, le=1000.0)


class AnalyticsQueryBody(BaseModel):
    """One metric over this scope. Read-only whatever the mode."""

    model_config = ConfigDict(extra="forbid")

    metric: AnalyticsMetric
    filters: AnalyticsFiltersBody = AnalyticsFiltersBody()
    group_by: AnalyticsGroupBy | None = None
    bins: int = Field(default=ANALYTICS_DEFAULT_BINS, ge=ANALYTICS_MIN_BINS, le=ANALYTICS_MAX_BINS)
    limit: int = Field(default=ANALYTICS_DEFAULT_LIMIT, ge=1, le=ANALYTICS_MAX_LIMIT)
    cursor: str | None = None
    mode: AnalyticsMode = AnalyticsMode.READ
    #: The vectors `diversity` and `split_leakage` compare: `curated`, the model
    #: `GET /datasets/{dataset_id}/embeddings` judges. Omitted, no vector is read.
    embedding_model: AnalyticsEmbeddingModel | None = None
    geometry_thresholds: GeometryThresholdsBody = GeometryThresholdsBody()

    def to_query(
        self, kind: AnalyticsScopeKind, scope_id: UUID, model: EmbeddingModel | None = None
    ) -> AnalyticsQuery:
        return AnalyticsQuery(
            scope=AnalyticsScopeRef(kind=kind, id=scope_id),
            metric=self.metric,
            filters=AnalyticsFilters.model_validate(self.filters.model_dump()),
            group_by=self.group_by,
            bins=self.bins,
            limit=self.limit,
            cursor=self.cursor,
            mode=self.mode,
            embedding_model=model,
            geometry_thresholds=GeometryThresholds(**self.geometry_thresholds.model_dump()),
        )


class AnalyticsScopeBody(BaseModel):
    """A dataset's trunk or a release, by id."""

    model_config = ConfigDict(extra="forbid")

    kind: AnalyticsScopeKind
    id: UUID


class AnalyticsComparisonSideBody(BaseModel):
    """One side: a `scope`, or a `selection` token that narrows its own scope. Exactly one."""

    model_config = ConfigDict(extra="forbid")

    scope: AnalyticsScopeBody | None = None
    selection: str | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.scope is None) == (self.selection is None):
            raise ValueError("a comparison side names exactly one of a scope or a selection")
        return self

    def to_side(self) -> AnalyticsComparisonSide:
        if self.scope is None:
            return AnalyticsComparisonSide(selection=self.selection)
        return AnalyticsComparisonSide(
            scope=AnalyticsScopeRef(kind=self.scope.kind, id=self.scope.id)
        )


class AnalyticsComparisonBody(BaseModel):
    """One metric over two sides of one project. Read-only whatever the mode."""

    model_config = ConfigDict(extra="forbid")

    baseline: AnalyticsComparisonSideBody
    proposed: AnalyticsComparisonSideBody
    metric: AnalyticsMetric
    filters: AnalyticsFiltersBody = AnalyticsFiltersBody()
    group_by: AnalyticsGroupBy | None = None
    bins: int = Field(default=ANALYTICS_DEFAULT_BINS, ge=ANALYTICS_MIN_BINS, le=ANALYTICS_MAX_BINS)
    mode: AnalyticsMode = AnalyticsMode.READ
    #: The vectors `diversity` and `split_leakage` compare on each side: `curated`.
    embedding_model: AnalyticsEmbeddingModel | None = None
    geometry_thresholds: GeometryThresholdsBody = GeometryThresholdsBody()

    def to_query(self, model: EmbeddingModel | None = None) -> AnalyticsComparisonQuery:
        return AnalyticsComparisonQuery(
            baseline=self.baseline.to_side(),
            proposed=self.proposed.to_side(),
            metric=self.metric,
            filters=AnalyticsFilters.model_validate(self.filters.model_dump()),
            group_by=self.group_by,
            bins=self.bins,
            mode=self.mode,
            embedding_model=model,
            geometry_thresholds=GeometryThresholds(**self.geometry_thresholds.model_dump()),
        )


class AnalyticsMetricInfoOut(BaseModel):
    name: AnalyticsMetric
    unit: str
    group_by: list[AnalyticsGroupBy]
    available: bool
    reason: str | None

    @classmethod
    def of(cls, info: AnalyticsMetricInfo) -> Self:
        return cls.model_validate(info.model_dump(mode="json"))


class AnalyticsMetricPage(Page[AnalyticsMetricInfoOut]):
    """The analytics catalogue; an unavailable metric says why."""


class AnalyticsScopeOut(BaseModel):
    kind: AnalyticsScopeKind
    id: UUID
    evidence_revision: str
    computed_at: datetime


class AnalyticsDenominatorOut(BaseModel):
    name: str
    value: int


class AnalyticsCoverageOut(BaseModel):
    """Assets for most metrics; annotations, model labels or vectors where a metric says so."""

    total: int
    measured: int
    missing: int
    stale: int


class AnalyticsProvenanceOut(BaseModel):
    algorithm: str
    version: int
    params_hash: str
    thresholds: dict[str, float] | None
    embedding_model: EmbeddingModelOut | None


class AnalyticsHistogramOut(BaseModel):
    edges: list[float]
    counts: list[int]


class AnalyticsQuantilesOut(BaseModel):
    """One class and fold; a null `label_class` or `split` is all of them together."""

    label_class: str | None
    split: SplitFold | None
    annotations: int
    missing: int
    assets: int
    p5: float | None
    p25: float | None
    p50: float | None
    p75: float | None
    p95: float | None


class SelectionRefOut(BaseModel):
    """Resolve at `GET /analytics/selections/{token}/occurrences`. Not an authorization."""

    token: str
    assets: int


class AnalyticsBucketOut(BaseModel):
    """`facet` is a metric's second key: a review state, or a review-queue reason; else null."""

    key: str
    value: int | float
    assets: int
    per_asset: float | None
    selection: SelectionRefOut
    facet: str | None


class AnalyticsResultOut(BaseModel):
    """What a query measured, over what, by which algorithm, and how completely."""

    schema_version: int
    scope: AnalyticsScopeOut
    metric: AnalyticsMetric
    status: AnalyticsStatus
    reason: str | None
    unit: str | None
    group_by: AnalyticsGroupBy | None
    denominator: AnalyticsDenominatorOut | None
    denominators: list[AnalyticsDenominatorOut]
    coverage: AnalyticsCoverageOut | None
    provenance: AnalyticsProvenanceOut | None
    buckets: list[AnalyticsBucketOut]
    histogram: AnalyticsHistogramOut | None
    quantiles: list[AnalyticsQuantilesOut]
    quantile_rows: int
    next_cursor: str | None
    selection: SelectionRefOut | None

    @classmethod
    def of(cls, result: AnalyticsResult) -> Self:
        return cls.model_validate(result.model_dump(mode="json"))


class AnalyticsIncompatibilityOut(BaseModel):
    """One reason the sides do not compare bucket for bucket, rendered as each side has it."""

    field: str
    baseline: str | None
    proposed: str | None


class AnalyticsDeltaOut(BaseModel):
    """`delta` is proposed minus baseline; null when a side lacks the cell or they do not compare.

    A row is one bucket `key` and `facet`, the metric's second key or null.
    """

    key: str
    facet: str | None
    baseline: int | float | None
    proposed: int | float | None
    delta: int | float | None


class AnalyticsOverlapOut(BaseModel):
    shared: SelectionRefOut
    only_baseline: SelectionRefOut
    only_proposed: SelectionRefOut


class AnalyticsComparisonOut(BaseModel):
    """Both sides' unchanged results, whether they compare, the deltas, and the asset overlap."""

    schema_version: int
    metric: AnalyticsMetric
    baseline: AnalyticsResultOut
    proposed: AnalyticsResultOut
    compatible: bool
    incompatibilities: list[AnalyticsIncompatibilityOut]
    deltas: list[AnalyticsDeltaOut]
    overlap: AnalyticsOverlapOut

    @classmethod
    def of(cls, comparison: AnalyticsComparison) -> Self:
        return cls.model_validate(comparison.model_dump(mode="json"))


class OccurrenceRefOut(BaseModel):
    asset_id: UUID
    occurrence_id: UUID | None
    source_id: UUID | None
    position: int | None


class OccurrenceRefPage(Page[OccurrenceRefOut]):
    """Occurrences behind a selection, by source then position; `assets` counts them once each."""

    assets: int

    @classmethod
    def of(cls, page: OccurrencePage) -> Self:
        return cls.model_validate(page.model_dump(mode="json"))


class SelectionCorrectionBody(BaseModel):
    """What to call the corrections. Several batches get their parent's name appended."""

    model_config = ConfigDict(extra="forbid")

    name: str


class CorrectionLeftOutOut(BaseModel):
    """Selected assets that get no correction, counted under the first reason that applies."""

    reason: CorrectionLeftOutReason
    asset_count: int

    @classmethod
    def of(cls, one: CorrectionLeftOut) -> Self:
        return cls(reason=one.reason, asset_count=one.asset_count)


class PlannedCorrectionOut(BaseModel):
    """One batch that would be created: its final name, and the batch it would correct."""

    parent_batch_id: UUID
    parent_name: str
    name: str
    asset_count: int


class CorrectionPlanOut(BaseModel):
    """What sending a selection to correction would create and leave out.

    `asset_count` is the whole selection; `can_create` says whether creating is accepted now.
    """

    can_create: bool
    asset_count: int
    batches: list[PlannedCorrectionOut]
    left_out: list[CorrectionLeftOutOut]

    @classmethod
    def of(cls, plan: CorrectionPlan) -> Self:
        return cls(
            can_create=plan.can_create,
            asset_count=plan.asset_count,
            batches=[PlannedCorrectionOut(**one.model_dump()) for one in plan.batches],
            left_out=[CorrectionLeftOutOut.of(one) for one in plan.left_out],
        )


class CreatedCorrectionsOut(BaseModel):
    """The draft batches a selection became, and what was left out of them."""

    batches: list[BatchOut]
    left_out: list[CorrectionLeftOutOut]


class VectorComparisonBody(BaseModel):
    """The dataset's trunk or release whose stored vectors to compare, and the model of them."""

    model_config = ConfigDict(extra="forbid")

    scope: AnalyticsScopeBody
    embedding_model: AnalyticsEmbeddingModel = AnalyticsEmbeddingModel.CURATED

    def to_scope(self) -> AnalyticsScopeRef:
        return AnalyticsScopeRef(kind=self.scope.kind, id=self.scope.id)


class ComparedScopeOut(BaseModel):
    kind: AnalyticsScopeKind
    id: UUID


class VectorComparisonStatusOut(BaseModel):
    """The vectors a scope holds now, whether they are compared, and the latest background run."""

    scope: ComparedScopeOut
    model: EmbeddingModelOut
    revision: str
    vectors: int
    stale: int
    missing: int
    max_vectors: int
    compared: bool
    job: BackgroundJobOut | None

    @classmethod
    def of(cls, status: VectorComparisonStatus) -> Self:
        return cls(
            scope=ComparedScopeOut(kind=status.scope.kind, id=status.scope.id),
            model=EmbeddingModelOut.of(status.model),
            revision=status.revision,
            vectors=status.vectors,
            stale=status.stale,
            missing=status.missing,
            max_vectors=status.max_vectors,
            compared=status.compared,
            job=None if status.job is None else BackgroundJobOut.of(status.job),
        )


class AnalyticsRefreshStatusOut(BaseModel):
    """A dataset's kept analytics answers and its latest refresh."""

    dataset_id: UUID
    answers: int
    kept: int
    current: bool
    computed_at: datetime | None
    job: BackgroundJobOut | None

    @classmethod
    def of(cls, status: AnalyticsRefreshStatus) -> Self:
        return cls(
            dataset_id=status.dataset_id,
            answers=status.answers,
            kept=status.kept,
            current=status.current,
            computed_at=status.computed_at,
            job=None if status.job is None else BackgroundJobOut.of(status.job),
        )
