"""SQLAlchemy table definitions for the SQLite metadata store.

Private on purpose: ``visionset.kernel.adapters`` exports only
``SqliteMetadataStore``, so no SQLAlchemy type ever reaches a domain or port
signature. Rows are translated to and from domain models in ``_mappers``.

Storage decisions, and why (see ``docs/content/persistence.md`` for the long form):

- Collections that are *relations* get child tables — ``batch_asset`` and
  ``annotation_job_asset``. They are mutated one element at a time and queried
  from the asset side, which a JSON blob cannot serve.
- Collections that are *immutable value objects* get JSON columns —
  ``annotation_schema.classes``, ``annotation.geometry``, ``annotation.attributes``,
  ``release.split``, ``source.video``, ``ingest_job.failures``. A schema version
  must rehydrate byte-identical, and nothing ever queries a single
  ``LabelClass`` by name — or a single failed file — in SQL.
- A value object too large to belong in a row at all goes in the blob store, and
  the row keeps its hash — that is ``release.manifest_hash``. The line between
  the two is size and verifiability, not shape.
- Timestamps are TEXT holding an ISO-8601 string WITH its offset. SQLite's
  DATETIME storage format drops the timezone, and a timestamp that silently
  loses its offset is worse than no timestamp at all.

``list()`` ordering is SQLite's implicit ``rowid``, i.e. insertion order.

**Column order matters, and the rule is one rule for the whole file.** This
module is the schema baseline — ``migrations.py`` holds a single migration that
is ``create_all`` of what is declared here — so today every column arrives the
same way and its position is free. That stops being true for the first column a
*second* migration adds: SQLite appends a column added by ``ALTER TABLE``, so
one declared anywhere but last makes the two creation paths emit different
``CREATE TABLE`` text, and a workspace's schema then depends on when it was
created. So a column added by a migration goes **last on its row class**, in the
order that migration adds it, and stays there. Several columns below already sit
last for that reason and are marked; leave them where they are.
"""

from __future__ import annotations

from typing import Any, Final
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Connection,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    exists,
    text,
)
from sqlalchemy import Uuid as SaUuid
from sqlalchemy.orm import DeclarativeBase, Mapped, column_property, mapped_column
from sqlalchemy.types import JSON, Float

from visionset.kernel.domain import ANNOTATION_JOB_KEY, LIVE_JOB_STATES, PRE_LABEL_JOB_TYPE

META_TABLE = "_visionset_meta"


class Base(DeclarativeBase):
    """Declarative base for every VisionSet table."""


class MetaRow(Base):
    """The one-row schema ledger: which migration generation this file is at."""

    __tablename__ = META_TABLE

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    format_version: Mapped[int] = mapped_column(Integer, nullable=False)


class WorkspaceRow(Base):
    __tablename__ = "workspace"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    root_dir: Mapped[str | None] = mapped_column(String, nullable=True)


class ProjectRow(Base):
    __tablename__ = "project"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("workspace.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    #: Arrived by ``ALTER`` (migration 14), so it stays last — see the module
    #: docstring's ordering rule. Nullable because nothing can date a project
    #: written before the column existed.
    created_at: Mapped[str | None] = mapped_column(String, nullable=True)


#: Project names are unique per workspace, case-insensitively.
#:
#: Declared as an ``Index`` rather than a ``UniqueConstraint`` because only an
#: index can carry a collation. ``COLLATE NOCASE`` folds ASCII only, and that is
#: deliberate: it catches the collision users actually make ("Road Signs" vs
#: "road signs") at the storage layer, while
#: ``WorkspaceService.require_project_name`` handles the rest — Unicode case
#: folding, NFC/NFD, surrounding whitespace — where the full normalized string
#: is in hand. The service reports the error; this index is the guarantee.
PROJECT_NAME_UNIQUE = Index(
    "uq_project_workspace_name",
    ProjectRow.workspace_id,
    ProjectRow.name.collate("NOCASE"),
    unique=True,
)


class AnnotationSchemaRow(Base):
    """One version of a project's labeling contract.

    ``description``, ``created_at`` and ``provenance`` are the newest columns
    here, in that order, and they stay **last** — see the module docstring's
    ordering rule. ``provenance`` arrived by ``ALTER`` after the other two, so it
    goes after them; reordering the three would split the ``create_all`` path
    from the migration path, which
    ``test_the_newest_columns_are_declared_last_on_their_row_class`` exists to
    catch. All three are nullable because a version can be published without a
    description, and because nothing invents an answer for a version written
    before the column existed; ``SchemaService`` is what decides when each is
    written.
    """

    __tablename__ = "annotation_schema"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_schema_project_version"),)

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    classes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str | None] = mapped_column(String, nullable=True)
    #: A ``SchemaProvenance``, or NULL for a version whose writer said nothing.
    #: Stored as its text value rather than as a constrained column: the domain
    #: enum is what validates, and a CHECK here would be a second spelling that
    #: a new member has to be remembered into. The newest column, so it is
    #: declared last — see the class docstring.
    provenance: Mapped[str | None] = mapped_column(String, nullable=True)


class SchemaDraftRow(Base):
    """The schema version a project is still writing, one row per kind.

    The unique index is the singleton: two rows of one kind for one project is
    not a state any operation produces, and the store refuses it rather than
    leaving a service to be careful. ``ON DELETE CASCADE`` for
    ``AnnotationSchemaRow``'s reason — a draft is meaningless without the project
    it drafts for.
    """

    __tablename__ = "schema_draft"
    __table_args__ = (UniqueConstraint("project_id", "kind", name="uq_schema_draft_project_kind"),)

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    #: A ``SchemaProvenance``, stored as its text value — ``AnnotationSchemaRow``'s
    #: rule, and for its reason: the domain enum is what validates, and a CHECK
    #: here would be a second spelling a new member has to be remembered into.
    kind: Mapped[str] = mapped_column(String, nullable=False)
    classes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    note: Mapped[str] = mapped_column(String, nullable=False)
    based_on: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class SourceRow(Base):
    """Registered origins: where a project's bytes came from.

    ``display_name`` sits below ``video`` rather than beside ``path``, where it
    would read more naturally, and ``calibration`` below it, because the newest
    columns go last — see the module docstring's ordering rule.
    """

    __tablename__ = "source"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    #: The canonical absolute path of the origin — see ``domain.canonical_path``.
    path: Mapped[str] = mapped_column(String, nullable=False)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    registered_at: Mapped[str] = mapped_column(String, nullable=False)
    capture_params: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: A ``VideoProvenance``, or NULL for anything that is not a clip.
    video: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    #: What a caller asked this source to be called; NULL means nobody said.
    #: Declared after ``video`` and before ``calibration`` — see the class docstring.
    display_name: Mapped[str | None] = mapped_column(String, nullable=True)
    #: A ``Calibration``, or NULL when nobody stated one. Never an origin-index
    #: term: it is curation, so re-registering an origin must find the same row.
    #: Migration 21 appends it.
    calibration: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    #: A ``ScanFrame``, exactly on a point-cloud directory; NULL otherwise. Not an
    #: origin-index term: one directory is one point-cloud source, whatever it says.
    #: Migration 22 appends it, so it is declared last.
    frame: Mapped[str | None] = mapped_column(String, nullable=True)


#: One origin is one source: the backstop under ``SourceService``'s idempotency
#: rule — see that service's module docstring for why ingest is when it had to
#: acquire teeth.
#:
#: The fourth term is an **expression**, not a column, and it is ``coalesce``d
#: rather than left to be NULL. SQLite treats NULLs in a unique index as
#: distinct, so an image directory — whose ``video`` is NULL — would never
#: collide with itself, which is most of what this index is for. ``0`` cannot be
#: confused with a real rate: ``VideoProvenance.extraction_fps`` is ``gt=0``.
#:
#: The fifth term is the canonical clip-range selection. ``_video_to_json``
#: omits the ``ranges`` key when the selection is empty, so a whole-clip row —
#: written before ranges existed or after — always lands on ``''``, and a row
#: that names ranges lands on its one canonical JSON spelling.
#:
#: The sixth term follows the same precedent: a clip stored unscaled omits
#: ``$.scale_percent``, and 0 cannot be a real percent — the domain floor is 1.
#:
#: This is SQL reading a JSON column, which the module docstring above reserves
#: for values "nothing ever queries". An index is not a query: no service gains
#: a JSON path, ``_source_to_domain`` still rehydrates ``VideoProvenance`` whole,
#: and the doctrine's purpose — no service building SQL over JSON — is intact.
SOURCE_ORIGIN_UNIQUE = Index(
    "uq_source_project_kind_path_fps_ranges_scale",
    SourceRow.project_id,
    SourceRow.kind,
    SourceRow.path,
    text("coalesce(json_extract(video, '$.extraction_fps'), 0)"),
    text("coalesce(json_extract(video, '$.ranges'), '')"),
    text("coalesce(json_extract(video, '$.scale_percent'), 0)"),
    unique=True,
)


class IngestJobRow(Base):
    """Ingestion runs: what was read, how far it got, and what it could not read.

    ``batch_id`` carries a foreign key, and that is worth knowing before adding
    another one like it: an ``ALTER TABLE ... ADD COLUMN`` cannot express a key
    the way ``create_all`` does — SQLite spells an added key inline on the
    column, a created table spells it as a table constraint, and the two texts
    differ. A migration that wants a key on a new column has to rebuild the
    table, which this one can no longer afford: its rows are legitimate work
    records, and under ``PRAGMA foreign_keys = ON`` a ``DROP TABLE`` takes
    children with it silently.
    """

    __tablename__ = "ingest_job"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("source.id", ondelete="CASCADE"), index=True, nullable=False
    )
    state: Mapped[str] = mapped_column(String, nullable=False)
    #: The fatal cause that stopped the run, as opposed to ``failures`` below.
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    #: The batch this run materialized into. NULL until it reaches one — a run
    #: that dies during the decode never does. ``SET NULL`` and not ``CASCADE``:
    #: deleting the batch does not un-happen the run.
    batch_id: Mapped[UUID | None] = mapped_column(
        SaUuid, ForeignKey("batch.id", ondelete="SET NULL"), nullable=True
    )
    #: The name a batch this run creates will take, so a resumed run lands where
    #: the first attempt meant it to. Nullable: a run may name no batch.
    batch_name: Mapped[str | None] = mapped_column(String, nullable=True)
    #: Items read so far. The ``server_default`` is what lets a ``NOT NULL``
    #: column be re-added by ``ALTER TABLE`` — SQLite refuses one without a value
    #: for the rows already there — and is kept for that reason rather than
    #: removed now that the baseline creates the column outright.
    processed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    #: Items the source offered, or NULL when that is not knowable up front —
    #: a directory can be listed, a clip cannot. See ``IngestJob.total``.
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: The per-file report: a list of ``IngestFailure``. JSON rather than a child
    #: table because it is read whole and never queried by field, the rule
    #: ``source.video`` follows. ``server_default`` on
    #: ``AnnotationRow.attributes``' terms.
    failures: Mapped[list[Any]] = mapped_column(JSON, nullable=False, server_default=text("'[]'"))
    #: The capture group the run writes onto every asset it creates. Migration 27
    #: appends it, so it is declared last.
    group_label: Mapped[str | None] = mapped_column(String, nullable=True)


class AssetDepthRow(Base):
    """The descriptor of an asset's one depth map; the samples are the blob ``content_hash``.

    Keyed by the asset, so a second map replaces the first rather than sitting
    beside it, and cascading from it: a depth map means nothing without its image.
    """

    __tablename__ = "asset_depth"

    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_pixel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    min_depth_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_depth_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    #: ``measured``, ``imported`` or ``estimated``: what the writing service
    #: recorded. Last because migration 37 adds it by ``ALTER TABLE``; the server
    #: default exists only so that ``ADD COLUMN`` can be ``NOT NULL``, and the
    #: migration backfills every row it finds.
    origin: Mapped[str] = mapped_column(String, nullable=False, server_default="imported")


class AssetEmbeddingRow(Base):
    """The descriptor of one stored embedding; the vector is the blob ``content_hash``.

    Identified by ``(key, asset_id)``, since the key hashes content and two assets
    with equal bytes share one. Cascades from the asset: a vector means nothing
    without it. ``annotation_id`` has no foreign key: a region's vector outlives
    the annotation it was taken from as a stale row, never as a deletion.
    """

    __tablename__ = "asset_embedding"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    kind: Mapped[str] = mapped_column(String, nullable=False)
    annotation_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    occurrence_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    model_id: Mapped[str] = mapped_column(String, nullable=False)
    revision: Mapped[str] = mapped_column(String, nullable=False)
    preprocessing_hash: Mapped[str] = mapped_column(String, nullable=False)
    dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class ClassExampleBankEntryRow(Base):
    """One entry of a class example bank, keyed by ``(project, schema_version, class)``.

    Cascades from the project only. ``occurrence_id``, ``asset_id`` and
    ``annotation_id`` have no foreign key: an edited or deleted label, frame or
    asset must leave its entry in place to be reported stale, never delete it.
    ``entry_key`` is the annotation id of a positive and the revision of a negative.
    The embedding columns name a vector kept in ``asset_embedding``; none holds it.
    """

    __tablename__ = "class_example_bank_entry"

    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), primary_key=True
    )
    schema_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    label_class: Mapped[str] = mapped_column(String, primary_key=True)
    polarity: Mapped[str] = mapped_column(String, primary_key=True)
    occurrence_id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    entry_key: Mapped[str] = mapped_column(String, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(SaUuid, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    asset_id: Mapped[UUID] = mapped_column(SaUuid, nullable=False)
    annotation_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    geometry: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    revision: Mapped[str] = mapped_column(String, nullable=False)
    asset_content_hash: Mapped[str] = mapped_column(String, nullable=False)
    embedding_key: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding_model_id: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding_revision: Mapped[str | None] = mapped_column(String, nullable=True)
    embedding_preprocessing_hash: Mapped[str | None] = mapped_column(String, nullable=True)


class AssetRow(Base):
    __tablename__ = "asset"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    modality: Mapped[str] = mapped_column(String, nullable=False)
    content_hash: Mapped[str] = mapped_column(String, index=True, nullable=False)
    uri: Mapped[str] = mapped_column(String, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ``asset`` is the table a migration can only ever *alter*: six tables carry
    # ``ON DELETE CASCADE`` keys into it (``batch_asset``, ``annotation``,
    # ``dataset_member``, ``annotation_job_asset``, ``frame_occurrence``,
    # ``asset_depth``), and under ``PRAGMA foreign_keys = ON`` a ``DROP TABLE``
    # runs an implicit ``DELETE`` that takes all six silently. So a column added
    # here arrives by ``ALTER``, goes last, and cannot carry a foreign key — the
    # seven below are in that position already, and ``source_id`` says what the
    # last part costs.
    #: The decoded format, never the filename's suffix.
    format: Mapped[str | None] = mapped_column(String, nullable=True)
    #: The source these bytes were *first* seen in.
    #:
    #: **Deliberately not a foreign key**, and it is the only reference in this
    #: schema that is not. It became one by force: it arrived by ``ALTER TABLE``,
    #: which cannot express a key the way ``create_all`` does, and ``asset`` is
    #: the one table that could not be rebuilt to escape that — see the comment
    #: above. The baseline *could* declare the key now, and that is left undone
    #: on purpose: it is a decision about what happens to an asset when its
    #: source is deleted, which nobody has taken, not a leftover of the chain.
    #: What is given up meanwhile is small: there is no ``SourceService.delete``,
    #: and on the
    #: one deletion path that does exist — a project's cascade — the asset and
    #: the source both die by their own ``project_id`` keys. When a source
    #: delete is added it must clear these itself, and say so where it is
    #: written. Unindexed too: nothing lists assets by source.
    source_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    #: Position in the *extracted* sequence, for an asset cut out of a clip.
    frame_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: Seconds into the clip. The locator that survives a different rate.
    frame_timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: A cached preview in the blob store.
    #:
    #: Nullable because this one is a *cache*: NULL means "no preview yet",
    #: whether the bytes will not render or the asset simply has not been
    #: reached, and ``IngestService.backfill_thumbnails`` reads it to find both.
    #:
    #: Unindexed, and deliberately: the one query over it walks a project's
    #: assets and filters in Python, which is the shape ``Repository.list``
    #: already has. No foreign key either — it names a blob, not a row.
    thumbnail_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    #: When these bytes first arrived in this project.
    #:
    #: ISO-8601 text, the convention every timestamp in this schema follows —
    #: SQLite's ``DATETIME`` drops the timezone, and a stored offset is the whole
    #: point. Sorting works anyway: ISO-8601 in UTC is lexicographically ordered.
    #:
    #: Nullable, and unlike ``thumbnail_hash`` this NULL has no remedy. A preview
    #: can be rendered later; an arrival nobody recorded cannot be recovered —
    #: see ``Asset``'s own note, and the consumers that define what unknown means
    #: rather than inventing a value. Unindexed: the one query over it sorts a
    #: project's assets after
    #: ``Repository.list`` has already read them.
    ingested_at: Mapped[str | None] = mapped_column(String, nullable=True)
    #: The asset's own ``Calibration``, overriding its source's; NULL for none.
    #: Migration 21 appends it.
    calibration: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    #: A ``PointCloudMetadata``, exactly on a ``point_cloud`` asset; NULL on an image.
    #: Migration 22 appends it.
    point_cloud: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    #: The importer's group for these bytes, such as a nuScenes scene name; NULL for
    #: none. Unindexed: a split reads it from the manifest, never by query.
    #: Migration 23 appends it, so it is declared last.
    group_label: Mapped[str | None] = mapped_column(String, nullable=True)
    #: Not a column: an ``EXISTS`` over ``asset_depth`` read in the same ``SELECT``,
    #: so a page of assets says which carry a depth map without a query per asset.
    has_depth: Mapped[bool] = column_property(
        exists().where(AssetDepthRow.asset_id == id).correlate_except(AssetDepthRow)
    )


#: The same bytes are the same asset: the backstop under the ingest pipeline's
#: deduplication, a claim ``Asset``'s docstring has made since M1 with nothing
#: enforcing it.
#:
#: Per project, not global. Two projects ingesting one photograph are two assets
#: over one blob — that is what makes ``project_id`` the parent — and a release
#: keyed on content hash still sees them as the same content.
#:
#: ``ix_asset_content_hash`` stays beside it: neither subsumes the other, and
#: removing an index is its own migration for a benefit nobody has measured.
ASSET_CONTENT_UNIQUE = Index(
    "uq_asset_project_content_hash", AssetRow.project_id, AssetRow.content_hash, unique=True
)


class BatchRow(Base):
    __tablename__ = "batch"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    state: Mapped[str] = mapped_column(String, nullable=False)
    #: The annotation schema version pinned at approval. NULL while a draft.
    schema_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: The batch this one was cut from, when it is a correction of another.
    #:
    #: **Deliberately not a foreign key**, and the second in this schema after
    #: ``asset.source_id`` — for the same forced reason. It arrives by ``ALTER
    #: TABLE``, which cannot express a key the way ``create_all`` does, and
    #: ``batch`` cannot be rebuilt to escape that: ``batch_asset`` carries an
    #: ``ON DELETE CASCADE`` key into it, so a ``DROP TABLE`` under
    #: ``PRAGMA foreign_keys = ON`` would silently take every membership row with
    #: it. A rebuild is only available for a table that is childless *and*
    #: provably empty, and this is neither.
    #:
    #: Declared **last** for the ordering rule the module docstring states.
    #:
    #: What is given up: nothing enforces that the parent exists, and a project
    #: cascade that deletes both leaves no dangling row only because both die by
    #: their own ``project_id`` key. A future `BatchService.delete` of a *parent*
    #: has to decide what happens to its children and say so — the same debt
    #: ``asset.source_id`` records.
    #:
    #: NULL is not "unknown" here. It means **this batch is not a correction of
    #: anything**, which is true of every batch that exists today, so the
    #: migration backfills nothing and is not being lazy about it.
    #:
    #: Unindexed: the one query over it walks a project's batches, which
    #: ``Repository.list`` already reads by ``project_id``.
    parent_batch_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)


class BatchAssetRow(Base):
    """Batch membership. ``position`` preserves the order assets were added in."""

    __tablename__ = "batch_asset"

    batch_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("batch.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class TaskGroupRow(Base):
    __tablename__ = "task_group"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    batch_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("batch.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)


class AnnotationJobRow(Base):
    __tablename__ = "annotation_job"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    task_group_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("task_group.id", ondelete="CASCADE"), index=True, nullable=False
    )
    state: Mapped[str] = mapped_column(String, nullable=False)
    # Added by migration 9 (job_assignee) — must stay the last column declared.
    assignee: Mapped[str | None] = mapped_column(String, nullable=True)


class AnnotationJobAssetRow(Base):
    """Per-asset annotation progress inside a job."""

    __tablename__ = "annotation_job_asset"

    job_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("annotation_job.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    progress: Mapped[str] = mapped_column(String, nullable=False)
    #: The asset's place in the batch, i.e. ingest order. What makes
    #: ``JobService.next_pending`` deterministic.
    #:
    #: Carries a ``server_default`` where ``BatchAssetRow.position`` does not,
    #: and the asymmetry is a fossil worth keeping: this column reached existing
    #: databases by ``ALTER TABLE``, and SQLite refuses ``ADD COLUMN ... NOT
    #: NULL`` without a default. That is the price of every future ``NOT NULL``
    #: column too, so it stays rather than being tidied away.
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    #: When somebody last moved this asset's progress, or NULL if nobody has
    #: since the column existed. The only timestamp in the schema that dates a
    #: person's work rather than a record's creation, which is what lets the
    #: workspace summary rank open batches by recency instead of by progress.
    #:
    #: Written exclusively inside ``UnitOfWork.set_asset_progress``'s guarded
    #: ``UPDATE``, so it is stamped in the same statement as the transition it
    #: records and cannot drift from it.
    #:
    #: Declared last, after ``position``, because it arrives by ``ALTER TABLE``
    #: — see the column-order rule at the top of this module. Nullable, so
    #: unlike ``position`` it needs no ``server_default``: NULL is the honest
    #: value for a row nobody has touched, and it is what the ranking's fallback
    #: population is keyed on.
    touched_at: Mapped[str | None] = mapped_column(String, nullable=True)
    #: Whether the asset carried any annotation when this row was inserted, at
    #: approval — the evidence the release guard compares against the asset's
    #: labels now, since an annotation deleted afterwards leaves no record.
    #: Written once, by the insert, and never updated. NULL on a row older than
    #: the column, which carries no evidence either way.
    began_labeled: Mapped[bool | None] = mapped_column(Integer, nullable=True)
    #: 1 when the asset's current progress was set by a bulk confirmation of a
    #: job's pre-labeled frames (``JobService.confirm_pre_labeled``) rather than
    #: by a move on the one frame. Written only inside the guarded
    #: ``set_asset_progress`` update, so every later move clears it. NULL on a
    #: row no bulk confirmation moved, including every row older than the column.
    bulk_confirmed: Mapped[bool | None] = mapped_column(Integer, nullable=True)
    #: ``labels_revision`` of the unjudged labels this asset held when an
    #: acceptance moved it off ``pre_labeled``, kept while only a person's label
    #: writes follow, wherever they move it. Written only inside the guarded
    #: ``set_asset_progress`` update, so any other move clears it. NULL
    #: everywhere else.
    pre_labeled_revision: Mapped[str | None] = mapped_column(String, nullable=True)


class AnnotationRow(Base):
    __tablename__ = "annotation"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), index=True, nullable=False
    )
    label_class: Mapped[str] = mapped_column(String, index=True, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    geometry: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    provenance: Mapped[str] = mapped_column(String, nullable=False)
    model_ref: Mapped[str | None] = mapped_column(String, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: Attribute values keyed by ``Attribute.name``. JSON for the reason
    #: ``geometry`` is: an immutable value object that must rehydrate exactly.
    #: The one SQL reader is the orphan guard, which asks whether a row carries a
    #: key through ``json_each`` rather than a path, because a name may hold a
    #: ``"`` and a JSON path cannot spell one.
    #:
    #: Declared **last**, and carrying a ``server_default``, for the two things
    #: ``ALTER TABLE`` demands — the same pair ``BatchRow.schema_version`` and
    #: ``AnnotationJobAssetRow.position`` carry, and for the same reason: SQLite
    #: appends an added column, and refuses ``ADD COLUMN ... NOT NULL`` without a
    #: value for the rows already there. See the module docstring's ordering
    #: rule for why the position is not free to change.
    attributes: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, server_default=text("'{}'")
    )
    #: The job this label was written in — where it came from, not where it is.
    #:
    #: An annotation hangs off its ``asset_id`` and nothing else, so "which round
    #: of work produced this box" had no answer anywhere: the batch id travelled
    #: only on a transient event. Correction batches need it, because a second
    #: round over the same asset produces a second set of labels and telling them
    #: apart afterwards is the whole question.
    #:
    #: **Not a foreign key**, and declared **last**, for the reasons
    #: ``BatchRow.parent_batch_id`` gives: it arrives by ``ALTER TABLE`` and
    #: ``annotation`` cannot be rebuilt — it is not empty in any workspace that
    #: has ever been annotated.
    #:
    #: **NULL means genuinely unknown**, unlike ``parent_batch_id``'s. The
    #: migration backfills every annotation whose asset belongs to exactly one
    #: job; an asset carried by two jobs is ambiguous *because the schema never
    #: recorded which one*, and guessing would put a confident wrong answer where
    #: an honest absent one belongs. A reader must treat NULL as "before this
    #: column existed, or written into an asset that two rounds both hold".
    job_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    #: The ``inference_provenance`` row saying how a model made this label.
    #:
    #: **Not a foreign key**, and declared **last**, for ``job_id``'s reasons: it
    #: arrives by ``ALTER TABLE`` on a table that cannot be rebuilt. The row it
    #: names is content-addressed and never deleted, so it cannot dangle.
    #:
    #: **NULL means not recorded**: every label written before migration 33, and
    #: every one written without a record. Nothing is backfilled - ``model_ref``
    #: is all an older row ever said, and a task or prompt guessed from it would
    #: be invented.
    inference_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    #: How the label was derived from a proposal, as JSON: kind, proposal id,
    #: occurrence, seeds and their revisions, algorithm and its configuration.
    #: One per label, so stored inline rather than shared like ``inference_id``.
    #:
    #: Declared **last** for ``job_id``'s reason. **NULL means not recorded**:
    #: every label written before migration 38, and every one not accepted from
    #: a proposal. Nothing is backfilled; a proposal id is a digest nobody kept.
    derivation: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class InferenceProvenanceRow(Base):
    """How a model produced labels: one row per distinct answer, shared by every label it fits.

    A pre-label run writes thousands of labels that were all made the same way,
    so the answer is stored once rather than copied onto each. The id is derived
    from the content (``_mappers.inference_provenance_id``), which makes writing
    one an insert-or-ignore and two runs asking the same question one row.
    Rows are immutable and never deleted: one no label names any more is a few
    bytes, and deleting it would race the next write that names it.
    """

    __tablename__ = "inference_provenance"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    model_id: Mapped[str] = mapped_column(String, nullable=False)
    model_revision: Mapped[str] = mapped_column(String, nullable=False)
    task: Mapped[str | None] = mapped_column(String, nullable=True)
    prompt: Mapped[str | None] = mapped_column(String, nullable=True)
    runtime: Mapped[str | None] = mapped_column(String, nullable=True)
    #: The ordered stages of a composite pipeline as JSON; NULL for a single model.
    components: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    #: The floor the label cleared; NULL when not recorded. Declared last: added by ``ALTER``.
    minimum_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


#: One classification tag per (asset, class), and no rule for the other two
#: geometries.
#:
#: ``ClassificationGeometry`` has **zero fields** and is frozen, so two tags of
#: one class on one asset are the same statement made twice — not two facts. A
#: bbox and a polygon are the opposite: two boxes on one asset under one class is
#: the normal case, which is why this index is *partial* rather than a rule about
#: ``annotation`` as a whole.
#:
#: Partial and expression-based, which is a trap for anything that has to create
#: it *conditionally*: SQLAlchemy can reflect neither kind, so ``checkfirst``
#: reports the index absent and re-issues a ``CREATE`` that then fails. The
#: baseline runs ``create_all`` and never meets that; a future migration touching
#: an index like this one asks SQLite instead, through
#: ``CreateIndex(..., if_not_exists=True)``, with the DDL still compiled from
#: this one object. ``SOURCE_ORIGIN_UNIQUE`` is the other of the two.
#:
#: SQL reading a JSON column, which the module docstring reserves for values
#: "nothing ever queries" — the same exemption ``SOURCE_ORIGIN_UNIQUE`` takes, and
#: for the same reason: an index is not a query. No service gains a JSON path and
#: ``_annotation_to_domain`` still rehydrates the geometry whole. The alternative
#: was a redundant ``geometry_type`` column written by the mapper and read by
#: nobody.
ANNOTATION_TAG_UNIQUE = Index(
    "uq_annotation_asset_classification",
    AnnotationRow.asset_id,
    AnnotationRow.label_class,
    unique=True,
    sqlite_where=text("json_extract(geometry, '$.type') = 'classification_tag'"),
)


class DatasetRow(Base):
    __tablename__ = "dataset"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String, nullable=True)


class DatasetMemberRow(Base):
    __tablename__ = "dataset_member"
    __table_args__ = (UniqueConstraint("dataset_id", "asset_id", name="uq_member_dataset_asset"),)

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    dataset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("dataset.id", ondelete="CASCADE"), index=True, nullable=False
    )
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), index=True, nullable=False
    )


class DatasetEvidenceMarkRow(Base):
    """A value that moves whenever something a dataset's evidence is digested from does.

    Written only by :data:`EVIDENCE_MARK_TRIGGERS`, in the transaction of the write they follow.
    ``nonce`` keeps a restored or copied file from repeating a mark at the same number; ``number``
    keeps two processes sharing a random stream apart.
    """

    __tablename__ = "dataset_evidence_mark"

    dataset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("dataset.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    nonce: Mapped[str] = mapped_column(String, nullable=False)


class DatasetChangeRow(Base):
    __tablename__ = "dataset_change"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    dataset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("dataset.id", ondelete="CASCADE"), index=True, nullable=False
    )
    operation: Mapped[str] = mapped_column(String, nullable=False)
    subject_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    actor: Mapped[str | None] = mapped_column(String, nullable=True)
    occurred_at: Mapped[str] = mapped_column(String, nullable=False)


class ReleaseRow(Base):
    """A published release: a pointer at its manifest, plus how it was made.

    The manifest itself is NOT here. It is canonical JSON in the blob store,
    named by ``manifest_hash`` — content-addressed like every other blob, which
    is what makes it verifiable and what lets two releases of identical content
    share one document. A megabyte of inventory in a column would also have to be
    read to list a dataset's releases, which is the operation that must stay
    cheap.

    ``schema_version``, ``asset_count`` and ``annotation_count`` duplicate facts
    from inside that document on purpose: they are the read cache a listing
    renders from. ``ReleaseService.verify`` cross-checks them against the parsed
    manifest, so the duplication is checkable rather than trusted.

    No column here carries a ``server_default``, and none should acquire one:
    not one of these values has an honest default, so a migration that needed to
    add a ``NOT NULL`` column to this table would have to rebuild it rather than
    invent a default and bake the fiction into every fresh database.
    """

    __tablename__ = "release"
    __table_args__ = (UniqueConstraint("dataset_id", "tag", name="uq_release_dataset_tag"),)

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    dataset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("dataset.id", ondelete="CASCADE"), index=True, nullable=False
    )
    tag: Mapped[str] = mapped_column(String, nullable=False)
    manifest_hash: Mapped[str] = mapped_column(String, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    asset_count: Mapped[int] = mapped_column(Integer, nullable=False)
    annotation_count: Mapped[int] = mapped_column(Integer, nullable=False)
    #: A JSON column stores Python ``None`` as the JSON literal ``null`` rather
    #: than as SQL ``NULL``. It reads back as ``None``, which is all any caller
    #: needs; nothing queries this column, and ``WHERE split IS NULL`` would not
    #: be the way to ask if anything ever did.
    split: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    visionset_version: Mapped[str] = mapped_column(String, nullable=False)
    #: How many assets the manifest's ``unreviewed_consent`` names; 0 when the
    #: publish needed no consent. Last and nullable because it arrives by
    #: ``ALTER TABLE``; NULL is a row written before the column existed, when no
    #: manifest could record consent, and reads back as 0.
    unreviewed_asset_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    #: How many assets the manifest's ``excluded_estimated_depth`` names. Added
    #: by migration 37; NULL is a row written before it, when no publish could
    #: exclude depth, and reads back as 0.
    excluded_estimated_depth_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PreprocessingRecipeRow(Base):
    """A named pre-processing recipe of one project: a ``RecipeSpec`` under a name.

    The spec is one JSON value, the way a release keeps its split recipe: the
    domain model validates it, every field of it is read together, and nothing
    queries inside it. The unique constraint is the name rule — one name per
    project — and it is what refuses the loser of a create race the service's
    pre-check let through. ``ON DELETE CASCADE`` for ``AnnotationSchemaRow``'s
    reason: a recipe is meaningless without the project it belongs to.
    """

    __tablename__ = "preprocessing_recipes"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_preprocessing_recipe_project_name"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class TokenRow(Base):
    """API credentials, hashed.

    ``secret_hash`` holds a SHA-256 digest and never a plaintext; ``domain.token``
    argues why a digest rather than a KDF is the right call here. It carries no
    index: verification hashes the presentation and scans the workspace's tokens,
    which is a handful of rows, and an index on a credential-derived value buys a
    lookup nothing measures.
    """

    __tablename__ = "token"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("workspace.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String, nullable=False)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    #: When the credential was burned, or NULL while it still works.
    revoked_at: Mapped[str | None] = mapped_column(String, nullable=True)


#: Token names are unique per workspace, case-insensitively.
#:
#: The ``PROJECT_NAME_UNIQUE`` reasoning one entity over, and the same division
#: of labour: ``COLLATE NOCASE`` folds ASCII at the storage layer while
#: ``TokenService`` handles Unicode folding and whitespace where the normalized
#: string is in hand. The service reports the error; this index is the guarantee.
#:
#: It is load-bearing rather than tidy: ``visionset token revoke <name>`` can only
#: mean something if a name resolves to exactly one credential.
TOKEN_NAME_UNIQUE = Index(
    "uq_token_workspace_name",
    TokenRow.workspace_id,
    TokenRow.name.collate("NOCASE"),
    unique=True,
)


class JobRow(Base):
    """The background executor's queue: one row per unit of machine work.

    **No foreign key, and that is a decision rather than an omission.** A job is
    workspace-scoped plumbing: what it is *about* lives in ``payload``, keyed by
    id, and different job types are about different entities — an export is about
    a release, an ingest about an ingest job. A ``project_id`` would be null for
    some types, wrong for others, and would make ``ON DELETE CASCADE`` quietly
    destroy the record of work that already happened. The row outlives its
    subject on purpose: "this export ran and here is where it put the archive"
    stays true after the release is gone.

    It also keeps this table free of the rebuild rule. A column carrying a key
    cannot arrive by ``ALTER TABLE`` — SQLite spells an added key inline while
    ``create_all`` spells one as a table constraint — so a table with no keys at
    all is one a later migration can widen without touching its rows.

    ``payload``, ``result`` and ``failures`` are JSON for the reason
    ``ingest_job.failures`` is: they are read whole, never queried by field.
    ``payload`` in particular is opaque to everything but its own handler, which
    is what makes the executor generic.
    """

    __tablename__ = "job"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    #: The registry key that resolves to a handler. Indexed because "what are all
    #: the exports doing?" is the one question a list is filtered by after state.
    type: Mapped[str] = mapped_column(String, index=True, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, server_default=text("'{}'")
    )
    #: Indexed because the dispatcher polls it: ``WHERE state = 'queued' ORDER BY
    #: created_at`` runs on an interval for as long as the server is up, which is
    #: the one read here whose cost is paid whether or not anything is happening.
    state: Mapped[str] = mapped_column(String, index=True, nullable=False)
    idempotent: Mapped[bool] = mapped_column(Integer, nullable=False, server_default=text("0"))
    processed: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failures: Mapped[list[Any]] = mapped_column(JSON, nullable=False, server_default=text("'[]'"))
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    result: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, server_default=text("'{}'")
    )
    #: A request, not a state. See ``BackgroundJob.cancel_requested``.
    cancel_requested: Mapped[bool] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    #: Who claimed it. Recorded, never validated — it is for a person reading a
    #: list, not for the queue to trust.
    worker: Mapped[str | None] = mapped_column(String, nullable=True)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    #: Indexed with ``state`` below: the claim orders by it.
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String, nullable=True)
    #: Migration 12, so it stays last. See ``BackgroundJob.error_code``.
    error_code: Mapped[str | None] = mapped_column(String, nullable=True)


#: The dispatcher's poll, in one index.
#:
#: ``claim`` is ``WHERE state = 'queued' ORDER BY created_at LIMIT 1``, issued
#: every poll interval for the life of the server whether or not there is work.
#: Composite rather than two indexes because that is the only read shape here
#: that runs unattended: SQLite can satisfy both the filter and the ordering from
#: this one, so an idle queue costs an index seek rather than a scan that grows
#: with every job the workspace has ever run.
JOB_QUEUE_ORDER = Index("ix_job_state_created_at", JobRow.state, JobRow.created_at)

_LIVE_STATES = ", ".join(f"'{state.value}'" for state in sorted(LIVE_JOB_STATES))

#: One live pre-labeling run per annotation job, enforced by the store.
#:
#: The check-and-insert a launch makes is a read followed by a write, and pysqlite
#: defers ``BEGIN`` to the first write, so two processes sharing this file — a
#: CLI run beside a server — can both read "nothing live" and both insert. This
#: partial index is what turns the loser into a refused insert instead of a
#: second run over the same frames; the launch code reads the refusal by this
#: index's name and joins or refuses the run that won. It is what
#: ``SqliteJobQueue.add_live`` answers ``None`` for.
#:
#: Partial and expression-based, so a later migration touching it goes through
#: ``CreateIndex(..., if_not_exists=True)`` like ``ANNOTATION_TAG_UNIQUE``. SQL
#: reading the JSON ``payload`` under the same exemption: an index is not a query.
PRE_LABEL_LIVE_UNIQUE = Index(
    "uq_job_live_pre_label",
    JobRow.type,
    text(f"json_extract(payload, '$.{ANNOTATION_JOB_KEY}')"),
    unique=True,
    sqlite_where=text(f"type = '{PRE_LABEL_JOB_TYPE}' AND state IN ({_LIVE_STATES})"),
)


class InferenceConnectionRow(Base):
    """A configured place a model can be asked to predict.

    **No foreign key, on ``JobRow``'s terms rather than ``TokenRow``'s.** A
    connection belongs to the workspace, and the workspace is the file this row
    lives in — so a ``workspace_id`` would be a column with one value in it. That
    also keeps the table free of the rebuild rule: a table with no keys is one a
    later migration can widen with ``ALTER``.

    Nullable per-type parameters rather than a JSON blob: there are three of them
    across two kinds, they are read individually, and ``InferenceConnection``
    already refuses the combinations that make no sense. A blob would move a rule
    the domain enforces into a shape nothing can index or inspect.

    No credential column, by decision rather than omission: ``credential_env``
    holds the *name* of an environment variable and the secret itself never
    enters this file — see ``InferenceConnection.credential_env``.
    """

    __tablename__ = "inference_connection"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    #: ``local`` or ``http``. Indexed by nothing: a workspace holds a handful of
    #: these, and every read is the whole list.
    connection_type: Mapped[str] = mapped_column(String, nullable=False)
    model_id: Mapped[str] = mapped_column(String, nullable=False)
    model_revision: Mapped[str] = mapped_column(String, nullable=False)
    device: Mapped[str | None] = mapped_column(String, nullable=True)
    precision: Mapped[str | None] = mapped_column(String, nullable=True)
    endpoint_url: Mapped[str | None] = mapped_column(String, nullable=True)
    setup_state: Mapped[str] = mapped_column(String, nullable=False)
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    #: Last on the class because it arrives by ``ALTER TABLE``, which SQLite
    #: appends — the module docstring's rule, and the same pair
    #: ``BatchRow.parent_batch_id`` and ``AnnotationSchemaRow.provenance``
    #: already stand in.
    #:
    #: Nullable in the schema *and* meaningful when empty: NULL is "nobody has
    #: read this connection's config yet", the empty string is "somebody read it
    #: and it declared nothing". ``InferenceConnection.model_family`` carries the
    #: reason those are worth telling apart.
    model_family: Mapped[str | None] = mapped_column(String, nullable=True)
    #: After ``model_family`` because it arrived after it, on the same rule.
    #:
    #: Which installed driver serves this connection. Nullable and *only*
    #: nullable — unlike the column above there is no meaningful empty string
    #: here, because nothing ever "looks and finds no provider": a provider is
    #: recorded by whoever knew one, or it is absent.
    #: ``InferenceConnection.provider_id`` carries why it is kept beside a family
    #: rather than instead of one.
    provider_id: Mapped[str | None] = mapped_column(String, nullable=True)
    #: After ``provider_id``, on the same rule. An environment variable's name,
    #: never its value.
    credential_env: Mapped[str | None] = mapped_column(String, nullable=True)
    #: After ``credential_env``, on the same rule. Nullable in the schema only
    #: because ``ALTER TABLE`` cannot append a ``NOT NULL`` column without a
    #: default; the migration fills every row and the domain fills every new one.
    origin: Mapped[str | None] = mapped_column(String, nullable=True)


#: Connection names are unique in the workspace, case-insensitively.
#:
#: ``TOKEN_NAME_UNIQUE`` without the workspace column, for the reason the row
#: carries no workspace key: the table *is* the workspace's. ``NOCASE`` so that
#: ``local`` and ``Local`` cannot name two connections a person then has to tell
#: apart in a list.
INFERENCE_CONNECTION_NAME_UNIQUE = Index(
    "uq_inference_connection_name",
    InferenceConnectionRow.name.collate("NOCASE"),
    unique=True,
)


class VideoImportRow(Base):
    """A browser-driven import in flight: what was promised, and what has arrived.

    ``batch_id`` carries a foreign key, which this table can afford where
    ``IngestJobRow`` could not: it arrives with the table, in ``create_all``, so
    the ``ALTER TABLE`` problem that row's docstring describes never comes up.
    ``SET NULL`` on the same terms — deleting the batch does not un-happen the
    import.

    ``source_id`` cascades: the ``VIDEO`` source is created by ``start`` and
    exists only to carry this import's provenance, so a session outliving it
    would be a record of a materialization from nothing.
    """

    __tablename__ = "video_import"

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("source.id", ondelete="CASCADE"), index=True, nullable=False
    )
    state: Mapped[str] = mapped_column(String, nullable=False)
    #: The server's own count over the session's selection — never the client's.
    expected_frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    #: Distinct ordinals staged so far, which a retry must not advance.
    received_frame_count: Mapped[int] = mapped_column(Integer, nullable=False)
    #: What the caller asked the committed batch to be called; NULL means nobody
    #: said, and commit falls back to the source's name.
    batch_name: Mapped[str | None] = mapped_column(String, nullable=True)
    #: An existing draft this session was aimed at, checked at ``start``. NULL is
    #: the ordinary case: commit creates a batch of its own.
    #:
    #: **No foreign key, deliberately.** This records what the caller asked for,
    #: not a live reference, and the two ways a constraint could express it are
    #: both wrong: ``ON DELETE SET NULL`` erases the difference between "nobody
    #: named a target" and "the target was deleted", so commit would invent a
    #: batch of its own — the one outcome nobody asked for — while ``RESTRICT``
    #: would make an open session veto the deletion of an ordinary draft. Keeping
    #: the id lets ``commit`` answer ``BatchNotFound``, which is the contract the
    #: route publishes.
    target_batch_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    #: The batch this session committed into. NULL until it commits — a session
    #: that is abandoned or aborted never reaches one.
    batch_id: Mapped[UUID | None] = mapped_column(
        SaUuid, ForeignKey("batch.id", ondelete="SET NULL"), nullable=True
    )
    #: ISO-8601 with offset, never SQLite ``DATETIME``. See the module docstring.
    started_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
    #: The capture group the session declared for the frames it creates; NULL is nobody said.
    group_label: Mapped[str | None] = mapped_column(String, nullable=True)


class VideoImportFrameRow(Base):
    """One frame staged for a session: stored, hashed, and not yet an asset.

    **The unique constraint is the identity**, and the primary key is not. A
    frame is addressed by ``(import_id, ordinal)`` — that pair is what an append
    upserts on and what a conflict is adjudicated against — while ``id`` exists
    only so the row is an ordinary entity the shared repository can carry. The
    constraint is therefore load-bearing rather than tidy: without it a lost race
    between two appends at one ordinal would stage the frame twice and make
    ``received_frame_count`` a number nothing could reconcile.

    ``ON DELETE CASCADE`` from ``video_import`` is how an abort disposes of a
    session's frames. The blobs behind them are left where they are: they are
    content-addressed, so an orphan is unreachable rather than wrong, and this
    repository already accepts that for every refused ingest.
    """

    __tablename__ = "video_import_frame"
    __table_args__ = (
        UniqueConstraint("import_id", "ordinal", name="uq_video_import_frame_ordinal"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    import_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("video_import.id", ondelete="CASCADE"), index=True, nullable=False
    )
    #: The extraction-grid index: ``ordinal / extraction_fps`` seconds into the
    #: clip, counted from its start and never from the selection's. A session
    #: cut from 5 s at 1 fps therefore stages 5, 6, 7 — see ``VideoProvenance.selects``.
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    #: The exact grid point asked for, and the presentation time of the sample
    #: actually drawn for it. Two numbers, never conflated — see ``StagedFrame``.
    requested_timestamp: Mapped[float] = mapped_column(Float, nullable=False)
    source_timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    #: SHA-256 of the bytes **this process** received, not a client's claim.
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    image_format: Mapped[str] = mapped_column(String, nullable=False)
    #: A rendered preview, or NULL when it would not render — a cache, exactly
    #: as on ``asset``, and the state ``backfill_thumbnails`` repairs.
    thumbnail_hash: Mapped[str | None] = mapped_column(String, nullable=True)


class FrameOccurrenceRow(Base):
    """One extraction-grid position of a source, and the asset it decoded to.

    The unique constraint is the identity, as on ``video_import_frame``. Both keys
    cascade: an occurrence means nothing without its source or its asset.
    """

    __tablename__ = "frame_occurrence"
    __table_args__ = (
        UniqueConstraint("source_id", "position", name="uq_frame_occurrence_source_position"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("source.id", ondelete="CASCADE"), index=True, nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[float | None] = mapped_column(Float, nullable=True)
    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), index=True, nullable=False
    )


class WorkedInDeletedBatchRow(Base):
    """An asset a deleted batch began labelled and was worked in: its job rows, kept in brief.

    Whether the asset holds a label is not recorded, because that can still change: evidence that
    it was emptied is this row beside an asset with no label. Written only as the batch is
    deleted. ``batch_id`` is **not a foreign key**: the batch it names is gone, and its name is
    kept to say which it was.
    """

    __tablename__ = "worked_in_deleted_batch"

    asset_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="CASCADE"), primary_key=True
    )
    batch_id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    batch_name: Mapped[str] = mapped_column(String, nullable=False)
    #: ``annotation_job_asset.touched_at`` of the batch's row.
    touched_at: Mapped[str] = mapped_column(String, nullable=False)


class IngestInputRow(Base):
    """One item an ingest attempt read, and the asset it resolved to.

    Exactly one owner is set, an ingest job or a video import, and each unique constraint is also
    the index its owner's rows are found by. ``asset_id`` is NULL once the asset was deleted: the
    attempt still read that item.
    """

    __tablename__ = "ingest_input"
    __table_args__ = (
        UniqueConstraint("ingest_job_id", "position", name="uq_ingest_input_job_position"),
        UniqueConstraint("video_import_id", "position", name="uq_ingest_input_import_position"),
        CheckConstraint(
            "(ingest_job_id IS NULL) <> (video_import_id IS NULL)", name="ck_ingest_input_one_owner"
        ),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    ingest_job_id: Mapped[UUID | None] = mapped_column(
        SaUuid, ForeignKey("ingest_job.id", ondelete="CASCADE"), nullable=True
    )
    video_import_id: Mapped[UUID | None] = mapped_column(
        SaUuid, ForeignKey("video_import.id", ondelete="CASCADE"), nullable=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    outcome: Mapped[str] = mapped_column(String, nullable=False)
    asset_id: Mapped[UUID | None] = mapped_column(
        SaUuid, ForeignKey("asset.id", ondelete="SET NULL"), index=True, nullable=True
    )


class TrackRow(Base):
    """One object followed through one source.

    ``external_id`` is unique per source when present; SQLite treats NULLs as
    distinct, so tracks without one never collide.
    """

    __tablename__ = "track"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_track_source_external_id"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    source_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("source.id", ondelete="CASCADE"), index=True, nullable=False
    )
    label_class: Mapped[str] = mapped_column(String, nullable=False)
    external_id: Mapped[str | None] = mapped_column(String, nullable=True)


class TrackObservationRow(Base):
    """One occurrence a track observes, and the annotation drawn there.

    Every key cascades: deleting the track, the occurrence or the annotation
    removes the observation and nothing else. That makes ``annotation`` and
    ``frame_occurrence`` tables a migration may not rebuild without counting
    these rows first, for the reason ``AssetRow`` gives.
    """

    __tablename__ = "track_observation"
    __table_args__ = (
        UniqueConstraint("track_id", "occurrence_id", name="uq_track_observation_occurrence"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    track_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("track.id", ondelete="CASCADE"), index=True, nullable=False
    )
    occurrence_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("frame_occurrence.id", ondelete="CASCADE"), index=True, nullable=False
    )
    annotation_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("annotation.id", ondelete="CASCADE"), unique=True, nullable=False
    )


class CurationViewRow(Base):
    """A named curation view of one project; its content is its revisions.

    The unique constraint is the name rule, refusing the loser of a create race the
    service's pre-check let through. ``ON DELETE CASCADE`` from the project: a view is
    meaningless without it.
    """

    __tablename__ = "curation_view"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_curation_view_project_name"),)

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("project.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class CurationViewRevisionRow(Base):
    """One immutable revision of a view: its spec, mode and the evidence it was computed at.

    The spec is one JSON value read whole, as a recipe's is. Scopes and releases are named
    inside it by id only, never by a foreign key, so nothing here holds a release.
    """

    __tablename__ = "curation_view_revision"
    __table_args__ = (
        UniqueConstraint("view_id", "number", name="uq_curation_view_revision_number"),
    )

    id: Mapped[UUID] = mapped_column(SaUuid, primary_key=True)
    view_id: Mapped[UUID] = mapped_column(
        SaUuid, ForeignKey("curation_view.id", ondelete="CASCADE"), index=True, nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    mode: Mapped[str] = mapped_column(String, nullable=False)
    spec: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    spec_digest: Mapped[str] = mapped_column(String, nullable=False)
    evidence: Mapped[dict[str, str] | None] = mapped_column(JSON, nullable=True)
    result_digest: Mapped[str | None] = mapped_column(String, nullable=True)
    items: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    coverage: Mapped[dict[str, int] | None] = mapped_column(JSON, nullable=True)


class CurationViewItemRow(Base):
    """One item of a revision's result, and the review status the view records for it.

    The ids are not foreign keys: a frozen result keeps naming an asset, label or occurrence
    deleted since, which is what reading it as stale reports. Only the status columns are
    ever written after the insert.
    """

    __tablename__ = "curation_view_item"
    __table_args__ = (
        UniqueConstraint("revision_id", "item_key", name="uq_curation_view_item_key"),
    )

    revision_id: Mapped[UUID] = mapped_column(
        SaUuid,
        ForeignKey("curation_view_revision.id", ondelete="CASCADE"),
        primary_key=True,
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_key: Mapped[str] = mapped_column(String, nullable=False)
    asset_id: Mapped[UUID] = mapped_column(SaUuid, nullable=False)
    occurrence_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    annotation_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    related_asset_id: Mapped[UUID | None] = mapped_column(SaUuid, nullable=True)
    item_group: Mapped[str | None] = mapped_column(String, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    status_at: Mapped[str | None] = mapped_column(String, nullable=True)


_REVIEW_COLUMNS: Final = " OF job_id, asset_id, progress, touched_at, began_labeled"


def _evidence_mark_triggers() -> dict[str, str]:
    nonce = "lower(hex(randomblob(16)))"
    found = {
        "evidence_mark_dataset_insert": (
            "AFTER INSERT ON dataset BEGIN "
            "INSERT INTO dataset_evidence_mark (dataset_id, number, nonce) "
            f"VALUES (NEW.id, 0, {nonce}); END"
        )
    }

    def move(owners: str) -> str:
        return (
            f"UPDATE dataset_evidence_mark SET number = number + 1, nonce = {nonce} "
            f"WHERE dataset_id IN ({owners}); END"
        )

    def moved_by(table: str, column: str, *events: str, of: str = "") -> None:
        for name in events:
            rows = {"insert": ["NEW"], "delete": ["OLD"], "update": ["OLD", "NEW"]}[name]
            owners = ", ".join(f"{row}.{column}" for row in rows)
            if column != "dataset_id":
                owners = f"SELECT dataset_id FROM dataset_member WHERE asset_id IN ({owners})"
            found[f"evidence_mark_{table}_{name}"] = (
                f"AFTER {name.upper()}{of if name == 'update' else ''} ON {table} BEGIN "
                + move(owners)
            )

    def moved_above(table: str, column: str, key: str, when: str = "") -> None:
        """A row above the job rows changed: every asset its jobs hold is reached."""
        found[f"evidence_mark_{table}_update"] = (
            f"AFTER UPDATE OF {column} ON {table} {when}BEGIN "
            + move(
                "SELECT dataset_member.dataset_id FROM task_group "
                "JOIN annotation_job ON annotation_job.task_group_id = task_group.id "
                "JOIN annotation_job_asset ON annotation_job_asset.job_id = annotation_job.id "
                "JOIN dataset_member ON dataset_member.asset_id = annotation_job_asset.asset_id "
                f"WHERE {key} = NEW.id"
            )
        )

    every = ("insert", "delete", "update")
    moved_by("dataset_member", "dataset_id", *every)
    moved_by("asset", "id", "update", of=" OF id, content_hash, width, height, modality")
    moved_by("annotation", "asset_id", *every)
    moved_by("annotation_job_asset", "asset_id", *every, of=_REVIEW_COLUMNS)
    moved_by("frame_occurrence", "asset_id", *every)
    moved_by("worked_in_deleted_batch", "asset_id", *every)
    moved_above(
        "batch",
        "state",
        "task_group.batch_id",
        "WHEN (OLD.state = 'completed') <> (NEW.state = 'completed') ",
    )
    moved_above("task_group", "batch_id", "task_group.id")
    moved_above("annotation_job", "task_group_id", "annotation_job.id")
    return {name: f"CREATE TRIGGER {name} {body}" for name, body in found.items()}


#: Trigger name to its ``CREATE`` text. A revision creates them; these are what it is held to.
#: A revision that rebuilds a table drops the triggers on it and has to create them again.
EVIDENCE_MARK_TRIGGERS: Final = _evidence_mark_triggers()


@event.listens_for(Base.metadata, "after_create")
def _create_evidence_mark_triggers(_metadata: object, connection: Connection, **_: object) -> None:
    for statement in EVIDENCE_MARK_TRIGGERS.values():
        connection.exec_driver_sql(statement)
