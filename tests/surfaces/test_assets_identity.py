"""A reference swapped or collapsed in an assets-family answer is seen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.surfaces.families.assets import SCENARIOS
from tests.surfaces.test_cross_surface_parity import run_scenario

BY_NAME = {s.name: s for s in SCENARIOS}


def _sdk(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **arguments: Any) -> Any:
    scenario = BY_NAME[name]
    only = replace(scenario, surfaces=("sdk",), arguments={**scenario.arguments, **arguments})
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run_scenario(only, tmp_path, monkeypatch)["sdk"]


def test_each_asset_is_a_distinct_entity_in_the_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = _sdk("asset-list", tmp_path, monkeypatch)["ok"]["page"]["items"]

    assert sorted(one["id"] for one in items) == ["<asset-0>", "<asset-1>", "<asset-2>"]
    assert {one["source_id"] for one in items} == {"<source>"}
    collapsed = [{**one, "id": "<asset-0>"} for one in items]
    assert collapsed != items


def test_one_asset_is_not_another(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = _sdk("asset-get", tmp_path / "a", monkeypatch, asset=0)
    second = _sdk("asset-get", tmp_path / "b", monkeypatch, asset=1)

    assert first["ok"]["asset"]["id"] == "<asset-0>"
    assert second["ok"]["asset"]["id"] == "<asset-1>"
    assert first != second


def test_a_correction_names_the_batch_it_corrects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = _sdk("asset-batches-of-a-correction", tmp_path, monkeypatch)["ok"]["page"]["items"]

    original, correction = items
    assert original["id"] == "<batch>"
    assert correction["id"] not in {"<batch>", "<project>"}
    assert correction["parent_batch_id"] == original["id"]


def test_the_same_frame_in_two_clips_is_one_asset_at_two_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    items = _sdk("asset-occurrences-in-two-sequences", tmp_path, monkeypatch)["ok"]["page"]["items"]

    assert {one["asset_id"] for one in items} == {"<frame-3>"}
    assert {one["source_id"] for one in items} == {"<first-clip>", "<import-source>"}
    assert len({one["id"] for one in items}) == 2


def test_two_scans_have_two_different_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ours = _sdk("asset-points", tmp_path / "a", monkeypatch, asset="scan-0")["ok"]
    theirs = _sdk("asset-points", tmp_path / "b", monkeypatch, asset="scan-1")["ok"]

    assert ours["asset_id"] == "<scan-0>"
    assert theirs["asset_id"] == "<scan-1>"
    assert ours["points"] != theirs["points"]


def test_the_backfill_says_which_assets_it_filled_and_which_it_could_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = _sdk("thumbnail-backfill-renders-what-is-missing", tmp_path, monkeypatch)["ok"][
        "report"
    ]

    assert report["filled"] == ["<planted-0>", "<planted-1>"]
    assert report["missing"] == ["<planted-gone>"]
