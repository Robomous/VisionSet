"""The projects and schemas scenarios keep references, ownership and state honest.

The parity runner compares scrubbed outcomes, so what it can catch depends on what the
outcomes carry. These tests pin that the relationships are in them, that a swapped or
collapsed reference would not compare equal, and that a refusal leaves the workspace as it was.
"""

from __future__ import annotations

import copy
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import run as cli_run
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL
from tests.surfaces.families import projects, schemas
from tests.surfaces.test_cross_surface_parity import _surface, run_scenario

from visionset.kernel import ReleaseNotFound
from visionset.kernel.services import ReleaseService, WorkspaceService

BY_NAME = {s.name: s for s in (*projects.SCENARIOS, *schemas.SCENARIOS)}


def _reference(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    outcomes = run_scenario(BY_NAME[name], tmp_path, monkeypatch)
    return outcomes[next(iter(outcomes))]["ok"]


def test_a_listing_keeps_each_projects_digest_with_that_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = _reference("projects-listed-two-in-creation-order", tmp_path, monkeypatch)

    first, second = listed["items"]
    assert (first["id"], second["id"]) == ("<project>", "<other>")
    assert first["digest"]["latest_release"] is not None
    assert second["digest"]["latest_release"] is None
    swapped = copy.deepcopy(listed)
    swapped["items"][0]["digest"], swapped["items"][1]["digest"] = (
        swapped["items"][1]["digest"],
        swapped["items"][0]["digest"],
    )
    assert swapped != listed


def test_a_created_project_is_the_one_the_workspace_then_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    created = _reference("project-created-beside-another", tmp_path, monkeypatch)

    new = created["project"]["id"]
    known, added = created["stored"]
    assert known["project"]["id"] == known["dataset"]["project_id"] == "<project>"
    assert added["project"]["id"] == added["dataset"]["project_id"] == new
    assert new not in {"<project>", added["dataset"]["id"]}
    collapsed = copy.deepcopy(created)
    collapsed["stored"][1]["dataset"]["project_id"] = "<project>"
    assert collapsed != created


def test_a_rename_moves_the_dataset_with_its_own_project_and_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    renamed = _reference("project-renamed", tmp_path, monkeypatch)

    mine, other = renamed["stored"]
    assert (mine["project"]["name"], mine["dataset"]["name"]) == ("Highway-Signs",) * 2
    assert (other["project"]["name"], other["dataset"]["name"]) == ("Night-Drive",) * 2
    assert renamed["project"]["id"] == mine["project"]["id"] == "<project>"


def test_a_delete_takes_only_the_named_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    deleted = _reference("project-deleted-with-everything-under-it", tmp_path, monkeypatch)

    (left,) = deleted["stored"]
    assert left["project"]["id"] == "<other>"


@pytest.mark.parametrize("surface", ALL)
def test_a_delete_takes_the_releases_under_the_project(
    surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "released")
    with ExitStack() as stack:
        driver = _surface(surface, world, tmp_path, stack, monkeypatch)
        assert "ok" in driver.project_delete(project="known", confirm=True)

    with WorkspaceService.open(world.root) as workspace, pytest.raises(ReleaseNotFound):
        ReleaseService(workspace).get(world.release_id)


def test_blocking_frames_name_distinct_assets_and_their_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = _reference("blocking-assets-listed", tmp_path, monkeypatch)

    assets = [one["asset"]["id"] for one in listed["items"]]
    assert assets == ["<asset-0>", "<asset-1>", "<asset-2>"]
    assert {tuple(one["batch_ids"]) for one in listed["items"]} == {("<batch>",)}
    collapsed = copy.deepcopy(listed)
    collapsed["items"][1]["asset"]["id"] = "<asset-0>"
    assert collapsed != listed


def test_a_paged_listing_is_a_window_onto_the_same_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    whole = _reference("blocking-assets-listed", tmp_path / "a", monkeypatch)
    window = _reference("blocking-assets-paged", tmp_path / "b", monkeypatch)

    assert window["total"] == whole["total"] == 3
    assert [one["asset"]["id"] for one in window["items"]] == ["<asset-1>", "<asset-2>"]


def test_a_publish_moves_the_open_batch_and_clears_only_its_own_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    published = _reference("draft-published-onto-the-open-batch", tmp_path, monkeypatch)

    assert published["advanced_batches"] == ["<batch>"]
    assert published["stored"] == {"curated": None, "annotation": None}
    assert [v["version"] for v in published["versions"]] == [1, 2]
    assert {v["project_id"] for v in published["versions"]} == {"<project>"}


def test_a_draft_of_one_kind_is_not_the_other_kind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    saved = _reference("draft-created-beside-the-other-kind", tmp_path, monkeypatch)

    assert saved["stored"]["curated"]["note"] == "curated"
    assert saved["stored"]["annotation"]["kind"] == "annotation"
    assert len(saved["stored"]["annotation"]["classes"]) == 1


def _snapshot(world: world_.World) -> dict[str, Any]:
    return {
        "projects": projects.stored_projects(world),
        "versions": schemas.stored_versions(world),
        "drafts": schemas.stored_drafts(world),
    }


REFUSED_WRITES = (
    "project-created-name-taken-ignoring-case",
    "project-renamed-onto-another-ignoring-case",
    "project-renamed-blank",
    "project-delete-needs-confirmation",
    "draft-create-over-an-existing-one",
    "draft-overwrite-of-a-stale-revision",
    "draft-published-narrowing-needs-consent",
    "draft-published-with-an-unfinished-class",
    "draft-published-at-a-stale-revision",
)


@pytest.mark.parametrize("name", REFUSED_WRITES)
@pytest.mark.parametrize("surface", ALL)
def test_a_refused_write_changes_nothing(
    name: str, surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = BY_NAME[name]
    world = world_.build(tmp_path / "ws", scenario.stage)
    if scenario.prepare is not None:
        scenario.prepare(world)
    before = _snapshot(world)

    with ExitStack() as stack:
        outcome = getattr(_surface(surface, world, tmp_path, stack, monkeypatch), scenario.verb)(
            **scenario.arguments
        )

    assert outcome["refused"]["code"] == scenario.refusal
    assert _snapshot(world) == before


def test_the_cli_refuses_an_unknown_project_on_draft_clear_as_a_sentence_only(
    tmp_path: Path,
) -> None:
    world = world_.build(tmp_path / "ws", "schema")

    result = cli_run(world.root, "schema", "draft", "clear", "--project", "no-such-project")

    assert result.exit_code == 1
    assert "no-such-project" in result.stderr
    assert result.stdout == ""
