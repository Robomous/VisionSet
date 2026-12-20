# usage: from visionset.kernel.domain import MissingAnnotationReport, MissingThresholds
"""Missing annotations: objects a model found that no stored label covers, as suggestions.

A suggestion is a prediction the caller passes in that clears its class's confidence, the
geometry checks and class-aware duplicate suppression, and that the prediction comparison
(:mod:`visionset.kernel.domain.prediction_comparison`) pairs with no label on its unit.
Nothing is written: no label, progress or review state moves. No model runs here.

A prediction on an asset nobody judged says the asset is unlabeled, not that a person
missed an object, so it is counted apart and never suggested. One on a frame a person
confirmed empty, or inside a negative the caller states, is kept apart as a
``reviewed_negative`` suggestion. One inside an ignored region is counted and dropped.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.geometry import BboxGeometry
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.domain.prediction_comparison import (
    ComparedPrediction,
    GeometryMetric,
    MatchCriteria,
    compare_unit,
    measurable,
    overlap,
)
from visionset.kernel.domain.quality import EVIDENCE_CAP, QualityLimits
from visionset.kernel.domain.suspect_annotations import MAX_SUSPECT_PREDICTIONS, SuspectPrediction
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.domain.tracking import box_iou
from visionset.kernel.errors import InvalidMissingThresholds

MISSING_ANNOTATIONS_VERSION: Final = 1
"""Bumped when a kind, a count or a score is removed, renamed or changes meaning."""

_METRIC: Final = GeometryMetric.BOX_IOU

MAX_MISSING_REGIONS: Final = 10_000
"""Negatives, and separately ignored regions, one report weighs at most."""

MAX_CLASS_CONFIDENCES: Final = 1_000
"""Per-class confidence overrides one report accepts at most."""


class MissingKind(StrEnum):
    #: On an asset a person judged, under no reviewed negative.
    MISSING = "missing"
    #: On a frame a person confirmed empty, or inside a negative the caller states.
    REVIEWED_NEGATIVE = "reviewed_negative"


class AssetReview(StrEnum):
    """How far a person judged an asset: what a prediction on it can mean."""

    #: At least one of its labels was judged.
    LABELED = "labeled"
    #: It carries no label, and a job settled it as annotated or accepted.
    REVIEWED_EMPTY = "reviewed_empty"
    #: Nobody judged it: no judged label, and no settled empty frame.
    UNREVIEWED = "unreviewed"


# name -> (lowest, highest, lowest allowed)
_RANGES: Final[dict[str, tuple[float, float, bool]]] = {
    "min_confidence": (0.0, 1.0, True),
    "match_iou": (0.0, 1.0, False),
    "duplicate_iou": (0.0, 1.0, False),
    "region_cover": (0.0, 1.0, False),
    "min_area": (0.0, math.inf, True),
}


class MissingThresholds(BaseModel):
    """Which predictions count, and when one is covered. Every field has a default.

    Raises:
        InvalidMissingThresholds: a value outside its range or not finite, a per-class
            confidence outside [0, 1] or naming an empty or overlong class, or more than
            ``MAX_CLASS_CONFIDENCES`` of them.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Predictions scoring below this, or carrying no score, are not suggested.
    min_confidence: float = 0.5
    #: A class's own minimum, in place of ``min_confidence``.
    class_confidence: dict[str, float] = Field(default_factory=dict)
    #: A prediction is covered by a label when their IoU is at least this.
    match_iou: float = 0.5
    #: Of two same-class predictions overlapping at least this much, the less confident is dropped.
    duplicate_iou: float = 0.7
    #: A region holds a prediction when at least this share of the prediction's box lies in it.
    region_cover: float = 0.5
    #: Boxes smaller than this, in square pixels, are not suggested.
    min_area: float = 0.0

    @model_validator(mode="after")
    def _in_range(self) -> MissingThresholds:
        for name, (low, high, closed) in _RANGES.items():
            value = getattr(self, name)
            above = value >= low if closed else value > low
            if not math.isfinite(value) or not above or value > high:
                bound = "[" if closed else "("
                raise InvalidMissingThresholds(
                    f"{name} must be in {bound}{low:g}, {high:g}], not {value}"
                )
        if len(self.class_confidence) > MAX_CLASS_CONFIDENCES:
            raise InvalidMissingThresholds(
                f"class_confidence names at most {MAX_CLASS_CONFIDENCES} classes, "
                f"not {len(self.class_confidence)}"
            )
        for name, value in self.class_confidence.items():
            if not 1 <= len(name) <= NAME_MAX_LENGTH:
                raise InvalidMissingThresholds(
                    f"class_confidence names a class of 1 to {NAME_MAX_LENGTH} characters"
                )
            if not (math.isfinite(value) and 0.0 <= value <= 1.0):
                raise InvalidMissingThresholds(
                    f"class_confidence for {name} must be in [0, 1], not {value}"
                )
        return self

    @classmethod
    def overriding(
        cls, *, class_confidence: Mapping[str, float] | None = None, **given: float | None
    ) -> MissingThresholds:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        values: dict[str, object] = {
            name: value for name, value in given.items() if value is not None
        }
        if class_confidence:
            values["class_confidence"] = dict(class_confidence)
        return cls.model_validate(values)

    def confidence_for(self, label_class: str) -> float:
        return self.class_confidence.get(label_class, self.min_confidence)


class MissingRegion(BaseModel):
    """A region of an asset a person stated something about.

    ``label_class`` ``None`` means every class, ``bbox`` ``None`` the whole frame. ``unit_id``
    is a dataset member's asset id or a frame occurrence of one; the region applies to the
    asset at every occurrence of it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    unit_id: UUID
    label_class: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    bbox: BboxGeometry | None = None

    def holds(self, label_class: str, box: BboxGeometry, cover: float) -> bool:
        if self.label_class is not None and self.label_class != label_class:
            return False
        return self.bbox is None or _inside(box, self.bbox) >= cover


class MissingEvidence(BaseModel):
    """What one report weighs: predictions already made, and what a person stated.

    ``negatives`` are regions a person reviewed and found to hold no object of the class;
    ``ignored`` are regions no suggestion should come from (a crowd, a reflection, a poster).
    Prediction ids are distinct within a model.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    predictions: tuple[SuspectPrediction, ...] = Field(
        default=(), max_length=MAX_SUSPECT_PREDICTIONS
    )
    negatives: tuple[MissingRegion, ...] = Field(default=(), max_length=MAX_MISSING_REGIONS)
    ignored: tuple[MissingRegion, ...] = Field(default=(), max_length=MAX_MISSING_REGIONS)

    @model_validator(mode="after")
    def _distinct_ids(self) -> MissingEvidence:
        keys = [(one.model, one.id) for one in self.predictions]
        if len(keys) != len(set(keys)):
            raise ValueError("prediction ids must be distinct within a model")
        return self

    def unit_ids(self) -> set[UUID]:
        regions = (*self.negatives, *self.ignored)
        return {one.unit_id for one in self.predictions} | {one.unit_id for one in regions}

    def digest(self) -> str:
        """The supplied evidence, independent of the order it was given in."""

        def ordered(items: Sequence[BaseModel]) -> list[object]:
            dumped = (one.model_dump(mode="json") for one in items)
            return sorted(dumped, key=lambda one: json.dumps(one, sort_keys=True))

        document = {
            "predictions": ordered(self.predictions),
            "negatives": ordered(self.negatives),
            "ignored": ordered(self.ignored),
        }
        return hashlib.sha256(
            json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()


class MissingSuggestion(BaseModel):
    """One object a model found and no stored label covers. Never a confirmed omission.

    ``unit_id`` is the asset or frame occurrence the prediction named; ``overlap`` is the
    highest IoU of its box with any stored label on the asset, 0 when there is none.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: MissingKind
    score: float = Field(ge=0.0, le=1.0)
    model: str
    prediction_id: UUID
    asset_id: UUID
    unit_id: UUID
    label_class: str
    bbox: BboxGeometry
    confidence: float
    overlap: float
    reason: str


class MissingTally(BaseModel):
    """Where one unit's predictions went; every prediction lands in exactly one count."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    below_confidence: int = Field(default=0, ge=0)
    rejected_geometry: int = Field(default=0, ge=0)
    suppressed: int = Field(default=0, ge=0)
    on_unreviewed: int = Field(default=0, ge=0)
    matched: int = Field(default=0, ge=0)
    class_mismatch: int = Field(default=0, ge=0)
    ignored: int = Field(default=0, ge=0)


class UnitSuggestions(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tally: MissingTally
    suggestions: tuple[MissingSuggestion, ...] = ()


class MissingAnnotationReport(BaseModel):
    """Suggested missing annotations of a dataset's trunk, ranked, read-only and without time.

    The asset counts split the trunk by :class:`AssetReview`. The prediction counts and
    ``count`` together account for every prediction passed. ``count`` and the per-kind counts
    are exact; ``suggestions`` holds at most ``limits.evidence_per_issue`` of them, every
    ``missing`` one before any ``reviewed_negative`` one, highest score first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = MISSING_ANNOTATIONS_VERSION
    subject_id: str
    labeled_assets: int = Field(ge=0)
    reviewed_empty_assets: int = Field(ge=0)
    unreviewed_assets: int = Field(ge=0)
    models: tuple[str, ...] = ()
    predictions: int = Field(ge=0)
    negatives: int = Field(ge=0)
    ignored_regions: int = Field(ge=0)
    thresholds: MissingThresholds
    tally: MissingTally
    count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    negative_count: int = Field(ge=0)
    suggestions: tuple[MissingSuggestion, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


_A_SUGGESTION: Final = " A suggestion, not a confirmed omission."


def _inside(box: BboxGeometry, region: BboxGeometry) -> float:
    """The share of ``box``'s area that lies inside ``region``."""
    width = min(box.x + box.width, region.x + region.width) - max(box.x, region.x)
    height = min(box.y + box.height, region.y + region.height) - max(box.y, region.y)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    return width * height / (box.width * box.height)


def _held(regions: Sequence[MissingRegion], one: SuspectPrediction, cover: float) -> bool:
    return any(region.holds(one.label_class, one.bbox, cover) for region in regions)


def _in_frame(box: BboxGeometry, frame: tuple[int, int] | None) -> bool:
    if frame is None:
        return True
    width, height = frame
    return box.x < width and box.y < height and box.x + box.width > 0 and box.y + box.height > 0


def _suppress(
    kept: Sequence[SuspectPrediction], duplicate_iou: float
) -> tuple[list[SuspectPrediction], int]:
    """Class-aware suppression: the most confident of each same-class cluster survives."""
    ordered = sorted(kept, key=lambda one: (-(one.confidence or 0.0), one.id))
    survivors: list[SuspectPrediction] = []
    for one in ordered:
        if any(
            other.label_class == one.label_class and box_iou(other.bbox, one.bbox) >= duplicate_iou
            for other in survivors
        ):
            continue
        survivors.append(one)
    return survivors, len(ordered) - len(survivors)


def unit_suggestions(
    *,
    model: str,
    unit_id: UUID,
    asset_id: UUID,
    review: AssetReview,
    frame: tuple[int, int] | None,
    labels: Sequence[Annotation],
    predictions: Sequence[SuspectPrediction],
    negatives: Sequence[MissingRegion],
    ignored: Sequence[MissingRegion],
    thresholds: MissingThresholds,
) -> UnitSuggestions:
    """One model's suggestions at one unit, and where each of its other predictions went.

    ``labels`` are every stored label on the asset, judged or not: a prediction a pending
    label already covers is not missing. ``frame`` is the asset's ``(width, height)`` when it
    records one.
    """
    confident = [
        one
        for one in predictions
        if one.confidence is not None
        and one.confidence >= thresholds.confidence_for(one.label_class)
    ]
    shaped = [
        one
        for one in confident
        if measurable(_METRIC, one.bbox)
        and one.bbox.width * one.bbox.height >= thresholds.min_area
        and _in_frame(one.bbox, frame)
    ]
    survivors, suppressed = _suppress(shaped, thresholds.duplicate_iou)
    counts = {
        "below_confidence": len(predictions) - len(confident),
        "rejected_geometry": len(confident) - len(shaped),
        "suppressed": suppressed,
    }
    if review is AssetReview.UNREVIEWED:
        return UnitSuggestions(tally=MissingTally(**counts, on_unreviewed=len(survivors)))

    unit = compare_unit(
        unit_id=unit_id,
        asset_id=asset_id,
        position=None,
        progress=AssetProgress.ANNOTATED,
        ground_truth=labels,
        predictions=[
            ComparedPrediction(
                id=one.id,
                unit_id=unit_id,
                label_class=one.label_class,
                geometry=one.bbox,
                confidence=one.confidence,
            )
            for one in survivors
        ],
        criteria=MatchCriteria(metric=_METRIC, iou_threshold=thresholds.match_iou),
    )
    unmatched = {one.id for one in unit.false_positives}
    found: list[MissingSuggestion] = []
    dropped = 0
    for one in sorted(survivors, key=lambda one: one.id):
        if one.id not in unmatched:
            continue
        if _held(ignored, one, thresholds.region_cover):
            dropped += 1
            continue
        found.append(
            _suggestion(model, unit_id, asset_id, review, labels, one, negatives, thresholds)
        )
    return UnitSuggestions(
        tally=MissingTally(
            **counts,
            matched=len(unit.matches),
            class_mismatch=len(unit.class_disagreements),
            ignored=dropped,
        ),
        suggestions=tuple(found),
    )


def _suggestion(
    model: str,
    unit_id: UUID,
    asset_id: UUID,
    review: AssetReview,
    labels: Sequence[Annotation],
    one: SuspectPrediction,
    negatives: Sequence[MissingRegion],
    thresholds: MissingThresholds,
) -> MissingSuggestion:
    sure = one.confidence or 0.0
    ious = (overlap(_METRIC, label.geometry, one.bbox) for label in labels)
    nearest = max((iou for iou in ious if iou is not None), default=0.0)
    said = f"Model {model} found a {one.label_class} at confidence {sure:.2f}"
    if review is AssetReview.REVIEWED_EMPTY:
        kind, where = MissingKind.REVIEWED_NEGATIVE, " on a frame a person confirmed empty."
    elif _held(negatives, one, thresholds.region_cover):
        kind, where = (
            MissingKind.REVIEWED_NEGATIVE,
            f" where a person stated there is no {one.label_class}.",
        )
    else:
        kind, where = (
            MissingKind.MISSING,
            f" that no label on this asset covers (highest label IoU {nearest:.2f}).",
        )
    return MissingSuggestion(
        kind=kind,
        score=round(min(max(sure, 0.0), 1.0), 4),
        model=model,
        prediction_id=one.id,
        asset_id=asset_id,
        unit_id=unit_id,
        label_class=one.label_class,
        bbox=one.bbox,
        confidence=sure,
        overlap=round(nearest, 4),
        reason=said + where + _A_SUGGESTION,
    )


_KIND_ORDER: Final = {MissingKind.MISSING: 0, MissingKind.REVIEWED_NEGATIVE: 1}


def _rank(one: MissingSuggestion) -> tuple[int, float, UUID, UUID, str]:
    return (_KIND_ORDER[one.kind], -one.score, one.unit_id, one.prediction_id, one.model)


def assemble_missing(
    *,
    subject_id: str,
    reviews: Sequence[AssetReview],
    models: Sequence[str],
    predictions: int,
    negatives: int,
    ignored_regions: int,
    thresholds: MissingThresholds,
    units: Sequence[UnitSuggestions],
) -> MissingAnnotationReport:
    """Total, rank and cap the units' outcomes: the one place a report is built."""
    ranked = sorted((one for unit in units for one in unit.suggestions), key=_rank)
    tally = MissingTally(
        **{
            name: sum(getattr(unit.tally, name) for unit in units)
            for name in MissingTally.model_fields
        }
    )
    missing = sum(1 for one in ranked if one.kind is MissingKind.MISSING)
    return MissingAnnotationReport(
        subject_id=subject_id,
        labeled_assets=reviews.count(AssetReview.LABELED),
        reviewed_empty_assets=reviews.count(AssetReview.REVIEWED_EMPTY),
        unreviewed_assets=reviews.count(AssetReview.UNREVIEWED),
        models=tuple(sorted(set(models))),
        predictions=predictions,
        negatives=negatives,
        ignored_regions=ignored_regions,
        thresholds=thresholds,
        tally=tally,
        count=len(ranked),
        missing_count=missing,
        negative_count=len(ranked) - missing,
        suggestions=tuple(ranked[:EVIDENCE_CAP]),
        truncated=len(ranked) > EVIDENCE_CAP,
    )
