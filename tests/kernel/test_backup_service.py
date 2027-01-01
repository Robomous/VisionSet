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
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import published_release
from tests.cli._flow import workspace as initialized
from tests.fixtures.legacy_workspace import drop_post_baseline_tables
from typer.testing import CliRunner

from visionset.cli.main import app
from visionset.formats import registry
from visionset.kernel import (
    BackupDestinationRefused,
    BackupVerificationFailed,
    NotAWorkspace,
    RestoreDestinationRefused,
    WorkspaceCorrupt,
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
    WorkspaceNotEmpty,
)
from visionset.kernel.adapters import SqliteDatabaseArchive
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import BACKUP_MANIFEST_FILENAME, VerificationSubject
from visionset.kernel.domain.layout import blob_path
from visionset.kernel.services import (
    BACKUPS_DIRNAME,
    EXPORTS_DIRNAME,
    WORKSPACE_ENV_VAR,
    BackupService,
    IngestService,
    ProjectService,
    ReleaseService,
    TokenService,
    WorkspaceService,
    resolve_workspace_root,
)
from visionset.kernel.services import backup_service as backup_module
from visionset.kernel.services import workspace_service as workspace_module

STALE_VERSION = 24
"""A generation whose migration forward only adds tables, so a file is cheap to roll back."""

HEAD_FORMAT = FORMATS[-1][1]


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
    WorkspaceService.backups().backup(source, destination)
    return destination


def _manifest(backup: Path) -> dict:
    return json.loads((backup / BACKUP_MANIFEST_FILENAME).read_text())


def _write_manifest(backup: Path, document: dict) -> None:
    (backup / BACKUP_MANIFEST_FILENAME).write_text(json.dumps(document))


def _a_blob(root: Path) -> Path:
    return next(
        path
        for path in sorted((root / "blobs").rglob("*"))
        if path.is_file() and not path.name.startswith(".")
    )


# --- the round trip -----------------------------------------------------------


def test_a_live_workspace_restores_to_the_same_releases_exports_and_rows(
    workspace_copy: Path, tmp_path: Path
) -> None:
    live = WorkspaceService.open(workspace_copy)
    try:
        TokenService(live).create("written-while-open")
        assert (workspace_copy / "visionset.db-wal").stat().st_size > 0
        summary = WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    finally:
        live.close()

    backup = tmp_path / "backup"
    assert summary.path == str(backup)
    assert summary.format_version == HEAD_FORMAT
    assert sorted(path.name for path in backup.iterdir()) == [
        BACKUP_MANIFEST_FILENAME,
        "blobs",
        "exports",
        "visionset.db",
    ]

    restored = WorkspaceService.backups().restore(backup, tmp_path / "restored")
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
    assert manifest["format_version"] == HEAD_FORMAT
    on_disk = {path for path in _tree(backup) if path != BACKUP_MANIFEST_FILENAME}
    assert {entry["path"] for entry in manifest["files"]} == on_disk


# --- verify -------------------------------------------------------------------


def test_a_fresh_backup_and_its_source_both_verify(backup: Path, source: Path) -> None:
    of_backup = WorkspaceService.backups().verify(backup)
    assert of_backup.ok, of_backup
    assert of_backup.subject is VerificationSubject.BACKUP
    of_workspace = WorkspaceService.backups().verify(source)
    assert of_workspace.ok, of_workspace
    assert of_workspace.subject is VerificationSubject.WORKSPACE
    assert of_workspace.files_checked > 0


def test_verify_finds_a_flipped_byte_in_a_blob(backup: Path) -> None:
    blob = _a_blob(backup)
    content = bytearray(blob.read_bytes())
    content[0] ^= 0xFF
    blob.write_bytes(bytes(content))
    report = WorkspaceService.backups().verify(backup)
    assert not report.ok
    assert report.mismatched == (blob.relative_to(backup).as_posix(),)


def test_verify_finds_a_deleted_blob(backup: Path) -> None:
    blob = _a_blob(backup)
    blob.unlink()
    report = WorkspaceService.backups().verify(backup)
    assert report.missing == (blob.relative_to(backup).as_posix(),)


def test_verify_finds_a_file_the_manifest_does_not_list(backup: Path) -> None:
    (backup / "exports" / "stray.txt").write_text("not mine")
    report = WorkspaceService.backups().verify(backup)
    assert report.unexpected == ("exports/stray.txt",)


def test_verify_finds_a_manifest_entry_that_was_edited(backup: Path) -> None:
    manifest = _manifest(backup)
    entry = manifest["files"][-1]
    entry["sha256"] = "0" * 64
    _write_manifest(backup, manifest)
    assert WorkspaceService.backups().verify(backup).mismatched == (entry["path"],)


def test_verify_finds_a_manifest_that_lost_an_entry(backup: Path) -> None:
    manifest = _manifest(backup)
    dropped = manifest["files"].pop()
    _write_manifest(backup, manifest)
    assert WorkspaceService.backups().verify(backup).unexpected == (dropped["path"],)


def test_a_manifest_naming_a_path_outside_the_backup_is_refused(backup: Path) -> None:
    manifest = _manifest(backup)
    manifest["files"][0]["path"] = "../outside"
    _write_manifest(backup, manifest)
    with pytest.raises(BackupVerificationFailed, match="manifest"):
        WorkspaceService.backups().verify(backup)


def test_an_unreadable_manifest_is_refused_rather_than_reported(backup: Path) -> None:
    (backup / BACKUP_MANIFEST_FILENAME).write_text("{not json")
    with pytest.raises(BackupVerificationFailed):
        WorkspaceService.backups().verify(backup)


def test_verify_refuses_a_directory_that_is_neither(tmp_path: Path) -> None:
    with pytest.raises(NotAWorkspace):
        WorkspaceService.backups().verify(tmp_path)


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

    report = WorkspaceService.backups().verify(workspace_copy)
    assert report.mismatched == (flipped.relative_to(workspace_copy).as_posix(),)
    assert report.missing == (deleted.relative_to(workspace_copy).as_posix(),)
    assert report.unexpected == ("blobs/ab/stray",)
    assert report.database == "ok"


def test_verify_writes_nothing_into_a_closed_workspace(workspace_copy: Path) -> None:
    db = workspace_copy / "visionset.db"
    before = (db.read_bytes(), db.stat().st_mtime_ns)
    WorkspaceService.backups().verify(workspace_copy)
    assert (db.read_bytes(), db.stat().st_mtime_ns) == before
    assert not (workspace_copy / "visionset.db-wal").exists()
    assert not (workspace_copy / "visionset.db-shm").exists()


def test_verify_reports_a_damaged_database(backup: Path) -> None:
    db = backup / "visionset.db"
    content = bytearray(db.read_bytes())
    content[100:4096] = b"\x00" * (4096 - 100)
    db.write_bytes(bytes(content))
    report = WorkspaceService.backups().verify(backup)
    assert "visionset.db" in report.mismatched
    assert report.database != "ok"


# --- restore ------------------------------------------------------------------


def test_restore_refuses_a_destination_that_holds_anything(backup: Path, tmp_path: Path) -> None:
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("mine")
    with pytest.raises(RestoreDestinationRefused, match="not empty"):
        WorkspaceService.backups().restore(backup, occupied)
    assert sorted(path.name for path in occupied.iterdir()) == ["keep.txt"]


def test_restore_into_an_empty_directory_is_allowed(backup: Path, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    WorkspaceService.backups().restore(backup, empty)
    WorkspaceService.open(empty).close()


def test_restore_refuses_a_backup_that_does_not_match_its_manifest(
    backup: Path, tmp_path: Path
) -> None:
    (backup / _asset_blobs(backup)[0]).write_bytes(b"replaced")
    with pytest.raises(BackupVerificationFailed, match="1 changed"):
        WorkspaceService.backups().restore(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()
    assert [path.name for path in tmp_path.iterdir() if path.name.startswith(".")] == []


def test_restore_refuses_a_backup_from_a_later_visionset(backup: Path, tmp_path: Path) -> None:
    manifest = _manifest(backup)
    manifest["format_version"] = HEAD_FORMAT + 1
    _write_manifest(backup, manifest)
    with pytest.raises(WorkspaceFormatTooNew):
        WorkspaceService.backups().restore(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_restore_refuses_a_destination_inside_the_backup(backup: Path) -> None:
    with pytest.raises(RestoreDestinationRefused, match="inside the backup"):
        WorkspaceService.backups().restore(backup, backup / "nested")


# --- backup refusals and interruption ------------------------------------------


def test_a_backup_inside_the_workspace_is_refused(source: Path) -> None:
    with pytest.raises(BackupDestinationRefused, match="inside the workspace"):
        WorkspaceService.backups().backup(source, source / "my-backup")
    assert not (source / "my-backup").exists()


def test_a_backup_into_a_non_empty_directory_is_refused(source: Path, tmp_path: Path) -> None:
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    with pytest.raises(BackupDestinationRefused, match="not empty"):
        WorkspaceService.backups().backup(source, tmp_path / "full")


def test_a_file_where_a_parent_directory_belongs_refuses_backup_and_restore(
    source: Path, backup: Path, tmp_path: Path
) -> None:
    (tmp_path / "blocked").write_text("x")
    with pytest.raises(BackupDestinationRefused, match="a file is where a directory"):
        WorkspaceService.backups().backup(source, tmp_path / "blocked" / "backup")
    with pytest.raises(RestoreDestinationRefused, match="a file is where a directory"):
        WorkspaceService.backups().restore(backup, tmp_path / "blocked" / "restored")
    with pytest.raises(BackupDestinationRefused, match="a file is where a directory"):
        WorkspaceService.backups().backup(source, tmp_path / "blocked" / "deeper" / "backup")
    assert (tmp_path / "blocked").read_text() == "x"


def test_a_backup_of_a_directory_that_is_no_workspace_is_refused(tmp_path: Path) -> None:
    with pytest.raises(NotAWorkspace):
        WorkspaceService.backups().backup(tmp_path, tmp_path.parent / "elsewhere")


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
        WorkspaceService.backups().backup(source, parent / "backup")
    assert copies == 3
    assert list(parent.iterdir()) == []


def test_a_full_destination_disk_is_reported_as_such(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "link", full)
    with pytest.raises(WorkspaceDiskFull, match="backup destination"):
        WorkspaceService.backups().backup(source, tmp_path / "backup", link_blobs=True)
    assert not (tmp_path / "backup").exists()


# --- the backup taken before a migration --------------------------------------


def _roll_back_to(root: Path, version: int) -> None:
    """Undo the revisions and migrations 25 and 26: their tables go, the stamp says ``version``."""
    connection = sqlite3.connect(root / "visionset.db")
    with connection:
        connection.execute("DROP TABLE alembic_version")
        drop_post_baseline_tables(connection.execute)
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
    assert taken.name.startswith(f"pre-migration-v{STALE_VERSION}-to-v{HEAD_FORMAT}-")
    report = WorkspaceService.backups().verify(taken)
    assert report.ok, report
    assert report.format_version == STALE_VERSION
    assert SqliteDatabaseArchive().format_version(stale / "visionset.db") == HEAD_FORMAT

    blob = _a_blob(taken)
    original = stale / blob.relative_to(taken)
    assert os.stat(blob).st_ino == os.stat(original).st_ino
    assert [path.name for path in (stale / BACKUPS_DIRNAME).iterdir()] == [taken.name]


def test_a_pre_migration_backup_restores_and_migrates_again_on_open(
    stale: Path, tmp_path: Path
) -> None:
    WorkspaceService.open(stale).close()
    (taken,) = _pre_migration_backups(stale)

    restored = WorkspaceService.backups().restore(taken, tmp_path / "restored")
    assert restored.format_version == STALE_VERSION
    assert restored.migrates_on_open is True
    root = tmp_path / "restored"
    with WorkspaceService.open(root) as reopened:
        assert reopened.format_version == HEAD_FORMAT
    assert len(_pre_migration_backups(root)) == 1
    assert _releases(root) == _releases(stale)


@pytest.mark.parametrize("damage", ["changed before", "changed after", "missing"])
def test_a_rollback_goes_without_an_image_the_workspace_had_damaged(
    stale: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture, damage: str
) -> None:
    image, _ = _asset_blobs(stale)
    if damage == "missing":
        (stale / image).unlink()
    elif damage == "changed before":
        (stale / image).write_bytes(b"damaged")
    WorkspaceService.open(stale).close()
    if damage == "changed after":
        (stale / image).write_bytes(b"damaged")
    (taken,) = _pre_migration_backups(stale)
    backups = WorkspaceService.backups()
    assert ("needs a partial restore" in caplog.text) is (damage == "missing")

    with pytest.raises(BackupVerificationFailed, match="partial restore"):
        backups.restore(taken, tmp_path / "restored")
    restored = backups.restore(taken, tmp_path / "restored", partial=True)

    left_out = (image.as_posix(),)
    if damage == "missing":
        assert (restored.missing, restored.mismatched) == (left_out, ())
    else:
        assert (restored.missing, restored.mismatched) == ((), left_out)
        assert (taken / image).read_bytes() == b"damaged"
    assert restored.format_version == STALE_VERSION
    assert backups.verify(tmp_path / "restored").missing == left_out
    WorkspaceService.open(tmp_path / "restored").close()
    assert _releases(tmp_path / "restored") == _releases(stale)


def test_a_backup_from_before_inference_records_restores_with_its_labels_unknown(
    workspace_copy: Path, tmp_path: Path
) -> None:
    """A generation-31 workspace: its model label keeps what it said and gains no record."""
    shutil.rmtree(workspace_copy / BACKUPS_DIRNAME)
    connection = sqlite3.connect(workspace_copy / "visionset.db")
    with connection:
        connection.execute("DROP TABLE alembic_version")
        drop_post_baseline_tables(connection.execute)
        connection.execute("ALTER TABLE annotation DROP COLUMN derivation")
        connection.execute("ALTER TABLE annotation DROP COLUMN inference_id")
        connection.execute("DROP TABLE inference_provenance")
        connection.execute(
            "INSERT INTO annotation (id, asset_id, label_class, schema_version, geometry,"
            " provenance, model_ref, confidence)"
            " SELECT ?, id, 'sign', 1, ?, 'model', 'acme/detector@abc123', 0.7 FROM asset"
            " ORDER BY rowid LIMIT 1",
            (uuid4().hex, '{"type": "bbox", "x": 1, "y": 2, "width": 3, "height": 4}'),
        )
        connection.execute(f"UPDATE {META_TABLE} SET format_version = 31")
        (label_id, asset_id) = connection.execute(
            "SELECT id, asset_id FROM annotation WHERE provenance = 'model'"
        ).fetchone()
    connection.close()

    WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    restored = WorkspaceService.backups().restore(tmp_path / "backup", tmp_path / "restored")
    assert (restored.format_version, restored.migrates_on_open) == (31, True)

    root = tmp_path / "restored"
    with WorkspaceService.open(root) as reopened:
        assert reopened.format_version == HEAD_FORMAT
        with reopened.unit_of_work() as uow:
            (label,) = uow.annotations.list(UUID(asset_id))
        releases = ReleaseService(reopened)
        project = ProjectService(reopened).resolve("road-signs")
        published = releases.list(ProjectService(reopened).get_dataset(project.id).id)
        assert published
        assert all(releases.verify(one.id).ok for one in published)
    assert (label.id.hex, label.provenance, label.model_ref, label.confidence) == (
        label_id,
        "model",
        "acme/detector@abc123",
        0.7,
    )
    assert label.inference is None
    assert _releases(root) == _releases(workspace_copy)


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


# --- a backup is never opened as a workspace -----------------------------------


def test_opening_a_backup_is_refused_and_leaves_it_intact(backup: Path) -> None:
    with pytest.raises(NotAWorkspace, match="restore it first"):
        WorkspaceService.open(backup)
    with pytest.raises(WorkspaceNotEmpty):
        WorkspaceService.init(backup)
    with pytest.raises(NotAWorkspace, match="backup"):
        WorkspaceService.backups().backup(backup, backup.parent / "again")
    assert WorkspaceService.backups().verify(backup).ok


def test_a_command_run_inside_a_pre_migration_backup_does_not_migrate_it(
    stale: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    WorkspaceService.open(stale).close()
    (taken,) = _pre_migration_backups(stale)
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    monkeypatch.chdir(taken / "blobs")

    assert resolve_workspace_root() == taken
    result = CliRunner().invoke(app, ["project", "list"])
    assert result.exit_code == 1
    assert "restore it first" in result.output
    report = WorkspaceService.backups().verify(taken)
    assert report.ok, report
    assert report.format_version == STALE_VERSION


# --- what a backup refuses to leave out ------------------------------------------


@pytest.mark.parametrize("part", ["blobs", "exports"])
def test_a_symbolic_link_in_the_workspace_refuses_the_backup(
    workspace_copy: Path, tmp_path: Path, part: str
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "file").write_text("x")
    (workspace_copy / part / "linked").symlink_to(elsewhere)
    with pytest.raises(WorkspaceCorrupt, match="symbolic link"):
        WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    assert not (tmp_path / "backup").exists()


def test_a_symbolic_link_refuses_the_pre_migration_backup_and_the_migration(
    stale: Path, tmp_path: Path
) -> None:
    shard = next(path for path in sorted((stale / "blobs").iterdir()) if path.is_dir())
    moved = tmp_path / "otherdisk"
    shutil.move(shard, moved)
    shard.symlink_to(moved)
    with pytest.raises(WorkspaceCorrupt, match="before migrating"):
        WorkspaceService.open(stale)
    assert SqliteDatabaseArchive().format_version(stale / "visionset.db") == STALE_VERSION


def test_verify_finds_a_blob_the_database_names_that_the_manifest_dropped(backup: Path) -> None:
    manifest = _manifest(backup)
    dropped = next(entry for entry in manifest["files"] if entry["path"].startswith("blobs/"))
    manifest["files"].remove(dropped)
    _write_manifest(backup, manifest)
    (backup / dropped["path"]).unlink()
    report = WorkspaceService.backups().verify(backup)
    assert dropped["path"] in report.missing


def _asset_blobs(root: Path) -> tuple[Path, Path]:
    """One asset's image and its preview, by path relative to a workspace or backup."""
    with closing(sqlite3.connect(root / "visionset.db")) as connection, connection:
        image, preview = connection.execute(
            "SELECT content_hash, thumbnail_hash FROM asset"
            " WHERE thumbnail_hash IS NOT NULL AND thumbnail_hash != content_hash LIMIT 1"
        ).fetchone()
    return Path(blob_path(image)), Path(blob_path(preview))


def test_a_backup_reports_a_missing_image_and_only_a_partial_restore_goes_without_it(
    workspace_copy: Path, tmp_path: Path
) -> None:
    image, _ = _asset_blobs(workspace_copy)
    (workspace_copy / image).unlink()
    backups = WorkspaceService.backups()

    summary = backups.backup(workspace_copy, tmp_path / "backup")

    assert (summary.missing, summary.missing_previews) == ((image.as_posix(),), ())
    with pytest.raises(BackupVerificationFailed, match=r"1 missing.*partial restore"):
        backups.restore(tmp_path / "backup", tmp_path / "restored")
    assert not (tmp_path / "restored").exists()

    restored = backups.restore(tmp_path / "backup", tmp_path / "restored", partial=True)

    assert (restored.missing, restored.missing_previews) == ((image.as_posix(),), ())
    assert backups.verify(tmp_path / "restored").missing == (image.as_posix(),)
    assert _releases(tmp_path / "restored") == _releases(workspace_copy)


def test_a_missing_preview_does_not_decide_whether_a_backup_restores(
    workspace_copy: Path, tmp_path: Path
) -> None:
    _, preview = _asset_blobs(workspace_copy)
    (workspace_copy / preview).unlink()
    backups = WorkspaceService.backups()

    summary = backups.backup(workspace_copy, tmp_path / "backup")
    restored = backups.restore(tmp_path / "backup", tmp_path / "restored")

    assert (summary.missing, summary.missing_previews) == ((), (preview.as_posix(),))
    assert (restored.missing, restored.missing_previews) == ((), (preview.as_posix(),))
    with WorkspaceService.open(tmp_path / "restored") as workspace:
        project = ProjectService(workspace).resolve("road-signs")
        IngestService(workspace).backfill_thumbnails(project.id)
    assert backups.verify(tmp_path / "restored").ok


def test_a_partial_restore_goes_without_files_the_backup_lost_after_it_was_taken(
    backup: Path, tmp_path: Path
) -> None:
    image, preview = _asset_blobs(backup)
    export = next(path for path in sorted((backup / EXPORTS_DIRNAME).rglob("*")) if path.is_file())
    held = len(_manifest(backup)["files"])
    for path in (backup / image, backup / preview, export):
        path.unlink()

    restored = WorkspaceService.backups().restore(backup, tmp_path / "restored", partial=True)

    lost = sorted((image.as_posix(), export.relative_to(backup).as_posix()))
    assert (list(restored.missing), restored.missing_previews) == (lost, (preview.as_posix(),))
    assert restored.files == held - 3 == len(_tree(tmp_path / "restored"))


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads any directory")
@pytest.mark.parametrize("part", ["image", "preview", "exports"])
def test_a_directory_that_cannot_be_read_does_not_pass_for_missing_files(
    backup: Path, tmp_path: Path, part: str
) -> None:
    image, preview = _asset_blobs(backup)
    shut = {"image": image.parent, "preview": preview.parent, "exports": Path(EXPORTS_DIRNAME)}
    (backup / shut[part]).chmod(0)
    try:
        with pytest.raises(BackupVerificationFailed, match="cannot be read"):
            WorkspaceService.backups().restore(backup, tmp_path / "restored", partial=True)
    finally:
        (backup / shut[part]).chmod(0o755)
    assert not (tmp_path / "restored").exists()


@pytest.mark.parametrize("which", ["image", "preview"])
def test_a_disk_error_does_not_pass_for_a_damaged_file(
    backup: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    image, preview = _asset_blobs(backup)
    failing = backup / (image if which == "image" else preview)
    original = backup_module._hash

    def reading(path: Path) -> tuple[int, str]:
        if path == failing:
            raise OSError(errno.EIO, os.strerror(errno.EIO), str(path))
        return original(path)

    monkeypatch.setattr(backup_module, "_hash", reading)
    with pytest.raises(BackupVerificationFailed, match="cannot be read"):
        WorkspaceService.backups().restore(backup, tmp_path / "restored", partial=True)
    assert not (tmp_path / "restored").exists()


def test_a_linked_file_does_not_pass_for_a_damaged_one(backup: Path, tmp_path: Path) -> None:
    image, _ = _asset_blobs(backup)
    (backup / image).rename(tmp_path / "elsewhere")
    (backup / image).symlink_to(tmp_path / "elsewhere")
    with pytest.raises(BackupVerificationFailed, match="symbolic link"):
        WorkspaceService.backups().restore(backup, tmp_path / "restored", partial=True)
    assert not (tmp_path / "restored").exists()


def test_a_damaged_preview_and_export_are_left_out_of_a_restore(
    backup: Path, tmp_path: Path
) -> None:
    _, preview = _asset_blobs(backup)
    (backup / preview).write_bytes(b"damaged")
    backups = WorkspaceService.backups()
    restored = backups.restore(backup, tmp_path / "whole")
    assert (restored.mismatched, restored.missing_previews) == ((), (preview.as_posix(),))
    assert not (tmp_path / "whole" / preview).exists()

    export = next(path for path in sorted((backup / EXPORTS_DIRNAME).rglob("*")) if path.is_file())
    export.write_bytes(b"edited")
    with pytest.raises(BackupVerificationFailed, match=r"1 changed.*partial restore"):
        backups.restore(backup, tmp_path / "restored")
    restored = backups.restore(backup, tmp_path / "restored", partial=True)
    assert restored.mismatched == (export.relative_to(backup).as_posix(),)


def test_a_row_that_names_no_readable_blob_does_not_hide_a_missing_image(
    workspace_copy: Path, tmp_path: Path
) -> None:
    image, preview = _asset_blobs(workspace_copy)
    (workspace_copy / image).unlink()
    with closing(sqlite3.connect(workspace_copy / "visionset.db")) as connection, connection:
        connection.execute(
            "UPDATE asset SET thumbnail_hash = CAST(x'ff' AS TEXT) WHERE thumbnail_hash = ?",
            (preview.name,),
        )
    summary = WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    assert summary.missing == (image.as_posix(),)


@pytest.mark.parametrize("damage", ["changed database", "unlisted", "no database"])
def test_a_partial_restore_still_refuses_what_it_cannot_leave_out(
    backup: Path, tmp_path: Path, damage: str
) -> None:
    if damage == "changed database":
        with closing(sqlite3.connect(backup / "visionset.db")) as connection, connection:
            connection.execute("UPDATE project SET name = 'renamed'")
    elif damage == "unlisted":
        (backup / "stray.txt").write_text("stray")
    else:
        (backup / "visionset.db").unlink()
    with pytest.raises(BackupVerificationFailed, match="nothing was restored") as refused:
        WorkspaceService.backups().restore(backup, tmp_path / "restored", partial=True)
    assert "partial restore" not in str(refused.value)
    assert not (tmp_path / "restored").exists()


def test_a_blob_that_does_not_match_its_name_refuses_a_copying_backup(
    workspace_copy: Path, tmp_path: Path
) -> None:
    blob = _a_blob(workspace_copy)
    blob.write_bytes(b"damaged")
    name = blob.relative_to(workspace_copy).as_posix()
    with pytest.raises(BackupVerificationFailed, match=name):
        WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    assert not (tmp_path / "backup").exists()


def test_a_snapshot_that_fails_its_quick_check_is_not_kept(source: Path, tmp_path: Path) -> None:
    class Tearing(SqliteDatabaseArchive):
        def snapshot(self, db_path: Path, target: Path, *, where: str, outside: bool) -> None:
            super().snapshot(db_path, target, where=where, outside=outside)
            content = bytearray(target.read_bytes())
            content[4096 * 2 : 4096 * 3] = b"\xff" * 4096
            target.write_bytes(bytes(content))

    with pytest.raises(BackupVerificationFailed, match="quick check"):
        BackupService(Tearing()).backup(source, tmp_path / "backup")
    assert list(tmp_path.iterdir()) == []


def test_a_backup_takes_the_quick_check_and_a_verify_takes_the_full_one(
    source: Path, tmp_path: Path
) -> None:
    asked: list[tuple[str, bool]] = []

    class Recording(SqliteDatabaseArchive):
        def integrity(self, db_path: Path, *, quick: bool = False) -> str:
            asked.append((db_path.parent.name, quick))
            return super().integrity(db_path, quick=quick)

    service = BackupService(Recording())
    destination = tmp_path / "backup"
    service.backup(source, destination)
    assert [quick for _, quick in asked] == [True]
    asked.clear()
    service.verify(destination)
    assert asked == [("backup", False)]


def test_a_backup_of_a_closed_workspace_leaves_no_sidecars_behind(
    workspace_copy: Path, tmp_path: Path
) -> None:
    WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    assert not (workspace_copy / "visionset.db-wal").exists()
    assert not (workspace_copy / "visionset.db-shm").exists()


def test_a_full_destination_disk_names_the_destination_not_the_workspace(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(self: Path, *_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(Path, "touch", full)
    with pytest.raises(WorkspaceDiskFull, match="holding the backup destination"):
        WorkspaceService.backups().backup(source, tmp_path / "backup")


# --- exports, and races with an export job ---------------------------------------


def _export_dir(root: Path) -> Path:
    (release,) = [path for path in (root / EXPORTS_DIRNAME).iterdir() if path.is_dir()]
    return release


def test_a_retired_export_that_is_the_only_copy_is_backed_up(
    workspace_copy: Path, tmp_path: Path
) -> None:
    release = _export_dir(workspace_copy)
    retired = release / f".tmp-ultralytics-{'a' * 32}.old"
    (release / "ultralytics").rename(retired)
    WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    listed = [entry["path"] for entry in _manifest(tmp_path / "backup")["files"]]
    assert any(f"/{retired.name}/" in path for path in listed)
    assert not any("/.tmp-ultralytics-0" in path for path in listed)


def test_a_superseded_retired_export_is_left_out(workspace_copy: Path, tmp_path: Path) -> None:
    release = _export_dir(workspace_copy)
    shutil.copytree(release / "ultralytics", release / f".tmp-ultralytics-{'a' * 32}.old")
    WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    listed = [entry["path"] for entry in _manifest(tmp_path / "backup")["files"]]
    assert not any(".old/" in path for path in listed)


def test_an_export_file_replaced_or_added_during_the_backup_is_left_out(
    workspace_copy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_copy = backup_module._copy
    vanished: list[str] = []
    appeared = _export_dir(workspace_copy) / f"ultralytics-{'b' * 32}.zip"

    def racing(source: Path, target: Path, relative: str, writes: object) -> object:
        if relative.startswith("exports/") and not vanished:
            source.unlink()
            appeared.write_bytes(b"a later export")
            vanished.append(relative)
        return real_copy(source, target, relative, writes)  # type: ignore[arg-type]

    monkeypatch.setattr(backup_module, "_copy", racing)
    WorkspaceService.backups().backup(workspace_copy, tmp_path / "backup")
    listed = [entry["path"] for entry in _manifest(tmp_path / "backup")["files"]]
    assert vanished and vanished[0] not in listed
    assert appeared.exists() and not any(path.endswith(appeared.name) for path in listed)
    assert WorkspaceService.backups().verify(tmp_path / "backup").ok


def test_a_destination_filled_during_the_backup_is_refused_not_overwritten(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    destination = tmp_path / "backup"
    real_fill = BackupService._fill

    def filling(self: BackupService, *args: object, **kwargs: object) -> object:
        destination.mkdir()
        (destination / "theirs").write_text("someone else's")
        return real_fill(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(BackupService, "_fill", filling)
    with pytest.raises(BackupDestinationRefused, match="filled by something else"):
        WorkspaceService.backups().backup(source, destination)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["backup"]
    assert [path.name for path in destination.iterdir()] == ["theirs"]


def test_a_pre_migration_backup_hard_links_exports_too(stale: Path) -> None:
    WorkspaceService.open(stale).close()
    (taken,) = _pre_migration_backups(stale)
    exported = next(path for path in sorted((taken / EXPORTS_DIRNAME).rglob("*")) if path.is_file())
    original = stale / exported.relative_to(taken)
    assert os.stat(exported).st_ino == os.stat(original).st_ino


# --- the pre-migration backup's name and refusals --------------------------------


def test_two_pre_migration_backups_in_one_second_do_not_collide(stale: Path) -> None:
    archive = SqliteDatabaseArchive()
    workspace_module._back_up_before_migrating(stale, STALE_VERSION, archive)
    workspace_module._back_up_before_migrating(stale, STALE_VERSION, archive)
    assert len(_pre_migration_backups(stale)) == 2


def test_opening_a_too_new_workspace_takes_no_backup(workspace_copy: Path) -> None:
    shutil.rmtree(workspace_copy / BACKUPS_DIRNAME)
    connection = sqlite3.connect(workspace_copy / "visionset.db")
    with connection:
        connection.execute(f"UPDATE {META_TABLE} SET format_version = ?", (HEAD_FORMAT + 1,))
    connection.close()
    with pytest.raises(WorkspaceFormatTooNew):
        WorkspaceService.open(workspace_copy)
    assert _pre_migration_backups(workspace_copy) == []


# --- a manifest names only what a backup holds ------------------------------------


def _plant(backup: Path, path: str, content: bytes) -> None:
    import hashlib

    manifest = _manifest(backup)
    manifest["files"].append(
        {"path": path, "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
    )
    _write_manifest(backup, manifest)
    (backup / path).parent.mkdir(parents=True, exist_ok=True)
    (backup / path).write_bytes(content)


@pytest.mark.parametrize(
    "path",
    [".bashrc", "uploads/x", "blobs/aa/bb/" + "c" * 64, "exports/./x", "exports//x"],
)
def test_a_manifest_naming_anything_but_workspace_content_is_refused(
    backup: Path, tmp_path: Path, path: str
) -> None:
    _plant(backup, path, b"evil")
    with pytest.raises(BackupVerificationFailed, match="manifest"):
        WorkspaceService.backups().restore(backup, tmp_path / "restored")
    assert not (tmp_path / "restored").exists()


def test_a_manifest_listing_a_path_twice_is_refused(backup: Path, tmp_path: Path) -> None:
    manifest = _manifest(backup)
    manifest["files"].append(manifest["files"][-1])
    _write_manifest(backup, manifest)
    with pytest.raises(BackupVerificationFailed, match="listed twice"):
        WorkspaceService.backups().restore(backup, tmp_path / "restored")
