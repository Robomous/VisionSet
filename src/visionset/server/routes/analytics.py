# usage: from visionset.server.routes import analytics
"""Dataset analytics: the metric catalogue, queries over a dataset or a release, and selections.

A query is a ``POST`` because its filters are a document, not because it writes. Two
routes here write: ``POST /analytics/selections/{token}/corrections`` and
``POST /analytics/vector-comparison-jobs``. Handlers are ``def``, not ``async def``, for the
reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query, Response, status

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    AnalyticsEmbeddingModel,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingModel,
)
from visionset.kernel.services import (
    AnalyticsService,
    BatchService,
    CorrectionService,
    DatasetService,
    JobService,
    VectorComparisonService,
    WorkspaceService,
)
from visionset.server.analytics_models import (
    AnalyticsComparisonBody,
    AnalyticsComparisonOut,
    AnalyticsMetricInfoOut,
    AnalyticsMetricPage,
    AnalyticsQueryBody,
    AnalyticsResultOut,
    CorrectionLeftOutOut,
    CorrectionPlanOut,
    CreatedCorrectionsOut,
    OccurrenceRefPage,
    SelectionCorrectionBody,
    VectorComparisonBody,
    VectorComparisonStatusOut,
)
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import BackgroundJobOut, BatchOut, OffsetQuery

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

    An unserved metric is `status=unavailable` with a reason, never an error. Over more
    vectors than a query compares, with no kept comparison, `split_leakage` with an
    `embedding_model` is available but counts identical content only, with `coverage.measured`
    0 and a `reason`: never read that as no near-duplicate leakage. Limits and refusals:
    `docs/content/analytics.md`.
    """
    query = body.to_query(AnalyticsScopeKind.DATASET, dataset_id, _model(workspace, body))
    return AnalyticsResultOut.of(AnalyticsService(workspace).query(query))


@release_router.post("/query", responses=documented(404))
def query_release_analytics(
    workspace: WorkspaceDep, release_id: UUID, body: AnalyticsQueryBody
) -> AnalyticsResultOut:
    """Measure one metric over a release's frozen contents. Read-only: nothing is written.

    An unserved metric is `status=unavailable` with a reason, never an error. Over more
    vectors than a query compares, with no kept comparison, `split_leakage` with an
    `embedding_model` is available but counts identical content only, with `coverage.measured`
    0 and a `reason`: never read that as no near-duplicate leakage. Limits and refusals:
    `docs/content/analytics.md`.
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


@router.get("/vector-comparison", responses=documented(404))
def get_vector_comparison(
    workspace: WorkspaceDep,
    scope_kind: Annotated[
        AnalyticsScopeKind, Query(description="`dataset` or `release`; `view` is refused.")
    ],
    scope_id: Annotated[UUID, Query(description="The dataset's or the release's id.")],
    embedding_model: Annotated[
        AnalyticsEmbeddingModel, Query(description="Whose stored vectors: `curated`.")
    ] = AnalyticsEmbeddingModel.CURATED,
) -> VectorComparisonStatusOut:
    """How many current vectors a scope holds, and whether their comparison is kept. Read-only.

    With `compared` true, `diversity` and `split_leakage` answer over any number of the scope's
    vectors. `job` is the latest background comparison of this scope and model, live or settled,
    whatever vectors it was for, or `null`. A `view` scope is 422 `ANALYTICS_SCOPE_UNSUPPORTED`.
    """
    scope = AnalyticsScopeRef(kind=scope_kind, id=scope_id)
    model = workspace_embedder(workspace).model
    return VectorComparisonStatusOut.of(VectorComparisonService(workspace).status(scope, model))


@router.post(
    "/vector-comparison-jobs", status_code=status.HTTP_202_ACCEPTED, responses=documented(404)
)
def launch_vector_comparison(
    workspace: WorkspaceDep, runner: RunnerDep, response: Response, body: VectorComparisonBody
) -> BackgroundJobOut:
    """Queue a comparison of every two current vectors of a scope, and answer at once.

    The remedy for `diversity` and `split_leakage` over more vectors than a query compares. Poll
    the job the `Location` header names; `processed` and `total` count pairs. A launch while a
    comparison of the same vectors is live answers that one. Cancelling, or a crash, keeps
    nothing, and one whose vectors change while it runs fails `VECTOR_COMPARISON_SUPERSEDED`.
    More than 10,000 current vectors are 422 `EMBEDDING_INVALID`, and a `view` scope is 422
    `ANALYTICS_SCOPE_UNSUPPORTED`; neither queues anything.
    """
    model = workspace_embedder(workspace).model
    job = VectorComparisonService(workspace).launch(body.to_scope(), model)
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


@router.get("/selections/{token}/occurrences", responses=documented(404, 409))
def list_selection_occurrences(
    workspace: WorkspaceDep,
    token: str,
    limit: SelectionLimitQuery = ANALYTICS_DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> OccurrenceRefPage:
    """The occurrences behind a selection token, by source then position. Read-only.

    Sources come in registration order, then the assets in no clip or sequence.
    A token minted before its scope's evidence changed is refused as stale. Refusals:
    `docs/content/analytics.md`.
    """
    page = AnalyticsService(workspace).resolve_selection(token, limit=limit, offset=offset)
    return OccurrenceRefPage.of(page)


@router.get("/selections/{token}/correction-plan", responses=documented(404, 409))
def get_selection_correction_plan(
    workspace: WorkspaceDep,
    token: str,
    name: Annotated[str, Query(description="What to call the corrections.")],
) -> CorrectionPlanOut:
    """What sending this selection to correction would create and leave out. Read-only.

    One draft per batch the assets came from. A selection with nothing to correct answers
    `can_create` false, not an error. Reasons: `docs/content/batches.md`.
    """
    return CorrectionPlanOut.of(CorrectionService(workspace).plan(token, name))


@router.post("/selections/{token}/corrections", status_code=201, responses=documented(404, 409))
def create_selection_corrections(
    workspace: WorkspaceDep, token: str, body: SelectionCorrectionBody
) -> CreatedCorrectionsOut:
    """Create a draft correction batch per batch the selected assets came from.

    Judged again when called, and written together or not at all; no release is changed.
    409 `NOTHING_TO_CORRECT` when every asset is left out, as a repeated call finds. Reasons:
    `docs/content/batches.md`.
    """
    created = CorrectionService(workspace).create(token, body.name)
    batches, jobs = BatchService(workspace), JobService(workspace)
    project_id = created.batches[0].project_id
    promoted = DatasetService(workspace).promoted_asset_ids(project_id)
    modalities = batches.modalities(project_id)
    return CreatedCorrectionsOut(
        batches=[
            BatchOut.of(
                batch,
                jobs.batch_progress(batch.id),
                promoted=promoted,
                pre_label_run=None,
                modalities=modalities.get(batch.id, ()),
            )
            for batch in created.batches
        ],
        left_out=[CorrectionLeftOutOut.of(one) for one in created.left_out],
    )


def _model(workspace: WorkspaceService, body: AnalyticsQueryBody) -> EmbeddingModel | None:
    return None if body.embedding_model is None else workspace_embedder(workspace).model
