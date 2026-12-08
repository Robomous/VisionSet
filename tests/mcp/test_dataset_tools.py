"""``list_dataset_changes``: the trunk's log, as REST serves it, a page at a time."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.mcp._flow import call, error, payload, workspace
from tests.server._api import served_app
from tests.surfaces import _world

from visionset.kernel.services import TokenService, WorkspaceService

PROJECT = _world.PROJECT


@pytest.fixture()
def promoted(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> _world.World:
    world = _world.build(tmp_path / "ws", "promoted")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    return world


def _over_rest(world: _world.World, method: str, path: str) -> Any:
    with WorkspaceService.open(world.root) as service:
        secret = TokenService(service).create(f"dataset-tools-{uuid4().hex[:8]}").secret
    with TestClient(
        served_app(world.root), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        response = client.request(method, path)
    assert response.status_code < 300, response.text
    return response.json() if response.content else None


def test_the_log_is_the_rest_page(promoted: _world.World) -> None:
    _over_rest(promoted, "DELETE", f"/datasets/{promoted.dataset_id}/assets/{promoted.assets[0]}")
    served = _over_rest(promoted, "GET", f"/datasets/{promoted.dataset_id}/changes")
    listed = payload(call("list_dataset_changes", project=PROJECT))
    assert listed == served
    assert [one["operation"] for one in listed["items"]] == ["promote", "remove_asset"]
    assert listed["items"][1]["actor"] == "rest"


def test_the_log_pages_and_total_counts_all_of_it(promoted: _world.World) -> None:
    for asset in promoted.assets[:2]:
        _over_rest(promoted, "DELETE", f"/datasets/{promoted.dataset_id}/assets/{asset}")
    whole = payload(call("list_dataset_changes", project=PROJECT))
    page = payload(call("list_dataset_changes", project=PROJECT, limit=1, offset=1))
    assert page == {"items": whole["items"][1:2], "total": 3}
    assert payload(call("list_dataset_changes", project=PROJECT, offset=5)) == {
        "items": [],
        "total": 3,
    }


@pytest.mark.parametrize("limit", [0, 1001])
def test_a_limit_outside_the_bound_is_a_malformed_call(promoted: _world.World, limit: int) -> None:
    assert call("list_dataset_changes", project=PROJECT, limit=limit).is_error


def test_an_untouched_project_has_an_empty_log(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    workspace(monkeypatch, tmp_path)
    payload(call("create_project", name="road-signs"))
    assert payload(call("list_dataset_changes", project="road-signs")) == {
        "items": [],
        "total": 0,
    }


def test_an_unknown_project_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    workspace(monkeypatch, tmp_path)
    assert error(call("list_dataset_changes", project="nope"))["code"] == "PROJECT_NOT_FOUND"
