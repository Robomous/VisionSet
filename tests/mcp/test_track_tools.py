"""The track tools: an agent reads occurrences, builds a track and restructures it."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.fixtures.tracks import FRAMES, TrackWorld, repeat_clip, track_world
from tests.mcp._flow import call, error, payload, workspace

from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TrackWorld:
    return track_world(workspace(monkeypatch, tmp_path), tmp_path)


def _positions(track: dict[str, Any]) -> list[int]:
    return [o["position"] for o in track["observations"]]


def test_occurrences_tracks_and_status_are_read(world: TrackWorld) -> None:
    occurrences = payload(call("list_frame_occurrences", source_id=world.source))
    assert [o["id"] for o in occurrences["items"]] == list(world.occurrences)
    assert occurrences["total"] == FRAMES

    (track,) = payload(call("list_tracks", source_id=world.source))["items"]
    assert track["id"] == world.track
    assert _positions(track) == [0, 1]

    status = payload(call("get_track_status", track_id=world.track, batch_id=world.batch))
    assert status["settled"] is True
    assert status["progress"]["annotated"] == 2


def test_get_track_answers_the_wire_projection_with_its_observations(world: TrackWorld) -> None:
    got = payload(call("get_track", track_id=world.track))
    (listed,) = payload(call("list_tracks", source_id=world.source))["items"]
    assert got == listed
    assert got["label_class"] == "car"
    assert got["source_id"] == world.source
    assert _positions(got) == [0, 1]
    assert all(o["occurrence_id"] and o["annotation_id"] for o in got["observations"])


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


def test_an_asset_s_occurrences_name_every_source_it_sits_in(
    world: TrackWorld, tmp_path: Path
) -> None:
    second = repeat_clip(tmp_path / "ws", [0])
    found = payload(call("list_asset_occurrences", asset_id=world.assets[0]))
    assert [(o["source_id"], o["position"]) for o in found["items"]] == [
        (world.source, 0),
        (second, 0),
    ]
    assert error(call("list_asset_occurrences", asset_id=str(uuid4())))["code"] == (
        "ASSET_NOT_FOUND"
    )


def test_an_agent_builds_and_restructures_a_track(world: TrackWorld) -> None:
    job = world.jobs[0]
    created = payload(call("create_track", source_id=world.source, label_class="car"))
    assert created["observations"] == []
    observed = payload(
        call(
            "observe_track",
            job_id=job,
            track_id=created["id"],
            occurrence_id=world.occurrences[2],
            annotation_id=world.spare[2],
        )
    )
    assert _positions(observed) == [2]

    merged = payload(
        call("merge_tracks", job_id=job, track_id=world.track, absorbed_track_id=created["id"])
    )
    assert _positions(merged) == [0, 1, 2]

    renamed = payload(call("set_track_class", job_id=job, track_id=world.track, label_class="van"))
    assert renamed["label_class"] == "van"

    split = payload(
        call("split_track", job_id=job, track_id=world.track, occurrence_id=world.occurrences[1])
    )
    assert _positions(split["kept"]) == [0]
    assert _positions(split["created"]) == [1, 2]

    removed = payload(
        call(
            "unobserve_track", job_id=job, track_id=world.track, occurrence_id=world.occurrences[0]
        )
    )
    assert removed["observations"] == []


def test_unobserve_tracks_removes_several_observations_and_keeps_the_annotations(
    world: TrackWorld,
) -> None:
    job = world.jobs[0]

    removed = payload(
        call(
            "unobserve_tracks",
            job_id=job,
            track_id=world.track,
            occurrence_ids=[world.occurrences[0], world.occurrences[1], world.occurrences[0]],
        )
    )

    assert removed["observations"] == []
    kept = payload(call("list_asset_annotations", job_id=job, asset_id=world.assets[0]))
    assert [a["id"] for a in kept["items"]] == [world.observed[0]]


def test_unobserve_tracks_is_all_or_none(world: TrackWorld) -> None:
    job = world.jobs[0]

    refused = error(
        call(
            "unobserve_tracks",
            job_id=job,
            track_id=world.track,
            occurrence_ids=[world.occurrences[0], world.occurrences[2]],
        )
    )

    assert refused["code"] == "OBSERVATION_NOT_FOUND"
    (track,) = payload(call("list_tracks", source_id=world.source))["items"]
    assert _positions(track) == [0, 1]


def test_unobserve_tracks_leaves_a_track_whose_asset_is_under_review(world: TrackWorld) -> None:
    job = world.jobs[0]
    payload(
        call("set_asset_progress", job_id=job, asset_id=world.assets[1], progress="review_pending")
    )

    refused = error(
        call(
            "unobserve_tracks",
            job_id=job,
            track_id=world.track,
            occurrence_ids=[world.occurrences[0], world.occurrences[1]],
        )
    )

    assert refused["code"] == "ASSET_NOT_WRITABLE"
    (track,) = payload(call("list_tracks", source_id=world.source))["items"]
    assert _positions(track) == [0, 1]


def test_delete_keeps_or_removes_the_annotations(world: TrackWorld) -> None:
    other = payload(call("create_track", source_id=world.source, label_class="car"))["id"]
    assert payload(call("delete_track", job_id=world.jobs[0], track_id=other)) == {
        "track_id": other,
        "annotations_deleted": 0,
    }
    deleted = payload(
        call("delete_track", job_id=world.jobs[0], track_id=world.track, with_annotations=True)
    )
    assert deleted == {"track_id": world.track, "annotations_deleted": 2}


def test_refusals_arrive_in_the_envelope(world: TrackWorld) -> None:
    assert error(call("delete_track", job_id=world.jobs[1], track_id=world.track))["code"] == (
        "ASSET_NOT_IN_JOB"
    )
    assert error(call("create_track", source_id=world.stills, label_class="car"))["code"] == (
        "SOURCE_NOT_SEQUENCE"
    )
    refused = error(
        call(
            "observe_track",
            job_id=world.jobs[0],
            track_id=world.track,
            occurrence_id=world.occurrences[2],
            annotation_id=world.van,
        )
    )
    assert refused["code"] == "TRACK_CLASS_MISMATCH"
    assert error(call("list_tracks", source_id="not-a-uuid"))["code"] == "VALIDATION_ERROR"


def test_an_agent_starts_a_track_in_one_write_or_leaves_nothing(world: TrackWorld) -> None:
    started = payload(
        call(
            "start_track",
            job_id=world.jobs[0],
            occurrence_id=world.occurrences[2],
            annotation_id=world.van,
        )
    )
    assert started["label_class"] == "van"
    assert _positions(started) == [2]
    listed = payload(call("list_tracks", source_id=world.source))["total"]
    refused = error(
        call(
            "start_track",
            job_id=world.jobs[0],
            occurrence_id=world.occurrences[3],
            annotation_id=world.spare[3],
        )
    )
    assert refused["code"] == "ASSET_NOT_IN_JOB"
    assert payload(call("list_tracks", source_id=world.source))["total"] == listed


def _detector() -> str:
    created = payload(
        call(
            "create_inference_connection",
            name="multi",
            connection_type="local",
            model_id=STUB_MODEL_ID,
            model_revision=STUB_MULTI_REVISION,
            device="cpu",
            precision="fp32",
        )
    )
    payload(call("download_connection_weights", connection=created["id"]))
    return str(created["id"])


def test_a_proposed_track_is_written_nowhere_until_it_is_accepted_and_accepted_once(
    world: TrackWorld,
) -> None:
    connection = _detector()
    job, before = world.jobs[1], payload(call("list_tracks", source_id=world.source))

    proposed = payload(
        call(
            "propose_tracks",
            job_id=job,
            connection=connection,
            source_id=world.source,
            start=4,
            end=5,
        )
    )
    (track,) = proposed["tracks"]
    assert [frame["position"] for frame in track["frames"]] == [4, 5]
    assert payload(call("list_tracks", source_id=world.source)) == before

    accept = {"job_id": job, "origin": proposed["origin"], "tracks": proposed["tracks"]}
    first = payload(call("accept_track_proposals", **accept))
    again = payload(call("accept_track_proposals", **accept))
    assert [t["id"] for t in first["tracks"]] == [track["id"]]
    assert first["annotations_written"] == 2
    assert (again["annotations_written"], again["already_accepted"]) == (0, 1)


def test_track_proposals_are_refused_in_the_envelope(world: TrackWorld) -> None:
    connection = _detector()
    arguments = {
        "job_id": world.jobs[1],
        "connection": connection,
        "source_id": world.source,
        "start": 4,
        "end": 5,
    }

    masked = call("propose_tracks", **arguments, mode="mask_propagation")
    assert error(masked)["code"] == "TRACKING_MODE_UNSUPPORTED"
    assert error(call("propose_tracks", **{**arguments, "end": 99}))["code"] == (
        "INVALID_SEQUENCE_RANGE"
    )
    assert error(call("propose_tracks", **{**arguments, "start": 5, "end": 4}))["code"] == (
        "INVALID_SEQUENCE_RANGE"
    )

    proposed = payload(call("propose_tracks", **arguments))
    proposed["tracks"][0]["label_class"] = "van"
    edited = call(
        "accept_track_proposals",
        job_id=world.jobs[1],
        origin=proposed["origin"],
        tracks=proposed["tracks"],
    )
    assert error(edited)["code"] == "PROPOSAL_MISMATCH"
