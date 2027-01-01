# usage: from visionset.kernel.domain.prediction_comparison import MatchCriteria, PredictionSet
"""How a model's predictions compare with the labels a person stands behind.

Read, never stored. Ground truth is the stored labels of a unit whose asset a
person judged; predictions are values the caller holds, and none is ever ground
truth. A unit is a frame occurrence when a sequence source is compared and an
asset otherwise, so one asset shown at two occurrences is two units.

Matching is per unit and in two passes, each greedy by descending overlap, then
annotation id, then prediction id, so the answer never depends on input order.
The first pass pairs labels and predictions of the same class; the second pairs
what is left across classes, which is a class disagreement. A pair counts only
when its overlap is at least the threshold. A prediction or label matches at
most once. Geometry the metric cannot measure is reported apart, never matched.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from enum import StrEnum
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.geometry import BboxGeometry, Geometry, MaskGeometry, PolygonGeometry
from visionset.kernel.domain.raster_mask import mask_rows, rasterize_polygon
from visionset.kernel.domain.ring_area import covered_area
from visionset.kernel.domain.rle import MAX_MASK_PIXELS, MAX_MASK_SIDE, decode_counts, runs_area
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.domain.tracking import box_iou

COMPARISON_VERSION: Final = 1


class GeometryMetric(StrEnum):
    BOX_IOU = "box_iou"
    #: Pixel IoU of two masks; pixel ``(x, y)`` of one is pixel ``(x, y)`` of the other.
    MASK_IOU = "mask_iou"
    #: Pixel IoU of two polygons, each lit at pixel centres as ``rasterize_polygon`` lights it.
    POLYGON_IOU = "polygon_iou"


METRIC_GEOMETRY: Final[Mapping[GeometryMetric, GeometryType]] = {
    GeometryMetric.BOX_IOU: GeometryType.BBOX,
    GeometryMetric.MASK_IOU: GeometryType.MASK,
    GeometryMetric.POLYGON_IOU: GeometryType.POLYGON,
}
"""The one geometry each metric measures; anything else is unsupported under it, and so is a
box whose area is not positive or so large that a sum of two areas would overflow, a mask with
no foreground pixel, and a polygon with no area or too large to rasterize beside another."""


def _box_iou(first: Geometry, second: Geometry) -> float:
    assert isinstance(first, BboxGeometry) and isinstance(second, BboxGeometry)
    return box_iou(first, second)


def _padded_rows(mask: MaskGeometry, height: int, width: int) -> int:
    rows = mask_rows(mask)
    blank = b"\x00" * width
    padded = [row.ljust(width, b"\x00") for row in rows] + [blank] * (height - len(rows))
    return int.from_bytes(b"".join(padded), "big")


def _pixel_iou(first: int, second: int) -> float:
    union = (first | second).bit_count()
    return 0.0 if union == 0 else (first & second).bit_count() / union


def _mask_iou(first: Geometry, second: Geometry) -> float:
    assert isinstance(first, MaskGeometry) and isinstance(second, MaskGeometry)
    height = max(first.size[0], second.size[0])
    width = max(first.size[1], second.size[1])
    return _pixel_iou(_padded_rows(first, height, width), _padded_rows(second, height, width))


def _extent(polygon: PolygonGeometry) -> tuple[float, float, float, float]:
    xs = [x for x, _ in polygon.points]
    ys = [y for _, y in polygon.points]
    return min(xs), min(ys), max(xs), max(ys)


def _polygon_iou(first: Geometry, second: Geometry) -> float:
    assert isinstance(first, PolygonGeometry) and isinstance(second, PolygonGeometry)
    a, b = _extent(first), _extent(second)
    if a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]:
        return 0.0
    left, top = math.floor(min(a[0], b[0])), math.floor(min(a[1], b[1]))
    width = math.ceil(max(a[2], b[2])) - left + 1
    height = math.ceil(max(a[3], b[3])) - top + 1

    def lit(polygon: PolygonGeometry) -> int:
        moved = PolygonGeometry(points=[(x - left, y - top) for x, y in polygon.points])
        bits = mask_rows(rasterize_polygon(moved, height=height, width=width))
        return int.from_bytes(b"".join(bits), "big")

    return _pixel_iou(lit(first), lit(second))


_MEASURES: Final[Mapping[GeometryMetric, Callable[[Geometry, Geometry], float]]] = {
    GeometryMetric.BOX_IOU: _box_iou,
    GeometryMetric.MASK_IOU: _mask_iou,
    GeometryMetric.POLYGON_IOU: _polygon_iou,
}


def _box_measurable(geometry: Geometry) -> bool:
    # Bounds that keep every sum and product box_iou forms finite and its union non-zero.
    if not isinstance(geometry, BboxGeometry):
        return False
    area = geometry.width * geometry.height
    return (
        0.0 < area <= sys.float_info.max / 2
        and math.isfinite(geometry.x + geometry.width)
        and math.isfinite(geometry.y + geometry.height)
    )


def _mask_measurable(geometry: Geometry) -> bool:
    if not isinstance(geometry, MaskGeometry):
        return False
    height, width = geometry.size
    return runs_area(decode_counts(geometry.counts, height, width)) > 0


def _polygon_measurable(geometry: Geometry) -> bool:
    # Two overlapping polygons rasterize over their joint extent, at most twice each one's.
    if not isinstance(geometry, PolygonGeometry):
        return False
    points = geometry.points
    if not all(math.isfinite(x) and math.isfinite(y) for x, y in points):
        return False
    left, top, right, bottom = _extent(geometry)
    width, height = right - left + 2, bottom - top + 2
    if 2 * width > MAX_MASK_SIDE or 2 * height > MAX_MASK_SIDE:
        return False
    if 4 * width * height > MAX_MASK_PIXELS:
        return False
    twice_area = sum(
        x0 * y1 - x1 * y0
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1], strict=True)
    )
    # The lobes of a ring that crosses itself can cancel in the shoelace sum.
    return abs(twice_area) > 0.0 or covered_area(points) > 0.0


_MEASURABLE: Final[Mapping[GeometryMetric, Callable[[Geometry], bool]]] = {
    GeometryMetric.BOX_IOU: _box_measurable,
    GeometryMetric.MASK_IOU: _mask_measurable,
    GeometryMetric.POLYGON_IOU: _polygon_measurable,
}


def overlap(metric: GeometryMetric, first: Geometry, second: Geometry) -> float | None:
    """The metric's overlap of two geometries, ``None`` when either is not measurable under it."""
    measurable = _MEASURABLE[metric]
    if not (measurable(first) and measurable(second)):
        return None
    return _MEASURES[metric](first, second)


def measurable(metric: GeometryMetric, geometry: Geometry) -> bool:
    return _MEASURABLE[metric](geometry)


class MatchCriteria(BaseModel):
    """The metric and thresholds a comparison is made under, all stated by the caller."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    metric: GeometryMetric
    #: A pair whose overlap equals the threshold matches.
    iou_threshold: float = Field(gt=0.0, le=1.0)
    #: Predictions scoring below this, or carrying no score, are left out of the metrics.
    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ComparedPrediction(BaseModel):
    """One unreviewed prediction at one unit."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    id: UUID
    #: The frame occurrence's id when a source is compared, the asset's id otherwise.
    unit_id: UUID
    label_class: str = Field(min_length=1)
    geometry: Geometry
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class PredictionSet(BaseModel):
    """The predictions one comparison scores; their ids are distinct."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    predictions: tuple[ComparedPrediction, ...] = ()

    @model_validator(mode="after")
    def _distinct_ids(self) -> PredictionSet:
        ids = [prediction.id for prediction in self.predictions]
        if len(ids) != len(set(ids)):
            raise ValueError("prediction ids must be distinct")
        return self


class Match(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation_id: UUID
    prediction_id: UUID
    label_class: str
    iou: float


class ClassDisagreement(BaseModel):
    """A prediction whose geometry matches a label of another class."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotation_id: UUID
    prediction_id: UUID
    annotated_class: str
    predicted_class: str
    iou: float


class Unmatched(BaseModel):
    """A label nothing predicted (a miss), or a prediction nothing matched (a false positive)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str


class UnitComparison(BaseModel):
    """What one judged unit's labels and predictions came to. Id lists are sorted."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit_id: UUID
    asset_id: UUID
    position: int | None
    progress: AssetProgress
    matches: tuple[Match, ...]
    class_disagreements: tuple[ClassDisagreement, ...]
    false_positives: tuple[Unmatched, ...]
    misses: tuple[Unmatched, ...]
    unsupported_annotations: tuple[UUID, ...]
    unsupported_predictions: tuple[UUID, ...]
    below_confidence: tuple[UUID, ...]


class SkippedUnit(BaseModel):
    """A unit with no ground truth: nobody judged its labels in the job, or the job lacks it.

    ``progress`` is the asset's progress in the job, ``None`` when the job does not
    carry it. Its stored labels count as neither ground truth nor predictions, and
    its predictions are not scored.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    unit_id: UUID
    asset_id: UUID
    position: int | None
    progress: AssetProgress | None
    annotations: int = Field(ge=0)
    predictions: int = Field(ge=0)


class ComparisonCounts(BaseModel):
    """Counts and scores over scored items; a score is ``None`` when its denominator is zero."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ground_truth: int = Field(ge=0)
    predictions: int = Field(ge=0)
    matches: int = Field(ge=0)
    #: Class disagreements, counted on the label's side (part of ``ground_truth``).
    disagreements_as_truth: int = Field(ge=0)
    #: Class disagreements, counted on the prediction's side (part of ``predictions``).
    disagreements_as_prediction: int = Field(ge=0)
    false_positives: int = Field(ge=0)
    misses: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None


class ClassComparison(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    label_class: str
    counts: ComparisonCounts


class PredictionComparison(BaseModel):
    """A comparison of unreviewed predictions with one job's judged labels."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: Literal[1] = COMPARISON_VERSION
    job_id: UUID
    source_id: UUID | None
    criteria: MatchCriteria
    units: tuple[UnitComparison, ...]
    skipped: tuple[SkippedUnit, ...]
    totals: ComparisonCounts
    classes: tuple[ClassComparison, ...]
    #: Stored labels on skipped units: never ground truth.
    skipped_annotations: int = Field(ge=0)
    #: Predictions on skipped units: never scored.
    unscored_predictions: int = Field(ge=0)
    unsupported_annotations: int = Field(ge=0)
    unsupported_predictions: int = Field(ge=0)
    below_confidence: int = Field(ge=0)


def _greedy(
    pairs: list[tuple[float, Annotation, ComparedPrediction]],
) -> list[tuple[float, Annotation, ComparedPrediction]]:
    pairs.sort(key=lambda pair: (-pair[0], pair[1].id, pair[2].id))
    taken_truth: set[UUID] = set()
    taken_predictions: set[UUID] = set()
    chosen: list[tuple[float, Annotation, ComparedPrediction]] = []
    for pair in pairs:
        _, truth, prediction = pair
        if truth.id in taken_truth or prediction.id in taken_predictions:
            continue
        taken_truth.add(truth.id)
        taken_predictions.add(prediction.id)
        chosen.append(pair)
    return chosen


def compare_unit(
    *,
    unit_id: UUID,
    asset_id: UUID,
    position: int | None,
    progress: AssetProgress,
    ground_truth: Sequence[Annotation],
    predictions: Sequence[ComparedPrediction],
    criteria: MatchCriteria,
) -> UnitComparison:
    """Match one judged unit's labels against its predictions under ``criteria``."""
    measurable = _MEASURABLE[criteria.metric]
    measure = _MEASURES[criteria.metric]
    truths = [one for one in ground_truth if measurable(one.geometry)]
    below = {
        one.id
        for one in predictions
        if criteria.min_confidence is not None
        and (one.confidence is None or one.confidence < criteria.min_confidence)
    }
    scored = [one for one in predictions if one.id not in below]
    candidates = [one for one in scored if measurable(one.geometry)]

    overlaps = [
        (measure(truth.geometry, prediction.geometry), truth, prediction)
        for truth in truths
        for prediction in candidates
    ]
    overlaps = [pair for pair in overlaps if pair[0] >= criteria.iou_threshold]
    same = _greedy([pair for pair in overlaps if pair[1].label_class == pair[2].label_class])
    matched = {pair[1].id for pair in same} | {pair[2].id for pair in same}
    crossed = _greedy(
        [
            pair
            for pair in overlaps
            if pair[1].label_class != pair[2].label_class
            and pair[1].id not in matched
            and pair[2].id not in matched
        ]
    )
    paired = matched | {pair[1].id for pair in crossed} | {pair[2].id for pair in crossed}

    return UnitComparison(
        unit_id=unit_id,
        asset_id=asset_id,
        position=position,
        progress=progress,
        matches=tuple(
            sorted(
                (
                    Match(
                        annotation_id=truth.id,
                        prediction_id=prediction.id,
                        label_class=truth.label_class,
                        iou=iou,
                    )
                    for iou, truth, prediction in same
                ),
                key=lambda one: one.annotation_id,
            )
        ),
        class_disagreements=tuple(
            sorted(
                (
                    ClassDisagreement(
                        annotation_id=truth.id,
                        prediction_id=prediction.id,
                        annotated_class=truth.label_class,
                        predicted_class=prediction.label_class,
                        iou=iou,
                    )
                    for iou, truth, prediction in crossed
                ),
                key=lambda one: one.annotation_id,
            )
        ),
        false_positives=_unmatched(one for one in candidates if one.id not in paired),
        misses=_unmatched(one for one in truths if one.id not in paired),
        unsupported_annotations=_ids(one for one in ground_truth if not measurable(one.geometry)),
        unsupported_predictions=_ids(one for one in scored if not measurable(one.geometry)),
        below_confidence=tuple(sorted(below)),
    )


def _ids(items: Iterable[Annotation | ComparedPrediction]) -> tuple[UUID, ...]:
    return tuple(sorted(one.id for one in items))


def _unmatched(items: Iterable[Annotation | ComparedPrediction]) -> tuple[Unmatched, ...]:
    return tuple(
        sorted(
            (Unmatched(id=one.id, label_class=one.label_class) for one in items),
            key=lambda one: one.id,
        )
    )


class _Tally:
    def __init__(self) -> None:
        self.matches = 0
        self.disagreements_as_truth = 0
        self.disagreements_as_prediction = 0
        self.false_positives = 0
        self.misses = 0

    def counts(self) -> ComparisonCounts:
        truth = self.matches + self.disagreements_as_truth + self.misses
        predicted = self.matches + self.disagreements_as_prediction + self.false_positives
        precision = None if predicted == 0 else self.matches / predicted
        recall = None if truth == 0 else self.matches / truth
        if precision is None or recall is None:
            f1 = None
        elif precision + recall == 0.0:
            f1 = 0.0
        else:
            f1 = 2 * precision * recall / (precision + recall)
        return ComparisonCounts(
            ground_truth=truth,
            predictions=predicted,
            matches=self.matches,
            disagreements_as_truth=self.disagreements_as_truth,
            disagreements_as_prediction=self.disagreements_as_prediction,
            false_positives=self.false_positives,
            misses=self.misses,
            precision=precision,
            recall=recall,
            f1=f1,
        )


def comparison_report(
    *,
    job_id: UUID,
    source_id: UUID | None,
    criteria: MatchCriteria,
    units: Sequence[UnitComparison],
    skipped: Sequence[SkippedUnit],
) -> PredictionComparison:
    """Total compared units into one report, overall and per class."""
    total = _Tally()
    by_class: dict[str, _Tally] = {}

    def tally(label_class: str) -> _Tally:
        return by_class.setdefault(label_class, _Tally())

    for unit in units:
        for match in unit.matches:
            total.matches += 1
            tally(match.label_class).matches += 1
        for disagreement in unit.class_disagreements:
            total.disagreements_as_truth += 1
            total.disagreements_as_prediction += 1
            tally(disagreement.annotated_class).disagreements_as_truth += 1
            tally(disagreement.predicted_class).disagreements_as_prediction += 1
        for prediction in unit.false_positives:
            total.false_positives += 1
            tally(prediction.label_class).false_positives += 1
        for truth in unit.misses:
            total.misses += 1
            tally(truth.label_class).misses += 1
    return PredictionComparison(
        job_id=job_id,
        source_id=source_id,
        criteria=criteria,
        units=tuple(units),
        skipped=tuple(skipped),
        totals=total.counts(),
        classes=tuple(
            ClassComparison(label_class=name, counts=by_class[name].counts())
            for name in sorted(by_class)
        ),
        skipped_annotations=sum(one.annotations for one in skipped),
        unscored_predictions=sum(one.predictions for one in skipped),
        unsupported_annotations=sum(len(one.unsupported_annotations) for one in units),
        unsupported_predictions=sum(len(one.unsupported_predictions) for one in units),
        below_confidence=sum(len(one.below_confidence) for one in units),
    )
