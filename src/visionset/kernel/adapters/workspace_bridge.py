"""Which state a workspace database is in, and how a legacy one enters the revision chain.

The contract is the decision record "A workspace database has one revision and one format",
rules a to j of its states. Classification only reads. The bridge and the upgrade write
inside a transaction the caller has already begun and alone commits or rolls back, so a
refusal raised here leaves the file as it was once the caller rolls back.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import cast

from sqlalchemy import Connection, create_engine
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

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
#: The tables migration 26 rebuilds from their declared columns alone.
_REBUILT = frozenset({"frame_occurrence", "track_observation"})
_REBUILT_AT = 26
#: The primary SQLite result codes a file's schema or rows can cause.
_CONTENT_CODES = frozenset(
    {sqlite3.SQLITE_ERROR, sqlite3.SQLITE_CONSTRAINT, sqlite3.SQLITE_MISMATCH}
)
#: How ``sqlite3`` words text it cannot decode, an ``OperationalError`` it gives no code.
_UNDECODABLE = "Could not decode to UTF-8"
#: What content no build of ours wrote raises out of a legacy step or a read. A
#: ``RuntimeError`` is not here: it is how the bridge reports a misuse by its caller.
UNUSABLE = (
    SQLAlchemyError,
    sqlite3.Error,
    ValueError,
    TypeError,
    LookupError,
    AttributeError,
    StopIteration,
)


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

    A legacy file has the tables migration 26 is yet to rebuild compared with what it
    expects, runs only its missing legacy steps, is compared with the frozen generation-L
    schema, and is stamped at the base revision; then every file runs the revisions it is
    behind. A file at the head writes nothing. ``workspace_row`` false skips rule c2, as
    :func:`decide` does.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction, or reads
            ``PRAGMA foreign_keys`` other than 1, so the legacy steps' deletes would not
            cascade as they do when the store opens a file.
        WorkspaceCorrupt, WorkspaceFormatTooNew, WorkspaceSchemaMismatch: the file's
            classification refuses it, a legacy step refuses it or would discard what it
            holds, or its schema is not generation L's after the legacy steps. Nothing is
            stamped; the caller's rollback leaves the file as it was.
    """
    _require_upgradable_connection(connection)
    found = classify(connection, chain, workspace_row=workspace_row)
    if found.refusal is not None:
        raise found.refusal
    if found.state is WorkspaceState.LEGACY:
        if found.format_version is not None and found.format_version < _REBUILT_AT:
            difference = _first_rebuilt_difference(_driver(connection), _legacy_catalog())
            if difference is not None:
                raise WorkspaceSchemaMismatch(
                    f"{_where(connection)} is stamped at format_version "
                    f"{found.format_version}, but its schema is not that format's: "
                    f"{difference}. It was written by a different build. Nothing was "
                    f"changed. Use the VisionSet that wrote it"
                )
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


@dataclass(frozen=True)
class Recovery:
    """What recovering one legacy file found and did.

    With ``blockers``, or a ``failure`` of a legacy step, it was not recovered.
    """

    differences: tuple[str, ...] = ()
    repairs: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    failure: Exception | None = None


def recover_workspace(connection: Connection, chain: RevisionChain) -> Recovery:
    """Bring a legacy file whose schema drifted to the head, inside the caller's transaction.

    Meant for a private copy, never the workspace itself. After the legacy steps it may drop
    a column generation L does not declare when no row holds a value in it, and drop or
    rebuild an index that is not generation L's. Only a file then equal to the frozen schema
    is stamped and upgraded; otherwise the caller must roll back.

    Raises:
        RuntimeError: as :func:`upgrade_workspace`, or the file is not a legacy one.
        WorkspaceCorrupt, WorkspaceFormatTooNew, WorkspaceSchemaMismatch: the file's
            classification refuses it.
    """
    _require_upgradable_connection(connection)
    found = classify(connection, chain)
    if found.refusal is not None:
        raise found.refusal
    if found.state is not WorkspaceState.LEGACY:
        raise RuntimeError("only a legacy file is recovered")
    driver, frozen = _driver(connection), _legacy_catalog()
    # Read before the steps: one of them rebuilds two tables from the declared columns
    # alone, which would discard or convert what it finds there without a trace.
    reasons = _undeclared_values(driver, frozen) | _undeclared_triggers(driver)
    differences: tuple[_Difference, ...] = ()
    repairs: list[str] = []
    if found.format_version is not None and found.format_version < _REBUILT_AT:
        differences = tuple(_rebuilt_differences(driver, frozen))
        repairs = _repair(connection, differences, frozen, reasons)
        reasons = _blocking(_rebuilt_differences(driver, frozen)) | reasons
    try:
        run_legacy_steps(connection, found.format_version, _where(connection))
    except (VisionSetError, *UNUSABLE) as exc:
        if not is_content_failure(exc):
            raise
        found_first = tuple(one.message for one in differences)
        return Recovery(found_first, (), tuple(reasons.values()), exc)
    later = [one for one in _differences(_catalog(driver), frozen) if one not in differences]
    repairs += _repair(connection, later, frozen, reasons)
    differences += tuple(later)
    blockers = tuple((_blocking(_differences(_catalog(driver), frozen)) | reasons).values())
    if not blockers:
        stamp_baseline(connection, chain)
        upgrade(connection, chain)
    return Recovery(tuple(one.message for one in differences), tuple(repairs), blockers)


_Reasons = dict[tuple[str | None, str, str], str]


def _blocking(left: Iterable[_Difference]) -> _Reasons:
    return {(one.table, one.part, one.name): one.message for one in left}


def _rebuilt_differences(driver: sqlite3.Connection, frozen: _Catalog) -> Iterator[_Difference]:
    """How the tables migration 26 is about to rebuild differ from what it expects.

    Names match in any case, as they do in the statements that drop the tables.
    """
    held = _only(_catalog(driver), _REBUILT)
    want = _only(frozen, frozenset(name.lower() for name in held.tables))
    if "frame_occurrence" in held.tables and "frame_occurrence" in want.tables:
        _expect_required_timestamp(held, want)
    return _differences(held, want)


def _first_rebuilt_difference(driver: sqlite3.Connection, frozen: _Catalog) -> str | None:
    """The first thing migration 26 would discard or convert, triggers included.

    A declared index that is absent is neither: an upgrade killed between two statements
    leaves a table without it, and the rebuild creates it.
    """
    present = _catalog(driver).objects
    for one in _rebuilt_differences(driver, frozen):
        index = ("index", one.name)
        if one.part != "indexes" or index in present or index not in frozen.objects:
            return one.message
    return next(iter(_undeclared_triggers(driver, _REBUILT).values()), None)


def _only(catalog: _Catalog, names: frozenset[str]) -> _Catalog:
    tables = {name: shape for name, shape in catalog.tables.items() if name.lower() in names}
    parts = set(tables)
    for shape in tables.values():
        parts |= cast(dict[str, object], shape["indexes"]).keys()
    return _Catalog(tables, {key: sql for key, sql in catalog.objects.items() if key[1] in parts})


def _expect_required_timestamp(held: _Catalog, want: _Catalog) -> None:
    """Let ``timestamp`` be ``NOT NULL``, which is what migration 26 relaxes."""
    table, key = "frame_occurrence", ("table", "frame_occurrence")
    columns = cast(dict[str, tuple[object, ...]], held.tables[table]["columns"])
    relaxed = cast(dict[str, tuple[object, ...]], want.tables[table]["columns"])["timestamp"]
    if columns.get("timestamp") != (*relaxed[:2], 1, *relaxed[3:]):
        return
    shape = {**held.tables[table], "columns": {**columns, "timestamp": relaxed}}
    held.tables[table] = shape
    held.objects[key] = str(held.objects[key]).replace(
        "timestamp FLOAT NOT NULL", "timestamp FLOAT"
    )


def _undeclared_values(driver: sqlite3.Connection, frozen: _Catalog) -> _Reasons:
    reasons: _Reasons = {}
    for table, shape in _catalog(driver).tables.items():
        if table not in frozen.tables:
            continue
        declared = cast(dict[str, object], frozen.tables[table]["columns"])
        for name in cast(dict[str, object], shape["columns"]):
            if name in declared:
                continue
            # Qualified, because SQLite reads an unknown bare "name" as a string literal.
            try:
                (held,) = driver.execute(
                    f"SELECT count(*) FROM {_quoted(table)} "
                    f"WHERE {_quoted(table)}.{_quoted(name)} IS NOT NULL"
                ).fetchone()
            except sqlite3.Error as exc:
                reasons[table, "columns", name] = (
                    f"column {name!r} of table {table!r} is not declared and cannot be read ({exc})"
                )
                continue
            if held:
                reasons[table, "columns", name] = (
                    f"column {name!r} of table {table!r} is not declared and holds a value in "
                    f"{held} row(s)"
                )
    return reasons


def _undeclared_triggers(
    driver: sqlite3.Connection, tables: frozenset[str] | None = None
) -> _Reasons:
    """Every trigger, or those on ``tables``: generation L declares none.

    ``_catalog`` skips ``sqlite_`` names.
    """
    return {
        (None, "trigger", name): f"trigger {name!r} is not part of it"
        for name, table in driver.execute(
            "SELECT name, tbl_name FROM sqlite_master WHERE type = 'trigger'"
        )
        if tables is None or table.lower() in tables
    }


def _repair(
    connection: Connection,
    differences: Sequence[_Difference],
    frozen: _Catalog,
    reasons: _Reasons,
) -> list[str]:
    """Make the permitted repairs, adding to ``reasons`` why one could not be made."""
    declared = {
        str(index.name): index for table in LEGACY.tables.values() for index in table.indexes
    }
    indexes = [
        one
        for one in differences
        if one.part == "indexes" and not one.name.lower().startswith("sqlite_")
    ]
    columns = [
        one
        for one in differences
        if one.part == "columns"
        and one.name not in cast(dict[str, object], frozen.tables[str(one.table)]["columns"])
        and (one.table, one.part, one.name) not in reasons
    ]
    repairs = []
    for one in indexes:
        connection.exec_driver_sql(f"DROP INDEX IF EXISTS {_quoted(one.name)}")
        if not _declares(frozen, one):
            repairs.append(f"drop index {one.name!r} of table {one.table!r}")
    for one in columns:
        try:
            connection.exec_driver_sql(
                f"ALTER TABLE {_quoted(str(one.table))} DROP COLUMN {_quoted(one.name)}"
            )
        except OperationalError as exc:
            _require_statement_error(exc)
            reasons[one.table, one.part, one.name] = (
                f"column {one.name!r} of table {one.table!r} is not declared and SQLite "
                f"cannot drop it ({exc.orig})"
            )
        else:
            repairs.append(f"drop column {one.name!r} of table {one.table!r}, NULL in every row")
    for one in indexes:
        if not _declares(frozen, one):
            continue
        try:
            declared[one.name].create(connection)
        except IntegrityError as exc:
            reasons[one.table, one.part, one.name] = (
                f"index {one.name!r} of table {one.table!r} cannot be rebuilt over the rows "
                f"it holds ({exc.orig})"
            )
        except OperationalError as exc:
            _require_statement_error(exc)
            reasons[one.table, one.part, one.name] = (
                f"index {one.name!r} of table {one.table!r} cannot be rebuilt ({exc.orig})"
            )
        else:
            repairs.append(f"rebuild index {one.name!r} of table {one.table!r}")
    return repairs


def _declares(frozen: _Catalog, index: _Difference) -> bool:
    return index.name in cast(dict[str, object], frozen.tables[str(index.table)]["indexes"])


def is_content_failure(exc: BaseException) -> bool:
    """Whether what the file holds caused ``exc``, rather than its disk, a lock or damage."""
    cause: BaseException | None = exc
    while cause is not None:
        error = getattr(cause, "orig", None) or cause
        if isinstance(error, sqlite3.Error):
            code = getattr(error, "sqlite_errorcode", None)
            if code is None:
                return not isinstance(error, sqlite3.OperationalError) or str(error).startswith(
                    _UNDECODABLE
                )
            return code & 0xFF in _CONTENT_CODES
        cause = cause.__cause__
    return True


def _require_statement_error(exc: OperationalError) -> None:
    """Let a full disk, a lock or an I/O error out: SQLite may have rolled back already."""
    if getattr(exc.orig, "sqlite_errorname", "") != "SQLITE_ERROR":
        raise exc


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


@dataclass(frozen=True)
class _Difference:
    message: str
    part: str
    name: str
    table: str | None = None


def _first_difference(found: _Catalog, frozen: _Catalog) -> str | None:
    first = next(_differences(found, frozen), None)
    return None if first is None else first.message


def _differences(found: _Catalog, frozen: _Catalog) -> Iterator[_Difference]:
    """Every difference, in a stable order; one the tables pass named is not named again."""
    named: set[tuple[str, str]] = set()
    for table in sorted(found.tables.keys() | frozen.tables.keys()):
        if table not in found.tables or table not in frozen.tables:
            holder = found if table in found.tables else frozen
            indexes = cast(dict[str, object], holder.tables[table]["indexes"])
            named |= {("table", table), *(("index", name) for name in indexes)}
            what = "is missing" if holder is frozen else "is not part of it"
            yield _Difference(f"table {table!r} {what}", "table", table)
            continue
        have, want = found.tables[table], frozen.tables[table]
        for part, singular in (("columns", "column"), ("indexes", "index")):
            held = cast(dict[str, object], have[part])
            declared = cast(dict[str, object], want[part])
            for name in sorted(held.keys() | declared.keys()):
                if name not in held:
                    message = f"table {table!r} is missing {singular} {name!r}"
                elif name not in declared:
                    message = f"table {table!r} has {singular} {name!r}, which it does not declare"
                elif held[name] != declared[name]:
                    message = f"{singular} {name!r} of table {table!r} differs"
                else:
                    continue
                named.add((singular, name))
                yield _Difference(message, part, name, table)
        if _shared_order(have, want) != _shared_order(want, have):
            yield _Difference(f"the column order of table {table!r} differs", "order", table, table)
        if have["foreign keys"] != want["foreign keys"]:
            message = f"the foreign keys of table {table!r} differs"
            yield _Difference(message, "foreign keys", table, table)
    for kind, name in sorted(found.objects.keys() | frozen.objects.keys()):
        if (kind, name) in named:
            continue
        if (kind, name) not in found.objects:
            message = f"{kind} {name!r} is missing"
        elif (kind, name) not in frozen.objects:
            message = f"{kind} {name!r} is not part of it"
        elif found.objects[kind, name] != frozen.objects[kind, name]:
            message = f"the definition of {kind} {name!r} differs"
        else:
            continue
        yield _Difference(message, kind, name)


def _shared_order(one: dict[str, object], other: dict[str, object]) -> list[str]:
    shared = cast(dict[str, object], other["columns"])
    return [name for name in cast(tuple[str, ...], one["order"]) if name in shared]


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


def _require_upgradable_connection(connection: Connection) -> None:
    _require_transaction(connection, "the bridge writes only inside the caller's BEGIN")
    if connection.exec_driver_sql("PRAGMA foreign_keys").scalar() != 1:
        raise RuntimeError(
            "the bridge runs only with PRAGMA foreign_keys = ON, which the legacy steps' "
            "cascading deletes need: set it on the connection before BEGIN"
        )
