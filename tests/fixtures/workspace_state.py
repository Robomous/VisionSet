"""What a workspace on disk holds, read with the standard library alone.

The upgrade matrix compares these before and after an upgrade, a restore or an interrupted
attempt, in the kernel tests and in the installed wheel's, so neither side trusts the code
under test to say what it did.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any

Markers = tuple[list[tuple[Any, ...]] | None, list[tuple[Any, ...]]]


def _connect(root: Path) -> sqlite3.Connection:
    return sqlite3.connect(root / "visionset.db")


def markers(root: Path) -> Markers:
    """The Alembic stamp (None before the cutover) and the format marker."""
    connection = _connect(root)
    try:
        tables = {name for (name,) in connection.execute("SELECT name FROM sqlite_master")}
        revision = (
            connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if "alembic_version" in tables
            else None
        )
        return revision, connection.execute(
            "SELECT id, format_version FROM _visionset_meta"
        ).fetchall()
    finally:
        connection.close()


def dump(root: Path) -> list[str]:
    connection = _connect(root)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def blob_hashes(root: Path) -> dict[str, str]:
    """Every blob's path under ``blobs/`` against the digest of the bytes it holds."""
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "blobs").rglob("*"))
        if path.is_file()
    }


def _tables(connection: sqlite3.Connection) -> list[str]:
    return [
        name
        for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' "
            "ORDER BY name"
        )
    ]


def rows(
    root: Path, within: dict[str, list[str]] | None = None
) -> dict[str, list[tuple[Any, ...]]]:
    """Every table's rows but the format marker's, sorted, over ``within``'s columns or all."""
    connection = _connect(root)
    try:
        found: dict[str, list[tuple[Any, ...]]] = {}
        for table in _tables(connection):
            if table == "_visionset_meta" or (within is not None and table not in within):
                continue
            columns = within[table] if within is not None else columns_of(connection, table)
            listed = ", ".join(f'"{column}"' for column in columns)
            found[table] = sorted(
                connection.execute(f'SELECT {listed} FROM "{table}"').fetchall(), key=repr
            )
        return found
    finally:
        connection.close()


def columns_of(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def columns(root: Path) -> dict[str, list[str]]:
    connection = _connect(root)
    try:
        return {table: columns_of(connection, table) for table in _tables(connection)}
    finally:
        connection.close()


def constraints(root: Path) -> dict[str, Any]:
    """The schema SQLite holds: each object's DDL, and every key and index it reports."""
    connection = _connect(root)
    try:
        ddl = {
            (kind, name): " ".join((sql or "").split())
            for kind, name, sql in connection.execute(
                "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"
            )
        }
        keys: dict[str, Any] = {}
        for table in _tables(connection):
            foreign = sorted(
                row[2:] for row in connection.execute(f'PRAGMA foreign_key_list("{table}")')
            )
            indexes = sorted(
                (row[1], *row[2:]) for row in connection.execute(f'PRAGMA index_list("{table}")')
            )
            keys[table] = (foreign, indexes)
        return {"ddl": ddl, "keys": keys}
    finally:
        connection.close()


def integrity(root: Path) -> tuple[list[tuple[Any, ...]], list[tuple[Any, ...]]]:
    """``PRAGMA foreign_key_check`` and ``integrity_check``; clean is ``([], [("ok",)])``."""
    connection = _connect(root)
    try:
        return (
            connection.execute("PRAGMA foreign_key_check").fetchall(),
            connection.execute("PRAGMA integrity_check").fetchall(),
        )
    finally:
        connection.close()
