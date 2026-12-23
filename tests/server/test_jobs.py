"""Jobs over HTTP: handing out work, recording decisions, closing the segment.

The one to read twice is `test_asking_for_no_assets_is_422_not_500`. The kernel
refuses a non-positive count with a bare `ValueError`, which is outside the
`VisionSetError` tree — so without `ge=1` in the signature it would answer 500 to
a request that is plainly the client's own mistake.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import batch_from_ingest, open_job, project_with_schema
from tests.server._jobs import InlineDispatcher

from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def working(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> tuple[str, str]:
    """A started job over a three-asset batch. Returns ``(batch_id, job_id)``."""
    return open_job(client, runner, tmp_path, images=3)


def waiting(client: TestClient, job_id: str, n: int = 99) -> list[str]:
    return [a["id"] for a in client.get(f"/jobs/{job_id}/next", params={"n": n}).json()["items"]]


# --- detail -------------------------------------------------------------------


def test_a_job_leads_back_to_its_batch_and_publishes_no_task_group(
    client: TestClient, working: tuple[str, str]
) -> None:
    """An AnnotationJob records only its task group, so the batch is the useful field; no
    route reaches a task group, so its id would be contract surface with no use. The
    assignee is null and present, so a client can rely on the key."""
    batch_id, job_id = working

    body = client.get(f"/jobs/{job_id}").json()

    assert body["batch_id"] == batch_id
    assert body["state"] == "in_progress"
    assert body["asset_count"] == 3
    assert body["assignee"] is None
    assert "task_group_id" not in body


def test_an_unknown_job_is_404_on_every_route(client: TestClient) -> None:
    unknown = f"/jobs/{uuid4()}"
    for response in (
        client.get(unknown),
        client.post(f"{unknown}/start"),
        client.post(f"{unknown}/complete"),
        client.put(f"{unknown}/assignee", json={"assignee": "Dana Reyes"}),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "JOB_NOT_FOUND"


def test_a_job_route_refuses_a_request_with_no_token(client: TestClient) -> None:
    response = client.get(f"/jobs/{uuid4()}", headers={"Authorization": ""})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


# --- progress -----------------------------------------------------------------


def test_progress_carries_every_state_even_the_empty_ones(
    client: TestClient, working: tuple[str, str]
) -> None:
    _, job_id = working

    assert client.get(f"/jobs/{job_id}/progress").json() == {
        "unannotated": 3,
        "pre_labeled": 0,
        "annotated": 0,
        "skipped": 0,
        "review_pending": 0,
        "accepted": 0,
        "total": 3,
    }


def test_marking_an_asset_moves_the_tally_once_and_takes_it_out_of_the_queue(
    client: TestClient, working: tuple[str, str]
) -> None:
    """Only `unannotated` is waiting to be labeled — a skip is a decision, not work."""
    _, job_id = working
    first = waiting(client, job_id)[0]

    for _ in range(2):
        response = client.put(
            f"/jobs/{job_id}/assets/{first}/progress", json={"progress": "skipped"}
        )
        assert response.status_code == 200
        assert response.json() == {"asset_id": first, "progress": "skipped"}
        assert client.get(f"/jobs/{job_id}/progress").json()["skipped"] == 1
    assert first not in waiting(client, job_id)

    unsettled = client.post(f"/jobs/{job_id}/complete")
    assert unsettled.status_code == 409
    assert unsettled.json()["code"] == "JOB_NOT_COMPLETE"


def test_a_mark_that_cannot_be_made_is_refused_and_moves_nothing(
    client: TestClient, working: tuple[str, str]
) -> None:
    """`unannotated` has two exits, and `accepted` is not one of them. A path segment names
    a resource, so an asset the job does not carry is a 404 where a *body* would be a 422."""
    _, job_id = working
    first = waiting(client, job_id)[0]

    for asset_id, progress, status, code in (
        (first, "accepted", 409, "INVALID_TRANSITION"),
        (first, "vibing", 422, "VALIDATION_ERROR"),
        (str(uuid4()), "skipped", 404, "ASSET_NOT_IN_JOB"),
    ):
        response = client.put(
            f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": progress}
        )
        assert response.status_code == status
        assert response.json()["code"] == code
    assert client.get(f"/jobs/{job_id}/progress").json()["unannotated"] == 3


# --- next?n= ------------------------------------------------------------------


def test_next_hands_out_the_batchs_own_order_and_never_invents_assets(
    client: TestClient, working: tuple[str, str]
) -> None:
    batch_id, job_id = working
    membership = [a["id"] for a in client.get(f"/batches/{batch_id}/assets").json()["items"]]

    assert waiting(client, job_id) == membership
    assert waiting(client, job_id) == membership
    assert waiting(client, job_id, n=2) == membership[:2]
    default = client.get(f"/jobs/{job_id}/next").json()
    assert len(default["items"]) == min(default["total"], NEXT_PENDING_DEFAULT)


def test_asking_for_no_assets_is_422_not_500(client: TestClient, working: tuple[str, str]) -> None:
    """`JobService.next_pending` raises a bare `ValueError`, which reaches the
    catch-all handler. `ge=1` in the signature is what keeps that unreachable."""
    _, job_id = working

    for n in (0, -1):
        response = client.get(f"/jobs/{job_id}/next", params={"n": n})
        assert response.status_code == 422
        assert response.json()["code"] == "VALIDATION_ERROR"


# --- the job's own lifecycle --------------------------------------------------


def test_a_job_cannot_start_before_its_batch_is_open(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    project = project_with_schema(client)
    batch_id = batch_from_ingest(client, runner, tmp_path, project, images=2)
    client.post(f"/batches/{batch_id}/approve")
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]

    response = client.post(f"/jobs/{job_id}/start")

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"


def test_a_job_completes_once_every_asset_is_settled_and_its_batch_does_not(
    client: TestClient, working: tuple[str, str]
) -> None:
    """One machine in two places is one too many; the batch derives its own."""
    batch_id, job_id = working
    started_again = client.post(f"/jobs/{job_id}/start")
    assert started_again.status_code == 409
    assert started_again.json()["code"] == "INVALID_TRANSITION"
    for asset_id in waiting(client, job_id):
        client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": "skipped"})
    assert client.get(f"/jobs/{job_id}/next", params={"n": 99}).json() == {
        "items": [],
        "total": 0,
    }

    response = client.post(f"/jobs/{job_id}/complete")

    assert response.status_code == 200
    assert response.json() == {
        "id": job_id,
        "batch_id": batch_id,
        "state": "completed",
        "assignee": None,
        "asset_count": 3,
        # `JOB_TRANSITIONS[completed]` is empty and `pre_label` is gated on the job
        # being open, so a finished job declares nothing.
        "allowed_actions": [],
        "pre_label_run": None,
    }
    assert client.get(f"/batches/{batch_id}").json()["state"] == "in_annotation"


# --- assignment ---------------------------------------------------------------


def test_assigning_names_who_works_the_job_and_null_clears_it(
    client: TestClient, working: tuple[str, str]
) -> None:
    """A blank name is the kernel's own InvalidName through ERROR_RULES — no restatement."""
    _, job_id = working
    url = f"/jobs/{job_id}/assignee"
    answer = client.put(url, json={"assignee": "Dana Reyes"})
    assert answer.status_code == 200
    assert answer.json()["assignee"] == "Dana Reyes"

    blank = client.put(url, json={"assignee": "   "})
    assert blank.status_code == 422
    assert blank.json()["code"] == "INVALID_NAME"
    assert client.get(f"/jobs/{job_id}").json()["assignee"] == "Dana Reyes"

    cleared = client.put(url, json={"assignee": None})
    assert cleared.status_code == 200
    assert cleared.json()["assignee"] is None
