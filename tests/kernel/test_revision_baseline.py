"""The baseline revision builds exactly the schema the frozen legacy chain ends at.

Compared on what SQLite itself holds - each object's ``CREATE`` text and the ``PRAGMA``
views of columns, keys and indexes - because SQLAlchemy cannot reflect an expression or
partial index. A difference fails unless ``_ACCOUNTED`` names it with its reason.
"""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
from pathlib import Path
from typing import Final, cast

import pytest
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable
from tests.fixtures.legacy_workspace import legacy_at_l
from tests.fixtures.released_workspaces import ReleasedWorkspace, released_workspaces

from visionset.kernel.adapters._legacy_tables import LEGACY
from visionset.kernel.adapters.migrations import MIGRATIONS
from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade
from visionset.kernel.adapters.revisions import FORMATS

#: Every way a managed file may differ from a legacy one at L, and why.
_ACCOUNTED: Final = {
    "table alembic_version": "Alembic's revision marker, which only a managed file carries",
}

#: The SHA-256 of every ``CREATE TABLE`` and ``CREATE INDEX`` ``_legacy_tables`` compiles to.
_LEGACY_DDL_SHA256: Final = "a9cfd702787c22ba2150d08c4031b89bd831b2a5aaee5b1982e378f96805899b"

_Catalog = dict[str, object]


def _catalog(path: Path) -> _Catalog:
    connection = sqlite3.connect(path)
    try:
        found: _Catalog = {
            "database": tuple(
                connection.execute(f"PRAGMA {name}").fetchone()
                for name in ("user_version", "application_id")
            )
        }
        objects = connection.execute(
            "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
        ).fetchall()
        for kind, name, _table, sql in objects:
            if kind == "table":
                found[f"table {name}"] = _table_shape(connection, name, sql)
            elif kind != "index":
                found[f"{kind} {name}"] = _normalized(sql)
        return found
    finally:
        connection.close()


def _table_shape(connection: sqlite3.Connection, table: str, sql: str) -> dict[str, object]:
    (listed,) = [row for row in connection.execute("PRAGMA table_list") if row[1] == table]
    indexes = {
        row[1]: {
            "unique": row[2],
            "origin": row[3],
            "partial": row[4],
            "sql": _normalized(
                connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type = 'index' AND name = ?", (row[1],)
                ).fetchone()[0]
            ),
            "columns": connection.execute(f"PRAGMA index_xinfo('{row[1]}')").fetchall(),
        }
        for row in connection.execute(f"PRAGMA index_list('{table}')")
    }
    return {
        "sql": _normalized(sql),
        "kind": listed[2:],
        "columns": connection.execute(f"PRAGMA table_xinfo('{table}')").fetchall(),
        "foreign_keys": sorted(
            row[2:] for row in connection.execute(f"PRAGMA foreign_key_list('{table}')")
        ),
        "indexes": indexes,
    }


def _normalized(sql: str | None) -> str | None:
    return None if sql is None else " ".join(sql.split())


def _differences(legacy: _Catalog, managed: _Catalog) -> dict[str, tuple[object, object]]:
    return {
        key: (legacy.get(key), managed.get(key))
        for key in sorted(legacy.keys() | managed.keys())
        if legacy.get(key) != managed.get(key)
    }


def _chain_through(root: Path, last_format: int) -> RevisionChain:
    """The packaged revisions up to ``last_format``, so a later one never reads as drift."""
    formats = {
        revision: format_version
        for revision, format_version in FORMATS
        if format_version <= last_format
    }
    directory = root / "chain"
    directory.mkdir(exist_ok=True)
    for revision in formats:
        (source,) = Path(str(packaged_chain().directory)).glob(f"{revision}_*.py")
        shutil.copy(source, directory / source.name)
    return RevisionChain(directory, formats)


def _managed(path: Path, last_format: int = FORMATS[0][1]) -> Path:
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            upgrade(connection, _chain_through(path.parent, last_format))
            connection.commit()
    finally:
        engine.dispose()
    return path


def _legacy(path: Path) -> Path:
    return legacy_at_l(path)


def _markers(path: Path) -> tuple[list[tuple[object, ...]], list[tuple[object, ...]]]:
    connection = sqlite3.connect(path)
    try:
        return (
            connection.execute("SELECT version_num FROM alembic_version").fetchall(),
            connection.execute("SELECT id, format_version FROM _visionset_meta").fetchall(),
        )
    finally:
        connection.close()


def _assert_same_schema(legacy: Path, managed: Path) -> None:
    differences = _differences(_catalog(legacy), _catalog(managed))
    unaccounted = {key: pair for key, pair in differences.items() if key not in _ACCOUNTED}
    assert unaccounted == {}
    assert differences.keys() == _ACCOUNTED.keys()


def test_the_legacy_chain_is_frozen_at_the_format_below_the_baseline() -> None:
    final = MIGRATIONS[-1].version
    assert [migration.version for migration in MIGRATIONS] == list(range(1, final + 1)), (
        "the legacy chain is frozen: a schema or data change is a revision, not a migration"
    )
    assert FORMATS[0][1] == final + 1, (
        "the baseline maps to the format after the legacy chain's last; a migration "
        "appended after the freeze takes the baseline's format"
    )


def test_the_frozen_legacy_schema_compiles_to_the_ddl_it_froze_with() -> None:
    dialect = sqlite.dialect()
    statements = []
    for table in sorted(LEGACY.tables.values(), key=lambda table: table.name):
        statements.append(str(CreateTable(table).compile(dialect=dialect)).strip())
        statements.extend(
            str(CreateIndex(index).compile(dialect=dialect)).strip()
            for index in sorted(table.indexes, key=lambda index: str(index.name))
        )
    digest = hashlib.sha256("\n;\n".join(statements).encode()).hexdigest()
    assert digest == _LEGACY_DDL_SHA256, (
        "_legacy_tables is frozen: a schema change is a new Alembic revision, never an edit "
        "to the frozen copy or the baseline"
    )


def test_the_format_mapping_is_total_linear_and_contiguous() -> None:
    directory = str(packaged_chain().directory)
    script = ScriptDirectory(directory, version_locations=[directory])
    ids = [revision for revision, _format in FORMATS]
    walked = [revision.revision for revision in reversed(list(script.walk_revisions()))]
    assert walked == ids
    assert script.get_heads() == [ids[-1]]
    assert [script.get_revision(revision).down_revision for revision in ids] == [None, *ids[:-1]]
    first = MIGRATIONS[-1].version + 1
    assert [format_version for _revision, format_version in FORMATS] == list(
        range(first, first + len(FORMATS))
    )


def test_the_baseline_builds_the_schema_the_legacy_chain_ends_at(tmp_path: Path) -> None:
    _assert_same_schema(_legacy(tmp_path / "legacy.db"), _managed(tmp_path / "managed.db"))


def _released(*, legacy: bool) -> list[object]:
    return [
        pytest.param(fixture, id=fixture.tag)
        for fixture in released_workspaces()
        if (fixture.format_version <= MIGRATIONS[-1].version) is legacy
    ]


@pytest.mark.parametrize("fixture", _released(legacy=True))
def test_the_baseline_matches_every_legacy_release_upgraded_to_the_end_of_the_chain(
    tmp_path: Path, fixture: ReleasedWorkspace
) -> None:
    root = fixture.materialize(tmp_path / "released")
    _assert_same_schema(_legacy(root / "visionset.db"), _managed(tmp_path / "managed.db"))


@pytest.mark.parametrize("fixture", _released(legacy=False))
def test_the_revisions_still_build_the_schema_a_managed_release_shipped(
    tmp_path: Path, fixture: ReleasedWorkspace
) -> None:
    released = fixture.materialize(tmp_path / "released") / "visionset.db"
    managed = _managed(tmp_path / "managed.db", fixture.format_version)
    assert _markers(released) == _markers(managed)
    assert _differences(_catalog(released), _catalog(managed)) == {}


def test_a_fresh_file_is_stamped_at_the_baseline_and_keeps_its_keys(tmp_path: Path) -> None:
    path = _managed(tmp_path / "managed.db")
    (baseline, format_version) = FORMATS[0]
    assert _markers(path) == ([(baseline,)], [(1, format_version)])
    connection = sqlite3.connect(path)
    try:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_a_second_upgrade_of_the_baseline_writes_nothing(tmp_path: Path) -> None:
    path = _managed(tmp_path / "managed.db")
    before = (_catalog(path), _markers(path))
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            driver = cast(sqlite3.Connection, connection.connection.dbapi_connection)
            changes = driver.total_changes
            assert upgrade(connection, _chain_through(tmp_path, FORMATS[0][1])) == FORMATS[0][0]
            assert driver.total_changes == changes
            connection.commit()
    finally:
        engine.dispose()
    assert (_catalog(path), _markers(path)) == before


def test_the_comparison_sees_an_expression_index_the_baseline_spells_differently(
    tmp_path: Path,
) -> None:
    legacy = _legacy(tmp_path / "legacy.db")
    managed = _managed(tmp_path / "managed.db")
    connection = sqlite3.connect(managed)
    try:
        connection.executescript(
            "DROP INDEX uq_annotation_asset_classification;"
            "CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation "
            "(asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'tag';"
        )
    finally:
        connection.close()
    assert "table annotation" in _differences(_catalog(legacy), _catalog(managed))


def test_the_comparison_sees_a_foreign_key_that_no_longer_cascades(tmp_path: Path) -> None:
    legacy = _legacy(tmp_path / "legacy.db")
    managed = _managed(tmp_path / "managed.db")
    connection = sqlite3.connect(legacy)
    try:
        sql = connection.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'track_observation'"
        ).fetchone()[0]
        connection.executescript(
            "PRAGMA writable_schema = ON;"
            "UPDATE sqlite_master SET sql = "
            f"'{sql.replace('ON DELETE CASCADE', 'ON DELETE SET NULL', 1)}'"
            " WHERE name = 'track_observation';"
            "PRAGMA writable_schema = OFF;"
        )
    finally:
        connection.close()
    differences = _differences(_catalog(legacy), _catalog(managed))
    assert differences.keys() - _ACCOUNTED.keys() == {"table track_observation"}
    legacy_shape, managed_shape = differences["table track_observation"]
    assert isinstance(legacy_shape, dict) and isinstance(managed_shape, dict)
    assert legacy_shape["foreign_keys"] != managed_shape["foreign_keys"]
