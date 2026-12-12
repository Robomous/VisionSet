"""The revision runner works inside the caller's transaction and never ends it."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from tests.fixtures.revision_chain import FORMATS, formats_through, write_chain

from visionset.kernel.adapters import revisions
from visionset.kernel.adapters._tables import MetaRow
from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade

_STAMP = 7


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with engine.begin() as connection:
        MetaRow.__table__.create(connection)
        connection.execute(text(f"INSERT INTO _visionset_meta VALUES (1, {_STAMP})"))
    yield engine
    engine.dispose()


def _chain(tmp_path: Path, *, through: int = 2, failing_second: bool = False) -> RevisionChain:
    directory = write_chain(
        tmp_path / f"chain-{through}-{failing_second}",
        through=through,
        failing_second=failing_second,
    )
    return RevisionChain(directory, formats_through(through))


def _driver(connection: Connection) -> sqlite3.Connection:
    return cast(sqlite3.Connection, connection.connection.dbapi_connection)


def _markers(connection: Connection) -> tuple[list[str] | None, int]:
    names = inspect(connection).get_table_names()
    revision = (
        list(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
        if "alembic_version" in names
        else None
    )
    stamp = connection.execute(text("SELECT format_version FROM _visionset_meta")).scalar_one()
    return revision, stamp


def _committed(engine: Engine) -> tuple[list[str] | None, int, bool]:
    with engine.connect() as connection:
        revision, stamp = _markers(connection)
        return revision, stamp, inspect(connection).has_table("widget")


def test_pending_revisions_run_in_the_callers_transaction(engine: Engine, tmp_path: Path) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, _chain(tmp_path)) == "t2"

        assert connection.in_transaction() and _driver(connection).in_transaction
        assert _markers(connection) == (["t2"], FORMATS["t2"])
        columns = {column["name"] for column in inspect(connection).get_columns("widget")}
        assert columns == {"id", "name", "size"}
        assert _committed(engine) == (None, _STAMP, False)

        connection.rollback()
    assert _committed(engine) == (None, _STAMP, False)


def test_the_callers_commit_keeps_every_revision_and_both_markers(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path))
        connection.commit()
    assert _committed(engine) == (["t2"], FORMATS["t2"], True)


def test_a_failing_second_revision_rolls_back_the_first_and_both_markers(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(IntegrityError):
            upgrade(connection, _chain(tmp_path, failing_second=True))
        assert _markers(connection) == (["t1"], FORMATS["t1"])
        connection.rollback()
    assert _committed(engine) == (None, _STAMP, False)


def test_only_the_pending_revisions_run(engine: Engine, tmp_path: Path) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path, through=1))
        connection.commit()
    assert _committed(engine) == (["t1"], FORMATS["t1"], True)

    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, _chain(tmp_path)) == "t2"
        rows = connection.execute(text("SELECT id, name, size FROM widget")).all()
        assert [tuple(row) for row in rows] == [(1, "first", None)]
        connection.commit()
    assert _committed(engine) == (["t2"], FORMATS["t2"], True)


def test_nothing_pending_writes_nothing(engine: Engine, tmp_path: Path) -> None:
    chain = _chain(tmp_path)
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, chain)
        connection.commit()

    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        before = _driver(connection).total_changes
        assert upgrade(connection, chain) == "t2"
        assert _driver(connection).total_changes == before
        connection.rollback()


@pytest.mark.parametrize("autobegun", [False, True])
def test_a_connection_without_the_callers_begin_is_refused(
    engine: Engine, tmp_path: Path, autobegun: bool
) -> None:
    """SQLAlchemy's autobegin sets its flag without SQLite holding a transaction."""
    with engine.connect() as connection:
        if autobegun:
            connection.execute(text("SELECT 1"))
            assert connection.in_transaction() and not _driver(connection).in_transaction
        with pytest.raises(RuntimeError, match="BEGIN"):
            upgrade(connection, _chain(tmp_path))
    assert _committed(engine) == (None, _STAMP, False)


def test_a_revision_without_a_format_is_refused_before_it_runs(
    engine: Engine, tmp_path: Path
) -> None:
    directory = write_chain(tmp_path / "chain")
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="disagree"):
            upgrade(connection, RevisionChain(directory, formats_through(1)))
        assert _markers(connection) == (None, _STAMP)
        assert not inspect(connection).has_table("widget")
        connection.rollback()


def test_the_packaged_chain_resolves_inside_the_installed_package(engine: Engine) -> None:
    chain = packaged_chain()
    assert Path(str(chain.directory)) == Path(revisions.__file__).parent
    expected = revisions.FORMATS[-1][0] if revisions.FORMATS else None
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, chain) == expected
        connection.rollback()
