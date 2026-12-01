"""Tracked jobs in real ``spawn`` workers, against the real MLflow client and a recording server.

Needs the ``mlflow`` extra, so it runs in the ``tracking-smoke`` CI job and skips
elsewhere. What only this can show: concurrent workers each address their own run
by id, with no process-global active run to collide on, and a worker that dies
mid-run leaves a run the dispatcher can find and fail.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Iterator
from concurrent.futures import BrokenExecutor
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.fixtures.mlflow_server import MlflowServer, require_mlflow, serving_mlflow

from visionset.jobs import HandlerRef, JobRunner, _tracking, register
from visionset.jobs._tracking import AttemptTracking
from visionset.jobs._worker import execute
from visionset.jobs.runner import _spawn_pool
from visionset.kernel.domain import BackgroundJobSpec, BackgroundJobState
from visionset.kernel.errors import BatchNotFound
from visionset.kernel.services import WorkspaceService
from visionset.tracking import tracking_settings

SETTLE_TIMEOUT_S = 120.0
SECRET = "/home/someone/secret-dir"


def overlapping(workspace_root: Path, payload: dict[str, Any], reporter: Any) -> dict[str, Any]:
    """Waits until another worker is inside a job too, so the runs are open together."""
    marks = Path(str(payload["marks"]))
    (marks / f"{os.getpid()}-{time.monotonic_ns()}").write_text("")
    deadline = time.monotonic() + SETTLE_TIMEOUT_S / 4
    while len({mark.name.split("-")[0] for mark in marks.iterdir()}) < 2:
        assert time.monotonic() < deadline, "no second worker arrived"
        time.sleep(0.01)
    time.sleep(0.2)
    if payload.get("refuse"):
        raise BatchNotFound(SECRET)
    reporter.report(processed=1, total=1)
    return {}


def dies(workspace_root: Path, payload: dict[str, Any], reporter: Any) -> dict[str, Any]:
    assert _tracking.flush(30)
    os._exit(1)


def holds_until_cancelled(
    workspace_root: Path, payload: dict[str, Any], reporter: Any
) -> dict[str, Any]:
    Path(str(payload["marker"])).write_text("")
    deadline = time.monotonic() + SETTLE_TIMEOUT_S / 4
    while not reporter.is_cancelled():
        assert time.monotonic() < deadline, "the cancel never reached the worker"
        time.sleep(0.01)
    return {}


def dies_once(workspace_root: Path, payload: dict[str, Any], reporter: Any) -> dict[str, Any]:
    died = Path(str(payload["died"]))
    if not died.exists():
        died.write_text("")
        assert _tracking.flush(30)
        os._exit(1)
    reporter.report(processed=1, total=1)
    return {}


OVERLAPPING = "test.tracked_overlapping"
DIES = "test.tracked_dies"
HOLDS = "test.tracked_holds_until_cancelled"
DIES_ONCE = "test.tracked_dies_once"
register(HandlerRef(type=OVERLAPPING, func=f"{__name__}:overlapping"))
register(HandlerRef(type=DIES, func=f"{__name__}:dies"))
register(HandlerRef(type=HOLDS, func=f"{__name__}:holds_until_cancelled"))
register(HandlerRef(type=DIES_ONCE, func=f"{__name__}:dies_once"))


@pytest.fixture()
def server(monkeypatch: pytest.MonkeyPatch) -> Iterator[MlflowServer]:
    require_mlflow()
    with serving_mlflow() as running:
        monkeypatch.setenv("VISIONSET_MLFLOW_ENABLED", "true")
        monkeypatch.setenv("MLFLOW_TRACKING_URI", running.url)
        monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
        tracking_settings.cache_clear()
        _tracking._TRACKERS.clear()
        yield running
        assert _tracking.flush(30)
        _tracking._TRACKERS.clear()
        tracking_settings.cache_clear()


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws")
    yield made
    made.close()


def _wait_for(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + SETTLE_TIMEOUT_S
    while not condition():
        assert time.monotonic() < deadline, what
        time.sleep(0.02)


def _run_until(
    workspace: WorkspaceService,
    done: Callable[[], bool],
    workers: int,
    *,
    progress_interval_s: float = 0.5,
    during: Callable[[], None] | None = None,
) -> None:
    runner = JobRunner(
        workspace.job_queue,
        workspace.root,
        workers=workers,
        poll_interval_s=0.05,
        progress_min_interval_s=progress_interval_s,
        tracking=tracking_settings(),
    )
    runner.start()
    try:
        runner.wake()
        if during is not None:
            during()
        deadline = time.monotonic() + SETTLE_TIMEOUT_S
        while time.monotonic() < deadline and not done():
            time.sleep(0.05)
    finally:
        # Stopping the pool is what lets each worker flush its deliveries on exit.
        runner.stop(timeout=SETTLE_TIMEOUT_S)


def _run_until_settled(
    workspace: WorkspaceService, job_ids: list[UUID], workers: int
) -> dict[UUID, Any]:
    def done() -> bool:
        rows = [workspace.job_queue.get(job_id) for job_id in job_ids]
        return all(row is not None and row.settled for row in rows)

    _run_until(workspace, done, workers)
    return {job_id: workspace.job_queue.get(job_id) for job_id in job_ids}


def test_concurrent_spawned_workers_each_record_their_own_run(
    server: MlflowServer, workspace: WorkspaceService, tmp_path: Path
) -> None:
    marks = tmp_path / "marks"
    marks.mkdir()
    jobs = [
        workspace.job_queue.enqueue(
            BackgroundJobSpec(
                type=OVERLAPPING, payload={"marks": str(marks), "refuse": index % 3 == 0}
            )
        )
        for index in range(6)
    ]

    rows = _run_until_settled(workspace, [job.id for job in jobs], workers=3)

    assert len({mark.name.split("-")[0] for mark in marks.iterdir()}) > 1

    runs = list(server.runs.values())
    assert len(runs) == len(jobs)
    by_job = {run.tags["visionset.job_id"]: run for run in runs}
    assert set(by_job) == {str(job.id) for job in jobs}
    assert len({run.tags["visionset.execution_id"] for run in runs}) == len(jobs)
    for job in jobs:
        row, run = rows[job.id], by_job[str(job.id)]
        assert run.updates == 1
        if job.payload["refuse"]:
            assert row.state is BackgroundJobState.FAILED
            assert (run.status, run.tags["visionset.error_code"]) == ("FAILED", "BATCH_NOT_FOUND")
        else:
            assert row.state is BackgroundJobState.SUCCEEDED
            assert run.status == "FINISHED"
            assert run.metrics["processed_count"] == 1.0
        assert run.tags["visionset.job_type"] == OVERLAPPING
        assert run.metrics["duration_seconds"] >= 0.2

    sent = repr([(seen.path, seen.body) for seen in server.requests])
    assert SECRET not in sent
    assert str(marks) not in sent


def test_a_worker_that_dies_mid_run_has_its_run_failed_by_the_dispatcher(
    server: MlflowServer, workspace: WorkspaceService
) -> None:
    job = workspace.job_queue.enqueue(BackgroundJobSpec(type=DIES, payload={}))

    rows = _run_until_settled(workspace, [job.id], workers=1)

    assert rows[job.id].state is BackgroundJobState.FAILED
    assert _tracking.flush(30)
    [run] = server.runs.values()
    assert run.tags["visionset.job_id"] == str(job.id)
    assert run.status == "FAILED"
    assert run.tags["visionset.reconciled"] == "worker_lost"


def test_a_cancel_reaches_a_spawned_worker_and_its_run_is_killed(
    server: MlflowServer, workspace: WorkspaceService, tmp_path: Path
) -> None:
    marker = tmp_path / "inside"
    job = workspace.job_queue.enqueue(
        BackgroundJobSpec(type=HOLDS, payload={"marker": str(marker)})
    )

    def cancel_once_inside() -> None:
        _wait_for(marker.exists, "the worker never entered the handler")
        workspace.job_queue.request_cancel(job.id)

    def settled() -> bool:
        row = workspace.job_queue.get(job.id)
        return row is not None and row.settled

    _run_until(workspace, settled, workers=1, progress_interval_s=0.05, during=cancel_once_inside)

    row = workspace.job_queue.get(job.id)
    assert row is not None and row.state is BackgroundJobState.CANCELLED
    assert _tracking.flush(30)
    [run] = server.runs.values()
    assert run.tags["visionset.job_id"] == str(job.id)
    assert run.status == "KILLED"
    assert run.tags["visionset.job_state"] == "cancelled"
    assert run.updates == 1


def test_an_idempotent_job_orphaned_by_a_dead_worker_is_retried_in_a_new_worker(
    server: MlflowServer, workspace: WorkspaceService, tmp_path: Path
) -> None:
    died = tmp_path / "died"
    payload: dict[str, Any] = {"died": str(died)}
    job = workspace.job_queue.enqueue(
        BackgroundJobSpec(type=DIES_ONCE, payload=payload, idempotent=True)
    )
    claimed = workspace.job_queue.claim("a server that then died")
    assert claimed is not None and claimed.id == job.id
    first_execution = uuid4()
    pool = _spawn_pool(1)
    try:
        future = pool.submit(
            execute,
            HandlerRef(type=DIES_ONCE, func=f"{__name__}:dies_once"),
            workspace.root,
            job.id,
            payload,
            0.5,
            AttemptTracking(
                settings=tracking_settings(),
                execution_id=first_execution,
                job_id=job.id,
                job_type=DIES_ONCE,
                attempt=claimed.attempt,
            ),
        )
        with pytest.raises(BrokenExecutor):
            future.result(timeout=SETTLE_TIMEOUT_S)
    finally:
        pool.shutdown(wait=True)
    assert died.exists()

    def retried() -> bool:
        others = [row for row in workspace.job_queue.list() if row.id != job.id]
        return bool(others) and others[0].settled

    _run_until(workspace, retried, workers=1)

    [retry] = [row for row in workspace.job_queue.list() if row.id != job.id]
    original = workspace.job_queue.get(job.id)
    assert original is not None and original.state is BackgroundJobState.FAILED
    assert retry.state is BackgroundJobState.SUCCEEDED
    assert _tracking.flush(30)
    by_job = {run.tags["visionset.job_id"]: run for run in server.runs.values()}
    assert set(by_job) == {str(job.id), str(retry.id)}
    first, second = by_job[str(job.id)], by_job[str(retry.id)]
    assert first.tags["visionset.execution_id"] == str(first_execution)
    assert second.tags["visionset.execution_id"] != str(first_execution)
    assert (first.status, first.tags["visionset.reconciled"]) == ("FAILED", "server_restart")
    assert second.status == "FINISHED"
    assert "visionset.reconciled" not in second.tags
    assert (first.tags["visionset.attempt"], second.tags["visionset.attempt"]) == ("1", "1")
