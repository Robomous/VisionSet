"""Track proposals over REST: launched as a background run, read back typed, accepted whole."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.tracks import TrackWorld, track_world
from tests.server._api import api_workspace, served_app
from tests.server._jobs import InlineDispatcher, ManualDispatcher

from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION


@dataclass(frozen=True)
class Rig:
    client: TestClient
    world: TrackWorld
    connection_id: str
    runner: ManualDispatcher

    @property
    def job(self) -> str:
        return self.world.jobs[1]

    def body(self, **overrides: Any) -> dict[str, Any]:
        return {
            "connection_id": self.connection_id,
            "source_id": self.world.source,
            "start": 4,
            "end": 5,
            **overrides,
        }

    def launch(self, **overrides: Any) -> Any:
        return self.client.post(f"/jobs/{self.job}/track-proposals", json=self.body(**overrides))


def _rig(tmp_path: Path, runner: ManualDispatcher) -> Iterator[Rig]:
    root = tmp_path / "ws"
    secret = api_workspace(root)
    world = track_world(root, tmp_path)
    with TestClient(
        served_app(root, dispatcher=runner), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        made = client.post(
            "/inference/connections",
            json={
                "name": "multi",
                "connection_type": "local",
                "model_id": STUB_MODEL_ID,
                "model_revision": STUB_MULTI_REVISION,
                "device": "cpu",
                "precision": "fp32",
            },
        ).json()
        assert client.post(f"/inference/connections/{made['id']}/download").status_code == 202
        runner.wait()
        yield Rig(client, world, made["id"], runner)


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    yield from _rig(tmp_path, InlineDispatcher())


@pytest.fixture()
def queued(tmp_path: Path) -> Iterator[Rig]:
    yield from _rig(tmp_path, ManualDispatcher())


def _refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def test_a_run_is_launched_read_back_typed_and_accepted_once(rig: Rig) -> None:
    launched = rig.launch()
    assert launched.status_code == 202, launched.text
    run_id = launched.json()["id"]
    assert launched.headers["Location"] == f"/background-jobs/{run_id}"

    read = rig.client.get(f"/jobs/{rig.job}/track-proposals/{run_id}")
    assert read.status_code == 200, read.text
    proposed = read.json()
    (track,) = proposed["tracks"]
    assert track["label_class"] == "car"
    assert [frame["position"] for frame in track["frames"]] == [4, 5]
    assert proposed["origin"]["mode"] == "detection_association"
    assert rig.client.get(f"/sources/{rig.world.source}/tracks").json()["total"] == 1

    accept = {"origin": proposed["origin"], "tracks": proposed["tracks"]}
    first = rig.client.post(f"/jobs/{rig.job}/track-proposals/accept", json=accept)
    again = rig.client.post(f"/jobs/{rig.job}/track-proposals/accept", json=accept)
    assert first.status_code == 200, first.text
    assert [t["id"] for t in first.json()["tracks"]] == [track["id"]]
    assert first.json()["annotations_written"] == 2
    assert (again.json()["annotations_written"], again.json()["already_accepted"]) == (0, 1)
    assert rig.client.get(f"/sources/{rig.world.source}/tracks").json()["total"] == 2


def test_a_run_that_has_not_finished_proposes_nothing_to_read(queued: Rig) -> None:
    run_id = queued.launch().json()["id"]

    _refused(
        queued.client.get(f"/jobs/{queued.job}/track-proposals/{run_id}"),
        409,
        "TRACK_PROPOSALS_NOT_READY",
    )
    queued.runner.run()
    assert queued.client.get(f"/jobs/{queued.job}/track-proposals/{run_id}").status_code == 200


def test_a_run_of_another_job_or_no_run_is_not_found(rig: Rig) -> None:
    run_id = rig.launch().json()["id"]

    _refused(
        rig.client.get(f"/jobs/{rig.world.jobs[0]}/track-proposals/{run_id}"),
        404,
        "BACKGROUND_JOB_NOT_FOUND",
    )
    _refused(
        rig.client.get(f"/jobs/{rig.job}/track-proposals/{uuid4()}"),
        404,
        "BACKGROUND_JOB_NOT_FOUND",
    )


def test_a_launch_is_refused_before_anything_runs(rig: Rig) -> None:
    _refused(rig.launch(mode="mask_propagation"), 422, "TRACKING_MODE_UNSUPPORTED")
    _refused(rig.launch(end=99), 422, "INVALID_SEQUENCE_RANGE")
    _refused(rig.launch(start=5, end=4), 422, "INVALID_SEQUENCE_RANGE")


def test_an_edited_track_is_refused_on_accept(rig: Rig) -> None:
    run_id = rig.launch().json()["id"]
    proposed = rig.client.get(f"/jobs/{rig.job}/track-proposals/{run_id}").json()
    proposed["tracks"][0]["label_class"] = "van"

    _refused(
        rig.client.post(
            f"/jobs/{rig.job}/track-proposals/accept",
            json={"origin": proposed["origin"], "tracks": proposed["tracks"]},
        ),
        422,
        "PROPOSAL_MISMATCH",
    )
