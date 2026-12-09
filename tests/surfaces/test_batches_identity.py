"""The batch scenarios keep which batch, job and asset is which, so a swapped reference fails."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.surfaces._surfaces import Names, scrub
from tests.surfaces._world import build
from tests.surfaces.families import batches
from tests.surfaces.test_cross_surface_parity import run_scenario


def _ok(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    (scenario,) = (s for s in batches.SCENARIOS if s.name == name)
    outcome = run_scenario(replace(scenario, surfaces=("sdk",)), tmp_path, monkeypatch)["sdk"]
    return outcome["ok"]  # type: ignore[no-any-return]


def test_a_correction_names_its_parent_and_only_the_assets_it_took(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-correct-a-subset", tmp_path, monkeypatch)

    assert found["batch"]["parent_batch_id"] == "<batch>"
    assert found["batch"]["id"] == "<id-1>"
    assert found["stored"]["parent"] == "<batch>"
    assert found["stored"]["members"] == ["<asset-2>"]


def test_a_correction_that_points_at_another_batch_would_not_compare_equal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-correct-a-subset", tmp_path, monkeypatch)
    world = build(tmp_path / "other", "promoted")
    names = Names({str(world.batch_id): "<batch>"})
    elsewhere = scrub({"parent": str(uuid4())}, names)

    assert elsewhere["parent"] != found["stored"]["parent"]


def test_promotion_reports_which_assets_entered_and_which_the_trunk_holds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-promote-a-closed-batch", tmp_path, monkeypatch)

    assert [one["id"] for one in found["items"]] == ["<asset-0>", "<asset-1>"]
    assert found["stored"]["trunk"] == ["<asset-0>", "<asset-1>"]
    assert found["stored"]["jobs"][0]["progress"][2] == ["<asset-2>", "skipped"]


def test_each_job_of_a_split_batch_carries_its_own_asset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-jobs-in-segment-order", tmp_path, monkeypatch)

    ids = [one["id"] for one in found["items"]]
    assert ids == ["<id-1>", "<id-2>", "<id-3>"]
    assert {one["batch_id"] for one in found["items"]} == {"<split>"}
    assert [one["asset_count"] for one in found["items"]] == [1, 1, 1]


def test_confidence_order_puts_the_weakest_frame_first_and_the_unscored_last(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-assets-lowest-confidence-first", tmp_path, monkeypatch)

    assert [one["id"] for one in found["items"]] == ["<asset-1>", "<asset-0>", "<asset-2>"]
    assert [one["min_confidence"] for one in found["items"]] == [0.3, 0.9, None]


def test_a_job_filter_keeps_only_that_jobs_assets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-assets-of-one-job", tmp_path, monkeypatch)

    assert {one["job_id"] for one in found["items"]} == {"<job>"}
    assert [one["id"] for one in found["items"]] == ["<asset-0>", "<asset-1>", "<asset-2>"]


def test_a_listing_tells_the_draft_from_the_open_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _ok("batches-list-a-project", tmp_path, monkeypatch)

    assert [(one["id"], one["state"]) for one in found["items"]] == [
        ("<batch>", "in_annotation"),
        ("<draft>", "draft"),
    ]


def test_swapping_two_assets_in_a_membership_changes_the_outcome() -> None:
    a, b = str(uuid4()), str(uuid4())
    names = Names({a: "<asset-0>", b: "<asset-1>"})

    assert scrub({"members": [a, b]}, names) != scrub({"members": [b, a]}, names)
