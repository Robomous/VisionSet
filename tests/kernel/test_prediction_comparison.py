"""Comparing unreviewed predictions with judged labels: matching, scores, what is never truth."""

from __future__ import annotations

import random
from collections.abc import Iterator, Sequence
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError

from visionset.kernel import AssetNotInJob, FrameOccurrenceNotFound, JobNotFound, SourceNotFound
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AssetProgress,
    BboxGeometry,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    LabelClass,
    PolygonGeometry,
    VideoMetadata,
)
from visionset.kernel.domain.prediction_comparison import (
    ComparedPrediction,
    GeometryMetric,
    MatchCriteria,
    PredictionComparison,
    PredictionSet,
    compare_unit,
    comparison_report,
    measurable,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProjectService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)
from visionset.kernel.services.prediction_comparison_service import PredictionComparisonService

BOX_IOU = MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=0.5)


def _id(n: int) -> UUID:
    return UUID(int=n)


def _truth(n: int, label_class: str, x: float, y: float, w: float, h: float) -> Annotation:
    return Annotation(
        id=_id(n),
        asset_id=_id(0),
        label_class=label_class,
        schema_version=1,
        geometry=BboxGeometry(x=x, y=y, width=w, height=h),
        provenance="human",
    )


def _guess(
    n: int,
    label_class: str,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    unit: UUID | None = None,
    confidence: float | None = 0.9,
) -> ComparedPrediction:
    return ComparedPrediction(
        id=_id(n),
        unit_id=_id(0) if unit is None else unit,
        label_class=label_class,
        geometry=BboxGeometry(x=x, y=y, width=w, height=h),
        confidence=confidence,
    )


def _compare(
    truths: Sequence[Annotation],
    guesses: Sequence[ComparedPrediction],
    criteria: MatchCriteria = BOX_IOU,
) -> PredictionComparison:
    unit = compare_unit(
        unit_id=_id(0),
        asset_id=_id(0),
        position=None,
        progress=AssetProgress.ANNOTATED,
        ground_truth=truths,
        predictions=guesses,
        criteria=criteria,
    )
    return comparison_report(
        job_id=_id(99), source_id=None, criteria=criteria, units=[unit], skipped=[]
    )


TRUTHS = [
    _truth(1, "car", 0, 0, 10, 10),
    _truth(2, "car", 20, 0, 10, 10),
    _truth(3, "van", 40, 0, 10, 10),
    _truth(4, "car", 60, 0, 10, 10),
]
GUESSES = [
    _guess(11, "car", 0, 0, 10, 10),
    _guess(12, "car", 21, 0, 10, 10),
    _guess(13, "car", 40, 0, 10, 10),
    _guess(14, "car", 100, 100, 5, 5),
]


# --- matching ------------------------------------------------------------------


def test_a_known_fixture_gives_matches_a_disagreement_a_false_positive_and_a_miss() -> None:
    report = _compare(TRUTHS, GUESSES)
    (unit,) = report.units

    assert [(m.annotation_id, m.prediction_id) for m in unit.matches] == [
        (_id(1), _id(11)),
        (_id(2), _id(12)),
    ]
    assert unit.matches[0].iou == 1.0
    assert unit.matches[1].iou == pytest.approx(90 / 110)
    ((disagreement),) = unit.class_disagreements
    assert (disagreement.annotation_id, disagreement.prediction_id) == (_id(3), _id(13))
    assert (disagreement.annotated_class, disagreement.predicted_class) == ("van", "car")
    assert [(one.id, one.label_class) for one in unit.false_positives] == [(_id(14), "car")]
    assert [(one.id, one.label_class) for one in unit.misses] == [(_id(4), "car")]

    totals = report.totals
    assert (totals.ground_truth, totals.predictions, totals.matches) == (4, 4, 2)
    assert (totals.false_positives, totals.misses) == (1, 1)
    assert (totals.precision, totals.recall, totals.f1) == (0.5, 0.5, 0.5)

    car, van = report.classes
    assert car.label_class == "car"
    assert (car.counts.ground_truth, car.counts.predictions) == (3, 4)
    assert car.counts.disagreements_as_prediction == 1
    assert (car.counts.precision, car.counts.recall) == (0.5, pytest.approx(2 / 3))
    assert van.label_class == "van"
    assert (van.counts.ground_truth, van.counts.predictions) == (1, 0)
    assert van.counts.disagreements_as_truth == 1
    assert (van.counts.precision, van.counts.recall, van.counts.f1) == (None, 0.0, None)


def test_input_order_never_changes_the_report() -> None:
    expected = _compare(TRUTHS, GUESSES).model_dump(mode="json")
    shuffler = random.Random(1781)
    for _ in range(20):
        truths, guesses = list(TRUTHS), list(GUESSES)
        shuffler.shuffle(truths)
        shuffler.shuffle(guesses)
        assert _compare(truths, guesses).model_dump(mode="json") == expected


def test_equal_overlaps_are_broken_by_the_lower_prediction_id() -> None:
    truth = [_truth(1, "car", 0, 0, 10, 10)]
    twins = [_guess(30, "car", 0, 0, 10, 10), _guess(20, "car", 0, 0, 10, 10)]
    for guesses in (twins, twins[::-1]):
        (unit,) = _compare(truth, guesses).units
        assert [m.prediction_id for m in unit.matches] == [_id(20)]
        assert [one.id for one in unit.false_positives] == [_id(30)]


def test_equal_overlaps_are_broken_by_the_lower_annotation_id_first() -> None:
    truths = [_truth(5, "car", 0, 0, 10, 10), _truth(4, "car", 0, 0, 10, 10)]
    for ordered in (truths, truths[::-1]):
        (unit,) = _compare(ordered, [_guess(20, "car", 0, 0, 10, 10)]).units
        assert [m.annotation_id for m in unit.matches] == [_id(4)]
        assert [one.id for one in unit.misses] == [_id(5)]


def test_an_overlap_equal_to_the_threshold_matches_and_one_just_below_does_not() -> None:
    truth = [_truth(1, "car", 0, 0, 2, 1)]
    guess = [_guess(11, "car", 0, 0, 1, 1)]
    (unit,) = _compare(truth, guess).units
    assert [m.iou for m in unit.matches] == [0.5]

    stricter = MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=0.5000001)
    report = _compare(truth, guess, stricter)
    assert report.units[0].matches == ()
    assert (report.totals.false_positives, report.totals.misses) == (1, 1)


def test_a_same_class_pair_is_preferred_to_a_closer_pair_of_another_class() -> None:
    truth = [_truth(1, "car", 0, 0, 10, 10)]
    guesses = [_guess(11, "car", 0, 0, 10, 16), _guess(12, "van", 0, 0, 10, 10)]
    (unit,) = _compare(truth, guesses).units
    assert [m.prediction_id for m in unit.matches] == [_id(11)]
    assert unit.class_disagreements == ()
    assert [(one.id, one.label_class) for one in unit.false_positives] == [(_id(12), "van")]


def test_a_class_disagreement_is_never_a_match() -> None:
    report = _compare([_truth(1, "van", 0, 0, 10, 10)], [_guess(11, "car", 0, 0, 10, 10)])
    assert report.totals.matches == 0
    assert report.totals.precision == 0.0
    assert report.totals.recall == 0.0
    assert report.totals.f1 == 0.0
    assert len(report.units[0].class_disagreements) == 1


def test_geometry_the_metric_cannot_measure_is_reported_apart_never_matched() -> None:
    triangle = PolygonGeometry(points=[(0.0, 0.0), (10.0, 0.0), (0.0, 10.0)])
    truth = _truth(1, "car", 0, 0, 10, 10).model_copy(update={"geometry": triangle})
    guess = _guess(11, "car", 0, 0, 10, 10).model_copy(update={"geometry": triangle})
    report = _compare([truth], [guess])
    (unit,) = report.units
    assert unit.unsupported_annotations == (_id(1),)
    assert unit.unsupported_predictions == (_id(11),)
    assert (unit.matches, unit.misses, unit.false_positives) == ((), (), ())
    assert (report.unsupported_annotations, report.unsupported_predictions) == (1, 1)
    assert report.totals.precision is None
    assert report.totals.recall is None


def test_a_polygon_that_crosses_itself_is_compared_by_the_area_it_covers() -> None:
    bow_tie = PolygonGeometry(points=[(10.0, 10.0), (50.0, 50.0), (50.0, 10.0), (10.0, 50.0)])
    truth = _truth(1, "car", 0, 0, 10, 10).model_copy(update={"geometry": bow_tie})
    guess = _guess(11, "car", 0, 0, 10, 10).model_copy(update={"geometry": bow_tie})
    criteria = MatchCriteria(metric=GeometryMetric.POLYGON_IOU, iou_threshold=1.0)
    (unit,) = _compare([truth], [guess], criteria).units
    assert [m.iou for m in unit.matches] == [1.0]
    assert (unit.unsupported_annotations, unit.unsupported_predictions) == ((), ())


def test_a_polygon_that_only_retraces_itself_is_unsupported() -> None:
    line = PolygonGeometry(points=[(0.0, 0.0), (9.0, 9.0), (4.0, 4.0), (6.0, 6.0)])
    assert not measurable(GeometryMetric.POLYGON_IOU, line)


def test_a_minimum_confidence_leaves_out_lower_and_unscored_predictions_but_keeps_equal() -> None:
    criteria = MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=0.5, min_confidence=0.5)
    guesses = [
        _guess(11, "car", 0, 0, 10, 10, confidence=0.5),
        _guess(12, "car", 50, 50, 5, 5, confidence=0.49),
        _guess(13, "car", 70, 70, 5, 5, confidence=None),
        _guess(14, "car", 0, 0, 1, 1, confidence=0.1).model_copy(
            update={"geometry": PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (0.0, 4.0)])}
        ),
    ]
    report = _compare([_truth(1, "car", 0, 0, 10, 10)], guesses, criteria)
    (unit,) = report.units
    assert [m.prediction_id for m in unit.matches] == [_id(11)]
    assert unit.below_confidence == (_id(12), _id(13), _id(14))
    assert unit.unsupported_predictions == ()
    assert unit.false_positives == ()
    assert (report.below_confidence, report.unsupported_predictions) == (3, 0)
    assert report.totals.predictions == 1


def test_a_prediction_matched_in_its_class_is_not_also_a_disagreement() -> None:
    truths = [_truth(1, "car", 0, 0, 10, 10), _truth(2, "van", 0, 0, 10, 10)]
    report = _compare(truths, [_guess(11, "car", 0, 0, 10, 10)])
    (unit,) = report.units
    assert [(m.annotation_id, m.prediction_id) for m in unit.matches] == [(_id(1), _id(11))]
    assert unit.class_disagreements == ()
    assert [(one.id, one.label_class) for one in unit.misses] == [(_id(2), "van")]
    assert (report.totals.ground_truth, report.totals.predictions) == (2, 1)


@pytest.mark.parametrize(
    "box",
    [
        (0.0, 0.0, 1e308, 1e308),
        (1e308, 0.0, 1e308, 1e-300),
        (0.0, 0.0, 1e-200, 1e-200),
    ],
)
def test_a_box_whose_iou_cannot_be_computed_finitely_is_unsupported(
    box: tuple[float, float, float, float],
) -> None:
    report = _compare([_truth(1, "car", *box)], [_guess(11, "car", *box)])
    (unit,) = report.units
    assert unit.unsupported_annotations == (_id(1),)
    assert unit.unsupported_predictions == (_id(11),)
    assert (unit.matches, unit.misses, unit.false_positives) == ((), (), ())
    assert report.totals.ground_truth == report.totals.predictions == 0


def test_a_large_but_summable_box_still_matches_itself() -> None:
    box = (0.0, 0.0, 1e150, 1e150)
    (unit,) = _compare([_truth(1, "car", *box)], [_guess(11, "car", *box)]).units
    assert [m.iou for m in unit.matches] == [1.0]


def test_an_empty_comparison_scores_nothing() -> None:
    report = comparison_report(
        job_id=_id(99), source_id=None, criteria=BOX_IOU, units=[], skipped=[]
    )
    assert report.classes == ()
    assert report.totals.ground_truth == report.totals.predictions == 0
    assert (report.totals.precision, report.totals.recall, report.totals.f1) == (None, None, None)


# --- invalid inputs ------------------------------------------------------------


@pytest.mark.parametrize(
    "fields",
    [
        {"metric": "box_iou", "iou_threshold": 0.0},
        {"metric": "box_iou", "iou_threshold": 1.01},
        {"metric": "box_iou", "iou_threshold": float("nan")},
        {"metric": "box_iou", "iou_threshold": 0.5, "min_confidence": 1.5},
        {"metric": "box_iou", "iou_threshold": 0.5, "min_confidence": -0.1},
        {"metric": "keypoint_oks", "iou_threshold": 0.5},
        {"iou_threshold": 0.5},
        {"metric": "box_iou"},
    ],
)
def test_criteria_out_of_range_or_left_implicit_are_refused(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        MatchCriteria.model_validate(fields)


def test_a_threshold_of_one_is_allowed() -> None:
    assert MatchCriteria(metric=GeometryMetric.BOX_IOU, iou_threshold=1.0).iou_threshold == 1.0


def test_two_predictions_with_one_id_are_refused() -> None:
    with pytest.raises(ValidationError, match="distinct"):
        PredictionSet(predictions=(_guess(11, "car", 0, 0, 1, 1), _guess(11, "car", 5, 5, 1, 1)))


def test_a_prediction_without_a_class_or_with_a_bad_confidence_is_refused() -> None:
    with pytest.raises(ValidationError):
        _guess(11, "", 0, 0, 1, 1)
    with pytest.raises(ValidationError):
        _guess(11, "car", 0, 0, 1, 1, confidence=1.2)


# --- the service ---------------------------------------------------------------

SIZE = (16, 12)
CAR = LabelClass(name="car", geometries=(GeometryType.BBOX, GeometryType.POLYGON))
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))


def _jpeg(seed: int) -> bytes:
    width, height = SIZE
    pixels = bytes(
        channel
        for y in range(height)
        for x in range(width)
        for channel in ((x * 7 + seed * 13) % 256, (y * 5 + seed * 29) % 256, (seed * 47) % 256)
    )
    buffer = BytesIO()
    Image.frombytes("RGB", SIZE, pixels).save(buffer, format="JPEG", quality=95)
    return buffer.getvalue()


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.batches = BatchService(self.workspace)
        self.jobs = JobService(self.workspace)
        self.annotations = AnnotationService(self.workspace)
        self.compare = PredictionComparisonService(self.workspace).compare
        self.imports = VideoImportService(self.workspace)
        self.projects = ProjectService(self.workspace)
        self.project = self.projects.create("clips")
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN])

    def clip(self, seeds: Sequence[int], project_id: UUID | None = None) -> tuple[UUID, UUID]:
        session = self.imports.start(
            project_id or self.project.id,
            display_name=f"clip-{uuid4()}.webm",
            metadata=VideoMetadata(
                width=SIZE[0],
                height=SIZE[1],
                fps=30.0,
                duration_seconds=float(len(seeds)),
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="mediabunny/1.56.1",
            batch_name=f"clip {uuid4()}",
        )
        self.imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=ordinal,
                    requested_timestamp=float(ordinal),
                    source_timestamp=None,
                    width=SIZE[0],
                    height=SIZE[1],
                    content=BytesIO(_jpeg(seed)),
                )
                for ordinal, seed in enumerate(seeds)
            ],
        )
        batch = self.imports.commit(session.id)
        return batch.id, self.imports.get(session.id).source_id

    def occurrences(self, source_id: UUID) -> list[FrameOccurrence]:
        return sorted(
            SourceService(self.workspace).occurrences(source_id), key=lambda one: one.position
        )

    def working(self, batch_id: UUID) -> AnnotationJob:
        self.batches.approve(batch_id, None)
        self.batches.start(batch_id)
        (job,) = self.batches.jobs(batch_id)
        self.jobs.start(job.id)
        return self.jobs.get(job.id)

    def label(
        self, job: AnnotationJob, asset_id: UUID, label_class: str = "car", *, model: bool = False
    ) -> Annotation:
        annotation = Annotation(
            asset_id=asset_id,
            label_class=label_class,
            schema_version=1,
            geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
            provenance="model" if model else "human",
            model_ref="acme/detector@abc123" if model else None,
            confidence=0.6 if model else None,
        )
        if model:
            return self.annotations.enter_unreviewed(job.id, [annotation])[0]
        return self.annotations.add(job.id, [annotation])[0]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _on(unit_id: UUID, n: int, label_class: str = "car") -> ComparedPrediction:
    return ComparedPrediction(
        id=_id(n),
        unit_id=unit_id,
        label_class=label_class,
        geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
        confidence=0.8,
    )


def test_an_unreviewed_label_is_never_ground_truth(world: World) -> None:
    batch_id, source_id = world.clip([0, 1, 2])
    judged, pre_labeled, untouched = (one.asset_id for one in world.occurrences(source_id))
    job = world.working(batch_id)
    world.label(job, judged)
    world.label(job, pre_labeled, model=True)
    assert world.jobs.get(job.id).progress[pre_labeled] is AssetProgress.PRE_LABELED

    predictions = PredictionSet(
        predictions=(_on(judged, 1), _on(pre_labeled, 2), _on(untouched, 3))
    )
    report = world.compare(job.id, predictions, BOX_IOU)

    assert [unit.asset_id for unit in report.units] == [judged]
    assert report.totals.ground_truth == 1
    assert report.totals.matches == 1
    assert report.totals.predictions == 1
    skipped = {one.asset_id: one for one in report.skipped}
    assert skipped[pre_labeled].progress is AssetProgress.PRE_LABELED
    assert (skipped[pre_labeled].annotations, skipped[pre_labeled].predictions) == (1, 1)
    assert skipped[untouched].progress is AssetProgress.UNANNOTATED
    assert (report.skipped_annotations, report.unscored_predictions) == (1, 2)


def test_a_model_label_a_person_confirmed_is_ground_truth(world: World) -> None:
    batch_id, source_id = world.clip([0])
    (occurrence,) = world.occurrences(source_id)
    job = world.working(batch_id)
    model_box = world.label(job, occurrence.asset_id, model=True)
    world.jobs.confirm_pre_labeled(job.id)

    report = world.compare(job.id, PredictionSet(), BOX_IOU)
    assert report.skipped == ()
    assert [one.id for one in report.units[0].misses] == [model_box.id]
    assert report.totals.recall == 0.0


def test_one_asset_at_two_occurrences_is_two_units(world: World) -> None:
    batch_id, source_id = world.clip([4, 4, 5])
    first, second, third = world.occurrences(source_id)
    assert first.asset_id == second.asset_id
    job = world.working(batch_id)
    truth = world.label(job, first.asset_id)

    report = world.compare(
        job.id, PredictionSet(predictions=(_on(first.id, 1),)), BOX_IOU, source_id=source_id
    )

    assert [(u.unit_id, u.position) for u in report.units] == [(first.id, 0), (second.id, 1)]
    assert [m.annotation_id for m in report.units[0].matches] == [truth.id]
    assert [one.id for one in report.units[1].misses] == [truth.id]
    assert [(one.unit_id, one.progress) for one in report.skipped] == [
        (third.id, AssetProgress.UNANNOTATED)
    ]
    assert (report.totals.ground_truth, report.totals.matches, report.totals.misses) == (2, 1, 1)


def test_a_comparison_writes_nothing(world: World) -> None:
    batch_id, source_id = world.clip([0, 1])
    judged, pre_labeled = (one.asset_id for one in world.occurrences(source_id))
    job = world.working(batch_id)
    world.label(job, judged)
    world.label(job, pre_labeled, model=True)

    def state() -> tuple[object, ...]:
        return (
            world.jobs.get(job.id).model_dump(),
            [a.model_dump() for a in world.annotations.for_asset(job.id, judged)],
            [a.model_dump() for a in world.annotations.for_asset(job.id, pre_labeled)],
        )

    before = state()
    world.compare(
        job.id,
        PredictionSet(predictions=(_on(judged, 1, "van"), _on(pre_labeled, 2))),
        BOX_IOU,
    )
    assert state() == before


def test_an_empty_job_scope_reports_nothing_scored(world: World) -> None:
    batch_id, _ = world.clip([0, 1])
    job = world.working(batch_id)
    report = world.compare(job.id, PredictionSet(), BOX_IOU)
    assert report.units == ()
    assert [one.progress for one in report.skipped] == [AssetProgress.UNANNOTATED] * 2
    assert report.totals.precision is None
    assert report.totals.recall is None


def test_unknown_targets_are_refused(world: World) -> None:
    batch_id, source_id = world.clip([0])
    job = world.working(batch_id)
    stranger = PredictionSet(predictions=(_on(uuid4(), 1),))

    with pytest.raises(JobNotFound):
        world.compare(uuid4(), PredictionSet(), BOX_IOU)
    with pytest.raises(AssetNotInJob):
        world.compare(job.id, stranger, BOX_IOU)
    with pytest.raises(FrameOccurrenceNotFound):
        world.compare(job.id, stranger, BOX_IOU, source_id=source_id)
    with pytest.raises(SourceNotFound):
        world.compare(job.id, PredictionSet(), BOX_IOU, source_id=uuid4())


def test_a_source_of_another_project_is_refused(world: World) -> None:
    batch_id, _ = world.clip([0])
    job = world.working(batch_id)
    other = world.projects.create("elsewhere")
    SchemaService(world.workspace).create_version(other.id, [CAR])
    _, foreign_source = world.clip([1], other.id)
    with pytest.raises(SourceNotFound):
        world.compare(job.id, PredictionSet(), BOX_IOU, source_id=foreign_source)


def test_settled_progress_decides_ground_truth(world: World) -> None:
    batch_id, source_id = world.clip([0, 1, 2])
    skipped, pending, accepted = (one.asset_id for one in world.occurrences(source_id))
    job = world.working(batch_id)
    for asset_id in (skipped, pending, accepted):
        world.label(job, asset_id)
    world.jobs.mark(job.id, skipped, AssetProgress.SKIPPED)
    world.jobs.mark(job.id, pending, AssetProgress.REVIEW_PENDING)
    world.jobs.mark(job.id, accepted, AssetProgress.REVIEW_PENDING)
    world.jobs.mark(job.id, accepted, AssetProgress.ACCEPTED)

    report = world.compare(job.id, PredictionSet(), BOX_IOU)

    assert {(u.asset_id, u.progress) for u in report.units} == {
        (pending, AssetProgress.REVIEW_PENDING),
        (accepted, AssetProgress.ACCEPTED),
    }
    assert [(one.asset_id, one.progress, one.annotations) for one in report.skipped] == [
        (skipped, AssetProgress.SKIPPED, 1)
    ]
    assert (report.totals.ground_truth, report.skipped_annotations) == (2, 1)


def test_an_occurrence_outside_the_job_is_skipped_without_progress(world: World) -> None:
    batch_id, _ = world.clip([0])
    job = world.working(batch_id)
    _, other_source = world.clip([7])
    (occurrence,) = world.occurrences(other_source)

    report = world.compare(
        job.id, PredictionSet(predictions=(_on(occurrence.id, 1),)), BOX_IOU, source_id=other_source
    )

    assert report.units == ()
    assert [(one.unit_id, one.progress, one.predictions) for one in report.skipped] == [
        (occurrence.id, None, 1)
    ]
    assert report.unscored_predictions == 1
