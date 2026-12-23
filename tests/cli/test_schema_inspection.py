"""``visionset schema show | compare | preview | list`` - reading schemas at a terminal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import SCHEMA_DOCUMENT, ok, payload, run
from tests.cli._rest import rest_get
from tests.surfaces import _world

from visionset.kernel.services import WORKSPACE_ENV_VAR

PROJECT = _world.PROJECT
WIDER = {"classes": [*SCHEMA_DOCUMENT["classes"], {"name": "lane", "geometries": ["polygon"]}]}


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def two_versions(tmp_path: Path) -> _world.World:
    world = _world.build(tmp_path / "ws", "schema")
    ok(world.root, "schema", "apply", str(_write(tmp_path, "wider", WIDER)), "-p", PROJECT)
    return world


def _write(directory: Path, name: str, document: dict) -> Path:
    path = directory / f"{name}.json"
    path.write_text(json.dumps(document))
    return path


def _error(world: _world.World, *argv: str) -> str:
    result = run(world.root, *argv, "--json")
    assert result.exit_code == 1, result.output
    code: str = json.loads(result.stdout)["error"]["code"]
    return code


def test_show_without_a_version_is_the_active_one(two_versions: _world.World) -> None:
    shown = payload(two_versions.root, "schema", "show", "-p", PROJECT)
    assert shown == rest_get(two_versions.root, f"/projects/{two_versions.project_id}/schema")
    assert shown["version"] == 2


def test_show_refuses_a_missing_version_and_a_missing_schema(
    two_versions: _world.World, tmp_path: Path
) -> None:
    assert _error(two_versions, "schema", "show", "-p", PROJECT, "--version", "9") == (
        "SCHEMA_NOT_FOUND"
    )
    bare = _world.build(tmp_path / "bare", "project")
    assert _error(bare, "schema", "show", "-p", PROJECT) == "SCHEMA_NOT_FOUND"


def test_preview_of_a_bad_file_is_a_usage_error(two_versions: _world.World, tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{")
    assert run(two_versions.root, "schema", "preview", str(broken), "-p", PROJECT).exit_code == 2
    assert (
        run(two_versions.root, "schema", "preview", str(tmp_path / "no"), "-p", PROJECT).exit_code
        == 2
    )


def test_a_person_reads_a_table(two_versions: _world.World) -> None:
    for argv in (("show",), ("compare", "1", "2")):
        result = run(two_versions.root, "schema", *argv, "-p", PROJECT)
        assert result.exit_code == 0 and result.stdout.strip(), result.output
