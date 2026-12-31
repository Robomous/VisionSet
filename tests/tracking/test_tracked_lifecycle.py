"""Tracking changes nothing a dataset is measured or exported as.

The lifecycle world's refresh and filtered export run as background jobs through the real MLflow
client, against a server that answers and one that is not there, and are compared with the same
jobs untracked. Needs the ``mlflow`` extra, so it runs in the ``tracking-smoke`` CI job.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.lifecycle import EXPORT_FORMAT, SIGNS_ONLY, Lifecycle, lifecycle_stages
from tests.fixtures.mlflow_server import closed_port, require_mlflow, serving_mlflow
from tests.fixtures.tracking import runner_for, settled

from visionset.jobs import _tracking, export
from visionset.jobs.context import close_workspaces
from visionset.kernel.domain import BackgroundJobSpec, BackgroundJobState
from visionset.kernel.services import EXPORTS_DIRNAME, AnalyticsRefreshService
from visionset.kernel.services._analytics_answers import KEPT_QUERIES
from visionset.tracking import tracking_settings


@pytest.fixture(scope="module")
def released(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Lifecycle]:
    require_mlflow()
    stages = lifecycle_stages(tmp_path_factory.mktemp("lifecycle"))
    yield stages["released"]
    for world in stages.values():
        world.workspace.close()


@pytest.fixture(autouse=True)
def fresh_trackers() -> Iterator[None]:
    _tracking._TRACKERS.clear()
    yield
    assert _tracking.flush(30)
    _tracking._TRACKERS.clear()


@dataclass
class Outcome:
    answers: list[dict[str, Any]]
    files: dict[str, bytes]


def _run_jobs(released: Lifecycle, root: Path) -> Outcome:
    """Refresh the dataset's answers and export v1's signs, as the environment tracks them."""
    tracking_settings.cache_clear()
    world = released.copy(root)
    try:
        queue, release_id = world.workspace.job_queue, world.releases["v1"].id
        payload = export.payload_for(
            release_id, EXPORT_FORMAT, target=None, allow_lossy=True, class_selection=SIGNS_ONLY
        )
        refreshing = AnalyticsRefreshService(world.workspace)
        jobs = [
            refreshing.launch(world.dataset_id),
            queue.enqueue(BackgroundJobSpec(type=export.JOB_TYPE, payload=payload)),
        ]
        runner_for(world.workspace, tracking_settings()).drain()
        rows = [settled(world.workspace, job.id) for job in jobs]
        assert [row.state for row in rows] == [BackgroundJobState.SUCCEEDED] * 2
        assert refreshing.status(world.dataset_id).kept == len(KEPT_QUERIES)
        answers = [
            world.query(metric, group_by=grouping).model_dump(exclude={"scope": {"computed_at"}})
            for metric, grouping in KEPT_QUERIES
        ]
        written = root / EXPORTS_DIRNAME / str(release_id) / EXPORT_FORMAT
        files = {
            str(path.relative_to(written)): path.read_bytes()
            for path in written.rglob("*")
            if path.is_file()
        }
        return Outcome(answers, files)
    finally:
        close_workspaces()
        world.workspace.close()


def test_a_tracked_refresh_and_export_come_to_what_untracked_ones_do(
    released: Lifecycle,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    untracked = _run_jobs(released, tmp_path / "untracked")
    assert len(untracked.files) == 12

    monkeypatch.setenv("VISIONSET_MLFLOW_ENABLED", "true")
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    with serving_mlflow() as server:
        monkeypatch.setenv("MLFLOW_TRACKING_URI", server.url)
        served = _run_jobs(released, tmp_path / "served")
    assert {run.name: run.status for run in server.runs.values()} == {
        "analytics.refresh_answers": "FINISHED",
        "export.release": "FINISHED",
    }

    _tracking._TRACKERS.clear()
    caplog.clear()
    monkeypatch.setenv("MLFLOW_TRACKING_URI", closed_port())
    unreachable = _run_jobs(released, tmp_path / "unreachable")
    assert "visionset.tracking" in {record.name for record in caplog.records}

    assert served == unreachable == untracked
