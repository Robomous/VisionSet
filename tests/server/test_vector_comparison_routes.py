"""The vector-comparison launch and its status over HTTP."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.server._api import TOKEN_NAME, served_app
from tests.server._jobs import ManualDispatcher
from tests.surfaces import _world
from tests.surfaces.families.analytics import seeded_with_vectors

from visionset.kernel.services import TokenService, WorkspaceService, vector_comparison_service

STATUS = "/analytics/vector-comparison"
LAUNCH = "/analytics/vector-comparison-jobs"


@pytest.fixture()
def world(tmp_path: Path) -> _world.World:
    made = _world.build(tmp_path / "ws", "promoted")
    seeded_with_vectors(made)
    return made


def _client(world: _world.World, runner: ManualDispatcher) -> TestClient:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create(TOKEN_NAME).secret
    return TestClient(
        served_app(world.root, dispatcher=runner), headers={"Authorization": f"Bearer {secret}"}
    )


def test_a_launch_is_202_joins_a_live_run_and_the_status_follows_it(world: _world.World) -> None:
    runner = ManualDispatcher()
    scope = {"kind": "dataset", "id": str(world.dataset_id)}
    asked = {"scope_kind": "dataset", "scope_id": scope["id"], "embedding_model": "curated"}
    with _client(world, runner) as client:
        before = client.get(STATUS, params=asked).json()
        assert (before["scope"], before["vectors"], before["max_vectors"]) == (scope, 3, 10_000)
        assert (before["compared"], before["job"]) == (False, None)
        assert client.get("/background-jobs").json()["total"] == 0

        wakes = runner.wakes
        launched = client.post(LAUNCH, json={"scope": scope, "embedding_model": "curated"})
        assert launched.status_code == 202
        job = launched.json()
        assert job["type"] == "analytics.compare_vectors"
        assert launched.headers["location"] == f"/background-jobs/{job['id']}"
        assert runner.wakes == wakes + 1
        assert client.post(LAUNCH, json={"scope": scope}).json()["id"] == job["id"]
        assert client.get(STATUS, params=asked).json()["job"]["state"] == "queued"

        runner.run()
        after = client.get(STATUS, params=asked).json()
        assert after["compared"] is True
        assert (after["job"]["id"], after["job"]["state"]) == (job["id"], "succeeded")


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("dataset", 404, "DATASET_NOT_FOUND"),
        ("release", 404, "RELEASE_NOT_FOUND"),
        ("view", 422, "ANALYTICS_SCOPE_UNSUPPORTED"),
        ("ingest", 422, "VALIDATION_ERROR"),
    ],
)
def test_a_scope_that_cannot_be_compared_is_refused_and_queues_nothing(
    world: _world.World, kind: str, status: int, code: str
) -> None:
    scope = {"kind": kind, "id": str(uuid4())}
    with _client(world, ManualDispatcher()) as client:
        for response in (
            client.get(STATUS, params={"scope_kind": kind, "scope_id": scope["id"]}),
            client.post(LAUNCH, json={"scope": scope}),
        ):
            assert (response.status_code, response.json()["code"]) == (status, code)
        assert client.get("/background-jobs").json()["total"] == 0


def test_more_vectors_than_a_comparison_takes_are_422_and_queue_nothing(
    world: _world.World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vector_comparison_service, "ANALYTICS_MAX_BACKGROUND_VECTORS", 2)
    with _client(world, ManualDispatcher()) as client:
        scope = {"kind": "dataset", "id": str(world.dataset_id)}
        refused = client.post(LAUNCH, json={"scope": scope})
        assert (refused.status_code, refused.json()["code"]) == (422, "EMBEDDING_INVALID")
        assert client.get("/background-jobs").json()["total"] == 0
