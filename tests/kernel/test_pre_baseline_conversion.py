"""The converter for 0.0.1b1 and 0.0.1b2 workspaces, whose 12 is not this chain's 12."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import Connection, text
from tests.fixtures.released_workspaces import ReleasedWorkspace, released_workspaces
from tests.kernel.test_migrations import _at_generation_one

from visionset.kernel import WorkspaceSchemaMismatch
from visionset.kernel.adapters import SqliteMetadataStore
from visionset.kernel.adapters import migrations as chain
from visionset.kernel.adapters import sqlite_metadata_store as store_module
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.migrations import (
    FORMAT_VERSION,
    MIGRATIONS,
    PRE_BASELINE_TABLES,
    Migration,
    is_pre_baseline,
)
from visionset.kernel.services import BACKUPS_DIRNAME, WorkspaceService

FIXTURES = {fixture.tag: fixture for fixture in released_workspaces()}
PRE_BASELINE = [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.0.1-beta.1", "v0.0.1-beta.2")]


def _execute(db: Path, *statements: str) -> None:
    connection = sqlite3.connect(db)
    with connection:
        for statement in statements:
            connection.execute(statement)
    connection.close()


def _dump(db: Path) -> list[str]:
    connection = sqlite3.connect(db)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def _schema(db: Path) -> set[str]:
    connection = sqlite3.connect(db)
    try:
        rows = connection.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")
        return {" ".join(sql.split()) for (sql,) in rows}
    finally:
        connection.close()


def _recognized(db: Path) -> bool:
    store = SqliteMetadataStore(db)
    try:
        with store.engine.connect() as connection:
            return is_pre_baseline(connection, store.format_version)
    finally:
        store.close()


def _this_chains_twelve(db: Path) -> None:
    """A generation-12 file of this chain: generation 1, then migrations 2 to 12."""
    _at_generation_one(db)
    store = SqliteMetadataStore(db)
    with store.engine.begin() as connection:
        for migration in MIGRATIONS[1:12]:
            migration.upgrade(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 12"))
    store.close()


@pytest.fixture
def old(tmp_path: Path) -> Path:
    return FIXTURES["v0.0.1-beta.1"].materialize(tmp_path / "ws") / "visionset.db"


def _refused(db: Path, match: str) -> None:
    before = _dump(db)
    with pytest.raises(WorkspaceSchemaMismatch, match=match):
        WorkspaceService.open(db.parent)
    assert _dump(db) == before
    assert not (db.parent / BACKUPS_DIRNAME).exists()


# --- telling the two twelves apart ---------------------------------------------------


@pytest.mark.parametrize("fixture", PRE_BASELINE)
def test_the_betas_wrote_exactly_the_tables_the_converter_carries(
    fixture: ReleasedWorkspace, tmp_path: Path
) -> None:
    db = fixture.materialize(tmp_path / "ws") / "visionset.db"
    connection = sqlite3.connect(db)
    found = {
        table: tuple(row[1] for row in connection.execute(f"PRAGMA table_info('{table}')"))
        for (table,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    }
    connection.close()
    assert found == PRE_BASELINE_TABLES


def test_a_beta_twelve_is_recognized_and_this_chains_twelve_is_not(
    old: Path, tmp_path: Path
) -> None:
    assert _recognized(old)

    _this_chains_twelve(tmp_path / "twelve.db")
    assert not _recognized(tmp_path / "twelve.db")

    WorkspaceService.init(tmp_path / "fresh").close()
    _execute(tmp_path / "fresh" / "visionset.db", f"UPDATE {META_TABLE} SET format_version = 12")
    assert not _recognized(tmp_path / "fresh" / "visionset.db")

    _execute(old, f"UPDATE {META_TABLE} SET format_version = 11")
    assert not _recognized(old)


def test_this_chains_twelve_migrates_without_the_converter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def never(_: Connection) -> None:
        raise AssertionError("a generation-12 file of this chain was converted")

    monkeypatch.setattr(store_module, "convert_pre_baseline", never)
    WorkspaceService.init(tmp_path / "fresh").close()
    db = tmp_path / "twelve.db"
    _this_chains_twelve(db)
    store = SqliteMetadataStore(db)
    store.initialize()
    assert store.format_version == FORMAT_VERSION
    store.close()
    assert _schema(db) == _schema(tmp_path / "fresh" / "visionset.db")


# --- what a conversion produces -----------------------------------------------------


@pytest.mark.parametrize("fixture", PRE_BASELINE)
def test_a_converted_beta_has_the_schema_of_a_fresh_workspace(
    fixture: ReleasedWorkspace, tmp_path: Path
) -> None:
    root = fixture.materialize(tmp_path / "ws")
    WorkspaceService.open(root).close()
    WorkspaceService.init(tmp_path / "fresh").close()
    assert _schema(root / "visionset.db") == _schema(tmp_path / "fresh" / "visionset.db")


def test_checking_the_upgrade_writes_nothing(old: Path) -> None:
    before = old.read_bytes()
    store = SqliteMetadataStore(old)
    store.check_upgrade()
    store.close()
    assert old.read_bytes() == before
    assert sorted(path.name for path in old.parent.iterdir()) == ["blobs", "visionset.db"]


# --- what a conversion refuses ------------------------------------------------------


@pytest.mark.parametrize(
    ("statement", "named"),
    [
        ("DROP TABLE token", "missing table token"),
        ("ALTER TABLE asset DROP COLUMN thumbnail_hash", "missing asset.thumbnail_hash"),
        ("ALTER TABLE asset ADD COLUMN extra VARCHAR", r"not carried: asset\.extra"),
        ("CREATE TABLE extra (id INTEGER)", "not carried: table extra"),
    ],
)
def test_a_beta_whose_tables_differ_is_refused_by_name(
    old: Path, statement: str, named: str
) -> None:
    _execute(old, statement)
    _refused(old, named)


def test_a_table_the_converter_forgot_is_refused_rather_than_dropped(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delitem(chain.PRE_BASELINE_TABLES, "token")
    _refused(old, "not carried: table token")


def test_a_migration_that_loses_a_row_fails_the_conversion(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lossy(connection: Connection) -> None:
        connection.execute(
            text("DELETE FROM annotation WHERE rowid = (SELECT max(rowid) FROM annotation)")
        )

    tampered = [*MIGRATIONS, Migration(version=FORMAT_VERSION, name="lossy", upgrade=lossy)]
    monkeypatch.setattr(store_module, "MIGRATIONS", tampered)
    _refused(old, "rows of annotation changed")

    before = _dump(old)
    store = SqliteMetadataStore(old)
    with pytest.raises(WorkspaceSchemaMismatch, match="rows of annotation changed"):
        store.initialize()
    store.close()
    assert _dump(old) == before


def test_a_migration_that_renames_a_blob_fails_the_conversion(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def renaming(connection: Connection) -> None:
        connection.execute(text("UPDATE asset SET content_hash = 'x' || substr(content_hash, 2)"))

    tampered = [*MIGRATIONS, Migration(version=FORMAT_VERSION, name="renaming", upgrade=renaming)]
    monkeypatch.setattr(store_module, "MIGRATIONS", tampered)
    _refused(old, "rows of asset changed")


def test_a_beta_with_an_orphan_row_is_refused(old: Path) -> None:
    _execute(
        old,
        "INSERT INTO dataset_member (id, dataset_id, asset_id) "
        "SELECT 'ffffffffffffffffffffffffffffffff', dataset_id, 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee' "
        "FROM dataset_member LIMIT 1",
    )
    _refused(old, "break a foreign key")
