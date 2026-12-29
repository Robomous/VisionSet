"""Classifying a workspace database, and bridging a legacy one into the revision chain."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import cast
from uuid import uuid4

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, create_engine, event
from sqlalchemy.exc import OperationalError, SAWarning
from tests.fixtures.legacy_workspace import (
    POST_BASELINE_INDEXES,
    POST_BASELINE_TRIGGERS,
    legacy_at_l,
)
from tests.fixtures.released_workspaces import ReleasedWorkspace, released_workspaces

from visionset.kernel.adapters._legacy_tables import LEGACY
from visionset.kernel.adapters._tables import Base
from visionset.kernel.adapters.migrations import FORMAT_VERSION as L
from visionset.kernel.adapters.revision_runner import RevisionChain, packaged_chain, upgrade
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.adapters.workspace_bridge import (
    WorkspaceState,
    _require_statement_error,
    classify,
    recover_workspace,
    upgrade_workspace,
)
from visionset.kernel.errors import (
    VisionSetError,
    WorkspaceCorrupt,
    WorkspaceFormatTooNew,
    WorkspaceSchemaMismatch,
)

BASELINE, BASELINE_FORMAT = FORMATS[0]
HEAD, HEAD_FORMAT = FORMATS[-1]
#: The tables revisions after the baseline create, which no legacy generation holds.
POST_BASELINE = frozenset(
    table.name for table in Base.metadata.sorted_tables if table.name not in LEGACY.tables
)

_INDEXES_NO_REFLECTION_KEEPS = (
    "uq_job_live_pre_label",
    "uq_source_project_kind_path_fps_ranges_scale",
    "uq_annotation_asset_classification",
)


@contextmanager
def _connected(
    path: Path, *, begin: str = "BEGIN IMMEDIATE", foreign_keys: bool = True
) -> Iterator[Connection]:
    engine = create_engine(f"sqlite:///{path}")
    if foreign_keys:
        event.listen(
            engine, "connect", lambda driver, _: driver.execute("PRAGMA foreign_keys = ON")
        )
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql(begin)
            yield connection
            if connection.in_transaction():
                connection.rollback()
    finally:
        engine.dispose()


def _driver(connection: Connection) -> sqlite3.Connection:
    return cast(sqlite3.Connection, connection.connection.dbapi_connection)


def _edit(path: Path, script: str) -> Path:
    connection = sqlite3.connect(path)
    try:
        connection.executescript(script)
    finally:
        connection.close()
    return path


def _with_workspace_row(path: Path) -> Path:
    return _edit(path, f"INSERT INTO workspace (id, name) VALUES ('{uuid4().hex}', 'w');")


def _legacy_at_l(path: Path) -> Path:
    return _with_workspace_row(legacy_at_l(path))


def _managed(path: Path) -> Path:
    with _connected(path) as connection:
        upgrade(connection, packaged_chain())
        connection.commit()
    return _with_workspace_row(path)


def _released(tmp_path: Path, tag: str) -> Path:
    (fixture,) = [fixture for fixture in released_workspaces() if fixture.tag == tag]
    return fixture.materialize(tmp_path / tag) / "visionset.db"


def _files(path: Path) -> dict[str, bytes]:
    return {
        found.name: found.read_bytes()
        for found in sorted(path.parent.glob(f"{path.name}*"))
        if found.is_file()
    }


def _markers(path: Path) -> tuple[list[tuple[object, ...]] | None, list[tuple[object, ...]]]:
    connection = sqlite3.connect(path)
    try:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
        revisions = (
            connection.execute("SELECT version_num FROM alembic_version").fetchall()
            if "alembic_version" in tables
            else None
        )
        return revisions, connection.execute("SELECT * FROM _visionset_meta").fetchall()
    finally:
        connection.close()


def _schema(path: Path) -> dict[tuple[str, str], str | None]:
    connection = sqlite3.connect(path)
    try:
        return {
            (kind, name): None if sql is None else " ".join(sql.split())
            for kind, name, sql in connection.execute("SELECT type, name, sql FROM sqlite_master")
        }
    finally:
        connection.close()


def _counts(path: Path) -> dict[str, int]:
    connection = sqlite3.connect(path)
    try:
        names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        return {
            name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0] for name in names
        }
    finally:
        connection.close()


def _bridge(path: Path, chain: RevisionChain | None = None) -> str | None:
    with _connected(path) as connection:
        head = upgrade_workspace(connection, chain or packaged_chain())
        connection.commit()
    return head


def _assert_refused_unchanged(
    path: Path, refusal: type[VisionSetError], chain: RevisionChain | None = None
) -> VisionSetError:
    """Refused before any stamp is written, not merely rolled back afterwards."""
    before = _files(path)
    with _connected(path) as connection:
        markers = _markers_inside(connection)
        with pytest.raises(refusal) as raised:
            upgrade_workspace(connection, chain or packaged_chain())
        assert _markers_inside(connection) == markers
    assert _files(path) == before
    return raised.value


def _markers_inside(connection: Connection) -> list[object]:
    tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_master").scalars())
    return [
        connection.exec_driver_sql(f"SELECT * FROM {table}").all() if table in tables else None
        for table in ("alembic_version", "_visionset_meta")
    ]


def _chain_with_a_second_revision(tmp_path: Path) -> RevisionChain:
    directory = tmp_path / "chain"
    directory.mkdir()
    packaged = Path(str(packaged_chain().directory))
    for revision in packaged.glob("*.py"):
        if revision.name != "__init__.py":
            shutil.copyfile(revision, directory / revision.name)
    (directory / "b2_add_note.py").write_text(
        "from alembic import op\n\n"
        f'revision = "b2"\ndown_revision = "{HEAD}"\n\n\n'
        "def upgrade() -> None:\n    op.execute('CREATE TABLE note (id INTEGER PRIMARY KEY)')\n",
        encoding="utf-8",
    )
    return RevisionChain(directory, {**dict(FORMATS), "b2": HEAD_FORMAT + 1})


# --- classification ------------------------------------------------------------

_Build = Callable[[Path], Path]

_CASES: dict[str, tuple[_Build, str, WorkspaceState, type[VisionSetError] | None]] = {
    "zero-byte file": (lambda p: (p.touch(), p)[1], "a", WorkspaceState.EMPTY, WorkspaceCorrupt),
    "a table but no format marker": (
        lambda p: _edit(p, "CREATE TABLE other (x INTEGER);"),
        "b",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "a revision but no format marker": (
        lambda p: _edit(_managed(p), "DROP TABLE _visionset_meta;"),
        "b",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "two format rows": (
        lambda p: _edit(_legacy_at_l(p), "INSERT INTO _visionset_meta VALUES (2, 37);"),
        "c",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "no format row": (
        lambda p: _edit(_legacy_at_l(p), "DELETE FROM _visionset_meta;"),
        "c",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "a format row whose id is not 1": (
        lambda p: _edit(_legacy_at_l(p), "UPDATE _visionset_meta SET id = 2;"),
        "c",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "a format that is not an integer": (
        lambda p: _edit(_legacy_at_l(p), "UPDATE _visionset_meta SET format_version = 'forty';"),
        "c",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "no workspace row": (
        lambda p: _edit(_legacy_at_l(p), "DELETE FROM workspace;"),
        "c2",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "two workspace rows": (
        lambda p: _with_workspace_row(_legacy_at_l(p)),
        "c2",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "a legacy file stamped above the head": (
        lambda p: _edit(
            _legacy_at_l(p), f"UPDATE _visionset_meta SET format_version = {HEAD_FORMAT + 1};"
        ),
        "d",
        WorkspaceState.FUTURE,
        WorkspaceFormatTooNew,
    ),
    "an unknown revision above the head": (
        lambda p: _edit(
            _managed(p),
            "UPDATE alembic_version SET version_num = 'later';"
            f"UPDATE _visionset_meta SET format_version = {HEAD_FORMAT + 1};",
        ),
        "d",
        WorkspaceState.FUTURE,
        WorkspaceFormatTooNew,
    ),
    "a file stamped above the head without a workspace row": (
        lambda p: _edit(
            _legacy_at_l(p),
            f"DELETE FROM workspace;UPDATE _visionset_meta SET format_version = {HEAD_FORMAT + 1};",
        ),
        "c2",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "a legacy file at L": (_legacy_at_l, "e", WorkspaceState.LEGACY, None),
    "no revision, stamped above L": (
        lambda p: _edit(_legacy_at_l(p), f"UPDATE _visionset_meta SET format_version = {L + 1};"),
        "f",
        WorkspaceState.INCONSISTENT,
        WorkspaceSchemaMismatch,
    ),
    "an empty revision table": (
        lambda p: _edit(_managed(p), "DELETE FROM alembic_version;"),
        "g",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "an empty revision table on a legacy stamp": (
        lambda p: _edit(
            _managed(p),
            f"DELETE FROM alembic_version; UPDATE _visionset_meta SET format_version = {L};",
        ),
        "g",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "two revisions": (
        lambda p: _edit(_managed(p), "INSERT INTO alembic_version VALUES ('other');"),
        "g",
        WorkspaceState.INCONSISTENT,
        WorkspaceCorrupt,
    ),
    "an unknown revision at a known format": (
        lambda p: _edit(_managed(p), "UPDATE alembic_version SET version_num = 'branch';"),
        "h",
        WorkspaceState.INCONSISTENT,
        WorkspaceSchemaMismatch,
    ),
    "a known revision at another format": (
        lambda p: _edit(_managed(p), f"UPDATE _visionset_meta SET format_version = {L};"),
        "i",
        WorkspaceState.INCONSISTENT,
        WorkspaceSchemaMismatch,
    ),
    "a managed file at its head": (_managed, "j", WorkspaceState.MANAGED, None),
}


@pytest.mark.parametrize(("build", "rule", "state", "refusal"), _CASES.values(), ids=_CASES.keys())
def test_classification_reads_one_snapshot_and_writes_nothing(
    tmp_path: Path,
    build: _Build,
    rule: str,
    state: WorkspaceState,
    refusal: type[VisionSetError] | None,
) -> None:
    path = build(tmp_path / "visionset.db")
    before = _files(path)
    with _connected(path, begin="BEGIN") as connection:
        connection.exec_driver_sql("PRAGMA query_only = ON")
        changes = _driver(connection).total_changes
        found = classify(connection, packaged_chain())
        assert _driver(connection).total_changes == changes
    assert (found.rule, found.state) == (rule, state)
    assert (None if found.refusal is None else type(found.refusal)) is refusal
    assert _files(path) == before


@pytest.mark.parametrize(
    ("build", "refusal"),
    [(build, refusal) for build, _rule, _state, refusal in _CASES.values() if refusal],
    ids=[name for name, case in _CASES.items() if case[3]],
)
def test_a_refused_file_is_neither_bridged_nor_restamped(
    tmp_path: Path, build: _Build, refusal: type[VisionSetError]
) -> None:
    _assert_refused_unchanged(build(tmp_path / "visionset.db"), refusal)


def test_classification_needs_the_callers_transaction(tmp_path: Path) -> None:
    path = _legacy_at_l(tmp_path / "visionset.db")
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection, pytest.raises(RuntimeError, match="transaction"):
            classify(connection, packaged_chain())
    finally:
        engine.dispose()


# --- the bridge ----------------------------------------------------------------


def test_a_released_0_2_0_workspace_runs_only_its_missing_steps_then_is_stamped(
    tmp_path: Path,
) -> None:
    path = _released(tmp_path, "v0.2.0")
    counts = _counts(path)
    assert _markers(path) == (None, [(1, 37)])

    assert _bridge(path) == HEAD

    assert _markers(path) == ([(HEAD,)], [(1, HEAD_FORMAT)])
    after = _counts(path)
    assert {table: after[table] for table in counts} == counts
    assert set(after) - set(counts) == {
        "asset_embedding",
        "class_example_bank_entry",
        "alembic_version",
        *POST_BASELINE,
    }


@pytest.mark.parametrize(
    "fixture", [pytest.param(fixture, id=fixture.tag) for fixture in released_workspaces()]
)
def test_every_released_workspace_bridges_to_the_schema_a_fresh_file_gets(
    tmp_path: Path, fixture: ReleasedWorkspace
) -> None:
    path = fixture.materialize(tmp_path / "released") / "visionset.db"
    fresh = _managed(tmp_path / "fresh.db")
    _bridge(path)
    assert _schema(path) == _schema(fresh)
    with _connected(path, begin="BEGIN") as connection:
        found = classify(connection, packaged_chain())
    assert (found.state, found.at_head) == (WorkspaceState.MANAGED, True)


def test_a_file_at_the_end_of_the_legacy_chain_is_stamped_then_upgraded(tmp_path: Path) -> None:
    path = _legacy_at_l(tmp_path / "visionset.db")
    schema, counts = _schema(path), _counts(path)
    assert _bridge(path) == HEAD
    assert _markers(path) == ([(HEAD,)], [(1, HEAD_FORMAT)])
    added = {"alembic_version", *POST_BASELINE, *POST_BASELINE_INDEXES, *POST_BASELINE_TRIGGERS}
    columns = {
        ("table", "inference_provenance"): " minimum_confidence FLOAT,",
        ("table", "annotation_job_asset"): " pre_labeled_revision VARCHAR,",
    }
    bridged = {
        key: sql for key, sql in _schema(path).items() if not any(one in key[1] for one in added)
    }
    for table, column in columns.items():
        assert column in bridged[table]
        bridged[table] = bridged[table].replace(column, "")
    assert bridged == schema
    assert {table: n for table, n in _counts(path).items() if table not in added} == counts


def test_a_managed_file_at_its_head_is_not_written(tmp_path: Path) -> None:
    path = _managed(tmp_path / "visionset.db")
    before = _files(path)
    with _connected(path) as connection:
        changes = _driver(connection).total_changes
        assert upgrade_workspace(connection, packaged_chain()) == HEAD
        assert _driver(connection).total_changes == changes
        connection.commit()
    assert _files(path) == before


def test_a_managed_file_behind_its_head_runs_only_the_later_revisions(tmp_path: Path) -> None:
    path = _managed(tmp_path / "visionset.db")
    chain = _chain_with_a_second_revision(tmp_path)
    with _connected(path, begin="BEGIN") as connection:
        found = classify(connection, chain)
    assert (found.state, found.revision, found.at_head) == (WorkspaceState.MANAGED, HEAD, False)
    assert _bridge(path, chain) == "b2"
    assert _markers(path) == ([("b2",)], [(1, HEAD_FORMAT + 1)])
    assert ("table", "note") in _schema(path)


def test_a_legacy_file_is_bridged_and_upgraded_in_the_callers_one_transaction(
    tmp_path: Path,
) -> None:
    path = _released(tmp_path, "v0.2.0")
    chain = _chain_with_a_second_revision(tmp_path)
    before = _files(path)
    with _connected(path) as connection:
        assert upgrade_workspace(connection, chain) == "b2"
        assert _driver(connection).in_transaction
        connection.rollback()
    assert _files(path) == before
    assert _bridge(path, chain) == "b2"
    assert _markers(path) == ([("b2",)], [(1, HEAD_FORMAT + 1)])


def test_the_bridge_needs_the_callers_begin(tmp_path: Path) -> None:
    path = _legacy_at_l(tmp_path / "visionset.db")
    before = _files(path)
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.connect() as connection, pytest.raises(RuntimeError, match="BEGIN"):
            upgrade_workspace(connection, packaged_chain())
    finally:
        engine.dispose()
    assert _files(path) == before


def test_the_bridge_refuses_a_begin_sqlalchemy_reports_but_sqlite_never_issued(
    tmp_path: Path,
) -> None:
    path = _released(tmp_path, "v0.2.0")
    before = _files(path)
    with _connected(path, begin="SELECT 1") as connection:
        assert connection.in_transaction() and not _driver(connection).in_transaction
        with pytest.raises(RuntimeError, match="begin a transaction on the connection first"):
            upgrade_workspace(connection, packaged_chain())
    assert _files(path) == before


def test_the_bridge_refuses_a_connection_without_foreign_keys(tmp_path: Path) -> None:
    path = _released(tmp_path, "v0.1.0")
    before = _files(path)
    with _connected(path, foreign_keys=False) as connection:
        with pytest.raises(RuntimeError, match="foreign_keys"):
            upgrade_workspace(connection, packaged_chain())
        assert _driver(connection).total_changes == 0
    assert _files(path) == before
    assert _markers(path) == (None, [(1, 31)])


def test_a_legacy_step_that_deletes_an_annotation_cascades_to_its_observation(
    tmp_path: Path,
) -> None:
    path = _released(tmp_path, "v0.1.0")
    connection = sqlite3.connect(path)
    try:
        (annotation,) = connection.execute("SELECT id FROM annotation LIMIT 1").fetchone()
        connection.execute(
            "INSERT INTO track_observation VALUES ('o1', 't1', 'f1', ?)", (annotation,)
        )
        connection.execute(
            "UPDATE annotation SET geometry = ? WHERE id = ?",
            ('{"type": "bbox", "x": NaN, "y": 0, "w": 1, "h": 1}', annotation),
        )
        connection.commit()
    finally:
        connection.close()

    _bridge(path)

    connection = sqlite3.connect(path)
    try:
        assert connection.execute(
            "SELECT count(*) FROM annotation WHERE id = ?", (annotation,)
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM track_observation").fetchone() == (0,)
    finally:
        connection.close()


def _rewritten(table: str, old: str, new: str) -> str:
    return (
        "PRAGMA writable_schema = ON;"
        f"UPDATE sqlite_master SET sql = replace(sql, '{old}', '{new}') WHERE name = '{table}';"
    )


_MISMATCHES = {
    "an extra column": ("ALTER TABLE project ADD COLUMN colour VARCHAR;", "'colour'"),
    "a missing column": ("ALTER TABLE annotation DROP COLUMN derivation;", "'derivation'"),
    "an extra table": ("CREATE TABLE scratch (id INTEGER);", "'scratch'"),
    "a missing table": ("DROP TABLE class_example_bank_entry;", "'class_example_bank_entry'"),
    "an extra index": ("CREATE INDEX ix_extra ON project (name);", "'ix_extra'"),
    "a partial index without its predicate": (
        "DROP INDEX uq_annotation_asset_classification;"
        "CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation "
        "(asset_id, label_class);",
        "'uq_annotation_asset_classification'",
    ),
    "a partial index with another predicate": (
        "DROP INDEX uq_annotation_asset_classification;"
        "CREATE UNIQUE INDEX uq_annotation_asset_classification ON annotation "
        "(asset_id, label_class) WHERE json_extract(geometry, '$.type') = 'tag';",
        "'uq_annotation_asset_classification'",
    ),
    "a column of another type": (
        "ALTER TABLE project DROP COLUMN created_at;"
        "ALTER TABLE project ADD COLUMN created_at INTEGER;",
        "'created_at'",
    ),
    "an extra trigger": (
        "CREATE TRIGGER wipe AFTER INSERT ON project BEGIN DELETE FROM project; END;",
        "trigger 'wipe' is not part of it",
    ),
    "an extra view": ("CREATE VIEW extra_view AS SELECT 1;", "view 'extra_view' is not part of it"),
    "a column given a CHECK and a COLLATE": (
        _rewritten(
            "project",
            "name VARCHAR NOT NULL",
            "name VARCHAR COLLATE NOCASE NOT NULL CHECK (length(name) < 0)",
        ),
        "the definition of table 'project' differs",
    ),
    "a foreign key without its cascade": (
        _rewritten(
            "project",
            "REFERENCES workspace (id) ON DELETE CASCADE",
            "REFERENCES workspace (id)",
        ),
        "the foreign keys of table 'project' differs",
    ),
    "two columns swapped": (
        _rewritten(
            "project",
            "description VARCHAR, \n\tcreated_at VARCHAR,",
            "created_at VARCHAR, \n\tdescription VARCHAR,",
        ),
        "the column order of table 'project' differs",
    ),
    "a key index with another collation": (
        _rewritten("project", "PRIMARY KEY (id)", "PRIMARY KEY (id COLLATE NOCASE)"),
        "index 'sqlite_autoindex_project_1' of table 'project' differs",
    ),
    "a key index in another direction": (
        _rewritten("project", "PRIMARY KEY (id)", "PRIMARY KEY (id DESC)"),
        "index 'sqlite_autoindex_project_1' of table 'project' differs",
    ),
    "a table whose name holds a quote": (
        """CREATE TABLE "a'b" (id INTEGER); CREATE INDEX "i'x" ON "a'b" (id);""",
        """table "a'b" is not part of it""",
    ),
    "a table whose name holds a double quote": (
        'CREATE TABLE "a""b" (id INTEGER);',
        """table 'a"b' is not part of it""",
    ),
}


@pytest.mark.parametrize(("script", "named"), _MISMATCHES.values(), ids=_MISMATCHES.keys())
def test_a_schema_other_than_the_frozen_one_is_refused_before_the_stamp(
    tmp_path: Path, script: str, named: str
) -> None:
    path = _edit(_legacy_at_l(tmp_path / "visionset.db"), script)
    refusal = _assert_refused_unchanged(path, WorkspaceSchemaMismatch)
    assert named in str(refusal)
    assert _markers(path) == (None, [(1, L)])


def test_every_difference_is_listed_once_and_the_refusal_names_the_first(tmp_path: Path) -> None:
    path = _edit(
        _legacy_at_l(tmp_path / "visionset.db"),
        "CREATE TABLE scratch (id INTEGER); CREATE INDEX ix_scratch ON scratch (id);"
        "DROP TABLE token; ALTER TABLE project ADD COLUMN colour VARCHAR;"
        "CREATE VIEW extra_view AS SELECT 1;",
    )
    with _connected(path) as connection:
        differences = recover_workspace(connection, packaged_chain()).differences
    assert differences == (
        "table 'project' has column 'colour', which it does not declare",
        "table 'scratch' is not part of it",
        "table 'token' is missing",
        "the definition of table 'project' differs",
        "view 'extra_view' is not part of it",
    )
    assert f": {differences[0]}." in str(_assert_refused_unchanged(path, WorkspaceSchemaMismatch))


def test_a_released_workspace_with_an_extra_table_is_refused_after_its_steps_roll_back(
    tmp_path: Path,
) -> None:
    path = _edit(_released(tmp_path, "v0.2.0"), "CREATE TABLE scratch (id INTEGER);")
    refusal = _assert_refused_unchanged(path, WorkspaceSchemaMismatch)
    assert "'scratch'" in str(refusal) and "format_version 37" in str(refusal)
    assert _markers(path) == (None, [(1, 37)])


@pytest.mark.parametrize("table", ["job", "source"])
def test_a_table_rebuilt_from_reflection_loses_its_expression_index_and_is_refused(
    tmp_path: Path, table: str
) -> None:
    path = _legacy_at_l(tmp_path / "visionset.db")
    engine = create_engine(f"sqlite:///{path}")
    try:
        with engine.begin() as connection, pytest.warns(SAWarning, match="expression-based"):
            operations = Operations(MigrationContext.configure(connection))
            with operations.batch_alter_table(table, recreate="always"):
                pass
    finally:
        engine.dispose()
    lost = {name for _kind, name in _schema(path)} ^ {
        name for _kind, name in _schema(_legacy_at_l(tmp_path / "intact.db"))
    }
    assert lost and lost <= set(_INDEXES_NO_REFLECTION_KEEPS)

    refusal = _assert_refused_unchanged(path, WorkspaceSchemaMismatch)
    assert f"table {table!r} is missing index" in str(refusal)


def test_the_legacy_chains_own_rebuild_keeps_every_expression_and_partial_index(
    tmp_path: Path,
) -> None:
    """0.0.1b4 is at 20, so migration 26 rebuilds two tables on the way to the stamp."""
    path = _released(tmp_path, "v0.0.1-beta.4")
    _bridge(path)
    bridged, fresh = _schema(path), _schema(_managed(tmp_path / "fresh.db"))
    for name in _INDEXES_NO_REFLECTION_KEEPS:
        assert bridged[("index", name)] == fresh[("index", name)]
    assert {key for key in bridged if key[0] == "index"} == {
        key for key in fresh if key[0] == "index"
    }


@pytest.mark.parametrize(("name", "passes"), [("SQLITE_ERROR", True), ("SQLITE_FULL", False)])
def test_only_a_refused_statement_counts_as_a_repair_that_cannot_be_made(
    name: str, passes: bool
) -> None:
    cause = sqlite3.OperationalError("said")
    cause.sqlite_errorname = name
    with nullcontext() if passes else pytest.raises(OperationalError):
        _require_statement_error(OperationalError("", {}, cause))
