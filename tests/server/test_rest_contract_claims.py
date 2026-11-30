"""REST contract claims from `docs/content/api.md` and `auth.md` that had no test of their own."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import api_client, api_workspace, served_app
from tests.server._jobs import ManualDispatcher
from tests.server._openapi import PUBLIC_OPERATIONS, operations

from visionset.server.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
REGENERATE = "uv run python scripts/export_openapi.py"
PATH_PARAMETER = re.compile(r"\{[^}]+\}")
SUCCESS_STATUSES = {"200", "201", "202", "204"}
DELETE_WITH_A_BODY = {("/batches/{batch_id}/assets", "delete")}


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws") as made:
        yield made


@pytest.fixture()
def anonymous(tmp_path: Path) -> Iterator[TestClient]:
    root = tmp_path / "ws"
    api_workspace(root)
    with TestClient(served_app(root, dispatcher=ManualDispatcher())) as made:
        yield made


def success_statuses(operation: dict[str, Any]) -> set[str]:
    return {code for code in operation["responses"] if code.startswith("2")}


def test_the_committed_openapi_json_is_what_the_application_generates() -> None:
    committed = json.loads((REPO_ROOT / "openapi.json").read_text())

    assert committed == app.openapi(), f"openapi.json is stale; run `{REGENERATE}` and commit it"


@pytest.mark.parametrize("path", ["/health", "/openapi.json", "/docs", "/redoc"])
def test_the_public_surface_answers_without_a_token(anonymous: TestClient, path: str) -> None:
    assert anonymous.get(path).status_code == 200


def test_every_other_documented_operation_answers_401_without_a_token(
    anonymous: TestClient,
) -> None:
    refused = 0
    for path, method, _ in operations(app.openapi()):
        if (path, method) in PUBLIC_OPERATIONS:
            continue
        url = PATH_PARAMETER.sub(str(uuid4()), path)
        response = anonymous.request(method.upper(), url)
        assert response.status_code == 401, (
            f"{method.upper()} {path} answered {response.status_code}"
        )
        assert response.headers["www-authenticate"] == "Bearer"
        refused += 1
    assert refused > 50


def test_the_documented_success_statuses_follow_the_convention() -> None:
    for path, method, operation in operations(app.openapi()):
        where = f"{method.upper()} {path}"
        statuses = success_statuses(operation)
        assert statuses and statuses <= SUCCESS_STATUSES, where
        if method in {"get", "put", "patch"}:
            assert statuses == {"200"}, where
        if "201" in statuses or "202" in statuses:
            assert method == "post", where
        if "204" in statuses:
            assert method == "delete", where
        if method == "delete" and (path, method) not in DELETE_WITH_A_BODY:
            assert statuses == {"204"}, where


def test_create_read_update_and_delete_answer_201_200_200_204(client: TestClient) -> None:
    created = client.post("/projects", json={"name": "road-signs"})
    project = created.json()["id"]
    read = client.get(f"/projects/{project}")
    updated = client.patch(f"/projects/{project}", json={"name": "street-signs"})
    deleted = client.delete(f"/projects/{project}", params={"confirm": "true"})

    assert [r.status_code for r in (created, read, updated, deleted)] == [201, 200, 200, 204]
    assert deleted.content == b""


def test_deferred_work_answers_202_with_the_job_row_already_written(tmp_path: Path) -> None:
    runner = ManualDispatcher()
    with api_client(tmp_path / "ws", dispatcher=runner) as client:
        project = client.post("/projects", json={"name": "road-signs"}).json()["id"]
        image = write_image(tmp_path / "made" / "a.png", seed=1)
        source = client.post(
            f"/projects/{project}/sources/images",
            files=[("files", ("a.png", image.read_bytes(), "image/png"))],
        ).json()["id"]

        launched = client.post(f"/sources/{source}/ingest-jobs")
        polled = client.get(f"/ingest-jobs/{launched.json()['id']}")

    assert launched.status_code == 202
    assert polled.status_code == 200
    assert polled.json()["id"] == launched.json()["id"]


def test_a_source_that_is_not_the_projects_is_404_rather_than_an_empty_page(
    client: TestClient, tmp_path: Path
) -> None:
    mine = client.post("/projects", json={"name": "mine"}).json()["id"]
    other = client.post("/projects", json={"name": "other"}).json()["id"]
    image = write_image(tmp_path / "made" / "a.png", seed=1)
    foreign = client.post(
        f"/projects/{other}/sources/images",
        files=[("files", ("a.png", image.read_bytes(), "image/png"))],
    ).json()["id"]

    for source in (foreign, str(uuid4())):
        response = client.get(f"/projects/{mine}/assets", params={"source_id": source})
        assert response.status_code == 404, response.text
        assert response.json()["code"] == "SOURCE_NOT_FOUND"
