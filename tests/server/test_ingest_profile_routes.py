"""The status codes and parameter bounds of the profile routes; the figures are the kernel's."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.fixtures.media import write_image
from tests.server._api import served_app

from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
    TokenService,
    WorkspaceService,
)


@pytest.fixture
def queued(tmp_path: Path) -> Iterator[tuple[TestClient, UUID, Path]]:
    """A workspace holding one ingest job that has not run, so nothing of it is recorded."""
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    write_image(incoming / "still.png", seed=1)
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        project = ProjectService(workspace).create("p")
        source = SourceService(workspace).register_images(project.id, incoming)
        job = IngestService(workspace).enqueue(source.id)
        secret = TokenService(workspace).create("tests").secret
    client = TestClient(served_app(tmp_path / "ws"), headers={"Authorization": f"Bearer {secret}"})
    with client:
        yield client, job.id, incoming


def test_an_unrecorded_count_is_null_and_no_server_path_is_published(
    queued: tuple[TestClient, UUID, Path],
) -> None:
    client, attempt, incoming = queued

    answer = client.get(f"/ingest-attempts/{attempt}/profile")

    assert answer.status_code == 200
    items = answer.json()["items"]
    assert items["not_recorded_reason"] == "not_finished"
    assert items["total"] is None and items["new"] is None
    assert str(incoming) not in answer.text


@pytest.mark.parametrize(
    "path",
    [
        "/ingest-attempts/{id}/inputs?limit=0",
        "/ingest-attempts/{id}/inputs?limit=201",
        "/ingest-attempts/{id}/inputs?offset=-1",
        "/ingest-attempts/{id}/inputs?outcome=lost",
        "/batches/{id}/profile?max_samples=0",
        "/batches/{id}/profile?max_samples=21",
        "/batches/{id}/profile?embedding_model=mine",
    ],
)
def test_a_parameter_out_of_bounds_is_422(queued: tuple[TestClient, UUID, Path], path: str) -> None:
    client, attempt, _ = queued

    assert client.get(path.format(id=attempt)).status_code == 422


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/ingest-attempts/{id}/profile", "INGEST_JOB_NOT_FOUND"),
        ("/ingest-attempts/{id}/inputs", "INGEST_JOB_NOT_FOUND"),
        ("/batches/{id}/profile", "BATCH_NOT_FOUND"),
    ],
)
def test_an_unknown_id_is_404(queued: tuple[TestClient, UUID, Path], path: str, code: str) -> None:
    client, _, _ = queued

    answer = client.get(path.format(id=uuid4()))

    assert answer.status_code == 404
    assert answer.json()["code"] == code
