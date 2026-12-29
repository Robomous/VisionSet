"""The project endpoints, against a real workspace on disk.

Every assertion here is about the *wire*: the status, the body, the code a
client branches on. What the kernel does underneath is `tests/kernel/
test_project_service.py`'s subject, and restating it here would be two tests
that fail together and tell you nothing extra.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import (
    a_box,
    annotated_batch,
    asset_ids,
    batch_from_ingest,
    dataset_of,
    project_with_schema,
)
from tests.server._jobs import InlineDispatcher


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws") as made:
        yield made


def created(client: TestClient, name: str, description: str | None = None) -> dict[str, object]:
    """POST a project and return its body, failing loudly if it did not take."""
    body: dict[str, object] = {"name": name}
    if description is not None:
        body["description"] = description
    response = client.post("/projects", json=body)
    assert response.status_code == 201, response.text
    made: dict[str, object] = response.json()
    return made


# --- creating ----------------------------------------------------------------


def test_a_created_project_answers_201_and_reads_back_the_same(client: TestClient) -> None:
    """Null fields present rather than absent, because ``ProjectOut`` declares no default:
    a consumer never has to tell "not set" from "the server did not say". The digest is the
    listing's alone."""
    before = datetime.now(UTC)
    response = client.post("/projects", json={"name": "road-signs"})

    assert response.status_code == 201
    made = response.json()
    assert made["name"] == "road-signs"
    assert made["id"]
    for unset in ("description", "thumbnail_asset_id", "thumbnail_hash"):
        assert made[unset] is None, unset
    assert "digest" not in made
    stamped = datetime.fromisoformat(made["created_at"])
    assert stamped.tzinfo is not None
    assert before <= stamped <= datetime.now(UTC)

    read = client.get(f"/projects/{made['id']}")
    assert read.status_code == 200
    assert read.json() == made
    assert created(client, "traffic-lights", "night shots")["description"] == "night shots"


def test_a_create_that_is_refused_says_which_kind_of_refusal_it_is(client: TestClient) -> None:
    """Two shapes of 422, told apart by ``code``: the kernel's, whose ``detail`` is empty,
    and pydantic's, which carries ``detail.errors`` — ``extra="forbid"``, so a typo is
    refused and never silently dropped."""
    created(client, "road-signs")

    taken = client.post("/projects", json={"name": "road-signs"})
    blank = client.post("/projects", json={"name": "   "})
    typo = client.post("/projects", json={"name": "other", "descriptoin": "typo"})

    assert (taken.status_code, taken.json()["code"]) == (409, "PROJECT_NAME_TAKEN")
    assert (blank.status_code, blank.json()["code"]) == (422, "INVALID_NAME")
    assert blank.json()["detail"] is None
    assert (typo.status_code, typo.json()["code"]) == (422, "VALIDATION_ERROR")
    assert typo.json()["detail"]["errors"]


def test_a_project_description_utf8_cannot_encode_is_refused_and_stores_nothing(
    client: TestClient,
) -> None:
    created_body = json.dumps({"name": "half", "description": "x\ud800"})
    response = client.post(
        "/projects", content=created_body, headers={"Content-Type": "application/json"}
    )
    assert (response.status_code, response.json()["code"]) == (422, "INVALID_NAME")
    assert "unpaired Unicode surrogate" in response.json()["message"]
    assert client.get("/projects").json() == {"items": [], "total": 0}

    made = created(client, "traffic-lights", "night shots")
    update_body = json.dumps({"name": "renamed", "description": "x\ud800"})
    response = client.patch(
        f"/projects/{made['id']}",
        content=update_body,
        headers={"Content-Type": "application/json"},
    )
    assert (response.status_code, response.json()["code"]) == (422, "INVALID_NAME")
    assert "unpaired Unicode surrogate" in response.json()["message"]
    kept = client.get(f"/projects/{made['id']}").json()
    assert (kept["name"], kept["description"]) == ("traffic-lights", "night shots")


# --- listing -----------------------------------------------------------------


def test_the_listing_is_an_envelope_in_creation_order(client: TestClient) -> None:
    """Never a bare array: an array cannot grow a field without breaking clients."""
    empty = client.get("/projects")
    assert (empty.status_code, empty.json()) == (200, {"items": [], "total": 0})
    for name in ("first", "second", "third"):
        created(client, name)

    body = client.get("/projects").json()

    assert set(body) == {"items", "total"}
    assert [item["name"] for item in body["items"]] == ["first", "second", "third"]
    assert body["total"] == 3


# --- reading -----------------------------------------------------------------


def test_an_unknown_project_is_404_and_a_malformed_id_422(client: TestClient) -> None:
    """A malformed id never reaches the service, so it is about the request: 404 would read
    as "no such project" for something that could never name one."""
    unknown = f"/projects/{uuid4()}"
    for response in (
        client.get(unknown),
        client.patch(unknown, json={"name": "whatever"}),
        client.get(f"{unknown}/stats"),
        client.get(f"{unknown}/progress"),
        # Existence first, so an unknown id reads the same with the flag and without.
        client.delete(unknown),
        client.delete(f"{unknown}?confirm=true"),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "PROJECT_NOT_FOUND"
    for path in ("", "/stats", "/progress"):
        malformed = client.get(f"/projects/not-a-uuid{path}")
        assert malformed.status_code == 422
        assert malformed.json()["code"] == "VALIDATION_ERROR"


# --- renaming and describing -------------------------------------------------


def test_a_patch_changes_what_it_names_and_leaves_the_rest(client: TestClient) -> None:
    made = created(client, "road-signs", "day shots")
    url = f"/projects/{made['id']}"

    renamed = client.patch(url, json={"name": "street-signs"})
    assert renamed.status_code == 200
    assert renamed.json() == {**made, "name": "street-signs"}
    # Fixing the case of your own name is not a collision with yourself.
    recased = client.patch(url, json={"name": "Street-Signs"})
    assert (recased.status_code, recased.json()["name"]) == (200, "Street-Signs")

    described = client.patch(url, json={"description": "night shots"})
    assert described.status_code == 200
    assert described.json() == {**made, "name": "Street-Signs", "description": "night shots"}
    assert client.get(url).json()["description"] == "night shots"
    assert client.patch(url, json={"description": None}).json()["description"] == "night shots"
    assert client.patch(url, json={"description": "  "}).json()["description"] is None


def test_a_refused_patch_changes_nothing(client: TestClient) -> None:
    """Both fields move in one unit of work, so a refusal applies neither."""
    created(client, "road-signs")
    other = created(client, "traffic-lights", "day shots")
    url = f"/projects/{other['id']}"

    taken = client.patch(url, json={"name": "road-signs", "description": "night shots"})
    unknown = client.patch(url, json={"workspace_id": str(uuid4())})

    assert (taken.status_code, taken.json()["code"]) == (409, "PROJECT_NAME_TAKEN")
    assert (unknown.status_code, unknown.json()["code"]) == (422, "VALIDATION_ERROR")
    assert client.get(url).json() == other


# --- deleting ----------------------------------------------------------------


def test_deleting_needs_confirm_and_then_the_project_is_gone(client: TestClient) -> None:
    made = created(client, "road-signs")

    response = client.delete(f"/projects/{made['id']}")
    assert response.status_code == 409
    assert response.json()["code"] == "CONFIRMATION_REQUIRED"
    assert client.get(f"/projects/{made['id']}").status_code == 200

    confirmed = client.delete(f"/projects/{made['id']}?confirm=true")
    assert confirmed.status_code == 204
    assert confirmed.content == b""
    assert client.get(f"/projects/{made['id']}").status_code == 404
    assert client.get("/projects").json() == {"items": [], "total": 0}


# --- the guard ---------------------------------------------------------------


def test_every_project_route_refuses_a_request_without_a_token(client: TestClient) -> None:
    """`protected_router()` guards the router, so no route can be forgotten."""
    made = created(client, "road-signs")
    for method, url in (
        ("POST", "/projects"),
        ("GET", "/projects"),
        ("GET", f"/projects/{made['id']}"),
        ("PATCH", f"/projects/{made['id']}"),
        ("DELETE", f"/projects/{made['id']}"),
    ):
        response = client.request(method, url, json={"name": "x"}, headers={"Authorization": ""})
        assert response.status_code == 401, f"{method} {url}"
        assert response.json()["code"] == "UNAUTHORIZED"


# --- stats -------------------------------------------------------------------
#
# The wire's half of the project stats. That the numbers are *right* is
# `tests/kernel/test_project_service.py`'s subject; what is asserted here is that
# they reach a client in the documented shape, and that the one field the wire
# adds — `annotated_pct`, derived from two the domain already carries — is
# computed rather than passed through.


@pytest.fixture()
def stats_runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def flow_client(tmp_path: Path, stats_runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=stats_runner) as made:
        yield made


def test_a_fresh_project_reports_zeroes_and_nulls_rather_than_404(client: TestClient) -> None:
    """Present and null, never absent — a client reads one shape whatever the answer."""
    project_id = created(client, "road-signs")["id"]

    stats = client.get(f"/projects/{project_id}/stats")
    progress = client.get(f"/projects/{project_id}/progress")
    (row,) = client.get("/projects").json()["items"]

    assert stats.status_code == 200
    assert stats.json() == {
        "project_id": project_id,
        "asset_count": 0,
        "annotated_asset_count": 0,
        "annotation_count": 0,
        "class_count": 0,
        "annotated_pct": 0,
        "classes": [],
        "last_ingest_at": None,
    }
    assert progress.status_code == 200
    assert progress.json() == {
        "unannotated": 0,
        "pre_labeled": 0,
        "annotated": 0,
        "skipped": 0,
        "review_pending": 0,
        "accepted": 0,
        "total": 0,
    }
    assert row["id"] == project_id
    assert (row["thumbnail_asset_id"], row["thumbnail_hash"]) == (None, None)
    assert row["digest"] == {
        "asset_count": 0,
        "annotated_asset_count": 0,
        "annotated_fraction": 0.0,
        "class_count": 0,
        "batch_count": 0,
        "frames_left": 0,
        "frames_in_review": 0,
        "dataset_asset_count": 0,
        "latest_release": None,
        "last_activity_at": None,
        "stage": "empty",
    }


def test_an_ingest_moves_the_project_before_anybody_promotes_it(
    flow_client: TestClient, stats_runner: InlineDispatcher, tmp_path: Path
) -> None:
    """The stats endpoint's whole reason to exist, asserted against its sibling: ingested
    assets here, and a trunk that is still empty because nothing has been promoted. The
    preview is the first ingest's first asset, and a later ingest does not move it."""
    project_id = project_with_schema(flow_client)
    declared = flow_client.get(f"/projects/{project_id}/stats").json()
    assert (declared["class_count"], declared["classes"]) == (2, [])
    assert declared["last_ingest_at"] is None

    batch_id = batch_from_ingest(flow_client, stats_runner, tmp_path, project_id, images=2)

    project = flow_client.get(f"/projects/{project_id}/stats").json()
    trunk = flow_client.get(f"/datasets/{dataset_of(flow_client, project_id)}/stats").json()
    assert (project["asset_count"], trunk["asset_count"]) == (2, 0)
    # Parsed rather than pattern-matched: what matters is that a client can turn
    # it into a moment, and that the offset survived the trip as UTC.
    assert datetime.fromisoformat(project["last_ingest_at"]).tzinfo is not None
    first = asset_ids(flow_client, batch_id)[0]
    row = flow_client.get("/projects").json()["items"][0]
    assert row["thumbnail_asset_id"] == first
    assert row["thumbnail_hash"] is not None

    batch_from_ingest(flow_client, stats_runner, tmp_path / "again", project_id, images=1)
    assert flow_client.get(f"/projects/{project_id}").json()["thumbnail_asset_id"] == first


def test_an_open_batch_is_counted_in_the_stats_the_progress_and_the_digest(
    flow_client: TestClient, stats_runner: InlineDispatcher, tmp_path: Path
) -> None:
    project_id = project_with_schema(flow_client)
    batch_id = batch_from_ingest(flow_client, stats_runner, tmp_path, project_id, images=4)
    flow_client.post(f"/batches/{batch_id}/approve")
    flow_client.post(f"/batches/{batch_id}/start")

    row = flow_client.get("/projects").json()["items"][0]
    digest = row["digest"]
    assert digest["asset_count"] == 4
    assert digest["class_count"] == 2
    assert digest["batch_count"] == 1
    assert digest["frames_left"] == 4
    assert digest["frames_in_review"] == 0
    assert digest["stage"] == "annotating"
    assert digest["last_activity_at"] is not None
    # The preview fields are still on the row beside it.
    assert row["thumbnail_asset_id"] is not None

    job_id = flow_client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    flow_client.post(f"/jobs/{job_id}/start")
    labelled, skipped = asset_ids(flow_client, batch_id)[:2]
    flow_client.post(f"/jobs/{job_id}/annotations", json=[a_box(labelled)])
    flow_client.put(f"/jobs/{job_id}/assets/{skipped}/progress", json={"progress": "skipped"})

    stats = flow_client.get(f"/projects/{project_id}/stats").json()
    assert (stats["annotated_asset_count"], stats["asset_count"]) == (1, 4)
    assert stats["annotated_pct"] == 25.0
    progress = flow_client.get(f"/projects/{project_id}/progress").json()
    assert (progress["annotated"], progress["skipped"], progress["total"]) == (1, 1, 4)
    assert progress["unannotated"] == 2
    assert progress == flow_client.get(f"/jobs/{job_id}/progress").json()


def test_the_listing_digest_follows_a_batch_into_a_release(
    flow_client: TestClient, stats_runner: InlineDispatcher, tmp_path: Path
) -> None:
    project_id, batch_id = annotated_batch(flow_client, stats_runner, tmp_path, images=2)

    assert flow_client.get("/projects").json()["items"][0]["digest"]["stage"] == "to_promote"

    flow_client.post(f"/batches/{batch_id}/promote")
    promoted = flow_client.get("/projects").json()["items"][0]["digest"]
    assert promoted["stage"] == "unreleased"
    assert promoted["dataset_asset_count"] == 2
    assert promoted["annotated_asset_count"] == 2
    assert promoted["annotated_fraction"] == 1.0

    dataset_id = dataset_of(flow_client, project_id)
    flow_client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v1"})
    released = flow_client.get("/projects").json()["items"][0]["digest"]
    assert released["stage"] == "up_to_date"
    assert released["latest_release"]["tag"] == "v1"
    assert released["latest_release"]["asset_count"] == 2
    assert released["latest_release"]["published_at"] is not None
