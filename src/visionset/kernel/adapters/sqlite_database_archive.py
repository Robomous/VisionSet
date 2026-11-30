"""Default DatabaseArchive adapter: the SQLite online backup API on a read-only connection.

The workspace may be open in another process while this runs, so the database is
copied with ``sqlite3.Connection.backup`` — a consistent snapshot that includes
whatever the write-ahead log holds — rather than by copying the file.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Final

from visionset.kernel.adapters import _tables as t
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.migrations import FORMAT_VERSION
from visionset.kernel.adapters.storage_faults import disk_full, not_writable, storage_faults
from visionset.kernel.errors import WorkspaceCorrupt

_SIDECARS: Final = ("-wal", "-shm")

#: Every column that names a blob, by table. A table an older generation lacks is skipped.
_BLOB_COLUMNS: Final = (
    (t.AssetRow.__tablename__, ("content_hash", "thumbnail_hash")),
    (t.ReleaseRow.__tablename__, ("manifest_hash",)),
    (t.VideoImportFrameRow.__tablename__, ("content_hash", "thumbnail_hash")),
)

_ACTION: Final = "writing the backup"
_WHERE: Final = "backup"


def _read_only(db_path: Path) -> sqlite3.Connection:
    """A connection that writes nothing, not even the sidecars of a closed database.

    ``mode=ro`` on a WAL database still creates ``-wal`` and ``-shm`` and leaves
    them behind. When neither exists the database is not open anywhere, and
    ``immutable`` reads the main file alone; when they exist, they hold what a
    live writer has not checkpointed, and an ordinary read-only connection is
    what sees it.
    """
    live = any(db_path.with_name(db_path.name + suffix).exists() for suffix in _SIDECARS)
    query = "mode=ro" if live else "mode=ro&immutable=1"
    return sqlite3.connect(f"{db_path.resolve().as_uri()}?{query}", uri=True)


def _tables(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {name for (name,) in rows}


class SqliteDatabaseArchive:
    @property
    def latest_format_version(self) -> int:
        return FORMAT_VERSION

    def format_version(self, db_path: Path) -> int | None:
        try:
            connection = _read_only(db_path)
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

    def snapshot(self, db_path: Path, target: Path) -> None:
        with storage_faults(_ACTION, _WHERE):
            target.touch(exist_ok=False)
        try:
            source = _read_only(db_path)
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
                raise disk_full(_ACTION) from exc
            if name.startswith("SQLITE_READONLY"):
                raise not_writable(_ACTION, _WHERE) from exc
            raise WorkspaceCorrupt(f"{db_path} could not be copied: {exc}") from exc
        finally:
            source.close()

    def integrity(self, db_path: Path) -> str:
        try:
            connection = _read_only(db_path)
        except sqlite3.Error as exc:
            return f"unreadable: {exc}"
        try:
            rows = connection.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.Error as exc:
            return f"unreadable: {exc}"
        finally:
            connection.close()
        return "; ".join(str(message) for (message,) in rows)

    def referenced_blobs(self, db_path: Path) -> frozenset[str]:
        """Empty when the database cannot be read; :meth:`integrity` reports why."""
        try:
            connection = _read_only(db_path)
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
