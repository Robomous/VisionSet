"""The readable output of the profile commands: what is unknown is never printed as zero."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from tests.cli._flow import run
from tests.fixtures.media import write_image

from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
    WorkspaceService,
)


def _workspace(tmp_path: Path) -> tuple[Path, UUID, UUID]:
    """One finished run and one queued run of the same folder, and the batch the first filled."""
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    write_image(incoming / "still.png", seed=1)
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        project = ProjectService(workspace).create("p")
        source = SourceService(workspace).register_images(project.id, incoming)
        done = IngestService(workspace).ingest(source.id, batch_name="first")
        queued = IngestService(workspace).enqueue(source.id)
    assert done.batch_id is not None
    return tmp_path / "ws", queued.id, done.batch_id


def test_an_unfinished_attempt_says_not_recorded(tmp_path: Path) -> None:
    root, queued, _ = _workspace(tmp_path)

    result = run(root, "source", "ingest-profile", str(queued))

    assert result.exit_code == 0
    assert "Items: total not recorded, new not recorded" in result.stdout
    assert "Items not recorded: not_finished" in result.stdout


def test_a_batch_profile_says_unreviewed_is_not_negative(tmp_path: Path) -> None:
    root, _, batch = _workspace(tmp_path)

    result = run(root, "batch", "profile", str(batch))

    assert result.exit_code == 0
    assert "1 unreviewed" in result.stdout
    assert "does not mean the asset holds no object" in result.stdout


@pytest.mark.parametrize(
    "argv",
    [
        ("source", "ingest-inputs", "--limit", "201"),
        ("batch", "profile", "--max-samples", "21"),
    ],
)
def test_a_parameter_out_of_bounds_is_a_usage_error(tmp_path: Path, argv: tuple[str, ...]) -> None:
    root, queued, _ = _workspace(tmp_path)

    assert run(root, *argv, str(queued)).exit_code == 2
