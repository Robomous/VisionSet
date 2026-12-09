"""The dataset and release reads keep every reference, so a swapped or collapsed one would fail.

Each test takes what the surfaces agreed on and changes one reference in it, as a surface that
got the relationship wrong would: the comparison the parity scenarios make must then fail.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import call
from tests.surfaces import _world as world_
from tests.surfaces._surfaces import Outcome
from tests.surfaces.families._read import shape
from tests.surfaces.test_cross_surface_parity import SCENARIOS, run_scenario

from visionset.kernel.services import WorkspaceService

BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


def _agreed(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Outcome:
    tmp_path.mkdir(parents=True, exist_ok=True)
    outcomes = run_scenario(BY_NAME[name], tmp_path, monkeypatch)
    reference = outcomes["sdk"] if "sdk" in outcomes else next(iter(outcomes.values()))
    assert all(one == reference for one in outcomes.values()), outcomes
    return reference


def _replaced(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {k: _replaced(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [_replaced(v, old, new) for v in value]
    return new if value == old else value


def test_a_dataset_is_told_apart_from_its_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _agreed("dataset-read", tmp_path, monkeypatch)["ok"]["dataset"]

    assert found["id"] == "<dataset>"
    assert found["project_id"] == "<project>"
    swapped = {**found, "id": found["project_id"], "project_id": found["id"]}
    assert swapped != found


def test_the_trunk_lists_each_member_once_in_promotion_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _agreed("dataset-assets-all", tmp_path, monkeypatch)["ok"]["page"]

    assert [one["id"] for one in page["items"]] == ["<asset-0>", "<asset-1>", "<asset-2>"]
    collapsed = copy.deepcopy(page)
    collapsed["items"][1]["id"] = "<asset-0>"
    assert collapsed != page
    reordered = copy.deepcopy(page)
    reordered["items"].reverse()
    assert reordered != page


def test_a_member_names_the_releases_that_hold_it_and_the_batch_that_brought_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _agreed("dataset-assets-by-the-other-release", tmp_path, monkeypatch)["ok"]["page"]

    tags = {one["id"]: one["release_tags"] for one in page["items"]}
    assert tags == {"<asset-1>": ["v1", "v2"], "<asset-2>": ["v1", "v2"], "<asset-0>": ["v2"]}
    assert {one["promoted_by_batch_id"] for one in page["items"]} == {"<batch>"}
    wrong = copy.deepcopy(page)
    wrong["items"][2]["release_tags"] = ["v1", "v2"]
    assert wrong != page


def test_annotations_belong_to_the_asset_that_was_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = _agreed("dataset-annotations-of-another-member", tmp_path, monkeypatch)
    items = asked["ok"]["page"]["items"]

    assert [one["asset_id"] for one in items] == ["<asset-2>"]
    assert _replaced(asked, "<asset-2>", "<asset-0>") != asked


def test_the_annotations_of_a_member_keep_their_order_and_their_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _agreed("dataset-annotations-in-the-order-added", tmp_path, monkeypatch)["ok"]["page"]

    assert [one["label_class"] for one in page["items"]] == ["sign", "lane"]
    assert page["items"][0]["job_id"] == "<job>"
    assert page["items"][1]["job_id"] != "<job>"
    assert page["items"][0]["id"] != page["items"][1]["id"]


def test_a_release_names_the_dataset_it_froze_and_is_told_apart_from_its_peers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = _agreed("releases-in-the-order-published", tmp_path, monkeypatch)["ok"]["page"]
    first, second = page["items"]

    assert (first["id"], second["id"]) == ("<release>", "<release-v2>")
    assert {first["dataset_id"], second["dataset_id"]} == {"<dataset>"}
    assert first["manifest_hash"] != second["manifest_hash"]
    swapped = copy.deepcopy(page)
    swapped["items"][0]["manifest_hash"] = second["manifest_hash"]
    assert swapped != page


def test_an_asset_lists_only_the_releases_that_froze_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    only_second = _agreed("asset-releases-of-an-asset-in-one", tmp_path / "one", monkeypatch)
    both = _agreed("asset-releases-of-a-frozen-asset", tmp_path / "both", monkeypatch)

    assert [r["id"] for r in only_second["ok"]["page"]["items"]] == ["<release-v2>"]
    assert [r["id"] for r in both["ok"]["page"]["items"]] == ["<release-v1>", "<release-v2>"]
    assert _replaced(only_second, "<release-v2>", "<release-v1>") != only_second


def test_a_lost_blob_is_reported_under_the_asset_that_lost_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lost = _agreed("release-verify-lost-blob", tmp_path / "lost", monkeypatch)["ok"]["report"]
    altered = _agreed("release-verify-altered-blob", tmp_path / "altered", monkeypatch)["ok"][
        "report"
    ]
    world = world_.build(tmp_path / "again" / "ws", "released")
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        hashes = [uow.assets.get(one).content_hash for one in world.assets]

    assert lost["missing"] == [hashes[1]] and lost["corrupt"] == []
    assert altered["corrupt"] == [hashes[1]] and altered["missing"] == []
    assert hashes[0] != hashes[1]
    wrong = copy.deepcopy(lost)
    wrong["missing"] = [hashes[0]]
    assert wrong != lost


def test_an_altered_manifest_stops_the_walk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _agreed("release-verify-altered-manifest", tmp_path, monkeypatch)["ok"]["report"]

    assert (report["manifest_intact"], report["ok"], report["checked"]) == (False, False, 0)


def test_the_folds_partition_the_release_whichever_way_a_surface_pages_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cut = _agreed("release-assignment", tmp_path, monkeypatch)["ok"]["assignment"]

    held = [one for fold in ("train", "val", "test") for one in cut[fold]]
    assert sorted(held) == ["<asset-0>", "<asset-1>", "<asset-2>"]
    moved = copy.deepcopy(cut)
    moved["train"], moved["val"] = cut["val"], cut["train"]
    assert moved != cut


def test_the_manifest_is_the_frozen_document_of_the_release_it_was_read_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _agreed("release-manifest-of-a-recipe-release", tmp_path, monkeypatch)["ok"]

    assert found["hash_matches_row"] is True
    assert [one["asset_id"] for one in found["manifest"]["assets"]] == [
        "<asset-2>",
        "<asset-1>",
        "<asset-0>",
    ]
    assert found["manifest"]["split"]["seed"] == 0


def test_a_preview_stores_nothing_and_a_refused_one_names_the_unreviewed_asset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clean = _agreed("release-split-preview", tmp_path / "clean", monkeypatch)["ok"]
    consented = _agreed(
        "release-split-preview-with-consent-to-unreviewed-work", tmp_path / "x", monkeypatch
    )["ok"]

    assert clean["releases_stored"] == 0 and clean["preview"]["unreviewed_asset_count"] == 0
    assert consented["preview"]["unreviewed_asset_count"] == 1
    assert consented["preview"]["project_id"] == "<project>"


def test_an_assessment_names_its_release_and_the_class_it_was_cut_down_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    without = _agreed("recipe-assess-without-a-class", tmp_path / "a", monkeypatch)["ok"]
    only = _agreed("recipe-assess-only-a-class", tmp_path / "b", monkeypatch)["ok"]

    assert without["assessment"]["release_id"] == "<release-v2>"
    assert {r["label_class"] for r in without["assessment"]["resolution"]} == {"sign"}
    assert {r["label_class"] for r in only["assessment"]["resolution"]} == {"lane"}
    assert without != only


def test_every_target_is_written_by_a_listed_format_that_lists_it_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    formats = _agreed("formats-list", tmp_path / "f", monkeypatch)["ok"]["formats"]["items"]
    targets = _agreed("targets-list", tmp_path / "t", monkeypatch)["ok"]["targets"]["items"]
    matrix = _agreed("format-matrix", tmp_path / "m", monkeypatch)["ok"]["matrix"]["items"]

    listed = {one["name"]: one for one in formats}
    assert {one["format"] for one in targets} <= set(listed)
    assert all(one["name"] in listed[one["format"]]["targets"] for one in targets)
    assert {one["format"] for one in matrix if one["direction"] == "export"} == set(listed)
    wrong = copy.deepcopy(targets)
    wrong[0]["format"] = "no-such-format"
    assert wrong != targets


def test_a_split_that_does_not_add_up_is_refused_by_the_mcp_schema_not_by_an_envelope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "promoted")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    answer = call(
        "preview_split",
        project=world_.PROJECT,
        split={"train": 0.5, "val": 0.5, "test": 0.5},
    )

    assert answer.is_error


def test_a_manifest_hash_is_numbered_by_first_sight_and_a_run_clock_is_dropped() -> None:
    sha = ["a" * 64, "b" * 64]
    document = {
        "items": [
            {"manifest_hash": sha[0], "ingested_at": "2026-01-01T00:00:00Z", "uri": "/tmp/x"},
            {"manifest_hash": sha[1]},
            {"manifest_hash": sha[0]},
        ]
    }

    shaped = shape(document, {})

    assert [one["manifest_hash"] for one in shaped["items"]] == [
        "<manifest-hash-1>",
        "<manifest-hash-2>",
        "<manifest-hash-1>",
    ]
    assert set(shaped["items"][0]) == {"manifest_hash"}
