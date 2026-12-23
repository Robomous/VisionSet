"""``create_project`` / ``list_projects`` / ``get_project`` / ``delete_project``."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.mcp._flow import call, call_destructive, error, payload, project, workspace

from visionset.kernel.services import ProjectService, WorkspaceService


def test_creating_a_project_returns_it_with_the_dataset_that_is_its_trunk(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    workspace(monkeypatch, tmp_path)
    result = payload(call("create_project", name="road-signs", description="signage"))
    assert result["project"]["name"] == "road-signs"
    assert result["project"]["description"] == "signage"
    # The dataset id is folded in precisely so an agent never has to fetch it.
    assert result["dataset"]["project_id"] == result["project"]["id"]


def test_a_project_is_reachable_by_name_in_any_case_and_by_id(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    named = project(monkeypatch, tmp_path)
    by_name = payload(call("get_project", project=named))
    by_id = payload(call("get_project", project=by_name["project"]["id"]))
    assert by_name == by_id
    assert payload(call("get_project", project=named.upper())) == by_name


def test_delete_without_confirm_changes_nothing_and_names_the_flag(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "ws"
    named = project(monkeypatch, tmp_path)
    refusal = error(call_destructive("delete_project", project=named))
    assert refusal["retry_with"] == "confirm"
    # The refusal is only worth anything if the project is still there afterwards.
    with WorkspaceService.open(root) as service:
        assert [p.name for p in ProjectService(service).list()] == [named]


def test_no_workspace_configured_is_refused_with_a_remedy_a_client_can_act_on(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # The kernel's own sentence ends in "use WorkspaceService.init", a Python call
    # an agent cannot make; the hint names what whoever configured the server has
    # to do instead.
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(tmp_path / "nothing-here"))
    monkeypatch.chdir(tmp_path)
    refusal = error(call("list_projects"))
    assert "VISIONSET_WORKSPACE" in (refusal["hint"] or "")
    assert "visionset mcp --workspace" in (refusal["hint"] or "")
