"""Sequence tools: a propose run recorded inline, read back, reviewed and accepted (#1767)."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import anyio
import pytest
from mcp.client import Client
from tests.cli.test_sequence_commands import Cancelling
from tests.fixtures.tracks import TrackWorld, track_world
from tests.inference.test_propagation import Pool
from tests.mcp._flow import call, call_with_progress, error, payload, tool_schemas, workspace

import visionset.inference.propagation as propagation_module
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION, SequenceLabeling
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_REFRESH_JOB_TYPE,
    BackgroundJob,
    BackgroundJobState,
)
from visionset.kernel.services import AnnotationService, WorkspaceService
from visionset.mcp._progress import call_cancelled
from visionset.mcp.main import READS, TOOLS, WRITES, server
from visionset.server.sequence_models import SequenceRunOut


@pytest.fixture()
def pool(monkeypatch: pytest.MonkeyPatch) -> Pool:
    made = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: made)
    return made


@pytest.fixture()
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, pool: Pool) -> TrackWorld:
    return track_world(workspace(monkeypatch, tmp_path), tmp_path)


@pytest.fixture()
def connection(world: TrackWorld) -> str:
    created = payload(
        call(
            "create_inference_connection",
            name="video",
            connection_type="local",
            model_id=STUB_MODEL_ID,
            model_revision=STUB_MULTI_REVISION,
            device="cpu",
            precision="fp32",
        )
    )
    payload(call("download_connection_weights", connection=created["id"]))
    return str(created["id"])


def _root(tmp_path: Path) -> Path:
    return tmp_path / "ws"


def _arguments(world: TrackWorld, connection: str, **overrides: Any) -> dict[str, Any]:
    arguments = {
        "job_id": world.jobs[1],
        "connection": connection,
        "source_id": world.source,
        "start": 3,
        "end": 5,
        "seeds": [{"occurrence_id": world.occurrences[3], "annotation_id": world.spare[3]}],
        "direction": "forward",
        **overrides,
    }
    return {key: value for key, value in arguments.items() if value is not ...}


def _runs(root: Path) -> list[BackgroundJob]:
    with WorkspaceService.open(root) as opened:
        return opened.job_queue.list(types={SEQUENCE_PROPOSAL_JOB_TYPE})


def _labels(root: Path, world: TrackWorld) -> list[Any]:
    with WorkspaceService.open(root) as opened:
        return [
            label
            for position in (4, 5)
            for label in AnnotationService(opened).for_asset(
                UUID(world.jobs[1]), UUID(world.assets[position])
            )
        ]


def _proposed(world: TrackWorld, connection: str) -> dict[str, Any]:
    return payload(call("propose_sequence", **_arguments(world, connection)))


def test_the_tools_are_registered_with_what_they_do() -> None:
    hints = {tool.__name__: annotations for tool, annotations in TOOLS}

    assert hints["propose_sequence"] is WRITES
    assert hints["get_sequence_run"] is READS
    assert hints["review_sequence_proposals"] is READS
    assert hints["accept_sequence_proposals"] is WRITES


def test_the_propose_schema_types_direction_and_the_range() -> None:
    schema = tool_schemas()["propose_sequence"].input_schema

    assert "direction" in schema["required"]
    assert "default" not in schema["properties"]["direction"]
    direction = schema["$defs"]["PropagationDirection"]
    assert direction["enum"] == ["forward", "backward", "bidirectional"]
    assert schema["properties"]["start"]["minimum"] == 0
    assert schema["properties"]["end"]["minimum"] == 0
    seed = schema["$defs"]["KeyframeRefInput"]
    assert set(seed["required"]) == {"occurrence_id", "annotation_id"}
    assert seed["additionalProperties"] is False


def test_the_run_is_recorded_reported_and_read_back_writing_nothing(
    world: TrackWorld, connection: str, tmp_path: Path
) -> None:
    proposed, heard = call_with_progress("propose_sequence", **_arguments(world, connection))
    answered = payload(proposed)

    (row,) = _runs(_root(tmp_path))
    assert answered["id"] == str(row.id)
    assert row.state is BackgroundJobState.SUCCEEDED
    assert row.worker is not None and row.worker.startswith("inline:")
    assert (answered["state"], answered["outcome"]) == ("succeeded", "completed")
    assert (answered["done"], answered["total"], answered["unanswered"]) == (3, 3, 0)
    assert [one["position"] for one in answered["proposals"]["proposals"]] == [4, 5]
    assert [progress for progress, _, _ in heard] == sorted({p for p, _, _ in heard})
    assert heard[-1][:2] == (3, 3)
    assert all(answered["id"] in (message or "") for _, _, message in heard)
    read = payload(call("get_sequence_run", job_id=world.jobs[1], run_id=answered["id"]))
    assert read == answered
    with WorkspaceService.open(_root(tmp_path)) as opened:
        found = SequenceLabeling(opened).run(UUID(world.jobs[1]), row.id)
    assert answered == SequenceRunOut.of(found).model_dump(mode="json")
    assert _labels(_root(tmp_path), world) == []


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"start": 5, "end": 3}, "INVALID_SEQUENCE_RANGE"),
        ({"connection": "no-such-model"}, "INFERENCE_CONNECTION_NOT_FOUND"),
        ({"seeds": []}, "INVALID_SEQUENCE_REQUEST"),
        ({"runtime": "another-driver"}, "PROPOSAL_STALE"),
    ],
    ids=["reversed-range", "unknown-connection", "no-seed", "another-runtime"],
)
def test_a_refused_request_answers_its_code_and_records_no_run(
    world: TrackWorld, connection: str, tmp_path: Path, overrides: dict[str, Any], code: str
) -> None:
    refused = error(call("propose_sequence", **{**_arguments(world, connection), **overrides}))

    assert refused["code"] == code
    assert _runs(_root(tmp_path)) == []


@pytest.mark.parametrize(
    "overrides",
    [{"direction": ...}, {"direction": "sideways"}, {"start": -1}],
    ids=["no-direction", "unknown-direction", "negative-start"],
)
def test_an_argument_the_schema_refuses_never_reaches_the_run(
    world: TrackWorld, connection: str, tmp_path: Path, overrides: dict[str, Any]
) -> None:
    result = call("propose_sequence", **_arguments(world, connection, **overrides))

    assert result.is_error
    assert _runs(_root(tmp_path)) == []


def test_a_cancelled_call_keeps_the_answered_frames_readable(
    world: TrackWorld, connection: str, pool: Pool, tmp_path: Path
) -> None:
    held = threading.Event()

    def until_cancelled() -> None:
        held.set()
        deadline = time.monotonic() + 10
        while not call_cancelled():
            assert time.monotonic() < deadline, "the cancel never reached the tool's thread"
            time.sleep(0.005)

    pool.runner = Cancelling(pool, 1, until_cancelled)

    async def go() -> None:
        async with Client(server) as client, anyio.create_task_group() as calls:

            async def running() -> None:
                await client.call_tool("propose_sequence", _arguments(world, connection))

            calls.start_soon(running)
            with anyio.fail_after(10):
                while not held.is_set():
                    await anyio.sleep(0.005)
            calls.cancel_scope.cancel()

    anyio.run(go)

    (row,) = _runs(_root(tmp_path))
    answered = payload(call("get_sequence_run", job_id=world.jobs[1], run_id=str(row.id)))
    assert (answered["state"], answered["outcome"]) == ("cancelled", "cancelled")
    assert (answered["done"], answered["total"], answered["unanswered"]) == (2, 3, 1)
    assert [one["position"] for one in answered["proposals"]["proposals"]] == [4]
    assert _labels(_root(tmp_path), world) == []


def test_a_run_of_another_job_is_not_found(world: TrackWorld, connection: str) -> None:
    run_id = _proposed(world, connection)["id"]

    for job, run in ((world.jobs[0], run_id), (world.jobs[1], str(uuid4()))):
        assert error(call("get_sequence_run", job_id=job, run_id=run))["code"] == (
            "BACKGROUND_JOB_NOT_FOUND"
        )


def test_review_reads_statuses_and_writes_nothing(
    world: TrackWorld, connection: str, tmp_path: Path
) -> None:
    held = _proposed(world, connection)["proposals"]
    first, second = (one["id"] for one in held["proposals"])

    reviewed = payload(
        call(
            "review_sequence_proposals",
            job_id=world.jobs[1],
            origin=held["origin"],
            proposals=held["proposals"],
            rejected=[second],
        )
    )

    assert [(one["proposal"]["id"], one["status"]) for one in reviewed["proposals"]] == [
        (first, "pending"),
        (second, "rejected"),
    ]
    assert _labels(_root(tmp_path), world) == []


def test_accept_stores_all_or_none_and_once(
    world: TrackWorld, connection: str, tmp_path: Path
) -> None:
    held = _proposed(world, connection)["proposals"]
    arguments = {"job_id": world.jobs[1], "origin": held["origin"]}

    edited = [dict(held["proposals"][0], confidence=0.99), held["proposals"][1]]
    refused = error(call("accept_sequence_proposals", **arguments, proposals=edited))
    assert refused["code"] == "PROPOSAL_MISMATCH"
    assert _labels(_root(tmp_path), world) == []

    accepted = payload(call("accept_sequence_proposals", **arguments, proposals=held["proposals"]))
    assert [one["id"] for one in accepted["written"]] == [one["id"] for one in held["proposals"]]
    assert accepted["already_accepted"] == 0
    again = payload(call("accept_sequence_proposals", **arguments, proposals=held["proposals"]))
    assert again["already_accepted"] == 2
    assert len(_labels(_root(tmp_path), world)) == 2
    statuses = payload(call("review_sequence_proposals", **arguments, proposals=held["proposals"]))[
        "proposals"
    ]
    assert {one["status"] for one in statuses} == {"accepted"}


def test_refresh_is_recorded_and_answers_what_the_correction_changed(
    world: TrackWorld, connection: str, tmp_path: Path
) -> None:
    proposed = _proposed(world, connection)["proposals"]
    seed = next(one for one in _labels_at(tmp_path, world, 3) if str(one.id) == world.spare[3])
    with WorkspaceService.open(_root(tmp_path)) as opened:
        AnnotationService(opened).update(
            UUID(world.jobs[1]),
            [seed.model_copy(update={"geometry": seed.geometry.model_copy(update={"x": 2.0})})],
        )
    hints = {tool.__name__: annotations for tool, annotations in TOOLS}

    answered = payload(
        call(
            "refresh_sequence_proposals",
            job_id=world.jobs[1],
            origin=proposed["origin"],
            proposals=proposed["proposals"],
            seeds=[{"occurrence_id": world.occurrences[3], "annotation_id": world.spare[3]}],
        )
    )

    assert hints["refresh_sequence_proposals"] is WRITES
    assert answered["state"] == "succeeded" and answered["refresh"] is not None
    assert answered["refresh"]["superseded"] == [one["id"] for one in proposed["proposals"]]
    assert answered == payload(
        call("get_sequence_run", job_id=world.jobs[1], run_id=answered["id"])
    )
    reviewed = payload(
        call(
            "review_sequence_proposals",
            job_id=world.jobs[1],
            origin=proposed["origin"],
            proposals=proposed["proposals"],
        )
    )
    assert [one["reasons"] for one in reviewed["proposals"]] == [["seed_edited"]] * 2
    assert _labels(_root(tmp_path), world) == []


def test_a_refused_refresh_answers_its_code_and_records_no_run(
    world: TrackWorld, connection: str, tmp_path: Path
) -> None:
    proposed = _proposed(world, connection)["proposals"]

    refused = error(
        call(
            "refresh_sequence_proposals",
            job_id=world.jobs[1],
            origin=proposed["origin"],
            proposals=[{**proposed["proposals"][0], "confidence": 0.01}],
            seeds=[{"occurrence_id": world.occurrences[3], "annotation_id": world.spare[3]}],
        )
    )

    assert refused["code"] == "PROPOSAL_MISMATCH"
    with WorkspaceService.open(_root(tmp_path)) as opened:
        assert opened.job_queue.list(types={SEQUENCE_REFRESH_JOB_TYPE}) == []


def _labels_at(tmp_path: Path, world: TrackWorld, position: int) -> list[Any]:
    with WorkspaceService.open(_root(tmp_path)) as opened:
        return AnnotationService(opened).for_asset(
            UUID(world.jobs[1]), UUID(world.assets[position])
        )
