"""The missing-annotation evaluation protocol: held-out omissions against a simulated detector.

A seeded synthetic fixture of clean boxes, some in crowds, has known labels held out, and a
simulated detector of fixed noise predicts every clean object, held out or not. The `missing`
suggestions are ranked by score and matched to the held-out objects, and scored with precision,
recall, precision at K and average precision. The numbers measure this fixture only; no real
model or dataset is involved. The table in
``docs/content/quality.md#measured-on-held-out-omissions`` is rendered here and must appear
there verbatim.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.kernel.test_suspect_annotation_evaluation import pr_curve, precision_at_k

from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    AssetReview,
    BboxGeometry,
    DatasetMember,
    GeometryType,
    IncomingFrame,
    LabelClass,
    MissingEvidence,
    MissingKind,
    MissingRegion,
    MissingSuggestion,
    MissingThresholds,
    SuspectPrediction,
    VideoMetadata,
)
from visionset.kernel.domain.missing_annotations import (
    UnitSuggestions,
    assemble_missing,
    unit_suggestions,
)
from visionset.kernel.domain.tracking import box_iou
from visionset.kernel.services import (
    BatchService,
    JobService,
    ProjectService,
    QualityService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

SEED: Final = 1780
CANVAS: Final = (640, 480)
CELL: Final = 160
CLASSES: Final = ("car", "person", "van")
MODEL: Final = "synthetic/detector@fixed-noise"
LABELED: Final = 80
EMPTY: Final = 10
CROWDED_EVERY: Final = 4
CROWD: Final = 3
POSTER_EVERY: Final = 10
HELD_OUT_CROWDED: Final = 8
HELD_OUT_ISOLATED: Final = 16
HIT_IOU: Final = 0.5
DOC: Final = Path(__file__).resolve().parents[2] / "docs" / "content" / "quality.md"

MISS_RATE: Final = 0.05
CONFUSION_RATE: Final = 0.04
DOUBLE_RATE: Final = 0.1
BACKGROUND_RATE: Final = 0.3
POSITION_NOISE: Final = 0.04
SIZE_NOISE: Final = 0.05


@dataclass(frozen=True)
class _Object:
    asset_id: UUID
    label_class: str
    box: BboxGeometry
    id: UUID
    crowded: bool


@dataclass
class Synthetic:
    """Labels after holding out, the detector's predictions, and what was held out."""

    labels: dict[UUID, list[Annotation]]
    reviews: dict[UUID, AssetReview]
    predictions: list[SuspectPrediction] = field(default_factory=list)
    ignored: list[MissingRegion] = field(default_factory=list)
    held_out: list[_Object] = field(default_factory=list)


def _uuid(rng: random.Random) -> UUID:
    return UUID(int=rng.getrandbits(128), version=4)


def _box(x: float, y: float, width: float, height: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=max(width, 1.0), height=max(height, 1.0))


def _cells() -> list[tuple[int, int]]:
    return [(cx, cy) for cx in range(0, CANVAS[0], CELL) for cy in range(0, CANVAS[1], CELL)]


def _objects(
    rng: random.Random, asset_ids: Sequence[UUID]
) -> tuple[list[_Object], dict[UUID, tuple[int, int]]]:
    """Two to four objects per asset, one per grid cell; every fourth asset also a crowd of
    three same-class objects side by side, and every tenth a free cell for a poster."""
    objects: list[_Object] = []
    free: dict[UUID, tuple[int, int]] = {}
    for index, asset_id in enumerate(asset_ids):
        cells = rng.sample(_cells(), 6)
        for cx, cy in cells[: rng.randint(2, 4)]:
            width, height = rng.uniform(40, 120), rng.uniform(40, 120)
            x = cx + rng.uniform(5, CELL - width - 5)
            y = cy + rng.uniform(5, CELL - height - 5)
            box = _box(x, y, width, height)
            objects.append(_Object(asset_id, rng.choice(CLASSES), box, _uuid(rng), False))
        if index % CROWDED_EVERY == 0:
            cx, cy = cells[4]
            label_class = rng.choice(CLASSES)
            width, height = rng.uniform(35, 45), rng.uniform(60, 100)
            x, y = cx + 5, cy + rng.uniform(5, CELL - height - 5)
            for _ in range(CROWD):
                box = _box(x, y, width, height)
                objects.append(_Object(asset_id, label_class, box, _uuid(rng), True))
                x += rng.uniform(0.3, 0.55) * width
        if index % POSTER_EVERY == 0:
            free[asset_id] = cells[5]
    return objects, free


def _detect(
    noise: random.Random,
    objects: Sequence[_Object],
    asset_ids: Sequence[UUID],
    posters: dict[UUID, tuple[int, int]],
    informative: bool,
) -> list[SuspectPrediction]:
    """The simulated detector: it sees every clean object, labeled or held out."""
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

    def jitter(box: BboxGeometry) -> BboxGeometry:
        return _box(
            box.x + noise.gauss(0, POSITION_NOISE * box.width),
            box.y + noise.gauss(0, POSITION_NOISE * box.height),
            box.width * math.exp(noise.gauss(0, SIZE_NOISE)),
            box.height * math.exp(noise.gauss(0, SIZE_NOISE)),
        )

    for one in objects:
        if not informative:
            box = _box(noise.uniform(0, 560), noise.uniform(0, 400), 80, 80)
            said(one.asset_id, noise.choice(CLASSES), box, noise.uniform(0.5, 0.99))
            continue
        if noise.random() < MISS_RATE:
            continue
        predicted, confidence = one.label_class, noise.triangular(0.55, 0.99, 0.9)
        if noise.random() < CONFUSION_RATE:
            predicted = noise.choice([other for other in CLASSES if other != one.label_class])
            confidence = noise.uniform(0.5, 0.75)
        said(one.asset_id, predicted, jitter(one.box), confidence)
        if noise.random() < DOUBLE_RATE:
            said(one.asset_id, predicted, jitter(one.box), confidence * 0.8)
    for asset_id in asset_ids:
        if noise.random() < BACKGROUND_RATE:
            box = _box(noise.uniform(0, 600), noise.uniform(0, 440), 30, 30)
            said(asset_id, noise.choice(CLASSES), box, noise.uniform(0.3, 0.7))
    for asset_id, (cx, cy) in posters.items():
        said(asset_id, "person", _box(cx + 30, cy + 20, 60, 110), noise.uniform(0.6, 0.9))
    return predictions


def _hold_out(rng: random.Random, objects: Sequence[_Object]) -> list[_Object]:
    """Objects whose labels are removed; every labeled asset keeps at least one label."""
    left = {one.asset_id: 0 for one in objects}
    for one in objects:
        left[one.asset_id] += 1
    chosen: list[_Object] = []
    for crowded, wanted in ((True, HELD_OUT_CROWDED), (False, HELD_OUT_ISOLATED)):
        pool = [one for one in objects if one.crowded is crowded]
        rng.shuffle(pool)
        taken = 0
        for one in pool:
            if taken == wanted:
                break
            if left[one.asset_id] > 1:
                left[one.asset_id] -= 1
                chosen.append(one)
                taken += 1
    return chosen


def synthesize(
    labeled: Sequence[UUID], empty: Sequence[UUID], *, informative: bool = True
) -> Synthetic:
    """The fixed fixture; ``informative=False`` swaps in a detector with no signal."""
    rng = random.Random(SEED)
    objects, posters = _objects(rng, labeled)
    held_out = _hold_out(rng, objects)
    gone = {one.id for one in held_out}
    made = Synthetic(
        labels={asset_id: [] for asset_id in (*labeled, *empty)},
        reviews={
            **dict.fromkeys(labeled, AssetReview.LABELED),
            **dict.fromkeys(empty, AssetReview.REVIEWED_EMPTY),
        },
        held_out=held_out,
    )
    for one in objects:
        if one.id not in gone:
            made.labels[one.asset_id].append(
                Annotation(
                    id=one.id,
                    asset_id=one.asset_id,
                    label_class=one.label_class,
                    schema_version=1,
                    geometry=one.box,
                    provenance="human",
                )
            )
    made.predictions = _detect(
        random.Random(SEED + 2), objects, [*labeled, *empty], posters, informative
    )
    made.ignored = [
        MissingRegion(unit_id=asset_id, bbox=_box(cx, cy, CELL, CELL))
        for asset_id, (cx, cy) in posters.items()
    ]
    return made


def outcomes_of(made: Synthetic, thresholds: MissingThresholds) -> list[UnitSuggestions]:
    """Every unit's outcome, gathered as ``QualityService.assess_missing_annotations`` does."""
    grouped: dict[UUID, list[SuspectPrediction]] = {}
    for one in made.predictions:
        grouped.setdefault(one.unit_id, []).append(one)
    ignored: dict[UUID, list[MissingRegion]] = {}
    for region in made.ignored:
        ignored.setdefault(region.unit_id, []).append(region)
    return [
        unit_suggestions(
            model=MODEL,
            unit_id=unit_id,
            asset_id=unit_id,
            review=made.reviews[unit_id],
            frame=CANVAS,
            labels=made.labels[unit_id],
            predictions=sorted(batch, key=lambda one: one.id),
            negatives=[],
            ignored=ignored.get(unit_id, []),
            thresholds=thresholds,
        )
        for unit_id, batch in sorted(grouped.items())
    ]


@dataclass(frozen=True)
class Result:
    suggested: int
    hits: int
    held_out: int
    crowded_hits: int
    negative: int
    suppressed: int
    ignored: int
    ranked: tuple[bool, ...]
    scores: tuple[float, ...]

    @property
    def precision(self) -> float:
        return self.hits / self.suggested if self.suggested else 0.0

    @property
    def recall(self) -> float:
        return self.hits / self.held_out

    def numbers(self) -> tuple[int, int, int, float, float, float, float]:
        curve = pr_curve(list(zip(self.scores, self.ranked, strict=True)), self.held_out)
        return (
            self.suggested,
            self.hits,
            self.crowded_hits,
            round(self.precision, 4),
            round(self.recall, 4),
            round(precision_at_k(self.ranked, self.held_out), 4),
            round(curve.average_precision, 4),
        )


def _hits(
    suggestions: Sequence[MissingSuggestion], held_out: Sequence[_Object]
) -> dict[UUID, _Object]:
    """Each suggestion's held-out object: same class, IoU at least HIT_IOU, greedy by IoU."""
    pairs = sorted(
        (
            (box_iou(one.bbox, gone.box), one.prediction_id, gone.id, gone)
            for one in suggestions
            for gone in held_out
            if one.asset_id == gone.asset_id and one.label_class == gone.label_class
        ),
        key=lambda pair: (-pair[0], pair[1], pair[2]),
    )
    found: dict[UUID, _Object] = {}
    taken: set[UUID] = set()
    for iou, prediction_id, gone_id, gone in pairs:
        if iou < HIT_IOU or prediction_id in found or gone_id in taken:
            continue
        found[prediction_id] = gone
        taken.add(gone_id)
    return found


def evaluate(made: Synthetic, thresholds: MissingThresholds) -> Result:
    """Rank every `missing` suggestion by score and count those that find a held-out object."""
    outcomes = outcomes_of(made, thresholds)
    suggestions = [one for unit in outcomes for one in unit.suggestions]
    missing = sorted(
        (one for one in suggestions if one.kind is MissingKind.MISSING),
        key=lambda one: (-one.score, one.prediction_id),
    )
    hits = _hits(missing, made.held_out)
    return Result(
        suggested=len(missing),
        hits=len(hits),
        held_out=len(made.held_out),
        crowded_hits=sum(1 for one in hits.values() if one.crowded),
        negative=len(suggestions) - len(missing),
        suppressed=sum(unit.tally.suppressed for unit in outcomes),
        ignored=sum(unit.tally.ignored for unit in outcomes),
        ranked=tuple(one.prediction_id in hits for one in missing),
        scores=tuple(one.score for one in missing),
    )


def _asset_ids() -> tuple[list[UUID], list[UUID]]:
    rng = random.Random(SEED + 1)
    ids = [_uuid(rng) for _ in range(LABELED + EMPTY)]
    return ids[:LABELED], ids[LABELED:]


#: Suggested, hits, crowded hits, precision, recall, precision at K and average precision;
#: ``docs/content/quality.md`` records the same.
MEASURED: Final = {
    "default": (45, 24, 8, 0.5333, 1.0, 0.8333, 0.9017),
    "no suppression": (68, 24, 8, 0.3529, 1.0, 0.6667, 0.6442),
    "min_confidence 0.7": (20, 20, 7, 1.0, 0.8333, 0.8333, 0.8333),
}
SETTINGS: Final = {
    "default": MissingThresholds(),
    "no suppression": MissingThresholds(duplicate_iou=1.0),
    "min_confidence 0.7": MissingThresholds(min_confidence=0.7),
}
LABELS: Final = {
    "default": "defaults",
    "no suppression": "`duplicate_iou` 1.0 (no suppression)",
    "min_confidence 0.7": "`min_confidence` 0.7",
}
#: What the default settings must reach on this fixture, each below what they measure.
LEAST_PRECISION: Final = 0.5
LEAST_RECALL: Final = 0.8
LEAST_AVERAGE_PRECISION: Final = 0.75


def test_the_fixture_is_fixed() -> None:
    labeled, empty = _asset_ids()
    made = synthesize(labeled, empty)
    assert made == synthesize(labeled, empty)
    assert len(made.held_out) == HELD_OUT_CROWDED + HELD_OUT_ISOLATED
    assert sum(one.crowded for one in made.held_out) == HELD_OUT_CROWDED
    assert all(made.labels[asset_id] for asset_id in labeled)
    assert not any(made.labels[asset_id] for asset_id in empty)
    labels = sum(len(one) for one in made.labels.values())
    assert (labels, len(made.predictions), len(made.ignored)) == (284, 353, 8)


@pytest.mark.parametrize("name", list(SETTINGS))
def test_held_out_omissions_are_found(name: str) -> None:
    labeled, empty = _asset_ids()
    result = evaluate(synthesize(labeled, empty), SETTINGS[name])
    assert result.numbers() == MEASURED[name]


def test_the_documented_table_is_the_measured_one() -> None:
    page = DOC.read_text(encoding="utf-8")
    for name, numbers in MEASURED.items():
        suggested, hits, crowded, precision, recall, at_k, average = numbers
        row = (
            f"| {LABELS[name]} | {suggested} | {hits} of {HELD_OUT_CROWDED + HELD_OUT_ISOLATED} "
            f"| {crowded} of {HELD_OUT_CROWDED} | {precision} | {recall} | {at_k} | {average} |"
        )
        assert row in page


def test_the_default_settings_reach_the_floor() -> None:
    labeled, empty = _asset_ids()
    result = evaluate(synthesize(labeled, empty), MissingThresholds())
    curve = pr_curve(list(zip(result.scores, result.ranked, strict=True)), result.held_out)
    assert result.precision >= LEAST_PRECISION
    assert result.recall >= LEAST_RECALL
    assert curve.average_precision >= LEAST_AVERAGE_PRECISION
    assert result.crowded_hits >= HELD_OUT_CROWDED // 2


def test_suppression_raises_precision_and_costs_no_recall() -> None:
    labeled, empty = _asset_ids()
    made = synthesize(labeled, empty)
    kept, loose = evaluate(made, MissingThresholds()), evaluate(made, SETTINGS["no suppression"])
    assert kept.suppressed > 0
    assert kept.precision > loose.precision
    assert kept.hits == loose.hits


def test_reviewed_empty_frames_and_ignored_regions_never_yield_missing() -> None:
    labeled, empty = _asset_ids()
    made = synthesize(labeled, empty)
    outcomes = outcomes_of(made, MissingThresholds())
    missing = {
        one.asset_id
        for unit in outcomes
        for one in unit.suggestions
        if one.kind is MissingKind.MISSING
    }
    assert missing.isdisjoint(empty)
    result = evaluate(made, MissingThresholds())
    assert result.negative > 0
    assert result.ignored >= len(made.ignored)


def test_a_detector_without_signal_falls_below_the_floor() -> None:
    labeled, empty = _asset_ids()
    blind = evaluate(synthesize(labeled, empty, informative=False), MissingThresholds())
    assert blind.precision < LEAST_PRECISION
    assert blind.recall < LEAST_RECALL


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


def test_the_service_suggests_on_the_fixture_as_the_evaluation_does(
    workspace: WorkspaceService,
) -> None:
    projects = ProjectService(workspace)
    project = projects.create("evaluation")
    dataset_id = projects.get_dataset(project.id).id
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in CLASSES]
    )
    imports = VideoImportService(workspace)
    frames = LABELED + EMPTY
    session = imports.start(
        project.id,
        display_name=f"clip-{uuid4()}.webm",
        metadata=VideoMetadata(
            width=CANVAS[0], height=CANVAS[1], fps=1.0, duration_seconds=frames, codec="vp9"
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
            for ordinal in range(frames)
        ],
    )
    batch = imports.commit(session.id)
    source_id = imports.get(session.id).source_id
    occurrences = sorted(
        SourceService(workspace).occurrences(source_id), key=lambda one: one.position
    )
    asset_ids = [one.asset_id for one in occurrences]
    assert len(set(asset_ids)) == frames
    labeled, empty = asset_ids[:LABELED], asset_ids[LABELED:]
    made = synthesize(labeled, empty)
    batches = BatchService(workspace)
    batches.approve(batch.id, None)
    batches.start(batch.id)
    (job,) = batches.jobs(batch.id)
    jobs = JobService(workspace)
    jobs.start(job.id)
    for asset_id in empty:
        jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    with workspace.unit_of_work() as uow:
        for asset_id, labels in made.labels.items():
            uow.dataset_members.add(DatasetMember(dataset_id=dataset_id, asset_id=asset_id))
            for label in labels:
                uow.annotations.add(label)

    thresholds = MissingThresholds()
    evidence = MissingEvidence(predictions=tuple(made.predictions), ignored=tuple(made.ignored))
    report = QualityService(workspace).assess_missing_annotations(dataset_id, evidence, thresholds)
    expected = assemble_missing(
        subject_id=str(dataset_id),
        reviews=[made.reviews[asset_id] for asset_id in asset_ids],
        models=[MODEL],
        predictions=len(made.predictions),
        negatives=0,
        ignored_regions=len(made.ignored),
        thresholds=thresholds,
        units=outcomes_of(made, thresholds),
    )
    assert report == expected
    assert evaluate(made, thresholds).numbers() == MEASURED["default"]
