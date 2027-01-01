"""Releases over HTTP: publishing, the byte-identical manifest, verify, split, export.

The manifest assertions are the acceptance criterion in executable form. What
comes back must hash to `manifest_hash`, and two publishes of an unchanged trunk
must produce the same bytes — neither survives a route that parses the document
and dumps it again, which is why the download streams the blob.

Export is exercised against `_exports.py`'s doubles rather than the shipped
`DummyExporter`: that one writes nothing, so an export that worked and one that
silently did nothing produce the same empty archive, and the lossy gate has
nothing to refuse.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._exports import (
    BoxesOnlyExporter,
    LossyExporter,
    PolygonsOnlyExporter,
    TargetedExporter,
    WritingExporter,
    reset_exporters,
    with_exporters,
)
from tests.server._flow import (
    SIGN,
    asset_ids,
    batch_from_ingest,
    dataset_of,
    project_with_schema,
    promoted_dataset,
)
from tests.server._jobs import InlineDispatcher

from visionset.formats.classification_dir import ClassificationDirExporter
from visionset.kernel.services.release_service import EXPORT_REPORT_FILENAME

RECIPE = {"train": 0.6, "val": 0.2, "test": 0.2, "seed": 42}


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made
    # `with_exporters` swaps a module global that the *worker* side of an export
    # reads, so putting it back is a fixture's job — see `reset_exporters`.
    reset_exporters()


@pytest.fixture()
def dataset(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> str:
    """A trunk with three labeled assets already promoted into it."""
    return promoted_dataset(client, runner, tmp_path)


@pytest.fixture()
def release(client: TestClient, dataset: str) -> str:
    return str(client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"])


@pytest.fixture()
def mixed_release(client: TestClient, runner: InlineDispatcher, tmp_path: Path) -> str:
    """Three boxes and one lane polygon: a format writing one shape drops only the other."""
    dataset = promoted_dataset(client, runner, tmp_path, lanes=1)
    return str(client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"])


# --- publishing ---------------------------------------------------------------


def test_publishing_freezes_the_trunk_and_lists_oldest_first(
    client: TestClient, dataset: str
) -> None:
    target = f"/datasets/{dataset}/releases"
    assert client.get(target).json() == {"items": [], "total": 0}

    response = client.post(target, json={"tag": "v1"})

    assert response.status_code == 201
    body = response.json()
    assert body["tag"] == "v1"
    assert body["dataset_id"] == dataset
    assert body["asset_count"] == 3
    assert body["annotation_count"] == 3
    assert body["schema_version"] == 1
    assert body["split"] is None
    assert len(body["manifest_hash"]) == 64
    assert body["created_at"]
    assert body["visionset_version"]
    assert client.get(f"/releases/{body['id']}").json()["id"] == body["id"]

    # A tag is an identifier: taken once, and case-sensitive.
    taken = client.post(target, json={"tag": "v1"})
    assert taken.status_code == 409
    assert taken.json()["code"] == "RELEASE_TAG_TAKEN"
    assert client.post(target, json={"tag": "V1"}).status_code == 201
    listed = client.get(target).json()
    assert listed["total"] == 2
    assert [release["tag"] for release in listed["items"]] == ["v1", "V1"]


def test_a_release_request_that_cannot_be_published_is_refused_and_stores_nothing(
    client: TestClient, dataset: str
) -> None:
    """The trap: a pydantic error from a route body reaches the catch-all as a 500."""
    target = f"/datasets/{dataset}/releases"
    sequenced = {**RECIPE, "group_by": "sequence"}
    for body, code in (
        ({"tag": "v1", "split": {"train": 0.5, "val": 0.2, "test": 0.2}}, "VALIDATION_ERROR"),
        ({"tag": "v1", "split": {"train": 1.5, "val": -0.5, "test": 0.0}}, "VALIDATION_ERROR"),
        ({"tag": "v1", "split": {**RECIPE, "group_by": "scene"}}, "VALIDATION_ERROR"),
        ({"tag": "v1", "split": sequenced}, "VALIDATION_ERROR"),
        ({"tag": "v1", "notes": "hi"}, "VALIDATION_ERROR"),
        ({"tag": "   "}, "INVALID_NAME"),
    ):
        response = client.post(target, json=body)
        assert response.status_code == 422, body
        assert response.json()["code"] == code

    stills = client.post(target, json={"tag": "v1", "split": {**sequenced, "block_size": 5}})
    assert stills.status_code == 409
    assert stills.json()["code"] == "SEQUENCE_SPLIT_REFUSED"
    assert stills.json()["detail"] == {
        "reason": "no_sequence",
        "empty_folds": [],
        "block_size": 5,
        "sequences": 0,
        "blocks": 0,
        "joined_blocks": 0,
        "units": 0,
    }
    assert client.get(target).json() == {"items": [], "total": 0}


def test_a_grouped_recipe_comes_back_and_cuts_unlabelled_assets_per_asset(
    client: TestClient, dataset: str
) -> None:
    grouped = {**RECIPE, "group_by": "group_label"}
    plain = client.post(f"/datasets/{dataset}/releases", json={"tag": "v1", "split": RECIPE})
    body = client.post(f"/datasets/{dataset}/releases", json={"tag": "v2", "split": grouped})

    assert body.json()["split"] == {**grouped, "block_size": None}
    assert body.json()["manifest_hash"] != plain.json()["manifest_hash"]
    folds = [
        client.get(f"/releases/{release.json()['id']}/assignment").json()
        for release in (plain, body)
    ]
    assert folds[0] == folds[1]


def test_publishing_an_empty_trunk_is_409_and_an_unknown_one_404(client: TestClient) -> None:
    dataset_id = dataset_of(client, project_with_schema(client, name="empty"))

    empty = client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v1"})
    unknown = client.post(f"/datasets/{uuid4()}/releases", json={"tag": "v1"})

    assert (empty.status_code, empty.json()["code"]) == (409, "EMPTY_RELEASE")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "DATASET_NOT_FOUND")


def test_release_publication_reports_active_schema_content_blockers(
    client: TestClient, runner: InlineDispatcher, tmp_path: Path
) -> None:
    project_id = project_with_schema(
        client, classes=[SIGN, {"name": "car", "geometries": ["bbox"]}]
    )
    batch_id = batch_from_ingest(client, runner, tmp_path, project_id, images=1)
    client.post(f"/batches/{batch_id}/approve")
    client.post(f"/batches/{batch_id}/start")
    job_id = client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    client.post(f"/jobs/{job_id}/start")
    client.post(
        f"/projects/{project_id}/schema/versions",
        json={"classes": [SIGN]},
        params={"allow_destructive": True},
    )
    client.post(
        f"/jobs/{job_id}/annotations",
        json=[
            {
                "asset_id": asset_ids(client, batch_id)[0],
                "label_class": "car",
                "geometry": {"type": "bbox", "x": 1, "y": 2, "width": 30, "height": 40},
                "provenance": "human",
            }
        ],
    )
    client.post(f"/jobs/{job_id}/complete")
    client.post(f"/batches/{batch_id}/complete")
    client.post(f"/batches/{batch_id}/promote")
    dataset_id = dataset_of(client, project_id)

    response = client.post(f"/datasets/{dataset_id}/releases", json={"tag": "v1"})

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA"
    assert body["detail"] == {"blockers": [{"label_class": "car", "annotations": 1, "assets": 1}]}
    assert client.get(f"/datasets/{dataset_id}/releases").json() == {"items": [], "total": 0}


# --- reading ------------------------------------------------------------------


# --- the manifest, byte for byte ----------------------------------------------


def test_the_manifest_download_hashes_to_the_hash_the_release_names(
    client: TestClient, release: str
) -> None:
    """The acceptance criterion. A parse-and-re-dump route would not survive this."""
    manifest_hash = client.get(f"/releases/{release}").json()["manifest_hash"]

    response = client.get(f"/releases/{release}/manifest")

    assert response.status_code == 200
    assert hashlib.sha256(response.content).hexdigest() == manifest_hash
    assert response.headers["etag"] == f'"{manifest_hash}"'
    assert "immutable" in response.headers["cache-control"]
    assert response.headers["content-type"].startswith("application/json")
    document = response.json()
    assert document["schema_version"] == 1
    assert len(document["assets"]) == 3
    # The literal, not the constant: reverting the #352 bump must fail here, and so
    # must writing a 2D release at version 4, which only calibrated content needs.
    assert document["manifest_version"] == 3


def test_publishing_twice_from_an_unchanged_trunk_downloads_identical_bytes(
    client: TestClient, dataset: str
) -> None:
    first = client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()
    second = client.post(f"/datasets/{dataset}/releases", json={"tag": "v2"}).json()

    assert first["manifest_hash"] == second["manifest_hash"]
    assert (
        client.get(f"/releases/{first['id']}/manifest").content
        == client.get(f"/releases/{second['id']}/manifest").content
    )


def test_curating_the_trunk_does_not_reach_backwards_into_a_published_release(
    client: TestClient, dataset: str
) -> None:
    published = client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()
    removed = client.get(f"/datasets/{dataset}/assets").json()["items"][0]["id"]
    client.delete(f"/datasets/{dataset}/assets/{removed}")

    document = client.get(f"/releases/{published['id']}/manifest").json()

    assert len(document["assets"]) == 3
    assert client.get(f"/releases/{published['id']}").json()["asset_count"] == 3


def test_an_unknown_release_is_404_on_every_route(client: TestClient) -> None:
    with_exporters(client.app, WritingExporter())
    unknown = f"/releases/{uuid4()}"
    answers = [
        client.get(unknown),
        *(
            client.get(f"{unknown}/{suffix}")
            for suffix in ("manifest", "verify", "assignment", "split-report")
        ),
        client.post(f"{unknown}/export", params={"format": "writing"}),
    ]
    for response in answers:
        assert response.status_code == 404
        assert response.json()["code"] == "RELEASE_NOT_FOUND"


# --- verification -------------------------------------------------------------


def test_a_release_verifies_clean_until_its_blobs_are_gone_or_altered(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    """Different faults, different remedies, so the two lists are never merged."""

    def verified() -> dict[str, Any]:
        body: dict[str, Any] = client.get(f"/releases/{release}/verify").json()
        return body

    def blob(digest: str) -> Path:
        return tmp_path / "ws" / "blobs" / digest[:2] / digest[2:4] / digest

    fresh = verified()
    assert fresh["ok"] is True
    assert fresh["manifest_intact"] is True
    assert fresh["checked"] == 3
    assert (fresh["missing"], fresh["corrupt"], fresh["cache_mismatches"]) == ([], [], [])

    assets = client.get(f"/releases/{release}/manifest").json()["assets"]
    gone, tampered = assets[0]["content_hash"], assets[1]["content_hash"]
    blob(gone).unlink()
    missing = verified()
    assert missing["ok"] is False
    assert (missing["missing"], missing["corrupt"]) == ([gone], [])

    blob(tampered).write_bytes(b"not what the hash says")
    both = verified()
    assert both["ok"] is False
    assert (both["missing"], both["corrupt"]) == ([gone], [tampered])


# --- the split ----------------------------------------------------------------


def test_a_release_published_without_a_recipe_has_no_assignment_and_no_split_report(
    client: TestClient, release: str
) -> None:
    """Not a defect: no recipe means one undivided set, and inventing folds would lie."""
    for suffix in ("assignment", "split-report"):
        response = client.get(f"/releases/{release}/{suffix}")
        assert response.status_code == 404
        assert response.json()["code"] == "NO_SPLIT_RECIPE"


def test_the_split_report_counts_every_fold_and_class(client: TestClient, dataset: str) -> None:
    published = client.post(
        f"/datasets/{dataset}/releases", json={"tag": "v1", "split": RECIPE}
    ).json()
    assert published["split"] == {**RECIPE, "group_by": None, "block_size": None}
    folds = client.get(f"/releases/{published['id']}/assignment").json()
    assert len(folds["train"]) + len(folds["val"]) + len(folds["test"]) == 3
    assert client.get(f"/releases/{published['id']}/assignment").json() == folds

    response = client.get(f"/releases/{published['id']}/split-report")

    assert response.status_code == 200
    body = response.json()
    assert body["recipe"] == {**RECIPE, "group_by": None, "block_size": None}
    assert body["assets"] == 3
    for name in ("train", "val", "test"):
        assert body[name]["assets"] == len(folds[name])
        assert body[name]["annotations"] == {"sign": len(folds[name])}
    assert body["train"]["requested"] == RECIPE["train"]
    assert body["train"]["actual"] == len(folds["train"]) / 3
    assert body["merged_by_content"] == body["bridged_labels"] == body["unlabelled_assets"] == 0
    assert [warning["code"] for warning in body["warnings"]] == ["empty_fold"]
    assert body["test"]["assets"] == 0


def test_a_split_report_carries_its_warnings_as_code_and_message(
    client: TestClient, dataset: str
) -> None:
    grouped = {"train": 0.8, "val": 0.1, "test": 0.1, "group_by": "group_label"}
    published = client.post(
        f"/datasets/{dataset}/releases", json={"tag": "v1", "split": grouped}
    ).json()

    body = client.get(f"/releases/{published['id']}/split-report").json()

    codes = [warning["code"] for warning in body["warnings"]]
    assert codes == ["empty_fold", "empty_fold", "no_group_labels"]
    assert all(warning["message"] for warning in body["warnings"])
    assert body["unlabelled_assets"] == 3


def test_a_preview_answers_the_published_report_and_an_empty_folds_prevalence_is_null(
    client: TestClient, dataset: str
) -> None:
    response = client.post(f"/datasets/{dataset}/split-preview", json={"split": RECIPE})

    assert response.status_code == 200
    preview = response.json()
    assert preview["dataset_id"] == dataset
    assert (preview["asset_count"], preview["annotation_count"]) == (3, 3)
    assert (preview["unreviewed_asset_count"], preview["token_reason"]) == (0, None)
    balance = preview["report"]["balance"]
    assert balance["classes"] == [
        {
            "name": "lane",
            "declared": True,
            "train": {"annotations": 0, "assets": 0, "prevalence": 0.0},
            "val": {"annotations": 0, "assets": 0, "prevalence": 0.0},
            "test": {"annotations": 0, "assets": 0, "prevalence": None},
        },
        {
            "name": "sign",
            "declared": True,
            "train": {"annotations": 2, "assets": 2, "prevalence": 1.0},
            "val": {"annotations": 1, "assets": 1, "prevalence": 1.0},
            "test": {"annotations": 0, "assets": 0, "prevalence": None},
        },
    ]
    empty = {
        "ratio": None,
        "present_ratio": None,
        "absent": [],
        "reason": "the fold holds no asset",
    }
    assert balance["test"] == {
        "assets": 0,
        "labeled": 0,
        "negatives": 0,
        "unreviewed": 0,
        "eligible": 0,
        "reason": "the fold holds no asset",
        "annotation_imbalance": empty,
        "asset_imbalance": empty,
    }
    assert client.get(f"/datasets/{dataset}/releases").json()["total"] == 0

    published = client.post(
        f"/datasets/{dataset}/releases", json={"tag": "v1", "split": RECIPE}
    ).json()
    report = client.get(f"/releases/{published['id']}/split-report").json()
    assert report == preview["report"]


def test_the_members_of_a_previewed_cell_are_the_ones_it_counted_until_the_dataset_changes(
    client: TestClient, dataset: str
) -> None:
    def preview() -> dict[str, Any]:
        body: dict[str, Any] = client.post(
            f"/datasets/{dataset}/split-preview", json={"split": RECIPE}
        ).json()
        return body

    route = f"/datasets/{dataset}/split-preview/{preview()['token']}/members"
    totals = {
        (unit, fold): client.get(
            route, params={"unit": unit, "fold": fold, "label_class": "sign"}
        ).json()["total"]
        for unit in ("asset", "annotation")
        for fold in ("train", "val", "test")
    }
    assert totals == {
        ("asset", "train"): 2,
        ("asset", "val"): 1,
        ("asset", "test"): 0,
        ("annotation", "train"): 2,
        ("annotation", "val"): 1,
        ("annotation", "test"): 0,
    }
    absent = client.get(route, params={"unit": "asset", "label_class": "lane"}).json()
    assert (absent["total"], absent["items"]) == (0, [])
    first = client.get(route, params={"unit": "annotation", "limit": 1}).json()
    assert (first["unit"], first["total"], len(first["items"])) == ("annotation", 3, 1)
    assert first["items"][0]["label_class"] == "sign"
    assert first["items"][0]["occurrence_id"] is None
    refused = client.get(route, params={"unit": "file_entry"})
    assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR")

    client.delete(f"/datasets/{dataset}/assets/{first['items'][0]['asset_id']}")

    stale = client.get(route)
    assert (stale.status_code, stale.json()["code"]) == (409, "ANALYTICS_SELECTION_STALE")
    unknown = client.get(f"/datasets/{uuid4()}/split-preview/x/members")
    assert (unknown.status_code, unknown.json()["code"]) == (404, "DATASET_NOT_FOUND")


# --- export -------------------------------------------------------------------


def exported(client: TestClient, release: str, **params: Any) -> Any:
    """Run an export to completion and hand back the artifact response.

    The launch is a 202, so `response.content` is not the
    archive: the work happens in a job and the bytes come from a second route.
    This helper is what keeps the assertions below about *what was written*
    rather than about the plumbing that moved — and the job's own contract has
    its own tests in `test_background_jobs.py`.

    The `InlineDispatcher` behind `client` has already run the job by the time
    the launch responds, so nothing here polls.
    """
    launched = client.post(f"/releases/{release}/export", params=params)
    assert launched.status_code == 202, launched.text
    job_id = launched.json()["id"]
    settled = client.get(f"/background-jobs/{job_id}").json()
    assert settled["state"] == "succeeded", settled
    artifact = client.get(f"/background-jobs/{job_id}/artifact")
    assert artifact.status_code == 200, artifact.text
    return artifact


def _names_in(payload: bytes) -> set[str]:
    """The files in the archive. Directory entries are a zip artefact, not output."""
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        return {entry.filename for entry in archive.infolist() if not entry.is_dir()}


def test_exporting_streams_back_an_archive_of_what_the_plugin_wrote(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    """The output lands under the workspace's own `exports/`, which the handler clears, so
    a stale file cannot ride along, and the release is only read. The self-target of a
    format is the format, and consenting to loss changes nothing for a lossless one."""
    with_exporters(client.app, WritingExporter())
    before = client.get(f"/releases/{release}").json()
    # …plus the compatibility report, which is attached to every export
    # output so the answer to "what would this format have dropped" travels
    # with the bytes and not only with the refusal.
    written = {"manifest.json", "images/listing.txt", EXPORT_REPORT_FILENAME}

    response = exported(client, release, format="writing")

    assert response.headers["content-type"] == "application/zip"
    assert _names_in(response.content) == written
    landed = tmp_path / "ws" / "exports" / release / "writing"
    assert (landed / "manifest.json").is_file()

    stale = landed / "left-over.txt"
    stale.write_text("from an earlier plugin")
    again = exported(client, release, target="writing", allow_lossy="true")
    assert _names_in(again.content) == written
    assert not stale.exists()
    assert client.get(f"/releases/{release}").json() == before


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            {"target": "yolo26", "include_class": "sign"},
            {"target": "yolo26", "include_class": "lane"},
        ),
        ({"target": "yolo26"}, {"target": "yolo11"}),
        ({"format": "coco", "recipe": "small"}, {"format": "coco", "recipe": "large"}),
    ],
    ids=["classes", "targets", "recipes"],
)
def test_a_job_hands_out_only_the_archive_it_wrote(
    client: TestClient,
    tmp_path: Path,
    mixed_release: str,
    first: dict[str, str],
    second: dict[str, str],
) -> None:
    release = mixed_release
    for name, size in (("small", 32), ("large", 64)):
        steps = [{"kind": "resize", "strategy": "letterbox", "width": size, "height": size}]
        spec = {"target": None, "steps": steps, "variants_per_asset": 0}
        _recipe(tmp_path, client, release, name, spec)

    earlier = exported(client, release, allow_lossy="true", **first)
    later = exported(client, release, allow_lossy="true", **second)

    assert earlier.content != later.content
    assert client.get(earlier.request.url.path).content == earlier.content

    job_id = earlier.request.url.path.split("/")[2]
    archive = client.get(f"/background-jobs/{job_id}").json()["result"]["archive"]
    (tmp_path / "ws" / archive).unlink()
    gone = client.get(earlier.request.url.path)
    assert gone.status_code == 404
    assert "no longer on disk" in gone.json()["message"]
    assert client.get(later.request.url.path).content == later.content


def test_both_target_and_format_is_422_and_so_is_neither(client: TestClient, release: str) -> None:
    with_exporters(client.app, WritingExporter())

    both = client.post(
        f"/releases/{release}/export", params={"format": "writing", "target": "writing"}
    )
    neither = client.post(f"/releases/{release}/export")

    for response in (both, neither):
        assert response.status_code == 422, response.text
        body = response.json()
        assert body["code"] == "VALIDATION_ERROR"
        (error,) = body["detail"]["errors"]
        assert (error["type"], error["loc"]) == ("value_error", ["query"])
        assert error["msg"] == "give exactly one of target and format"
    assert both.json()["detail"]["errors"][0]["input"] == {"target": "writing", "format": "writing"}
    assert neither.json()["detail"]["errors"][0]["input"] == {"target": None, "format": None}


def test_an_unknown_target_or_format_is_404_and_names_what_is_installed(
    client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    export, preview = f"/releases/{release}/export", f"/releases/{release}/export-compatibility"

    for response, code in (
        (client.post(export, params={"target": "yolo99"}), "EXPORT_TARGET_NOT_FOUND"),
        (client.post(export, params={"format": "coco"}), "EXPORT_FORMAT_NOT_FOUND"),
        (client.get(preview, params={"format": "coco"}), "EXPORT_FORMAT_NOT_FOUND"),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == code
        assert "writing" in response.json()["message"]

    for former in (
        client.post(export, params={"format": "yolo"}),
        client.get(preview, params={"format": "yolo"}),
    ):
        assert former.status_code == 404
        assert former.json()["code"] == "EXPORT_FORMAT_NOT_FOUND"
        assert "'yolo' (renamed to 'ultralytics')" in former.json()["message"]


def test_a_target_narrows_its_format_and_the_plugin_is_handed_only_what_it_carries(
    client: TestClient, mixed_release: str
) -> None:
    """The release holds boxes and a polygon; the trainer takes polygons; the format writes both."""
    with_exporters(client.app, TargetedExporter())
    release = mixed_release

    refused = client.post(f"/releases/{release}/export", params={"target": "polygon-trainer"})
    assert refused.status_code == 409
    assert refused.json()["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    report = refused.json()["detail"]["compatibility"]
    assert (report["format"], report["target"]) == ("targeted", "polygon-trainer")
    (sign,) = [one for one in report["classes"] if one["status"] == "dropped"]
    assert sign["reason"] == "Polygon trainer does not accept a bbox, so the export drops it"

    # By format alone the same release is carried whole.
    whole = client.get(f"/releases/{release}/export-compatibility", params={"format": "targeted"})
    assert whole.json()["compatible"] is True
    assert whole.json()["target"] is None

    consented = client.post(
        f"/releases/{release}/export",
        params={"target": "polygon-trainer", "allow_lossy": "true"},
    )
    settled = client.get(f"/background-jobs/{consented.json()['id']}").json()
    assert (settled["result"]["format"], settled["result"]["target"]) == (
        "targeted",
        "polygon-trainer",
    )
    artifact = client.get(f"/background-jobs/{settled['id']}/artifact")
    with zipfile.ZipFile(io.BytesIO(artifact.content)) as archive:
        assert archive.read("annotations.txt") == b"1"
        written = json.loads(archive.read(EXPORT_REPORT_FILENAME))
    assert written["target"] == "polygon-trainer"


def test_a_lossy_format_is_refused_until_the_caller_consents(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    """The gate convention: a 409 retry adds a query parameter and changes nothing else."""
    with_exporters(client.app, LossyExporter())
    preview = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "lossy"}
    ).json()
    assert preview["format_is_lossy"] is True
    assert preview["consent_required"] is True

    refused = client.post(f"/releases/{release}/export", params={"format": "lossy"})
    assert refused.status_code == 409
    assert refused.json()["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    assert not (tmp_path / "ws" / "exports").exists()

    response = exported(client, release, format="lossy", allow_lossy="true")
    assert _names_in(response.content) == {"boxes-only.txt", EXPORT_REPORT_FILENAME}


# --- what a format would drop -------------------------------------------------


def test_the_pre_flight_says_a_release_is_carried_whole(client: TestClient, release: str) -> None:
    with_exporters(client.app, BoxesOnlyExporter())

    body = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "boxes-only"}
    ).json()

    assert body["compatible"] is True
    assert (body["excluded_annotations"], body["excluded_assets"]) == (0, 0)
    assert body["format"] == "boxes-only"
    assert body["format_is_lossy"] is False
    assert body["consent_required"] is False
    # Both declared classes appear, sorted, including the polygon one this flow's
    # schema declares and nobody labeled with — a class with zero annotations
    # excludes nothing, however unsupported its geometry, which is why the
    # release above is `compatible` at all.
    assert [one["label_class"] for one in body["classes"]] == ["lane", "sign"]
    lane, sign = body["classes"]
    assert (lane["status"], lane["annotations"]) == ("dropped", 0)
    assert (sign["status"], sign["reason"]) == ("supported", None)


def test_the_pre_flight_counts_the_assets_a_single_tag_format_leaves_out(
    client: TestClient, release: str
) -> None:
    with_exporters(client.app, ClassificationDirExporter())

    body = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "classification-dir"}
    ).json()

    assert body["untagged_assets"] == 3
    assert body["compatible"] is False


def test_a_lossless_format_that_would_drop_a_class_is_refused_with_the_report(
    client: TestClient, mixed_release: str
) -> None:
    """The reason the report is in `detail`.

    A client that gets this 409 can render a consent dialog from it without a
    second round trip, and it is the same document the pre-flight returns — which a
    consented export carries inside its archive as well.
    """
    with_exporters(client.app, PolygonsOnlyExporter())
    release = mixed_release

    response = client.post(f"/releases/{release}/export", params={"format": "polygons-only"})

    assert response.status_code == 409
    assert response.json()["code"] == "LOSSY_EXPORT_NOT_CONSENTED"
    carried = response.json()["detail"]["compatibility"]
    assert carried["compatible"] is False
    assert carried["excluded_annotations"] > 0
    preview = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "polygons-only"}
    )
    assert carried == preview.json()
    archive = exported(client, release, format="polygons-only", allow_lossy="true")
    assert EXPORT_REPORT_FILENAME in _names_in(archive.content)


def test_an_export_writing_none_of_the_labels_is_refused_whatever_the_consent(
    client: TestClient, release: str
) -> None:
    """The release holds boxes only, and `polygons-only` writes none of them."""
    with_exporters(client.app, PolygonsOnlyExporter())

    for consent in ("false", "true"):
        response = client.post(
            f"/releases/{release}/export",
            params={"format": "polygons-only", "allow_lossy": consent},
        )
        assert response.status_code == 409
        assert response.json()["code"] == "EXPORT_SOURCE_UNREADABLE"
        assert "would write none of the 3 label(s)" in response.json()["message"]
        assert "carries bbox" in response.json()["message"]
    url = f"/releases/{release}/export-compatibility"
    preview = client.get(url, params={"format": "polygons-only"}).json()
    assert client.get(url, params={"format": "polygons-only"}).json() == preview
    assert preview["compatible"] is False
    assert preview["excluded_annotations"] == 3
    assert preview["refusal"] == response.json()["message"]
    assert preview["consent_required"] is False
    (sign,) = [one for one in preview["classes"] if one["status"] != "supported"]
    assert sign["status"] == "dropped"
    assert sign["reason"] == "polygons-only cannot place a bbox and drops it"


# --- a recipe on the request -----------------------------------------------------
#
# The recipe routes themselves are tested in `test_preprocessing_recipes.py`;
# here a recipe is arranged through the kernel so the export routes can be held
# to what they promise about one: resolved by name through the release's
# project, refused now for what a worker would otherwise discover, and carried
# to the job as a snapshot.


def _recipe(tmp_path: Path, client: TestClient, release: str, name: str, spec: Any) -> None:
    from visionset.kernel.domain import RecipeSpec
    from visionset.kernel.services import PreprocessingRecipeService, WorkspaceService

    project_id = _project_of(client, release)
    workspace = WorkspaceService.open(tmp_path / "ws")
    try:
        PreprocessingRecipeService(workspace).create(
            project_id, name, RecipeSpec.model_validate(spec)
        )
    finally:
        workspace.close()


def _project_of(client: TestClient, release: str) -> Any:
    from uuid import UUID

    dataset_id = client.get(f"/releases/{release}").json()["dataset_id"]
    return UUID(client.get(f"/datasets/{dataset_id}").json()["project_id"])


LETTERBOX = {
    "target": "yolo11",
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 64, "height": 64}],
    "variants_per_asset": 0,
}
FLIPS = {"target": None, "steps": [{"kind": "augment", "op": "hflip"}], "variants_per_asset": 1}


def test_an_unknown_recipe_is_404_on_both_routes_and_creates_no_job(
    client: TestClient, release: str, runner: InlineDispatcher
) -> None:
    with_exporters(client.app, WritingExporter())
    params = {"format": "writing", "recipe": "nope"}
    before = client.get("/background-jobs").json()["total"]

    checked = client.get(f"/releases/{release}/export-compatibility", params=params)
    launched = client.post(f"/releases/{release}/export", params=params)

    for response in (checked, launched):
        assert response.status_code == 404, response.text
        assert response.json()["code"] == "PREPROCESSING_RECIPE_NOT_FOUND"
    assert client.get("/background-jobs").json()["total"] == before


def test_an_augmenting_recipe_over_an_unsplit_release_is_refused_on_the_request(
    tmp_path: Path, client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "flips", FLIPS)
    params = {"format": "writing", "recipe": "flips"}
    before = client.get("/background-jobs").json()["total"]

    checked = client.get(f"/releases/{release}/export-compatibility", params=params)
    launched = client.post(f"/releases/{release}/export", params=params)

    for response in (checked, launched):
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "AUGMENTATION_REQUIRES_SPLIT"
    assert client.get("/background-jobs").json()["total"] == before


def test_a_recipe_is_carried_to_the_job_as_a_snapshot_and_recorded_in_the_report(
    tmp_path: Path, client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "lb", LETTERBOX)

    launched = client.post(
        f"/releases/{release}/export", params={"format": "writing", "recipe": "lb"}
    )
    assert launched.status_code == 202, launched.text
    job = client.get(f"/background-jobs/{launched.json()['id']}").json()

    assert job["state"] == "succeeded", job
    assert job["result"]["recipe_hash"]
    assert (job["result"]["source_file_count"], job["result"]["augmented_file_count"]) == (0, 0)
    archive = client.get(f"/background-jobs/{job['id']}/artifact").content
    with zipfile.ZipFile(io.BytesIO(archive)) as opened:
        report = json.loads(opened.read(EXPORT_REPORT_FILENAME))
    assert report["preprocessing"]["recipe_name"] == "lb"
    assert report["preprocessing"]["recipe_hash"] == job["result"]["recipe_hash"]
    from visionset.kernel.domain import RecipeSpec

    assert RecipeSpec.model_validate(report["preprocessing"]["spec"]) == RecipeSpec.model_validate(
        LETTERBOX
    )
    assert report["preprocessing"]["mapping"] == []


def test_a_recipe_names_its_succeeded_exports_and_the_newest_one(
    tmp_path: Path, client: TestClient, release: str, dataset: str
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "lb", LETTERBOX)
    _recipe(tmp_path, client, release, "idle", LETTERBOX)
    project_id = _project_of(client, release)
    recipes = f"/projects/{project_id}/preprocessing-recipes"
    assert client.get(f"{recipes}/lb").json()["used_by"] is None

    first = client.post(f"/releases/{release}/export", params={"format": "writing", "recipe": "lb"})
    assert first.status_code == 202, first.text
    later = client.post(f"/datasets/{dataset}/releases", json={"tag": "v2"}).json()["id"]
    second = client.post(f"/releases/{later}/export", params={"target": "writing", "recipe": "lb"})
    assert second.status_code == 202, second.text
    plain = client.post(f"/releases/{later}/export", params={"format": "writing"})
    assert plain.status_code == 202, plain.text

    expected = {
        "export_count": 2,
        "release_id": later,
        "release_tag": "v2",
        "target": "writing",
        "format": "writing",
    }
    assert client.get(f"{recipes}/lb").json()["used_by"] == expected
    listed = {row["name"]: row["used_by"] for row in client.get(recipes).json()["items"]}
    assert listed == {"lb": expected, "idle": None}


def test_the_compatibility_report_is_unchanged_by_a_recipe(
    tmp_path: Path, client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "lb", LETTERBOX)

    plain = client.get(f"/releases/{release}/export-compatibility", params={"format": "writing"})
    with_recipe = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "writing", "recipe": "lb"}
    )

    assert with_recipe.status_code == 200, with_recipe.text
    assert with_recipe.json() == plain.json()


# --- assessing a draft recipe ----------------------------------------------------


def _assessed(client: TestClient, release: str, spec: Any, **params: Any) -> Any:
    return client.post(f"/releases/{release}/recipe-assessment", params=params, json=spec)


def test_a_draft_recipe_is_assessed_with_its_counts_and_creates_no_job(
    client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    before = client.get("/background-jobs").json()["total"]

    response = _assessed(client, release, LETTERBOX, format="writing")

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["release_id"], body["format"], body["target"]) == (release, "writing", None)
    assert body["refusal"] is None
    # `writing` lists the assets it is handed without reading one, and an
    # export counts the images a format reads.
    assert body["counts"] == {
        "source_files": 0,
        "augmented_files": 0,
        "train_images": None,
        "val_images": None,
        "test_images": None,
        "dropped_labels": 0,
        "clipped_labels": 0,
        "augment_dropped_labels": 0,
        "augment_clipped_labels": 0,
        "estimated_bytes": 0,
    }
    assert {entry["step"] for entry in body["resolution"]} == {"resize"}
    assert {entry["verdict"] for entry in body["resolution"]} == {"supported"}
    assert client.get("/background-jobs").json()["total"] == before


def test_a_draft_the_export_would_refuse_is_answered_with_that_refusal_not_a_409(
    tmp_path: Path, client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "flips", FLIPS)

    assessed = _assessed(client, release, FLIPS, target="writing")
    checked = client.get(
        f"/releases/{release}/export-compatibility",
        params={"target": "writing", "recipe": "flips"},
    )

    assert assessed.status_code == 200, assessed.text
    assert checked.status_code == 409, checked.text
    body = assessed.json()
    assert body["target"] == "writing"
    assert body["counts"] is None
    assert body["refusal"] == {
        "code": checked.json()["code"],
        "message": checked.json()["message"],
    }
    assert ["requires_split"] in [entry["reasons"] for entry in body["resolution"]]


def test_the_assessment_takes_the_exports_address_and_refuses_what_it_refuses(
    client: TestClient, release: str
) -> None:
    with_exporters(client.app, WritingExporter())

    both = _assessed(client, release, LETTERBOX, target="writing", format="writing")
    neither = _assessed(client, release, LETTERBOX)
    unknown_target = _assessed(client, release, LETTERBOX, target="nope")
    unknown_format = _assessed(client, release, LETTERBOX, format="nope")
    unknown_release = _assessed(client, str(uuid4()), LETTERBOX, format="writing")
    bad_spec = _assessed(client, release, {**LETTERBOX, "variants_per_asset": 2}, format="writing")

    for response, status, code in (
        (both, 422, "VALIDATION_ERROR"),
        (neither, 422, "VALIDATION_ERROR"),
        (unknown_target, 404, "EXPORT_TARGET_NOT_FOUND"),
        (unknown_format, 404, "EXPORT_FORMAT_NOT_FOUND"),
        (unknown_release, 404, "RELEASE_NOT_FOUND"),
        (bad_spec, 422, "VALIDATION_ERROR"),
    ):
        assert response.status_code == status, response.text
        assert response.json()["code"] == code


def test_the_assessment_judges_drivers_by_what_is_installed(
    client: TestClient, release: str
) -> None:
    from visionset.server.dependencies import get_drivers

    with_exporters(client.app, WritingExporter())
    client.app.dependency_overrides[get_drivers] = lambda: {}  # type: ignore[attr-defined]
    try:
        response = _assessed(client, release, LETTERBOX, format="writing")
    finally:
        client.app.dependency_overrides.pop(get_drivers)  # type: ignore[attr-defined]

    assert response.status_code == 200, response.text
    assert response.json()["refusal"]["code"] == "PREPROCESSING_DRIVER_NOT_FOUND"


def _budget(monkeypatch: pytest.MonkeyPatch, *, route: int, worker: int) -> None:
    from visionset.kernel.domain import ExportBudget

    monkeypatch.setattr(
        "visionset.server.routes.releases.export_budget", lambda: ExportBudget(max_files=route)
    )
    monkeypatch.setattr(
        "visionset.jobs.export.export_budget", lambda: ExportBudget(max_files=worker)
    )


def test_a_recipe_export_over_the_budget_is_refused_by_every_route_before_a_job_exists(
    tmp_path: Path, client: TestClient, release: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "lb", LETTERBOX)
    _budget(monkeypatch, route=2, worker=2)
    params = {"format": "writing", "recipe": "lb"}
    before = client.get("/background-jobs").json()["total"]

    checked = client.get(f"/releases/{release}/export-compatibility", params=params)
    launched = client.post(f"/releases/{release}/export", params=params)
    assessed = _assessed(client, release, LETTERBOX, format="writing")

    for refused in (checked, launched):
        assert refused.status_code == 409, refused.text
        assert refused.json()["code"] == "EXPORT_BUDGET_EXCEEDED"
        assert "variants_per_asset" in refused.json()["message"]
    assert assessed.status_code == 200, assessed.text
    assert assessed.json()["counts"] is None
    assert assessed.json()["refusal"] == {
        "code": "EXPORT_BUDGET_EXCEEDED",
        "message": checked.json()["message"],
    }
    assert client.get("/background-jobs").json()["total"] == before
    assert not (tmp_path / "ws" / "exports").exists()


def test_a_recipe_export_under_the_budget_reports_bytes_for_the_files_the_format_reads(
    client: TestClient, release: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    with_exporters(client.app, WritingExporter())
    _budget(monkeypatch, route=3, worker=3)

    assessed = _assessed(client, release, LETTERBOX, format="writing")

    assert assessed.status_code == 200, assessed.text
    assert assessed.json()["counts"]["estimated_bytes"] == 0


def test_a_budget_the_worker_refuses_fails_the_job_with_the_code_and_writes_nothing(
    tmp_path: Path,
    client: TestClient,
    release: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with_exporters(client.app, WritingExporter())
    _recipe(tmp_path, client, release, "lb", LETTERBOX)
    _budget(monkeypatch, route=3, worker=2)

    launched = client.post(
        f"/releases/{release}/export", params={"format": "writing", "recipe": "lb"}
    )

    assert launched.status_code == 202, launched.text
    settled = client.get(f"/background-jobs/{launched.json()['id']}").json()
    assert settled["state"] == "failed"
    assert settled["error_code"] == "EXPORT_BUDGET_EXCEEDED"
    exports = tmp_path / "ws" / "exports"
    assert not exports.exists() or not any(exports.rglob("*"))
