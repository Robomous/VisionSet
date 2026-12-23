# usage: from visionset.server.routes import embeddings
"""Dataset embeddings: compute the vectors SigLIP 2 gives images and regions, and list them.

One process-wide embedder of the curated checkpoint serves every request, one run at a
time, and reads its weights from the local Hugging Face cache only; a cache without them is 409
`INFERENCE_CONNECTION_NOT_SET_UP`, never a download. The work runs inside the request.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query

from visionset.inference import embedding_session, run_similarity_search, workspace_embedder
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    OutlierMethod,
    OutlierParameters,
    ProjectionParameters,
    RegionExtraction,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    SubsetMethod,
    SubsetParameters,
)
from visionset.kernel.domain.embedding_region import MAX_CONTEXT_MARGIN, MAX_MIN_SIDE
from visionset.kernel.services import EmbeddingService, QualityService
from visionset.server.dependencies import WorkspaceDep, protected_router
from visionset.server.embedding_evidence_models import (
    EmbeddingEvidenceOut,
    EmbeddingOutlierReportOut,
    EmbeddingProjectionReportOut,
    EmbeddingRepresentativenessReportOut,
    EmbeddingSubsetReportOut,
)
from visionset.server.embedding_models import (
    AssetEmbedRequest,
    EmbeddingListOut,
    EmbeddingRunOut,
    RegionEmbedRequest,
)
from visionset.server.errors import documented
from visionset.server.near_duplicate_models import NearDuplicateBody, NearDuplicatesOut
from visionset.server.similarity_models import SimilaritySearchBody, SimilaritySearchOut

router = protected_router(prefix="/projects/{project_id}", tags=["embeddings"])
dataset_router = protected_router(prefix="/datasets/{dataset_id}", tags=["embeddings"])

_DEFAULTS = DEFAULT_REGION_EXTRACTION


@router.post("/embeddings/assets", responses=documented(404, 409))
def embed_assets(
    workspace: WorkspaceDep, project_id: UUID, body: AssetEmbedRequest
) -> EmbeddingRunOut:
    """Embed each whole image named with SigLIP 2, storing a vector beside each asset.

    A vector already stored under the same content, model and preprocessing is reused,
    never recomputed. Refused with `PROJECT_NOT_FOUND` or `ASSET_NOT_FOUND` for one that is
    not there, `UNSUPPORTED_MEDIA` for an asset that is not an image, and `EMBEDDING_INVALID`
    for no asset, more than 10,000 or a vector the model got wrong, and `CORRUPT_MEDIA` for an
    image that cannot be decoded. A failure part way can leave the vectors of earlier groups
    stored. The service also knows
    `ANNOTATION_NOT_FOUND` and `ANNOTATION_NOT_AT_OCCURRENCE`, which a request that names
    only assets never raises. The weights must already be in the Hugging Face cache:
    otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
    """
    with embedding_session(workspace) as embedder:
        report = EmbeddingService(workspace).embed(
            project_id,
            [EmbeddingSubject.of_asset(one) for one in body.asset_ids],
            embedder.model,
            embedder,
        )
        return EmbeddingRunOut.of(embedder.model, report)


@router.post("/embeddings/regions", responses=documented(404, 409))
def embed_confirmed_regions(
    workspace: WorkspaceDep, project_id: UUID, body: RegionEmbedRequest
) -> EmbeddingRunOut:
    """Embed every 2D region of the confirmed images of a batch, or of images named.

    A region is embedded only when a person has confirmed its asset; the regions of other
    assets are left out and not reported. A region with no pixels to crop is reported
    `excluded` with reason `no_pixels`. Name `batch_id` or `asset_ids`, not both: both or
    neither, an empty `asset_ids` or more than 10,000 regions is `EMBEDDING_INVALID`, and an
    image that cannot be decoded `CORRUPT_MEDIA`; a failure part way can leave the vectors of
    earlier groups stored. Refused with `PROJECT_NOT_FOUND`, `BATCH_NOT_FOUND` or
    `ASSET_NOT_FOUND` for one that is not there. The weights must already be in the Hugging
    Face cache: otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
    """
    with embedding_session(workspace) as embedder:
        report = EmbeddingService(workspace).embed_confirmed(
            project_id,
            embedder.model,
            embedder,
            asset_ids=body.asset_ids,
            batch_id=body.batch_id,
            extraction=body.extraction(),
        )
        return EmbeddingRunOut.of(embedder.model, report)


@router.post("/embeddings/search", responses=documented(404, 409))
def search_similar(
    workspace: WorkspaceDep, project_id: UUID, body: SimilaritySearchBody
) -> SimilaritySearchOut:
    """The dataset images, or regions, nearest one already embedded asset or region, or a text.

    The subject's own current vector under the curated model is the query; nothing is uploaded
    or written, and for an asset or region subject no model runs. A `text` query runs the
    curated SigLIP 2 text tower, which encodes it once, never stored, into the same space and
    ranks `kind` vectors: English, at most 300 characters and 64 tokens, no prompt template. An
    asset searches asset vectors and a region searches region vectors. Candidates are the
    dataset's trunk, or a release's images with `release_id`; `filters` and `exclude_self`
    narrow them before they are ranked by cosine, best first, ties by asset, annotation,
    occurrence and key. Pages run to rank 1,000. A subject with no current vector is
    `EMBEDDING_NOT_FOUND`; a region search over a release, a split filter with no folds, a
    subject naming both or neither, a text beside either, or `kind` without text is
    `EMBEDDING_INVALID`; a blank, over-long, control or invisible-character text is
    `TEXT_QUERY_INVALID`; an encoder that is not the stored vectors' admitted pair is
    `TEXT_ENCODER_UNSUPPORTED`, and uncached weights `INFERENCE_CONNECTION_NOT_SET_UP`; an
    unknown project, asset, annotation or release is `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND`,
    `ANNOTATION_NOT_FOUND` or `RELEASE_NOT_FOUND`; a cursor of another search is
    `ANALYTICS_TOKEN_INVALID`, and one issued before a vector or label changed
    `ANALYTICS_SELECTION_STALE`. The service also knows `DATASET_NOT_FOUND` and
    `ANALYTICS_SCOPE_UNSUPPORTED`, which a request here, scoped to its project's own dataset or
    a release, never raises. See `docs/content/quality.md#similarity-search`.
    """
    model = workspace_embedder(workspace).model
    found = run_similarity_search(workspace, project_id, body.to_query(), model)
    return SimilaritySearchOut.of(found)


@router.post("/embeddings/near-duplicates", responses=documented(404, 409))
def find_near_duplicates(
    workspace: WorkspaceDep, project_id: UUID, body: NearDuplicateBody
) -> NearDuplicatesOut:
    """Exact duplicates by content digest, and near duplicates by stored embedding.

    Compares the current vectors of the curated model already stored; no model runs and
    nothing is deleted, merged or written. Each vector retrieves its `candidates` nearest
    and the pairs at least `threshold` form groups in which every pair clears it; a pair
    across groups is a bridge, and marks both groups `chained`. A region comparison over a
    release, or more than 1,000 vectors, is `EMBEDDING_INVALID`; an unknown project or
    release is `PROJECT_NOT_FOUND` or `RELEASE_NOT_FOUND`. The service also knows
    `DATASET_NOT_FOUND` and `ANALYTICS_SCOPE_UNSUPPORTED`, which a request here never raises.
    See `docs/content/quality.md#near-duplicates`.
    """
    model = workspace_embedder(workspace).model
    report = QualityService(workspace).assess_near_duplicates(project_id, body.to_query(), model)
    return NearDuplicatesOut.of(report)


@router.get("/assets/{asset_id}/embeddings", responses=documented(404))
def list_asset_embeddings(
    workspace: WorkspaceDep,
    project_id: UUID,
    asset_id: UUID,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingListOut:
    """The vectors the asset carries, oldest first, and whether each is still current.

    A vector is current when its key is the one its asset or annotation would get now under
    the curated model and the region rule given here; a moved box, a changed image or
    another rule leaves it stale. A stale vector stays stored. Reads no weights. An unknown
    project or asset is `PROJECT_NOT_FOUND` or `ASSET_NOT_FOUND`.
    """
    model = workspace_embedder(workspace).model
    found = EmbeddingService(workspace).listing(
        project_id,
        asset_id,
        model,
        RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingListOut.of(model, list(found))


@dataset_router.get("/embeddings", responses=documented(404))
def dataset_embedding_evidence(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingEvidenceOut:
    """Embedding coverage of the dataset's trunk, and which stored vectors are stale, and why.

    Judged against the curated model and the region rule given here. Read-only: reads no
    vector and no weights, and changes nothing. An unknown dataset is `DATASET_NOT_FOUND`.
    See `docs/content/quality.md#embedding-evidence`.
    """
    evidence = QualityService(workspace).assess_embeddings(
        dataset_id,
        workspace_embedder(workspace).model,
        RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingEvidenceOut.of(evidence)


@dataset_router.get("/outliers", responses=documented(404))
def dataset_outliers(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
    method: OutlierMethod | None = None,
    k: int | None = None,
    max_lof: float | None = None,
    max_knn_distance: float | None = None,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingOutlierReportOut:
    """Stored vectors of the dataset's trunk unlike their neighbours, under the curated model.

    Read-only: reads current vectors, runs no model and changes nothing. Every flag is `info`, a
    signal and never a defect. Fewer than `k + 1` vectors, or more than one call judges, are
    reported in `status` and flag nothing. An omitted parameter takes its default; one out of
    range is 422 `INVALID_OUTLIER_PARAMETERS`; an unknown dataset is `DATASET_NOT_FOUND`. The
    region rule applies to `kind=region`. See `docs/content/quality.md#embedding-outliers`.
    """
    parameters = OutlierParameters.overriding(
        method=method, k=k, max_lof=max_lof, max_knn_distance=max_knn_distance
    )
    report = QualityService(workspace).assess_embedding_outliers(
        dataset_id,
        workspace_embedder(workspace).model,
        parameters,
        kind=kind,
        extraction=RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingOutlierReportOut.of(report)


@dataset_router.get("/representativeness", responses=documented(404))
def dataset_representativeness(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
    k: int | None = None,
    clusters: int | None = None,
    min_group_size: int | None = None,
    coverage_radius: float | None = None,
    seed: int | None = None,
    group_by: RepresentativenessGrouping | None = None,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingRepresentativenessReportOut:
    """How unique and how representative the dataset's stored vectors are, under the curated model.

    Read-only: reads current vectors, runs no model and changes nothing. Every score is `info`: a
    rare vector is not a defective one. A group with too few vectors, or more than one call
    scores, is reported in `status` and scored not at all. An omitted parameter takes its
    default; one out of range, or `group_by=label_class` with `kind=asset`, is 422
    `INVALID_REPRESENTATIVENESS_PARAMETERS`; an unknown dataset is `DATASET_NOT_FOUND`. See
    `docs/content/quality.md#embedding-uniqueness-and-representativeness`.
    """
    parameters = RepresentativenessParameters.overriding(
        k=k,
        clusters=clusters,
        min_group_size=min_group_size,
        coverage_radius=coverage_radius,
        seed=seed,
        group_by=group_by,
    )
    report = QualityService(workspace).assess_embedding_representativeness(
        dataset_id,
        workspace_embedder(workspace).model,
        parameters,
        kind=kind,
        extraction=RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingRepresentativenessReportOut.of(report)


@dataset_router.get("/subset", responses=documented(404))
def dataset_subset(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    budget: int,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
    method: SubsetMethod | None = None,
    seed: int | None = None,
    min_per_class: int | None = None,
    max_per_class: int | None = None,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingSubsetReportOut:
    """Preview `budget` diverse stored vectors; changes nothing. Class limits need `kind=region`.

    Unsatisfiable limits are 422 `INVALID_SUBSET_PARAMETERS`; an unknown dataset is
    `DATASET_NOT_FOUND`. See `docs/content/quality.md#embedding-subsets`.
    """
    parameters = SubsetParameters.overriding(
        budget=budget,
        method=method,
        seed=seed,
        min_per_class=min_per_class,
        max_per_class=max_per_class,
    )
    report = QualityService(workspace).preview_embedding_subset(
        dataset_id,
        workspace_embedder(workspace).model,
        parameters,
        kind=kind,
        extraction=RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingSubsetReportOut.of(report)


@dataset_router.get("/projection", responses=documented(404))
def dataset_projection(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
    method: str | None = None,
    limit: int | None = None,
    k: int | None = None,
    seed: int | None = None,
    min_per_class: int | None = None,
    context_margin: Annotated[
        float, Query(ge=0.0, le=MAX_CONTEXT_MARGIN)
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[int, Query(ge=1, le=MAX_MIN_SIDE)] = _DEFAULTS.min_side,
    square: bool = _DEFAULTS.square,
    mask_outside: bool = _DEFAULTS.mask_outside,
) -> EmbeddingProjectionReportOut:
    """Project stored vectors to a plane, read-only; its distances are never a similarity.

    `method` is `pca`. An unknown one, or a value out of range, is 422
    `INVALID_PROJECTION_PARAMETERS`. See `docs/content/quality.md#embedding-projection`.
    """
    parameters = ProjectionParameters.overriding(
        method=method, limit=limit, k=k, seed=seed, min_per_class=min_per_class
    )
    report = QualityService(workspace).project_embeddings(
        dataset_id,
        workspace_embedder(workspace).model,
        parameters,
        kind=kind,
        extraction=RegionExtraction(
            context_margin=context_margin,
            min_side=min_side,
            square=square,
            mask_outside=mask_outside,
        ),
    )
    return EmbeddingProjectionReportOut.of(report)
