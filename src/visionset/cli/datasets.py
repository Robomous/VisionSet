# usage: from visionset.cli.datasets import dataset_app
"""``visionset dataset`` - reading and curating a project's dataset.

``quality`` exits 0 whenever the report was produced, whatever it found: the
findings are the answer, and the report's counts are what a script branches on.
A non-zero exit means the command itself failed.

The dataset is 1:1 with its project, so every command takes ``--project`` where
REST takes a dataset id. ``remove-asset`` is curation, not deletion, and has no
prompt for the reason ``DatasetService.remove_asset`` gives; ``changes`` reads
the log it appends to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

import typer
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from visionset import wire
from visionset.cli._errors import validation_summary
from visionset.cli._interrupt import interrupt_cancels
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._progress import Progress
from visionset.cli._quality import (
    print_image_signals,
    print_missing,
    print_outliers,
    print_projection,
    print_quality,
    print_representativeness,
    print_review_queue,
    print_subset,
    print_suspects,
)
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.analytics import ReleaseOption, _scope
from visionset.cli.embed import (
    ContextMarginOption,
    MaskOutsideOption,
    MinSideOption,
    NoSquareOption,
    _extraction,
)
from visionset.cli.ingest import EXIT_CANCELLED
from visionset.inference import workspace_embedder
from visionset.inference.vector_blocks import vector_block_comparer
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    DatasetActor,
    DatasetChange,
    EmbeddingSubjectKind,
    ImageSignalThresholds,
    MissingAnnotationReport,
    MissingEvidence,
    MissingThresholds,
    OutlierMethod,
    OutlierParameters,
    ProjectionParameters,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    ReviewCandidate,
    ReviewEvidence,
    ReviewQueueParameters,
    SubsetMethod,
    SubsetParameters,
    SuspectAnnotationReport,
    SuspectPredictions,
    SuspicionThresholds,
    UncertaintyMethod,
    review_evidence,
)
from visionset.kernel.services import (
    AnalyticsRefreshService,
    DatasetService,
    ImageMeasurementService,
    ProjectService,
    QualityService,
    ReleaseService,
    VectorComparisonService,
)
from visionset.kernel.services.dataset_service import file_name_of

dataset_app = typer.Typer(help="Read and curate a project's dataset.", no_args_is_help=True)

CHANGES_PAGE: Final = 100
CHANGES_PAGE_MAX: Final = 1000

_CHANGE_COLUMNS: Final = ("OCCURRED", "OPERATION", "ACTOR", "SUBJECTS", "FIRST SUBJECT")

_ASSET_COLUMNS: Final = ("ID", "FILE", "ANNOTATIONS", "CLASSES", "RELEASES")

_ANNOTATION_COLUMNS: Final = ("ID", "CLASS", "GEOMETRY", "PROVENANCE")


@dataset_app.command("show")
def dataset_show(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print the project's dataset identity: its id, name and project."""
    with opened_workspace(workspace) as service:
        found = ProjectService(service).get_dataset(ProjectService(service).resolve(project).id)
    if json_out:
        document(wire.dataset(found))
        return
    table(("ID", "NAME"), [(str(found.id), found.name)])


@dataset_app.command("stats")
def dataset_stats(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Count what the curated trunk holds now, overall and per label class.

    Counts only what promotion put in the dataset; `project stats` counts
    everything ingested, and the two disagree by design.
    """
    with opened_workspace(workspace) as service:
        dataset = ProjectService(service).get_dataset(ProjectService(service).resolve(project).id)
        stats = DatasetService(service).stats(dataset.id)
    shown = wire.dataset_stats(stats)
    if json_out:
        document(shown)
        return
    table(
        ("METRIC", "VALUE"),
        [
            ("assets", str(shown["asset_count"])),
            ("annotated assets", str(shown["annotated_asset_count"])),
            ("annotations", str(shown["annotation_count"])),
            ("assets sharing a sequence", str(shown["sequenced_asset_count"])),
            ("assets with a group label", str(shown["group_labelled_asset_count"])),
        ],
    )
    if shown["classes"]:
        typer.echo("")
        table(
            ("CLASS", "ANNOTATIONS", "ASSETS"),
            [(c["label_class"], str(c["annotations"]), str(c["assets"])) for c in shown["classes"]],
        )


@dataset_app.command("assets")
def dataset_assets(
    project: ProjectOption,
    limit: Annotated[
        int | None, typer.Option("--limit", min=1, help="How many members to show at most.")
    ] = None,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many to skip.")] = 0,
    name: Annotated[
        str | None,
        typer.Option("--name", "-q", help="Keep members whose file name contains this."),
    ] = None,
    label_class: Annotated[
        list[str] | None,
        typer.Option(
            "--label-class", help="Keep members labeled with this class; repeat for any of several."
        ),
    ] = None,
    release: Annotated[
        str | None,
        typer.Option("--release", help="Keep members this release tag names (case-sensitive)."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the trunk's members in promotion order, each with its labels summarised.

    Order is the stored insertion order, so a page read twice is the same page
    and promoting a batch appends. `total` counts the narrowed set, not the
    page; an offset past the end is an empty page. Reads the trunk, never a
    batch's drafts.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        releases = ReleaseService(service)
        only = (
            None
            if release is None
            else releases.member_asset_ids(dataset.id, releases.resolve(project, release).id)
        )
        found, total = DatasetService(service).asset_page(
            dataset.id,
            limit=limit,
            offset=offset,
            name=name,
            label_classes=label_class or (),
            only=only,
        )
        tags = releases.tags_naming(dataset.id, [one.asset.id for one in found])
    items = [
        wire.dataset_asset(
            one.asset,
            annotation_count=one.annotation_count,
            label_classes=one.label_classes,
            class_counts=one.class_counts,
            promoted_at=one.promoted_at,
            promoted_by_batch_id=one.promoted_by_batch_id,
            release_tags=tags.get(one.asset.id, ()),
        )
        for one in found
    ]
    if json_out:
        document({"items": items, "total": total})
        return
    table(
        _ASSET_COLUMNS,
        [
            (
                str(one.asset.id),
                file_name_of(one.asset),
                str(one.annotation_count),
                ",".join(one.label_classes) or "-",
                ",".join(tags.get(one.asset.id, ())) or "-",
            )
            for one in found
        ],
    )
    if not found:
        note(f"No matching assets in {resolved.name!r}'s dataset.")
    elif offset + len(found) < total:
        note(f"Showing {len(found)} of {total}; --offset {offset + len(found)} for the next page.")


@dataset_app.command("annotations")
def dataset_annotations(
    asset_id: Annotated[UUID, typer.Argument(help="A member of the dataset.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the promoted annotations on one dataset member, in the order they were added.

    The trunk's view, so no job is needed; a batch's unpromoted drafts are
    `annotation list`. Empty for a member nobody labeled. An asset the dataset does
    not hold is refused with `ASSET_NOT_IN_DATASET`.
    """
    with opened_workspace(workspace) as service:
        dataset = ProjectService(service).get_dataset(ProjectService(service).resolve(project).id)
        found = DatasetService(service).annotations_for(dataset.id, asset_id)
    if json_out:
        document(wire.page([wire.annotation(one) for one in found]))
        return
    table(
        _ANNOTATION_COLUMNS,
        [(str(one.id), one.label_class, one.geometry.type, one.provenance) for one in found],
    )
    if not found:
        note(f"Asset {asset_id} has no annotations.")


@dataset_app.command("quality")
def dataset_quality(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report what publishing this dataset, as it stands, would freeze and refuse.

    Issues are blocking, warning or info; each says whether a hard guard enforces
    it or only this report does. Reads metadata only and changes nothing. It
    cannot judge whether a label is right, find near-duplicates, or say whether
    content is safe to use.

    Exits 0 whenever the report was produced; the counts are the answer.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_dataset(dataset.id)
    print_quality(report, json_out=json_out)


def _threshold(text: str) -> object:
    return typer.Option(help=f"{text} Omit for the default.")


@dataset_app.command("image-signals")
def dataset_image_signals(
    project: ProjectOption,
    min_short_edge: Annotated[
        int | None, _threshold("Flag images whose shorter edge is below this, in pixels.")
    ] = None,
    max_aspect_ratio: Annotated[
        float | None, _threshold("Flag images whose long edge is more than this times the short.")
    ] = None,
    min_sharpness: Annotated[
        float | None, _threshold("Flag images whose Laplacian variance is below this.")
    ] = None,
    min_brightness: Annotated[
        float | None, _threshold("Flag images whose mean brightness (0-255) is below this.")
    ] = None,
    max_brightness: Annotated[
        float | None, _threshold("Flag images whose mean brightness (0-255) is above this.")
    ] = None,
    max_clipped_fraction: Annotated[
        float | None, _threshold("Flag images with more than this share of pure black or white.")
    ] = None,
    min_contrast: Annotated[
        float | None, _threshold("Flag images whose brightness deviation is below this.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report blur, exposure and resolution signals for the images in this dataset.

    Every signal is info: a measured fact, not a confirmed defect. Nothing is
    rejected or changed. It decodes every image `measure-images` has not kept, so it
    can take a while on a large dataset. Exits 0 whenever the report was produced.
    """
    with opened_workspace(workspace) as service:
        thresholds = ImageSignalThresholds.overriding(
            min_short_edge=min_short_edge,
            max_aspect_ratio=max_aspect_ratio,
            min_sharpness=min_sharpness,
            min_brightness=min_brightness,
            max_brightness=max_brightness,
            max_clipped_fraction=max_clipped_fraction,
            min_contrast=min_contrast,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_image_signals(dataset.id, thresholds)
    print_image_signals(report, json_out=json_out)


@dataset_app.command("measure-images")
def dataset_measure_images(
    project: ProjectOption,
    limit: Annotated[
        int | None, typer.Option(min=1, help="Measure at most this many images. Omit for all.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Measure the images of this dataset that have no kept measurement, and keep them.

    Image signals and image-quality analytics then answer without decoding, at any
    threshold. Only new or changed images are measured. Ctrl-C stops after the image
    being decoded and keeps what was measured; run it again to continue.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        with (
            interrupt_cancels("Stopping after this image; what was measured is kept.") as stop,
            Progress(doing="Measuring", unit="image(s)") as progress,
        ):
            outcome = ImageMeasurementService(service).measure(
                dataset.id,
                limit=limit,
                on_progress=lambda done, total, _: progress.update(None, done, total),
                should_stop=stop,
            )
    if json_out:
        document(wire.image_measurement_run(outcome))
        return
    without = "; ".join(outcome.unmeasured.notes)
    typer.echo(
        f"{outcome.images} distinct image(s): {outcome.measured} measured now, "
        f"{outcome.reused} already measured, {outcome.remaining} remaining."
    )
    if without:
        typer.echo(f"Not measured: {without}.")


@dataset_app.command("image-measurements")
def dataset_image_measurements(
    project: ProjectOption, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """Show how many images of this dataset have a kept measurement. Measures nothing."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        found = ImageMeasurementService(service).status(dataset.id)
    if json_out:
        document(wire.image_measurement_status(found))
        return
    typer.echo(
        f"{found.images} distinct image(s): {found.measured} measured, {found.unmeasured} "
        f"not measured yet, {found.missing_media} whose media is missing, "
        f"{found.unsupported_bit_depth} with an unsupported bit depth."
    )
    if found.job is not None:
        typer.echo(
            f"Latest background pass {found.job.id}: {found.job.state.value}, "
            f"{found.job.processed} of {found.job.total or found.images}."
        )


@dataset_app.command("refresh-analytics")
def dataset_refresh_analytics(
    project: ProjectOption, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """Compute this dataset's default analytics answers and keep them.

    Default analytics queries then answer without reading the labels, until the dataset
    changes. A promotion here refreshes nothing. Ctrl-C stops it: nothing is kept and the
    exit status is 1.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        with (
            interrupt_cancels(
                "Cancelling; no answer will be kept. Press Ctrl-C again to interrupt now."
            ) as stop,
            Progress(doing="Refreshing", unit="answer(s)") as progress,
        ):
            outcome = AnalyticsRefreshService(service).refresh(
                dataset.id,
                on_progress=lambda done, total: progress.update(None, done, total),
                should_stop=stop,
            )
    if json_out:
        document(wire.analytics_refresh_run(outcome))
    if outcome.stopped_early:
        note("Cancelled: no answer was kept.")
        raise typer.Exit(code=EXIT_CANCELLED)
    if json_out:
        return
    typer.echo(
        f"{outcome.answers} answer(s): {outcome.computed} computed now, "
        f"{outcome.reused} already kept."
    )
    if outcome.too_large:
        typer.echo(f"Too large to keep: {outcome.too_large}.")


@dataset_app.command("analytics-refresh")
def dataset_analytics_refresh(
    project: ProjectOption, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """Show how many analytics answers of this dataset are kept. Computes nothing."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        found = AnalyticsRefreshService(service).status(dataset.id)
    if json_out:
        document(wire.analytics_refresh_status(found))
        return
    age = "" if found.computed_at is None else f", computed {moment(found.computed_at)}"
    typer.echo(
        f"{found.kept} of {found.answers} answer(s) kept{age}; "
        f"{'refreshed' if found.current else 'not refreshed'} since the dataset last changed."
    )
    if found.job is not None:
        typer.echo(
            f"Latest background refresh {found.job.id}: {found.job.state.value}, "
            f"{found.job.processed} of {found.job.total or found.answers}."
        )


@dataset_app.command("outliers")
def dataset_outliers(
    project: ProjectOption,
    kind: Annotated[
        EmbeddingSubjectKind,
        typer.Option(help="asset judges whole-image vectors, region the region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        OutlierMethod | None,
        _threshold("Which score flags: lof (local outlier factor) or knn (neighbour distance)."),
    ] = None,
    k: Annotated[int | None, _threshold("Neighbours weighed, 1 to 50.")] = None,
    max_lof: Annotated[float | None, _threshold("Flag a local outlier factor above this.")] = None,
    max_knn_distance: Annotated[
        float | None, _threshold("Flag a mean neighbour cosine distance above this.")
    ] = None,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report the stored vectors of this dataset that are unlike their neighbours.

    Judged against the curated SigLIP 2 model; stale vectors are counted, never judged. Every
    flag is info: a rare but valid scene is flagged too. Nothing is rejected or changed, and no
    model runs. Fewer than k + 1 vectors, or more than 500, flag nothing and say why in the
    status. Exits 0 whenever the report was produced.
    """
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        parameters = OutlierParameters.overriding(
            method=method, k=k, max_lof=max_lof, max_knn_distance=max_knn_distance
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_embedding_outliers(
            dataset.id,
            workspace_embedder(service).model,
            parameters,
            kind=kind,
            extraction=extraction,
        )
    print_outliers(report, json_out=json_out)


@dataset_app.command("representativeness")
def dataset_representativeness(
    project: ProjectOption,
    kind: Annotated[
        EmbeddingSubjectKind,
        typer.Option(help="asset scores whole-image vectors, region the region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    k: Annotated[int | None, _threshold("Neighbours weighed for uniqueness, 1 to 50.")] = None,
    clusters: Annotated[
        int | None, _threshold("Clusters per group, 1 to 50; default min(8, compared // size).")
    ] = None,
    min_group_size: Annotated[
        int | None,
        _threshold(
            "Fewest vectors a group needs, 2 to 500; a group needs max(min_group_size, k + 1)."
        ),
    ] = None,
    coverage_radius: Annotated[
        float | None, _threshold("Cosine distance to a medoid that counts as covered.")
    ] = None,
    seed: Annotated[int | None, _threshold("Seed of the clustering.")] = None,
    group_by: Annotated[
        RepresentativenessGrouping | None,
        _threshold("none, or label_class to score each class of region vectors on its own."),
    ] = None,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report how unique and how representative this dataset's stored vectors are.

    Judged against the curated SigLIP 2 model; stale vectors are counted, never scored. Every
    score is info: a rare vector is not a defective one. Nothing is rejected or changed, and no
    model runs. A group with too few vectors, or more than 500 vectors in all, is not scored
    and the status says why. Exits 0 whenever the report was produced.
    """
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        parameters = RepresentativenessParameters.overriding(
            k=k,
            clusters=clusters,
            min_group_size=min_group_size,
            coverage_radius=coverage_radius,
            seed=seed,
            group_by=group_by,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_embedding_representativeness(
            dataset.id,
            workspace_embedder(service).model,
            parameters,
            kind=kind,
            extraction=extraction,
        )
    print_representativeness(report, json_out=json_out)


@dataset_app.command("projection")
def dataset_projection(
    project: ProjectOption,
    kind: Annotated[
        EmbeddingSubjectKind,
        typer.Option(help="asset projects whole-image vectors, region the region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        str | None, typer.Option(help="Projection method; only pca is offered (the default).")
    ] = None,
    limit: Annotated[
        int | None, _threshold("Most vectors projected, 3 to 500; more are sampled.")
    ] = None,
    k: Annotated[int | None, _threshold("Neighbourhood size of the trustworthiness score.")] = None,
    seed: Annotated[int | None, _threshold("Seed of the sample and of the projection.")] = None,
    min_per_class: Annotated[
        int | None,
        _threshold(
            "Region vectors only: members of each class kept when sampling; default 1, 0 turns "
            "it off."
        ),
    ] = None,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Project this dataset's stored vectors to two dimensions, reproducibly.

    Judged against the curated SigLIP 2 model; stale vectors are counted, never projected. A
    read-only picture: 2D distance is not similarity, nothing is changed and no model runs. More
    than --limit vectors are sampled by seed, keeping each class. Invalid parameters exit 1 with
    INVALID_PROJECTION_PARAMETERS. Exits 0 whenever the projection was produced.
    """
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        parameters = ProjectionParameters.overriding(
            method=method, limit=limit, k=k, seed=seed, min_per_class=min_per_class
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).project_embeddings(
            dataset.id,
            workspace_embedder(service).model,
            parameters,
            kind=kind,
            extraction=extraction,
        )
    print_projection(report, json_out=json_out)


@dataset_app.command("subset")
def dataset_subset(
    project: ProjectOption,
    budget: Annotated[int, typer.Option(help="How many subjects to recommend, 1 to 500.")],
    kind: Annotated[
        EmbeddingSubjectKind,
        typer.Option(help="asset chooses among whole-image vectors, region the region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        SubsetMethod | None,
        _threshold("kcenter (farthest-first) or facility (coverage gain)."),
    ] = None,
    seed: Annotated[int | None, _threshold("Seed of the first k-center.")] = None,
    min_per_class: Annotated[
        int | None,
        _threshold(
            "Region vectors only: picks each class is owed; default 1 refuses a budget below "
            "the class count, 0 turns it off."
        ),
    ] = None,
    max_per_class: Annotated[
        int | None, _threshold("Region vectors only: most picks one class may take.")
    ] = None,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Preview a diverse subset of this dataset's stored vectors under a budget.

    Judged against the curated SigLIP 2 model; stale vectors are counted, never chosen. A
    preview only: nothing is selected, moved, deleted or reassigned, and no model runs. More than
    500 vectors are not read. A constraint the vectors cannot satisfy exits 1 with
    INVALID_SUBSET_PARAMETERS. Exits 0 whenever the preview was produced.
    """
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        parameters = SubsetParameters.overriding(
            budget=budget,
            method=method,
            seed=seed,
            min_per_class=min_per_class,
            max_per_class=max_per_class,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).preview_embedding_subset(
            dataset.id,
            workspace_embedder(service).model,
            parameters,
            kind=kind,
            extraction=extraction,
        )
    print_subset(report, json_out=json_out)


@dataset_app.command("embeddings")
def dataset_embeddings(
    project: ProjectOption,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Report embedding coverage of this dataset and which stored vectors are stale, and why.

    Judged against the curated SigLIP 2 model and the region rule named here. Reads no
    vector and no weights, and changes nothing; a stale vector stays stored.
    """
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        evidence = QualityService(service).assess_embeddings(
            dataset.id, workspace_embedder(service).model, extraction
        )
    if json_out:
        document(wire.embedding_evidence(evidence))
        return
    typer.echo(
        f"Embedding evidence v{evidence.version}: {evidence.assets} asset(s), "
        f"{evidence.assets_current} with a current vector, {evidence.assets_stale_only} with "
        f"only stale ones, {evidence.assets_without} with none; "
        f"{evidence.regions_current} of {evidence.regions_eligible} eligible region(s) current; "
        f"{evidence.vectors_stale} of {evidence.vectors_stored} stored vector(s) stale."
    )
    table(
        ["KEY", "KIND", "ASSET", "ANNOTATION", "REASON"],
        [
            [
                one.key,
                one.kind.value,
                str(one.asset_id),
                "-" if one.annotation_id is None else str(one.annotation_id),
                one.reason.value,
            ]
            for one in evidence.stale
        ],
    )
    if evidence.truncated:
        note(f"{evidence.stale_total - len(evidence.stale)} more stale; --json has the count.")


def _predictions(path: Path | None) -> SuspectPredictions:
    if path is None:
        return SuspectPredictions()
    try:
        return SuspectPredictions.model_validate(json.loads(path.read_bytes().decode("utf-8")))
    except (OSError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise typer.BadParameter(validation_summary(exc)) from exc
        raise typer.BadParameter(f"{path} is not readable JSON: {exc}") from exc


@dataset_app.command("compare-vectors")
def dataset_compare_vectors(
    project: ProjectOption,
    release: ReleaseOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Compare every two current vectors of this dataset, or of a release, and keep the answer.

    Near-duplicate analytics then answer over all of them, however many, until a vector
    is added, removed or replaced. At most 10,000 vectors. Ctrl-C stops it: nothing is
    kept and the exit status is 1.
    """
    with opened_workspace(workspace) as service:
        scope = _scope(service, project, release)
        model = workspace_embedder(service).model
        with (
            interrupt_cancels(
                "Cancelling; no comparison will be kept. Press Ctrl-C again to interrupt now."
            ) as stop,
            Progress(doing="Comparing", unit="pair(s)") as progress,
        ):
            outcome = VectorComparisonService(service, comparer=vector_block_comparer()).compare(
                scope,
                model,
                on_progress=lambda done, total: progress.update(None, done, total),
                should_stop=stop,
            )
    if json_out:
        document(wire.vector_comparison_run(outcome))
    if outcome.stopped_early:
        note("Cancelled: no comparison was kept.")
        raise typer.Exit(code=EXIT_CANCELLED)
    if json_out:
        return
    done = "already compared, nothing to do" if outcome.reused else "compared and kept"
    typer.echo(
        f"{outcome.vectors} vector(s), {outcome.pairs} pair(s): {done}. "
        f"Left out: {outcome.stale} asset(s) with an outdated vector, {outcome.missing} with none."
    )


@dataset_app.command("vector-comparison")
def dataset_vector_comparison(
    project: ProjectOption,
    release: ReleaseOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show whether this dataset's vectors, or a release's, are compared. Compares nothing."""
    with opened_workspace(workspace) as service:
        scope = _scope(service, project, release)
        model = workspace_embedder(service).model
        found = VectorComparisonService(service).status(scope, model)
    if json_out:
        document(wire.vector_comparison_status(found))
        return
    typer.echo(
        f"{found.vectors} current vector(s), {'compared' if found.compared else 'not compared'}; "
        f"one comparison takes at most {found.max_vectors}. "
        f"Left out: {found.stale} asset(s) with an outdated vector, {found.missing} with none."
    )
    if found.job is not None:
        typer.echo(
            f"Latest background comparison {found.job.id}: {found.job.state.value}, "
            f"{found.job.processed} of {found.job.total or 0} pair(s)."
        )


@dataset_app.command("suspect-annotations")
def dataset_suspect_annotations(
    project: ProjectOption,
    predictions: Annotated[
        Path | None,
        typer.Option(
            help='A JSON file {"predictions": [{model, id, unit_id, label_class, bbox, '
            "confidence}]} of predictions already made. Omit to weigh duplicates only."
        ),
    ] = None,
    min_confidence: Annotated[
        float | None, _threshold("Predictions scoring below this are not evidence.")
    ] = None,
    match_iou: Annotated[
        float | None, _threshold("A prediction pairs with a label at this IoU or more.")
    ] = None,
    geometry_iou: Annotated[
        float | None, _threshold("A same-class pair below this IoU is a geometry suspicion.")
    ] = None,
    duplicate_iou: Annotated[
        float | None, _threshold("Same-class labels overlapping this much are duplicates.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Rank this dataset's reviewed labels by evidence that they may be wrong.

    Each finding is a suspicion, not a confirmed error: look before you edit.
    Nothing is changed and no model runs. Exits 0 whenever the report was produced.
    """
    given = _predictions(predictions)
    with opened_workspace(workspace) as service:
        thresholds = SuspicionThresholds.overriding(
            min_confidence=min_confidence,
            match_iou=match_iou,
            geometry_iou=geometry_iou,
            duplicate_iou=duplicate_iou,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_suspect_annotations(dataset.id, given, thresholds)
    print_suspects(report, json_out=json_out)


def _evidence(path: Path | None) -> MissingEvidence:
    if path is None:
        return MissingEvidence()
    try:
        return MissingEvidence.model_validate(json.loads(path.read_bytes().decode("utf-8")))
    except (OSError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise typer.BadParameter(validation_summary(exc)) from exc
        raise typer.BadParameter(f"{path} is not readable JSON: {exc}") from exc


def _class_confidence(given: list[str] | None) -> dict[str, float]:
    found: dict[str, float] = {}
    for one in given or []:
        name, sep, value = one.rpartition("=")
        try:
            found[name] = float(value)
        except ValueError:
            sep = ""
        if not sep or not name:
            raise typer.BadParameter(f"--class-confidence takes CLASS=VALUE, not {one!r}")
    return found


@dataset_app.command("missing-annotations")
def dataset_missing_annotations(
    project: ProjectOption,
    predictions: Annotated[
        Path | None,
        typer.Option(
            help='A JSON file {"predictions": [{model, id, unit_id, label_class, bbox, '
            'confidence}], "negatives": [{unit_id, label_class?, bbox?}], "ignored": [...]} '
            "of predictions already made and regions a person stated. Omit to suggest nothing."
        ),
    ] = None,
    min_confidence: Annotated[
        float | None, _threshold("Predictions scoring below this are not suggested.")
    ] = None,
    class_confidence: Annotated[
        list[str] | None,
        typer.Option(help="CLASS=VALUE: that class's own minimum confidence. Repeatable."),
    ] = None,
    match_iou: Annotated[
        float | None, _threshold("A label covers a prediction at this IoU or more.")
    ] = None,
    duplicate_iou: Annotated[
        float | None, _threshold("Same-class predictions overlapping this much are one.")
    ] = None,
    region_cover: Annotated[
        float | None, _threshold("Share of a box inside a region for the region to hold it.")
    ] = None,
    min_area: Annotated[
        float | None, _threshold("Boxes smaller than this, in square pixels, are dropped.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Suggest objects a model found that no label in this dataset covers.

    Each suggestion is a suggestion, not a confirmed omission: look before you label.
    Nothing is written and no model runs. Exits 0 whenever the report was produced.
    """
    given = _evidence(predictions)
    per_class = _class_confidence(class_confidence)
    with opened_workspace(workspace) as service:
        thresholds = MissingThresholds.overriding(
            class_confidence=per_class,
            min_confidence=min_confidence,
            match_iou=match_iou,
            duplicate_iou=duplicate_iou,
            region_cover=region_cover,
            min_area=min_area,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        report = QualityService(service).assess_missing_annotations(dataset.id, given, thresholds)
    print_missing(report, json_out=json_out)


class _QueueFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: list[ReviewCandidate] = Field(default_factory=list)
    suspect: SuspectAnnotationReport | None = None
    missing: MissingAnnotationReport | None = None
    reviewed: list[str] = Field(default_factory=list)
    reopen: list[str] = Field(default_factory=list)


def _queue_evidence(path: Path | None, reopen: list[str], reopen_all: bool) -> ReviewEvidence:
    try:
        given = (
            _QueueFile()
            if path is None
            else _QueueFile.model_validate(json.loads(path.read_bytes().decode("utf-8")))
        )
        return review_evidence(
            candidates=given.candidates,
            suspect=given.suspect,
            missing=given.missing,
            reviewed=given.reviewed,
            reopen=[*given.reopen, *reopen],
            reopen_all=reopen_all,
        )
    except (OSError, ValueError) as exc:
        if isinstance(exc, ValidationError):
            raise typer.BadParameter(validation_summary(exc)) from exc
        raise typer.BadParameter(f"{path} is not readable JSON: {exc}") from exc


@dataset_app.command("review-queue")
def dataset_review_queue(
    project: ProjectOption,
    evidence: Annotated[
        Path | None,
        typer.Option(
            help='A JSON file {"candidates": [{key, kind, unit_id, label_class, annotation_id?, '
            'model?, probabilities?, disagreement?, confidence?, reason?}], "suspect": REPORT, '
            '"missing": REPORT, "reviewed": [KEY], "reopen": [KEY]}; REPORT is the --json output '
            "of suspect-annotations or missing-annotations. Omit to queue nothing."
        ),
    ] = None,
    size: Annotated[int | None, _threshold("Most items to queue, 1 to 500.")] = None,
    seed: Annotated[int | None, _threshold("Seed of the tie-breaking order.")] = None,
    uncertainty: Annotated[
        UncertaintyMethod | None,
        _threshold("entropy or margin, for candidates carrying a full class distribution."),
    ] = None,
    uncertainty_weight: Annotated[float | None, _threshold("Weight of uncertainty.")] = None,
    diversity_weight: Annotated[float | None, _threshold("Weight of diversity.")] = None,
    coverage_weight: Annotated[float | None, _threshold("Weight of coverage.")] = None,
    max_per_class: Annotated[int | None, _threshold("Most items one class may take.")] = None,
    max_per_sequence: Annotated[int | None, _threshold("Most items one sequence may take.")] = None,
    reopen: Annotated[
        list[str] | None,
        typer.Option(help="KEY of a reviewed candidate to queue again. Repeatable."),
    ] = None,
    reopen_all: Annotated[
        bool, typer.Option("--reopen-all", help="Queue every reviewed candidate again.")
    ] = False,
    vectors: Annotated[
        bool,
        typer.Option(
            "--vectors",
            help="Measure diversity with the stored whole-image vectors of the curated model.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Rank review candidates by uncertainty, diversity and coverage for a person to look at.

    A ranking only: nothing is labeled and no state moves, and no model runs. Reviewed candidates
    are left out unless reopened. A parameter out of range exits 1 with
    INVALID_REVIEW_QUEUE_PARAMETERS. Exits 0 whenever the queue was produced.
    """
    given = _queue_evidence(evidence, reopen or [], reopen_all)
    with opened_workspace(workspace) as service:
        parameters = ReviewQueueParameters.overriding(
            uncertainty_weight=uncertainty_weight,
            diversity_weight=diversity_weight,
            coverage_weight=coverage_weight,
            size=size,
            seed=seed,
            uncertainty=uncertainty,
            max_per_class=max_per_class,
            max_per_sequence=max_per_sequence,
        )
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        queue = QualityService(service).rank_review_queue(
            dataset.id,
            given,
            parameters,
            embedding_model=workspace_embedder(service).model if vectors else None,
        )
    print_review_queue(queue, json_out=json_out)


@dataset_app.command("remove-asset")
def dataset_remove_asset(
    asset_id: Annotated[UUID, typer.Argument(help="The asset to take out of the dataset.")],
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Take one asset out of a project's dataset. Membership only.

    The asset, its annotations, its stored bytes and every release that already
    holds it stay as they were. An asset that was not a member changes nothing
    and is not an error. Re-promoting the batch it came from puts it back.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        removed = DatasetService(service).remove_asset(dataset.id, asset_id, actor=DatasetActor.CLI)
    if json_out:
        document(wire.dataset_asset_removal(dataset.id, asset_id, removed=removed))
        return
    if removed:
        note(f"Removed asset {asset_id} from {resolved.name!r}'s dataset.")
    else:
        note(f"Asset {asset_id} was not in {resolved.name!r}'s dataset; nothing changed.")


@dataset_app.command("changes")
def dataset_changes(
    project: ProjectOption,
    limit: Annotated[
        int,
        typer.Option(
            "--limit", min=1, max=CHANGES_PAGE_MAX, help="How many entries to show at most."
        ),
    ] = CHANGES_PAGE,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Read a project's dataset change log, oldest entry first.

    Append-only: every promote that added something and every removal that took
    something out, with the surface that did it. A page at a time; `total`
    counts the whole log.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        dataset = ProjectService(service).get_dataset(resolved.id)
        found = DatasetService(service).changes(dataset.id)
    shown = found[offset : offset + limit]
    if json_out:
        document({"items": [wire.dataset_change(one) for one in shown], "total": len(found)})
        return
    table(_CHANGE_COLUMNS, [_change_row(one) for one in shown])
    if not found:
        note(f"No changes to {resolved.name!r}'s dataset yet.")
    elif offset + len(shown) < len(found):
        note(
            f"Showing {len(shown)} of {len(found)}; "
            f"--offset {offset + len(shown)} for the next page."
        )


def _change_row(value: DatasetChange) -> tuple[str, str, str, str, str]:
    return (
        moment(value.occurred_at),
        value.operation,
        value.actor or "-",
        str(len(value.subject_ids)),
        str(value.subject_ids[0]) if value.subject_ids else "-",
    )
