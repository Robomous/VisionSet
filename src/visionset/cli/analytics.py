# usage: from visionset.cli.analytics import analytics_app
"""``visionset analytics`` — the metric catalogue, one metric over a dataset or release, drill-down.

Thin over ``AnalyticsService``: bounds, tokens and cursors are the domain's to judge,
so a value out of range exits 1 with ``VALIDATION_ERROR`` under ``--json``, as REST
answers 422. A metric this build does not compute is an answer, not a failure: exit 0.
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from typing import Annotated, get_args

import typer
from pydantic import ValidationError

from visionset.cli._errors import refused_input, validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import batch_document
from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsEmbeddingModel,
    AnalyticsMetric,
    AnalyticsMetricInfo,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    CorrectionLeftOut,
    GeometryThresholds,
    GeometryType,
    OccurrencePage,
    SplitFold,
)
from visionset.kernel.services import (
    AnalyticsService,
    CorrectionService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.wire import analytics as wire_analytics

analytics_app = typer.Typer(
    help="Dataset analytics: the metric catalogue, a metric over a dataset or release, drill-down.",
    no_args_is_help=True,
)

ReleaseOption = Annotated[
    str | None,
    typer.Option("--release", help="A release tag; omit for the dataset's trunk as it stands."),
]
Fold = StrEnum("Fold", {fold: fold for fold in get_args(SplitFold)})  # type: ignore[misc]
"""``SplitFold`` as an enum: Typer reads a list of choices from an enum, not a ``Literal``."""

_FLAGS = GeometryThresholds()
MinRelativeAreaOption = Annotated[
    float,
    typer.Option(
        "--min-relative-area",
        help="geometry_anomaly: a box covering less of the asset than this is tiny: 0 to 1.",
    ),
]
MaxAspectRatioOption = Annotated[
    float,
    typer.Option(
        "--max-aspect-ratio",
        help="geometry_anomaly: a long side over this many times the short one is extreme: "
        "1 to 1000.",
    ),
]

LimitOption = Annotated[int, typer.Option("--limit", help="How many to return: 1 to 200.")]


def _scope(workspace: WorkspaceService, project: str, release: str | None) -> AnalyticsScopeRef:
    if release is not None:
        found = ReleaseService(workspace).resolve(project, release)
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=found.id)
    resolved = ProjectService(workspace).resolve(project)
    dataset = ProjectService(workspace).get_dataset(resolved.id)
    return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset.id)


@analytics_app.command("metrics")
def analytics_metrics(
    project: ProjectOption,
    release: ReleaseOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List every metric: its unit, its groupings, and whether this build computes it."""
    with opened_workspace(workspace) as service:
        scope = _scope(service, project, release)
        found = AnalyticsService(service).list_metrics(scope)
    if json_out:
        document(wire_analytics.metric_page(found))
        return
    table(("METRIC", "UNIT", "GROUP BY", "AVAILABLE"), [_metric_row(one) for one in found])


def _metric_row(info: AnalyticsMetricInfo) -> list[str]:
    groupings = ", ".join(one.value for one in info.group_by) or "-"
    served = "yes" if info.available else f"no: {info.reason}"
    return [info.name.value, info.unit, groupings, served]


@analytics_app.command("query")
def analytics_query(
    project: ProjectOption,
    metric: Annotated[AnalyticsMetric, typer.Option("--metric", help="A catalogue name.")],
    release: ReleaseOption = None,
    classes: Annotated[
        list[str] | None,
        typer.Option("--class", help="Count only this class. Repeat for several; at most 16."),
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None,
        typer.Option("--geometry", help="Count only this geometry kind. Repeat for several."),
    ] = None,
    splits: Annotated[
        list[Fold] | None,
        typer.Option("--split", help="Count only this fold of a release. Repeat for several."),
    ] = None,
    group_by: Annotated[
        str | None,
        typer.Option(
            "--group-by",
            help="The bucket dimension, or the score a distribution bins, as `metrics` lists "
            "per metric; its first when omitted.",
        ),
    ] = None,
    bins: Annotated[
        int, typer.Option("--bins", help="Histogram bins, for metrics that have one: 2 to 64.")
    ] = ANALYTICS_DEFAULT_BINS,
    limit: LimitOption = ANALYTICS_DEFAULT_LIMIT,
    cursor: Annotated[
        str | None, typer.Option("--cursor", help="The previous page's next cursor.")
    ] = None,
    mode: Annotated[
        AnalyticsMode,
        typer.Option(
            "--mode",
            help="read uses stored evidence; compute may derive from it, and decodes the "
            "images with no kept measurement for quality_issue_counts and "
            "image_quality_distribution.",
        ),
    ] = AnalyticsMode.READ,
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        typer.Option(
            "--model",
            help="The stored vectors diversity, embedding_score_distribution and split_leakage "
            "compare: curated, the model "
            "`dataset embeddings` judges. Omitted, no vector is read. Over 500 vectors with no "
            "kept comparison, split_leakage counts identical content only and says so (coverage "
            "measured 0, and a reason): never read that as no near-duplicate leakage. Run "
            "`dataset compare-vectors` first.",
        ),
    ] = None,
    min_relative_area: MinRelativeAreaOption = _FLAGS.min_relative_area,
    max_aspect_ratio: MaxAspectRatioOption = _FLAGS.max_aspect_ratio,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Measure one metric over a project's dataset trunk, or over a release with --release.

    Read-only whatever the mode. Prints the unit, denominator, coverage, evidence
    revision and buckets in the metric's order; --json carries each bucket's selection token
    for `analytics occurrences`. A metric this build does not compute prints its
    reason and exits 0.
    """
    with opened_workspace(workspace) as service:
        scope = _scope(service, project, release)
        try:
            query = AnalyticsQuery.model_validate(
                {
                    "scope": scope,
                    "metric": metric,
                    "filters": {
                        "classes": classes or [],
                        "geometry_kinds": geometry_kinds or [],
                        "splits": [str(one) for one in splits or ()],
                    },
                    "group_by": group_by,
                    "bins": bins,
                    "limit": limit,
                    "cursor": cursor,
                    "mode": mode,
                    "embedding_model": None
                    if embedding_model is None
                    else workspace_embedder(service).model,
                    "geometry_thresholds": {
                        "min_relative_area": min_relative_area,
                        "max_aspect_ratio": max_aspect_ratio,
                    },
                }
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
        found = AnalyticsService(service).query(query)
    if json_out:
        document(wire_analytics.result(found))
        return
    _print_result(found)


def _print_result(result: AnalyticsResult) -> None:
    scope = result.scope
    typer.echo(
        f"{result.metric.value} over {scope.kind.value} {scope.id}: {result.status.value}"
        f" (evidence revision {scope.evidence_revision})"
    )
    typer.echo(f"unit: {result.unit}")
    if result.status is not AnalyticsStatus.AVAILABLE:
        typer.echo(f"reason: {result.reason}")
        return
    if result.denominator is not None:
        typer.echo(f"denominator: {result.denominator.value} {result.denominator.name}")
    for extra in result.denominators[1:]:
        typer.echo(f"denominator: {extra.value} {extra.name}")
    if result.coverage is not None:
        c = result.coverage
        typer.echo(
            f"coverage: {c.total} total, {c.measured} measured, {c.missing} missing, "
            f"{c.stale} stale"
        )
    if result.provenance is not None:
        typer.echo(f"algorithm: {result.provenance.algorithm} v{result.provenance.version}")
        if result.provenance.thresholds is not None:
            given = ", ".join(f"{k}={v:g}" for k, v in sorted(result.provenance.thresholds.items()))
            typer.echo(f"thresholds: {given}")
        if result.provenance.embedding_model is not None:
            model = result.provenance.embedding_model
            typer.echo(f"embedding model: {model.model_id} at {model.revision}")
    if result.reason is not None:
        typer.echo(f"note: {result.reason}")
    group = result.group_by.value.upper() if result.group_by is not None else "KEY"
    if result.histogram is not None:
        edges = result.histogram.edges
        last = len(edges) - 2
        table(
            ("BIN", "RANGE", "VALUE", "ASSETS"),
            [
                [
                    one.key,
                    f"[{edges[int(one.key)]!r}, {edges[int(one.key) + 1]!r}"
                    + ("]" if int(one.key) == last else ")"),
                    str(one.value),
                    str(one.assets),
                ]
                for one in result.buckets
            ],
        )
    elif any(one.facet is not None for one in result.buckets):
        table(
            (group, "FACET", "VALUE", "ASSETS"),
            [
                [one.key, one.facet or "-", str(one.value), str(one.assets)]
                for one in result.buckets
            ],
        )
    else:
        table(
            (group, "VALUE", "ASSETS"),
            [[one.key, str(one.value), str(one.assets)] for one in result.buckets],
        )
    if result.quantiles:
        _print_quantiles(result)
    if result.selection is not None:
        typer.echo(f"selection ({result.selection.assets} asset(s)): {result.selection.token}")
    if result.next_cursor is not None:
        typer.echo(f"next cursor: {result.next_cursor}")


def _print_quantiles(result: AnalyticsResult) -> None:
    def shown(value: float | None) -> str:
        return "-" if value is None else repr(value)

    table(
        ("CLASS", "SPLIT", "MEASURED", "MISSING", "ASSETS", "P5", "P25", "P50", "P75", "P95"),
        [
            [
                "(all)" if one.label_class is None else one.label_class,
                one.split or "(all)",
                str(one.annotations),
                str(one.missing),
                str(one.assets),
                *(shown(value) for value in (one.p5, one.p25, one.p50, one.p75, one.p95)),
            ]
            for one in result.quantiles
        ],
    )
    if len(result.quantiles) < result.quantile_rows:
        note(
            f"Showing {len(result.quantiles)} of {result.quantile_rows} percentile rows; "
            "--class narrows them."
        )


def _side(
    workspace: WorkspaceService, project: str, tag: str | None, token: str | None
) -> dict[str, object]:
    if token is None:
        return {"scope": _scope(workspace, project, tag)}
    return {"selection": token}


@analytics_app.command("compare")
def analytics_compare(
    project: ProjectOption,
    metric: Annotated[AnalyticsMetric, typer.Option("--metric", help="A catalogue name.")],
    baseline_release: Annotated[
        str | None,
        typer.Option("--baseline-release", help="The baseline is this release tag."),
    ] = None,
    baseline_selection: Annotated[
        str | None,
        typer.Option("--baseline-selection", help="The baseline is this selection token's assets."),
    ] = None,
    proposed_release: Annotated[
        str | None,
        typer.Option("--proposed-release", help="The proposed side is this release tag."),
    ] = None,
    proposed_selection: Annotated[
        str | None,
        typer.Option(
            "--proposed-selection", help="The proposed side is this selection token's assets."
        ),
    ] = None,
    classes: Annotated[
        list[str] | None,
        typer.Option("--class", help="Count only this class. Repeat for several; at most 16."),
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None,
        typer.Option("--geometry", help="Count only this geometry kind. Repeat for several."),
    ] = None,
    splits: Annotated[
        list[Fold] | None,
        typer.Option("--split", help="Count only this fold of a release. Repeat for several."),
    ] = None,
    group_by: Annotated[
        str | None,
        typer.Option("--group-by", help="The bucket dimension, as for `analytics query`."),
    ] = None,
    bins: Annotated[
        int, typer.Option("--bins", help="Histogram bins, for metrics that have one: 2 to 64.")
    ] = ANALYTICS_DEFAULT_BINS,
    mode: Annotated[
        AnalyticsMode,
        typer.Option("--mode", help="read or compute, as for `analytics query`, on each side."),
    ] = AnalyticsMode.READ,
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        typer.Option(
            "--model",
            help="curated: the stored vectors each side compares, within the limits of "
            "`analytics query --model`.",
        ),
    ] = None,
    min_relative_area: MinRelativeAreaOption = _FLAGS.min_relative_area,
    max_aspect_ratio: MaxAspectRatioOption = _FLAGS.max_aspect_ratio,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Compare one metric over two sides of a project: its trunk, a release or a selection.

    A side with neither --*-release nor --*-selection is the dataset's trunk; every side must
    belong to --project. Read-only. Prints
    whether the sides compare and why not, each bucket's two values and delta, and the assets
    the sides share; --json carries both full results and the overlap's selection tokens.
    """
    for name, tag, token in (
        ("baseline", baseline_release, baseline_selection),
        ("proposed", proposed_release, proposed_selection),
    ):
        if tag is not None and token is not None:
            raise refused_input(f"name the {name} by a release or by a selection, not both")
    with opened_workspace(workspace) as service:
        named = ProjectService(service).resolve(project)
        try:
            query = AnalyticsComparisonQuery.model_validate(
                {
                    "baseline": _side(service, project, baseline_release, baseline_selection),
                    "proposed": _side(service, project, proposed_release, proposed_selection),
                    "project": named.id,
                    "metric": metric,
                    "filters": {
                        "classes": classes or [],
                        "geometry_kinds": geometry_kinds or [],
                        "splits": [str(one) for one in splits or ()],
                    },
                    "group_by": group_by,
                    "bins": bins,
                    "mode": mode,
                    "embedding_model": None
                    if embedding_model is None
                    else workspace_embedder(service).model,
                    "geometry_thresholds": {
                        "min_relative_area": min_relative_area,
                        "max_aspect_ratio": max_aspect_ratio,
                    },
                }
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
        found = AnalyticsService(service).compare(query)
    if json_out:
        document(wire_analytics.comparison(found))
        return
    _print_comparison(found)


def _print_comparison(comparison: AnalyticsComparison) -> None:
    for name, side in (("baseline", comparison.baseline), ("proposed", comparison.proposed)):
        scope = side.scope
        typer.echo(
            f"{name}: {scope.kind.value} {scope.id}: {side.status.value}"
            f" (evidence revision {scope.evidence_revision})"
        )
        if side.reason is not None:
            typer.echo(f"  reason: {side.reason}")
    typer.echo(f"compatible: {'yes' if comparison.compatible else 'no'}")
    for one in comparison.incompatibilities:
        typer.echo(f"  {one.field}: {one.baseline} -> {one.proposed}")

    def shown(value: float | None) -> str:
        return "-" if value is None else str(value)

    table(
        ("KEY", "FACET", "BASELINE", "PROPOSED", "DELTA"),
        [
            [one.key, one.facet or "-", shown(one.baseline), shown(one.proposed), shown(one.delta)]
            for one in comparison.deltas
        ],
    )
    overlap = comparison.overlap
    for name, ref in (
        ("shared", overlap.shared),
        ("only baseline", overlap.only_baseline),
        ("only proposed", overlap.only_proposed),
    ):
        typer.echo(f"{name} ({ref.assets} asset(s)): {ref.token}")


@analytics_app.command("occurrences")
def analytics_occurrences(
    token: Annotated[str, typer.Argument(help="A selection token from `analytics query`.")],
    limit: LimitOption = ANALYTICS_DEFAULT_LIMIT,
    offset: Annotated[int, typer.Option("--offset", help="How many to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the asset and frame-occurrence ids behind a selection token, a page at a time.

    A token whose scope changed since the query is refused as stale: query again.
    """
    try:
        window = wire_analytics.SelectionWindow(limit=limit, offset=offset)
    except ValidationError as exc:
        raise refused_input(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        page = AnalyticsService(service).resolve_selection(
            token, limit=window.limit, offset=window.offset
        )
    if json_out:
        document(wire_analytics.occurrence_page(page))
        return
    _print_occurrences(page, offset)


def _print_occurrences(page: OccurrencePage, offset: int) -> None:
    table(
        ("ASSET", "OCCURRENCE"),
        [[str(one.asset_id), str(one.occurrence_id or "-")] for one in page.items],
    )
    shown = len(page.items)
    if not shown:
        note(f"No occurrences at offset {offset}; the selection has {page.total}.")
    elif offset + shown < page.total:
        note(f"Showing {shown} of {page.total}; --offset {offset + shown} for the next page.")


@analytics_app.command("correct")
def analytics_correct(
    token: Annotated[str, typer.Argument(help="A selection token from `analytics query`.")],
    name: Annotated[
        str,
        typer.Option(
            "--name",
            help="What to call the correction. Several get their parent batch's name appended.",
        ),
    ],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Print what would be created, and write nothing.")
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Send a selection to correction: a draft batch per batch its assets came from.

    An asset is left out when it is no longer in the dataset, has no recorded original batch
    or is already in an open batch; the output counts them by reason. Releases never change.
    """
    with opened_workspace(workspace) as service:
        corrections = CorrectionService(service)
        if dry_run:
            plan = corrections.plan(token, name)
            if json_out:
                document(wire_analytics.correction_plan(plan))
                return
            table(
                ("PARENT", "ASSETS", "NAME"),
                [
                    [str(one.parent_batch_id), str(one.asset_count), one.name]
                    for one in plan.batches
                ],
            )
            _note_left_out(plan.left_out)
            if not plan.can_create:
                note("Nothing to correct: no batch would be created.")
            return
        created = corrections.create(token, name)
        if json_out:
            document(
                wire_analytics.created_corrections(
                    [batch_document(service, batch) for batch in created.batches],
                    created.left_out,
                )
            )
            return
    for batch in created.batches:
        typer.echo(str(batch.id))
        note(f"Created draft {batch.name!r} with {len(batch.asset_ids)} asset(s).")
    _note_left_out(created.left_out)


def _note_left_out(left_out: Sequence[CorrectionLeftOut]) -> None:
    for one in left_out:
        note(f"Left out {one.asset_count} asset(s): {one.reason.value}.")
