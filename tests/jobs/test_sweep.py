"""The startup sweep removes a killed writer's temporaries and nothing else."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from visionset.jobs import sweep as sweep_module
from visionset.jobs.sweep import sweep_stale_temporaries
from visionset.kernel.adapters.filesystem_blob_store import TEMP_PREFIX
from visionset.kernel.services import WorkspaceService
from visionset.server import dependencies
from visionset.server.dependencies import DispatcherHandle, WorkspaceHandle

LATER = time.time() + 5 * 86400


def _touch_at(path: Path, moment: float) -> None:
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
    _touch_at(entries["fresh_blob_tmp"], LATER)
    _touch_at(entries["fresh_export_tmp"], LATER)
    return entries


def test_stale_temporaries_go_and_everything_else_stays(tmp_path: Path) -> None:
    entries = _populate(tmp_path)

    removed = sweep_stale_temporaries(tmp_path, now=LATER)

    assert removed == 3
    gone = {"stale_blob_tmp", "stale_export_tmp", "stale_export_zip"}
    for name, path in entries.items():
        assert path.exists() is (name not in gone), name


def test_a_workspace_without_exports_or_blobs_is_not_an_error(tmp_path: Path) -> None:
    (tmp_path / "blobs").mkdir()

    assert sweep_stale_temporaries(tmp_path, now=LATER) == 0


def test_starting_the_dispatcher_sweeps_the_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    entries = _populate(root)
    later = lambda root: sweep_module.sweep_stale_temporaries(root, now=LATER)  # noqa: E731
    monkeypatch.setattr(dependencies, "sweep_stale_temporaries", later)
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


def test_a_missing_blob_directory_does_not_stop_the_export_sweep(tmp_path: Path) -> None:
    stale = tmp_path / "exports" / "r1" / f".tmp-yolo-{'a' * 32}.zip"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")

    assert sweep_stale_temporaries(tmp_path, now=LATER) == 1
    assert not stale.exists()


def test_a_failing_blob_sweep_does_not_stop_the_export_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = tmp_path / "exports" / "r1" / f".tmp-yolo-{'a' * 32}.zip"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"x")

    def broken(*args: object, **kwargs: object) -> int:
        raise PermissionError("denied")

    monkeypatch.setattr(sweep_module, "blob_sweep", broken)

    assert sweep_stale_temporaries(tmp_path, now=LATER) == 1
    assert not stale.exists()
