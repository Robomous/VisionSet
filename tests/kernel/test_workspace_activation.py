"""Opening and creating a workspace through the revision chain, in the order the record fixes.

The contract is "A workspace database has one revision and one format": classify and refuse
before any write, rehearse on a copy, take the writer exclusion, back up, set the journal
mode, then one transaction under ``BEGIN IMMEDIATE`` that re-reads the markers, runs the
legacy steps, the bridge and the revisions, and checks the schema before ``COMMIT``.
"""

from __future__ import annotations

import errno
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from functools import partial
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from sqlalchemy import Connection, event, text
from tests.fixtures.released_workspaces import ReleasedWorkspace, png, released_workspaces, sha256
from tests.kernel.test_migrations import (
    _at_generation_twenty_five,
    _insert_asset,
    _insert_source,
)

from visionset.kernel import (
    WorkspaceAlreadyExists,
    WorkspaceBusy,
    WorkspaceCorrupt,
    WorkspaceDiskFull,
    WorkspaceFormatTooNew,
    WorkspaceNotWritable,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.adapters import SqliteDatabaseArchive, SqliteMetadataStore, migrations
from visionset.kernel.adapters import sqlite_metadata_store as store_module
from visionset.kernel.adapters import workspace_bridge as bridge
from visionset.kernel.adapters.directory_reservation import hold_alone
from visionset.kernel.adapters.migrations import FORMAT_VERSION as L
from visionset.kernel.adapters.migrations import MIGRATIONS, Migration
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import FrameOccurrence, Workspace
from visionset.kernel.services import BACKUPS_DIRNAME, WorkspaceService
from visionset.kernel.services import workspace_service as workspace_module

HEAD, HEAD_FORMAT = FORMATS[-1]
BASELINE = FORMATS[0][0]

FIXTURES = {fixture.tag: fixture for fixture in released_workspaces()}
RELEASED = [pytest.param(FIXTURES[tag], id=tag) for tag in ("v0.1.0", "v0.2.0")]

#: Short, so a refused upgrade behind another opener costs a fraction of a second.
QUICK = partial(SqliteMetadataStore, busy_timeout_ms=200)


def _markers(db: Path) -> tuple[list[tuple[object, ...]] | None, list[tuple[object, ...]]]:
    connection = sqlite3.connect(db)
    try:
        tables = {name for (name,) in connection.execute("SELECT name FROM sqlite_master")}
        versions = (
            connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if "alembic_version" in tables
            else None
        )
        return versions, connection.execute(
            "SELECT id, format_version FROM _visionset_meta"
        ).fetchall()
    finally:
        connection.close()


def _dump(db: Path) -> list[str]:
    connection = sqlite3.connect(db)
    try:
        return list(connection.iterdump())
    finally:
        connection.close()


def _journal_mode(db: Path) -> str:
    connection = sqlite3.connect(db)
    try:
        return str(connection.execute("PRAGMA journal_mode").fetchone()[0])
    finally:
        connection.close()


def _backups(root: Path) -> list[Path]:
    backups = root / BACKUPS_DIRNAME
    return sorted(backups.iterdir()) if backups.is_dir() else []


def _edit(db: Path, *statements: str) -> None:
    connection = sqlite3.connect(db)
    try:
        connection.execute("PRAGMA journal_mode = DELETE")
        with connection:
            for statement in statements:
                connection.execute(statement)
    finally:
        connection.close()


def _released(tmp_path: Path, fixture: ReleasedWorkspace) -> Path:
    return fixture.materialize(tmp_path / fixture.tag)


def _fresh(tmp_path: Path) -> Path:
    root = tmp_path / "fresh"
    WorkspaceService.init(root).close()
    return root


def _on(connection: Connection, db: Path) -> bool:
    """Whether ``connection`` reaches ``db`` itself rather than the rehearsal's copy of it."""
    return connection.engine.url.database == str(db)


def _in_transaction(connection: Connection) -> bool:
    driver = cast(sqlite3.Connection, connection.connection.dbapi_connection)
    return driver.in_transaction


# --- the order of a write -----------------------------------------------------------


@pytest.mark.parametrize("fixture", RELEASED)
def test_an_upgrade_runs_in_the_order_the_record_fixes(
    fixture: ReleasedWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, fixture)
    db = root / "visionset.db"
    steps: list[str] = []

    real_check = SqliteMetadataStore.check_upgrade
    real_exclusion = SqliteMetadataStore.writer_exclusion
    real_backup = workspace_module._back_up_before_migrating
    real_wal = SqliteMetadataStore._set_wal
    real_upgrade = store_module.upgrade_workspace
    real_gap = store_module._refuse_a_gap

    def check(self: SqliteMetadataStore, **kwargs: bool) -> bool:
        steps.append("classify and rehearse")
        return real_check(self, **kwargs)

    @contextmanager
    def exclusion(self: SqliteMetadataStore) -> Iterator[None]:
        with real_exclusion(self):
            steps.append("exclusion")
            yield

    def backup(*args: Any) -> None:
        assert _journal_mode(db) == "delete", "the journal mode was set before the backup"
        steps.append("backup")
        real_backup(*args)

    def wal(self: SqliteMetadataStore) -> None:
        if self.engine.url.database == str(db):
            steps.append("journal mode")
        real_wal(self)

    def upgrade(connection: Connection, *args: Any, **kwargs: Any) -> str | None:
        assert _in_transaction(connection)
        assert connection.exec_driver_sql("PRAGMA locking_mode").scalar() == "exclusive"
        if _on(connection, db):
            steps.append("legacy steps, bridge and revisions")
        return real_upgrade(connection, *args, **kwargs)

    def gap(connection: Connection, path: Path, head: int) -> None:
        if path == db:
            steps.append("schema check in the transaction" if _in_transaction(connection) else "")
        real_gap(connection, path, head)

    monkeypatch.setattr(SqliteMetadataStore, "check_upgrade", check)
    monkeypatch.setattr(SqliteMetadataStore, "writer_exclusion", exclusion)
    monkeypatch.setattr(workspace_module, "_back_up_before_migrating", backup)
    monkeypatch.setattr(SqliteMetadataStore, "_set_wal", wal)
    monkeypatch.setattr(store_module, "upgrade_workspace", upgrade)
    monkeypatch.setattr(store_module, "_refuse_a_gap", gap)

    WorkspaceService.open(root).close()

    assert steps == [
        "classify and rehearse",
        "exclusion",
        "backup",
        "journal mode",
        "legacy steps, bridge and revisions",
        "schema check in the transaction",
    ]
    assert _markers(db) == ([(HEAD,)], [(1, HEAD_FORMAT)])


def test_an_open_at_the_head_takes_no_exclusion_and_writes_only_the_journal_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _fresh(tmp_path)
    db = root / "visionset.db"
    _edit(db)
    before = _dump(db)

    def never(*_: object) -> None:
        raise AssertionError("an open at the head took the exclusion or wrote")

    monkeypatch.setattr(SqliteMetadataStore, "writer_exclusion", never)
    monkeypatch.setattr(SqliteMetadataStore, "_write", never)
    WorkspaceService.open(root).close()

    assert _dump(db) == before
    assert _journal_mode(db) == "wal"
    assert _backups(root) == []


# --- refusal before any write -------------------------------------------------------


def _future(db: Path) -> None:
    _edit(db, f"UPDATE _visionset_meta SET format_version = {HEAD_FORMAT + 1}")


def _no_revision_above_l(db: Path) -> None:
    _edit(db, "DROP TABLE alembic_version", f"UPDATE _visionset_meta SET format_version = {L + 1}")


def _unknown_revision(db: Path) -> None:
    _edit(db, "UPDATE alembic_version SET version_num = 'notours'")


def _no_workspace_row(db: Path) -> None:
    _edit(db, "DELETE FROM workspace")


def _unreadable_id(db: Path) -> None:
    _edit(db, "UPDATE workspace SET id = 'not-a-uuid'")


def _unreadable_name(db: Path) -> None:
    _edit(db, "UPDATE workspace SET name = x'ff00'")


def _at_head_missing_a_column(db: Path) -> None:
    _edit(db, "ALTER TABLE source DROP COLUMN display_name")


@pytest.mark.parametrize(
    ("damage", "refusal"),
    [
        pytest.param(_future, WorkspaceFormatTooNew, id="future"),
        pytest.param(_no_revision_above_l, WorkspaceSchemaMismatch, id="rule f"),
        pytest.param(_unknown_revision, WorkspaceSchemaMismatch, id="rule h"),
        pytest.param(_no_workspace_row, WorkspaceCorrupt, id="rule c2"),
        pytest.param(_unreadable_id, WorkspaceCorrupt, id="unreadable id"),
        pytest.param(_unreadable_name, WorkspaceCorrupt, id="unreadable name"),
        pytest.param(_at_head_missing_a_column, WorkspaceSchemaMismatch, id="at head, a gap"),
    ],
)
def test_a_refused_file_is_never_written(
    tmp_path: Path, damage: Callable[[Path], None], refusal: type[Exception]
) -> None:
    root = _fresh(tmp_path)
    db = root / "visionset.db"
    damage(db)
    before = db.read_bytes()
    listing = sorted(path.name for path in root.iterdir())

    with pytest.raises(refusal):
        WorkspaceService.open(root)

    assert db.read_bytes() == before
    assert sorted(path.name for path in root.iterdir()) == listing
    assert _journal_mode(db) == "delete"


@pytest.mark.parametrize("tag", [None, "v0.0.1-beta.5", "v0.2.0"])
@pytest.mark.parametrize("damage", [_unreadable_id, _unreadable_name])
def test_open_and_check_give_the_same_reason_for_an_unreadable_row(
    tmp_path: Path, tag: str | None, damage: Callable[[Path], None]
) -> None:
    root = _fresh(tmp_path) if tag is None else _released(tmp_path, FIXTURES[tag])
    db = root / "visionset.db"
    damage(db)
    before = db.read_bytes()

    with pytest.raises(WorkspaceCorrupt, match="holds something this build cannot") as caught:
        WorkspaceService.open(root)

    assert str(db) in str(caught.value)
    assert db.read_bytes() == before
    assert _backups(root) == []
    assert str(WorkspaceService.backups().check(root).refusal) == str(caught.value)


# --- injected failures --------------------------------------------------------------


@contextmanager
def _failing_last_legacy_step(
    monkeypatch: pytest.MonkeyPatch, db: Path
) -> Iterator[type[Exception]]:
    last = MIGRATIONS[-1]

    def run_then_fail(connection: Connection) -> None:
        last.upgrade(connection)
        if _on(connection, db):
            raise RuntimeError("injected: a legacy step failed after its DDL")

    tampered = [*MIGRATIONS[:-1], Migration(last.version, last.name, run_then_fail)]
    monkeypatch.setattr(migrations, "MIGRATIONS", tampered)
    yield RuntimeError


@contextmanager
def _failing_stamp(monkeypatch: pytest.MonkeyPatch, db: Path) -> Iterator[type[Exception]]:
    real = bridge.stamp_baseline

    def stamp_then_fail(connection: Connection, chain: Any) -> str:
        base = real(connection, chain)
        if _on(connection, db):
            raise RuntimeError("injected: the baseline stamp failed after writing")
        return base

    monkeypatch.setattr(bridge, "stamp_baseline", stamp_then_fail)
    yield RuntimeError


@contextmanager
def _failing_statement(monkeypatch: pytest.MonkeyPatch, starts: str) -> Iterator[type[Exception]]:
    real = SqliteMetadataStore.__init__

    def fail_on(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        if " ".join(statement.split()).startswith(starts):
            raise RuntimeError(f"injected: {starts} failed")

    def init(self: SqliteMetadataStore, *args: Any, **kwargs: Any) -> None:
        real(self, *args, **kwargs)
        if "visionset-upgrade-check-" not in str(args[0]):
            event.listen(self.engine, "before_cursor_execute", fail_on)

    monkeypatch.setattr(SqliteMetadataStore, "__init__", init)
    yield RuntimeError


@contextmanager
def _failing_schema_check(monkeypatch: pytest.MonkeyPatch, db: Path) -> Iterator[type[Exception]]:
    real = store_module._refuse_a_gap

    def gap(connection: Connection, path: Path, head: int) -> None:
        if path == db and _in_transaction(connection):
            raise WorkspaceSchemaMismatch(f"{path}: injected: table 'release' is missing")
        real(connection, path, head)

    monkeypatch.setattr(store_module, "_refuse_a_gap", gap)
    yield WorkspaceSchemaMismatch


FAULTS: dict[str, Callable[[pytest.MonkeyPatch, Path], AbstractContextManager[type[Exception]]]] = {
    "a legacy step": _failing_last_legacy_step,
    "the baseline stamp": _failing_stamp,
    "the alembic_version write": lambda patch, _db: _failing_statement(
        patch, "INSERT INTO alembic_version"
    ),
    "the format_version write": lambda patch, _db: _failing_statement(
        patch, "UPDATE _visionset_meta SET format_version"
    ),
    "the schema check in the transaction": _failing_schema_check,
}


def _assert_rolled_back_with_a_restorable_backup(
    root: Path, tmp_path: Path, markers: object, dump: list[str]
) -> None:
    db = root / "visionset.db"
    assert _markers(db) == markers
    assert _dump(db) == dump
    (taken,) = _backups(root)
    backups = WorkspaceService.backups()
    report = backups.verify(taken)
    assert report.ok, report
    restored = tmp_path / "restored"
    summary = backups.restore(taken, restored)
    assert summary.migrates_on_open
    assert _markers(restored / "visionset.db") == markers
    assert _dump(restored / "visionset.db") == dump


def _assert_a_retry_upgrades_once_and_then_repeats_nothing(root: Path, backups_before: int) -> None:
    db = root / "visionset.db"
    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert _markers(db) == ([(HEAD,)], [(1, HEAD_FORMAT)])
    assert len(_backups(root)) == backups_before + 1
    upgraded = _dump(db)
    WorkspaceService.open(root).close()
    assert len(_backups(root)) == backups_before + 1
    assert _dump(db) == upgraded


@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("fixture", RELEASED)
def test_a_failed_upgrade_leaves_the_data_and_both_markers_and_a_backup_that_restores(
    fixture: ReleasedWorkspace, fault: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, fixture)
    db = root / "visionset.db"
    markers, dump = _markers(db), _dump(db)
    assert markers == (None, [(1, fixture.format_version)])

    with FAULTS[fault](monkeypatch, db) as raised, pytest.raises(raised, match="injected"):
        WorkspaceService.open(root)
    monkeypatch.undo()

    _assert_rolled_back_with_a_restorable_backup(root, tmp_path, markers, dump)
    _assert_a_retry_upgrades_once_and_then_repeats_nothing(root, backups_before=1)


@pytest.mark.parametrize("fixture", RELEASED)
def test_a_failed_backup_writes_nothing_and_migrates_nothing(
    fixture: ReleasedWorkspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, fixture)
    db = root / "visionset.db"
    before, markers = db.read_bytes(), _markers(db)

    def full(*_: object, **__: object) -> None:
        raise WorkspaceDiskFull("injected: the backup's disk is full")

    monkeypatch.setattr(SqliteDatabaseArchive, "snapshot", full)
    with pytest.raises(WorkspaceDiskFull, match="injected"):
        WorkspaceService.open(root)
    monkeypatch.undo()

    assert db.read_bytes() == before
    assert _markers(db) == markers
    assert _journal_mode(db) == "delete"
    assert [path.name for path in _backups(root) if not path.name.startswith(".")] == []
    _assert_a_retry_upgrades_once_and_then_repeats_nothing(root, backups_before=0)


def test_a_failure_inside_a_table_rebuild_rolls_the_rebuild_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Migration 26 rebuilds two tables, and only a file at 24 or 25 still needs it.

    No release was stamped there, so the workspace is built at 25 as the chain's own tests
    build it, holding a frame occurrence the rebuild has to carry.
    """
    root = _fresh(tmp_path)
    db = root / "visionset.db"
    store = _at_generation_twenty_five(db)
    clip, asset = uuid4(), uuid4()
    with store.engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO project (id, workspace_id, name) SELECT 'p', id, 'clips' FROM workspace"
        )
        _insert_source(connection, clip.hex, "image_sequence", "image-sequence-import:x")
        _insert_asset(connection, asset.hex, clip.hex, "/seq/a.png", None)
        frame = png(7)
        connection.execute(text("UPDATE asset SET content_hash = :h"), {"h": sha256(frame)})
    blob = root / "blobs" / sha256(frame)[:2] / sha256(frame)[2:4] / sha256(frame)
    blob.parent.mkdir(parents=True)
    blob.write_bytes(frame)
    with store.unit_of_work() as uow:
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=0, timestamp=0.5, asset_id=asset)
        )
    store.close()
    markers, dump = _markers(db), _dump(db)
    assert markers == (None, [(1, 25)])
    assert any('INSERT INTO "frame_occurrence"' in line for line in dump)
    real = migrations._restore

    def restore_then_fail(connection: Connection, name: str) -> None:
        real(connection, name)
        if name == "track_observation" and _on(connection, db):
            raise RuntimeError("injected: the rebuild failed after its drops and copies")

    monkeypatch.setattr(migrations, "_restore", restore_then_fail)
    with pytest.raises(RuntimeError, match="injected"):
        WorkspaceService.open(root)
    monkeypatch.undo()

    _assert_rolled_back_with_a_restorable_backup(root, tmp_path, markers, dump)
    _assert_a_retry_upgrades_once_and_then_repeats_nothing(root, backups_before=1)


# --- the writer exclusion -----------------------------------------------------------

_HOLDER = """
import sqlite3, sys
connection = sqlite3.connect(sys.argv[1])
connection.execute("PRAGMA journal_mode = WAL")
connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
print("open", flush=True)
sys.stdin.readline()
"""

_WORKSPACE_HOLDER = """
import sys
from visionset.kernel.services import WorkspaceService
workspace = WorkspaceService.open(sys.argv[1])
# An idle server whose pooled connections are gone still has the workspace open.
workspace.metadata_store.engine.dispose()
print("open", flush=True)
sys.stdin.readline()
workspace.close()
"""


@contextmanager
def _held_by_another_process(script: str, target: Path) -> Iterator[None]:
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(target)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        assert process.stdout.readline().strip() == "open"
        yield
    finally:
        assert process.stdin is not None
        process.stdin.write("\n")
        process.stdin.flush()
        process.wait(timeout=30)


@pytest.mark.parametrize("fixture", RELEASED)
def test_an_upgrade_is_refused_busy_while_another_process_has_the_workspace_open(
    fixture: ReleasedWorkspace, tmp_path: Path
) -> None:
    """The other process is any build: a plain connection, as an older server holds one."""
    root = _released(tmp_path, fixture)
    db = root / "visionset.db"
    with _held_by_another_process(_HOLDER, db):
        markers, dump = _markers(db), _dump(db)
        with pytest.raises(WorkspaceBusy, match="open in another process"):
            WorkspaceService.open(root, metadata_store_factory=QUICK)
        assert _markers(db) == markers
        assert _dump(db) == dump
        assert _backups(root) == []
    _assert_a_retry_upgrades_once_and_then_repeats_nothing(root, backups_before=0)


def test_an_upgrade_is_refused_busy_beside_a_second_handle_in_this_process(tmp_path: Path) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    handle = sqlite3.connect(db)
    handle.execute("PRAGMA journal_mode = WAL")
    handle.execute("SELECT count(*) FROM sqlite_master").fetchone()
    try:
        markers = _markers(db)
        with pytest.raises(WorkspaceBusy):
            WorkspaceService.open(root, metadata_store_factory=QUICK)
        assert _markers(db) == markers
        assert _backups(root) == []
    finally:
        handle.close()


def test_an_open_at_the_head_registers_its_presence_for_an_upgrader(tmp_path: Path) -> None:
    root = _fresh(tmp_path)
    db = root / "visionset.db"
    with _held_by_another_process(_WORKSPACE_HOLDER, root):
        upgrader = QUICK(db)
        try:
            with (
                pytest.raises(WorkspaceBusy, match="open in another process"),
                upgrader.writer_exclusion(),
            ):
                pass
        finally:
            upgrader.close()
    upgrader = QUICK(db)
    try:
        with upgrader.writer_exclusion():
            pass
    finally:
        upgrader.close()


def test_of_two_racing_upgraders_one_upgrades_and_the_other_is_refused_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    markers = _markers(db)
    backing_up, second_done = threading.Event(), threading.Event()
    real_backup = workspace_module._back_up_before_migrating

    def backup(*args: Any) -> None:
        backing_up.set()
        assert second_done.wait(timeout=30)
        real_backup(*args)

    monkeypatch.setattr(workspace_module, "_back_up_before_migrating", backup)
    outcomes: dict[str, object] = {}

    def first() -> None:
        try:
            WorkspaceService.open(root, metadata_store_factory=QUICK).close()
            outcomes["first"] = "upgraded"
        except Exception as exc:
            outcomes["first"] = exc

    worker = threading.Thread(target=first)
    worker.start()
    assert backing_up.wait(timeout=30)
    try:
        with pytest.raises(WorkspaceBusy, match="in use by another VisionSet"):
            WorkspaceService.open(root, metadata_store_factory=QUICK)
        assert _markers(db) == markers
    finally:
        second_done.set()
        worker.join(timeout=60)
    assert outcomes == {"first": "upgraded"}
    assert _markers(db) == ([(HEAD,)], [(1, HEAD_FORMAT)])
    assert len(_backups(root)) == 1


def test_a_process_that_opens_the_workspace_during_the_backup_is_refused_before_any_ddl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The window between the exclusion and the transaction.

    An older build ignores the directory lock and switches the file to WAL as it opens it, so
    the transaction itself has to hold the file against every connection.
    """
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    markers, dump = _markers(db), _dump(db)
    real_backup = workspace_module._back_up_before_migrating
    held: list[sqlite3.Connection] = []

    def an_older_build_opens_it(*args: Any) -> None:
        real_backup(*args)
        connection = sqlite3.connect(db, check_same_thread=False)
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
        held.append(connection)

    monkeypatch.setattr(workspace_module, "_back_up_before_migrating", an_older_build_opens_it)
    try:
        with pytest.raises(WorkspaceBusy, match="open in another process"):
            WorkspaceService.open(root, metadata_store_factory=QUICK)
        assert _markers(db) == markers
        assert _dump(db) == dump
    finally:
        for connection in held:
            connection.close()
    assert len(_backups(root)) == 1


def test_an_upgrade_that_cannot_lock_the_directory_is_refused_not_writable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    markers, dump = _markers(db), _dump(db)
    monkeypatch.setattr(store_module, "hold_alone", _unopenable)
    with pytest.raises(WorkspaceNotWritable):
        WorkspaceService.open(root)
    assert (_markers(db), _dump(db)) == (markers, dump)
    assert _backups(root) == []


def test_markers_that_change_before_the_exclusion_refuse_the_upgrade_before_the_backup(
    tmp_path: Path,
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"

    def an_older_build_migrates_first() -> SqliteDatabaseArchive:
        _edit(db, "UPDATE _visionset_meta SET format_version = 38")
        return SqliteDatabaseArchive()

    with pytest.raises(WorkspaceBusy, match="changed while it was being opened"):
        WorkspaceService.open(root, database_archive_factory=an_older_build_migrates_first)
    assert _markers(db) == (None, [(1, 38)])
    assert not (root / BACKUPS_DIRNAME).exists()


def test_markers_that_change_after_classification_refuse_the_upgrade_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    real_backup = workspace_module._back_up_before_migrating

    def an_older_build_migrates_first(*args: Any) -> None:
        real_backup(*args)
        connection = sqlite3.connect(db)
        with connection:
            connection.execute("UPDATE _visionset_meta SET format_version = 38")
        connection.close()

    monkeypatch.setattr(
        workspace_module, "_back_up_before_migrating", an_older_build_migrates_first
    )
    with pytest.raises(WorkspaceBusy, match="changed while it was being opened"):
        WorkspaceService.open(root)
    assert _markers(db) == (None, [(1, 38)])


def _after_the_journal_mode(
    monkeypatch: pytest.MonkeyPatch, db: Path, then: Callable[[], None]
) -> None:
    real_wal = SqliteMetadataStore._set_wal

    def wal(self: SqliteMetadataStore) -> None:
        real_wal(self)
        if self.engine.url.database == str(db):
            monkeypatch.setattr(SqliteMetadataStore, "_set_wal", real_wal)
            then()

    monkeypatch.setattr(SqliteMetadataStore, "_set_wal", wal)


def test_markers_changed_before_the_write_lock_refuse_the_upgrade_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"

    def an_older_build_stamps_it() -> None:
        connection = sqlite3.connect(db)
        with connection:
            connection.execute("UPDATE _visionset_meta SET format_version = 38")
        connection.close()

    _after_the_journal_mode(monkeypatch, db, an_older_build_stamps_it)
    with pytest.raises(WorkspaceBusy, match="changed while it was being opened"):
        WorkspaceService.open(root)
    assert _markers(db) == (None, [(1, 38)])


def test_markers_at_the_head_under_the_write_lock_commit_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _released(tmp_path, FIXTURES["v0.2.0"])
    db = root / "visionset.db"
    upgraded: list[list[str]] = []

    def another_opener_upgrades_it() -> None:
        other = SqliteMetadataStore(db)
        other.initialize()
        other.close()
        upgraded.append(_dump(db))

    _after_the_journal_mode(monkeypatch, db, another_opener_upgrades_it)
    with WorkspaceService.open(root) as workspace:
        assert workspace.format_version == HEAD_FORMAT
    assert _dump(db) == upgraded[0]


@pytest.mark.parametrize("call", ["initialize", "check_upgrade"])
def test_a_store_at_the_head_with_a_gap_is_refused_before_the_journal_mode(
    tmp_path: Path, call: str
) -> None:
    db = _fresh(tmp_path) / "visionset.db"
    _at_head_missing_a_column(db)
    before = db.read_bytes()
    store = SqliteMetadataStore(db)
    try:
        with pytest.raises(WorkspaceSchemaMismatch, match="display_name"):
            getattr(store, call)()
    finally:
        store.close()
    assert db.read_bytes() == before
    assert _journal_mode(db) == "delete"


# --- init ---------------------------------------------------------------------------


def test_a_new_workspace_holds_both_markers_and_the_schema_a_bridged_one_gets(
    tmp_path: Path,
) -> None:
    created = _fresh(tmp_path) / "visionset.db"
    bridged = _released(tmp_path, FIXTURES["v0.2.0"])
    WorkspaceService.open(bridged).close()

    assert _markers(created) == ([(HEAD,)], [(1, HEAD_FORMAT)])
    assert _markers(bridged / "visionset.db") == ([(HEAD,)], [(1, HEAD_FORMAT)])

    def catalog(db: Path) -> Any:
        connection = sqlite3.connect(db)
        try:
            return bridge._catalog(connection)
        finally:
            connection.close()

    assert bridge._first_difference(catalog(created), catalog(bridged / "visionset.db")) is None


def _workspace_names(db: Path) -> list[str]:
    connection = sqlite3.connect(db)
    try:
        return [name for (name,) in connection.execute("SELECT name FROM workspace")]
    finally:
        connection.close()


def test_an_init_that_loses_the_race_before_classifying_removes_nothing(
    tmp_path: Path,
) -> None:
    """The winner commits, row and all, after the loser's guard and before its classification."""
    root = tmp_path / "ws"
    db = root / "visionset.db"
    winner: list[list[str]] = []

    def the_other_init_wins_first(path: Path) -> SqliteMetadataStore:
        WorkspaceService.init(root, name="winner").close()
        winner.append(_dump(db))
        return SqliteMetadataStore(path)

    with pytest.raises(WorkspaceAlreadyExists):
        WorkspaceService.init(root, name="loser", metadata_store_factory=the_other_init_wins_first)

    assert _workspace_names(db) == ["winner"]
    assert _dump(db) == winner[0]
    assert sorted(path.name for path in root.iterdir()) == ["blobs", "visionset.db"]
    with WorkspaceService.open(root) as workspace:
        assert workspace.workspace.name == "winner"


def test_an_init_that_loses_the_race_before_its_write_lock_removes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The winner commits, row and all, after the loser classified the file table-less."""
    root = tmp_path / "ws"
    db = root / "visionset.db"
    winner: list[list[str]] = []

    def the_other_init_wins_first() -> None:
        other = SqliteMetadataStore(db)
        try:
            other.initialize()
            with other.unit_of_work() as uow:
                uow.workspaces.add(Workspace(name="winner", root_dir=str(root)))
        finally:
            other.close()
        winner.append(_dump(db))

    _after_the_journal_mode(monkeypatch, db, the_other_init_wins_first)
    with pytest.raises(WorkspaceAlreadyExists, match="nothing was removed"):
        WorkspaceService.init(root, name="loser")

    assert _workspace_names(db) == ["winner"]
    assert _dump(db) == winner[0]
    assert sorted(path.name for path in root.iterdir()) == ["visionset.db"]
    with WorkspaceService.open(root) as workspace:
        assert workspace.workspace.name == "winner"


@pytest.mark.parametrize("created", [True, False], ids=["a directory it made", "an empty one"])
def test_an_init_that_fails_after_creating_the_schema_removes_what_it_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, created: bool
) -> None:
    root = tmp_path / "ws"
    if not created:
        root.mkdir()
    real = store_module.upgrade

    def create_then_fail(connection: Connection, chain: Any) -> str | None:
        real(connection, chain)
        raise RuntimeError("injected: creating the schema failed")

    monkeypatch.setattr(store_module, "upgrade", create_then_fail)
    with pytest.raises(RuntimeError, match="injected"):
        WorkspaceService.init(root)

    assert root.exists() is not created
    if not created:
        assert list(root.iterdir()) == []


def _failing_journal_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    real_wal = SqliteMetadataStore._set_wal

    def switch_then_fail(self: SqliteMetadataStore) -> None:
        real_wal(self)
        raise RuntimeError("injected: after the journal mode")

    monkeypatch.setattr(SqliteMetadataStore, "_set_wal", switch_then_fail)


def _failing_write_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    real_init = SqliteMetadataStore.__init__

    def refuse_begin_immediate(_connection: Any, _cursor: Any, statement: str, *_: Any) -> None:
        if statement.startswith("BEGIN IMMEDIATE"):
            raise RuntimeError("injected: at BEGIN IMMEDIATE")

    def init(self: SqliteMetadataStore, *args: Any, **kwargs: Any) -> None:
        real_init(self, *args, **kwargs)
        event.listen(self.engine, "before_cursor_execute", refuse_begin_immediate)

    monkeypatch.setattr(SqliteMetadataStore, "__init__", init)


FAULTS_BEFORE_THE_SCHEMA = {
    "the journal mode": _failing_journal_mode,
    "the write lock": _failing_write_lock,
}


@pytest.mark.parametrize("fault", FAULTS_BEFORE_THE_SCHEMA)
@pytest.mark.parametrize("created", [True, False], ids=["a directory it made", "an empty one"])
def test_an_init_that_fails_before_creating_the_schema_removes_the_file_it_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, created: bool, fault: str
) -> None:
    root = tmp_path / "ws"
    if not created:
        root.mkdir(mode=0o750)
        before = root.stat()
    FAULTS_BEFORE_THE_SCHEMA[fault](monkeypatch)
    with pytest.raises(RuntimeError, match="injected"):
        WorkspaceService.init(root)

    assert root.exists() is not created
    if not created:
        assert list(root.iterdir()) == []
        after = root.stat()
        assert (after.st_ino, after.st_mode) == (before.st_ino, before.st_mode)


def test_an_init_that_fails_after_committing_the_schema_removes_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    root.mkdir()

    def fail(self: SqliteMetadataStore) -> None:
        raise RuntimeError("injected: after the commit")

    monkeypatch.setattr(SqliteMetadataStore, "_hold_presence", fail)
    with pytest.raises(RuntimeError, match="injected"):
        WorkspaceService.init(root)
    assert list(root.iterdir()) == []


def test_init_is_refused_busy_while_another_visionset_holds_the_directory(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    with hold_alone(root), pytest.raises(WorkspaceBusy, match="in use by another VisionSet"):
        WorkspaceService.init(root)
    assert list(root.iterdir()) == []


def _unopenable(directory: Path) -> Any:
    raise PermissionError(errno.EACCES, "Permission denied", str(directory))


def test_init_refuses_a_directory_it_cannot_lock_as_not_writable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    monkeypatch.setattr(workspace_module, "hold_alone", _unopenable)
    with pytest.raises(WorkspaceNotWritable):
        WorkspaceService.init(root)
    assert not root.exists()


def test_init_leaves_a_table_less_file_it_did_not_create(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    root.mkdir()
    db = root / "visionset.db"
    db.write_bytes(b"")
    with pytest.raises(WorkspaceAlreadyExists):
        WorkspaceService.init(root)
    assert sorted(path.name for path in root.iterdir()) == ["visionset.db"]
    assert db.read_bytes() == b""


@pytest.mark.parametrize("fault", FAULTS_BEFORE_THE_SCHEMA)
def test_a_failed_creation_leaves_a_table_less_file_it_did_not_create(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    """The guard ``init`` passed is not the store's: the file appeared between them."""
    db = tmp_path / "visionset.db"
    db.write_bytes(b"")
    FAULTS_BEFORE_THE_SCHEMA[fault](monkeypatch)
    store = SqliteMetadataStore(db)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            store.initialize(creating=True)
    finally:
        store.close()
    assert db.is_file()


def test_a_failed_init_keeps_the_schema_another_creator_committed_after_its_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other creator waited out this one's write lock and won it once this one rolled back.

    It passed its own guard before this init made the file, so the file is not this init's to
    remove once it holds a schema, though this init made it.
    """
    root = tmp_path / "ws"
    db = root / "visionset.db"
    real_upgrade = store_module.upgrade
    real_remove = SqliteMetadataStore._remove_own
    winner: list[list[str]] = []

    def fail_once(connection: Connection, chain: Any) -> str | None:
        monkeypatch.setattr(store_module, "upgrade", real_upgrade)
        real_upgrade(connection, chain)
        raise RuntimeError("injected: creating the schema failed")

    def the_waiting_creator_wins_first(self: SqliteMetadataStore, **kwargs: Any) -> None:
        other = SqliteMetadataStore(db)
        try:
            other.initialize(creating=True)
            with other.unit_of_work() as uow:
                uow.workspaces.add(Workspace(name="winner", root_dir=str(root)))
        finally:
            other.close()
        winner.append(_dump(db))
        real_remove(self, **kwargs)

    monkeypatch.setattr(store_module, "upgrade", fail_once)
    monkeypatch.setattr(SqliteMetadataStore, "_remove_own", the_waiting_creator_wins_first)
    with pytest.raises(RuntimeError, match="injected"):
        WorkspaceService.init(root, name="loser")

    assert winner, "the failed init never reached its cleanup"
    assert _workspace_names(db) == ["winner"]
    assert _dump(db) == winner[0]
    with WorkspaceService.open(root) as workspace:
        assert workspace.workspace.name == "winner"


# --- what the archive reads ---------------------------------------------------------


def test_the_archive_and_the_store_agree_on_the_heads_format(tmp_path: Path) -> None:
    assert SqliteDatabaseArchive().latest_format_version == HEAD_FORMAT
    with WorkspaceService.open(_fresh(tmp_path)) as workspace:
        assert workspace.format_version == HEAD_FORMAT
