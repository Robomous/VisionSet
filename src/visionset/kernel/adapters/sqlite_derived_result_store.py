"""Default DerivedResultStore adapter: one SQLite file of its own, beside the workspace database.

Every answer can be computed again, so this file is never repaired: what cannot be read is a
miss, and what cannot be written into is deleted and started afresh by the next publish. Three
choices follow from ``get`` never writing: the journal is a rollback journal, because a WAL
reader creates sidecar files; eviction follows publication order, because a read cannot record
that it happened; and damage found by a read is left for a publish to clear.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import sqlite3
from collections.abc import Callable
from contextlib import closing, suppress
from pathlib import Path
from typing import Final

from visionset.kernel.domain import DerivedResultKey, DerivedResultUsage, PublishOutcome
from visionset.kernel.domain.layout import DERIVED_RESULTS_FILENAME

DEFAULT_DERIVED_RESULTS_BYTES: Final = 512 << 20
DEFAULT_DERIVED_RESULT_ENTRY_BYTES: Final = 64 << 20

#: ``PRAGMA user_version`` of the file. Raise it when the table or the key's spelling changes;
#: a file with any other number is discarded, never migrated.
_FORMAT: Final = 1
_AUTO_VACUUM_FULL: Final = 1

_READ_TIMEOUT: Final = 0.5
_WRITE_TIMEOUT: Final = 5.0

_PAGE: Final = 4096
#: Pages an insert may take beyond its payload: the empty file's own, and b-tree splits.
_SLACK_PAGES: Final = 16
#: What each overflow page, and each entry in SQLite's pointer map, costs.
_PAGE_LINK: Final = 4
_POINTERS_PER_PAGE: Final = 800

_SCHEMA: Final = """
CREATE TABLE results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest TEXT NOT NULL UNIQUE,
    key TEXT NOT NULL,
    checksum TEXT NOT NULL,
    payload BLOB NOT NULL
)
"""

#: SQLITE_ERROR is here because the right format number over the wrong tables answers with it.
_DAMAGED: Final = frozenset({sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_ERROR})
_CONTENDED: Final = frozenset({sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED})

_logger = logging.getLogger(__name__)


class _OtherFormat(Exception):
    """The file is a sound database that this build did not lay out."""


class SqliteDerivedResultStore:
    """Holds no connection between calls, so the file may be deleted at any time.

    ``max_bytes`` bounds the file, not the journal that exists while a publish commits.
    """

    def __init__(
        self,
        directory: Path,
        *,
        max_bytes: int = DEFAULT_DERIVED_RESULTS_BYTES,
        max_entry_bytes: int = DEFAULT_DERIVED_RESULT_ENTRY_BYTES,
    ) -> None:
        if max_bytes < 1:
            raise ValueError(f"max_bytes must be at least 1, got {max_bytes}")
        if max_entry_bytes < 1:
            raise ValueError(f"max_entry_bytes must be at least 1, got {max_entry_bytes}")
        self._directory = directory
        self._path = directory / DERIVED_RESULTS_FILENAME
        self._max_bytes = max_bytes
        self._max_pages = max_bytes // _PAGE
        self._max_entry_bytes = max_entry_bytes

    def get(self, key: DerivedResultKey) -> bytes | None:
        document = key.canonical_json
        try:
            if not os.path.isfile(self._path):
                return None
            with closing(self._connect("ro", _READ_TIMEOUT)) as connection:
                if _format_of(connection) != _FORMAT:
                    return None
                row = connection.execute(
                    "SELECT key, checksum, payload FROM results WHERE digest = ?", (key.digest,)
                ).fetchone()
        except (sqlite3.Error, OSError) as exc:
            _report("read", exc)
            return None
        if row is None:
            return None
        stored, checksum, payload = row
        if (
            stored != document
            or not isinstance(payload, bytes)
            or checksum != _checksum(document, payload)
        ):
            _logger.warning("a stored derived result does not match its key or checksum; ignored")
            return None
        return payload

    def publish(
        self, key: DerivedResultKey, payload: bytes, *, still_current: Callable[[], bool]
    ) -> PublishOutcome:
        document = key.canonical_json
        needed = _pages_for(len(payload) + len(document.encode("utf-8")))
        if len(payload) > self._max_entry_bytes or needed > self._max_pages:
            return PublishOutcome.TOO_LARGE
        if not still_current():
            return PublishOutcome.SUPERSEDED
        row = (key.digest, document, _checksum(document, payload), payload)
        try:
            self._directory.mkdir(exist_ok=True)
            try:
                return self._store(row, needed)
            except (sqlite3.Error, _OtherFormat) as exc:
                if not _is_damage(exc):
                    raise
                _logger.warning("the derived results could not be used (%s); starting afresh", exc)
                self._discard()
                return self._store(row, needed)
        except (sqlite3.Error, OSError, _OtherFormat) as exc:
            _report("written", exc)
            self._settle()
            return PublishOutcome.UNAVAILABLE

    def clear(self) -> bool:
        try:
            if not os.path.lexists(self._path):
                return True
            try:
                with closing(self._connect("rw", _WRITE_TIMEOUT)) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    _require_format(connection)
                    connection.execute("DELETE FROM results")
                    connection.execute("COMMIT")
            except (sqlite3.Error, _OtherFormat) as exc:
                if not _is_damage(exc):
                    raise
                self._discard()
        except (sqlite3.Error, OSError) as exc:
            _report("cleared", exc)
            return False
        return True

    def usage(self) -> DerivedResultUsage:
        entries = size = 0
        try:
            if os.path.isfile(self._path):
                size = self._path.stat().st_size
                with closing(self._connect("ro", _READ_TIMEOUT)) as connection:
                    if _format_of(connection) == _FORMAT:
                        entries = _number(connection, "SELECT count(*) FROM results")
        except (sqlite3.Error, OSError) as exc:
            _report("read", exc)
        return DerivedResultUsage(entries=entries, bytes=size, max_bytes=self._max_bytes)

    def _connect(self, mode: str, timeout: float) -> sqlite3.Connection:
        # A URI because only one can say read-only, and as_uri() because it escapes '?' and '#'.
        return sqlite3.connect(
            f"{self._path.resolve().as_uri()}?mode={mode}",
            uri=True,
            timeout=timeout,
            isolation_level=None,
        )

    def _store(self, row: tuple[str, str, str, bytes], needed: int) -> PublishOutcome:
        # Closing without a commit rolls back, so a failure leaves what was there before.
        with closing(self._connect("rwc", _WRITE_TIMEOUT)) as connection:
            # A crash of this process cannot tear the file; a power loss can, and the checksums
            # and the rebuild answer for that more cheaply than a flush per publish.
            connection.execute("PRAGMA synchronous = OFF")
            if _pages(connection) == 0:
                # Only possible before the first table exists.
                connection.execute(f"PRAGMA page_size = {_PAGE}")
                connection.execute("PRAGMA auto_vacuum = FULL")
            connection.execute("BEGIN IMMEDIATE")
            if _format_of(connection) == 0 and _is_empty(connection):
                connection.execute(_SCHEMA)
                connection.execute(f"PRAGMA user_version = {_FORMAT}")
            _require_format(connection)
            connection.execute("DELETE FROM results WHERE digest = ?", (row[0],))
            while _used_pages(connection) + needed > self._max_pages:
                evicted = connection.execute(
                    "DELETE FROM results WHERE id = (SELECT min(id) FROM results)"
                )
                if evicted.rowcount < 1:
                    return PublishOutcome.TOO_LARGE
            connection.execute(f"PRAGMA max_page_count = {self._max_pages}")
            connection.execute(
                "INSERT INTO results (digest, key, checksum, payload) VALUES (?, ?, ?, ?)", row
            )
            connection.execute("COMMIT")
        return PublishOutcome.STORED

    def _settle(self) -> None:
        """Undo what a refused write left, which SQLite leaves to the next writer to open the file.

        A full disk gets its space back, and the earlier entries can be read again at once.
        """
        if not os.path.isfile(self._path):
            return
        with suppress(sqlite3.Error, OSError), closing(self._connect("rw", 0.0)) as connection:
            _pages(connection)

    def _discard(self) -> None:
        # The journal first: left beside a new file, it would be rolled back into it.
        for suffix in ("-journal", "-wal", "-shm", ""):
            self._path.with_name(self._path.name + suffix).unlink(missing_ok=True)


def _checksum(document: str, payload: bytes) -> str:
    """Over the key as well, so a payload that ends up under another key does not pass."""
    digest = hashlib.sha256(document.encode("utf-8"))
    digest.update(b"\0")
    digest.update(payload)
    return digest.hexdigest()


def _pages_for(size: int) -> int:
    pages = math.ceil(size / (_PAGE - _PAGE_LINK))
    return pages + pages // _POINTERS_PER_PAGE + _SLACK_PAGES


def _number(connection: sqlite3.Connection, statement: str) -> int:
    return int(connection.execute(statement).fetchone()[0])


def _pages(connection: sqlite3.Connection) -> int:
    return _number(connection, "PRAGMA page_count")


def _used_pages(connection: sqlite3.Connection) -> int:
    return _pages(connection) - _number(connection, "PRAGMA freelist_count")


def _format_of(connection: sqlite3.Connection) -> int:
    return _number(connection, "PRAGMA user_version")


def _is_empty(connection: sqlite3.Connection) -> bool:
    return _number(connection, "SELECT count(*) FROM sqlite_master") == 0


def _require_format(connection: sqlite3.Connection) -> None:
    found = _format_of(connection)
    if found != _FORMAT:
        raise _OtherFormat(f"format {found}, not {_FORMAT}")
    if (
        _number(connection, "PRAGMA auto_vacuum") != _AUTO_VACUUM_FULL
        or _number(connection, "PRAGMA page_size") != _PAGE
    ):
        raise _OtherFormat("the file would not stay within its budget")


def _code(exc: BaseException) -> int:
    """SQLite's primary result code, or 0 for an error that did not come from SQLite."""
    return int(getattr(exc, "sqlite_errorcode", 0)) & 0xFF


def _is_damage(exc: BaseException) -> bool:
    return isinstance(exc, _OtherFormat) or _code(exc) in _DAMAGED


def _report(what: str, exc: BaseException) -> None:
    level = logging.DEBUG if _code(exc) in _CONTENDED else logging.WARNING
    _logger.log(level, "the derived results could not be %s: %s", what, exc)
