"""`JobService.starting_on_write`: a job started by a write commits or rolls back with it."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.kernel.test_job_service import ACCEPTED, ANNOTATED, SKIPPED, Fixture, _prediction

from visionset.kernel import (
    AnnotationNotFound,
    AssetNotWritable,
    BatchNotInAnnotation,
    InvalidAnnotation,
    InvalidTransition,
    JobFinished,
    JobNotComplete,
    JobNotFound,
)
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    AnnotationReplacement,
    BboxGeometry,
)
from visionset.kernel.services import AnnotationService

PENDING = AnnotationJobState.PENDING
IN_PROGRESS = AnnotationJobState.IN_PROGRESS
COMPLETED = AnnotationJobState.COMPLETED
TIMEOUT_SECONDS = 10


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, assets=2)
    try:
        yield fixture
    finally:
        fixture.close()


def _box(asset_id: UUID, label_class: str = "sign") -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        provenance="human",
    )


def _state(world: Fixture, job: AnnotationJob) -> AnnotationJobState:
    return world.jobs.get(job.id).state


def test_a_successful_write_starts_the_pending_job_and_says_so(world: Fixture) -> None:
    job = world.job_in(PENDING)
    with world.jobs.starting_on_write(job.id) as start:
        stored = AnnotationService(world.workspace).add(job.id, [_box(world.assets[0])])
    assert start.started is True
    assert _state(world, job) is IN_PROGRESS
    assert len(stored) == 1


def test_a_write_refused_after_the_hold_rolls_the_start_back(world: Fixture) -> None:
    """The class is checked after the job is held, so the start was written, then undone."""
    job = world.job_in(PENDING)
    with (
        world.jobs.starting_on_write(job.id) as start,
        pytest.raises(InvalidAnnotation),
    ):
        AnnotationService(world.workspace).add(job.id, [_box(world.assets[0], "nope")])
    assert start.started is False
    assert _state(world, job) is PENDING


def test_an_unknown_annotation_id_leaves_the_job_pending(world: Fixture) -> None:
    job = world.job_in(PENDING)
    annotations = AnnotationService(world.workspace)
    replacement = AnnotationReplacement(
        id=uuid4(),
        label_class="sign",
        geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        provenance="human",
    )
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(AnnotationNotFound):
        annotations.update(job.id, [replacement])
    assert start.started is False
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(AnnotationNotFound):
        annotations.delete(job.id, [uuid4()])
    assert start.started is False
    assert _state(world, job) is PENDING


def test_an_asset_whose_labeling_is_over_stays_protected_and_the_job_pending(
    world: Fixture,
) -> None:
    job = world.job_in(PENDING)
    asset_id = world.asset_in(job, ACCEPTED)
    assert _state(world, job) is PENDING
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(AssetNotWritable):
        AnnotationService(world.workspace).add(job.id, [_box(asset_id)])
    assert start.started is False
    assert _state(world, job) is PENDING


def test_a_closed_batch_refuses_and_starts_nothing(world: Fixture) -> None:
    world.batches.approve(world.batch.id)
    job = world.batches.jobs(world.batch.id)[0]
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(BatchNotInAnnotation):
        world.jobs.mark(job.id, world.assets[0], SKIPPED)
    assert start.started is False
    assert _state(world, job) is PENDING


def test_a_job_already_in_progress_reports_no_start(world: Fixture) -> None:
    job = world.job_in(IN_PROGRESS)
    with world.jobs.starting_on_write(job.id) as start:
        world.jobs.mark(job.id, world.assets[0], SKIPPED)
    assert start.started is False
    assert _state(world, job) is IN_PROGRESS


def test_a_completed_job_is_refused_by_its_own_gate_and_left_completed(world: Fixture) -> None:
    job = world.job_in(COMPLETED)
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(JobFinished):
        AnnotationService(world.workspace).add(job.id, [_box(world.assets[0])])
    assert start.started is False
    assert _state(world, job) is COMPLETED


def test_an_empty_add_starts_nothing_but_still_judges_the_job(world: Fixture) -> None:
    job = world.job_in(PENDING)
    annotations = AnnotationService(world.workspace)
    with world.jobs.starting_on_write(job.id) as start:
        assert annotations.add(job.id, []) == []
    assert start.started is False
    assert _state(world, job) is PENDING

    with world.jobs.starting_on_write(job.id), pytest.raises(JobNotFound):
        annotations.add(uuid4(), [])


def test_an_empty_add_still_refuses_a_closed_batch_and_a_finished_job(tmp_path: Path) -> None:
    unopened = Fixture(tmp_path, "unopened", assets=1)
    try:
        unopened.batches.approve(unopened.batch.id)
        job = unopened.batches.jobs(unopened.batch.id)[0]
        with pytest.raises(BatchNotInAnnotation):
            AnnotationService(unopened.workspace).add(job.id, [])
    finally:
        unopened.close()

    finished = Fixture(tmp_path, "finished", assets=1)
    try:
        job = finished.job_in(COMPLETED)
        with pytest.raises(JobFinished):
            AnnotationService(finished.workspace).add(job.id, [])
    finally:
        finished.close()


def test_a_mark_that_changes_nothing_starts_nothing(world: Fixture) -> None:
    job = world.job_in(PENDING)
    world.jobs.mark(job.id, world.assets[0], SKIPPED)
    with world.jobs.starting_on_write(job.id) as start:
        world.jobs.mark(job.id, world.assets[0], SKIPPED)
    assert start.started is False
    assert _state(world, job) is PENDING


def test_confirming_pre_labels_starts_the_job(world: Fixture) -> None:
    job = world.job_in(PENDING)
    AnnotationService(world.workspace).enter_unreviewed(job.id, [_prediction(world.assets[0])])
    assert _state(world, job) is PENDING
    with world.jobs.starting_on_write(job.id) as start:
        found = world.jobs.confirm_pre_labeled(job.id)
    assert start.started is True
    assert found.confirmed == (world.assets[0],)
    assert _state(world, job) is IN_PROGRESS


def test_complete_starts_and_completes_a_settled_pending_job_in_one_go(world: Fixture) -> None:
    job = world.job_in(PENDING)
    for asset_id in world.assets:
        world.jobs.mark(job.id, asset_id, ANNOTATED)
    with pytest.raises(InvalidTransition):
        world.jobs.complete(job.id)
    with world.jobs.starting_on_write(job.id) as start:
        completed = world.jobs.complete(job.id)
    assert start.started is True
    assert completed.state is COMPLETED


def test_complete_refuses_an_unsettled_pending_job_without_starting_it(world: Fixture) -> None:
    job = world.job_in(PENDING)
    with world.jobs.starting_on_write(job.id) as start, pytest.raises(JobNotComplete):
        world.jobs.complete(job.id)
    assert start.started is False
    assert _state(world, job) is PENDING


def test_only_the_named_job_is_started(world: Fixture) -> None:
    job = world.job_in(PENDING)
    with world.jobs.starting_on_write(uuid4()) as start:
        world.jobs.mark(job.id, world.assets[0], SKIPPED)
    assert start.started is False
    assert _state(world, job) is PENDING


def test_the_seam_ends_with_its_block_even_when_the_block_raises(world: Fixture) -> None:
    job = world.job_in(PENDING)
    with pytest.raises(RuntimeError), world.jobs.starting_on_write(job.id):
        raise RuntimeError
    with world.jobs.starting_on_write(job.id):
        pass
    world.jobs.mark(job.id, world.assets[0], SKIPPED)
    assert _state(world, job) is PENDING


def test_a_start_is_reported_once_committed_even_if_the_block_then_raises(
    world: Fixture,
) -> None:
    """Confirmed by the commit, not by the block finishing: the job did move."""
    job = world.job_in(PENDING)
    with pytest.raises(RuntimeError), world.jobs.starting_on_write(job.id) as start:
        AnnotationService(world.workspace).add(job.id, [_box(world.assets[0])])
        raise RuntimeError
    assert start.started is True
    assert _state(world, job) is IN_PROGRESS


def test_a_seam_in_another_thread_does_not_reach_this_ones_writes(world: Fixture) -> None:
    job = world.job_in(PENDING)
    entered = threading.Event()
    leave = threading.Event()

    def hold_a_seam() -> None:
        with world.jobs.starting_on_write(job.id):
            entered.set()
            assert leave.wait(TIMEOUT_SECONDS)

    thread = threading.Thread(target=hold_a_seam, name="other-seam")
    thread.start()
    try:
        assert entered.wait(TIMEOUT_SECONDS)
        world.jobs.mark(job.id, world.assets[0], SKIPPED)
    finally:
        leave.set()
        thread.join(TIMEOUT_SECONDS)
    assert not thread.is_alive()
    assert _state(world, job) is PENDING
