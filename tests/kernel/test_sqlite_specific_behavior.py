"""What the SQLite adapters lean on SQLite for, pinned on real files.

Each rule here is enforced by SQLite itself rather than by a service: filtered and
expression unique indexes, ``COLLATE NOCASE``, JSON functions, the integrity
pragmas, and the online backup. A second engine has to reproduce every one of
them; ``docs/content/architecture/backend/sqlite-boundary.md`` lists what is open.
Rows go in through the tables directly, with foreign keys off, so only the rule
under test can refuse them.
"""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, Table, create_engine, insert, select
from sqlalchemy.exc import IntegrityError

from visionset.kernel.adapters import SqliteDatabaseArchive, SqliteMetadataStore
from visionset.kernel.adapters import _tables as t
from visionset.kernel.adapters.sqlite_metadata_store import _is_one_of
from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    PRE_LABEL_JOB_TYPE,
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    GeometryType,
    OrphanGuard,
)

NOW = "2026-01-01T00:00:00+00:00"


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "visionset.db"
    store = SqliteMetadataStore(path)
    store.initialize()
    store.close()
    return path


@pytest.fixture
def engine(db_path: Path) -> Iterator[Engine]:
    found = create_engine(f"sqlite:///{db_path}")
    yield found
    found.dispose()


def _put(engine: Engine, table: Any, **values: Any) -> None:
    row: dict[str, Any] = {"id": uuid4()}
    row.update(values)
    with engine.begin() as connection:
        connection.execute(insert(table), row)


def _refused(engine: Engine, table: Any, **values: Any) -> None:
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _put(engine, table, **values)


def _annotation(engine: Engine, asset: UUID, label: str, geometry: dict[str, Any], **extra: Any):
    _put(
        engine,
        t.AnnotationRow.__table__,
        asset_id=asset,
        label_class=label,
        schema_version=1,
        geometry=geometry,
        provenance="human",
        **extra,
    )


TAG = {"type": "classification_tag"}
BOX = {"type": "bbox", "x": 0, "y": 0, "w": 1, "h": 1}


# --- duplicate rejection ------------------------------------------------------


def test_a_classification_tag_is_unique_per_asset_and_class(engine: Engine) -> None:
    asset = uuid4()
    _annotation(engine, asset, "car", TAG)
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _annotation(engine, asset, "car", TAG)


def test_the_tag_index_leaves_out_what_its_predicate_excludes(engine: Engine) -> None:
    asset = uuid4()
    _annotation(engine, asset, "car", TAG)
    _annotation(engine, asset, "car", BOX)
    _annotation(engine, asset, "car", BOX)
    _annotation(engine, asset, "truck", TAG)
    _annotation(engine, uuid4(), "car", TAG)


def test_a_live_pre_label_run_is_unique_per_annotation_job(engine: Engine) -> None:
    job = str(uuid4())
    table = t.JobRow.__table__
    payload = {ANNOTATION_JOB_KEY: job}
    _put(engine, table, type=PRE_LABEL_JOB_TYPE, state="queued", created_at=NOW, payload=payload)
    _refused(
        engine, table, type=PRE_LABEL_JOB_TYPE, state="queued", created_at=NOW, payload=payload
    )
    _refused(
        engine, table, type=PRE_LABEL_JOB_TYPE, state="running", created_at=NOW, payload=payload
    )


def test_the_pre_label_index_leaves_out_finished_runs_other_types_and_other_jobs(
    engine: Engine,
) -> None:
    job = str(uuid4())
    table = t.JobRow.__table__
    payload = {ANNOTATION_JOB_KEY: job}
    for state in ("completed", "completed", "failed", "cancelled"):
        _put(engine, table, type=PRE_LABEL_JOB_TYPE, state=state, created_at=NOW, payload=payload)
    _put(engine, table, type=PRE_LABEL_JOB_TYPE, state="queued", created_at=NOW, payload=payload)
    _put(engine, table, type="other.type", state="queued", created_at=NOW, payload=payload)
    _put(engine, table, type="other.type", state="queued", created_at=NOW, payload=payload)
    _put(
        engine,
        table,
        type=PRE_LABEL_JOB_TYPE,
        state="queued",
        created_at=NOW,
        payload={ANNOTATION_JOB_KEY: str(uuid4())},
    )


def test_a_finished_pre_label_run_frees_the_slot(engine: Engine) -> None:
    job = str(uuid4())
    table = t.JobRow.__table__
    payload = {ANNOTATION_JOB_KEY: job}
    first = uuid4()
    _put(
        engine,
        table,
        id=first,
        type=PRE_LABEL_JOB_TYPE,
        state="running",
        created_at=NOW,
        payload=payload,
    )
    with engine.begin() as connection:
        connection.execute(table.update().where(table.c.id == first).values(state="completed"))
    _put(engine, table, type=PRE_LABEL_JOB_TYPE, state="queued", created_at=NOW, payload=payload)


def _source(engine: Engine, project: UUID, path: str = "/images", **overrides: Any) -> None:
    values: dict[str, Any] = {
        "project_id": project,
        "kind": "image_directory",
        "path": path,
        "registered_at": NOW,
        "capture_params": {},
        "video": None,
    }
    values.update(overrides)
    _put(engine, t.SourceRow.__table__, **values)


def test_an_origin_with_no_video_collides_with_itself(engine: Engine) -> None:
    project = uuid4()
    _source(engine, project)
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _source(engine, project)


def test_every_term_of_the_origin_separates_two_sources(engine: Engine) -> None:
    project = uuid4()
    clip = {"extraction_fps": 1.0, "ranges": [[0, 5]], "scale_percent": 50}
    _source(engine, project, kind="video", video=clip)
    for change in (
        {"extraction_fps": 2.0},
        {"ranges": [[0, 6]]},
        {"scale_percent": 25},
    ):
        _source(engine, project, kind="video", video={**clip, **change})
    _source(engine, project, kind="video", path="/other", video=clip)
    _source(engine, uuid4(), kind="video", video=clip)
    _source(engine, project, kind="point_cloud_directory", video=clip)
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _source(engine, project, kind="video", video=clip)


def test_a_missing_key_and_an_explicit_absence_are_the_same_origin(engine: Engine) -> None:
    project = uuid4()
    _source(engine, project, kind="video", video={"extraction_fps": 1.0})
    with pytest.raises(IntegrityError, match="UNIQUE"):
        _source(engine, project, kind="video", video={"extraction_fps": 1.0, "ranges": None})


@pytest.mark.parametrize(
    ("table", "scope", "name", "extra"),
    [
        (t.ProjectRow.__table__, "workspace_id", "name", {}),
        (
            t.TokenRow.__table__,
            "workspace_id",
            "name",
            {"secret_hash": "h", "created_at": NOW},
        ),
    ],
)
def test_names_collide_case_insensitively_within_ascii_only(
    engine: Engine, table: Table, scope: str, name: str, extra: dict[str, Any]
) -> None:
    owner = uuid4()
    _put(engine, table, **{scope: owner, name: "Road Signs"}, **extra)
    _refused(engine, table, **{scope: owner, name: "road signs"}, **extra)
    _put(engine, table, **{scope: uuid4(), name: "road signs"}, **extra)
    _put(engine, table, **{scope: owner, name: "Éclair"}, **extra)
    _put(engine, table, **{scope: owner, name: "éclair"}, **extra)


def test_connection_names_collide_case_insensitively(engine: Engine) -> None:
    fields: dict[str, Any] = {
        "connection_type": "x",
        "model_id": "m",
        "model_revision": "r",
        "setup_state": "ready",
        "created_at": NOW,
        "updated_at": NOW,
    }
    table = t.InferenceConnectionRow.__table__
    _put(engine, table, name="Local", **fields)
    _refused(engine, table, name="LOCAL", **fields)


def test_an_asset_hash_is_unique_per_project(engine: Engine) -> None:
    table = t.AssetRow.__table__
    required = [
        c.name
        for c in table.columns
        if not c.nullable and c.default is None and c.server_default is None
    ]
    base: dict[str, Any] = {}
    for column in table.columns:
        if column.name in required and column.name != "id":
            base[column.name] = _filler(column)
    project = uuid4()
    first = {**base, "project_id": project, "content_hash": "h"}
    _put(engine, table, **first)
    _refused(engine, table, **first)
    _put(engine, table, **{**first, "project_id": uuid4()})
    _put(engine, table, **{**first, "content_hash": "other"})


def _filler(column: Any) -> Any:
    kind = type(column.type).__name__
    return {
        "Uuid": uuid4(),
        "String": "x",
        "Integer": 1,
        "Float": 1.0,
        "Boolean": False,
        "JSON": {},
    }[kind]


# --- JSON semantics -----------------------------------------------------------


def _matching(engine: Engine, guard: OrphanGuard) -> set[str]:
    statement = select(t.AnnotationRow.model_ref).where(_is_one_of(frozenset({guard})))
    with engine.connect() as connection:
        return set(connection.scalars(statement))


def _labelled(
    engine: Engine, case: str, attributes: dict[str, Any], geometry: dict = BOX, label: str = "x"
) -> None:
    _annotation(engine, uuid4(), label, geometry, attributes=attributes, model_ref=case)


def test_the_orphan_predicate_reads_the_geometry_type_and_the_class(engine: Engine) -> None:
    _labelled(engine, "box", {})
    _labelled(engine, "tag", {}, TAG)
    _labelled(engine, "polygon", {}, {"type": "polygon"})
    _labelled(engine, "other-class", {}, label="y")
    assert _matching(engine, OrphanGuard(label_class="x")) == {"box", "tag", "polygon"}
    tag = OrphanGuard(label_class="x", geometry=GeometryType.CLASSIFICATION_TAG)
    assert _matching(engine, tag) == {"tag"}
    polygon = OrphanGuard(label_class="x", geometry=GeometryType.POLYGON)
    assert _matching(engine, polygon) == {"polygon"}
    assert _matching(engine, OrphanGuard(label_class="x", geometry=GeometryType.MASK)) == set()


def test_the_geometry_type_is_compared_exactly_not_as_a_pattern(engine: Engine) -> None:
    _labelled(engine, "box", {})
    _labelled(engine, "upper", {}, {"type": "BBOX"})
    _labelled(engine, "tag", {}, TAG)
    _labelled(engine, "wildcard", {}, {"type": "classificationXtag"})
    _labelled(engine, "prefix", {}, {"type": "bbox-extra"})
    assert _matching(engine, OrphanGuard(label_class="x", geometry=GeometryType.BBOX)) == {"box"}
    tag = OrphanGuard(label_class="x", geometry=GeometryType.CLASSIFICATION_TAG)
    assert _matching(engine, tag) == {"tag"}


ATTRIBUTE_CASES: dict[str, dict[str, Any]] = {
    "present-string": {"k": "red"},
    "missing": {},
    "null-value": {"k": None},
    "nested-object": {"k": {"inner": "red"}},
    "number": {"k": 1},
    "boolean": {"k": True},
    "list": {"k": ["red"]},
    "other-key": {"other": "red"},
    "quote-in-key": {'k"': "red"},
    "dotted-key": {"a.b": "red"},
    "upper-key": {"K": "red"},
    "upper-option": {"k": "RED"},
}
CARRIES_K = {
    "present-string",
    "null-value",
    "nested-object",
    "number",
    "boolean",
    "list",
    "upper-option",
}


@pytest.mark.parametrize(
    ("guard", "expected"),
    [
        (OrphanGuard(label_class="x", attribute="k"), CARRIES_K),
        (OrphanGuard(label_class="x", attribute="k", option="red"), {"present-string"}),
        (OrphanGuard(label_class="x", attribute="k", option="1"), set()),
        (OrphanGuard(label_class="x", attribute="k", option="true"), set()),
        (OrphanGuard(label_class="x", attribute='k"'), {"quote-in-key"}),
        (OrphanGuard(label_class="x", attribute="a.b"), {"dotted-key"}),
        (OrphanGuard(label_class="x", attribute="absent"), set()),
        (
            OrphanGuard(label_class="x", attribute="k", unset=True),
            set(ATTRIBUTE_CASES) - CARRIES_K,
        ),
    ],
)
def test_the_orphan_predicate_answers_attributes_for_every_value_shape(
    engine: Engine, guard: OrphanGuard, expected: set[str]
) -> None:
    for case, attributes in ATTRIBUTE_CASES.items():
        _labelled(engine, case, attributes)
    assert _matching(engine, guard) == expected


def test_an_attribute_and_a_geometry_narrow_together(engine: Engine) -> None:
    _labelled(engine, "box-red", {"k": "red"})
    _labelled(engine, "tag-red", {"k": "red"}, TAG)
    _labelled(engine, "box-blue", {"k": "blue"})
    guard = OrphanGuard(label_class="x", geometry=GeometryType.BBOX, attribute="k", option="red")
    assert _matching(engine, guard) == {"box-red"}


def test_two_guards_match_as_a_union(engine: Engine) -> None:
    _labelled(engine, "box", {})
    _labelled(engine, "tag", {}, TAG)
    _labelled(engine, "polygon", {}, {"type": "polygon"})
    guards = frozenset(
        {
            OrphanGuard(label_class="x", geometry=GeometryType.BBOX),
            OrphanGuard(label_class="x", geometry=GeometryType.POLYGON),
        }
    )
    statement = select(t.AnnotationRow.model_ref).where(_is_one_of(guards))
    with engine.connect() as connection:
        assert set(connection.scalars(statement)) == {"box", "polygon"}


# --- integrity checks ---------------------------------------------------------


def _populate(path: Path, rows: int = 200) -> None:
    engine = create_engine(f"sqlite:///{path}")
    try:
        for n in range(rows):
            _annotation(engine, uuid4(), f"class-{n}", BOX)
    finally:
        engine.dispose()


def _index_root(path: Path, name: str) -> int:
    with sqlite3.connect(path) as connection:
        row = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE name = ?", (name,)
        ).fetchone()
    return int(row[0])


def _overwrite_page(path: Path, page: int, data: bytes) -> None:
    with sqlite3.connect(path) as connection:
        size = int(connection.execute("PRAGMA page_size").fetchone()[0])
    with path.open("r+b") as handle:
        handle.seek((page - 1) * size)
        handle.write(data * size)


@pytest.mark.parametrize("quick", [False, True])
def test_a_sound_database_reports_ok(db_path: Path, quick: bool) -> None:
    _populate(db_path)
    assert SqliteDatabaseArchive().integrity(db_path, quick=quick) == "ok"


def test_a_destroyed_index_page_is_found(db_path: Path) -> None:
    _populate(db_path)
    _overwrite_page(db_path, _index_root(db_path, "ix_annotation_label_class"), b"\xff")
    assert SqliteDatabaseArchive().integrity(db_path) != "ok"


def test_a_destroyed_table_page_is_found_by_the_full_and_the_quick_check(db_path: Path) -> None:
    _populate(db_path)
    _overwrite_page(db_path, _index_root(db_path, "annotation"), b"\x00")
    archive = SqliteDatabaseArchive()
    assert archive.integrity(db_path) != "ok"
    assert archive.integrity(db_path, quick=True) != "ok"


def test_an_index_that_disagrees_with_its_table_is_found_only_by_the_full_check(
    db_path: Path,
) -> None:
    _populate(db_path)
    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA writable_schema = ON")
        connection.execute(
            "UPDATE sqlite_master SET sql = 'CREATE INDEX ix_annotation_label_class "
            "ON annotation (provenance)' WHERE name = 'ix_annotation_label_class'"
        )
    archive = SqliteDatabaseArchive()
    assert archive.integrity(db_path, quick=True) == "ok"
    assert "missing from index" in archive.integrity(db_path)


def test_a_file_that_is_not_a_database_is_reported_unreadable(tmp_path: Path) -> None:
    path = tmp_path / "visionset.db"
    path.write_bytes(b"not a database" * 1000)
    assert SqliteDatabaseArchive().integrity(path).startswith("unreadable")


def test_a_truncated_database_is_not_ok(db_path: Path) -> None:
    _populate(db_path)
    data = db_path.read_bytes()
    db_path.write_bytes(data[: len(data) // 2])
    assert SqliteDatabaseArchive().integrity(db_path) != "ok"


def test_a_snapshot_of_a_damaged_database_still_copies_it_for_verify_to_judge(
    db_path: Path, tmp_path: Path
) -> None:
    _populate(db_path)
    _overwrite_page(db_path, _index_root(db_path, "ix_annotation_label_class"), b"\xff")
    target = tmp_path / "copy.db"
    SqliteDatabaseArchive().snapshot(db_path, target, where="backup", outside=True)
    assert SqliteDatabaseArchive().integrity(target) != "ok"


# --- backup parity ------------------------------------------------------------


def _schema(path: Path) -> list[tuple[str, str, str | None]]:
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT type, name, sql FROM sqlite_master ORDER BY type, name"
        ).fetchall()


def _contents(path: Path) -> dict[str, list[tuple]]:
    with sqlite3.connect(path) as connection:
        tables = [
            name
            for (name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        return {
            name: sorted(connection.execute(f"SELECT * FROM {name}").fetchall(), key=repr)
            for name in tables
        }


def test_a_snapshot_taken_over_uncheckpointed_wal_content_equals_its_source(
    db_path: Path, tmp_path: Path
) -> None:
    writer = sqlite3.connect(db_path)
    try:
        assert writer.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        writer.execute("PRAGMA wal_autocheckpoint = 0")
        writer.execute(
            "INSERT INTO project (id, workspace_id, name) VALUES (?, ?, ?)",
            (uuid4().hex, uuid4().hex, "only-in-the-wal"),
        )
        writer.commit()
        wal = db_path.with_name(db_path.name + "-wal")
        assert wal.stat().st_size > 0

        bare = tmp_path / "main-file-only.db"
        shutil.copyfile(db_path, bare)
        assert _contents(bare)["project"] == []

        target = tmp_path / "snapshot.db"
        SqliteDatabaseArchive().snapshot(db_path, target, where="backup", outside=True)

        assert _contents(target) == _contents(db_path)
        assert len(_contents(target)["project"]) == 1
        assert _schema(target) == _schema(db_path)
    finally:
        writer.close()
    assert not any(target.with_name(target.name + suffix).exists() for suffix in ("-wal", "-shm"))
    with sqlite3.connect(target) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    archive = SqliteDatabaseArchive()
    assert archive.integrity(target) == "ok"
    assert archive.format_version(target) == archive.format_version(db_path)


def test_a_snapshot_keeps_the_filtered_and_expression_indexes_enforcing(
    db_path: Path, tmp_path: Path
) -> None:
    target = tmp_path / "snapshot.db"
    SqliteDatabaseArchive().snapshot(db_path, target, where="backup", outside=True)
    copy = create_engine(f"sqlite:///{target}")
    try:
        asset = uuid4()
        _annotation(copy, asset, "car", TAG)
        _annotation(copy, asset, "car", BOX)
        with pytest.raises(IntegrityError, match="UNIQUE"):
            _annotation(copy, asset, "car", TAG)
    finally:
        copy.dispose()


def test_a_snapshot_refuses_to_overwrite_a_target_that_exists(
    db_path: Path, tmp_path: Path
) -> None:
    target = tmp_path / "snapshot.db"
    target.write_bytes(b"")
    with pytest.raises(FileExistsError):
        SqliteDatabaseArchive().snapshot(db_path, target, where="backup", outside=True)


# --- the SQL predicate and the Python guard agree -----------------------------


def _domain(label: str, geometry: Any, attributes: dict[str, Any]) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=label,
        schema_version=1,
        geometry=geometry,
        attributes=attributes,
        provenance="human",
    )


BOX_GEOMETRY = BboxGeometry(x=0, y=0, width=1, height=1)

PARITY_ANNOTATIONS = [
    _domain("x", BOX_GEOMETRY, {}),
    _domain("x", BOX_GEOMETRY, {"k": "red"}),
    _domain("x", BOX_GEOMETRY, {"k": "RED"}),
    _domain("x", BOX_GEOMETRY, {"k": 1}),
    _domain("x", BOX_GEOMETRY, {"k": 1.5}),
    _domain("x", BOX_GEOMETRY, {"k": True}),
    _domain("x", BOX_GEOMETRY, {"k": ""}),
    _domain("x", BOX_GEOMETRY, {"other": "red"}),
    _domain("x", BOX_GEOMETRY, {'k"': "red", "a.b": "red"}),
    _domain("x", ClassificationGeometry(), {"k": "red"}),
    _domain("x", ClassificationGeometry(), {}),
    _domain("y", BOX_GEOMETRY, {"k": "red"}),
]

PARITY_GUARDS = [
    OrphanGuard(label_class="x"),
    OrphanGuard(label_class="x", geometry=GeometryType.BBOX),
    OrphanGuard(label_class="x", geometry=GeometryType.CLASSIFICATION_TAG),
    OrphanGuard(label_class="x", geometry=GeometryType.POLYGON),
    OrphanGuard(label_class="x", attribute="k"),
    OrphanGuard(label_class="x", attribute="k", option="red"),
    OrphanGuard(label_class="x", attribute="k", option="1"),
    OrphanGuard(label_class="x", attribute="k", option="true"),
    OrphanGuard(label_class="x", attribute="k", option=""),
    OrphanGuard(label_class="x", attribute="k", unset=True),
    OrphanGuard(label_class="x", attribute='k"'),
    OrphanGuard(label_class="x", attribute="a.b", option="red"),
    OrphanGuard(label_class="x", geometry=GeometryType.BBOX, attribute="k", option="red"),
    OrphanGuard(label_class="x", geometry=GeometryType.CLASSIFICATION_TAG, attribute="k"),
    OrphanGuard(label_class="y", attribute="k", unset=True),
]


@pytest.mark.parametrize("guard", PARITY_GUARDS, ids=repr)
def test_the_sql_predicate_selects_what_the_python_guard_matches(
    engine: Engine, guard: OrphanGuard
) -> None:
    for position, annotation in enumerate(PARITY_ANNOTATIONS):
        _annotation(
            engine,
            annotation.asset_id,
            annotation.label_class,
            annotation.geometry.model_dump(mode="json"),
            attributes=annotation.attributes,
            model_ref=str(position),
        )
    expected = {str(n) for n, a in enumerate(PARITY_ANNOTATIONS) if guard.matches(a)}
    assert _matching(engine, guard) == expected


def test_a_guard_for_an_unset_attribute_cannot_name_an_option() -> None:
    with pytest.raises(ValidationError, match="cannot name an option"):
        OrphanGuard(label_class="x", attribute="k", option="red", unset=True)
