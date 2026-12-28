"""The image-measurement launch and its status over HTTP."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.kernel.test_image_measurements import _filled
from tests.kernel.test_image_signals import Trunk
from tests.server._api import TOKEN_NAME, served_app
from tests.server._jobs import ManualDispatcher

from visionset.kernel.services import TokenService


@pytest.fixture()
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    made.workspace.close()


def _client(trunk: Trunk, runner: ManualDispatcher) -> TestClient:
    secret = TokenService(trunk.workspace).create(TOKEN_NAME).secret
    return TestClient(
        served_app(trunk.workspace.root, dispatcher=runner),
        headers={"Authorization": f"Bearer {secret}"},
    )


def test_a_launch_is_202_joins_a_live_pass_and_the_status_follows_it(trunk: Trunk) -> None:
    _filled(trunk, 3)
    runner = ManualDispatcher()
    with _client(trunk, runner) as client:
        url = f"/datasets/{trunk.dataset_id}"
        before = client.get(f"{url}/image-measurements").json()
        assert (before["images"], before["measured"], before["job"]) == (3, 0, None)
        assert client.get("/background-jobs").json()["total"] == 0

        wakes = runner.wakes
        launched = client.post(f"{url}/image-measurement-jobs")
        assert launched.status_code == 202
        job = launched.json()
        assert job["type"] == "analytics.measure_images"
        assert launched.headers["location"] == f"/background-jobs/{job['id']}"
        assert runner.wakes == wakes + 1
        assert client.post(f"{url}/image-measurement-jobs").json()["id"] == job["id"]

        runner.run()
        after = client.get(f"{url}/image-measurements").json()
        assert (after["measured"], after["unmeasured"]) == (3, 0)
        assert (after["job"]["id"], after["job"]["state"]) == (job["id"], "succeeded")
        report = client.get(f"{url}/image-signals").json()
        assert report["unmeasured"] == {
            "missing_media": 0,
            "unsupported_bit_depth": 0,
            "undecodable": 0,
        }


@pytest.mark.parametrize(
    ("method", "path"), [("GET", "image-measurements"), ("POST", "image-measurement-jobs")]
)
def test_an_unknown_dataset_is_404_and_queues_nothing(trunk: Trunk, method: str, path: str) -> None:
    runner = ManualDispatcher()
    with _client(trunk, runner) as client:
        response = client.request(method, f"/datasets/{uuid4()}/{path}")
        assert (response.status_code, response.json()["code"]) == (404, "DATASET_NOT_FOUND")
        assert client.get("/background-jobs").json()["total"] == 0
