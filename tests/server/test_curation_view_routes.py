"""Saved curation views over HTTP: the round trip, the review status, the window and the refusals.

Behavior shared with the CLI and MCP is held in ``tests/surfaces/families/curation.py``; this
file holds what only the HTTP transport decides.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._flow import promoted_dataset
from tests.server._jobs import InlineDispatcher


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=InlineDispatcher()) as made:
        yield made


@pytest.fixture()
def views(client: TestClient, tmp_path: Path) -> tuple[str, dict[str, Any]]:
    dataset = promoted_dataset(client, InlineDispatcher(), tmp_path)
    project = client.get(f"/datasets/{dataset}").json()["project_id"]
    spec = {
        "kind": "analytics_selection",
        "scope": {"kind": "dataset", "id": dataset},
        "parameters": {"metric": "class_counts"},
    }
    return f"/projects/{project}/curation-views", spec


def test_a_frozen_view_round_trips_and_reviews_without_writing_elsewhere(
    client: TestClient, views: tuple[str, dict[str, Any]]
) -> None:
    path, spec = views
    created = client.post(path, json={"name": "signs", "mode": "frozen", "spec": spec})
    assert created.status_code == 201, created.text
    stored = created.json()["revision"]["spec"]
    again = client.post(path, json={"name": "again", "spec": stored})
    assert again.json()["revision"]["spec_digest"] == created.json()["revision"]["spec_digest"]

    shown = client.get(f"{path}/signs").json()
    assert (shown["freshness"], shown["total"]) == ("fresh", 3)
    key = shown["items"][0]["key"]
    marked = client.post(f"{path}/signs/item-status", json={"key": key, "status": "reviewed"})
    assert marked.status_code == 200 and marked.json()["status"] == "reviewed"
    reviewed = client.get(f"{path}/signs", params={"status": "reviewed"}).json()
    assert [one["key"] for one in reviewed["items"]] == [key]
    assert reviewed["counts"] == {"pending": 2, "reviewed": 1, "skipped": 0}

    assert client.post(f"{path}/signs/run").json()["code"] == "CURATION_VIEW_FROZEN"
    assert client.post(f"{path}/signs/freeze").json()["revision"]["number"] == 2
    assert client.delete(f"{path}/signs").status_code == 204
    assert [one["name"] for one in client.get(path).json()["items"]] == ["again"]


def test_a_window_out_of_bounds_is_a_validation_error(
    client: TestClient, views: tuple[str, dict[str, Any]]
) -> None:
    path, spec = views
    client.post(path, json={"name": "signs", "spec": spec})
    windows: list[dict[str, Any]] = [
        {"limit": 0},
        {"limit": 501},
        {"offset": -1},
        {"revision": 0},
        {"status": "done"},
    ]
    for params in windows:
        answer = client.get(f"{path}/signs", params=params)
        assert (answer.status_code, answer.json()["code"]) == (422, "VALIDATION_ERROR"), params


def test_a_body_the_wire_refuses_and_a_spec_the_kind_refuses_are_both_422(
    client: TestClient, views: tuple[str, dict[str, Any]]
) -> None:
    path, spec = views
    unknown_field = client.post(path, json={"name": "x", "spec": {**spec, "extra": 1}})
    refused_kind = client.post(path, json={"name": "x", "spec": {**spec, "kind": "review_queue"}})
    empty_key = client.post(f"{path}/x/item-status", json={"key": "", "status": "reviewed"})

    assert (unknown_field.status_code, unknown_field.json()["code"]) == (422, "VALIDATION_ERROR")
    assert (refused_kind.status_code, refused_kind.json()["code"]) == (
        422,
        "CURATION_VIEW_SPEC_INVALID",
    )
    assert empty_key.status_code == 422
    assert client.get(path).json()["total"] == 0


def test_a_vector_kind_reads_the_curated_model_without_being_told(
    client: TestClient, views: tuple[str, dict[str, Any]]
) -> None:
    path, spec = views
    body = {"kind": "near_duplicates", "scope": spec["scope"]}

    created = client.post(path, json={"name": "dups", "spec": body}).json()

    assert created["revision"]["spec"]["embedding_model"]["model_id"]
    assert created["revision"]["evidence"] is None
    shown = client.get(f"{path}/dups").json()
    assert shown["freshness"] == "missing"
    assert [one["component"] for one in shown["evidence"]] == ["scope", "algorithm", "vectors"]
