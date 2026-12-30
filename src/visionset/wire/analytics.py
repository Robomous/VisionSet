# usage: from visionset.wire import analytics
"""Dataset analytics as the CLI and MCP publish them, key for key the REST API's shapes.

Beside ``wire/__init__.py`` rather than in it, because that module is already the
largest in the package. Its TypedDicts live here too rather than in ``shapes.py``,
which is at its own size. ``tests/cli/test_json_contract.py`` holds each projection
against its ``server/analytics_models.py`` partner.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset.kernel import domain
from visionset.kernel.domain import ANALYTICS_MAX_LIMIT
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.wire._moment import moment
from visionset.wire.shapes import Batch, EmbeddingModelIdentity

closed = with_config(ConfigDict(extra="forbid"))


@closed
class AnalyticsMetricInfo(TypedDict):
    name: str
    unit: str
    group_by: list[str]
    available: bool
    reason: str | None


@closed
class AnalyticsMetricPage(TypedDict):
    items: list[AnalyticsMetricInfo]
    total: int


@closed
class AnalyticsScope(TypedDict):
    kind: str
    id: str
    evidence_revision: str
    computed_at: str


@closed
class AnalyticsDenominator(TypedDict):
    name: str
    value: int


@closed
class AnalyticsCoverage(TypedDict):
    total: int
    measured: int
    missing: int
    stale: int


@closed
class AnalyticsProvenance(TypedDict):
    algorithm: str
    version: int
    params_hash: str
    thresholds: dict[str, float] | None
    embedding_model: EmbeddingModelIdentity | None


@closed
class AnalyticsHistogram(TypedDict):
    edges: list[float]
    counts: list[int]


@closed
class AnalyticsQuantiles(TypedDict):
    label_class: str | None
    split: str | None
    annotations: int
    missing: int
    assets: int
    p5: float | None
    p25: float | None
    p50: float | None
    p75: float | None
    p95: float | None


@closed
class SelectionRef(TypedDict):
    token: str
    assets: int


@closed
class AnalyticsBucket(TypedDict):
    key: str
    value: int | float
    assets: int
    per_asset: float | None
    selection: SelectionRef
    facet: str | None


@closed
class AnalyticsResult(TypedDict):
    schema_version: int
    scope: AnalyticsScope
    metric: str
    status: str
    reason: str | None
    unit: str | None
    group_by: str | None
    denominator: AnalyticsDenominator | None
    denominators: list[AnalyticsDenominator]
    coverage: AnalyticsCoverage | None
    provenance: AnalyticsProvenance | None
    buckets: list[AnalyticsBucket]
    histogram: AnalyticsHistogram | None
    quantiles: list[AnalyticsQuantiles]
    quantile_rows: int
    next_cursor: str | None
    selection: SelectionRef | None


@closed
class AnalyticsIncompatibility(TypedDict):
    field: str
    baseline: str | None
    proposed: str | None


@closed
class AnalyticsDelta(TypedDict):
    key: str
    facet: str | None
    baseline: int | float | None
    proposed: int | float | None
    delta: int | float | None


@closed
class AnalyticsOverlap(TypedDict):
    shared: SelectionRef
    only_baseline: SelectionRef
    only_proposed: SelectionRef


@closed
class AnalyticsComparison(TypedDict):
    schema_version: int
    metric: str
    baseline: AnalyticsResult
    proposed: AnalyticsResult
    compatible: bool
    incompatibilities: list[AnalyticsIncompatibility]
    deltas: list[AnalyticsDelta]
    overlap: AnalyticsOverlap


@closed
class OccurrenceRef(TypedDict):
    asset_id: str
    occurrence_id: str | None
    source_id: str | None
    position: int | None


@closed
class OccurrenceRefPage(TypedDict):
    items: list[OccurrenceRef]
    total: int
    assets: int


class SelectionWindow(BaseModel):
    """The caller's page of a selection, judged before the service is called.

    The bounds are ``AnalyticsService.resolve_selection``'s own, so a surface refuses exactly
    what the SDK refuses, and a validation error raised inside the service stays internal.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    limit: int = Field(ge=1, le=ANALYTICS_MAX_LIMIT)
    offset: int = Field(ge=0)


class PreviewMemberWindow(SelectionWindow):
    """A page of a preview's members, and the class it keeps, judged for the same reason."""

    label_class: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)


@closed
class CorrectionLeftOut(TypedDict):
    reason: str
    asset_count: int


@closed
class PlannedCorrection(TypedDict):
    parent_batch_id: str
    parent_name: str
    name: str
    asset_count: int


@closed
class CorrectionPlan(TypedDict):
    can_create: bool
    asset_count: int
    batches: list[PlannedCorrection]
    left_out: list[CorrectionLeftOut]


@closed
class CreatedCorrections(TypedDict):
    batches: list[Batch]
    left_out: list[CorrectionLeftOut]


def metric_info(value: domain.AnalyticsMetricInfo) -> AnalyticsMetricInfo:
    """One catalogue entry: unit, groupings, and whether this build computes the metric."""
    return {
        "name": value.name.value,
        "unit": value.unit,
        "group_by": [one.value for one in value.group_by],
        "available": value.available,
        "reason": value.reason,
    }


def metric_page(values: Sequence[domain.AnalyticsMetricInfo]) -> AnalyticsMetricPage:
    """The whole catalogue, in the envelope every listing uses."""
    return {"items": [metric_info(one) for one in values], "total": len(values)}


def selection_ref(value: domain.SelectionRef) -> SelectionRef:
    return {"token": value.token, "assets": value.assets}


def bucket(value: domain.AnalyticsBucket) -> AnalyticsBucket:
    return {
        "key": value.key,
        "value": value.value,
        "assets": value.assets,
        "per_asset": value.per_asset,
        "selection": selection_ref(value.selection),
        "facet": value.facet,
    }


def quantiles(value: domain.AnalyticsQuantiles) -> AnalyticsQuantiles:
    return {
        "label_class": value.label_class,
        "split": value.split,
        "annotations": value.annotations,
        "missing": value.missing,
        "assets": value.assets,
        "p5": value.p5,
        "p25": value.p25,
        "p50": value.p50,
        "p75": value.p75,
        "p95": value.p95,
    }


def result(value: domain.AnalyticsResult) -> AnalyticsResult:
    """What a query measured, over what, by which algorithm, and how completely."""
    scope = value.scope
    denominator = value.denominator
    coverage = value.coverage
    provenance = value.provenance
    histogram = value.histogram
    return {
        "schema_version": value.schema_version,
        "scope": {
            "kind": scope.kind.value,
            "id": str(scope.id),
            "evidence_revision": scope.evidence_revision,
            "computed_at": moment(scope.computed_at),
        },
        "metric": value.metric.value,
        "status": value.status.value,
        "reason": value.reason,
        "unit": value.unit,
        "group_by": None if value.group_by is None else value.group_by.value,
        "denominator": None
        if denominator is None
        else {"name": denominator.name, "value": denominator.value},
        "denominators": [{"name": one.name, "value": one.value} for one in value.denominators],
        "coverage": None
        if coverage is None
        else {
            "total": coverage.total,
            "measured": coverage.measured,
            "missing": coverage.missing,
            "stale": coverage.stale,
        },
        "provenance": None
        if provenance is None
        else {
            "algorithm": provenance.algorithm,
            "version": provenance.version,
            "params_hash": provenance.params_hash,
            "thresholds": None if provenance.thresholds is None else dict(provenance.thresholds),
            "embedding_model": None
            if provenance.embedding_model is None
            else {
                "model_id": provenance.embedding_model.model_id,
                "revision": provenance.embedding_model.revision,
                "preprocessing_hash": provenance.embedding_model.preprocessing_hash,
            },
        },
        "buckets": [bucket(one) for one in value.buckets],
        "histogram": None
        if histogram is None
        else {"edges": list(histogram.edges), "counts": list(histogram.counts)},
        "quantiles": [quantiles(one) for one in value.quantiles],
        "quantile_rows": value.quantile_rows,
        "next_cursor": value.next_cursor,
        "selection": None if value.selection is None else selection_ref(value.selection),
    }


def comparison(value: domain.AnalyticsComparison) -> AnalyticsComparison:
    """Both sides' answers, whether they compare, the bucket deltas, and the asset overlap."""
    overlap = value.overlap
    return {
        "schema_version": value.schema_version,
        "metric": value.metric.value,
        "baseline": result(value.baseline),
        "proposed": result(value.proposed),
        "compatible": value.compatible,
        "incompatibilities": [
            {"field": one.field, "baseline": one.baseline, "proposed": one.proposed}
            for one in value.incompatibilities
        ],
        "deltas": [
            {
                "key": one.key,
                "facet": one.facet,
                "baseline": one.baseline,
                "proposed": one.proposed,
                "delta": one.delta,
            }
            for one in value.deltas
        ],
        "overlap": {
            "shared": selection_ref(overlap.shared),
            "only_baseline": selection_ref(overlap.only_baseline),
            "only_proposed": selection_ref(overlap.only_proposed),
        },
    }


def occurrence_ref(value: domain.OccurrenceRef) -> OccurrenceRef:
    return {
        "asset_id": str(value.asset_id),
        "occurrence_id": None if value.occurrence_id is None else str(value.occurrence_id),
        "source_id": None if value.source_id is None else str(value.source_id),
        "position": value.position,
    }


def occurrence_page(value: domain.OccurrencePage) -> OccurrenceRefPage:
    """One page of the occurrences behind a selection; ``total`` counts them all."""
    return {
        "items": [occurrence_ref(one) for one in value.items],
        "total": value.total,
        "assets": value.assets,
    }


def left_out(values: Sequence[domain.CorrectionLeftOut]) -> list[CorrectionLeftOut]:
    return [{"reason": one.reason.value, "asset_count": one.asset_count} for one in values]


def correction_plan(value: domain.CorrectionPlan) -> CorrectionPlan:
    """What sending a selection to correction would create, and what it would leave out."""
    return {
        "can_create": value.can_create,
        "asset_count": value.asset_count,
        "batches": [
            {
                "parent_batch_id": str(one.parent_batch_id),
                "parent_name": one.parent_name,
                "name": one.name,
                "asset_count": one.asset_count,
            }
            for one in value.batches
        ],
        "left_out": left_out(value.left_out),
    }


def created_corrections(
    batches: Sequence[Batch], values: Sequence[domain.CorrectionLeftOut]
) -> CreatedCorrections:
    """The batches created, each already projected by the surface, and what was left out."""
    return {"batches": list(batches), "left_out": left_out(values)}
