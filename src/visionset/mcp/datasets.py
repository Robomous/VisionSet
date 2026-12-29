# usage: from visionset.mcp import datasets
"""Dataset tools: what is in the trunk, and what was done to it.

Six tools. The dataset is 1:1 with its project and is reached through it here,
rather than by a ``dataset_id`` an agent would have to fetch and carry — which is
also why ``get_dataset`` and ``get_project_dataset`` fold into ``get_project``.

``list_dataset_changes`` is the log an agent reads to explain how the trunk came
to hold what it holds, paged because the log only grows.

Two parity candidates are **dropped**. ``list_dataset_assets`` walks the trunk,
and the annotation loop iterates *batches*. ``remove_dataset_asset`` is curation:
deciding what a dataset should contain is a person's judgement, not a step in
producing one, so editing the trunk's membership is not an agent workflow.
``promote_batch``, the write that fills the trunk, lives in ``batches`` because
``DatasetService.promote`` takes a *batch* id.
"""

from __future__ import annotations

from typing import Annotated, Any, Final

from pydantic import Field

from visionset import wire
from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    ImageSignalThresholds,
    MissingAnnotationReport,
    MissingEvidence,
    MissingRegion,
    MissingThresholds,
    ReviewCandidate,
    ReviewQueueParameters,
    SuspectAnnotationReport,
    SuspectPrediction,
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
)
from visionset.mcp._errors import from_arguments
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

CHANGES_PAGE: Final = 100
CHANGES_PAGE_MAX: Final = 1000


def dataset_stats(project: ProjectRef) -> shapes.DatasetStats:
    """Count what is in a project's dataset, class by class.

    The "is this dataset ready to train on" question. `classes` gives both totals
    per class and they answer different things: a thousand labels over a thousand
    images and the same thousand over ten are the same `annotations` and a very
    different dataset. A class the schema declares but nobody has used does not
    appear at all.

    Derived on every call from current membership, so it moves as batches are
    promoted. A release freezes its own counts at publication and those never
    move. `asset_count` minus `annotated_asset_count` is how many promoted assets
    carry no labels.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        stats = DatasetService(workspace).stats(dataset.id)
    return wire.dataset_stats(stats)


def _limit(text: str) -> object:
    return Field(description=f"{text} Omit for the default.")


def get_image_signals(
    project: ProjectRef,
    min_short_edge: Annotated[int | None, _limit("Shorter edge below this, in pixels.")] = None,
    max_aspect_ratio: Annotated[float | None, _limit("Long edge over short above this.")] = None,
    min_sharpness: Annotated[float | None, _limit("Laplacian variance below this.")] = None,
    min_brightness: Annotated[float | None, _limit("Mean brightness (0-255) below this.")] = None,
    max_brightness: Annotated[float | None, _limit("Mean brightness (0-255) above this.")] = None,
    max_clipped_fraction: Annotated[
        float | None, _limit("Share of pure black or white pixels above this.")
    ] = None,
    min_contrast: Annotated[float | None, _limit("Brightness deviation below this.")] = None,
) -> shapes.ImageSignalReport:
    """Measure blur, exposure and resolution of every image in a project's dataset.

    Each signal (`IMAGE_BLURRY`, `IMAGE_UNDEREXPOSED`, ...) lists flagged asset ids with the
    measured value and the threshold, capped by `limits.evidence_per_issue`; `count` is exact.
    Every signal is `info`: a measured fact, not a confirmed defect. Never reject, delete or
    relabel an image on a signal alone; show it to the person. It reads and changes nothing,
    and decodes every image `measure_images` has not kept, so it may take a while. Images
    unlike the rest of the dataset are `get_embedding_outliers`, over stored vectors.
    """
    with opened_workspace() as workspace:
        thresholds = ImageSignalThresholds.overriding(
            min_short_edge=min_short_edge,
            max_aspect_ratio=max_aspect_ratio,
            min_sharpness=min_sharpness,
            min_brightness=min_brightness,
            max_brightness=max_brightness,
            max_clipped_fraction=max_clipped_fraction,
            min_contrast=min_contrast,
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).assess_image_signals(dataset.id, thresholds)
    return wire.image_signal_report(report)


def get_image_measurements(project: ProjectRef) -> shapes.ImageMeasurementStatus:
    """How many images of a project's dataset have a kept quality measurement. Reads only.

    `unmeasured` images are what `measure_images` would try; `missing_media` have no file left and
    `unsupported_bit_depth` are never measured.
    Counts are of distinct image contents. `job` is the latest background pass, or null.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        measured = ImageMeasurementService(workspace).status(dataset.id)
    return wire.image_measurement_status(measured)


def measure_images(
    project: ProjectRef,
    limit: Annotated[int, Field(ge=1, le=5000, description="Most images to measure.")] = 500,
) -> shapes.ImageMeasurementRun:
    """Measure and keep the quality of a dataset's images, up to `limit` of them.

    `query_analytics` decodes at most 1,000 unmeasured images; past that, call this until
    `remaining` is 0. Each call continues from what is kept, and changing thresholds never
    measures again. `unmeasured` says why images could not be measured: `missing_media`,
    `unsupported_bit_depth` or `undecodable`. No image or label is changed.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        outcome = ImageMeasurementService(workspace).measure(dataset.id, limit=limit)
    return wire.image_measurement_run(outcome)


def get_analytics_refresh(project: ProjectRef) -> shapes.AnalyticsRefreshStatus:
    """How many default analytics answers of a project's dataset are kept. Reads only.

    `current` says a refresh ran since the dataset last changed. `computed_at` is when the oldest
    kept answer was computed, or null. `job` is the latest background refresh, or null.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        found = AnalyticsRefreshService(workspace).status(dataset.id)
    return wire.analytics_refresh_status(found)


def refresh_analytics(project: ProjectRef) -> shapes.AnalyticsRefreshRun:
    """Compute and keep the default analytics answers of a project's dataset.

    Default `query_analytics` calls then answer without reading the labels, until the dataset
    changes. Promoting a batch here refreshes nothing; call this afterwards. Returns when it is
    done. No image or label is changed.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        outcome = AnalyticsRefreshService(workspace).refresh(dataset.id)
    return wire.analytics_refresh_run(outcome)


def get_suspect_annotations(
    project: ProjectRef,
    predictions: Annotated[
        list[SuspectPrediction] | None,
        Field(
            description="Predictions a model already made, each naming a dataset asset or frame "
            "occurrence as `unit_id`. Omit to weigh duplicates only."
        ),
    ] = None,
    min_confidence: Annotated[
        float | None, _limit("Predictions scoring below this are not evidence.")
    ] = None,
    match_iou: Annotated[float | None, _limit("Prediction-label pairing IoU.")] = None,
    geometry_iou: Annotated[float | None, _limit("Same-class pair below this IoU.")] = None,
    duplicate_iou: Annotated[float | None, _limit("Same-class labels overlapping this.")] = None,
) -> shapes.SuspectAnnotationReport:
    """Rank a project's reviewed dataset labels by evidence that they may be wrong.

    Kinds: `class` (a confident prediction of another class overlaps the label), `geometry`
    (same class, poor overlap), `duplicate` (two same-class labels overlap heavily). Each
    finding has a reason, the model (null for a duplicate) and a score in [0, 1], highest
    first, capped by `limits.evidence_per_issue`; `count` is exact. Every finding is a
    suspicion, not a confirmed error: show it to the person and never edit or delete a label
    on it alone. It runs no model and changes nothing.
    """
    with from_arguments():
        given = SuspectPredictions(predictions=tuple(predictions or ()))
    with opened_workspace() as workspace:
        thresholds = SuspicionThresholds.overriding(
            min_confidence=min_confidence,
            match_iou=match_iou,
            geometry_iou=geometry_iou,
            duplicate_iou=duplicate_iou,
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).assess_suspect_annotations(dataset.id, given, thresholds)
    return wire.suspect_annotation_report(report)


def get_missing_annotations(
    project: ProjectRef,
    predictions: Annotated[
        list[SuspectPrediction] | None,
        Field(
            description="Predictions a model already made, each naming a dataset asset or frame "
            "occurrence as `unit_id`. Omit to suggest nothing."
        ),
    ] = None,
    negatives: Annotated[
        list[MissingRegion] | None,
        Field(
            description="Regions a person reviewed and found to hold no object of `label_class` "
            "(every class when null); the whole frame when `bbox` is null."
        ),
    ] = None,
    ignored: Annotated[
        list[MissingRegion] | None,
        Field(description="Regions no suggestion should come from, such as a crowd."),
    ] = None,
    min_confidence: Annotated[
        float | None, _limit("Predictions scoring below this are not suggested.")
    ] = None,
    class_confidence: Annotated[
        dict[str, float] | None, _limit("Per-class minimum confidence, by class name.")
    ] = None,
    match_iou: Annotated[float | None, _limit("A label covers a prediction at this IoU.")] = None,
    duplicate_iou: Annotated[float | None, _limit("Same-class predictions overlapping.")] = None,
    region_cover: Annotated[float | None, _limit("Share of a box a region must hold.")] = None,
    min_area: Annotated[float | None, _limit("Smallest box suggested, in square pixels.")] = None,
) -> shapes.MissingAnnotationReport:
    """Suggest objects a model found that no label in a project's dataset covers.

    Kinds: `missing` (on an asset a person judged) and `reviewed_negative` (on a frame a
    person confirmed empty, or inside a stated negative), listed after every `missing` one.
    Predictions on assets nobody judged are only counted, in `tally.on_unreviewed`. Each
    suggestion carries the model, prediction id, unit id, box, a score in [0, 1] and a
    reason, capped by `limits.evidence_per_issue`; `count` is exact. Every one is a
    suggestion, not a confirmed omission: show it to the person and never add a label on it
    alone. It runs no model and changes nothing.
    """
    with from_arguments():
        given = MissingEvidence(
            predictions=tuple(predictions or ()),
            negatives=tuple(negatives or ()),
            ignored=tuple(ignored or ()),
        )
    with opened_workspace() as workspace:
        thresholds = MissingThresholds.overriding(
            class_confidence=class_confidence,
            min_confidence=min_confidence,
            match_iou=match_iou,
            duplicate_iou=duplicate_iou,
            region_cover=region_cover,
            min_area=min_area,
        )
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        report = QualityService(workspace).assess_missing_annotations(dataset.id, given, thresholds)
    return wire.missing_annotation_report(report)


def get_review_queue(
    project: ProjectRef,
    candidates: Annotated[
        list[ReviewCandidate] | None,
        Field(
            description="Review candidates with their evidence: a distinct `key`, a `kind`, a "
            "dataset asset or frame occurrence as `unit_id`, `label_class`, and any of "
            "`probabilities` (a full class distribution), `disagreement` and `confidence`."
        ),
    ] = None,
    suspect_report: Annotated[
        dict[str, Any] | None,
        Field(description="A `get_suspect_annotations` result; its findings become candidates."),
    ] = None,
    missing_report: Annotated[
        dict[str, Any] | None,
        Field(
            description="A `get_missing_annotations` result; its suggestions become candidates, "
            "the `reviewed_negative` ones reviewed."
        ),
    ] = None,
    reviewed: Annotated[
        list[str] | None, Field(description="Keys a person already reviewed: left out.")
    ] = None,
    reopen: Annotated[list[str] | None, Field(description="Reviewed keys to queue again.")] = None,
    reopen_all: Annotated[bool, Field(description="Queue every reviewed key again.")] = False,
    size: Annotated[int | None, _limit("Most items to queue, 1 to 500.")] = None,
    seed: Annotated[int | None, _limit("Seed of the tie-breaking order.")] = None,
    uncertainty: Annotated[
        UncertaintyMethod | None, _limit("`entropy` or `margin` of a full class distribution.")
    ] = None,
    uncertainty_weight: Annotated[float | None, _limit("Weight of uncertainty.")] = None,
    diversity_weight: Annotated[float | None, _limit("Weight of diversity.")] = None,
    coverage_weight: Annotated[float | None, _limit("Weight of coverage.")] = None,
    max_per_class: Annotated[int | None, _limit("Most items one class may take.")] = None,
    max_per_sequence: Annotated[int | None, _limit("Most items one sequence may take.")] = None,
    use_vectors: Annotated[
        bool,
        Field(description="Measure diversity with the stored whole-image vectors."),
    ] = False,
) -> shapes.ReviewQueue:
    """Rank review candidates in a project's dataset by uncertainty, diversity and coverage.

    Each item carries its `rank`, `score`, the three normalized `components`, the raw
    `uncertainty` and its `uncertainty_source`, the `distance` to the nearest earlier item, a
    `reason`, and the `unit_id`, `asset_id` and `annotation_id` it is about; the queue records
    its `parameters` (weights and seed), `workspace_revision` and `evidence_revision`. Reviewed
    keys are left out unless reopened; a candidate whose label is gone is counted, not queued.
    Every item is a candidate to show a person, not a confirmed error: never label on it alone.
    It runs no model and changes nothing.
    """
    with from_arguments():
        given = review_evidence(
            candidates=candidates or (),
            suspect=None
            if suspect_report is None
            else SuspectAnnotationReport.model_validate(suspect_report),
            missing=None
            if missing_report is None
            else MissingAnnotationReport.model_validate(missing_report),
            reviewed=reviewed or (),
            reopen=reopen or (),
            reopen_all=reopen_all,
        )
    with opened_workspace() as workspace:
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
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        queue = QualityService(workspace).rank_review_queue(
            dataset.id,
            given,
            parameters,
            embedding_model=workspace_embedder(workspace).model if use_vectors else None,
        )
    return wire.review_queue(queue)


def list_dataset_changes(
    project: ProjectRef,
    limit: Annotated[
        int,
        Field(ge=1, le=CHANGES_PAGE_MAX, description="How many entries to return at most."),
    ] = CHANGES_PAGE,
    offset: Annotated[int, Field(ge=0, description="How many entries to skip.")] = 0,
) -> shapes.Page[shapes.DatasetChange]:
    """Read a project's dataset change log, oldest entry first. Writes nothing.

    Append-only: one entry per promotion that added assets (`subject_ids` is the
    batch, then the assets it contributed) and per removal that took one out (the
    asset). `actor` is the surface that made the change. `operation` is an open
    string, so show an unfamiliar one rather than failing on it. `total` is the
    whole log and does not change as you page; an offset past the end is an
    empty page, not an error.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        found = DatasetService(workspace).changes(dataset.id)
    return {
        "items": [wire.dataset_change(one) for one in found[offset : offset + limit]],
        "total": len(found),
    }
