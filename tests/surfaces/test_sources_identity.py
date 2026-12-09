"""A reference swapped or collapsed in a sources-family answer is seen."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.surfaces.families.sources import SCENARIOS
from tests.surfaces.test_cross_surface_parity import run_scenario

BY_NAME = {s.name: s for s in SCENARIOS}


def _sdk(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **arguments: Any) -> Any:
    scenario = BY_NAME[name]
    only = replace(scenario, surfaces=("sdk",), arguments={**scenario.arguments, **arguments})
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run_scenario(only, tmp_path, monkeypatch)["sdk"]


def test_a_calibration_names_the_asset_it_was_stated_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _sdk("calibration-asset-set", tmp_path / "a", monkeypatch, asset=0)
    second = _sdk("calibration-asset-set", tmp_path / "b", monkeypatch, asset=1)

    assert first["ok"]["stored"]["asset_id"] == "<asset-0>"
    assert second["ok"]["stored"]["asset_id"] == "<asset-1>"
    assert first != second


def test_an_override_is_the_assets_own_and_not_its_siblings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    overridden = _sdk(
        "calibration-asset-override-another-asset-untouched", tmp_path / "a", monkeypatch
    )
    sibling = _sdk(
        "calibration-asset-override-another-asset-untouched", tmp_path / "b", monkeypatch, asset=0
    )

    assert overridden["ok"]["stored"]["asset_id"] == "<asset-1>"
    assert sibling["ok"]["stored"]["asset_id"] == "<asset-0>"
    assert overridden != sibling


def test_a_source_calibration_is_read_back_for_the_same_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _sdk("calibration-source-set", tmp_path, monkeypatch)

    assert found["ok"]["answered"]["source_id"] == found["ok"]["stored"]["source_id"] == "<source>"


def test_the_two_sources_of_a_project_are_two_entities(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = _sdk("source-list-images-and-scans", tmp_path, monkeypatch)["ok"]["page"]["items"]

    assert len({one["id"] for one in listed}) == len(listed) == 2
    collapsed = [{**one, "id": listed[0]["id"]} for one in listed]
    assert collapsed != listed


def test_a_re_registered_scan_directory_is_one_source_not_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _sdk("source-register-scans-again-with-another-frame-and-name", tmp_path, monkeypatch)[
        "ok"
    ]

    returned = {one["id"] for one in found["returned"]}
    assert returned == {one["id"] for one in found["sources"]}
    assert len(returned) == 1


def test_a_job_belongs_to_its_source_and_its_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _sdk("ingest-job-resume-failed", tmp_path, monkeypatch)["ok"]["job"]

    assert found["id"] == "<failed-run>"
    assert found["source_id"] == "<lost>"
    assert found["batch_id"] not in {"<batch>", "<lost>", "<failed-run>"}


def test_a_session_committed_into_a_draft_names_that_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _sdk("video-import-commit-into-a-draft", tmp_path / "a", monkeypatch)["ok"]
    elsewhere = _sdk("video-import-commit", tmp_path / "b", monkeypatch)["ok"]

    assert found["batch"]["id"] == found["session"]["batch_id"] == "<draft>"
    assert elsewhere["batch"]["id"] == elsewhere["session"]["batch_id"] != "<draft>"
    assert found["session"]["source_id"] == "<import-source>"
