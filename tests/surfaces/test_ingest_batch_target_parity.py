"""Naming both an existing batch and a new one is refused alike at every door, before any run."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.cli._flow import usage_error
from tests.fixtures.media import write_images
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import PROJECT, World, build

from visionset.kernel.services import (
    IngestService,
    SourceService,
    TokenService,
    WorkspaceService,
)


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "drop"
    folder.mkdir()
    write_images(folder, count=2)
    return folder


def _runs(world: World) -> int:
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        sources = SourceService(workspace).list(world.project_id)
        return sum(len(IngestService(workspace).list(source.id)) for source in sources)


def test_rest_answers_422_validation_error_and_writes_no_run(tmp_path: Path) -> None:
    world = build(tmp_path / "ws", "open")
    before = _runs(world)
    folder = _folder(tmp_path)
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
        source = SourceService(workspace).register_images(world.project_id, folder)
    with TestClient(served_app(world.root), headers={"Authorization": f"Bearer {secret}"}) as c:
        answer = c.post(
            f"/sources/{source.id}/ingest-jobs",
            json={"batch_id": str(world.batch_id), "batch_name": "other"},
        )

    assert answer.status_code == 422
    assert answer.json()["code"] == "VALIDATION_ERROR"
    assert _runs(world) == before


def test_mcp_answers_the_same_code_and_writes_no_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = build(tmp_path / "ws", "open")
    before = _runs(world)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    result = call(
        "ingest",
        project=PROJECT,
        path=str(_folder(tmp_path)),
        batch_id=str(world.batch_id),
        batch_name="other",
    )

    assert result.structured_content is not None
    assert result.structured_content["error"]["code"] == "VALIDATION_ERROR"
    assert _runs(world) == before


def test_the_cli_is_a_usage_error_and_writes_no_run(tmp_path: Path) -> None:
    world = build(tmp_path / "ws", "open")
    before = _runs(world)

    result = cli_run(
        world.root,
        "ingest",
        str(_folder(tmp_path)),
        "-p",
        PROJECT,
        "--batch-id",
        str(world.batch_id),
        "--batch-name",
        "other",
    )

    assert result.exit_code == 2
    assert "give one, not both" in usage_error(result)
    assert _runs(world) == before


def test_the_kernel_refuses_it_before_it_writes_a_row(tmp_path: Path) -> None:
    world = build(tmp_path / "ws", "open")
    before = _runs(world)
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_images(world.project_id, _folder(tmp_path))
        with pytest.raises(ValueError, match="give one, not both"):
            IngestService(workspace).enqueue(source.id, batch_id=uuid4(), batch_name="other")
    assert _runs(world) == before
