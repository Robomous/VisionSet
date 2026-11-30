"""The startup sweep removes a killed writer's temporaries and nothing else."""

from __future__ import annotations

import os
import time
from pathlib import Path

from visionset.jobs.sweep import STALE_AFTER_S, sweep_stale_temporaries
from visionset.kernel.adapters.filesystem_blob_store import TEMP_PREFIX
from visionset.kernel.services import WorkspaceService
from visionset.server.dependencies import DispatcherHandle, WorkspaceHandle

_OLD = 3 * STALE_AFTER_S


def _age(path: Path, seconds: float) -> None:
    moment = time.time() - seconds
    os.utime(path, (moment, moment))


def _populate(root: Path) -> dict[str, Path]:
    blobs = root / "blobs"
    release = root / "exports" / "r1"
    final_blob = blobs / "ab" / "cd" / ("abcd" + "0" * 60)
    final_blob.parent.mkdir(parents=True)
    final_blob.write_bytes(b"final")
    release.mkdir(parents=True)
    (release / "yolo").mkdir()
    (release / "yolo.zip").write_bytes(b"zip")
    entries = {
        "final_blob": final_blob,
        "stale_blob_tmp": blobs / f"{TEMP_PREFIX}abcd1234",
        "fresh_blob_tmp": blobs / f"{TEMP_PREFIX}wxyz9876",
        "stale_export_tmp": release / f".tmp-yolo-{'a' * 32}",
        "stale_export_zip": release / f".tmp-yolo-{'a' * 32}.zip",
        "fresh_export_tmp": release / f".tmp-yolo-{'b' * 32}",
        "final_export": release / "yolo",
        "final_zip": release / "yolo.zip",
        "upload_staging": root / "uploads" / ".staging-old",
    }
    for key in ("stale_blob_tmp", "fresh_blob_tmp"):
        entries[key].write_bytes(b"x")
    for key in ("stale_export_tmp", "fresh_export_tmp", "upload_staging"):
        entries[key].mkdir(parents=True)
    entries["stale_export_zip"].write_bytes(b"x")
    for key in ("final_blob", "stale_blob_tmp", "stale_export_tmp", "stale_export_zip"):
        _age(entries[key], _OLD)
    _age(entries["final_zip"], _OLD)
    _age(entries["upload_staging"], _OLD)
    return entries


def test_stale_temporaries_go_and_everything_else_stays(tmp_path: Path) -> None:
    entries = _populate(tmp_path)

    removed = sweep_stale_temporaries(tmp_path)

    assert removed == 3
    gone = {"stale_blob_tmp", "stale_export_tmp", "stale_export_zip"}
    for name, path in entries.items():
        assert path.exists() is (name not in gone), name


def test_a_workspace_without_exports_or_blobs_is_not_an_error(tmp_path: Path) -> None:
    (tmp_path / "blobs").mkdir()

    assert sweep_stale_temporaries(tmp_path) == 0


def test_starting_the_dispatcher_sweeps_the_workspace(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    entries = _populate(root)
    handle = WorkspaceHandle(lambda: WorkspaceService.open(root))
    dispatcher = DispatcherHandle(handle)

    dispatcher.start()
    try:
        assert not entries["stale_blob_tmp"].exists()
        assert not entries["stale_export_tmp"].exists()
        assert entries["fresh_blob_tmp"].exists()
        assert entries["final_blob"].exists()
    finally:
        dispatcher.stop()
        handle.close()
