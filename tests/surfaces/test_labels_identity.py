"""A label addressed, written or proposed against the wrong reference changes the outcome."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.surfaces._surfaces import Outcome
from tests.surfaces.families import labels
from tests.surfaces.test_cross_surface_parity import run_scenario

SCENARIOS = {s.name: s for s in labels.SCENARIOS}


def _sdk(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Outcome:
    return _only("sdk", name, tmp_path, monkeypatch)


def _only(surface: str, name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Outcome:
    tmp_path.mkdir(parents=True, exist_ok=True)
    scenario = replace(SCENARIOS[name], surfaces=(surface,))
    return run_scenario(scenario, tmp_path, monkeypatch)[surface]


def _swapped_labels(world: Any, annotation: int | None) -> Any:
    return world.named[f"ann-{1 - annotation}"] if annotation in (0, 1) else None


@pytest.mark.parametrize("name", ["label-delete-one", "label-update-geometry"])
def test_a_write_that_reaches_the_neighbouring_label_does_not_compare_equal(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    honest = _sdk(name, tmp_path / "honest", monkeypatch)
    real = labels._ref
    monkeypatch.setattr(
        labels,
        "_ref",
        lambda world, annotation: _swapped_labels(world, annotation) or real(world, annotation),
    )

    swapped = _sdk(name, tmp_path / "swapped", monkeypatch)

    assert "ok" in honest and "ok" in swapped
    assert swapped != honest


def test_a_listing_of_the_neighbouring_asset_does_not_compare_equal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    honest = _sdk("label-list-two-on-an-asset", tmp_path / "honest", monkeypatch)
    real = labels._asset_of
    monkeypatch.setattr(labels, "_asset_of", lambda world, index: real(world, 1 - index))

    other = _sdk("label-list-two-on-an-asset", tmp_path / "other", monkeypatch)

    assert other != honest


def test_the_two_labels_on_one_asset_are_two_entities_on_one_asset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    listed = _sdk("label-list-two-on-an-asset", tmp_path, monkeypatch)["ok"]["annotations"]

    assert [one["id"] for one in listed] == ["<ann-0>", "<ann-1>"]
    assert {one["asset_id"] for one in listed} == {"<asset-0>"}


def test_an_update_leaves_the_other_labels_as_they_were(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _sdk("label-update-geometry", tmp_path, monkeypatch)["ok"]
    by_id = {one["id"]: one["geometry"]["x"] for one in done["stored"]["annotations"]}

    assert by_id == {"<ann-0>": 30.0, "<ann-1>": 20.0, "<ann-2>": 5.0}
    assert [one["id"] for one in done["annotations"]] == ["<ann-0>"]


def test_an_accepted_proposal_is_stored_under_the_id_it_was_proposed_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _sdk("proposal-accept-unreviewed", tmp_path, monkeypatch)["ok"]
    (written,) = done["written"]
    stored = done["stored"]["annotations"]

    assert written["id"].startswith("<id-")
    assert [one["id"] for one in stored] == [written["id"]]
    assert written["asset_id"] == "<asset-0>"
    assert written["job_id"] == "<job>"
    assert done["stored"]["progress"] == ["pre_labeled", "unannotated", "unannotated"]


def test_a_proposal_names_the_job_asset_and_connection_it_was_made_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origin = _only("rest", "proposal-propose-detect", tmp_path / "a", monkeypatch)["ok"]["origin"]
    other = _only("rest", "proposal-propose-second-asset", tmp_path / "b", monkeypatch)["ok"][
        "origin"
    ]

    assert (origin["job_id"], origin["asset_id"], origin["connection_id"]) == (
        "<job>",
        "<asset-0>",
        "<connection>",
    )
    assert other["asset_id"] == "<asset-1>"
