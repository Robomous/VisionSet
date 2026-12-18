"""The quality report over HTTP: its shape, its refusals, and that asking never changes anything."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import promoted_dataset
from tests.server._jobs import InlineDispatcher


@pytest.fixture()
def runner() -> InlineDispatcher:
    return InlineDispatcher()


@pytest.fixture()
def client(tmp_path: Path, runner: InlineDispatcher) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=runner) as made:
        yield made


@pytest.fixture()
def dataset(client: TestClient, tmp_path: Path, runner: InlineDispatcher) -> str:
    return promoted_dataset(client, runner, tmp_path)


@pytest.fixture()
def release(client: TestClient, dataset: str) -> str:
    return str(client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"])


def test_a_dataset_report_has_the_documented_shape(client: TestClient, dataset: str) -> None:
    response = client.get(f"/datasets/{dataset}/quality")

    assert response.status_code == 200
    body = response.json()
    assert body["version"] == 1
    assert body["scope"] == "draft"
    assert body["subject_id"] == dataset
    assert body["assets"] == 3
    assert body["counts"]["blocking"] == 0
    assert [one["code"] for one in body["issues"]] == ["CLASS_WITHOUT_EXAMPLES"]
    assert body["class_counts"] == [{"label_class": "sign", "annotations": 3, "assets": 3}]
    assert body["limits"] == {"evidence_per_issue": 20}
    assert body["truncated"] is False
    assert body["format"] is None and body["target"] is None


def test_asking_twice_gives_the_same_bytes(client: TestClient, dataset: str) -> None:
    first = client.get(f"/datasets/{dataset}/quality").content
    second = client.get(f"/datasets/{dataset}/quality").content

    assert first == second


def test_an_unknown_dataset_or_release_is_404(client: TestClient) -> None:
    assert client.get(f"/datasets/{uuid4()}/quality").status_code == 404
    missing = client.get(f"/releases/{uuid4()}/quality")
    assert missing.status_code == 404
    assert missing.json()["code"] == "RELEASE_NOT_FOUND"


def test_a_release_report_names_the_missing_split_as_info(client: TestClient, release: str) -> None:
    body = client.get(f"/releases/{release}/quality").json()

    assert body["scope"] == "release"
    assert body["subject_id"] == release
    split = [one for one in body["issues"] if one["code"] == "SPLIT_NOT_DEFINED"]
    assert [(one["severity"], one["enforced"], one["guard"]) for one in split] == [
        ("info", False, None)
    ]


def test_a_format_makes_it_a_target_report(client: TestClient, release: str) -> None:
    body = client.get(f"/releases/{release}/quality", params={"format": "coco"}).json()

    assert body["scope"] == "target"
    assert body["format"] == "coco"


def test_a_format_and_a_target_together_are_refused(client: TestClient, release: str) -> None:
    response = client.get(
        f"/releases/{release}/quality", params={"format": "coco", "target": "yolov10"}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_an_unknown_format_is_404_with_its_own_code(client: TestClient, release: str) -> None:
    response = client.get(f"/releases/{release}/quality", params={"format": "no-such-format"})

    assert response.status_code == 404
    assert response.json()["code"] == "EXPORT_FORMAT_NOT_FOUND"


def test_asking_never_changes_the_release(client: TestClient, release: str) -> None:
    before = client.get(f"/releases/{release}/manifest").content
    row = client.get(f"/releases/{release}").json()

    client.get(f"/releases/{release}/quality", params={"format": "coco"})

    assert client.get(f"/releases/{release}/manifest").content == before
    assert client.get(f"/releases/{release}").json() == row


def _members(client: TestClient, dataset: str) -> list[str]:
    return [one["id"] for one in client.get(f"/datasets/{dataset}/assets").json()["items"]]


def test_a_review_queue_ranks_candidates_and_writes_nothing(
    client: TestClient, dataset: str
) -> None:
    first, second, _ = _members(client, dataset)
    suspects = client.post(f"/datasets/{dataset}/suspect-annotations", json={"predictions": []})
    changes = client.get(f"/datasets/{dataset}/changes").content
    body = {
        "candidates": [
            {"key": "a", "kind": "custom", "unit_id": first, "label_class": "sign"},
            {
                "key": "b",
                "kind": "custom",
                "unit_id": second,
                "label_class": "sign",
                "disagreement": 0.9,
            },
        ],
        "suspect_report": suspects.json(),
        "reviewed": ["a"],
    }

    response = client.post(f"/datasets/{dataset}/review-queue", json=body, params={"seed": 3})

    assert response.status_code == 200
    queue = response.json()
    assert [one["key"] for one in queue["items"]] == ["b"]
    assert queue["reviewed_excluded"] == 1
    assert queue["parameters"]["seed"] == 3
    assert [one["name"] for one in queue["sources"]] == ["suspect_annotations"]
    reopened = client.post(
        f"/datasets/{dataset}/review-queue", json={**body, "reopen": ["a"]}
    ).json()
    assert {one["key"]: one["reopened"] for one in reopened["items"]} == {"a": True, "b": False}
    assert client.get(f"/datasets/{dataset}/changes").content == changes


@pytest.mark.parametrize(
    "body",
    [
        {"reopen": ["never-reviewed"]},
        {"suspect_report": {"version": 1}},
        {"missing_report": {"subject_id": "x"}},
    ],
    ids=["reopen-not-reviewed", "malformed-suspect-report", "malformed-missing-report"],
)
def test_review_queue_evidence_that_does_not_validate_is_422(
    client: TestClient, dataset: str, body: dict[str, object]
) -> None:
    response = client.post(f"/datasets/{dataset}/review-queue", json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_an_unknown_review_queue_dataset_is_404(client: TestClient) -> None:
    response = client.post(f"/datasets/{uuid4()}/review-queue", json={})

    assert response.status_code == 404
    assert response.json()["code"] == "DATASET_NOT_FOUND"
