"""The revision runner works inside the caller's transaction and never ends it."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import cast

import pytest
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from tests.fixtures.revision_chain import FORMATS, formats_through, write_chain

from visionset.kernel.adapters import revisions
from visionset.kernel.adapters._tables import MetaRow
from visionset.kernel.adapters.revision_runner import (
    RevisionChain,
    packaged_chain,
    stamp_baseline,
    upgrade,
)

_UNSTAMPED: list[int] = []


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    with engine.begin() as connection:
        MetaRow.__table__.create(connection)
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


def _markers(connection: Connection) -> tuple[list[str] | None, list[int]]:
    names = inspect(connection).get_table_names()
    revision = (
        list(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())
        if "alembic_version" in names
        else None
    )
    stamps = connection.execute(text("SELECT format_version FROM _visionset_meta")).scalars()
    return revision, list(stamps)


def _committed(engine: Engine) -> tuple[list[str] | None, list[int], bool]:
    with engine.connect() as connection:
        revision, stamps = _markers(connection)
        return revision, stamps, inspect(connection).has_table("widget")


def test_pending_revisions_run_in_the_callers_transaction(engine: Engine, tmp_path: Path) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, _chain(tmp_path)) == "t2"

        assert connection.in_transaction() and _driver(connection).in_transaction
        assert _markers(connection) == (["t2"], [FORMATS["t2"]])
        columns = {column["name"] for column in inspect(connection).get_columns("widget")}
        assert columns == {"id", "name", "size"}
        assert _committed(engine) == (None, _UNSTAMPED, False)

        connection.rollback()
    assert _committed(engine) == (None, _UNSTAMPED, False)


def test_the_callers_commit_keeps_every_revision_and_both_markers(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path))
        connection.commit()
    assert _committed(engine) == (["t2"], [FORMATS["t2"]], True)


def test_a_failing_second_revision_rolls_back_the_first_and_both_markers(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(IntegrityError):
            upgrade(connection, _chain(tmp_path, failing_second=True))
        assert _markers(connection) == (["t1"], [FORMATS["t1"]])
        connection.rollback()
    assert _committed(engine) == (None, _UNSTAMPED, False)


def test_only_the_pending_revisions_run(engine: Engine, tmp_path: Path) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path, through=1))
        connection.commit()
    assert _committed(engine) == (["t1"], [FORMATS["t1"]], True)

    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, _chain(tmp_path)) == "t2"
        rows = connection.execute(text("SELECT id, name, size FROM widget")).all()
        assert [tuple(row) for row in rows] == [(1, "first", None)]
        connection.commit()
    assert _committed(engine) == (["t2"], [FORMATS["t2"]], True)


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
    assert _committed(engine) == (None, _UNSTAMPED, False)


def test_a_revision_without_a_format_is_refused_before_it_runs(
    engine: Engine, tmp_path: Path
) -> None:
    directory = write_chain(tmp_path / "chain")
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="disagree"):
            upgrade(connection, RevisionChain(directory, formats_through(1)))
        assert _markers(connection) == (None, _UNSTAMPED)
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


def _chain_with_second(tmp_path: Path, body: str) -> RevisionChain:
    directory = write_chain(tmp_path / "chain-custom", through=1)
    (directory / "t2_custom.py").write_text(
        "from alembic import op\n\n"
        'revision = "t2"\ndown_revision = "t1"\n\n\n'
        f"def upgrade() -> None:\n    op.execute('CREATE TABLE half (id INTEGER)')\n{body}\n",
        encoding="utf-8",
    )
    return RevisionChain(directory, FORMATS)


_ENDS_OR_ESCAPES = {
    "connection commit": "    op.get_bind().commit()",
    "COMMIT text": "    op.execute('COMMIT')",
    "END text": "    op.execute('END')",
    "connection rollback": "    op.get_bind().rollback()",
    "foreign_keys pragma": "    op.execute('PRAGMA foreign_keys = OFF')",
    "journal_mode pragma": "    op.execute('PRAGMA journal_mode = DELETE')",
    "locking_mode pragma": "    op.execute('PRAGMA locking_mode = EXCLUSIVE')",
    "attach": "    op.execute(\"ATTACH DATABASE ':memory:' AS other\")",
    "swallowed": "    try:\n        op.execute('COMMIT')\n    except Exception:\n        ...",
}


@pytest.mark.parametrize("body", _ENDS_OR_ESCAPES.values(), ids=_ENDS_OR_ESCAPES.keys())
def test_a_revision_cannot_end_or_escape_the_callers_transaction(
    engine: Engine, tmp_path: Path, body: str
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="may not"):
            upgrade(connection, _chain_with_second(tmp_path, body))
        assert _driver(connection).in_transaction
        _driver(connection).execute("PRAGMA foreign_keys").fetchall()
        connection.rollback()
    assert _committed(engine) == (None, _UNSTAMPED, False)
    with engine.connect() as connection:
        assert not inspect(connection).has_table("half")


def test_a_revision_cannot_release_a_savepoint_the_caller_opened(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("SAVEPOINT outer_work")
        with pytest.raises(RuntimeError, match="may not"):
            upgrade(
                connection, _chain_with_second(tmp_path, "    op.execute('RELEASE outer_work')")
            )
        assert _driver(connection).in_transaction
        connection.exec_driver_sql("ROLLBACK TO outer_work")
        connection.exec_driver_sql("RELEASE outer_work")
    assert _committed(engine) == (None, _UNSTAMPED, False)


def test_a_transaction_sqlalchemy_does_not_know_about_is_refused(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        _driver(connection).execute("BEGIN IMMEDIATE")
        assert not connection.in_transaction() and _driver(connection).in_transaction
        with pytest.raises(RuntimeError, match="BEGIN"):
            upgrade(connection, _chain(tmp_path))
        assert (
            not _driver(connection)
            .execute("SELECT 1 FROM sqlite_master WHERE name = 'alembic_version'")
            .fetchall()
        )
        _driver(connection).execute("ROLLBACK")


def test_no_pending_revision_creates_no_version_table(engine: Engine, tmp_path: Path) -> None:
    empty = tmp_path / "empty-chain"
    empty.mkdir()
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert upgrade(connection, RevisionChain(empty, {})) is None
        assert not inspect(connection).has_table("alembic_version")
        connection.rollback()


def test_a_format_without_a_revision_file_is_refused(engine: Engine, tmp_path: Path) -> None:
    directory = write_chain(tmp_path / "chain", through=1)
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="disagree"):
            upgrade(connection, RevisionChain(directory, FORMATS))
        assert not inspect(connection).has_table("widget")
        connection.rollback()


def test_a_meta_table_with_two_rows_is_refused_and_left_unchanged(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path, through=1))
        connection.commit()
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO _visionset_meta VALUES (2, 8)"))
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="rows"):
            upgrade(connection, _chain(tmp_path))
        connection.rollback()
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT id, format_version FROM _visionset_meta ORDER BY id")
        )
        assert [tuple(row) for row in rows] == [(1, FORMATS["t1"]), (2, 8)]
        assert _markers(connection)[0] == ["t1"]
        columns = {column["name"] for column in inspect(connection).get_columns("widget")}
        assert columns == {"id", "name"}


def test_a_format_marker_without_a_recorded_revision_is_refused_before_any_revision_runs(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO _visionset_meta VALUES (1, 7)"))
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="no revision is recorded"):
            upgrade(connection, _chain(tmp_path))
        assert _markers(connection) == (None, [7])
        assert not inspect(connection).has_table("widget")
        connection.rollback()
    assert _committed(engine) == (None, [7], False)


def test_an_empty_meta_table_on_a_fresh_file_is_stamped(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    with engine.begin() as connection:
        MetaRow.__table__.create(connection)
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path))
        connection.commit()
    assert _committed(engine) == (["t2"], [FORMATS["t2"]], True)
    engine.dispose()


def test_a_baseline_stamp_records_the_base_revision_and_its_format_and_runs_nothing(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO _visionset_meta VALUES (1, 7)"))
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        assert stamp_baseline(connection, _chain(tmp_path)) == "t1"
        assert _markers(connection) == (["t1"], [FORMATS["t1"]])
        assert not inspect(connection).has_table("widget")
        connection.rollback()
    assert _committed(engine) == (None, [7], False)


def test_a_file_that_records_a_revision_is_never_restamped(engine: Engine, tmp_path: Path) -> None:
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        upgrade(connection, _chain(tmp_path))
        connection.commit()
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="never restamped"):
            stamp_baseline(connection, _chain(tmp_path))
        connection.rollback()
    assert _committed(engine) == (["t2"], [FORMATS["t2"]], True)


@pytest.mark.parametrize("rows", [[], [(1, 7), (2, 8)], [(2, 7)]], ids=["none", "two", "not-1"])
def test_a_baseline_stamp_needs_the_one_format_row(
    engine: Engine, tmp_path: Path, rows: list[tuple[int, int]]
) -> None:
    with engine.begin() as connection:
        for row in rows:
            connection.execute(
                text("INSERT INTO _visionset_meta VALUES (:id, :f)"),
                dict(zip(("id", "f"), row, strict=True)),
            )
    with engine.connect() as connection:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        with pytest.raises(RuntimeError, match="not the one row"):
            stamp_baseline(connection, _chain(tmp_path))
        assert not inspect(connection).has_table("alembic_version")
        connection.rollback()


def test_a_baseline_stamp_without_the_callers_begin_is_refused(
    engine: Engine, tmp_path: Path
) -> None:
    with engine.connect() as connection, pytest.raises(RuntimeError, match="BEGIN"):
        stamp_baseline(connection, _chain(tmp_path))
    assert _committed(engine) == (None, _UNSTAMPED, False)


def test_alembic_logs_nothing_at_info_during_a_run_and_as_usual_outside_one(
    engine: Engine, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="alembic"), engine.connect() as connection:
        connection.exec_driver_sql("BEGIN")
        upgrade(connection, _chain(tmp_path))
        connection.commit()
    assert [record for record in caplog.records if record.levelno <= logging.INFO] == []

    with caplog.at_level(logging.INFO, logger="alembic"), engine.connect() as connection:
        MigrationContext.configure(connection)
    assert "Context impl SQLiteImpl." in caplog.text
