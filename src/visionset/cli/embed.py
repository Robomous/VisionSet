# usage: from visionset.cli.embed import embed_app
"""``visionset embed`` — the vectors SigLIP 2 gives the assets and confirmed regions of a project.

``run`` embeds the 2D regions of the confirmed assets of a batch or of named assets, and
with ``--assets`` the whole images too, and stores each vector beside its asset; a vector
already stored under the same content, model and extraction rule is reused. ``list`` shows
what an asset carries and whether each vector is still current. ``search`` ranks the dataset's
images or regions by how near they are to one already embedded, or to a text the curated text
tower encodes, and ``near-duplicates`` lists identical images and groups of near-identical
ones; neither reads weights except to encode a text. Weights are read
from the local Hugging Face cache only; ``visionset inference download`` is the one way they
arrive.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import domain_errors, refused_input, validation_summary
from visionset.cli._output import JsonOption, document, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.analytics import Fold, ReleaseOption
from visionset.inference.siglip_embedder import (
    DEFAULT_MODEL_ID,
    SiglipEmbedder,
    blob_reader,
    workspace_embedder,
)
from visionset.inference.siglip_text_encoder import run_similarity_search
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    MAX_EMBEDDING_SUBJECTS,
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    SIMILARITY_DEFAULT_LIMIT,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingOutcome,
    EmbeddingReport,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    GeometryType,
    NearDuplicateQuery,
    NearDuplicateReport,
    NearDuplicateSubject,
    RegionExtraction,
    SimilarityQuery,
    SimilarityResult,
)
from visionset.kernel.errors import EmbeddingInvalid
from visionset.kernel.services import (
    BatchService,
    EmbeddingService,
    ProjectService,
    QualityService,
    ReleaseService,
    WorkspaceService,
)

embed_app = typer.Typer(
    help="Embed the assets and confirmed regions of a project with SigLIP 2, and list the vectors.",
    no_args_is_help=True,
)

BatchOption = Annotated[
    UUID | None, typer.Option("--batch", help="Every asset of this batch, by id.")
]
AssetsOption = Annotated[
    list[UUID] | None,
    typer.Option("--asset", help="An asset, by id. Repeat for several."),
]
ModelOption = Annotated[
    str,
    typer.Option(
        "--model", help="The checkpoint. Only the curated SigLIP 2 base model is embedded."
    ),
]
DeviceOption = Annotated[str, typer.Option("--device", help="cpu, cuda, cuda:N or mps.")]
ContextMarginOption = Annotated[
    float,
    typer.Option(help="Share of a region's width and height added on each side of its window."),
]
MinSideOption = Annotated[int, typer.Option(help="The smallest side, in pixels, of a window.")]
NoSquareOption = Annotated[
    bool, typer.Option("--no-square", help="Keep the window's own aspect ratio.")
]
MaskOutsideOption = Annotated[
    bool,
    typer.Option("--mask-outside", help="Hide the pixels of the window outside the region."),
]


def _extraction(
    context_margin: float, min_side: int, no_square: bool, mask_outside: bool
) -> RegionExtraction:
    try:
        return RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=not no_square,
            mask_outside=mask_outside,
        )
    except ValueError as exc:
        raise refused_input(f"the region extraction is not valid: {exc}") from exc


def _one_selection(batch: UUID | None, assets: Sequence[UUID] | None) -> None:
    if (batch is None) == (not assets):
        raise refused_input("name either a batch with --batch or assets with --asset, and not both")


def _asset_ids(
    service: WorkspaceService, batch: UUID | None, assets: Sequence[UUID] | None
) -> list[UUID]:
    if batch is not None:
        return [one.id for one in BatchService(service).assets(batch) if one.modality == "image"]
    return list(dict.fromkeys(assets or ()))


def _summary(report: EmbeddingReport) -> str:
    reasons: dict[str, int] = {}
    for outcome in report.outcomes:
        if outcome.reason is not None:
            reasons[outcome.reason.value] = reasons.get(outcome.reason.value, 0) + 1
    why = ", ".join(f"{name}: {count}" for name, count in sorted(reasons.items()))
    left_out = f" ({why})" if why else ""
    return (
        f"{len(report.outcomes)} subject(s): {report.computed} computed, "
        f"{report.reused} reused, {report.excluded} excluded{left_out}"
    )


@embed_app.command("run")
def embed_run(
    project: ProjectOption,
    batch: BatchOption = None,
    asset: AssetsOption = None,
    regions: Annotated[
        bool, typer.Option("--regions", help="Embed the confirmed regions. The default.")
    ] = False,
    whole_assets: Annotated[
        bool, typer.Option("--assets", help="Embed each whole image as well.")
    ] = False,
    model: ModelOption = DEFAULT_MODEL_ID,
    device: DeviceOption = "cpu",
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Embed confirmed regions, and with --assets whole images, storing each vector.

    A region is embedded only when a person has confirmed its asset; the regions of other
    assets are left out and not reported. A region with no pixels to crop is reported excluded.
    A vector already stored under the same content, model and region rule is reused, never
    recomputed. Each request to the model is stored only if every vector it computed is valid.
    The weights must already be in the Hugging Face cache.
    """
    _one_selection(batch, asset)
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        embedder = SiglipEmbedder(blob_reader(service), model_id=model, device=device)
        embeddings = EmbeddingService(service)
        outcomes: list[EmbeddingOutcome] = []
        if regions or not whole_assets:
            report = embeddings.embed_confirmed(
                resolved.id,
                embedder.model,
                embedder,
                asset_ids=None if batch is not None else _asset_ids(service, None, asset),
                batch_id=batch,
                extraction=extraction,
            )
            outcomes.extend(report.outcomes)
        if whole_assets:
            ids = _asset_ids(service, batch, asset)
            if not ids:
                raise EmbeddingInvalid("there is no image asset to embed")
            subjects = [EmbeddingSubject.of_asset(one) for one in ids]
            for start in range(0, len(subjects), MAX_EMBEDDING_SUBJECTS):
                report = embeddings.embed(
                    resolved.id,
                    subjects[start : start + MAX_EMBEDDING_SUBJECTS],
                    embedder.model,
                    embedder,
                    extraction,
                )
                outcomes.extend(report.outcomes)
    final = EmbeddingReport(outcomes=tuple(outcomes))
    if json_out:
        document(wire.embedding_run(embedder.model, final))
        return
    typer.echo(_summary(final))


@embed_app.command("list")
def embed_list(
    project: ProjectOption,
    batch: BatchOption = None,
    asset: AssetsOption = None,
    model: ModelOption = DEFAULT_MODEL_ID,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the vectors the assets carry, and whether each is current.

    A vector is current when its key is the one its asset or annotation would get now under
    the model and region rule named here; a moved box, a changed image, another model or
    another rule leaves it stale. A stale vector stays stored.
    """
    _one_selection(batch, asset)
    extraction = _extraction(context_margin, min_side, no_square, mask_outside)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        identity = SiglipEmbedder(blob_reader(service), model_id=model).model
        embeddings = EmbeddingService(service)
        found = [
            item
            for asset_id in _asset_ids(service, batch, asset)
            for item in embeddings.listing(resolved.id, asset_id, identity, extraction)
        ]
    if json_out:
        document(wire.embedding_list(identity, found))
        return
    table(
        ["KEY", "KIND", "ASSET", "ANNOTATION", "DIM", "STATE"],
        [
            [
                item.embedding.key,
                item.embedding.kind.value,
                str(item.embedding.asset_id),
                _text(item.embedding.annotation_id) or "-",
                str(item.embedding.dimension),
                "current" if item.current else "stale",
            ]
            for item in found
        ],
    )


@embed_app.command("search")
def embed_search(
    project: ProjectOption,
    asset: Annotated[
        UUID | None,
        typer.Option("--asset", help="Search with this asset's whole-image vector."),
    ] = None,
    annotation: Annotated[
        UUID | None,
        typer.Option("--annotation", help="Search regions with this annotation's region vector."),
    ] = None,
    occurrence: Annotated[
        UUID | None,
        typer.Option(
            "--occurrence", help="A check: the frame occurrence the annotation is observed at."
        ),
    ] = None,
    text: Annotated[
        str | None,
        typer.Option("--text", help="Search with this English description instead."),
    ] = None,
    regions: Annotated[
        bool, typer.Option("--regions", help="With --text, rank regions instead of images.")
    ] = False,
    release: ReleaseOption = None,
    classes: Annotated[
        list[str] | None,
        typer.Option("--class", help="Only candidates holding this class. Repeat for several."),
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None,
        typer.Option("--geometry", help="Only candidates holding this geometry kind."),
    ] = None,
    splits: Annotated[
        list[Fold] | None,
        typer.Option("--split", help="Only this fold of a release. Repeat for several."),
    ] = None,
    include_self: Annotated[
        bool, typer.Option("--include-self", help="Keep the subject's own asset or region.")
    ] = False,
    limit: Annotated[
        int, typer.Option("--limit", help="How many to return: 1 to 200.")
    ] = SIMILARITY_DEFAULT_LIMIT,
    cursor: Annotated[
        str | None, typer.Option("--cursor", help="The previous page's next cursor.")
    ] = None,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Rank the dataset's images, or regions, by how near they are to one embedded, or to a text.

    The subject's own current vector under the curated model is the query; nothing is written,
    and for an asset or annotation no model runs. An asset searches images and an annotation
    searches regions. --text is encoded by the curated SigLIP 2 text tower into the same space,
    once and never stored: English, at most 300 characters and 64 tokens, no prompt template; it
    ranks images, or regions with --regions. Filters and --include-self apply before ranking;
    scores are cosine in [-1, 1], higher is closer. --release searches a release's images only.
    """
    with domain_errors():
        try:
            query = SimilarityQuery.checked(
                asset_id=asset,
                annotation_id=annotation,
                occurrence_id=occurrence,
                text=text,
                kind=EmbeddingSubjectKind.REGION if regions else None,
                filters={
                    "classes": classes or [],
                    "geometry_kinds": geometry_kinds or [],
                    "splits": [str(one) for one in splits or ()],
                },
                exclude_self=not include_self,
                extraction={
                    "context_margin": context_margin,
                    "min_side": min_side,
                    "square": not no_square,
                    "mask_outside": mask_outside,
                },
                limit=limit,
                cursor=cursor,
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        if release is not None:
            found = ReleaseService(service).resolve(project, release)
            scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=found.id)
            query = query.model_copy(update={"scope": scope})
        model = workspace_embedder(service).model
        result = run_similarity_search(service, resolved.id, query, model)
    if json_out:
        document(wire.similarity_search(result))
        return
    _print_search(result)


def _print_search(result: SimilarityResult) -> None:
    if result.text is not None:
        typer.echo(f"text: {result.text.text!r} ({result.text.limits})")
    typer.echo(
        f"{result.subject_kind.value} search over {result.scope.kind.value} {result.scope.id}: "
        f"{result.considered} considered of {result.size} indexed ({result.score})"
    )
    table(
        ["SCORE", "ASSET", "ANNOTATION", "OCCURRENCE"],
        [
            [
                f"{hit.score:.4f}",
                str(hit.asset_id),
                _text(hit.annotation_id) or "-",
                _text(hit.occurrence_id) or "-",
            ]
            for hit in result.hits
        ],
    )
    if result.next_cursor is not None:
        typer.echo(f"next cursor: {result.next_cursor}")


@embed_app.command("near-duplicates")
def embed_near_duplicates(
    project: ProjectOption,
    regions: Annotated[
        bool, typer.Option("--regions", help="Compare 2D labels' regions instead of images.")
    ] = False,
    release: ReleaseOption = None,
    threshold: Annotated[
        float, typer.Option("--threshold", help="The lowest cosine of a near pair: 0.5 to 1.")
    ] = NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    candidates: Annotated[
        int, typer.Option("--candidates", help="Nearest vectors each retrieves: 1 to 50.")
    ] = NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    limit: Annotated[
        int, typer.Option("--limit", help="The most groups and bridges shown: 1 to 200.")
    ] = NEAR_DUPLICATE_DEFAULT_LIMIT,
    context_margin: ContextMarginOption = DEFAULT_REGION_EXTRACTION.context_margin,
    min_side: MinSideOption = DEFAULT_REGION_EXTRACTION.min_side,
    no_square: NoSquareOption = False,
    mask_outside: MaskOutsideOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List identical images, and groups of near-identical images or regions.

    Identical images share a content digest. Near duplicates compare the curated model's
    current stored vectors: every pair inside a group is at least --threshold, and a pair
    across groups is listed as a bridge. Nothing runs a model and nothing is deleted or moved.
    --release compares a release's images, images only.
    """
    with domain_errors():
        try:
            query = NearDuplicateQuery.model_validate(
                {
                    "kind": EmbeddingSubjectKind.REGION if regions else EmbeddingSubjectKind.ASSET,
                    "threshold": threshold,
                    "candidates": candidates,
                    "limit": limit,
                    "extraction": {
                        "context_margin": context_margin,
                        "min_side": min_side,
                        "square": not no_square,
                        "mask_outside": mask_outside,
                    },
                }
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        if release is not None:
            found = ReleaseService(service).resolve(project, release)
            scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=found.id)
            query = query.model_copy(update={"scope": scope})
        model = workspace_embedder(service).model
        report = QualityService(service).assess_near_duplicates(resolved.id, query, model)
    if json_out:
        document(wire.near_duplicates(report))
        return
    _print_near_duplicates(report)


def _print_near_duplicates(report: NearDuplicateReport) -> None:
    typer.echo(
        f"{report.subject_kind.value} near duplicates over {report.scope.kind.value} "
        f"{report.scope.id}: {report.vectors} vectors compared at cosine >= {report.threshold}, "
        f"{report.unembedded} without a vector"
    )
    for one in report.exact:
        typer.echo(f"identical {one.content_hash}: {', '.join(map(str, one.asset_ids))}")
    table(
        ["GROUP", "MIN", "MAX", "CHAINED", "MEMBERS"],
        [
            [
                str(at),
                f"{group.min_score:.4f}",
                f"{group.max_score:.4f}",
                "yes" if group.chained else "no",
                ", ".join(_named(one) for one in group.members),
            ]
            for at, group in enumerate(report.groups, start=1)
        ],
    )
    for bridge in report.bridges:
        typer.echo(f"bridge {bridge.score:.4f}: {_named(bridge.left)} ~ {_named(bridge.right)}")
    if report.truncated:
        typer.echo(
            f"cut to {len(report.groups)} of {report.groups_total} groups and "
            f"{len(report.bridges)} of {report.bridges_total} bridges; raise --limit"
        )


def _named(subject: NearDuplicateSubject) -> str:
    return str(subject.asset_id if subject.annotation_id is None else subject.annotation_id)


def _text(value: UUID | None) -> str | None:
    return None if value is None else str(value)
