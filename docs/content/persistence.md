# Persistence

Each workspace keeps its records in one SQLite file. (A second one,
`derived/results.sqlite`, holds only
[answers that can be computed again](architecture/decisions/a-stored-analytics-answer-is-disposable.md)
and nothing on this page applies to it.) `SqliteMetadataStore` is the default
`MetadataStore` adapter. Services, the REST surface, and the CLI communicate through
the **port**, never through SQLAlchemy.

```
kernel/ports/metadata_store.py     Repository[T], UnitOfWork, MetadataStore — no SQL
kernel/adapters/_tables.py         SQLAlchemy tables (private)
kernel/adapters/_mappers.py        row <-> pydantic translation (private)
kernel/adapters/migrations.py      the ordered migration list
kernel/adapters/sqlite_metadata_store.py
```

`kernel/adapters/__init__.py` exports only `SqliteMetadataStore`, so no SQLAlchemy type
appears in a domain or port signature. If you find yourself wanting one there, the
mapping layer is the thing to extend.

## The repository contract

Repositories expose domain records through a shared interface. Each repository with a parent
uses one identifier to scope its listing, such as a project's workspace or an annotation's
asset. This scope is independent of the underlying foreign keys. A track observation, for
example, references its track, occurrence, and annotation.

```python
with store.unit_of_work() as uow:
    project = uow.projects.add(Project(workspace_id=workspace.id, name="road-signs"))
    assets = uow.assets.list(project.id)  # scoped by the one parent FK
```

- `add` raises `EntityAlreadyExists` on a primary-key collision; `update` raises
  `EntityNotFound`. They are deliberately not one upsert - a service that inserts a
  duplicate or updates something deleted has a bug and should hear about it.
- `add_many` inserts a sequence with a single flush of its rows, after reading which of its
  ids are taken in batches rather than one at a time, and returns it in the order given. It
  refuses exactly what `add` would refuse on each in turn - an id already stored, or one
  repeated within the sequence - but checks every id before writing any of them.
- `delete` returns `False` rather than raising when there was nothing to remove.
- `asset_depths` is the one repository that is not this shape. Its identity is the asset's own id,
  because an asset carries at most one depth map, so it has `get`, `put` - which replaces - and
  `delete`, and no listing.
- `list(parent_id)` on `workspaces` - the one root entity - raises `ValueError`.
- Ordering is insertion order (SQLite's implicit `rowid`).
- Any write may raise `ConstraintViolated` - a missing parent, or a uniqueness rule the
  store enforces. **A violation ends the transaction it happened in**, so it cannot be
  caught and recovered from inside a unit of work. A service that needs a friendly error
  has to check before writing, not translate afterwards.

## Uniqueness

The *rule* - which name, what counts as equal, which error the caller sees - is a service
concern. The store does not know that project names are compared case-insensitively, and it
never raises `ProjectNameTaken`.

But a rule with no backstop is a wish, so the store carries the constraint too:
`uq_project_workspace_name` on `project (workspace_id, name COLLATE NOCASE)`, alongside
`uq_schema_project_version`, `uq_schema_draft_project_kind`, `uq_member_dataset_asset`,
`uq_release_dataset_tag`, `uq_asset_project_content_hash`, `uq_source_project_kind_path_fps_ranges_scale`,
`uq_annotation_asset_classification`, `uq_token_workspace_name`,
`uq_inference_connection_name`, `uq_frame_occurrence_source_position`, `uq_ingest_input_job_position`,
`uq_ingest_input_import_position`, `uq_track_source_external_id`,
`uq_curation_view_project_name`, `uq_curation_view_revision_number`, `uq_curation_view_item_key`
and `uq_track_observation_occurrence` (plus the unique `track_observation.annotation_id`). The invariant then survives
a service bug, a forgotten code path, and a second process.

`uq_source_project_kind_path_fps_ranges_scale` is one of the two whose terms are not all
columns: beside three column terms it compares `coalesce`d expressions over the `video` JSON
(`$.extraction_fps`, `$.ranges`, `$.scale_percent`). SQLite treats NULLs in a unique index as
distinct, so a nullable column would let every image directory collide with nothing at all — and
an index is not a query, so no service gains a JSON path from it. That is also why neither it nor
`uq_annotation_asset_classification`, which is partial, can use `checkfirst`: SQLAlchemy cannot
*reflect* an index built from an expression or a predicate — see
[The frozen legacy chain](#the-frozen-legacy-chain) for what a migration does instead.

The two layers reach different distances on purpose. `COLLATE NOCASE` folds ASCII only;
`WorkspaceService` compares with Unicode `casefold` over an NFC-normalized, stripped string.
The service is stricter, never looser, so nothing slips past it into a state the index would
have allowed. See [workspaces.md](workspaces.md) for the full rule.

## Unit of work

The transaction boundary is one operation on a Project aggregate:

```python
with store.unit_of_work() as uow:
    ...  # everything here commits together
```

Clean exit commits; any exception rolls the whole block back. A batch approval that
partitions into jobs must never leave half its jobs behind, which is why the scope is
the operation and not the individual write.

### A check never rides in a transaction of its own

A legality check that reads first and writes second leaves the window between them open, and
SQLite's autocommit is what puts the read outside the write's transaction. Every service write
path takes one of two shapes, and a new one is held to the same standard rather than inventing
a third:

- **Push the check into the write method itself** — the `add_schema_version_unless_annotated`
  shape. The insert is the first write and therefore the statement that opens the transaction,
  so a prior read would sit in autocommit and reopen the race.
- **Guard optimistically on the contended datum** — the `set_asset_progress` shape. Pass
  `expected=` and raise `StaleWrite` when somebody moved it first.

## What is a column, what is a table, what is JSON

| Kind | Storage | Why |
| --- | --- | --- |
| Relations that get mutated element by element | Child table - `batch_asset`, `annotation_job_asset` | Membership and per-asset progress are edited one row at a time and queried from the asset side. `batch_asset.position` preserves order. |
| Immutable nested values | JSON column - `annotation_schema.classes`, `schema_draft.classes`, `annotation.geometry`, `annotation.attributes`, `release.split` | A schema version must rehydrate byte-identical, and nothing queries a single `LabelClass` in SQL. Child tables would only add ordering columns. |
| An immutable value too large for a row | The **blob store**, with the row keeping its hash - `release.manifest_hash`, `asset.thumbnail_hash`, `asset_depth.content_hash` | A release manifest lists every asset and every label; megabytes of it in a column would have to be read just to list a dataset's releases. Content-addressed, so it is verifiable and two identical releases share one document (identical includes the split recipe, which the manifest carries from version 13; the row keeps a copy as a cache, so `release.split` is a column over a fact the document also holds). See [releases.md](releases.md). A thumbnail is the same storage decision for a different reason: it is a *cache*, so the row keeps a pointer that may be NULL and losing the bytes costs only the time to render them again. A depth map is a third: its samples are an image's worth of `float32`, content-addressed so equal maps share one blob, and never deleted, so a release that froze one keeps it. |
| Timestamps | TEXT holding ISO-8601 **with offset** | SQLite's `DATETIME` storage drops the timezone. Domain timestamps are timezone-aware UTC and a naive value is rejected at construction. |

The store enables `PRAGMA foreign_keys = ON` on every connection. Most foreign keys cascade
on deletion. Ingest jobs and video import sessions use `ON DELETE SET NULL` for their batch
reference so that the record survives batch deletion. Deleting a batch also deletes the assets
nothing else uses, by a statement of its own rather than a cascade: see
[Deleting a batch](batches.md#deleting-a-batch).

## Connection posture

Three settings, and they are applied in two different places for one reason:

| Setting | Where | Why there |
| --- | --- | --- |
| `PRAGMA foreign_keys = ON` | every connection | Per connection, and SQLite forgets it on close. Reads nothing, writes nothing. |
| `PRAGMA busy_timeout = 5000` | every connection | Likewise per connection. Configurable: `SqliteMetadataStore(path, busy_timeout_ms=…)`. |
| `PRAGMA journal_mode = WAL` | `initialize()` only | **Switching to WAL writes the file header.** |

That last row is the interesting one. WAL is recorded in the database header and persists, so
it only ever needs setting once - but turning it on *grows an empty file to a full page*, and
`WorkspaceService.open` reads `format_version` before it has decided the file is a workspace
at all. A connect-time pragma would therefore leave a 4 KB mark on any stranger's file merely
inspected, breaking the invariant that **`open` creates nothing when it refuses**. For the same
reason `initialize()` reads the version stamp and refuses a file from a later VisionSet *before*
it touches the journal mode: reading changes nothing, so a too-new file still in
rollback-journal mode is refused unchanged. A too-new file already in WAL mode may carry
leftover `-wal` content, which the read itself checkpoints. Setting it
in `initialize()` puts it exactly where the caller has already established the file is ours to
write to, and re-running it there is how a workspace written before WAL converts on its next
open. It also has to sit outside the migration transaction: SQLite refuses to change journal
mode inside one.

The consequences for callers are in
[workspaces.md § Concurrency, plainly](workspaces.md#concurrency-plainly): readers never
block, writers are serialized and wait up to the timeout, and a wait that runs out is
`WorkspaceBusy`.

### No SQLAlchemy exception escapes

Every `DatabaseError` the engine raises goes through one function in the adapter, and the
order of its tests is the dispatch:

| SQLAlchemy raises | Becomes | Because |
| --- | --- | --- |
| `IntegrityError` | `ConstraintViolated` | A constraint refused the write. Ends the transaction. |
| `OperationalError` with a `SQLITE_BUSY` / `SQLITE_LOCKED` result code | `WorkspaceBusy` | Contention. Transient - retry. |
| `OperationalError` with a `SQLITE_FULL` result code | `WorkspaceDiskFull` | The disk is full. Nothing is damaged; free space, then repeat the operation. |
| `OperationalError` with a `SQLITE_READONLY` result code | `WorkspaceNotWritable` | The file or its directory refuses writes. Nothing is damaged; restore write access. |
| any other `DatabaseError`, including the rest of `OperationalError` | `WorkspaceCorrupt` | Cannot open the file, disk I/O error, not a database. Waiting will not fix it. |

Contention is told apart from damage by SQLite's **result code** (`sqlite_errorname`), not by
the wording of the message, so a reworded SQLite release cannot silently reroute a lock into
`WorkspaceCorrupt`. `WorkspaceCorrupt` is the widest of these deliberately: it is where
everything unusable-for-a-reason-you-cannot-wait-out lands. The two environmental failures
that have a remedy other than "look at the file" are split out, because sending a person with
a full disk to inspect a healthy database is the wrong instruction.

`CASCADE` is the rule because the child is normally *part of* the parent. `ingest_job.batch_id`
is the exception and states the other case: a run is a record of work done, not a child of the
batch it filled, so deleting the batch nulls the link rather than erasing the run. The same
argument applies to `asset.source_id` - a source is a receipt and an asset is data - except that
one is not a foreign key at all: SQLite spells a key added by `ALTER TABLE` inline on the column
while `create_all` spells one as a table constraint, the two texts differ, and `asset` is the one
table that could not be rebuilt to escape that (four cascading children, and rows that were
legitimately already there). It is documented on the column, and a future `SourceService.delete`
has to clear it by hand.

## Migrations and `format_version`

A workspace database carries two markers, written in the same transaction: `format_version` in
`_visionset_meta`, which every VisionSet build reads, and `alembic_version`, which only builds that
carry Alembic read. Opening a workspace upgrades it forward, in place, after a verified backup; see
[the upgrade, start to finish](#the-upgrade-start-to-finish). The schema has two histories:

- **The legacy chain**, a numbered `MIGRATIONS` list frozen at format 40. It still runs for a
  workspace written before the baseline revision and is never appended to or edited.
- **The Alembic revisions** under `src/visionset/kernel/adapters/revisions/`. The baseline revision
  maps to format 41 and builds exactly the schema the legacy chain ends at; every later schema or
  data change is one more revision, and each maps to one format.
  `508f68ab664a` (format 42) adds the [saved curation view](curation.md) tables
  `curation_view`, `curation_view_revision` (the spec and its evidence as JSON) and
  `curation_view_item`; each cascades from its parent, so a project's views go with it.
  `5e1b7c0d9a42` (format 43) adds the nullable `minimum_confidence` column to `inference_provenance`.
  `9c3f5a27e6d1` (format 44) adds the nullable JSON `coverage` column to `curation_view_revision`.
  `b7d20c4e81fa` (format 45) adds the nullable `pre_labeled_revision` column to
  `annotation_job_asset`, the digest an
  [undone acceptance](annotations.md#undoing-an-acceptance-returns-the-frame-to-review) is read against.
  `d41f6a0b93c7` (format 46) indexes `asset_id` on `batch_asset`, `annotation_job_asset` and
  `dataset_member`: deleting an asset looks for its rows in each, and without an index every deleted
  asset would scan all three.
  `e63a18c5f2d4` (format 47) changes no table: it rewrites an
  [unpaired surrogate](annotations.md#text-is-encodable-as-utf-8-on-every-surface) in label attributes,
  schema classes, schema drafts, ingest reports and capture parameters as a visible escape, such as
  `\ud800`.
  `e8a2c5d7f014` (format 48) adds `dataset_evidence_mark`, one row per dataset, and the triggers that
  move it in the same transaction as any write to what the dataset's analytics evidence is read from:
  membership, the assets' size, modality and content, labels, review progress and frame occurrences.
  `b4f7d92c60ae` (format 49) adds `ingest_input`, one row per item an ingest job or a video import
  read, with its name, its position, whether it was new, reused or repeated, and the asset it became.
  A `CHECK` gives each row exactly one owner, whose deletion takes the row; deleting the asset only
  clears `asset_id`. It backfills nothing: which items an earlier run read was never recorded, so such
  a run is reported as unknown.
  `c9d2e61b7f35` (format 50) adds `worked_in_deleted_batch`, one row per asset a deleted
  batch began with labels and was worked on, with the batch's id and name and when. Beside an asset
  with no label it is evidence that the asset was
  [emptied](datasets.md#a-member-emptied-and-never-settled). `batch_id` is no foreign key, since that batch
  is gone; deleting the asset takes the row. It backfills nothing. It also widens the evidence
  triggers to what that rule reads: this table, when a job row was touched, and a batch being
  completed.

Alembic is a library inside the persistence adapter. There is no `alembic.ini` and no `env.py`,
and no VisionSet surface exposes or documents an Alembic command. SQLite is the only supported
runtime in 0.4.1; see [Dialect boundary](#dialect-boundary) and the
[SQLite boundary](architecture/backend/sqlite-boundary.md). The contract is the decision record
[A workspace database has one revision and one format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md).

The frozen legacy list:

```python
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
    Migration(version=20, name="retire_partial_ingest_failures", upgrade=...),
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
FORMAT_VERSION: int = MIGRATIONS[-1].version  # 40
```

**Generation 1 is the baseline, and the thirty-nine entries after it are ordinary migrations.** An
earlier numbering got this schema to its present shape before 0.0.1b3 and was collapsed into
generation 1: `_tables.py` **is** generation 1, a fresh database is created directly at it, and
the three rules below are in force for every entry appended after it. 0.0.1b1 and 0.0.1b2 were
released on that earlier numbering and stamp its generation 12, which is not this chain's 12.
Opening one converts it: a file stamped 12 that has neither `asset.ingested_at` nor the tables
this chain had by its own 12 is checked for damage, required to hold exactly the tables and
columns those builds wrote, given the four nullable columns that numbering added on its way to
generation 1 (`asset.ingested_at`, `annotation_schema.description`, `annotation_schema.created_at`
and `source.display_name`, none backfilled), and then migrated from generation 1 like any other file, with its rows, ids and
blob names checked again before the stamp is written in the same transaction. A file that fails
SQLite's quick check or a foreign key is `WorkspaceCorrupt`; one whose tables differ from what
those builds wrote is `WorkspaceSchemaMismatch`, its message listing what is missing and what
would not be carried; a conversion that lost a row, an id or a blob name is
`WorkspaceSchemaMismatch` too. Each leaves the file exactly as it was.

**A column-adding migration must also be undone in `_at_generation_one`**, the helper in
`tests/kernel/test_migrations.py` that builds an old-looking file. The failure is the silent
kind: a column left in place makes its own migration find the column already there and return
early, so `test_a_fresh_database_and_a_migrated_one_have_the_same_schema` compares a file
against itself and passes while proving nothing. The table-creating migrations - 4, 6, 10 and 17 -
are the standing exception: dropping a whole table in the helper would exercise SQLite rather
than this module.

**A migration cannot always backfill what it adds, and saying which is which is part of adding
one.** Migration 3 could attribute an annotation because the file already recorded enough to
answer it; migration 7 cannot fill in a connection's model family at all, because that answer
lives in a model cache the kernel is forbidden to reach. Migration 11 cannot fill in a
connection's provider either, and the reason differs in a way worth keeping straight: the family
existed and could not be read from here, while the provider did not exist to be read - writing
whichever driver happens to serve that family today would record a decision nobody made, on rows
created before the question was asked. Migrations 12 and 13 add columns no existing row could
have a value for - a failed job's error code was never recorded, and no connection could have
named a credential variable before the column existed - so NULL is simply the truth, and
migration 14 likewise leaves a project's creation date NULL because nothing on disk recorded
one. Migration 15 is the other shape: a connection's origin *is* implied by what the row
already holds - the only local path ever fetched from the hub, an endpoint is somebody's own -
so it backfills from the kind with the domain's own rule rather than leaving NULL to mean
something a fresh row would never mean. Where the value is unknowable here, the
column arrives NULL and something outside the kernel fills it in later - and the column's own
docstring says which, so a reader does not mistake an honest absence for a forgotten step.
Migration 16 adds no column at all: it reshapes the source-origin index to carry the
canonical-ranges term, and backfills nothing — a row written before ranges existed has no
`$.ranges` key, which the new index reads as the same `''` a whole-clip selection stores.
Migration 17 creates the `preprocessing_recipes` table whole and backfills nothing: no recipe
existed before it, and an export that applied none is what every earlier export was.
Migration 21 appends a nullable JSON `calibration` column to `source` and to `asset`, and
backfills nothing: no calibration could be stated before it. Neither column is a term of the
source-origin index - see [sources.md](sources.md#camera-calibration).
Migration 22 appends a nullable `frame` column to `source` and a nullable JSON `point_cloud`
column to `asset`, and backfills nothing: no point-cloud source or asset existed before it, so
every existing row is an image directory, a clip or an image, for which NULL is the truth.
Migration 23 appends a nullable `group_label` column to `asset` and backfills nothing: no
import wrote a group before it, and the label is provenance written at first arrival, so an
asset imported earlier keeps NULL even when the same bytes are imported again - see
[releases.md](releases.md#the-split-recipe).
Migration 24 creates the `frame_occurrence` table and backfills one occurrence per asset whose
recorded origin is a position in a `video` source, from `source_id` and `frame_index`. That is the
first-seen origin only: a position whose bytes deduplicated onto an earlier asset was never
recorded, so a clip imported before it may hold fewer occurrences than frames it extracted, and the
migration does not invent the missing ones. Decomposed animations in an image directory are not a
sequence and get none - see [ingest.md](ingest.md#identity-is-content-origin-is-provenance).
Migration 25 creates `track` and `track_observation` whole and backfills nothing: no track existed
before it. Every key of an observation cascades - from its track, its occurrence and its annotation -
so `annotation` and `frame_occurrence` join `asset` as tables a later migration may not rebuild
without counting those rows first - see [annotations.md](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks).
Migration 26 lets `frame_occurrence.timestamp` be NULL, timing a source never recorded. SQLite
cannot relax `NOT NULL` in place, so it copies every `frame_occurrence` and `track_observation` row
into temporary tables, drops and recreates both tables from `_tables.py`, and copies the rows back,
so the rebuild cascades nothing. Only declared columns are copied, so before any legacy step runs on
a file stamped below 26 the bridge compares whichever of the two tables it
holds, and any trigger on them, with the schema this migration expects, and refuses a difference with
`WorkspaceSchemaMismatch`. A declared index that is only absent, which an interrupted upgrade leaves,
is not refused there: the rebuild creates it. When `timestamp` is already nullable nothing is rebuilt,
and the comparison after the legacy steps refuses the absent index. Pending migrations run inside an explicit `BEGIN`, because pysqlite
opens a transaction only before DML: without it a failure after the drops would have left the file
without its tables, and now it rolls the whole generation back. It rewrites no value: a `0` an earlier CVAT import gave a frame cannot be told
from a recorded one, so it stays `0`.
Migration 27 appends a nullable `group_label` column to `ingest_job` and backfills nothing: no
run could declare a capture group before it, so NULL is the truth for every existing row. It is
the group a run writes onto the assets it creates - see
[sources.md](sources.md#declaring-a-capture-group).
Migration 28 does the same for `video_import`: a clip import can declare its frames one capture group,
the session holds the label until commit, and NULL is the truth for every older session.
Migration 29 appends a nullable `unreviewed_asset_count` to `release`, the read cache of a
manifest's consent record ([releases.md](releases.md#the-manifests-own-format-version)). It
backfills nothing: no manifest could record consent before it, so NULL, read as 0, is the truth
for every existing release.
Migration 30 appends a nullable `began_labeled` to `annotation_job_asset`: whether the asset
carried any annotation when the job was cut over it, written once by the insert at approval and
never updated. The release guard compares it with the asset's labels at publish
([datasets.md](datasets.md#a-member-emptied-under-open-work)). It backfills nothing: annotations are
deleted outright, so an existing row cannot say what its asset began with, and NULL is read as no
evidence.
Migration 31 appends a nullable `bulk_confirmed` to `annotation_job_asset`: 1 when a bulk
confirmation of the job's pre-labeled frames set the row's progress, written inside the same guarded
update as the move and cleared by the next move
([jobs.md](jobs.md#confirming-a-jobs-pre-labeled-frames-in-bulk)). It backfills nothing: no bulk
confirmation existed before it, so NULL, read as a move on the one frame, is the truth for every
existing row.
Migration 32 adds nothing and removes the NaN and infinite numbers the domain now refuses
([annotations.md](annotations.md#a-number-is-finite-on-every-surface)), because a stored one would
fail validation on every read. No finite value is the one meant, so nothing is repaired: an
annotation whose geometry holds one is deleted, with its track observation; a non-finite attribute
value is dropped from its annotation; and a non-finite attribute default in a schema version or
draft becomes no default.
Migration 33 creates `inference_provenance` whole and appends a nullable `inference_id` to
`annotation`, naming the row that says how a model made the label - model id, revision, task,
prompt kind and driver ([annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services)).
A row's id is a UUIDv5 of its content, so writing one is an insert-or-ignore and every label made
the same way shares it; rows are never deleted. `inference_id` is not a foreign key, for
`job_id`'s reason. It backfills nothing: an older label recorded `model_ref` and `confidence`
and nothing else, so NULL, read as not recorded, is the truth for every existing row, and
`model_ref` is left exactly as it was. Release manifests do not carry the record, so it moves no
manifest hash and no release verification.
Migration 34 appends a `components` column to `inference_provenance`, holding the ordered
stages of a composite label as JSON ([annotations.md](annotations.md#provenance-is-the-models-own-rule-not-the-services)).
It is additive: an existing row keeps its id and reads as no stages, a single-model row written
afterwards keeps the id it always had, and only a composite record gets an id that includes its
stages.
Migration 35 creates the partial unique index `uq_job_live_pre_label` over the annotation job named
in the payload of every `queued` or `running` `annotation.pre_label` row, so a job holds at most
one live pre-label run
([background-jobs.md](architecture/backend/jobs.md#one-live-pre-label-run-per-job)).
A file may already hold two live rows for one job, since an inline run never joined one; per job
the oldest `running` row stands (else the oldest `queued` one) and each other live row is settled
with a reason, a `queued` one `cancelled` and a `running` one `failed`. Nothing else is rewritten,
and a second pass is a no-op.
Migration 36 creates `asset_depth` whole and backfills nothing: no earlier generation stored a
depth map. A row is the descriptor of an image asset's one depth map, keyed by the asset and
cascading from it, and its `content_hash` names the samples in the blob store, so a workspace
verify and a backup count that blob as referenced
([the storage layout](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#storage-layout-decided-in-1714)).
Migration 37 adds `asset_depth.origin`, `NOT NULL`, and backfills it from `source`, the only
evidence an existing row has: a source of the shape depth estimation wrote, `<model_id>@<40 hex
digits>`, is `estimated`, and every other row `imported`, since nothing on disk says a map was
measured. It backfills only when it adds the column, so a second pass never reads a recorded
origin over. It also adds `release.excluded_estimated_depth_count`, the read cache of a manifest's
`excluded_estimated_depth`, with nothing to backfill: no earlier publish could leave a map out, so
NULL reads as 0
([origin](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#origin-decided-in-1792)).
Migration 38 appends a nullable JSON `annotation.derivation`: how a label accepted from a proposal
was derived - its kind, proposal, occurrence, seeds and their revisions, algorithm and
configuration
([annotations.md](annotations.md#an-accepted-proposal-says-what-it-was-derived-from)). One record
per label, so it is stored inline rather than shared like `inference_id`. It backfills nothing:
the seeds and configuration a label was derived with were never stored, so NULL, read as not
recorded, is the truth for every existing row, and no release manifest carries it.
Migration 39 creates `asset_embedding` whole and backfills nothing: no earlier generation stored an
embedding. A row is the descriptor of one stored vector of an asset or of a region of it, identified
by `(key, asset_id)` and cascading from the asset (within one project an asset's content hash is
unique, so two assets share a key only across projects), with the optional `annotation_id` and
`occurrence_id` of a region, the model's id, revision and preprocessing hash, the dimension, and a
`content_hash` that names the vector in the blob store, so a workspace verify and a backup count
that blob as referenced. A row does not record the region extraction rule its key was computed
under; staleness is judged by recomputing keys, so a moved box or a changed rule leaves a row stale
without any column changing. Rows are only ever added: a vector whose key stops matching is stale
and stays listed
([the decision](architecture/decisions/dataset-embeddings-are-server-side-vectors-keyed-by-content.md)).
Migration 40 creates `class_example_bank_entry` whole and backfills nothing: no earlier generation
kept a bank. A row is one entry of the bank of `(project_id, schema_version, label_class)`, identified
by those, the polarity, the occurrence and an `entry_key` (a positive's annotation id, a negative's
revision), and cascading from the project only. `occurrence_id`, `asset_id` and `annotation_id` have
no foreign key, so a deleted label or frame leaves its entry to be reported stale. The row holds the
example's source, position, geometry and revision, the asset content hash and the embedding key and
model identity of a positive's region; no vector and no blob, so a workspace verify counts no blob
for it and a backup carries it inside the database
([the decision](architecture/decisions/a-class-example-bank-holds-references-never-copies.md)).

**There are no downgrade paths, deliberately.** Nothing walks a file backwards, in the legacy
chain or in the revisions, and an older build refuses a file a newer one migrated
(`WORKSPACE_FORMAT_TOO_NEW`, see [Recovering a workspace](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)).
The way back is the pre-migration backup.

### The upgrade, start to finish

Any surface that opens a workspace - the CLI, the server, MCP, the SDK - runs
`WorkspaceService.open`, and an open is the only thing that upgrades a workspace; there is no
separate upgrade command. A workspace is upgraded when its markers say it is behind this build's
head: a file stamped by a release before the Alembic baseline (`format_version` at or below the
legacy chain's last, with no `alembic_version` table) or one at an earlier revision. A fresh
`init` creates the head directly, running every revision from the baseline in one transaction.
A workspace already at the head is not touched beyond the journal mode, so a second open does no
work and takes no backup.

```mermaid
flowchart TD
    start[open] --> classify["classify both markers<br/>one read-only snapshot"]
    classify -->|"too new, unknown revision,<br/>markers disagree, not one workspace row"| refused["refused: nothing written,<br/>no backup"]
    classify -->|at the head| head["compare the schema with the head's<br/>set WAL, the only write"] --> done
    classify -->|behind the head| rehearse["rehearse the whole upgrade<br/>on a copy outside the workspace"]
    rehearse -->|fails| refused
    rehearse -->|passes| lock["writer exclusion:<br/>nothing else may have it open"]
    lock -->|busy| refused
    lock --> backup["verified backup into backups/"]
    backup -->|fails| refused
    backup --> txn["BEGIN IMMEDIATE, re-read the markers"]
    txn -->|changed since classified| rollback
    txn --> kind{"which file?"}
    kind -->|"legacy: no alembic_version"| legacy["pending legacy steps,<br/>then the bridge stamps the baseline revision"]
    kind -->|"managed: behind"| revs
    legacy --> revs["revisions above the baseline,<br/>both markers written"]
    revs --> check["compare the schema with the head's"]
    check -->|a gap| rollback["roll back: old markers,<br/>backup kept"]
    revs -->|a step fails| rollback
    check -->|matches| commit[COMMIT] --> done[opened at the head]
    rollback --> retry["raised; the next open starts again,<br/>or restore the backup"]
```

The two markers move together. Both are written inside the upgrade transaction, so a file is at
its old markers or at the head, never between; the stamp is checked by the schema comparison
before `COMMIT`, not trusted ([the stamp is a claim](#the-stamp-is-a-claim-and-it-is-checked)).
The rehearsal and the backup come before the first write to the workspace, so every refusal
above them leaves it exactly as it was. The steps are drawn against the files they touch in
[workspaces.md](workspaces.md#what-open-writes-and-in-what-order), and what to do about each
refusal is in [Recovering a workspace](recovery.md#when-open-refuses).

### The backup before a migration

Without a downgrade path, the way back from a migration is a copy of the file from before it.
`WorkspaceService.open` takes one: when the file is behind the head - an upgrade, not a fresh file
and not a current one - it writes a backup into
`backups/pre-migration-v<old>-to-v<new>-<UTC time>-<suffix>/` **before** `initialize()` runs, under
the writer exclusion (`MetadataStore.writer_exclusion()`), which refuses `WorkspaceBusy` while
anything else has the workspace open and re-reads the markers it classified. What that exclusion
can and cannot see is under
[Concurrency, plainly](workspaces.md#concurrency-plainly).

**The migration is rehearsed before the backup.** `MetadataStore.check_upgrade()` copies the
database and its write-ahead log, under a read lock and the store's busy timeout, into a
temporary directory outside the workspace (`visionset-upgrade-check-*` in the system's temporary
directory), runs `initialize()` on the copy and deletes it. A file the markers already refuse -
too new, inconsistent, or without exactly one `workspace` row - is refused by
`check_upgrade()` before that, from one read-only snapshot. Once the schema is known to
be right, `check_upgrade()` also reads that row - in the file at the head, on the upgraded copy
otherwise - and refuses one it cannot read with `WorkspaceCorrupt`. Whatever the real migration would
raise - `WorkspaceSchemaMismatch`, `WorkspaceCorrupt` for a damaged 0.0.1b1 or 0.0.1b2 file,
`WorkspaceBusy` - is raised there, so a workspace this build cannot upgrade is refused before
anything is written to it, and retrying such an open never fills `backups/`. The copy needs room
in the temporary directory; without it the open is refused with `WorkspaceDiskFull` naming that
directory, not the workspace's disk. The sequence is drawn in
[workspaces.md](workspaces.md#what-open-writes-and-in-what-order).

The backup itself is an ordinary one (see
[workspaces.md](workspaces.md#backup-verify-and-restore)): a snapshot of `visionset.db`, `blobs/`
and `exports/`, and a manifest, with `uploads/`, a pre-release `models/` directory, `.ui-session`, `derived/`, writer temporaries and
`backups/` itself left out. Blobs and published exports are hard-linked rather than copied where
the file system allows, falling back to a copy across devices, because neither is ever rewritten in
place and copying them before every upgrade would make an upgrade cost the size of the dataset. The
database snapshot is the one full copy. The `<suffix>` keeps two opens in the same second apart.

If the backup fails - a full disk, a refused write, a database that fails its quick check, a
symbolic link under `blobs/` or `exports/` - `open` raises that error, its message saying the
backup before the migration failed, and the migration does not run: the workspace is left at its old
generation, untouched, rather than upgraded without a way back. These backups are never deleted
automatically. To go back, `visionset workspace restore` the backup into a fresh directory; the
restored workspace holds the markers it had before, so the build that wrote it opens it as it is
and this build upgrades it again, after another backup
([Rolling an upgrade back](recovery.md#rolling-an-upgrade-back)).

`initialize()` classifies the file from both markers - `alembic_version` and `_visionset_meta` -
in one read-only snapshot, and only then writes:

| The file | What happens |
| --- | --- |
| table-less | WAL; then one transaction under `BEGIN IMMEDIATE` that requires the file still table-less (else `WorkspaceAlreadyExists`), creates every revision from the baseline and stamps both markers |
| at the head | the schema is compared with the head's, read-only; then WAL - nothing else is written, `initialize()` is idempotent |
| behind the head | WAL; then one transaction under `BEGIN IMMEDIATE` in exclusive locking mode: the markers read again, the pending legacy steps after a 0.0.1b1 or 0.0.1b2 file is converted, the bridge that stamps the baseline revision, the revisions above it, the schema compared with the head's, `COMMIT` |
| behind, and a legacy step finds a table or declared column missing | `WorkspaceSchemaMismatch` naming the step and what is missing; the transaction rolls back and the file keeps both of its old markers |
| markers different from the ones `check_upgrade()` classified, or another connection holding the file | `WorkspaceBusy`, nothing written; markers already at the head under the lock commit nothing and open |
| a legacy schema that differs from the frozen one after its steps, or, in a file stamped below 26, before them in a table migration 26 rebuilds | `WorkspaceSchemaMismatch` naming the first difference; the transaction rolls back. `visionset workspace check` lists them all, and [`workspace recover`](recovery.md#a-workspace-whose-schema-drifted) may write a repaired copy |
| refused by its markers | `WorkspaceFormatTooNew`, `WorkspaceSchemaMismatch` or `WorkspaceCorrupt` before any write - upgrades only run forward |
| not a readable database | `WorkspaceCorrupt` |

WAL is set outside the transaction because SQLite refuses to change the journal mode inside one;
the reason for WAL is under [Connection posture](#connection-posture). Alembic's own `INFO`
bookkeeping is silenced while these transactions run, so it never reaches a surface's output.

### The stamp is a claim, and it is checked

Every row of that table rests on one rule: **a schema change arrives with a version to go
with it.** Nothing enforces the rule, so a column added to `_tables.py` without a migration
beside it leaves every already-stamped workspace short of it while the stamp still reads
current — which means the second row above, "nothing", would also be what a file that
missed a column gets. `create_all` will not repair it: it creates missing
*tables*, leaves an existing one exactly as it found it, and in any case only runs while
something is pending, which on an already-stamped file is nothing. The file opens as
current and the first statement naming the absent column fails inside a request.

That happened ([#277](https://github.com/Robomous/VisionSet/issues/277)): a workspace
missing `source.display_name` opened cleanly and answered **500 `WORKSPACE_CORRUPT`** -
opaque, from three unrelated routes, with the cause only in the server's log.

So `initialize()` compares the reflected schema against `Base.metadata` and raises
**`WorkspaceSchemaMismatch`** naming the first missing table or column. Three things about it
are deliberate:

- **Only *missing* is a mismatch.** A file holding more than `_tables` declares was written
  by a later build; nothing here selects a column it does not name, so the extra one is
  inert, and the version stamp is what is supposed to catch that direction anyway.
- **It is not a `WorkspaceCorrupt`.** Nothing is damaged - this is a valid database of a
  different generation, and "corrupt" sends the reader to look at their disk.
- **It runs where a refusal writes nothing.** At the head it runs read-only, before the
  journal mode is set. On a file being created or upgraded it runs inside the transaction,
  before `COMMIT`, so a gap rolls back both markers with the schema change instead of leaving
  a file stamped at the head without the head's tables.

It runs on every open, fresh ones included, which is what makes a disagreement between
reflection and `_tables` fail one named test rather than every workspace this build creates.

### The frozen legacy chain

The `Migration` list is frozen at format 40. No entry is appended and none is edited - a
workspace already stamped at a version never runs it again. Every schema change after that is
an Alembic revision after the baseline revision, which maps to format 41 and builds exactly the
schema the frozen chain ends at; the decision record
[A workspace database has one revision and one format](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md)
is the contract. Opening a workspace behind the head runs whatever legacy steps are pending, the
bridge that stamps the baseline revision, and the revisions above it, in one transaction; a new
workspace runs the revisions alone. `FORMAT_VERSION` - L, the frozen chain's last format, not the
head's - is derived from the list, so it cannot drift.

The legacy migrations build their schema from `_legacy_tables`, a frozen copy of what
`_tables` declared at format 40, never from `_tables` itself; a test pins the DDL that copy
compiles to, and an import contract keeps the chain away from `_tables` and the mappers.

Four rules governed every entry after the baseline while the chain grew, and none of them
applies to the baseline itself. They are written down here because they explain the code that
stays:

**It must be idempotent.** Migration 1 is `create_all` of the whole frozen metadata, so a
fresh database already holds what every later migration adds. A later migration exists only
for already-stamped databases, and yet it still runs against the fresh one that already
carries its change. Each one shares the one schema object with `_legacy_tables` rather than
repeating the DDL - `checkfirst=True` on a `Table` or an `Index`, an inspector check for a
column (SQLite has no `ADD COLUMN IF NOT EXISTS`), and `CreateColumn` / `CreateIndex` to
compile the DDL from the object itself.

**SQLAlchemy cannot reflect a partial or expression-based index**, so `checkfirst` reports
one absent and re-issues a `CREATE` that then fails on every fresh database. Those ask
SQLite instead, via `CreateIndex(index, if_not_exists=True)`. Two indexes here are in that
category: `uq_source_project_kind_path_fps_ranges_scale` (its expression terms are
`json_extract`/`coalesce` expressions over `video`) and
`uq_annotation_asset_classification` (partial, on the tag geometry).

**A column arriving by `ALTER` is declared last on its row class**, because SQLite appends
it. Anywhere else, the `create_all` path and the migration path emit different
`CREATE TABLE` text and a workspace's schema depends on when it was created. A `NOT NULL`
column added this way also needs a `server_default`, because SQLite refuses to add one
without a value for the rows already there - `annotation_job_asset.position`,
`annotation.attributes` and `ingest_job.processed` carry one for that reason and keep it.

**A column carrying a foreign key cannot arrive by `ALTER` at all.** SQLite spells an added
key inline on the column; `create_all` spells one as a table constraint; the two texts
differ. Such a column needs a table rebuild - and under `PRAGMA foreign_keys = ON`, which
this store sets on every connection, `DROP TABLE` runs an implicit `DELETE` that cascades
to children **silently, without raising**. So a rebuild has to count the children first,
and a rebuild of a populated table must preserve its rows and all dependent rows. Migration 26
illustrates how to copy and restore both a table and its dependent rows in one transaction. `asset` is the standing example
of the second case: four `ON DELETE CASCADE` children and data nobody may lose, which is
why `asset.source_id` is the one reference in this schema that is not a foreign key.

`format_version` here is the *database* generation. Validating the on-disk workspace layout
around it - directories, the blob-store root, what makes a directory a workspace at all -
belongs to `WorkspaceService`; see [workspaces.md](workspaces.md).

### Changing the schema after the baseline

Every schema change after the baseline is a revision file in
`src/visionset/kernel/adapters/revisions/`, one row in `FORMATS` beside it, and a matching change
to `_tables`. `uv run python scripts/check_revisions.py` is the gate; CI runs it in the `python`
job, `scripts/check.sh python` runs it locally, and `tests/scripts/test_check_revisions.py` breaks
each rule on a real copy of the chain. It reads the files and never edits one.

| It fails on | How |
| --- | --- |
| More than one head, a merge revision, a second root, a cycle | The revision graph is read from each file's literal `revision` and `down_revision`. The chain is linear, so two revisions written in parallel are resolved by re-parenting the one merged second, never by a merge revision. |
| A missing ancestor, an id declared twice | A `down_revision` no file declares names the file and the id; a deleted parent leaves its child dangling. |
| A format table that is not total, in chain order, one above the legacy chain's last format and rising by one | `FORMATS` against the revision files and `MIGRATIONS[-1].version`. |
| An edited, renamed or removed recorded revision, or a revision with no manifest entry | `scripts/released_revisions.json` records each revision's file name and SHA-256. Line endings and trailing whitespace are normalised away; indentation and every other character count. |
| Schema drift | The chain is run from an empty file and compared with `_tables`, in the two layers below. |

**Every revision is recorded, and a recorded one is frozen.** The gate fails on a revision file
with no entry in `scripts/released_revisions.json`, so the pull request that adds a revision
records it in the same change with `uv run python scripts/check_revisions.py --record <id>`
(a revision still in review is re-recorded by deleting its own entry from that same
uncommitted change; nothing already on `main` can be). `--record` only appends: a recorded id
whose text changed is refused. Editing a merged revision and its hash together would defeat the
check, so CI also runs `--against <base commit>`, which fails when an entry the base commit
recorded was removed or changed in the pull request. A base with no manifest is held to the
revision files it contains, hashed as they are, so the change that introduced the manifest could
not rewrite the baseline either. The hash ignores line endings and trailing whitespace on each
line, which includes trailing whitespace inside a triple-quoted string.

**Schema drift is compared twice, because SQLite hides things from reflection.** The first layer
is Alembic's own autogenerate comparison over reflection, with type and server-default
comparison on, and its differences read as operations (`remove_table`, `add_column`). The second
compares the `CREATE` text SQLite stores for every object, whitespace collapsed, against a file
built from `_tables` with `create_all`; nothing in it depends on what reflection can show. The
only objects excluded are Alembic's own `alembic_version` table and its key, named in the
script. These are the reflection gaps, each held by a test that builds the difference, shows
reflection silent and shows the stored text failing:

- an expression index, which reflection skips with a warning;
- the `WHERE` predicate of a partial index;
- a `CHECK` constraint, which autogenerate never compares;
- an unnamed constraint, which has no name to match on;
- a type spelling inside one affinity, such as `VARCHAR(30)` against `VARCHAR`.

A server default is not a gap: both layers see it. A comparison that depends on column order is
deliberate, so a column added by `ALTER` is declared last on its row class in `_tables`.

**Reviewed autogeneration.** There is no `alembic.ini` and no `env.py`, so there is no
`alembic revision --autogenerate`. Change `_tables`, run the gate, and read the
autogenerate differences it prints as a draft of the revision. Write the revision by hand from
that draft, as explicit `op` calls or SQL that pin the schema, importing nothing from
`visionset` (a rule `tests/architecture/test_revision_sources.py` holds), then run the gate again
until it is silent. A reviewer reads the revision, not the draft: SQLite cannot alter most
things in place, and a generated rebuild of a populated table does not count the children
`ON DELETE CASCADE` would delete.

**A table rename is a table rebuild.** `ALTER TABLE ... RENAME` makes SQLite rewrite the stored
`CREATE` text with quoted names, which no `_tables` declaration produces, so the stored-text
layer would stay red for good. Create the new table, copy the rows, drop the old one, counting
what `ON DELETE CASCADE` would remove first.

**Data migrations** are statements in the revision, inside the transaction the caller already
holds: no `commit`, no `PRAGMA`, no `batch_alter_table` without `copy_from`. The drift gate sees
schema only, so a data migration needs its own test: a database at the previous revision
holding rows, upgraded, then read back. Count what a rebuild would cascade away before it runs.

**Concurrent revision branches.** Two pull requests that each add a revision on the current head
are two heads once the second meets the first, and the gate fails with both named. The second to
merge rebases: set its `down_revision` to the head now on `main`, move its `FORMATS` row after
the first, and run the gate. No merge revision is written.

The `wheel` job installs the built wheel and runs `tests/packaging`, which includes
`test_installed_revision_chain.py`: the installed package's chain is upgraded from an empty file,
its revision files are checked against the manifest and its schema against `_tables`.

### Verifying released workspaces and recovery

The v0.1.0, v0.2.0 and v0.3.1 fixtures are populated workspaces: assets, annotations, a published
release and its blobs. Each is upgraded to the head and judged by what is left on disk, read with
the standard library: both version markers (the Alembic stamp and `format_version`), every row the
upgrade was not meant to change, every blob's hash, and the schema's constraints (DDL, foreign
keys and indexes) against a workspace `init` created.

```sh
# the kernel matrix: upgrade, fresh creation, repeated open, write, restore, interrupted upgrade, folds and history
uv run pytest tests/kernel/test_workspace_upgrade.py tests/kernel/test_workspace_upgrade_history.py tests/kernel/test_workspace_activation.py -q

# the installed wheel: the same invariants through the packaged interpreter, opt-in
bash scripts/build_dist.sh && VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging/test_installed_released_workspaces.py -q
```

To test a wheel built another way, name it: `VISIONSET_WHEEL=/path/to/visionset-<version>-py3-none-any.whl`
in place of `VISIONSET_REQUIRE_WHEEL=1`.

The kernel matrix fails an upgrade at the backup, a legacy step, the baseline stamp, the
`alembic_version` write, the `format_version` write and the schema check. After each, the
original rows, blobs and markers are intact, a backup that restores exists where one was due, and
a retry upgrades once. The wheel test checks that a second open takes no further backup and that
the backup restores the released workspace, rows and blobs equal, before upgrading it again.

Known limits. The runtime schema check (`_refuse_a_gap`) looks only for missing tables and
columns, so a revision that omits an index or a uniqueness rule is caught by this matrix's
constraint comparison and nowhere at runtime. The fixtures carry no `CHECK` constraints and leave
several tables empty (9 in v0.1.0, 11 in v0.2.0), so those tables are compared by schema alone.

### What the tests still guard

`tests/kernel/test_migrations.py` kept the machinery and dropped the per-generation cases.
What remains is what the frozen chain is still judged against:

- `_schema()`, which normalizes every `CREATE` statement SQLite has on file. This is the
  comparison that caught a column declared in the wrong position, and it is the piece that
  would otherwise be rewritten from memory under time pressure.
- `test_two_fresh_databases_have_the_same_schema`, the determinism half, and
  `test_a_fresh_database_and_a_migrated_one_have_the_same_schema` beside it, which builds a
  generation-one file with `_at_generation_one` and migrates it forward to compare.
- `test_running_every_migration_again_changes_nothing`, which covers the baseline
  rather than starting at `MIGRATIONS[1:]`.
- `test_the_baseline_carries_each_uniqueness_index`, because a service-level uniqueness
  rule with no index under it is a wish, and nothing else asserts the indexes exist.
- `test_the_newest_columns_are_declared_last_on_their_row_class`, which pins the declared
  tail of `annotation_schema` so that the first migration to append a column there has a
  recorded order to extend rather than a schema only ever compared to itself.

## Dialect boundary

The database engine is chosen in one place, the private module
[`kernel/adapters/_dialect.py`](../../src/visionset/kernel/adapters/_dialect.py).
`SqliteMetadataStore` builds its URL and asks that module to admit it **before** it creates the
parent directory and before `create_engine`, which imports the driver. A refused engine
therefore leaves no directory, no file and no imported driver behind. Selection reads the URL
string alone. The refusal is an adapter-level `NotImplementedError` that no surface reaches,
because the only URL the store builds is a SQLite one.

SQLite is the only supported runtime in 0.4.1. PostgreSQL and MySQL support, their drivers, and
moving data between engines are out of scope; the boundary only says where a second engine would
plug in and what it would have to provide:

- **Transactional DDL.** A hard condition of the
  [revision and format contract](architecture/decisions/a-workspace-database-has-one-revision-and-one-format.md):
  an interrupted upgrade must roll back. MySQL commits DDL implicitly and can never meet it, so
  it is refused outright; so is any dialect record without transactional DDL.
- **A write lock equivalent to `BEGIN IMMEDIATE`**, which `hold_writes` and the marker re-check
  rely on, and **snapshot reads** for `read_snapshot`.
- **Foreign keys always enforced**, with no per-connection switch to forget.
- **Partial and expression indexes**, **JSON path functions** and an **upsert vocabulary**.
- **Explicit ordering keys** in place of SQLite's `rowid`.
- **Error translation by SQLSTATE** instead of SQLite's error names.
- **Mappings for UUIDs, timestamps and booleans**, which SQLite stores as text and integers.
- **Catalog reads** in place of `sqlite_master` and `PRAGMA`.
- **No file lifecycle.** Backup, the upgrade rehearsal on a copy, WAL and its sidecar files all
  assume the database is one file; a server engine needs its own answer to each.

The [SQLite boundary](architecture/backend/sqlite-boundary.md) page inventories the SQLite-specific
constructs inside the adapters, the few that leak outside them, and the equivalents a second
engine has not answered.

A connection option - a URL, credentials, a server address - would be a separate decision about
the public surface, not part of this boundary. Note that `SqliteMetadataStore.engine` is public
and exposes the SQLAlchemy engine; this boundary does not change that.

## When a write fails: disk full and permissions

Both failures leave the workspace undamaged, and neither is `WORKSPACE_CORRUPT`.

**`WORKSPACE_DISK_FULL`** - the disk holding the workspace has no space left. The write that hit
it was abandoned: a database write is rolled back, and a half-written blob, export or upload is
removed rather than published. To recover, free space on that disk (or move the workspace to a
larger one while the server is stopped), then repeat the operation. A job that ran into it ends
`failed` with this message and code; run it again afterwards. Nothing needs repairing, and
nothing should be deleted from `blobs/`, which is the data.

**`WORKSPACE_NOT_WRITABLE`** - the operating system refused a write: a permission error, or a
read-only file system. The message names the part of the workspace that refused (database, blob
store, exports or uploads) and never a path. Make sure the user running VisionSet owns the
workspace directory and everything under it, and that its volume is not mounted read-only, then
repeat the operation.

Two limits on the classification. A quota failure (`EDQUOT`) on the database file surfaces from
SQLite as `SQLITE_IOERR_WRITE` and still lands as `WORKSPACE_CORRUPT`; `ENOSPC` is recognised on
all the file seams. And under an export inside the workspace, an `OSError` raised by the format
plugin itself is attributed to the workspace, since the kernel cannot tell the plugin's own
file access from the export's.

Both are published over REST as `500` with their real message, because the message is the
remedy; the CLI prints it as its one-line error and exits 1, and MCP returns it in the error
envelope under the same code.

## Temporary files a killed process leaves behind

A blob is written to a temp file in `blobs/` and renamed into place; an export is built under
`exports/<release_id>/.tmp-*`. A process killed mid-write leaves those temporaries behind.
`visionset server` removes them when it starts: only entries whose names are exactly what those
writers create (`blobs/.put-*`, the older `blobs/tmp*`, and `.tmp-<format>-<token>`,
`.tmp-<format>-<token>.zip` and `.tmp-<format>-<token>.old` under `exports/<release_id>/`, and an
upload's `uploads/.staging-<32 hex>` and `uploads/.parts-<32 hex>`), and
only when nothing inside has changed for 24 hours (the later of modification and change time,
since renaming a directory moves only the second), so a writer that is alive right now never loses
its file. If a kill between an export's two renames left the previous export only as
`.tmp-<format>-<token>.old` and no `<format>/` directory exists, the sweep renames the newest one
back instead of deleting it. Final blobs, staged uploads (`uploads/<digest>/`) and published exports are never candidates, and the CLI
and MCP surfaces do not sweep: a read-only command writes nothing.

Two other writers leave temporaries that **nothing sweeps**: a backup or restore builds in a
hidden `.<name>.tmp-<32 hex>` sibling of its destination (including the pre-migration backup's
under `backups/`), and the upgrade rehearsal copies the database into `visionset-upgrade-check-*`
in the system's temporary directory. Each is removed when its writer fails normally; only a killed
process leaves one. [Recovering a workspace](recovery.md#leftovers-nothing-removes) says when they are safe to
delete by hand.
