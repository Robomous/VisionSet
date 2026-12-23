# usage: uv run pytest tests/jobs/test_prelabel_interruptions.py
"""A pre-label run stopped, failed or killed part-way: what it leaves is whole frames,
and what runs next finishes the batch without touching what a person reviewed."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Executor, Future
from functools import partial
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.inference.test_prelabel import Fixture, _open_over

import visionset.inference.prelabel as prelabel_engine
import visionset.inference.prelabel_run as prelabel_run
from visionset.inference.prelabel import PreLabelParameters, pre_label
from visionset.inference.prelabel_run import (
    pre_label_recorded,
    pre_label_selection,
    prepare_job_launch,
    run_launch,
)
from visionset.jobs import JobRunner, prelabel
from visionset.jobs.runner import ORPHAN_REASON
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetProgress,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    PreLabelRange,
    RunFence,
)
from visionset.kernel.domain.pre_label_resume import PRE_LABEL_WRITES_KEY
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import ConstraintViolated, JobNotFound, PreLabelInputsStale
from visionset.kernel.services import JobService

ASSETS = 4


class InlineExecutor(Executor):
    def submit(  # type: ignore[override]
        self, fn: Any, /, *args: Any, **kwargs: Any
    ) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # noqa: BLE001 — mirrors a real pool
            future.set_exception(exc)
        return future


@pytest.fixture()
def world(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path, asset_count=ASSETS)
    monkeypatch.setattr(prelabel_engine, "resident", lambda: fixture.pool)
    yield fixture
    fixture.close()


def enqueue(world: Fixture, *, replace: bool = False) -> BackgroundJob:
    return world.workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=PRE_LABEL_JOB_TYPE,
            payload=prelabel.payload_for(
                world.job_id,
                world.batch.id,
                world.connection.id,
                0.35,
                replace_model_labels=replace,
            ),
            idempotent=True,
        )
    )


def runner_of(world: Fixture) -> JobRunner:
    return JobRunner(
        world.workspace.job_queue,
        world.workspace.root,
        event_bus=world.workspace.event_bus,
        workers=1,
        progress_min_interval_s=0,
        executor_factory=lambda _: InlineExecutor(),
        error_code=error_code,
    )


def settled(world: Fixture, job: BackgroundJob) -> BackgroundJob:
    stored = world.workspace.job_queue.get(job.id)
    assert stored is not None
    return stored


def label_ids(world: Fixture) -> dict[UUID, list[UUID]]:
    return {a: [x.id for x in world.annotations_on(a)] for a in world.assets}


def the_nth_forward_pass(world: Fixture, nth: int, then: Any) -> None:
    seen: list[UUID] = []

    def hook(asset_id: UUID) -> None:
        seen.append(asset_id)
        if len(seen) == nth:
            then()

    world.pool.on_asset = hook


def test_a_cancel_during_a_forward_pass_lands_between_whole_frames(world: Fixture) -> None:
    queued = enqueue(world)
    the_nth_forward_pass(world, 2, lambda: world.workspace.job_queue.request_cancel(queued.id))

    runner_of(world).drain()

    assert settled(world, queued).state is BackgroundJobState.CANCELLED
    progress = world.job().progress
    done, untouched = world.assets[:2], world.assets[2:]
    assert [progress[a] for a in done] == [AssetProgress.PRE_LABELED] * 2
    assert [progress[a] for a in untouched] == [AssetProgress.UNANNOTATED] * 2
    assert [len(world.annotations_on(a)) for a in done] == [1, 1]
    assert [world.annotations_on(a) for a in untouched] == [[], []]


def test_a_forward_pass_that_raises_leaves_its_frame_unwritten_and_fails_the_row(
    world: Fixture,
) -> None:
    queued = enqueue(world)

    def explode() -> None:
        raise RuntimeError("the model fell over")

    the_nth_forward_pass(world, 2, explode)

    runner_of(world).drain()

    row = settled(world, queued)
    assert row.state is BackgroundJobState.FAILED
    assert "the model fell over" in (row.error or "")
    progress = world.job().progress
    assert progress[world.assets[0]] is AssetProgress.PRE_LABELED
    assert [progress[a] for a in world.assets[1:]] == [AssetProgress.UNANNOTATED] * 3
    assert [world.annotations_on(a) for a in world.assets[1:]] == [[], [], []]


def test_a_run_after_a_failed_one_finishes_the_batch_and_leaves_the_first_frame_alone(
    world: Fixture,
) -> None:
    enqueue(world)
    the_nth_forward_pass(world, 2, lambda: (_ for _ in ()).throw(RuntimeError("down")))
    runner_of(world).drain()
    first = label_ids(world)[world.assets[0]]

    world.pool.on_asset = None
    again = enqueue(world)
    runner_of(world).drain()

    assert settled(world, again).state is BackgroundJobState.SUCCEEDED
    assert label_ids(world)[world.assets[0]] == first
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS


def a_crash_after(world: Fixture, frames: int, *, replace: bool = False) -> BackgroundJob:
    """The row a killed process leaves: claimed, running, ``frames`` frames written."""
    queued = enqueue(world, replace=replace)
    world.workspace.job_queue.claim("a-process-that-is-gone")
    stops = iter([False] * frames + [True])
    pre_label(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        replace_model_labels=replace,
        should_stop=lambda: next(stops),
        pool=world.pool,
        fence=RunFence(job_id=queued.id, worker="a-process-that-is-gone"),
    )
    assert [world.job().progress[a] for a in world.assets[:frames]] == [
        AssetProgress.PRE_LABELED
    ] * frames
    return queued


def test_a_restart_collects_the_frames_the_dead_run_never_reached(world: Fixture) -> None:
    dead = a_crash_after(world, 2)
    world.jobs.mark(world.job_id, world.assets[0], AssetProgress.ANNOTATED)
    before = label_ids(world)

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 1

    assert settled(world, dead).state is BackgroundJobState.FAILED
    after = label_ids(world)
    assert after[world.assets[0]] == before[world.assets[0]]
    assert after[world.assets[1]] == before[world.assets[1]]
    assert [len(ids) for ids in after.values()] == [1] * ASSETS
    progress = world.job().progress
    assert progress[world.assets[0]] is AssetProgress.ANNOTATED
    assert [progress[a] for a in world.assets[1:]] == [AssetProgress.PRE_LABELED] * 3

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 0
    assert label_ids(world) == after


def test_a_replacing_restart_keeps_every_label_a_person_reviewed(world: Fixture) -> None:
    a_crash_after(world, 3, replace=True)
    reviewed_here, reviewed_elsewhere, unreviewed, fresh = world.assets
    world.jobs.mark(world.job_id, reviewed_here, AssetProgress.ANNOTATED)
    _, other = _open_over(world, "A", [reviewed_elsewhere])
    world.jobs.mark(other, reviewed_elsewhere, AssetProgress.ANNOTATED)
    before = label_ids(world)

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 1

    after = label_ids(world)
    assert after[reviewed_here] == before[reviewed_here]
    assert after[reviewed_elsewhere] == before[reviewed_elsewhere]
    assert after[unreviewed] != before[unreviewed]
    assert [len(ids) for ids in after.values()] == [1] * ASSETS
    assert world.job().progress[fresh] is AssetProgress.PRE_LABELED


def revise_the_model(world: Fixture) -> None:
    with world.workspace.unit_of_work() as uow:
        stored = uow.inference_connections.get(world.connection.id)
        assert stored is not None
        uow.inference_connections.update(stored.model_copy(update={"model_revision": "def456"}))


def test_a_restart_under_a_revised_model_is_refused_and_writes_nothing(world: Fixture) -> None:
    dead = a_crash_after(world, 2)
    before = label_ids(world)
    revise_the_model(world)

    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert runner_of(world).drain() == 1

    (resumed,) = [
        row
        for row in world.workspace.job_queue.list(types={PRE_LABEL_JOB_TYPE})
        if row.id != dead.id
    ]
    assert (resumed.state, resumed.error_code) == (
        BackgroundJobState.FAILED,
        "PRE_LABEL_INPUTS_STALE",
    )
    assert "model_revision 'abc123' there, 'def456' here" in (resumed.error or "")
    assert label_ids(world) == before
    assert [world.job().progress[a] for a in world.assets[2:]] == [AssetProgress.UNANNOTATED] * 2


def test_a_failed_run_still_holds_a_relaunch_to_its_inputs(world: Fixture) -> None:
    enqueue(world)
    the_nth_forward_pass(world, 2, lambda: (_ for _ in ()).throw(RuntimeError("down")))
    runner_of(world).drain()
    world.pool.on_asset = None

    with pytest.raises(PreLabelInputsStale, match="minimum_confidence 0.35 there, 0.5 here"):
        pre_label_recorded(
            world.workspace,
            job_id=world.job_id,
            connection_id=world.connection.id,
            minimum_confidence=0.5,
        )
    assert JobService(world.workspace).live_job(world.job_id, job_type=PRE_LABEL_JOB_TYPE) is None

    replaced = pre_label_recorded(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        minimum_confidence=0.5,
        replace_model_labels=True,
    )
    assert replaced.assets_considered == ASSETS
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS


@pytest.mark.parametrize("whole", ["job", "batch"])
def test_resuming_a_range_frees_the_job_for_other_ranges_and_the_whole_job(
    world: Fixture, whole: str
) -> None:
    stopped: list[bool] = []
    first = PreLabelParameters(
        connection_id=world.connection.id, asset_range=PreLabelRange(start=0, count=2)
    )
    the_nth_forward_pass(world, 1, lambda: stopped.append(True))
    launch = prepare_job_launch(world.workspace, world.job_id, first, pool=world.pool)
    cancelled = run_launch(
        world.workspace, launch, should_stop=lambda: bool(stopped), pool=world.pool
    )
    assert cancelled.items[0].status.value == "cancelled"
    assert [len(ids) for ids in label_ids(world).values()] == [1, 0, 0, 0]
    before = label_ids(world)[world.assets[0]]
    world.pool.on_asset = None

    launch = prepare_job_launch(world.workspace, world.job_id, first, pool=world.pool)
    assert run_launch(world.workspace, launch, pool=world.pool).failure is None
    assert JobService(world.workspace).interrupted_pre_label_run(world.job_id) is None
    assert label_ids(world)[world.assets[0]] == before

    second = PreLabelParameters(
        connection_id=world.connection.id, asset_range=PreLabelRange(start=2, count=2)
    )
    launch = prepare_job_launch(world.workspace, world.job_id, second, pool=world.pool)
    assert run_launch(world.workspace, launch, pool=world.pool).failure is None
    if whole == "job":
        assert (
            pre_label_recorded(
                world.workspace,
                job_id=world.job_id,
                connection_id=world.connection.id,
                pool=world.pool,
            ).assets_considered
            == 0
        )
    else:
        (ran,) = pre_label_selection(
            world.workspace, [world.batch], connection_id=world.connection.id, pool=world.pool
        )
        assert ran.outcome.assets_considered == 0
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS


def test_failure_before_first_write_allows_new_inputs(world: Fixture) -> None:
    failed = enqueue(world)
    the_nth_forward_pass(world, 1, lambda: (_ for _ in ()).throw(RuntimeError("down")))
    runner_of(world).drain()
    assert settled(world, failed).state is BackgroundJobState.FAILED
    assert [len(ids) for ids in label_ids(world).values()] == [0] * ASSETS
    world.pool.on_asset = None

    outcome = pre_label_recorded(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        minimum_confidence=0.5,
        pool=world.pool,
    )
    assert outcome.annotations_written == ASSETS


def test_cancellation_after_an_empty_prediction_allows_new_inputs(world: Fixture) -> None:
    stopped: list[bool] = []
    world.pool.regions = ()
    the_nth_forward_pass(world, 1, lambda: stopped.append(True))
    launch = prepare_job_launch(
        world.workspace, world.job_id, PreLabelParameters(world.connection.id), pool=world.pool
    )
    report = run_launch(world.workspace, launch, should_stop=lambda: bool(stopped), pool=world.pool)
    assert report.items[0].status.value == "cancelled"
    assert report.items[0].outcome is not None
    assert report.items[0].outcome.annotations_written == 0
    assert JobService(world.workspace).interrupted_pre_label_run(world.job_id) is None


def test_a_cancelled_replacing_run_that_only_removed_labels_still_holds_the_range(
    world: Fixture,
) -> None:
    """Written 0 with replaced > 0 is still a change: the range must not look untouched."""
    enqueue(world)
    runner_of(world).drain()
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS

    world.pool.regions = ()
    stopped: list[bool] = []
    the_nth_forward_pass(world, 1, lambda: stopped.append(True))
    launch = prepare_job_launch(
        world.workspace,
        world.job_id,
        PreLabelParameters(world.connection.id, replace_model_labels=True),
        pool=world.pool,
    )
    report = run_launch(world.workspace, launch, should_stop=lambda: bool(stopped), pool=world.pool)
    assert report.items[0].status.value == "cancelled"
    assert report.items[0].outcome is not None
    assert report.items[0].outcome.annotations_written == 0
    assert report.items[0].outcome.annotations_replaced == 1
    assert [len(ids) for ids in label_ids(world).values()] == [0, 1, 1, 1]
    assert JobService(world.workspace).interrupted_pre_label_run(world.job_id) is not None


def test_a_crash_after_removing_labels_still_holds_the_range(world: Fixture) -> None:
    """The receipt must say a deletion-only run wrote, or a crash looks like no work."""
    enqueue(world)
    runner_of(world).drain()
    assert [len(ids) for ids in label_ids(world).values()] == [1] * ASSETS

    world.pool.regions = ()
    queued = enqueue(world, replace=True)
    world.workspace.job_queue.claim("a-process-that-is-gone")
    stops = iter([False, True])
    pre_label(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        replace_model_labels=True,
        should_stop=lambda: next(stops),
        pool=world.pool,
        fence=RunFence(job_id=queued.id, worker="a-process-that-is-gone"),
    )
    assert settled(world, queued).state is BackgroundJobState.RUNNING
    assert [len(ids) for ids in label_ids(world).values()] == [0, 1, 1, 1]
    # The receipt is what a crash leaves behind: a removal-only write must set it.
    assert settled(world, queued).result.get(PRE_LABEL_WRITES_KEY) is True


def test_a_crash_before_any_write_does_not_hold_the_job_to_its_inputs(world: Fixture) -> None:
    dead = a_crash_after(world, 0)
    world.workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
    assert settled(world, dead).state is BackgroundJobState.FAILED
    assert JobService(world.workspace).interrupted_pre_label_run(world.job_id) is None


def test_a_windowed_replacing_success_does_not_clear_a_whole_job_run_left_part_way(
    world: Fixture,
) -> None:
    asked: list[bool] = []
    the_nth_forward_pass(world, 1, lambda: asked.append(True))
    pre_label_recorded(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        should_stop=lambda: bool(asked),
    )
    world.pool.on_asset = None
    revise_the_model(world)
    windowed = PreLabelParameters(
        connection_id=world.connection.id,
        replace_model_labels=True,
        asset_range=PreLabelRange(start=0, count=2),
    )
    launch = prepare_job_launch(world.workspace, world.job_id, windowed, pool=world.pool)
    assert run_launch(world.workspace, launch, pool=world.pool).failure is None
    before = label_ids(world)

    with pytest.raises(PreLabelInputsStale, match="model_revision 'abc123' there, 'def456' here"):
        pre_label_recorded(world.workspace, job_id=world.job_id, connection_id=world.connection.id)
    assert label_ids(world) == before


def test_a_cancel_after_the_last_frame_settles_the_run_succeeded(world: Fixture) -> None:
    queued = enqueue(world)
    the_nth_forward_pass(world, ASSETS, lambda: world.workspace.job_queue.request_cancel(queued.id))

    runner_of(world).drain()

    row = settled(world, queued)
    assert (row.state, row.result["stopped_early"]) == (BackgroundJobState.SUCCEEDED, False)
    assert set(world.job().progress.values()) == {AssetProgress.PRE_LABELED}


@pytest.fixture()
def eager_cancel_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    """An inline run's reporter re-reads its cancel flag before every asset."""
    monkeypatch.setattr(
        prelabel_run,
        "SqliteProgressReporter",
        partial(SqliteProgressReporter, min_interval_s=0),
    )


def test_cancelling_a_queued_run_by_its_job_settles_it_before_anything_is_written(
    world: Fixture,
) -> None:
    queued = enqueue(world)

    run = JobService(world.workspace).cancel_pre_label(world.job_id)

    assert run is not None
    assert (run.job_id, run.state) == (queued.id, BackgroundJobState.CANCELLED)
    assert runner_of(world).drain() == 0
    assert settled(world, queued).state is BackgroundJobState.CANCELLED
    assert set(world.job().progress.values()) == {AssetProgress.UNANNOTATED}
    assert [len(ids) for ids in label_ids(world).values()] == [0] * ASSETS


@pytest.mark.usefixtures("eager_cancel_reads")
def test_cancelling_an_inline_run_by_its_job_stops_between_whole_frames(world: Fixture) -> None:
    reviewed, *rest = world.assets
    world.jobs.mark(world.job_id, reviewed, AssetProgress.ANNOTATED)
    jobs = JobService(world.workspace)
    the_nth_forward_pass(world, 2, lambda: jobs.cancel_pre_label(world.job_id))

    outcome = pre_label_recorded(
        world.workspace, job_id=world.job_id, connection_id=world.connection.id
    )

    run = jobs.latest_pre_label_run(world.job_id)
    assert run is not None
    assert outcome.stopped_early is True
    assert (run.state, run.assets_processed) == (BackgroundJobState.CANCELLED, 2)
    progress = world.job().progress
    assert progress[reviewed] is AssetProgress.ANNOTATED
    assert [progress[a] for a in rest] == [AssetProgress.PRE_LABELED] * 2 + [
        AssetProgress.UNANNOTATED
    ]
    assert [len(world.annotations_on(a)) for a in world.assets] == [0, 1, 1, 0]


@pytest.mark.usefixtures("eager_cancel_reads")
def test_a_cancelled_run_commits_nothing_after_it_stops_and_frees_the_job_for_a_resume(
    world: Fixture,
) -> None:
    jobs = JobService(world.workspace)
    the_nth_forward_pass(world, 2, lambda: jobs.cancel_pre_label(world.job_id))
    pre_label_recorded(world.workspace, job_id=world.job_id, connection_id=world.connection.id)
    world.pool.on_asset = None
    stopped = label_ids(world)

    assert [len(ids) for ids in stopped.values()] == [1, 1, 0, 0]
    assert jobs.live_job(world.job_id, job_type=PRE_LABEL_JOB_TYPE) is None

    resumed = pre_label_recorded(
        world.workspace, job_id=world.job_id, connection_id=world.connection.id
    )

    assert resumed.assets_considered == 2
    after = label_ids(world)
    assert [after[a] for a in world.assets[:2]] == [stopped[a] for a in world.assets[:2]]
    assert [len(ids) for ids in after.values()] == [1] * ASSETS


def test_cancelling_after_a_run_settled_changes_nothing(world: Fixture) -> None:
    pre_label_recorded(world.workspace, job_id=world.job_id, connection_id=world.connection.id)
    jobs = JobService(world.workspace)
    finished = jobs.latest_pre_label_run(world.job_id)
    before = label_ids(world)

    assert jobs.cancel_pre_label(world.job_id) == finished
    assert finished is not None and finished.state is BackgroundJobState.SUCCEEDED
    assert label_ids(world) == before


def test_cancelling_a_job_with_no_run_answers_none_and_an_unknown_job_is_refused(
    world: Fixture,
) -> None:
    jobs = JobService(world.workspace)
    assert jobs.cancel_pre_label(world.job_id) is None
    with pytest.raises(JobNotFound):
        jobs.cancel_pre_label(uuid4())


def test_an_inline_run_its_caller_stops_settles_cancelled_rather_than_succeeded(
    world: Fixture,
) -> None:
    asked: list[bool] = []
    the_nth_forward_pass(world, 1, lambda: asked.append(True))

    pre_label_recorded(
        world.workspace,
        job_id=world.job_id,
        connection_id=world.connection.id,
        should_stop=lambda: bool(asked),
    )

    run = JobService(world.workspace).latest_pre_label_run(world.job_id)
    assert run is not None
    assert (run.state, run.assets_processed, run.stopped_early) == (
        BackgroundJobState.CANCELLED,
        1,
        True,
    )


def test_a_stopped_selection_starts_no_further_job(world: Fixture) -> None:
    ran = pre_label_selection(
        world.workspace,
        [world.batch],
        connection_id=world.connection.id,
        should_stop=lambda: True,
    )

    assert ran == []
    assert JobService(world.workspace).latest_pre_label_run(world.job_id) is None


def test_a_job_holds_one_live_run_and_cancelling_by_job_reaches_it(world: Fixture) -> None:
    live = enqueue(world)
    with pytest.raises(ConstraintViolated, match="uq_job_live_pre_label"):
        enqueue(world)

    JobService(world.workspace).cancel_pre_label(world.job_id)

    assert settled(world, live).state is BackgroundJobState.CANCELLED
