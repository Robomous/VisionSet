"""Recovering a pre-label run nobody can show is alive, and fencing the run it abandons.

A run writes only while its own row is ``running`` under its worker. An explicit
abandon settles the row; the run, should its process still be going, stops at
its next write with nothing more written, and a fresh run resumes the rest.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event
from tests.inference.test_prelabel import Fixture
from tests.inference.test_prelabel_run import (
    CountingPool,
    asked,
    dead_owner,
    dead_pid,
    live_row,
    pre_label_rows,
)
from tests.jobs.test_prelabel_interruptions import enqueue, runner_of

import visionset.inference.prelabel as prelabel_engine
from visionset.inference.prelabel_run import (
    INLINE_WORKER,
    PreLabelJobStatus,
    enqueue_or_join,
    prepare_job_launch,
    run_launch,
)
from visionset.kernel.adapters.process_owner import owner_tag
from visionset.kernel.adapters.sqlite_job_queue import SqliteJobQueue
from visionset.kernel.adapters.sqlite_metadata_store import SqliteMetadataStore
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetProgress,
    BackgroundJob,
    BackgroundJobFailed,
    BackgroundJobState,
    Liveness,
)
from visionset.kernel.error_codes import PRE_LABEL_RUN_ABANDONED
from visionset.kernel.errors import (
    ConfirmationRequired,
    PreLabelRunOwnerAlive,
    PreLabelRunStale,
    PreLabelRunSuperseded,
    WorkspaceBusy,
)
from visionset.kernel.services import JobService, WorkspaceService
from visionset.kernel.services import job_service as job_service_module

TIMEOUT_SECONDS = 30.0
SUPERSEDED = "PRE_LABEL_RUN_SUPERSEDED"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path)
    fixture.pool = CountingPool()
    monkeypatch.setattr(prelabel_engine, "resident", lambda: fixture.pool)
    yield fixture
    fixture.close()


def elsewhere(monkeypatch: pytest.MonkeyPatch) -> None:
    """This process's runs read as another machine's: alive, but not provably so here."""
    monkeypatch.setattr(job_service_module, "liveness", lambda _worker: Liveness.UNKNOWN)


def the_live_row(world: Fixture) -> BackgroundJob:
    live = world.jobs.live_job(world.job_id, job_type=PRE_LABEL_JOB_TYPE)
    assert live is not None and live.worker is not None
    return live


def abandon(world: Fixture, row: BackgroundJob) -> None:
    assert row.worker is not None
    world.jobs.abandon_pre_label_run(world.job_id, run_id=row.id, owner=row.worker, confirm=True)


def at_the_nth_asset(world: Fixture, nth: int, then: object) -> None:
    seen: list[UUID] = []

    def hook(asset_id: UUID) -> None:
        seen.append(asset_id)
        if len(seen) == nth:
            then()  # type: ignore[operator]

    world.pool.on_asset = hook


def labels(world: Fixture) -> list[list[UUID]]:
    return [[one.id for one in world.annotations_on(asset)] for asset in world.assets]


# --- the operation --------------------------------------------------------------


def test_a_run_whose_owner_is_alive_here_is_not_abandoned(world: Fixture) -> None:
    live = live_row(world, worker=owner_tag(INLINE_WORKER))
    assert live.worker is not None

    with pytest.raises(PreLabelRunOwnerAlive, match="cancel_pre_label"):
        world.jobs.abandon_pre_label_run(
            world.job_id, run_id=live.id, owner=live.worker, confirm=True
        )

    stored = world.workspace.job_queue.get(live.id)
    assert stored is not None and stored.state is BackgroundJobState.RUNNING


def test_a_run_whose_owner_is_gone_is_abandoned_and_says_so(world: Fixture) -> None:
    owner = dead_owner()
    live = live_row(world, worker=owner)

    run = world.jobs.abandon_pre_label_run(world.job_id, run_id=live.id, owner=owner, confirm=True)

    assert (run.job_id, run.state, run.error_code) == (
        live.id,
        BackgroundJobState.FAILED,
        PRE_LABEL_RUN_ABANDONED,
    )
    assert run.error is not None and owner in run.error and "deliberately" in run.error
    assert (run.owner, run.owner_liveness) == (None, None)


def test_a_run_owned_on_another_machine_is_unknown_and_may_be_abandoned(world: Fixture) -> None:
    _kind, host, _pid, _start, _machine = owner_tag(INLINE_WORKER).split(":")
    owner = f"{INLINE_WORKER}:{host}:{dead_pid()}::another-machine-{uuid4().hex}"
    live = live_row(world, worker=owner)

    seen = world.jobs.latest_pre_label_run(world.job_id)
    assert seen is not None
    assert (seen.job_id, seen.owner, seen.owner_liveness) == (live.id, owner, Liveness.UNKNOWN)

    run = world.jobs.abandon_pre_label_run(
        world.job_id, run_id=seen.job_id, owner=owner, confirm=True
    )

    assert (run.state, run.error_code) == (BackgroundJobState.FAILED, PRE_LABEL_RUN_ABANDONED)


def test_a_stale_run_id_or_owner_is_refused_and_changes_nothing(world: Fixture) -> None:
    owner = dead_owner()
    live = live_row(world, worker=owner)

    with pytest.raises(PreLabelRunStale):
        world.jobs.abandon_pre_label_run(world.job_id, run_id=uuid4(), owner=owner, confirm=True)
    with pytest.raises(PreLabelRunStale, match="read the run again"):
        world.jobs.abandon_pre_label_run(
            world.job_id, run_id=live.id, owner=dead_owner(), confirm=True
        )

    stored = world.workspace.job_queue.get(live.id)
    assert stored is not None and stored.state is BackgroundJobState.RUNNING

    world.jobs.abandon_pre_label_run(world.job_id, run_id=live.id, owner=owner, confirm=True)
    with pytest.raises(PreLabelRunStale, match="already failed"):
        world.jobs.abandon_pre_label_run(world.job_id, run_id=live.id, owner=owner, confirm=True)


def test_a_queued_run_is_refused_and_pointed_at_cancel(world: Fixture) -> None:
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])

    with pytest.raises(PreLabelRunStale, match="cancel_pre_label"):
        world.jobs.abandon_pre_label_run(
            world.job_id, run_id=queued.id, owner="anything", confirm=True
        )


def test_an_unconfirmed_abandon_is_refused_and_changes_nothing(world: Fixture) -> None:
    owner = dead_owner()
    live = live_row(world, worker=owner)

    with pytest.raises(ConfirmationRequired, match=owner):
        world.jobs.abandon_pre_label_run(world.job_id, run_id=live.id, owner=owner)

    stored = world.workspace.job_queue.get(live.id)
    assert stored is not None and stored.state is BackgroundJobState.RUNNING


def test_concurrent_abandons_have_exactly_one_winner(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = dead_owner()
    live = live_row(world, worker=owner)
    both_checked = threading.Barrier(2, timeout=TIMEOUT_SECONDS)

    def checked(_worker: str | None) -> Liveness:
        both_checked.wait()
        return Liveness.GONE

    monkeypatch.setattr(job_service_module, "liveness", checked)
    outcomes: list[object] = []

    def attempt() -> None:
        workspace = WorkspaceService.open(world.workspace.root)
        try:
            outcomes.append(
                JobService(workspace).abandon_pre_label_run(
                    world.job_id, run_id=live.id, owner=owner, confirm=True
                )
            )
        except PreLabelRunStale as exc:
            outcomes.append(exc)
        finally:
            workspace.close()

    threads = [threading.Thread(target=attempt, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)

    assert len(outcomes) == 2
    assert sum(isinstance(one, PreLabelRunStale) for one in outcomes) == 1
    stored = world.workspace.job_queue.get(live.id)
    assert stored is not None and stored.error_code == PRE_LABEL_RUN_ABANDONED


# --- the fence ------------------------------------------------------------------


def test_an_inline_run_abandoned_between_assets_writes_nothing_more_and_a_new_run_resumes(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere(monkeypatch)
    at_the_nth_asset(world, 2, lambda: abandon(world, the_live_row(world)))
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)

    report = run_launch(world.workspace, launch, pool=world.pool)

    (item,) = report.items
    assert item.status is PreLabelJobStatus.FAILED
    assert item.error is not None and item.error.code == SUPERSEDED
    (row,) = pre_label_rows(world.workspace)
    assert (row.id, row.state, row.error_code) == (
        item.run_id,
        BackgroundJobState.FAILED,
        PRE_LABEL_RUN_ABANDONED,
    )
    first = labels(world)
    assert [len(ids) for ids in first] == [1, 0, 0]
    progress = world.job().progress
    assert [progress[asset] for asset in world.assets] == [
        AssetProgress.PRE_LABELED,
        AssetProgress.UNANNOTATED,
        AssetProgress.UNANNOTATED,
    ]

    world.pool.on_asset = None
    again = run_launch(world.workspace, launch, pool=world.pool)

    (resumed,) = again.items
    assert resumed.status is PreLabelJobStatus.COMPLETED
    assert resumed.run_id != row.id
    after = labels(world)
    assert after[0] == first[0]
    assert [len(ids) for ids in after] == [1, 1, 1]


def test_a_claimed_run_abandoned_then_stopped_is_not_handed_back(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere(monkeypatch)
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    queued, _ = enqueue_or_join(world.workspace, launch, launch.targets[0])
    abandoned: list[bool] = []

    def stop() -> bool:
        if world.job().progress[world.assets[0]] is not AssetProgress.PRE_LABELED:
            return False
        if not abandoned:
            abandon(world, the_live_row(world))
            abandoned.append(True)
        return True

    report = run_launch(world.workspace, launch, pool=world.pool, should_stop=stop)

    (item,) = report.items
    assert (item.status, item.run_id) == (PreLabelJobStatus.FAILED, queued.id)
    assert item.error is not None and item.error.code == SUPERSEDED
    (row,) = pre_label_rows(world.workspace)
    assert (row.id, row.state, row.error_code) == (
        queued.id,
        BackgroundJobState.FAILED,
        PRE_LABEL_RUN_ABANDONED,
    )


def test_a_run_refused_at_the_fence_records_no_statistics_for_the_refused_frame(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere(monkeypatch)
    at_the_nth_asset(world, 2, lambda: abandon(world, the_live_row(world)))
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)

    report = run_launch(world.workspace, launch, pool=world.pool)

    (item,) = report.items
    assert item.status is PreLabelJobStatus.FAILED and item.outcome is None
    assert report.statistics_by_project == {} and report.statistics_unavailable == 0
    (row,) = pre_label_rows(world.workspace)
    assert "statistics" not in row.result


def test_a_dispatched_run_abandoned_mid_run_writes_nothing_more_and_keeps_its_row(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere(monkeypatch)
    queued = enqueue(world)
    at_the_nth_asset(world, 2, lambda: abandon(world, the_live_row(world)))
    announced: list[BackgroundJobFailed] = []
    world.workspace.event_bus.subscribe(BackgroundJobFailed, announced.append)

    assert runner_of(world).drain() == 1

    stored = world.workspace.job_queue.get(queued.id)
    assert stored is not None
    assert stored.worker is not None and stored.worker.startswith("dispatcher:")
    assert (stored.state, stored.error_code) == (
        BackgroundJobState.FAILED,
        PRE_LABEL_RUN_ABANDONED,
    )
    assert [len(ids) for ids in labels(world)] == [1, 0, 0]
    assert announced == []
    assert [row.id for row in pre_label_rows(world.workspace)] == [queued.id]


def test_the_fence_holds_the_write_lock_until_the_frame_commits(world: Fixture) -> None:
    """Nothing can settle the row between a frame's fence check and its commit."""
    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    other = SqliteMetadataStore(world.workspace.root / "visionset.db", busy_timeout_ms=50)
    refused: list[Exception] = []

    def race(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        if refused or "SET worker=job.worker" not in statement:
            return
        row = the_live_row(world)
        assert row.worker is not None
        try:
            SqliteJobQueue(other).abandon(row.id, worker=row.worker, reason="racing")
        except WorkspaceBusy as exc:
            refused.append(exc)

    engine = world.workspace.metadata_store._engine  # type: ignore[attr-defined]  # noqa: SLF001
    event.listen(engine, "after_cursor_execute", race)
    try:
        report = run_launch(world.workspace, launch, pool=world.pool)
    finally:
        event.remove(engine, "after_cursor_execute", race)
        other.close()

    assert len(refused) == 1
    (item,) = report.items
    assert item.status is PreLabelJobStatus.COMPLETED
    assert [len(ids) for ids in labels(world)] == [1, 1, 1]


def test_a_run_abandoned_after_its_last_frame_tells_its_observer_it_failed(
    world: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    elsewhere(monkeypatch)
    told: list[tuple[BackgroundJobState, str | None, BaseException | None]] = []

    class Observer:
        def recorded(self, row: BackgroundJob) -> None:
            pass

        def settled(self, row: BackgroundJob, outcome: Any, error: BaseException | None) -> None:
            told.append((outcome.state, outcome.error_code, error))

    def progress(_batch: object, done: int, total: int) -> None:
        if done == total:
            abandon(world, the_live_row(world))

    launch = prepare_job_launch(world.workspace, world.job_id, asked(world), pool=world.pool)
    report = run_launch(
        world.workspace, launch, pool=world.pool, on_progress=progress, observer=Observer()
    )

    (item,) = report.items
    assert item.error is not None and item.error.code == SUPERSEDED
    ((state, code, error),) = told
    assert (state, code) == (BackgroundJobState.FAILED, SUPERSEDED)
    assert isinstance(error, PreLabelRunSuperseded)
    (row,) = pre_label_rows(world.workspace)
    assert (row.state, row.error_code) == (BackgroundJobState.FAILED, PRE_LABEL_RUN_ABANDONED)
    assert [len(ids) for ids in labels(world)] == [1, 1, 1]


def test_a_run_tagged_with_no_start_time_may_be_abandoned_though_its_pid_runs(
    world: Fixture,
) -> None:
    _kind, host, pid, _start, machine = owner_tag(INLINE_WORKER).split(":")
    owner = f"{INLINE_WORKER}:{host}:{pid}::{machine}"
    live = live_row(world, worker=owner)

    run = world.jobs.abandon_pre_label_run(world.job_id, run_id=live.id, owner=owner, confirm=True)

    assert (run.state, run.error_code) == (BackgroundJobState.FAILED, PRE_LABEL_RUN_ABANDONED)
