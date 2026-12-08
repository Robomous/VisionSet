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
NARROWER = {"classes": [{"name": "lane", "geometries": ["polygon"]}]}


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


def test_list_equals_the_rest_page(two_versions: _world.World) -> None:
    shown = payload(two_versions.root, "schema", "list", "-p", PROJECT)
    assert shown == rest_get(
        two_versions.root, f"/projects/{two_versions.project_id}/schema/versions"
    )
    assert [v["version"] for v in shown["items"]] == [1, 2]


def test_list_of_a_project_with_no_schema_is_an_empty_page(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "project")
    assert payload(world.root, "schema", "list", "-p", PROJECT) == {"items": [], "total": 0}


def test_show_without_a_version_is_the_active_one(two_versions: _world.World) -> None:
    shown = payload(two_versions.root, "schema", "show", "-p", PROJECT)
    assert shown == rest_get(two_versions.root, f"/projects/{two_versions.project_id}/schema")
    assert shown["version"] == 2


def test_show_with_a_version_is_that_version(two_versions: _world.World) -> None:
    shown = payload(two_versions.root, "schema", "show", "-p", PROJECT, "--version", "1")
    assert shown == rest_get(
        two_versions.root, f"/projects/{two_versions.project_id}/schema/versions/1"
    )
    assert len(shown["classes"]) == 1


def test_show_refuses_a_missing_version_and_a_missing_schema(
    two_versions: _world.World, tmp_path: Path
) -> None:
    assert _error(two_versions, "schema", "show", "-p", PROJECT, "--version", "9") == (
        "SCHEMA_NOT_FOUND"
    )
    bare = _world.build(tmp_path / "bare", "project")
    assert _error(bare, "schema", "show", "-p", PROJECT) == "SCHEMA_NOT_FOUND"


def test_compare_equals_rest_in_both_directions(two_versions: _world.World) -> None:
    for first, second in (("1", "2"), ("2", "1")):
        shown = payload(two_versions.root, "schema", "compare", first, second, "-p", PROJECT)
        assert shown == rest_get(
            two_versions.root,
            f"/projects/{two_versions.project_id}/schema/compare",
            **{"from": first, "to": second},
        )
    assert payload(two_versions.root, "schema", "compare", "2", "1", "-p", PROJECT)[
        "is_destructive"
    ]
    assert not payload(two_versions.root, "schema", "compare", "1", "1", "-p", PROJECT)["changes"]


def test_compare_with_a_missing_version_is_refused(two_versions: _world.World) -> None:
    assert _error(two_versions, "schema", "compare", "1", "7", "-p", PROJECT) == "SCHEMA_NOT_FOUND"


def test_preview_classifies_without_writing(two_versions: _world.World, tmp_path: Path) -> None:
    proposal = _write(tmp_path, "narrower", NARROWER)
    shown = payload(two_versions.root, "schema", "preview", str(proposal), "-p", PROJECT)
    assert shown["diff"]["is_destructive"] is True
    assert shown["is_refused"] is False
    assert payload(two_versions.root, "schema", "list", "-p", PROJECT)["total"] == 2


def test_preview_reports_the_blockers_a_flag_cannot_lift(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "promoted")
    proposal = _write(tmp_path, "narrower", NARROWER)
    shown = payload(world.root, "schema", "preview", str(proposal), "-p", PROJECT)
    assert shown["is_refused"] is True
    assert shown["blockers"][0]["label_class"] == "sign"
    refused = run(
        world.root, "schema", "apply", str(proposal), "-p", PROJECT, "--allow-destructive"
    )
    assert refused.exit_code == 1


def test_preview_of_an_additive_proposal_is_harmless(
    two_versions: _world.World, tmp_path: Path
) -> None:
    proposal = _write(tmp_path, "same", WIDER)
    shown = payload(two_versions.root, "schema", "preview", str(proposal), "-p", PROJECT)
    assert not shown["diff"]["is_destructive"] and shown["blockers"] == []


def test_preview_of_a_bad_file_is_a_usage_error(two_versions: _world.World, tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{")
    assert run(two_versions.root, "schema", "preview", str(broken), "-p", PROJECT).exit_code == 2
    assert (
        run(two_versions.root, "schema", "preview", str(tmp_path / "no"), "-p", PROJECT).exit_code
        == 2
    )


@pytest.mark.parametrize("command", [["show"], ["compare", "1", "2"]])
def test_an_unknown_project_exits_one(two_versions: _world.World, command: list[str]) -> None:
    assert _error(two_versions, "schema", *command, "-p", "nope") == "PROJECT_NOT_FOUND"


def test_a_person_reads_a_table(two_versions: _world.World) -> None:
    for argv in (("show",), ("compare", "1", "2")):
        result = run(two_versions.root, "schema", *argv, "-p", PROJECT)
        assert result.exit_code == 0 and result.stdout.strip(), result.output
