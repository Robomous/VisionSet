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


def test_create_prints_the_id_alone_and_list_leads_with_it(root: Path) -> None:
    empty = run(root, "project", "list")
    assert empty.stdout.splitlines() == ["ID  NAME  DESCRIPTION"]
    assert "No projects" in empty.stderr

    # ``awk '{print $1}'`` must be stable even when a name holds internal whitespace,
    # which normalization deliberately preserves.
    created = run(root, "project", "create", "road signs east")
    assert created.stdout.strip().count("\n") == 0
    assert "Created project" in created.stderr
    rows = ok(root, "project", "list").splitlines()
    assert rows[0].split() == ["ID", "NAME", "DESCRIPTION"]
    assert rows[1].split()[0] == created.stdout.strip()

    repeated = run(root, "project", "create", "ROAD SIGNS EAST")
    assert repeated.exit_code == 1, repeated.output
    assert repeated.stdout == ""
    assert plain(repeated.stderr).startswith("Error:")
    assert _stored(root) == ["road signs east"]

    as_json = run(root, "project", "create", "a", "--json")
    json.loads(as_json.stdout)
    assert as_json.stderr == ""


# --- list --------------------------------------------------------------------


# --- addressing --------------------------------------------------------------


def test_a_project_is_reachable_by_id_or_by_name_ignoring_case(root: Path) -> None:
    created = ok(root, "project", "create", "Road-Signs")
    for reference in ("Road-Signs", "road-SIGNS", created):
        listed = ok(root, "schema", "list", "--project", reference)
        assert listed == "VERSION  CLASSES  GEOMETRIES"
    result = run(root, "schema", "list", "--project", "nope")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


# --- update ------------------------------------------------------------------


def _refusal(root: Path, *argv: str, input: str | None = None) -> dict[str, Any]:
    result = run(root, *argv, "--json", input=input)
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def test_update_recases_renames_and_describes_but_needs_something_to_change(root: Path) -> None:
    ok(root, "project", "create", "road-signs")
    ok(root, "project", "update", "road-signs", "--name", "Road-Signs")
    assert _stored(root) == ["Road-Signs"]
    updated = payload(root, "project", "update", "road-SIGNS", "--name", "b", "--description", "d")
    assert (updated["name"], updated["description"]) == ("b", "d")
    result = run(root, "project", "update", "b")
    assert result.exit_code == 2, result.output
    assert _stored(root) == ["b"]


def test_a_description_utf8_cannot_encode_is_an_invalid_name_on_create_and_update(
    root: Path,
) -> None:
    refusal = _refusal(root, "project", "create", "demo", "--description", "x\udcff")
    assert refusal["code"] == "INVALID_NAME"
    assert "unpaired Unicode surrogate" in refusal["message"]
    assert _stored(root) == []

    ok(root, "project", "create", "demo")
    refusal = _refusal(root, "project", "update", "demo", "--description", "x\udcff")
    assert refusal["code"] == "INVALID_NAME"
    assert "unpaired Unicode surrogate" in refusal["message"]
    assert _stored(root) == ["demo"]


# --- delete ------------------------------------------------------------------


def test_delete_states_the_cascade_and_removes_only_when_answered_yes(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.cli.projects._stdin_is_terminal", lambda: True)
    created = ok(root, "project", "create", "road-signs")

    for answer in ("n\n", "\n", None):
        refusal = _refusal(root, "project", "delete", "road-signs", input=answer)
        assert refusal["code"] == "CONFIRMATION_REQUIRED"
        assert _stored(root) == ["road-signs"]

    result = run(root, "project", "delete", "road-signs", input="n\n")
    said = " ".join(plain(result.stderr).split())
    for gone in ("annotations", "batches", "jobs", "dataset", "published ones included"):
        assert gone in said
    assert "kept in the workspace's blob store" in said
    for gone in ("preprocessing recipes", "video imports", "tracks", "schema versions and drafts"):
        assert gone in said
    assert said.index("cannot be undone") < said.index("Delete project 'road-signs'?")

    result = run(root, "project", "delete", "road-signs", input="y\n")
    assert result.exit_code == 0, result.output
    assert result.stdout == f"{created}\n"
    assert _stored(root) == []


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


def test_delete_piped_needs_the_yes_flag_whatever_the_input_says(root: Path) -> None:
    created = ok(root, "project", "create", "road-signs")
    refusal = _refusal(root, "project", "delete", "road-signs", input="y\n")
    assert refusal["code"] == "CONFIRMATION_REQUIRED"
    assert _stored(root) == ["road-signs"]

    result = run(root, "project", "delete", "road-signs", "--yes", input="")
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == created
    assert _stored(root) == []
