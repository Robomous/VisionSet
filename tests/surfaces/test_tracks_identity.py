"""Which occurrence, annotation and track a track outcome names, and how a mix-up shows (#1627)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS
from tests.surfaces._surfaces import Outcome
from tests.surfaces.families import tracks

JOB = {"job": "job-a"}


def _sdk(tmp_path: Path, prepare: Callable[[world_.World], None]) -> Any:
    world = world_.build(tmp_path / "ws", "empty")
    prepare(world)
    return DRIVERS["sdk"](world, tmp_path)


def _observations(outcome: Outcome, key: str = "track") -> list[dict[str, Any]]:
    return outcome["ok"][key]["observations"]


def test_a_track_names_each_occurrence_asset_and_annotation_once(tmp_path: Path) -> None:
    surface = _sdk(tmp_path, tracks._clip)

    found = surface.track_get(track="track")

    assert found["ok"]["track"]["id"] == "<track>"
    assert [
        (o["occurrence_id"], o["asset_id"], o["annotation_id"]) for o in _observations(found)
    ] == [
        ("<occ-0>", "<asset-0>", "<box-0>"),
        ("<occ-1>", "<asset-1>", "<box-1>"),
    ]


def test_a_swapped_or_collapsed_observation_would_not_compare_equal(tmp_path: Path) -> None:
    surface = _sdk(tmp_path, tracks._clip)
    found = surface.track_get(track="track")

    swapped = copy.deepcopy(found)
    first, second = _observations(swapped)
    first["annotation_id"], second["annotation_id"] = (
        second["annotation_id"],
        first["annotation_id"],
    )
    collapsed = copy.deepcopy(found)
    _observations(collapsed)[1]["occurrence_id"] = "<occ-0>"
    wrong_asset = copy.deepcopy(found)
    _observations(wrong_asset)[0]["asset_id"] = "<asset-2>"

    assert swapped != found
    assert collapsed != found
    assert wrong_asset != found


def test_a_merge_moves_the_absorbed_observations_and_removes_the_absorbed_track(
    tmp_path: Path,
) -> None:
    surface = _sdk(tmp_path, tracks._peers)

    merged = surface.track_merge(**JOB, track="track", absorbed="other")

    survivor = merged["ok"]["track"]
    assert survivor["id"] == "<track>"
    assert survivor["external_id"] == "ext-7"
    assert [o["annotation_id"] for o in survivor["observations"]] == [
        "<box-0>",
        "<box-1>",
        "<spare-2>",
    ]
    ids = [one["id"] for one in merged["ok"]["state"]["tracks"]]
    assert ids == ["<track>", "<van-track>", "<dup>"]
    assert "<other>" not in str(merged)


def test_a_split_partitions_the_observations_between_the_kept_and_the_new_track(
    tmp_path: Path,
) -> None:
    surface = _sdk(tmp_path, tracks._clip)

    split = surface.track_split(**JOB, track="track", occurrence="occ-1")

    kept, created = split["ok"]["split"]["kept"], split["ok"]["split"]["created"]
    assert kept["id"] == "<track>"
    assert created["id"] == "<track-1>"
    assert [o["occurrence_id"] for o in kept["observations"]] == ["<occ-0>"]
    assert [o["occurrence_id"] for o in created["observations"]] == ["<occ-1>"]
    assert [o["annotation_id"] for o in created["observations"]] == ["<box-1>"]

    collapsed = copy.deepcopy(split)
    collapsed["ok"]["split"]["created"]["id"] = "<track>"
    reversed_halves = copy.deepcopy(split)
    reversed_halves["ok"]["split"]["kept"], reversed_halves["ok"]["split"]["created"] = (
        created,
        kept,
    )
    assert collapsed != split
    assert reversed_halves != split


def test_a_refused_start_leaves_no_track_behind_and_the_outcome_shows_it(tmp_path: Path) -> None:
    surface = _sdk(tmp_path, tracks._clip)

    refused = surface.track_start(**JOB, occurrence="occ-3", annotation="spare-3")

    assert refused["refused"]["code"] == "ASSET_NOT_IN_JOB"
    assert [one["id"] for one in refused["state"]["tracks"]] == ["<track>"]


def test_a_class_change_rewrites_the_annotations_the_track_observes(tmp_path: Path) -> None:
    surface = _sdk(tmp_path, tracks._clip)

    changed = surface.track_set_class(**JOB, track="track", label_class="van")

    classes = {a["id"]: a["label_class"] for a in changed["ok"]["state"]["annotations"]}
    assert classes["<box-0>"] == classes["<box-1>"] == "van"
    assert classes["<spare-2>"] == "car"


def test_an_accepted_track_names_the_run_it_came_from_and_the_frames_it_observes(
    tmp_path: Path,
) -> None:
    surface = _sdk(tmp_path, tracks._proposed)

    accepted = surface.track_accept(job="job-b", run="run", edit=None)

    (stored,) = accepted["ok"]["accepted"]["tracks"]
    assert [o["occurrence_id"] for o in stored["observations"]] == ["<occ-4>", "<occ-5>"]
    written = [a for a in accepted["ok"]["state"]["annotations"] if a["provenance"] == "model"]
    assert [a["asset_id"] for a in written] == ["<asset-4>", "<asset-5>"]
    assert {a["id"] for a in written} == {o["annotation_id"] for o in stored["observations"]}
