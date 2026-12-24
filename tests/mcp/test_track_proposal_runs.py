"""A tracking run started over MCP is a recorded run: its proposals outlive the call."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.tracks import TrackWorld, track_world
from tests.mcp._flow import call, call_with_progress, error, payload, workspace
from tests.server._api import served_app

from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.adapters.process_owner import machine_id
from visionset.kernel.domain import (
    TRACK_PROPOSAL_JOB_TYPE,
    Annotation,
    BackgroundJob,
    BackgroundJobState,
    BboxGeometry,
)
from visionset.kernel.services import AnnotationService, TokenService, WorkspaceService
from visionset.mcp.main import READS, TOOLS, WRITES


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> TrackWorld:
    return track_world(workspace(monkeypatch, tmp_path), tmp_path, start_jobs=False)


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


def _arguments(world: TrackWorld, connection: str, **overrides: Any) -> dict[str, Any]:
    return {
        "job_id": world.jobs[1],
        "connection": connection,
        "source_id": world.source,
        "start": 4,
        "end": 5,
        **overrides,
    }


def _job_state(world: TrackWorld) -> str:
    return str(payload(call("get_job", job_id=world.jobs[1]))["state"])


def _tracking_rows(root: Path) -> list[BackgroundJob]:
    with WorkspaceService.open(root) as opened:
        return opened.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE})


def _root(tmp_path: Path) -> Path:
    return tmp_path / "ws"


def test_the_run_is_recorded_and_read_again_unchanged_writing_nothing(
    world: TrackWorld, tmp_path: Path
) -> None:
    connection = _detector()
    before = payload(call("list_tracks", source_id=world.source))

    proposed, heard = call_with_progress("propose_tracks", **_arguments(world, connection))
    answered = payload(proposed)
    run_id = answered["run_id"]
    (row,) = _tracking_rows(_root(tmp_path))
    assert str(row.id) == run_id
    assert row.state is BackgroundJobState.SUCCEEDED
    assert row.worker is not None and row.worker.startswith("inline:")
    assert heard
    assert all(run_id in (message or "") for _, _, message in heard)

    by_id = payload(call("get_track_proposals", job_id=world.jobs[1], run_id=run_id))
    newest = payload(call("get_track_proposals", job_id=world.jobs[1]))
    assert by_id == newest == answered
    assert payload(call("list_tracks", source_id=world.source)) == before

    again = payload(call("propose_tracks", **_arguments(world, connection)))
    assert again["run_id"] != run_id
    assert again["tracks"] == answered["tracks"]
    assert payload(call("get_track_proposals", job_id=world.jobs[1]))["run_id"] == again["run_id"]
    assert payload(call("get_track_proposals", job_id=world.jobs[1], run_id=run_id)) == answered

    accept = {"job_id": world.jobs[1], "origin": by_id["origin"], "tracks": by_id["tracks"]}
    assert _job_state(world) == "pending"
    first = payload(call("accept_track_proposals", **accept))
    assert [t["id"] for t in first["tracks"]] == [answered["tracks"][0]["id"]]
    assert first["job_started"] is True
    assert _job_state(world) == "in_progress"
    second = payload(call("accept_track_proposals", **accept))
    assert (second["already_accepted"], second["job_started"]) == (1, False)


def test_rest_and_mcp_read_one_run_the_same(world: TrackWorld, tmp_path: Path) -> None:
    root = _root(tmp_path)
    connection = _detector()
    answered = payload(call("propose_tracks", **_arguments(world, connection)))

    with WorkspaceService.open(root) as opened:
        secret = TokenService(opened).create("parity").secret
    with TestClient(served_app(root), headers={"Authorization": f"Bearer {secret}"}) as client:
        read = client.get(f"/jobs/{world.jobs[1]}/track-proposals/{answered['run_id']}")
    assert read.status_code == 200, read.text
    assert {"run_id": answered["run_id"], **read.json()} == answered


def test_a_launch_refused_before_running_records_no_run(world: TrackWorld, tmp_path: Path) -> None:
    connection = _detector()
    masked = call("propose_tracks", **_arguments(world, connection, mode="mask_propagation"))
    assert error(masked)["code"] == "TRACKING_MODE_UNSUPPORTED"
    beyond = call("propose_tracks", **_arguments(world, connection, end=99))
    assert error(beyond)["code"] == "INVALID_SEQUENCE_RANGE"
    assert _tracking_rows(_root(tmp_path)) == []


def test_reading_a_run_that_is_not_there_is_refused_typed(
    world: TrackWorld, tmp_path: Path
) -> None:
    assert error(call("get_track_proposals", job_id=world.jobs[1]))["code"] == (
        "BACKGROUND_JOB_NOT_FOUND"
    )
    connection = _detector()
    run_id = payload(call("propose_tracks", **_arguments(world, connection)))["run_id"]

    other_job = call("get_track_proposals", job_id=world.jobs[0], run_id=run_id)
    assert error(other_job)["code"] == "BACKGROUND_JOB_NOT_FOUND"
    unknown = call("get_track_proposals", job_id=world.jobs[1], run_id=str(uuid4()))
    assert error(unknown)["code"] == "BACKGROUND_JOB_NOT_FOUND"
    malformed = call("get_track_proposals", job_id=world.jobs[1], run_id="nope")
    assert error(malformed)["code"] == "VALIDATION_ERROR"


def _unsettled(root: Path, job_id: str, worker: str) -> UUID:
    with WorkspaceService.open(root) as opened:
        row = opened.job_queue.add_live(
            BackgroundJob(
                type=TRACK_PROPOSAL_JOB_TYPE,
                payload={"job_id": job_id},
                state=BackgroundJobState.RUNNING,
                attempt=1,
                worker=worker,
            )
        )
    assert row is not None
    return row.id


def test_a_run_still_going_or_whose_process_ended_proposes_nothing_yet(
    world: TrackWorld, tmp_path: Path
) -> None:
    root = _root(tmp_path)
    running = _unsettled(root, world.jobs[1], "dispatcher")
    still = error(call("get_track_proposals", job_id=world.jobs[1], run_id=str(running)))
    assert still["code"] == "TRACK_PROPOSALS_NOT_READY"
    assert "running" in still["message"]

    # A pid above Linux's pid_max ceiling names a process that cannot exist.
    gone = _unsettled(root, world.jobs[1], f"inline:elsewhere:4194399::{machine_id()}")
    ended = error(call("get_track_proposals", job_id=world.jobs[1], run_id=str(gone)))
    assert ended["code"] == "TRACK_PROPOSALS_NOT_READY"
    assert "propose again" in ended["message"]
    assert error(call("get_track_proposals", job_id=world.jobs[1]))["message"] == ended["message"]


def test_a_retrieved_proposal_keeps_its_staleness_and_reviewed_frame_checks(
    world: TrackWorld,
) -> None:
    connection = _detector()
    run_id = payload(call("propose_tracks", **_arguments(world, connection)))["run_id"]
    read = payload(call("get_track_proposals", job_id=world.jobs[1], run_id=run_id))
    accept = {"job_id": world.jobs[1], "origin": read["origin"], "tracks": read["tracks"]}

    drawn = {"type": "bbox", "x": 1.0, "y": 1.0, "width": 4.0, "height": 4.0}
    payload(
        call(
            "add_annotations",
            job_id=world.jobs[1],
            annotations=[
                {
                    "asset_id": world.assets[5],
                    "label_class": "car",
                    "geometry": drawn,
                    "provenance": "human",
                }
            ],
        )
    )
    assert error(call("accept_track_proposals", **accept))["code"] == "PROPOSAL_STALE"

    rerun = payload(call("propose_tracks", **_arguments(world, connection, end=4)))
    settled = call(
        "set_asset_progress", job_id=world.jobs[1], asset_id=world.assets[4], progress="skipped"
    )
    payload(settled)
    refused = call(
        "accept_track_proposals",
        job_id=world.jobs[1],
        origin=rerun["origin"],
        tracks=rerun["tracks"],
    )
    assert error(refused)["code"] == "ASSET_NOT_WRITABLE"
    assert payload(call("list_tracks", source_id=world.source))["total"] == 1


def test_a_refused_acceptance_leaves_the_job_pending(world: TrackWorld, tmp_path: Path) -> None:
    connection = _detector()
    read = payload(call("propose_tracks", **_arguments(world, connection)))
    with WorkspaceService.open(_root(tmp_path)) as opened:
        AnnotationService(opened).add(
            UUID(world.jobs[1]),
            [
                Annotation(
                    asset_id=UUID(world.assets[5]),
                    label_class="car",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=1.0, width=4.0, height=4.0),
                    provenance="human",
                )
            ],
        )

    refused = call(
        "accept_track_proposals",
        job_id=world.jobs[1],
        origin=read["origin"],
        tracks=read["tracks"],
    )

    assert error(refused)["code"] == "PROPOSAL_STALE"
    assert "job_started" not in refused.structured_content
    assert _job_state(world) == "pending"


def test_the_proposal_tools_are_registered_with_what_they_do() -> None:
    annotated = {tool.__name__: hint for tool, hint in TOOLS}
    assert annotated["propose_tracks"] is WRITES
    assert annotated["get_track_proposals"] is READS
    assert annotated["accept_track_proposals"] is WRITES
