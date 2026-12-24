# usage: from visionset.mcp import embeddings
"""Embedding tools: the vectors SigLIP 2 gives the images and confirmed regions of a project.

The weights are read from the local Hugging Face cache only; a cache without them is
refused with `INFERENCE_CONNECTION_NOT_SET_UP`, never a download. The vectors themselves
are not returned: a descriptor names its stored blob by content hash.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import Field

from visionset import wire
from visionset.inference import embedding_session, run_similarity_search, workspace_embedder
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    SIMILARITY_DEFAULT_LIMIT,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    GeometryType,
    NearDuplicateQuery,
    OutlierMethod,
    OutlierParameters,
    ProjectionParameters,
    RegionExtraction,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    SimilarityQuery,
    SplitFold,
    SplitLeakageEvidence,
    SplitLeakageQuery,
    SubsetMethod,
    SubsetParameters,
)
from visionset.kernel.domain.embedding_region import MAX_CONTEXT_MARGIN, MAX_MIN_SIDE
from visionset.kernel.services import (
    EmbeddingService,
    ProjectService,
    QualityService,
    ReleaseService,
)
from visionset.mcp._errors import Refusal, from_arguments
from visionset.mcp._resolve import ProjectRef, identifier
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

_DEFAULTS = DEFAULT_REGION_EXTRACTION

ContextMargin = Annotated[
    float,
    Field(
        ge=0.0,
        le=MAX_CONTEXT_MARGIN,
        description="Share of a region's width and height added on each side of its window.",
    ),
]
MinSide = Annotated[
    int,
    Field(ge=1, le=MAX_MIN_SIDE, description="The smallest side, in pixels, of a window."),
]
Square = Annotated[bool, Field(description="Grow the window to a square.")]
MaskOutside = Annotated[
    bool, Field(description="Hide the pixels of the window outside the region.")
]


def embed_assets(
    project: ProjectRef,
    asset_ids: Annotated[
        list[str], Field(description="The image assets to embed whole, by id; at most 10000.")
    ],
) -> shapes.EmbeddingRun | Refusal:
    """Embed each whole image named with SigLIP 2, storing a vector beside each asset.

    A vector already stored under the same content, model and preprocessing is reused,
    never recomputed. `outcomes` lists each asset in the order asked as `computed` or
    `reused`. An asset that is not an image is refused with `UNSUPPORTED_MEDIA`, none or
    too many with `EMBEDDING_INVALID`, an image that cannot be decoded with `CORRUPT_MEDIA`. A
    failure part way can leave the vectors of earlier groups stored. The weights must already
    be in the Hugging Face cache, otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        subjects = [
            EmbeddingSubject.of_asset(identifier(one, what="asset_ids")) for one in asset_ids
        ]
        with embedding_session(workspace) as embedder:
            report = EmbeddingService(workspace).embed(
                resolved.id, subjects, embedder.model, embedder
            )
            return wire.embedding_run(embedder.model, report)


def embed_confirmed_regions(
    project: ProjectRef,
    batch_id: Annotated[
        str | None, Field(description="Every image of this batch, by id. Name this or asset_ids.")
    ] = None,
    asset_ids: Annotated[
        list[str] | None, Field(description="Images by id. Name this or batch_id, not both.")
    ] = None,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingRun | Refusal:
    """Embed every 2D region of the confirmed images of a batch, or of images named.

    A region is embedded only when a person has confirmed its asset; the regions of other
    assets are left out and not reported. A region with no pixels to crop is reported
    `excluded` with reason `no_pixels`. Both or neither of `batch_id` and `asset_ids`, an empty
    `asset_ids`, or more than 10000 regions to embed is refused with `EMBEDDING_INVALID`, an
    image that cannot be decoded with `CORRUPT_MEDIA`; a failure part way can leave the vectors
    of earlier groups stored. A vector already stored under the same content,
    model and region rule is reused. The weights must already be in the Hugging Face
    cache, otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        batch = None if batch_id is None else identifier(batch_id, what="batch_id")
        assets = (
            None if asset_ids is None else [identifier(one, what="asset_ids") for one in asset_ids]
        )
        with embedding_session(workspace) as embedder:
            report = EmbeddingService(workspace).embed_confirmed(
                resolved.id,
                embedder.model,
                embedder,
                asset_ids=assets,
                batch_id=batch,
                extraction=RegionExtraction(
                    context_margin=context_margin,
                    min_side=min_side,
                    square=square,
                    mask_outside=mask_outside,
                ),
            )
            return wire.embedding_run(embedder.model, report)


def list_asset_embeddings(
    project: ProjectRef,
    asset_id: Annotated[str, Field(description="The asset, by id.")],
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingList | Refusal:
    """List the vectors an asset carries, and whether each is still current.

    A vector is current when its key is the one its asset or annotation would get now
    under the curated model and the region rule given here; a moved box, a changed image
    or another rule leaves it stale. A stale vector stays stored. Reads no weights.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        aid = identifier(asset_id, what="asset_id")
        model = workspace_embedder(workspace).model
        found = EmbeddingService(workspace).listing(
            resolved.id,
            aid,
            model,
            RegionExtraction(
                context_margin=context_margin,
                min_side=min_side,
                square=square,
                mask_outside=mask_outside,
            ),
        )
        return wire.embedding_list(model, found)


def get_embedding_evidence(
    project: ProjectRef,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingEvidence | Refusal:
    """Report which dataset members carry vectors and which stored vectors are stale, and why.

    Judged against the curated model and the region rule given here. `assets_current`,
    `assets_stale_only` and `assets_without` partition the members; `stale` lists at most 20
    vectors with a `reason` (`model_changed`, `annotation_gone`, `occurrence_changed`,
    `region_changed`, `content_changed`), and `stale_total` is exact. A stale vector is
    evidence, not a defect: nothing is recomputed or deleted. Reads no weights.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        evidence = QualityService(workspace).assess_embeddings(
            dataset.id,
            workspace_embedder(workspace).model,
            RegionExtraction(
                context_margin=context_margin,
                min_side=min_side,
                square=square,
                mask_outside=mask_outside,
            ),
        )
        return wire.embedding_evidence(evidence)


def get_embedding_outliers(
    project: ProjectRef,
    kind: Annotated[
        EmbeddingSubjectKind,
        Field(description="`asset` judges whole-image vectors, `region` region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        OutlierMethod | None,
        Field(description="`lof` (the default) or `knn`: which score flags. Both are reported."),
    ] = None,
    k: Annotated[int | None, Field(description="Neighbours weighed, 1 to 50; default 5.")] = None,
    max_lof: Annotated[
        float | None, Field(description="Flag a local outlier factor above this; default 1.5.")
    ] = None,
    max_knn_distance: Annotated[
        float | None,
        Field(description="Flag a mean neighbour cosine distance above this; default 0.5."),
    ] = None,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingOutlierReport | Refusal:
    """List the dataset's stored vectors that are unlike their neighbours, under the curated model.

    Scores every current vector of `kind` by Local Outlier Factor and by mean cosine distance to
    its `k` nearest neighbours; stale vectors are counted in `stale` and never judged. `status`
    is `judged`, `not_enough_vectors` (fewer than `k + 1`) or `too_many_vectors` (more than
    500), and only `judged` flags anything. `outliers` lists at most 20, highest score first,
    each with `asset_id`, `annotation_id` and `occurrence_id` for a region, both scores and a
    `reason`. Every flag is `info`: a rare but valid scene is flagged too, so never reject,
    delete or relabel on one; show it to the person. Reads stored vectors, changes nothing and
    runs no model.
    """
    with opened_workspace() as workspace:
        parameters = OutlierParameters.overriding(
            method=method, k=k, max_lof=max_lof, max_knn_distance=max_knn_distance
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).assess_embedding_outliers(
            dataset.id,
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
        return wire.embedding_outlier_report(report)


def get_embedding_representativeness(
    project: ProjectRef,
    kind: Annotated[
        EmbeddingSubjectKind,
        Field(description="`asset` scores whole-image vectors, `region` region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    k: Annotated[int | None, Field(description="Neighbours weighed, 1 to 50; default 5.")] = None,
    clusters: Annotated[
        int | None,
        Field(
            description="Clusters per group, 1 to 50; default min(8, compared // min_group_size)."
        ),
    ] = None,
    min_group_size: Annotated[
        int | None,
        Field(
            description=(
                "Fewest vectors a group needs, 2 to 500; a group needs max(min_group_size, k + 1) "
                "vectors; default 5."
            )
        ),
    ] = None,
    coverage_radius: Annotated[
        float | None, Field(description="Cosine distance to a medoid that counts; default 0.3.")
    ] = None,
    seed: Annotated[int | None, Field(description="Clustering seed; default 0.")] = None,
    group_by: Annotated[
        RepresentativenessGrouping | None,
        Field(description="`none` (default) or `label_class`: score each class of region vectors."),
    ] = None,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingRepresentativenessReport | Refusal:
    """Score how unique and representative stored vectors are, under the curated model.

    `uniqueness` is the mean cosine distance to the `k` nearest neighbours (higher is rarer);
    `representativeness` is 1 minus half the distance to the medoid of the vector's cluster
    (higher is more typical). Each group (the whole dataset, or one class with
    `group_by=label_class`) gets `clusters` with size, share and medoid, `coverage`, and at
    most 20 `most_unique` and `least_represented` rows. `missing` counts members with no
    current vector. Stale vectors are counted in `stale`. A group below its minimum, or more
    than 500 vectors, is not scored, and `status` says so. Every score is `info`: a rare
    vector is not a defective one, so never reject, delete or relabel on one. Reads stored
    vectors, changes nothing, runs no model.
    """
    with opened_workspace() as workspace:
        parameters = RepresentativenessParameters.overriding(
            k=k,
            clusters=clusters,
            min_group_size=min_group_size,
            coverage_radius=coverage_radius,
            seed=seed,
            group_by=group_by,
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).assess_embedding_representativeness(
            dataset.id,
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
        return wire.embedding_representativeness_report(report)


def get_embedding_subset(
    project: ProjectRef,
    budget: Annotated[int, Field(description="How many subjects to recommend, 1 to 500.")],
    kind: Annotated[
        EmbeddingSubjectKind,
        Field(description="`asset` chooses among whole-image vectors, `region` region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        SubsetMethod | None,
        Field(description="`kcenter` (default, farthest-first) or `facility` (coverage gain)."),
    ] = None,
    seed: Annotated[int | None, Field(description="Seed of the first k-center; default 0.")] = None,
    min_per_class: Annotated[
        int | None,
        Field(
            description="Region vectors only: picks each class is owed; default 1 refuses a "
            "budget below the class count, 0 turns it off."
        ),
    ] = None,
    max_per_class: Annotated[
        int | None, Field(description="Region vectors only: most picks one class may take.")
    ] = None,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingSubsetReport | Refusal:
    """Recommend `budget` diverse stored vectors under the curated model, as a preview.

    `picks` lists each subject in the order chosen with its `rank`, `label_class`, `distance` to
    the nearest earlier pick and a `reason`; `quality` and `baselines` compare the coverage radius,
    mean nearest distance, class coverage and redundancy of the selection with a seeded random and
    a class-stratified sample of the same size. `classes` shows each class's picks and whether it
    is `short` of `min_per_class`. `missing` counts members with no current vector. A request the
    vectors cannot satisfy is refused with `INVALID_SUBSET_PARAMETERS`, naming the numbers. This
    only recommends: nothing is selected, moved, deleted or reassigned, and no tool applies it.
    More than 500 vectors are not read. Reads stored vectors, runs no model.
    """
    with opened_workspace() as workspace:
        parameters = SubsetParameters.overriding(
            budget=budget,
            method=method,
            seed=seed,
            min_per_class=min_per_class,
            max_per_class=max_per_class,
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).preview_embedding_subset(
            dataset.id,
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
        return wire.embedding_subset_report(report)


def search_similar(
    project: ProjectRef,
    asset_id: Annotated[
        str | None,
        Field(
            description="Search with this asset's whole-image vector. Name this or annotation_id."
        ),
    ] = None,
    annotation_id: Annotated[
        str | None,
        Field(description="Search regions with this annotation's region vector."),
    ] = None,
    occurrence_id: Annotated[
        str | None,
        Field(description="A check: the frame occurrence the annotation is observed at now."),
    ] = None,
    text: Annotated[
        str | None,
        Field(
            description="Search by this English description instead of an asset or annotation: "
            "at most 300 characters and 64 tokens, never truncated."
        ),
    ] = None,
    kind: Annotated[
        EmbeddingSubjectKind | None,
        Field(description="What a text search ranks: `asset` (default) or `region`. Text only."),
    ] = None,
    tag: Annotated[
        str | None,
        Field(description="Search this release's images instead of the dataset's trunk."),
    ] = None,
    classes: Annotated[
        list[str] | None,
        Field(description="Only candidates holding one of these classes; at most 16."),
    ] = None,
    geometry_kinds: Annotated[
        list[GeometryType] | None,
        Field(description="Only candidates holding a label of one of these geometry kinds."),
    ] = None,
    splits: Annotated[
        list[SplitFold] | None,
        Field(description="Only these folds of a release published with a split recipe."),
    ] = None,
    exclude_self: Annotated[
        bool, Field(description="Leave the subject's own asset, or its own region, out.")
    ] = True,
    limit: Annotated[int, Field(description="How many to return: 1 to 200.")] = (
        SIMILARITY_DEFAULT_LIMIT
    ),
    cursor: Annotated[
        str | None, Field(description="The previous page's `next_cursor`, to read on.")
    ] = None,
    context_margin: Annotated[
        float,
        Field(
            description=f"Share of a region's width and height added on each side of its window: "
            f"0 to {MAX_CONTEXT_MARGIN}."
        ),
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[
        int, Field(description=f"The smallest side, in pixels, of a window: 1 to {MAX_MIN_SIDE}.")
    ] = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.SimilaritySearch | Refusal:
    """Find the dataset images, or regions, nearest one asset or region already embedded, or a text.

    The subject's own current vector under the curated model is the query: nothing is
    uploaded or written, and for an asset or region subject no model runs. A `text` query runs
    the curated SigLIP 2 text tower, which encodes it into the same space, once and never
    stored: English only, no prompt template; a blank, over-long, control or invisible-character
    text is `TEXT_QUERY_INVALID`, an encoder
    that is not the stored vectors' admitted pair `TEXT_ENCODER_UNSUPPORTED`, and weights not
    in the cache `INFERENCE_CONNECTION_NOT_SET_UP`. An asset searches asset vectors and a
    region searches region vectors. Filters and `exclude_self` narrow the candidates before
    they are ranked by cosine in [-1, 1], higher is closer, ties by asset, annotation,
    occurrence and key; pages run to rank 1000. No current vector is `EMBEDDING_NOT_FOUND`;
    a region search over a release, a split filter with no folds, both or neither of
    `asset_id` and `annotation_id`, `text` beside either, or `kind` without `text` is
    `EMBEDDING_INVALID`. A cursor of another search is
    `ANALYTICS_TOKEN_INVALID`, one issued before a vector or label changed
    `ANALYTICS_SELECTION_STALE`: search again.
    """
    with from_arguments():
        query = SimilarityQuery.checked(
            asset_id=None if asset_id is None else identifier(asset_id, what="asset_id"),
            annotation_id=None
            if annotation_id is None
            else identifier(annotation_id, what="annotation_id"),
            occurrence_id=None
            if occurrence_id is None
            else identifier(occurrence_id, what="occurrence_id"),
            text=text,
            kind=kind,
            filters={
                "classes": classes or [],
                "geometry_kinds": geometry_kinds or [],
                "splits": splits or [],
            },
            exclude_self=exclude_self,
            extraction={
                "context_margin": context_margin,
                "min_side": min_side,
                "square": square,
                "mask_outside": mask_outside,
            },
            limit=limit,
            cursor=cursor,
        )
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        if tag is not None:
            release = ReleaseService(workspace).resolve(project, tag)
            scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
            query = query.model_copy(update={"scope": scope})
        model = workspace_embedder(workspace).model
        found = run_similarity_search(workspace, resolved.id, query, model)
        return wire.similarity_search(found)


def find_near_duplicates(
    project: ProjectRef,
    kind: Annotated[
        EmbeddingSubjectKind,
        Field(description="`asset` compares whole images; `region` compares 2D labels' regions."),
    ] = EmbeddingSubjectKind.ASSET,
    tag: Annotated[
        str | None,
        Field(description="Compare this release's images instead of the dataset's trunk."),
    ] = None,
    threshold: Annotated[
        float, Field(description="The lowest cosine of a near pair: 0.5 to 1.")
    ] = NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    candidates: Annotated[
        int, Field(description="How many nearest vectors each vector retrieves: 1 to 50.")
    ] = NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    limit: Annotated[
        int, Field(description="The most exact groups, near groups and bridges, each: 1 to 200.")
    ] = NEAR_DUPLICATE_DEFAULT_LIMIT,
    context_margin: Annotated[
        float,
        Field(
            description=f"Share of a region's width and height added on each side of its window: "
            f"0 to {MAX_CONTEXT_MARGIN}."
        ),
    ] = _DEFAULTS.context_margin,
    min_side: Annotated[
        int, Field(description=f"The smallest side, in pixels, of a window: 1 to {MAX_MIN_SIDE}.")
    ] = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.NearDuplicates | Refusal:
    """List identical images, and groups of near-identical images or regions, to review.

    Identical images share a content digest. Near duplicates compare the curated model's
    current stored vectors; nothing runs a model and nothing is deleted, merged or moved.
    Every pair inside a group is at least `threshold`; a pair across groups is a bridge and
    marks its groups `chained`, so a chain is never read as one group. A region comparison
    over a release, or more than 1,000 vectors, is `EMBEDDING_INVALID`.
    """
    with from_arguments():
        query = NearDuplicateQuery.model_validate(
            {
                "kind": kind,
                "threshold": threshold,
                "candidates": candidates,
                "limit": limit,
                "extraction": {
                    "context_margin": context_margin,
                    "min_side": min_side,
                    "square": square,
                    "mask_outside": mask_outside,
                },
            }
        )
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        if tag is not None:
            release = ReleaseService(workspace).resolve(project, tag)
            scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
            query = query.model_copy(update={"scope": scope})
        model = workspace_embedder(workspace).model
        report = QualityService(workspace).assess_near_duplicates(resolved.id, query, model)
        return wire.near_duplicates(report)


def get_embedding_projection(
    project: ProjectRef,
    kind: Annotated[
        EmbeddingSubjectKind,
        Field(description="`asset` projects whole-image vectors, `region` region vectors."),
    ] = EmbeddingSubjectKind.ASSET,
    method: Annotated[
        str | None, Field(description="Projection method; only `pca` is offered (the default).")
    ] = None,
    limit: Annotated[
        int | None, Field(description="Most vectors projected, 3 to 500; more are sampled.")
    ] = None,
    k: Annotated[
        int | None, Field(description="Neighbourhood size of the trustworthiness score; default 5.")
    ] = None,
    seed: Annotated[
        int | None, Field(description="Seed of the sample and the projection; default 0.")
    ] = None,
    min_per_class: Annotated[
        int | None,
        Field(
            description="Region vectors only: members of each class kept when sampling; default "
            "1, 0 turns it off."
        ),
    ] = None,
    context_margin: ContextMargin = _DEFAULTS.context_margin,
    min_side: MinSide = _DEFAULTS.min_side,
    square: Square = _DEFAULTS.square,
    mask_outside: MaskOutside = _DEFAULTS.mask_outside,
) -> shapes.EmbeddingProjectionReport | Refusal:
    """Project stored vectors to two dimensions under the curated model, reproducibly.

    `points` give each vector's `x` and `y` with its `asset_id`, `annotation_id`, `occurrence_id`
    and `label_class`, so a selection maps back to assets (`kind=asset`, where `annotation_id` and
    `occurrence_id` are null) or to regions and their occurrences (`kind=region`). More than
    `limit` current vectors are sampled by `seed`, keeping `min_per_class` of each region class
    (`guaranteed_classes` says how many classes got it); `current`, `sampled`, `stale`,
    `unusable`, `compared` and `missing` count what was read, `classes` shows each class's
    `projected` share, and `digest` with `parameters` and `runtime` identifies the inputs: a
    projection whose digest differs from a fresh one is stale. `quality` gives `trustworthiness`
    and the explained variance. Distance in the plane is not similarity and the `note` says so:
    never rank or select by it. Read-only; runs no model. An unknown `method` or invalid parameters
    are refused with `INVALID_PROJECTION_PARAMETERS`.
    """
    with opened_workspace() as workspace:
        parameters = ProjectionParameters.overriding(
            method=method, limit=limit, k=k, seed=seed, min_per_class=min_per_class
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).project_embeddings(
            dataset.id,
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
        return wire.embedding_projection_report(report)


def find_split_leakage(
    project: ProjectRef,
    tag: Annotated[
        str,
        Field(description="The release tag, compared case-sensitively; it needs a split recipe."),
    ],
    threshold: Annotated[
        float, Field(description="The lowest cosine of a near pair: 0.5 to 1.")
    ] = NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    candidates: Annotated[
        int,
        Field(description="How many nearest vectors of the other folds each retrieves: 1 to 50."),
    ] = NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    limit: Annotated[int, Field(description="The most findings returned: 1 to 200.")] = (
        NEAR_DUPLICATE_DEFAULT_LIMIT
    ),
    evidence: Annotated[
        list[SplitLeakageEvidence] | None,
        Field(
            description="List only findings holding one of these kinds of evidence; all when "
            "omitted. Pass `near_duplicate` alone to reach near duplicates ranked below many "
            "sequence findings."
        ),
    ] = None,
) -> shapes.SplitLeakage | Refusal:
    """List pairs of a release's assets in different folds that may be one sample, to review.

    Each finding names its `split_pair`, both assets with their fold, and every kind of
    `evidence` it holds: `exact_identity` (same bytes), `shared_sequence` (one sequence, clip
    or group label, with the positions or label in `sequence` and `group_label`) and
    `near_duplicate` (the curated model's stored image vectors score at least `threshold`;
    `similarity` is the cosine whenever both hold a vector). Two assets of one fold are never
    a finding. Unless `near_duplicate_status` is `computed`, no pair was judged by vectors and
    `vectors` is 0. `shared_sequence_status` `not_determinable` means `unplaced` assets had no
    clip positions, so shared clips are not ruled out. Findings rank by kind of evidence, so
    `evidence` narrows the list; the per-kind totals always count every finding.
    Nothing runs a model, and nothing is reassigned, deleted or moved. Refuses with
    `NO_SPLIT_RECIPE` for a release published without a recipe.
    """
    with from_arguments():
        query = SplitLeakageQuery.model_validate(
            {
                "scope": {"kind": AnalyticsScopeKind.RELEASE, "id": UUID(int=0)},
                "threshold": threshold,
                "candidates": candidates,
                "limit": limit,
                **({} if evidence is None else {"evidence": evidence}),
            }
        )
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        release = ReleaseService(workspace).resolve(project, tag)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
        model = workspace_embedder(workspace).model
        report = QualityService(workspace).assess_split_leakage(
            resolved.id, query.model_copy(update={"scope": scope}), model
        )
        return wire.split_leakage(report)
