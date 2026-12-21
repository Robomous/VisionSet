"""A sequence run recomputed over REST after a keyframe correction, and why one is stale."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server.test_sequence_proposal_routes import Rig, Stopping, _refused, rig

from visionset.server.main import app

__all__ = ["rig"]

SEED_BOX = {"type": "bbox", "x": 1.0, "y": 1.0, "width": 5.0, "height": 5.0}
MOVED_BOX = {"type": "bbox", "x": 2.0, "y": 1.0, "width": 5.0, "height": 5.0}


def _seed_ref(rig: Rig) -> dict[str, str]:
    return {"occurrence_id": rig.world.occurrences[3], "annotation_id": rig.world.spare[3]}


def _move_seed(rig: Rig, geometry: dict[str, Any]) -> None:
    seed = next(one for one in rig.labels_at(3) if one["id"] == rig.world.spare[3])
    edited = rig.client.patch(
        f"/jobs/{rig.job}/annotations",
        json=[{**{k: seed[k] for k in ("id", "label_class", "provenance")}, "geometry": geometry}],
    )
    assert edited.status_code == 200, edited.text


def _add_keyframe(rig: Rig, position: int) -> dict[str, str]:
    added = rig.client.post(
        f"/jobs/{rig.job}/annotations",
        json=[
            {
                "asset_id": rig.world.assets[position],
                "label_class": "car",
                "geometry": SEED_BOX,
                "provenance": "human",
            }
        ],
    )
    assert added.status_code == 201, added.text
    return {
        "occurrence_id": rig.world.occurrences[position],
        "annotation_id": added.json()["items"][0]["id"],
    }


def _refresh(rig: Rig, proposed: dict[str, Any], seeds: list[dict[str, str]]) -> Any:
    return rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/refresh",
        json={"origin": proposed["origin"], "proposals": proposed["proposals"], "seeds": seeds},
    )


def _review(rig: Rig, proposed: dict[str, Any]) -> list[dict[str, Any]]:
    reviewed = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/review",
        json={"origin": proposed["origin"], "proposals": proposed["proposals"]},
    )
    assert reviewed.status_code == 200, reviewed.text
    return list(reviewed.json()["proposals"])


def _ran(rig: Rig, launched: Any) -> dict[str, Any]:
    assert launched.status_code == 202, launched.text
    assert launched.headers["Location"] == f"/background-jobs/{launched.json()['id']}"
    rig.runner.run()
    read = rig.read(launched.json()["id"])
    assert read.status_code == 200, read.text
    return dict(read.json())


def test_an_edited_seed_reruns_its_reach_and_the_old_run_reads_why_it_is_stale(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    _move_seed(rig, MOVED_BOX)

    assert [(one["status"], one["reasons"]) for one in _review(rig, proposed)] == [
        ("stale", ["seed_edited"])
    ] * 2
    run = _ran(rig, _refresh(rig, proposed, [_seed_ref(rig)]))

    assert run["state"] == "succeeded" and run["outcome"] == "completed"
    fresh = run["proposals"]
    assert [one["position"] for one in fresh["proposals"]] == [4, 5]
    assert run["refresh"] == {
        "affected": [rig.world.occurrences[4], rig.world.occurrences[5]],
        "carried": [],
        "superseded": [one["id"] for one in proposed["proposals"]],
    }
    assert rig.labels_at(4) == [] and rig.labels_at(5) == []
    assert [(one["status"], one["reasons"]) for one in _review(rig, fresh)] == [("pending", [])] * 2
    accepted = rig.client.post(
        f"/jobs/{rig.job}/sequence-proposals/accept",
        json={"origin": fresh["origin"], "proposals": fresh["proposals"]},
    )
    assert accepted.status_code == 200, accepted.text


def test_an_added_keyframe_carries_the_rest_and_runs_no_model(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    four, five = proposed["proposals"]
    added = _add_keyframe(rig, 5)
    built = rig.pool.built

    run = _ran(rig, _refresh(rig, proposed, [_seed_ref(rig), added]))

    assert rig.pool.built == built
    (kept,) = run["proposals"]["proposals"]
    assert kept["position"] == 4 and kept["geometry"] == four["geometry"]
    assert run["refresh"] == {
        "affected": [rig.world.occurrences[5]],
        "carried": [{"old_id": four["id"], "new_id": kept["id"]}],
        "superseded": [five["id"]],
    }
    assert [one["reasons"] for one in _review(rig, proposed)] == [[], ["overtaken"]]


def test_a_seed_restored_to_what_the_run_read_is_current_again(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    original = next(one for one in rig.labels_at(3) if one["id"] == rig.world.spare[3])
    _move_seed(rig, MOVED_BOX)
    _move_seed(rig, original["geometry"])

    assert [(one["status"], one["reasons"]) for one in _review(rig, proposed)] == [
        ("pending", [])
    ] * 2


def test_a_refresh_overtaken_while_it_runs_fails_and_stores_nothing(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    _move_seed(rig, MOVED_BOX)
    launched = _refresh(rig, proposed, [_seed_ref(rig)])
    rig.pool.runner = Stopping(rig.pool, 1, lambda: _move_seed(rig, SEED_BOX | {"y": 2.0}))

    run = _ran(rig, launched)

    assert (run["state"], run["error_code"], run["refresh"]) == ("failed", "PROPOSAL_STALE", None)
    assert rig.labels_at(4) == [] and rig.labels_at(5) == []


def test_a_cancelled_refresh_keeps_what_it_answered(rig: Rig) -> None:
    proposed = rig.finished()["proposals"]
    _move_seed(rig, MOVED_BOX)
    launched = _refresh(rig, proposed, [_seed_ref(rig)])

    def cancel() -> None:
        assert (
            rig.client.post(f"/background-jobs/{launched.json()['id']}/cancel").status_code == 200
        )

    rig.pool.runner = Stopping(rig.pool, 1, cancel)
    run = _ran(rig, launched)

    assert run["state"] == "cancelled" and run["outcome"] == "cancelled"
    assert [one["position"] for one in run["proposals"]["proposals"]] == [4]
    assert run["refresh"]["superseded"] == [one["id"] for one in proposed["proposals"]]
    assert rig.labels_at(4) == []


@pytest.mark.parametrize(
    ("case", "status", "code"),
    [
        ("forged", 422, "PROPOSAL_MISMATCH"),
        ("no-seed", 422, "INVALID_SEQUENCE_REQUEST"),
        ("seed-of-another-job", 404, "ASSET_NOT_IN_JOB"),
        ("unknown-annotation", 404, "ANNOTATION_NOT_FOUND"),
        ("connection-gone", 404, "INFERENCE_CONNECTION_NOT_FOUND"),
        ("another-job", 404, "ASSET_NOT_IN_JOB"),
        ("origin-of-another-job", 422, "PROPOSAL_MISMATCH"),
    ],
)
def test_an_invalid_refresh_is_refused_before_anything_queues(
    rig: Rig, case: str, status: int, code: str
) -> None:
    proposed = rig.finished()["proposals"]
    seeds = [_seed_ref(rig)]
    path = f"/jobs/{rig.job}/sequence-proposals/refresh"
    if case == "forged":
        proposed = {**proposed, "proposals": [{**proposed["proposals"][0], "confidence": 0.01}]}
    elif case == "no-seed":
        seeds = []
    elif case == "seed-of-another-job":
        seeds = [{"occurrence_id": rig.world.occurrences[2], "annotation_id": rig.world.spare[2]}]
    elif case == "unknown-annotation":
        seeds = [{**seeds[0], "annotation_id": str(uuid4())}]
    elif case == "connection-gone":
        assert rig.client.delete(f"/inference/connections/{rig.connection_id}").status_code == 204
    elif case == "another-job":
        path = f"/jobs/{rig.world.jobs[0]}/sequence-proposals/refresh"
    else:
        path = f"/jobs/{rig.world.jobs[0]}/sequence-proposals/refresh"
        seeds = [{"occurrence_id": rig.world.occurrences[2], "annotation_id": rig.world.spare[2]}]

    answered = rig.client.post(
        path,
        json={"origin": proposed["origin"], "proposals": proposed["proposals"], "seeds": seeds},
    )

    _refused(answered, status, code)
    assert rig.runner.run() == 0


def test_the_refresh_route_needs_the_bearer_token(rig: Rig) -> None:
    anonymous = TestClient(rig.client.app)
    answered = anonymous.post(f"/jobs/{rig.job}/sequence-proposals/refresh", json={})
    assert answered.status_code == 401


def test_the_contract_publishes_refresh_and_an_open_reason_list() -> None:
    spec = app.openapi()
    schemas = spec["components"]["schemas"]

    assert {"post"} == set(spec["paths"]["/jobs/{job_id}/sequence-proposals/refresh"])
    assert set(schemas["SequenceRefreshRequest"]["required"]) == {"origin", "proposals", "seeds"}
    assert schemas["ProposalStaleReason"]["x-visionset-open"] is True
    assert schemas["SequenceProposalStateOut"]["properties"]["reasons"]["type"] == "array"
