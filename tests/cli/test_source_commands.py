"""``visionset source``: a project's origins, read at a terminal."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from tests.cli._flow import ingested_batch, ok, payload, project, run, workspace

from visionset import wire
from visionset.kernel.services import ProjectService, SourceService, WorkspaceService


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


def test_list_prints_the_wire_page(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)

    document = payload(root, "source", "list", name)

    opened = WorkspaceService.open(root)
    found = SourceService(opened).list(ProjectService(opened).resolve(name).id)
    opened.close()
    assert document == wire.page([wire.source(one) for one in found])
    assert document["total"] == 1
    assert document["items"][0]["kind"] == "image_directory"


def test_list_columns_lead_with_the_id_and_show_the_kind(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    source = payload(root, "source", "list", name)["items"][0]

    rows = ok(root, "source", "list", name).splitlines()

    assert rows[0].split()[:2] == ["ID", "KIND"]
    assert rows[1].split()[:2] == [source["id"], "image_directory"]


def test_an_empty_project_lists_a_header_and_says_so(root: Path) -> None:
    name = project(root)

    result = run(root, "source", "list", name)

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 1
    assert "no sources" in result.stderr
    assert payload(root, "source", "list", name) == {"items": [], "total": 0}


def test_list_by_project_id_equals_by_name(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    opened = WorkspaceService.open(root)
    project_id = str(ProjectService(opened).resolve(name).id)
    opened.close()

    assert payload(root, "source", "list", project_id) == payload(root, "source", "list", name)


def test_show_prints_the_wire_document(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    listed = payload(root, "source", "list", name)["items"][0]

    assert payload(root, "source", "show", name, listed["id"]) == listed


def test_show_of_an_unknown_source_is_refused(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)

    result = run(root, "source", "show", name, str(uuid4()), "--json")

    assert result.exit_code == 1
    assert '"SOURCE_NOT_FOUND"' in result.stdout


def test_show_of_another_projects_source_is_refused(root: Path, tmp_path: Path) -> None:
    name, _ = ingested_batch(root, tmp_path)
    other = project(root, "elsewhere")
    foreign = payload(root, "source", "list", name)["items"][0]["id"]

    result = run(root, "source", "show", other, foreign, "--json")

    assert result.exit_code == 1
    assert '"SOURCE_NOT_FOUND"' in result.stdout


def test_an_unknown_project_is_refused(root: Path) -> None:
    result = run(root, "source", "list", "nowhere", "--json")

    assert result.exit_code == 1
    assert '"PROJECT_NOT_FOUND"' in result.stdout


def test_a_malformed_source_id_is_a_usage_error(root: Path) -> None:
    name = project(root)

    assert run(root, "source", "show", name, "not-a-uuid").exit_code == 2
