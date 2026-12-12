# usage: from visionset.kernel.domain.sequence_benchmark import BenchmarkSplit, score_geometry
"""Scoring sequence auto-labeling against held-out ground truth, and the split it rests on.

Pure: no workspace, no model, no clock. A sequence is the unit a split assigns, so two
sequences that share a name, a source or the bytes of any frame are one sequence leaked
across the split, and :meth:`BenchmarkSplit.assert_disjoint` refuses them.

Precision, recall and mean IoU at :data:`MATCH_IOU` reuse the comparison's own matching
(:func:`~visionset.kernel.domain.prediction_comparison.compare_unit`), so a class
disagreement counts once as a miss and once as a false positive. Average precision is
COCO's: per class, predictions in descending confidence take the best unmatched label of
their class at or above each threshold of :data:`IOU_THRESHOLDS`, and precision is
interpolated at the 101 recall points; classes without labels are left out of the mean.
It is reported only when every scored prediction carries a confidence.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.annotation import Annotation
from visionset.kernel.domain.prediction_comparison import (
    ComparedPrediction,
    GeometryMetric,
    MatchCriteria,
    UnitComparison,
    Unmatched,
    compare_unit,
    measurable,
    overlap,
)
from visionset.kernel.domain.schema import GeometryType
from visionset.kernel.domain.task import AssetProgress

BENCHMARK_SCHEMA: Final = 1
MATCH_IOU: Final = 0.5
IOU_THRESHOLDS: Final = tuple(round(0.5 + 0.05 * step, 2) for step in range(10))
RECALL_POINTS: Final = 101
DIGITS: Final = 6

METRIC_OF: Final[Mapping[GeometryType, GeometryMetric]] = {
    GeometryType.BBOX: GeometryMetric.BOX_IOU,
    GeometryType.MASK: GeometryMetric.MASK_IOU,
    GeometryType.POLYGON: GeometryMetric.POLYGON_IOU,
}
"""The metric each scored geometry is measured under; any other geometry is unsupported."""

TRACKING_METRICS_SEAM: Final = "visionset.kernel.domain.tracking_metrics (#1785)"
"""Where identity and temporal metrics over ``EvaluatedTrack`` pairs will come from."""

_HEX = r"^[0-9a-f]{64}$"
_STRICT = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class BenchmarkLeakage(ValueError):
    """Two sequences of a split share a name, a source or a frame's bytes."""


class BenchmarkMismatch(ValueError):
    """Two reports measured different fixtures or protocols, so no delta between them holds."""


class BenchmarkSequence(BaseModel):
    """One sequence of the split: its name, its source and the content hash of every frame."""

    model_config = _STRICT

    name: str = Field(min_length=1)
    source_id: UUID
    content_hashes: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _hashes(self) -> BenchmarkSequence:
        if any(re.fullmatch(_HEX, one) is None for one in self.content_hashes):
            raise ValueError(f"sequence {self.name!r} has a content hash that is not SHA-256 hex")
        return self


class BenchmarkSplit(BaseModel):
    """The sequences calibration may read, and the held-out ones every arm is scored on."""

    model_config = _STRICT

    train: tuple[BenchmarkSequence, ...] = ()
    evaluation: tuple[BenchmarkSequence, ...] = Field(min_length=1)

    def assert_disjoint(self) -> None:
        """Refuse any two sequences that share a name, a source or a frame's content hash.

        Raises:
            BenchmarkLeakage: naming the two sequences and what they share.
        """
        every = (*self.train, *self.evaluation)
        seen: dict[tuple[str, object], int] = {}
        for index, one in enumerate(every):
            keys: list[tuple[str, object]] = [("name", one.name), ("source", one.source_id)]
            keys += [("frame", digest) for digest in dict.fromkeys(one.content_hashes)]
            for key in keys:
                owner = seen.setdefault(key, index)
                if owner != index:
                    raise BenchmarkLeakage(
                        f"sequences {every[owner].name!r} and {one.name!r} share a {key[0]} "
                        f"({key[1]}); a sequence belongs to one side of the split, once"
                    )


@dataclass(frozen=True, slots=True)
class ScoredFrame:
    """One held-out frame occurrence: its labels and an arm's predictions of one geometry."""

    sequence: str
    position: int
    #: Frames from the nearest seed keyframe of its sequence; seed frames are never scored.
    distance: int
    unit_id: UUID
    asset_id: UUID
    truths: tuple[Annotation, ...]
    predictions: tuple[ComparedPrediction, ...]


class Scores(BaseModel):
    """Counts and scores over scored items; a score is ``None`` when it has no denominator."""

    model_config = _STRICT

    ground_truth: int = Field(ge=0)
    predictions: int = Field(ge=0)
    matches: int = Field(ge=0)
    precision: float | None = Field(ge=0.0, le=1.0)
    recall: float | None = Field(ge=0.0, le=1.0)
    f1: float | None = Field(ge=0.0, le=1.0)
    #: Mean overlap of the matched pairs at :data:`MATCH_IOU`.
    mean_iou: float | None = Field(ge=0.0, le=1.0)
    #: COCO mAP over :data:`IOU_THRESHOLDS`, ``None`` unless every prediction is scored.
    ap: float | None = Field(default=None, ge=0.0, le=1.0)
    ap50: float | None = Field(default=None, ge=0.0, le=1.0)


class ClassScores(BaseModel):
    model_config = _STRICT

    label_class: str
    scores: Scores


class DistanceScores(BaseModel):
    model_config = _STRICT

    distance: int = Field(ge=1)
    scores: Scores


class FrameScores(BaseModel):
    model_config = _STRICT

    sequence: str
    position: int = Field(ge=0)
    distance: int = Field(ge=1)
    ground_truth: int = Field(ge=0)
    predictions: int = Field(ge=0)
    matches: int = Field(ge=0)
    mean_iou: float | None = Field(ge=0.0, le=1.0)


class GeometryReport(BaseModel):
    """One arm's predictions of one geometry, scored overall, per class, distance and frame."""

    model_config = _STRICT

    geometry: GeometryType
    metric: GeometryMetric
    totals: Scores
    classes: tuple[ClassScores, ...]
    distances: tuple[DistanceScores, ...]
    frames: tuple[FrameScores, ...]
    unsupported_truth: int = Field(ge=0)
    unsupported_predictions: int = Field(ge=0)


class ArmStatus(StrEnum):
    MEASURED = "measured"
    #: The arm ran into a refusal of the model or the session; the reason says which.
    UNSUPPORTED = "unsupported"
    #: No generator for the arm exists in this build.
    NOT_AVAILABLE = "not_available"


class ModelRecord(BaseModel):
    model_config = _STRICT

    model_id: str
    revision: str
    family: str | None = None
    runtime: str | None = None
    precision: str | None = None
    #: The runtime admission verdict the run was built under, in words.
    admission: str


class ArmReport(BaseModel):
    model_config = _STRICT

    arm: str = Field(min_length=1)
    seeded_with: GeometryType | None = None
    status: ArmStatus
    reason: str | None = None
    model: ModelRecord | None = None
    geometries: tuple[GeometryReport, ...] = ()
    frames_scored: int = Field(default=0, ge=0)
    seed_frames_excluded: int = Field(default=0, ge=0)
    #: Answers the arm's own pipeline dropped or never answered, by reason.
    skipped: dict[str, int] = Field(default_factory=dict)
    #: Whether every stored label was as the seeds left it once the arm had run.
    stored_labels_unchanged: bool | None = None

    @model_validator(mode="after")
    def _measured_has_scores(self) -> ArmReport:
        if (self.status is ArmStatus.MEASURED) != bool(self.geometries):
            raise ValueError(f"arm {self.arm!r}: only a measured arm carries scores, and does")
        if self.stored_labels_unchanged is False:
            raise ValueError(f"arm {self.arm!r} changed a stored label")
        return self


class FixtureRecord(BaseModel):
    model_config = _STRICT

    id: str = Field(min_length=1)
    sha256: str = Field(pattern=_HEX)
    seed: int
    frames: int = Field(ge=2)
    width: int = Field(ge=1)
    height: int = Field(ge=1)


class ProtocolRecord(BaseModel):
    model_config = _STRICT

    seed_rule: Literal["first_and_middle"] = "first_and_middle"
    match_iou: float = MATCH_IOU
    iou_thresholds: tuple[float, ...] = IOU_THRESHOLDS
    recall_points: int = RECALL_POINTS
    seed_frames_scored: Literal[False] = False


class MetricDelta(BaseModel):
    model_config = _STRICT

    arm: str
    seeded_with: GeometryType | None
    geometry: GeometryType
    metric: str
    baseline: float | None
    current: float | None
    delta: float | None


class BaselineComparison(BaseModel):
    model_config = _STRICT

    fixture_sha256: str = Field(pattern=_HEX)
    tolerance: float = Field(ge=0.0, le=1.0)
    deltas: tuple[MetricDelta, ...]
    #: Each headline score that fell by more than the tolerance, or went missing.
    regressions: tuple[str, ...]
    #: Each arm measured on another model, revision, driver or precision than the baseline's:
    #: its deltas compare two models, not one model against itself.
    model_differences: tuple[str, ...] = ()


class BenchmarkReport(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", allow_inf_nan=False, populate_by_name=True
    )

    schema_version: Literal[1] = Field(default=BENCHMARK_SCHEMA, alias="schema")
    fixture: FixtureRecord
    protocol: ProtocolRecord
    split: BenchmarkSplit
    arms: tuple[ArmReport, ...] = Field(min_length=1)
    #: Identity and temporal metrics from :data:`TRACKING_METRICS_SEAM`; none on this build.
    tracking: None = None
    baseline: BaselineComparison | None = None

    @model_validator(mode="after")
    def _held_out(self) -> BenchmarkReport:
        self.split.assert_disjoint()
        return self


HEADLINE: Final = ("precision", "recall", "f1", "mean_iou", "ap", "ap50")


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, DIGITS)


class _Tally:
    def __init__(self) -> None:
        self.truth = self.predicted = self.matches = 0
        self.overlaps: list[float] = []

    def add(self, unit: UnitComparison) -> None:
        crossed = len(unit.class_disagreements)
        self.matches += len(unit.matches)
        self.truth += len(unit.matches) + crossed + len(unit.misses)
        self.predicted += len(unit.matches) + crossed + len(unit.false_positives)
        self.overlaps += [match.iou for match in unit.matches]

    def scores(self, ap: float | None = None, ap50: float | None = None) -> Scores:
        precision = None if self.predicted == 0 else self.matches / self.predicted
        recall = None if self.truth == 0 else self.matches / self.truth
        f1 = None
        if precision is not None and recall is not None:
            f1 = 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)
        mean = sum(self.overlaps) / len(self.overlaps) if self.overlaps else None
        return Scores(
            ground_truth=self.truth,
            predictions=self.predicted,
            matches=self.matches,
            precision=_round(precision),
            recall=_round(recall),
            f1=_round(f1),
            mean_iou=_round(mean),
            ap=_round(ap),
            ap50=_round(ap50),
        )


def average_precision(ranked: Sequence[bool], positives: int) -> float | None:
    """COCO's 101-point interpolated AP of predictions in rank order, each a hit or not.

    ``None`` when there is nothing to recall.
    """
    if positives == 0:
        return None
    precisions: list[float] = []
    recalls: list[float] = []
    hits = 0
    for rank, hit in enumerate(ranked, start=1):
        hits += hit
        precisions.append(hits / rank)
        recalls.append(hits / positives)
    for index in range(len(precisions) - 2, -1, -1):
        precisions[index] = max(precisions[index], precisions[index + 1])
    total, cursor = 0.0, 0
    for step in range(RECALL_POINTS):
        level = step / (RECALL_POINTS - 1)
        while cursor < len(recalls) and recalls[cursor] < level:
            cursor += 1
        total += precisions[cursor] if cursor < len(precisions) else 0.0
    return total / RECALL_POINTS


def _ranked_hits(
    frames: Sequence[ScoredFrame], metric: GeometryMetric, label_class: str, threshold: float
) -> tuple[list[bool], int]:
    ranked: list[tuple[float, int, UUID, bool]] = []
    positives = 0
    for order, frame in enumerate(frames):
        truths = [t for t in frame.truths if t.label_class == label_class]
        positives += len(truths)
        predictions = sorted(
            (p for p in frame.predictions if p.label_class == label_class),
            key=lambda one: (-(one.confidence or 0.0), one.id),
        )
        taken: set[UUID] = set()
        for prediction in predictions:
            best: tuple[float, UUID] | None = None
            for truth in truths:
                if truth.id in taken:
                    continue
                iou = overlap(metric, truth.geometry, prediction.geometry) or 0.0
                if iou >= threshold and (best is None or (iou, truth.id) > best):
                    best = (iou, truth.id)
            if best is not None:
                taken.add(best[1])
            ranked.append((-(prediction.confidence or 0.0), order, prediction.id, best is not None))
    ranked.sort(key=lambda one: one[:3])
    return [one[3] for one in ranked], positives


def _class_ap(
    frames: Sequence[ScoredFrame], metric: GeometryMetric, label_class: str
) -> tuple[float | None, float | None]:
    per_threshold = [
        average_precision(*_ranked_hits(frames, metric, label_class, threshold))
        for threshold in IOU_THRESHOLDS
    ]
    if per_threshold[0] is None:
        return None, None
    values = [one for one in per_threshold if one is not None]
    return sum(values) / len(values), per_threshold[0]


def _mean(values: Iterable[float | None]) -> float | None:
    present = [one for one in values if one is not None]
    return sum(present) / len(present) if present else None


def score_geometry(geometry: GeometryType, frames: Sequence[ScoredFrame]) -> GeometryReport:
    """Score held-out frames whose labels and predictions are all of ``geometry``.

    Raises:
        ValueError: no metric measures ``geometry``, no frame is given, or a frame is a seed.
    """
    metric = METRIC_OF.get(geometry)
    if metric is None:
        raise ValueError(f"no metric measures {geometry.value} geometry")
    if not frames:
        raise ValueError("there is no held-out frame to score")
    if any(frame.distance < 1 for frame in frames):
        raise ValueError("a seed frame is never scored")
    criteria = MatchCriteria(metric=metric, iou_threshold=MATCH_IOU)
    total = _Tally()
    by_class: dict[str, _Tally] = defaultdict(_Tally)
    by_distance: dict[int, _Tally] = defaultdict(_Tally)
    rows: list[FrameScores] = []
    unsupported_truth = unsupported_predictions = 0
    usable: list[ScoredFrame] = []
    for frame in frames:
        unit = compare_unit(
            unit_id=frame.unit_id,
            asset_id=frame.asset_id,
            position=frame.position,
            progress=AssetProgress.ANNOTATED,
            ground_truth=frame.truths,
            predictions=frame.predictions,
            criteria=criteria,
        )
        unsupported_truth += len(unit.unsupported_annotations)
        unsupported_predictions += len(unit.unsupported_predictions)
        usable.append(
            ScoredFrame(
                sequence=frame.sequence,
                position=frame.position,
                distance=frame.distance,
                unit_id=frame.unit_id,
                asset_id=frame.asset_id,
                truths=tuple(t for t in frame.truths if measurable(metric, t.geometry)),
                predictions=tuple(p for p in frame.predictions if measurable(metric, p.geometry)),
            )
        )
        total.add(unit)
        by_distance[frame.distance].add(unit)
        single = _Tally()
        single.add(unit)
        named = {t.label_class for t in frame.truths} | {p.label_class for p in frame.predictions}
        for label_class in named:
            by_class[label_class].add(_only(unit, label_class))
        scored = single.scores()
        rows.append(
            FrameScores(
                sequence=frame.sequence,
                position=frame.position,
                distance=frame.distance,
                ground_truth=scored.ground_truth,
                predictions=scored.predictions,
                matches=scored.matches,
                mean_iou=scored.mean_iou,
            )
        )
    every_scored = all(p.confidence is not None for f in usable for p in f.predictions)
    class_ap = {
        name: _class_ap(usable, metric, name) if every_scored else (None, None)
        for name in sorted(by_class)
    }
    return GeometryReport(
        geometry=geometry,
        metric=metric,
        totals=total.scores(
            _mean(ap for ap, _ in class_ap.values()), _mean(ap50 for _, ap50 in class_ap.values())
        ),
        classes=tuple(
            ClassScores(label_class=name, scores=by_class[name].scores(*class_ap[name]))
            for name in sorted(by_class)
        ),
        distances=tuple(
            DistanceScores(distance=d, scores=by_distance[d].scores()) for d in sorted(by_distance)
        ),
        frames=tuple(sorted(rows, key=lambda one: (one.sequence, one.position))),
        unsupported_truth=unsupported_truth,
        unsupported_predictions=unsupported_predictions,
    )


def _only(unit: UnitComparison, label_class: str) -> UnitComparison:
    """``unit`` seen from one class: a disagreement counts on each class it names."""
    crossed = unit.class_disagreements
    return unit.model_copy(
        update={
            "matches": tuple(m for m in unit.matches if m.label_class == label_class),
            "class_disagreements": (),
            "misses": tuple(m for m in unit.misses if m.label_class == label_class)
            + tuple(
                _miss(d.annotation_id, label_class)
                for d in crossed
                if d.annotated_class == label_class
            ),
            "false_positives": tuple(
                f for f in unit.false_positives if f.label_class == label_class
            )
            + tuple(
                _miss(d.prediction_id, label_class)
                for d in crossed
                if d.predicted_class == label_class
            ),
        }
    )


def _miss(one: UUID, label_class: str) -> Unmatched:
    return Unmatched(id=one, label_class=label_class)


def _headline(report: BenchmarkReport) -> dict[tuple[str, str | None, str, str], float | None]:
    found: dict[tuple[str, str | None, str, str], float | None] = {}
    for arm in report.arms:
        seeded = None if arm.seeded_with is None else arm.seeded_with.value
        for scored in arm.geometries:
            for name in HEADLINE:
                found[(arm.arm, seeded, scored.geometry.value, name)] = getattr(scored.totals, name)
    return found


def compare_reports(
    baseline: BenchmarkReport, current: BenchmarkReport, tolerance: float = 0.0
) -> BaselineComparison:
    """Every headline score of ``current`` against ``baseline``, and the ones that fell.

    A score falls when it drops by more than ``tolerance`` or the baseline has it and
    ``current`` does not.

    Raises:
        BenchmarkMismatch: the reports measured another fixture, protocol or split.
        ValueError: ``tolerance`` is outside [0, 1].
    """
    if not 0.0 <= tolerance <= 1.0:
        raise ValueError("the tolerance must lie within [0, 1]")
    for name in ("fixture", "protocol", "split"):
        if getattr(baseline, name) != getattr(current, name):
            raise BenchmarkMismatch(f"the reports measured another {name}; no delta holds")
    before, after = _headline(baseline), _headline(current)
    deltas: list[MetricDelta] = []
    regressions: list[str] = []
    for key in sorted(set(before) | set(after), key=lambda k: tuple(str(p) for p in k)):
        arm, seeded, geometry, metric = key
        old, new = before.get(key), after.get(key)
        delta = None if old is None or new is None else _round(new - old)
        where = f"{arm}[{seeded or 'unseeded'}] {geometry} {metric}"
        if old is not None and new is None:
            regressions.append(f"{where}: {old} is now missing")
        elif delta is not None and delta < -tolerance:
            regressions.append(f"{where}: {old} -> {new} ({delta:+})")
        deltas.append(
            MetricDelta(
                arm=arm,
                seeded_with=None if seeded is None else GeometryType(seeded),
                geometry=GeometryType(geometry),
                metric=metric,
                baseline=old,
                current=new,
                delta=delta,
            )
        )
    return BaselineComparison(
        fixture_sha256=current.fixture.sha256,
        tolerance=tolerance,
        deltas=tuple(deltas),
        regressions=tuple(regressions),
        model_differences=_model_differences(baseline, current),
    )


def _described(model: ModelRecord | None) -> str:
    if model is None:
        return "none"
    return f"{model.model_id}@{model.revision} ({model.runtime}, {model.precision})"


def _model_differences(baseline: BenchmarkReport, current: BenchmarkReport) -> tuple[str, ...]:
    def models(report: BenchmarkReport) -> dict[tuple[str, str | None], ModelRecord | None]:
        return {
            (arm.arm, None if arm.seeded_with is None else arm.seeded_with.value): arm.model
            for arm in report.arms
        }

    before, after = models(baseline), models(current)
    found = []
    for key in sorted(set(before) & set(after), key=lambda k: (k[0], k[1] or "")):
        old, new = before[key], after[key]
        fields = ("model_id", "revision", "runtime", "precision")
        if (old is None) != (new is None) or (
            old is not None
            and new is not None
            and any(getattr(old, f) != getattr(new, f) for f in fields)
        ):
            found.append(
                f"{key[0]}[{key[1] or 'unseeded'}]: models differ, baseline "
                f"{_described(old)} vs current {_described(new)}"
            )
    return tuple(found)
