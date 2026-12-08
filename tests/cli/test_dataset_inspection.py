"""``visionset dataset show | stats | assets | annotations`` - reading the curated trunk."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest
from tests.cli._flow import ok, payload, run
from tests.cli._rest import rest_get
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


def test_show_and_stats_equal_rest(released: _world.World) -> None:
    root, dataset = released.root, released.dataset_id
    assert payload(root, "dataset", "show", "-p", PROJECT) == rest_get(root, f"/datasets/{dataset}")
    stats = payload(root, "dataset", "stats", "-p", PROJECT)
    assert stats == rest_get(root, f"/datasets/{dataset}/stats")
    assert stats["asset_count"] == _world.IMAGES


def test_assets_equal_the_rest_page_in_promotion_order(released: _world.World) -> None:
    shown = payload(released.root, "dataset", "assets", "-p", PROJECT)
    assert shown == rest_get(released.root, f"/datasets/{released.dataset_id}/assets")
    assert shown["total"] == _world.IMAGES
    assert [item["id"] for item in shown["items"]] == [str(a) for a in released.assets]
    assert shown["items"][0]["release_tags"] == [_world.TAG]


def test_pages_are_deterministic_and_tile_the_trunk(released: _world.World) -> None:
    argv = ("dataset", "assets", "-p", PROJECT, "--limit", "2")
    first = payload(released.root, *argv)
    assert first == payload(released.root, *argv)
    second = payload(released.root, *argv, "--offset", "2")
    assert (first["total"], second["total"]) == (_world.IMAGES, _world.IMAGES)
    seen = [item["id"] for item in first["items"] + second["items"]]
    assert seen == [str(a) for a in released.assets]
    assert second == rest_get(
        released.root,
        f"/datasets/{released.dataset_id}/assets",
        limit=2,
        offset=2,
    )


def test_a_page_past_the_end_is_empty_with_the_whole_total(released: _world.World) -> None:
    shown = payload(released.root, "dataset", "assets", "-p", PROJECT, "--offset", "99")
    assert shown == {"items": [], "total": _world.IMAGES}


def test_filters_narrow_the_page_and_the_total(released: _world.World) -> None:
    root = released.root
    assert payload(root, "dataset", "assets", "-p", PROJECT, "--label-class", "lane")["total"] == 0
    by_class = payload(root, "dataset", "assets", "-p", PROJECT, "--label-class", "sign")
    assert by_class["total"] == _world.IMAGES
    by_release = payload(root, "dataset", "assets", "-p", PROJECT, "--release", _world.TAG)
    assert by_release == rest_get(
        root, f"/datasets/{released.dataset_id}/assets", release_id=str(released.release_id)
    )
    first_name = payload(root, "dataset", "assets", "-p", PROJECT, "--limit", "1")["items"][0]
    assert first_name["id"] == str(released.assets[0])
    assert payload(root, "dataset", "assets", "-p", PROJECT, "-q", "zzz")["total"] == 0


def test_an_unknown_release_filter_is_refused(released: _world.World) -> None:
    code = _error(released, "dataset", "assets", "-p", PROJECT, "--release", "nope")
    assert code == "RELEASE_NOT_FOUND"


def test_annotations_equal_rest_and_are_the_promoted_labels(released: _world.World) -> None:
    asset = released.assets[0]
    shown = payload(released.root, "dataset", "annotations", str(asset), "-p", PROJECT)
    assert shown == rest_get(
        released.root, f"/datasets/{released.dataset_id}/assets/{asset}/annotations"
    )
    assert shown["total"] == 1 and shown["items"][0]["label_class"] == "sign"


def test_a_removed_member_is_no_longer_in_the_dataset(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", "promoted")
    ok(world.root, "dataset", "remove-asset", str(world.assets[0]), "-p", PROJECT)
    assert _error(world, "dataset", "annotations", str(world.assets[0]), "-p", PROJECT) == (
        "ASSET_NOT_IN_DATASET"
    )


def test_an_unknown_asset_is_not_in_the_dataset(released: _world.World) -> None:
    code = _error(released, "dataset", "annotations", str(uuid4()), "-p", PROJECT)
    assert code == "ASSET_NOT_IN_DATASET"


def test_an_asset_of_another_projects_dataset_is_not_in_this_one(released: _world.World) -> None:
    ok(released.root, "project", "create", "other")
    code = _error(released, "dataset", "annotations", str(released.assets[0]), "-p", "other")
    assert code == "ASSET_NOT_IN_DATASET"
    assert payload(released.root, "dataset", "assets", "-p", "other") == {"items": [], "total": 0}


def test_unpromoted_drafts_are_not_in_the_trunk(tmp_path: Path) -> None:
    world = _world.build(tmp_path / "ws", _world.PRE_LABELED)
    assert payload(world.root, "dataset", "assets", "-p", PROJECT) == {"items": [], "total": 0}
    assert payload(world.root, "dataset", "stats", "-p", PROJECT)["annotation_count"] == 0
    assert _error(world, "dataset", "annotations", str(world.assets[0]), "-p", PROJECT) == (
        "ASSET_NOT_IN_DATASET"
    )


@pytest.mark.parametrize("command", ["show", "stats", "assets"])
def test_an_unknown_project_exits_one(released: _world.World, command: str) -> None:
    assert _error(released, "dataset", command, "-p", "nope") == "PROJECT_NOT_FOUND"


@pytest.mark.parametrize("command", ["show", "stats", "assets"])
def test_a_person_reads_a_table(released: _world.World, command: str) -> None:
    result = run(released.root, "dataset", command, "-p", PROJECT)
    assert result.exit_code == 0, result.output
    assert result.stdout.strip()


def test_a_malformed_asset_id_is_a_usage_error(released: _world.World) -> None:
    assert run(released.root, "dataset", "annotations", "x", "-p", PROJECT).exit_code == 2
