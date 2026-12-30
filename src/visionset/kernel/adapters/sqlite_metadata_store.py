"""Default MetadataStore adapter: SQLite via SQLAlchemy.

One workspace is one SQLite file. The store owns the engine, the schema
generation (``format_version``), and a repository per entity type; the
row/model translation lives in ``_mappers`` so that nothing SQLAlchemy-shaped
escapes this package.

That last part includes exceptions. Every ``DatabaseError`` SQLAlchemy raises is
translated by :func:`_translated` — into ``ConstraintViolated``,
``WorkspaceBusy`` or ``WorkspaceCorrupt`` — because a service that had to catch
the originals would need a SQLAlchemy import to do it, which is exactly the leak
this package exists to prevent. There is one such function and every entry point
routes through it, so "no SQLAlchemy exception escapes" is a property of one
place rather than a habit spread across several.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import threading
from collections.abc import Callable, Collection, Hashable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
from itertools import islice
from pathlib import Path
from typing import Any, Final, Generic, TypeVar, cast
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import (
    ColumnElement,
    Connection,
    Engine,
    Insert,
    and_,
    case,
    create_engine,
    delete,
    event,
    exists,
    func,
    insert,
    inspect,
    literal,
    or_,
    select,
    text,
    true,
    update,
)
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import URL, CursorResult
from sqlalchemy.exc import DatabaseError, IntegrityError, OperationalError
from sqlalchemy.orm import Session, aliased

from visionset.kernel.adapters import _mappers as m
from visionset.kernel.adapters import _tables as t
from visionset.kernel.adapters._dialect import require as require_dialect
from visionset.kernel.adapters._tables import META_TABLE, Base, MetaRow
from visionset.kernel.adapters.directory_reservation import DirectoryInUse, hold_alone
from visionset.kernel.adapters.revision_runner import packaged_chain, upgrade
from visionset.kernel.adapters.storage_faults import disk_full, not_writable, storage_faults
from visionset.kernel.adapters.workspace_bridge import (
    UNUSABLE,
    Classification,
    Evidence,
    Recovery,
    WorkspaceState,
    decide,
    is_content_failure,
    read_evidence,
    recover_workspace,
    upgrade_workspace,
)
from visionset.kernel.domain import (
    PROMOTABLE_PROGRESS,
    AnnotationJob,
    AnnotationJobState,
    AnnotationSchema,
    AnnotationSummary,
    AnnotationTotals,
    AssetDepth,
    AssetProgress,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    Batch,
    BatchAttemptRecord,
    BatchDeletion,
    BatchState,
    BatchSurroundings,
    CurationItem,
    CurationItemStatus,
    CurationView,
    CurationViewRevision,
    EmptiedAsset,
    ExampleBankEntry,
    ExamplePolarity,
    FrameOccurrence,
    IngestAttemptKind,
    IngestInput,
    IngestInputOutcome,
    IngestInputTally,
    IngestState,
    ItemFailure,
    Modality,
    ObservedLabel,
    OpenBatchWork,
    OrphanGuard,
    ProgressHeld,
    RunFence,
    SourceOverlapTally,
    StoredEmbedding,
    TrackObservation,
    VideoImportState,
    WorkspaceOutcome,
)
from visionset.kernel.errors import (
    ConstraintViolated,
    EntityAlreadyExists,
    EntityNotFound,
    PreLabelRunSuperseded,
    VisionSetError,
    WorkspaceAlreadyExists,
    WorkspaceBusy,
    WorkspaceCorrupt,
    WorkspaceDiskFull,
    WorkspaceNotWritable,
    WorkspaceSchemaMismatch,
)
from visionset.kernel.ports.database_archive import DatabaseRecovery
from visionset.kernel.ports.metadata_store import UNINITIALIZED, UnitOfWork

#: Ids bound per statement, for a read that takes any number of them.
_ID_CHUNK: Final = 500

#: How long a connection waits for a lock before giving up, in milliseconds.
#: Long enough to absorb the write bursts of a background ingest running beside
#: request handlers, short enough that a wedged writer surfaces as an error
#: rather than as a request that never returns.
DEFAULT_BUSY_TIMEOUT_MS: Final = 5_000

#: SQLite's own names for "someone else has it". ``sqlite_errorname`` reports
#: the *extended* result code, so a prefix test covers ``SQLITE_BUSY_SNAPSHOT``
#: and ``SQLITE_BUSY_TIMEOUT`` without listing them. Matching the name rather
#: than the message text means a reworded SQLite release cannot silently reroute
#: contention into ``WorkspaceCorrupt``.
_BUSY_ERROR_NAMES: Final = ("SQLITE_BUSY", "SQLITE_LOCKED")

_FULL_ERROR_NAMES: Final = ("SQLITE_FULL",)

_REHEARSAL: Final = "checking that the workspace can be upgraded"
#: Room for the copy, its journal and what the migrations add to it, as a multiple
#: of the database and its write-ahead log.
_REHEARSAL_HEADROOM: Final = 3

_SIDECARS: Final = ("-wal", "-shm", "-journal")

#: Exact names, not a prefix: ``SQLITE_READONLY_DBMOVED`` means the file was moved or
#: deleted under an open connection, which is not a permission problem.
_READONLY_ERROR_NAMES: Final = (
    "SQLITE_READONLY",
    "SQLITE_READONLY_CANTLOCK",
    "SQLITE_READONLY_DIRECTORY",
)


def _constraint_violated(exc: IntegrityError) -> ConstraintViolated:
    """Translate SQLite's constraint complaint into a domain error.

    A violation ends the transaction — SQLAlchemy refuses further work on it — so
    a service cannot catch this and carry on. That is why service-level rules
    check before writing instead of relying on the write to fail: the constraint
    is the guarantee, the pre-check is the error message.
    """
    return ConstraintViolated(str(exc.orig))


def _is_busy(exc: OperationalError) -> bool:
    """Whether this is contention rather than damage."""
    name = getattr(exc.orig, "sqlite_errorname", "")
    if name:
        return name.startswith(_BUSY_ERROR_NAMES)
    # A DBAPI that does not carry the result code — nothing does today, but the
    # engine URL is not a promise — leaves only the wording to go on.
    return "is locked" in str(exc.orig)


def _storage_fault(exc: OperationalError) -> VisionSetError | None:
    """Full disk or read-only database, by result code; the wording only as a fallback."""
    name = getattr(exc.orig, "sqlite_errorname", "")
    message = str(exc.orig)
    action = "saving a change"
    if name.startswith(_FULL_ERROR_NAMES) or (not name and "disk is full" in message):
        return disk_full(action)
    if name in _READONLY_ERROR_NAMES or (not name and "readonly database" in message):
        return not_writable(action, "database")
    return None


def _translated(exc: DatabaseError, db_path: Path) -> VisionSetError:
    """The adapter's entire exception vocabulary, in one place.

    ``IntegrityError`` and ``OperationalError`` are both ``DatabaseError``
    subclasses, so the order of these tests *is* the dispatch. Everything that
    reaches the last line is a database this build cannot work with, which is
    what ``WorkspaceCorrupt`` means — including the environmental failures
    (cannot open the file, disk I/O error) that waiting will not fix. A full disk
    and a read-only database are the exceptions: each has its own remedy.
    """
    if isinstance(exc, IntegrityError):
        return _constraint_violated(exc)
    if isinstance(exc, OperationalError) and _is_busy(exc):
        return WorkspaceBusy(
            f"{db_path} is held by another writer and the wait ran out: {exc.orig}"
        )
    if isinstance(exc, OperationalError) and (fault := _storage_fault(exc)) is not None:
        return fault
    return WorkspaceCorrupt(f"{db_path} is not a readable VisionSet metadata store: {exc.orig}")


@contextmanager
def _readable(db_path: Path) -> Iterator[None]:
    """Let no SQLAlchemy exception out of a read or a schema change."""
    try:
        yield
    except DatabaseError as exc:
        raise _translated(exc, db_path) from exc


def _connection_posture(busy_timeout_ms: int) -> Callable[[Any, Any], None]:
    """Build the ``connect`` listener that says what a connection is.

    Both pragmas are per connection — SQLite forgets them on close — so they are
    re-issued on every connection the engine opens, including the one that runs
    migrations, since that is the same engine. Neither writes to the file, which
    is what lets them run against a database this build has not yet vouched for.

    ``journal_mode`` is deliberately *not* here; see :meth:`SqliteMetadataStore.
    initialize`.
    """

    def listener(dbapi_connection: Any, _: Any) -> None:
        cursor = dbapi_connection.cursor()
        # Without this every ``ForeignKey`` in ``_tables`` is decorative: SQLite
        # ships with foreign keys off, so orphan rows would insert happily and
        # cascades would never fire.
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute(f"PRAGMA busy_timeout = {busy_timeout_ms}")
        cursor.close()

    return listener


def _is_one_of(guards: frozenset[OrphanGuard]) -> Any:
    """Match an annotation against a set of guards — ``OrphanGuard.matches`` in SQL.

    **The change's own grain, never the class alone.** A class holds a set of
    geometries and a map of attributes, so dropping one shape, or one attribute
    nobody set, leaves every other annotation of the class valid, and a predicate
    matching on the name would refuse a change that orphans nothing.

    The shape is the discriminator inside the stored geometry document, read with
    ``json_extract``: what ``Geometry``'s tagged union puts there and what every
    variant carries. An attribute is looked up through ``json_each`` rather than a
    JSON path because a path quotes the key and neither SQLAlchemy nor SQLite
    escapes a ``"`` inside one — and an attribute name is any stripped string.
    ``value`` of a ``select`` is a JSON string, which ``json_each`` hands back as
    text, so the option compares as one.

    An ``or_`` of guards rather than a tuple ``IN``: the set is the size of a
    schema's narrowing. Callers must not pass an empty set — ``or_()`` is not a
    predicate — and both do the empty check for their own reasons anyway.
    """
    return or_(*[_matches(guard) for guard in sorted(guards, key=str)])


def _matches(guard: OrphanGuard) -> Any:
    clauses = [t.AnnotationRow.label_class == guard.label_class]
    if guard.geometry is not None:
        clauses.append(t.AnnotationRow.geometry["type"].as_string() == guard.geometry.value)
    if guard.attribute is not None:
        each = func.json_each(t.AnnotationRow.attributes).table_valued("key", "value")
        carries = select(literal(1)).select_from(each).where(each.c.key == guard.attribute)
        if guard.option is not None:
            carries = carries.where(each.c.value == guard.option)
        clauses.append(~carries.exists() if guard.unset else carries.exists())
    return and_(*clauses)


def _project_uses(project_id: UUID, guards: frozenset[OrphanGuard]) -> Any:
    """Does any annotation anywhere in this project match one of these guards?

    An ``EXISTS`` rather than a count, because both guards ask a yes/no question
    and stop at the first row; the counts a refusal reports are read afterwards,
    on the path where somebody is going to read them.

    Annotations hang off assets and assets off projects, so this is the join
    ``Repository`` cannot express — its whole surface is one ``parent_id``, and an
    Annotation's parent is its Asset. This is the query language staying in the
    adapter, which is where ``SchemaService._annotated_classes`` says to put it.
    """
    return (
        select(literal(1))
        .select_from(t.AnnotationRow)
        .join(t.AssetRow, t.AnnotationRow.asset_id == t.AssetRow.id)
        .where(t.AssetRow.project_id == project_id)
        .where(_is_one_of(guards))
        .exists()
    )


def _batch_uses(batch_id: UUID, guards: frozenset[OrphanGuard]) -> Any:
    """:func:`_project_uses` over one batch's membership instead of a project.

    Through ``batch_asset`` rather than ``asset.project_id``: a re-pin can only
    orphan labels judged by *this* pin, and those are the ones on assets this
    batch holds.
    """
    return (
        select(literal(1))
        .select_from(t.AnnotationRow)
        .join(t.BatchAssetRow, t.BatchAssetRow.asset_id == t.AnnotationRow.asset_id)
        .where(t.BatchAssetRow.batch_id == batch_id)
        .where(_is_one_of(guards))
        .exists()
    )


def _keep_emptied(batch_id: UUID) -> Insert:
    """Keep, of a batch about to go, which of the assets still stored it emptied."""
    held, kept = t.AnnotationJobAssetRow, t.EmptiedInDeletedBatchRow
    return insert(kept).from_select(
        [kept.asset_id, kept.batch_id, kept.batch_name, kept.touched_at],
        select(held.asset_id, t.BatchRow.id, t.BatchRow.name, func.max(held.touched_at))
        .join(t.AnnotationJobRow, t.AnnotationJobRow.id == held.job_id)
        .join(t.TaskGroupRow, t.TaskGroupRow.id == t.AnnotationJobRow.task_group_id)
        .join(t.BatchRow, t.BatchRow.id == t.TaskGroupRow.batch_id)
        .where(t.BatchRow.id == batch_id)
        .where(held.began_labeled == 1, held.touched_at.is_not(None))
        .where(~exists().where(t.AnnotationRow.asset_id == held.asset_id))
        .group_by(held.asset_id, t.BatchRow.id, t.BatchRow.name),
    )


def _only_in_batch(batch_id: UUID, released: Collection[UUID] = ()) -> Any:
    """The assets deleting this batch deletes: the one spelling of what is kept.

    ``released`` travels as one JSON parameter, so its size meets no limit on bound
    parameters.
    """
    held, elsewhere = t.BatchAssetRow, aliased(t.BatchAssetRow)
    named = func.json_each(json.dumps([one.hex for one in released])).table_valued("value")
    return (
        select(held.asset_id)
        .where(held.batch_id == batch_id)
        .where(~exists().where(elsewhere.asset_id == held.asset_id, elsewhere.batch_id != batch_id))
        .where(~exists().where(t.DatasetMemberRow.asset_id == held.asset_id))
        .where(held.asset_id.not_in(select(named.c.value)))
    )


def _stored_format_version(connection: Connection) -> int | None:
    """The version stamped in this file, or None if it was never initialized."""
    if not inspect(connection).has_table(META_TABLE):
        return None
    return connection.execute(select(MetaRow.format_version)).scalar_one_or_none()


def _markers(evidence: Evidence) -> tuple[object, ...]:
    return (evidence.meta, evidence.versions)


def _refuse_a_gap(connection: Connection, db_path: Path, head: int) -> None:
    gap = _first_gap(connection)
    if gap is not None:
        raise WorkspaceSchemaMismatch(
            f"{db_path} is stamped at format_version {head}, which this "
            f"VisionSet understands, but {gap}. It was written by a different build. "
            f"Nothing was changed. Recreate the workspace, or use the build that wrote it"
        )


def _first_gap(connection: Connection) -> str | None:
    return next(_gaps(connection), None)


def _gaps(connection: Connection) -> Iterator[str]:
    """What this build declares and the file does not have.

    Only *missing* things are looked for. A file holding more than ``_tables``
    declares was written by a later build, and this store never selects a column
    it does not name, so the extra one is inert — while the version stamp is
    what is supposed to catch that direction anyway. Missing is the direction
    that breaks, and it breaks at the first statement to name the gap.

    In a stable order, which is what keeps two runs over one file saying the same
    thing: a refusal names the first, and a workspace check lists them all.
    """
    inspector = inspect(connection)
    present = set(inspector.get_table_names())
    for name, table in sorted(Base.metadata.tables.items()):
        if name not in present:
            yield f"table {name!r} is missing"
            continue
        columns = {column["name"] for column in inspector.get_columns(name)}
        for column_name in (c.name for c in table.columns):
            if column_name not in columns:
                yield f"table {name!r} is missing column {column_name!r}"


T = TypeVar("T", bound=m.Entity)

#: Ids bound into one ``IN (...)`` existence read. Well under SQLite's
#: host-parameter ceiling, which builds before 3.32 put at 999.
_IN_CLAUSE_LIMIT: Final = 900

#: Parents or rows hydrated by one bulk read, which bounds the rows held as ORM objects at once.
_BULK_READ: Final = 500


class SqlRepository(Generic[T]):
    """Generic repository driven by one ``EntityMapping``.

    Fourteen entity types share this implementation because they share a shape:
    a UUID primary key and at most one parent. Anything that needs more than
    that is a query a service should express, not a method the port should grow.
    """

    def __init__(self, session: Session, mapping: m.EntityMapping[T]) -> None:
        self._session = session
        self._mapping = mapping

    def _row(self, entity_id: UUID) -> Any:
        return self._session.get(self._mapping.row, entity_id)

    def _write_children(self, entity: T, *, inserting: bool) -> None:
        if self._mapping.write_children is not None:
            self._mapping.write_children(self._session, entity, inserting=inserting)

    def _flush(self) -> None:
        # Only the constraint case is caught here, so that a caller wrapping a
        # single ``add()`` sees the right type at the point of the call. Anything
        # broader — a lock, an unusable file — propagates to ``unit_of_work``,
        # which translates it on the way out; there is nothing to gain from
        # naming those twice.
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc

    def add(self, entity: T) -> T:
        if self._row(entity.id) is not None:
            raise EntityAlreadyExists(
                f"{self._mapping.row.__tablename__} {entity.id} already exists"
            )
        self._session.add(self._mapping.to_row(entity))
        # Flushed **before** the children, because they carry a foreign key to
        # the row just added and there is no ORM relationship for SQLAlchemy to
        # order the two by. It used to happen by accident, through the autoflush
        # of a child writer's opening `delete(...)`; without this line, dropping
        # such a delete answers `FOREIGN KEY constraint failed`.
        self._flush()
        self._write_children(entity, inserting=True)
        self._flush()
        return entity

    def add_many(self, entities: Sequence[T]) -> list[T]:
        if not entities:
            return []
        stored = self._stored_ids([entity.id for entity in entities])
        seen: set[UUID] = set()
        for entity in entities:
            if entity.id in stored or entity.id in seen:
                raise EntityAlreadyExists(
                    f"{self._mapping.row.__tablename__} {entity.id} already exists"
                )
            seen.add(entity.id)
        self._session.add_all([self._mapping.to_row(entity) for entity in entities])
        # Every row before any child, for the reason `add` flushes between them.
        self._flush()
        for entity in entities:
            self._write_children(entity, inserting=True)
        self._flush()
        return list(entities)

    def _stored_ids(self, ids: Sequence[UUID]) -> set[UUID]:
        id_column = cast(Any, self._mapping.row).id
        found: set[UUID] = set()
        for start in range(0, len(ids), _IN_CLAUSE_LIMIT):
            chunk = ids[start : start + _IN_CLAUSE_LIMIT]
            found.update(self._session.scalars(select(id_column).where(id_column.in_(chunk))))
        return found

    def update(self, entity: T) -> T:
        if self._row(entity.id) is None:
            raise EntityNotFound(f"no {self._mapping.row.__tablename__} with id {entity.id}")
        self._session.merge(self._mapping.to_row(entity))
        self._write_children(entity, inserting=False)
        self._flush()
        return entity

    def get(self, entity_id: UUID) -> T | None:
        row = self._row(entity_id)
        return None if row is None else self._mapping.to_domain(self._session, row)

    def get_many(self, entity_ids: Sequence[UUID]) -> dict[UUID, T]:
        return {one.id: one for one in self._bulk("id", entity_ids)}

    def list_many(self, parent_ids: Sequence[UUID]) -> dict[UUID, list[T]]:
        parent_column = self._mapping.parent_column
        if parent_column is None:
            raise ValueError(
                f"{self._mapping.row.__tablename__} is a root entity: it has no parent"
            )
        found: dict[UUID, list[T]] = {}
        for one in self._bulk(parent_column, parent_ids):
            found.setdefault(getattr(one, parent_column), []).append(one)
        return found

    def _bulk(self, column: str, ids: Sequence[UUID]) -> Iterator[T]:
        """The rows whose ``column`` is one of ``ids``, in insertion order within a block."""
        wanted = tuple(dict.fromkeys(ids))
        keyed = getattr(self._mapping.row, column)
        for start in range(0, len(wanted), _BULK_READ):
            block = wanted[start : start + _BULK_READ]
            rows = self._session.scalars(
                select(self._mapping.row).where(keyed.in_(block)).order_by(text("rowid"))
            ).all()
            # Held until the block is mapped: the session keeps only a weak reference.
            related = (
                None
                if self._mapping.preload is None
                else self._mapping.preload(self._session, rows)
            )
            for row in rows:
                yield self._mapping.to_domain(self._session, row)
            del related

    def list(self, parent_id: UUID | None = None) -> list[T]:
        parent_column = self._mapping.parent_column
        if parent_id is not None and parent_column is None:
            raise ValueError(
                f"{self._mapping.row.__tablename__} is a root entity: it has no parent"
            )
        statement = select(self._mapping.row)
        if parent_id is not None and parent_column is not None:
            statement = statement.where(getattr(self._mapping.row, parent_column) == parent_id)
        rows = list(self._session.scalars(statement.order_by(text("rowid"))))
        return [self._mapping.to_domain(self._session, row) for row in rows]

    def delete(self, entity_id: UUID) -> bool:
        row = self._row(entity_id)
        if row is None:
            return False
        self._session.delete(row)
        self._flush()
        return True


class SqlAssetDepthRepository:
    """The ``asset_depth`` descriptors, keyed by the asset they belong to."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, asset_id: UUID) -> AssetDepth | None:
        row = self._session.get(t.AssetDepthRow, asset_id)
        return None if row is None else m.asset_depth_to_domain(row)

    def get_many(self, asset_ids: Sequence[UUID]) -> dict[UUID, AssetDepth]:
        wanted = list(dict.fromkeys(asset_ids))
        found: dict[UUID, AssetDepth] = {}
        for start in range(0, len(wanted), _BULK_READ):
            rows = self._session.scalars(
                select(t.AssetDepthRow).where(
                    t.AssetDepthRow.asset_id.in_(wanted[start : start + _BULK_READ])
                )
            )
            found.update((row.asset_id, m.asset_depth_to_domain(row)) for row in rows)
        return found

    def put(self, depth: AssetDepth) -> AssetDepth:
        self._session.merge(m.asset_depth_to_row(depth))
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc
        return depth

    def delete(self, asset_id: UUID) -> bool:
        row = self._session.get(t.AssetDepthRow, asset_id)
        if row is None:
            return False
        self._session.delete(row)
        self._session.flush()
        return True


class SqlEmbeddingRepository:
    """The ``asset_embedding`` descriptors, found by the asset they belong to."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def for_asset(self, asset_id: UUID) -> list[StoredEmbedding]:
        return self.for_assets([asset_id]).get(asset_id, [])

    def for_assets(self, asset_ids: Sequence[UUID]) -> dict[UUID, list[StoredEmbedding]]:
        wanted = list(dict.fromkeys(asset_ids))
        found: dict[UUID, list[StoredEmbedding]] = {}
        for start in range(0, len(wanted), _IN_CLAUSE_LIMIT):
            rows = self._session.scalars(
                select(t.AssetEmbeddingRow)
                .where(t.AssetEmbeddingRow.asset_id.in_(wanted[start : start + _IN_CLAUSE_LIMIT]))
                .order_by(t.AssetEmbeddingRow.created_at, t.AssetEmbeddingRow.key)
            )
            for row in rows:
                found.setdefault(row.asset_id, []).append(m.stored_embedding_to_domain(row))
        return found

    def put(self, embedding: StoredEmbedding) -> StoredEmbedding:
        held = self._session.get(t.AssetEmbeddingRow, (embedding.key, embedding.asset_id))
        if held is not None:
            return m.stored_embedding_to_domain(held)
        self._session.add(m.stored_embedding_to_row(embedding))
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc
        return embedding


class SqlExampleBankRepository:
    """The ``class_example_bank_entry`` rows of one bank, found by its three-part key."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def entries(
        self, project_id: UUID, schema_version: int, label_class: str
    ) -> list[ExampleBankEntry]:
        rows = self._session.scalars(
            select(t.ClassExampleBankEntryRow)
            .where(t.ClassExampleBankEntryRow.project_id == project_id)
            .where(t.ClassExampleBankEntryRow.schema_version == schema_version)
            .where(t.ClassExampleBankEntryRow.label_class == label_class)
            .order_by(
                t.ClassExampleBankEntryRow.polarity,
                t.ClassExampleBankEntryRow.source_id,
                t.ClassExampleBankEntryRow.position,
                t.ClassExampleBankEntryRow.occurrence_id,
                t.ClassExampleBankEntryRow.entry_key,
            )
        )
        return [m.example_bank_entry_to_domain(row) for row in rows]

    def add(self, project_id: UUID, entry: ExampleBankEntry) -> bool:
        row = m.example_bank_entry_to_row(project_id, entry)
        key = (
            project_id,
            row.schema_version,
            row.label_class,
            row.polarity,
            row.occurrence_id,
            row.entry_key,
        )
        if self._session.get(t.ClassExampleBankEntryRow, key) is not None:
            return False
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc
        return True

    def remove(
        self,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        polarity: ExamplePolarity,
        occurrence_id: UUID,
        entry_key: str,
    ) -> bool:
        row = self._session.get(
            t.ClassExampleBankEntryRow,
            (project_id, schema_version, label_class, polarity.value, occurrence_id, entry_key),
        )
        if row is None:
            return False
        self._session.delete(row)
        self._session.flush()
        return True


class SqlCurationViewRepository:
    """The ``curation_view`` rows of a project, with their revisions and items.

    A revision and its items are written once, together; afterwards only an item's two
    status columns change, and only through :meth:`set_status`.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def views(self, project_id: UUID) -> list[CurationView]:
        counted = (
            select(t.CurationViewRow, func.count(t.CurationViewRevisionRow.id))
            .outerjoin(
                t.CurationViewRevisionRow, t.CurationViewRevisionRow.view_id == t.CurationViewRow.id
            )
            .where(t.CurationViewRow.project_id == project_id)
            .group_by(t.CurationViewRow.id)
            .order_by(t.CurationViewRow.created_at, t.CurationViewRow.name)
        )
        return [
            m.curation_view_to_domain(row, count) for row, count in self._session.execute(counted)
        ]

    def view(self, project_id: UUID, name: str) -> CurationView | None:
        row = self._session.scalars(
            select(t.CurationViewRow)
            .where(t.CurationViewRow.project_id == project_id)
            .where(t.CurationViewRow.name == name)
        ).first()
        if row is None:
            return None
        count = self._session.scalar(
            select(func.count(t.CurationViewRevisionRow.id)).where(
                t.CurationViewRevisionRow.view_id == row.id
            )
        )
        return m.curation_view_to_domain(row, int(count or 0))

    def add_view(self, view: CurationView) -> CurationView:
        self._session.add(m.curation_view_to_row(view))
        self._flush()
        return view

    def delete_view(self, view_id: UUID) -> bool:
        row = self._session.get(t.CurationViewRow, view_id)
        if row is None:
            return False
        self._session.delete(row)
        self._flush()
        return True

    def revision(self, view_id: UUID, number: int | None = None) -> CurationViewRevision | None:
        statement = select(t.CurationViewRevisionRow).where(
            t.CurationViewRevisionRow.view_id == view_id
        )
        if number is None:
            statement = statement.order_by(t.CurationViewRevisionRow.number.desc()).limit(1)
        else:
            statement = statement.where(t.CurationViewRevisionRow.number == number)
        row = self._session.scalars(statement).first()
        return None if row is None else m.curation_revision_to_domain(row)

    def add_revision(
        self, revision: CurationViewRevision, items: Sequence[CurationItem], *, at: datetime
    ) -> CurationViewRevision:
        self._session.add(m.curation_revision_to_row(revision))
        self._flush()
        if items:
            self._session.execute(
                insert(t.CurationViewItemRow),
                [_columns_of(m.curation_item_to_row(revision.id, item)) for item in items],
            )
        self._session.execute(
            update(t.CurationViewRow)
            .where(t.CurationViewRow.id == revision.view_id)
            .values(updated_at=at.isoformat())
        )
        self._flush()
        return revision

    def items(
        self,
        revision_id: UUID,
        *,
        status: CurationItemStatus | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[CurationItem]:
        statement = select(t.CurationViewItemRow).where(
            t.CurationViewItemRow.revision_id == revision_id
        )
        if status is not None:
            statement = statement.where(t.CurationViewItemRow.status == status.value)
        statement = statement.order_by(t.CurationViewItemRow.position).offset(offset)
        if limit is not None:
            statement = statement.limit(limit)
        return [m.curation_item_to_domain(row) for row in self._session.scalars(statement)]

    def counts(self, revision_id: UUID) -> dict[CurationItemStatus, int]:
        found = dict.fromkeys(CurationItemStatus, 0)
        rows = self._session.execute(
            select(t.CurationViewItemRow.status, func.count())
            .where(t.CurationViewItemRow.revision_id == revision_id)
            .group_by(t.CurationViewItemRow.status)
        )
        for status, count in rows:
            found[CurationItemStatus(status)] = int(count)
        return found

    def statuses(self, view_id: UUID) -> dict[str, tuple[CurationItemStatus, datetime | None]]:
        """Each key's most recently set status across the view's revisions, ``pending`` included.

        A status nobody set has no ``status_at`` and is not a decision, so it is skipped; among
        the rest the newest ``status_at`` wins, and a tie goes to the higher revision.
        """
        rows = self._session.execute(
            select(
                t.CurationViewItemRow.item_key,
                t.CurationViewItemRow.status,
                t.CurationViewItemRow.status_at,
            )
            .join(
                t.CurationViewRevisionRow,
                t.CurationViewRevisionRow.id == t.CurationViewItemRow.revision_id,
            )
            .where(t.CurationViewRevisionRow.view_id == view_id)
            .where(t.CurationViewItemRow.status_at.is_not(None))
            .order_by(t.CurationViewRevisionRow.number)
        )
        found: dict[str, tuple[CurationItemStatus, datetime]] = {}
        for key, status, at in rows:
            if at is None:
                continue
            when = datetime.fromisoformat(at)
            held = found.get(key)
            if held is None or when >= held[1]:
                found[key] = (CurationItemStatus(status), when)
        return dict(found)

    def set_status(
        self, revision_id: UUID, key: str, status: CurationItemStatus, at: datetime
    ) -> CurationItem | None:
        row = self._session.scalars(
            select(t.CurationViewItemRow)
            .where(t.CurationViewItemRow.revision_id == revision_id)
            .where(t.CurationViewItemRow.item_key == key)
        ).first()
        if row is None:
            return None
        row.status = status.value
        row.status_at = at.isoformat()
        self._flush()
        return m.curation_item_to_domain(row)

    def _flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc


def _columns_of(row: Any) -> dict[str, Any]:
    return {column.key: getattr(row, column.key) for column in inspect(type(row)).columns}


class SqlIngestInputRepository:
    """The ``ingest_input`` rows, found by whichever owner has the id."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, attempt_id: UUID, inputs: Sequence[IngestInput]) -> None:
        self._session.execute(delete(t.IngestInputRow).where(_owned_by(attempt_id)))
        if not inputs:
            return
        named = list({one.asset_id for one in inputs if one.asset_id is not None})
        stored: set[UUID] = set()
        for at in range(0, len(named), _IN_CLAUSE_LIMIT):
            block = named[at : at + _IN_CLAUSE_LIMIT]
            stored.update(
                self._session.scalars(select(t.AssetRow.id).where(t.AssetRow.id.in_(block)))
            )
        rows = [
            one.model_dump() | {"asset_id": one.asset_id if one.asset_id in stored else None}
            for one in inputs
        ]
        try:
            self._session.execute(insert(t.IngestInputRow), rows)
        except IntegrityError as exc:
            raise _constraint_violated(exc) from exc

    def tally(self, attempt_id: UUID) -> IngestInputTally | None:
        row = t.IngestInputRow
        counts = {
            outcome: (total, total - kept)
            for outcome, total, kept in self._session.execute(
                select(row.outcome, func.count(), func.count(row.asset_id))
                .where(_owned_by(attempt_id))
                .group_by(row.outcome)
            )
        }
        if not counts:
            return None
        new = counts.get(IngestInputOutcome.NEW, (0, 0))
        reused = counts.get(IngestInputOutcome.REUSED, (0, 0))
        return IngestInputTally(
            new=new[0],
            reused=reused[0],
            repeated=counts.get(IngestInputOutcome.REPEATED, (0, 0))[0],
            deleted=new[1] + reused[1],
        )

    def page(
        self, attempt_id: UUID, *, outcome: IngestInputOutcome | None, limit: int, offset: int
    ) -> list[IngestInput]:
        statement = select(t.IngestInputRow).where(_owned_by(attempt_id))
        if outcome is not None:
            statement = statement.where(t.IngestInputRow.outcome == outcome)
        rows = self._session.scalars(
            statement.order_by(t.IngestInputRow.position).limit(limit).offset(offset)
        )
        return [m.ingest_input_to_domain(row) for row in rows]

    def first_reads(self, batch_id: UUID) -> dict[UUID, dict[UUID, IngestInputOutcome]]:
        row = t.IngestInputRow
        held = select(t.BatchAssetRow.asset_id).where(t.BatchAssetRow.batch_id == batch_id)
        found: dict[UUID, dict[UUID, IngestInputOutcome]] = {}
        for owner, owned, finished in (
            (t.IngestJobRow, row.ingest_job_id, IngestState.COMPLETED),
            (t.VideoImportRow, row.video_import_id, VideoImportState.COMMITTED),
        ):
            for source_id, asset_id, created in self._session.execute(
                select(
                    owner.source_id,
                    row.asset_id,
                    func.max(case((row.outcome == IngestInputOutcome.NEW, 1), else_=0)),
                )
                .select_from(row)
                .join(owner, owner.id == owned)
                .where(owner.batch_id == batch_id, owner.state == finished)
                .where(row.asset_id.in_(held), row.outcome != IngestInputOutcome.REPEATED)
                .group_by(owner.source_id, row.asset_id)
            ):
                outcome = IngestInputOutcome.NEW if created else IngestInputOutcome.REUSED
                found.setdefault(source_id, {})[cast(UUID, asset_id)] = outcome
        return found


def _owned_by(attempt_id: UUID) -> Any:
    row = t.IngestInputRow
    return or_(row.ingest_job_id == attempt_id, row.video_import_id == attempt_id)


class SqlUnitOfWork:
    """The repositories of one transaction, all sharing a single session."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self.workspaces = SqlRepository(session, m.WORKSPACES)
        self.projects = SqlRepository(session, m.PROJECTS)
        self.schemas = SqlRepository(session, m.SCHEMAS)
        self.schema_drafts = SqlRepository(session, m.SCHEMA_DRAFTS)
        self.sources = SqlRepository(session, m.SOURCES)
        self.video_imports = SqlRepository(session, m.VIDEO_IMPORTS)
        self.video_import_frames = SqlRepository(session, m.VIDEO_IMPORT_FRAMES)
        self.ingest_jobs = SqlRepository(session, m.INGEST_JOBS)
        self.frame_occurrences = SqlRepository(session, m.FRAME_OCCURRENCES)
        self.ingest_inputs = SqlIngestInputRepository(session)
        self.tracks = SqlRepository(session, m.TRACKS)
        self.track_observations = SqlRepository(session, m.TRACK_OBSERVATIONS)
        self.assets = SqlRepository(session, m.ASSETS)
        self.asset_depths = SqlAssetDepthRepository(session)
        self.embeddings = SqlEmbeddingRepository(session)
        self.example_banks = SqlExampleBankRepository(session)
        self.batches = SqlRepository(session, m.BATCHES)
        self.task_groups = SqlRepository(session, m.TASK_GROUPS)
        self.annotation_jobs = SqlRepository(session, m.ANNOTATION_JOBS)
        self.annotations = SqlRepository(session, m.ANNOTATIONS)
        self.datasets = SqlRepository(session, m.DATASETS)
        self.dataset_members = SqlRepository(session, m.DATASET_MEMBERS)
        self.dataset_changes = SqlRepository(session, m.DATASET_CHANGES)
        self.releases = SqlRepository(session, m.RELEASES)
        self.preprocessing_recipes = SqlRepository(session, m.PREPROCESSING_RECIPES)
        self.curation_views = SqlCurationViewRepository(session)
        self.tokens = SqlRepository(session, m.TOKENS)
        self.jobs = SqlRepository(session, m.BACKGROUND_JOBS)
        self.inference_connections = SqlRepository(session, m.INFERENCE_CONNECTIONS)

    def claim_job(
        self, *, worker: str, now: datetime, job_id: UUID | None = None
    ) -> BackgroundJob | None:
        """One guarded ``UPDATE`` — see the port's docstring for why it exists.

        Two statements, and the **second** one is the whole guarantee. The first
        only nominates a candidate; the ``UPDATE`` then re-tests ``state =
        'queued'`` on that exact id while holding the write lock, so between the
        test and the write there is no window at all. Two dispatchers that both
        nominate the same row therefore produce one winner and one ``rowcount``
        of zero — never two runners.

        The loser answers ``None`` even when another job was queued behind the
        one it lost. That is deliberate rather than a shortcoming: it is
        indistinguishable from an empty queue to the caller, both mean "ask
        again", and the alternative is a retry loop inside a store that has no
        business deciding how long anybody waits.

        ``attempt`` is incremented from the column rather than from a value read
        in Python, so a count cannot be lost to the same race.

        The final ``get`` is not a re-check — the write already decided. It
        hydrates the row this caller now owns, inside this transaction, so
        nothing can change it before the caller sees it.
        """
        nominated = select(t.JobRow.id).where(t.JobRow.state == BackgroundJobState.QUEUED)
        if job_id is not None:
            nominated = nominated.where(t.JobRow.id == job_id)
        candidate = self._session.scalar(
            nominated
            # ``rowid`` breaks a tie, and ties are real: ``created_at`` has
            # microsecond resolution and two jobs queued by one request handler
            # can share one. Without it "oldest first" would be arbitrary among
            # them, which is the kind of ordering a test discovers on CI.
            .order_by(t.JobRow.created_at, text("rowid")).limit(1)
        )
        if candidate is None:
            return None

        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.JobRow)
                .where(t.JobRow.id == candidate)
                .where(t.JobRow.state == BackgroundJobState.QUEUED)
                .values(
                    state=BackgroundJobState.RUNNING,
                    started_at=now.isoformat(),
                    worker=worker,
                    attempt=t.JobRow.attempt + 1,
                )
            ),
        )
        if result.rowcount != 1:
            return None
        return self.jobs.get(candidate)

    def abandon_job(
        self,
        job_id: UUID,
        *,
        worker: str | None,
        reason: str,
        now: datetime,
        error_code: str | None = None,
    ) -> bool:
        held = t.JobRow.worker.is_(None) if worker is None else t.JobRow.worker == worker
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.JobRow)
                .where(t.JobRow.id == job_id)
                .where(t.JobRow.state == BackgroundJobState.RUNNING)
                .where(held)
                .values(
                    state=BackgroundJobState.FAILED,
                    error=reason,
                    error_code=error_code,
                    finished_at=now.isoformat(),
                )
            ),
        )
        return result.rowcount == 1

    def settle_job(
        self, job_id: UUID, outcome: BackgroundJobOutcome, *, worker: str | None, now: datetime
    ) -> bool:
        values: dict[str, Any] = {
            "state": outcome.state,
            "error": outcome.error,
            "error_code": outcome.error_code,
            "processed": outcome.processed,
            "failures": [failure.model_dump(mode="json") for failure in outcome.failures],
            "finished_at": now.isoformat(),
        }
        if outcome.total is not None:
            values["total"] = outcome.total
        if outcome.result:
            values["result"] = dict(outcome.result)
        statement = (
            update(t.JobRow)
            .where(t.JobRow.id == job_id)
            .where(t.JobRow.state == BackgroundJobState.RUNNING)
        )
        if worker is not None:
            statement = statement.where(t.JobRow.worker == worker)
        result = cast("CursorResult[Any]", self._session.execute(statement.values(**values)))
        return result.rowcount == 1

    def record_job_result(
        self, job_id: UUID, result: Mapping[str, JsonValue], *, worker: str
    ) -> bool:
        result_ = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.JobRow)
                .where(t.JobRow.id == job_id)
                .where(t.JobRow.state == BackgroundJobState.RUNNING)
                .where(t.JobRow.worker == worker)
                .values(result=dict(result))
            ),
        )
        return result_.rowcount == 1

    def require_live_run(self, fence: RunFence) -> None:
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.JobRow)
                .where(t.JobRow.id == fence.job_id)
                .where(t.JobRow.state == BackgroundJobState.RUNNING)
                .where(t.JobRow.worker == fence.worker)
                .values(worker=t.JobRow.worker)
            ),
        )
        if result.rowcount != 1:
            raise PreLabelRunSuperseded(
                f"pre-label run {fence.job_id} is no longer running under {fence.worker!r}; "
                "it was settled under this run, which therefore writes nothing more"
            )

    def request_job_cancel(self, job_id: UUID, *, now: datetime) -> BackgroundJob | None:
        """Two guarded ``UPDATE`` statements, queued first — see the port for the race they close.

        A row claimed between the two statements is caught by the second, so it is
        flagged rather than missed; a row settled before either matches neither.
        """
        moves: tuple[tuple[BackgroundJobState, dict[str, Any]], ...] = (
            (
                BackgroundJobState.QUEUED,
                {
                    "state": BackgroundJobState.CANCELLED,
                    "cancel_requested": True,
                    "finished_at": now.isoformat(),
                },
            ),
            (BackgroundJobState.RUNNING, {"cancel_requested": True}),
        )
        for guard, values in moves:
            result = cast(
                "CursorResult[Any]",
                self._session.execute(
                    update(t.JobRow)
                    .where(t.JobRow.id == job_id)
                    .where(t.JobRow.state == guard)
                    .values(**values)
                ),
            )
            if result.rowcount == 1:
                break
        return self.jobs.get(job_id)

    def record_job_progress(
        self,
        job_id: UUID,
        *,
        processed: int,
        total: int | None,
        failures: Sequence[ItemFailure],
    ) -> bool:
        values: dict[str, Any] = {
            "processed": processed,
            "failures": [failure.model_dump(mode="json") for failure in failures],
        }
        if total is not None:
            values["total"] = total
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.JobRow)
                .where(t.JobRow.id == job_id)
                .where(t.JobRow.state == BackgroundJobState.RUNNING)
                .values(**values)
            ),
        )
        return result.rowcount == 1

    def job_head(self, job_id: UUID) -> AnnotationJob | None:
        row = self._session.get(t.AnnotationJobRow, job_id)
        return None if row is None else m.job_head(row)

    def batch_head(self, batch_id: UUID) -> Batch | None:
        row = self._session.get(t.BatchRow, batch_id)
        return None if row is None else m.batch_head(row)

    def progress_of(self, job_id: UUID, asset_ids: Collection[UUID]) -> dict[UUID, AssetProgress]:
        wanted = list(dict.fromkeys(asset_ids))
        found: dict[UUID, AssetProgress] = {}
        carried = t.AnnotationJobAssetRow
        for start in range(0, len(wanted), _IN_CLAUSE_LIMIT):
            rows = self._session.execute(
                select(carried.asset_id, carried.progress)
                .where(carried.job_id == job_id)
                .where(carried.asset_id.in_(wanted[start : start + _IN_CLAUSE_LIMIT]))
            ).all()
            found.update({asset_id: AssetProgress(state) for asset_id, state in rows})
        return found

    def set_asset_progress(
        self,
        job_id: UUID,
        asset_id: UUID,
        *,
        expected: AssetProgress,
        progress: AssetProgress,
        touched_at: datetime,
        bulk: bool = False,
        pre_labeled_revision: str | None = None,
    ) -> AssetProgress | None:
        """One guarded ``UPDATE`` — see the port's docstring for why it exists.

        The guard is the third ``WHERE`` term, and it is what makes a successful
        return mean the write is durable: SQLite evaluates it while holding the
        write lock, so between testing ``progress = :expected`` and storing the
        new value there is no window at all for another connection to fit into.
        Reading first and writing second — which is what every other write here
        does through ``Repository.update`` — has exactly that window, and it is
        wide enough to fit two whole requests.

        ``rowcount`` is the answer, not a follow-up read: zero means the guard
        failed, and the ``SELECT`` after it is only to say *where the asset is*
        rather than to decide whether the write happened. That second read runs
        inside this transaction, so a third writer cannot change what it reports
        before this one commits.

        ``touched_at`` rides in the same ``values``, so it is stamped under the
        same guard: a write that loses the race writes neither column, and there
        is no ordering in which the timestamp records work that did not happen.
        """
        # `Session.execute` is typed as returning `Result`, which has no
        # `rowcount`; a DML statement always yields the `CursorResult` that does.
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.AnnotationJobAssetRow)
                .where(t.AnnotationJobAssetRow.job_id == job_id)
                .where(t.AnnotationJobAssetRow.asset_id == asset_id)
                .where(t.AnnotationJobAssetRow.progress == expected)
                .values(
                    progress=progress,
                    touched_at=touched_at.isoformat(),
                    bulk_confirmed=1 if bulk else None,
                    pre_labeled_revision=pre_labeled_revision,
                )
            ),
        )
        if result.rowcount == 1:
            return None

        stored = self._session.scalar(
            select(t.AnnotationJobAssetRow.progress)
            .where(t.AnnotationJobAssetRow.job_id == job_id)
            .where(t.AnnotationJobAssetRow.asset_id == asset_id)
        )
        if stored is None:
            raise EntityNotFound(f"job {job_id} does not carry asset {asset_id}")
        return AssetProgress(stored)

    def pre_labeled_revision(self, job_id: UUID, asset_id: UUID) -> str | None:
        return self._session.scalar(
            select(t.AnnotationJobAssetRow.pre_labeled_revision)
            .where(t.AnnotationJobAssetRow.job_id == job_id)
            .where(t.AnnotationJobAssetRow.asset_id == asset_id)
        )

    def read_snapshot(self) -> None:
        """Open SQLite's read transaction and read once, which is what fixes the snapshot.

        pysqlite opens a transaction only before DML, so without this each
        ``SELECT`` of a read-only unit of work would see the latest commit. A
        plain ``SELECT`` opens none, so a read made before this call goes
        undetected; a repeat call or one after a write raises ``RuntimeError``.
        """
        connection = self._session.connection()
        driver = cast(sqlite3.Connection, connection.connection.dbapi_connection)
        if driver.in_transaction:
            raise RuntimeError(
                "read_snapshot must be the first call in the unit of work: a transaction "
                "is already open, from an earlier read_snapshot or a write"
            )
        connection.exec_driver_sql("BEGIN")
        connection.exec_driver_sql("SELECT count(*) FROM sqlite_master").all()

    def evidence_mark(self, dataset_id: UUID) -> str | None:
        mark = t.DatasetEvidenceMarkRow
        found = self._session.execute(
            select(mark.number, mark.nonce).where(mark.dataset_id == dataset_id)
        ).one_or_none()
        return None if found is None else f"{found.number}-{found.nonce}"

    def hold_writes(self) -> None:
        """A no-op ``UPDATE`` of the one workspace row: SQLite's write lock, taken now."""
        self._session.execute(update(t.WorkspaceRow).values(name=t.WorkspaceRow.name))

    def set_job_state(
        self,
        job_id: UUID,
        *,
        expected: AnnotationJobState,
        state: AnnotationJobState,
    ) -> AnnotationJobState | None:
        """One guarded ``UPDATE`` on the job's ``state`` — see the port's docstring.

        Same shape as :meth:`set_asset_progress`: the ``WHERE state = :expected``
        term is evaluated under SQLite's write lock, and ``rowcount`` is the
        answer. The ``SELECT`` after a miss only reports where the job is.
        """
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.AnnotationJobRow)
                .where(t.AnnotationJobRow.id == job_id)
                .where(t.AnnotationJobRow.state == expected)
                .values(state=state)
            ),
        )
        if result.rowcount == 1:
            return None

        stored = self._session.scalar(
            select(t.AnnotationJobRow.state).where(t.AnnotationJobRow.id == job_id)
        )
        if stored is None:
            raise EntityNotFound(f"no job {job_id}")
        return AnnotationJobState(stored)

    def set_batch_state(
        self,
        batch_id: UUID,
        *,
        expected: BatchState,
        state: BatchState,
    ) -> BatchState | None:
        """One guarded ``UPDATE`` on the batch's ``state`` — :meth:`set_job_state`'s shape."""
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.BatchRow)
                .where(t.BatchRow.id == batch_id)
                .where(t.BatchRow.state == expected)
                .values(state=state)
            ),
        )
        if result.rowcount == 1:
            return None

        stored = self._session.scalar(select(t.BatchRow.state).where(t.BatchRow.id == batch_id))
        if stored is None:
            raise EntityNotFound(f"no batch {batch_id}")
        return BatchState(stored)

    def set_batch_name(self, batch_id: UUID, name: str) -> bool:
        return self._set_batch_columns(batch_id, name=name)

    def set_batch_schema_version(self, batch_id: UUID, schema_version: int) -> bool:
        return self._set_batch_columns(batch_id, schema_version=schema_version)

    def _set_batch_columns(self, batch_id: UUID, **values: Any) -> bool:
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.BatchRow).where(t.BatchRow.id == batch_id).values(**values)
            ),
        )
        return result.rowcount == 1

    def set_video_import_state(
        self,
        import_id: UUID,
        *,
        expected: VideoImportState,
        state: VideoImportState,
    ) -> VideoImportState | None:
        """One guarded ``UPDATE`` on the session's ``state`` — :meth:`set_batch_state`'s shape."""
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.VideoImportRow)
                .where(t.VideoImportRow.id == import_id)
                .where(t.VideoImportRow.state == expected)
                .values(state=state)
            ),
        )
        if result.rowcount == 1:
            return None

        stored = self._session.scalar(
            select(t.VideoImportRow.state).where(t.VideoImportRow.id == import_id)
        )
        if stored is None:
            raise EntityNotFound(f"no video import {import_id}")
        return VideoImportState(stored)

    def last_touched(self, job_id: UUID) -> datetime | None:
        """One ``max()`` over the job's rows — see the port's docstring.

        The aggregate runs on the stored **strings**, and that is sound rather
        than lucky: every timestamp in this schema is written by
        ``datetime.isoformat()`` at a fixed UTC offset, and ISO-8601 in that form
        orders lexicographically exactly as it orders chronologically. A column
        holding two different offsets would not, which is one more reason the
        write side stamps in one place.

        ``max()`` over no rows, or over rows that are all NULL, is NULL — so a
        job whose assets nobody has touched needs no separate branch here.
        """
        stamped = self._session.scalar(
            select(func.max(t.AnnotationJobAssetRow.touched_at)).where(
                t.AnnotationJobAssetRow.job_id == job_id
            )
        )
        return None if stamped is None else datetime.fromisoformat(stamped)

    def asset_touched(self, job_id: UUID, asset_id: UUID) -> datetime | None:
        stamped = self._session.scalar(
            select(t.AnnotationJobAssetRow.touched_at)
            .where(t.AnnotationJobAssetRow.job_id == job_id)
            .where(t.AnnotationJobAssetRow.asset_id == asset_id)
        )
        return None if stamped is None else datetime.fromisoformat(stamped)

    def progress_held(
        self,
        asset_ids: Collection[UUID],
        *,
        progress: Collection[AssetProgress],
        outside_batch: UUID,
    ) -> list[ProgressHeld]:
        held = t.AnnotationJobAssetRow
        rows = self._session.execute(
            select(held.asset_id, held.job_id, held.progress, t.BatchRow.state, held.touched_at)
            .join(t.AnnotationJobRow, t.AnnotationJobRow.id == held.job_id)
            .join(t.TaskGroupRow, t.TaskGroupRow.id == t.AnnotationJobRow.task_group_id)
            .join(t.BatchRow, t.BatchRow.id == t.TaskGroupRow.batch_id)
            .where(held.asset_id.in_(list(asset_ids)))
            .where(held.progress.in_([state.value for state in progress]))
            .where(t.TaskGroupRow.batch_id != outside_batch)
        ).all()
        return [
            ProgressHeld(
                asset_id=asset_id,
                job_id=job_id,
                progress=AssetProgress(state),
                batch_state=BatchState(batch_state),
                touched_at=None if stamped is None else datetime.fromisoformat(stamped),
            )
            for asset_id, job_id, state, batch_state, stamped in rows
        ]

    def open_batch_work_on_members(self, dataset_id: UUID) -> list[OpenBatchWork]:
        return self._open_batch_work(dataset_id)

    def members_emptied_under_open_work(self, dataset_id: UUID) -> list[OpenBatchWork]:
        held = t.AnnotationJobAssetRow
        return self._open_batch_work(
            dataset_id,
            held.began_labeled == 1,
            ~exists().where(t.AnnotationRow.asset_id == held.asset_id),
        )

    def emptied_without_review(self, asset_ids: Collection[UUID]) -> list[EmptiedAsset]:
        held, kept = t.AnnotationJobAssetRow, t.EmptiedInDeletedBatchRow
        # Stamps compare as stored, for the reason ``last_touched`` gives.
        evidence: dict[UUID, tuple[str, str, UUID, str]] = {}
        judged: dict[UUID, str] = {}

        def emptied(asset_id: UUID, batch_id: UUID, name: str, at: str) -> None:
            found = (at, str(batch_id), batch_id, name)
            evidence[asset_id] = max(evidence.get(asset_id, found), found)

        ids = iter(asset_ids)
        while chunk := list(islice(ids, _ID_CHUNK)):
            rows = self._session.execute(
                select(
                    held.asset_id,
                    t.BatchRow.id,
                    t.BatchRow.name,
                    t.BatchRow.state,
                    held.progress,
                    held.began_labeled,
                    held.touched_at,
                )
                .join(t.AnnotationJobRow, t.AnnotationJobRow.id == held.job_id)
                .join(t.TaskGroupRow, t.TaskGroupRow.id == t.AnnotationJobRow.task_group_id)
                .join(t.BatchRow, t.BatchRow.id == t.TaskGroupRow.batch_id)
                .where(held.asset_id.in_(chunk), held.touched_at.is_not(None))
                .where(~exists().where(t.AnnotationRow.asset_id == held.asset_id))
            )
            for asset_id, batch_id, name, state, progress, began, stamped in rows:
                at = cast(str, stamped)
                promotable = progress in PROMOTABLE_PROGRESS
                if began == 1 and not (promotable and state == BatchState.COMPLETED):
                    emptied(asset_id, batch_id, name, at)
                elif promotable:
                    judged[asset_id] = max(judged.get(asset_id, at), at)
            for asset_id, batch_id, name, at in self._session.execute(
                select(kept.asset_id, kept.batch_id, kept.batch_name, kept.touched_at)
                .where(kept.asset_id.in_(chunk))
                .where(~exists().where(t.AnnotationRow.asset_id == kept.asset_id))
            ):
                emptied(asset_id, batch_id, name, at)
        return [
            EmptiedAsset(asset_id=asset_id, batch_id=batch_id, batch_name=name)
            for asset_id, (at, _, batch_id, name) in evidence.items()
            if asset_id not in judged or judged[asset_id] <= at
        ]

    def _open_batch_work(
        self, dataset_id: UUID, *narrowing: ColumnElement[bool]
    ) -> list[OpenBatchWork]:
        held = t.AnnotationJobAssetRow
        rows = self._session.execute(
            select(t.BatchRow.id, held.asset_id)
            .distinct()
            .join(t.TaskGroupRow, t.TaskGroupRow.batch_id == t.BatchRow.id)
            .join(t.AnnotationJobRow, t.AnnotationJobRow.task_group_id == t.TaskGroupRow.id)
            .join(held, held.job_id == t.AnnotationJobRow.id)
            .join(
                t.DatasetMemberRow,
                and_(
                    t.DatasetMemberRow.asset_id == held.asset_id,
                    t.DatasetMemberRow.dataset_id == dataset_id,
                ),
            )
            .join(t.DatasetRow, t.DatasetRow.id == dataset_id)
            .where(t.BatchRow.project_id == t.DatasetRow.project_id)
            .where(t.BatchRow.state != BatchState.COMPLETED.value)
            .where(held.touched_at.is_not(None), *narrowing)
        ).all()
        return [OpenBatchWork(batch_id=batch_id, asset_id=asset_id) for batch_id, asset_id in rows]

    def add_batch_assets(self, batch_id: UUID, asset_ids: Sequence[UUID]) -> list[UUID]:
        """One ``INSERT ... SELECT`` per asset — see the port's docstring for why.

        **The position comes from a subquery inside the insert, never from a
        read before it**, and that is the whole of what makes two concurrent
        appends safe. ``COALESCE(MAX(position), -1) + 1`` is evaluated while the
        statement holds the write lock, so the second appender sees the first
        one's row; reading the maximum first and inserting second has a window
        between the two, and two callers in it land on the same number.

        ``ON CONFLICT DO NOTHING`` on the composite key is what makes a repeated
        add a no-op rather than a constraint violation, and ``rowcount`` is what
        says which of the two happened — no read is needed to find out.

        One statement per asset rather than one for the list: each needs its own
        maximum, since the ones before it have already moved it.
        """
        stored = self._session.get(t.BatchRow, batch_id)
        if stored is None:
            raise EntityNotFound(f"no batch {batch_id}")

        added: list[UUID] = []
        for asset_id in asset_ids:
            next_position = (
                select(func.coalesce(func.max(t.BatchAssetRow.position), -1) + 1)
                .where(t.BatchAssetRow.batch_id == batch_id)
                .scalar_subquery()
            )
            statement = sqlite_insert(t.BatchAssetRow).from_select(
                ["batch_id", "asset_id", "position"],
                select(
                    literal(batch_id, type_=t.BatchAssetRow.batch_id.type),
                    literal(asset_id, type_=t.BatchAssetRow.asset_id.type),
                    next_position,
                ),
            )
            result = cast(
                "CursorResult[Any]",
                self._session.execute(
                    statement.on_conflict_do_nothing(index_elements=["batch_id", "asset_id"])
                ),
            )
            if result.rowcount == 1:
                added.append(asset_id)
        return added

    def remove_batch_assets(self, batch_id: UUID, asset_ids: Sequence[UUID]) -> list[UUID]:
        """One ``DELETE`` over the ids given, and a read to say which ones matched.

        ``rowcount`` alone would answer *how many* went, and the caller needs
        *which* — a bulk remove reports what it removed. So membership is read
        first, inside this transaction, and intersected: a row another writer
        takes between that read and the delete simply is not in the answer,
        which is the same thing the delete would have said about it.
        """
        stored = self._session.get(t.BatchRow, batch_id)
        if stored is None:
            raise EntityNotFound(f"no batch {batch_id}")

        wanted = list(dict.fromkeys(asset_ids))
        if not wanted:
            return []
        held = set(
            self._session.scalars(
                select(t.BatchAssetRow.asset_id)
                .where(t.BatchAssetRow.batch_id == batch_id)
                .where(t.BatchAssetRow.asset_id.in_(wanted))
            ).all()
        )
        if not held:
            return []
        self._session.execute(
            delete(t.BatchAssetRow)
            .where(t.BatchAssetRow.batch_id == batch_id)
            .where(t.BatchAssetRow.asset_id.in_(held))
        )
        return [asset_id for asset_id in wanted if asset_id in held]

    def batch_assets_once_in_dataset(self, batch_id: UUID) -> list[UUID]:
        logged = func.json_each(t.DatasetChangeRow.subject_ids).table_valued("value")
        project = select(t.BatchRow.project_id).where(t.BatchRow.id == batch_id).scalar_subquery()
        named = (
            select(func.replace(logged.c.value, "-", ""))
            .select_from(t.DatasetChangeRow)
            .join(t.DatasetRow, t.DatasetRow.id == t.DatasetChangeRow.dataset_id)
            .join(logged, true())
            .where(t.DatasetRow.project_id == project)
        )
        return list(
            self._session.scalars(
                select(t.AssetRow.id)
                .where(t.AssetRow.id.in_(_only_in_batch(batch_id)))
                .where(t.AssetRow.id.in_(named))
            )
        )

    def batch_deletion(self, batch_id: UUID, *, released: Collection[UUID]) -> BatchDeletion:
        going = _only_in_batch(batch_id, released)
        held = select(func.count()).where(t.BatchAssetRow.batch_id == batch_id)
        labels = select(func.count()).where(t.AnnotationRow.asset_id.in_(going))
        members, deleted, annotations = self._session.execute(
            select(
                held.scalar_subquery(),
                select(func.count()).select_from(going.subquery()).scalar_subquery(),
                labels.scalar_subquery(),
            )
        ).one()
        return BatchDeletion(
            assets_deleted=deleted,
            assets_kept=members - deleted,
            annotations_deleted=annotations,
        )

    def delete_batch(self, batch_id: UUID, *, released: Collection[UUID]) -> BatchDeletion:
        deletion = self.batch_deletion(batch_id, released=released)
        going = _only_in_batch(batch_id, released)
        seen, left = t.TrackObservationRow, aliased(t.TrackObservationRow)
        losing = (
            select(seen.id)
            .join(t.FrameOccurrenceRow, t.FrameOccurrenceRow.id == seen.occurrence_id)
            .join(t.AnnotationRow, t.AnnotationRow.id == seen.annotation_id)
            .where(
                or_(t.FrameOccurrenceRow.asset_id.in_(going), t.AnnotationRow.asset_id.in_(going))
            )
        )
        # Tracks before assets: once the cascade has run, a track it emptied and one
        # that was already empty look the same.
        for statement in (
            delete(t.TrackRow)
            .where(t.TrackRow.id.in_(select(seen.track_id).where(seen.id.in_(losing))))
            .where(~exists().where(left.track_id == t.TrackRow.id, left.id.not_in(losing))),
            delete(t.AssetRow).where(t.AssetRow.id.in_(going)),
            _keep_emptied(batch_id),
            delete(t.BatchRow).where(t.BatchRow.id == batch_id),
        ):
            self._session.execute(statement.execution_options(synchronize_session=False))
        return deletion

    def recount_video_import_frames(self, import_id: UUID, *, at: datetime) -> int:
        """``COUNT(*)`` as a subquery inside the ``UPDATE`` — see the port for why.

        ``synchronize_session=False`` because the criteria carry a subquery the
        evaluator cannot run, and because nothing in this transaction reads the
        session back through the identity map: the value is read below as a bare
        column, which is real SQL rather than a cached attribute.
        """
        counted = (
            select(func.count())
            .select_from(t.VideoImportFrameRow)
            .where(t.VideoImportFrameRow.import_id == import_id)
            .scalar_subquery()
        )
        result = cast(
            "CursorResult[Any]",
            self._session.execute(
                update(t.VideoImportRow)
                .where(t.VideoImportRow.id == import_id)
                .values(received_frame_count=counted, updated_at=at.isoformat())
                .execution_options(synchronize_session=False)
            ),
        )
        if result.rowcount == 0:
            raise EntityNotFound(f"no video import {import_id}")
        return int(
            self._session.scalars(
                select(t.VideoImportRow.received_frame_count).where(
                    t.VideoImportRow.id == import_id
                )
            ).one()
        )

    def batches_holding(self, asset_id: UUID) -> list[UUID]:
        """A non-repository read on the port — see its docstring for why.

        Ordered by ``position`` within a batch and then by nothing else, which
        for this question means *the order the memberships were written*: an
        asset put in one batch and later in a correction of it comes back in that
        order. SQLite has no stable tie-break to offer beyond the rowid it is
        already scanning, so the ordering is stated as "oldest membership first"
        rather than promised to be anything finer.
        """
        return list(
            self._session.scalars(
                select(t.BatchAssetRow.batch_id)
                .where(t.BatchAssetRow.asset_id == asset_id)
                .order_by(t.BatchAssetRow.position)
            ).all()
        )

    def batch_attempts(self, batch_id: UUID) -> list[BatchAttemptRecord]:
        job, video, read = t.IngestJobRow, t.VideoImportRow, t.IngestInputRow
        found: list[BatchAttemptRecord] = []
        for row, kind, finished, owned, read_any in (
            (
                job,
                IngestAttemptKind.INGEST_JOB,
                IngestState.COMPLETED,
                read.ingest_job_id,
                job.processed > func.json_array_length(job.failures),
            ),
            (
                video,
                IngestAttemptKind.VIDEO_IMPORT,
                VideoImportState.COMMITTED,
                read.video_import_id,
                video.received_frame_count > 0,
            ),
        ):
            found += [
                BatchAttemptRecord(
                    id=attempt_id,
                    source_id=source_id,
                    kind=kind,
                    state=finished,
                    unrecorded=unrecorded,
                )
                for attempt_id, source_id, unrecorded in self._session.execute(
                    select(row.id, row.source_id, and_(~exists().where(owned == row.id), read_any))
                    .join(t.SourceRow, t.SourceRow.id == row.source_id)
                    .where(row.batch_id == batch_id, row.state == finished)
                    .order_by(text("source.rowid"), text(f"{row.__tablename__}.rowid"))
                )
            ]
        return found

    def batch_surroundings(self, batch_id: UUID) -> BatchSurroundings:
        held, other = t.BatchAssetRow, aliased(t.BatchAssetRow)
        project = select(t.BatchRow.project_id).where(t.BatchRow.id == batch_id).scalar_subquery()
        elsewhere = exists().where(other.asset_id == held.asset_id, other.batch_id != batch_id)

        def of_project(row: Any) -> Any:
            counted = select(func.count()).select_from(row).where(row.project_id == project)
            return counted.scalar_subquery()

        assets, batches, sources, shared = self._session.execute(
            select(
                of_project(t.AssetRow),
                of_project(t.BatchRow),
                of_project(t.SourceRow),
                select(func.count())
                .select_from(held)
                .where(held.batch_id == batch_id, elsewhere)
                .scalar_subquery(),
            )
        ).one()
        return BatchSurroundings(
            assets=assets, batches=batches, sources=sources, also_in_other_batches=shared
        )

    def occurrences_of(self, asset_id: UUID) -> list[FrameOccurrence]:
        """Ordered in the statement, through the source's ``rowid``.

        ``rowid`` is the order ``sources.list`` answers in, so this is source
        registration order without reading a project's every source to rank a few.
        """
        rows = self._session.scalars(
            select(t.FrameOccurrenceRow)
            .join(t.SourceRow, t.SourceRow.id == t.FrameOccurrenceRow.source_id)
            .where(t.FrameOccurrenceRow.asset_id == asset_id)
            .order_by(text("source.rowid"), t.FrameOccurrenceRow.position)
        ).all()
        return [m.FRAME_OCCURRENCES.to_domain(self._session, row) for row in rows]

    def occurrences_showing(self, asset_ids: Sequence[UUID]) -> list[FrameOccurrence]:
        return list(SqlRepository(self._session, m.FRAME_OCCURRENCES)._bulk("asset_id", asset_ids))

    def source_overlap_tally(self, source_id: UUID) -> SourceOverlapTally:
        """Four aggregates and one grouped read, all keyed on the source's own assets."""
        fo, other = t.FrameOccurrenceRow, aliased(t.FrameOccurrenceRow)
        mine = select(fo.asset_id).where(fo.source_id == source_id).distinct().scalar_subquery()
        occurrences = self._session.scalar(
            select(func.count()).select_from(fo).where(fo.source_id == source_id)
        )
        distinct_assets = self._session.scalar(
            select(func.count(func.distinct(fo.asset_id))).where(fo.source_id == source_id)
        )
        already = self._session.scalar(
            select(func.count(func.distinct(t.AssetRow.id)))
            .join(fo, fo.asset_id == t.AssetRow.id)
            .where(fo.source_id == source_id, t.AssetRow.source_id != source_id)
        )
        rows = self._session.execute(
            select(other.source_id, func.count(func.distinct(other.asset_id)).label("shared"))
            .join(t.SourceRow, t.SourceRow.id == other.source_id)
            .where(
                other.asset_id.in_(mine),
                other.source_id != source_id,
                t.SourceRow.project_id
                == select(t.SourceRow.project_id)
                .where(t.SourceRow.id == source_id)
                .scalar_subquery(),
            )
            .group_by(other.source_id)
            .order_by(text("shared DESC"), text("source.rowid"))
        ).all()
        shared = self._session.scalar(
            select(func.count(func.distinct(other.asset_id))).where(
                other.asset_id.in_(mine),
                other.source_id != source_id,
            )
        )
        return SourceOverlapTally(
            occurrences=occurrences or 0,
            distinct_assets=distinct_assets or 0,
            already_in_project=already or 0,
            shared_assets=shared or 0,
            others=tuple((row[0], row[1]) for row in rows),
        )

    def observation_of(self, annotation_id: UUID) -> TrackObservation | None:
        row = self._session.scalars(
            select(t.TrackObservationRow).where(
                t.TrackObservationRow.annotation_id == annotation_id
            )
        ).one_or_none()
        return None if row is None else m.TRACK_OBSERVATIONS.to_domain(self._session, row)

    def add_schema_version_unless_annotated(
        self, schema: AnnotationSchema, guards: frozenset[OrphanGuard]
    ) -> AnnotationSchema | None:
        """One guarded ``INSERT`` — see the port's docstring for why it exists.

        ``INSERT ... SELECT ... WHERE NOT EXISTS``, so the orphan predicate is
        part of the statement that writes rather than a read taken before it.
        ``rowcount`` is the answer, exactly as it is for ``set_asset_progress``:
        one means the version is stored, zero means a label named one of the
        classes this version drops and nothing was written.

        The columns come off the mapper's own row object rather than a list
        spelled out here, which is what keeps this from silently dropping a
        column somebody adds to ``AnnotationSchemaRow`` later — ``from_select``
        would take the shorter list without complaint. Each value is wrapped in
        ``literal`` carrying its column's type, because a bare Python ``list``
        bound into a ``SELECT`` list has no type for the JSON column to use.

        The entity is handed straight back on success rather than re-read, which
        is what ``Repository.add`` does and for the same reason: the caller built
        it, the insert stored it, and a read would only turn a fact into a lookup
        that can answer ``None``.
        """
        row = m.SCHEMAS.to_row(schema)
        columns = [attr.key for attr in inspect(t.AnnotationSchemaRow).mapper.column_attrs]
        values = [
            literal(getattr(row, name), type_=t.AnnotationSchemaRow.__table__.c[name].type)
            for name in columns
        ]
        selected = select(*values)
        if guards:
            selected = selected.where(~_project_uses(schema.project_id, guards))

        result = cast(
            "CursorResult[Any]",
            self._session.execute(insert(t.AnnotationSchemaRow).from_select(columns, selected)),
        )
        if result.rowcount != 1:
            return None
        return schema

    def repin_batch_unless_annotated(
        self, batch_id: UUID, schema_version: int, guards: frozenset[OrphanGuard]
    ) -> bool:
        """One guarded ``UPDATE`` — see the port's docstring for why it exists.

        ``set_asset_progress``' shape with a predicate in place of an expected
        value: the guard is a ``WHERE`` term, so SQLite tests it while holding
        the write lock and there is no window between the test and the write.

        The existence read is separate and comes first, because a batch that is
        not there and a guard that fired both write zero rows, and a caller has
        to be able to tell them apart.
        """
        if self._session.get(t.BatchRow, batch_id) is None:
            raise EntityNotFound(f"no batch {batch_id}")

        statement = update(t.BatchRow).where(t.BatchRow.id == batch_id)
        if guards:
            statement = statement.where(~_batch_uses(batch_id, guards))

        result = cast(
            "CursorResult[Any]",
            self._session.execute(statement.values(schema_version=schema_version)),
        )
        return result.rowcount == 1

    def annotation_totals(self, project_id: UUID) -> AnnotationTotals:
        """The port's other non-repository read — see its docstring for why.

        **One scan for both numbers**, which is the whole reason they are one
        method: the join is the expensive part and the two aggregates ride it
        together.

        ``select_from`` is stated rather than inferred. With only aggregate
        functions in the select list there is no table for SQLAlchemy to derive
        a FROM clause from, and the ``join`` alone would leave it guessing.

        ``one()`` rather than ``scalar_one_or_none``: an aggregate over an empty
        match is a row of zeros, never the absence of a row. A project with no
        assets and an unknown project are therefore indistinguishable here, which
        is what the port promises.
        """
        annotations, annotated_assets = self._session.execute(
            select(func.count(), func.count(func.distinct(t.AnnotationRow.asset_id)))
            .select_from(t.AnnotationRow)
            .join(t.AssetRow, t.AnnotationRow.asset_id == t.AssetRow.id)
            .where(t.AssetRow.project_id == project_id)
        ).one()
        return AnnotationTotals(annotations=annotations, annotated_assets=annotated_assets)

    def bulk_confirmed(self, batch_id: UUID) -> frozenset[UUID]:
        carried = t.AnnotationJobAssetRow
        return frozenset(
            self._session.scalars(
                select(carried.asset_id)
                .join(t.AnnotationJobRow, t.AnnotationJobRow.id == carried.job_id)
                .join(t.TaskGroupRow, t.TaskGroupRow.id == t.AnnotationJobRow.task_group_id)
                .where(t.TaskGroupRow.batch_id == batch_id)
                .where(carried.bulk_confirmed == 1)
            ).all()
        )

    def annotation_summary(self, batch_id: UUID) -> Mapping[UUID, AnnotationSummary]:
        model_score = case(
            (t.AnnotationRow.provenance == "model", t.AnnotationRow.confidence),
            else_=None,
        )
        unscored = case(
            (
                and_(
                    t.AnnotationRow.provenance == "model",
                    t.AnnotationRow.confidence.is_(None),
                ),
                1,
            ),
            else_=None,
        )
        rows = self._session.execute(
            select(
                t.AnnotationRow.asset_id,
                t.AnnotationRow.label_class,
                t.AnnotationRow.provenance,
                func.count(),
                func.min(model_score),
                func.count(unscored),
            )
            .select_from(t.AnnotationRow)
            .join(t.BatchAssetRow, t.BatchAssetRow.asset_id == t.AnnotationRow.asset_id)
            .where(t.BatchAssetRow.batch_id == batch_id)
            .group_by(
                t.AnnotationRow.asset_id, t.AnnotationRow.label_class, t.AnnotationRow.provenance
            )
        ).all()
        count: dict[UUID, int] = {}
        model_count: dict[UUID, int] = {}
        unscored_count: dict[UUID, int] = {}
        lowest: dict[UUID, float | None] = {}
        classes: dict[UUID, set[str]] = {}
        model_classes: dict[UUID, set[str]] = {}
        for asset_id, label_class, provenance, n, low, blank in rows:
            count[asset_id] = count.get(asset_id, 0) + n
            classes.setdefault(asset_id, set()).add(label_class)
            held = lowest.get(asset_id)
            lowest[asset_id] = held if low is None else low if held is None else min(held, low)
            if provenance == "model":
                model_count[asset_id] = model_count.get(asset_id, 0) + n
                unscored_count[asset_id] = unscored_count.get(asset_id, 0) + blank
                model_classes.setdefault(asset_id, set()).add(label_class)
        return {
            asset_id: AnnotationSummary(
                count=total,
                min_model_confidence=lowest[asset_id],
                model_count=model_count.get(asset_id, 0),
                unscored_model_count=unscored_count.get(asset_id, 0),
                classes=tuple(sorted(classes[asset_id])),
                model_classes=tuple(sorted(model_classes.get(asset_id, ()))),
            )
            for asset_id, total in count.items()
        }

    def observed_labels(
        self, asset_ids: Sequence[UUID]
    ) -> Mapping[UUID, tuple[ObservedLabel, ...]]:
        rows = [
            row
            for at in range(0, len(asset_ids), _IN_CLAUSE_LIMIT)
            for row in self._session.execute(
                select(
                    t.AnnotationRow.asset_id,
                    t.TrackObservationRow.annotation_id,
                    t.TrackRow.id,
                    t.TrackRow.label_class,
                )
                .select_from(t.TrackObservationRow)
                .join(t.TrackRow, t.TrackRow.id == t.TrackObservationRow.track_id)
                .join(t.AnnotationRow, t.AnnotationRow.id == t.TrackObservationRow.annotation_id)
                .where(t.AnnotationRow.asset_id.in_(asset_ids[at : at + _IN_CLAUSE_LIMIT]))
                .order_by(t.TrackObservationRow.annotation_id)
            ).all()
        ]
        found: dict[UUID, list[ObservedLabel]] = {}
        for asset_id, annotation_id, track_id, label_class in rows:
            found.setdefault(asset_id, []).append(
                ObservedLabel(
                    annotation_id=annotation_id, track_id=track_id, label_class=label_class
                )
            )
        return {asset_id: tuple(labels) for asset_id, labels in found.items()}

    def batch_modalities(self, project_id: UUID) -> Mapping[UUID, tuple[Modality, ...]]:
        rows = self._session.execute(
            select(t.BatchAssetRow.batch_id, t.AssetRow.modality)
            .distinct()
            .join(t.AssetRow, t.BatchAssetRow.asset_id == t.AssetRow.id)
            .where(t.AssetRow.project_id == project_id)
        ).all()
        found: dict[UUID, set[Modality]] = {}
        for batch_id, modality in rows:
            found.setdefault(batch_id, set()).add(cast(Modality, modality))
        return {batch_id: tuple(sorted(kinds)) for batch_id, kinds in found.items()}


class SqliteMetadataStore:
    """One SQLite file, in WAL mode, with a bounded wait for contention.

    ``busy_timeout_ms`` is keyword-only with a default so that the class itself
    still satisfies ``MetadataStoreFactory`` — a plain ``Callable[[Path],
    MetadataStore]`` — and can go on being passed to ``WorkspaceService.init``
    and ``open`` as a bare class reference. A caller who wants a different wait
    supplies ``partial(SqliteMetadataStore, busy_timeout_ms=...)`` as the
    factory rather than growing the port's signature for a tuning knob.
    """

    def __init__(self, db_path: Path, *, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS) -> None:
        #: Built through ``URL.create`` rather than an f-string: a path containing
        #: ``#`` or ``?`` parses as a URL fragment or query and the engine would
        #: silently target a *different* file (a truncated sibling of this one).
        url = URL.create("sqlite", database=str(db_path))
        #: Before the mkdir and before ``create_engine``, which imports the driver.
        require_dialect(url)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        self._busy_timeout_ms = busy_timeout_ms
        self._engine: Engine = create_engine(url)
        #: Registered on this engine, never on the ``Engine`` class: a global
        #: listener would reach engines this store knows nothing about.
        event.listen(self._engine, "connect", _connection_posture(busy_timeout_ms))
        self._chain = packaged_chain()
        self._classified: Evidence | None = None
        self._presence: sqlite3.Connection | None = None
        self._marking = threading.Lock()

    @property
    def engine(self) -> Engine:
        return self._engine

    @property
    def format_version(self) -> int:
        """The stamped schema generation, or ``UNINITIALIZED`` before creation."""
        with _readable(self._db_path), self._engine.connect() as connection:
            stored = _stored_format_version(connection)
        return UNINITIALIZED if stored is None else stored

    def initialize(self, *, creating: bool = False) -> None:
        """Create or upgrade the storage schema. Idempotent.

        The file is classified from one read-only snapshot first, and a file this build
        cannot account for is refused before anything is written; see the decision
        record "A workspace database has one revision and one format".

        A file at the head is compared, still read-only, with the head's tables before
        the journal mode is set, which is the only write such an open makes: switching
        to WAL rewrites the header, and it has to happen outside any transaction.

        Every other file is written in one transaction: ``BEGIN IMMEDIATE`` in exclusive
        locking mode, so no other connection can hold the file meanwhile; the markers
        read again; the pending legacy steps, the bridge and the revisions, or on a
        table-less file every revision from the baseline; the schema compared with the
        head's inside the transaction; ``COMMIT``.

        ``creating`` refuses every file but a table-less one, for a caller about to add
        the rows that make it a workspace. A file that did not exist when such a call
        began is removed if the call fails, but only while it is still table-less or
        holds the schema this call committed, and only under its exclusive lock: another
        creator may have taken it over once this call rolled back.

        Raises:
            WorkspaceAlreadyExists: a table-less file gained tables before the write lock,
                or ``creating`` and the file is not table-less.
            WorkspaceBusy: another connection holds the file open, or its markers are
                not the ones :meth:`check_upgrade` classified and rehearsed.
            WorkspaceCorrupt, WorkspaceFormatTooNew, WorkspaceSchemaMismatch: the file's
                classification, a legacy step or the schema comparison refuses it.
        """
        expected, self._classified = self._classified, None
        if creating:
            self._create()
            return
        # The workspace row is the caller's: ``init`` writes it after this returns, and
        # ``open`` has :meth:`check_upgrade` require it before anything is written.
        evidence, found = self._classify(workspace_row=False)
        if expected is not None and _markers(evidence) != _markers(expected):
            raise self._changed()
        if found.state is WorkspaceState.EMPTY:
            self._set_wal()
            self._write(evidence, creating=True)
        elif found.refusal is not None:
            raise found.refusal
        elif found.at_head:
            with _readable(self._db_path), self._engine.connect() as connection:
                _refuse_a_gap(connection, self._db_path, self._chain.head_format)
            self._set_wal()
        else:
            self._set_wal()
            self._write(evidence, creating=False)
        self._hold_presence()

    def _create(self) -> None:
        made = not self._db_path.exists()
        committed = False
        try:
            evidence, found = self._classify(workspace_row=False)
            if found.state is not WorkspaceState.EMPTY:
                raise self._taken()
            self._set_wal()
            self._write(evidence, creating=True)
            committed = True
            self._hold_presence()
        except BaseException:
            if made:
                self._remove_own(committed=committed)
            raise

    def _remove_own(self, *, committed: bool) -> None:
        """Remove the file this store made, unless another creator's schema is in it.

        Best-effort and without waiting: a file someone else holds is theirs to keep.
        """
        self.close()
        try:
            connection = sqlite3.connect(
                f"{self._db_path.as_uri()}?mode=rw", uri=True, timeout=0, isolation_level=None
            )
        except sqlite3.Error:
            return
        try:
            connection.execute("PRAGMA locking_mode = EXCLUSIVE")
            connection.execute("BEGIN IMMEDIATE")
            (tables,) = connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
            if tables and not committed:
                return
            # Unlinked while the lock is still held, so no creator can start on it between.
            for name in (self._db_path.name, *(f"{self._db_path.name}{s}" for s in _SIDECARS)):
                self._db_path.with_name(name).unlink(missing_ok=True)
        except (sqlite3.Error, OSError):
            return
        finally:
            connection.close()

    def check_upgrade(self, *, workspace_row: bool = False) -> bool:
        """Refuse what :meth:`initialize` would refuse, writing nothing; say if it upgrades.

        The file is classified, with rule c2 when ``workspace_row`` says the caller
        needs the one ``workspace`` row, and at the head compared with the head's tables.
        That row is then read, on the rehearsal's copy when there is one.
        A file behind the head is copied, under a read lock and this store's busy timeout,
        into a temporary directory outside the workspace, and the copy is upgraded and
        thrown away. A table-less file returns ``False``: creating is not upgrading.

        Raises:
            WorkspaceCorrupt: the ``workspace`` row holds a value that cannot be read.
            WorkspaceDiskFull: the temporary directory lacks room for the rehearsal.
            WorkspaceNotWritable: the temporary directory cannot be written.
        """
        evidence, found = self._classify(workspace_row=workspace_row)
        if found.state is WorkspaceState.EMPTY:
            return False
        if found.refusal is not None:
            raise found.refusal
        if found.at_head:
            with _readable(self._db_path), self._engine.connect() as connection:
                _refuse_a_gap(connection, self._db_path, self._chain.head_format)
            if workspace_row:
                self._require_readable_row()
            self._classified = evidence
            return False
        with storage_faults(_REHEARSAL, "temporary directory", outside=True):
            scratch = Path(tempfile.mkdtemp(prefix="visionset-upgrade-check-"))
        elsewhere = f"the temporary directory {scratch.parent}"
        try:
            rehearsal_path = scratch / self._db_path.name
            self._require_room(scratch, elsewhere)
            self._copy_to(rehearsal_path)
            rehearsal = SqliteMetadataStore(rehearsal_path, busy_timeout_ms=self._busy_timeout_ms)
            try:
                rehearsal.initialize()
                if workspace_row:
                    rehearsal._require_readable_row()
            except (WorkspaceDiskFull, WorkspaceNotWritable) as exc:
                raise disk_full(_REHEARSAL, disk=elsewhere) from exc
            except VisionSetError as exc:
                raise type(exc)(str(exc).replace(str(rehearsal_path), str(self._db_path))) from exc
            finally:
                rehearsal.close()
        finally:
            shutil.rmtree(scratch, ignore_errors=True)
        self._classified = evidence
        return True

    def recover(self, named: Path) -> DatabaseRecovery:
        """:meth:`DatabaseArchive.recover`, over this store's file, which is a private copy.

        Raises:
            WorkspaceBusy, WorkspaceDiskFull, WorkspaceNotWritable: the copy could not be
                worked on, which says nothing about the workspace.
        """

        def about_the_source(exc: VisionSetError) -> VisionSetError:
            return type(exc)(str(exc).replace(str(self._db_path), str(named)))

        try:
            _, found = self._classify(workspace_row=True)
        except WorkspaceCorrupt as exc:
            return DatabaseRecovery(WorkspaceOutcome.REFUSED, None, about_the_source(exc))
        if found.refusal is not None:
            refusal = about_the_source(found.refusal)
        else:
            try:
                recovery = self._bring_to_head(found)
            except (WorkspaceBusy, WorkspaceDiskFull, WorkspaceNotWritable):
                raise
            except VisionSetError as exc:
                refusal = about_the_source(exc)
            except UNUSABLE as exc:
                refusal = about_the_source(self._unusable(exc))
            else:
                if recovery.refusal is None:
                    return recovery
                return replace(
                    recovery,
                    refusal=about_the_source(recovery.refusal),
                    blockers=tuple(
                        one.replace(str(self._db_path), str(named)) for one in recovery.blockers
                    ),
                )
        return DatabaseRecovery(WorkspaceOutcome.REFUSED, found.format_version, refusal)

    def _unusable(self, exc: Exception) -> VisionSetError:
        if isinstance(exc, VisionSetError):
            return exc
        said = str(getattr(exc, "orig", None) or exc)
        return WorkspaceCorrupt(
            f"{self._db_path} holds something this build cannot work with "
            f"({type(exc).__name__}: {said or 'a column or table is not there'})"
        )

    def _bring_to_head(self, found: Classification) -> DatabaseRecovery:
        stamp = found.format_version
        try:
            self.initialize()
        except WorkspaceSchemaMismatch as exc:
            refusal = exc
        else:
            self._require_readable_row()
            outcome = WorkspaceOutcome.CURRENT if found.at_head else WorkspaceOutcome.UPGRADABLE
            return DatabaseRecovery(outcome, stamp)
        if found.state is not WorkspaceState.LEGACY:
            return DatabaseRecovery(
                WorkspaceOutcome.REFUSED, stamp, refusal, differences=self._gaps_at_head()
            )
        recovery = Recovery()
        try:
            recovery = self._recover_schema()
            failure = recovery.failure
            if not recovery.blockers and failure is None:
                self._require_readable_row()
        except (WorkspaceBusy, WorkspaceDiskFull, WorkspaceNotWritable):
            raise
        except (VisionSetError, *UNUSABLE) as exc:
            if not is_content_failure(exc):
                raise
            failure = exc
        blockers = recovery.blockers
        if failure is not None:
            said = str(self._unusable(failure))
            if blockers or said != str(refusal):
                blockers += (said,)
        refused = failure is not None or bool(blockers)
        return DatabaseRecovery(
            WorkspaceOutcome.REFUSED if refused else WorkspaceOutcome.RECOVERABLE,
            stamp,
            refusal,
            recovery.differences,
            () if refused else recovery.repairs,
            blockers,
        )

    def _recover_schema(self) -> Recovery:
        with _readable(self._db_path), self._engine.connect() as connection:
            try:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                recovery = recover_workspace(connection, self._chain)
                if not recovery.blockers and recovery.failure is None:
                    _refuse_a_gap(connection, self._db_path, self._chain.head_format)
                    connection.commit()
                return recovery
            finally:
                connection.rollback()
                connection.invalidate()

    def _require_readable_row(self) -> None:
        """Read the workspace's own row, as an open does once the schema is right."""
        try:
            with _readable(self._db_path), self.unit_of_work() as uow:
                uow.workspaces.list()
        except UNUSABLE as exc:
            raise self._unusable(exc) from exc

    def _gaps_at_head(self) -> tuple[str, ...]:
        with _readable(self._db_path), self._engine.connect() as connection:
            try:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                upgrade_workspace(connection, self._chain)
                return tuple(_gaps(connection))
            finally:
                connection.rollback()
                connection.invalidate()

    @contextmanager
    def writer_exclusion(self) -> Iterator[None]:
        """Hold the workspace against every other opener until the upgrade has committed.

        The directory holding the database is locked exclusively, so a second
        VisionSet that would upgrade, or reserves a directory inside it, is refused.
        Then the file itself is asked whether any other connection has it open: every
        connection to a WAL database keeps a shared lock on it while it is open, idle or
        not, whichever build opened it, so an exclusive lock taken within the busy
        timeout says none does. The markers :meth:`check_upgrade` classified are read
        again last.

        Raises:
            WorkspaceBusy: another VisionSet holds the directory, another connection has
                the database open, or the markers changed since they were classified.
            WorkspaceNotWritable: the directory cannot be opened to lock it.
        """
        where = self._db_path.parent
        try:
            with storage_faults("locking the workspace for an upgrade", "directory"):
                held = hold_alone(where)
        except DirectoryInUse as exc:
            raise WorkspaceBusy(
                f"{where} is in use by another VisionSet, so it was not upgraded. Nothing "
                f"was changed; close the other one and open it again"
            ) from exc
        try:
            self._engine.dispose()
            self._require_sole_opener()
            if self._classified is not None and _markers(self._evidence()) != _markers(
                self._classified
            ):
                self._classified = None
                raise self._changed()
            yield
        finally:
            held.release()

    def _classify(self, *, workspace_row: bool) -> tuple[Evidence, Classification]:
        evidence = self._evidence()
        found = decide(evidence, self._chain.formats, self._db_path, workspace_row=workspace_row)
        return evidence, found

    def _evidence(self) -> Evidence:
        """One snapshot, on a read-write connection that ``query_only`` keeps from writing.

        Never ``mode=ro``, which leaves the WAL sidecars behind, nor ``immutable``,
        which skips what the write-ahead log holds.
        """
        with _readable(self._db_path), self._engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA query_only = ON")
            try:
                connection.exec_driver_sql("BEGIN")
                return read_evidence(connection)
            finally:
                connection.rollback()
                connection.exec_driver_sql("PRAGMA query_only = OFF")

    def _require_sole_opener(self) -> None:
        with _readable(self._db_path), self._engine.connect() as connection:
            try:
                connection.exec_driver_sql("PRAGMA locking_mode = EXCLUSIVE")
                connection.exec_driver_sql("BEGIN")
                connection.exec_driver_sql("SELECT count(*) FROM sqlite_master").all()
                connection.rollback()
            except OperationalError as exc:
                if _is_busy(exc):
                    raise self._held_elsewhere() from exc
                raise
            finally:
                # Exclusive locking mode keeps the lock past the transaction; only
                # closing the connection lets it go.
                connection.invalidate()

    def _set_wal(self) -> None:
        with _readable(self._db_path), self._engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode = WAL")

    def _write(self, classified: Evidence, *, creating: bool) -> None:
        # The engine's idle connections would hold the shared lock exclusive mode needs.
        self._engine.dispose()
        with _readable(self._db_path), self._engine.connect() as connection:
            try:
                try:
                    connection.exec_driver_sql("PRAGMA locking_mode = EXCLUSIVE")
                    # pysqlite opens a transaction only before DML, so DDL would run in
                    # autocommit and a failed upgrade could not roll its schema back.
                    connection.exec_driver_sql("BEGIN IMMEDIATE")
                    again = read_evidence(connection)
                except OperationalError as exc:
                    if _is_busy(exc):
                        raise self._held_elsewhere() from exc
                    raise
                if creating:
                    if again.tables:
                        raise self._taken()
                    upgrade(connection, self._chain)
                elif _markers(again) != _markers(classified):
                    now = decide(again, self._chain.formats, self._db_path, workspace_row=False)
                    if not (now.refusal is None and now.at_head):
                        raise self._changed()
                else:
                    upgrade_workspace(connection, self._chain, workspace_row=False)
                _refuse_a_gap(connection, self._db_path, self._chain.head_format)
                connection.commit()
            except BaseException:
                connection.rollback()
                raise
            finally:
                connection.invalidate()

    def _hold_presence(self) -> None:
        """Keep one idle connection open, whose shared lock tells an upgrader this file is open.

        Read-write so that, closed last, it checkpoints and removes the WAL sidecars;
        ``query_only`` keeps it from writing anything else.
        """
        if self._presence is not None:
            return
        presence = sqlite3.connect(
            self._db_path, timeout=self._busy_timeout_ms / 1000, check_same_thread=False
        )
        try:
            with _readable(self._db_path):
                try:
                    presence.execute("PRAGMA query_only = ON")
                    presence.execute("SELECT count(*) FROM sqlite_master").fetchone()
                except sqlite3.Error as exc:
                    raise OperationalError("holding the workspace open", None, exc) from exc
        except BaseException:
            presence.close()
            raise
        self._presence = presence

    def _held_elsewhere(self) -> WorkspaceBusy:
        return WorkspaceBusy(
            f"{self._db_path} is open in another process or handle, and a workspace is only "
            f"upgraded while nothing else has it open, so it was not upgraded. Nothing was "
            f"changed; close the other one and open it again"
        )

    def _taken(self) -> WorkspaceAlreadyExists:
        return WorkspaceAlreadyExists(
            f"{self._db_path} was given a schema by someone else while this one was being "
            f"created; it is theirs, and nothing was removed"
        )

    def _changed(self) -> WorkspaceBusy:
        return WorkspaceBusy(
            f"{self._db_path} changed while it was being opened, so what would be upgraded "
            f"is not what was checked. Nothing was changed; open it again"
        )

    def _require_room(self, scratch: Path, elsewhere: str) -> None:
        size = sum(
            path.stat().st_size
            for path in (self._db_path, self._db_path.with_name(f"{self._db_path.name}-wal"))
            if path.exists()
        )
        if shutil.disk_usage(scratch).free < _REHEARSAL_HEADROOM * size:
            raise disk_full(_REHEARSAL, disk=elsewhere)

    def _copy_to(self, target: Path) -> None:
        """Copy the database, write-ahead log included, holding a shared lock throughout.

        ``Connection.backup`` retries a busy source forever, so the lock is taken
        first through the engine, where the busy timeout and ``_readable`` apply.
        """
        destination = sqlite3.connect(target)
        try:
            with _readable(self._db_path), self._engine.connect() as connection:
                connection.exec_driver_sql("BEGIN")
                connection.exec_driver_sql("SELECT count(*) FROM sqlite_master").all()
                source = cast(sqlite3.Connection, connection.connection.dbapi_connection)
                try:
                    source.backup(destination)
                except sqlite3.Error as exc:
                    if getattr(exc, "sqlite_errorname", "").startswith(_FULL_ERROR_NAMES):
                        raise disk_full(_REHEARSAL, disk="the temporary directory") from exc
                    raise OperationalError("backup", None, exc) from exc
                connection.rollback()
        finally:
            destination.close()

    @contextmanager
    def unit_of_work(self) -> Iterator[UnitOfWork]:
        """One transaction: commits on clean exit, rolls back on any exception."""
        with Session(self._engine) as session:
            try:
                with session.begin():
                    yield SqlUnitOfWork(session)
            except DatabaseError as exc:
                # Broader than the repositories' own translation, because this is
                # the last place anything can be caught: a constraint and a lock
                # can both fire at commit time, i.e. after the final repository
                # call has already returned cleanly.
                raise _translated(exc, self._db_path) from exc

    def change_marker(self) -> Hashable | None:
        """SQLite's ``data_version``, read on the presence connection.

        That number moves whenever any other connection commits, in this process or another,
        and the presence connection never writes. It is comparable only on one connection,
        which is why no pooled one is asked.
        """
        with self._marking:
            if self._presence is None:
                return None
            try:
                return int(self._presence.execute("PRAGMA data_version").fetchone()[0])
            except sqlite3.Error:
                return None

    def close(self) -> None:
        """Dispose the engine, then the presence connection, which closed last
        checkpoints and removes the WAL sidecars."""
        self._engine.dispose()
        with self._marking:
            presence, self._presence = self._presence, None
            if presence is not None:
                presence.close()
