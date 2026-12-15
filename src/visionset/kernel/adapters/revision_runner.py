"""Alembic revisions, run inside a transaction the persistence adapter already holds.

The contract is the decision record "A workspace database has one revision and one format".
Nothing here begins, commits or rolls back. The caller issues ``BEGIN`` first, so Alembic
finds an external transaction and leaves it alone, and the caller's ``COMMIT`` or
``ROLLBACK`` decides every revision and both markers at once. There is no ``alembic.ini``,
no ``env.py`` and no engine of Alembic's own.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from importlib.resources import as_file, files
from importlib.resources.abc import Traversable
from typing import Any, cast

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext, MigrationStep
from alembic.script import ScriptDirectory
from sqlalchemy import Connection

from visionset.kernel.adapters.revisions import FORMATS

#: What a revision may not do inside the caller's transaction: end it, release or roll back a
#: savepoint, reach another file, or set what SQLite ignores or refuses mid-transaction.
_UNSAFE_PRAGMAS = frozenset({"journal_mode", "foreign_keys", "locking_mode"})

#: The format marker's table, which the adapter creates on a fresh file as Alembic creates its
#: own. Every build reads it, so its shape never changes, and no revision may name it.
_META_TABLE = (
    "CREATE TABLE _visionset_meta (\n\tid INTEGER NOT NULL, \n\tformat_version INTEGER NOT NULL, "
    "\n\tPRIMARY KEY (id)\n)"
)


#: Set while this module drives Alembic, whose progress lines are its own bookkeeping.
_RUNNING: ContextVar[bool] = ContextVar("visionset_revisions_running", default=False)


class _QuietWhileRunning(logging.Filter):
    """Drop Alembic's INFO lines emitted by this module's runs, and no one else's."""

    def filter(self, record: logging.LogRecord) -> bool:
        return record.levelno > logging.INFO or not _RUNNING.get()


logging.getLogger("alembic.runtime.migration").addFilter(_QuietWhileRunning())


@contextmanager
def _quiet() -> Iterator[None]:
    token = _RUNNING.set(True)
    try:
        yield
    finally:
        _RUNNING.reset(token)


@dataclass(frozen=True)
class RevisionChain:
    """A directory of revision files and the format each revision maps to."""

    directory: Traversable
    formats: Mapping[str, int]

    @property
    def head_format(self) -> int:
        return max(self.formats.values())


def packaged_chain() -> RevisionChain:
    return RevisionChain(files("visionset.kernel.adapters.revisions"), dict(FORMATS))


def upgrade(connection: Connection, chain: RevisionChain) -> str | None:
    """Apply the chain's pending revisions on ``connection``; return the revision it is at.

    ``alembic_version`` is Alembic's to write, and ``format_version`` follows it after every
    revision, so both markers name the same revision at any point of the transaction.
    Nothing pending writes nothing.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction yet, a revision in the
            directory and the chain's formats disagree, a revision tried to end the
            transaction or issue a statement it may not, or ``_visionset_meta`` does not hold
            exactly the one row the stamp replaces, or holds any row while no revision is
            recorded.
    """
    _require_transaction(connection)
    driver = _driver(connection)
    root = connection.get_transaction()
    denied: list[str] = []

    def authorize(action: int, first: str | None, _second: str | None, *_: object) -> int:
        if (
            action in (sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH)
            or (action == sqlite3.SQLITE_SAVEPOINT and first != "BEGIN")
            or (action == sqlite3.SQLITE_PRAGMA and (first or "").lower() in _UNSAFE_PRAGMAS)
        ):
            denied.append(f"{action}:{first}")
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    driver.set_authorizer(authorize)
    try:
        with _quiet():
            head = _run(connection, chain, root)
    except Exception as exc:
        if denied:
            raise _refusal(denied) from exc
        raise
    finally:
        # sqlite3 cannot read an authorizer back; this adapter never installs another.
        driver.set_authorizer(None)
    if denied:
        raise _refusal(denied)
    return head


def stamp_baseline(connection: Connection, chain: RevisionChain) -> str:
    """Record the chain's first revision on a file that already holds its schema.

    Runs no revision: Alembic writes ``alembic_version`` and ``format_version`` follows it,
    inside the caller's transaction. What the stamp vouches for is the caller's to have
    verified first: the file is at the end of the legacy chain, its format_version L and
    its schema generation L's. Nothing here checks either.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction yet, the chain has other
            than one base revision or no format for it, the file already has an
            ``alembic_version`` table, or ``_visionset_meta`` does not hold exactly the
            one row the stamp replaces.
    """
    _require_transaction(connection)
    if _has_table(connection, "alembic_version"):
        raise RuntimeError("the file already has alembic_version, so it is never restamped")
    ids = connection.exec_driver_sql("SELECT id FROM _visionset_meta").scalars().all()
    if ids != [1]:
        raise RuntimeError(f"_visionset_meta holds rows {ids}, not the one row id = 1")
    with as_file(chain.directory) as directory:
        script = ScriptDirectory(directory, version_locations=[directory])
        bases = script.get_bases()
        if len(bases) != 1 or bases[0] not in chain.formats:
            raise RuntimeError(f"the chain's base revisions {bases} are not one with a format")
        (base,) = bases
        with _quiet():
            MigrationContext.configure(connection, opts={"script": script}).stamp(script, base)
    connection.exec_driver_sql(
        "UPDATE _visionset_meta SET format_version = ? WHERE id = 1", (chain.formats[base],)
    )
    return base


def _run(connection: Connection, chain: RevisionChain, root: object) -> str | None:
    with as_file(chain.directory) as directory:
        script = ScriptDirectory(directory, version_locations=[directory])
        found = {revision.revision for revision in script.walk_revisions()}
        if found != set(chain.formats):
            raise RuntimeError(
                f"the revision chain and its formats disagree: revisions {sorted(found)}, "
                f"formats {sorted(chain.formats)}"
            )

        def stamp(*, heads: set[str], **_: Any) -> None:
            if not _driver(connection).in_transaction or connection.get_transaction() is not root:
                raise RuntimeError("a revision ended the caller's transaction")
            (head,) = heads
            if not current and not _has_meta_table(connection):
                connection.exec_driver_sql(_META_TABLE)
            ids = connection.exec_driver_sql("SELECT id FROM _visionset_meta").scalars().all()
            if not ids and not current:
                sql = "INSERT INTO _visionset_meta (id, format_version) VALUES (1, ?)"
            elif ids == [1]:
                sql = "UPDATE _visionset_meta SET format_version = ? WHERE id = 1"
            else:
                raise RuntimeError(f"_visionset_meta holds rows {ids}, not the one row id = 1")
            connection.exec_driver_sql(sql, (chain.formats[head],))

        steps: list[MigrationStep] = []
        context = MigrationContext.configure(
            connection,
            opts={
                "script": script,
                "fn": lambda _heads, _context: steps,
                "on_version_apply": [stamp],
            },
        )
        current = context.get_current_heads()
        steps.extend(
            MigrationStep.upgrade_from_script(script.revision_map, revision)
            for revision in reversed(list(script.iterate_revisions("head", current)))
        )
        if steps:
            if not current and _has_meta_table(connection):
                ids = connection.exec_driver_sql("SELECT id FROM _visionset_meta").scalars().all()
                if ids:
                    raise RuntimeError(
                        f"_visionset_meta holds rows {ids} but no revision is recorded, "
                        "so the runner will not restamp it"
                    )
            with Operations.context(context):
                context.run_migrations()
        return context.get_current_revision()


def _refusal(denied: list[str]) -> RuntimeError:
    return RuntimeError(
        f"a revision tried what it may not inside the caller's transaction (authorizer "
        f"action:argument {denied}); the transaction is still open for the caller to roll back"
    )


def _has_meta_table(connection: Connection) -> bool:
    return _has_table(connection, "_visionset_meta")


def _has_table(connection: Connection, name: str) -> bool:
    found = connection.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    )
    return found.first() is not None


def _driver(connection: Connection) -> sqlite3.Connection:
    return cast(sqlite3.Connection, connection.connection.dbapi_connection)


def _require_transaction(connection: Connection) -> None:
    if not (connection.in_transaction() and _driver(connection).in_transaction):
        raise RuntimeError(
            "revisions run only inside the caller's BEGIN: without it Alembic would commit "
            "each revision on its own"
        )
