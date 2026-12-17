"""The installed wheel upgrades workspaces the releases wrote, and the backup restores them (#1867).

Each released fixture is written to disk by the test, opened by the wheel's own interpreter in
isolated mode, and judged by what is left on disk, read with the standard library: both version
markers, every row, every blob's hash and the schema's constraints, against a workspace the
wheel's own ``init`` created.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from tests.fixtures import workspace_state as state
from tests.fixtures.released_workspaces import ReleasedWorkspace, released_workspaces
from tests.packaging._wheel import clean_env, interpreter, wheel_path

from visionset.kernel.adapters import revisions

wheel_path()

HEAD, HEAD_FORMAT = revisions.FORMATS[-1]
HEAD_MARKERS = ([(HEAD,)], [(1, HEAD_FORMAT)])

FIXTURES = {fixture.tag: fixture for fixture in released_workspaces()}
CUTOVER = [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.1.0", "v0.2.0")]

PROBE = """
import json, sys
from pathlib import Path

from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)

root = Path(sys.argv[1])
restore_to = Path(sys.argv[2]) if len(sys.argv) > 2 else None


def backups():
    folder = root / BACKUPS_DIRNAME
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


with WorkspaceService.open(root) as workspace:
    opened = workspace.format_version
    (project,) = ProjectService(workspace).list()
    dataset = ProjectService(workspace).get_dataset(project.id)
    releases = ReleaseService(workspace)
    published = [
        [r.tag, r.manifest_hash, releases.verify(r.id).ok] for r in releases.list(dataset.id)
    ]
first = backups()
WorkspaceService.open(root).close()
report = {"opened": opened, "releases": published, "first": first, "second": backups()}
if restore_to is not None:
    summary = WorkspaceService.backups().restore(root / BACKUPS_DIRNAME / first[0], restore_to)
    report["restored"] = [summary.format_version, summary.migrates_on_open]
print(json.dumps(report))
"""


def _probe(installed: Path, cwd: Path, *paths: Path) -> dict[str, Any]:
    result = subprocess.run(
        [str(interpreter(installed)), "-I", "-c", PROBE, *map(str, paths)],
        cwd=cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("fixture", CUTOVER)
def test_the_installed_wheel_upgrades_a_released_workspace_and_its_backup_restores_it(
    fixture: ReleasedWorkspace, installed: Path, workspace: Path, foreign_cwd: Path, tmp_path: Path
) -> None:
    fresh = state.constraints(workspace)
    assert state.markers(workspace) == HEAD_MARKERS

    root = fixture.materialize(tmp_path / "released")
    before_dump, before_blobs = state.dump(root), state.blob_hashes(root)
    before_rows, before_columns = state.rows(root), state.columns(root)
    assert state.markers(root) == (None, [(1, fixture.format_version)])

    restored = tmp_path / "restored"
    report = _probe(installed, foreign_cwd, root, restored)

    assert report["opened"] == HEAD_FORMAT
    assert report["releases"] == [
        [r["tag"], r["manifest_hash"], True] for r in fixture.expected["releases"]
    ]
    assert state.markers(root) == HEAD_MARKERS
    assert state.rows(root, before_columns) == before_rows
    assert state.blob_hashes(root) == before_blobs
    assert state.constraints(root) == fresh
    assert state.integrity(root) == ([], [("ok",)])

    assert len(report["first"]) == 1
    assert report["first"][0].startswith(
        f"pre-migration-v{fixture.format_version}-to-v{HEAD_FORMAT}-"
    )
    assert report["second"] == report["first"], "a second open took another backup"

    assert report["restored"] == [fixture.format_version, True]
    assert state.markers(restored) == (None, [(1, fixture.format_version)])
    assert state.dump(restored) == before_dump
    assert state.blob_hashes(restored) == before_blobs

    again = _probe(installed, foreign_cwd, restored)
    assert again["opened"] == HEAD_FORMAT
    assert state.markers(restored) == HEAD_MARKERS
    assert state.rows(restored, before_columns) == before_rows
    assert state.constraints(restored) == fresh
    assert list(foreign_cwd.iterdir()) == []
