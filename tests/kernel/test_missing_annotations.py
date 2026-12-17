"""Missing-annotation suggestions: the per-unit rule, the ranked report, and the service read."""

from __future__ import annotations

import math
import random
from collections.abc import Iterator, Sequence
from io import BytesIO
from itertools import product
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from PIL import Image
from pydantic import ValidationError

from visionset.kernel import AssetNotInDataset, DatasetNotFound, InvalidMissingThresholds
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    MAX_MISSING_REGIONS,
    Annotation,
    AssetProgress,
    AssetReview,
    BboxGeometry,
    DatasetMember,
    FrameOccurrence,
    GeometryType,
    IncomingFrame,
    LabelClass,
    MissingAnnotationReport,
    MissingEvidence,
    MissingKind,
    MissingRegion,
    MissingTally,
    MissingThresholds,
    SuspectPrediction,
    VideoMetadata,
)
from visionset.kernel.domain.missing_annotations import (
    UnitSuggestions,
    assemble_missing,
    unit_suggestions,
)
from visionset.kernel.error_codes import ERROR_CODES
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    ProjectService,
    QualityService,
    SchemaService,
    SourceService,
    VideoImportService,
    WorkspaceService,
)

SIZE = (64, 48)
MODEL = "acme/detector@abc123"
UNIT = UUID(int=500)


def _box(x: float, y: float = 4.0, w: float = 20.0, h: float = 20.0) -> BboxGeometry:
    return BboxGeometry(x=x, y=y, width=w, height=h)


def _label(label_class: str, box: BboxGeometry, asset_id: UUID = UNIT) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=box,
        provenance="human",
    )


def _said(
    unit_id: UUID,
    label_class: str,
    bbox: BboxGeometry,
    *,
    confidence: float | None = 0.9,
    model: str = MODEL,
    n: int | None = None,
) -> SuspectPrediction:
    return SuspectPrediction(
        model=model,
        id=uuid4() if n is None else UUID(int=n),
        unit_id=unit_id,
        label_class=label_class,
        bbox=bbox,
        confidence=confidence,
    )


def _unit(
    labels: Sequence[Annotation],
    predictions: Sequence[SuspectPrediction],
    *,
    review: AssetReview = AssetReview.LABELED,
    frame: tuple[int, int] | None = None,
    negatives: Sequence[MissingRegion] = (),
    ignored: Sequence[MissingRegion] = (),
    thresholds: MissingThresholds | None = None,
) -> UnitSuggestions:
    return unit_suggestions(
        model=MODEL,
        unit_id=UNIT,
        asset_id=UNIT,
        review=review,
        frame=frame,
        labels=labels,
        predictions=predictions,
        negatives=negatives,
        ignored=ignored,
        thresholds=thresholds or MissingThresholds(),
    )


def _accounted(outcome: UnitSuggestions) -> int:
    return sum(outcome.tally.model_dump().values()) + len(outcome.suggestions)


# --- the per-unit rule ---------------------------------------------------------------


def test_an_unmatched_prediction_on_a_judged_asset_is_suggested_and_nothing_else_is() -> None:
    covered, missed = _said(UNIT, "car", _box(10), n=1), _said(UNIT, "car", _box(40), n=2)
    outcome = _unit([_label("car", _box(11))], [covered, missed])
    (one,) = outcome.suggestions
    assert (one.kind, one.prediction_id, one.score, one.overlap) == (
        MissingKind.MISSING,
        missed.id,
        0.9,
        0.0,
    )
    assert (one.model, one.asset_id, one.unit_id, one.bbox) == (MODEL, UNIT, UNIT, missed.bbox)
    assert one.reason.endswith("A suggestion, not a confirmed omission.")
    assert outcome.tally == MissingTally(matched=1)


def test_a_prediction_over_a_label_of_another_class_is_a_mismatch_not_a_suggestion() -> None:
    outcome = _unit([_label("car", _box(10))], [_said(UNIT, "van", _box(10))])
    assert outcome.suggestions == ()
    assert outcome.tally == MissingTally(class_mismatch=1)


def test_a_mismatched_neighbour_does_not_hide_a_missing_object_of_another_class() -> None:
    # A person beside a labeled bicycle: the bicycle's own prediction takes the label first.
    bicycle = _label("bicycle", _box(10, w=24))
    outcome = _unit(
        [bicycle],
        [_said(UNIT, "bicycle", _box(10, w=24), n=1), _said(UNIT, "person", _box(16), n=2)],
    )
    assert [one.prediction_id for one in outcome.suggestions] == [UUID(int=2)]
    assert outcome.suggestions[0].overlap == round(360 / 520, 4)
    assert outcome.tally == MissingTally(matched=1)


def test_in_a_crowd_an_omitted_object_is_found_beside_its_labeled_neighbours() -> None:
    # Five same-class objects 6 px apart: neighbours overlap at IoU 0.54, above match_iou.
    boxes = [_box(4 + 6 * k) for k in range(5)]
    labels = [_label("person", box) for k, box in enumerate(boxes) if k != 2]
    predictions = [_said(UNIT, "person", box, n=k + 1) for k, box in enumerate(boxes)]
    outcome = _unit(labels, predictions)
    assert [one.prediction_id for one in outcome.suggestions] == [UUID(int=3)]
    assert outcome.tally == MissingTally(matched=4)


def test_same_class_duplicates_are_suppressed_and_other_classes_are_not() -> None:
    kept = _said(UNIT, "car", _box(40), confidence=0.9, n=1)
    twin = _said(UNIT, "car", _box(41), confidence=0.8, n=2)
    other = _said(UNIT, "van", _box(41), confidence=0.7, n=3)
    outcome = _unit([_label("car", _box(0, w=8))], [twin, other, kept])
    assert sorted(one.prediction_id for one in outcome.suggestions) == [kept.id, other.id]
    assert outcome.tally == MissingTally(suppressed=1)


def test_per_class_confidence_replaces_the_default_for_that_class() -> None:
    limits = MissingThresholds(min_confidence=0.5, class_confidence={"person": 0.95})
    predictions = [
        _said(UNIT, "person", _box(10), confidence=0.9, n=1),
        _said(UNIT, "car", _box(40), confidence=0.6, n=2),
        _said(UNIT, "car", _box(30, y=26), confidence=None, n=3),
    ]
    outcome = _unit([], predictions, thresholds=limits)
    assert [one.prediction_id for one in outcome.suggestions] == [UUID(int=2)]
    assert outcome.tally == MissingTally(below_confidence=2)


def test_geometry_checks_drop_tiny_and_out_of_frame_boxes() -> None:
    predictions = [
        _said(UNIT, "car", _box(10, w=3, h=3), n=1),
        _said(UNIT, "car", _box(70), n=2),
        _said(UNIT, "car", _box(55), n=3),
    ]
    outcome = _unit([], predictions, frame=SIZE, thresholds=MissingThresholds(min_area=16.0))
    # The third box is partly outside the 64 x 48 frame, which is allowed.
    assert [one.prediction_id for one in outcome.suggestions] == [UUID(int=3)]
    assert outcome.tally == MissingTally(rejected_geometry=2)
    unframed = _unit([], predictions[1:2])
    assert len(unframed.suggestions) == 1


def test_an_ignored_region_drops_what_it_holds() -> None:
    crowd = MissingRegion(unit_id=UNIT, bbox=_box(0, y=0, w=32, h=48))
    predictions = [
        _said(UNIT, "person", _box(4), n=1),
        _said(UNIT, "person", _box(24), n=2),  # 8 of 20 px inside: 40 %, below 0.5
        _said(UNIT, "car", _box(40), n=3),
    ]
    outcome = _unit([], predictions, ignored=[crowd])
    assert sorted(one.prediction_id for one in outcome.suggestions) == [UUID(int=2), UUID(int=3)]
    assert outcome.tally == MissingTally(ignored=1)
    of_cars = MissingRegion(unit_id=UNIT, label_class="car")
    outcome = _unit([], predictions, ignored=[of_cars])
    assert sorted(one.prediction_id for one in outcome.suggestions) == [UUID(int=1), UUID(int=2)]


def test_a_stated_negative_makes_a_reviewed_negative_suggestion() -> None:
    no_cars_here = MissingRegion(unit_id=UNIT, label_class="car", bbox=_box(30, y=0, w=34, h=48))
    predictions = [_said(UNIT, "car", _box(40), n=1), _said(UNIT, "van", _box(40), n=2)]
    outcome = _unit([_label("car", _box(0, w=8))], predictions, negatives=[no_cars_here])
    kinds = {one.prediction_id: one.kind for one in outcome.suggestions}
    assert kinds == {UUID(int=1): MissingKind.REVIEWED_NEGATIVE, UUID(int=2): MissingKind.MISSING}
    assert "a person stated there is no car" in outcome.suggestions[0].reason


def test_a_frame_confirmed_empty_only_makes_reviewed_negative_suggestions() -> None:
    outcome = _unit([], [_said(UNIT, "car", _box(10))], review=AssetReview.REVIEWED_EMPTY)
    (one,) = outcome.suggestions
    assert one.kind is MissingKind.REVIEWED_NEGATIVE
    assert "a frame a person confirmed empty" in one.reason


def test_nothing_is_suggested_on_an_asset_nobody_judged() -> None:
    predictions = [_said(UNIT, "car", _box(10), n=1), _said(UNIT, "car", _box(40), n=2)]
    outcome = _unit([_label("car", _box(10))], predictions, review=AssetReview.UNREVIEWED)
    assert outcome.suggestions == ()
    assert outcome.tally == MissingTally(on_unreviewed=2)


def test_every_prediction_lands_in_exactly_one_count() -> None:
    rng = random.Random(1780)
    labels = [
        _label(rng.choice("ab"), _box(rng.uniform(0, 60), rng.uniform(0, 40))) for _ in range(6)
    ]
    predictions = [
        _said(
            UNIT,
            rng.choice("ab"),
            _box(
                rng.uniform(-10, 70), rng.uniform(-10, 50), rng.uniform(1, 30), rng.uniform(1, 30)
            ),
            confidence=rng.choice([None, rng.random()]),
            n=k,
        )
        for k in range(60)
    ]
    regions = [MissingRegion(unit_id=UNIT, label_class="a", bbox=_box(0, 0, 30, 30))]
    for review in AssetReview:
        outcome = _unit(
            labels,
            predictions,
            review=review,
            frame=SIZE,
            negatives=regions,
            ignored=[MissingRegion(unit_id=UNIT, bbox=_box(40, 0, 24, 24))],
            thresholds=MissingThresholds(min_area=9.0),
        )
        assert _accounted(outcome) == len(predictions)


# --- the report ----------------------------------------------------------------------


def _report(units: Sequence[UnitSuggestions], predictions: int) -> MissingAnnotationReport:
    return assemble_missing(
        subject_id="dataset",
        reviews=[AssetReview.LABELED],
        models=[MODEL],
        predictions=predictions,
        negatives=0,
        ignored_regions=0,
        thresholds=MissingThresholds(),
        units=units,
    )


def test_missing_ranks_before_reviewed_negative_then_by_score() -> None:
    confirmed = _unit(
        [], [_said(UNIT, "car", _box(10), confidence=0.99, n=1)], review=AssetReview.REVIEWED_EMPTY
    )
    labeled = _unit(
        [],
        [
            _said(UNIT, "car", _box(10), confidence=0.6, n=2),
            _said(UNIT, "van", _box(40), confidence=0.8, n=3),
        ],
    )
    report = _report([confirmed, labeled], 3)
    assert [one.prediction_id.int for one in report.suggestions] == [3, 2, 1]
    assert (report.count, report.missing_count, report.negative_count) == (3, 2, 1)


def test_suggestions_are_capped_and_the_counts_stay_exact() -> None:
    many = _unit(
        [],
        [
            _said(UNIT, f"c{k}", _box(k), confidence=0.5 + k / 100, n=k + 1)
            for k in range(EVIDENCE_CAP + 5)
        ],
    )
    report = _report([many], EVIDENCE_CAP + 5)
    assert (report.count, len(report.suggestions), report.truncated) == (
        EVIDENCE_CAP + 5,
        EVIDENCE_CAP,
        True,
    )
    assert report.suggestions[0].score == round(0.5 + (EVIDENCE_CAP + 4) / 100, 4)


# --- thresholds and inputs -----------------------------------------------------------


@pytest.mark.parametrize(
    "given",
    [
        {"min_confidence": -0.1},
        {"min_confidence": math.nan},
        {"match_iou": 0.0},
        {"duplicate_iou": 1.1},
        {"region_cover": 0.0},
        {"min_area": -1.0},
        {"min_area": math.inf},
        {"class_confidence": {"car": 1.5}},
        {"class_confidence": {"car": math.nan}},
        {"class_confidence": {"": 0.5}},
        {"class_confidence": {"x" * 256: 0.5}},
    ],
)
def test_invalid_thresholds_are_refused_with_a_coded_error(given: dict[str, object]) -> None:
    with pytest.raises(InvalidMissingThresholds) as caught:
        MissingThresholds.overriding(**given)  # type: ignore[arg-type]
    assert ERROR_CODES[type(caught.value)] == "INVALID_MISSING_THRESHOLDS"


def test_threshold_edges_are_allowed_and_omitted_ones_take_defaults() -> None:
    edges = MissingThresholds.overriding(
        min_confidence=0.0, match_iou=1.0, duplicate_iou=1.0, region_cover=1.0, min_area=0.0
    )
    assert (edges.min_confidence, edges.match_iou, edges.region_cover) == (0.0, 1.0, 1.0)
    assert MissingThresholds.overriding(min_confidence=None, class_confidence=None) == (
        MissingThresholds()
    )
    assert MissingThresholds.overriding(class_confidence={"car": 0.0}).confidence_for("car") == 0.0


def test_evidence_refuses_repeated_ids_and_oversized_region_lists() -> None:
    one = _said(UNIT, "car", _box(1), n=1)
    with pytest.raises(ValidationError):
        MissingEvidence(predictions=(one, one))
    MissingEvidence(predictions=(one, one.model_copy(update={"model": "other"})))
    region = MissingRegion(unit_id=UNIT)
    with pytest.raises(ValidationError):
        MissingEvidence(negatives=(region,) * (MAX_MISSING_REGIONS + 1))
    with pytest.raises(ValidationError):
        MissingEvidence(ignored=(region,) * (MAX_MISSING_REGIONS + 1))
    with pytest.raises(ValidationError):
        MissingRegion(unit_id=UNIT, label_class="")


def test_a_suspect_annotation_predictions_file_is_valid_evidence() -> None:
    one = _said(UNIT, "car", _box(1), n=1)
    document = {"predictions": [one.model_dump(mode="json")]}
    evidence = MissingEvidence.model_validate(document)
    assert (evidence.predictions, evidence.negatives, evidence.ignored) == ((one,), (), ())


# --- the service ---------------------------------------------------------------------

CAR = LabelClass(name="car", geometries=(GeometryType.BBOX,))
VAN = LabelClass(name="van", geometries=(GeometryType.BBOX,))


def _jpeg(seed: int) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", SIZE, (seed * 47 % 256, seed * 13 % 256, 90)).save(buffer, format="JPEG")
    return buffer.getvalue()


class World:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        projects = ProjectService(self.workspace)
        self.project = projects.create("missing")
        self.dataset_id = projects.get_dataset(self.project.id).id
        SchemaService(self.workspace).create_version(self.project.id, [CAR, VAN])
        self.imports = VideoImportService(self.workspace)

    def clip(self, seeds: Sequence[int]) -> tuple[UUID, list[FrameOccurrence]]:
        session = self.imports.start(
            self.project.id,
            display_name=f"clip-{uuid4()}.webm",
            metadata=VideoMetadata(
                width=SIZE[0], height=SIZE[1], fps=30.0, duration_seconds=len(seeds), codec="vp9"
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
        occurrences = SourceService(self.workspace).occurrences(
            self.imports.get(session.id).source_id
        )
        return batch.id, sorted(occurrences, key=lambda one: one.position)

    def join(self, *asset_ids: UUID) -> None:
        with self.workspace.unit_of_work() as uow:
            for asset_id in dict.fromkeys(asset_ids):
                uow.dataset_members.add(
                    DatasetMember(dataset_id=self.dataset_id, asset_id=asset_id)
                )

    def label(self, asset_id: UUID, label_class: str, box: BboxGeometry) -> Annotation:
        with self.workspace.unit_of_work() as uow:
            return uow.annotations.add(_label(label_class, box, asset_id))

    def report(
        self,
        predictions: Sequence[SuspectPrediction] = (),
        *,
        negatives: Sequence[MissingRegion] = (),
        ignored: Sequence[MissingRegion] = (),
        thresholds: MissingThresholds | None = None,
    ) -> MissingAnnotationReport:
        evidence = MissingEvidence(
            predictions=tuple(predictions), negatives=tuple(negatives), ignored=tuple(ignored)
        )
        return QualityService(self.workspace).assess_missing_annotations(
            self.dataset_id, evidence, thresholds
        )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def test_the_service_separates_labeled_reviewed_empty_and_unreviewed_assets(
    world: World,
) -> None:
    _, (labeled,) = world.clip([0])
    batch_id, (empty, pre_labeled, bare) = world.clip([1, 2, 3])
    world.label(labeled.asset_id, "car", _box(4))
    batches = BatchService(world.workspace)
    batches.approve(batch_id, None)
    batches.start(batch_id)
    (job,) = batches.jobs(batch_id)
    jobs = JobService(world.workspace)
    jobs.start(job.id)
    jobs.mark(job.id, empty.asset_id, AssetProgress.ANNOTATED)
    AnnotationService(world.workspace).enter_unreviewed(
        job.id,
        [
            Annotation(
                asset_id=pre_labeled.asset_id,
                label_class="car",
                schema_version=1,
                geometry=_box(4),
                provenance="model",
                model_ref=MODEL,
                confidence=0.6,
            )
        ],
    )
    world.join(labeled.asset_id, empty.asset_id, pre_labeled.asset_id, bare.asset_id)

    on = [labeled, empty, pre_labeled, bare]
    report = world.report(
        [_said(one.asset_id, "van", _box(40), n=k + 1) for k, one in enumerate(on)]
    )
    assert (report.labeled_assets, report.reviewed_empty_assets, report.unreviewed_assets) == (
        1,
        1,
        2,
    )
    assert [(one.asset_id, one.kind) for one in report.suggestions] == [
        (labeled.asset_id, MissingKind.MISSING),
        (empty.asset_id, MissingKind.REVIEWED_NEGATIVE),
    ]
    assert report.tally.on_unreviewed == 2
    assert report.count + sum(report.tally.model_dump().values()) == report.predictions


def test_the_report_reads_only(world: World) -> None:
    batch_id, (labeled, empty) = world.clip([0, 1])
    world.join(labeled.asset_id, empty.asset_id)
    world.label(labeled.asset_id, "car", _box(4))
    batches = BatchService(world.workspace)
    batches.approve(batch_id, None)
    batches.start(batch_id)
    (job,) = batches.jobs(batch_id)
    jobs = JobService(world.workspace)
    jobs.start(job.id)
    jobs.mark(job.id, empty.asset_id, AssetProgress.ANNOTATED)

    def state() -> object:
        with world.workspace.unit_of_work() as uow:
            return (
                [list(uow.annotations.list(one.asset_id)) for one in (labeled, empty)],
                uow.annotation_jobs.get(job.id),
                uow.batches.get(batch_id),
            )

    before = state()
    report = world.report(
        [_said(labeled.asset_id, "car", _box(40), n=1), _said(empty.asset_id, "car", _box(40), n=2)]
    )
    assert (report.missing_count, report.negative_count) == (1, 1)
    assert state() == before


def test_occurrence_identity_is_kept_and_regions_apply_to_the_asset(world: World) -> None:
    _, (first, second) = world.clip([4, 4])
    assert first.asset_id == second.asset_id
    world.join(first.asset_id)
    world.label(first.asset_id, "car", _box(4))
    predictions = [_said(second.id, "car", _box(40), n=1), _said(first.id, "van", _box(40), n=2)]

    (one, other) = world.report(predictions).suggestions
    assert {(one.unit_id, one.asset_id), (other.unit_id, other.asset_id)} == {
        (second.id, first.asset_id),
        (first.id, first.asset_id),
    }
    no_vans = MissingRegion(unit_id=second.id, label_class="van")
    kinds = {
        one.unit_id: one.kind for one in world.report(predictions, negatives=[no_vans]).suggestions
    }
    assert kinds == {second.id: MissingKind.MISSING, first.id: MissingKind.REVIEWED_NEGATIVE}
    ignored = world.report(predictions, ignored=[MissingRegion(unit_id=first.asset_id)])
    assert (ignored.count, ignored.tally.ignored, ignored.ignored_regions) == (0, 2, 1)


def test_each_occurrence_of_an_asset_is_its_own_unit(world: World) -> None:
    _, (first, second) = world.clip([4, 4])
    world.join(first.asset_id)
    world.label(first.asset_id, "car", _box(4))
    report = world.report(
        [_said(first.id, "car", _box(40), n=1), _said(second.id, "car", _box(40), n=2)]
    )
    assert sorted((one.unit_id, one.prediction_id.int) for one in report.suggestions) == sorted(
        [(first.id, 1), (second.id, 2)]
    )
    assert report.tally.suppressed == 0


def test_input_order_never_changes_the_report(world: World) -> None:
    _, occurrences = world.clip([0, 1, 2])
    world.join(*(one.asset_id for one in occurrences))
    for one in occurrences:
        world.label(one.asset_id, "car", _box(4))
    combinations = product(occurrences, ("car", "van"), (4, 30, 31), ("a", "b"))
    predictions = [
        _said(one.asset_id, label_class, _box(x), n=n, model=model)
        for n, (one, label_class, x, model) in enumerate(combinations)
    ]
    expected = world.report(predictions)
    shuffled = list(predictions)
    random.Random(7).shuffle(shuffled)
    assert world.report(shuffled) == expected
    assert expected.models == ("a", "b")


def test_a_unit_outside_the_dataset_is_refused(world: World) -> None:
    _, (member,) = world.clip([0])
    world.join(member.asset_id)
    _, (stray,) = world.clip([9])
    for unit_id in (uuid4(), stray.asset_id, stray.id):
        with pytest.raises(AssetNotInDataset):
            world.report([_said(unit_id, "car", _box(10))])
        with pytest.raises(AssetNotInDataset):
            world.report(negatives=[MissingRegion(unit_id=unit_id)])
        with pytest.raises(AssetNotInDataset):
            world.report(ignored=[MissingRegion(unit_id=unit_id)])
    assert world.report([_said(member.id, "car", _box(10))]).tally.on_unreviewed == 1


def test_an_unknown_dataset_is_refused(world: World) -> None:
    with pytest.raises(DatasetNotFound):
        QualityService(world.workspace).assess_missing_annotations(uuid4())
