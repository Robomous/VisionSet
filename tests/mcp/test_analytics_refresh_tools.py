"""The answer refresh and promotion as an agent calls them."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.kernel.test_analytics_refresh import _more
from tests.kernel.test_analytics_service import _seeded
from tests.mcp._flow import call, payload

from visionset.kernel.services import WORKSPACE_ENV_VAR, WorkspaceService


def test_promoting_here_queues_and_refreshes_nothing_until_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    batch_id, _job = _more(fixture, tmp_path)
    root, project = fixture.workspace.root, fixture.project.name
    fixture.workspace.close()
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(root))

    promoted = payload(call("promote_batch", batch_id=str(batch_id)))

    assert promoted["total"] == 1
    with WorkspaceService.open(root) as workspace:
        assert workspace.job_queue.list() == []
    assert payload(call("get_analytics_refresh", project=project))["kept"] == 0

    done = payload(call("refresh_analytics", project=project))

    assert done["computed"] == done["answers"]
    assert payload(call("get_analytics_refresh", project=project))["current"] is True
