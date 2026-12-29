"""What the schema baseline creates, and the machinery that guards the next one.

There is one migration now — see ``migrations.py`` for why the fourteen that
preceded it are gone — so the questions worth asking here changed shape. What a
particular generation added is no longer a question anybody can have. What
``_tables`` produces on disk still is, and so does whether re-running the list
is safe, because both of those become load-bearing again the moment a second
migration is appended.

The comparison helper (``_schema``) and the fresh-versus-fresh equivalence test
are kept for exactly that reason: they are what a second migration will be
judged against. They caught two real bugs while the chain existed (an added
column declared in the wrong position, and a migration whose only exercise ran
through an earlier rebuild), and rebuilding them from scratch under time
pressure is how that class of bug gets back in.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, inspect, text
from sqlalchemy.exc import IntegrityError
from tests.fixtures.legacy_workspace import POST_BASELINE_INDEXES, POST_BASELINE_TRIGGERS

from visionset.kernel.adapters import SqliteMetadataStore, migrations
from visionset.kernel.adapters._legacy_tables import LEGACY
from visionset.kernel.adapters._tables import META_TABLE, Base
from visionset.kernel.adapters.migrations import FORMAT_VERSION, MIGRATIONS
from visionset.kernel.adapters.revisions import FORMATS
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    FrameOccurrence,
    IngestFailureKind,
    Track,
    TrackObservation,
)
from visionset.kernel.errors import (
    ConstraintViolated,
    WorkspaceCorrupt,
    WorkspaceFormatTooNew,
    WorkspaceSchemaMismatch,
)

#: The format this build writes: its newest revision's.
HEAD_FORMAT: Final = FORMATS[-1][1]

#: Every uniqueness rule the store carries as a real index, and what makes each
#: one recognizable in ``sqlite_master``. A service-level rule with nothing
#: underneath it is a wish (``docs/content/persistence.md``), and these indexes are the
#: backstop — so the baseline creating all of them is asserted directly rather
#: than left to whichever service happens to exercise one.
_UNIQUENESS_INDEXES = {
    # Case-insensitive, so that two projects cannot differ only in capitals.
    "uq_project_workspace_name": ("workspace_id", "NOCASE"),
    "uq_token_workspace_name": ("workspace_id", "NOCASE"),
    # Per project, not globally: two projects may hold one photograph.
    "uq_asset_project_content_hash": ("project_id", "content_hash"),
    # The fourth term is an *expression*, and it is the half that can rot
    # silently: a three-column index would refuse a clip's second extraction
    # rate, and a nullable fourth column would collide with nothing at all,
    # because SQLite treats NULLs in a unique index as distinct.
    "uq_source_project_kind_path_fps_ranges_scale": (
        "json_extract",
        "coalesce",
        "$.ranges",
        "$.scale_percent",
    ),
    # Partial, so it constrains classification tags and nothing else: two boxes
    # under one class are two facts, two tags of one class are one statement
    # made twice.
    "uq_annotation_asset_classification": ("classification_tag", "WHERE"),
    # Partial over live pre-label rows, keyed by the annotation job inside the
    # payload: one live run per job, whichever process writes it.
    "uq_job_live_pre_label": ("$.annotation_job_id", "annotation.pre_label", "'running'"),
}


def _unique_index_columns(store: SqliteMetadataStore, table: str) -> set[tuple[str, ...]]:
    with store.engine.connect() as connection:
        indexes = connection.execute(text(f"pragma index_list('{table}')")).all()
        return {
            tuple(
                row[2] for row in connection.execute(text(f"pragma index_info('{index[1]}')")).all()
            )
            for index in indexes
            if index[2]
        }


def _schema(store: SqliteMetadataStore) -> set[str]:
    """Every ``CREATE`` statement SQLite has on file, normalized to a set."""
    try:
        with store.engine.connect() as connection:
            rows = connection.execute(
                text("select sql from sqlite_master where sql is not null")
            ).scalars()
            return {" ".join(sql.split()) for sql in rows}
    finally:
        # An idle connection left open is another opener, which an upgrade refuses.
        store.engine.dispose()


def _unmanage(connection: Connection) -> None:
    """Make a head file legacy again: drop Alembic's marker and every table, column, index
    and trigger a revision after the baseline added, which no legacy generation holds."""
    connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
    for trigger in POST_BASELINE_TRIGGERS:
        connection.execute(text(f"DROP TRIGGER IF EXISTS {trigger}"))
    for table in reversed(Base.metadata.sorted_tables):
        if table.name not in LEGACY.tables:
            connection.execute(text(f"DROP TABLE IF EXISTS {table.name}"))
    for index in POST_BASELINE_INDEXES:
        connection.execute(text(f"DROP INDEX IF EXISTS {index}"))
    columns = {
        row[1] for row in connection.execute(text("PRAGMA table_info(inference_provenance)"))
    }
    if "minimum_confidence" in columns:
        connection.execute(text("ALTER TABLE inference_provenance DROP COLUMN minimum_confidence"))
    held = {row[1] for row in connection.execute(text("PRAGMA table_info(annotation_job_asset)"))}
    if "pre_labeled_revision" in held:
        connection.execute(
            text("ALTER TABLE annotation_job_asset DROP COLUMN pre_labeled_revision")
        )


@contextmanager
def _writing(path: Path) -> Iterator[Connection]:
    """One transaction on a store closed afterwards, so it is not left open beside an upgrade."""
    store = SqliteMetadataStore(path)
    try:
        with store.engine.begin() as connection:
            yield connection
    finally:
        store.close()


def test_format_version_is_derived_from_the_last_migration() -> None:
    assert MIGRATIONS[-1].version == FORMAT_VERSION


def test_migration_versions_are_unique_and_start_at_one() -> None:
    versions = [migration.version for migration in MIGRATIONS]
    assert versions == list(range(1, len(versions) + 1))


def test_every_migration_is_named() -> None:
    for migration in MIGRATIONS:
        assert migration.name


def test_a_fresh_database_is_created_at_the_current_generation(tmp_path: Path) -> None:
    """Every migration runs, and the file is stamped with the last one's version.

    It asserted ``== 1`` while the baseline was the only generation. The chain
    exists again, so the claim is the general one: a fresh file ends up at
    ``FORMAT_VERSION``, whatever that is.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    assert store.format_version == HEAD_FORMAT
    assert len(MIGRATIONS) == FORMAT_VERSION
    store.close()


def test_the_baseline_creates_every_table_the_row_classes_declare(tmp_path: Path) -> None:
    """The baseline must create every table ``_tables`` declares."""
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    with store.engine.connect() as connection:
        created = set(inspect(connection).get_table_names())
    assert set(Base.metadata.tables) <= created
    store.close()


def test_the_baseline_carries_each_uniqueness_index(tmp_path: Path) -> None:
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    schema = _schema(store)
    for index, terms in _UNIQUENESS_INDEXES.items():
        statement = next((sql for sql in schema if index in sql), None)
        assert statement is not None, f"{index} is not in the baseline schema"
        for term in terms:
            assert term in statement, index
    assert ("source_id", "position") in _unique_index_columns(store, "frame_occurrence")
    store.close()


def test_a_uniqueness_index_actually_refuses_a_duplicate(tmp_path: Path) -> None:
    """One of them exercised for real, so the test above means something.

    ``token`` is the subject because its rule is the case-insensitive one, which
    a plain ``CREATE UNIQUE INDEX`` would not give: without ``COLLATE NOCASE``
    ``token revoke ci`` could find two credentials.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text(
                "insert into token (id, workspace_id, name, secret_hash, created_at) "
                f"values ('t1', 'w', 'ci', '{'a' * 64}', '2026-07-27T08:00:00+00:00')"
            )
        )
    with pytest.raises(IntegrityError), store.engine.begin() as connection:
        connection.execute(
            text(
                "insert into token (id, workspace_id, name, secret_hash, created_at) "
                f"values ('t2', 'w', 'CI', '{'b' * 64}', '2026-07-27T08:00:00+00:00')"
            )
        )
    store.close()


def test_two_fresh_databases_have_the_same_schema(tmp_path: Path) -> None:
    """Schema creation is deterministic — the weaker half of the pair below."""
    first = SqliteMetadataStore(tmp_path / "first.db")
    first.initialize()
    expected = _schema(first)
    first.close()

    second = SqliteMetadataStore(tmp_path / "second.db")
    second.initialize()
    assert _schema(second) == expected
    second.close()


def _at_generation_one(path: Path) -> None:
    """Build a file the way a workspace created before migration 2 would look.

    **Not by walking a current file backwards** — there are no downgrade paths
    and inventing one here would be inventing the thing under test. It creates
    the tables from the frozen ``_legacy_tables`` metadata and then *drops the
    columns the later migrations add*, which is what a generation-1 file lacked, and
    re-stamps the version to match. Dropping is safe for exactly the reason the
    columns are the shape they are: none carries a foreign key, and SQLite
    refuses to drop one that does. Migration 16 reshaped an index rather than
    adding a column, so the old four-term spelling is recreated here by hand —
    the current declaration no longer knows it.

    **Every column-adding migration must be undone here, and the failure is the
    silent kind.** A column left in place makes its migration find the column
    already there and return early, so the migration never runs and
    ``test_a_fresh_database_and_a_migrated_one_have_the_same_schema`` compares a
    file against itself and passes. Migration 4 is the standing exception and is
    deliberately not undone: it creates a *table*, and dropping ``job`` here
    would test SQLite's DDL rather than anything this module owns.
    """
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE batch DROP COLUMN parent_batch_id"))
        connection.execute(text("ALTER TABLE annotation DROP COLUMN derivation"))
        connection.execute(text("ALTER TABLE annotation DROP COLUMN inference_id"))
        connection.execute(text("ALTER TABLE annotation DROP COLUMN job_id"))
        connection.execute(text("ALTER TABLE annotation_schema DROP COLUMN provenance"))
        connection.execute(text("ALTER TABLE inference_connection DROP COLUMN model_family"))
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN touched_at"))
        connection.execute(text("ALTER TABLE annotation_job DROP COLUMN assignee"))
        connection.execute(text("ALTER TABLE inference_connection DROP COLUMN provider_id"))
        connection.execute(text("ALTER TABLE job DROP COLUMN error_code"))
        connection.execute(text("ALTER TABLE inference_connection DROP COLUMN credential_env"))
        connection.execute(text("ALTER TABLE project DROP COLUMN created_at"))
        connection.execute(text("ALTER TABLE inference_connection DROP COLUMN origin"))
        connection.execute(text("ALTER TABLE source DROP COLUMN calibration"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN calibration"))
        connection.execute(text("ALTER TABLE source DROP COLUMN frame"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN point_cloud"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN group_label"))
        connection.execute(text("ALTER TABLE ingest_job DROP COLUMN group_label"))
        connection.execute(text("ALTER TABLE release DROP COLUMN unreviewed_asset_count"))
        connection.execute(text("ALTER TABLE release DROP COLUMN excluded_estimated_depth_count"))
        connection.execute(text("ALTER TABLE asset_depth DROP COLUMN origin"))
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN bulk_confirmed"))
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN began_labeled"))
        connection.execute(text("DROP INDEX uq_job_live_pre_label"))
        connection.execute(text("DROP INDEX uq_source_project_kind_path_fps_ranges_scale"))
        connection.execute(
            text(
                "CREATE UNIQUE INDEX uq_source_project_kind_path_fps ON source"
                " (project_id, kind, path,"
                " coalesce(json_extract(video, '$.extraction_fps'), 0))"
            )
        )
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 1"))
    store.close()


def test_a_fresh_database_and_a_migrated_one_have_the_same_schema(tmp_path: Path) -> None:
    """The strong claim, and the whole reason the chain's rules exist.

    A column declared anywhere but last, or one carrying a foreign key, makes
    ``create_all`` and ``ALTER TABLE`` emit different ``CREATE TABLE`` text — and
    nothing else in this suite would notice, because each path is internally
    consistent. This is the comparison that catches it, and it became possible
    again the moment there was a second generation to migrate *from*.
    """
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    _at_generation_one(old)
    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert _schema(migrated) == expected
    migrated.close()


def test_a_project_written_before_the_column_reads_back_without_a_date(tmp_path: Path) -> None:
    """Migration 14 backfills nothing: nothing on disk says when an old project was made."""
    old = tmp_path / "old.db"
    _at_generation_one(old)
    with _writing(old) as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'signs')")
        )

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    with migrated.engine.connect() as connection:
        rows = connection.execute(text("select name, created_at from project")).all()
    assert rows == [("signs", None)]
    migrated.close()


def test_a_connection_written_before_the_column_is_given_the_origin_its_kind_implies(
    tmp_path: Path,
) -> None:
    """Migration 15 backfills from the kind, because the kind is the whole of what
    an old row knows: a local connection could only ever have fetched from the
    hub, and an http one points at an endpoint somebody stood up."""
    old = tmp_path / "old.db"
    _at_generation_one(old)
    with _writing(old) as connection:
        connection.execute(
            text(
                "insert into inference_connection (id, name, connection_type, model_id,"
                " model_revision, device, precision, setup_state, created_at, updated_at)"
                " values ('l', 'local', 'local', 'some/model', 'abc', 'cpu', 'fp32',"
                " 'not_set_up', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
            )
        )
        connection.execute(
            text(
                "insert into inference_connection (id, name, connection_type, model_id,"
                " model_revision, endpoint_url, setup_state, created_at, updated_at)"
                " values ('h', 'remote', 'http', 'some/model', 'abc',"
                " 'https://example.invalid/predict', 'ready',"
                " '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
            )
        )

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    with migrated.engine.connect() as connection:
        rows = connection.execute(
            text("select name, origin from inference_connection order by name")
        ).all()
    assert rows == [("local", "huggingface"), ("remote", "custom")]
    migrated.close()


def test_a_failure_report_written_before_the_counts_were_retired_still_reads(
    tmp_path: Path,
) -> None:
    """Migration 20, read back through the domain rather than out of the column.

    Reading the JSON would prove only that the keys are gone. What broke is
    ``IngestFailure.model_validate``: the model forbids extras, every blob a
    previous release wrote carries the two retired counts, and a report that
    will not validate is a 500 on every route that lists an ingest job. So the
    assertion is the round trip the routes make.

    The ``unsupported`` entry is here because the counts rode on *every* kind as
    ``null``, which is the half of this defect that is easy to miss.
    """
    job_id = uuid4()
    source_id = uuid4()
    failures = json.dumps(
        [
            {
                "name": "notes.txt",
                "kind": "unsupported",
                "reason": "not an image",
                "frames_produced": None,
                "frames_expected_estimate": None,
            },
            {
                "name": "drive.mp4",
                "kind": "partial",
                "reason": "the bytes ran out",
                "frames_produced": 8,
                "frames_expected_estimate": 20,
            },
        ]
    )
    old = tmp_path / "old.db"
    _at_generation_one(old)
    with _writing(old) as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values (:source, 'p', 'image_directory', '/clips',"
                " '2026-01-01T00:00:00+00:00', '{}')"
            ),
            {"source": source_id.hex},
        )
        connection.execute(
            text(
                "insert into ingest_job (id, source_id, state, processed, failures)"
                " values (:id, :source, 'completed', 2, :failures)"
            ),
            {"id": job_id.hex, "source": source_id.hex, "failures": failures},
        )

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    with migrated.unit_of_work() as uow:
        job = uow.ingest_jobs.get(job_id)
    assert job is not None
    assert [(failure.kind, failure.name) for failure in job.failures] == [
        (IngestFailureKind.UNSUPPORTED, "notes.txt"),
        # A partial read was a refinement of "these bytes will not decode", and
        # the counts it carried are folded into the sentence rather than lost.
        (IngestFailureKind.CORRUPT, "drive.mp4"),
    ]
    assert job.failures[1].reason == "the bytes ran out; 8 of about 20 frames were kept"
    migrated.close()


def test_a_generation_20_file_gains_calibration_and_keeps_its_rows(tmp_path: Path) -> None:
    """Migration 21, from the generation right before it rather than from one.

    A source and an asset written at 20 read back through the domain with no
    calibration, and the file then matches a fresh one exactly.
    """
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    workspace_id, project_id, source_id, asset_id = uuid4(), uuid4(), uuid4(), uuid4()
    ids = {"w": workspace_id.hex, "p": project_id.hex, "s": source_id.hex, "a": asset_id.hex}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE source DROP COLUMN calibration"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN calibration"))
        connection.execute(text("ALTER TABLE source DROP COLUMN frame"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN point_cloud"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN group_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 20"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values (:s, :p, 'image_directory', '/rig', '2026-01-01T00:00:00+00:00', '{}')"
            ),
            ids,
        )
        connection.execute(
            text(
                "insert into asset (id, project_id, modality, content_hash, uri, source_id)"
                f" values (:a, :p, 'image', '{'a' * 64}', '/rig/a.png', :s)"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[20].name == "calibration"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        source = uow.sources.get(source_id)
        asset = uow.assets.get(asset_id)
    assert source is not None and source.calibration is None
    assert asset is not None and asset.calibration is None and asset.source_id == source_id
    migrated.close()


def test_a_generation_21_file_gains_point_clouds_and_keeps_its_rows(tmp_path: Path) -> None:
    """Migration 22: an image source and asset written at 21 read back unchanged."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    workspace_id, project_id, source_id, asset_id = uuid4(), uuid4(), uuid4(), uuid4()
    ids = {"w": workspace_id.hex, "p": project_id.hex, "s": source_id.hex, "a": asset_id.hex}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE source DROP COLUMN frame"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN point_cloud"))
        connection.execute(text("ALTER TABLE asset DROP COLUMN group_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 21"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values (:s, :p, 'image_directory', '/rig', '2026-01-01T00:00:00+00:00', '{}')"
            ),
            ids,
        )
        connection.execute(
            text(
                "insert into asset (id, project_id, modality, content_hash, uri, source_id)"
                f" values (:a, :p, 'image', '{'a' * 64}', '/rig/a.png', :s)"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[21].name == "point_clouds"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        source = uow.sources.get(source_id)
        asset = uow.assets.get(asset_id)
    assert source is not None and source.frame is None
    assert asset is not None and asset.point_cloud is None and asset.modality == "image"
    migrated.close()


def test_a_generation_22_file_gains_group_labels_and_keeps_its_rows(tmp_path: Path) -> None:
    """Migration 23: an asset written at 22 reads back with no group, and nothing else moves."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    workspace_id, project_id, asset_id = uuid4(), uuid4(), uuid4()
    ids = {"w": workspace_id.hex, "p": project_id.hex, "a": asset_id.hex}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE asset DROP COLUMN group_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 22"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text(
                "insert into asset (id, project_id, modality, content_hash, uri)"
                f" values (:a, :p, 'image', '{'a' * 64}', '/rig/a.png')"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[22].name == "group_labels"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        asset = uow.assets.get(asset_id)
    assert asset is not None and asset.group_label is None and asset.uri == "/rig/a.png"
    migrated.close()


def test_a_generation_26_file_gains_ingest_group_labels_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    """Migration 27: an ingest job written at 26 reads back with no declared group."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    workspace_id, project_id, source_id, job_id = uuid4(), uuid4(), uuid4(), uuid4()
    ids = {"w": workspace_id.hex, "p": project_id.hex, "s": source_id.hex, "j": job_id.hex}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE ingest_job DROP COLUMN group_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 26"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values (:s, :p, 'image_directory', '/rig', '2026-01-01T00:00:00+00:00', '{}')"
            ),
            ids,
        )
        connection.execute(
            text(
                "insert into ingest_job (id, source_id, state, batch_name)"
                " values (:j, :s, 'completed', 'day one')"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[26].name == "ingest_group_labels"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        job = uow.ingest_jobs.get(job_id)
    assert job is not None and job.group_label is None and job.batch_name == "day one"
    migrated.close()


def test_a_generation_27_file_gains_video_import_group_labels_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    """Migration 28: a clip session written at 27 reads back with no declared group."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "s", "v")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE video_import DROP COLUMN group_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 27"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values (:s, :p, 'video', 'video-import:x', '2026-01-01T00:00:00+00:00', '{}')"
            ),
            ids,
        )
        connection.execute(
            text(
                "insert into video_import (id, project_id, source_id, state,"
                " expected_frame_count, received_frame_count, started_at, updated_at)"
                " values (:v, :p, :s, 'open', 3, 0, '2026-01-01T00:00:00+00:00',"
                " '2026-01-01T00:00:00+00:00')"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[27].name == "video_import_group_labels"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        session = uow.video_imports.get(UUID(ids["v"]))
    assert session is not None and session.group_label is None
    assert session.expected_frame_count == 3
    migrated.close()


def test_a_generation_28_file_gains_the_release_consent_count_and_reads_it_as_zero(
    tmp_path: Path,
) -> None:
    """Migration 29: a release written at 28 reads back as published without consent."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "d", "r")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE release DROP COLUMN unreviewed_asset_count"))
        connection.execute(text("ALTER TABLE release DROP COLUMN excluded_estimated_depth_count"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 28"))
        connection.execute(text("insert into workspace (id, name) values (:w, 'ws')"), ids)
        connection.execute(
            text("insert into project (id, workspace_id, name) values (:p, :w, 'rig')"), ids
        )
        connection.execute(
            text("insert into dataset (id, project_id, name) values (:d, :p, 'trunk')"), ids
        )
        connection.execute(
            text(
                "insert into release (id, dataset_id, tag, manifest_hash, schema_version,"
                " asset_count, annotation_count, split, created_at, visionset_version)"
                " values (:r, :d, 'v1', 'abc', 1, 2, 3, null,"
                " '2026-01-01T00:00:00+00:00', '0.0.1b5')"
            ),
            ids,
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[28].name == "release_unreviewed_consent"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        release = uow.releases.get(UUID(ids["r"]))
    assert release is not None and release.unreviewed_asset_count == 0
    assert release.asset_count == 2
    migrated.close()


def test_a_generation_29_job_row_gains_began_labeled_as_no_evidence(tmp_path: Path) -> None:
    """Migration 30: an older row cannot say what its asset began with, so it never blocks."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "d", "m", "a", "b", "g", "j")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN bulk_confirmed"))
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN began_labeled"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 29"))
        for statement in (
            "insert into workspace (id, name) values (:w, 'ws')",
            "insert into project (id, workspace_id, name) values (:p, :w, 'rig')",
            "insert into dataset (id, project_id, name) values (:d, :p, 'trunk')",
            "insert into asset (id, project_id, modality, content_hash, uri)"
            " values (:a, :p, 'image', 'deadbeef', '/rig/a.png')",
            "insert into dataset_member (id, dataset_id, asset_id) values (:m, :d, :a)",
            "insert into batch (id, project_id, name, state)"
            " values (:b, :p, 'fix', 'in_annotation')",
            "insert into task_group (id, batch_id, name) values (:g, :b, 'first_round')",
            "insert into annotation_job (id, task_group_id, state) values (:j, :g, 'in_progress')",
            "insert into annotation_job_asset (job_id, asset_id, progress, position, touched_at)"
            " values (:j, :a, 'unannotated', 0, '2026-01-01T00:00:00+00:00')",
        ):
            connection.execute(text(statement), ids)
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[29].name == "job_asset_began_labeled"
    assert _schema(migrated) == expected
    with migrated.engine.connect() as connection:
        began = connection.execute(text("select began_labeled from annotation_job_asset"))
        assert began.scalar_one() is None
    with migrated.unit_of_work() as uow:
        assert len(uow.open_batch_work_on_members(UUID(ids["d"]))) == 1
        assert uow.members_emptied_under_open_work(UUID(ids["d"])) == []
    migrated.close()


def test_a_generation_30_job_row_gains_bulk_confirmed_as_a_move_on_the_one_frame(
    tmp_path: Path,
) -> None:
    """Migration 31: no bulk confirmation existed before it, so every older row reads false."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "a", "b", "g", "j")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE annotation_job_asset DROP COLUMN bulk_confirmed"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 30"))
        for statement in (
            "insert into workspace (id, name) values (:w, 'ws')",
            "insert into project (id, workspace_id, name) values (:p, :w, 'rig')",
            "insert into asset (id, project_id, modality, content_hash, uri)"
            " values (:a, :p, 'image', 'deadbeef', '/rig/a.png')",
            "insert into batch (id, project_id, name, state)"
            " values (:b, :p, 'first', 'in_annotation')",
            "insert into batch_asset (batch_id, asset_id, position) values (:b, :a, 0)",
            "insert into task_group (id, batch_id, name) values (:g, :b, 'first_round')",
            "insert into annotation_job (id, task_group_id, state) values (:j, :g, 'in_progress')",
            "insert into annotation_job_asset (job_id, asset_id, progress, position)"
            " values (:j, :a, 'annotated', 0)",
        ):
            connection.execute(text(statement), ids)
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[30].name == "job_asset_bulk_confirmed"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        assert uow.bulk_confirmed(UUID(ids["b"])) == frozenset()
    migrated.close()


def test_a_generation_31_file_sheds_the_non_finite_values_it_can_no_longer_read(
    tmp_path: Path,
) -> None:
    """Migration 32: a stored NaN fails validation on read, so it goes before anything reads it."""
    store = SqliteMetadataStore(tmp_path / "old.db")
    store.initialize()
    ids = {k: uuid4() for k in ("w", "p", "a", "s", "d")}
    hexes = {k: v.hex for k, v in ids.items()}
    attribute = {"name": "score", "kind": "number", "required": False, "options": None}
    classes = [{"name": "sign", "geometries": ["bbox"], "color": None, "attributes": [attribute]}]
    with store.engine.begin() as connection:
        for statement in (
            "insert into workspace (id, name) values (:w, 'ws')",
            "insert into project (id, workspace_id, name) values (:p, :w, 'signs')",
            "insert into asset (id, project_id, modality, content_hash, uri)"
            " values (:a, :p, 'image', 'deadbeef', '/signs/a.png')",
        ):
            connection.execute(text(statement), hexes)
        connection.execute(
            text(
                "insert into annotation_schema (id, project_id, version, classes)"
                " values (:s, :p, 1, :classes)"
            ),
            {
                **hexes,
                "classes": json.dumps(classes).replace('"options"', '"default": NaN, "options"'),
            },
        )
        connection.execute(
            text(
                "insert into schema_draft"
                " (id, project_id, kind, classes, note, revision, updated_at)"
                " values (:d, :p, 'curated', :classes, '', 1, '2026-01-01T00:00:00+00:00')"
            ),
            {
                **hexes,
                "classes": json.dumps(classes).replace(
                    '"options"', '"default": Infinity, "options"'
                ),
            },
        )
    labels = [
        Annotation(
            asset_id=ids["a"],
            label_class="sign",
            schema_version=1,
            geometry=BboxGeometry(x=x, y=1, width=2, height=2),
            attributes={"score": 0.5, "occluded": True},
            provenance="human",
        )
        for x in (3, 4, 5)
    ]
    with store.unit_of_work() as uow:
        uow.annotations.add_many(labels)
    with store.engine.begin() as connection:
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 31"))
        connection.execute(text("update annotation set geometry = replace(geometry, '3.0', 'NaN')"))
        connection.execute(
            text(
                "update annotation set attributes = replace(attributes, '0.5', '-Infinity')"
                " where geometry like '%4.0%'"
            )
        )
    store.close()

    migrated = SqliteMetadataStore(tmp_path / "old.db")
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[31].name == "non_finite_values"
    with migrated.unit_of_work() as uow:
        assert uow.annotations.get(labels[0].id) is None
        assert uow.annotations.get(labels[1].id).attributes == {"occluded": True}
        assert uow.annotations.get(labels[2].id) == labels[2]
        schema = uow.schemas.get(ids["s"])
        draft = uow.schema_drafts.get(ids["d"])
    assert schema is not None and draft is not None
    assert schema.classes[0].attributes[0].default is None
    assert draft.classes[0].attributes[0].default is None
    migrated.close()


def test_a_generation_32_model_label_keeps_what_it_said_and_records_no_inference(
    tmp_path: Path,
) -> None:
    """Migration 33: an older model label reads back with its ``model_ref`` and no record."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "a", "n")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE annotation DROP COLUMN derivation"))
        connection.execute(text("ALTER TABLE annotation DROP COLUMN inference_id"))
        connection.execute(text("DROP TABLE inference_provenance"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 32"))
        for statement in (
            "insert into workspace (id, name) values (:w, 'ws')",
            "insert into project (id, workspace_id, name) values (:p, :w, 'rig')",
            "insert into asset (id, project_id, modality, content_hash, uri)"
            " values (:a, :p, 'image', 'deadbeef', '/rig/a.png')",
            "insert into annotation (id, asset_id, label_class, schema_version, geometry,"
            " provenance, model_ref, confidence)"
            " values (:n, :a, 'car', 1,"
            ' \'{"type": "bbox", "x": 1, "y": 2, "width": 3, "height": 4}\','
            " 'model', 'acme/detector@abc123', 0.8)",
        ):
            connection.execute(text(statement), ids)
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[32].name == "annotation_inference"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        (label,) = uow.annotations.list(UUID(ids["a"]))
    assert (label.provenance, label.model_ref, label.confidence) == (
        "model",
        "acme/detector@abc123",
        0.8,
    )
    assert label.inference is None
    migrated.close()


def test_the_reshaped_source_index_still_refuses_a_duplicate_origin(tmp_path: Path) -> None:
    """Migration 16 exercised for real: the index it creates has teeth on an old file.

    Both rows spell a whole-clip source the way every generation has — no
    ``$.ranges`` key — so the new fifth term reads ``''`` for each and the
    four shared terms collide.
    """
    provenance = (
        '{"metadata": {"width": 64, "height": 48, "fps": 10.0,'
        ' "duration_seconds": 2.0, "codec": "h264"}, "extraction_fps": 1.0}'
    )
    old = tmp_path / "old.db"
    _at_generation_one(old)
    with _writing(old) as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s1', 'p', 'video', '/clips/a.mp4',"
                f" '2026-01-01T00:00:00+00:00', '{{}}', '{provenance}')"
            )
        )

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    with pytest.raises(IntegrityError), migrated.engine.begin() as connection:
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s2', 'p', 'video', '/clips/a.mp4',"
                f" '2026-01-02T00:00:00+00:00', '{{}}', '{provenance}')"
            )
        )
    migrated.close()


def test_the_scale_term_forks_the_migrated_index(tmp_path: Path) -> None:
    """Migration 18 exercised for real: scale forks identity, its absence collides.

    The pair differs only in ``$.scale_percent`` and must land; a row repeating
    an existing spelling exactly must still be refused.
    """
    whole = (
        '{"metadata": {"width": 64, "height": 48, "fps": 10.0,'
        ' "duration_seconds": 2.0, "codec": "h264"}, "extraction_fps": 1.0}'
    )
    scaled = whole[:-1] + ', "scale_percent": 50}'
    old = tmp_path / "old.db"
    _at_generation_one(old)
    with _writing(old) as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s1', 'p', 'video', '/clips/a.mp4',"
                f" '2026-01-01T00:00:00+00:00', '{{}}', '{whole}')"
            )
        )

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    with migrated.engine.begin() as connection:
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s2', 'p', 'video', '/clips/a.mp4',"
                f" '2026-01-02T00:00:00+00:00', '{{}}', '{scaled}')"
            )
        )
    with pytest.raises(IntegrityError), migrated.engine.begin() as connection:
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s3', 'p', 'video', '/clips/a.mp4',"
                f" '2026-01-03T00:00:00+00:00', '{{}}', '{scaled}')"
            )
        )
    migrated.close()


def test_running_every_migration_again_changes_nothing(tmp_path: Path) -> None:
    """Idempotency, and now it covers the baseline rather than skipping it.

    While the chain existed this loop started at ``MIGRATIONS[1:]``, because
    migration 1 was the thing every later one had to be idempotent *against*.
    The baseline is ``create_all``, which is ``checkfirst`` by default, so it can
    be held to the same standard as anything appended after it — and the next
    migration inherits a test that already runs the whole list.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    before = _schema(store)

    with store.engine.begin() as connection:
        for migration in MIGRATIONS:
            migration.upgrade(connection)

    assert _schema(store) == before
    assert store.format_version == HEAD_FORMAT
    store.close()


#: The tail of every table whose last columns arrived by ``ALTER TABLE``, and
#: which therefore must not be reordered. See the test below.
_DECLARED_TAILS = {
    # Migration 5 appends ``provenance`` after the two before it, so the tail is
    # three deep and its *order* is the assertion — swapping any two would split
    # the ``create_all`` path from the migration path.
    "annotation_schema": ["description", "created_at", "provenance"],
    "source": ["display_name", "calibration", "frame"],
    "asset": ["thumbnail_hash", "ingested_at", "calibration", "point_cloud", "group_label"],
    # Migration 2 and migration 3, in that order. Both arrive by ``ALTER`` and
    # SQLite appends, so declaring either anywhere but last would split the
    # ``create_all`` path from the migration path — which is exactly what the
    # docstring below says this exists to catch.
    "batch": ["parent_batch_id"],
    "annotation": ["job_id", "inference_id", "derivation"],
    "annotation_job_asset": [
        "touched_at",
        "began_labeled",
        "bulk_confirmed",
        "pre_labeled_revision",
    ],
    "annotation_job": ["assignee"],
    # Migration 7 then migration 11, in that order — the second appended column
    # is what gives this table an order to get wrong, which is why it earns an
    # entry only now.
    "inference_connection": ["model_family", "provider_id", "credential_env", "origin"],
    "job": ["error_code"],
    "project": ["created_at"],
    "ingest_job": ["failures", "group_label"],
}


def test_the_newest_columns_are_declared_last_on_their_row_class(tmp_path: Path) -> None:
    """The column-order assertion, widened against the baseline.

    SQLite *appends* a column added by ``ALTER TABLE``, so a column declared
    anywhere but last makes the ``create_all`` path and the migration path emit
    different ``CREATE TABLE`` text. That is what this asserted while the chain
    existed, by comparing a fresh file against a migrated one.

    With one baseline there is no migrated file to compare against, and this is
    deliberately the weaker claim: it pins the *declared* tail and asserts the
    baseline puts it on disk in that order. A tautology today — ``create_all``
    emits declared order — and not one tomorrow, because the moment a revision
    appends a column to one of these tables, a reordering silently splits the two
    creation paths and there would be nothing on record saying which order was
    right. This is that record.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    for table, tail in _DECLARED_TAILS.items():
        with store.engine.connect() as connection:
            created = [c["name"] for c in inspect(connection).get_columns(table)]
        declared = [column.name for column in Base.metadata.tables[table].columns]
        assert created == declared, table
        assert declared[-len(tail) :] == tail, table
    store.close()


# --- the stamp is a claim, and this is what checks it -----------------------
#
# ``format_version`` says which generation a file holds, and that claim rests
# entirely on every schema change arriving with a version to go with it. Nothing
# enforces that rule, and with one baseline every workspace anybody creates is
# stamped ``1`` forever — so a file that missed a column is stamped exactly like
# one that did not, and ``create_all`` will not notice: it creates missing
# *tables* and leaves an existing one as it found it. This is what that looks
# like from the outside: an opaque 500 out of a route with no connection to the
# problem, and the real cause only in the server's log.


def _initialized(path: Path) -> SqliteMetadataStore:
    """A store over a fresh file at the current generation."""
    store = SqliteMetadataStore(path)
    store.initialize()
    store.close()
    return SqliteMetadataStore(path)


def test_a_file_missing_a_column_this_build_declares_is_refused_by_name(tmp_path: Path) -> None:
    """A stale schema under a current stamp, at the layer that catches it.

    ``source.display_name`` is the column the real report was about, and the
    shape is what matters: the file is stamped at this build's own
    ``FORMAT_VERSION``, so nothing about the stamp can tell it apart from a
    current one.
    """
    db = tmp_path / "visionset.db"
    store = _initialized(db)
    with store.engine.begin() as connection:
        connection.execute(text("alter table source drop column display_name"))
    store.close()

    reopened = SqliteMetadataStore(db)
    assert reopened.format_version == HEAD_FORMAT
    with pytest.raises(WorkspaceSchemaMismatch) as refusal:
        reopened.initialize()
    reopened.close()

    # Named, both halves. The remedy depends on which way the gap runs, and
    # neither answer is reachable from "it broke".
    assert "source" in str(refusal.value)
    assert "display_name" in str(refusal.value)


def test_a_file_missing_a_table_this_build_declares_is_refused_by_name(tmp_path: Path) -> None:
    """The other half of the same gap, and the baseline does not repair it.

    Worth stating, because the opposite is the natural guess: migration 1 is
    ``create_all``, which does put back a table it finds missing — but it only
    runs while something is *pending*, and nothing is pending on a file already
    stamped at this generation. So the baseline never gets the chance, and the
    check below is the whole of what stands between a missing table and the same
    runtime failure a missing column produces.
    """
    db = tmp_path / "visionset.db"
    store = _initialized(db)
    with store.engine.begin() as connection:
        connection.execute(text("pragma foreign_keys = off"))
        connection.execute(text("drop table release"))
    store.close()

    reopened = SqliteMetadataStore(db)
    with pytest.raises(WorkspaceSchemaMismatch) as refusal:
        reopened.initialize()
    reopened.close()

    assert "release" in str(refusal.value)


def test_a_column_this_build_does_not_declare_is_not_a_mismatch(tmp_path: Path) -> None:
    """Only *missing* is checked, and the asymmetry is deliberate.

    A file holding more than ``_tables`` declares was written by a later build.
    Nothing here ever selects a column it does not name, so the extra one is
    inert — and the version stamp is what is supposed to catch that direction.
    Refusing it would turn every forward-compatible read into a hard stop.
    """
    db = tmp_path / "visionset.db"
    store = _initialized(db)
    with store.engine.begin() as connection:
        connection.execute(text("alter table source add column invented_later varchar"))
    store.close()

    reopened = SqliteMetadataStore(db)
    reopened.initialize()
    reopened.close()


def test_a_file_stamped_ahead_is_refused_for_being_ahead_and_not_for_its_schema(
    tmp_path: Path,
) -> None:
    """Order matters: the stated difference is answered before the unstated one.

    A file from a later build is both newer *and* likely to be missing nothing —
    but if it were missing something, the useful answer is still that it is
    newer, because that is the one the holder can act on.
    """
    db = tmp_path / "visionset.db"
    store = _initialized(db)
    with store.engine.begin() as connection:
        connection.execute(
            text("update _visionset_meta set format_version = :ahead"),
            {"ahead": HEAD_FORMAT + 1},
        )
        connection.execute(text("alter table source drop column display_name"))
    store.close()

    reopened = SqliteMetadataStore(db)
    with pytest.raises(WorkspaceFormatTooNew):
        reopened.initialize()
    reopened.close()


def test_the_refusal_does_not_pretend_the_file_is_damaged() -> None:
    """A valid database of a different generation is not a corrupt one.

    Catching ``WorkspaceCorrupt`` must not catch this: its docstring sends the
    reader to look at the file and the disk, and here there is nothing wrong
    with either.
    """
    assert not issubclass(WorkspaceSchemaMismatch, WorkspaceCorrupt)
    assert not issubclass(WorkspaceSchemaMismatch, WorkspaceFormatTooNew)


def test_a_fresh_file_is_not_refused_by_the_check_that_guards_the_stale_one(
    tmp_path: Path,
) -> None:
    """The tripwire runs on every open, including the one that just created it.

    Worth its own test rather than riding on the rest of the suite: the check
    compares reflection against ``_tables``, so a disagreement between the two
    would fail *every* workspace this build creates, and the failure should say
    so here rather than everywhere.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    store.initialize()
    assert store.format_version == HEAD_FORMAT
    store.close()


# --- what migration 3 can and cannot know -----------------------------------
#
# An annotation records only its `asset_id`; a job records which assets it
# carries. So "which round produced this label" is answerable exactly when the
# asset belongs to one job, and unanswerable when it belongs to two — because the
# schema never recorded it, not because the migration is lazy. The backfill sets
# a value only in the first case, and these are the two halves of that claim.


def _annotated_at_generation_one(path: Path, jobs_per_asset: int) -> None:
    """A generation-1 file holding one annotation whose asset sits in N jobs."""
    _at_generation_one(path)
    store = SqliteMetadataStore(path)
    with store.engine.begin() as connection:
        # Dependency order, because `PRAGMA foreign_keys = ON` is set on every
        # connection this store opens — a row inserted before its parent is a
        # constraint failure rather than a row.
        for statement in (
            "insert into workspace (id, name) values ('w', 'ws')",
            "insert into project (id, workspace_id, name, description) "
            "values ('p', 'w', 'highway', null)",
            "insert into asset (id, project_id, modality, content_hash, uri) "
            "values ('a', 'p', 'image', 'deadbeef', '/tmp/a.png')",
            "insert into batch (id, project_id, name, state) "
            "values ('b', 'p', 'first', 'in_annotation')",
            "insert into task_group (id, batch_id, name) values ('g', 'b', 'first_round')",
            "insert into annotation "
            "(id, asset_id, label_class, schema_version, geometry, provenance, attributes) "
            "values ('n', 'a', 'sign', 1, '{}', 'human', '{}')",
        ):
            connection.execute(text(statement))
        for index in range(jobs_per_asset):
            connection.execute(
                text(
                    "insert into annotation_job (id, task_group_id, state) "
                    f"values ('j{index}', 'g', 'in_progress')"
                )
            )
            connection.execute(
                text(
                    "insert into annotation_job_asset (job_id, asset_id, progress, position) "
                    f"values ('j{index}', 'a', 'annotated', 0)"
                )
            )
    store.close()


def _job_of(store: SqliteMetadataStore, annotation_id: str) -> str | None:
    with store.engine.connect() as connection:
        return connection.execute(
            text("select job_id from annotation where id = :id"), {"id": annotation_id}
        ).scalar_one()


def test_the_backfill_attributes_a_label_whose_asset_belongs_to_one_job(tmp_path: Path) -> None:
    path = tmp_path / "one.db"
    _annotated_at_generation_one(path, jobs_per_asset=1)

    store = SqliteMetadataStore(path)
    store.initialize()

    assert _job_of(store, "n") == "j0"
    store.close()


def test_the_backfill_leaves_an_ambiguous_label_alone_rather_than_guessing(tmp_path: Path) -> None:
    """Two jobs over one asset: the schema never said which, so neither does this.

    Writing "the first one we found" would put a confident wrong answer where an
    honest absent one belongs, and no reader downstream could tell which it had.
    """
    path = tmp_path / "two.db"
    _annotated_at_generation_one(path, jobs_per_asset=2)

    store = SqliteMetadataStore(path)
    store.initialize()

    assert _job_of(store, "n") is None
    store.close()


def test_a_second_run_does_not_overwrite_an_attribution_already_there(tmp_path: Path) -> None:
    """The ``job_id IS NULL`` guard, which is what makes re-running safe.

    Migration 1 is ``create_all`` of the frozen metadata, so a fresh database
    already carries the column and then runs this migration anyway — and a
    service may have written a value the migration must not touch.
    """
    path = tmp_path / "again.db"
    _annotated_at_generation_one(path, jobs_per_asset=1)
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("update annotation set job_id = 'chosen' where id = 'n'"))
        _unmanage(connection)
        connection.execute(text(f"update {META_TABLE} set format_version = 1"))
    store.close()

    reopened = SqliteMetadataStore(path)
    reopened.initialize()

    assert _job_of(reopened, "n") == "chosen"
    reopened.close()


def test_schema_provenance_starts_null_because_nothing_recorded_who_published(
    tmp_path: Path,
) -> None:
    """Migration 5 backfills nothing, and unlike migration 3 there is nothing it could.

    Migration 3 can attribute a label because ``annotation_job_asset`` recorded
    enough to answer it in the unambiguous case. Nothing anywhere recorded which
    surface published a schema version, so every pre-existing version stays NULL
    — which the domain reads as "nobody said" rather than as a third kind.

    Worth its own test rather than riding on the schema comparison above: that one
    proves the *column* arrives, and this proves the migration does not invent a
    value for the rows that were already there.
    """
    path = tmp_path / "provenance.db"
    _at_generation_one(path)
    store = SqliteMetadataStore(path)
    with store.engine.begin() as connection:
        for statement in (
            "insert into workspace (id, name) values ('w', 'ws')",
            "insert into project (id, workspace_id, name, description) "
            "values ('p', 'w', 'highway', null)",
            "insert into annotation_schema (id, project_id, version, classes) "
            "values ('s', 'p', 1, '[]')",
        ):
            connection.execute(text(statement))
    store.close()

    reopened = SqliteMetadataStore(path)
    reopened.initialize()

    with reopened.engine.connect() as connection:
        assert (
            connection.execute(
                text("select provenance from annotation_schema where id = 's'")
            ).scalar_one()
            is None
        )
    reopened.close()


def test_batch_lineage_starts_null_because_nothing_was_a_correction_of_anything(
    tmp_path: Path,
) -> None:
    """Migration 2 backfills nothing, and that is a fact rather than a shortcut."""
    path = tmp_path / "lineage.db"
    _at_generation_one(path)
    store = SqliteMetadataStore(path)
    with store.engine.begin() as connection:
        for statement in (
            "insert into workspace (id, name) values ('w', 'ws')",
            "insert into project (id, workspace_id, name, description) "
            "values ('p', 'w', 'highway', null)",
            "insert into batch (id, project_id, name, state) values ('b', 'p', 'first', 'draft')",
        ):
            connection.execute(text(statement))
    store.close()

    reopened = SqliteMetadataStore(path)
    reopened.initialize()

    with reopened.engine.connect() as connection:
        assert (
            connection.execute(
                text("select parent_batch_id from batch where id = 'b'")
            ).scalar_one()
            is None
        )
    reopened.close()


def _at_generation_eighteen(path: Path) -> None:
    """A file the way a workspace created before migration 19 would look.

    Migration 19 creates *tables*, so the undo is dropping them rather than
    dropping columns — and unlike migration 4, which the helper above leaves
    alone, this pair is worth undoing: they are the whole of what the migration
    does, so a file that still carries them exercises nothing at all.
    """
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("DROP TABLE video_import_frame"))
        connection.execute(text("DROP TABLE video_import"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 18"))
    store.close()


def test_a_generation_eighteen_file_gains_the_video_import_tables(tmp_path: Path) -> None:
    """Migration 19 exercised for real, against a file that genuinely lacks them."""
    old = tmp_path / "old.db"
    _at_generation_eighteen(old)
    stale = SqliteMetadataStore(old)
    with stale.engine.connect() as connection:
        assert "video_import" not in set(inspect(connection).get_table_names())
    stale.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    with migrated.engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())
    assert {"video_import", "video_import_frame"} <= tables
    migrated.close()


def test_a_migrated_nineteen_file_matches_a_fresh_one(tmp_path: Path) -> None:
    """The ``create_all`` path and the migration path emit the same two tables."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = {sql for sql in _schema(fresh) if "video_import" in sql}
    fresh.close()

    old = tmp_path / "old.db"
    _at_generation_eighteen(old)
    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert {sql for sql in _schema(migrated) if "video_import" in sql} == expected
    migrated.close()


def test_the_staged_frame_ordinal_is_unique_per_import(tmp_path: Path) -> None:
    """The constraint that makes ``received_frame_count`` reconcilable.

    Without it a lost race between two appends at one ordinal stages the frame
    twice, and the session's count is a number nothing can check.
    """
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at, capture_params)"
                " values ('s', 'p', 'image_directory', '/x', '2026-01-01T00:00:00+00:00', '{}')"
            )
        )
        connection.execute(
            text(
                "insert into video_import (id, project_id, source_id, state,"
                " expected_frame_count, received_frame_count, started_at, updated_at)"
                " values ('i', 'p', 's', 'open', 2, 0,"
                " '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
            )
        )
        connection.execute(
            text(
                "insert into video_import_frame (id, import_id, ordinal, requested_timestamp,"
                " content_hash, width, height, image_format)"
                f" values ('f1', 'i', 0, 0.0, '{'a' * 64}', 16, 12, 'png')"
            )
        )
    with pytest.raises(IntegrityError), store.engine.begin() as connection:
        connection.execute(
            text(
                "insert into video_import_frame (id, import_id, ordinal, requested_timestamp,"
                " content_hash, width, height, image_format)"
                f" values ('f2', 'i', 0, 0.0, '{'b' * 64}', 16, 12, 'png')"
            )
        )
    store.close()


def test_the_new_provenance_fields_leave_the_origin_index_alone(tmp_path: Path) -> None:
    """``policy_version`` and ``materializer`` are not index terms, and must not become one.

    The pair below differs only in those two keys and in nothing the index
    reads, so the origin is the same origin and the second insert must be
    refused. That is the claim worth pinning: adding keys to ``source.video``
    is safe exactly while ``json_extract`` of the three cut parameters is
    unchanged, and this is what would fail if a future key were quietly added
    to the index instead.
    """
    base = (
        '{{"metadata": {{"width": 64, "height": 48, "fps": 10.0,'
        ' "duration_seconds": 2.0, "codec": "h264"}}, "extraction_fps": 1.0{extra}}}'
    )
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s1', 'p', 'video', 'video-import:one',"
                f" '2026-01-01T00:00:00+00:00', '{{}}', '{base.format(extra='')}')"
            )
        )
    with pytest.raises(IntegrityError), store.engine.begin() as connection:
        connection.execute(
            text(
                "insert into source (id, project_id, kind, path, registered_at,"
                " capture_params, video) values ('s2', 'p', 'video', 'video-import:one',"
                " '2026-01-02T00:00:00+00:00', '{}', '"
                + base.format(extra=', "policy_version": 1, "materializer": "mediabunny/1.56.1"')
                + "')"
            )
        )
    store.close()


_CLIP = (
    '{"metadata": {"width": 64, "height": 48, "fps": 10.0,'
    ' "duration_seconds": 4.0, "codec": "h264"}, "extraction_fps": 1.0}'
)


def _at_generation_twenty_three(path: Path) -> SqliteMetadataStore:
    """A file the way a workspace created before migration 24 would look."""
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("DROP TABLE track_observation"))
        connection.execute(text("DROP TABLE track"))
        connection.execute(text("DROP TABLE frame_occurrence"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 23"))
    return store


def _insert_source(connection: Connection, source_id: str, kind: str, path: str) -> None:
    connection.execute(
        text(
            "insert into source (id, project_id, kind, path, registered_at, capture_params,"
            " video) values (:id, :p, :kind, :path, '2026-01-01T00:00:00+00:00', '{}', :video)"
        ),
        {
            "id": source_id,
            "p": "p",
            "kind": kind,
            "path": path,
            "video": _CLIP if kind == "video" else None,
        },
    )


def _insert_asset(
    connection: Connection,
    asset_id: str,
    source_id: str,
    uri: str,
    frame: tuple[int, float] | None,
) -> None:
    connection.execute(
        text(
            "insert into asset (id, project_id, modality, content_hash, uri, source_id,"
            " frame_index, frame_timestamp)"
            " values (:id, 'p', 'image', :hash, :uri, :source, :index, :ts)"
        ),
        {
            "id": asset_id,
            "hash": asset_id * 2,
            "uri": uri,
            "source": source_id,
            "index": None if frame is None else frame[0],
            "ts": None if frame is None else frame[1],
        },
    )


def test_a_generation_23_file_backfills_one_occurrence_per_first_seen_frame(
    tmp_path: Path,
) -> None:
    """Migration 24: video frames gain their recorded position, and nothing is invented.

    Clip one extracted frames 0, 1 and 2, and frame 2 deduplicated onto frame
    0's asset, so the file never recorded position 2: it stays absent. Two
    animations in one image directory share frame 0 and are not a sequence.
    """
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    clip, other, folder = uuid4().hex, uuid4().hex, uuid4().hex
    first, second, later = uuid4().hex, uuid4().hex, uuid4().hex
    store = _at_generation_twenty_three(tmp_path / "old.db")
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        _insert_source(connection, clip, "video", "video-import:one")
        _insert_source(connection, other, "video", "video-import:two")
        _insert_source(connection, folder, "image_directory", "/rig")
        _insert_asset(connection, first, clip, "video-import:one#frame=0", (0, 0.0))
        _insert_asset(connection, second, clip, "video-import:one#frame=1", (1, 0.98))
        _insert_asset(connection, later, other, "video-import:two#frame=3", (3, 3.0))
        _insert_asset(connection, uuid4().hex, folder, "/rig/a.gif#frame=0", (0, 0.0))
        _insert_asset(connection, uuid4().hex, folder, "/rig/b.gif#frame=0", (0, 0.0))
        _insert_asset(connection, uuid4().hex, folder, "/rig/c.png", None)
    store.close()

    migrated = SqliteMetadataStore(tmp_path / "old.db")
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[23].name == "frame_occurrences"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        found = {
            name: [
                (o.position, o.timestamp, o.asset_id.hex)
                for o in sorted(uow.frame_occurrences.list(UUID(sid)), key=lambda o: o.position)
            ]
            for name, sid in (("clip", clip), ("other", other), ("folder", folder))
        }
    assert found == {
        "clip": [(0, 0.0, first), (1, 0.98, second)],
        "other": [(3, 3.0, later)],
        "folder": [],
    }

    with migrated.engine.begin() as connection:
        MIGRATIONS[23].upgrade(connection)
        count = connection.execute(text("select count(*) from frame_occurrence")).scalar_one()
    assert count == 3
    migrated.close()


def test_a_backfill_keeps_the_lowest_rowid_and_ignores_a_cross_project_asset(
    tmp_path: Path,
) -> None:
    clip, stray = uuid4().hex, uuid4().hex
    winner, loser = uuid4().hex, uuid4().hex
    store = _at_generation_twenty_three(tmp_path / "old.db")
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        for project in ("p", "q"):
            connection.execute(
                text("insert into project (id, workspace_id, name) values (:p, 'w', :p)"),
                {"p": project},
            )
        _insert_source(connection, clip, "video", "video-import:one")
        _insert_asset(connection, winner, clip, "video-import:one#frame=0", (0, 0.0))
        _insert_asset(connection, loser, clip, "video-import:one#frame=0", (0, 5.0))
        _insert_asset(connection, stray, clip, "video-import:one#frame=7", (7, 7.0))
        connection.execute(text("update asset set project_id = 'q' where id = :id"), {"id": stray})
    store.close()

    migrated = SqliteMetadataStore(tmp_path / "old.db")
    migrated.initialize()
    with migrated.unit_of_work() as uow:
        found = [
            (o.position, o.timestamp, o.asset_id.hex)
            for o in uow.frame_occurrences.list(UUID(clip))
        ]
    assert found == [(0, 0.0, winner)]
    migrated.close()


def test_a_source_position_holds_one_occurrence(tmp_path: Path) -> None:
    store = SqliteMetadataStore(tmp_path / "visionset.db")
    store.initialize()
    clip, asset = uuid4(), uuid4()
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        _insert_source(connection, clip.hex, "video", "video-import:one")
        _insert_asset(connection, asset.hex, clip.hex, "video-import:one#frame=0", (0, 0.0))
    with store.unit_of_work() as uow:
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=0, timestamp=0.0, asset_id=asset)
        )
    with pytest.raises(ConstraintViolated), store.unit_of_work() as uow:
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=0, timestamp=0.0, asset_id=asset)
        )
    with store.unit_of_work() as uow:
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=1, timestamp=1.0, asset_id=asset)
        )
        assert len(uow.frame_occurrences.list(clip)) == 2
    store.close()


def test_a_generation_24_file_gains_empty_track_tables_and_keeps_its_occurrences(
    tmp_path: Path,
) -> None:
    """Migration 25: ``track`` and ``track_observation`` arrive empty, nothing is backfilled."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    clip, asset = uuid4(), uuid4()
    store = SqliteMetadataStore(tmp_path / "old.db")
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("DROP TABLE track_observation"))
        connection.execute(text("DROP TABLE track"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 24"))
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        _insert_source(connection, clip.hex, "video", "video-import:one")
        _insert_asset(connection, asset.hex, clip.hex, "video-import:one#frame=0", (0, 0.0))
    with store.unit_of_work() as uow:
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=0, timestamp=0.0, asset_id=asset)
        )
    store.close()

    migrated = SqliteMetadataStore(tmp_path / "old.db")
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[24].name == "tracks"
    assert _schema(migrated) == expected
    assert ("source_id", "external_id") in _unique_index_columns(migrated, "track")
    assert {("track_id", "occurrence_id"), ("annotation_id",)} <= _unique_index_columns(
        migrated, "track_observation"
    )
    with migrated.unit_of_work() as uow:
        assert uow.tracks.list() == []
        assert [o.asset_id for o in uow.frame_occurrences.list(clip)] == [asset]
    with migrated.unit_of_work() as uow:
        uow.tracks.add(Track(source_id=clip, label_class="car"))
    with migrated.engine.begin() as connection:
        MIGRATIONS[24].upgrade(connection)
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        assert [t.label_class for t in uow.tracks.list(clip)] == ["car"]
    migrated.close()


def _at_generation_twenty_five(path: Path) -> SqliteMetadataStore:
    """A file whose ``frame_occurrence.timestamp`` is ``NOT NULL``, as before migration 26."""
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        found = connection.execute(
            text("select type, sql from sqlite_master where tbl_name = 'frame_occurrence'")
        ).all()
        table = next(sql for kind, sql in found if kind == "table")
        indexes = [sql for kind, sql in found if kind == "index" and sql is not None]
        assert "timestamp FLOAT," in table
        connection.execute(text("DROP TABLE track_observation"))
        connection.execute(text("DROP TABLE frame_occurrence"))
        connection.execute(text(table.replace("timestamp FLOAT,", "timestamp FLOAT NOT NULL,")))
        for index in indexes:
            connection.execute(text(index))
        Base.metadata.tables["track_observation"].create(connection)
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 25"))
    return store


def test_a_generation_25_file_allows_unknown_timing_and_keeps_every_row(tmp_path: Path) -> None:
    """Migration 26 rebuilds ``frame_occurrence`` without cascading to ``track_observation``.

    A ``0`` written before the migration stays a ``0``: nothing tells it from a
    recorded one.
    """
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    clip, first, second = uuid4(), uuid4(), uuid4()
    store = _at_generation_twenty_five(tmp_path / "old.db")
    assert _schema(store) != expected
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        _insert_source(connection, clip.hex, "image_sequence", "image-sequence-import:x")
        _insert_asset(connection, first.hex, clip.hex, "/seq/a.png", None)
        _insert_asset(connection, second.hex, clip.hex, "/seq/b.png", None)
    with store.unit_of_work() as uow:
        at_zero, later = uow.frame_occurrences.add_many(
            [
                FrameOccurrence(source_id=clip, position=0, timestamp=0.0, asset_id=first),
                FrameOccurrence(source_id=clip, position=2, timestamp=0.98, asset_id=second),
            ]
        )
        track = uow.tracks.add(Track(source_id=clip, label_class="car"))
        annotation = uow.annotations.add(
            Annotation(
                asset_id=second,
                label_class="car",
                schema_version=1,
                geometry=BboxGeometry(x=1, y=1, width=2, height=2),
                provenance="human",
            )
        )
        observation = uow.track_observations.add(
            TrackObservation(track_id=track.id, occurrence_id=later.id, annotation_id=annotation.id)
        )
    store.close()

    migrated = SqliteMetadataStore(tmp_path / "old.db")
    migrated.initialize()
    assert migrated.format_version == HEAD_FORMAT
    assert MIGRATIONS[25].name == "unknown_frame_timing"
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        assert [(o.id, o.position, o.timestamp) for o in uow.frame_occurrences.list(clip)] == [
            (at_zero.id, 0, 0.0),
            (later.id, 2, 0.98),
        ]
        assert uow.track_observations.list(track.id) == [observation]
        uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=1, timestamp=None, asset_id=first)
        )
    with migrated.engine.begin() as connection:
        MIGRATIONS[25].upgrade(connection)
    assert _schema(migrated) == expected
    with migrated.unit_of_work() as uow:
        timing = {o.position: o.timestamp for o in uow.frame_occurrences.list(clip)}
        assert timing == {0: 0.0, 1: None, 2: 0.98}
        assert uow.track_observations.list(track.id) == [observation]
    migrated.close()


def test_migration_26_failing_after_its_drops_rolls_back_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clip, asset = uuid4(), uuid4()
    store = _at_generation_twenty_five(tmp_path / "old.db")
    with store.engine.begin() as connection:
        connection.execute(text("insert into workspace (id, name) values ('w', 'ws')"))
        connection.execute(
            text("insert into project (id, workspace_id, name) values ('p', 'w', 'clips')")
        )
        _insert_source(connection, clip.hex, "image_sequence", "image-sequence-import:x")
        _insert_asset(connection, asset.hex, clip.hex, "/seq/a.png", None)
    with store.unit_of_work() as uow:
        occurrence = uow.frame_occurrences.add(
            FrameOccurrence(source_id=clip, position=0, timestamp=0.5, asset_id=asset)
        )
        track = uow.tracks.add(Track(source_id=clip, label_class="car"))
        annotation = uow.annotations.add(
            Annotation(
                asset_id=asset,
                label_class="car",
                schema_version=1,
                geometry=BboxGeometry(x=1, y=1, width=2, height=2),
                provenance="human",
            )
        )
        observation = uow.track_observations.add(
            TrackObservation(
                track_id=track.id, occurrence_id=occurrence.id, annotation_id=annotation.id
            )
        )
    store.close()
    before = _schema(SqliteMetadataStore(tmp_path / "old.db"))

    def failing(connection: Connection, name: str) -> None:
        raise RuntimeError(f"simulated failure restoring {name}")

    monkeypatch.setattr(migrations, "_restore", failing)
    failed = SqliteMetadataStore(tmp_path / "old.db")
    with pytest.raises(RuntimeError, match="simulated failure"):
        failed.initialize()
    failed.close()
    monkeypatch.undo()

    with _writing(tmp_path / "old.db") as connection:
        stamped = connection.execute(text(f"select format_version from {META_TABLE}")).scalar_one()
        counted = [
            connection.execute(text(f"select count(*) from {name}")).scalar_one()
            for name in ("frame_occurrence", "track_observation")
        ]
    assert (stamped, counted) == (25, [1, 1])
    assert _schema(SqliteMetadataStore(tmp_path / "old.db")) == before

    retried = SqliteMetadataStore(tmp_path / "old.db")
    retried.initialize()
    assert retried.format_version == HEAD_FORMAT
    with retried.unit_of_work() as uow:
        assert [o.timestamp for o in uow.frame_occurrences.list(clip)] == [0.5]
        assert uow.track_observations.list(track.id) == [observation]
    retried.close()


def test_a_generation_33_record_reads_back_as_a_single_model_after_migration_34(
    tmp_path: Path,
) -> None:
    """Migration 34 adds ``components`` as NULL: an old record is a single model."""
    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE inference_provenance DROP COLUMN components"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 33"))
        connection.execute(
            text(
                "insert into inference_provenance (id, model_id, model_revision, runtime)"
                " values (:i, 'acme/sam', 'r1', 'sam')"
            ),
            {"i": uuid4().hex},
        )
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[33].name == "inference_components"
    with migrated.engine.connect() as connection:
        (components,) = connection.execute(
            text("select components from inference_provenance")
        ).one()
    assert components is None
    migrated.close()


def test_a_generation_37_label_reads_back_with_no_derivation_after_migration_38(
    tmp_path: Path,
) -> None:
    """Migration 38 adds ``derivation`` as NULL: an older label records none."""
    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    ids = {k: uuid4().hex for k in ("w", "p", "a", "n")}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE annotation DROP COLUMN derivation"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 37"))
        for statement in (
            "insert into workspace (id, name) values (:w, 'ws')",
            "insert into project (id, workspace_id, name) values (:p, :w, 'rig')",
            "insert into asset (id, project_id, modality, content_hash, uri)"
            " values (:a, :p, 'image', 'deadbeef', '/rig/a.png')",
            "insert into annotation (id, asset_id, label_class, schema_version, geometry,"
            " provenance) values (:n, :a, 'car', 1,"
            ' \'{"type": "bbox", "x": 1, "y": 2, "width": 3, "height": 4}\', \'human\')',
        ):
            connection.execute(text(statement), ids)
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[37].name == "annotation_derivation"
    assert migrated.format_version == HEAD_FORMAT
    with migrated.unit_of_work() as uow:
        (label,) = uow.annotations.list(UUID(ids["a"]))
    assert (label.provenance, label.derivation) == ("human", None)
    migrated.close()


def _live_pre_label(connection: Connection, row_id: str, job: str, state: str, at: str) -> None:
    connection.execute(
        text(
            "insert into job (id, type, payload, state, idempotent, processed, failures, result,"
            " cancel_requested, attempt, created_at)"
            " values (:id, 'annotation.pre_label', :payload, :state, 1, 0, '[]', '{}', 0, 0, :at)"
        ),
        {"id": row_id, "payload": json.dumps({"annotation_job_id": job}), "state": state, "at": at},
    )


def test_migration_35_keeps_one_live_pre_label_run_per_job_and_then_refuses_a_second(
    tmp_path: Path,
) -> None:
    """Duplicates an inline run could leave are settled, then the index has teeth."""
    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("DROP INDEX uq_job_live_pre_label"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 34"))
        _live_pre_label(connection, "q-old", "job-a", "queued", "2026-01-01T00:00:00+00:00")
        _live_pre_label(connection, "r-new", "job-a", "running", "2026-01-02T00:00:00+00:00")
        _live_pre_label(connection, "q-new", "job-a", "queued", "2026-01-03T00:00:00+00:00")
        _live_pre_label(connection, "q-other", "job-b", "queued", "2026-01-01T00:00:00+00:00")
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[34].name == "live_pre_label_run"
    with migrated.engine.connect() as connection:
        states = dict(connection.execute(text("select id, state from job")).all())
    assert states == {
        "r-new": "running",
        "q-old": "cancelled",
        "q-new": "cancelled",
        "q-other": "queued",
    }
    with pytest.raises(IntegrityError), migrated.engine.begin() as connection:
        _live_pre_label(connection, "again", "job-b", "running", "2026-01-04T00:00:00+00:00")
    with migrated.engine.begin() as connection:
        connection.execute(text("update job set state = 'succeeded' where id = 'q-other'"))
        _live_pre_label(connection, "after", "job-b", "queued", "2026-01-05T00:00:00+00:00")
    migrated.close()


def _at_generation_thirty_five(path: Path) -> None:
    """A file as it was before migration 36: no ``asset_depth`` table."""
    store = SqliteMetadataStore(path)
    store.initialize()
    with store.engine.begin() as connection:
        connection.execute(text("DROP TABLE asset_depth"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 35"))
    store.close()


def test_a_generation_35_file_gains_an_empty_depth_table_that_matches_a_fresh_one(
    tmp_path: Path,
) -> None:
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    _at_generation_thirty_five(old)
    stale = SqliteMetadataStore(old)
    with stale.engine.connect() as connection:
        assert "asset_depth" not in set(inspect(connection).get_table_names())
    stale.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[35].name == "asset_depth"
    assert migrated.format_version == HEAD_FORMAT
    assert _schema(migrated) == expected
    with migrated.engine.connect() as connection:
        assert connection.execute(text("select count(*) from asset_depth")).scalar_one() == 0
    migrated.close()

    with _writing(old) as connection:
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 35"))
    again = SqliteMetadataStore(old)
    again.initialize()
    assert _schema(again) == expected
    again.close()


_TIPS: Final = "google/tipsv2-b14-dpt@da81b552538c453432e7a1efea39737c89580424"


def test_a_generation_36_file_records_each_depth_map_origin_from_its_source(
    tmp_path: Path,
) -> None:
    """Migration 37: a model-and-revision source was an estimate; every other map was supplied."""
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    sources = {
        "estimate": _TIPS,
        "short_revision": "some/model@main",
        "lidar": "lidar-front",
        "unnamed": None,
        "typed_at": "rig@" + "A" * 40,
    }
    assets = {name: uuid4().hex for name in sources}
    with store.engine.begin() as connection:
        connection.execute(text("ALTER TABLE asset_depth DROP COLUMN origin"))
        connection.execute(text("ALTER TABLE release DROP COLUMN excluded_estimated_depth_count"))
        connection.execute(text("PRAGMA foreign_keys = OFF"))
        for name, source in sources.items():
            connection.execute(
                text(
                    "insert into asset_depth (asset_id, content_hash, width, height,"
                    " valid_pixel_count, min_depth_m, max_depth_m, source, created_at)"
                    " values (:a, :h, 2, 2, 0, null, null, :s, '2026-12-10T00:00:00+00:00')"
                ),
                {"a": assets[name], "h": "d" * 64, "s": source},
            )
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 36"))
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[36].name == "depth_origin"
    assert migrated.format_version == HEAD_FORMAT
    assert _schema(migrated) == expected
    with migrated.engine.connect() as connection:
        found = {
            asset_id: origin
            for asset_id, origin in connection.execute(
                text("select asset_id, origin from asset_depth")
            )
        }
    assert {name: found[assets[name]] for name in sources} == {
        "estimate": "estimated",
        "short_revision": "imported",
        "lidar": "imported",
        "unnamed": "imported",
        "typed_at": "imported",
    }
    with migrated.engine.begin() as connection:
        connection.execute(
            text("update asset_depth set origin = 'measured' where asset_id = :a"),
            {"a": assets["lidar"]},
        )
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 36"))
    migrated.close()

    again = SqliteMetadataStore(old)
    again.initialize()
    with again.engine.connect() as connection:
        lidar = connection.execute(
            text("select origin from asset_depth where asset_id = :a"),
            {"a": assets["lidar"]},
        ).scalar_one()
    assert lidar == "measured"
    again.close()


def test_a_generation_38_file_gains_an_empty_embedding_table_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    asset_id = uuid4().hex
    with store.engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys = OFF"))
        connection.execute(
            text(
                "insert into asset_depth (asset_id, content_hash, width, height,"
                " valid_pixel_count, min_depth_m, max_depth_m, source, origin, created_at)"
                " values (:a, :h, 2, 2, 0, null, null, null, 'imported',"
                " '2026-12-10T00:00:00+00:00')"
            ),
            {"a": asset_id, "h": "d" * 64},
        )
        connection.execute(text("DROP TABLE asset_embedding"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 37"))
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[38].name == "asset_embedding"
    assert FORMAT_VERSION == 40
    assert migrated.format_version == HEAD_FORMAT
    assert _schema(migrated) == expected
    with migrated.engine.connect() as connection:
        assert connection.execute(text("select count(*) from asset_embedding")).scalar_one() == 0
        kept = connection.execute(text("select asset_id from asset_depth")).scalar_one()
    assert kept == asset_id
    migrated.close()

    with _writing(old) as connection:
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 37"))
    again = SqliteMetadataStore(old)
    again.initialize()
    assert _schema(again) == expected
    again.close()


def test_a_generation_39_file_gains_an_empty_example_bank_table_and_keeps_its_rows(
    tmp_path: Path,
) -> None:
    fresh = SqliteMetadataStore(tmp_path / "fresh.db")
    fresh.initialize()
    expected = _schema(fresh)
    fresh.close()

    old = tmp_path / "old.db"
    store = SqliteMetadataStore(old)
    store.initialize()
    asset_id = uuid4().hex
    with store.engine.begin() as connection:
        connection.execute(text("PRAGMA foreign_keys = OFF"))
        connection.execute(
            text(
                "insert into asset_embedding (key, asset_id, kind, annotation_id, occurrence_id,"
                " model_id, revision, preprocessing_hash, dimension, content_hash, created_at)"
                " values (:k, :a, 'asset', null, null, 'm', :r, 'p', 4, :h,"
                " '2026-12-10T00:00:00+00:00')"
            ),
            {"k": "k" * 64, "a": asset_id, "r": "a" * 40, "h": "d" * 64},
        )
        connection.execute(text("DROP TABLE class_example_bank_entry"))
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 39"))
    store.close()

    migrated = SqliteMetadataStore(old)
    migrated.initialize()
    assert MIGRATIONS[39].name == "class_example_bank_entry"
    assert FORMAT_VERSION == 40
    assert migrated.format_version == HEAD_FORMAT
    assert _schema(migrated) == expected
    with migrated.engine.connect() as connection:
        count = connection.execute(text("select count(*) from class_example_bank_entry"))
        assert count.scalar_one() == 0
        kept = connection.execute(text("select asset_id from asset_embedding")).scalar_one()
    assert kept == asset_id
    migrated.close()

    with _writing(old) as connection:
        _unmanage(connection)
        connection.execute(text(f"UPDATE {META_TABLE} SET format_version = 39"))
    again = SqliteMetadataStore(old)
    again.initialize()
    assert _schema(again) == expected
    again.close()
