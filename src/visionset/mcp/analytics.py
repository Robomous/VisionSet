# usage: from visionset.mcp import analytics
"""Analytics tools: the metric catalogue, one metric over a dataset or a release, and drill-down.

Thin over ``AnalyticsService``: bounds, tokens and cursors are the domain's to judge, so a
value out of range is ``VALIDATION_ERROR`` in the ordinary envelope, as REST answers 422.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    AnalyticsComparisonQuery,
    AnalyticsEmbeddingModel,
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    GeometryType,
    SplitFold,
)
from visionset.kernel.services import (
    AnalyticsService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.mcp._errors import Refusal, from_arguments, refused
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import analytics as shapes

ScopeTag = Annotated[
    str | None,
    Field(
        description=(
            "A release tag, compared case-sensitively. Omit to read the dataset's trunk as it "
            "stands."
        )
    ),
]
Limit = Annotated[int, Field(description="How many to return: 1 to 200.")]


def _scope(workspace: WorkspaceService, project: str, tag: str | None) -> AnalyticsScopeRef:
    if tag is not None:
        release = ReleaseService(workspace).resolve(project, tag)
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
    resolved = ProjectService(workspace).resolve(project)
    dataset = ProjectService(workspace).get_dataset(resolved.id)
    return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset.id)


def list_analytics_metrics(
    project: ProjectRef, tag: ScopeTag = None
) -> shapes.AnalyticsMetricPage | Refusal:
    """List every analytics metric: its unit, its groupings, and whether this build computes it.

    A metric with `available` false says why in `reason`; querying it answers
    `status=unavailable`, not an error. Reads only.
    """
    with opened_workspace() as workspace:
        scope = _scope(workspace, project, tag)
        return shapes.metric_page(AnalyticsService(workspace).list_metrics(scope))


def query_analytics(
    project: ProjectRef,
    metric: Annotated[AnalyticsMetric, Field(description="A name from the catalogue.")],
    tag: ScopeTag = None,
    classes: Annotated[
        list[str] | None, Field(description="Count only these classes; at most 16.")
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None, Field(description="Count only these geometry kinds.")
    ] = None,
    splits: Annotated[
        list[SplitFold] | None,
        Field(description="Count only these folds of a release published with a split recipe."),
    ] = None,
    group_by: Annotated[
        str | None,
        Field(
            description=(
                "The bucket dimension: `class`, `geometry_kind`, `split`, `width`, `height`, "
                "`aspect_ratio`, `issue`, `split_pair`, `similarity` or `provenance`, as "
                "`list_analytics_metrics` lists per metric; its first when omitted, and none for "
                "a metric that lists none. Any other value is `VALIDATION_ERROR`."
            )
        ),
    ] = None,
    bins: Annotated[
        int, Field(description="Histogram bins, for metrics that have one: 2 to 64.")
    ] = ANALYTICS_DEFAULT_BINS,
    limit: Limit = ANALYTICS_DEFAULT_LIMIT,
    cursor: Annotated[
        str | None, Field(description="The previous page's `next_cursor`, to read on.")
    ] = None,
    mode: Annotated[
        AnalyticsMode,
        Field(
            description="`read` uses stored evidence; `compute` may derive from it, and "
            "decodes every image for `quality_issue_counts`."
        ),
    ] = AnalyticsMode.READ,
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        Field(
            description="The stored vectors `diversity` and `split_leakage` compare: `curated`, "
            "the model `get_embedding_evidence` judges. Omitted, no vector is read."
        ),
    ] = None,
) -> shapes.AnalyticsResult | Refusal:
    """Measure one metric over a project's dataset trunk, or over a release with `tag`.

    Read-only whatever the mode: nothing runs a model or writes. The result names its
    `unit`, `denominator`, `coverage`, `provenance` and the scope's `evidence_revision`;
    `buckets` come in the metric's order (a review queue by score, highest first), at most
    `limit` per page, with `next_cursor` for the rest; a bucket's `facet` is its second key.
    Each bucket's `selection.token`, and the result's own, resolves with
    `list_selection_occurrences`. A metric this build does not compute, a split
    grouping over a scope without folds, or `quality_issue_counts` in `read` mode, is
    `status=unavailable` with a `reason`.
    A cursor from another query is `ANALYTICS_TOKEN_INVALID`; one issued before the
    scope changed is `ANALYTICS_SELECTION_STALE`: query again.
    """
    with opened_workspace() as workspace:
        scope = _scope(workspace, project, tag)
        with from_arguments():
            query = AnalyticsQuery.model_validate(
                {
                    "scope": scope,
                    "metric": metric,
                    "filters": {
                        "classes": classes or [],
                        "geometry_kinds": geometry_kinds or [],
                        "splits": splits or [],
                    },
                    "group_by": group_by,
                    "bins": bins,
                    "limit": limit,
                    "cursor": cursor,
                    "mode": mode,
                    "embedding_model": None
                    if embedding_model is None
                    else workspace_embedder(workspace).model,
                }
            )
        return shapes.result(AnalyticsService(workspace).query(query))


SideTag = Annotated[
    str | None,
    Field(description="A release tag for this side. Omit both it and the selection for the trunk."),
]
SideSelection = Annotated[
    str | None,
    Field(description="A `selection.token` whose assets are this side, instead of a tag."),
]


def compare_analytics(
    project: ProjectRef,
    metric: Annotated[AnalyticsMetric, Field(description="A name from the catalogue.")],
    baseline_tag: SideTag = None,
    baseline_selection: SideSelection = None,
    proposed_tag: SideTag = None,
    proposed_selection: SideSelection = None,
    classes: Annotated[
        list[str] | None, Field(description="Count only these classes; at most 16.")
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None, Field(description="Count only these geometry kinds.")
    ] = None,
    splits: Annotated[
        list[SplitFold] | None,
        Field(description="Count only these folds of a release published with a split recipe."),
    ] = None,
    group_by: Annotated[
        str | None, Field(description="The bucket dimension, as for `query_analytics`.")
    ] = None,
    bins: Annotated[
        int, Field(description="Histogram bins, for metrics that have one: 2 to 64.")
    ] = ANALYTICS_DEFAULT_BINS,
    mode: Annotated[
        AnalyticsMode, Field(description="`read` or `compute`, as for `query_analytics`.")
    ] = AnalyticsMode.READ,
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        Field(description="`curated`: the stored vectors each side compares."),
    ] = None,
) -> shapes.AnalyticsComparison | Refusal:
    """Compare one metric over two sides of a project: its trunk, a release, or a selection.

    Each side is the ordinary `query_analytics` result over all its buckets; a selection side
    counts only the assets its token resolves to. `compatible` is false, with every `delta`
    null, when `incompatibilities` lists a difference in status, schema, classes, folds,
    provenance, denominators, histogram edges or partial coverage. `overlap` holds selection
    tokens for the shared and one-sided assets, for `list_selection_occurrences`. Sides of two
    projects, or of another project than `project`, are `ANALYTICS_COMPARISON_REFUSED`; a stale
    token is `ANALYTICS_SELECTION_STALE` and fails the whole call. Reads only.
    """
    sides = (
        ("baseline", baseline_tag, baseline_selection),
        ("proposed", proposed_tag, proposed_selection),
    )
    for name, tag, token in sides:
        if tag is not None and token is not None:
            return refused(f"name the {name} by a tag or by a selection, not both")
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        named = {
            name: {"selection": token}
            if token is not None
            else {"scope": _scope(workspace, project, tag)}
            for name, tag, token in sides
        }
        with from_arguments():
            query = AnalyticsComparisonQuery.model_validate(
                {
                    **named,
                    "project": resolved.id,
                    "metric": metric,
                    "filters": {
                        "classes": classes or [],
                        "geometry_kinds": geometry_kinds or [],
                        "splits": splits or [],
                    },
                    "group_by": group_by,
                    "bins": bins,
                    "mode": mode,
                    "embedding_model": None
                    if embedding_model is None
                    else workspace_embedder(workspace).model,
                }
            )
        return shapes.comparison(AnalyticsService(workspace).compare(query))


def list_selection_occurrences(
    token: Annotated[str, Field(description="A `selection.token` from `query_analytics`.")],
    limit: Limit = ANALYTICS_DEFAULT_LIMIT,
    offset: Annotated[int, Field(description="How many to skip.")] = 0,
) -> shapes.OccurrenceRefPage | Refusal:
    """List the asset and frame-occurrence ids behind a selection, by asset then occurrence.

    `total` counts them all; page with `limit` and `offset`. An asset outside any clip
    has `occurrence_id` null. A token whose scope changed since the query is
    `ANALYTICS_SELECTION_STALE`: query again; an altered one is `ANALYTICS_TOKEN_INVALID`.
    Reads only.
    """
    with from_arguments():
        window = shapes.SelectionWindow(limit=limit, offset=offset)
    with opened_workspace() as workspace:
        page = AnalyticsService(workspace).resolve_selection(
            token, limit=window.limit, offset=window.offset
        )
    return shapes.occurrence_page(page)
