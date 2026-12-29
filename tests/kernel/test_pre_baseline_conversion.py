"""The converter for 0.0.1b1 and 0.0.1b2 workspaces, whose 12 is not this chain's 12."""

from __future__ import annotations

import shutil
import sqlite3
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, text
from tests.fixtures.legacy_workspace import POST_BASELINE_INDEXES, POST_BASELINE_TRIGGERS
from tests.fixtures.released_workspaces import ReleasedWorkspace, released_workspaces
from tests.kernel.test_migrations import _at_generation_one

from visionset.kernel import (
    VisionSetError,
    WorkspaceBusy,
    WorkspaceCorrupt,
    WorkspaceDiskFull,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.adapters import SqliteMetadataStore
from visionset.kernel.adapters import migrations as chain
from visionset.kernel.adapters._tables import META_TABLE
from visionset.kernel.adapters.migrations import (
    FORMAT_VERSION,
    MIGRATIONS,
    PRE_BASELINE_TABLES,
    Migration,
    is_pre_baseline,
)
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.adapters.workspace_bridge import Evidence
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


def _refused(db: Path, match: str, error: type[VisionSetError] = WorkspaceSchemaMismatch) -> None:
    before = db.read_bytes()
    with pytest.raises(error, match=match):
        WorkspaceService.open(db.parent)
    assert db.read_bytes() == before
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

    monkeypatch.setattr(chain, "convert_pre_baseline", never)
    WorkspaceService.init(tmp_path / "fresh").close()
    db = tmp_path / "twelve.db"
    _this_chains_twelve(db)
    store = SqliteMetadataStore(db)
    store.initialize()
    assert store.format_version == FORMATS[-1][1]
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
    monkeypatch.setattr(chain, "MIGRATIONS", tampered)
    _refused(old, "rows of annotation changed")

    before = _dump(old)
    store = SqliteMetadataStore(old)
    with pytest.raises(WorkspaceSchemaMismatch, match="rows of annotation changed"):
        store.initialize()
    store.close()
    assert _dump(old) == before


def test_a_rebuild_that_cascades_into_children_fails_the_conversion(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def rebuild(connection: Connection) -> None:
        (definition,) = connection.execute(
            text("SELECT sql FROM sqlite_master WHERE name = 'dataset'")
        ).one()
        connection.execute(text("CREATE TABLE kept_dataset AS SELECT * FROM dataset"))
        connection.execute(text("DROP TABLE dataset"))
        connection.execute(text(definition))
        connection.execute(text("INSERT INTO dataset SELECT * FROM kept_dataset"))
        connection.execute(text("DROP TABLE kept_dataset"))

    tampered = [*MIGRATIONS, Migration(version=FORMAT_VERSION, name="rebuild", upgrade=rebuild)]
    monkeypatch.setattr(chain, "MIGRATIONS", tampered)
    _refused(old, "rows of dataset_member changed")


def test_a_migration_that_renames_a_blob_fails_the_conversion(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def renaming(connection: Connection) -> None:
        connection.execute(text("UPDATE asset SET content_hash = 'x' || substr(content_hash, 2)"))

    tampered = [*MIGRATIONS, Migration(version=FORMAT_VERSION, name="renaming", upgrade=renaming)]
    monkeypatch.setattr(chain, "MIGRATIONS", tampered)
    _refused(old, "rows of asset changed")


def test_a_beta_with_an_orphan_row_is_refused_as_damaged_before_conversion(old: Path) -> None:
    _execute(
        old,
        "INSERT INTO dataset_member (id, dataset_id, asset_id) "
        "SELECT 'ffffffffffffffffffffffffffffffff', dataset_id, 'eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee' "
        "FROM dataset_member LIMIT 1",
    )
    _refused(old, "is damaged .1 rows break a foreign key", WorkspaceCorrupt)


def test_a_beta_with_a_damaged_page_is_refused_as_damaged_before_conversion(old: Path) -> None:
    content = bytearray(old.read_bytes())
    content[-4096:] = b"\xff" * 4096
    old.write_bytes(bytes(content))
    _refused(old, "0.0.1b1 or 0.0.1b2 workspace is damaged", WorkspaceCorrupt)


def test_damage_a_migration_leaves_is_caught_after_the_conversion(
    old: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = chain.text
    checks: list[str] = []

    def damaged_after_the_first_check(sql: str) -> Any:
        if sql == "PRAGMA quick_check":
            checks.append(sql)
            if len(checks) > 1:
                return real("SELECT 'page 7 is damaged'")
        return real(sql)

    monkeypatch.setattr(chain, "text", damaged_after_the_first_check)
    _refused(old, "quick_check says page 7 is damaged")


def test_this_chains_twelve_without_its_newest_column_is_not_blamed_on_the_betas(
    tmp_path: Path,
) -> None:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    db = root / "visionset.db"
    _execute(
        db,
        "DROP TABLE alembic_version",
        *(f"DROP TRIGGER {trigger}" for trigger in POST_BASELINE_TRIGGERS),
        "ALTER TABLE asset DROP COLUMN ingested_at",
        "ALTER TABLE annotation_job_asset DROP COLUMN pre_labeled_revision",
        *(f"DROP INDEX {index}" for index in POST_BASELINE_INDEXES),
        f"UPDATE {META_TABLE} SET format_version = 12",
    )
    assert not _recognized(db)
    before = db.read_bytes()
    with pytest.raises(WorkspaceSchemaMismatch, match="missing column 'ingested_at'") as refused:
        WorkspaceService.open(root)
    assert "0.0.1b1" not in str(refused.value)
    assert db.read_bytes() == before
    assert not (root / BACKUPS_DIRNAME).exists()


# --- what a migration failure is blamed on ------------------------------------------


def _beta_three(tmp_path: Path) -> Path:
    return FIXTURES["v0.0.1-beta.3"].materialize(tmp_path / "ws") / "visionset.db"


def test_a_table_a_migration_inspects_and_the_file_lacks_is_a_schema_mismatch(
    tmp_path: Path,
) -> None:
    db = _beta_three(tmp_path)
    _execute(db, "DROP TABLE source")
    _refused(db, r"migration 21 \(calibration\) failed on it \(no such table: source\)")


def test_a_column_only_the_newest_files_have_is_a_gap_refused_before_any_backup(
    tmp_path: Path,
) -> None:
    db = _beta_three(tmp_path)
    _execute(db, "ALTER TABLE asset DROP COLUMN thumbnail_hash")
    _refused(db, "table 'asset' is missing column 'thumbnail_hash'")


@pytest.mark.parametrize(
    ("statement", "named"),
    [
        ("SELECT no_such_function(1)", "no such function: no_such_function"),
        ("SELECT no_column_anyone_declares FROM asset", "no such column"),
    ],
)
def test_a_fault_of_the_migration_itself_is_not_blamed_on_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, statement: str, named: str
) -> None:
    def broken(connection: Connection) -> None:
        connection.execute(text(statement))

    tampered = [*MIGRATIONS, Migration(version=FORMAT_VERSION, name="broken", upgrade=broken)]
    monkeypatch.setattr(chain, "MIGRATIONS", tampered)
    _refused(_beta_three(tmp_path), named, WorkspaceCorrupt)


# --- the rehearsal ----------------------------------------------------------------------


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    directory = tmp_path / "scratch"
    directory.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(directory))
    yield directory


def test_the_rehearsal_writes_nothing_in_the_workspace_and_leaves_no_copy(
    old: Path, scratch: Path
) -> None:
    before = old.read_bytes()
    store = SqliteMetadataStore(old)
    store.check_upgrade()
    store.close()
    assert old.read_bytes() == before
    assert sorted(path.name for path in old.parent.iterdir()) == ["blobs", "visionset.db"]
    assert list(scratch.iterdir()) == []


def test_a_current_workspace_is_not_rehearsed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(**_: object) -> str:
        raise AssertionError("a current workspace was copied for a rehearsal")

    db = tmp_path / "visionset.db"
    current = SqliteMetadataStore(db)
    current.initialize()
    current.close()
    monkeypatch.setattr(tempfile, "mkdtemp", refuse)
    store = SqliteMetadataStore(db)
    store.check_upgrade()
    store.close()


def test_a_rehearsal_without_room_is_refused_before_any_backup(
    old: Path, scratch: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    usage = type(shutil.disk_usage(scratch))
    monkeypatch.setattr(shutil, "disk_usage", lambda _: usage(1, 1, 0))
    _refused(old, "temporary directory", WorkspaceDiskFull)
    assert list(scratch.iterdir()) == []


def test_a_rehearsal_behind_a_writer_is_busy_rather_than_stuck(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = _beta_three(tmp_path)
    holder = sqlite3.connect(db, isolation_level=None, check_same_thread=False)
    real = SqliteMetadataStore._evidence

    def then_lock(self: SqliteMetadataStore) -> Evidence:
        evidence = real(self)
        holder.execute("BEGIN EXCLUSIVE")
        return evidence

    monkeypatch.setattr(SqliteMetadataStore, "_evidence", then_lock)
    store = SqliteMetadataStore(db, busy_timeout_ms=200)
    outcome: list[BaseException] = []

    def rehearse() -> None:
        try:
            store.check_upgrade()
        except BaseException as exc:
            outcome.append(exc)

    worker = threading.Thread(target=rehearse, daemon=True)
    worker.start()
    worker.join(timeout=20)
    holder.execute("ROLLBACK")
    holder.close()
    store.close()
    assert not worker.is_alive(), "check_upgrade waited on the writer past its busy timeout"
    assert [type(exc) for exc in outcome] == [WorkspaceBusy]
