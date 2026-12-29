"""The answer refresh over HTTP: its launch and status, and what a promotion queues."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_refresh import _more
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_annotation_conformance import Fixture
from tests.server._api import TOKEN_NAME, served_app
from tests.server._jobs import ManualDispatcher

from visionset.jobs.context import close_workspaces
from visionset.kernel.services import (
    AnalyticsRefreshService,
    TokenService,
    analytics_refresh_service,
)


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made, _ = _seeded(tmp_path)
    yield made
    close_workspaces()
    made.workspace.close()


@pytest.fixture
def runner() -> ManualDispatcher:
    return ManualDispatcher()


@pytest.fixture
def client(fixture: Fixture, runner: ManualDispatcher) -> Iterator[TestClient]:
    secret = TokenService(fixture.workspace).create(TOKEN_NAME).secret
    with TestClient(
        served_app(fixture.workspace.root, dispatcher=runner),
        headers={"Authorization": f"Bearer {secret}"},
    ) as made:
        yield made


def _jobs(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/background-jobs").json()["items"]


def _counts(client: TestClient, dataset_id: UUID) -> list[tuple[str, float]]:
    body = {"metric": "class_counts"}
    answered = client.post(f"/datasets/{dataset_id}/analytics/query", json=body)
    assert answered.status_code == 200, answered.text
    return [(one["key"], one["value"]) for one in answered.json()["buckets"]]


_AFTER = [("lane", 2), ("sign", 3), ("tag", 1)]


def test_a_launch_is_202_joins_a_queued_one_and_the_status_follows_it(
    fixture: Fixture, client: TestClient, runner: ManualDispatcher
) -> None:
    url = f"/datasets/{fixture.dataset_id}"
    before = client.get(f"{url}/analytics-refresh").json()
    assert (before["kept"], before["current"], before["computed_at"], before["job"]) == (
        0,
        False,
        None,
        None,
    )
    assert _jobs(client) == []

    wakes = runner.wakes
    launched = client.post(f"{url}/analytics-refresh-jobs")
    assert launched.status_code == 202
    job = launched.json()
    assert job["type"] == "analytics.refresh_answers"
    assert launched.headers["location"] == f"/background-jobs/{job['id']}"
    assert runner.wakes == wakes + 1
    assert client.post(f"{url}/analytics-refresh-jobs").json()["id"] == job["id"]

    runner.run()
    after = client.get(f"{url}/analytics-refresh").json()
    assert (after["kept"], after["current"]) == (after["answers"], True)
    assert after["computed_at"] is not None
    assert (after["job"]["id"], after["job"]["state"]) == (job["id"], "succeeded")


@pytest.mark.parametrize(
    ("method", "path"), [("GET", "analytics-refresh"), ("POST", "analytics-refresh-jobs")]
)
def test_an_unknown_dataset_is_404_and_queues_nothing(
    client: TestClient, method: str, path: str
) -> None:
    response = client.request(method, f"/datasets/{uuid4()}/{path}")
    assert (response.status_code, response.json()["code"]) == (404, "DATASET_NOT_FOUND")
    assert _jobs(client) == []


def test_a_promotion_queues_one_refresh_and_one_that_adds_nothing_queues_none(
    fixture: Fixture, client: TestClient, runner: ManualDispatcher, tmp_path: Path
) -> None:
    batch_id, _ = _more(fixture, tmp_path)

    wakes = runner.wakes
    promoted = client.post(f"/batches/{batch_id}/promote")
    assert (promoted.status_code, promoted.json()["total"]) == (200, 1)
    (job,) = _jobs(client)
    assert (job["type"], job["state"]) == ("analytics.refresh_answers", "queued")
    assert runner.wakes == wakes + 1

    runner.run()
    assert client.post(f"/batches/{batch_id}/promote").json()["total"] == 0
    assert [one["id"] for one in _jobs(client)] == [job["id"]]


def test_a_query_after_the_promotions_refresh_reads_no_labels(
    fixture: Fixture, client: TestClient, runner: ManualDispatcher, tmp_path: Path
) -> None:
    batch_id, _ = _more(fixture, tmp_path)
    client.post(f"/batches/{batch_id}/promote")
    runner.run()
    (job,) = _jobs(client)
    assert job["state"] == "succeeded", job

    with executed_statements() as statements:
        assert _counts(client, fixture.dataset_id) == _AFTER

    assert statements
    assert not [one for one in statements if "annotation" in one or "dataset_member" in one]


def test_a_refresh_that_cannot_be_queued_changes_nothing_about_the_promotion(
    fixture: Fixture,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    batch_id, _ = _more(fixture, tmp_path)

    def broken(self: AnalyticsRefreshService, dataset_id: UUID) -> None:
        raise OSError("no room")

    monkeypatch.setattr(AnalyticsRefreshService, "launch", broken)

    promoted = client.post(f"/batches/{batch_id}/promote")

    assert (promoted.status_code, promoted.json()["total"]) == (200, 1)
    assert client.get(f"/batches/{batch_id}").json()["promoted_asset_count"] == 1
    assert _jobs(client) == []
    assert "could not queue an analytics refresh" in caplog.text
    assert _counts(client, fixture.dataset_id) == _AFTER


@pytest.mark.parametrize("ending", ["cancelled", "failed"])
def test_a_refresh_that_does_not_succeed_leaves_the_promotion_and_queries_right(
    fixture: Fixture,
    client: TestClient,
    runner: ManualDispatcher,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ending: str,
) -> None:
    batch_id, _ = _more(fixture, tmp_path)
    promoted = client.post(f"/batches/{batch_id}/promote")
    (job,) = _jobs(client)
    if ending == "cancelled":
        assert client.post(f"/background-jobs/{job['id']}/cancel").status_code == 200
    else:

        def broken(*args: Any) -> None:
            raise RuntimeError("broken")

        monkeypatch.setattr(analytics_refresh_service, "_measured", broken)

    runner.run()

    assert client.get(f"/background-jobs/{job['id']}").json()["state"] == ending
    assert client.get(f"/datasets/{fixture.dataset_id}/analytics-refresh").json()["kept"] == 0
    assert promoted.json()["total"] == 1
    assert client.get(f"/batches/{batch_id}").json()["promoted_asset_count"] == 1
    assert _counts(client, fixture.dataset_id) == _AFTER
