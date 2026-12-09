"""What a pre-label run reports it wrote: by class, committed annotations only."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.inference.test_prelabel import (
    CAR,
    POST,
    Fixture,
    _open_batch_of_jobs,
    _region,
    _replace,
    _settled_then_reopened,
)
from tests.inference.test_prelabel_run import asked

from visionset.inference.prelabel import (
    PreLabelOutcome,
    outcome_of,
    outcome_result,
    pre_label,
)
from visionset.inference.prelabel_run import (
    PreLabelFanOutReport,
    PreLabelJobReport,
    PreLabelJobStatus,
    prepare_batch_launch,
    prepare_job_launch,
    run_launch,
)
from visionset.inference.prelabel_statistics import (
    ClassStatistics,
    ConfidenceSummary,
    PreLabelStatistics,
    StatisticsTally,
)
from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    BboxGeometry,
    PolygonGeometry,
)


def _run(fixture: Fixture, **overrides: object) -> PreLabelOutcome:
    return pre_label(
        fixture.workspace,
        job_id=fixture.job_id,
        connection_id=fixture.connection.id,
        pool=fixture.pool,
        **overrides,  # type: ignore[arg-type]
    )


def _by_class(statistics: PreLabelStatistics | None) -> dict[str, ClassStatistics]:
    assert statistics is not None
    return {entry.label_class: entry for entry in statistics.classes}


def _annotation(
    label: str, confidence: float | None, geometry: BboxGeometry | PolygonGeometry | None = None
) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=label,
        schema_version=1,
        geometry=geometry or BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        provenance="model",
        model_ref="acme@1",
        confidence=confidence,
    )


@pytest.fixture
def two_class(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path,
        "two-class",
        classes=(POST, CAR),
        asset_count=2,
        regions=(_region("post", 0.5), _region("post", 0.9), _region("car", 0.7)),
    )
    yield fixture
    fixture.close()


def test_a_run_reports_each_class_it_wrote_with_its_geometry_and_confidence(
    two_class: Fixture,
) -> None:
    outcome = _run(two_class)

    classes = _by_class(outcome.statistics)
    assert sorted(classes) == ["car", "post"]
    post, car = classes["post"], classes["car"]
    assert (post.annotations, post.geometries) == (4, (("bbox", 4),))
    assert (car.annotations, car.geometries) == (2, (("bbox", 2),))
    assert (post.confidence.known, post.confidence.unknown) == (4, 0)
    assert (post.confidence.minimum, post.confidence.maximum) == (0.5, 0.9)
    assert post.confidence.mean == pytest.approx(0.7)
    assert (car.confidence.minimum, car.confidence.maximum) == (0.7, 0.7)
    assert outcome.statistics is not None
    assert outcome.statistics.annotations == outcome.annotations_written == 6


def test_a_run_that_wrote_nothing_has_statistics_with_no_classes(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "empty", regions=())
    try:
        outcome = _run(fixture)
    finally:
        fixture.close()

    assert outcome.annotations_written == 0
    assert outcome.statistics == PreLabelStatistics()


def test_an_outcome_nobody_recorded_statistics_for_is_not_an_empty_run() -> None:
    assert PreLabelOutcome(1, 1, 1, "acme@1").statistics is None


def test_discarded_and_off_frame_regions_are_not_counted(tmp_path: Path) -> None:
    fixture = Fixture(
        tmp_path,
        "mixed",
        classes=(POST, CAR),
        asset_count=1,
        asset_size=(100, 80),
        regions=(
            _region("car"),
            _region("truck bus"),
            _region("post").model_copy(
                update={"geometry": BboxGeometry(x=101.0, y=10.0, width=5.0, height=5.0)}
            ),
        ),
    )
    try:
        outcome = _run(fixture)
    finally:
        fixture.close()

    assert (outcome.regions_discarded, outcome.regions_out_of_bounds) == (1, 1)
    classes = _by_class(outcome.statistics)
    assert list(classes) == ["car"] and classes["car"].annotations == 1


def test_a_frame_that_moved_mid_run_is_not_counted(two_class: Fixture) -> None:
    moved = two_class.assets[1]
    two_class.pool.on_asset = lambda asset_id: (
        two_class.mark(asset_id, AssetProgress.SKIPPED) if asset_id == moved else None
    )

    outcome = _run(two_class)

    assert outcome.assets_skipped == 1
    assert outcome.statistics is not None
    assert outcome.statistics.annotations == outcome.annotations_written == 3
    assert _by_class(outcome.statistics)["post"].annotations == 2


def test_a_frame_a_person_labeled_is_not_counted(prelabel_fixture_with_hand: Fixture) -> None:
    fixture = prelabel_fixture_with_hand

    outcome = _run(fixture)

    assert outcome.statistics is not None
    assert outcome.statistics.annotations == outcome.annotations_written == 2


@pytest.fixture
def prelabel_fixture_with_hand(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, "hand")
    fixture.label_by_hand(fixture.assets[0])
    yield fixture
    fixture.close()


def test_a_replacing_run_counts_only_the_labels_it_wrote(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "replace")
    try:
        first = _run(fixture)
        again = _run(fixture, replace_model_labels=True)
    finally:
        fixture.close()

    assert first.statistics is not None and again.statistics is not None
    assert again.annotations_replaced == 3
    assert again.statistics.annotations == again.annotations_written == 3
    assert again.statistics == first.statistics


def test_frames_protected_from_a_replacing_run_are_not_counted(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "protected")
    try:
        job_id = _settled_then_reopened(fixture, AssetProgress.ANNOTATED)
        outcome = _replace(fixture, job_id)
    finally:
        fixture.close()

    assert outcome.assets_protected == 3
    assert outcome.statistics == PreLabelStatistics()


def test_statistics_round_trip_through_the_recorded_result() -> None:
    statistics = PreLabelStatistics(
        (
            ClassStatistics(
                "car", 3, (("bbox", 2), ("polygon", 1)), ConfidenceSummary(2, 1, 0.4, 0.8, 1.2)
            ),
        )
    )
    outcome = PreLabelOutcome(2, 2, 3, "acme@1", statistics=statistics)

    result = outcome_result(outcome, job_id=uuid4(), batch_id=uuid4())

    assert outcome_of(result) == outcome


def test_a_result_recorded_before_statistics_existed_reads_as_unavailable() -> None:
    result = outcome_result(PreLabelOutcome(2, 2, 3, "acme@1"), job_id=uuid4(), batch_id=uuid4())

    assert "statistics" not in result
    legacy = outcome_of(result)
    assert legacy is not None and legacy.statistics is None


def test_an_empty_run_round_trips_as_empty_not_unavailable() -> None:
    outcome = PreLabelOutcome(2, 0, 0, "acme@1", statistics=PreLabelStatistics())

    again = outcome_of(outcome_result(outcome, job_id=uuid4(), batch_id=uuid4()))

    assert again is not None and again.statistics == PreLabelStatistics()


def test_a_missing_confidence_is_counted_and_never_invented() -> None:
    tally = StatisticsTally()
    tally.add([_annotation("car", None), _annotation("car", None)])
    tally.add([_annotation("post", None), _annotation("post", 0.6)])

    classes = _by_class(tally.result())

    assert classes["car"].confidence == ConfidenceSummary(unknown=2)
    assert classes["car"].confidence.mean is None
    assert (classes["car"].confidence.minimum, classes["car"].confidence.maximum) == (None, None)
    post = classes["post"].confidence
    assert (post.known, post.unknown, post.minimum, post.maximum, post.mean) == (
        1,
        1,
        0.6,
        0.6,
        0.6,
    )


def test_geometries_are_counted_per_class() -> None:
    tally = StatisticsTally()
    polygon = PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)])
    tally.add([_annotation("car", 0.9), _annotation("car", 0.9, polygon)])

    assert _by_class(tally.result())["car"].geometries == (("bbox", 1), ("polygon", 1))


def test_merging_weights_by_annotation_not_by_part() -> None:
    few = PreLabelStatistics(
        (ClassStatistics("car", 1, (("bbox", 1),), ConfidenceSummary(1, 0, 0.9, 0.9, 0.9)),)
    )
    many = PreLabelStatistics(
        (ClassStatistics("car", 3, (("bbox", 3),), ConfidenceSummary(3, 1, 0.4, 0.6, 1.5)),)
    )

    car = _by_class(PreLabelStatistics.merge([few, many]))["car"]

    assert car.annotations == 4
    assert (car.confidence.known, car.confidence.unknown) == (4, 1)
    assert (car.confidence.minimum, car.confidence.maximum) == (0.4, 0.9)
    assert car.confidence.mean == pytest.approx(0.6)
    assert car.confidence.mean != pytest.approx((0.9 + 0.5) / 2)


# --- a launch ---------------------------------------------------------------------


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(
        tmp_path, "launch", classes=(POST, CAR), regions=(_region("post", 0.5), _region("car", 0.9))
    )
    yield fixture
    fixture.close()


def test_a_fan_out_sums_its_jobs_by_class(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)

    report = run_launch(world.workspace, launch, pool=world.pool)

    (statistics,) = report.statistics_by_project.values()
    assert list(report.statistics_by_project) == [world.project.id]
    assert {entry.label_class: entry.annotations for entry in statistics.classes} == {
        "car": 6,
        "post": 6,
    }
    assert statistics.annotations == report.annotations_written == 12
    assert report.statistics_unavailable == 0


def test_a_job_that_failed_or_was_skipped_contributes_nothing(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    second = launch.targets[1].job.id

    def explode(asset_id: UUID) -> None:
        if asset_id in world.jobs.get(second).progress:
            raise RuntimeError("boom")

    world.pool.on_asset = explode
    report = run_launch(world.workspace, launch, pool=world.pool)

    assert [item.status for item in report.items] == [
        PreLabelJobStatus.COMPLETED,
        PreLabelJobStatus.FAILED,
        PreLabelJobStatus.SKIPPED,
    ]
    (statistics,) = report.statistics_by_project.values()
    assert statistics.annotations == report.annotations_written == 4
    assert report.statistics_unavailable == 0


def test_a_cancelled_run_reports_what_it_wrote_before_stopping(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    seen: list[UUID] = []
    world.pool.on_asset = seen.append

    report = run_launch(
        world.workspace, launch, should_stop=lambda: len(seen) >= 1, pool=world.pool
    )

    assert report.items[0].status is PreLabelJobStatus.CANCELLED
    outcome = report.items[0].outcome
    assert outcome is not None and outcome.stopped_early
    assert outcome.statistics is not None
    assert outcome.statistics.annotations == outcome.annotations_written
    assert sum(s.annotations for s in report.statistics_by_project.values()) == (
        report.annotations_written
    )


def test_a_joined_run_reports_the_recorded_statistics_without_running_inference(
    world: Fixture,
) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    ran = run_launch(world.workspace, launch, pool=world.pool)
    calls = world.pool.calls
    row = world.workspace.job_queue.list()[0]
    assert row.result is not None

    recorded = outcome_of(row.result)

    assert recorded == ran.items[0].outcome
    assert recorded is not None and recorded.statistics is not None
    assert recorded.statistics.annotations == 6
    assert world.pool.calls == calls


def _report(
    world: Fixture, outcome: PreLabelOutcome | None, *, project_id: UUID | None = None
) -> PreLabelJobReport:
    batch = world.batch
    if project_id is not None:
        batch = batch.model_copy(update={"project_id": project_id})
    return PreLabelJobReport(
        batch=batch,
        job_id=uuid4(),
        status=PreLabelJobStatus.COMPLETED if outcome else PreLabelJobStatus.SKIPPED,
        outcome=outcome,
    )


def _with(count: int, confidence: float) -> PreLabelOutcome:
    return PreLabelOutcome(
        1,
        1,
        count,
        "acme@1",
        statistics=PreLabelStatistics(
            (
                ClassStatistics(
                    "car",
                    count,
                    (("bbox", count),),
                    ConfidenceSummary(count, 0, confidence, confidence, confidence * count),
                ),
            )
        ),
    )


def test_a_legacy_job_is_unavailable_and_neither_zero_nor_dropped(world: Fixture) -> None:
    report = PreLabelFanOutReport(
        items=(
            _report(world, _with(1, 0.9)),
            _report(world, PreLabelOutcome(1, 1, 5, "acme@1")),
            _report(world, None),
        )
    )

    assert report.statistics_unavailable == 1
    (statistics,) = report.statistics_by_project.values()
    assert statistics.annotations == 1


def test_the_same_class_name_in_two_projects_stays_separate(world: Fixture) -> None:
    other = uuid4()
    report = PreLabelFanOutReport(
        items=(
            _report(world, _with(1, 0.9)),
            _report(world, _with(3, 0.5), project_id=other),
            _report(world, _with(1, 0.9)),
        )
    )

    by_project = report.statistics_by_project

    assert set(by_project) == {world.project.id, other}
    assert _by_class(by_project[world.project.id])["car"].annotations == 2
    theirs = _by_class(by_project[other])["car"]
    assert (theirs.annotations, theirs.confidence.mean) == (3, pytest.approx(0.5))


def test_a_fan_out_means_are_weighted_by_annotation(world: Fixture) -> None:
    report = PreLabelFanOutReport(
        items=(_report(world, _with(1, 0.9)), _report(world, _with(3, 0.5)))
    )

    car = _by_class(report.statistics_by_project[world.project.id])["car"]

    assert car.confidence.mean == pytest.approx(0.6)
