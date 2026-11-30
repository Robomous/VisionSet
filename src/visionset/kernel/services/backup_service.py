# usage: from visionset.kernel.services import WorkspaceService; WorkspaceService.backups()
"""Back up, verify and restore a workspace directory.

A backup is a directory: a consistent snapshot of ``visionset.db``, every blob,
the ``exports/`` tree, and ``backup-manifest.json`` naming each file with its
size and SHA-256. Uploads, model weights, the UI session file, ``backups/`` and
the temporaries a killed writer leaves are not workspace content and are left
out. See ``docs/content/architecture/decisions/a-workspace-backup-is-a-verified-directory.md``.

Nothing here opens a ``WorkspaceService``: opening migrates, and a backup has to
be takeable of a workspace this build would migrate — that is when it matters
most. The database is read through the ``DatabaseArchive`` port instead, and
``WorkspaceService.backups()`` is where the default one is composed.

Both writes build into a hidden sibling of the destination and rename it into
place last, so an interrupted backup or restore never leaves a directory that
looks finished. Neither ever writes into a directory that holds anything.
"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import uuid4

from pydantic import ValidationError

from visionset import __version__
from visionset.kernel.adapters.storage_faults import storage_faults, translate
from visionset.kernel.domain import (
    BACKUP_MANIFEST_FILENAME,
    BACKUP_MANIFEST_VERSION,
    DATABASE_OK,
    BackupEntry,
    BackupManifest,
    BackupSummary,
    RestoreSummary,
    VerificationSubject,
    WorkspaceVerification,
)
from visionset.kernel.domain.layout import (
    BLOBS_DIRNAME,
    DB_FILENAME,
    EXPORT_TEMP_PREFIX,
    EXPORTS_DIRNAME,
    RETIRED_EXPORT_NAME,
    blob_digest_at,
    blob_path,
    is_blob_temporary_name,
)
from visionset.kernel.errors import (
    BackupDestinationRefused,
    BackupVerificationFailed,
    NotAWorkspace,
    RestoreDestinationRefused,
    VisionSetError,
    WorkspaceCorrupt,
    WorkspaceFormatTooNew,
)
from visionset.kernel.ports import DatabaseArchive

_CHUNK: Final = 1024 * 1024
#: A hard link that cannot be made for one of these reasons is a copy instead.
_NO_LINK: Final = frozenset({errno.EXDEV, errno.EPERM, errno.EMLINK, errno.ENOTSUP})
#: A destination that something else filled between the check and the rename.
_TAKEN: Final = frozenset({errno.ENOTEMPTY, errno.EEXIST, errno.EISDIR, errno.ENOTDIR})

_BACKUP_ACTION: Final = "writing a backup"
_RESTORE_ACTION: Final = "restoring a backup"


@dataclass(frozen=True)
class _Writes:
    """Where a backup or restore writes, so a refused write names the right place."""

    action: str
    where: str
    outside: bool


_TO_DESTINATION: Final = _Writes(_BACKUP_ACTION, "backup destination", outside=True)
_TO_BACKUPS_DIR: Final = _Writes(_BACKUP_ACTION, "backups directory", outside=False)
_TO_RESTORE: Final = _Writes(_RESTORE_ACTION, "restore destination", outside=True)


@dataclass
class _Listing:
    files: dict[str, Path] = field(default_factory=dict)
    #: Symbolic links, which a backup never contains and never follows.
    links: list[str] = field(default_factory=list)


def _resolved(path: Path | str) -> Path:
    return Path(path).expanduser().resolve()


def _inside(path: Path, root: Path) -> bool:
    return path == root or path.is_relative_to(root)


def _list(base: Path) -> _Listing:
    """Every file under ``base``, by POSIX path relative to it, without following links."""
    listing = _Listing()
    if not base.is_dir():
        return listing
    for directory, dirnames, filenames in os.walk(base, followlinks=False):
        here = Path(directory)
        for name in [*dirnames, *filenames]:
            path = here / name
            relative = path.relative_to(base).as_posix()
            if path.is_symlink():
                listing.links.append(relative)
            elif name in filenames and path.is_file():
                listing.files[relative] = path
    return listing


def _hash(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as reader:
        while chunk := reader.read(_CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def _copy(source: Path, target: Path, relative: str, writes: _Writes) -> BackupEntry:
    """Copy one file, hashing what was read. Only the writing side is a storage fault."""
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as reader:
        with storage_faults(writes.action, writes.where, outside=writes.outside):
            target.parent.mkdir(parents=True, exist_ok=True)
            writer = target.open("xb")
        try:
            while chunk := reader.read(_CHUNK):
                digest.update(chunk)
                size += len(chunk)
                with storage_faults(writes.action, writes.where, outside=writes.outside):
                    writer.write(chunk)
        finally:
            with storage_faults(writes.action, writes.where, outside=writes.outside):
                writer.close()
    return BackupEntry(path=relative, size=size, sha256=digest.hexdigest())


def _link(
    source: Path, target: Path, relative: str, digest: str | None, writes: _Writes
) -> BackupEntry:
    """Hard-link one file that is never rewritten in place: a blob, or a published export.

    Falls back to a copy where a link cannot be made. A source that vanished
    raises ``FileNotFoundError``, before anything is written.
    """
    with storage_faults(writes.action, writes.where, outside=writes.outside):
        target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except FileNotFoundError:
        raise
    except OSError as exc:
        if exc.errno in _NO_LINK:
            return _copy(source, target, relative, writes)
        fault = translate(exc, writes.action, writes.where, outside=writes.outside)
        if fault is not None:
            raise fault from exc
        raise
    if digest is None:
        size, digest = _hash(target)
        return BackupEntry(path=relative, size=size, sha256=digest)
    # A blob is recorded by its name rather than re-read: the point of linking
    # is not reading every blob before a migration. One that no longer matches
    # its name is reported by ``verify`` as mismatched, which is the truth.
    return BackupEntry(path=relative, size=target.stat().st_size, sha256=digest)


def _require_fresh(destination: Path, refusal: Callable[[str], VisionSetError], what: str) -> None:
    if destination.is_symlink() or (destination.exists() and not destination.is_dir()):
        raise refusal(f"cannot write a {what} to {destination}: it is not a directory")
    if destination.is_dir() and any(destination.iterdir()):
        raise refusal(
            f"cannot write a {what} into {destination}: it is not empty. "
            f"Choose a path that does not exist, or an empty directory"
        )


def _staging_for(
    destination: Path, writes: _Writes, refusal: Callable[[str], VisionSetError]
) -> Path:
    staging = destination.with_name(f".{destination.name}.tmp-{uuid4().hex}")
    try:
        with storage_faults(writes.action, writes.where, outside=writes.outside):
            destination.parent.mkdir(parents=True, exist_ok=True)
            staging.mkdir()
    except (FileExistsError, NotADirectoryError) as exc:
        raise refusal(
            f"cannot write into {destination.parent}: a file is where a directory on that "
            f"path belongs. Move it aside, or choose another path"
        ) from exc
    return staging


def _publish(
    staging: Path, destination: Path, writes: _Writes, refusal: Callable[[str], VisionSetError]
) -> None:
    try:
        with storage_faults(writes.action, writes.where, outside=writes.outside):
            if destination.is_dir():
                destination.rmdir()
            staging.rename(destination)
    except OSError as exc:
        if exc.errno not in _TAKEN:
            raise
        raise refusal(
            f"{destination} was filled by something else while this was being written; "
            f"nothing was put there. Choose another path"
        ) from exc


def _refuse_links(root: Path) -> None:
    """A symbolic link under ``blobs/`` or ``exports/`` would be left out, silently."""
    for part in (BLOBS_DIRNAME, EXPORTS_DIRNAME):
        links = _list(root / part).links
        if links:
            raise WorkspaceCorrupt(
                f"{root / part} holds a symbolic link ({part}/{links[0]}), which a backup "
                f"neither follows nor copies; replace it with the files it points at, "
                f"then try again"
            )


def _export_files(exports: Path) -> list[tuple[str, Path]]:
    """The published exports, and a retired export directory that is the only copy.

    An export job's other ``.tmp-`` entries are half-built and left out. A
    retired ``.tmp-<format>-<token>.old`` is kept only when no ``<format>/`` sits
    beside it: then a kill between the job's two renames left it as the sole copy
    of that export, which the server's start-up sweep renames back.
    """
    found = []
    for relative, path in sorted(_list(exports).files.items()):
        parts = relative.split("/")
        temporary = [i for i, part in enumerate(parts) if part.startswith(EXPORT_TEMP_PREFIX)]
        if temporary:
            retired = RETIRED_EXPORT_NAME.match(parts[1]) if len(parts) > 2 else None
            if temporary != [1] or retired is None:
                continue
            if (exports / parts[0] / retired.group("format")).exists():
                continue
        found.append((relative, path))
    return found


def _read_manifest(backup: Path) -> BackupManifest:
    try:
        return BackupManifest.model_validate_json((backup / BACKUP_MANIFEST_FILENAME).read_bytes())
    except FileNotFoundError as exc:
        raise BackupVerificationFailed(
            f"{backup} is not a VisionSet backup: it has no {BACKUP_MANIFEST_FILENAME}"
        ) from exc
    except (OSError, ValidationError) as exc:
        raise BackupVerificationFailed(
            f"the manifest of {backup} cannot be read, so nothing in it can be checked: {exc}"
        ) from exc


def _findings(report: WorkspaceVerification) -> str:
    parts = [
        f"{len(found)} {label}"
        for found, label in (
            (report.missing, "missing"),
            (report.mismatched, "changed"),
            (report.unexpected, "unlisted"),
        )
        if found
    ]
    if report.database != DATABASE_OK:
        parts.append(f"a database that fails its integrity check ({report.database})")
    return ", ".join(parts)


class BackupService:
    """Backup, verify and restore, for a workspace that is open, closed or out of date."""

    def __init__(self, database_archive: DatabaseArchive) -> None:
        self._archive = database_archive

    def backup(
        self, workspace_root: Path | str, destination: Path | str, *, link_blobs: bool = False
    ) -> BackupSummary:
        """Write a backup of the workspace at ``workspace_root`` to ``destination``.

        The workspace may be open in another process; the database is copied as
        one consistent snapshot. ``link_blobs`` hard-links blobs and published
        exports instead of copying them, falling back to a copy across file
        systems — a backup on the same disk then shares their storage, and does
        not survive that disk. An export file that is replaced while the backup
        runs is left out rather than failing it.

        Raises:
            NotAWorkspace: there is no workspace at ``workspace_root``, or it is a backup.
            WorkspaceCorrupt: its database carries no VisionSet schema or cannot be
                read, or ``blobs/`` or ``exports/`` holds a symbolic link.
            BackupDestinationRefused: ``destination`` holds something, is a file,
                has a file where a parent directory should be, or lies inside the
                workspace.
            BackupVerificationFailed: a blob does not match its name, or the
                database snapshot fails SQLite's quick check.
            WorkspaceBusy: another connection held the database too long to snapshot.
            WorkspaceDiskFull: the destination's disk filled.
            WorkspaceNotWritable: the destination could not be written.
        """
        root = self._workspace_root(workspace_root)
        target = _resolved(destination)
        if _inside(target, root):
            raise BackupDestinationRefused(
                f"cannot write a backup to {target}: it is inside the workspace it backs up. "
                f"Choose a directory outside {root}"
            )
        return self._write(root, target, link_blobs=link_blobs, writes=_TO_DESTINATION)

    def back_up_before_migrating(self, workspace_root: Path, destination: Path) -> BackupSummary:
        """The backup ``WorkspaceService.open`` takes into the workspace's own ``backups/``.

        Raises:
            BackupDestinationRefused: ``destination`` already holds something, or
                ``backups/`` is a file.
            WorkspaceCorrupt: the database cannot be read, or ``blobs/`` or
                ``exports/`` holds a symbolic link.
            BackupVerificationFailed: the database snapshot fails SQLite's quick check.
            WorkspaceBusy: another connection held the database too long to snapshot.
            WorkspaceDiskFull: the workspace's disk filled.
            WorkspaceNotWritable: ``backups/`` could not be written.
        """
        return self._write(workspace_root, destination, link_blobs=True, writes=_TO_BACKUPS_DIR)

    def verify(self, path: Path | str) -> WorkspaceVerification:
        """Check a backup against its manifest, or a workspace's blobs and database.

        Reads only. A live workspace is neither migrated nor written, and its
        blob temporaries and ``backups/`` are not examined. Damage is reported
        in the result, never raised.

        Raises:
            NotAWorkspace: ``path`` is neither a backup nor a workspace.
            BackupVerificationFailed: the backup's manifest cannot be read.
        """
        target = _resolved(path)
        if (target / BACKUP_MANIFEST_FILENAME).is_file():
            return self._verify_backup(target)
        if (target / DB_FILENAME).is_file():
            return self._verify_workspace(target)
        raise NotAWorkspace(
            f"{target} is neither a VisionSet backup (no {BACKUP_MANIFEST_FILENAME}) "
            f"nor a workspace (no {DB_FILENAME})"
        )

    def restore(self, backup: Path | str, destination: Path | str) -> RestoreSummary:
        """Write the backup at ``backup`` into the fresh directory ``destination``.

        The backup is verified first and every file is re-hashed as it is
        copied. An older backup is restored as it is and migrates — after its
        own pre-migration backup — the first time it is opened.

        Raises:
            RestoreDestinationRefused: ``destination`` holds something, is a file,
                has a file where a parent directory should be, or lies inside the
                backup.
            BackupVerificationFailed: the backup is not a backup, or does not match
                its manifest.
            WorkspaceFormatTooNew: the backup was taken by a later VisionSet.
            WorkspaceDiskFull: the destination's disk filled.
            WorkspaceNotWritable: the destination could not be written.
        """
        source = _resolved(backup)
        target = _resolved(destination)
        if _inside(target, source):
            raise RestoreDestinationRefused(
                f"cannot restore into {target}: it is inside the backup being restored"
            )
        _require_fresh(target, RestoreDestinationRefused, "restored workspace")
        manifest = _read_manifest(source)
        latest = self._archive.latest_format_version
        if manifest.format_version > latest:
            raise WorkspaceFormatTooNew(
                f"the backup at {source} holds format_version {manifest.format_version}, "
                f"newer than this VisionSet understands (max {latest}); restore it with "
                f"the VisionSet that took it, or a later one"
            )
        report = self._verify_backup(source, manifest)
        if not report.ok:
            raise BackupVerificationFailed(
                f"the backup at {source} does not match its manifest ({_findings(report)}); "
                f"nothing was restored. Run verify on it to see every finding"
            )
        stamped = self._archive.format_version(source / DB_FILENAME)
        if stamped != manifest.format_version:
            raise BackupVerificationFailed(
                f"the backup's database is stamped {stamped} but its manifest says "
                f"{manifest.format_version}; nothing was restored"
            )

        staging = _staging_for(target, _TO_RESTORE, RestoreDestinationRefused)
        try:
            for entry in manifest.files:
                copied = _copy(source / entry.path, staging / entry.path, entry.path, _TO_RESTORE)
                if copied != entry:
                    raise BackupVerificationFailed(
                        f"{entry.path} changed while the backup was being restored; "
                        f"nothing was restored"
                    )
            _publish(staging, target, _TO_RESTORE, RestoreDestinationRefused)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        return RestoreSummary(
            path=str(target),
            format_version=manifest.format_version,
            files=len(manifest.files),
            bytes=sum(entry.size for entry in manifest.files),
            migrates_on_open=manifest.format_version < latest,
        )

    # --- the work -----------------------------------------------------------

    def _workspace_root(self, path: Path | str) -> Path:
        root = _resolved(path)
        if (root / BACKUP_MANIFEST_FILENAME).is_file():
            raise NotAWorkspace(
                f"{root} is a VisionSet backup, not a workspace; restore it first, then back "
                f"up the restored workspace"
            )
        if not (root / DB_FILENAME).is_file():
            raise NotAWorkspace(f"{root} is not a VisionSet workspace (no {DB_FILENAME})")
        return root

    def _write(
        self, root: Path, destination: Path, *, link_blobs: bool, writes: _Writes
    ) -> BackupSummary:
        _require_fresh(destination, BackupDestinationRefused, "backup")
        if self._archive.format_version(root / DB_FILENAME) is None:
            raise WorkspaceCorrupt(
                f"{root / DB_FILENAME} carries no VisionSet schema; there is nothing to back up"
            )
        _refuse_links(root)
        staging = _staging_for(destination, writes, BackupDestinationRefused)
        try:
            entries = self._fill(root, staging, link_blobs=link_blobs, writes=writes)
            checked = self._archive.integrity(staging / DB_FILENAME, quick=True)
            if checked != DATABASE_OK:
                raise BackupVerificationFailed(
                    f"the snapshot of {root / DB_FILENAME} fails SQLite's quick check "
                    f"({checked}); no backup was kept. Run verify on the workspace"
                )
            format_version = self._archive.format_version(staging / DB_FILENAME)
            if format_version is None:
                raise WorkspaceCorrupt(f"the snapshot of {root / DB_FILENAME} carries no schema")
            manifest = BackupManifest(
                manifest_version=BACKUP_MANIFEST_VERSION,
                visionset_version=__version__,
                format_version=format_version,
                created_at=datetime.now(UTC),
                files=tuple(entries),
            )
            with storage_faults(writes.action, writes.where, outside=writes.outside):
                (staging / BACKUP_MANIFEST_FILENAME).write_text(
                    manifest.model_dump_json(indent=2) + "\n", encoding="utf-8"
                )
            _publish(staging, destination, writes, BackupDestinationRefused)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
        return BackupSummary(
            path=str(destination),
            format_version=manifest.format_version,
            visionset_version=manifest.visionset_version,
            created_at=manifest.created_at,
            files=len(entries),
            bytes=sum(entry.size for entry in entries),
        )

    def _fill(
        self, root: Path, staging: Path, *, link_blobs: bool, writes: _Writes
    ) -> list[BackupEntry]:
        self._archive.snapshot(
            root / DB_FILENAME, staging / DB_FILENAME, where=writes.where, outside=writes.outside
        )
        size, digest = _hash(staging / DB_FILENAME)
        entries = [BackupEntry(path=DB_FILENAME, size=size, sha256=digest)]
        for relative, path in sorted(_list(root / BLOBS_DIRNAME).files.items()):
            blob = blob_digest_at(relative)
            if blob is None:
                continue
            name = f"{BLOBS_DIRNAME}/{relative}"
            if link_blobs:
                entries.append(_link(path, staging / name, name, blob, writes))
                continue
            entry = _copy(path, staging / name, name, writes)
            if entry.sha256 != blob:
                raise BackupVerificationFailed(
                    f"the blob {name} no longer matches its name, so it is damaged; no backup "
                    f"was kept. Run verify on the workspace to see every damaged blob"
                )
            entries.append(entry)
        for relative, path in _export_files(root / EXPORTS_DIRNAME):
            name = f"{EXPORTS_DIRNAME}/{relative}"
            try:
                if link_blobs:
                    entries.append(_link(path, staging / name, name, None, writes))
                else:
                    entries.append(_copy(path, staging / name, name, writes))
            except FileNotFoundError:
                # An export job swapped this directory out while the backup ran;
                # what it replaced is no longer part of the workspace.
                continue
        return entries

    def _verify_backup(
        self, backup: Path, manifest: BackupManifest | None = None
    ) -> WorkspaceVerification:
        manifest = manifest or _read_manifest(backup)
        listing = _list(backup)
        on_disk = dict(listing.files)
        on_disk.pop(BACKUP_MANIFEST_FILENAME, None)
        listed = {entry.path: entry for entry in manifest.files}
        mismatched = [path for path in listing.links if path in listed]
        unexpected = [path for path in listing.links if path not in listed]
        unexpected += [path for path in on_disk if path not in listed]
        missing = {path for path in listed if path not in on_disk and path not in listing.links}
        db = backup / DB_FILENAME
        if db.is_file():
            referenced = {blob_path(blob) for blob in self._archive.referenced_blobs(db)}
            missing |= referenced - listed.keys()
        for path, entry in listed.items():
            if path not in on_disk:
                continue
            found = self._digest_of(on_disk[path])
            named = (
                blob_digest_at(path.removeprefix(f"{BLOBS_DIRNAME}/"))
                if path.startswith(f"{BLOBS_DIRNAME}/")
                else None
            )
            if found != (entry.size, entry.sha256) or named not in (None, entry.sha256):
                mismatched.append(path)
        return WorkspaceVerification(
            subject=VerificationSubject.BACKUP,
            format_version=manifest.format_version,
            files_checked=len(listed),
            missing=tuple(sorted(missing)),
            mismatched=tuple(sorted(mismatched)),
            unexpected=tuple(sorted(unexpected)),
            database=self._archive.integrity(db) if db.is_file() else "missing",
        )

    def _verify_workspace(self, root: Path) -> WorkspaceVerification:
        db = root / DB_FILENAME
        listing = _list(root / BLOBS_DIRNAME)
        present: set[str] = set()
        mismatched: list[str] = []
        unexpected = [f"{BLOBS_DIRNAME}/{path}" for path in listing.links]
        for relative, path in listing.files.items():
            name = f"{BLOBS_DIRNAME}/{relative}"
            blob = blob_digest_at(relative)
            if blob is None:
                if "/" in relative or not is_blob_temporary_name(relative):
                    unexpected.append(name)
                continue
            present.add(blob)
            found = self._digest_of(path)
            if found is None or found[1] != blob:
                mismatched.append(name)
        missing = [blob_path(blob) for blob in self._archive.referenced_blobs(db) - present]
        return WorkspaceVerification(
            subject=VerificationSubject.WORKSPACE,
            format_version=self._archive.format_version(db),
            files_checked=len(present),
            missing=tuple(sorted(missing)),
            mismatched=tuple(sorted(mismatched)),
            unexpected=tuple(sorted(unexpected)),
            database=self._archive.integrity(db),
        )

    @staticmethod
    def _digest_of(path: Path) -> tuple[int, str] | None:
        try:
            return _hash(path)
        except OSError:
            return None
