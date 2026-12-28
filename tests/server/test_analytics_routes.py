"""Dataset analytics over HTTP: the catalogue, a query per scope, selections, and the refusals."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import promoted_dataset
from tests.server._jobs import InlineDispatcher

from visionset.kernel.domain import AnalyticsMetric, decode_token, encode_token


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


def test_the_catalogue_lists_every_metric(client: TestClient, dataset: str) -> None:
    response = client.get(f"/datasets/{dataset}/analytics/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == len(AnalyticsMetric)
    served = {item["name"]: item["available"] for item in body["items"]}
    built = {
        "class_counts",
        "class_distribution",
        "split_breakdown",
        "image_dimensions",
        "object_count_histogram",
        "spatial_distribution",
        "geometry_distribution",
        "quality_issue_counts",
        "split_leakage",
        "diversity",
        "label_verification",
        "confidence_distribution",
        "review_queue",
        "image_quality_distribution",
        "embedding_score_distribution",
        "review_status_breakdown",
        "reviewed_negatives",
    }
    assert served == {metric.value: metric.value in built for metric in AnalyticsMetric}
    assert client.get(f"/datasets/{uuid4()}/analytics/metrics").json()["code"] == (
        "DATASET_NOT_FOUND"
    )


def test_a_dataset_query_counts_and_its_selection_resolves(
    client: TestClient, dataset: str
) -> None:
    response = client.post(f"/datasets/{dataset}/analytics/query", json={"metric": "class_counts"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "available"
    assert body["scope"]["kind"] == "dataset" and body["scope"]["id"] == dataset
    assert [(b["key"], b["value"], b["assets"]) for b in body["buckets"]] == [("sign", 3, 3)]
    assert '"value":3,' in response.text
    assert body["denominator"] == {"name": "annotations", "value": 3}
    token = body["buckets"][0]["selection"]["token"]

    page = client.get(f"/analytics/selections/{token}/occurrences", params={"limit": 2})
    assert page.status_code == 200
    assert page.json()["total"] == 3 and len(page.json()["items"]) == 2
    assert page.json()["items"][0]["occurrence_id"] is None


def test_a_release_query_and_unavailable_metrics(client: TestClient, dataset: str) -> None:
    release = client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"]

    counted = client.post(f"/releases/{release}/analytics/query", json={"metric": "class_counts"})
    assert counted.json()["scope"]["evidence_revision"] == release
    assert [b["key"] for b in counted.json()["buckets"]] == ["sign"]
    later = client.post(f"/releases/{release}/analytics/query", json={"metric": "disagreement"})
    assert later.status_code == 200
    assert later.json()["status"] == "unavailable" and later.json()["reason"]
    missing = client.post(f"/releases/{uuid4()}/analytics/query", json={"metric": "class_counts"})
    assert missing.status_code == 404 and missing.json()["code"] == "RELEASE_NOT_FOUND"


def test_out_of_bounds_queries_are_422(client: TestClient, dataset: str) -> None:
    for body in (
        {"metric": "class_counts", "bins": 65},
        {"metric": "class_counts", "bins": 1},
        {"metric": "class_counts", "limit": 201},
        {"metric": "class_counts", "group_by": ["class", "split"]},
        {"metric": "class_counts", "filters": {"classes": [f"c{i}" for i in range(17)]}},
        {"metric": "class_counts", "filters": {"classes": ["x" * 256]}},
        {"metric": "nothing"},
        {"metric": "class_counts", "geometry_thresholds": {"min_relative_area": 1.1}},
        {"metric": "class_counts", "geometry_thresholds": {"max_aspect_ratio": 0.9}},
        {"metric": "class_counts", "geometry_thresholds": {"tiny": 0.1}},
    ):
        response = client.post(f"/datasets/{dataset}/analytics/query", json=body)
        assert response.status_code == 422, body
        assert response.json()["code"] == "VALIDATION_ERROR"


def test_selection_refusals(client: TestClient, dataset: str) -> None:
    body = client.post(f"/datasets/{dataset}/analytics/query", json={"metric": "class_counts"})
    token = body.json()["buckets"][0]["selection"]["token"]
    asset = client.get(f"/analytics/selections/{token}/occurrences").json()["items"][0]["asset_id"]

    bad = client.get("/analytics/selections/garbage/occurrences")
    assert bad.status_code == 422 and bad.json()["code"] == "ANALYTICS_TOKEN_INVALID"
    over = client.get(f"/analytics/selections/{token}/occurrences", params={"limit": 201})
    assert over.status_code == 422
    assert client.delete(f"/datasets/{dataset}/assets/{asset}").status_code == 204
    stale = client.get(f"/analytics/selections/{token}/occurrences")
    assert stale.status_code == 409 and stale.json()["code"] == "ANALYTICS_SELECTION_STALE"


def test_a_token_naming_the_reserved_view_scope_is_422(client: TestClient, dataset: str) -> None:
    body = client.post(f"/datasets/{dataset}/analytics/query", json={"metric": "class_counts"})
    document = decode_token(body.json()["buckets"][0]["selection"]["token"])
    assert isinstance(document, dict)
    view = encode_token({**document, "kind": "view"})

    response = client.get(f"/analytics/selections/{view}/occurrences")
    assert response.status_code == 422 and response.json()["code"] == "ANALYTICS_SCOPE_UNSUPPORTED"


def test_a_blank_class_filter_is_a_validation_error_not_a_server_error(
    client: TestClient, dataset: str
) -> None:
    release = client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"]
    lenient = TestClient(client.app, raise_server_exceptions=False, headers=client.headers)
    body = {"metric": "class_counts", "filters": {"classes": [""]}}

    for target in (f"datasets/{dataset}", f"releases/{release}"):
        response = lenient.post(f"/{target}/analytics/query", json=body)
        assert response.status_code == 422 and response.json()["code"] == "VALIDATION_ERROR"
