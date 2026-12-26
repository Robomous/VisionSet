"""Datasets over HTTP: the one gate in, the counts, the paging, and the log.

Everything here goes through the real walk — ingest, approve, annotate, complete,
promote — because the trunk is defined by what came through that gate, and a
hand-planted membership row would prove nothing about it.

The removal assertions are the ones to keep honest. `DELETE` is a 204 whether or
not the asset was a member, and it destroys nothing: the asset, its labels and its
bytes all survive, which is why this is the one delete in the API with no gate.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Final
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client
from tests.server._flow import (
    a_box,
    annotated_batch,
    asset_ids,
    batch_from_ingest,
    dataset_of,
    open_job,
    project_with_schema,
)
from tests.server._jobs import InlineDispatcher

#: A clip's declared metadata, small so its frames are cheap.
CLIP: Final = {"width": 64, "height": 48, "fps": 30.0, "codec": "h264"}


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def finished(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> tuple[str, str]:
    """``(project_id, batch_id)`` for a completed batch whose assets are labeled."""
    return annotated_batch(client, runner, tmp_path)


# --- finding the dataset ------------------------------------------------------


def test_a_projects_one_dataset_starts_empty_and_is_addressable_on_its_own(
    client: TestClient,
) -> None:
    project_id = project_with_schema(client)

    response = client.get(f"/projects/{project_id}/dataset")

    assert response.status_code == 200
    body = response.json()
    assert body["project_id"] == project_id
    assert body["name"]
    dataset_id = body["id"]
    assert client.get(f"/datasets/{dataset_id}").json()["id"] == dataset_id
    empty = {"items": [], "total": 0}
    held = client.get(f"/datasets/{dataset_id}/assets")
    assert held.status_code == 200
    assert held.json() == empty
    assert client.get(f"/datasets/{dataset_id}/changes").json() == empty
    stats = client.get(f"/datasets/{dataset_id}/stats").json()
    assert (stats["asset_count"], stats["annotation_count"], stats["classes"]) == (0, 0, [])


def test_an_unknown_dataset_is_404_with_its_own_code(client: TestClient) -> None:
    """Every route that takes a dataset id refuses with the dataset's own code,
    the one that writes included."""
    unknown = f"/datasets/{uuid4()}"
    for method, path in (
        ("get", unknown),
        ("get", f"{unknown}/stats"),
        ("get", f"{unknown}/changes"),
        ("get", f"{unknown}/assets/{uuid4()}/annotations"),
        ("delete", f"{unknown}/assets/{uuid4()}"),
    ):
        response = getattr(client, method)(path)
        assert response.status_code == 404, path
        assert response.json()["code"] == "DATASET_NOT_FOUND"
    for path, code in (
        (f"/projects/{uuid4()}/dataset", "PROJECT_NOT_FOUND"),
        ("/datasets/not-a-uuid", "VALIDATION_ERROR"),
    ):
        response = client.get(path)
        assert response.json()["code"] == code
        assert response.status_code == (404 if code == "PROJECT_NOT_FOUND" else 422)


# --- the one gate in ----------------------------------------------------------


def test_a_completed_batch_promotes_its_labeled_assets_once(
    client: TestClient, finished: tuple[str, str]
) -> None:
    """Idempotent, and the empty answer is how a caller sees that nothing happened."""
    project_id, batch_id = finished
    dataset_id = dataset_of(client, project_id)
    # Out is what the caller asked for, and it is: a 404 would make a retry look failed.
    assert client.delete(f"/datasets/{dataset_id}/assets/{uuid4()}").status_code == 204
    assert client.get(f"/datasets/{dataset_id}/changes").json()["total"] == 0

    response = client.post(f"/batches/{batch_id}/promote")
    assert response.status_code == 200
    assert response.json()["total"] == 3
    assert client.get(f"/datasets/{dataset_id}/assets").json()["total"] == 3

    again = client.post(f"/batches/{batch_id}/promote")
    assert again.status_code == 200
    assert again.json() == {"items": [], "total": 0}
    assert client.get(f"/datasets/{dataset_id}/assets").json()["total"] == 3
    (entry,) = client.get(f"/datasets/{dataset_id}/changes").json()["items"]
    assert entry["operation"] == "promote"
    assert entry["actor"] == "rest"
    assert entry["subject_ids"][0] == batch_id
    assert len(entry["subject_ids"]) == 4
    assert entry["occurred_at"]


def test_promoting_a_batch_that_is_unknown_or_not_complete_is_refused(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    batch_id, _ = open_job(client, runner, tmp_path)

    response = client.post(f"/batches/{batch_id}/promote")
    unknown = client.post(f"/batches/{uuid4()}/promote")

    assert response.status_code == 409
    assert response.json()["code"] == "BATCH_NOT_COMPLETE"
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "BATCH_NOT_FOUND"


def test_a_skipped_asset_stays_out_of_the_trunk(
    client: TestClient, tmp_path: Path, runner: InlineDispatcher
) -> None:
    """Skipping is a decision on the record, not a membership edit."""
    batch_id, job_id = open_job(client, runner, tmp_path)
    ids = asset_ids(client, batch_id)
    client.post(f"/jobs/{job_id}/annotations", json=[a_box(ids[0]), a_box(ids[1])])
    client.put(f"/jobs/{job_id}/assets/{ids[2]}/progress", json={"progress": "skipped"})
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")

    promoted = client.post(f"/batches/{batch_id}/promote").json()

    assert promoted["total"] == 2
    assert ids[2] not in {asset["id"] for asset in promoted["items"]}


# --- what the trunk holds -----------------------------------------------------


def test_the_trunk_listing_pages_and_total_stays_the_whole_collection(
    client: TestClient, finished: tuple[str, str]
) -> None:
    """`total` is the size of the trunk, never of the page — a client pages until
    it has seen `total` items, not until `total` moves."""
    target = f"/datasets/{promoted(client, finished)}/assets"
    items = client.get(target).json()["items"]
    assert len(items) == 3
    assert all(len(asset["content_hash"]) == 64 for asset in items)
    assert all(asset["thumbnail_hash"] is not None for asset in items)
    assert {"id", "content_hash", "thumbnail_hash", "ingested_at"} <= set(items[0])
    assert [(asset["annotation_count"], asset["label_classes"]) for asset in items] == [
        (1, ["sign"])
    ] * 3

    walked = []
    for offset in (0, 2):
        page = client.get(target, params={"limit": 2, "offset": offset}).json()
        assert page["total"] == 3
        walked.append([asset["id"] for asset in page["items"]])
    assert [len(page) for page in walked] == [2, 1]
    assert sum(walked, []) == [asset["id"] for asset in items]

    past = client.get(target, params={"offset": 99})
    assert past.status_code == 200
    assert past.json() == {"items": [], "total": 3}
    assert client.get(target, params={"limit": 0}).status_code == 422


# --- the counts ---------------------------------------------------------------


def test_stats_count_assets_labels_and_only_the_classes_in_use(
    client: TestClient, finished: tuple[str, str]
) -> None:
    """`lane` exists in the schema throughout; which classes exist is the schema's answer."""
    dataset_id = promoted(client, finished)

    body = client.get(f"/datasets/{dataset_id}/stats").json()

    assert body["dataset_id"] == dataset_id
    assert body["asset_count"] == 3
    assert body["annotated_asset_count"] == 3
    assert body["annotation_count"] == 3
    assert body["classes"] == [{"label_class": "sign", "annotations": 3, "assets": 3}]


def test_stats_count_the_neighbours_of_a_sequence_and_the_labelled_groups(
    client: TestClient, tmp_path: Path
) -> None:
    project_id = project_with_schema(client)
    for label, seeds in (("scene-1", (1, 2, 3)), (None, (4,))):
        started = client.post(
            f"/projects/{project_id}/video-imports",
            json={
                "display_name": "drive.mp4",
                "metadata": {**CLIP, "duration_seconds": float(len(seeds))},
                "extraction_fps": 1.0,
                "group_label": label,
            },
        )
        assert started.status_code == 201, started.text
        import_id = started.json()["id"]
        frames = [
            {
                "ordinal": ordinal,
                "requested_timestamp": float(ordinal),
                "width": CLIP["width"],
                "height": CLIP["height"],
            }
            for ordinal in range(len(seeds))
        ]
        size = (CLIP["width"], CLIP["height"])
        sent = client.post(
            f"/video-imports/{import_id}/frames",
            files=[
                (
                    "files",
                    (
                        f"{seed}.jpg",
                        write_image(tmp_path / f"{seed}.jpg", size=size, seed=seed).read_bytes(),
                        "image/jpeg",
                    ),
                )
                for seed in seeds
            ],
            data={"descriptors": json.dumps(frames)},
        )
        assert sent.status_code == 200, sent.text
        batch_id = client.post(f"/video-imports/{import_id}/commit").json()["id"]
        client.post(f"/batches/{batch_id}/approve")
        client.post(f"/batches/{batch_id}/start")
        job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
        client.post(f"/jobs/{job_id}/start")
        for asset_id in asset_ids(client, batch_id):
            client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": "annotated"})
        client.post(f"/jobs/{job_id}/complete")
        client.post(f"/batches/{batch_id}/complete")
        assert client.post(f"/batches/{batch_id}/promote").status_code == 200

    body = client.get(f"/datasets/{dataset_of(client, project_id)}/stats").json()

    assert body["asset_count"] == 4
    assert body["sequenced_asset_count"] == 3
    assert body["group_labelled_asset_count"] == 3


def test_a_member_without_labels_counts_zero_of_no_class(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    batch_id, job_id = open_job(client, runner, tmp_path)
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    for asset_id in asset_ids(client, batch_id):
        client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": "annotated"})
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")
    client.post(f"/batches/{batch_id}/promote")
    dataset_id = dataset_of(client, project_id)

    items = client.get(f"/datasets/{dataset_id}/assets").json()["items"]

    assert items and all(
        (asset["annotation_count"], asset["label_classes"]) == (0, []) for asset in items
    )


# --- one member's labels ------------------------------------------------------


def test_a_members_annotations_are_readable_until_it_leaves_the_dataset(
    client: TestClient, finished: tuple[str, str]
) -> None:
    """Without naming a job: the trunk member carries no `job_id`, and a label outlives
    the work that produced it. A removed member is still an asset of the project."""
    dataset_id = promoted(client, finished)
    asset_id = client.get(f"/datasets/{dataset_id}/assets").json()["items"][0]["id"]

    response = client.get(f"/datasets/{dataset_id}/assets/{asset_id}/annotations")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    (annotation,) = body["items"]
    assert annotation["asset_id"] == asset_id
    assert annotation["label_class"] == "sign"
    assert annotation["geometry"]["type"] == "bbox"
    assert annotation["provenance"] == "human"

    client.delete(f"/datasets/{dataset_id}/assets/{asset_id}")
    gone = client.get(f"/datasets/{dataset_id}/assets/{asset_id}/annotations")
    assert gone.status_code == 404
    assert gone.json()["code"] == "ASSET_NOT_IN_DATASET"


# --- curating -----------------------------------------------------------------


def test_removing_an_asset_takes_only_its_membership_until_it_is_promoted_again(
    client: TestClient, finished: tuple[str, str]
) -> None:
    """Curation, which is why there is no `confirm` gate: the bytes and labels stay, and
    the trunk keeps no memory of removals, so the batch is still the source of truth."""
    project_id, batch_id = finished
    dataset_id = promoted(client, finished)
    removed = client.get(f"/datasets/{dataset_id}/assets").json()["items"][0]["id"]

    response = client.delete(f"/datasets/{dataset_id}/assets/{removed}")

    assert response.status_code == 204
    assert response.content == b""
    remaining = client.get(f"/datasets/{dataset_id}/assets").json()
    assert remaining["total"] == 2
    assert removed not in {asset["id"] for asset in remaining["items"]}
    entries = client.get(f"/datasets/{dataset_id}/changes").json()["items"]
    assert [(e["operation"], e["actor"]) for e in entries] == [
        ("promote", "rest"),
        ("remove_asset", "rest"),
    ]
    assert entries[1]["subject_ids"] == [removed]
    assert client.get(f"/projects/{project_id}/assets/{removed}").status_code == 200
    assert client.get(f"/projects/{project_id}/assets/{removed}/content").status_code == 200

    client.post(f"/batches/{batch_id}/promote")
    assert removed in {
        asset["id"] for asset in client.get(f"/datasets/{dataset_id}/assets").json()["items"]
    }


# --- the log ------------------------------------------------------------------


# --- narrowing the trunk listing ---------------------------------------------


def promoted(client: TestClient, finished: tuple[str, str]) -> str:
    project_id, batch_id = finished
    client.post(f"/batches/{batch_id}/promote")
    return dataset_of(client, project_id)


def test_filters_narrow_the_listing_and_its_total_and_compose_with_paging(
    client: TestClient, finished: tuple[str, str]
) -> None:
    target = f"/datasets/{promoted(client, finished)}/assets"

    named = client.get(target, params={"q": "1.PNG"}).json()
    assert (named["total"], len(named["items"])) == (1, 1)
    any_of = client.get(target, params=[("label_class", "nope"), ("label_class", "sign")]).json()
    assert any_of["total"] == 3
    paged = client.get(target, params={"label_class": "sign", "limit": 2, "offset": 2}).json()
    assert (paged["total"], len(paged["items"])) == (3, 1)
    for params in ({"q": "no-such-file"}, {"label_class": "nope"}):
        missed = client.get(target, params=params)
        assert missed.status_code == 200
        assert missed.json() == {"items": [], "total": 0}


def test_members_carry_class_counts_promotion_and_release_tags(
    client: TestClient, finished: tuple[str, str]
) -> None:
    dataset_id = promoted(client, finished)
    target = f"/datasets/{dataset_id}/assets"
    before = client.get(target).json()["items"]
    release = client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v1"}).json()["id"]
    client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v2"})
    log = client.get(f"/datasets/{dataset_id}/changes").json()["items"]
    (entry,) = [one for one in log if one["operation"] == "promote"]

    after = client.get(target).json()["items"]

    assert [one["release_tags"] for one in before] == [[], [], []]
    assert [one["release_tags"] for one in after] == [["v1", "v2"]] * 3
    assert {one["promoted_by_batch_id"] for one in after} == {entry["subject_ids"][0]}
    assert {one["promoted_at"] for one in after} == {entry["occurred_at"]}
    assert [one["class_counts"] for one in after] == [
        [{"label_class": "sign", "annotations": 1}]
    ] * 3
    assert client.get(target, params={"release_id": release}).json()["total"] == 3
    unknown = client.get(target, params={"release_id": str(uuid4())})
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "RELEASE_NOT_FOUND"


def test_another_datasets_release_is_a_404(
    client: TestClient, finished: tuple[str, str], runner: InlineDispatcher, tmp_path: Path
) -> None:
    dataset_id = promoted(client, finished)
    other_project = project_with_schema(client, "other")
    other_batch = batch_from_ingest(client, runner, tmp_path / "other", other_project)
    client.post(f"/batches/{other_batch}/approve")
    client.post(f"/batches/{other_batch}/start")
    other_job = client.get(f"/batches/{other_batch}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{other_job}/start")
    client.post(
        f"/jobs/{other_job}/annotations",
        json=[a_box(asset_id) for asset_id in asset_ids(client, other_batch)],
    )
    client.post(f"/jobs/{other_job}/complete")
    client.post(f"/batches/{other_batch}/complete")
    client.post(f"/batches/{other_batch}/promote")
    other_release = client.post(
        f"/datasets/{dataset_of(client, other_project)}/releases", json={"tag": "v1"}
    ).json()["id"]

    response = client.get(f"/datasets/{dataset_id}/assets", params={"release_id": other_release})

    assert response.status_code == 404
