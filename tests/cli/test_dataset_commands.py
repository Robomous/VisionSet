"""``visionset dataset remove-asset`` and ``changes`` - curating the trunk at a terminal."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import ok, payload, run
from tests.server._api import served_app
from tests.surfaces import _world

from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    AnnotationService,
    DatasetService,
    IngestService,
    ReleaseService,
    TokenService,
    WorkspaceService,
)

PROJECT = _world.PROJECT


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def released(tmp_path: Path) -> _world.World:
    """A promoted, labeled trunk with release ``v1`` published from it."""
    return _world.build(tmp_path / "ws", "released")


def _members(world: _world.World) -> list[Any]:
    assert world.dataset_id is not None
    with WorkspaceService.open(world.root) as service:
        return [asset.id for asset in DatasetService(service).assets(world.dataset_id)]


def _blobs(root: Path) -> list[Path]:
    return sorted(p for p in (root / "blobs").rglob("*") if p.is_file())


def _rest_changes(world: _world.World) -> dict[str, Any]:
    with WorkspaceService.open(world.root) as service:
        secret = TokenService(service).create("dataset-changes").secret
    with TestClient(
        served_app(world.root), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        response = client.get(f"/datasets/{world.dataset_id}/changes")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


# --- remove-asset --------------------------------------------------------------


def test_remove_asset_takes_membership_and_nothing_else(released: _world.World) -> None:
    root, gone = released.root, released.assets[0]
    assert released.job_id is not None and released.release_id is not None
    assert released.dataset_id is not None and released.project_id is not None
    with WorkspaceService.open(root) as service:
        labels = AnnotationService(service).for_asset(released.job_id, gone)
        frozen = ReleaseService(service).member_asset_ids(released.dataset_id, released.release_id)
    blobs = _blobs(root)
    assert labels and gone in frozen

    removed = payload(root, "dataset", "remove-asset", str(gone), "--project", PROJECT)

    assert removed == {
        "dataset_id": str(released.dataset_id),
        "asset_id": str(gone),
        "removed": True,
    }
    assert gone not in _members(released)
    with WorkspaceService.open(root) as service:
        assert IngestService(service).asset(released.project_id, gone).id == gone
        assert AnnotationService(service).for_asset(released.job_id, gone) == labels
        assert (
            ReleaseService(service).member_asset_ids(released.dataset_id, released.release_id)
            == frozen
        )
    assert _blobs(root) == blobs


def test_removing_a_non_member_changes_nothing_and_exits_zero(released: _world.World) -> None:
    before = _members(released)
    log = payload(released.root, "dataset", "changes", "--project", PROJECT)["total"]
    result = run(released.root, "dataset", "remove-asset", str(uuid4()), "--project", PROJECT)
    assert result.exit_code == 0, result.output
    assert "nothing changed" in result.stderr
    assert _members(released) == before
    assert payload(released.root, "dataset", "changes", "--project", PROJECT)["total"] == log


def test_removing_twice_reports_the_second_as_a_no_op(released: _world.World) -> None:
    asset = str(released.assets[1])
    argv = ("dataset", "remove-asset", asset, "--project", PROJECT)
    assert payload(released.root, *argv)["removed"] is True
    assert payload(released.root, *argv)["removed"] is False


def test_remove_asset_of_an_unknown_project_exits_one(released: _world.World) -> None:
    result = run(released.root, "dataset", "remove-asset", str(uuid4()), "-p", "nope", "--json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "PROJECT_NOT_FOUND"


def test_a_malformed_asset_id_is_a_usage_error(released: _world.World) -> None:
    assert run(released.root, "dataset", "remove-asset", "x", "-p", PROJECT).exit_code == 2


# --- changes -------------------------------------------------------------------


def test_an_untouched_dataset_has_an_empty_log(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "schema")
    assert payload(world.root, "dataset", "changes", "--project", PROJECT) == {
        "items": [],
        "total": 0,
    }


def test_changes_are_oldest_first_and_name_the_cli(released: _world.World) -> None:
    gone = str(released.assets[0])
    ok(released.root, "dataset", "remove-asset", gone, "--project", PROJECT)
    log = payload(released.root, "dataset", "changes", "--project", PROJECT)
    assert log["total"] == 2
    promote, removal = log["items"]
    assert promote["operation"] == "promote"
    assert promote["subject_ids"][0] == str(released.batch_id)
    assert (removal["operation"], removal["subject_ids"], removal["actor"]) == (
        "remove_asset",
        [gone],
        "cli",
    )


def test_changes_page_with_limit_and_offset(released: _world.World) -> None:
    for asset in released.assets[:2]:
        ok(released.root, "dataset", "remove-asset", str(asset), "--project", PROJECT)
    whole = payload(released.root, "dataset", "changes", "--project", PROJECT)
    page = payload(
        released.root, "dataset", "changes", "-p", PROJECT, "--limit", "1", "--offset", "1"
    )
    assert page == {"items": whole["items"][1:2], "total": 3}
    past = payload(released.root, "dataset", "changes", "-p", PROJECT, "--offset", "9")
    assert past == {"items": [], "total": 3}


@pytest.mark.parametrize("limit", ["0", "1001"])
def test_a_limit_outside_the_bound_is_a_usage_error(released: _world.World, limit: str) -> None:
    result = run(released.root, "dataset", "changes", "-p", PROJECT, "--limit", limit)
    assert result.exit_code == 2, result.output


def test_changes_say_when_there_is_another_page(released: _world.World) -> None:
    ok(released.root, "dataset", "remove-asset", str(released.assets[0]), "--project", PROJECT)
    result = run(released.root, "dataset", "changes", "-p", PROJECT, "--limit", "1")
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[0].split()[:3] == ["OCCURRED", "OPERATION", "ACTOR"]
    assert len(result.stdout.splitlines()) == 2
    assert "--offset 1" in result.stderr


def test_the_changes_document_is_the_rest_page(released: _world.World) -> None:
    ok(released.root, "dataset", "remove-asset", str(released.assets[0]), "--project", PROJECT)
    assert payload(released.root, "dataset", "changes", "--project", PROJECT) == _rest_changes(
        released
    )
