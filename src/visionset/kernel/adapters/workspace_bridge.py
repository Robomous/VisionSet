"""Which state a workspace database is in, and how a legacy one enters the revision chain.

The contract is the decision record "A workspace database has one revision and one format",
rules a to j of its states. Classification only reads. The bridge and the upgrade write
inside a transaction the caller has already begun and alone commits or rolls back, so a
refusal raised here leaves the file as it was once the caller rolls back.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import cast

from sqlalchemy import Connection, create_engine

from visionset.kernel.adapters._legacy_tables import LEGACY
from visionset.kernel.adapters.migrations import FORMAT_VERSION as LEGACY_FORMAT
from visionset.kernel.adapters.migrations import run_legacy_steps
from visionset.kernel.adapters.revision_runner import RevisionChain, stamp_baseline, upgrade
from visionset.kernel.errors import (
    VisionSetError,
    WorkspaceCorrupt,
    WorkspaceFormatTooNew,
    WorkspaceSchemaMismatch,
)

_META = "_visionset_meta"
_VERSIONS = "alembic_version"


class WorkspaceState(StrEnum):
    EMPTY = "empty"
    LEGACY = "legacy"
    MANAGED = "managed"
    INCONSISTENT = "inconsistent"
    FUTURE = "future"


@dataclass(frozen=True)
class Evidence:
    """What classification reads, in one snapshot.

    ``versions`` is ``None`` when the file has no ``alembic_version`` table. A marker
    table without its columns reads as holding no row.
    """

    tables: frozenset[str]
    meta: tuple[tuple[object, ...], ...]
    versions: tuple[object, ...] | None
    workspaces: int


@dataclass(frozen=True)
class Classification:
    state: WorkspaceState
    rule: str
    refusal: VisionSetError | None = None
    format_version: int | None = None
    revision: str | None = None
    at_head: bool = False


def read_evidence(connection: Connection) -> Evidence:
    """Read the markers inside the caller's transaction, writing nothing.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction, so the reads would
            not share one snapshot.
    """
    _require_transaction(connection, "classification reads one snapshot")
    tables = frozenset(
        connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%'"
            " ESCAPE '\\'"
        ).scalars()
    )
    meta: tuple[tuple[object, ...], ...] = ()
    if _META in tables and {"id", "format_version"} <= _columns(connection, _META):
        meta = tuple(
            tuple(row)
            for row in connection.exec_driver_sql(f"SELECT id, format_version FROM {_META}")
        )
    versions: tuple[object, ...] | None = None
    if _VERSIONS in tables:
        versions = ()
        if "version_num" in _columns(connection, _VERSIONS):
            versions = tuple(
                connection.exec_driver_sql(f"SELECT version_num FROM {_VERSIONS}").scalars()
            )
    workspaces = 0
    if "workspace" in tables:
        workspaces = connection.exec_driver_sql("SELECT count(*) FROM workspace").scalar_one()
    return Evidence(tables, meta, versions, workspaces)


def decide(
    evidence: Evidence, formats: Mapping[str, int], where: object, *, workspace_row: bool = True
) -> Classification:
    """Rules a to j and c2, in order; the first that matches decides.

    The record's table puts c2 before d, so a later build's file whose ``workspace`` no
    longer holds one row is refused as corrupt rather than as too new. ``workspace_row``
    false skips c2, for a store whose caller writes that row itself after creating it.
    """
    if not evidence.tables:
        return _refused(
            WorkspaceState.EMPTY,
            "a",
            WorkspaceCorrupt(
                f"{where} exists but carries no VisionSet schema; open never creates one"
            ),
        )
    if _META not in evidence.tables:
        return _refused(
            WorkspaceState.INCONSISTENT,
            "b",
            WorkspaceCorrupt(
                f"{where} holds tables but no {_META}, so it carries no VisionSet schema. "
                f"Nothing was changed"
            ),
        )
    stamp = _one_stamp(evidence.meta)
    if stamp is None:
        return _refused(
            WorkspaceState.INCONSISTENT,
            "c",
            WorkspaceCorrupt(
                f"{where} holds {len(evidence.meta)} {_META} rows {list(evidence.meta)}, not "
                f"the one row id = 1 with an integer format_version, so which format it "
                f"holds cannot be told. Nothing was changed. Restore it from a backup"
            ),
        )
    if workspace_row and evidence.workspaces != 1:
        return _refused(
            WorkspaceState.INCONSISTENT,
            "c2",
            WorkspaceCorrupt(
                f"{where} holds {evidence.workspaces} workspace rows; expected exactly one. "
                f"Nothing was changed"
            ),
            stamp,
        )
    newest = max(formats.values(), default=LEGACY_FORMAT)
    if stamp > newest:
        return _refused(
            WorkspaceState.FUTURE,
            "d",
            WorkspaceFormatTooNew(
                f"workspace format_version {stamp} is newer than this VisionSet understands "
                f"(max {newest}); it was written either by a later VisionSet, which opening "
                f"it needs, or by one whose generations were numbered differently, which no "
                f"build will open. Nothing was changed"
            ),
            stamp,
        )
    if evidence.versions is None:
        if stamp <= LEGACY_FORMAT:
            return Classification(WorkspaceState.LEGACY, "e", format_version=stamp)
        return _refused(
            WorkspaceState.INCONSISTENT,
            "f",
            WorkspaceSchemaMismatch(
                f"{where} is stamped at format_version {stamp}, which only a revision "
                f"records, but it records no revision, so it was written by a build that "
                f"numbered its schema differently. Nothing was changed. Use the VisionSet "
                f"that wrote it"
            ),
            stamp,
        )
    revision = evidence.versions[0] if len(evidence.versions) == 1 else None
    if not isinstance(revision, str):
        return _refused(
            WorkspaceState.INCONSISTENT,
            "g",
            WorkspaceCorrupt(
                f"{where} records revisions {list(evidence.versions)}, not exactly one, so "
                f"which schema it holds cannot be told. Nothing was changed. Restore it from "
                f"a backup"
            ),
            stamp,
        )
    if revision not in formats:
        return _refused(
            WorkspaceState.INCONSISTENT,
            "h",
            WorkspaceSchemaMismatch(
                f"{where} is at revision {revision!r}, which this VisionSet does not know, "
                f"although it knows format_version {stamp}; it was written by a build whose "
                f"revisions this one does not share. Nothing was changed. Use the VisionSet "
                f"that wrote it"
            ),
            stamp,
            revision,
        )
    if formats[revision] != stamp:
        return _refused(
            WorkspaceState.INCONSISTENT,
            "i",
            WorkspaceSchemaMismatch(
                f"{where} is at revision {revision!r}, which is format_version "
                f"{formats[revision]}, but it is stamped {stamp}, so its two markers "
                f"disagree. Nothing was changed. Restore it from a backup"
            ),
            stamp,
            revision,
        )
    return Classification(
        WorkspaceState.MANAGED,
        "j",
        format_version=stamp,
        revision=revision,
        at_head=stamp == newest,
    )


def classify(
    connection: Connection, chain: RevisionChain, *, workspace_row: bool = True
) -> Classification:
    """The state of the file behind ``connection``, from one snapshot. Writes nothing."""
    return decide(
        read_evidence(connection), chain.formats, _where(connection), workspace_row=workspace_row
    )


def upgrade_workspace(
    connection: Connection, chain: RevisionChain, *, workspace_row: bool = True
) -> str | None:
    """Bring the file to the chain's head inside the caller's transaction.

    A legacy file runs only its missing legacy steps, is compared with the frozen
    generation-L schema, and is stamped at the base revision; then every file runs the
    revisions it is behind. A file at the head writes nothing. ``workspace_row`` false
    skips rule c2, as :func:`decide` does.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction, or reads
            ``PRAGMA foreign_keys`` other than 1, so the legacy steps' deletes would not
            cascade as they do when the store opens a file.
        WorkspaceCorrupt, WorkspaceFormatTooNew, WorkspaceSchemaMismatch: the file's
            classification refuses it, a legacy step refuses it, or its schema is not
            generation L's after the legacy steps. Nothing is stamped; the caller's
            rollback leaves the file as it was.
    """
    _require_transaction(connection, "the bridge writes only inside the caller's BEGIN")
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar() != 1:
        raise RuntimeError(
            "the bridge runs only with PRAGMA foreign_keys = ON, which the legacy steps' "
            "cascading deletes need: set it on the connection before BEGIN"
        )
    found = classify(connection, chain, workspace_row=workspace_row)
    if found.refusal is not None:
        raise found.refusal
    if found.state is WorkspaceState.LEGACY:
        run_legacy_steps(connection, found.format_version, _where(connection))
        difference = first_legacy_difference(connection)
        if difference is not None:
            raise WorkspaceSchemaMismatch(
                f"{_where(connection)} is stamped at format_version {found.format_version}, "
                f"but after the legacy migrations its schema is not format_version "
                f"{LEGACY_FORMAT}'s: {difference}. It was written by a different build. "
                f"Nothing was changed. Use the VisionSet that wrote it"
            )
        stamp_baseline(connection, chain)
    return upgrade(connection, chain)


def first_legacy_difference(connection: Connection) -> str | None:
    """How the file differs from the frozen generation-L schema, or ``None``.

    Compared on what SQLite holds - columns, keys, every index with its text, and the
    whitespace-normalised text of every table, index, trigger and view - because
    SQLAlchemy cannot reflect an expression or partial index, a ``CHECK`` or a
    ``COLLATE``. Extra objects of any kind count as much as missing ones: the stamp about
    to be written vouches for exactly this schema.
    """
    return _first_difference(_catalog(_driver(connection)), _legacy_catalog())


@dataclass(frozen=True)
class _Catalog:
    tables: dict[str, dict[str, object]]
    objects: dict[tuple[str, str], str | None]


@cache
def _legacy_catalog() -> _Catalog:
    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            LEGACY.create_all(connection)
            return _catalog(_driver(connection))
    finally:
        engine.dispose()


def _catalog(driver: sqlite3.Connection) -> _Catalog:
    objects = {
        (kind, name): None if sql is None else " ".join(sql.split())
        for kind, name, sql in driver.execute(
            "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
        )
    }
    tables = sorted(name for kind, name in objects if kind == "table")
    return _Catalog({name: _table_shape(driver, name) for name in tables}, objects)


def _table_shape(driver: sqlite3.Connection, table: str) -> dict[str, object]:
    indexes = {}
    for row in driver.execute(f"PRAGMA index_list({_quoted(table)})"):
        (sql,) = driver.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?", (row[1],)
        ).fetchone() or (None,)
        indexes[row[1]] = (
            row[2],
            row[3],
            row[4],
            None if sql is None else " ".join(sql.split()),
            tuple(driver.execute(f"PRAGMA index_xinfo({_quoted(row[1])})")),
        )
    columns = driver.execute(f"PRAGMA table_xinfo({_quoted(table)})").fetchall()
    return {
        "columns": {row[1]: row[1:] for row in columns},
        "order": tuple(row[1] for row in columns),
        "foreign keys": sorted(
            row[2:] for row in driver.execute(f"PRAGMA foreign_key_list({_quoted(table)})")
        ),
        "indexes": indexes,
    }


def _first_difference(found: _Catalog, frozen: _Catalog) -> str | None:
    for table in sorted(found.tables.keys() | frozen.tables.keys()):
        if table not in found.tables:
            return f"table {table!r} is missing"
        if table not in frozen.tables:
            return f"table {table!r} is not part of it"
        have, want = found.tables[table], frozen.tables[table]
        for part, singular in (("columns", "column"), ("indexes", "index")):
            held = cast(dict[str, object], have[part])
            declared = cast(dict[str, object], want[part])
            for name in sorted(held.keys() | declared.keys()):
                if name not in held:
                    return f"table {table!r} is missing {singular} {name!r}"
                if name not in declared:
                    return f"table {table!r} has {singular} {name!r}, which it does not declare"
                if held[name] != declared[name]:
                    return f"{singular} {name!r} of table {table!r} differs"
        for part, described in (("order", "column order"), ("foreign keys", "foreign keys")):
            if have[part] != want[part]:
                return f"the {described} of table {table!r} differs"
    for kind, name in sorted(found.objects.keys() | frozen.objects.keys()):
        if (kind, name) not in found.objects:
            return f"{kind} {name!r} is missing"
        if (kind, name) not in frozen.objects:
            return f"{kind} {name!r} is not part of it"
        if found.objects[kind, name] != frozen.objects[kind, name]:
            return f"the definition of {kind} {name!r} differs"
    return None


def _one_stamp(meta: tuple[tuple[object, ...], ...]) -> int | None:
    if len(meta) != 1:
        return None
    (row_id, stamp) = meta[0]
    if type(row_id) is not int or row_id != 1 or type(stamp) is not int:
        return None
    return stamp


def _refused(
    state: WorkspaceState,
    rule: str,
    refusal: VisionSetError,
    stamp: int | None = None,
    revision: str | None = None,
) -> Classification:
    return Classification(state, rule, refusal, stamp, revision)


def _columns(connection: Connection, table: str) -> set[str]:
    return {row[1] for row in connection.exec_driver_sql(f"PRAGMA table_info({_quoted(table)})")}


def _quoted(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _where(connection: Connection) -> Path | str:
    database = connection.engine.url.database
    return Path(database) if database else "the workspace database"


def _driver(connection: Connection) -> sqlite3.Connection:
    return cast(sqlite3.Connection, connection.connection.dbapi_connection)


def _require_transaction(connection: Connection, why: str) -> None:
    if not (connection.in_transaction() and _driver(connection).in_transaction):
        raise RuntimeError(f"{why}: begin a transaction on the connection first")
