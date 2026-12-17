# usage: from visionset.server.routes import analytics
"""Dataset analytics: the metric catalogue, queries over a dataset or a release, and selections.

A query is a ``POST`` because its filters are a document, not because it writes:
every route here only reads. Handlers are ``def``, not ``async def``, for the reason
``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingModel,
)
from visionset.kernel.services import AnalyticsService, WorkspaceService
from visionset.server.analytics_models import (
    AnalyticsComparisonBody,
    AnalyticsComparisonOut,
    AnalyticsMetricInfoOut,
    AnalyticsMetricPage,
    AnalyticsQueryBody,
    AnalyticsResultOut,
    OccurrenceRefPage,
)
from visionset.server.dependencies import WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import OffsetQuery

dataset_router = protected_router(prefix="/datasets/{dataset_id}/analytics", tags=["analytics"])
release_router = protected_router(prefix="/releases/{release_id}/analytics", tags=["analytics"])
router = protected_router(prefix="/analytics", tags=["analytics"])

SelectionLimitQuery = Annotated[
    int, Query(ge=1, le=ANALYTICS_MAX_LIMIT, description="How many occurrences to return.")
]


@dataset_router.get("/metrics", responses=documented(404))
def list_analytics_metrics(workspace: WorkspaceDep, dataset_id: UUID) -> AnalyticsMetricPage:
    """Every analytics metric, with its unit, groupings and whether this build computes it."""
    scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset_id)
    found = AnalyticsService(workspace).list_metrics(scope)
    return AnalyticsMetricPage(
        items=[AnalyticsMetricInfoOut.of(info) for info in found], total=len(found)
    )


@dataset_router.post("/query", responses=documented(404, 409))
def query_dataset_analytics(
    workspace: WorkspaceDep, dataset_id: UUID, body: AnalyticsQueryBody
) -> AnalyticsResultOut:
    """Measure one metric over the dataset's trunk as it stands. Read-only: nothing is written.

    An unserved metric is `status=unavailable` with a reason, never an error. Limits and
    refusals: `docs/content/analytics.md`.
    """
    query = body.to_query(AnalyticsScopeKind.DATASET, dataset_id, _model(workspace, body))
    return AnalyticsResultOut.of(AnalyticsService(workspace).query(query))


@release_router.post("/query", responses=documented(404))
def query_release_analytics(
    workspace: WorkspaceDep, release_id: UUID, body: AnalyticsQueryBody
) -> AnalyticsResultOut:
    """Measure one metric over a release's frozen contents. Read-only: nothing is written.

    An unserved metric is `status=unavailable` with a reason, never an error. Limits and
    refusals: `docs/content/analytics.md`.
    """
    query = body.to_query(AnalyticsScopeKind.RELEASE, release_id, _model(workspace, body))
    return AnalyticsResultOut.of(AnalyticsService(workspace).query(query))


@router.post("/compare", responses=documented(404, 409))
def compare_analytics(
    workspace: WorkspaceDep, body: AnalyticsComparisonBody
) -> AnalyticsComparisonOut:
    """Measure one metric over two sides of one project and compare them. Read-only.

    A side is a dataset or release `scope`, or a `selection` token that narrows its own scope.
    Each side's result is the ordinary query's, unpaged; differences that make the buckets
    incomparable are listed in `incompatibilities` and withhold every delta. Sides of two
    projects are refused, and one stale token fails the whole call. Limits and refusals:
    `docs/content/analytics.md`.
    """
    model = None if body.embedding_model is None else workspace_embedder(workspace).model
    return AnalyticsComparisonOut.of(AnalyticsService(workspace).compare(body.to_query(model)))


@router.get("/selections/{token}/occurrences", responses=documented(404, 409))
def list_selection_occurrences(
    workspace: WorkspaceDep,
    token: str,
    limit: SelectionLimitQuery = ANALYTICS_DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> OccurrenceRefPage:
    """The occurrences behind a selection token, by asset then occurrence id. Read-only.

    A token minted before its scope's evidence changed is refused as stale. Refusals:
    `docs/content/analytics.md`.
    """
    page = AnalyticsService(workspace).resolve_selection(token, limit=limit, offset=offset)
    return OccurrenceRefPage.of(page)


def _model(workspace: WorkspaceService, body: AnalyticsQueryBody) -> EmbeddingModel | None:
    return None if body.embedding_model is None else workspace_embedder(workspace).model
