"""Default DerivedResultStore adapter: one SQLite file of its own, beside the workspace database.

Every answer can be computed again, so this file is never repaired: what cannot be read is a
miss, and what cannot be written into is deleted and started afresh by the next publish. Three
choices follow from ``get`` never writing: the journal is a rollback journal, because a WAL
reader creates sidecar files; eviction follows publication order, because a read cannot record
that it happened; and damage found by a read is left for a publish to clear.

Nothing here opens the file except through SQLite: closing any other descriptor of it would drop
the locks this process holds on it.
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import sqlite3
from collections.abc import Callable, Iterable, Sequence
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
#: What a file with no entries takes.
_EMPTY_PAGES: Final = 5
#: Pages an insert may take beyond its payload, for b-tree splits.
_SLACK_PAGES: Final = 16
#: What each overflow page, and each entry in SQLite's pointer map, costs.
_PAGE_LINK: Final = 4
_POINTERS_PER_PAGE: Final = 800
#: Keys one read statement names, under SQLite's limit on bound values.
_KEYS_PER_READ: Final = 500

_Row = tuple[str, str, str, bytes]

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
#: ValueError because sqlite3 raises UnicodeDecodeError for damaged text, such as a table's own SQL.
_FAULTS: Final = (sqlite3.Error, OSError, ValueError)
_CONTENDED: Final = frozenset({sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED})

_logger = logging.getLogger(__name__)


class _Unusable(sqlite3.Error):
    """SQLite accepts the file, but it is not laid out or sized as this build leaves it."""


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
        return self.get_many((key,)).get(key)

    def get_many(self, keys: Iterable[DerivedResultKey]) -> dict[DerivedResultKey, bytes]:
        found: dict[DerivedResultKey, bytes] = {}
        try:
            if not os.path.isfile(self._path):
                return found
            wanted = {key.digest: key for key in keys}
            digests = list(wanted)
            with closing(self._reading()) as connection:
                if _format_of(connection) != _FORMAT:
                    return found
                for start in range(0, len(digests), _KEYS_PER_READ):
                    block = digests[start : start + _KEYS_PER_READ]
                    marks = ",".join("?" * len(block))
                    for digest, *row in connection.execute(
                        "SELECT digest, key, checksum, payload FROM results "
                        f"WHERE digest IN ({marks})",
                        block,
                    ):
                        payload = _verified(wanted[digest], *row)
                        if payload is not None:
                            found[wanted[digest]] = payload
        except _FAULTS as exc:
            _report("read", exc)
        return found

    def publish(
        self, key: DerivedResultKey, payload: bytes, *, still_current: Callable[[], bool]
    ) -> PublishOutcome:
        return self.publish_many(((key, payload),), still_current=still_current)

    def publish_many(
        self,
        entries: Sequence[tuple[DerivedResultKey, bytes]],
        *,
        still_current: Callable[[], bool],
    ) -> PublishOutcome:
        rows: list[_Row] = []
        for key, payload in dict(entries).items():
            document = key.canonical_json
            if len(payload) > self._max_entry_bytes:
                return PublishOutcome.TOO_LARGE
            rows.append((key.digest, document, _checksum(document, payload), payload))
        if sum(_pages_of(row) for row in rows) + _EMPTY_PAGES > self._max_pages:
            return PublishOutcome.TOO_LARGE
        if not still_current():
            return PublishOutcome.SUPERSEDED
        if not rows:
            return PublishOutcome.STORED
        try:
            self._directory.mkdir(exist_ok=True)
            try:
                return self._store(rows)
            except _FAULTS as exc:
                if not self._is_damage(exc):
                    raise
                _logger.warning("the derived results could not be used (%s); starting afresh", exc)
                self._discard()
                return self._store(rows)
        except _FAULTS as exc:
            _report("written", exc)
            self._settle()
            return PublishOutcome.UNAVAILABLE

    def clear(self) -> bool:
        try:
            self._discard()
        except OSError as exc:
            _report("cleared", exc)
            return False
        return True

    def usage(self) -> DerivedResultUsage:
        entries = size = 0
        try:
            if os.path.isfile(self._path):
                size = self._path.stat().st_size
                with closing(self._reading()) as connection:
                    if _format_of(connection) == _FORMAT:
                        entries = _number(connection, "SELECT count(*) FROM results")
        except _FAULTS as exc:
            _report("read", exc)
        return DerivedResultUsage(entries=entries, bytes=size, max_bytes=self._max_bytes)

    def _connect(self, mode: str, timeout: float) -> sqlite3.Connection:
        # A URI because only one can say read-only, and as_uri() because it escapes '?' and '#'.
        # Not resolve(), which raises on a loop of links before Python 3.13.
        return sqlite3.connect(
            f"{self._path.absolute().as_uri()}?mode={mode}",
            uri=True,
            timeout=timeout,
            isolation_level=None,
        )

    def _reading(self) -> sqlite3.Connection:
        connection = self._connect("ro", _READ_TIMEOUT)
        # Keeps the shared lock until the close, and makes SQLite refuse a file in WAL mode, which
        # it would otherwise create two files to read.
        connection.execute("PRAGMA locking_mode = EXCLUSIVE")
        return connection

    def _store(self, rows: Sequence[_Row]) -> PublishOutcome:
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
            else:
                self._require_usable(connection)
            connection.executemany(
                "DELETE FROM results WHERE digest = ?", [(row[0],) for row in rows]
            )
            # Room for all of them first, so making room never evicts one of them.
            needed = sum(_pages_of(row) for row in rows)
            while _used_pages(connection) + needed > self._max_pages:
                evicted = connection.execute(
                    "DELETE FROM results WHERE id = (SELECT min(id) FROM results)"
                )
                if evicted.rowcount < 1:
                    # An empty file has the room, so these pages belong to no entry.
                    raise _Unusable("over the budget with no entry left to evict")
            connection.executemany(
                "INSERT INTO results (digest, key, checksum, payload) VALUES (?, ?, ?, ?)", rows
            )
            connection.execute("COMMIT")
        # A page limit would hold this too, but SQLite reports it as a full disk, which is not
        # a reason to discard the file. Room was made above, so only damage gets here.
        if self._path.stat().st_size > self._max_bytes:
            raise _Unusable("the file outgrew its budget")
        return PublishOutcome.STORED

    def _settle(self) -> None:
        """Undo what a refused write left, which SQLite leaves to the next writer to open the file.

        A full disk gets its space back, and the earlier entries can be read again at once.
        """
        if not os.path.isfile(self._path):
            return
        with suppress(*_FAULTS), closing(self._connect("rw", 0.0)) as connection:
            _pages(connection)

    def _discard(self) -> None:
        # The database first, so that it is never left without the journal that would undo a
        # half-written publish.
        for suffix in ("", "-journal", "-wal", "-shm"):
            self._path.with_name(self._path.name + suffix).unlink(missing_ok=True)

    def _require_usable(self, connection: sqlite3.Connection) -> None:
        """Refuse a file that is not as a publish leaves it. Call it inside a write transaction."""
        expected = {
            "user_version": _FORMAT,
            "auto_vacuum": _AUTO_VACUUM_FULL,
            "page_size": _PAGE,
            "journal_mode": "delete",
        }
        for name, wanted in expected.items():
            value = connection.execute(f"PRAGMA {name}").fetchone()[0]
            if value != wanted:
                raise _Unusable(f"{name} is {value}, not {wanted}")
        # Bytes past the last page are outside what SQLite counts, and so outside the budget.
        if self._path.stat().st_size != _pages(connection) * _PAGE:
            raise _Unusable("the file is not the size its header says")

    def _is_damage(self, exc: Exception) -> bool:
        if isinstance(exc, (_Unusable, UnicodeDecodeError)) or _code(exc) in _DAMAGED:
            return True
        # A damaged header can also claim a version SQLite may only read.
        return getattr(exc, "sqlite_errorcode", 0) == sqlite3.SQLITE_READONLY and all(
            os.access(path, os.W_OK) for path in (self._directory, self._path)
        )


def _checksum(document: str, payload: bytes) -> str:
    """Over the key as well, so a payload that ends up under another key does not pass."""
    digest = hashlib.sha256(document.encode("utf-8"))
    digest.update(b"\0")
    digest.update(payload)
    return digest.hexdigest()


def _verified(
    key: DerivedResultKey, stored: object, checksum: object, payload: object
) -> bytes | None:
    document = key.canonical_json
    if (
        stored != document
        or not isinstance(payload, bytes)
        or checksum != _checksum(document, payload)
    ):
        _logger.warning("a stored derived result does not match its key or checksum; ignored")
        return None
    return payload


def _pages_of(row: _Row) -> int:
    return _pages_for(len(row[3]) + len(row[1].encode("utf-8")))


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


def _code(exc: BaseException) -> int:
    """SQLite's primary result code, or 0 for an error that did not come from SQLite."""
    return int(getattr(exc, "sqlite_errorcode", 0)) & 0xFF


def _report(what: str, exc: BaseException) -> None:
    level = logging.DEBUG if _code(exc) in _CONTENDED else logging.WARNING
    _logger.log(level, "the derived results could not be %s: %s", what, exc)
