"""The storage schema baseline, and the mechanism that carries it forward.

One workspace is one SQLite file, and a ``format_version`` stored inside that
file says which generation of the schema it holds. Opening a workspace runs
whatever is missing. There is no alembic here — a local-first, single-file,
single-writer store does not need a migration framework, and ``format_version``
would then have to be kept in sync with a second ledger by hand.

**Generation 1 is the baseline; everything after it is an ordinary migration.**
``_legacy_tables`` is generation 1, a frozen copy of what ``_tables`` declared
when this chain froze at its last entry, and a fresh database is created directly
at it. The three rules below hold for every entry appended before the freeze.

**The chain is frozen.** No entry is appended or edited: every later schema or
data change is an Alembic revision under ``revisions/``. The schema these
migrations build comes from ``_legacy_tables``, never ``_tables``, so a change
there cannot change it. Their data backfills still call live domain code.

**There are no downgrade paths, deliberately.** Nothing here walks a file
backwards and the tests no longer do either. A downgrade is a compatibility
promise, and a promise is owed to somebody: it comes back when there is a
published release whose files this build has to keep opening, and not before.

**No migration is added or edited.** The baseline revision maps to the format
after the last one, so an appended entry would claim that revision's format,
and a test refuses it; a workspace already stamped at a version never runs it
again. ``FORMAT_VERSION`` is derived from the list.

Three rules held while the chain grew, plus a fourth in the tests: a migration that adds a
**column** must also have that column dropped in
``tests/kernel/test_migrations.py``'s ``_at_generation_one``, or it finds the
column already present, returns early, and the fresh-versus-migrated comparison
passes while exercising nothing.

* **Every migration after the first must be idempotent.** Migration 1 is
  ``create_all`` of the whole generation-L metadata, so a fresh database already
  holds what every later migration adds. A later migration therefore exists only
  for already-stamped databases, and yet it still runs against the fresh one
  that already carries its change — hence ``checkfirst`` / ``IF NOT EXISTS``,
  and hence sharing the one schema object with ``_legacy_tables`` rather than
  repeating the DDL. Note that SQLAlchemy cannot *reflect* a partial or
  expression-based index, so ``checkfirst`` reports one absent and re-issues a
  ``CREATE`` that then fails on every fresh database; those ask SQLite instead,
  through ``CreateIndex(..., if_not_exists=True)``.
* **A column arriving by ``ALTER`` is declared last on its row class**, because
  SQLite appends it — anywhere else the ``create_all`` path and the migration
  path emit different ``CREATE TABLE`` text.
* **A column carrying a foreign key cannot arrive by ``ALTER`` at all.** SQLite
  spells an added key inline on the column while ``create_all`` spells one as a
  table constraint; the two texts differ. Such a column needs a table rebuild —
  and under ``PRAGMA foreign_keys = ON``, which this store sets on every
  connection, ``DROP TABLE`` runs an implicit ``DELETE`` that cascades to
  children *silently*, so a rebuild has to count those first.

Migrations only run forward. A workspace stamped ahead of this build is
rejected (``WorkspaceFormatTooNew``) rather than silently downgraded.

**The rules above are checked rather than trusted.** With a single generation
every workspace carries the same ``format_version`` forever, so a file that
missed a change is stamped exactly like one that did not and the number cannot
tell them apart. Migration 1 will not repair it either: ``create_all`` leaves an
existing table as it found it, and it only runs while something is pending. Such
a file opens as current and fails at the first statement naming what it lacks,
deep inside a request — so ``SqliteMetadataStore.initialize`` compares the schema
it found against the one declared here and raises ``WorkspaceSchemaMismatch`` at
the door instead.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

from sqlalchemy import Connection, inspect, literal_column, select, text
from sqlalchemy.exc import NoSuchTableError, OperationalError
from sqlalchemy.schema import CreateColumn, CreateIndex

from visionset.kernel.adapters._legacy_tables import (
    LEGACY,
    PRE_LABEL_LIVE_UNIQUE,
    SOURCE_ORIGIN_UNIQUE,
)
from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    PRE_LABEL_JOB_TYPE,
    BackgroundJobState,
    ConnectionType,
    DepthOrigin,
    default_origin,
)
from visionset.kernel.errors import WorkspaceCorrupt, WorkspaceSchemaMismatch


@dataclass(frozen=True)
class Migration:
    """One schema generation: what it is called and how to get there."""

    version: int
    name: str
    upgrade: Callable[[Connection], None]


def _create_baseline_schema(connection: Connection) -> None:
    """Create every table, index and constraint that ``_legacy_tables`` declares.

    ``create_all`` is ``checkfirst`` by default, which is what makes running it
    against a file that already has the schema a no-op rather than an error.
    """
    LEGACY.create_all(connection)


def _add_column(connection: Connection, table: str, column: str) -> None:
    """Append a column a file does not have yet, compiled from its own definition.

    Idempotent by asking the file rather than by ``IF NOT EXISTS``, which SQLite
    has no spelling for on ``ADD COLUMN`` — that check *is* the idempotency the
    module docstring requires, and it matters because migration 1 is
    ``create_all`` of the generation-L metadata: a fresh database already carries
    every column below, and then runs this anyway.

    The DDL comes from the shared ``Column`` object through ``CreateColumn``,
    never hand-written, so the two creation paths cannot drift in type or
    nullability. What ``CreateColumn`` silently omits is a ``REFERENCES`` clause,
    which is why neither column here declares a foreign key — see their
    docstrings in ``_tables`` at the freeze.
    """
    if column in {found["name"] for found in inspect(connection).get_columns(table)}:
        return
    definition = CreateColumn(LEGACY.tables[table].columns[column]).compile(bind=connection.engine)
    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {definition}"))


def _add_batch_lineage(connection: Connection) -> None:
    """``batch.parent_batch_id``: which batch this one was cut from.

    **Nothing to backfill, and that is a fact rather than a shortcut.** NULL here
    means "not a correction of anything", which is true of every batch that has
    ever existed — correction batches do not exist yet. A backfill would have
    nothing to read and nothing to say.
    """
    _add_column(connection, "batch", "parent_batch_id")


def _add_annotation_provenance(connection: Connection) -> None:
    """``annotation.job_id``: which round of work produced this label.

    **The backfill is honest about what it cannot know.** An annotation records
    only its ``asset_id``, and a job records which assets it carries — so an
    annotation whose asset belongs to exactly one job can be attributed with
    certainty, and one whose asset is carried by two cannot be attributed at all.
    The second case is not rare in principle: nothing stops an asset sitting in
    several batches, and reconciling that is an open question (audit F14).

    So the ``UPDATE`` sets a value only where the count is exactly one, and
    leaves the ambiguous rows NULL. Writing "the first job we found" instead
    would put a confident wrong answer where an honest absent one belongs, and
    every reader downstream would have no way to tell which it had.

    Idempotent twice over: ``_add_column`` returns early on a file that has the
    column, and the ``UPDATE`` is guarded on ``job_id IS NULL`` so a re-run
    cannot overwrite an attribution a *service* has since written.
    """
    _add_column(connection, "annotation", "job_id")
    connection.execute(
        text(
            """
            UPDATE annotation
               SET job_id = (
                     SELECT aja.job_id
                       FROM annotation_job_asset AS aja
                      WHERE aja.asset_id = annotation.asset_id
                   )
             WHERE job_id IS NULL
               AND (
                     SELECT COUNT(*)
                       FROM annotation_job_asset AS aja
                      WHERE aja.asset_id = annotation.asset_id
                   ) = 1
            """
        )
    )


def _add_job_queue(connection: Connection) -> None:
    """``job``: the background executor's queue, created whole.

    **A table, not a column, and that is what makes this the easy kind of
    migration.** The third rule in the module docstring — a column carrying a
    foreign key cannot arrive by ``ALTER`` — never comes up, because ``JobRow``
    declares no key at all (see its own docstring for why that is a decision
    about what a job *is*, not a dodge around this rule).

    ``create_all`` restricted to the one table, rather than a bare
    ``LEGACY.create_all(connection)``: unrestricted it would also create
    anything else a *later* baseline happens to declare, which would let this
    migration silently do a future one's work on an old file. ``checkfirst`` is
    on by default and is this migration's idempotency — migration 1 is
    ``create_all`` of the generation-L metadata, so a fresh database already has
    this table and then runs this anyway.

    **Nothing to backfill.** A queue's contents are in-flight work, and a
    workspace written before the executor existed had none. The empty table is
    the honest starting state rather than a shortcut.
    """
    LEGACY.create_all(connection, tables=[LEGACY.tables["job"]])


def _add_schema_provenance(connection: Connection) -> None:
    """``annotation_schema.provenance``: which kind of work published a version.

    **Nothing to backfill, and unlike migration 3 there is nothing that *could*
    be.** Migration 3 could attribute a label because the schema recorded enough
    to answer it in the unambiguous case; here nothing anywhere records who
    published a version or from which surface. Every existing version therefore
    stays NULL, which the domain reads as "nobody said" rather than as a third
    kind — see ``SchemaProvenance``.

    Guessing was considered and is worse than absence: "a version with one class
    more than its predecessor was probably added while annotating" is a heuristic,
    and a history that groups versions on a guess would be confidently wrong about
    exactly the milestones a reader opened it to find.
    """
    _add_column(connection, "annotation_schema", "provenance")


def _add_inference_connections(connection: Connection) -> None:
    """``inference_connection``: where a model may be asked to predict.

    Migration 4's kind — a table created whole — so the rule about a key column
    never arriving by ``ALTER`` does not come up: ``InferenceConnectionRow``
    declares no foreign key at all, and its unique name index is created with the
    table rather than after it.

    ``create_all`` restricted to this one table, never a bare
    ``LEGACY.create_all``, for migration 4's reason: unrestricted it would
    also create whatever a *later* baseline happens to declare, letting this
    migration silently do a future one's work on an old file. ``checkfirst`` is on
    by default and is what makes a re-run a no-op.

    **Nothing to backfill.** A workspace that predates this table has no
    connections, which is exactly what an empty table says — and the product it
    describes is one where nothing predicts until somebody configures where.
    """
    LEGACY.create_all(connection, tables=[LEGACY.tables["inference_connection"]])


def _add_model_family(connection: Connection) -> None:
    """``inference_connection.model_family``: what kind of model this one is.

    **The backfill cannot happen here, and that is a layering fact rather than a
    shortcut.** The value is read from a model's own config, which sits in a
    Hugging Face cache that only ``visionset.inference`` knows how to
    address — and this module is in the kernel, which is forbidden from importing
    it. So every existing row starts NULL, meaning *nobody has looked yet*, and
    the look happens where the resolver already lives: at the next download, and
    on the first read of a connection that is set up (see
    ``visionset.inference.weights.with_families``).

    NULL is therefore the honest starting value rather than a gap. It is
    distinguishable from the empty string, which the resolver writes when it did
    look and the config declared nothing — so a row that has been asked and
    answered nothing is never asked again, and a row that has never been asked
    still will be.
    """
    _add_column(connection, "inference_connection", "model_family")


def _add_progress_touched(connection: Connection) -> None:
    """``annotation_job_asset.touched_at``: when somebody last worked this frame.

    **Nothing to backfill, and nothing that could be.** The value this column
    holds is a moment that was never recorded, so there is no other row, no
    derived field and no file timestamp to reconstruct it from — a workspace's
    entire history of who-worked-when begins at this migration. Every existing
    row therefore stays NULL, which reads as *nobody has touched this frame since
    the column existed* rather than as *nobody ever has*, and the summary's
    ranking is written to say exactly that: an untouched batch is ordered by the
    progress rule that came before, behind every batch that has a stamp.

    Migration 5's posture on ``annotation_schema.provenance``, for the same
    reason and with the same consequence — a NULL that converges to a real value
    as soon as somebody uses the workspace, and never lies in the meantime.
    """
    _add_column(connection, "annotation_job_asset", "touched_at")


def _add_job_assignee(connection: Connection) -> None:
    """``annotation_job.assignee``: who is working the job — a name, not an account.

    Nothing to backfill: no prior row ever recorded a person, so every existing
    job stays NULL, which reads as *unassigned* and never lies. Migration 8's
    posture on ``touched_at``, for the same reason.
    """
    _add_column(connection, "annotation_job", "assignee")


def _add_schema_drafts(connection: Connection) -> None:
    """``schema_draft``: the schema version a project is still writing.

    Migration 4's kind — a table created whole — so the rule about a key column
    never arriving by ``ALTER`` does not come up.

    **Nothing to backfill, and nothing that could be.** Before this table a draft
    existed only inside one browser tab's memory and was never written anywhere,
    so an existing workspace starts with none. The empty table is the honest
    starting state rather than a shortcut.
    """
    LEGACY.create_all(connection, tables=[LEGACY.tables["schema_draft"]])


def _add_provider_id(connection: Connection) -> None:
    """``inference_connection.provider_id``: which installed driver serves it.

    **Nothing is backfilled, and no guess is available to make.** Which driver
    would run an existing connection is worked out today from the family its
    downloaded config declares — a derivation that lives outside the kernel, and
    one that answers nothing at all for a connection whose weights were never
    fetched or whose model runs elsewhere. Writing whichever driver happens to
    serve that family today would record a decision nobody made, on rows created
    before the question was asked.

    So every existing row starts NULL, meaning *nobody recorded one*, and
    resolution falls back to the family for those exactly as it did for all of
    them before. The value arrives later from whoever genuinely knows it: a
    connection created against a catalog entry names the driver that offered it,
    and a download that resolves a driver records the one it actually used.

    ``_add_model_family`` is the precedent, and the reason differs in a way worth
    keeping straight: that column could not be filled because the kernel may not
    reach the model cache, and this one could not be filled because the answer
    did not exist to be read.
    """
    _add_column(connection, "inference_connection", "provider_id")


def _add_job_error_code(connection: Connection) -> None:
    """``job.error_code``: the stable identifier of a failed job's ``error``.

    Nothing is backfilled. A settled row carries only the sentence its exception
    was rendered to, and the class that sentence came from was discarded at the
    settle — so there is nothing on disk to derive a code from, and guessing one
    from the wording would couple the store to the kernel's prose. Existing
    failures stay NULL, which reads as *no code was recorded*, and rows settled
    from now on carry the one the runner was handed.
    """
    _add_column(connection, "job", "error_code")


def _add_credential_env(connection: Connection) -> None:
    """``inference_connection.credential_env``: the name of the environment
    variable holding an http connection's credential.

    Nothing is backfilled: no row written before this column could have named
    one, and NULL reads as *no credential*, which is what every such connection
    has been sending all along.
    """
    _add_column(connection, "inference_connection", "credential_env")


def _add_project_created_at(connection: Connection) -> None:
    """``project.created_at``: when the project was made.

    Nothing is backfilled, and nothing could be: a project row records no moment
    at all, and the only order on disk is insertion order, which says *before*
    and *after* but never *when*. Existing projects stay NULL, which reads as *the
    workspace did not record it*, and every project created from now on carries
    the stamp ``ProjectService.create`` writes.
    """
    _add_column(connection, "project", "created_at")


def _add_connection_origin(connection: Connection) -> None:
    """``inference_connection.origin``: where a connection's weights come from.

    Backfilled from the kind, because the kind is the whole of what an old row
    knows and it is enough: a local connection could only ever have fetched from
    the hub, and an http one points at an endpoint somebody stood up. The rule is
    the domain's own (``default_origin``), applied here in SQL so a file and a
    fresh row cannot disagree about what silence meant.
    """
    _add_column(connection, "inference_connection", "origin")
    for kind in ConnectionType:
        connection.execute(
            text(
                "UPDATE inference_connection SET origin = :origin"
                " WHERE origin IS NULL AND connection_type = :kind"
            ),
            {"origin": default_origin(kind).value, "kind": kind.value},
        )


def _reshape_source_origin_index(connection: Connection) -> None:
    """The source-origin index grows a canonical-ranges term.

    Clip ranges joined the source's identity beside ``extraction_fps``, so the
    uniqueness backstop has to compare them too. SQLite cannot alter an index:
    the old one is dropped by name. Creating the replacement moved to the head
    reshape (migration 18): only one migration may execute the shared
    declaration, because it is always the *current* spelling and here it would
    reference a column a generation-16 file does not have yet. Nothing is
    backfilled — a row written before ranges existed has no ``$.ranges`` key,
    which the final index reads as ``''``, the same term a whole-clip
    selection serializes to.
    """
    connection.execute(text("DROP INDEX IF EXISTS uq_source_project_kind_path_fps"))


def _add_source_scale(connection: Connection) -> None:
    """Scale joins the source's identity, so the origin index compares it.

    One new term beside fps and ranges: a clip's ``$.scale_percent``, omitted
    at 100 so pre-scale rows and unscaled rows share one spelling. SQLite
    cannot alter an index: the old one is dropped by name and the shared
    declaration created in its place. As the head reshape this is the one
    migration that may execute the shared declaration — see
    ``_reshape_source_origin_index``.
    """
    connection.execute(text("DROP INDEX IF EXISTS uq_source_project_kind_path_fps_ranges"))
    connection.execute(CreateIndex(SOURCE_ORIGIN_UNIQUE, if_not_exists=True))


def _add_preprocessing_recipes(connection: Connection) -> None:
    """``preprocessing_recipes``: the named recipes a project's exports can apply.

    Migration 4's kind — a table created whole, ``create_all`` restricted to it
    for migration 6's reason — so the rule about a key column never arriving by
    ``ALTER`` does not come up.

    **Nothing to backfill.** Before this table no recipe existed anywhere, and
    an export that applied none is exactly what every earlier export was, so an
    existing workspace starts with an empty table and loses nothing.
    """
    LEGACY.create_all(connection, tables=[LEGACY.tables["preprocessing_recipes"]])


def _add_video_imports(connection: Connection) -> None:
    """``video_import`` and ``video_import_frame``: browser-driven import sessions.

    Migration 4's kind — tables created whole, ``create_all`` restricted to
    them — so neither of the ``ALTER`` rules comes up: the foreign keys on both
    tables arrive as table constraints, the way ``create_all`` spells them, and
    column order is free.

    **Nothing to backfill, and nothing to migrate into them.** Before this the
    server decoded video itself and a clip's frames became assets inside one
    ingest run, which left no session behind to convert. An existing workspace
    starts with two empty tables and loses nothing; its old video sources go on
    reading exactly as they did.
    """
    LEGACY.create_all(
        connection,
        tables=[
            LEGACY.tables["video_import"],
            LEGACY.tables["video_import_frame"],
        ],
    )


_RETIRED_FAILURE_COUNTS: Final = ("frames_produced", "frames_expected_estimate")
"""The two fields ``IngestFailure`` carried for a partial read, and no longer has."""


def _failure_without_retired_counts(entry: dict[str, Any]) -> dict[str, Any]:
    """One stored report entry, rewritten to the shape the model declares today.

    The counts are read before they are dropped, because a ``partial`` entry is
    the one place they said something: ``reason`` becomes the sentence it was
    plus what the run actually kept, so the evidence survives the key that used
    to hold it. Every other entry loses two ``null``s and nothing else.
    """
    carried = {key: value for key, value in entry.items() if key not in _RETIRED_FAILURE_COUNTS}
    if entry.get("kind") != "partial":
        return carried
    produced = entry.get("frames_produced")
    expected = entry.get("frames_expected_estimate")
    kept = (
        f"{produced} frames were kept"
        if expected is None
        else f"{produced} of about {expected} frames were kept"
    )
    carried["kind"] = "corrupt"
    carried["reason"] = f"{entry.get('reason', '')}; {kept}".lstrip("; ")
    return carried


def _retire_partial_ingest_failures(connection: Connection) -> None:
    """``ingest_job.failures``: the two frame counts go, and ``partial`` with them.

    Server-side decoding was the only thing that could read one item in part, so
    ``IngestFailureKind.PARTIAL`` and the counts that travelled with it left the
    domain when it did. ``IngestFailure`` forbids extra keys and the mapper
    dumps every field of it, so **every** blob a previous release wrote carries
    ``frames_produced`` and ``frames_expected_estimate`` — as ``null`` on the
    ``unsupported`` and ``corrupt`` entries too, not only on the partial ones —
    and validating one now raises a ``ValidationError`` where a report used to
    be read. That is neither a ``VisionSetError`` nor a request error, so it is
    a 500 on every route that reads an ingest job.

    **Removing a field from a persisted model that forbids extras is a
    migration**, and this is it. The model is deliberately left strict rather
    than taught to ignore what it no longer declares: a store is only ever
    opened through this chain — a file stamped behind runs it, one stamped ahead
    is refused — so there is exactly one door, and a model that shrugged at keys
    it does not know would accept the next drift silently instead of here.

    **A partial entry keeps its evidence.** Its kind becomes ``corrupt`` — a
    partial read was always a refinement of *these bytes will not decode*, and
    the remaining kind, ``unsupported``, is the opposite claim — and the counts
    are folded into ``reason`` rather than dropped. They are the only record
    that some of that clip did reach the batch, and the assets they describe are
    still in somebody's dataset; discarding them would leave a sentence saying
    the file was a total loss about a run that had just filled one.

    Idempotent for the ordinary reason: a rewritten row holds neither retired
    key nor a ``partial`` kind, so a second pass finds nothing to change.
    """
    for job_id, stored in connection.execute(text("select id, failures from ingest_job")).all():
        entries: list[dict[str, Any]] = json.loads(stored) if stored else []
        rewritten = [_failure_without_retired_counts(entry) for entry in entries]
        if rewritten != entries:
            connection.execute(
                text("update ingest_job set failures = :failures where id = :id"),
                {"failures": json.dumps(rewritten), "id": job_id},
            )


def _add_calibration(connection: Connection) -> None:
    """``source.calibration`` and ``asset.calibration``: a camera to read 3D labels against.

    **Nothing to backfill.** No calibration could be stated before these
    columns existed, so NULL is the truth for every existing row. Neither column
    joins the source-origin index: a calibration is curation, and an origin
    registered again must land on the same row whatever it says.
    """
    _add_column(connection, "source", "calibration")
    _add_column(connection, "asset", "calibration")


def _add_point_clouds(connection: Connection) -> None:
    """``source.frame`` and ``asset.point_cloud``: the point-cloud modality.

    **Nothing to backfill.** No point-cloud source or asset could exist before
    these columns, so NULL is the truth for every existing row: an image
    directory declares no frame, and an image carries no scan metadata.
    """
    _add_column(connection, "source", "frame")
    _add_column(connection, "asset", "point_cloud")


def _add_group_labels(connection: Connection) -> None:
    """``asset.group_label``: the importer's group, which a split may keep together.

    **Nothing to backfill.** No import wrote a group before this column, and the
    label is provenance written once, at first arrival — so NULL is the truth for
    every existing row, and a later import of the same bytes leaves it NULL.
    """
    _add_column(connection, "asset", "group_label")


def _add_frame_occurrences(connection: Connection) -> None:
    """``frame_occurrence``: each video source's grid positions, and the asset at each.

    The table is created whole. The backfill writes one occurrence per asset
    whose recorded origin is a ``video`` source position — the first-seen origin
    only. A position whose bytes deduplicated onto an earlier asset left no
    trace, so a historical source may hold fewer occurrences than it extracted
    frames; nothing here invents the missing ones. An image directory's
    decomposed animations are not a sequence, and two files in one directory
    share frame indices, so they are not backfilled.

    Idempotent: a position already held is skipped, and the earliest asset
    written at a position is the one kept.
    """
    occurrences = LEGACY.tables["frame_occurrence"]
    occurrences.create(connection, checkfirst=True)
    asset = LEGACY.tables["asset"]
    source = LEGACY.tables["source"]
    held = {
        (row.source_id, row.position)
        for row in connection.execute(select(occurrences.c.source_id, occurrences.c.position))
    }
    found = connection.execute(
        select(asset.c.id, asset.c.source_id, asset.c.frame_index, asset.c.frame_timestamp)
        .join(
            source,
            (asset.c.source_id == source.c.id) & (asset.c.project_id == source.c.project_id),
        )
        .where(
            source.c.kind == "video",
            asset.c.frame_index.is_not(None),
            asset.c.frame_timestamp.is_not(None),
        )
        .order_by(literal_column("asset.rowid"))
    )
    rows: list[dict[str, Any]] = []
    for asset_id, source_id, position, timestamp in found:
        if (source_id, position) in held:
            continue
        held.add((source_id, position))
        rows.append(
            {
                "id": uuid4(),
                "source_id": source_id,
                "position": position,
                "timestamp": timestamp,
                "asset_id": asset_id,
            }
        )
    if rows:
        connection.execute(occurrences.insert(), rows)


def _add_tracks(connection: Connection) -> None:
    """``track`` and ``track_observation``, created whole and empty.

    Nothing is backfilled: no earlier generation recorded a track.
    """
    for name in ("track", "track_observation"):
        LEGACY.tables[name].create(connection, checkfirst=True)


def _allow_unknown_frame_timing(connection: Connection) -> None:
    """``frame_occurrence.timestamp`` becomes nullable: timing a source never recorded.

    SQLite cannot relax ``NOT NULL`` in place, so the table is rebuilt from
    ``_legacy_tables``. Dropping it would cascade to ``track_observation`` silently, so
    both tables are copied into temporary tables in rowid order, dropped child
    first, recreated and filled back, all inside the migration transaction.
    Every value is kept as it was: a ``0`` an earlier CVAT import wrote for
    unrecorded timing cannot be told from a recorded ``0``, so it stays a ``0``.
    Idempotent: a nullable column is left alone.
    """
    columns = inspect(connection).get_columns("frame_occurrence")
    if next(column for column in columns if column["name"] == "timestamp")["nullable"]:
        return
    tables = [LEGACY.tables[name] for name in ("frame_occurrence", "track_observation")]
    for table in tables:
        connection.execute(
            text(
                f"CREATE TEMP TABLE kept_{table.name} AS SELECT * FROM {table.name} ORDER BY rowid"
            )
        )
    for table in reversed(tables):
        table.drop(connection)
    for table in tables:
        table.create(connection)
        _restore(connection, table.name)


def _add_ingest_group_labels(connection: Connection) -> None:
    """``ingest_job.group_label``: the capture group a run declared for what it creates.

    **Nothing to backfill.** No run could declare a group before this column, so
    NULL is the truth for every existing row.
    """
    _add_column(connection, "ingest_job", "group_label")


def _add_video_import_group_labels(connection: Connection) -> None:
    """``video_import.group_label``: the capture group a clip import declared for its frames.

    **Nothing to backfill.** No import could declare a group before this column,
    so NULL is the truth for every existing row.
    """
    _add_column(connection, "video_import", "group_label")


def _add_release_unreviewed_consent(connection: Connection) -> None:
    """``release.unreviewed_asset_count``: the read cache of a manifest's consent record.

    **Nothing to backfill.** No manifest could record consent before this column,
    so NULL, read as 0, is the truth for every existing row.
    """
    _add_column(connection, "release", "unreviewed_asset_count")


def _add_job_asset_began_labeled(connection: Connection) -> None:
    """``annotation_job_asset.began_labeled``: whether the asset had labels at approval.

    **Nothing to backfill.** Annotations are deleted outright, so an existing
    row cannot say what its asset carried when the job was cut; NULL, read as
    no evidence, is the truth for every one of them.
    """
    _add_column(connection, "annotation_job_asset", "began_labeled")


def _add_job_asset_bulk_confirmed(connection: Connection) -> None:
    """``annotation_job_asset.bulk_confirmed``: a bulk confirmation set this progress.

    **Nothing to backfill.** No bulk confirmation existed before this column, so
    NULL, read as a move on the one frame, is the truth for every existing row.
    """
    _add_column(connection, "annotation_job_asset", "bulk_confirmed")


def _drop_non_finite_values(connection: Connection) -> None:
    """Remove the NaN and infinite numbers the domain now refuses.

    Bbox, polygon and polyline geometry and number attributes once accepted
    them, and the JSON columns kept the
    bare ``NaN`` token, so a stored one now fails validation on every read: the
    asset's annotations, or the whole project's schema, stop loading. Migration
    20's rule applies — tightening a persisted model is a migration.

    Nothing is repaired, because no finite value is the one meant. An annotation
    whose geometry holds one is deleted, with its track observation. A
    non-finite attribute value is dropped from the annotation, and a non-finite
    attribute default from every schema version and draft becomes no default.
    Idempotent: a second pass finds nothing non-finite.
    """
    for row_id, geometry, attributes in connection.execute(
        text("select id, geometry, attributes from annotation")
    ).all():
        if not _is_finite(json.loads(geometry)):
            connection.execute(text("delete from annotation where id = :id"), {"id": row_id})
            continue
        values: dict[str, Any] = json.loads(attributes) if attributes else {}
        kept = {name: value for name, value in values.items() if _is_finite(value)}
        if len(kept) != len(values):
            connection.execute(
                text("update annotation set attributes = :attributes where id = :id"),
                {"attributes": json.dumps(kept), "id": row_id},
            )
    for table in ("annotation_schema", "schema_draft"):
        for row_id, stored in connection.execute(text(f"select id, classes from {table}")).all():
            classes: list[dict[str, Any]] = json.loads(stored)
            stale = [
                attribute
                for label_class in classes
                for attribute in label_class.get("attributes") or ()
                if not _is_finite(attribute.get("default"))
            ]
            for attribute in stale:
                attribute["default"] = None
            if stale:
                connection.execute(
                    text(f"update {table} set classes = :classes where id = :id"),
                    {"classes": json.dumps(classes), "id": row_id},
                )


def _is_finite(value: object) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, dict):
        return all(_is_finite(item) for item in value.values())
    if isinstance(value, list):
        return all(_is_finite(item) for item in value)
    return True


def _add_annotation_inference(connection: Connection) -> None:
    """``inference_provenance``, and ``annotation.inference_id`` naming a row of it.

    The table is created whole and empty, ``checkfirst`` like migration 4's, and
    the column arrives by ``ALTER`` without a key, like migration 3's.

    **Nothing to backfill, and nothing is guessed.** An older label recorded
    ``model_ref`` and ``confidence`` and nothing about the task, the prompt kind
    or the driver, so NULL - not recorded - is the truth for every existing row.
    ``model_ref`` stays where it was, untouched, and so does every release
    manifest: the record is not a field of one.
    """
    LEGACY.tables["inference_provenance"].create(connection, checkfirst=True)
    _add_column(connection, "annotation", "inference_id")


def _add_inference_components(connection: Connection) -> None:
    """``inference_provenance.components``: the ordered stages of a composite pipeline.

    Nullable, and NULL means a single model, which is every row that exists:
    nothing to backfill, no row id changes, and no release manifest is touched
    because the inference record is not a field of one.
    """
    _add_column(connection, "inference_provenance", "components")


_SUPERSEDED_RUN: Final = (
    "another pre-label run of this job was live when the store began allowing one; "
    "this one was settled so the other could stand"
)


def _add_live_pre_label_index(connection: Connection) -> None:
    """``uq_job_live_pre_label``: at most one live pre-labeling run per annotation job.

    A file may already hold two — an inline run never joined a live row before
    this — and the index cannot be created over them. Per job, the oldest
    ``running`` row stands, else the oldest ``queued`` one; every other live row
    is settled with the reason, a ``queued`` one ``cancelled`` (it never started)
    and a ``running`` one ``failed``. Its process, if still alive, then finds the
    row settled and its receipt refused, which the inline runner tolerates.
    Idempotent: a second pass finds one live row per job and the index present.
    """
    rows = connection.execute(
        text(
            "SELECT id, json_extract(payload, :key) AS job, state FROM job"
            " WHERE type = :type AND state IN (:queued, :running)"
            " ORDER BY state = :running DESC, created_at, rowid"
        ),
        {
            "key": f"$.{ANNOTATION_JOB_KEY}",
            "type": PRE_LABEL_JOB_TYPE,
            "queued": BackgroundJobState.QUEUED.value,
            "running": BackgroundJobState.RUNNING.value,
        },
    ).all()
    standing: set[object] = set()
    finished_at = datetime.now(UTC).isoformat()
    for row_id, job, state in rows:
        if job is None or job not in standing:
            standing.add(job)
            continue
        settled = (
            BackgroundJobState.CANCELLED
            if state == BackgroundJobState.QUEUED.value
            else BackgroundJobState.FAILED
        )
        connection.execute(
            text(
                "UPDATE job SET state = :state, error = :error, finished_at = :finished_at"
                " WHERE id = :id"
            ),
            {
                "state": settled.value,
                "error": _SUPERSEDED_RUN,
                "finished_at": finished_at,
                "id": row_id,
            },
        )
    connection.execute(CreateIndex(PRE_LABEL_LIVE_UNIQUE, if_not_exists=True))


def _restore(connection: Connection, name: str) -> None:
    listed = ", ".join(LEGACY.tables[name].columns.keys())
    connection.execute(
        text(f"INSERT INTO {name} ({listed}) SELECT {listed} FROM kept_{name} ORDER BY rowid")
    )
    connection.execute(text(f"DROP TABLE kept_{name}"))


def _add_asset_depth(connection: Connection) -> None:
    """``asset_depth``: the one depth map descriptor an image asset may carry.

    Created whole and empty, migration 25's kind. **Nothing to backfill**: no
    earlier generation stored a depth map anywhere.
    """
    LEGACY.tables["asset_depth"].create(connection, checkfirst=True)


def _add_asset_embedding(connection: Connection) -> None:
    """``asset_embedding``: the descriptor of each stored dataset embedding.

    Created whole and empty, migration 36's kind. **Nothing to backfill**: no
    earlier generation stored an embedding anywhere.
    """
    LEGACY.tables["asset_embedding"].create(connection, checkfirst=True)


def _add_class_example_bank_entry(connection: Connection) -> None:
    """``class_example_bank_entry``: the entries of each class example bank.

    Created whole and empty, migration 36's kind. **Nothing to backfill**: no
    earlier generation kept a bank of examples.
    """
    LEGACY.tables["class_example_bank_entry"].create(connection, checkfirst=True)


#: A source a model's estimate was attached with: ``<model_id>@<revision>``, the
#: revision a 40-character commit hash. Every estimate written before origins
#: were recorded carried one, and nothing else wrote one by itself.
_ESTIMATE_SOURCE: Final = re.compile(r"^.+@[0-9a-f]{40}$")


def _add_depth_origin(connection: Connection) -> None:
    """``asset_depth.origin`` and ``release.excluded_estimated_depth_count``.

    **The origin is backfilled from ``source``**, the only evidence a row has: a
    source shaped ``<model_id>@<40 hex digits>`` is what depth estimation wrote,
    so that row is ``estimated``; every other row was supplied and is
    ``imported``, since nobody declared it measured. A person who typed such a
    source on a supplied map gets ``estimated``, the cautious reading. The
    release count needs no backfill: no publish could exclude depth before it,
    so NULL, read as 0, is the truth for every existing row. Idempotent: a pass
    that finds the origin column already there backfills nothing, so it never
    reads a recorded origin over.
    """
    _add_column(connection, "release", "excluded_estimated_depth_count")
    if "origin" in {found["name"] for found in inspect(connection).get_columns("asset_depth")}:
        return
    _add_column(connection, "asset_depth", "origin")
    rows = connection.execute(text("SELECT asset_id, source FROM asset_depth")).all()
    for asset_id, source in rows:
        origin = (
            DepthOrigin.ESTIMATED
            if source is not None and _ESTIMATE_SOURCE.match(source)
            else DepthOrigin.IMPORTED
        )
        connection.execute(
            text("UPDATE asset_depth SET origin = :origin WHERE asset_id = :asset_id"),
            {"origin": origin.value, "asset_id": asset_id},
        )


def _add_annotation_derivation(connection: Connection) -> None:
    """``annotation.derivation``: how a label accepted from a proposal was derived.

    Nullable JSON, arriving by ``ALTER`` like migration 33's column. **Nothing to
    backfill**: an accepted label kept its proposal id as its own id at most, and
    the seeds, occurrence and configuration it was derived with were never
    stored, so NULL - not recorded - is the truth for every existing row. No
    release manifest carries the record, so no hash or verification moves.
    """
    _add_column(connection, "annotation", "derivation")


MIGRATIONS: list[Migration] = [
    Migration(version=1, name="baseline_schema", upgrade=_create_baseline_schema),
    Migration(version=2, name="batch_lineage", upgrade=_add_batch_lineage),
    Migration(version=3, name="annotation_provenance", upgrade=_add_annotation_provenance),
    Migration(version=4, name="job_queue", upgrade=_add_job_queue),
    Migration(version=5, name="schema_provenance", upgrade=_add_schema_provenance),
    Migration(version=6, name="inference_connections", upgrade=_add_inference_connections),
    Migration(version=7, name="model_family", upgrade=_add_model_family),
    Migration(version=8, name="progress_touched", upgrade=_add_progress_touched),
    Migration(version=9, name="job_assignee", upgrade=_add_job_assignee),
    Migration(version=10, name="schema_drafts", upgrade=_add_schema_drafts),
    Migration(version=11, name="provider_id", upgrade=_add_provider_id),
    Migration(version=12, name="job_error_code", upgrade=_add_job_error_code),
    Migration(version=13, name="credential_env", upgrade=_add_credential_env),
    Migration(version=14, name="project_created_at", upgrade=_add_project_created_at),
    Migration(version=15, name="connection_origin", upgrade=_add_connection_origin),
    Migration(version=16, name="source_clip_ranges", upgrade=_reshape_source_origin_index),
    Migration(version=17, name="preprocessing_recipes", upgrade=_add_preprocessing_recipes),
    Migration(version=18, name="source_scale", upgrade=_add_source_scale),
    Migration(version=19, name="video_imports", upgrade=_add_video_imports),
    Migration(
        version=20,
        name="retire_partial_ingest_failures",
        upgrade=_retire_partial_ingest_failures,
    ),
    Migration(version=21, name="calibration", upgrade=_add_calibration),
    Migration(version=22, name="point_clouds", upgrade=_add_point_clouds),
    Migration(version=23, name="group_labels", upgrade=_add_group_labels),
    Migration(version=24, name="frame_occurrences", upgrade=_add_frame_occurrences),
    Migration(version=25, name="tracks", upgrade=_add_tracks),
    Migration(version=26, name="unknown_frame_timing", upgrade=_allow_unknown_frame_timing),
    Migration(version=27, name="ingest_group_labels", upgrade=_add_ingest_group_labels),
    Migration(version=28, name="video_import_group_labels", upgrade=_add_video_import_group_labels),
    Migration(
        version=29, name="release_unreviewed_consent", upgrade=_add_release_unreviewed_consent
    ),
    Migration(version=30, name="job_asset_began_labeled", upgrade=_add_job_asset_began_labeled),
    Migration(version=31, name="job_asset_bulk_confirmed", upgrade=_add_job_asset_bulk_confirmed),
    Migration(version=32, name="non_finite_values", upgrade=_drop_non_finite_values),
    Migration(version=33, name="annotation_inference", upgrade=_add_annotation_inference),
    Migration(version=34, name="inference_components", upgrade=_add_inference_components),
    Migration(version=35, name="live_pre_label_run", upgrade=_add_live_pre_label_index),
    Migration(version=36, name="asset_depth", upgrade=_add_asset_depth),
    Migration(version=37, name="depth_origin", upgrade=_add_depth_origin),
    Migration(version=38, name="annotation_derivation", upgrade=_add_annotation_derivation),
    Migration(version=39, name="asset_embedding", upgrade=_add_asset_embedding),
    Migration(version=40, name="class_example_bank_entry", upgrade=_add_class_example_bank_entry),
]

FORMAT_VERSION: int = MIGRATIONS[-1].version


# --- the numbering before the baseline -----------------------------------------
#
# 0.0.1b1 and 0.0.1b2 stamped format_version 12 of a numbering that was collapsed
# into generation 1 before 0.0.1b3. Generation 1 is that numbering's generation 15,
# so such a file is three column-only steps short of it, and from there the chain
# above runs as it does for any generation-1 file. Its 12 is not this chain's 12,
# which is why it is recognized by its tables rather than by its stamp.

BASELINE_VERSION: Final = MIGRATIONS[0].version

PRE_BASELINE_STAMP: Final = 12

PRE_BASELINE_TABLES: Final[dict[str, tuple[str, ...]]] = {
    "_visionset_meta": ("id", "format_version"),
    "annotation": (
        "id",
        "asset_id",
        "label_class",
        "schema_version",
        "geometry",
        "provenance",
        "model_ref",
        "confidence",
        "attributes",
    ),
    "annotation_job": ("id", "task_group_id", "state"),
    "annotation_job_asset": ("job_id", "asset_id", "progress", "position"),
    "annotation_schema": ("id", "project_id", "version", "classes"),
    "asset": (
        "id",
        "project_id",
        "modality",
        "content_hash",
        "uri",
        "width",
        "height",
        "format",
        "source_id",
        "frame_index",
        "frame_timestamp",
        "thumbnail_hash",
    ),
    "batch": ("id", "project_id", "name", "state", "schema_version"),
    "batch_asset": ("batch_id", "asset_id", "position"),
    "dataset": ("id", "project_id", "name", "description"),
    "dataset_change": ("id", "dataset_id", "operation", "subject_ids", "actor", "occurred_at"),
    "dataset_member": ("id", "dataset_id", "asset_id"),
    "ingest_job": (
        "id",
        "source_id",
        "state",
        "error",
        "batch_id",
        "batch_name",
        "processed",
        "total",
        "failures",
    ),
    "project": ("id", "workspace_id", "name", "description"),
    "release": (
        "id",
        "dataset_id",
        "tag",
        "manifest_hash",
        "schema_version",
        "asset_count",
        "annotation_count",
        "split",
        "created_at",
        "visionset_version",
    ),
    "source": ("id", "project_id", "kind", "path", "registered_at", "capture_params", "video"),
    "task_group": ("id", "batch_id", "name"),
    "token": ("id", "workspace_id", "name", "secret_hash", "created_at", "revoked_at"),
    "workspace": ("id", "name", "root_dir"),
}
"""Every table and column 0.0.1b1 and 0.0.1b2 wrote. Each one is carried as it is."""

PRE_BASELINE_ADDITIONS: Final = (
    ("asset", "ingested_at"),
    ("annotation_schema", "description"),
    ("annotation_schema", "created_at"),
    ("source", "display_name"),
)
"""That numbering's generations 13 to 15: nullable columns, nothing backfilled, as then."""

_BLOB_COLUMNS: Final = frozenset({"content_hash", "thumbnail_hash", "manifest_hash"})


def _columns(connection: Connection) -> dict[str, tuple[str, ...]]:
    inspector = inspect(connection)
    return {
        name: tuple(column["name"] for column in inspector.get_columns(name))
        for name in inspector.get_table_names()
    }


#: Tables every file of this chain stamped 12 has (migrations 4, 6 and 10), and
#: no file of the earlier numbering ever had.
_THIS_CHAINS_TWELVE: Final = frozenset({"job", "inference_connection", "schema_draft"})


def is_pre_baseline(connection: Connection, stored: int | None) -> bool:
    """Whether this file is stamped by the numbering 0.0.1b3 replaced.

    Every file of this chain has had ``asset.ingested_at`` since generation 1, and
    by generation 12 the tables in ``_THIS_CHAINS_TWELVE``; a file stamped 12 with
    neither cannot be this chain's 12.
    """
    if stored != PRE_BASELINE_STAMP:
        return False
    found = _columns(connection)
    return "ingested_at" not in found.get("asset", ()) and not _THIS_CHAINS_TWELVE & found.keys()


def _refuse_damage(connection: Connection) -> None:
    checked = "; ".join(str(row[0]) for row in connection.execute(text("PRAGMA quick_check")))
    orphans = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
    if checked == "ok" and not orphans:
        return
    found = checked if checked != "ok" else f"{len(orphans)} rows break a foreign key"
    raise WorkspaceCorrupt(
        f"this 0.0.1b1 or 0.0.1b2 workspace is damaged ({found}), so it was not converted "
        f"and nothing was changed. Run `visionset workspace verify` on it, and open it with "
        f"the VisionSet that wrote it"
    )


def pre_baseline_census(connection: Connection) -> dict[str, tuple[int, str]]:
    """Each carried table's row count, and a digest of its keys and blob names."""
    census: dict[str, tuple[int, str]] = {}
    for table, columns in PRE_BASELINE_TABLES.items():
        info = connection.execute(text(f"PRAGMA table_info('{table}')")).all()
        primary = [row[1] for row in sorted(info, key=lambda row: row[5]) if row[5]]
        identity = primary + sorted(_BLOB_COLUMNS.intersection(columns))
        listed = ", ".join(identity)
        digest = hashlib.sha256()
        count = 0
        for row in connection.execute(text(f"SELECT {listed} FROM {table} ORDER BY {listed}")):
            digest.update(json.dumps(list(row), default=str).encode())
            count += 1
        census[table] = (count, digest.hexdigest())
    return census


def convert_pre_baseline(connection: Connection) -> dict[str, tuple[int, str]]:
    """Bring a 0.0.1b1 or 0.0.1b2 file to generation 1, or refuse to touch it.

    Returns the census of what it carried, taken before anything changed, for
    :func:`verify_pre_baseline_conversion`.

    Raises:
        WorkspaceCorrupt: the file fails SQLite's quick check or a foreign key
            before anything is converted.
        WorkspaceSchemaMismatch: its tables are not exactly the ones those builds
            wrote, so carrying it would drop or invent something.
    """
    _refuse_damage(connection)
    found = _columns(connection)
    missing = [
        f"{table}.{column}" if table in found else f"table {table}"
        for table, columns in PRE_BASELINE_TABLES.items()
        for column in (columns if table in found else columns[:1])
        if table not in found or column not in found[table]
    ]
    unexpected = [
        f"{table}.{column}" if table in PRE_BASELINE_TABLES else f"table {table}"
        for table, columns in found.items()
        for column in (columns if table in PRE_BASELINE_TABLES else columns[:1])
        if table not in PRE_BASELINE_TABLES or column not in PRE_BASELINE_TABLES[table]
    ]
    if missing or unexpected:
        differences = "; ".join(
            part
            for part in (
                f"missing {', '.join(missing)}" if missing else "",
                f"not carried: {', '.join(unexpected)}" if unexpected else "",
            )
            if part
        )
        raise WorkspaceSchemaMismatch(
            f"this workspace is stamped format_version {PRE_BASELINE_STAMP} of the numbering "
            f"VisionSet 0.0.1b1 and 0.0.1b2 used, but its tables are not the ones those "
            f"builds wrote ({differences}), so converting it would lose or invent data. "
            f"Nothing was changed. Open it with the VisionSet that wrote it"
        )
    census = pre_baseline_census(connection)
    for table, column in PRE_BASELINE_ADDITIONS:
        _add_column(connection, table, column)
    return census


def verify_pre_baseline_conversion(
    connection: Connection, before: dict[str, tuple[int, str]]
) -> None:
    """Refuse a conversion that lost a row, an id or a blob name, or broke a key.

    Raises:
        WorkspaceSchemaMismatch: anything differs; the caller's transaction rolls back.
    """
    after = pre_baseline_census(connection)
    changed = sorted(table for table in before if after.get(table) != before[table])
    orphans = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
    checked = "; ".join(str(row[0]) for row in connection.execute(text("PRAGMA quick_check")))
    problems = [
        *(f"rows of {table} changed" for table in changed),
        *([f"{len(orphans)} rows break a foreign key"] if orphans else []),
        *([f"quick_check says {checked}"] if checked != "ok" else []),
    ]
    if problems:
        raise WorkspaceSchemaMismatch(
            f"converting this 0.0.1b1 or 0.0.1b2 workspace did not carry it intact "
            f"({'; '.join(problems)}), so nothing was changed. Open it with the VisionSet "
            f"that wrote it"
        )


# --- running the chain ---------------------------------------------------------


def pending_legacy_steps(connection: Connection, stored: int | None) -> list[Migration]:
    """The migrations a file stamped ``stored`` has not run yet, read before any of them runs."""
    reached = BASELINE_VERSION if is_pre_baseline(connection, stored) else stored
    return [migration for migration in MIGRATIONS if reached is None or migration.version > reached]


def run_legacy_steps(connection: Connection, stored: int | None, db_path: Path | str) -> None:
    """Run what a file stamped ``stored`` is missing, inside the caller's transaction.

    Converts a 0.0.1b1 or 0.0.1b2 file first and verifies the conversion after the
    chain. Writes no stamp: that is the caller's, in the same transaction.

    Raises:
        WorkspaceCorrupt: a 0.0.1b1 or 0.0.1b2 file is damaged.
        WorkspaceSchemaMismatch: the file lacks a table or column the chain implies,
            or a conversion did not carry it intact.
    """
    converting = is_pre_baseline(connection, stored)
    pending = pending_legacy_steps(connection, stored)
    before = convert_pre_baseline(connection) if converting else None
    for migration in pending:
        _run(migration, connection, stored, db_path)
    if before is not None:
        verify_pre_baseline_conversion(connection, before)


def _run(
    migration: Migration, connection: Connection, stored: int | None, db_path: Path | str
) -> None:
    """Run one migration, refusing a file that lacks a table or column the chain implies.

    ``NoSuchTableError`` is not a ``DatabaseError``, so the store's translation would let
    it out raw. Any other failure, and a missing name the file does have, is a fault of
    the migration rather than of the file, and propagates as it is. The refusal rolls the
    whole migration transaction back.
    """
    try:
        migration.upgrade(connection)
    except (NoSuchTableError, OperationalError) as exc:
        missing = f"no such table: {exc}" if isinstance(exc, NoSuchTableError) else str(exc.orig)
        if not _absent(connection, missing):
            raise
        raise WorkspaceSchemaMismatch(
            f"{db_path} is stamped at format_version {stored}, but migration "
            f"{migration.version} ({migration.name}) failed on it ({missing}), so it was "
            f"written by a build that numbered its schema differently. Nothing was "
            f"migrated: it still holds format_version {stored} and its data as they "
            f"were. Keep using the VisionSet that wrote it, or create a new workspace "
            f"and import the data again"
        ) from exc


def _absent(connection: Connection, message: str) -> bool:
    """Whether ``message`` names a table or a declared column this file really lacks."""
    kind, _, name = message.partition(": ")
    inspector = inspect(connection)
    if kind == "no such table":
        return not inspector.has_table(name)
    if kind != "no such column":
        return False
    table, _, column = name.rpartition(".")
    return any(
        inspector.has_table(declared)
        and column not in {found["name"] for found in inspector.get_columns(declared)}
        for declared, declaration in LEGACY.tables.items()
        if column in declaration.columns and table in ("", declared)
    )
