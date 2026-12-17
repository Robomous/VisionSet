"""Sequence auto-labeling end to end, on the SDK and REST, over the shared track world.

The per-operation contracts are pinned in ``tests/inference/test_sequence_labeling.py``,
``tests/inference/test_propagation.py`` and ``tests/server/test_sequence_proposal_routes.py``.
This file walks the workflow a person follows - propose, read the run, review, accept, accept
again - and checks what each step leaves in the whole workspace, not only at the proposed frames,
together with the changes between propose and accept those files do not make: a moved schema pin,
a deleted seed, a frame a person settled, and a selection holding one edited proposal.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.tracks import TrackWorld, track_world
from tests.inference.test_propagation import Pool
from tests.server._api import api_workspace, served_app
from tests.server._jobs import ManualDispatcher
from tests.server.test_sequence_proposal_routes import Rig, Stopping

import visionset.inference.propagation as propagation_module
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION, SequenceLabeling
from visionset.kernel.domain import (
    ConnectionType,
    GeometryType,
    LabelClass,
    ProposalStatus,
)
from visionset.kernel.errors import ProposalStale
from visionset.kernel.services import (
    BatchService,
    InferenceConnectionService,
    SchemaService,
    WorkspaceService,
)
from visionset.kernel.services.keyframe_service import KeyframeService

CLASSES = [
    LabelClass(name="car", geometries=(GeometryType.BBOX,)),
    LabelClass(name="van", geometries=(GeometryType.BBOX,)),
]
WIDER = [*CLASSES, LabelClass(name="bus", geometries=(GeometryType.BBOX,))]


def _connection(client: TestClient, runner: ManualDispatcher, *, set_up: bool = True) -> str:
    made = client.post(
        "/inference/connections",
        json={
            "name": "video" if set_up else "video-not-downloaded",
            "connection_type": "local",
            "model_id": STUB_MODEL_ID,
            "model_revision": STUB_MULTI_REVISION,
            "device": "cpu",
            "precision": "fp32",
        },
    )
    assert made.status_code == 201, made.text
    if set_up:
        assert (
            client.post(f"/inference/connections/{made.json()['id']}/download").status_code == 202
        )
        runner.run()
    return str(made.json()["id"])


@pytest.fixture()
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Rig]:
    root = tmp_path / "ws"
    secret = api_workspace(root)
    world = track_world(root, tmp_path)
    runner = ManualDispatcher()
    pool = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: pool)
    with TestClient(
        served_app(root, dispatcher=runner), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        yield Rig(client, world, _connection(client, runner), runner, pool)


def workspace_state(rig: Rig) -> dict[str, Any]:
    """Every label at every position of the clip, and every frame's job and progress."""
    listed = rig.client.get(f"/batches/{rig.world.batch}/assets", params={"limit": 100})
    assert listed.status_code == 200, listed.text
    progress = {one["id"]: (one["job_id"], one["progress"]) for one in listed.json()["items"]}
    labels = {}
    for position, asset in enumerate(rig.world.assets):
        job = rig.world.jobs[0] if position < 3 else rig.world.jobs[1]
        read = rig.client.get(f"/jobs/{job}/assets/{asset}/annotations")
        assert read.status_code == 200, read.text
        labels[position] = sorted(read.json()["items"], key=lambda one: one["id"])
    return {"labels": labels, "progress": progress}


def _refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def _person_labels(rig: Rig, position: int, label_class: str) -> dict[str, Any]:
    written = rig.client.post(
        f"/jobs/{rig.job}/annotations",
        json=[
            {
                "asset_id": rig.world.assets[position],
                "label_class": label_class,
                "geometry": {"type": "bbox", "x": 9.0, "y": 1.0, "width": 3.0, "height": 3.0},
                "provenance": "human",
            }
        ],
    )
    assert written.status_code == 201, written.text
    return dict(written.json()["items"][0])


def test_propose_review_accept_and_accept_again_change_only_the_accepted_frames(rig: Rig) -> None:
    person = _person_labels(rig, 5, "van")
    before = workspace_state(rig)

    launched = rig.launch()
    assert launched.status_code == 202, launched.text
    run_id = launched.json()["id"]
    assert rig.client.get(f"/background-jobs/{run_id}").json()["state"] == "queued"
    rig.runner.run()
    assert rig.client.get(f"/background-jobs/{run_id}").json()["state"] == "succeeded"
    proposed = rig.read(run_id).json()["proposals"]
    selection = {"origin": proposed["origin"], "proposals": proposed["proposals"]}
    assert workspace_state(rig) == before

    reviewed = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/review", json=selection)
    assert [one["status"] for one in reviewed.json()["proposals"]] == ["pending", "pending"]
    assert workspace_state(rig) == before

    accepted = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)
    assert accepted.status_code == 200, accepted.text
    after = workspace_state(rig)
    ids = [one["id"] for one in proposed["proposals"]]
    assert [one["id"] for one in after["labels"][4]] == [ids[0]]
    assert sorted(one["id"] for one in after["labels"][5]) == sorted([ids[1], person["id"]])
    assert person in after["labels"][5]
    assert {p: after["labels"][p] for p in range(4)} == {p: before["labels"][p] for p in range(4)}
    assert after["progress"][rig.world.assets[4]] == (rig.job, "annotated")

    again = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)
    assert again.json() == {"written": [], "already_accepted": 2}
    assert workspace_state(rig) == after
    reread = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/review", json=selection)
    assert [one["status"] for one in reread.json()["proposals"]] == ["accepted", "accepted"]


def _move_the_pin(rig: Rig) -> None:
    published = rig.client.post(
        f"/projects/{rig.world.project_id}/schema/versions",
        json={"classes": [one.model_dump(mode="json") for one in WIDER]},
    )
    assert published.status_code == 201, published.text
    repinned = rig.client.post(f"/batches/{rig.world.batch}/repin")
    assert repinned.status_code == 200, repinned.text


def _delete_the_seed(rig: Rig) -> None:
    deleted = rig.client.delete(f"/jobs/{rig.job}/annotations", params={"id": rig.world.spare[3]})
    assert deleted.status_code in (200, 204), deleted.text


def _settle_a_proposed_frame(rig: Rig) -> None:
    _person_labels(rig, 4, "van")
    moved = rig.client.put(
        f"/jobs/{rig.job}/assets/{rig.world.assets[4]}/progress",
        json={"progress": "review_pending"},
    )
    assert moved.status_code == 200, moved.text


@pytest.mark.parametrize(
    ("change", "status", "code", "review", "moved"),
    [
        (_move_the_pin, 409, "PROPOSAL_STALE", ["stale", "stale"], {}),
        (
            _settle_a_proposed_frame,
            409,
            "PROPOSAL_STALE",
            ["stale", "pending"],
            {4: "review_pending"},
        ),
        (_delete_the_seed, 404, "ANNOTATION_NOT_FOUND", ["stale", "stale"], {3: "unannotated"}),
    ],
    ids=["pin-moved", "frame-settled", "seed-deleted"],
)
def test_a_change_between_propose_and_accept_writes_nothing(
    rig: Rig, change: Any, status: int, code: str, review: list[str], moved: dict[int, str]
) -> None:
    proposed = rig.finished()["proposals"]
    selection = {"origin": proposed["origin"], "proposals": proposed["proposals"]}
    initial = workspace_state(rig)["progress"]
    change(rig)
    before = workspace_state(rig)

    reviewed = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/review", json=selection)
    accepted = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)

    assert reviewed.status_code == 200, reviewed.text
    assert [one["status"] for one in reviewed.json()["proposals"]] == review
    _refused(accepted, status, code)
    assert workspace_state(rig) == before
    expected = {
        asset: (job, moved.get(rig.world.assets.index(asset), progress))
        for asset, (job, progress) in initial.items()
    }
    assert before["progress"] == expected


def test_one_edited_proposal_refuses_the_whole_selection(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    four, five = proposed["proposals"]
    before = workspace_state(rig)

    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": proposed["origin"], "proposals": [four, {**five, "position": 4}]},
    )

    _refused(accepted, 422, "PROPOSAL_MISMATCH")
    assert workspace_state(rig) == before


def test_a_run_cancelled_through_the_background_job_writes_nothing_until_accepted(
    rig: Rig,
) -> None:
    before = workspace_state(rig)
    run_id = rig.launch().json()["id"]

    def cancel() -> None:
        assert rig.client.post(f"/background-jobs/{run_id}/cancel").status_code == 200

    rig.pool.runner = Stopping(rig.pool, 1, cancel)
    rig.runner.run()

    assert rig.client.get(f"/background-jobs/{run_id}").json()["state"] == "cancelled"
    kept = rig.read(run_id).json()["proposals"]
    selection = {"origin": kept["origin"], "proposals": kept["proposals"]}
    reviewed = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/review", json=selection)
    assert [one["status"] for one in reviewed.json()["proposals"]] == ["pending"]
    assert workspace_state(rig) == before

    accepted = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)
    assert accepted.status_code == 200, accepted.text
    after = workspace_state(rig)
    assert [one["id"] for one in after["labels"][4]] == [kept["proposals"][0]["id"]]
    assert after["labels"][5] == before["labels"][5]


def test_a_connection_that_is_not_set_up_is_refused_before_anything_queues(rig: Rig) -> None:
    before = workspace_state(rig)
    bare = _connection(rig.client, rig.runner, set_up=False)

    _refused(rig.launch(connection_id=bare), 409, "INFERENCE_CONNECTION_NOT_SET_UP")
    assert rig.runner.run() == 0 and workspace_state(rig) == before


@pytest.mark.parametrize(
    ("seed", "status", "code"),
    [
        ((2, 2), 404, "ASSET_NOT_IN_JOB"),
        ((3, "van"), 422, "ANNOTATION_NOT_AT_OCCURRENCE"),
    ],
    ids=["another-jobs-frame", "label-of-another-frame"],
)
def test_a_seed_the_job_cannot_use_is_refused_before_anything_queues(
    rig: Rig, seed: tuple[int, Any], status: int, code: str
) -> None:
    position, label = seed
    annotation = rig.world.van if label == "van" else rig.world.spare[label]
    seeds = [{"occurrence_id": rig.world.occurrences[position], "annotation_id": annotation}]

    _refused(rig.launch(seeds=seeds), status, code)
    assert rig.runner.run() == 0


@dataclass
class Sdk:
    workspace: WorkspaceService
    world: TrackWorld
    labeling: SequenceLabeling
    connection_id: str

    def asked(self) -> dict[str, Any]:
        seed = KeyframeService(self.workspace).resolve(
            UUID(self.world.jobs[1]), UUID(self.world.occurrences[3]), UUID(self.world.spare[3])
        )
        return {
            "job_id": self.world.jobs[1],
            "connection_id": self.connection_id,
            "seeds": [seed],
            "sequence": {"source_id": self.world.source, "start": 3, "end": 5},
            "direction": "forward",
        }

    def labels(self) -> list[list[str]]:
        with self.workspace.unit_of_work() as uow:
            return [
                sorted(str(a.id) for a in uow.annotations.list(UUID(asset)))
                for asset in self.world.assets
            ]


@pytest.fixture()
def sdk(tmp_path: Path) -> Iterator[Sdk]:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    world = track_world(root, tmp_path)
    with WorkspaceService.open(root) as workspace:
        connection = InferenceConnectionService(workspace).create(
            "video",
            connection_type=ConnectionType.HTTP,
            model_id="acme/video",
            model_revision="r1",
            endpoint_url="http://localhost:9",
        )
        labeling = SequenceLabeling(workspace, pool=Pool())  # type: ignore[arg-type]
        yield Sdk(workspace, world, labeling, str(connection.id))


def test_the_sdk_workflow_refuses_a_moved_pin_and_accepts_a_fresh_run_once(sdk: Sdk) -> None:
    before = sdk.labels()
    stale = sdk.labeling.propose(sdk.asked()).proposals
    SchemaService(sdk.workspace).create_version(UUID(sdk.world.project_id), WIDER)
    BatchService(sdk.workspace).repin(UUID(sdk.world.batch))

    with pytest.raises(ProposalStale):
        sdk.labeling.accept(
            {"job_id": sdk.world.jobs[1], "origin": stale.origin, "proposals": stale.proposals}
        )
    assert sdk.labels() == before

    fresh = sdk.labeling.propose(sdk.asked()).proposals
    held = {"job_id": sdk.world.jobs[1], "origin": fresh.origin, "proposals": fresh.proposals}
    assert [one.status for one in sdk.labeling.review(held)] == [ProposalStatus.PENDING] * 2
    assert sdk.labels() == before

    first = sdk.labeling.accept(held)
    again = sdk.labeling.accept(held)

    assert len(first.written) == 2 and (again.written, again.already_accepted) == ((), 2)
    after = sdk.labels()
    assert after[:4] == before[:4]
    assert after[4:] == [[str(fresh.proposals[0].id)], [str(fresh.proposals[1].id)]]
    assert [one.status for one in sdk.labeling.review(held)] == [ProposalStatus.ACCEPTED] * 2
