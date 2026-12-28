"""Batches over HTTP: the envelope, the lifecycle, the partition, and paging.

The paging assertions are the ones to keep honest. `limit` and `offset` bound
the *response*, so `total` is the size of the whole batch and never of the page —
a client paging until `total` shrank would loop forever.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client
from tests.server._flow import (
    LANE,
    SIGN,
    a_box,
    annotated_batch,
    asset_ids,
    batch_from_ingest,
    dataset_of,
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


def png_part(tmp_path: Path, name: str, seed: int = 0) -> tuple[str, tuple[str, bytes, str]]:
    """One multipart part carrying a generated image."""
    return ("files", (name, write_image(tmp_path / name, seed=seed).read_bytes(), "image/png"))


@pytest.fixture()
def project(client: TestClient) -> str:
    return project_with_schema(client)


@pytest.fixture()
def ingested(client: TestClient, tmp_path: Path, runner: InlineDispatcher, project: str) -> str:
    """A batch id, reached the way a client reaches one: by ingesting into it."""
    return batch_from_ingest(client, runner, tmp_path, project, images=3)


# --- the listing, and the collection envelope ---------------------------------


def test_a_draft_reads_as_its_assets_and_no_work(
    client: TestClient, project: str, ingested: str
) -> None:
    """A draft has no jobs, so every count is zero while asset_count is not.

    `uri` is a server-side path; reaching the bytes is the download by hash.
    """
    response = client.get(f"/batches/{ingested}/assets")
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == len(page["items"]) == 3
    asset = page["items"][0]
    assert "uri" not in asset
    assert len(asset["content_hash"]) == 64
    assert len(asset["thumbnail_hash"]) == 64
    assert asset["format"] == "png"
    assert asset["job_id"] is None
    assert asset["progress"] is None

    body = client.get(f"/batches/{ingested}").json()
    assert body["state"] == "draft"
    assert body["schema_version"] is None
    assert body["asset_count"] == 3
    assert body["progress"] == {
        "unannotated": 0,
        "pre_labeled": 0,
        "annotated": 0,
        "skipped": 0,
        "review_pending": 0,
        "accepted": 0,
        "total": 0,
    }

    listing = client.get(f"/projects/{project}/batches").json()
    assert listing["total"] == 1
    assert [batch["id"] for batch in listing["items"]] == [ingested]
    empty = {"items": [], "total": 0}
    assert client.get(f"/batches/{ingested}/jobs").json() == empty
    filtered = client.get(f"/batches/{ingested}/assets", params={"progress": "unannotated"})
    assert filtered.json() == empty


def test_an_ingest_that_read_nothing_reaches_no_batch(
    client: TestClient, runner: InlineDispatcher, project: str
) -> None:
    """A run whose every item was unreadable leaves no empty draft behind."""
    source = client.post(
        f"/projects/{project}/sources/images",
        files=[("files", ("notes.txt", b"not an image", "text/plain"))],
    ).json()["id"]
    job = client.post(f"/sources/{source}/ingest-jobs", json={"batch_name": "named"}).json()
    runner.wait()

    finished = client.get(f"/ingest-jobs/{job['id']}").json()

    assert finished["state"] == "completed"
    assert finished["batch_id"] is None
    assert client.get(f"/projects/{project}/batches").json()["total"] == 0


def test_a_declared_group_reaches_the_job_and_every_asset_it_created(
    client: TestClient, runner: InlineDispatcher, project: str, tmp_path: Path
) -> None:
    write_image(tmp_path / "a.png", seed=1)
    write_image(tmp_path / "b.png", seed=2)
    with (tmp_path / "a.png").open("rb") as a, (tmp_path / "b.png").open("rb") as b:
        source = client.post(
            f"/projects/{project}/sources/images",
            files=[("files", ("a.png", a, "image/png")), ("files", ("b.png", b, "image/png"))],
        ).json()["id"]

    launched = client.post(f"/sources/{source}/ingest-jobs", json={"group_label": "drive-01"})
    runner.wait()

    assert launched.status_code == 202
    assert launched.json()["group_label"] == "drive-01"
    finished = client.get(f"/ingest-jobs/{launched.json()['id']}").json()
    assert finished["state"] == "completed" and finished["group_label"] == "drive-01"
    assets = client.get(f"/batches/{finished['batch_id']}/assets").json()["items"]
    assert [asset["group_label"] for asset in assets] == ["drive-01", "drive-01"]
    listed = client.get(f"/projects/{project}/assets").json()["items"]
    assert {asset["group_label"] for asset in listed} == {"drive-01"}


def test_an_invalid_group_is_422_before_a_job_exists(
    client: TestClient, project: str, tmp_path: Path
) -> None:
    source = client.post(
        f"/projects/{project}/sources/images", files=[png_part(tmp_path, "a.png")]
    ).json()["id"]

    for label, code in (
        (" ", "INVALID_NAME"),
        ("a\nb", "INVALID_NAME"),
        ("x" * 256, "VALIDATION_ERROR"),
    ):
        response = client.post(f"/sources/{source}/ingest-jobs", json={"group_label": label})
        assert response.status_code == 422
        assert response.json()["code"] == code
    assert client.get(f"/sources/{source}/ingest-jobs").json() == {"items": [], "total": 0}


def test_a_batch_may_start_empty_but_cannot_be_approved(client: TestClient, project: str) -> None:
    """It would have no jobs, so it could never complete."""
    empty = {"items": [], "total": 0}
    assert client.get(f"/projects/{project}/batches").json() == empty

    created = client.post(f"/projects/{project}/batches", json={"name": "empty"})
    assert created.status_code == 201
    assert created.json()["asset_count"] == 0
    batch_id = created.json()["id"]
    page = client.get(f"/batches/{batch_id}/assets")
    assert page.status_code == 200
    assert page.json() == empty

    response = client.post(f"/batches/{batch_id}/approve")
    assert response.status_code == 409
    assert response.json()["code"] == "EMPTY_BATCH"


def test_a_batch_naming_a_stranger_or_nothing_is_refused(client: TestClient, project: str) -> None:
    stranger = client.post(
        f"/projects/{project}/batches", json={"name": "wrong", "asset_ids": [str(uuid4())]}
    )
    assert stranger.status_code == 404
    assert stranger.json()["code"] == "ASSET_NOT_FOUND"
    blank = client.post(f"/projects/{project}/batches", json={"name": "   "})
    assert blank.status_code == 422
    assert blank.json()["code"] == "INVALID_NAME"


def test_an_unknown_batch_is_404_on_every_route(client: TestClient) -> None:
    missing = f"/batches/{uuid4()}"
    answers = [
        client.get(f"{missing}/assets"),
        *(
            client.post(f"{missing}/{action}")
            for action in ("approve", "start", "complete", "finish", "repin")
        ),
        client.post(f"{missing}/assets", json={"asset_ids": [str(uuid4())]}),
        client.request("DELETE", f"{missing}/assets", params={"id": [str(uuid4())]}),
        client.delete(missing, params={"confirm": True}),
    ]
    assert [(one.status_code, one.json()["code"]) for one in answers] == [
        (404, "BATCH_NOT_FOUND")
    ] * len(answers)

    listing = client.get(f"/projects/{uuid4()}/batches")
    assert (listing.status_code, listing.json()["code"]) == (404, "PROJECT_NOT_FOUND")
    malformed = client.get("/batches/not-a-uuid/assets")
    assert (malformed.status_code, malformed.json()["code"]) == (422, "VALIDATION_ERROR")


def test_the_batch_route_refuses_a_request_with_no_token(client: TestClient) -> None:
    response = client.get(f"/batches/{uuid4()}/assets", headers={"Authorization": ""})

    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


# --- paging: it bounds the response, not the read -----------------------------


def test_a_window_bounds_the_page_never_the_total_and_walks_in_membership_order(
    client: TestClient, ingested: str
) -> None:
    target = f"/batches/{ingested}/assets"
    everything = [a["id"] for a in client.get(target).json()["items"]]
    assert [a["id"] for a in client.get(target).json()["items"]] == everything

    walked = []
    for offset in (0, 2):
        page = client.get(target, params={"limit": 2, "offset": offset}).json()
        assert len(page["items"]) == (2 if offset == 0 else 1)
        assert page["total"] == 3
        walked.extend(a["id"] for a in page["items"])
    assert walked == everything

    past = client.get(target, params={"offset": 99})
    assert past.status_code == 200
    assert past.json() == {"items": [], "total": 3}

    for params in ({"limit": 0}, {"limit": -1}, {"offset": -1}, {"sort": "size"}):
        refused = client.get(target, params=params)
        assert refused.status_code == 422
        assert refused.json()["code"] == "VALIDATION_ERROR"


# --- detail, listing, and the counts ------------------------------------------


def test_approval_pins_the_version_and_gives_every_asset_a_job_once(
    client: TestClient, ingested: str
) -> None:
    approved = client.post(f"/batches/{ingested}/approve")

    assert approved.status_code == 200
    assert approved.json()["state"] == "approved"
    assert approved.json()["schema_version"] == 1
    assert approved.json()["progress"]["unannotated"] == 3

    assets = client.get(f"/batches/{ingested}/assets").json()["items"]
    assert all(asset["progress"] == "unannotated" for asset in assets)
    assert len({asset["job_id"] for asset in assets}) == 1

    again = client.post(f"/batches/{ingested}/approve")
    assert again.status_code == 409
    assert again.json()["code"] == "INVALID_TRANSITION"
    assert client.get(f"/batches/{ingested}/jobs").json()["total"] == 1


# --- the partition ------------------------------------------------------------


def test_by_size_cuts_the_batch_into_jobs_the_asset_listing_filters_by(
    client: TestClient, ingested: str
) -> None:
    client.post(f"/batches/{ingested}/approve", json={"partition": {"kind": "by_size", "size": 2}})

    jobs = client.get(f"/batches/{ingested}/jobs").json()
    assert jobs["total"] == 2
    assert [job["asset_count"] for job in jobs["items"]] == [2, 1]
    assert {job["batch_id"] for job in jobs["items"]} == {ingested}

    first = jobs["items"][0]["id"]
    page = client.get(f"/batches/{ingested}/assets", params={"job": first}).json()
    assert page["total"] == 2
    assert {one["job_id"] for one in page["items"]} == {first}
    stranger = client.get(f"/batches/{ingested}/assets", params={"job": str(uuid4())})
    assert stranger.status_code == 404
    assert stranger.json()["code"] == "JOB_NOT_FOUND"


def test_by_segments_says_exactly_which_assets_go_together(
    client: TestClient, ingested: str
) -> None:
    ids = [a["id"] for a in client.get(f"/batches/{ingested}/assets").json()["items"]]

    client.post(
        f"/batches/{ingested}/approve",
        json={"partition": {"kind": "by_segments", "segments": [[ids[0]], ids[1:]]}},
    )

    jobs = client.get(f"/batches/{ingested}/jobs").json()["items"]
    assert [job["asset_count"] for job in jobs] == [1, 2]


def test_a_partition_that_cannot_hold_is_422_and_leaves_the_draft(
    client: TestClient, ingested: str
) -> None:
    """`BySize` carries `gt=0`, where a pydantic error from a body would be a 500, and
    the discriminator has no default, so the contract and the parser agree."""
    first = asset_ids(client, ingested)[0]

    for partition, code in (
        ({"kind": "by_segments", "segments": [[first]]}, "INVALID_PARTITION"),
        ({"kind": "by_size", "size": 0}, "VALIDATION_ERROR"),
        ({"size": 2}, "VALIDATION_ERROR"),
        ({"kind": "by_vibes"}, "VALIDATION_ERROR"),
    ):
        response = client.post(f"/batches/{ingested}/approve", json={"partition": partition})
        assert response.status_code == 422, partition
        assert response.json()["code"] == code
    assert client.get(f"/batches/{ingested}").json()["state"] == "draft"


# --- the lifecycle ------------------------------------------------------------


def test_the_walk_to_completed_declares_complete_only_once_every_asset_has_settled(
    client: TestClient, ingested: str
) -> None:
    client.post(f"/batches/{ingested}/approve")
    assert client.post(f"/batches/{ingested}/start").json()["state"] == "in_annotation"

    def declared() -> tuple[bool, bool]:
        """The batch read alone, and the same batch in its project's listing."""
        one = client.get(f"/batches/{ingested}").json()
        page = client.get(f"/projects/{one['project_id']}/batches").json()["items"]
        listed = next(b for b in page if b["id"] == ingested)
        return "complete" in one["allowed_actions"], "complete" in listed["allowed_actions"]

    assert declared() == (False, False)
    early = client.post(f"/batches/{ingested}/complete")
    assert early.status_code == 409
    assert early.json()["code"] == "BATCH_NOT_COMPLETE"

    job = client.get(f"/batches/{ingested}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{job}/start")
    assets = client.get(f"/jobs/{job}/next", params={"n": 99}).json()["items"]
    assert len(assets) >= 2
    for asset in assets[:-1]:
        client.put(f"/jobs/{job}/assets/{asset['id']}/progress", json={"progress": "skipped"})
    assert declared() == (False, False)

    client.put(f"/jobs/{job}/assets/{assets[-1]['id']}/progress", json={"progress": "skipped"})
    assert declared() == (True, True)

    client.post(f"/jobs/{job}/complete")
    completed = client.post(f"/batches/{ingested}/complete")
    assert completed.status_code == 200
    assert completed.json()["state"] == "completed"
    assert completed.json()["progress"]["skipped"] == 3


def test_finish_closes_every_job_and_the_batch_in_one_call_or_moves_no_job(
    client: TestClient, ingested: str
) -> None:
    client.post(f"/batches/{ingested}/approve", json={"partition": {"kind": "by_size", "size": 1}})
    client.post(f"/batches/{ingested}/start")
    jobs = [job["id"] for job in client.get(f"/batches/{ingested}/jobs").json()["items"]]
    assert len(jobs) == 3

    def settle(job: str) -> None:
        for asset in client.get(f"/jobs/{job}/next", params={"n": 99}).json()["items"]:
            client.put(f"/jobs/{job}/assets/{asset['id']}/progress", json={"progress": "skipped"})

    def states() -> list[str]:
        return [job["state"] for job in client.get(f"/batches/{ingested}/jobs").json()["items"]]

    for job in jobs[:-1]:
        settle(job)
    refused = client.post(f"/batches/{ingested}/finish")
    assert refused.status_code == 409
    assert refused.json()["code"] == "BATCH_NOT_COMPLETE"
    assert client.get(f"/batches/{ingested}").json()["state"] == "in_annotation"
    assert states() == ["pending"] * 3

    settle(jobs[-1])
    client.post(f"/jobs/{jobs[0]}/start")
    client.post(f"/jobs/{jobs[0]}/complete")
    response = client.post(f"/batches/{ingested}/finish")

    assert response.status_code == 200
    assert response.json()["jobs_completed"] == 2
    assert response.json()["batch"]["state"] == "completed"
    assert response.json()["batch"]["progress"]["skipped"] == 3
    assert states() == ["completed"] * 3


def test_a_draft_cannot_be_started_finished_or_repinned(client: TestClient, ingested: str) -> None:
    for action in ("start", "finish", "repin"):
        response = client.post(f"/batches/{ingested}/{action}")
        assert response.status_code == 409, action
        assert response.json()["code"] == "INVALID_TRANSITION"


def test_a_project_with_no_schema_has_nothing_to_pin(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    project = client.post("/projects", json={"name": "schemaless"}).json()["id"]
    batch_id = batch_from_ingest(client, runner, tmp_path, project, images=1)

    response = client.post(f"/batches/{batch_id}/approve")

    assert response.status_code == 404
    assert response.json()["code"] == "SCHEMA_NOT_FOUND"


# --- targeting an existing batch from an ingest --------------------------------


def test_a_second_ingest_can_be_pointed_at_the_first_ones_batch(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher, project: str, ingested: str
) -> None:
    second = tmp_path / "second"
    second.mkdir()
    source = client.post(
        f"/projects/{project}/sources/images",
        files=[
            (
                "files",
                ("late.png", write_image(second / "late.png", seed=99).read_bytes(), "image/png"),
            )
        ],
    ).json()["id"]

    launched = client.post(f"/sources/{source}/ingest-jobs", json={"batch_id": ingested})
    assert launched.status_code == 202
    runner.wait()

    assert client.get(f"/batches/{ingested}").json()["asset_count"] == 4


def test_ingesting_into_an_unknown_or_approved_batch_is_refused_before_any_job_row(
    client: TestClient, tmp_path: Path, project: str, ingested: str
) -> None:
    client.post(f"/batches/{ingested}/approve")
    source = client.post(
        f"/projects/{project}/sources/images", files=[png_part(tmp_path, "b.png", seed=7)]
    ).json()["id"]

    unknown = client.post(f"/sources/{source}/ingest-jobs", json={"batch_id": str(uuid4())})
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "BATCH_NOT_FOUND"
    approved = client.post(f"/sources/{source}/ingest-jobs", json={"batch_id": ingested})
    assert approved.status_code == 409
    assert approved.json()["code"] == "BATCH_NOT_EDITABLE"
    assert client.get(f"/sources/{source}/ingest-jobs").json() == {"items": [], "total": 0}


# --- re-pinning the schema version --------------------------------------------


def new_version(client: TestClient, project: str, *classes: object, **query: object) -> object:
    return client.post(
        f"/projects/{project}/schema/versions", json={"classes": list(classes)}, params=query
    )


def approved(client: TestClient, batch_id: str) -> None:
    client.post(f"/batches/{batch_id}/approve")


def test_a_class_added_after_approval_reaches_the_batch_with_no_second_call(
    client: TestClient, project: str, ingested: str
) -> None:
    """#381 over the wire: the publish moves the pin and the response says so.

    This used to need a `POST /repin` afterwards, and a client that did not know
    to make it was left holding a class its own batch would refuse.
    """
    approved(client, ingested)

    response = new_version(
        client, project, SIGN, LANE, {"name": "crossing", "geometries": ["bbox"]}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["published"]["version"] == 2
    assert body["advanced_batches"] == [ingested]
    assert client.get(f"/batches/{ingested}").json()["schema_version"] == 2


def test_a_narrowing_version_leaves_the_pin_until_a_repin_carries_the_flag(
    client: TestClient, project: str, ingested: str
) -> None:
    """The route keeps the escape the automatic advance deliberately does not take: the
    same request plus one query parameter, the convention `docs/content/api.md` sets."""
    approved(client, ingested)
    before = client.get(f"/batches/{ingested}").json()
    same = client.post(f"/batches/{ingested}/repin")
    assert same.status_code == 200
    assert same.json() == before

    published = new_version(client, project, SIGN, allow_destructive=True)
    assert published.status_code == 201
    assert published.json()["advanced_batches"] == []
    assert client.get(f"/batches/{ingested}").json()["schema_version"] == 1

    refused = client.post(f"/batches/{ingested}/repin")
    assert refused.status_code == 409
    assert refused.json()["code"] == "DESTRUCTIVE_SCHEMA_CHANGE"
    assert client.get(f"/batches/{ingested}").json()["schema_version"] == 1

    moved = client.post(f"/batches/{ingested}/repin", params={"allow_destructive": True})
    assert moved.status_code == 200
    assert moved.json()["schema_version"] == 2


def test_a_repin_that_would_orphan_this_batchs_labels_has_no_flag(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    """Two 409s, and only one of them is retryable — branch on `code`, not status."""
    project = project_with_schema(client)
    batch_id = batch_from_ingest(client, runner, tmp_path, project, images=2)
    client.post(f"/batches/{batch_id}/approve")
    client.post(f"/batches/{batch_id}/start")
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{job_id}/start")
    # Version 2 drops `lane`; it is creatable because nothing is labeled `lane`
    # yet. The label arrives afterwards, judged against this batch's own pin of 1.
    new_version(client, project, SIGN, allow_destructive=True)
    written = client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            {
                "asset_id": asset_ids(client, batch_id)[0],
                "label_class": "lane",
                "geometry": {"type": "polygon", "points": [[0, 0], [4, 0], [4, 4]]},
                "provenance": "human",
            }
        ],
    )
    assert written.status_code == 201

    response = client.post(f"/batches/{batch_id}/repin", params={"allow_destructive": True})

    assert response.status_code == 409
    assert response.json()["code"] == "SCHEMA_CHANGE_WOULD_ORPHAN"
    assert client.get(f"/batches/{batch_id}").json()["schema_version"] == 1


# --- promotion, made observable (audit F5/F17) --------------------------------
#
# Promotion is not a transition: the batch stays `completed` and nothing else on
# its read model moved when its assets entered the trunk. So a client could not
# tell "promoted 3 of 48" from "promoted nothing because it was already done"
# from "the press did nothing", and a working call read as a broken button.


def test_the_batch_counts_what_the_trunk_holds_of_it_now(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    """Current membership, never a promotion log, on the batch and in its listing.

    The second press answers an empty page, and the count is what turns "nothing
    happened" into "already done".
    """
    project_id, batch_id = annotated_batch(client, runner, tmp_path)
    before = client.get(f"/batches/{batch_id}").json()
    assert (before["promoted_asset_count"], before["asset_count"]) == (0, 3)

    client.post(f"/batches/{batch_id}/promote")
    body = client.get(f"/batches/{batch_id}").json()
    assert body["promoted_asset_count"] == 3
    assert body["state"] == "completed"
    items = client.get(f"/projects/{project_id}/batches").json()["items"]
    assert [one["promoted_asset_count"] for one in items] == [3]

    assert client.post(f"/batches/{batch_id}/promote").json()["total"] == 0
    assert client.get(f"/batches/{batch_id}").json()["promoted_asset_count"] == 3

    removed = asset_ids(client, batch_id)[0]
    client.delete(f"/datasets/{dataset_of(client, project_id)}/assets/{removed}")
    assert client.get(f"/batches/{batch_id}").json()["promoted_asset_count"] == 2


def test_the_count_leaves_out_a_frame_that_was_skipped(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    # `PROMOTABLE_PROGRESS` excludes `skipped`, so a count below `asset_count` is
    # the ordinary shape rather than a shortfall — and it is the shape the founder
    # actually had, at 3 of 48.
    project_id = project_with_schema(client)
    batch_id = batch_from_ingest(client, runner, tmp_path, project_id, images=3)
    client.post(f"/batches/{batch_id}/approve")
    client.post(f"/batches/{batch_id}/start")
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{job_id}/start")
    assets = asset_ids(client, batch_id)
    client.post(f"/jobs/{job_id}/annotations", json=[a_box(assets[0]), a_box(assets[1])])
    client.put(f"/jobs/{job_id}/assets/{assets[2]}/progress", json={"progress": "skipped"})
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")
    client.post(f"/batches/{batch_id}/promote")

    body = client.get(f"/batches/{batch_id}").json()

    assert body["asset_count"] == 3
    assert body["promoted_asset_count"] == 2


# --- creating a batch from a chosen asset set (audit G1) ----------------------


def test_a_batch_can_be_created_from_a_chosen_asset_set(
    client: TestClient, ingested: str, project: str
) -> None:
    """A batch curated by hand, which nothing else offers.

    A batch is still born from an ingest in the ordinary case. What had no route
    at all was cutting one out of an arbitrary subset — which is the shape a
    correction batch is.
    """
    chosen = asset_ids(client, ingested)[:2]

    answer = client.post(
        f"/projects/{project}/batches", json={"name": "hand-cut", "asset_ids": chosen}
    )

    assert answer.status_code == 201
    body = answer.json()
    assert body["name"] == "hand-cut"
    assert body["state"] == "draft"
    assert body["asset_count"] == 2
    assert body["parent_batch_id"] is None
    # A draft, so its membership is still editable — which is what `draft` means.
    assert "edit_membership" in body["allowed_actions"]


def test_renaming_a_batch_answers_with_it_and_takes_only_a_name(
    client: TestClient, ingested: str
) -> None:
    target = f"/batches/{ingested}"
    before = client.get(target).json()

    renamed = client.patch(target, json={"name": "Morning drive"})

    assert renamed.status_code == 200
    assert renamed.json() == {**before, "name": "Morning drive"}
    assert client.get(target).json() == renamed.json()
    for body in ({}, {"name": None}, {"name": "x", "state": "completed"}):
        assert client.patch(target, json=body).json()["code"] == "VALIDATION_ERROR"
    blank = client.patch(target, json={"name": " "})
    assert (blank.status_code, blank.json()["code"]) == (422, "INVALID_NAME")
    missing = client.patch(f"/batches/{uuid4()}", json={"name": "x"})
    assert (missing.status_code, missing.json()["code"]) == (404, "BATCH_NOT_FOUND")
    assert client.get(target).json() == renamed.json()


# --- corrections (audit G7) ---------------------------------------------------


def test_correcting_a_completed_batch_cuts_a_draft_that_points_back_at_it(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    """The forward-only answer: a new batch, not a reopened one, and the pin is history."""
    project, batch_id = annotated_batch(client, runner, tmp_path)
    new_version(client, project, SIGN, LANE, {"name": "crossing", "geometries": ["bbox"]})
    repin = client.post(f"/batches/{batch_id}/repin")
    assert repin.status_code == 409
    assert repin.json()["code"] == "INVALID_TRANSITION"
    assert "create_correction" in client.get(f"/batches/{batch_id}").json()["allowed_actions"]

    answer = client.post(f"/batches/{batch_id}/corrections", json={"name": "round two"})
    assert answer.status_code == 201
    child = answer.json()
    assert child["id"] != batch_id
    assert child["parent_batch_id"] == batch_id
    assert child["state"] == "draft"
    # The parent's whole membership by default: "correct this batch" is the
    # ordinary ask, and re-listing every id to say so is a worse API.
    assert child["asset_count"] == 3
    assert client.get(f"/batches/{batch_id}").json()["state"] == "completed"

    one = asset_ids(client, batch_id)[:1]
    subset = client.post(
        f"/batches/{batch_id}/corrections", json={"name": "one frame", "asset_ids": one}
    )
    assert subset.status_code == 201
    assert subset.json()["asset_count"] == 1

    stranger = client.post(
        f"/batches/{batch_id}/corrections", json={"name": "wrong", "asset_ids": [str(uuid4())]}
    )
    assert stranger.status_code == 422
    assert stranger.json()["code"] == "ASSET_NOT_IN_BATCH"


# --- membership editing -------------------------------------------------------


def _walk_to(client: TestClient, batch_id: str, state: str) -> None:
    """Take a batch to `state` through the routes a client would actually call.

    The progress write is a **PUT** rather than a POST, because batch deletion needed the
    `completed` leg to be real: the route is `@router.put`, so the POST answered
    405, nothing settled, `complete` refused, and every `completed` case in this
    module was quietly running against an `in_annotation` batch. It went
    unnoticed because the two assertions that used it — membership editing — are
    refused in both states, so the wrong state produced the right answer.
    """
    if state == "draft":
        return
    client.post(f"/batches/{batch_id}/approve")
    if state == "approved":
        return
    client.post(f"/batches/{batch_id}/start")
    if state == "in_annotation":
        return
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{job_id}/start")
    for asset_id in asset_ids(client, batch_id):
        client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": "skipped"})
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")


@pytest.fixture()
def spare(client: TestClient, tmp_path: Path, runner: InlineDispatcher, project: str) -> str:
    """An asset of the same project that no batch under test holds."""
    source = client.post(
        f"/projects/{project}/sources/images", files=[png_part(tmp_path, "spare.png", seed=99)]
    ).json()["id"]
    job = client.post(f"/sources/{source}/ingest-jobs").json()
    runner.wait()
    other = client.get(f"/ingest-jobs/{job['id']}").json()["batch_id"]
    return asset_ids(client, other)[0]


def test_a_membership_edit_reports_what_it_changed_and_never_deletes_the_asset(
    client: TestClient, ingested: str, project: str, spare: str
) -> None:
    """Idempotent, and it says so: a no-op is `changed: []`, not a refusal."""
    target = f"/batches/{ingested}/assets"
    held = asset_ids(client, ingested)

    for answer in (
        client.post(target, json={"asset_ids": [held[0]]}),
        client.request("DELETE", target, params={"id": [spare]}),
    ):
        assert answer.status_code == 200
        assert answer.json()["changed"] == []
        assert answer.json()["batch"]["asset_count"] == 3

    # Refused whole: nothing was written before the stranger was found.
    stranger = client.post(target, json={"asset_ids": [str(uuid4())]})
    assert stranger.status_code == 404
    assert stranger.json()["code"] == "ASSET_NOT_FOUND"
    assert client.post(target, json={"asset_ids": []}).status_code == 422
    assert client.request("DELETE", target).status_code == 422
    assert asset_ids(client, ingested) == held

    added = client.post(target, json={"asset_ids": [spare]})
    assert added.status_code == 200
    assert added.json()["changed"] == [spare]
    assert added.json()["batch"]["asset_count"] == 4
    assert spare in asset_ids(client, ingested)

    removed = client.request("DELETE", target, params={"id": held[:2]})
    assert removed.status_code == 200
    assert removed.json()["changed"] == held[:2]
    assert removed.json()["batch"]["asset_count"] == 2
    assert asset_ids(client, ingested) == [held[2], spare]
    listed = client.get(f"/projects/{project}/assets").json()["items"]
    assert set(held[:2]) <= {asset["id"] for asset in listed}


@pytest.mark.parametrize("state", ["draft", "approved", "in_annotation", "completed"])
def test_every_route_agrees_with_what_the_batch_declares(
    client: TestClient, ingested: str, spare: str, state: str
) -> None:
    """The contract, closed at the wire rather than only at the service.

    `tests/kernel/test_capabilities.py` proves each action declared ⇔ its service
    call succeeds, over the whole state square. It drives services, so it cannot see
    whether a *route* stands in front of one. This reads what the batch declares in
    each state and asserts the membership, correction and delete routes agree.
    """
    _walk_to(client, ingested, state)
    actions = client.get(f"/batches/{ingested}").json()["allowed_actions"]
    assert ("edit_membership" in actions) is (state == "draft")
    assert ("create_correction" in actions) is (state == "completed")
    assert ("delete" in actions) is (state != "completed")
    assert "rename" in actions

    added = client.post(f"/batches/{ingested}/assets", json={"asset_ids": [spare]})
    removed = client.request("DELETE", f"/batches/{ingested}/assets", params={"id": [spare]})
    if state == "draft":
        assert added.status_code == 200
        assert removed.status_code == 200
    else:
        for refused in (added, removed):
            assert refused.status_code == 409
            assert refused.json()["code"] == "BATCH_NOT_EDITABLE"
        # The refusal names the remedy the kernel offers instead.
        assert "skipped" in added.json()["message"]

    corrected = client.post(f"/batches/{ingested}/corrections", json={"name": "too soon"})
    if state == "completed":
        assert corrected.status_code == 201
    else:
        assert corrected.status_code == 409
        assert corrected.json()["code"] == "INVALID_TRANSITION"

    unconfirmed = client.delete(f"/batches/{ingested}")
    assert unconfirmed.status_code == 409
    assert client.get(f"/batches/{ingested}").json()["state"] == state
    confirmed = client.delete(f"/batches/{ingested}", params={"confirm": True})
    if state == "completed":
        # The state check runs before the confirmation one, so neither refusal names a
        # flag that would not work.
        assert unconfirmed.json()["code"] == "BATCH_IMMUTABLE"
        assert confirmed.status_code == 409
        assert confirmed.json()["code"] == "BATCH_IMMUTABLE"
        assert client.get(f"/batches/{ingested}").json()["state"] == "completed"
    else:
        assert unconfirmed.json()["code"] == "CONFIRMATION_REQUIRED"
        assert confirmed.status_code == 204
        assert client.get(f"/batches/{ingested}").status_code == 404


# --- delete -------------------------------------------------------------------


def test_deleting_a_batch_takes_its_images_and_labels(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    batch_id, job_id = open_job(client, runner, tmp_path)
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    images = asset_ids(client, batch_id)
    client.post(f"/jobs/{job_id}/annotations", json=[a_box(one) for one in images])
    keeper = client.post(
        f"/projects/{project_id}/batches", json={"name": "keeper", "asset_ids": images[:1]}
    ).json()["id"]

    preview = client.get(f"/batches/{batch_id}/deletion")
    assert preview.status_code == 200
    assert preview.json() == {"assets_deleted": 2, "assets_kept": 1, "annotations_deleted": 2}
    refused = client.delete(f"/batches/{batch_id}")
    assert "deletes 2 assets and 2 annotations, and keeps 1 asset" in refused.json()["message"]
    assert client.delete(f"/batches/{batch_id}", params={"confirm": True}).status_code == 204

    left = client.get(f"/projects/{project_id}/assets").json()
    assert [one["id"] for one in left["items"]] == images[:1]
    assert asset_ids(client, keeper) == images[:1]
    gone = client.get(f"/batches/{batch_id}/deletion")
    assert (gone.status_code, gone.json()["code"]) == (404, "BATCH_NOT_FOUND")


def test_deleting_a_batch_takes_nothing_out_of_the_trunk(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    """A second batch over assets already in the trunk, deleted while it is open, leaves
    the trunk and its labels exactly as they were: the dataset holds those assets."""
    project_id, promoted_batch = annotated_batch(client, runner, tmp_path)
    client.post(f"/batches/{promoted_batch}/promote")
    dataset_id = dataset_of(client, project_id)
    trunk = client.get(f"/datasets/{dataset_id}/assets").json()["total"]
    assert trunk == 3

    same_assets = asset_ids(client, promoted_batch)
    second: str = client.post(
        f"/projects/{project_id}/batches",
        json={"name": "over the same frames", "asset_ids": same_assets},
    ).json()["id"]
    client.post(f"/batches/{second}/approve")
    client.post(f"/batches/{second}/start")

    assert client.delete(f"/batches/{second}", params={"confirm": True}).status_code == 204

    assert client.get(f"/datasets/{dataset_id}/assets").json()["total"] == trunk
    # And the labels the first batch produced are still on the assets themselves.
    job_id = client.get(f"/batches/{promoted_batch}/jobs").json()["items"][0]["id"]
    kept = client.get(f"/jobs/{job_id}/assets/{same_assets[0]}/annotations")
    assert kept.json()["total"] == 1


def _model_box(asset_id: str, confidence: float | None) -> dict[str, object]:
    return a_box(asset_id, provenance="model", model_ref="stub@1", confidence=confidence)


def test_listed_assets_name_their_classes_and_the_ones_a_model_wrote(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    tag_class = {"name": "night", "geometries": ["classification_tag"]}
    batch_id, job_id = open_job(client, runner, tmp_path, images=3, classes=[SIGN, tag_class])
    mixed, human_only, bare = asset_ids(client, batch_id)

    def tag(asset_id: str, **overrides: object) -> dict[str, object]:
        body: dict[str, object] = {
            "asset_id": asset_id,
            "label_class": "night",
            "geometry": {"type": "classification_tag"},
            "provenance": "human",
        }
        return {**body, **overrides}

    client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            _model_box(mixed, None),
            a_box(mixed),
            tag(mixed, provenance="model", model_ref="stub@1", confidence=0.3),
            tag(human_only),
        ],
    )

    by_id = {one["id"]: one for one in client.get(f"/batches/{batch_id}/assets").json()["items"]}

    assert by_id[mixed]["annotation_count"] == 3
    assert by_id[mixed]["model_count"] == 2
    assert by_id[mixed]["unscored_model_count"] == 1
    assert by_id[mixed]["classes"] == ["night", "sign"]
    assert by_id[mixed]["model_classes"] == ["night", "sign"]
    assert by_id[mixed]["min_confidence"] == 0.3
    assert by_id[human_only]["model_count"] == 0
    assert by_id[human_only]["unscored_model_count"] == 0
    assert by_id[human_only]["classes"] == ["night"]
    assert by_id[human_only]["model_classes"] == []
    assert by_id[bare]["annotation_count"] == 0
    assert (by_id[bare]["model_count"], by_id[bare]["classes"], by_id[bare]["model_classes"]) == (
        0,
        [],
        [],
    )


def test_progress_filters_the_listing_and_its_total(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    batch_id, job_id = open_job(client, runner, tmp_path, images=3)
    a, b, c = asset_ids(client, batch_id)
    client.post(f"/jobs/{job_id}/annotations", json=[a_box(a)])
    client.put(f"/jobs/{job_id}/assets/{c}/progress", json={"progress": "skipped"})

    only = client.get(f"/batches/{batch_id}/assets", params={"progress": "annotated"}).json()
    assert (only["total"], [x["id"] for x in only["items"]]) == (1, [a])

    two = client.get(
        f"/batches/{batch_id}/assets", params={"progress": ["annotated", "skipped"]}
    ).json()
    assert (two["total"], [x["id"] for x in two["items"]]) == (2, [a, c])


def test_listed_assets_carry_a_model_minimum_the_listing_sorts_by(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    """Weakest first, unscored last."""
    batch_id, job_id = open_job(client, runner, tmp_path, images=4)
    a, b, c, d = asset_ids(client, batch_id)
    client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            _model_box(a, 0.9),
            _model_box(b, 0.8),
            _model_box(b, 0.2),
            a_box(c),
            _model_box(d, 0.2),
        ],
    )

    items = client.get(f"/batches/{batch_id}/assets", params={"sort": "confidence"}).json()["items"]

    assert [x["id"] for x in items] == [b, d, a, c]
    assert [(x["annotation_count"], x["min_confidence"]) for x in items] == [
        (2, 0.2),
        (1, 0.2),
        (1, 0.9),
        (1, None),
    ]
