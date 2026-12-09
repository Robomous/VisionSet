"""An inline export is one ``export.release`` row, settled as the export ended."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.server._exports import WritingExporter
from tests.surfaces._world import World, build

from visionset.jobs import export
from visionset.jobs.inline import Surface, recorded_export
from visionset.kernel.domain import BackgroundJob, BackgroundJobState
from visionset.kernel.services import ReleaseService, WorkspaceService


class ReadingExporter(WritingExporter):
    """Reads every image, so the export has started before it ends."""

    def __init__(self, outcome: BaseException | None = None) -> None:
        self.outcome = outcome

    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any, **rest: Any) -> None:
        for asset in manifest.assets:
            content(asset.content_hash).close()
        if self.outcome is not None:
            raise self.outcome
        super().export(release, manifest, dest, content=content)


@pytest.fixture()
def world(tmp_path: Path) -> World:
    return build(tmp_path / "ws", "released")


def _run(world: World, tmp_path: Path, plugin: ReadingExporter, dest: str = "out") -> None:
    with WorkspaceService.open(world.root) as workspace:
        assert world.release_id is not None
        payload = export.payload_for(
            world.release_id, plugin.format_name, target=None, allow_lossy=False
        )
        with recorded_export(Surface.CLI, workspace, payload) as recorded:
            result = ReleaseService(workspace).export(
                world.release_id,
                plugin,
                tmp_path / dest,
                checkpoint=recorded.checkpoint,
            )
            recorded.finished(result)


def _rows(world: World) -> list[BackgroundJob]:
    with WorkspaceService.open(world.root) as workspace:
        return workspace.job_queue.list(types={export.JOB_TYPE})


def test_a_succeeded_export_is_one_row_without_an_archive(world: World, tmp_path: Path) -> None:
    _run(world, tmp_path, ReadingExporter())

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.SUCCEEDED
    assert row.idempotent is False
    assert row.payload["release_id"] == str(world.release_id)
    assert row.result["format"] == "writing"
    assert row.result["file_count"] == 2
    assert "archive" not in row.result
    assert row.processed == row.total == 2


def test_a_failure_after_the_first_read_settles_the_row_failed_with_its_code(
    world: World, tmp_path: Path
) -> None:
    with pytest.raises(OSError, match="boom"):
        _run(world, tmp_path, ReadingExporter(OSError("boom")))

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.FAILED
    assert row.error is not None
    assert "boom" in row.error
    assert row.result == {}


def test_an_interrupt_settles_the_row_cancelled(world: World, tmp_path: Path) -> None:
    with pytest.raises(KeyboardInterrupt):
        _run(world, tmp_path, ReadingExporter(KeyboardInterrupt()))

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.CANCELLED


def test_a_refusal_before_the_first_read_writes_no_row(world: World, tmp_path: Path) -> None:
    (tmp_path / "taken").write_text("a file, not a directory")

    with pytest.raises(Exception, match="taken"):
        _run(world, tmp_path, ReadingExporter(), dest="taken")

    assert _rows(world) == []
