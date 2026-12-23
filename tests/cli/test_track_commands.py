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
    ImportLossKind,
    SequenceRange,
)
from visionset.kernel.services import WorkspaceService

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

    for targets in ((), ("--source", world.source, "--asset", world.assets[0])):
        result = run(root, "track", "occurrences", *targets)
        assert result.exit_code == 2
        assert "exactly one of --source and --asset" in usage_error(result)

    status = payload(root, "track", "status", world.track, "--batch", world.batch)
    assert status["progress"]["annotated"] == 2
    assert status["outside"] == 0
    assert status["settled"] is True
    assert "yes" in ok(root, "track", "status", world.track, "--batch", world.batch)

    result = run(root, "track", "show", str(uuid4()))
    assert result.exit_code == 1
    assert "no track" in result.output


def test_create_prints_the_id_and_refuses_a_taken_or_blank_name(
    root: Path, world: TrackWorld
) -> None:
    create = ("track", "create", "--source", world.source, "--class")
    created = ok(root, *create, "van", "--external-id", "t1")
    assert payload(root, "track", "show", created)["external_id"] == "t1"

    set_class = ("track", "set-class", world.track, "--job", world.jobs[0], "--class", "")
    for argv, code in (
        ((*create, "car", "--external-id", "t1"), "TRACK_EXTERNAL_ID_TAKEN"),
        (("track", "create", "--source", world.stills, "--class", "car"), "SOURCE_NOT_SEQUENCE"),
        ((*create, ""), "INVALID_NAME"),
        ((*create, "car", "--external-id", ""), "INVALID_NAME"),
        (set_class, "INVALID_NAME"),
    ):
        assert _refusal(root, *argv)["code"] == code, argv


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


def test_propose_records_a_run_and_writes_nothing_until_accept_stores_it_once(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    _detector(root)
    job = world.jobs[1]
    before = payload(root, "track", "list", "--source", world.source)

    proposed = _propose(root, world)
    assert [one["label_class"] for one in proposed["tracks"]] == ["car"]
    assert all([f["position"] for f in t["frames"]] == [4, 5] for t in proposed["tracks"])
    assert payload(root, "track", "list", "--source", world.source) == before
    assert payload(root, "track", "proposals", job, "--run", proposed["run_id"]) == proposed
    with WorkspaceService.open(root) as service:
        (row,) = service.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE})
    assert (str(row.id), row.state.value) == (proposed["run_id"], "succeeded")

    printed = run(
        root,
        *("track", "propose", job, "--connection", "multi"),
        *("--source", world.source, "--start", "4", "--end", "5"),
    )
    assert printed.exit_code == 0, printed.output
    assert "track proposals" in printed.output
    with WorkspaceService.open(root) as service:
        runs = service.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE})
    (new,) = {str(one.id) for one in runs} - {proposed["run_id"]}
    assert new in printed.output

    document = tmp_path / "tracks.json"
    document.write_text(json.dumps(proposed), encoding="utf-8")
    other_job = run(root, "track", "accept-proposals", world.jobs[0], str(document))
    assert other_job.exit_code == 2, other_job.output
    chosen = proposed["tracks"][0]["id"]
    accept = ("track", "accept-proposals", job, str(document), "--only", chosen)
    first, again = payload(root, *accept), payload(root, *accept)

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


def test_an_iou_threshold_of_zero_is_a_usage_error(root: Path, world: TrackWorld) -> None:
    _detector(root)

    no_overlap = run(
        root,
        *("track", "propose", world.jobs[0], "--connection", "multi", "--source", world.source),
        *("--start", "0", "--end", "2", "--iou-threshold", "0"),
    )

    assert no_overlap.exit_code == 2, no_overlap.output
    assert "be above 0" in no_overlap.output
