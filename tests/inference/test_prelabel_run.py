"""One pre-labeling launch: one live run per job across processes, joins, refusals, the report."""

from __future__ import annotations

import functools
import os
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.inference.test_prelabel import (
    BOXES,
    POLYGONS,
    FakeProviderPool,
    Fixture,
    _box,
    _open_batch_of_jobs,
)

from visionset.inference import prelabel_run
from visionset.inference.prelabel import (
    DEFAULT_MINIMUM_CONFIDENCE,
    PreLabelOutcome,
    PreLabelParameters,
    fingerprint_of,
    outcome_of,
    outcome_result,
)
from visionset.inference.prelabel_run import (
    ABANDONED_REASON,
    HANDED_BACK_REASON,
    INLINE_WORKER,
    PreLabelFanOutReport,
    PreLabelJobStatus,
    enqueue_or_join,
    enqueue_or_join_launch,
    prepare_batch_launch,
    prepare_job_launch,
    run_launch,
)
from visionset.kernel.adapters.process_owner import is_gone, is_owned, machine_id, owner_tag
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    MAX_PRE_LABEL_RANGE,
    PRE_LABEL_JOB_TYPE,
    AssetProgress,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    BatchDeletion,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PreLabelRange,
    Task,
    pre_label_job_payload,
    pre_label_run_differences,
)
from visionset.kernel.error_codes import error_detail
from visionset.kernel.errors import (
    BatchNotInAnnotation,
    GeometryNotProduced,
    InferenceOutOfMemory,
    InvalidPreLabelRange,
    JobFinished,
    PreLabelInputsStale,
    PreLabelRunConflict,
    PreLabelRunFailed,
)
from visionset.kernel.services import WorkspaceService

TIMEOUT_SECONDS = 30.0


class CountingPool(FakeProviderPool):
    """A pool that counts how often a runner was built."""

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)  # type: ignore[arg-type]
        self.built = 0

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return super().get(connection, workspace_root=workspace_root)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path)
    fixture.pool = CountingPool()
    yield fixture
    fixture.close()


def asked(world: Fixture, **overrides: object) -> PreLabelParameters:
    return PreLabelParameters(connection_id=world.connection.id, **overrides)  # type: ignore[arg-type]


def pre_label_rows(workspace: WorkspaceService) -> list[BackgroundJob]:
    return workspace.job_queue.list(types={PRE_LABEL_JOB_TYPE})


def dead_pid() -> int:
    """A reaped child's pid, re-drawn should another process have taken it already."""
    for _ in range(20):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        try:
            os.kill(child.pid, 0)
        except ProcessLookupError:
            return child.pid
        except PermissionError:
            continue
    raise AssertionError("every reaped pid was reused at once")


def dead_owner() -> str:
    _kind, host, _pid, _start, machine = owner_tag(INLINE_WORKER).split(":")
    return f"{INLINE_WORKER}:{host}:{dead_pid()}::{machine}"


def live_row(
    world: Fixture, *, worker: str, confidence: float = DEFAULT_MINIMUM_CONFIDENCE
) -> BackgroundJob:
    launch = prepare_job_launch(
        world.workspace, world.job_id, asked(world, minimum_confidence=confidence), pool=world.pool
    )
    row = world.workspace.job_queue.add_live(
        BackgroundJob(
            type=PRE_LABEL_JOB_TYPE,
            payload=launch.payload_for(launch.targets[0]),
            state=BackgroundJobState.RUNNING,
            attempt=1,
            worker=worker,
            started_at=datetime.now(UTC),
        )
    )
    assert row is not None
    return row


# --- equivalence -------------------------------------------------------------


def test_an_unset_floor_is_the_default_it_resolves_to() -> None:
    job, batch, connection = uuid4(), uuid4(), uuid4()
    explicit = pre_label_job_payload(job, batch, connection, DEFAULT_MINIMUM_CONFIDENCE)
    assert pre_label_run_differences(explicit, dict(explicit)) == ()
    assert pre_label_run_differences(
        explicit, pre_label_job_payload(job, batch, connection, 0.5, True)
    ) == ("minimum_confidence", "replace_model_labels")


def test_a_key_a_row_omits_reads_as_its_default() -> None:
    job, batch, connection = uuid4(), uuid4(), uuid4()
    written = pre_label_job_payload(job, batch, connection, 0.35)
    older = {key: value for key, value in written.items() if key != "replace_model_labels"}
    assert pre_label_run_differences(older, written) == ()
    assert pre_label_run_differences(
        written, pre_label_job_payload(job, batch, uuid4(), 0.35, geometries={GeometryType.BBOX})
    ) == ("connection_id", "geometries")


def test_an_unset_selection_matches_one_naming_what_it_resolves_to(world: Fixture) -> None:
    both = frozenset({GeometryType.BBOX, GeometryType.POLYGON})
    world.pool.produces = both
    unset = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    named = prepare_job_launch(
        world.workspace,
        world.job_id,
        asked(world, prompt=ModelCapability.TEXT_DETECT, geometries=both),
        pool=world.pool,
    )

    assert unset.payload_for(unset.targets[0]) != named.payload_for(named.targets[0])
    assert unset.resolved(unset.payload_for(unset.targets[0])) == named.resolved(
        named.payload_for(named.targets[0])
    )
    row, _ = enqueue_or_join(world.workspace, unset, unset.targets[0])
    (rejoined,) = enqueue_or_join_launch(world.workspace, named)
    assert (rejoined.joined, rejoined.row.id) == (True, row.id)
    with pytest.raises(PreLabelRunConflict, match="geometries"):
        prepare_job_launch(
            world.workspace, world.job_id, asked(world, geometries=BOXES), pool=world.pool
        )
    assert [one.id for one in pre_label_rows(world.workspace)] == [row.id]


def test_an_inline_request_naming_the_resolved_selection_joins_rather_than_conflicts(
    world: Fixture,
) -> None:
    live = live_row(world, worker=owner_tag(INLINE_WORKER))
    named = prepare_job_launch(
        world.workspace,
        world.job_id,
        asked(world, task=Task.DETECT, prompt=ModelCapability.TEXT_DETECT, geometries=BOXES),
        pool=world.pool,
    )
    polls: list[float] = []

    report = run_launch(
        world.workspace, named, should_stop=lambda: bool(polls), sleep=polls.append, pool=world.pool
    )

    (item,) = report.items
    assert (item.status, item.joined, item.run_id) == (PreLabelJobStatus.CANCELLED, True, live.id)
    assert world.pool.built == 0


# --- joining -----------------------------------------------------------------


def test_an_equivalent_inline_request_joins_the_live_run_and_runs_nothing(
    world: Fixture,
) -> None:
    started, release = threading.Event(), threading.Event()

    def hold(_asset: UUID) -> None:
        started.set()
        assert release.wait(TIMEOUT_SECONDS)

    world.pool.on_asset = hold
    first: list[PreLabelFanOutReport] = []

    def own() -> None:
        workspace = WorkspaceService.open(world.workspace.root)
        try:
            launch = prepare_job_launch(workspace, world.job_id, asked(world), pool=world.pool)
            first.append(run_launch(workspace, launch, pool=world.pool))
        finally:
            workspace.close()

    owner = threading.Thread(target=own, daemon=True)
    owner.start()
    assert started.wait(TIMEOUT_SECONDS)

    def poll(_seconds: float) -> None:
        release.set()
        threading.Event().wait(0.01)

    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    joined = run_launch(world.workspace, launch, pool=world.pool, sleep=poll)
    owner.join(TIMEOUT_SECONDS)
    assert not owner.is_alive()

    (ran,) = first[0].items
    (item,) = joined.items
    assert ran.status is PreLabelJobStatus.COMPLETED
    assert (item.status, item.joined, item.run_id) == (PreLabelJobStatus.JOINED, True, ran.run_id)
    assert item.outcome == ran.outcome
    assert len(pre_label_rows(world.workspace)) == 1
    assert world.pool.calls == len(world.assets)
    assert world.pool.built == 1
    assert [len(world.annotations_on(asset)) for asset in world.assets] == [1, 1, 1]


def test_an_equivalent_enqueue_joins_the_queued_run(world: Fixture) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    (target,) = launch.targets

    row, joined = enqueue_or_join(world.workspace, launch, target)
    again = prepare_job_launch(
        world.workspace,
        world.job_id,
        asked(world, minimum_confidence=DEFAULT_MINIMUM_CONFIDENCE),
        pool=world.pool,
    )
    (rejoined,) = enqueue_or_join_launch(world.workspace, again)

    assert (joined, rejoined.joined, rejoined.row.id) == (False, True, row.id)
    assert [one.id for one in pre_label_rows(world.workspace)] == [row.id]
    assert world.pool.built == 0


def test_an_inline_request_claims_and_runs_a_queued_run_nobody_dispatched(
    world: Fixture,
) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])

    report = run_launch(world.workspace, launch, pool=world.pool)

    (item,) = report.items
    assert (item.status, item.joined, item.run_id) == (
        PreLabelJobStatus.COMPLETED,
        True,
        queued.id,
    )
    (row,) = pre_label_rows(world.workspace)
    assert (row.id, row.state) == (queued.id, BackgroundJobState.SUCCEEDED)
    assert row.worker is not None and row.worker.startswith(f"{INLINE_WORKER}:")
    assert outcome_of(row.result) == item.outcome


def test_a_joiner_that_stops_waiting_leaves_the_other_run_alone(world: Fixture) -> None:
    live = live_row(world, worker=owner_tag(INLINE_WORKER))
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    polls: list[float] = []
    told: list[tuple[UUID, UUID, str]] = []

    report = run_launch(
        world.workspace,
        launch,
        on_join=lambda _batch, job_id, run_id, owner: told.append((job_id, run_id, owner)),
        should_stop=lambda: bool(polls),
        sleep=polls.append,
        pool=world.pool,
    )

    (item,) = report.items
    assert (item.status, item.joined, item.run_id) == (PreLabelJobStatus.CANCELLED, True, live.id)
    assert item.outcome is None
    (said,) = told
    assert said[:2] == (world.job_id, live.id)
    assert f"process {os.getpid()} on" in said[2]
    stored = world.workspace.job_queue.get(live.id)
    assert stored is not None
    assert (stored.state, stored.cancel_requested) == (BackgroundJobState.RUNNING, False)
    assert world.pool.built == 0


def test_a_claimed_run_its_claimer_stops_is_handed_back_to_the_queue(world: Fixture) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])
    stop = threading.Event()
    world.pool.on_asset = lambda _asset: stop.set()

    report = run_launch(world.workspace, launch, should_stop=stop.is_set, pool=world.pool)

    rows = {row.id: row for row in pre_label_rows(world.workspace)}
    claimed = rows.pop(queued.id)
    (requeued,) = rows.values()
    assert (claimed.state, claimed.error) == (BackgroundJobState.FAILED, HANDED_BACK_REASON)
    assert (requeued.state, requeued.idempotent, requeued.payload) == (
        BackgroundJobState.QUEUED,
        True,
        queued.payload,
    )
    (item,) = report.items
    assert (item.status, item.joined, item.run_id) == (
        PreLabelJobStatus.CANCELLED,
        True,
        requeued.id,
    )
    assert report.stopped is True
    assert sum(len(world.annotations_on(asset)) for asset in world.assets) == 1


def test_a_claimed_run_interrupted_here_is_handed_back_and_the_interrupt_propagates(
    world: Fixture,
) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])

    def interrupt(_asset: UUID) -> None:
        raise KeyboardInterrupt

    world.pool.on_asset = interrupt
    with pytest.raises(KeyboardInterrupt):
        run_launch(world.workspace, launch, pool=world.pool)

    rows = {row.id: row for row in pre_label_rows(world.workspace)}
    claimed = rows.pop(queued.id)
    (requeued,) = rows.values()
    assert (claimed.state, claimed.error) == (BackgroundJobState.FAILED, HANDED_BACK_REASON)
    assert (requeued.state, requeued.payload) == (BackgroundJobState.QUEUED, queued.payload)


def test_a_cancel_on_a_claimed_row_itself_cancels_it_and_queues_nothing(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        prelabel_run,
        "SqliteProgressReporter",
        functools.partial(SqliteProgressReporter, min_interval_s=0.0),
    )
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])
    world.pool.on_asset = lambda _asset: world.jobs.cancel_pre_label(world.job_id)

    report = run_launch(world.workspace, launch, pool=world.pool)

    (row,) = pre_label_rows(world.workspace)
    assert (row.id, row.state) == (queued.id, BackgroundJobState.CANCELLED)
    (item,) = report.items
    assert (item.status, item.run_id) == (PreLabelJobStatus.CANCELLED, queued.id)
    assert report.stopped is False


# --- conflicts ---------------------------------------------------------------


def test_a_request_asked_differently_is_refused_up_front_and_the_live_run_is_untouched(
    world: Fixture,
) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    live, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])

    with pytest.raises(PreLabelRunConflict, match="minimum_confidence"):
        prepare_job_launch(
            world.workspace, world.job_id, asked(world, minimum_confidence=0.9), pool=world.pool
        )

    assert pre_label_rows(world.workspace) == [live]
    assert world.pool.built == 0


def test_a_conflict_met_after_the_check_is_refused_by_both_paths(world: Fixture) -> None:
    stale = prepare_job_launch(
        world.workspace, world.job_id, asked(world, minimum_confidence=0.9), pool=world.pool
    )
    live = live_row(world, worker=owner_tag(INLINE_WORKER))

    with pytest.raises(PreLabelRunConflict) as refused:
        enqueue_or_join_launch(world.workspace, stale)
    assert refused.value.launched == ()
    report = run_launch(world.workspace, stale, pool=world.pool)

    (item,) = report.items
    assert item.status is PreLabelJobStatus.FAILED
    assert item.error is not None and item.error.code == "PRE_LABEL_RUN_CONFLICT"
    assert pre_label_rows(world.workspace) == [live]
    assert world.pool.built == 0
    assert [len(world.annotations_on(asset)) for asset in world.assets] == [0, 0, 0]


def test_a_late_conflict_in_a_queued_fan_out_names_every_row_it_left_live(
    world: Fixture,
) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    first, second, _third = launch.targets
    other = prepare_job_launch(
        world.workspace, second.job.id, asked(world, minimum_confidence=0.9), pool=world.pool
    )
    enqueue_or_join(world.workspace, other, other.targets[0])

    with pytest.raises(PreLabelRunConflict) as refused:
        enqueue_or_join_launch(world.workspace, launch)

    (queued,) = (
        row
        for row in pre_label_rows(world.workspace)
        if row.payload["annotation_job_id"] == str(first.job.id)
    )
    assert refused.value.launched == (
        {
            "batch_id": str(batch_id),
            "annotation_job_id": str(first.job.id),
            "job_id": str(queued.id),
            "joined": False,
        },
    )
    assert error_detail(refused.value) == {"launched": [dict(refused.value.launched[0])]}
    assert len(pre_label_rows(world.workspace)) == 2


# --- the store's guarantee ---------------------------------------------------


def test_concurrent_launches_from_separate_connections_create_one_live_row(
    world: Fixture,
) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    meeting = threading.Barrier(6, timeout=TIMEOUT_SECONDS)
    answers: list[tuple[UUID, bool] | BaseException] = []
    lock = threading.Lock()

    def launch_one() -> None:
        workspace = WorkspaceService.open(world.workspace.root)
        try:
            meeting.wait()
            row, joined = enqueue_or_join(workspace, launch, launch.targets[0])
            answer: tuple[UUID, bool] | BaseException = (row.id, joined)
        except BaseException as exc:  # noqa: BLE001 - reported on the main thread
            answer = exc
        finally:
            workspace.close()
        with lock:
            answers.append(answer)

    threads = [threading.Thread(target=launch_one, daemon=True) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)

    assert all(isinstance(answer, tuple) for answer in answers), answers
    ids = {answer[0] for answer in answers if isinstance(answer, tuple)}
    created = [answer for answer in answers if isinstance(answer, tuple) and not answer[1]]
    assert len(answers) == 6 and len(ids) == 1 and len(created) == 1
    assert len(pre_label_rows(world.workspace)) == 1


def test_the_store_refuses_a_second_live_row_and_the_queue_answers_none(
    world: Fixture,
) -> None:
    first = live_row(world, worker=owner_tag(INLINE_WORKER))
    second = world.workspace.job_queue.add_live(
        BackgroundJob(
            type=PRE_LABEL_JOB_TYPE,
            payload=dict(first.payload),
            state=BackgroundJobState.QUEUED,
            idempotent=True,
        )
    )

    assert second is None
    assert pre_label_rows(world.workspace) == [first]


# --- refusals before anything is built or written -------------------------------


def test_a_finished_job_is_refused_before_a_runner_is_built_or_a_row_is_written(
    world: Fixture,
) -> None:
    for asset in world.assets:
        world.mark(asset, AssetProgress.SKIPPED)
    world.jobs.complete(world.job_id)

    with pytest.raises(JobFinished):
        prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)

    assert (world.pool.built, world.pool.calls) == (0, 0)
    assert pre_label_rows(world.workspace) == []


def test_a_shape_the_model_does_not_produce_is_refused_before_anything(world: Fixture) -> None:
    with pytest.raises(GeometryNotProduced):
        prepare_batch_launch(
            world.workspace, world.batch.id, asked(world, geometries=POLYGONS), pool=world.pool
        )

    assert world.pool.built == 0
    assert pre_label_rows(world.workspace) == []


def test_a_batch_not_in_annotation_is_refused_before_anything(world: Fixture) -> None:
    for asset in world.assets:
        world.mark(asset, AssetProgress.SKIPPED)
    world.jobs.complete(world.job_id)
    world.batches.complete(world.batch.id)

    with pytest.raises(BatchNotInAnnotation):
        prepare_batch_launch(world.workspace, world.batch.id, asked(world), pool=world.pool)

    assert world.pool.built == 0
    assert pre_label_rows(world.workspace) == []


# --- the fan-out report ---------------------------------------------------------


def test_a_failure_part_way_reports_completed_failed_and_skipped(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    first, second, third = (target.job.id for target in launch.targets)
    hand_labeled = next(iter(world.jobs.get(first).progress))
    world.annotations.add(first, [_box(hand_labeled, label_class="post", attributes={})])
    human = world.annotations.for_asset(first, hand_labeled)

    def exhaust_in_the_second_job(asset_id: UUID) -> None:
        if asset_id in world.jobs.get(second).progress:
            raise InferenceOutOfMemory("the device ran out of memory")

    world.pool.on_asset = exhaust_in_the_second_job
    report = run_launch(world.workspace, launch, pool=world.pool)

    assert [item.status for item in report.items] == [
        PreLabelJobStatus.COMPLETED,
        PreLabelJobStatus.FAILED,
        PreLabelJobStatus.SKIPPED,
    ]
    failed = report.items[1]
    assert failed.error is not None and failed.error.code == "INFERENCE_OUT_OF_MEMORY"
    assert report.counts[PreLabelJobStatus.SKIPPED] == 1
    assert report.annotations_written == 1
    assert world.annotations.for_asset(first, hand_labeled) == human
    assert AssetProgress.PRE_LABELED in world.jobs.get(first).progress.values()
    assert set(world.jobs.get(third).progress.values()) == {AssetProgress.UNANNOTATED}
    states = {
        row.payload["annotation_job_id"]: row.state for row in pre_label_rows(world.workspace)
    }
    assert states == {
        str(first): BackgroundJobState.SUCCEEDED,
        str(second): BackgroundJobState.FAILED,
    }
    with pytest.raises(InferenceOutOfMemory):
        report.raise_for_failure()


def test_a_batch_deleted_under_its_run_fails_that_run_and_writes_nothing(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "doomed", 2, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    going = set(world.batches.get(batch_id).asset_ids)
    deleted: list[BatchDeletion] = []

    def delete_the_batch(_asset: UUID) -> None:
        if not deleted:
            deleted.append(world.batches.delete(batch_id, confirm=True))

    world.pool.on_asset = delete_the_batch
    report = run_launch(world.workspace, launch, pool=world.pool)

    (item,) = report.items
    assert deleted[0].assets_deleted == len(going) == 2
    assert item.status is PreLabelJobStatus.FAILED
    assert item.error is not None and item.error.code == "JOB_NOT_FOUND"
    (row,) = pre_label_rows(world.workspace)
    assert (row.state, row.settled) == (BackgroundJobState.FAILED, True)
    with world.workspace.unit_of_work() as uow:
        assert going.isdisjoint(asset.id for asset in uow.assets.list(world.project.id))


def test_a_joined_run_that_failed_elsewhere_raises_its_code_through_the_report(
    world: Fixture,
) -> None:
    live = live_row(world, worker=owner_tag(INLINE_WORKER))
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)

    def fail_it(_seconds: float) -> None:
        world.workspace.job_queue.finish(
            live.id,
            BackgroundJobOutcome(
                state=BackgroundJobState.FAILED,
                error="the device ran out of memory",
                error_code="INFERENCE_OUT_OF_MEMORY",
            ),
        )

    report = run_launch(world.workspace, launch, sleep=fail_it, pool=world.pool)

    (item,) = report.items
    assert (item.status, item.joined) == (PreLabelJobStatus.FAILED, True)
    assert item.error is not None and item.error.code == "INFERENCE_OUT_OF_MEMORY"
    with pytest.raises(PreLabelRunFailed, match="INFERENCE_OUT_OF_MEMORY"):
        report.raise_for_failure()


def test_a_launch_with_no_open_job_reports_nothing_rather_than_a_number(
    world: Fixture,
) -> None:
    for asset in world.assets:
        world.mark(asset, AssetProgress.SKIPPED)
    world.jobs.complete(world.job_id)

    launch = prepare_batch_launch(world.workspace, world.batch.id, asked(world), pool=world.pool)
    report = run_launch(world.workspace, launch, pool=world.pool)

    assert launch.targets == ()
    assert report == PreLabelFanOutReport()
    assert set(report.counts.values()) == {0}
    assert report.annotations_written == 0
    report.raise_for_failure()


def test_stopping_mid_run_cancels_that_job_and_skips_the_rest(world: Fixture) -> None:
    batch_id = _open_batch_of_jobs(world, "three", 6, per_job=2)
    launch = prepare_batch_launch(world.workspace, batch_id, asked(world), pool=world.pool)
    stop = threading.Event()
    world.pool.on_asset = lambda _asset: stop.set()

    report = run_launch(world.workspace, launch, should_stop=stop.is_set, pool=world.pool)

    assert report.stopped is True
    assert [item.status for item in report.items] == [
        PreLabelJobStatus.CANCELLED,
        PreLabelJobStatus.SKIPPED,
        PreLabelJobStatus.SKIPPED,
    ]
    (row,) = pre_label_rows(world.workspace)
    assert row.state is BackgroundJobState.CANCELLED
    assert row.settled
    report.raise_for_failure()


# --- a row whose process is gone -------------------------------------------------


def test_a_row_left_running_by_a_dead_process_is_settled_and_the_run_goes_ahead(
    world: Fixture,
) -> None:
    stale = live_row(world, worker=dead_owner())
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)

    report = run_launch(world.workspace, launch, pool=world.pool)

    (item,) = report.items
    assert (item.status, item.joined) == (PreLabelJobStatus.COMPLETED, False)
    settled = world.workspace.job_queue.get(stale.id)
    assert settled is not None
    assert (settled.state, settled.error) == (BackgroundJobState.FAILED, ABANDONED_REASON)
    assert [len(world.annotations_on(asset)) for asset in world.assets] == [1, 1, 1]


def test_the_start_up_sweep_spares_a_live_inline_run_and_settles_a_dead_ones(
    world: Fixture, tmp_path: Path
) -> None:
    other = Fixture(tmp_path, "other")
    try:
        alive = live_row(world, worker=owner_tag(INLINE_WORKER))
        dead = live_row(other, worker=dead_owner())
        swept_alive = world.workspace.job_queue.sweep_orphans(reason="restart")
        swept_dead = other.workspace.job_queue.sweep_orphans(reason="restart")
    finally:
        other.close()

    assert swept_alive == []
    assert [row.id for row in swept_dead] == [dead.id]
    stored = world.workspace.job_queue.get(alive.id)
    assert stored is not None and stored.state is BackgroundJobState.RUNNING


def test_only_a_process_provably_gone_on_this_machine_is_gone() -> None:
    mine = owner_tag(INLINE_WORKER)
    _kind, host, _pid, _start, machine = mine.split(":")
    assert machine == machine_id()
    assert is_owned(mine) and not is_gone(mine)
    assert is_gone(dead_owner())
    assert not is_gone(f"{INLINE_WORKER}:{host}:{dead_pid()}::another-machine-{uuid4().hex}")
    assert not is_owned("dispatcher") and not is_gone("dispatcher")
    assert not is_owned(f"{INLINE_WORKER}:{host}:{os.getpid()}:")
    assert not is_owned(f"{INLINE_WORKER}:{host}:{os.getpid()}:soon:{machine}")
    assert not is_gone(None)


def test_the_machine_is_the_pid_space_not_the_hostname(monkeypatch: pytest.MonkeyPatch) -> None:
    if machine_id() == socket.gethostname():
        pytest.skip("no boot id or pid namespace here; the hostname is the fallback")
    dead = dead_owner()
    _kind, host, pid, start, machine = dead.split(":")
    other_namespace = f"{machine.split('/')[0]}/1"
    monkeypatch.setattr(socket, "gethostname", lambda: f"container-{uuid4().hex}")

    assert is_gone(dead)
    assert not is_gone(f"{INLINE_WORKER}:{host}:{pid}:{start}:{other_namespace}")


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc start ticks")
def test_a_reused_pid_with_other_start_ticks_is_gone_and_an_empty_start_is_not() -> None:
    _kind, host, pid, start, machine = owner_tag(INLINE_WORKER).split(":")
    assert start.isdigit()
    reused = f"{INLINE_WORKER}:{host}:{pid}:{int(start) + 1}:{machine}"
    unknown = f"{INLINE_WORKER}:{host}:{pid}::{machine}"
    assert is_owned(reused) and is_gone(reused)
    assert is_owned(unknown) and not is_gone(unknown)


def test_a_settled_rows_result_reads_back_as_its_outcome() -> None:
    outcome = PreLabelOutcome(3, 2, 4, "acme@1", stopped_early=True, assets_skipped=1)
    assert outcome_of(outcome_result(outcome, job_id=uuid4(), batch_id=uuid4())) == outcome
    assert outcome_of({}) is None


def _ran(world: Fixture, parameters: PreLabelParameters, **kwargs: object) -> PreLabelFanOutReport:
    launch = prepare_job_launch(world.workspace, world.job_id, parameters, pool=world.pool)
    return run_launch(world.workspace, launch, pool=world.pool, **kwargs)  # type: ignore[arg-type]


def test_a_ranged_run_writes_only_its_window_and_the_next_window_extends_it(
    world: Fixture,
) -> None:
    first = _ran(world, asked(world, asset_range=PreLabelRange(start=1, count=1)))

    (item,) = first.items
    assert item.outcome is not None and item.outcome.assets_considered == 1
    (row,) = pre_label_rows(world.workspace)
    assert row.payload["asset_range"] == {"start": 1, "count": 1}
    progress = world.job().progress
    assert [progress[a] for a in world.assets] == [
        AssetProgress.UNANNOTATED,
        AssetProgress.PRE_LABELED,
        AssetProgress.UNANNOTATED,
    ]
    labeled = world.annotations_on(world.assets[1])

    second = _ran(world, asked(world, asset_range=PreLabelRange(start=0, count=10)))

    (item,) = second.items
    assert item.outcome is not None and item.outcome.assets_considered == 2
    assert set(world.job().progress.values()) == {AssetProgress.PRE_LABELED}
    assert world.annotations_on(world.assets[1]) == labeled


def test_a_range_outside_the_job_or_too_wide_or_over_a_batch_is_refused_before_any_row(
    world: Fixture,
) -> None:
    with pytest.raises(InvalidPreLabelRange, match="holds 3 assets"):
        prepare_job_launch(
            world.workspace,
            world.job_id,
            asked(world, asset_range=PreLabelRange(start=3, count=1)),
            pool=world.pool,
        )
    for start, count in ((-1, 1), (0, 0), (0, MAX_PRE_LABEL_RANGE + 1)):
        with pytest.raises(InvalidPreLabelRange):
            PreLabelRange(start=start, count=count)
    with pytest.raises(InvalidPreLabelRange, match="one job's assets"):
        prepare_batch_launch(
            world.workspace,
            world.batch.id,
            asked(world, asset_range=PreLabelRange(start=0, count=1)),
            pool=world.pool,
        )

    assert pre_label_rows(world.workspace) == []


def test_resuming_a_stopped_run_under_other_inputs_is_refused_and_as_asked_finishes_it(
    world: Fixture,
) -> None:
    asked_once: list[bool] = []
    world.pool.on_asset = lambda _asset: asked_once.append(True)
    stopped = _ran(world, asked(world), should_stop=lambda: bool(asked_once))
    world.pool.on_asset = None
    assert stopped.items[0].status is PreLabelJobStatus.CANCELLED
    first = world.annotations_on(world.assets[0])
    rows = pre_label_rows(world.workspace)

    for changed in (
        asked(world, minimum_confidence=0.5),
        asked(world, asset_range=PreLabelRange(start=0, count=3)),
    ):
        with pytest.raises(PreLabelInputsStale, match="stopped part-way"):
            prepare_job_launch(world.workspace, world.job_id, changed, pool=world.pool)
    with pytest.raises(PreLabelInputsStale):
        prepare_batch_launch(
            world.workspace, world.batch.id, asked(world, minimum_confidence=0.5), pool=world.pool
        )
    assert pre_label_rows(world.workspace) == rows

    resumed = _ran(world, asked(world))

    (item,) = resumed.items
    assert item.status is PreLabelJobStatus.COMPLETED
    assert item.outcome is not None and item.outcome.assets_considered == 2
    assert world.annotations_on(world.assets[0]) == first
    assert [len(world.annotations_on(a)) for a in world.assets] == [len(first)] * 3
    assert _ran(world, asked(world, minimum_confidence=0.5)).items[0].status is (
        PreLabelJobStatus.COMPLETED
    )


def test_a_launch_is_held_to_the_inputs_of_a_run_whose_process_is_gone(world: Fixture) -> None:
    stale = live_row(world, worker=dead_owner())
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    (target,) = launch.targets
    recorded = fingerprint_of(
        world.workspace, launch.prepared, launch.parameters, target.schema, target.job
    )
    assert world.workspace.job_queue.record_result(
        stale.id, {"fingerprint": recorded.to_json()}, worker=stale.worker or ""
    )

    with pytest.raises(PreLabelInputsStale, match="minimum_confidence 0.35 there, 0.5 here"):
        prepare_job_launch(
            world.workspace, world.job_id, asked(world, minimum_confidence=0.5), pool=world.pool
        )
    assert [row.id for row in pre_label_rows(world.workspace)] == [stale.id]
