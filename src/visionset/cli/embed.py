# usage: from visionset.cli.embed import embed_app
"""``visionset embed`` — the vectors SigLIP 2 gives the assets and confirmed regions of a project.

``run`` embeds the 2D regions of the confirmed assets of a batch or of named assets, and
with ``--assets`` the whole images too, and stores each vector beside its asset; a vector
already stored under the same content, model and extraction rule is reused. ``list`` shows
what an asset carries and whether each vector is still current. Weights are read from the
local Hugging Face cache only; ``visionset inference download`` is the one way they arrive.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Annotated
from uuid import UUID

import typer

from visionset.cli import _shapes as shapes
from visionset.cli._errors import refused_input
from visionset.cli._output import JsonOption, document, moment, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.inference.siglip_embedder import DEFAULT_MODEL_ID, SiglipEmbedder
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    MAX_EMBEDDING_SUBJECTS,
    EmbeddingModel,
    EmbeddingOutcome,
    EmbeddingReport,
    EmbeddingSubject,
    RegionExtraction,
)
from visionset.kernel.errors import EmbeddingInvalid
from visionset.kernel.services import (
    BatchService,
    EmbeddingService,
    ProjectService,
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


def _reader(service: WorkspaceService) -> Callable[[str], bytes]:
    def read(content_hash: str) -> bytes:
        with service.blob_store.get(content_hash) as stream:
            return stream.read()

    return read


def _one_selection(batch: UUID | None, assets: Sequence[UUID] | None) -> None:
    if (batch is None) == (not assets):
        raise refused_input("name either a batch with --batch or assets with --asset, and not both")


def _asset_ids(
    service: WorkspaceService, batch: UUID | None, assets: Sequence[UUID] | None
) -> list[UUID]:
    if batch is not None:
        return [one.id for one in BatchService(service).assets(batch) if one.modality == "image"]
    return list(dict.fromkeys(assets or ()))


def _identity(model: EmbeddingModel) -> shapes.EmbeddingModelIdentity:
    return {
        "model_id": model.model_id,
        "revision": model.revision,
        "preprocessing_hash": model.preprocessing_hash,
    }


def _outcome_row(outcome: EmbeddingOutcome) -> shapes.EmbeddingOutcomeRow:
    subject = outcome.subject
    return {
        "kind": subject.kind.value,
        "asset_id": str(outcome.asset_id),
        "annotation_id": None if subject.annotation_id is None else str(subject.annotation_id),
        "occurrence_id": None if subject.occurrence_id is None else str(subject.occurrence_id),
        "key": outcome.key,
        "status": outcome.status.value,
        "reason": None if outcome.reason is None else outcome.reason.value,
    }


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
        embedder = SiglipEmbedder(_reader(service), model_id=model, device=device)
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
        document(
            shapes.EmbeddingRun(
                model=_identity(embedder.model),
                computed=final.computed,
                reused=final.reused,
                excluded=final.excluded,
                outcomes=[_outcome_row(one) for one in final.outcomes],
            )
        )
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
        identity = SiglipEmbedder(_reader(service), model_id=model).model
        embeddings = EmbeddingService(service)
        found = [
            item
            for asset_id in _asset_ids(service, batch, asset)
            for item in embeddings.listing(resolved.id, asset_id, identity, extraction)
        ]
    if json_out:
        document(
            shapes.EmbeddingList(
                model=_identity(identity),
                items=[
                    {
                        "key": item.embedding.key,
                        "kind": item.embedding.kind.value,
                        "asset_id": str(item.embedding.asset_id),
                        "annotation_id": _text(item.embedding.annotation_id),
                        "occurrence_id": _text(item.embedding.occurrence_id),
                        "model_id": item.embedding.model_id,
                        "revision": item.embedding.revision,
                        "preprocessing_hash": item.embedding.preprocessing_hash,
                        "dimension": item.embedding.dimension,
                        "content_hash": item.embedding.content_hash,
                        "created_at": moment(item.embedding.created_at),
                        "current": item.current,
                    }
                    for item in found
                ],
            )
        )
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


def _text(value: UUID | None) -> str | None:
    return None if value is None else str(value)
