"""``visionset track``: occurrences read, tracks created, observed, restructured, deleted."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import ok, payload, project, run, usage_error, workspace
from tests.cli._rest import rest_get
from tests.fixtures.tracks import FRAMES, TrackWorld, repeat_clip, track_world
from tests.formats.test_cvat import TRACKS, _video_source

from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION, record_tracking_run
from visionset.kernel.domain import (
    TRACK_PROPOSAL_JOB_TYPE,
    AssetProgress,
    ImportLossKind,
    SequenceRange,
)
from visionset.kernel.services import JobService, WorkspaceService

_EVERY_CONSENT = [arg for kind in ImportLossKind for arg in ("--consent-lossy", kind.value)]


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def world(root: Path, tmp_path: Path) -> TrackWorld:
    return track_world(root, tmp_path)


def _refusal(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def _positions(track: dict[str, Any]) -> list[int]:
    return [o["position"] for o in track["observations"]]


def test_occurrences_and_tracks_are_listed(root: Path, world: TrackWorld) -> None:
    occurrences = payload(root, "track", "occurrences", "--source", world.source)
    assert [o["id"] for o in occurrences["items"]] == list(world.occurrences)
    assert occurrences["total"] == FRAMES

    listed = payload(root, "track", "list", "--source", world.source)
    shown = payload(root, "track", "show", world.track)
    assert listed == {"items": [shown], "total": 1}
    assert _positions(shown) == [0, 1]

    text = ok(root, "track", "show", world.track)
    assert world.track in text
    assert world.observed[1] in text


def test_an_asset_lists_its_occurrences_in_every_source(root: Path, world: TrackWorld) -> None:
    second = repeat_clip(root, [99, 1])
    found = payload(root, "track", "occurrences", "--asset", world.assets[1])
    assert [(o["source_id"], o["position"]) for o in found["items"]] == [
        (world.source, 1),
        (second, 1),
    ]
    header, *rows = (
        line.split()
        for line in ok(root, "track", "occurrences", "--asset", world.assets[1]).splitlines()
    )
    assert header == ["ID", "SOURCE", "POSITION", "TIMESTAMP"]
    assert rows == [
        [
            o["id"],
            o["source_id"],
            str(o["position"]),
            "-" if o["timestamp"] is None else f"{o['timestamp']:g}",
        ]
        for o in found["items"]
    ]


def test_a_source_lists_repeated_bytes_as_occurrences_at_each_position(
    root: Path, world: TrackWorld
) -> None:
    repeat = repeat_clip(root, [99, 1, 1])
    found = payload(root, "track", "occurrences", "--source", repeat)
    rest = rest_get(root, f"/sources/{repeat}/occurrences")

    assert found == rest
    assert [o["position"] for o in found["items"]] == [0, 1, 2]
    assert found["items"][1]["asset_id"] == found["items"][2]["asset_id"] == world.assets[1]
    assert found["items"][1]["id"] != found["items"][2]["id"]


def test_an_unknown_source_has_no_occurrences_to_list(root: Path, world: TrackWorld) -> None:
    assert _refusal(root, "track", "occurrences", "--source", str(uuid4()))["code"] == (
        "SOURCE_NOT_FOUND"
    )


@pytest.mark.parametrize("targets", [(), ("--source", "s", "--asset", "a")])
def test_occurrences_take_exactly_one_target(
    root: Path, world: TrackWorld, targets: tuple[str, ...]
) -> None:
    argv = {"s": world.source, "a": world.assets[0]}
    result = run(root, "track", "occurrences", *(argv.get(a, a) for a in targets))
    assert result.exit_code == 2
    assert "exactly one of --source and --asset" in usage_error(result)


def test_an_unknown_asset_has_no_occurrences_to_list(root: Path, world: TrackWorld) -> None:
    assert _refusal(root, "track", "occurrences", "--asset", str(uuid4()))["code"] == (
        "ASSET_NOT_FOUND"
    )


def test_status_counts_the_batch_progress(root: Path, world: TrackWorld) -> None:
    status = payload(root, "track", "status", world.track, "--batch", world.batch)
    assert status["progress"]["annotated"] == 2
    assert status["outside"] == 0
    assert status["settled"] is True
    assert "yes" in ok(root, "track", "status", world.track, "--batch", world.batch)


def test_create_prints_the_id_and_refuses_a_taken_external_id(
    root: Path, world: TrackWorld
) -> None:
    created = ok(
        root, "track", "create", "--source", world.source, "--class", "van", "--external-id", "t1"
    )
    assert payload(root, "track", "show", created)["external_id"] == "t1"
    refused = _refusal(
        root, "track", "create", "--source", world.source, "--class", "car", "--external-id", "t1"
    )
    assert refused["code"] == "TRACK_EXTERNAL_ID_TAKEN"
    refused = _refusal(root, "track", "create", "--source", world.stills, "--class", "car")
    assert refused["code"] == "SOURCE_NOT_SEQUENCE"


def test_a_blank_class_or_external_id_is_refused_not_crashed(root: Path, world: TrackWorld) -> None:
    refused = _refusal(root, "track", "create", "--source", world.source, "--class", "")
    assert refused["code"] == "INVALID_NAME"
    refused = _refusal(
        root, "track", "create", "--source", world.source, "--class", "car", "--external-id", ""
    )
    assert refused["code"] == "INVALID_NAME"
    refused = _refusal(
        root, "track", "set-class", world.track, "--job", world.jobs[0], "--class", ""
    )
    assert refused["code"] == "INVALID_NAME"


def test_observe_and_unobserve(root: Path, world: TrackWorld) -> None:
    job = world.jobs[1]
    observed = payload(
        root,
        "track",
        "observe",
        world.track,
        "--job",
        job,
        "--occurrence",
        world.occurrences[3],
        "--annotation",
        world.spare[3],
    )
    assert _positions(observed) == [0, 1, 3]
    removed = payload(
        root, "track", "unobserve", world.track, "--job", job, "--occurrence", world.occurrences[3]
    )
    assert _positions(removed) == [0, 1]
    refused = _refusal(
        root, "track", "unobserve", world.track, "--job", job, "--occurrence", world.occurrences[3]
    )
    assert refused["code"] == "OBSERVATION_NOT_FOUND"


def test_unobserve_takes_several_occurrences_together(root: Path, world: TrackWorld) -> None:
    job = world.jobs[0]

    removed = payload(
        root,
        "track",
        "unobserve",
        world.track,
        "--job",
        job,
        "--occurrence",
        world.occurrences[0],
        "--occurrence",
        world.occurrences[1],
    )

    assert removed["observations"] == []
    kept = payload(root, "annotation", "list", job, world.assets[0])
    assert [a["id"] for a in kept["items"]] == [world.observed[0]]


def test_unobserve_several_is_all_or_none(root: Path, world: TrackWorld) -> None:
    job = world.jobs[0]

    refused = _refusal(
        root,
        "track",
        "unobserve",
        world.track,
        "--job",
        job,
        "--occurrence",
        world.occurrences[0],
        "--occurrence",
        world.occurrences[2],
    )

    assert refused["code"] == "OBSERVATION_NOT_FOUND"
    assert _positions(payload(root, "track", "show", world.track)) == [0, 1]


def test_unobserve_several_refuses_an_asset_under_review(root: Path, world: TrackWorld) -> None:
    job = world.jobs[0]
    with WorkspaceService.open(root) as service:
        JobService(service).mark(UUID(job), UUID(world.assets[1]), AssetProgress.REVIEW_PENDING)

    refused = _refusal(
        root,
        "track",
        "unobserve",
        world.track,
        "--job",
        job,
        "--occurrence",
        world.occurrences[0],
        "--occurrence",
        world.occurrences[1],
    )

    assert refused["code"] == "ASSET_NOT_WRITABLE"
    assert _positions(payload(root, "track", "show", world.track)) == [0, 1]


def test_set_class_merge_and_split(root: Path, world: TrackWorld) -> None:
    job = world.jobs[0]
    renamed = payload(root, "track", "set-class", world.track, "--job", job, "--class", "van")
    assert renamed["label_class"] == "van"
    payload(root, "track", "set-class", world.track, "--job", job, "--class", "car")

    other = ok(root, "track", "create", "--source", world.source, "--class", "car")
    ok(
        root,
        "track",
        "observe",
        other,
        "--job",
        job,
        "--occurrence",
        world.occurrences[2],
        "--annotation",
        world.spare[2],
    )
    merged = payload(root, "track", "merge", world.track, other, "--job", job)
    assert _positions(merged) == [0, 1, 2]

    split = payload(
        root, "track", "split", world.track, "--job", job, "--occurrence", world.occurrences[2]
    )
    assert _positions(split["kept"]) == [0, 1]
    assert _positions(split["created"]) == [2]
    assert split["created"]["label_class"] == "car"


def test_a_write_through_a_job_not_holding_the_track_is_refused(
    root: Path, world: TrackWorld
) -> None:
    refused = _refusal(root, "track", "delete", world.track, "--job", world.jobs[1])
    assert refused["code"] == "ASSET_NOT_IN_JOB"


def test_delete_reports_what_it_removed(root: Path, world: TrackWorld) -> None:
    deleted = payload(root, "track", "delete", world.track, "--job", world.jobs[0])
    assert deleted == {"track_id": world.track, "annotations_deleted": 0}
    assert _refusal(root, "track", "show", world.track)["code"] == "TRACK_NOT_FOUND"


def test_delete_with_annotations_counts_them(root: Path, world: TrackWorld) -> None:
    deleted = payload(
        root, "track", "delete", world.track, "--job", world.jobs[0], "--with-annotations"
    )
    assert deleted == {"track_id": world.track, "annotations_deleted": 2}


def test_an_unknown_track_exits_one(root: Path, world: TrackWorld) -> None:
    result = run(root, "track", "show", str(uuid4()))
    assert result.exit_code == 1
    assert "no track" in result.output


def test_unknown_timing_reads_as_a_dash_and_as_null(root: Path, tmp_path: Path) -> None:
    src = _video_source(tmp_path / "task", TRACKS)
    name = project(root, "cvat")
    imported = payload(root, "import", "cvat-video", str(src), "--project", name, *_EVERY_CONSENT)
    (source,) = imported["source_ids"]

    listed = payload(root, "track", "occurrences", "--source", source)
    assert {o["timestamp"] for o in listed["items"]} == {None}
    shown = payload(root, "track", "list", "--source", source)
    assert {o["timestamp"] for t in shown["items"] for o in t["observations"]} == {None}

    rows = ok(root, "track", "occurrences", "--source", source).splitlines()[1:]
    assert rows
    assert all(row.split()[2] == "-" for row in rows)


def test_start_creates_and_observes_in_one_write_or_leaves_nothing(
    root: Path, world: TrackWorld
) -> None:
    started = payload(
        root,
        "track",
        "start",
        "--job",
        world.jobs[0],
        "--occurrence",
        world.occurrences[2],
        "--annotation",
        world.van,
    )
    assert started["label_class"] == "van"
    assert _positions(started) == [2]
    listed = payload(root, "track", "list", "--source", world.source)["total"]
    refused = _refusal(
        root,
        "track",
        "start",
        "--job",
        world.jobs[0],
        "--occurrence",
        world.occurrences[3],
        "--annotation",
        world.spare[3],
    )
    assert refused["code"] == "ASSET_NOT_IN_JOB"
    assert payload(root, "track", "list", "--source", world.source)["total"] == listed


def _detector(root: Path) -> None:
    ok(
        root,
        *("inference", "create", "multi", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "multi")


def _propose(root: Path, world: TrackWorld, *extra: str) -> dict[str, Any]:
    return payload(
        root,
        *("track", "propose", world.jobs[1], "--connection", "multi"),
        *("--source", world.source, "--start", "4", "--end", "5", *extra),
    )


def _without_run(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in document.items() if k != "run_id"}


def test_propose_records_a_run_that_proposals_reads_back(root: Path, world: TrackWorld) -> None:
    _detector(root)

    proposed = _propose(root, world)

    stored = payload(root, "track", "proposals", world.jobs[1], "--run", proposed["run_id"])
    assert stored == proposed
    with WorkspaceService.open(root) as service:
        (row,) = service.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE})
    assert (str(row.id), row.state.value) == (proposed["run_id"], "succeeded")


def test_propose_prints_the_run_id_to_read_it_again_by(root: Path, world: TrackWorld) -> None:
    _detector(root)

    result = run(
        root,
        *("track", "propose", world.jobs[1], "--connection", "multi"),
        *("--source", world.source, "--start", "4", "--end", "5"),
    )

    assert result.exit_code == 0, result.output
    out = result.output
    assert "track proposals" in out
    with WorkspaceService.open(root) as service:
        (row,) = service.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE})
    assert str(row.id) in out


def test_propose_writes_nothing_and_accept_stores_it_once(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    _detector(root)
    before = payload(root, "track", "list", "--source", world.source)

    proposed = _propose(root, world)
    assert [one["label_class"] for one in proposed["tracks"]] == ["car"]
    assert all([f["position"] for f in t["frames"]] == [4, 5] for t in proposed["tracks"])
    assert payload(root, "track", "list", "--source", world.source) == before

    document = tmp_path / "tracks.json"
    document.write_text(json.dumps(proposed), encoding="utf-8")
    chosen = proposed["tracks"][0]["id"]
    first = payload(
        root, "track", "accept-proposals", world.jobs[1], str(document), "--only", chosen
    )
    again = payload(
        root, "track", "accept-proposals", world.jobs[1], str(document), "--only", chosen
    )

    assert [t["id"] for t in first["tracks"]] == [chosen]
    assert first["annotations_written"] == 2
    assert (again["annotations_written"], again["already_accepted"]) == (0, 1)


def _record_run(root: Path, world: TrackWorld) -> None:
    connection = payload(root, "inference", "show", "multi")["id"]
    with WorkspaceService.open(root) as service:
        record_tracking_run(
            service,
            job_id=UUID(world.jobs[1]),
            connection_id=UUID(connection),
            sequence=SequenceRange(source_id=UUID(world.source), start=4, end=5),
        )


def test_proposals_reads_a_recorded_run_without_writing(root: Path, world: TrackWorld) -> None:
    _detector(root)
    proposed = _without_run(_propose(root, world))
    _record_run(root, world)
    before = payload(root, "track", "list", "--source", world.source)

    newest = payload(root, "track", "proposals", world.jobs[1])
    named = payload(root, "track", "proposals", world.jobs[1], "--run", newest["run_id"])

    assert named == newest
    assert {k: v for k, v in newest.items() if k != "run_id"} == proposed
    assert newest == rest_get(root, f"/jobs/{world.jobs[1]}/track-proposals/{newest['run_id']}") | {
        "run_id": newest["run_id"]
    }
    assert payload(root, "track", "list", "--source", world.source) == before
    assert proposed["tracks"][0]["id"] in ok(root, "track", "proposals", world.jobs[1])


def test_proposals_refuses_what_has_no_run(root: Path, world: TrackWorld) -> None:
    _detector(root)
    _record_run(root, world)

    assert _refusal(root, "track", "proposals", world.jobs[0])["code"] == (
        "BACKGROUND_JOB_NOT_FOUND"
    )
    assert _refusal(root, "track", "proposals", world.jobs[1], "--run", str(uuid4()))["code"] == (
        "BACKGROUND_JOB_NOT_FOUND"
    )


def test_propose_refuses_mask_propagation_and_a_range_past_the_clip(
    root: Path, world: TrackWorld
) -> None:
    _detector(root)

    masked = _refusal(
        root,
        *("track", "propose", world.jobs[0], "--connection", "multi", "--source", world.source),
        *("--start", "0", "--end", "2", "--mode", "mask_propagation"),
    )
    assert masked["code"] == "TRACKING_MODE_UNSUPPORTED"
    beyond = _refusal(
        root,
        *("track", "propose", world.jobs[0], "--connection", "multi", "--source", world.source),
        *("--start", "0", "--end", "99"),
    )
    assert beyond["code"] == "INVALID_SEQUENCE_RANGE"
    no_overlap = run(
        root,
        *("track", "propose", world.jobs[0], "--connection", "multi", "--source", world.source),
        *("--start", "0", "--end", "2", "--iou-threshold", "0"),
    )
    assert no_overlap.exit_code == 2, no_overlap.output
    assert "be above 0" in no_overlap.output


def test_accept_refuses_a_document_for_another_job(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    _detector(root)
    document = tmp_path / "tracks.json"
    document.write_text(json.dumps(_propose(root, world)), encoding="utf-8")

    result = run(root, "track", "accept-proposals", world.jobs[0], str(document))

    assert result.exit_code == 2, result.output
