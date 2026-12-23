"""``init_workspace``, over the real server, with no workspace to begin with."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp._flow import call, error, payload

from visionset.kernel.services import WORKSPACE_ENV_VAR, WorkspaceService


@pytest.fixture
def target(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(root))
    return root


def test_a_tool_with_no_workspace_names_init_workspace(target: Path) -> None:
    refusal = error(call("list_projects"))
    assert refusal["code"] == "NOT_A_WORKSPACE"
    assert "init_workspace" in refusal["hint"]


def test_init_workspace_creates_it_and_the_next_call_uses_it(target: Path) -> None:
    created = payload(call("init_workspace", name="signs"))
    assert created == {"path": str(target.resolve()), "name": "signs"}
    assert payload(call("list_projects"))["items"] == []
    with WorkspaceService.open(target) as workspace:
        assert workspace.workspace.name == "signs"
