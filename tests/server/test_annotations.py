"""Annotations over HTTP: bulk writes, all-or-nothing, and which one was wrong.

Two claims carry the rest of this module. **Nothing partial ever lands** — a
payload with one bad box stores none of them, asserted by re-reading rather than
by trusting the status. And **a refusal names the position** it is about, because
nothing was written and the message alone cannot say which item it meant.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import (
    CENTERLINE,
    LANE,
    SIGN,
    a_box,
    asset_ids,
    batch_from_ingest,
    open_job,
    project_with_schema,
)
from tests.server._jobs import InlineDispatcher


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def working(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> tuple[str, str]:
    """A started job over a three-asset batch. Returns ``(batch_id, job_id)``.

    The schema is named here rather than taken as the default because this suite
    is the one that writes every geometry: `centerline` is the polyline class,
    and a route suite whose schema cannot express a lane cannot notice one being
    refused.
    """
    return open_job(client, runner, tmp_path, images=3, classes=[SIGN, LANE, CENTERLINE])


@pytest.fixture()
def assets(client: TestClient, working: tuple[str, str]) -> list[str]:
    return asset_ids(client, working[0])


def stored(client: TestClient, job_id: str, asset_id: str) -> list[dict[str, object]]:
    body = client.get(f"/jobs/{job_id}/assets/{asset_id}/annotations").json()
    items: list[dict[str, object]] = body["items"]
    return items


# --- writing ------------------------------------------------------------------


def test_one_call_labels_several_assets_under_the_pinned_version(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """`schema_version` is not on the request: the batch's pin is what is stored."""
    _, job_id = working
    assert stored(client, job_id, assets[0]) == []

    response = client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0]), a_box(assets[1])])

    assert response.status_code == 201
    assert response.json()["total"] == 2
    written = response.json()["items"][0]
    assert written["schema_version"] == 1
    assert written["asset_id"] == assets[0]
    assert written["geometry"] == {
        "type": "bbox",
        "x": 1.0,
        "y": 2.0,
        "width": 30.0,
        "height": 40.0,
    }
    assert written["id"]
    assert client.get(f"/jobs/{job_id}/progress").json()["annotated"] == 2


def test_an_empty_array_is_a_no_op_that_writes_nothing_and_changes_nothing(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    job_before = client.get(f"/jobs/{job_id}").json()
    batch_before = client.get(f"/batches/{batch_id}").json()

    response = client.post(f"/jobs/{job_id}/annotations", json=[])

    assert response.status_code == 201, response.text
    assert response.json() == {"items": [], "total": 0}
    assert client.get(f"/jobs/{job_id}").json() == job_before
    assert client.get(f"/batches/{batch_id}").json() == batch_before
    assert all(stored(client, job_id, asset) == [] for asset in assets)


PATH = [[0.0, 0.0], [4.0, 8.0], [9.0, 20.0]]


def _write_lane(client: TestClient, job_id: str, asset_id: str, **geometry: object) -> dict:
    response = client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            a_box(
                asset_id,
                label_class="centerline",
                geometry={"type": "polyline", "points": PATH, **geometry},
                attributes={},
            )
        ],
    )
    assert response.status_code == 201, response.text
    written: dict = response.json()["items"][0]
    return written


def test_a_polylines_visibility_is_kept_replaced_whole_and_cleared_by_omission(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """Unknown is absent, not null and not all-visible; an edit sends both halves or neither."""
    _, job_id = working
    assert "visibility" not in _write_lane(client, job_id, assets[1])["geometry"]
    written = _write_lane(client, job_id, assets[0], visibility=[2, 1, 0])
    assert written["geometry"]["visibility"] == [2, 1, 0]
    assert stored(client, job_id, assets[0])[0]["geometry"]["visibility"] == [2, 1, 0]

    def replace(**geometry: object) -> httpx.Response:
        return client.patch(
            f"/jobs/{job_id}/annotations",
            json=[
                {
                    "id": written["id"],
                    "label_class": "centerline",
                    "geometry": {"type": "polyline", **geometry},
                    "provenance": "human",
                }
            ],
        )

    assert replace(points=[*PATH, [12.0, 30.0]], visibility=[2, 1, 0]).status_code == 422
    assert stored(client, job_id, assets[0])[0]["geometry"]["visibility"] == [2, 1, 0]

    cleared = replace(points=PATH)
    assert cleared.status_code == 200
    assert "visibility" not in cleared.json()["items"][0]["geometry"]
    assert "visibility" not in stored(client, job_id, assets[0])[0]["geometry"]


def test_a_visibility_that_is_not_one_integer_state_per_point_is_422(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """`true` must not coerce to 1, which would store OCCLUDED for "visible"."""
    _, job_id = working
    whole = ["body", 0, "geometry", "polyline", "visibility"]
    cases: list[tuple[object, list[object]]] = [
        ([2, 1], whole),
        ([2, 1, 0, 2], whole),
        (None, whole),
        ([True, 2, 2], [*whole, 0]),
        (["2", 2, 2], [*whole, 0]),
        ([1.0, 2, 2], [*whole, 0]),
    ]
    for visibility, location in cases:
        response = client.post(
            f"/jobs/{job_id}/annotations",
            json=[
                a_box(
                    assets[0],
                    label_class="centerline",
                    geometry={"type": "polyline", "points": PATH, "visibility": visibility},
                    attributes={},
                )
            ],
        )
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "VALIDATION_ERROR"
        assert [e["loc"] for e in response.json()["detail"]["errors"]] == [location]
        if visibility in ([2, 1], [2, 1, 0, 2]):
            assert "one state per point" in response.text
    assert stored(client, job_id, assets[0]) == []


def test_a_polyline_may_not_be_written_under_a_polygon_class(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """The per-class geometry rule, which a new geometry must not weaken.

    `lane` declares `polygon`; a polyline under it is refused by
    `AnnotationService` exactly as any other mismatch is. Worth pinning because
    the two geometries share a payload shape — `points` alone would parse under
    either — so only the discriminator tells them apart.
    """
    _, job_id = working

    response = client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            a_box(
                assets[0],
                label_class="lane",
                geometry={"type": "polyline", "points": [[0.0, 0.0], [4.0, 8.0]]},
                attributes={},
            )
        ],
    )

    assert response.status_code == 422
    assert response.json()["code"] == "DISALLOWED_GEOMETRY"


# --- reading ------------------------------------------------------------------


def test_a_closed_batch_still_reads_and_takes_no_write(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """A label outlives the work that produced it; only writes need an open batch."""
    batch_id, job_id = working
    client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0])])
    for asset_id in assets[1:]:
        client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": "skipped"})
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")

    assert len(stored(client, job_id, assets[0])) == 1
    response = client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0])])
    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"


def test_an_asset_the_job_does_not_carry_is_404_in_a_path_and_422_in_a_body(
    client: TestClient, working: tuple[str, str]
) -> None:
    """Only the status moves; the code does not."""
    _, job_id = working

    read = client.get(f"/jobs/{job_id}/assets/{uuid4()}/annotations")
    written = client.post(f"/jobs/{job_id}/annotations", json=[a_box(str(uuid4()))])

    assert (read.status_code, read.json()["code"]) == (404, "ASSET_NOT_IN_JOB")
    assert (written.status_code, written.json()["code"]) == (422, "ASSET_NOT_IN_JOB")


# --- updating and deleting ----------------------------------------------------


def test_an_update_replaces_the_stored_annotation_whole(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    (written,) = client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0])]).json()["items"]

    response = client.patch(
        f"/jobs/{job_id}/annotations",
        json=[
            {
                "id": written["id"],
                "label_class": "sign",
                "geometry": {"type": "bbox", "x": 9.0, "y": 9.0, "width": 1.0, "height": 1.0},
                "attributes": {"occluded": True},
                "provenance": "human",
            }
        ],
    )

    assert response.status_code == 200
    (updated,) = response.json()["items"]
    assert updated["id"] == written["id"]
    assert updated["asset_id"] == assets[0]
    assert updated["geometry"]["x"] == 9.0
    assert updated["attributes"] == {"occluded": True}


def test_one_delete_takes_several_ids_and_the_last_one_moves_the_asset_back(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """One transaction, however many ids — which is why they are query parameters."""
    _, job_id = working
    written = client.post(
        f"/jobs/{job_id}/annotations", json=[a_box(assets[0]), a_box(assets[0])]
    ).json()["items"]
    unnamed = client.delete(f"/jobs/{job_id}/annotations")
    assert unnamed.status_code == 422
    assert unnamed.json()["code"] == "VALIDATION_ERROR"

    response = client.delete(
        f"/jobs/{job_id}/annotations", params={"id": [a["id"] for a in written]}
    )

    assert response.status_code == 204
    assert response.content == b""
    assert stored(client, job_id, assets[0]) == []
    assert client.get(f"/jobs/{job_id}/progress").json()["unannotated"] == 3


# --- all or nothing, and which one was wrong ----------------------------------


def test_a_refusal_names_the_position_it_is_about_and_changes_nothing(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    target = f"/jobs/{job_id}/annotations"

    write = client.post(
        target, json=[a_box(assets[0]), a_box(assets[1]), a_box(assets[2], label_class="ghost")]
    )
    assert write.status_code == 422
    assert write.json()["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"
    assert write.json()["detail"] == {"index": 2}
    assert [stored(client, job_id, asset_id) for asset_id in assets] == [[], [], []]

    (written,) = client.post(target, json=[a_box(assets[0])]).json()["items"]
    polygon = {"type": "polygon", "points": [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]]}
    edit = {key: written[key] for key in ("id", "label_class", "geometry", "attributes")}
    restamped = {**edit, "provenance": "model", "model_ref": "acme/detector@abc123"}
    for body, code in (
        ({**edit, "provenance": "human", "geometry": polygon}, "DISALLOWED_GEOMETRY"),
        (restamped, "INVALID_ANNOTATION"),
    ):
        response = client.patch(target, json=[body])
        assert response.status_code == 422
        assert response.json()["code"] == code
        assert response.json()["detail"] == {"index": 0}

    removal = client.delete(target, params={"id": [written["id"], str(uuid4())]})
    assert removal.status_code == 404
    assert removal.json()["code"] == "ANNOTATION_NOT_FOUND"
    assert removal.json()["detail"] == {"index": 1}
    assert stored(client, job_id, assets[0]) == [written]


def test_an_update_keeps_a_model_label_it_leaves_unattributed_and_refuses_another_model(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    made = a_box(assets[0], provenance="model", model_ref="acme/detector@abc123", confidence=0.62)
    (written,) = client.post(f"/jobs/{job_id}/annotations", json=[made]).json()["items"]
    edit = {
        "id": written["id"],
        "label_class": "sign",
        "geometry": {**written["geometry"], "width": 10.0},
        "attributes": written["attributes"],
        "provenance": "model",
    }

    other = client.patch(f"/jobs/{job_id}/annotations", json=[{**edit, "model_ref": "other@2"}])
    assert (other.status_code, other.json()["code"]) == (422, "INVALID_ANNOTATION")
    assert stored(client, job_id, assets[0]) == [written]

    kept = client.patch(f"/jobs/{job_id}/annotations", json=[edit])
    assert kept.status_code == 200, kept.json()
    (updated,) = kept.json()["items"]
    assert (updated["model_ref"], updated["confidence"]) == ("acme/detector@abc123", 0.62)
    assert updated["geometry"]["width"] == 10.0


# --- the two things that would otherwise be 500s ------------------------------


def test_a_value_the_domain_cannot_hold_is_422_not_500(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """`Annotation` refuses these with a *pydantic* error, which reaches the catch-all
    handler. The parsing-time validators are what make each a 422."""
    _, job_id = working
    for overrides in (
        {"confidence": 2.0},
        {"provenance": "model"},
        {"geometry": {"x": 1.0, "y": 2.0, "width": 3.0, "height": 4.0}},
        {"schema_version": 7},
    ):
        response = client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0], **overrides)])
        assert response.status_code == 422, overrides
        assert response.json()["code"] == "VALIDATION_ERROR"


# --- the gates ----------------------------------------------------------------


def test_nothing_is_written_into_a_batch_nobody_opened(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    project = project_with_schema(client)
    batch_id = batch_from_ingest(client, runner, tmp_path, project, images=2)
    client.post(f"/batches/{batch_id}/approve")
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    asset_id = asset_ids(client, batch_id)[0]

    response = client.post(f"/jobs/{job_id}/annotations", json=[a_box(asset_id)])

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_IN_ANNOTATION"


def test_nothing_is_written_after_the_job_finishes_even_with_the_batch_open(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    """The job gate, over HTTP, and the batch is deliberately left open.

    The sibling of the closed-batch test and the one it could not stand in for:
    completing a job does not complete its batch, so `BATCH_NOT_IN_ANNOTATION`
    never fired here and every write below answered 201. What the workspace then
    showed was a live editor over a job it had just been told was finished.
    """
    batch_id, job_id = working
    rows = client.get(f"/batches/{batch_id}/assets").json()["items"]
    assert all("annotate" in row["allowed_actions"] for row in rows)
    for asset_id in assets:
        client.post(f"/jobs/{job_id}/annotations", json=[a_box(asset_id)])
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200
    assert client.get(f"/batches/{batch_id}").json()["state"] == "in_annotation"

    response = client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0])])

    assert response.status_code == 409
    assert response.json()["code"] == "JOB_FINISHED"
    # The declaration agrees with the refusal, which is the whole contract: a
    # client renders what the wire declares, and it now declares nothing here.
    rows = client.get(f"/batches/{batch_id}/assets").json()["items"]
    assert [row["allowed_actions"] for row in rows] == [[] for _ in rows]
    # And a progress move is refused by the same code, so a client cannot walk
    # around the write gate through the settle route.
    moved = client.put(f"/jobs/{job_id}/assets/{assets[0]}/progress", json={"progress": "skipped"})
    assert (moved.status_code, moved.json()["code"]) == (409, "JOB_FINISHED")


def test_writing_to_an_unknown_job_is_404_even_with_nothing_to_write(client: TestClient) -> None:
    for body in ([a_box(str(uuid4()))], []):
        response = client.post(f"/jobs/{uuid4()}/annotations", json=body)
        assert response.status_code == 404
        assert response.json()["code"] == "JOB_NOT_FOUND"


def test_an_annotation_route_refuses_a_request_with_no_token(client: TestClient) -> None:
    response = client.post(f"/jobs/{uuid4()}/annotations", json=[], headers={"Authorization": ""})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


@pytest.mark.parametrize(
    ("label", "code"),
    [
        ({"attributes": {"text": "x\ud800"}}, "INVALID_ATTRIBUTE_VALUE"),
        ({"attributes": {"x\ud800": "y"}}, "UNKNOWN_ATTRIBUTE"),
        ({"attributes": {"x\ud800": "y"}, "provenance": "nobody"}, "VALIDATION_ERROR"),
    ],
    ids=["value", "key", "echoed"],
)
def test_text_utf8_cannot_encode_is_a_422_and_stores_nothing(
    client: TestClient,
    tmp_path: Path,
    runner: InlineDispatcher,
    label: dict[str, object],
    code: str,
) -> None:
    sign = {
        "name": "sign",
        "geometries": ["bbox"],
        "attributes": [{"name": "text", "kind": "string"}],
    }
    batch_id, job_id = open_job(client, runner, tmp_path, images=1, classes=[sign])
    [asset] = asset_ids(client, batch_id)

    response = client.post(
        f"/jobs/{job_id}/annotations",
        content=json.dumps([a_box(asset, **label)]),
        headers={"Content-Type": "application/json"},
    )

    assert (response.status_code, response.json()["code"]) == (422, code)
    assert stored(client, job_id, asset) == []
