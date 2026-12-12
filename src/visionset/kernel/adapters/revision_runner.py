"""Alembic revisions, run inside a transaction the persistence adapter already holds.

The contract is the decision record "A workspace database has one revision and one format".
Nothing here begins, commits or rolls back. The caller issues ``BEGIN`` first, so Alembic
finds an external transaction and leaves it alone, and the caller's ``COMMIT`` or
``ROLLBACK`` decides every revision and both markers at once. There is no ``alembic.ini``,
no ``env.py`` and no engine of Alembic's own.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from importlib.resources import as_file, files
from importlib.resources.abc import Traversable
from typing import Any, cast

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext, MigrationStep
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, delete, insert

from visionset.kernel.adapters._tables import MetaRow
from visionset.kernel.adapters.revisions import FORMATS


@dataclass(frozen=True)
class RevisionChain:
    """A directory of revision files and the format each revision maps to."""

    directory: Traversable
    formats: Mapping[str, int]


def packaged_chain() -> RevisionChain:
    return RevisionChain(files("visionset.kernel.adapters.revisions"), dict(FORMATS))


def upgrade(connection: Connection, chain: RevisionChain) -> str | None:
    """Apply the chain's pending revisions on ``connection``; return the revision it is at.

    ``alembic_version`` is Alembic's to write, and ``format_version`` follows it after every
    revision, so both markers name the same revision at any point of the transaction.
    Nothing pending writes nothing.

    Raises:
        RuntimeError: ``connection`` holds no SQLite transaction yet, or a revision in the
            directory and the chain's formats disagree.
    """
    _require_transaction(connection)
    with as_file(chain.directory) as directory:
        script = ScriptDirectory(directory, version_locations=[directory])
        found = {revision.revision for revision in script.walk_revisions()}
        if found != set(chain.formats):
            raise RuntimeError(
                f"the revision chain and its formats disagree: revisions {sorted(found)}, "
                f"formats {sorted(chain.formats)}"
            )

        def stamp(*, heads: set[str], **_: Any) -> None:
            (head,) = heads
            connection.execute(delete(MetaRow))
            connection.execute(insert(MetaRow).values(id=1, format_version=chain.formats[head]))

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
            with Operations.context(context):
                context.run_migrations()
        return context.get_current_revision()


def _require_transaction(connection: Connection) -> None:
    driver = cast(sqlite3.Connection, connection.connection.dbapi_connection)
    if not (connection.in_transaction() and driver.in_transaction):
        raise RuntimeError(
            "revisions run only inside the caller's BEGIN: without it Alembic would commit "
            "each revision on its own"
        )
