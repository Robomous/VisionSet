"""The track tools: an agent reads occurrences, builds a track and restructures it."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from tests.fixtures.tracks import TrackWorld, repeat_clip, track_world
from tests.mcp._flow import call, error, payload, workspace


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TrackWorld:
    return track_world(workspace(monkeypatch, tmp_path), tmp_path)


def test_get_track_refuses_an_unknown_or_malformed_id(world: TrackWorld) -> None:
    assert error(call("get_track", track_id=str(uuid4())))["code"] == "TRACK_NOT_FOUND"
    assert error(call("get_track", track_id="nope"))["code"] == "VALIDATION_ERROR"


def test_get_track_reads_a_track_of_a_second_source_by_id_alone(
    world: TrackWorld, tmp_path: Path
) -> None:
    second = repeat_clip(tmp_path / "ws", [0])
    other = payload(call("create_track", source_id=second, label_class="car"))
    got = payload(call("get_track", track_id=other["id"]))
    assert got["source_id"] == second
    assert got["id"] != world.track
