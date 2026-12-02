"""2D annotation conformance over HTTP: the same invariants the SDK suite holds, same codes.

`tests/kernel/test_annotation_conformance.py` drives the payloads in
`tests/fixtures/annotation_conformance.py` through the services; this drives them through the
routes and asserts the identical published code, so a surface that enforced a rule the SDK did
not (or the other way round) fails one half of the pair.
"""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.annotation_conformance import (
    CLASSES,
    REFUSALS,
    SHAPES,
    SPATIAL,
    moved,
    payload,
    shape,
)
from tests.formats.test_report_agreement import COUNTERS
from tests.server._api import api_client
from tests.server._flow import asset_ids, dataset_of, open_job
from tests.server._jobs import InlineDispatcher
from tests.server.test_releases import exported

from visionset.kernel.domain import Annotation, BboxGeometry, ObbGeometry, obb_corners
from visionset.kernel.services import AnnotationService, WorkspaceService

_CLASS_OF_TYPE = {document["type"]: name for name, document in SHAPES.items()}


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def working(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> tuple[str, str]:
    return open_job(client, runner, tmp_path, images=3, classes=CLASSES)


@pytest.fixture()
def assets(client: TestClient, working: tuple[str, str]) -> list[str]:
    return asset_ids(client, working[0])


def _stored(client: TestClient, job_id: str, asset_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(
        f"/jobs/{job_id}/assets/{asset_id}/annotations"
    ).json()["items"]
    return items


def _progress(client: TestClient, job_id: str) -> dict[str, int]:
    counts: dict[str, int] = client.get(f"/jobs/{job_id}/progress").json()
    return counts


def _post(client: TestClient, job_id: str, body: list[dict[str, Any]]) -> Any:
    return client.post(f"/jobs/{job_id}/annotations", json=body)


def _base_class(label_class: str, overrides: dict[str, Any]) -> str:
    return label_class if label_class in SHAPES else _CLASS_OF_TYPE[overrides["geometry"]["type"]]


def _document(label_class: str, overrides: dict[str, Any]) -> dict[str, Any]:
    return {
        "label_class": label_class,
        "geometry": shape(_base_class(label_class, overrides)),
        "attributes": {"tier": "a"},
        **overrides,
    }


def _update(stored: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {
        "id": stored["id"],
        "label_class": stored["label_class"],
        "geometry": stored["geometry"],
        "attributes": stored["attributes"],
        "provenance": stored["provenance"],
        **changes,
    }


def _close_corners(values: list[str]) -> None:
    """The exported rotated box is the schema box's four corners, normalized by the frame."""
    expected = sorted(
        (x / 32, y / 24) for x, y in obb_corners(ObbGeometry.model_validate(shape("plate")))
    )
    got = sorted((float(x), float(y)) for x, y in zip(values[::2], values[1::2], strict=True))
    for (gx, gy), (ex, ey) in zip(got, expected, strict=True):
        assert gx == pytest.approx(ex, abs=1e-5)
        assert gy == pytest.approx(ey, abs=1e-5)


def _close(left: object, right: object) -> None:
    if isinstance(left, dict) and isinstance(right, dict):
        assert left.keys() == right.keys()
        for key in left:
            _close(left[key], right[key])
    elif isinstance(left, list) and isinstance(right, list):
        assert len(left) == len(right)
        for one, other in zip(left, right, strict=True):
            _close(one, other)
    elif isinstance(left, float) or isinstance(right, float):
        assert left == pytest.approx(right, abs=1e-6)
    else:
        assert left == right


# --- the schema is the contract, whichever surface writes ---


@pytest.mark.parametrize(
    ("label_class", "overrides", "code"),
    [pytest.param(*case[1:], id=case[0]) for case in REFUSALS],
)
def test_an_invalid_annotation_is_a_422_with_the_sdks_code_and_nothing_is_stored(
    client: TestClient,
    working: tuple[str, str],
    assets: list[str],
    label_class: str,
    overrides: dict[str, Any],
    code: str,
) -> None:
    _, job_id = working
    document = _document(label_class, overrides)

    response = _post(client, job_id, [{"asset_id": assets[0], **document, "provenance": "human"}])

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code
    assert _stored(client, job_id, assets[0]) == []
    assert _progress(client, job_id)["annotated"] == 0


@pytest.mark.parametrize(
    ("label_class", "overrides", "code"),
    [pytest.param(*case[1:], id=case[0]) for case in REFUSALS],
)
def test_an_edit_into_an_invalid_annotation_is_a_422_and_the_stored_one_is_unchanged(
    client: TestClient,
    working: tuple[str, str],
    assets: list[str],
    label_class: str,
    overrides: dict[str, Any],
    code: str,
) -> None:
    _, job_id = working
    base = _base_class(label_class, overrides)
    (written,) = _post(client, job_id, [payload(assets[0], base)]).json()["items"]
    document = _document(label_class, overrides)

    response = client.patch(f"/jobs/{job_id}/annotations", json=[_update(written, **document)])

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code
    assert _stored(client, job_id, assets[0]) == [written]


def test_a_bulk_write_with_one_bad_label_stores_none_of_them(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    bad = payload(assets[1], "lane", geometry=shape("sign"))

    response = _post(client, job_id, [payload(assets[0], "sign"), bad])

    assert response.status_code == 422
    assert response.json()["code"] == "DISALLOWED_GEOMETRY"
    assert _stored(client, job_id, assets[0]) == []
    assert _stored(client, job_id, assets[1]) == []
    assert _progress(client, job_id)["annotated"] == 0


def test_a_bulk_edit_with_one_bad_label_changes_none_of_them(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    first, second = _post(
        client, job_id, [payload(assets[0], "sign"), payload(assets[1], "sign")]
    ).json()["items"]

    response = client.patch(
        f"/jobs/{job_id}/annotations",
        json=[_update(first, attributes={"tier": "b"}), _update(second, attributes={})],
    )

    assert response.status_code == 422
    assert response.json()["code"] == "MISSING_REQUIRED_ATTRIBUTE"
    assert _stored(client, job_id, assets[0]) == [first]
    assert _stored(client, job_id, assets[1]) == [second]


def test_a_bulk_delete_naming_an_unknown_id_removes_nothing(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    (written,) = _post(client, job_id, [payload(assets[0], "sign")]).json()["items"]

    response = client.delete(
        f"/jobs/{job_id}/annotations",
        params={"id": [written["id"], "00000000-0000-4000-8000-000000000000"]},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "ANNOTATION_NOT_FOUND"
    assert _stored(client, job_id, assets[0]) == [written]


def test_a_shape_straddling_the_frame_edge_is_stored(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    edge = payload(assets[0], "sign", geometry=moved(shape("sign"), 28.0, 0.0))

    assert _post(client, job_id, [edge]).status_code == 201


# --- empty is a judgement, unreviewed is not ---


def _finish(client: TestClient, batch_id: str, job_id: str) -> None:
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200
    assert client.post(f"/batches/{batch_id}/complete").status_code == 200


def _mark(client: TestClient, job_id: str, asset_id: str, progress: str) -> Any:
    return client.put(f"/jobs/{job_id}/assets/{asset_id}/progress", json={"progress": progress})


def _publish(client: TestClient, dataset_id: str, tag: str) -> dict[str, Any]:
    response = client.post(f"/datasets/{dataset_id}/releases", json={"tag": tag})
    assert response.status_code == 201, response.text
    release: dict[str, Any] = response.json()
    return release


def _trunk(client: TestClient, dataset_id: str) -> set[str]:
    page = client.get(f"/datasets/{dataset_id}/assets").json()
    return {asset["id"] for asset in page["items"]}


def _archive(content: bytes) -> dict[str, bytes]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        return {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
            if not entry.is_dir()
        }


def test_an_asset_reviewed_as_empty_is_promoted_and_exported_but_a_skipped_one_is_not(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    labeled, empty, skipped = assets
    _post(client, job_id, [payload(labeled, "sign")])
    assert _mark(client, job_id, empty, "annotated").status_code == 200
    assert _mark(client, job_id, skipped, "skipped").status_code == 200
    _finish(client, batch_id, job_id)

    promoted = client.post(f"/batches/{batch_id}/promote").json()

    assert {asset["id"] for asset in promoted["items"]} == {labeled, empty}
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    release = _publish(client, dataset_of(client, project_id), "v1")
    assert release["asset_count"] == 2
    assert release["annotation_count"] == 1
    files = _archive(
        exported(client, release["id"], format="ultralytics", allow_lossy=True).content
    )
    labels = sorted(
        content.decode() for name, content in files.items() if name.startswith("labels/")
    )
    assert len(labels) == 2
    assert labels[0] == ""
    assert labels[1].startswith("1 ")


def test_a_pre_labeled_or_unreviewed_asset_blocks_completion_and_promotion(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    _post(client, job_id, [payload(assets[0], "sign")])

    refused = client.post(f"/jobs/{job_id}/complete")

    assert refused.status_code == 409
    assert refused.json()["code"] == "JOB_NOT_COMPLETE"
    blocked = client.post(f"/batches/{batch_id}/promote")
    assert blocked.status_code == 409
    assert blocked.json()["code"] == "BATCH_NOT_COMPLETE"


def test_pre_labeled_is_not_a_state_a_person_can_assign(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working

    refused = _mark(client, job_id, assets[0], "pre_labeled")

    assert refused.status_code == 409
    assert refused.json()["code"] == "INVALID_TRANSITION"


def _pre_label(root: Path, job_id: str, asset_ids: list[str]) -> dict[str, str]:
    workspace = WorkspaceService.open(root)
    try:
        written = AnnotationService(workspace).enter_unreviewed(
            UUID(job_id),
            [
                Annotation(
                    asset_id=UUID(asset_id),
                    label_class="sign",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
                    attributes={"tier": "a"},
                    provenance="model",
                    model_ref="detector@1",
                    confidence=0.9,
                )
                for asset_id in asset_ids
            ],
        )
    finally:
        workspace.close()
    return {str(item.asset_id): str(item.id) for item in written}


def test_a_rejected_pre_label_is_gone_from_the_release_and_unreviewed_is_not_reviewed_empty(
    client: TestClient, tmp_path: Path, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    kept, rejected, undecided = assets
    guesses = _pre_label(tmp_path / "ws", job_id, assets)
    assert _progress(client, job_id)["pre_labeled"] == 3
    (guess,) = _stored(client, job_id, kept)
    assert (
        client.patch(
            f"/jobs/{job_id}/annotations",
            json=[
                _update(
                    guess,
                    attributes={"tier": "b"},
                    model_ref=guess["model_ref"],
                    confidence=guess["confidence"],
                )
            ],
        ).status_code
        == 200
    )

    rejection = client.delete(f"/jobs/{job_id}/annotations", params={"id": guesses[rejected]})

    assert rejection.status_code == 204
    assert _stored(client, job_id, rejected) == []
    counts = _progress(client, job_id)
    assert (counts["annotated"], counts["unannotated"], counts["pre_labeled"]) == (1, 1, 1)
    assert client.post(f"/jobs/{job_id}/complete").json()["code"] == "JOB_NOT_COMPLETE"

    assert _mark(client, job_id, rejected, "annotated").status_code == 200
    assert _mark(client, job_id, undecided, "skipped").status_code == 200
    _finish(client, batch_id, job_id)
    client.post(f"/batches/{batch_id}/promote")

    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    release = _publish(client, dataset_of(client, project_id), "v1")
    assert (release["asset_count"], release["annotation_count"]) == (2, 1)
    files = _archive(
        exported(client, release["id"], format="ultralytics", allow_lossy=True).content
    )
    labels = sorted(
        content.decode() for name, content in files.items() if name.startswith("labels/")
    )
    assert len(labels) == 2
    assert labels[0] == ""
    assert labels[1].startswith("1 ")


def test_two_open_batches_over_one_asset_keep_their_own_progress(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    labeled, skipped, _ = assets
    beside = client.post(
        f"/projects/{project_id}/batches", json={"name": "beside", "asset_ids": [labeled, skipped]}
    ).json()["id"]
    assert client.post(f"/batches/{beside}/approve").status_code == 200
    assert client.post(f"/batches/{beside}/start").status_code == 200
    beside_job = client.get(f"/batches/{beside}/jobs").json()["items"][0]["id"]
    assert client.post(f"/jobs/{beside_job}/start").status_code == 200

    _post(client, job_id, [payload(labeled, "sign")])
    _mark(client, job_id, skipped, "skipped")

    mine = _progress(client, job_id)
    assert (mine["annotated"], mine["skipped"]) == (1, 1)
    theirs = _progress(client, beside_job)
    assert (theirs["unannotated"], theirs["annotated"], theirs["skipped"]) == (2, 0, 0)

    _mark(client, job_id, assets[2], "skipped")
    _finish(client, batch_id, job_id)

    assert client.get(f"/batches/{beside}").json()["state"] == "in_annotation"
    assert _progress(client, beside_job)["unannotated"] == 2
    assert client.post(f"/jobs/{beside_job}/complete").json()["code"] == "JOB_NOT_COMPLETE"


# --- review states ---


def _writes(client: TestClient, job_id: str, asset_id: str, stored: dict[str, Any]) -> list[Any]:
    return [
        _post(client, job_id, [payload(asset_id, "sign")]),
        client.patch(
            f"/jobs/{job_id}/annotations", json=[_update(stored, attributes={"tier": "b"})]
        ),
        client.delete(f"/jobs/{job_id}/annotations", params={"id": stored["id"]}),
    ]


def test_returning_a_reviewed_asset_keeps_its_labels_and_makes_it_writable_again(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    (stored,) = _post(client, job_id, [payload(assets[0], "sign")]).json()["items"]
    assert _mark(client, job_id, assets[0], "review_pending").status_code == 200

    for response in _writes(client, job_id, assets[0], stored):
        assert response.status_code == 409
        assert response.json()["code"] == "ASSET_NOT_WRITABLE"
    assert _stored(client, job_id, assets[0]) == [stored]

    assert _mark(client, job_id, assets[0], "annotated").json()["progress"] == "annotated"
    assert _stored(client, job_id, assets[0]) == [stored]
    (second,) = _post(client, job_id, [payload(assets[0], "lane")]).json()["items"]
    assert len(_stored(client, job_id, assets[0])) == 2
    deleted = client.delete(f"/jobs/{job_id}/annotations", params={"id": second["id"]})
    assert deleted.status_code == 204


def test_an_asset_awaiting_review_blocks_the_job_until_it_is_accepted(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    for asset in assets:
        _post(client, job_id, [payload(asset, "sign")])
    _mark(client, job_id, assets[0], "review_pending")

    refused = client.post(f"/jobs/{job_id}/complete")
    assert refused.status_code == 409
    assert refused.json()["code"] == "JOB_NOT_COMPLETE"

    assert _mark(client, job_id, assets[0], "accepted").status_code == 200
    _finish(client, batch_id, job_id)
    assert len(client.post(f"/batches/{batch_id}/promote").json()["items"]) == 3


def test_an_accepted_asset_is_read_only_and_cannot_be_reopened(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    (stored,) = _post(client, job_id, [payload(assets[0], "sign")]).json()["items"]
    _mark(client, job_id, assets[0], "review_pending")
    _mark(client, job_id, assets[0], "accepted")

    for response in _writes(client, job_id, assets[0], stored):
        assert response.status_code == 409
        assert response.json()["code"] == "ASSET_NOT_WRITABLE"
    for back in ("annotated", "review_pending", "unannotated", "skipped"):
        refused = _mark(client, job_id, assets[0], back)
        assert refused.status_code == 409
        assert refused.json()["code"] == "INVALID_TRANSITION"
    assert _stored(client, job_id, assets[0]) == [stored]


def test_a_skipped_asset_is_read_only_until_it_is_restored(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    (stored,) = _post(client, job_id, [payload(assets[0], "sign")]).json()["items"]
    _mark(client, job_id, assets[0], "skipped")

    for response in _writes(client, job_id, assets[0], stored):
        assert response.status_code == 409
        assert response.json()["code"] == "ASSET_NOT_WRITABLE"

    _mark(client, job_id, assets[0], "unannotated")
    deleted = client.delete(f"/jobs/{job_id}/annotations", params={"id": stored["id"]})
    assert deleted.status_code == 204


def test_a_completed_batch_refuses_every_write_and_cannot_be_deleted_even_with_confirm(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    (stored,) = _post(client, job_id, [payload(assets[0], "sign")]).json()["items"]
    for other in assets[1:]:
        _mark(client, job_id, other, "annotated")
    _finish(client, batch_id, job_id)

    for response in _writes(client, job_id, assets[0], stored):
        assert response.status_code == 409
        assert response.json()["code"] in {"BATCH_NOT_IN_ANNOTATION", "JOB_FINISHED"}
    refused = _mark(client, job_id, assets[0], "skipped")
    assert refused.status_code == 409
    assert refused.json()["code"] == "BATCH_NOT_IN_ANNOTATION"
    for params in ({}, {"confirm": True}):
        deleted = client.delete(f"/batches/{batch_id}", params=params)
        assert deleted.status_code == 409
        assert deleted.json()["code"] == "BATCH_IMMUTABLE"
    assert _stored(client, job_id, assets[0]) == [stored]
    assert client.get(f"/batches/{batch_id}").json()["state"] == "completed"


def test_a_finished_job_in_an_open_batch_refuses_writes_with_its_own_code(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    for asset in assets:
        _post(client, job_id, [payload(asset, "sign")])
    assert client.post(f"/jobs/{job_id}/complete").status_code == 200

    response = _post(client, job_id, [payload(assets[0], "lane")])

    assert response.status_code == 409
    assert response.json()["code"] == "JOB_FINISHED"


# --- mixed geometries on one asset ---


def _mixed(client: TestClient, job_id: str, asset_id: str) -> dict[str, dict[str, Any]]:
    response = _post(client, job_id, [payload(asset_id, name) for name in SHAPES])
    assert response.status_code == 201, response.text
    return {item["label_class"]: item for item in response.json()["items"]}


def test_every_2d_geometry_on_one_asset_reads_back_as_it_was_written(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    written = _mixed(client, job_id, assets[0])

    read = {item["label_class"]: item for item in _stored(client, job_id, assets[0])}

    assert read == written
    assert read.keys() == set(SHAPES)
    for name in SHAPES:
        _close(read[name]["geometry"], shape(name))


def test_every_2d_geometry_survives_an_edit_and_a_delete_beside_the_others(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    _, job_id = working
    written = _mixed(client, job_id, assets[0])
    shifted = [
        _update(written[name], geometry=moved(shape(name), 1.0, 1.0))
        for name in SPATIAL
        if name != "road"
    ]

    assert client.patch(f"/jobs/{job_id}/annotations", json=shifted).status_code == 200

    after = {item["label_class"]: item for item in _stored(client, job_id, assets[0])}
    for name in SPATIAL:
        if name != "road":
            _close(after[name]["geometry"], moved(shape(name), 1.0, 1.0))
    assert after["tag"] == written["tag"]
    assert after["road"] == written["road"]
    gone = [written[name]["id"] for name in ("sign", "plate", "lane", "road", "face")]
    assert client.delete(f"/jobs/{job_id}/annotations", params={"id": gone}).status_code == 204
    assert {item["label_class"] for item in _stored(client, job_id, assets[0])} == {
        "tag",
        "centerline",
    }


def test_a_mixed_asset_exports_each_geometry_with_its_coordinates(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    _mixed(client, job_id, assets[0])
    for other in assets[1:]:
        _mark(client, job_id, other, "skipped")
    _finish(client, batch_id, job_id)
    client.post(f"/batches/{batch_id}/promote")
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    release = _publish(client, dataset_of(client, project_id), "v1")

    files = _archive(exported(client, release["id"], format="coco", allow_lossy=True).content)

    document = json.loads(files["annotations/instances_train.json"])
    names = {category["id"]: category["name"] for category in document["categories"]}
    rows = {names[row["category_id"]]: row for row in document["annotations"]}
    assert set(rows) == {"sign", "lane", "road", "face"}
    sign = shape("sign")
    _close(rows["sign"]["bbox"], [sign["x"], sign["y"], sign["width"], sign["height"]])
    _close(rows["lane"]["segmentation"], [sum(shape("lane")["points"], [])])
    assert rows["road"]["segmentation"]["size"] == [24, 32]
    _close(rows["face"]["keypoints"][:2], shape("face")["points"][0])
    obb = _archive(exported(client, release["id"], format="yolo-obb", allow_lossy=True).content)
    (row,) = [
        line.split()
        for name, content in obb.items()
        if name.startswith("labels/")
        for line in content.decode().splitlines()
    ]
    assert len(row) == 9
    _close_corners(row[1:])


# --- an older release is never changed by what comes after it ---


def test_publishing_after_a_correction_and_a_new_schema_version_leaves_the_older_release_intact(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    _post(client, job_id, [payload(assets[0], "sign")])
    for other in assets[1:]:
        _mark(client, job_id, other, "skipped")
    _finish(client, batch_id, job_id)
    client.post(f"/batches/{batch_id}/promote")
    dataset_id = dataset_of(client, project_id)
    first = _publish(client, dataset_id, "v1")
    manifest_before = client.get(f"/releases/{first['id']}/manifest").content
    export_before = _archive(exported(client, first["id"], format="coco", allow_lossy=True).content)

    extra = {"name": "extra", "geometries": ["bbox"]}
    assert (
        client.post(
            f"/projects/{project_id}/schema/versions", json={"classes": [*CLASSES, extra]}
        ).status_code
        == 201
    )
    correction = client.post(
        f"/batches/{batch_id}/corrections", json={"name": "fix", "asset_ids": [assets[0]]}
    ).json()["id"]
    client.post(f"/batches/{correction}/approve")
    client.post(f"/batches/{correction}/start")
    fix_job = client.get(f"/batches/{correction}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{fix_job}/start")
    (current,) = _stored(client, fix_job, assets[0])
    assert (
        client.patch(
            f"/jobs/{fix_job}/annotations", json=[_update(current, attributes={"tier": "b"})]
        ).status_code
        == 200
    )
    _post(client, fix_job, [payload(assets[0], "lane")])
    _finish(client, correction, fix_job)
    client.post(f"/batches/{correction}/promote")
    second = _publish(client, dataset_id, "v2")

    assert second["manifest_hash"] != first["manifest_hash"]
    assert (second["schema_version"], second["annotation_count"]) == (2, 2)
    reread = client.get(f"/releases/{first['id']}").json()
    assert reread["manifest_hash"] == first["manifest_hash"]
    assert (reread["schema_version"], reread["annotation_count"]) == (1, 1)
    assert client.get(f"/releases/{first['id']}/manifest").content == manifest_before
    verdict = client.get(f"/releases/{first['id']}/verify").json()
    assert verdict["ok"] is True
    assert verdict["manifest_intact"] is True
    export_after = _archive(exported(client, first["id"], format="coco", allow_lossy=True).content)
    assert export_after == export_before


def _unpacked(files: dict[str, bytes], root: Path) -> Path:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


@pytest.mark.parametrize(("label_class", "format_name"), [("plate", "yolo-obb"), ("face", "coco")])
def test_a_label_deleted_in_a_correction_leaves_the_next_release_and_not_the_earlier_one(
    client: TestClient,
    working: tuple[str, str],
    assets: list[str],
    tmp_path: Path,
    label_class: str,
    format_name: str,
) -> None:
    batch_id, job_id = working
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    kept, target = _post(
        client, job_id, [payload(assets[0], "sign"), payload(assets[0], label_class)]
    ).json()["items"]
    for other in assets[1:]:
        _mark(client, job_id, other, "skipped")
    _finish(client, batch_id, job_id)
    client.post(f"/batches/{batch_id}/promote")
    dataset_id = dataset_of(client, project_id)
    first = _publish(client, dataset_id, "v1")
    manifest_before = client.get(f"/releases/{first['id']}/manifest").content
    export_before = _archive(
        exported(client, first["id"], format=format_name, allow_lossy=True).content
    )
    assert COUNTERS[format_name](_unpacked(export_before, tmp_path / "v1"))[label_class] == 1

    correction = client.post(
        f"/batches/{batch_id}/corrections", json={"name": "fix", "asset_ids": [assets[0]]}
    ).json()["id"]
    client.post(f"/batches/{correction}/approve")
    client.post(f"/batches/{correction}/start")
    fix_job = client.get(f"/batches/{correction}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{fix_job}/start")
    deleted = client.delete(f"/jobs/{fix_job}/annotations", params={"id": target["id"]})
    assert deleted.status_code == 204, deleted.text
    assert _stored(client, fix_job, assets[0]) == [kept]
    _finish(client, correction, fix_job)
    client.post(f"/batches/{correction}/promote")
    second = _publish(client, dataset_id, "v2")

    held = [
        one["id"]
        for asset in client.get(f"/releases/{second['id']}/manifest").json()["assets"]
        for one in asset["annotations"]
    ]
    assert held == [kept["id"]]
    if format_name == "yolo-obb":
        # The rotated box was the one label it writes, so nothing would be written.
        refused = client.post(
            f"/releases/{second['id']}/export",
            params={"format": format_name, "allow_lossy": "true"},
        )
        assert refused.json()["code"] == "EXPORT_SOURCE_UNREADABLE", refused.text
    else:
        export_after = _archive(
            exported(client, second["id"], format=format_name, allow_lossy=True).content
        )
        assert COUNTERS[format_name](_unpacked(export_after, tmp_path / "v2"))[label_class] == 0
    assert client.get(f"/releases/{first['id']}/manifest").content == manifest_before
    assert client.get(f"/releases/{first['id']}/verify").json()["ok"] is True
    again = _archive(exported(client, first["id"], format=format_name, allow_lossy=True).content)
    assert again == export_before


# --- schema versions: the pin is what an annotation was judged against ---


def test_a_narrowing_version_leaves_the_open_batch_on_its_pin_and_the_release_catches_it(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    narrower = [item for item in CLASSES if item["name"] != "lane"]

    published = client.post(
        f"/projects/{project_id}/schema/versions",
        json={"classes": narrower},
        params={"allow_destructive": True},
    )

    assert published.status_code == 201
    (written,) = _post(client, job_id, [payload(assets[0], "lane")]).json()["items"]
    assert written["schema_version"] == 1
    for other in assets[1:]:
        _mark(client, job_id, other, "skipped")
    _finish(client, batch_id, job_id)
    client.post(f"/batches/{batch_id}/promote")
    dataset_id = dataset_of(client, project_id)

    refused = client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v1"})

    assert refused.status_code == 409
    assert refused.json()["code"] == "RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA"
    assert refused.json()["detail"] == {
        "blockers": [{"label_class": "lane", "annotations": 1, "assets": 1}]
    }
    assert client.get(f"/datasets/{dataset_id}/releases").json() == {"items": [], "total": 0}


def test_a_class_with_annotations_cannot_be_dropped_by_any_flag(
    client: TestClient, working: tuple[str, str], assets: list[str]
) -> None:
    batch_id, job_id = working
    project_id = client.get(f"/batches/{batch_id}").json()["project_id"]
    _post(client, job_id, [payload(assets[0], "lane")])

    refused = client.post(
        f"/projects/{project_id}/schema/versions",
        json={"classes": [item for item in CLASSES if item["name"] != "lane"]},
        params={"allow_destructive": True},
    )

    assert refused.status_code == 409
    assert refused.json()["code"] == "SCHEMA_CHANGE_WOULD_ORPHAN"


def test_confirming_pre_labeled_frames_in_bulk_settles_them_as_annotated_never_accepted(
    client: TestClient, tmp_path: Path, working: tuple[str, str], assets: list[str]
) -> None:
    """#1455: the browser's `confirm` edge, once per job, with the labels left the model's."""
    batch_id, job_id = working
    _pre_label(tmp_path / "ws", job_id, assets[:2])

    confirmed = client.post(f"/jobs/{job_id}/confirm-pre-labeled")

    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json() == {
        "job_id": job_id,
        "min_confidence": None,
        "confirmed": assets[:2],
        "below_threshold": 0,
        "unscored": 0,
        "not_model_labeled": 0,
    }
    listed = {a["id"]: a for a in client.get(f"/batches/{batch_id}/assets").json()["items"]}
    assert [(listed[a]["progress"], listed[a]["bulk_confirmed"]) for a in assets] == [
        ("annotated", True),
        ("annotated", True),
        ("unannotated", False),
    ]
    labels = client.get(f"/jobs/{job_id}/assets/{assets[0]}/annotations").json()["items"]
    assert {(a["provenance"], a["confidence"]) for a in labels} == {("model", 0.9)}


def test_a_threshold_above_one_is_a_malformed_request(
    client: TestClient, working: tuple[str, str]
) -> None:
    _, job_id = working

    refused = client.post(f"/jobs/{job_id}/confirm-pre-labeled", json={"min_confidence": 1.5})

    assert refused.status_code == 422
