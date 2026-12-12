"""Sequence auto-labeling over REST: a queued propose run, read back, reviewed, accepted (#1765)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.tracks import TrackWorld, track_world
from tests.inference.test_propagation import Pool, Segmenter, Session
from tests.server._api import api_workspace, served_app
from tests.server._jobs import ManualDispatcher

import visionset.inference.propagation as propagation_module
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.domain import SequenceRequest
from visionset.server.main import app


class Stopping(Segmenter):
    """Calls ``after`` once the session has answered ``answers`` frames."""

    def __init__(self, pool: Pool, answers: int, after: Callable[[], None]) -> None:
        super().__init__(pool)
        self.answers, self.after = answers, after

    def open_session(self, request: SequenceRequest) -> Session:
        session = super().open_session(request)
        inner = session.propagate

        def propagate() -> Iterator[Any]:
            for n, answer in enumerate(inner(), start=1):
                yield answer
                if n == self.answers:
                    self.after()

        session.propagate = propagate  # type: ignore[method-assign]
        return session


@dataclass
class Rig:
    client: TestClient
    world: TrackWorld
    connection_id: str
    runner: ManualDispatcher
    pool: Pool

    @property
    def job(self) -> str:
        return self.world.jobs[1]

    def body(self, **overrides: Any) -> dict[str, Any]:
        body = {
            "connection_id": self.connection_id,
            "source_id": self.world.source,
            "start": 3,
            "end": 5,
            "seeds": [
                {"occurrence_id": self.world.occurrences[3], "annotation_id": self.world.spare[3]}
            ],
            "direction": "forward",
            **overrides,
        }
        return {key: value for key, value in body.items() if value is not ...}

    def launch(self, **overrides: Any) -> Any:
        return self.client.post(f"/jobs/{self.job}/sequence-proposals", json=self.body(**overrides))

    def read(self, run_id: str) -> Any:
        return self.client.get(f"/jobs/{self.job}/sequence-proposals/{run_id}")

    def finished(self, **overrides: Any) -> dict[str, Any]:
        launched = self.launch(**overrides)
        assert launched.status_code == 202, launched.text
        self.runner.run()
        read = self.read(launched.json()["id"])
        assert read.status_code == 200, read.text
        return dict(read.json())

    def labels_at(self, position: int) -> list[Any]:
        listed = self.client.get(
            f"/jobs/{self.job}/assets/{self.world.assets[position]}/annotations"
        )
        assert listed.status_code == 200, listed.text
        return list(listed.json()["items"])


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
        made = client.post(
            "/inference/connections",
            json={
                "name": "video",
                "connection_type": "local",
                "model_id": STUB_MODEL_ID,
                "model_revision": STUB_MULTI_REVISION,
                "device": "cpu",
                "precision": "fp32",
            },
        ).json()
        assert client.post(f"/inference/connections/{made['id']}/download").status_code == 202
        runner.run()
        yield Rig(client, world, made["id"], runner, pool)


def _refused(response: Any, status: int, code: str) -> None:
    assert response.status_code == status, response.text
    assert response.json()["code"] == code


def test_a_run_is_queued_read_back_and_accepted_once(rig: Rig) -> None:
    launched = rig.launch()
    assert launched.status_code == 202, launched.text
    assert launched.headers["Location"] == f"/background-jobs/{launched.json()['id']}"
    queued = rig.read(launched.json()["id"]).json()
    assert queued["state"] == "queued" and queued["proposals"] is None

    rig.runner.run()
    run = rig.read(launched.json()["id"]).json()

    assert run["state"] == "succeeded" and run["outcome"] == "completed"
    assert (run["done"], run["total"], run["unanswered"]) == (3, 3, 0)
    proposed = run["proposals"]
    assert [one["position"] for one in proposed["proposals"]] == [4, 5]
    assert proposed["origin"]["direction"] == "forward"
    assert rig.labels_at(4) == [] and rig.labels_at(5) == []

    selection = {"origin": proposed["origin"], "proposals": proposed["proposals"]}
    first = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)
    again = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)

    assert first.status_code == 200, first.text
    assert len(first.json()["written"]) == 2 and first.json()["already_accepted"] == 0
    assert again.status_code == 200, again.text
    assert again.json() == {"written": [], "already_accepted": 2}
    assert [one["id"] for one in rig.labels_at(4)] == [proposed["proposals"][0]["id"]]


def test_review_reads_pending_rejected_and_accepted(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    four, five = proposed["proposals"]
    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": proposed["origin"], "proposals": [four]},
    )
    assert accepted.status_code == 200, accepted.text

    reviewed = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/review",
        json={"origin": proposed["origin"], "proposals": [four, five], "rejected": [five["id"]]},
    )

    assert reviewed.status_code == 200, reviewed.text
    assert [one["status"] for one in reviewed.json()["proposals"]] == ["accepted", "rejected"]


def test_a_cancelled_run_keeps_what_it_answered_and_confirms_nothing(rig: Rig) -> None:
    launched = rig.launch().json()

    def cancel() -> None:
        stopped = rig.client.post(f"/background-jobs/{launched['id']}/cancel")
        assert stopped.status_code == 200, stopped.text

    rig.pool.runner = Stopping(rig.pool, 1, cancel)
    rig.runner.run()
    run = rig.read(launched["id"]).json()

    assert run["state"] == "cancelled" and run["outcome"] == "cancelled"
    assert (run["done"], run["total"], run["unanswered"]) == (2, 3, 1)
    assert [one["position"] for one in run["proposals"]["proposals"]] == [4]
    assert rig.labels_at(4) == []
    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": run["proposals"]["origin"], "proposals": run["proposals"]["proposals"]},
    )
    assert accepted.status_code == 200, accepted.text


def test_a_run_cancelled_before_it_starts_proposes_nothing(rig: Rig) -> None:
    launched = rig.launch().json()
    assert rig.client.post(f"/background-jobs/{launched['id']}/cancel").status_code == 200

    rig.runner.run()
    run = rig.read(launched["id"]).json()

    assert run["state"] == "cancelled" and run["proposals"] is None
    assert rig.pool.built == 0


def test_a_model_without_a_sequence_session_fails_the_run_with_its_code(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.undo()
    run = rig.finished()

    assert run["state"] == "failed"
    assert run["error_code"] == "SEQUENCE_SESSION_UNSUPPORTED"
    assert run["proposals"] is None


def test_an_edited_seed_makes_the_proposals_stale(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    seed = rig.labels_at(3)[0]
    edited = rig.client.patch(
        f"/jobs/{rig.job}/annotations",
        json=[
            {
                **{k: seed[k] for k in ("id", "label_class", "provenance")},
                "geometry": {"type": "bbox", "x": 2.0, "y": 1.0, "width": 5.0, "height": 5.0},
            }
        ],
    )
    assert edited.status_code == 200, edited.text
    selection = {"origin": proposed["origin"], "proposals": proposed["proposals"]}

    reviewed = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/review", json=selection)
    accepted = rig.client.post(f"/jobs/{rig.job}/sequence-proposals/accept", json=selection)

    assert {one["status"] for one in reviewed.json()["proposals"]} == {"stale"}
    _refused(accepted, 409, "PROPOSAL_STALE")
    assert rig.labels_at(4) == []


def test_a_runtime_the_connection_does_not_record_is_stale_before_anything_queues(
    rig: Rig,
) -> None:
    _refused(rig.launch(runtime="another-driver"), 409, "PROPOSAL_STALE")
    assert rig.runner.run() == 0


@pytest.mark.parametrize(
    ("overrides", "status", "code"),
    [
        ({"seeds": []}, 422, "INVALID_SEQUENCE_REQUEST"),
        ({"start": 5, "end": 3}, 422, "INVALID_SEQUENCE_RANGE"),
        ({"direction": ...}, 422, "VALIDATION_ERROR"),
        ({"direction": "sideways"}, 422, "VALIDATION_ERROR"),
        ({"connection_id": str(uuid4())}, 404, "INFERENCE_CONNECTION_NOT_FOUND"),
        ({"source_id": str(uuid4())}, 422, "KEYFRAME_SOURCE_MISMATCH"),
    ],
    ids=["no-seed", "reversed-range", "no-direction", "bad-direction", "connection", "source"],
)
def test_an_invalid_request_is_refused_before_anything_queues(
    rig: Rig, overrides: dict[str, Any], status: int, code: str
) -> None:
    _refused(rig.launch(**overrides), status, code)
    assert rig.runner.run() == 0


def test_a_seed_named_twice_is_an_invalid_request(rig: Rig) -> None:
    (seed,) = rig.body()["seeds"]
    _refused(rig.launch(seeds=[seed, seed]), 422, "INVALID_SEQUENCE_REQUEST")


def test_a_run_of_another_job_or_none_is_not_found(rig: Rig) -> None:
    launched = rig.launch().json()
    other = rig.client.get(f"/jobs/{rig.world.jobs[0]}/sequence-proposals/{launched['id']}")

    _refused(other, 404, "BACKGROUND_JOB_NOT_FOUND")
    _refused(rig.read(str(uuid4())), 404, "BACKGROUND_JOB_NOT_FOUND")


def test_an_edited_proposal_is_a_mismatch(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    (four, _) = proposed["proposals"]
    forged = {**four, "confidence": 0.01}

    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": proposed["origin"], "proposals": [forged]},
    )

    _refused(accepted, 422, "PROPOSAL_MISMATCH")


def test_every_route_needs_the_bearer_token(rig: Rig) -> None:
    anonymous = TestClient(rig.client.app)
    base = f"/jobs/{rig.job}/sequence-proposals"

    assert anonymous.post(base, json=rig.body()).status_code == 401
    assert anonymous.get(f"{base}/{uuid4()}").status_code == 401
    assert anonymous.post(f"{base}/review", json={}).status_code == 401
    assert anonymous.post(f"{base}/accept", json={}).status_code == 401


def test_the_contract_requires_a_direction_and_keeps_its_vocabularies_closed() -> None:
    spec = app.openapi()
    schemas = spec["components"]["schemas"]
    request = schemas["SequenceProposalRequest"]

    assert "direction" in request["required"]
    assert "default" not in request["properties"]["direction"]
    assert schemas["PropagationDirection"]["enum"] == ["forward", "backward", "bidirectional"]
    assert "x-visionset-open" not in schemas["PropagationDirection"]
    assert {"post"} <= set(spec["paths"]["/jobs/{job_id}/sequence-proposals"])
    assert {"get"} == set(spec["paths"]["/jobs/{job_id}/sequence-proposals/{run_id}"])
    accept = spec["paths"]["/jobs/{job_id}/sequence-proposals/accept"]["post"]
    assert accept["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ProposalAcceptanceOut"
    }


@pytest.mark.parametrize("route", ["review", "accept"])
@pytest.mark.parametrize(
    "change",
    [{"start": 5, "end": 3}, {"seeds": []}],
    ids=["reversed-origin-range", "origin-without-seeds"],
)
def test_an_origin_the_domain_refuses_is_a_mismatch(
    rig: Rig, route: str, change: dict[str, Any]
) -> None:
    proposed = rig.finished()["proposals"]

    answered = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/{route}",
        json={"origin": {**proposed["origin"], **change}, "proposals": proposed["proposals"]},
    )

    _refused(answered, 422, "PROPOSAL_MISMATCH")
    assert rig.labels_at(4) == []


def test_a_cancel_after_the_last_answer_keeps_a_completed_result(rig: Rig) -> None:
    launched = rig.launch().json()

    def cancel() -> None:
        assert rig.client.post(f"/background-jobs/{launched['id']}/cancel").status_code == 200

    rig.pool.runner = Stopping(rig.pool, 3, cancel)
    rig.runner.run()
    run = rig.read(launched["id"]).json()

    assert run["state"] == "cancelled" and run["outcome"] == "completed"
    assert (run["done"], run["total"], run["unanswered"]) == (3, 3, 0)
    assert [one["position"] for one in run["proposals"]["proposals"]] == [4, 5]
    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": run["proposals"]["origin"], "proposals": run["proposals"]["proposals"]},
    )
    assert accepted.status_code == 200, accepted.text
    assert len(accepted.json()["written"]) == 2
