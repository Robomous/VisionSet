"""Default DatabaseArchive adapter: SQLite's online backup API, and read-only inspection.

The workspace may be open in another process while a backup runs, so the database
is copied with ``sqlite3.Connection.backup`` — a consistent snapshot that includes
whatever the write-ahead log holds — rather than by copying the file. The one exception
is ``capture``, which copies the files of a database SQLite cannot read without writing.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from contextlib import suppress
from dataclasses import replace
from pathlib import Path
from typing import Final

from visionset.kernel.adapters import _tables as t
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.adapters.sqlite_metadata_store import SqliteMetadataStore
from visionset.kernel.adapters.storage_faults import disk_full, not_writable, storage_faults
from visionset.kernel.domain import WorkspaceOutcome
from visionset.kernel.errors import VisionSetError, WorkspaceBusy, WorkspaceCorrupt
from visionset.kernel.ports.database_archive import DatabaseRecovery

_SIDECARS: Final = ("-wal", "-shm")
#: What opening the database read-write could write into it.
_LOGS: Final = ("-wal", "-journal")
_COPIED: Final = ("", *_LOGS)
_ATTEMPTS: Final = 3
_PAUSE: Final = 0.2
_CHUNK: Final = 1024 * 1024

#: Every column that names a blob, by table. A table an older generation lacks is skipped.
_BLOB_COLUMNS: Final = (
    (t.AssetRow.__tablename__, ("content_hash", "thumbnail_hash")),
    (t.ReleaseRow.__tablename__, ("manifest_hash",)),
    (t.VideoImportFrameRow.__tablename__, ("content_hash", "thumbnail_hash")),
    (t.AssetDepthRow.__tablename__, ("content_hash",)),
    (t.AssetEmbeddingRow.__tablename__, ("content_hash",)),
)
#: The one of those columns whose blobs are rendered from another blob.
_PREVIEW_COLUMN: Final = "thumbnail_hash"

_ACTION: Final = "writing a backup"


def _uri(db_path: Path, query: str) -> str:
    return f"{db_path.resolve().as_uri()}?{query}"


def _inspecting(db_path: Path) -> sqlite3.Connection:
    """A connection for a verify: it writes nothing, not even the sidecars of a closed database.

    ``mode=ro`` on a WAL database creates ``-wal`` and ``-shm`` and leaves them
    behind. When neither exists the database is not open anywhere, and
    ``immutable`` reads the main file without taking a lock. That is honest only
    while nothing starts writing: a writer that opens the workspace during a
    verify can make the check report damage that is not there, and re-running
    it settles which. A backup never reads this way — see :func:`_snapshotting`.
    """
    live = any(db_path.with_name(db_path.name + suffix).exists() for suffix in _SIDECARS)
    return sqlite3.connect(_uri(db_path, "mode=ro" if live else "mode=ro&immutable=1"), uri=True)


def _naming(db_path: Path) -> sqlite3.Connection:
    """:func:`_inspecting`, where one name that is not UTF-8 does not hide the others."""
    connection = _inspecting(db_path)
    connection.text_factory = lambda raw: raw.decode("utf-8", "replace")
    return connection


def _snapshotting(db_path: Path) -> sqlite3.Connection:
    """A connection that takes SQLite's locks, so a writer starting mid-copy cannot tear it.

    Read-write so that, being the last connection, its close checkpoints and
    removes the sidecars it created rather than leaving them beside a closed
    workspace; ``query_only`` keeps it from writing anything else. A read-only
    file or directory falls back to ``mode=ro``, which may leave sidecars behind.
    """
    try:
        connection = sqlite3.connect(_uri(db_path, "mode=rw"), uri=True)
        connection.execute("PRAGMA query_only = ON")
        connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.OperationalError:
        return sqlite3.connect(_uri(db_path, "mode=ro"), uri=True)
    return connection


def _tables(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {name for (name,) in rows}


def _named_blobs(connection: sqlite3.Connection, *, previews: bool = True) -> frozenset[str]:
    present = _tables(connection)
    found: set[str] = set()
    for table, columns in _BLOB_COLUMNS:
        if table not in present:
            continue
        for column in columns:
            if column == _PREVIEW_COLUMN and not previews:
                continue
            rows = connection.execute(
                f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL"
            )
            found.update(value for (value,) in rows)
    return frozenset(found)


def _reading(real: Path) -> sqlite3.Connection:
    """A connection holding a read lock, opened so that nothing in the file changes.

    Read-write only when there is no log a close could fold in and no journal an open
    could roll back; it then removes the sidecars it creates.
    """
    logged = any(real.with_name(real.name + suffix).exists() for suffix in _LOGS)
    source = sqlite3.connect(_uri(real, "mode=ro"), uri=True) if logged else _snapshotting(real)
    try:
        source.execute("BEGIN")
        source.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.Error:
        source.close()
        raise
    return source


def _close_unfolded(source: sqlite3.Connection, real: Path) -> None:
    """Close ``source`` without folding in a log another process left while it was open.

    A log that holds nothing is this connection's own, and closing removes it. Otherwise a
    read-only connection outlives it: only the last to close checkpoints, and that one cannot.
    """
    log = real.with_name(f"{real.name}-wal")
    if not (log.exists() and log.stat().st_size):
        source.close()
        return
    keeper = sqlite3.connect(_uri(real, "mode=ro"), uri=True)
    try:
        with suppress(sqlite3.Error):
            keeper.execute("SELECT count(*) FROM sqlite_master").fetchone()
        source.close()
    finally:
        keeper.close()


def _copy_online(source: sqlite3.Connection, target: Path) -> None:
    copy = sqlite3.connect(target)
    try:
        source.backup(copy)
        copy.execute("PRAGMA journal_mode = DELETE")
    finally:
        copy.close()


def _settle(db_path: Path) -> None:
    """Replay whatever log or journal lies beside a private copy, leaving one file."""
    connection = sqlite3.connect(db_path)
    try:
        connection.execute("PRAGMA journal_mode = DELETE")
    finally:
        connection.close()


def _copy_files(real: Path, target: Path, *, where: str, action: str) -> None:
    """Copy the database with its log and journal, or refuse: never a mix of two moments.

    Only for a file SQLite could not open for reading, so no lock is held. Files whose
    identity, times and bytes are the same before and after the copy did not change
    during it, so the copy is what a crash at that moment would have left, and SQLite
    recovers that from the log or journal copied with it.
    """
    pairs = [(real.with_name(real.name + s), target.with_name(target.name + s)) for s in _COPIED]
    for attempt in range(_ATTEMPTS):
        if attempt:
            time.sleep(_PAUSE)
        try:
            before = [_state(path) for path, _ in pairs]
            if before[0] is None:
                raise FileNotFoundError(real)
            copied = [
                None if state is None else _copy_bytes(path, to, where=where, action=action)
                for state, (path, to) in zip(before, pairs, strict=True)
            ]
            again = [
                None if state is None else _digest(path)
                for state, (path, _) in zip(before, pairs, strict=True)
            ]
            if copied == again and before == [_state(path) for path, _ in pairs]:
                return
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise WorkspaceCorrupt(f"{real} cannot be read: {exc.strerror}") from exc
        for _, to in pairs[1:]:
            to.unlink(missing_ok=True)
    raise WorkspaceBusy(f"{real} kept changing while it was being copied; try again")


def _state(path: Path) -> tuple[int, ...] | None:
    try:
        found = path.stat()
    except FileNotFoundError:
        return None
    return (found.st_dev, found.st_ino, found.st_size, found.st_mtime_ns, found.st_ctime_ns)


def _digest(path: Path) -> str:
    with path.open("rb") as reader:
        return hashlib.file_digest(reader, "sha256").hexdigest()


def _copy_bytes(path: Path, to: Path, *, where: str, action: str) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as reader:
        with storage_faults(action, where, outside=True):
            writer = to.open("wb")
        with writer:
            while chunk := reader.read(_CHUNK):
                digest.update(chunk)
                with storage_faults(action, where, outside=True):
                    writer.write(chunk)
                    writer.flush()
    return digest.hexdigest()


def _name(exc: sqlite3.Error) -> str:
    return getattr(exc, "sqlite_errorname", "")


def _fault(
    exc: sqlite3.Error, db_path: Path, action: str, where: str, *, outside: bool
) -> VisionSetError:
    name = _name(exc)
    if name == "SQLITE_FULL":
        return disk_full(action, disk=f"the {where}" if outside else "the workspace")
    if name.startswith(("SQLITE_BUSY", "SQLITE_LOCKED")):
        return WorkspaceBusy(
            f"{db_path} is held by another connection and could not be snapshotted; try again"
        )
    if name.startswith("SQLITE_READONLY"):
        return not_writable(action, where, outside=outside)
    return WorkspaceCorrupt(f"{db_path} could not be copied: {exc}")


class SqliteDatabaseArchive:
    @property
    def latest_format_version(self) -> int:
        return max(format_version for _, format_version in FORMATS)

    def format_version(self, db_path: Path) -> int | None:
        try:
            connection = _inspecting(db_path)
        except sqlite3.Error:
            return None
        try:
            if META_TABLE not in _tables(connection):
                return None
            row = connection.execute(f"SELECT format_version FROM {META_TABLE}").fetchone()
        except sqlite3.Error:
            return None
        finally:
            connection.close()
        return None if row is None else int(row[0])

    def snapshot(self, db_path: Path, target: Path, *, where: str, outside: bool) -> None:
        with storage_faults(_ACTION, where, outside=outside):
            target.touch(exist_ok=False)
        try:
            source = _snapshotting(db_path)
        except sqlite3.Error as exc:
            raise WorkspaceCorrupt(f"{db_path} cannot be opened for a backup: {exc}") from exc
        try:
            _copy_online(source, target)
        except sqlite3.Error as exc:
            raise _fault(exc, db_path, _ACTION, where, outside=outside) from exc
        finally:
            source.close()

    def capture(self, db_path: Path, target: Path, *, where: str, action: str) -> None:
        with storage_faults(action, where, outside=True):
            target.touch(exist_ok=False)
        real = db_path.resolve()
        try:
            source = _reading(real)
        except sqlite3.Error as exc:
            if not _name(exc).startswith(("SQLITE_READONLY", "SQLITE_CANTOPEN")):
                raise _fault(exc, db_path, action, where, outside=True) from exc
            # A rollback journal to replay, or a directory SQLite cannot put -shm in.
            _copy_files(real, target, where=where, action=action)
            source = None
        try:
            if source is not None:
                _copy_online(source, target)
            else:
                _settle(target)
        except sqlite3.Error as exc:
            raise _fault(exc, db_path, action, where, outside=True) from exc
        finally:
            if source is not None:
                _close_unfolded(source, real)

    def recover(self, db_path: Path, *, named: Path) -> DatabaseRecovery:
        store = SqliteMetadataStore(db_path)
        try:
            found = store.recover(named)
        finally:
            store.close()
        if found.outcome is WorkspaceOutcome.REFUSED:
            return found
        _settle(db_path)
        if found.outcome is not WorkspaceOutcome.RECOVERABLE:
            return found
        connection = sqlite3.connect(db_path)
        try:
            return replace(found, blobs=_named_blobs(connection))
        finally:
            connection.close()

    def integrity(self, db_path: Path, *, quick: bool = False) -> str:
        try:
            connection = _inspecting(db_path)
        except sqlite3.Error as exc:
            return f"unreadable: {exc}"
        try:
            pragma = "quick_check" if quick else "integrity_check"
            rows = connection.execute(f"PRAGMA {pragma}").fetchall()
        except sqlite3.Error as exc:
            return f"unreadable: {exc}"
        finally:
            connection.close()
        return "; ".join(str(message) for (message,) in rows)

    def referenced_blobs(self, db_path: Path) -> frozenset[str]:
        """Empty when the database cannot be read; :meth:`integrity` reports why."""
        try:
            connection = _naming(db_path)
        except sqlite3.Error:
            return frozenset()
        try:
            return _named_blobs(connection)
        except sqlite3.Error:
            return frozenset()
        finally:
            connection.close()

    def preview_blobs(self, db_path: Path) -> frozenset[str]:
        """Empty when the database cannot be read, so nothing is taken for a preview."""
        try:
            connection = _naming(db_path)
        except sqlite3.Error:
            return frozenset()
        try:
            return _named_blobs(connection) - _named_blobs(connection, previews=False)
        except sqlite3.Error:
            return frozenset()
        finally:
            connection.close()
