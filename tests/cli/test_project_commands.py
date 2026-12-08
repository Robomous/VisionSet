"""``visionset project`` — creating, listing, and being addressable by name.

Name-or-id addressing is exercised here rather than in ``_resolve``'s own module,
because what matters is that a *command* accepts both.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import ok, payload, plain, published_release, run, workspace

from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _stored(root: Path) -> list[str]:
    with WorkspaceService.open(root) as service:
        return [p.name for p in ProjectService(service).list()]


# --- create ------------------------------------------------------------------


def test_create_writes_the_project(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    assert _stored(root) == ["road-signs"]


def test_the_new_id_is_the_only_thing_on_stdout(root: Path) -> None:
    result = run(root, "project", "create", "road-signs")
    assert result.stdout.strip().count("\n") == 0
    assert "Created project" in result.stderr


def test_create_carries_a_description(root: Path) -> None:
    assert (
        payload(root, "project", "create", "x", "--description", "field trial")["description"]
        == "field trial"
    )


def test_a_blank_name_exits_one(root: Path) -> None:
    result = run(root, "project", "create", "   ")
    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "Error:" in result.stderr


def test_a_repeated_name_exits_one(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    result = run(root, "project", "create", "ROAD-SIGNS")
    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert plain(result.stderr).startswith("Error:")
    assert _stored(root) == ["road-signs"]


# --- list --------------------------------------------------------------------


def test_list_leads_with_the_id(root: Path) -> None:
    # The rule the whole shell idiom rests on: ``awk '{print $1}'`` must be
    # stable even when a name holds internal whitespace, which normalization
    # deliberately preserves.
    created = ok(root, "project", "create", "road signs east")
    rows = ok(root, "project", "list").splitlines()
    assert rows[0].split() == ["ID", "NAME", "DESCRIPTION"]
    assert rows[1].split()[0] == created


def test_an_empty_listing_still_prints_its_header(root: Path) -> None:
    result = run(root, "project", "list")
    assert result.stdout.splitlines() == ["ID  NAME  DESCRIPTION"]
    assert "No projects" in result.stderr


def test_list_json_is_the_envelope(root: Path) -> None:
    ok(root, "project", "create", "a")
    ok(root, "project", "create", "b")
    document = payload(root, "project", "list")
    assert set(document) == {"items", "total"}
    assert document["total"] == 2
    assert [item["name"] for item in document["items"]] == ["a", "b"]


def test_list_json_carries_each_projects_digest(root: Path) -> None:
    ok(root, "project", "create", "a")
    (item,) = payload(root, "project", "list")["items"]
    assert item["digest"]["stage"] == "empty"
    assert item["digest"]["asset_count"] == 0


def test_an_empty_listing_json_is_an_object(root: Path) -> None:
    assert payload(root, "project", "list") == {"items": [], "total": 0}


def test_json_puts_nothing_on_stdout_but_the_document(root: Path) -> None:
    result = run(root, "project", "create", "a", "--json")
    json.loads(result.stdout)
    assert result.stderr == ""


# --- addressing --------------------------------------------------------------


def test_a_project_is_reachable_by_name(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    assert ok(root, "schema", "list", "--project", "road-signs") == "VERSION  CLASSES  GEOMETRIES"


def test_a_project_is_reachable_by_id(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs")
    assert ok(root, "schema", "list", "--project", created) == "VERSION  CLASSES  GEOMETRIES"


def test_a_name_matches_ignoring_case(root: Path) -> None:
    # The comparison the unique index makes, and the reason ``get_by_name`` is a
    # kernel read rather than a scan written here.
    ok(root, "project", "create", "Road-Signs")
    assert run(root, "schema", "list", "--project", "road-SIGNS").exit_code == 0


def test_an_unknown_project_exits_one(root: Path) -> None:
    result = run(root, "schema", "list", "--project", "nope")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


# --- update ------------------------------------------------------------------


def _refusal(root: Path, *argv: str, input: str | None = None) -> dict[str, Any]:
    result = run(root, *argv, "--json", input=input)
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def _dataset_names(root: Path) -> list[str]:
    with WorkspaceService.open(root) as service:
        projects = ProjectService(service)
        return [projects.get_dataset(p.id).name for p in projects.list()]


def test_update_renames_and_the_dataset_follows(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs")
    assert ok(root, "project", "update", "road-signs", "--name", "motorway-signs") == created
    assert _stored(root) == ["motorway-signs"]
    assert _dataset_names(root) == ["motorway-signs"]


def test_a_rename_keeps_the_id_and_the_description(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs", "--description", "kept")
    renamed = payload(root, "project", "update", created, "--name", "motorway-signs")
    assert renamed["id"] == created
    assert renamed["name"] == "motorway-signs"
    assert renamed["description"] == "kept"


def test_update_reaches_a_project_by_name_ignoring_case(root: Path) -> None:
    ok(root, "project", "create", "Road-Signs")
    assert payload(root, "project", "update", "road-SIGNS", "--name", "b")["name"] == "b"


def test_update_takes_a_name_and_a_description_together(root: Path) -> None:
    ok(root, "project", "create", "a")
    updated = payload(root, "project", "update", "a", "--name", "b", "--description", "d")
    assert (updated["name"], updated["description"]) == ("b", "d")


def test_recasing_a_name_is_not_a_collision_with_itself(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    ok(root, "project", "update", "road-signs", "--name", "Road-Signs")
    assert _stored(root) == ["Road-Signs"]


def test_a_rename_onto_another_name_ignoring_case_is_refused_whole(root: Path) -> None:
    ok(root, "project", "create", "a", "--description", "first")
    ok(root, "project", "create", "b", "--description", "second")
    refusal = _refusal(root, "project", "update", "b", "--name", "A", "--description", "changed")
    assert refusal["code"] == "PROJECT_NAME_TAKEN"
    assert _stored(root) == ["a", "b"]
    assert _dataset_names(root) == ["a", "b"]
    assert [p["description"] for p in payload(root, "project", "list")["items"]] == [
        "first",
        "second",
    ]


def test_a_blank_rename_is_refused(root: Path) -> None:
    ok(root, "project", "create", "a")
    assert _refusal(root, "project", "update", "a", "--name", "   ")["code"] == "INVALID_NAME"
    assert _stored(root) == ["a"]


def test_update_with_nothing_to_change_is_a_usage_error(root: Path) -> None:
    ok(root, "project", "create", "a")
    result = run(root, "project", "update", "a")
    assert result.exit_code == 2, result.output
    assert _stored(root) == ["a"]


def test_update_of_an_unknown_project_exits_one(root: Path) -> None:
    assert _refusal(root, "project", "update", "nope", "--name", "x")["code"] == (
        "PROJECT_NOT_FOUND"
    )


# --- delete ------------------------------------------------------------------


def test_delete_with_yes_removes_it_and_prints_its_id(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs")
    result = run(root, "project", "delete", "road-signs", "--yes")
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == created
    assert _stored(root) == []


def test_delete_states_the_cascade_before_it_asks(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.cli.projects._stdin_is_terminal", lambda: True)
    ok(root, "project", "create", "road-signs")
    result = run(root, "project", "delete", "road-signs", input="n\n")
    said = " ".join(plain(result.stderr).split())
    for gone in ("annotations", "batches", "jobs", "dataset", "published ones included"):
        assert gone in said
    assert "kept in the workspace's blob store" in said
    for gone in ("preprocessing recipes", "video imports", "tracks", "schema versions and drafts"):
        assert gone in said
    assert said.index("cannot be undone") < said.index("Delete project 'road-signs'?")


def test_delete_answered_yes_at_the_prompt_removes_it_and_keeps_stdout_data(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.cli.projects._stdin_is_terminal", lambda: True)
    created = ok(root, "project", "create", "road-signs")
    result = run(root, "project", "delete", "road-signs", input="y\n")
    assert result.exit_code == 0, result.output
    assert result.stdout == f"{created}\n"
    assert _stored(root) == []


@pytest.mark.parametrize("answer", ["n\n", "\n", None], ids=["no", "default", "no-stdin"])
def test_delete_without_consent_refuses_and_keeps_everything(
    root: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None
) -> None:
    monkeypatch.setattr("visionset.cli.projects._stdin_is_terminal", lambda: True)
    ok(root, "project", "create", "road-signs")
    refusal = _refusal(root, "project", "delete", "road-signs", input=answer)
    assert refusal["code"] == "CONFIRMATION_REQUIRED"
    assert _stored(root) == ["road-signs"]


def test_delete_json_echoes_what_it_removed(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs")
    deleted = payload(root, "project", "delete", created, "--yes")
    assert deleted["deleted"]["id"] == created
    assert deleted["deleted"]["name"] == "road-signs"


def test_delete_of_an_unknown_project_is_not_found_even_with_yes(root: Path) -> None:
    assert _refusal(root, "project", "delete", "nope", "--yes")["code"] == "PROJECT_NOT_FOUND"


def test_delete_takes_published_releases_and_leaves_the_bytes(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    blobs = sorted(p for p in (root / "blobs").rglob("*") if p.is_file())
    assert blobs
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).resolve(name)
        dataset = ProjectService(service).get_dataset(project.id)
        assert ReleaseService(service).list(dataset.id)
    ok(root, "project", "delete", name, "--yes")
    assert _stored(root) == []
    assert sorted(p for p in (root / "blobs").rglob("*") if p.is_file()) == blobs


def test_delete_piped_without_yes_refuses_even_when_the_input_says_yes(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    refusal = _refusal(root, "project", "delete", "road-signs", input="y\n")
    assert refusal["code"] == "CONFIRMATION_REQUIRED"
    assert _stored(root) == ["road-signs"]


def test_delete_piped_with_yes_still_removes_it(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    result = run(root, "project", "delete", "road-signs", "--yes", input="")
    assert result.exit_code == 0, result.output
    assert _stored(root) == []
