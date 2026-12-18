"""A written-out pipeline proposes exactly what its built-in shorthand does, at every door."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.surfaces._scenario import Scenario
from tests.surfaces.families.pipelines import PROPOSE_SPEC, PROPOSE_SUGAR, VALIDATE_SEGMENT
from tests.surfaces.test_cross_surface_parity import run_scenario


def _agreed(scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    tmp_path.mkdir(exist_ok=True)
    outcomes = run_scenario(scenario, tmp_path, monkeypatch)
    reference = next(iter(outcomes.values()))
    assert all(outcome == reference for outcome in outcomes.values()), outcomes
    return reference["ok"]


def test_a_written_out_pipeline_and_its_shorthand_propose_the_same(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = _agreed(PROPOSE_SPEC, tmp_path / "written", monkeypatch)
    shorthand = _agreed(PROPOSE_SUGAR, tmp_path / "shorthand", monkeypatch)

    assert written == shorthand
    assert written["proposals"]
    assert {one["geometry"]["type"] for one in written["proposals"]} == {"polygon"}
    assert [
        (stage["connection_id"], stage["component"]["role"])
        for stage in written["origin"]["components"]
    ] == [("<connection>", "detector"), ("<segmenter>", "segmenter")]


def test_every_door_derives_the_same_pipeline_id_from_its_own_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checked = _agreed(VALIDATE_SEGMENT, tmp_path, monkeypatch)

    assert checked["pipeline_id"] == "<pipeline>"
    assert [(one["id"], one["role"], one["connection_id"]) for one in checked["stages"]] == [
        ("detector", "detector", "<connection>"),
        ("segmenter", "segmenter", "<segmenter>"),
    ]
    assert checked["prompt"] == "text_detect"
    assert checked["produces"] == ["polygon"]
