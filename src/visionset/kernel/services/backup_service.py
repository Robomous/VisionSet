# usage: from visionset.kernel.services import WorkspaceService; WorkspaceService.backups()
"""Back up, verify, restore, check and recover a workspace directory.

A backup is a directory: a consistent snapshot of ``visionset.db``, every blob,
the ``exports/`` tree, and ``backup-manifest.json`` naming each file with its
size and SHA-256. Uploads, model weights, the UI session file, ``backups/`` and
the temporaries a killed writer leaves are not workspace content and are left
out. See ``docs/content/architecture/decisions/a-workspace-backup-is-a-verified-directory.md``.

A check rehearses, on a temporary copy, what opening a workspace would do. A recovery writes
a drifted one into a fresh directory, repaired; see
``docs/content/architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md``.

Nothing here opens a ``WorkspaceService``: opening migrates, and a backup has to
be takeable of a workspace this build would migrate — that is when it matters
most. The database is read through the ``DatabaseArchive`` port instead, and
``WorkspaceService.backups()`` is where the default one is composed.

Every write builds into a hidden sibling of the destination and renames it into
place last, so an interrupted one never leaves a directory that looks finished.
None ever writes into a directory that holds anything.
"""

from __future__ import annotations

import errno
import hashlib
import os
import re
import shlex
import shutil
import stat
import tempfile
from collections.abc import Callable, Iterable, Iterator, Set
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import uuid4

from pydantic import ValidationError

from visionset import __version__
from visionset.kernel.adapters.storage_faults import (
    disk_full,
    not_writable,
    storage_faults,
    translate,
)
from visionset.kernel.domain import (
    BACKUP_MANIFEST_FILENAME,
    BACKUP_MANIFEST_VERSION,
    DATABASE_OK,
    BackupEntry,
    BackupManifest,
    BackupSummary,
    RecoverySummary,
    RestoreSummary,
    VerificationSubject,
    WorkspaceCheck,
    WorkspaceOutcome,
    WorkspaceVerification,
)
from visionset.kernel.domain.layout import (
    BACKUPS_DIRNAME,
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
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
    WorkspaceNotWritable,
    WorkspaceRecoveryNotNeeded,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.ports import DatabaseArchive
from visionset.kernel.ports.database_archive import DatabaseRecovery

_CHUNK: Final = 1024 * 1024
#: A hard link that cannot be made for one of these reasons is a copy instead.
_NO_LINK: Final = frozenset({errno.EXDEV, errno.EPERM, errno.EMLINK, errno.ENOTSUP})
#: A destination that something else filled between the check and the rename.
_TAKEN: Final = frozenset({errno.ENOTEMPTY, errno.EEXIST, errno.EISDIR, errno.ENOTDIR})

#: A path at or under one of the directories blobs are sharded into.
_SHARD: Final = re.compile(r"[0-9a-f]{2}(/|$)")
#: How many missing blobs a refusal names.
_LISTED: Final = 3

_BACKUP_ACTION: Final = "writing a backup"
_RESTORE_ACTION: Final = "restoring a backup"
_RECOVER_ACTION: Final = "recovering a workspace"
_CHECK_ACTION: Final = "checking a workspace"


@dataclass(frozen=True)
class _Writes:
    """Where a backup or restore writes, so a refused write names the right place."""

    action: str
    where: str
    outside: bool
    #: What is being written, for a refusal that says none was kept.
    what: str = "backup"


_TO_DESTINATION: Final = _Writes(_BACKUP_ACTION, "backup destination", outside=True)
_TO_BACKUPS_DIR: Final = _Writes(_BACKUP_ACTION, "backups directory", outside=False)
_TO_RESTORE: Final = _Writes(_RESTORE_ACTION, "restore destination", outside=True)
_TO_RECOVERY: Final = _Writes(
    _RECOVER_ACTION, "recovery destination", outside=True, what="recovered workspace"
)
_TO_SCRATCH: Final = _Writes(_CHECK_ACTION, "temporary directory", outside=True)


@dataclass
class _Listing:
    files: dict[str, Path] = field(default_factory=dict)
    #: Symbolic links, which a backup never contains and never follows.
    links: list[str] = field(default_factory=list)


def _resolved(path: Path | str) -> Path:
    return Path(path).expanduser().resolve()


def _inside(path: Path, root: Path) -> bool:
    """Whether ``path`` is ``root`` or under it, also where names ignore case."""
    for ancestor in (path, *path.parents):
        if ancestor == root:
            return True
        with suppress(OSError):
            if ancestor.samefile(root):
                return True
    return False


def _unreadable(path: Path | str, exc: OSError) -> WorkspaceCorrupt:
    return WorkspaceCorrupt(
        f"{path} cannot be read ({exc.strerror}), so what it holds would be left out. "
        f"Make it readable, then try again"
    )


def _nothing(_: str) -> bool:
    return False


def _everything(_: str) -> bool:
    return True


def _may_hold_blobs(relative: str) -> bool:
    """The blob root or a shard: a volume's own ``lost+found`` beside them holds none."""
    return relative == "." or _SHARD.match(relative) is not None


def _may_hold_backed_up_files(relative: str) -> bool:
    top, _, rest = relative.partition("/")
    return top in (".", EXPORTS_DIRNAME) or (top == BLOBS_DIRNAME and _may_hold_blobs(rest or "."))


def _list(base: Path, *, required: Callable[[str], bool] = _nothing) -> _Listing:
    """Every file under ``base``, by POSIX path relative to it, without following links.

    What cannot be read is left out, unless ``required`` says its relative path matters:
    then it raises, for a caller that copies what this lists. What vanished meanwhile is
    left out either way.
    """
    listing = _Listing()
    if not base.is_dir():
        return listing

    def failed(exc: OSError) -> None:
        relative = Path(exc.filename).relative_to(base).as_posix()
        if required(relative) and not isinstance(exc, FileNotFoundError):
            raise _unreadable(exc.filename, exc) from exc

    for directory, dirnames, filenames in os.walk(base, followlinks=False, onerror=failed):
        here = Path(directory)
        for name in [*dirnames, *filenames]:
            path = here / name
            relative = path.relative_to(base).as_posix()
            try:
                mode = path.lstat().st_mode
            except OSError as exc:
                failed(exc)
                continue
            if stat.S_ISLNK(mode):
                listing.links.append(relative)
            elif stat.S_ISREG(mode):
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


def _copy_whole(source: Path, target: Path, relative: str, writes: _Writes) -> BackupEntry:
    try:
        return _copy(source, target, relative, writes)
    except PermissionError as exc:
        raise _unreadable(source, exc) from exc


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


@contextmanager
def _staging_for(
    destination: Path,
    writes: _Writes,
    refusal: Callable[[str], VisionSetError],
    *,
    keep_parents: bool = True,
) -> Iterator[Path]:
    """A hidden sibling to build in, removed on failure, as may be the parents this made."""
    staging = destination.with_name(f".{destination.name}.tmp-{uuid4().hex}")
    made: list[Path] = []
    try:
        try:
            with storage_faults(writes.action, writes.where, outside=writes.outside):
                for parent in reversed(destination.parents):
                    if not parent.is_dir():
                        with suppress(FileExistsError):
                            parent.mkdir()
                            made.append(parent)
                staging.mkdir()
        except (FileExistsError, NotADirectoryError) as exc:
            raise refusal(
                f"cannot write into {destination.parent}: a file is where a directory on that "
                f"path belongs. Move it aside, or choose another path"
            ) from exc
        yield staging
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        if not keep_parents:
            with suppress(OSError):
                for parent in reversed(made):
                    parent.rmdir()
        raise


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


def _refuse_links(root: Path, what: str = "backup") -> None:
    """A symbolic link under ``blobs/`` or ``exports/`` would be left out, silently."""
    for part, required in ((BLOBS_DIRNAME, _may_hold_blobs), (EXPORTS_DIRNAME, _everything)):
        links = _list(root / part, required=required).links
        if links:
            raise WorkspaceCorrupt(
                f"{root / part} holds a symbolic link ({part}/{links[0]}), which a {what} "
                f"neither follows nor copies; replace it with the files it points at, "
                f"then try again"
            )


def _require_blobs(root: Path, named: frozenset[str], held: Set[str | None]) -> None:
    missing = sorted(named - held, key=str)
    if missing:
        # A damaged row can name anything, bytes and the empty string included.
        shown = [
            name if isinstance(name, str) and name.isalnum() else repr(name)
            for name in missing[:_LISTED]
        ]
        listed = ", ".join(shown) + (", ..." if len(missing) > _LISTED else "")
        raise WorkspaceCorrupt(
            f"{len(missing)} blob(s) the database names are missing from {root / BLOBS_DIRNAME} "
            f"({listed}), and a recovered workspace would lack them too. Put them back, from a "
            f"backup if there is one, then try again; `visionset workspace verify "
            f"{shlex.quote(str(root))}` lists every one"
        )


def _export_files(exports: Path) -> list[tuple[str, Path]]:
    """The published exports, and a retired export directory that is the only copy.

    An export job's other ``.tmp-`` entries are half-built and left out. A
    retired ``.tmp-<format>-<token>.old`` is kept only when no ``<format>/`` sits
    beside it: then a kill between the job's two renames left it as the sole copy
    of that export, which the server's start-up sweep renames back.
    """
    found = []
    for relative, path in sorted(_list(exports, required=_everything).files.items()):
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
    """Back up, verify, restore, check and recover a workspace, none of which opens it."""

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
        runs is left out rather than failing it. A blob the database names that the
        workspace lacks does not fail it either: the summary lists it.

        Raises:
            NotAWorkspace: there is no workspace at ``workspace_root``, or it is a backup.
            WorkspaceCorrupt: its database carries no VisionSet schema or cannot be
                read, or ``blobs/`` or ``exports/`` holds a symbolic link or something
                that cannot be read.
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

        A blob is linked, not read, so one that is already damaged is not noticed here:
        ``verify`` reports it, and only a partial :meth:`restore` goes without it. A
        missing one is in the summary.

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

    def restore(
        self, backup: Path | str, destination: Path | str, *, partial: bool = False
    ) -> RestoreSummary:
        """Write the backup at ``backup`` into the fresh directory ``destination``.

        The backup is verified first and every file is re-hashed as it is
        copied. An older backup is restored as it is and migrates — after its
        own pre-migration backup — the first time it is opened.

        A missing or changed preview never refuses it, because it can be rendered
        again. ``partial`` also goes without any other missing or changed blob or
        export. All are left out of the workspace, and the summary lists them. A file
        the manifest does not list, one that cannot be read, and a missing or damaged
        database refuse it either way.

        Raises:
            RestoreDestinationRefused: ``destination`` holds something, is a file,
                has a file where a parent directory should be, or lies inside the
                backup.
            BackupVerificationFailed: the backup is not a backup, or does not match
                its manifest in a way this restore does not go without.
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
        try:
            _list(source, required=_may_hold_backed_up_files)
        except WorkspaceCorrupt as exc:
            # Otherwise what is there but unreadable would pass for missing.
            raise BackupVerificationFailed(f"{exc}. Nothing was restored") from exc
        report = self._verify_backup(source, manifest, readable=True)
        for path in report.mismatched:
            if (source / path).is_symlink():
                raise BackupVerificationFailed(
                    f"{source / path} is a symbolic link, which a restore does not follow. "
                    f"Replace it with the file it points at, then try again. "
                    f"Nothing was restored"
                )
        db = source / DB_FILENAME
        lost, lost_previews = self._previews_apart(db, report.missing)
        changed, changed_previews = self._previews_apart(db, report.mismatched)
        previews = tuple(sorted({*lost_previews, *changed_previews}))
        required = report.model_copy(
            update={
                "missing": (),
                "mismatched": tuple(path for path in changed if path == DB_FILENAME),
            }
        )
        blocking = (
            required
            if partial
            else report.model_copy(update={"missing": lost, "mismatched": changed})
        )
        if not blocking.ok:
            remedy = (
                ". A partial restore leaves these files out, brings back everything else "
                "and lists what it left out"
                if required.ok
                else ""
            )
            raise BackupVerificationFailed(
                f"the backup at {source} does not match its manifest ({_findings(blocking)}); "
                f"nothing was restored. Run verify on it to see every finding{remedy}"
            )
        absent = {*lost, *changed, *previews}
        restored = [entry for entry in manifest.files if entry.path not in absent]
        stamped = self._archive.format_version(source / DB_FILENAME)
        if stamped != manifest.format_version:
            raise BackupVerificationFailed(
                f"the backup's database is stamped {stamped} but its manifest says "
                f"{manifest.format_version}; nothing was restored"
            )

        with _staging_for(target, _TO_RESTORE, RestoreDestinationRefused) as staging:
            for entry in restored:
                copied = _copy(source / entry.path, staging / entry.path, entry.path, _TO_RESTORE)
                if copied != entry:
                    raise BackupVerificationFailed(
                        f"{entry.path} changed while the backup was being restored; "
                        f"nothing was restored"
                    )
            _publish(staging, target, _TO_RESTORE, RestoreDestinationRefused)
        return RestoreSummary(
            path=str(target),
            format_version=manifest.format_version,
            files=len(restored),
            bytes=sum(entry.size for entry in restored),
            migrates_on_open=manifest.format_version < latest,
            missing=lost,
            mismatched=changed,
            missing_previews=previews,
        )

    def check(self, workspace_root: Path | str) -> WorkspaceCheck:
        """What opening the workspace with this build would do, and what recovering it would.

        Rehearsed on a copy of the database in the system's temporary directory; the
        workspace is never written. Refusals are reported in the result, not raised. It
        does not hash blobs, which is ``verify``'s work, and does not say whether the
        workspace can be written or another process holds it, which refuses an upgrade.

        Raises:
            NotAWorkspace: there is no workspace at ``workspace_root``, or it is a backup.
            WorkspaceBusy: another connection held the database too long to copy.
            WorkspaceDiskFull: the temporary directory's disk filled.
            WorkspaceNotWritable: the temporary directory could not be written.
        """
        root = self._workspace_root(workspace_root)
        with storage_faults(_CHECK_ACTION, _TO_SCRATCH.where, outside=True):
            scratch = Path(tempfile.mkdtemp(prefix="visionset-check-"))
        try:
            found = self._rehearse(root, scratch / DB_FILENAME)
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        return WorkspaceCheck(
            path=str(root),
            outcome=found.outcome,
            format_version=found.format_version,
            latest_format_version=self._archive.latest_format_version,
            differences=found.differences,
            repairs=found.repairs,
            blockers=found.blockers,
            refusal=None if found.refusal is None else str(found.refusal),
        )

    def recover(self, source: Path | str, destination: Path | str) -> RecoverySummary:
        """Write a workspace whose legacy schema drifted into the fresh ``destination``.

        The source is only read. On a consistent snapshot of its database, in one
        transaction, the pending legacy migrations run, undeclared columns that hold
        nothing are dropped, indexes other than the declared ones are dropped or rebuilt,
        and the file is upgraded to this build's format. Any other difference refuses it.
        Blobs and published exports are copied as :meth:`backup` copies them. The result
        is a workspace, not a backup: it has no manifest.

        Raises:
            NotAWorkspace: there is no workspace at ``source``, or it is a backup.
            WorkspaceRecoveryNotNeeded: this build opens ``source`` as it is.
            RestoreDestinationRefused: ``destination`` holds something, is a file, has a
                file where a parent directory should be, or lies inside ``source``.
            WorkspaceSchemaMismatch: its schema differs in a way recovery may not repair,
                or its markers disagree.
            WorkspaceFormatTooNew: it was written by a later VisionSet.
            WorkspaceCorrupt: its database cannot be read or its markers cannot be told, a
                blob the database names is missing, or ``blobs/`` or ``exports/`` cannot be
                read whole, is not a directory, or is or holds a symbolic link.
            BackupVerificationFailed: a blob does not match its name, or the database
                snapshot fails SQLite's quick check.
            WorkspaceBusy: another connection held the database too long to snapshot.
            WorkspaceDiskFull: the destination's disk filled.
            WorkspaceNotWritable: the destination could not be written.
        """
        root = self._workspace_root(source)
        target = _resolved(destination)
        if _inside(target, root):
            raise RestoreDestinationRefused(
                f"cannot recover into {target}: it is inside the workspace being recovered. "
                f"Choose a directory outside {root}"
            )
        _require_fresh(target, RestoreDestinationRefused, _TO_RECOVERY.what)
        with _staging_for(
            target, _TO_RECOVERY, RestoreDestinationRefused, keep_parents=False
        ) as staging:
            db = staging / DB_FILENAME
            checked, found = self._recover_copy(root, db, _TO_RECOVERY)
            if found.format_version is None or found.outcome is WorkspaceOutcome.REFUSED:
                raise self._unrecoverable(root, found)
            if found.outcome is not WorkspaceOutcome.RECOVERABLE:
                raise WorkspaceRecoveryNotNeeded(
                    f"{root} needs no recovery: this VisionSet opens it as it is"
                    f"{self._upgrading(found)}. Nothing was written. Open it"
                )
            self._require_recoverable(root, checked, found)
            entries = self._fill_files(root, staging, link_blobs=False, writes=_TO_RECOVERY)
            _require_blobs(root, found.blobs, {entry.sha256 for entry in entries})
            size = db.stat().st_size
            _publish(staging, target, _TO_RECOVERY, RestoreDestinationRefused)
        return RecoverySummary(
            path=str(target),
            source_format_version=found.format_version,
            format_version=self._archive.latest_format_version,
            repairs=found.repairs,
            files=1 + len(entries),
            bytes=size + sum(entry.size for entry in entries),
        )

    # --- the work -----------------------------------------------------------

    def _rehearse(self, root: Path, copy: Path) -> DatabaseRecovery:
        try:
            checked, found = self._recover_copy(root, copy, _TO_SCRATCH)
        except WorkspaceCorrupt as exc:
            return DatabaseRecovery(WorkspaceOutcome.REFUSED, None, exc)
        try:
            if found.outcome is WorkspaceOutcome.RECOVERABLE:
                self._require_recoverable(root, checked, found)
            elif found.outcome is not WorkspaceOutcome.REFUSED:
                self._require_openable(root, checked, found)
        except VisionSetError as exc:
            return DatabaseRecovery(
                WorkspaceOutcome.REFUSED,
                found.format_version,
                found.refusal or exc,
                found.differences,
                blockers=(str(exc),) if found.refusal else (),
            )
        return found

    def _recover_copy(
        self, root: Path, copy: Path, writes: _Writes
    ) -> tuple[str, DatabaseRecovery]:
        """What the quick check says of a copy of the database, and what recovering it did."""
        db = root / DB_FILENAME
        self._archive.capture(db, copy, where=writes.where, action=writes.action)
        checked = self._archive.integrity(copy, quick=True)
        try:
            return checked, self._archive.recover(copy, named=db)
        except WorkspaceDiskFull as exc:
            raise disk_full(writes.action, disk=f"the {writes.where}") from exc
        except WorkspaceNotWritable as exc:
            raise not_writable(writes.action, writes.where, outside=writes.outside) from exc

    def _require_recoverable(self, root: Path, checked: str, found: DatabaseRecovery) -> None:
        if checked != DATABASE_OK:
            raise self._damaged(root, checked, _TO_RECOVERY)
        for part in (BLOBS_DIRNAME, EXPORTS_DIRNAME):
            base = root / part
            if base.is_symlink() or (base.exists() and not base.is_dir()):
                raise WorkspaceCorrupt(
                    f"{base} is a symbolic link or not a directory, so what it stands for "
                    f"would be left out; put the directory itself there, then try again"
                )
        _refuse_links(root, _TO_RECOVERY.what)
        held = _list(root / BLOBS_DIRNAME, required=_may_hold_blobs).files
        for path in (*held.values(), *(path for _, path in _export_files(root / EXPORTS_DIRNAME))):
            if not os.access(path, os.R_OK):
                raise _unreadable(path, PermissionError(errno.EACCES, os.strerror(errno.EACCES)))
        _require_blobs(root, found.blobs, {blob_digest_at(relative) for relative in held})

    def _require_openable(self, root: Path, checked: str, found: DatabaseRecovery) -> None:
        blobs, backups = root / BLOBS_DIRNAME, root / BACKUPS_DIRNAME
        if os.path.lexists(blobs) and not blobs.is_dir():
            raise WorkspaceCorrupt(f"{blobs} is not a directory")
        if found.outcome is WorkspaceOutcome.CURRENT:
            return
        if checked != DATABASE_OK:
            raise self._damaged(root, checked, _TO_BACKUPS_DIR)
        _refuse_links(root)
        if os.path.lexists(backups) and not backups.is_dir():
            raise BackupDestinationRefused(
                f"{backups} is not a directory, so the backup an upgrade takes first cannot "
                f"be written there. Move it aside, then try again"
            )

    def _unrecoverable(self, root: Path, found: DatabaseRecovery) -> VisionSetError:
        if not found.blockers and found.refusal is not None:
            return found.refusal
        return WorkspaceSchemaMismatch(
            f"{root / DB_FILENAME} is stamped at format_version {found.format_version} and "
            f"cannot be recovered: {'; '.join(found.blockers)}. Recovery drops only undeclared "
            f"columns that hold nothing and rebuilds only indexes. Nothing was written, and "
            f"the workspace was not changed. Use the VisionSet that wrote it"
        )

    def _upgrading(self, found: DatabaseRecovery) -> str:
        if found.outcome is WorkspaceOutcome.CURRENT:
            return ""
        return (
            f", upgrading it from format_version {found.format_version} to "
            f"{self._archive.latest_format_version} after backing it up"
        )

    @staticmethod
    def _damaged(root: Path, checked: str, writes: _Writes) -> BackupVerificationFailed:
        return BackupVerificationFailed(
            f"the snapshot of {root / DB_FILENAME} fails SQLite's quick check "
            f"({checked}); no {writes.what} was kept. Run verify on the workspace"
        )

    def _workspace_root(self, path: Path | str) -> Path:
        root = _resolved(path)
        if (root / BACKUP_MANIFEST_FILENAME).is_file():
            raise NotAWorkspace(
                f"{root} is a VisionSet backup, not a workspace; restore it first, then use "
                f"the restored workspace"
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
        with _staging_for(destination, writes, BackupDestinationRefused) as staging:
            entries = self._fill(root, staging, link_blobs=link_blobs, writes=writes)
            checked = self._archive.integrity(staging / DB_FILENAME, quick=True)
            if checked != DATABASE_OK:
                raise self._damaged(root, checked, writes)
            format_version = self._archive.format_version(staging / DB_FILENAME)
            if format_version is None:
                raise WorkspaceCorrupt(f"the snapshot of {root / DB_FILENAME} carries no schema")
            named = self._archive.referenced_blobs(staging / DB_FILENAME)
            lost, previews = self._previews_apart(
                staging / DB_FILENAME,
                {blob_path(blob) for blob in named} - {entry.path for entry in entries},
            )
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
        return BackupSummary(
            path=str(destination),
            format_version=manifest.format_version,
            visionset_version=manifest.visionset_version,
            created_at=manifest.created_at,
            files=len(entries),
            bytes=sum(entry.size for entry in entries),
            missing=lost,
            missing_previews=previews,
        )

    def _previews_apart(
        self, db: Path, paths: Iterable[str]
    ) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """``paths`` in order, with the paths only a preview names split off."""
        rendered = {blob_path(blob) for blob in self._archive.preview_blobs(db)}
        found = sorted(paths)
        return (
            tuple(path for path in found if path not in rendered),
            tuple(path for path in found if path in rendered),
        )

    def _fill(
        self, root: Path, staging: Path, *, link_blobs: bool, writes: _Writes
    ) -> list[BackupEntry]:
        self._archive.snapshot(
            root / DB_FILENAME, staging / DB_FILENAME, where=writes.where, outside=writes.outside
        )
        size, digest = _hash(staging / DB_FILENAME)
        database = BackupEntry(path=DB_FILENAME, size=size, sha256=digest)
        return [database, *self._fill_files(root, staging, link_blobs=link_blobs, writes=writes)]

    def _fill_files(
        self, root: Path, staging: Path, *, link_blobs: bool, writes: _Writes
    ) -> list[BackupEntry]:
        entries: list[BackupEntry] = []
        for relative, path in sorted(
            _list(root / BLOBS_DIRNAME, required=_may_hold_blobs).files.items()
        ):
            blob = blob_digest_at(relative)
            if blob is None:
                continue
            name = f"{BLOBS_DIRNAME}/{relative}"
            if link_blobs:
                entries.append(_link(path, staging / name, name, blob, writes))
                continue
            entry = _copy_whole(path, staging / name, name, writes)
            if entry.sha256 != blob:
                raise BackupVerificationFailed(
                    f"the blob {name} no longer matches its name, so it is damaged; no "
                    f"{writes.what} was kept. Run verify on the workspace to see every damaged blob"
                )
            entries.append(entry)
        for relative, path in _export_files(root / EXPORTS_DIRNAME):
            name = f"{EXPORTS_DIRNAME}/{relative}"
            try:
                if link_blobs:
                    entries.append(_link(path, staging / name, name, None, writes))
                else:
                    entries.append(_copy_whole(path, staging / name, name, writes))
            except FileNotFoundError:
                # An export job swapped this directory out while the backup ran;
                # what it replaced is no longer part of the workspace.
                continue
        return entries

    def _verify_backup(
        self, backup: Path, manifest: BackupManifest | None = None, *, readable: bool = False
    ) -> WorkspaceVerification:
        """``readable`` raises for a file that cannot be read, rather than calling it changed."""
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
            try:
                found = _hash(on_disk[path])
            except OSError as exc:
                if readable:
                    raise BackupVerificationFailed(
                        f"{on_disk[path]} cannot be read ({exc.strerror}). Make it readable, "
                        f"then try again. Nothing was restored"
                    ) from exc
                mismatched.append(path)
                continue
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
