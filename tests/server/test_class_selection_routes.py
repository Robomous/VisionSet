"""``include_class`` / ``exclude_class`` on the three export routes, and the queued job's copy."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._exports import reset_exporters
from tests.server._flow import promoted_dataset
from tests.server._jobs import InlineDispatcher, ManualDispatcher

from visionset.jobs.export import JOB_TYPE
from visionset.kernel.services import EXPORT_REPORT_FILENAME, WorkspaceService

LETTERBOX = {
    "target": None,
    "steps": [{"kind": "resize", "strategy": "letterbox", "width": 32, "height": 32}],
    "variants_per_asset": 0,
}


def _client(tmp_path: Path, dispatcher: ManualDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=dispatcher) as made:
        yield made
    reset_exporters()


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    yield from _client(tmp_path, runner)


@pytest.fixture()
def release(client: TestClient, runner: InlineDispatcher, tmp_path: Path) -> str:
    """Three boxes of ``sign`` and one ``lane`` polygon."""
    dataset = promoted_dataset(client, runner, tmp_path, lanes=1)
    return str(client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"])


def _export_jobs(client: TestClient) -> list[dict]:
    return [
        one for one in client.get("/background-jobs").json()["items"] if one["type"] == JOB_TYPE
    ]


def _payload(tmp_path: Path, job_id: str) -> dict:
    workspace = WorkspaceService.open(tmp_path / "ws")
    try:
        job = workspace.job_queue.get(UUID(job_id))
        assert job is not None
        return dict(job.payload)
    finally:
        workspace.close()


def test_the_check_reports_the_selection_and_omits_it_without_one(
    client: TestClient, release: str
) -> None:
    url = f"/releases/{release}/export-compatibility"

    narrowed = client.get(url, params={"format": "coco", "exclude_class": "lane"})
    whole = client.get(url, params={"format": "coco"})

    assert narrowed.status_code == 200, narrowed.text
    selection = narrowed.json()["class_selection"]
    assert selection["exported_classes"] == ["sign"]
    assert selection["excluded_classes"] == [{"name": "lane", "annotations": 1, "assets": 1}]
    assert narrowed.json()["excluded_annotations"] == 0
    assert "class_selection" not in whole.json()


def test_the_queued_job_carries_the_selection_by_value_and_the_worker_applies_it(
    client: TestClient, release: str, tmp_path: Path
) -> None:
    launched = client.post(
        f"/releases/{release}/export", params={"format": "coco", "exclude_class": ["lane"]}
    )

    assert launched.status_code == 202, launched.text
    job_id = launched.json()["id"]
    assert _payload(tmp_path, job_id)["class_selection"] == {"include": [], "exclude": ["lane"]}
    artifact = client.get(f"/background-jobs/{job_id}/artifact")
    with zipfile.ZipFile(io.BytesIO(artifact.content)) as archive:
        report = json.loads(archive.read(EXPORT_REPORT_FILENAME))
    assert report["report_version"] == 5
    assert report["class_selection"]["exclude"] == ["lane"]
    assert report["class_selection"]["exported_classes"] == ["sign"]


def test_an_export_of_every_class_queues_the_payload_it_always_did(
    client: TestClient, release: str, tmp_path: Path
) -> None:
    launched = client.post(f"/releases/{release}/export", params={"format": "coco"})

    assert "class_selection" not in _payload(tmp_path, launched.json()["id"])


@pytest.mark.parametrize(
    "params",
    [
        {"include_class": "sign", "exclude_class": "lane"},
        {"exclude_class": "no-such-class"},
        {"exclude_class": ["sign", "lane"]},
        {"include_class": " "},
    ],
    ids=["both", "not-frozen", "none-left", "blank"],
)
def test_a_selection_the_release_cannot_take_is_422_before_any_job_exists(
    client: TestClient, release: str, tmp_path: Path, params: dict
) -> None:
    exported = client.post(f"/releases/{release}/export", params={"format": "coco", **params})
    checked = client.get(
        f"/releases/{release}/export-compatibility", params={"format": "coco", **params}
    )
    assessed = client.post(
        f"/releases/{release}/recipe-assessment",
        params={"format": "coco", **params},
        json=LETTERBOX,
    )

    for response in (exported, checked, assessed):
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "INVALID_CLASS_SELECTION"
    assert _export_jobs(client) == []
    assert not (tmp_path / "ws" / "exports").exists()


def test_the_assessment_judges_only_the_selected_classes(client: TestClient, release: str) -> None:
    url = f"/releases/{release}/recipe-assessment"

    whole = client.post(url, params={"format": "coco"}, json=LETTERBOX).json()
    narrowed = client.post(
        url, params={"format": "coco", "include_class": "sign"}, json=LETTERBOX
    ).json()

    assert {one["label_class"] for one in whole["resolution"]} == {"sign", "lane"}
    assert {one["label_class"] for one in narrowed["resolution"]} == {"sign"}
