"""Backup, verify, restore, and the backup ``open`` takes before it migrates.

The source workspace is built the way a person builds one — ingested stills, a
published release, an export written where the server's export job writes — and
it is open, with uncheckpointed rows in its write-ahead log, while it is backed
up. Every assertion about a restore reads the restored workspace back through
``WorkspaceService.open``.
"""

from __future__ import annotations

import errno
import json
import os
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.cli._flow import published_release
from tests.cli._flow import workspace as initialized

from visionset.formats import registry
from visionset.kernel import (
    BackupDestinationRefused,
    BackupVerificationFailed,
    NotAWorkspace,
    RestoreDestinationRefused,
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
)
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.migrations import FORMAT_VERSION
from visionset.kernel.domain import BACKUP_MANIFEST_FILENAME, VerificationSubject
from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    EXPORTS_DIRNAME,
    BackupService,
    ProjectService,
    ReleaseService,
    TokenService,
    WorkspaceService,
)
from visionset.kernel.services import backup_service as backup_module

STALE_VERSION = 24
"""A generation whose migration forward only adds tables, so a file is cheap to roll back."""


def _tree(base: Path) -> dict[str, bytes]:
    return {
        path.relative_to(base).as_posix(): path.read_bytes()
        for path in sorted(base.rglob("*"))
        if path.is_file()
    }


def _releases(root: Path) -> dict[str, tuple[str, bytes]]:
    with WorkspaceService.open(root) as workspace:
        project = ProjectService(workspace).resolve("road-signs")
        dataset = ProjectService(workspace).get_dataset(project.id)
        releases = ReleaseService(workspace)
        found = {}
        for release in releases.list(dataset.id):
            with releases.open_manifest(release) as stream:
                found[release.tag] = (release.manifest_hash, stream.read())
        return found


@pytest.fixture(scope="module")
def source(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A closed workspace with assets, a release, an export, and what a backup leaves out."""
    base = tmp_path_factory.mktemp("source")
    root = initialized(base)
    published_release(root, base)
    with WorkspaceService.open(root) as workspace:
        release = ReleaseService(workspace).resolve("road-signs", "v1.0")
        destination = root / EXPORTS_DIRNAME / str(release.id) / "ultralytics"
        ReleaseService(workspace).export(
            release.id,
            registry.exporter("ultralytics"),
            destination,
            allow_lossy=True,
            owned_by_workspace=True,
        )
    (root / "uploads" / "staged").mkdir(parents=True)
    (root / "uploads" / "staged" / "part").write_bytes(b"upload")
    (root / "models").mkdir()
    (root / "models" / "weights.bin").write_bytes(b"weights")
    (root / ".ui-session").write_text("session")
    (root / BACKUPS_DIRNAME / "older").mkdir(parents=True)
    (root / BACKUPS_DIRNAME / "older" / "visionset.db").write_bytes(b"old")
    (root / "blobs" / ".put-abcd1234").write_bytes(b"half a blob")
    leftover = root / EXPORTS_DIRNAME / str(release.id) / f".tmp-ultralytics-{'0' * 32}"
    leftover.mkdir()
    (leftover / "partial.txt").write_text("partial")
    return root


@pytest.fixture
def workspace_copy(source: Path, tmp_path: Path) -> Path:
    return Path(shutil.copytree(source, tmp_path / "copy"))


@pytest.fixture
def backup(source: Path, tmp_path: Path) -> Path:
    destination = tmp_path / "backup"
    BackupService().backup(source, destination)
    return destination


def _manifest(backup: Path) -> dict:
    return json.loads((backup / BACKUP_MANIFEST_FILENAME).read_text())


def _write_manifest(backup: Path, document: dict) -> None:
    (backup / BACKUP_MANIFEST_FILENAME).write_text(json.dumps(document))


def _a_blob(backup: Path) -> Path:
    return next(path for path in sorted((backup / "blobs").rglob("*")) if path.is_file())


# --- the round trip -----------------------------------------------------------


def test_a_live_workspace_restores_to_the_same_releases_exports_and_rows(
    workspace_copy: Path, tmp_path: Path
) -> None:
    live = WorkspaceService.open(workspace_copy)
    try:
        TokenService(live).create("written-while-open")
        assert (workspace_copy / "visionset.db-wal").stat().st_size > 0
        summary = BackupService().backup(workspace_copy, tmp_path / "backup")
    finally:
        live.close()

    backup = tmp_path / "backup"
    assert summary.path == str(backup)
    assert summary.format_version == FORMAT_VERSION
    assert sorted(path.name for path in backup.iterdir()) == [
        BACKUP_MANIFEST_FILENAME,
        "blobs",
        "exports",
        "visionset.db",
    ]

    restored = BackupService().restore(backup, tmp_path / "restored")
    assert restored.migrates_on_open is False
    root = tmp_path / "restored"
    assert _releases(root) == _releases(workspace_copy)
    assert _tree(root / EXPORTS_DIRNAME) == {
        path: content
        for path, content in _tree(workspace_copy / EXPORTS_DIRNAME).items()
        if ".tmp-" not in path
    }
    with WorkspaceService.open(root) as reopened:
        assert [token.name for token in TokenService(reopened).list()] == ["written-while-open"]


def test_a_backup_leaves_out_what_is_not_workspace_content(backup: Path) -> None:
    listed = {entry["path"] for entry in _manifest(backup)["files"]}
    assert "visionset.db" in listed
    assert not any(
        path.startswith(("uploads/", "models/", "backups/", ".ui-session")) for path in listed
    )
    assert not any(".tmp-" in path or ".put-" in path for path in listed)
    assert not (backup / "visionset.db-wal").exists()
    assert not (backup / "visionset.db-shm").exists()


def test_the_manifest_names_the_build_and_every_file(backup: Path) -> None:
    manifest = _manifest(backup)
    assert manifest["manifest_version"] == 1
    assert manifest["format_version"] == FORMAT_VERSION
    on_disk = {path for path in _tree(backup) if path != BACKUP_MANIFEST_FILENAME}
    assert {entry["path"] for entry in manifest["files"]} == on_disk


# --- verify -------------------------------------------------------------------


def test_a_fresh_backup_and_its_source_both_verify(backup: Path, source: Path) -> None:
    of_backup = BackupService().verify(backup)
    assert of_backup.ok, of_backup
    assert of_backup.subject is VerificationSubject.BACKUP
    of_workspace = BackupService().verify(source)
    assert of_workspace.ok, of_workspace
    assert of_workspace.subject is VerificationSubject.WORKSPACE
    assert of_workspace.files_checked > 0


def test_verify_finds_a_flipped_byte_in_a_blob(backup: Path) -> None:
    blob = _a_blob(backup)
    content = bytearray(blob.read_bytes())
    content[0] ^= 0xFF
    blob.write_bytes(bytes(content))
    report = BackupService().verify(backup)
    assert not report.ok
    assert report.mismatched == (blob.relative_to(backup).as_posix(),)


def test_verify_finds_a_deleted_blob(backup: Path) -> None:
    blob = _a_blob(backup)
    blob.unlink()
    report = BackupService().verify(backup)
    assert report.missing == (blob.relative_to(backup).as_posix(),)


def test_verify_finds_a_file_the_manifest_does_not_list(backup: Path) -> None:
    (backup / "exports" / "stray.txt").write_text("not mine")
    report = BackupService().verify(backup)
    assert report.unexpected == ("exports/stray.txt",)


def test_verify_finds_a_manifest_entry_that_was_edited(backup: Path) -> None:
    manifest = _manifest(backup)
    entry = manifest["files"][-1]
    entry["sha256"] = "0" * 64
    _write_manifest(backup, manifest)
    assert BackupService().verify(backup).mismatched == (entry["path"],)


def test_verify_finds_a_manifest_that_lost_an_entry(backup: Path) -> None:
    manifest = _manifest(backup)
    dropped = manifest["files"].pop()
    _write_manifest(backup, manifest)
    assert BackupService().verify(backup).unexpected == (dropped["path"],)


def test_a_manifest_naming_a_path_outside_the_backup_is_refused(backup: Path) -> None:
    manifest = _manifest(backup)
    manifest["files"][0]["path"] = "../outside"
    _write_manifest(backup, manifest)
    with pytest.raises(BackupVerificationFailed, match="manifest"):
        BackupService().verify(backup)


def test_an_unreadable_manifest_is_refused_rather_than_reported(backup: Path) -> None:
    (backup / BACKUP_MANIFEST_FILENAME).write_text("{not json")
    with pytest.raises(BackupVerificationFailed):
        BackupService().verify(backup)


def test_verify_refuses_a_directory_that_is_neither(tmp_path: Path) -> None:
    with pytest.raises(NotAWorkspace):
        BackupService().verify(tmp_path)


def test_verify_finds_damage_in_a_live_workspace(workspace_copy: Path) -> None:
    blobs = sorted(path for path in (workspace_copy / "blobs").rglob("*") if path.is_file())
    blobs = [path for path in blobs if not path.name.startswith(".put-")]
    flipped, deleted = blobs[0], blobs[1]
    content = bytearray(flipped.read_bytes())
    content[0] ^= 0xFF
    flipped.write_bytes(bytes(content))
    deleted.unlink()
    (workspace_copy / "blobs" / "ab").mkdir(exist_ok=True)
    (workspace_copy / "blobs" / "ab" / "stray").write_text("x")

    report = BackupService().verify(workspace_copy)
    assert report.mismatched == (flipped.relative_to(workspace_copy).as_posix(),)
    assert report.missing == (deleted.relative_to(workspace_copy).as_posix(),)
    assert report.unexpected == ("blobs/ab/stray",)
    assert report.database == "ok"


def test_verify_writes_nothing_into_a_closed_workspace(workspace_copy: Path) -> None:
    db = workspace_copy / "visionset.db"
    before = (db.read_bytes(), db.stat().st_mtime_ns)
    BackupService().verify(workspace_copy)
    assert (db.read_bytes(), db.stat().st_mtime_ns) == before
    assert not (workspace_copy / "visionset.db-wal").exists()
    assert not (workspace_copy / "visionset.db-shm").exists()


def test_verify_reports_a_damaged_database(backup: Path) -> None:
    db = backup / "visionset.db"
    content = bytearray(db.read_bytes())
    content[100:4096] = b"\x00" * (4096 - 100)
    db.write_bytes(bytes(content))
    report = BackupService().verify(backup)
    assert "visionset.db" in report.mismatched
    assert report.database != "ok"


# --- restore ------------------------------------------------------------------


def test_restore_refuses_a_destination_that_holds_anything(backup: Path, tmp_path: Path) -> None:
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("mine")
    with pytest.raises(RestoreDestinationRefused, match="not empty"):
        BackupService().restore(backup, occupied)
    assert sorted(path.name for path in occupied.iterdir()) == ["keep.txt"]


def test_restore_into_an_empty_directory_is_allowed(backup: Path, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    BackupService().restore(backup, empty)
    WorkspaceService.open(empty).close()


def test_restore_refuses_a_backup_that_does_not_match_its_manifest(
    backup: Path, tmp_path: Path
) -> None:
    _a_blob(backup).write_bytes(b"replaced")
    with pytest.raises(BackupVerificationFailed, match="1 changed"):
        BackupService().restore(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()
    assert [path.name for path in tmp_path.iterdir() if path.name.startswith(".")] == []


def test_restore_refuses_a_backup_from_a_later_visionset(backup: Path, tmp_path: Path) -> None:
    manifest = _manifest(backup)
    manifest["format_version"] = FORMAT_VERSION + 1
    _write_manifest(backup, manifest)
    with pytest.raises(WorkspaceFormatTooNew):
        BackupService().restore(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_restore_refuses_a_destination_inside_the_backup(backup: Path) -> None:
    with pytest.raises(RestoreDestinationRefused, match="inside the backup"):
        BackupService().restore(backup, backup / "nested")


# --- backup refusals and interruption ------------------------------------------


def test_a_backup_inside_the_workspace_is_refused(source: Path) -> None:
    with pytest.raises(BackupDestinationRefused, match="inside the workspace"):
        BackupService().backup(source, source / "my-backup")
    assert not (source / "my-backup").exists()


def test_a_backup_into_a_non_empty_directory_is_refused(source: Path, tmp_path: Path) -> None:
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    with pytest.raises(BackupDestinationRefused, match="not empty"):
        BackupService().backup(source, tmp_path / "full")


def test_a_backup_of_a_directory_that_is_no_workspace_is_refused(tmp_path: Path) -> None:
    with pytest.raises(NotAWorkspace):
        BackupService().backup(tmp_path, tmp_path.parent / "elsewhere")


def test_an_interrupted_backup_leaves_no_destination(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_copy = backup_module._copy
    copies = 0

    def interrupted(*args: object, **kwargs: object) -> object:
        nonlocal copies
        copies += 1
        if copies == 3:
            raise KeyboardInterrupt
        return real_copy(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(backup_module, "_copy", interrupted)
    parent = tmp_path / "parent"
    with pytest.raises(KeyboardInterrupt):
        BackupService().backup(source, parent / "backup")
    assert copies == 3
    assert list(parent.iterdir()) == []


def test_a_full_destination_disk_is_reported_as_such(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", full)
    with pytest.raises(WorkspaceDiskFull, match="backup destination"):
        BackupService().backup(source, tmp_path / "backup", link_blobs=True)
    assert not (tmp_path / "backup").exists()


# --- the backup taken before a migration --------------------------------------


def _roll_back_to(root: Path, version: int) -> None:
    """Undo migrations 25 and 26: their tables go, and the stamp says ``version``."""
    connection = sqlite3.connect(root / "visionset.db")
    with connection:
        connection.execute("DROP TABLE track_observation")
        connection.execute("DROP TABLE track")
        connection.execute(f"UPDATE {META_TABLE} SET format_version = ?", (version,))
    connection.close()


@pytest.fixture
def stale(workspace_copy: Path) -> Iterator[Path]:
    shutil.rmtree(workspace_copy / BACKUPS_DIRNAME)
    _roll_back_to(workspace_copy, STALE_VERSION)
    yield workspace_copy


def _pre_migration_backups(root: Path) -> list[Path]:
    backups = root / BACKUPS_DIRNAME
    if not backups.is_dir():
        return []
    return sorted(path for path in backups.iterdir() if path.name.startswith("pre-migration-"))


def test_opening_a_stale_workspace_backs_it_up_before_migrating(stale: Path) -> None:
    WorkspaceService.open(stale).close()

    (taken,) = _pre_migration_backups(stale)
    assert taken.name.startswith(f"pre-migration-v{STALE_VERSION}-to-v{FORMAT_VERSION}-")
    report = BackupService().verify(taken)
    assert report.ok, report
    assert report.format_version == STALE_VERSION
    assert SqliteDatabaseArchive().format_version(stale / "visionset.db") == FORMAT_VERSION

    blob = _a_blob(taken)
    original = stale / blob.relative_to(taken)
    assert os.stat(blob).st_ino == os.stat(original).st_ino
    assert [path.name for path in (stale / BACKUPS_DIRNAME).iterdir()] == [taken.name]


def test_a_pre_migration_backup_restores_and_migrates_again_on_open(
    stale: Path, tmp_path: Path
) -> None:
    WorkspaceService.open(stale).close()
    (taken,) = _pre_migration_backups(stale)

    restored = BackupService().restore(taken, tmp_path / "restored")
    assert restored.format_version == STALE_VERSION
    assert restored.migrates_on_open is True
    root = tmp_path / "restored"
    with WorkspaceService.open(root) as reopened:
        assert reopened.format_version == FORMAT_VERSION
    assert len(_pre_migration_backups(root)) == 1
    assert _releases(root) == _releases(stale)


def test_no_backup_is_taken_for_a_fresh_or_a_current_workspace(tmp_path: Path) -> None:
    WorkspaceService.init(tmp_path / "fresh").close()
    WorkspaceService.open(tmp_path / "fresh").close()
    assert not (tmp_path / "fresh" / BACKUPS_DIRNAME).exists()


def test_a_backup_that_cannot_be_written_leaves_the_workspace_unmigrated(
    stale: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = (stale / "visionset.db").read_bytes()

    def full(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", full)
    with pytest.raises(WorkspaceDiskFull, match="Free up space"):
        WorkspaceService.open(stale)

    assert SqliteDatabaseArchive().format_version(stale / "visionset.db") == STALE_VERSION
    assert (stale / "visionset.db").read_bytes() == before
    assert list((stale / BACKUPS_DIRNAME).iterdir()) == []
