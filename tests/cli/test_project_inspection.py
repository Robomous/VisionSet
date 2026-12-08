"""``visionset project show | dataset | stats | progress`` - reading a project at a terminal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import payload, run
from tests.cli._rest import rest_get
from tests.surfaces import _world

from visionset.kernel.services import WORKSPACE_ENV_VAR

PROJECT = _world.PROJECT


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def promoted(tmp_path: Path) -> _world.World:
    return _world.build(tmp_path / "ws", "promoted")


def test_show_equals_the_rest_project(promoted: _world.World) -> None:
    shown = payload(promoted.root, "project", "show", PROJECT)
    assert shown == rest_get(promoted.root, f"/projects/{promoted.project_id}")
    assert payload(promoted.root, "project", "show", str(promoted.project_id)) == shown


def test_the_dataset_is_the_projects_one_dataset(promoted: _world.World) -> None:
    shown = payload(promoted.root, "project", "dataset", PROJECT)
    assert shown == rest_get(promoted.root, f"/projects/{promoted.project_id}/dataset")
    assert shown["id"] == str(promoted.dataset_id)


def test_stats_equal_rest_and_stay_distinct_from_the_datasets(promoted: _world.World) -> None:
    shown = payload(promoted.root, "project", "stats", PROJECT)
    assert shown == rest_get(promoted.root, f"/projects/{promoted.project_id}/stats")
    assert shown["asset_count"] == _world.IMAGES
    assert "project_id" in shown
    assert "dataset_id" not in shown
    dataset = payload(promoted.root, "dataset", "stats", "--project", PROJECT)
    assert "dataset_id" in dataset and "class_count" not in dataset


def test_stats_count_ingested_assets_the_trunk_has_not_promoted(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "open")
    assert payload(world.root, "project", "stats", PROJECT)["asset_count"] == _world.IMAGES
    assert payload(world.root, "dataset", "stats", "--project", PROJECT)["asset_count"] == 0


def test_stats_of_an_empty_project_are_zero_not_null(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "project")
    shown = payload(world.root, "project", "stats", PROJECT)
    assert (shown["asset_count"], shown["annotated_pct"], shown["classes"]) == (0, 0.0, [])
    assert shown["last_ingest_at"] is None


def test_progress_equals_rest_and_lists_every_state(promoted: _world.World) -> None:
    shown = payload(promoted.root, "project", "progress", PROJECT)
    assert shown == rest_get(promoted.root, f"/projects/{promoted.project_id}/progress")
    assert shown["total"] == _world.IMAGES


def test_progress_of_a_project_with_no_batches_is_all_zeros(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "project")
    shown = payload(world.root, "project", "progress", PROJECT)
    assert set(shown.values()) == {0}


@pytest.mark.parametrize("command", ["show", "dataset", "stats", "progress"])
def test_an_unknown_project_exits_one_with_its_code(tmp_path: Path, command: str) -> None:
    world = _world.build(tmp_path / "ws", "project")
    result = run(world.root, "project", command, "nope", "--json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "PROJECT_NOT_FOUND"


@pytest.mark.parametrize("command", ["show", "dataset", "stats", "progress"])
def test_a_person_reads_a_table(promoted: _world.World, command: str) -> None:
    result = run(promoted.root, "project", command, PROJECT)
    assert result.exit_code == 0, result.output
    assert result.stdout.strip()
