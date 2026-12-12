# usage: from visionset.kernel.domain import SuspectAnnotationReport, SuspicionThresholds
"""Suspect annotations: reviewed labels that evidence says may be wrong, never confirmed errors.

A finding is a suspicion with its evidence: a model's prediction that disagrees on class or
on geometry (matched by :mod:`visionset.kernel.domain.prediction_comparison`), or a second
label of the same class drawn over the same place. Nothing is edited. Predictions are values
the caller holds; no model runs here. Embedding-based suspicion is not computed: no dataset
embeddings exist yet.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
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
    overlap,
)
from visionset.kernel.domain.quality import EVIDENCE_CAP, QualityLimits
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.errors import InvalidSuspicionThresholds

SUSPECT_ANNOTATIONS_VERSION: Final = 1
"""Bumped when a kind or a score is removed, renamed or changes meaning."""

_METRIC: Final = GeometryMetric.BOX_IOU

MAX_SUSPECT_PREDICTIONS: Final = 100_000
"""Predictions one report weighs at most; more is refused before anything is read."""


class SuspectKind(StrEnum):
    #: A confident prediction of another class overlaps the label.
    CLASS = "class"
    #: A prediction of the same class matches the label, but its box overlaps it poorly.
    GEOMETRY = "geometry"
    #: Another label of the same class on the same asset overlaps it heavily.
    DUPLICATE = "duplicate"


# name -> (lowest, highest, lowest allowed)
_RANGES: Final[dict[str, tuple[float, float, bool]]] = {
    "min_confidence": (0.0, 1.0, True),
    "match_iou": (0.0, 1.0, False),
    "geometry_iou": (0.0, 1.0, False),
    "duplicate_iou": (0.0, 1.0, False),
}


class SuspicionThresholds(BaseModel):
    """Where evidence starts to count. Every field has a default.

    Raises:
        InvalidSuspicionThresholds: a value outside its range, not finite, or
            ``match_iou`` not below ``geometry_iou``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Predictions scoring below this, or carrying no score, are not evidence.
    min_confidence: float = 0.5
    #: A prediction pairs with a label when their IoU is at least this.
    match_iou: float = 0.3
    #: A same-class pair whose IoU is below this is a geometry suspicion.
    geometry_iou: float = 0.7
    #: Two same-class labels on one asset overlapping at least this much are a duplicate suspicion.
    duplicate_iou: float = 0.8

    @model_validator(mode="after")
    def _in_range(self) -> SuspicionThresholds:
        for name, (low, high, closed) in _RANGES.items():
            value = getattr(self, name)
            above = value >= low if closed else value > low
            if not math.isfinite(value) or not above or value > high:
                bound = "[" if closed else "("
                raise InvalidSuspicionThresholds(
                    f"{name} must be in {bound}{low:g}, {high:g}], not {value}"
                )
        if self.match_iou >= self.geometry_iou:
            raise InvalidSuspicionThresholds(
                f"match_iou ({self.match_iou:g}) must be below geometry_iou ({self.geometry_iou:g})"
            )
        return self

    @classmethod
    def overriding(cls, **given: float | None) -> SuspicionThresholds:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )

    def criteria(self) -> MatchCriteria:
        return MatchCriteria(
            metric=_METRIC, iou_threshold=self.match_iou, min_confidence=self.min_confidence
        )


class SuspectPrediction(BaseModel):
    """One prediction a model already made, at an asset or a frame occurrence."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    #: The model that made it, as the caller names it (a checkpoint id or a connection name).
    model: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    id: UUID
    #: A dataset member's asset id, or the id of a frame occurrence of one.
    unit_id: UUID
    label_class: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    bbox: BboxGeometry
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class SuspectPredictions(BaseModel):
    """The predictions one report weighs; ids are distinct within a model."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    predictions: tuple[SuspectPrediction, ...] = Field(
        default=(), max_length=MAX_SUSPECT_PREDICTIONS
    )

    @model_validator(mode="after")
    def _distinct_ids(self) -> SuspectPredictions:
        keys = [(one.model, one.id) for one in self.predictions]
        if len(keys) != len(set(keys)):
            raise ValueError("prediction ids must be distinct within a model")
        return self


class SuspectFinding(BaseModel):
    """One suspicion about one reviewed label, with its evidence. Never a confirmed error.

    ``related_id`` is the prediction's id, or the other label's for a duplicate. ``unit_id``
    is the asset or frame occurrence the prediction named; the asset for a duplicate.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: SuspectKind
    score: float = Field(ge=0.0, le=1.0)
    annotation_id: UUID
    asset_id: UUID
    unit_id: UUID
    label_class: str
    related_id: UUID
    related_class: str
    model: str | None
    iou: float
    confidence: float | None
    reason: str


class SuspectAnnotationReport(BaseModel):
    """Suspect annotations of a dataset's trunk, ranked, read-only and without time.

    ``annotations`` counts the reviewed labels weighed; ``unreviewed`` the trunk labels no
    person judged, which are left out, and ``unmeasured`` the reviewed ones whose geometry
    IoU cannot measure. ``count`` and the per-kind counts are exact; ``findings`` holds at
    most ``limits.evidence_per_issue`` of them, highest score first.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = SUSPECT_ANNOTATIONS_VERSION
    subject_id: str
    annotations: int = Field(ge=0)
    unreviewed: int = Field(ge=0)
    unmeasured: int = Field(ge=0)
    models: tuple[str, ...] = ()
    predictions: int = Field(ge=0)
    thresholds: SuspicionThresholds
    count: int = Field(ge=0)
    class_count: int = Field(ge=0)
    geometry_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    flagged: int = Field(ge=0)
    findings: tuple[SuspectFinding, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


_A_SUSPICION: Final = " A suspicion, not a confirmed error."


def _score(value: float) -> float:
    return round(min(max(value, 0.0), 1.0), 4)


def model_suspects(
    *,
    model: str,
    unit_id: UUID,
    asset_id: UUID,
    labels: Sequence[Annotation],
    predictions: Sequence[SuspectPrediction],
    thresholds: SuspicionThresholds,
) -> list[SuspectFinding]:
    """Class and geometry suspicions from one model's predictions at one unit."""
    compared = [
        ComparedPrediction(
            id=one.id,
            unit_id=unit_id,
            label_class=one.label_class,
            geometry=one.bbox,
            confidence=one.confidence,
        )
        for one in predictions
    ]
    # Progress is carried on the comparison, not read by it; these labels are already judged.
    unit = compare_unit(
        unit_id=unit_id,
        asset_id=asset_id,
        position=None,
        progress=AssetProgress.ANNOTATED,
        ground_truth=labels,
        predictions=compared,
        criteria=thresholds.criteria(),
    )
    confidence = {one.id: one.confidence or 0.0 for one in predictions}
    found: list[SuspectFinding] = []
    for crossed in unit.class_disagreements:
        sure = confidence[crossed.prediction_id]
        found.append(
            SuspectFinding(
                kind=SuspectKind.CLASS,
                score=_score(sure * crossed.iou),
                annotation_id=crossed.annotation_id,
                asset_id=asset_id,
                unit_id=unit_id,
                label_class=crossed.annotated_class,
                related_id=crossed.prediction_id,
                related_class=crossed.predicted_class,
                model=model,
                iou=round(crossed.iou, 4),
                confidence=sure,
                reason=(
                    f"Model {model} predicts {crossed.predicted_class} at confidence {sure:.2f} "
                    f"over this {crossed.annotated_class} label (IoU {crossed.iou:.2f})."
                    + _A_SUSPICION
                ),
            )
        )
    for match in unit.matches:
        if match.iou >= thresholds.geometry_iou:
            continue
        sure = confidence[match.prediction_id]
        found.append(
            SuspectFinding(
                kind=SuspectKind.GEOMETRY,
                score=_score(sure * (1.0 - match.iou)),
                annotation_id=match.annotation_id,
                asset_id=asset_id,
                unit_id=unit_id,
                label_class=match.label_class,
                related_id=match.prediction_id,
                related_class=match.label_class,
                model=model,
                iou=round(match.iou, 4),
                confidence=sure,
                reason=(
                    f"Model {model} agrees on {match.label_class} at confidence {sure:.2f}, "
                    f"but its box overlaps this one at IoU {match.iou:.2f}, below "
                    f"{thresholds.geometry_iou:g}." + _A_SUSPICION
                ),
            )
        )
    return found


def duplicate_suspects(
    asset_id: UUID, labels: Sequence[Annotation], thresholds: SuspicionThresholds
) -> list[SuspectFinding]:
    """One suspicion per pair of same-class labels overlapping at least ``duplicate_iou``.

    The finding names the pair's lower id as ``annotation_id`` and the other as ``related_id``.
    """
    ordered = sorted(labels, key=lambda one: one.id)
    found: list[SuspectFinding] = []
    for index, first in enumerate(ordered):
        for second in ordered[index + 1 :]:
            if first.label_class != second.label_class:
                continue
            iou = overlap(_METRIC, first.geometry, second.geometry)
            if iou is None or iou < thresholds.duplicate_iou:
                continue
            found.append(
                SuspectFinding(
                    kind=SuspectKind.DUPLICATE,
                    score=_score(iou),
                    annotation_id=first.id,
                    asset_id=asset_id,
                    unit_id=asset_id,
                    label_class=first.label_class,
                    related_id=second.id,
                    related_class=second.label_class,
                    model=None,
                    iou=round(iou, 4),
                    confidence=None,
                    reason=(
                        f"Another {first.label_class} label on this asset overlaps this one at "
                        f"IoU {iou:.2f}." + _A_SUSPICION
                    ),
                )
            )
    return found


def _rank(one: SuspectFinding) -> tuple[float, str, UUID, UUID, str, UUID]:
    model = one.model or ""
    return (-one.score, one.kind.value, one.annotation_id, one.related_id, model, one.unit_id)


def assemble_suspects(
    *,
    subject_id: str,
    annotations: int,
    unreviewed: int,
    unmeasured: int,
    models: Sequence[str],
    predictions: int,
    thresholds: SuspicionThresholds,
    findings: Sequence[SuspectFinding],
) -> SuspectAnnotationReport:
    """Rank, count and cap the findings: the one place a report is built."""
    ranked = sorted(findings, key=_rank)

    def of(kind: SuspectKind) -> int:
        return sum(1 for one in ranked if one.kind is kind)

    return SuspectAnnotationReport(
        subject_id=subject_id,
        annotations=annotations,
        unreviewed=unreviewed,
        unmeasured=unmeasured,
        models=tuple(sorted(set(models))),
        predictions=predictions,
        thresholds=thresholds,
        count=len(ranked),
        class_count=of(SuspectKind.CLASS),
        geometry_count=of(SuspectKind.GEOMETRY),
        duplicate_count=of(SuspectKind.DUPLICATE),
        flagged=len({one.annotation_id for one in ranked}),
        findings=tuple(ranked[:EVIDENCE_CAP]),
        truncated=len(ranked) > EVIDENCE_CAP,
    )
