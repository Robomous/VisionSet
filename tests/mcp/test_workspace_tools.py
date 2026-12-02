"""``init_workspace``, over the real server, with no workspace to begin with."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp._flow import call, error, payload

from visionset.kernel.services import DB_FILENAME, WORKSPACE_ENV_VAR, WorkspaceService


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


def test_the_name_defaults_to_the_directory(target: Path) -> None:
    assert payload(call("init_workspace"))["name"] == "ws"


def test_a_workspace_that_exists_is_not_replaced(target: Path) -> None:
    WorkspaceService.init(target).close()
    refusal = error(call("init_workspace"))
    assert refusal["code"] == "WORKSPACE_ALREADY_EXISTS"


def test_a_directory_with_content_is_refused_and_left_alone(target: Path) -> None:
    target.mkdir()
    (target / "notes.txt").write_text("keep")
    refusal = error(call("init_workspace"))
    assert refusal["code"] == "WORKSPACE_NOT_EMPTY"
    assert not (target / DB_FILENAME).exists()
    assert (target / "notes.txt").read_text() == "keep"
