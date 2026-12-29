"""The answer refresh at a terminal: what it prints, Ctrl-C, and promoting without one."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import ok, run
from tests.kernel.test_analytics_refresh import _more
from tests.kernel.test_analytics_service import _seeded

from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    WorkspaceService,
    analytics_refresh_service,
)

REFRESH = ("dataset", "refresh-analytics", "--project", "conformance")
STATUS = ("dataset", "analytics-refresh", "--project", "conformance")


@pytest.fixture
def seeded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    fixture, _ = _seeded(tmp_path)
    batch_id, _job = _more(fixture, tmp_path)
    root = fixture.workspace.root
    name = fixture.project.name
    assert name == REFRESH[-1]
    fixture.workspace.close()
    return root, str(batch_id)


def test_a_person_reads_what_is_kept_and_progress_stays_off_stdout(
    seeded: tuple[Path, str],
) -> None:
    root, _ = seeded
    assert "0 of " in ok(root, *STATUS)

    first = run(root, *REFRESH)
    assert first.exit_code == 0, first.output
    assert "computed now, 0 already kept." in first.stdout
    assert "Refreshing " in first.stderr

    assert "0 computed now" in ok(root, *REFRESH)
    assert "; refreshed since the dataset last changed." in ok(root, *STATUS)


def test_ctrl_c_exits_one_and_keeps_nothing(
    seeded: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = seeded
    measured = analytics_refresh_service._measured

    def interrupted(*args: Any) -> Any:
        os.kill(os.getpid(), signal.SIGINT)
        return measured(*args)

    monkeypatch.setattr(analytics_refresh_service, "_measured", interrupted)
    before = signal.getsignal(signal.SIGINT)

    stopped = run(root, *REFRESH, "--json")

    assert stopped.exit_code == 1, stopped.output
    assert "no answer was kept" in stopped.stderr
    assert json.loads(stopped.stdout)["stopped_early"] is True
    assert json.loads(ok(root, *STATUS, "--json"))["kept"] == 0
    assert signal.getsignal(signal.SIGINT) is before


def test_promoting_here_queues_and_refreshes_nothing(seeded: tuple[Path, str]) -> None:
    root, batch_id = seeded

    ok(root, "batch", "promote", batch_id)

    with WorkspaceService.open(root) as workspace:
        assert workspace.job_queue.list() == []
    assert json.loads(ok(root, *STATUS, "--json"))["kept"] == 0
