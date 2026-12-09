"""A recipe scenario's outcome says which recipe, which project and which asset it is about.

The cross-surface comparison is only as strong as the references in an outcome: a surface that
updated, deleted or rendered the wrong entity must not compare equal to one that did not.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS
from tests.surfaces.families import recipes
from tests.surfaces.test_cross_surface_parity import SCENARIOS, run_scenario

BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


def _sdk(
    scenario_name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **arguments: Any
) -> Any:
    scenario = BY_NAME[scenario_name]
    only_sdk = replace(scenario, surfaces=("sdk",), arguments={**scenario.arguments, **arguments})
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run_scenario(only_sdk, tmp_path, monkeypatch)["sdk"]["ok"]


def test_an_update_names_the_recipe_it_replaced_and_leaves_the_other_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _sdk("recipe-update", tmp_path, monkeypatch)

    assert done["answered"]["id"] == "<recipe-lb>"
    assert done["answered"]["project_id"] == "<project>"
    by_id = {one["id"]: one for one in done["stored"]}
    assert set(by_id) == {"<recipe-lb>", "<recipe-other>"}
    assert by_id["<recipe-lb>"]["spec"]["variants_per_asset"] == 2
    assert by_id["<recipe-other>"]["spec"]["variants_per_asset"] == 0


def test_an_update_of_the_other_recipe_does_not_compare_equal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    right = _sdk("recipe-update", tmp_path / "right", monkeypatch)
    wrong = _sdk("recipe-update", tmp_path / "wrong", monkeypatch, name="other")

    assert right != wrong
    assert wrong["answered"]["id"] == "<recipe-other>"


def test_a_delete_names_the_recipe_that_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    right = _sdk("recipe-delete", tmp_path / "right", monkeypatch)
    wrong = _sdk("recipe-delete", tmp_path / "wrong", monkeypatch, name="aug")

    assert right["removed"] == {"name": "lb", "id": "<recipe-lb>"}
    assert [one["id"] for one in right["stored"]] == ["<recipe-aug>"]
    assert right != wrong


def test_a_preview_names_its_asset_and_carries_its_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = _sdk("recipe-preview-base", tmp_path / "first", monkeypatch)
    second = _sdk("recipe-preview-base", tmp_path / "second", monkeypatch, asset=1)

    assert first["preview"]["asset_id"] == "<asset-0>"
    assert second["preview"]["asset_id"] == "<asset-1>"
    assert first != second
    assert len(first["preview"]["annotations"]) == 1


def test_the_rest_answers_a_different_recipe_when_the_name_differs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = replace(BY_NAME["recipe-get"], surfaces=("rest",))
    other = replace(scenario, arguments={"name": "lb"})

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    aug = run_scenario(scenario, tmp_path / "a", monkeypatch)["rest"]
    lb = run_scenario(other, tmp_path / "b", monkeypatch)["rest"]

    assert aug["ok"]["answered"]["id"] == "<recipe-aug>"
    assert lb["ok"]["answered"]["id"] == "<recipe-lb>"
    assert aug != lb


def test_an_unconfirmed_mcp_delete_removes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = BY_NAME["recipe-delete-unconfirmed-mcp"]
    world = world_.build(tmp_path / "ws", scenario.stage)
    assert scenario.prepare is not None
    scenario.prepare(world)

    outcome = DRIVERS["mcp"](world, tmp_path, monkeypatch).recipe_delete("lb", confirm=False)

    assert outcome["refused"]["code"] == "CONFIRMATION_REQUIRED"
    assert [one["name"] for one in recipes._state(world)] == ["lb"]
