"""Default DatabaseArchive adapter: SQLite's online backup API, and read-only inspection.

The workspace may be open in another process while a backup runs, so the database
is copied with ``sqlite3.Connection.backup`` — a consistent snapshot that includes
whatever the write-ahead log holds — rather than by copying the file.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Final

from visionset.kernel.adapters import _tables as t
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.adapters.storage_faults import disk_full, not_writable, storage_faults
from visionset.kernel.errors import WorkspaceBusy, WorkspaceCorrupt

_SIDECARS: Final = ("-wal", "-shm")

#: Every column that names a blob, by table. A table an older generation lacks is skipped.
_BLOB_COLUMNS: Final = (
    (t.AssetRow.__tablename__, ("content_hash", "thumbnail_hash")),
    (t.ReleaseRow.__tablename__, ("manifest_hash",)),
    (t.VideoImportFrameRow.__tablename__, ("content_hash", "thumbnail_hash")),
    (t.AssetDepthRow.__tablename__, ("content_hash",)),
    (t.AssetEmbeddingRow.__tablename__, ("content_hash",)),
)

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
            copy = sqlite3.connect(target)
            try:
                source.backup(copy)
                copy.execute("PRAGMA journal_mode = DELETE")
            finally:
                copy.close()
        except sqlite3.Error as exc:
            name = getattr(exc, "sqlite_errorname", "")
            if name == "SQLITE_FULL":
                disk = f"the {where}" if outside else "the workspace"
                raise disk_full(_ACTION, disk=disk) from exc
            if name.startswith(("SQLITE_BUSY", "SQLITE_LOCKED")):
                raise WorkspaceBusy(
                    f"{db_path} is held by another connection and could not be snapshotted; "
                    f"try the backup again"
                ) from exc
            if name.startswith("SQLITE_READONLY"):
                raise not_writable(_ACTION, where, outside=outside) from exc
            raise WorkspaceCorrupt(f"{db_path} could not be copied: {exc}") from exc
        finally:
            source.close()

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
            connection = _inspecting(db_path)
        except sqlite3.Error:
            return frozenset()
        try:
            present = _tables(connection)
            found: set[str] = set()
            for table, columns in _BLOB_COLUMNS:
                if table not in present:
                    continue
                for column in columns:
                    rows = connection.execute(
                        f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL"
                    )
                    found.update(value for (value,) in rows)
        except sqlite3.Error:
            return frozenset()
        finally:
            connection.close()
        return frozenset(found)
