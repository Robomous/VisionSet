"""The suspect-annotation evaluation protocol: injected errors against clean labels, per kind.

A seeded synthetic fixture of clean boxes gets known errors injected (class flips, moved or
resized boxes, near-copies), and a simulated detector of fixed noise predicts the clean objects.
Each kind is ranked on its own, its injected errors against the labels nobody touched, and
scored with precision at K, a precision-recall curve and average precision. The numbers measure
this fixture only; no real model or dataset is involved. ``docs/content/quality.md`` records them.
"""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest
from PIL import Image

from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    DatasetMember,
    GeometryType,
    IncomingFrame,
    LabelClass,
    SuspectFinding,
    SuspectKind,
    SuspectPrediction,
    SuspectPredictions,
    SuspicionThresholds,
    VideoMetadata,
)
from visionset.kernel.domain.suspect_annotations import (
    assemble_suspects,
    duplicate_suspects,
    model_suspects,
)
from visionset.kernel.services import (
    ProjectService,
    QualityService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

SEED: Final = 1779
CANVAS: Final = (640, 480)
CELL: Final = 160
CLASSES: Final = ("car", "person", "van")
MODEL: Final = "synthetic/detector@fixed-noise"
ASSETS: Final = 80
INJECTED_PER_KIND: Final = 12
CROWDED_EVERY: Final = 5

MISS_RATE: Final = 0.05
CONFUSION_RATE: Final = 0.04
BACKGROUND_RATE: Final = 0.3
POSITION_NOISE: Final = 0.04
SIZE_NOISE: Final = 0.05

_Object = tuple[UUID, str, BboxGeometry, UUID]


@dataclass(frozen=True)
class PrCurve:
    #: ``(score, precision, recall)`` per distinct score, highest first.
    points: tuple[tuple[float, float, float], ...]
    average_precision: float


def precision_at_k(relevant: Sequence[bool], k: int) -> float:
    """Relevant items among the first ``k`` retrieved; slots past the end count as misses."""
    return sum(relevant[:k]) / k


def outscore_rate(positives: Sequence[float], controls: Sequence[float]) -> float:
    """How often a positive outscores a control over every pair, ties counting half (ROC AUC)."""
    wins = sum(
        1.0 if one > other else 0.5 if one == other else 0.0
        for one in positives
        for other in controls
    )
    return wins / (len(positives) * len(controls))


def pr_curve(scored: Sequence[tuple[float, bool]], positives: int) -> PrCurve:
    """Precision and recall at each distinct score, and step-wise average precision.

    Items scoring alike are retrieved together, so the curve never depends on a tie-break.
    A positive with no score is never retrieved and only lowers recall.
    """
    points: list[tuple[float, float, float]] = []
    average = previous_recall = 0.0
    found = retrieved = 0
    for score in sorted({one for one, _ in scored}, reverse=True):
        at = [hit for one, hit in scored if one == score]
        found += sum(at)
        retrieved += len(at)
        precision, recall = found / retrieved, found / positives
        average += (recall - previous_recall) * precision
        previous_recall = recall
        points.append((score, precision, recall))
    return PrCurve(points=tuple(points), average_precision=average)


@dataclass
class Synthetic:
    """Labels after injection, the detector's predictions, and what was injected."""

    labels: dict[UUID, list[Annotation]]
    predictions: list[SuspectPrediction] = field(default_factory=list)
    injected: dict[SuspectKind, set[UUID]] = field(default_factory=dict)
    #: The labels a near-copy duplicates: half of an injected pair, so never a clean control.
    copied: set[UUID] = field(default_factory=set)

    def clean(self) -> set[UUID]:
        touched = set().union(*self.injected.values()) | self.copied
        return {one.id for labels in self.labels.values() for one in labels} - touched


def _uuid(rng: random.Random) -> UUID:
    return UUID(int=rng.getrandbits(128), version=4)


def _box(x: float, y: float, width: float, height: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=max(width, 1.0), height=max(height, 1.0))


def _label(asset_id: UUID, label_id: UUID, label_class: str, box: BboxGeometry) -> Annotation:
    return Annotation(
        id=label_id,
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=box,
        provenance="human",
    )


def _objects(rng: random.Random, asset_ids: Sequence[UUID]) -> list[_Object]:
    """Two to four objects per asset, one per grid cell, and every fifth asset a crowded pair."""
    cells = [(cx, cy) for cx in range(0, CANVAS[0], CELL) for cy in range(0, CANVAS[1], CELL)]
    objects: list[_Object] = []
    for index, asset_id in enumerate(asset_ids):
        for cx, cy in rng.sample(cells, rng.randint(2, 4)):
            width, height = rng.uniform(40, 120), rng.uniform(40, 120)
            x = cx + rng.uniform(5, CELL - width - 5)
            y = cy + rng.uniform(5, CELL - height - 5)
            objects.append((asset_id, rng.choice(CLASSES), _box(x, y, width, height), _uuid(rng)))
        if index % CROWDED_EVERY == 0:
            # A legitimate overlap: a second object of the same class beside the last one.
            _, label_class, near, _ = objects[-1]
            shift = rng.uniform(0.1, 0.5) * near.width
            beside = _box(near.x + shift, near.y, near.width, near.height)
            objects.append((asset_id, label_class, beside, _uuid(rng)))
    return objects


def _detect(
    noise: random.Random, objects: Sequence[_Object], asset_ids: Sequence[UUID], informative: bool
) -> list[SuspectPrediction]:
    """The simulated detector: it sees the clean objects, never the injected errors."""
    predictions: list[SuspectPrediction] = []

    def said(asset_id: UUID, label_class: str, box: BboxGeometry, confidence: float) -> None:
        predictions.append(
            SuspectPrediction(
                model=MODEL,
                id=_uuid(noise),
                unit_id=asset_id,
                label_class=label_class,
                bbox=box,
                confidence=confidence,
            )
        )

    for asset_id, label_class, box, _ in objects:
        if not informative:
            said(
                asset_id,
                noise.choice(CLASSES),
                _box(noise.uniform(0, 560), noise.uniform(0, 400), 80, 80),
                noise.uniform(0.5, 0.99),
            )
            continue
        if noise.random() < MISS_RATE:
            continue
        predicted, confidence = label_class, noise.triangular(0.55, 0.99, 0.9)
        if noise.random() < CONFUSION_RATE:
            predicted = noise.choice([one for one in CLASSES if one != label_class])
            confidence = noise.uniform(0.5, 0.75)
        jittered = _box(
            box.x + noise.gauss(0, POSITION_NOISE * box.width),
            box.y + noise.gauss(0, POSITION_NOISE * box.height),
            box.width * math.exp(noise.gauss(0, SIZE_NOISE)),
            box.height * math.exp(noise.gauss(0, SIZE_NOISE)),
        )
        said(asset_id, predicted, jittered, confidence)
    for asset_id in asset_ids:
        if noise.random() < BACKGROUND_RATE:
            box = _box(noise.uniform(0, 600), noise.uniform(0, 440), 30, 30)
            said(asset_id, noise.choice(CLASSES), box, noise.uniform(0.3, 0.7))
    return predictions


def _moved(rng: random.Random, box: BboxGeometry) -> BboxGeometry:
    if rng.random() < 0.5:
        shift = rng.choice((-1, 1)) * rng.uniform(0.25, 0.5) * box.width
        return _box(box.x + shift, box.y, box.width, box.height)
    scale = rng.uniform(1.4, 1.9)
    return _box(
        box.x - (scale - 1) * box.width / 2,
        box.y - (scale - 1) * box.height / 2,
        box.width * scale,
        box.height * scale,
    )


def synthesize(asset_ids: Sequence[UUID], *, informative: bool = True) -> Synthetic:
    """The fixed fixture over ``asset_ids``; ``informative=False`` swaps in a detector with no
    signal and leaves every label as it was."""
    rng = random.Random(SEED)
    objects = _objects(rng, asset_ids)
    made = Synthetic(labels={asset_id: [] for asset_id in asset_ids})
    made.predictions = _detect(random.Random(SEED + 2), objects, asset_ids, informative)
    made.injected = {kind: set() for kind in SuspectKind}
    chosen = rng.sample(range(len(objects)), 3 * INJECTED_PER_KIND)
    flips = set(chosen[:INJECTED_PER_KIND])
    moves = set(chosen[INJECTED_PER_KIND : 2 * INJECTED_PER_KIND])
    copies = set(chosen[2 * INJECTED_PER_KIND :])
    for index, (asset_id, label_class, box, label_id) in enumerate(objects):
        if index in flips:
            label_class = rng.choice([one for one in CLASSES if one != label_class])
            made.injected[SuspectKind.CLASS].add(label_id)
        elif index in moves:
            box = _moved(rng, box)
            made.injected[SuspectKind.GEOMETRY].add(label_id)
        elif index in copies:
            near = _box(
                box.x + rng.uniform(-0.05, 0.05) * box.width,
                box.y + rng.uniform(-0.05, 0.05) * box.height,
                box.width,
                box.height,
            )
            copy = _label(asset_id, _uuid(rng), label_class, near)
            made.labels[asset_id].append(copy)
            made.injected[SuspectKind.DUPLICATE].add(copy.id)
            made.copied.add(label_id)
        made.labels[asset_id].append(_label(asset_id, label_id, label_class, box))
    return made


def findings_of(made: Synthetic, thresholds: SuspicionThresholds) -> list[SuspectFinding]:
    """Every finding, gathered as ``QualityService.assess_suspect_annotations`` gathers them."""
    found: list[SuspectFinding] = []
    for asset_id, labels in made.labels.items():
        found.extend(duplicate_suspects(asset_id, labels, thresholds))
    grouped: dict[UUID, list[SuspectPrediction]] = {}
    for one in made.predictions:
        grouped.setdefault(one.unit_id, []).append(one)
    for unit_id, batch in sorted(grouped.items()):
        found.extend(
            model_suspects(
                model=MODEL,
                unit_id=unit_id,
                asset_id=unit_id,
                labels=made.labels[unit_id],
                predictions=sorted(batch, key=lambda one: one.id),
                thresholds=thresholds,
            )
        )
    return found


@dataclass(frozen=True)
class KindResult:
    flagged_injected: int
    flagged_controls: int
    precision_at_k: float
    curve: PrCurve
    injected_scores: tuple[float, ...]
    control_scores: tuple[float, ...]

    @property
    def outscore_rate(self) -> float:
        return outscore_rate(self.injected_scores, self.control_scores)

    def numbers(self) -> tuple[int, int, float, float, float]:
        return (
            self.flagged_injected,
            self.flagged_controls,
            round(self.precision_at_k, 4),
            round(self.curve.average_precision, 4),
            round(self.outscore_rate, 4),
        )


def evaluate(made: Synthetic, thresholds: SuspicionThresholds) -> Mapping[SuspectKind, KindResult]:
    """Each kind ranked on its own: its injected labels against the clean controls.

    A label's score for a kind is its highest finding of that kind, 0 without one; a duplicate
    credits both labels of its pair. Ties rank by label id. K is the number of injected errors.
    """
    findings = findings_of(made, thresholds)
    clean = made.clean()
    results: dict[SuspectKind, KindResult] = {}
    for kind in SuspectKind:
        scores: dict[UUID, float] = {}
        for one in findings:
            if one.kind is not kind:
                continue
            named = [one.annotation_id]
            if kind is SuspectKind.DUPLICATE:
                named.append(one.related_id)
            for label_id in named:
                scores[label_id] = max(scores.get(label_id, 0.0), one.score)
        positives = made.injected[kind]
        ranked = sorted(
            (label_id for label_id in positives | clean if label_id in scores),
            key=lambda label_id: (-scores[label_id], label_id),
        )
        relevant = [label_id in positives for label_id in ranked]
        results[kind] = KindResult(
            flagged_injected=sum(relevant),
            flagged_controls=len(ranked) - sum(relevant),
            precision_at_k=precision_at_k(relevant, len(positives)),
            curve=pr_curve([(scores[one], one in positives) for one in ranked], len(positives)),
            injected_scores=tuple(sorted(scores.get(one, 0.0) for one in positives)),
            control_scores=tuple(sorted(scores.get(one, 0.0) for one in clean)),
        )
    return results


def _asset_ids() -> list[UUID]:
    rng = random.Random(SEED + 1)
    return [_uuid(rng) for _ in range(ASSETS)]


#: Flagged injected errors, flagged clean controls, precision at K, average precision and the
#: outscore rate under the default thresholds; ``docs/content/quality.md`` records the same.
MEASURED: Final[Mapping[SuspectKind, tuple[int, int, float, float, float]]] = {
    SuspectKind.CLASS: (10, 9, 0.8333, 0.8194, 0.9123),
    SuspectKind.GEOMETRY: (11, 2, 0.9167, 0.9167, 0.9579),
    SuspectKind.DUPLICATE: (12, 3, 0.75, 0.8856, 0.9941),
}
#: What every kind must reach on this fixture, each below what it measures.
LEAST_PRECISION_AT_K: Final = 0.7
LEAST_AVERAGE_PRECISION: Final = 0.75
LEAST_OUTSCORE_RATE: Final = 0.9


@pytest.fixture(scope="module")
def measured() -> Mapping[SuspectKind, KindResult]:
    return evaluate(synthesize(_asset_ids()), SuspicionThresholds())


def test_precision_at_k_counts_slots_past_the_end_as_misses() -> None:
    assert precision_at_k([True, False, True], 2) == 0.5
    assert precision_at_k([True, True], 4) == 0.5


def test_the_pr_curve_retrieves_ties_together_and_steps_average_precision() -> None:
    curve = pr_curve([(0.9, True), (0.8, False), (0.8, True), (0.5, False)], positives=3)
    assert curve.points == ((0.9, 1.0, 1 / 3), (0.8, 2 / 3, 2 / 3), (0.5, 0.5, 2 / 3))
    assert curve.average_precision == pytest.approx(1 / 3 + 1 / 3 * 2 / 3)


def test_the_fixture_is_fixed() -> None:
    made = synthesize(_asset_ids())
    assert made == synthesize(_asset_ids())
    assert {kind: len(ids) for kind, ids in made.injected.items()} == dict.fromkeys(
        SuspectKind, INJECTED_PER_KIND
    )
    labels = sum(len(one) for one in made.labels.values())
    assert (labels, len(made.clean()), len(made.predictions)) == (260, 212, 265)


@pytest.mark.parametrize("kind", list(SuspectKind))
def test_injected_errors_rank_above_clean_controls(
    measured: Mapping[SuspectKind, KindResult], kind: SuspectKind
) -> None:
    result = measured[kind]
    assert result.numbers() == MEASURED[kind]
    assert result.precision_at_k >= LEAST_PRECISION_AT_K
    assert result.curve.average_precision >= LEAST_AVERAGE_PRECISION
    assert result.outscore_rate >= LEAST_OUTSCORE_RATE
    median_control = statistics.median(result.control_scores)
    assert all(one > median_control for one in result.injected_scores if one > 0.0)


def test_a_detector_without_signal_finds_no_class_or_geometry_error() -> None:
    blind = evaluate(synthesize(_asset_ids(), informative=False), SuspicionThresholds())
    for kind in (SuspectKind.CLASS, SuspectKind.GEOMETRY):
        assert blind[kind].precision_at_k < LEAST_PRECISION_AT_K
        assert blind[kind].curve.average_precision < LEAST_AVERAGE_PRECISION
        assert blind[kind].outscore_rate < LEAST_OUTSCORE_RATE
    # Duplicates need no model, so they are measured the same either way.
    assert blind[SuspectKind.DUPLICATE].numbers() == MEASURED[SuspectKind.DUPLICATE]


def _frame(seed: int) -> bytes:
    buffer = BytesIO()
    color = (seed * 3 % 256, seed * 7 % 256, seed * 11 % 256)
    Image.new("RGB", CANVAS, color).save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


@pytest.fixture
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws")
    yield made
    made.close()


def test_the_service_ranks_the_fixture_as_the_evaluation_does(
    workspace: WorkspaceService,
) -> None:
    projects = ProjectService(workspace)
    project = projects.create("evaluation")
    dataset_id = projects.get_dataset(project.id).id
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in CLASSES]
    )
    imports = VideoImportService(workspace)
    session = imports.start(
        project.id,
        display_name=f"clip-{uuid4()}.webm",
        metadata=VideoMetadata(
            width=CANVAS[0], height=CANVAS[1], fps=1.0, duration_seconds=ASSETS, codec="vp9"
        ),
        extraction_fps=1.0,
        materializer="mediabunny/1.56.1",
        batch_name="evaluation",
    )
    imports.append_frames(
        session.id,
        [
            IncomingFrame(
                ordinal=ordinal,
                requested_timestamp=float(ordinal),
                source_timestamp=None,
                width=CANVAS[0],
                height=CANVAS[1],
                content=BytesIO(_frame(ordinal)),
            )
            for ordinal in range(ASSETS)
        ],
    )
    imports.commit(session.id)
    source_id = imports.get(session.id).source_id
    occurrences = sorted(
        SourceService(workspace).occurrences(source_id), key=lambda one: one.position
    )
    asset_ids = [one.asset_id for one in occurrences]
    assert len(set(asset_ids)) == ASSETS
    made = synthesize(asset_ids)
    with workspace.unit_of_work() as uow:
        for asset_id, labels in made.labels.items():
            uow.dataset_members.add(DatasetMember(dataset_id=dataset_id, asset_id=asset_id))
            for label in labels:
                uow.annotations.add(label)

    thresholds = SuspicionThresholds()
    report = QualityService(workspace).assess_suspect_annotations(
        dataset_id, SuspectPredictions(predictions=tuple(made.predictions)), thresholds
    )
    expected = assemble_suspects(
        subject_id=str(dataset_id),
        annotations=sum(len(labels) for labels in made.labels.values()),
        unreviewed=0,
        unmeasured=0,
        models=[MODEL],
        predictions=len(made.predictions),
        thresholds=thresholds,
        findings=findings_of(made, thresholds),
    )
    assert report == expected
    measured = evaluate(made, thresholds)
    assert {kind: one.numbers() for kind, one in measured.items()} == MEASURED
