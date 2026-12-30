# usage: from visionset.server.routes import datasets
"""The dataset: a project's curated trunk, and the log of everything done to it.

Two routers, the ``sources.py`` split. The collection route is singular —
``GET /projects/{project_id}/dataset`` — because the relation is 1:1: a project
has exactly one dataset, created in the same transaction as the project itself.
It is a *discovery* route rather than a listing, and it is how a client that
holds a project id gets the dataset id every route below wants.

**Promotion is not here.** It hangs off the batch, in ``batches.py``, because
``DatasetService.promote`` takes a batch id and derives the dataset from it —
that handler's own comment carries the argument.

**Removal is a 204 whether or not it changed anything.** ``remove_asset``
answers ``False`` for an asset that was not a member, and that is not a 404: the
caller asked for the asset to be out of the trunk, and it is. Nothing is
destroyed either — the asset, its annotations and its blob all stay, and the
change log keeps the prior state on the record — which is why this is the one
delete in the API with no ``confirm`` gate.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    DatasetActor,
    ImageSignalThresholds,
    PreviewUnit,
    ReviewQueueParameters,
    SplitFold,
    SplitPreviewUnit,
    SuspectPredictions,
    SuspicionThresholds,
    UncertaintyMethod,
)
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.services import (
    AnalyticsRefreshService,
    DatasetService,
    ImageMeasurementService,
    ProjectService,
    QualityService,
    ReleaseService,
)
from visionset.kernel.services.preview_scope_service import PreviewScopeService
from visionset.server.analytics_models import AnalyticsRefreshStatusOut
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import (
    AnnotationOut,
    AnnotationPage,
    AssetSearchQuery,
    BackgroundJobOut,
    DatasetAssetOut,
    DatasetAssetPage,
    DatasetChangeOut,
    DatasetChangePage,
    DatasetOut,
    DatasetStatsOut,
    LabelClassQuery,
    LimitQuery,
    OffsetQuery,
    QualityReportOut,
    ReleaseFilterQuery,
)
from visionset.server.review_queue_models import ReviewQueueBody, ReviewQueueOut
from visionset.server.signal_models import (
    ImageMeasurementStatusOut,
    ImageSignalReportOut,
    SuspectAnnotationReportOut,
)
from visionset.server.split_models import (
    SplitPreviewBody,
    SplitPreviewMemberPage,
    SplitPreviewOut,
)

project_router = protected_router(prefix="/projects/{project_id}/dataset", tags=["datasets"])
router = protected_router(prefix="/datasets", tags=["datasets"])


@project_router.get("", responses=documented(404))
def get_project_dataset(workspace: WorkspaceDep, project_id: UUID) -> DatasetOut:
    """The project's dataset.

    Singular, and there is never a second one: the dataset is created with the
    project and its name moves with it. This is the route that turns a project id
    into the dataset id everything under `/datasets` needs.
    """
    return DatasetOut.of(ProjectService(workspace).get_dataset(project_id))


@router.get("/{dataset_id}", responses=documented(404))
def get_dataset(workspace: WorkspaceDep, dataset_id: UUID) -> DatasetOut:
    """The dataset with that id."""
    return DatasetOut.of(DatasetService(workspace).get(dataset_id))


@router.get("/{dataset_id}/stats", responses=documented(404))
def dataset_stats(workspace: WorkspaceDep, dataset_id: UUID) -> DatasetStatsOut:
    """What the trunk currently holds, counted overall and per label class.

    Counted on every call rather than cached, so it always describes the trunk as
    it stands. `classes` lists only classes that appear at least once — which
    classes *exist* is a property of the schema, and `GET
    /projects/{project_id}/schema` is where to read that.

    Per class you get both numbers because they answer different questions: a
    thousand `sign` boxes over a thousand images and the same thousand over ten
    are the same `annotations` and a very different dataset.

    `asset_count` minus `annotated_asset_count` is how many members carry no
    labels at all, which is legitimate — unlabeled images are training data, and
    only a release of *zero* assets is refused.

    `sequenced_asset_count` is how many members share a video clip or an imported
    sequence with another member: the ones a random split can put in a different
    fold from a near-identical neighbour. `group_labelled_asset_count` is how many
    carry a `group_label`, which is what `group_by: "group_label"` keeps together.
    """
    return DatasetStatsOut.of(DatasetService(workspace).stats(dataset_id))


@router.get("/{dataset_id}/quality", responses=documented(404))
def dataset_quality(workspace: WorkspaceDep, dataset_id: UUID) -> QualityReportOut:
    """The quality report for what a publish of this dataset would freeze, as it stands now.

    Read-only and best-effort under concurrent writes. Codes, severities, guards and what it cannot
    detect are in the quality report guide (`docs/content/quality.md`).
    """
    return QualityReportOut.of(QualityService(workspace).assess_dataset(dataset_id))


@router.get("/{dataset_id}/image-signals", responses=documented(404))
def dataset_image_signals(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    min_short_edge: int | None = None,
    max_aspect_ratio: float | None = None,
    min_sharpness: float | None = None,
    min_brightness: float | None = None,
    max_brightness: float | None = None,
    max_clipped_fraction: float | None = None,
    min_contrast: float | None = None,
) -> ImageSignalReportOut:
    """Blur, exposure and resolution signals for every image in the dataset's trunk.

    Read-only; every signal is `info`, never a defect, and nothing is rejected. An omitted
    threshold takes its default; one out of range is 422 `INVALID_IMAGE_SIGNAL_THRESHOLDS`.
    See `docs/content/quality.md#image-signals`.
    """
    thresholds = ImageSignalThresholds.overriding(
        min_short_edge=min_short_edge,
        max_aspect_ratio=max_aspect_ratio,
        min_sharpness=min_sharpness,
        min_brightness=min_brightness,
        max_brightness=max_brightness,
        max_clipped_fraction=max_clipped_fraction,
        min_contrast=min_contrast,
    )
    report = QualityService(workspace).assess_image_signals(dataset_id, thresholds)
    return ImageSignalReportOut.of(report)


@router.get("/{dataset_id}/image-measurements", responses=documented(404))
def dataset_image_measurements(
    workspace: WorkspaceDep, dataset_id: UUID
) -> ImageMeasurementStatusOut:
    """How many of the dataset's images have a kept measurement, and the latest background pass.

    Read-only. Counts are of distinct image contents. `job` is the last pass asked for, live or
    settled, or `null`; its `failures` name why images could not be measured, one line per reason.
    """
    return ImageMeasurementStatusOut.of(ImageMeasurementService(workspace).status(dataset_id))


@router.post(
    "/{dataset_id}/image-measurement-jobs",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404),
)
def launch_image_measurement(
    workspace: WorkspaceDep, runner: RunnerDep, response: Response, dataset_id: UUID
) -> BackgroundJobOut:
    """Queue a pass that measures every image without a kept measurement, and answer at once.

    The remedy for image signals over more images than an analytics query decodes. Poll the job
    the `Location` header names; cancelling it, or a crash, keeps what was measured, and asking
    again continues from there. A launch while a pass over the same images is live answers that
    pass. One whose images change while it runs fails `IMAGE_MEASUREMENT_SUPERSEDED`.
    `result` counts the images `reused`, `measured`, `unmeasured` by reason, and `remaining`.
    """
    job = ImageMeasurementService(workspace).launch(dataset_id)
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


@router.get("/{dataset_id}/analytics-refresh", responses=documented(404))
def dataset_analytics_refresh(
    workspace: WorkspaceDep, dataset_id: UUID
) -> AnalyticsRefreshStatusOut:
    """Kept analytics answers and the latest refresh job. Read-only.

    `current`: refreshed since the dataset changed. `computed_at`: the oldest kept answer.
    """
    return AnalyticsRefreshStatusOut.of(AnalyticsRefreshService(workspace).status(dataset_id))


@router.post(
    "/{dataset_id}/analytics-refresh-jobs",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404),
)
def launch_analytics_refresh(
    workspace: WorkspaceDep, runner: RunnerDep, response: Response, dataset_id: UUID
) -> BackgroundJobOut:
    """Queue a job that computes and keeps default analytics answers.

    Joins a queued refresh, or a running one over the unchanged dataset. A cancelled job keeps
    nothing; a dataset changed meanwhile fails it `ANALYTICS_REFRESH_SUPERSEDED`.
    """
    job = AnalyticsRefreshService(workspace).launch(dataset_id)
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


@router.post("/{dataset_id}/suspect-annotations", responses=documented(404))
def dataset_suspect_annotations(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    body: SuspectPredictions,
    min_confidence: float | None = None,
    match_iou: float | None = None,
    geometry_iou: float | None = None,
    duplicate_iou: float | None = None,
) -> SuspectAnnotationReportOut:
    """Rank the trunk's reviewed labels by evidence that they may be wrong. Changes nothing.

    A POST because the body carries the predictions to weigh; no model runs. Each finding
    is a suspicion, never a confirmed error. An unknown dataset is 404 `DATASET_NOT_FOUND`,
    and a prediction naming no member or frame occurrence of one 404 `ASSET_NOT_IN_DATASET`;
    a threshold out of range is 422 `INVALID_SUSPICION_THRESHOLDS`.
    See `docs/content/quality.md#suspect-annotations`.
    """
    thresholds = SuspicionThresholds.overriding(
        min_confidence=min_confidence,
        match_iou=match_iou,
        geometry_iou=geometry_iou,
        duplicate_iou=duplicate_iou,
    )
    report = QualityService(workspace).assess_suspect_annotations(dataset_id, body, thresholds)
    return SuspectAnnotationReportOut.of(report)


@router.post("/{dataset_id}/review-queue", responses=documented(404))
def dataset_review_queue(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    body: ReviewQueueBody,
    size: int | None = None,
    seed: int | None = None,
    uncertainty: UncertaintyMethod | None = None,
    uncertainty_weight: float | None = None,
    diversity_weight: float | None = None,
    coverage_weight: float | None = None,
    max_per_class: int | None = None,
    max_per_sequence: int | None = None,
    use_vectors: bool = False,
) -> ReviewQueueOut:
    """Rank supplied review candidates by uncertainty, diversity and coverage. Changes nothing.

    A POST because the body carries the candidates; no model runs and nothing is labeled.
    Reviewed keys are left out unless reopened. An unknown dataset is 404 `DATASET_NOT_FOUND`,
    and a candidate naming no member or frame occurrence of one 404 `ASSET_NOT_IN_DATASET`;
    a parameter out of range is 422 `INVALID_REVIEW_QUEUE_PARAMETERS`.
    See `docs/content/quality.md#review-queues`.
    """
    try:
        evidence = body.evidence()
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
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
    queue = QualityService(workspace).rank_review_queue(
        dataset_id,
        evidence,
        parameters,
        embedding_model=workspace_embedder(workspace).model if use_vectors else None,
    )
    return ReviewQueueOut.of(queue)


@router.get("/{dataset_id}/assets", responses=documented(404))
def list_dataset_assets(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    limit: LimitQuery = None,
    offset: OffsetQuery = 0,
    q: AssetSearchQuery = None,
    label_class: LabelClassQuery = None,
    release_id: ReleaseFilterQuery = None,
) -> DatasetAssetPage:
    """Everything in the trunk, in the order it was promoted, each with its labels summarised.

    Paged, and the second route in the API that is — the trunk accumulates every
    batch a project ever completed, so it is the other collection that can hold
    fifty thousand items. `total` is the size of the whole trunk and not of the
    page; an offset past the end is an empty list and a 200, never a 404. The
    404 is the dataset itself: an unknown one is `DATASET_NOT_FOUND`.

    Order is the stored insertion order, so reading twice gives the same sequence
    and promoting a new batch appends rather than reshuffles.

    Read-only filters narrow the same page and compose: `q` keeps members whose
    file name contains it (case-insensitive), `label_class` (repeatable) keeps
    members carrying a label of any class named, and `release_id` keeps members
    that release names — one of this dataset's, else `RELEASE_NOT_FOUND`. `total`
    is then the size of the narrowed set.

    Each member carries `annotation_count` and `label_classes` so a gallery can
    caption a tile without a request per frame; the labels themselves are one
    level down, at `GET /datasets/{dataset_id}/assets/{asset_id}/annotations`.
    Each also names where it came from: the batch and moment of the promotion that
    brought it in, and the tags of the releases that hold it.
    """
    service = DatasetService(workspace)
    service.get(dataset_id)
    found, total = service.asset_page(
        dataset_id,
        limit=limit,
        offset=offset,
        name=q,
        label_classes=label_class or (),
        only=(
            None
            if release_id is None
            else ReleaseService(workspace).member_asset_ids(dataset_id, release_id)
        ),
    )
    tags = ReleaseService(workspace).tags_naming(dataset_id, [one.asset.id for one in found])
    return DatasetAssetPage(
        items=[
            DatasetAssetOut.in_trunk(
                one.asset,
                annotation_count=one.annotation_count,
                label_classes=one.label_classes,
                class_counts=one.class_counts,
                promoted_at=one.promoted_at,
                promoted_by_batch_id=one.promoted_by_batch_id,
                release_tags=tags.get(one.asset.id, ()),
            )
            for one in found
        ],
        total=total,
    )


@router.get("/{dataset_id}/assets/{asset_id}/annotations", responses=documented(404))
def list_dataset_asset_annotations(
    workspace: WorkspaceDep, dataset_id: UUID, asset_id: UUID
) -> AnnotationPage:
    """Every annotation on one member of the trunk, in the order they were added.

    The trunk's view of an asset, so it needs no job id — a label hangs off its
    asset, and promotion brought everything drawn on it. Empty for a member
    nobody labeled, which is legitimate training data and not an error. An
    unknown dataset is 404 `DATASET_NOT_FOUND`; an asset the trunk does not hold
    — skipped, or removed by a curator — is 404 `ASSET_NOT_IN_DATASET`, which is
    not a claim that the asset is gone.
    """
    found = DatasetService(workspace).annotations_for(dataset_id, asset_id)
    return AnnotationPage(items=[AnnotationOut.of(one) for one in found], total=len(found))


@router.delete(
    "/{dataset_id}/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    responses=documented(404),
)
def remove_dataset_asset(workspace: WorkspaceDep, dataset_id: UUID, asset_id: UUID) -> Response:
    """Take one asset out of the trunk.

    Curation, not deletion: the asset, its annotations and its bytes all stay
    exactly where they were, and only the membership row goes. That is why there
    is no `confirm` gate here — there is nothing to destroy.

    204 whether or not the asset was a member. An id that was never in the trunk
    leaves it in the state the caller asked for, and reporting that as a 404
    would make a retry of a successful request look like a failure. The change
    log records only the calls that actually changed something. The dataset is
    the one thing that has to exist: an unknown one is 404 `DATASET_NOT_FOUND`.

    Not permanent, either: re-promoting the batch the asset came from puts it
    back, because the trunk keeps no memory of removals.
    """
    DatasetService(workspace).remove_asset(dataset_id, asset_id, actor=DatasetActor.REST)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{dataset_id}/changes", responses=documented(404))
def list_dataset_changes(workspace: WorkspaceDep, dataset_id: UUID) -> DatasetChangePage:
    """The trunk's append-only mutation log, oldest entry first.

    Every line is a change somebody can point at: a promote that added nothing
    writes no entry, and neither does removing an asset that was not there.
    Entries are never updated or deleted.

    `subject_ids` is shaped by the operation — for `promote` it is the batch
    followed by the assets it contributed, and for `remove_asset` it is the one
    asset. `operation` is an open string rather than an enum, so an entry written
    by a later VisionSet naming an operation this build has not heard of is still
    readable.
    """
    found = DatasetService(workspace).changes(dataset_id)
    return DatasetChangePage(
        items=[DatasetChangeOut.of(change) for change in found], total=len(found)
    )


@router.post("/{dataset_id}/split-preview", responses=documented(404, 409))
def preview_release_split(
    workspace: WorkspaceDep, dataset_id: UUID, body: SplitPreviewBody
) -> SplitPreviewOut:
    """Say what a split would cut if the dataset were published now. Read-only: nothing is stored.

    `report` is what `GET /releases/{release_id}/split-report` would answer for a release
    published with this `split`. Provisional: a promotion, a label edit or a new schema version
    can change it. `token` pages the members behind each count.

    Refused as publishing is: 404 `DATASET_NOT_FOUND` or `SCHEMA_NOT_FOUND`; 409 `EMPTY_RELEASE`,
    `RELEASE_HAS_DELETED_LABELS`, `RELEASE_HAS_UNREVIEWED_WORK` unless `allow_unreviewed`,
    `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA`, `SEQUENCE_SPLIT_REFUSED`, `CALIBRATION_MISSING` or
    `UNSERIALIZABLE_MANIFEST`; 422 `CALIBRATION_RESOLUTION_MISMATCH`. No tag is checked.
    """
    preview = ReleaseService(workspace).preview_split(
        dataset_id, body.split.to_domain(), allow_unreviewed=body.allow_unreviewed
    )
    return SplitPreviewOut.of(preview)


@router.get("/{dataset_id}/split-preview/{token}/members", responses=documented(404, 409))
def list_split_preview_members(
    workspace: WorkspaceDep,
    dataset_id: UUID,
    token: str,
    unit: Annotated[SplitPreviewUnit, Query(description="What to list.")] = PreviewUnit.ASSET,
    fold: Annotated[SplitFold | None, Query(description="Keep one fold.")] = None,
    label_class: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=NAME_MAX_LENGTH,
            description="Keep one class's annotations, or the assets carrying it.",
        ),
    ] = None,
    limit: Annotated[
        int, Query(ge=1, le=ANALYTICS_MAX_LIMIT, description="How many members to return.")
    ] = ANALYTICS_DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> SplitPreviewMemberPage:
    """The members behind a split preview's counts, a page at a time. Read-only.

    With `fold` and `label_class`, exactly the assets or annotations of one cell of `balance`.
    Each page reads the whole dataset again, whatever its `limit`, so ask for large pages.
    404 `DATASET_NOT_FOUND`. 409 `ANALYTICS_SELECTION_STALE` once the dataset changed: preview
    again. 422 `ANALYTICS_TOKEN_INVALID` for a token that is malformed, altered or not a split
    preview of this dataset, and `ANALYTICS_SCOPE_UNSUPPORTED` for occurrences by class.
    """
    page = PreviewScopeService(workspace).split_members(
        dataset_id,
        token,
        unit,
        fold=fold,
        label_class=label_class,
        limit=limit,
        offset=offset,
    )
    return SplitPreviewMemberPage.of(page)
