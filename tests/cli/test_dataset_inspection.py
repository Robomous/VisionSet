"""``visionset dataset show | stats | assets | annotations`` - reading the curated trunk."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import ok, payload, run
from tests.surfaces import _world

from visionset.kernel.services import WORKSPACE_ENV_VAR

PROJECT = _world.PROJECT


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def released(tmp_path: Path) -> _world.World:
    return _world.build(tmp_path / "ws", "released")


def _error(world: _world.World, *argv: str) -> str:
    result = run(world.root, *argv, "--json")
    assert result.exit_code == 1, result.output
    code: str = json.loads(result.stdout)["error"]["code"]
    return code


def test_an_asset_of_another_projects_dataset_is_not_in_this_one(released: _world.World) -> None:
    ok(released.root, "project", "create", "other")
    code = _error(released, "dataset", "annotations", str(released.assets[0]), "-p", "other")
    assert code == "ASSET_NOT_IN_DATASET"
    assert payload(released.root, "dataset", "assets", "-p", "other") == {"items": [], "total": 0}


def test_a_person_reads_tables_and_a_malformed_asset_id_is_a_usage_error(
    released: _world.World,
) -> None:
    for command in ("show", "stats", "assets"):
        assert ok(released.root, "dataset", command, "-p", PROJECT).strip(), command
    assert run(released.root, "dataset", "annotations", "x", "-p", PROJECT).exit_code == 2
