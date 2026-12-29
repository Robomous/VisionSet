"""The curation-view revision: an older file gains three empty tables and keeps its rows."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine

from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade
from visionset.kernel.adapters.revisions import FORMATS

_TABLES = ("curation_view", "curation_view_revision", "curation_view_item")
_REVISION = "508f68ab664a"


def _upgraded(path: Path, chain: RevisionChain) -> None:
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, chain)
            connection.commit()
    finally:
        engine.dispose()


def _before(root: Path, revision: str = _REVISION) -> RevisionChain:
    """The packaged chain up to the one before ``revision``."""
    ids = [one for one, _ in FORMATS]
    kept = dict(FORMATS[: ids.index(revision)])
    directory = root / "before"
    directory.mkdir()
    for one in kept:
        (source,) = Path(str(packaged_chain().directory)).glob(f"{one}_*.py")
        shutil.copy(source, directory / source.name)
    return RevisionChain(directory, kept)


def _schema(path: Path) -> set[str]:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")
        return {" ".join(sql.split()) for (sql,) in rows}
    finally:
        connection.close()


def test_a_file_before_the_revision_gains_empty_view_tables_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    fresh = tmp_path / "fresh.db"
    _upgraded(fresh, packaged_chain())
    old = tmp_path / "old.db"
    _upgraded(old, _before(tmp_path))
    connection = sqlite3.connect(old)
    workspace, project = uuid4().hex, uuid4().hex
    with connection:
        connection.execute("INSERT INTO workspace (id, name) VALUES (?, 'ws')", (workspace,))
        connection.execute(
            "INSERT INTO project (id, workspace_id, name, created_at) VALUES (?, ?, 'p', ?)",
            (project, workspace, datetime.now(UTC).isoformat()),
        )
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
    connection.close()
    assert not tables & set(_TABLES)

    _upgraded(old, packaged_chain())

    assert _schema(old) == _schema(fresh)
    connection = sqlite3.connect(old)
    try:
        for table in _TABLES:
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        assert connection.execute("SELECT id FROM project").fetchall() == [(project,)]
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [
            (FORMATS[-1][0],)
        ]
    finally:
        connection.close()


def test_the_tables_enforce_one_name_per_project_and_cascade_from_the_project(
    tmp_path: Path,
) -> None:
    path = tmp_path / "fresh.db"
    _upgraded(path, packaged_chain())
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA foreign_keys = ON")
    workspace, project, view, revision = (uuid4().hex for _ in range(4))
    now = datetime.now(UTC).isoformat()
    with connection:
        connection.execute("INSERT INTO workspace (id, name) VALUES (?, 'ws')", (workspace,))
        connection.execute(
            "INSERT INTO project (id, workspace_id, name, created_at) VALUES (?, ?, 'p', ?)",
            (project, workspace, now),
        )
        connection.execute(
            "INSERT INTO curation_view VALUES (?, ?, 'queue', ?, ?)", (view, project, now, now)
        )
        connection.execute(
            "INSERT INTO curation_view_revision VALUES (?, ?, 1, 'query', '{}', 'd', NULL, NULL,"
            " 1, ?, NULL)",
            (revision, view, now),
        )
        connection.execute(
            "INSERT INTO curation_view_item VALUES (?, 0, 'k', ?, NULL, NULL, NULL, NULL, NULL,"
            " 'pending', NULL)",
            (revision, uuid4().hex),
        )
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"), connection:
        connection.execute(
            "INSERT INTO curation_view VALUES (?, ?, 'queue', ?, ?)",
            (uuid4().hex, project, now, now),
        )
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"), connection:
        connection.execute(
            "INSERT INTO curation_view_item VALUES (?, 1, 'k', ?, NULL, NULL, NULL, NULL, NULL,"
            " 'pending', NULL)",
            (revision, uuid4().hex),
        )
    with connection:
        connection.execute("DELETE FROM project WHERE id = ?", (project,))
    for table in _TABLES:
        assert connection.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
    connection.close()
