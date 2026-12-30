"""Persistence port: repositories, a unit of work, and the store that owns them.

Nothing here knows about SQL. The port speaks in domain models and UUIDs only —
translating those into rows is the adapter's job, which is exactly why a service
written against this file cannot accidentally depend on SQLite.
"""

from __future__ import annotations

from collections.abc import Collection, Hashable, Mapping, Sequence
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Final, Protocol, TypeVar, runtime_checkable
from uuid import UUID

from pydantic import JsonValue

from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    AnnotationJobState,
    AnnotationSchema,
    AnnotationSummary,
    AnnotationTotals,
    Asset,
    AssetDepth,
    AssetProgress,
    BackgroundJob,
    BackgroundJobOutcome,
    Batch,
    BatchAttemptRecord,
    BatchDeletion,
    BatchState,
    BatchSurroundings,
    CurationItem,
    CurationItemStatus,
    CurationView,
    CurationViewRevision,
    Dataset,
    DatasetChange,
    DatasetMember,
    EmptiedAsset,
    ExampleBankEntry,
    ExamplePolarity,
    FrameOccurrence,
    InferenceConnection,
    IngestInput,
    IngestInputOutcome,
    IngestInputTally,
    IngestJob,
    ItemFailure,
    Modality,
    ObservedLabel,
    OpenBatchWork,
    OrphanGuard,
    PreprocessingRecipe,
    ProgressHeld,
    Project,
    Release,
    RunFence,
    SchemaDraft,
    Source,
    SourceOverlapTally,
    StagedFrame,
    StoredEmbedding,
    TaskGroup,
    Token,
    Track,
    TrackObservation,
    VideoImport,
    VideoImportState,
    Workspace,
)

#: ``format_version`` of a store whose schema has not been created yet.
#:
#: Part of the port, not of one adapter: telling "never initialized" apart from
#: "initialized at generation N" is how a caller decides whether a file is a
#: workspace at all, and it must not have to import an adapter to ask.
UNINITIALIZED: Final = 0


T = TypeVar("T")


class Repository(Protocol[T]):
    """Storage for one entity type, addressed by UUID.

    Every entity in the domain has at most one parent — a Project belongs to a
    Workspace, an Annotation to an Asset — so a single ``parent_id`` filter
    covers every scoped read the services need, and no query language leaks into
    the port.

    ``add`` and ``update`` are deliberately separate rather than one upsert: a
    service that inserts a duplicate, or updates something that was deleted, has
    a bug and should hear about it instead of silently overwriting.

    Any write may raise ``ConstraintViolated`` — a missing parent, or a
    uniqueness rule the store enforces. That ends the transaction, so it cannot
    be caught and recovered from inside a unit of work.
    """

    def add(self, entity: T) -> T:
        """Insert. Raises ``EntityAlreadyExists`` if the id is already stored."""
        ...

    def add_many(self, entities: Sequence[T]) -> list[T]:
        """Insert every entity, returned in the order given.

        The same refusals as calling ``add`` on each in turn — an id already
        stored, or one repeated within ``entities``, raises
        ``EntityAlreadyExists`` naming the first offender — but checked before
        anything is written, so a refusal leaves none of them behind.
        """
        ...

    def update(self, entity: T) -> T:
        """Replace by id. Raises ``EntityNotFound`` if the id is not stored."""
        ...

    def get(self, entity_id: UUID) -> T | None: ...

    def get_many(self, entity_ids: Sequence[UUID]) -> dict[UUID, T]:
        """Those of ``entity_ids`` that are stored, by id, in a bounded number of ids per read."""
        ...

    def list_many(self, parent_ids: Sequence[UUID]) -> dict[UUID, list[T]]:
        """What ``list`` answers for each of ``parent_ids``, by parent, in bulk.

        A parent with nothing under it is left out. The ids are read a bounded number at a
        time, so finding the rows costs a read per block and not one per parent; an entity
        that keeps child rows of its own still reads those one entity at a time. Raises
        ``ValueError`` for a root entity.
        """
        ...

    def list(self, parent_id: UUID | None = None) -> list[T]:
        """All entities, or only those under ``parent_id``.

        Ordering is insertion order. Passing a ``parent_id`` for a root entity
        that has no parent raises ``ValueError``.
        """
        ...

    def delete(self, entity_id: UUID) -> bool:
        """Remove by id; returns False if it was not there."""
        ...


class EmbeddingRepository(Protocol):
    """The descriptors of the embeddings an asset carries, addressed by the asset.

    Additive: there is no update and no delete here. A vector whose key no longer
    matches anything is stale, listed with the rest, and goes only with its asset.
    Any write may raise ``ConstraintViolated`` when the asset is not stored.
    """

    def for_asset(self, asset_id: UUID) -> list[StoredEmbedding]:
        """Every descriptor the asset carries, oldest first."""
        ...

    def for_assets(self, asset_ids: Sequence[UUID]) -> dict[UUID, list[StoredEmbedding]]:
        """The descriptors of those assets that carry any, keyed by asset id, in one read."""
        ...

    def put(self, embedding: StoredEmbedding) -> StoredEmbedding:
        """Store the descriptor; one already stored under the same key and asset is kept as is."""
        ...


class ExampleBankRepository(Protocol):
    """The entries of the class example banks, addressed by ``(project, schema_version, class)``.

    No update: an entry is added once and removed explicitly. Entries cascade from the
    project only, so an entry whose label, frame or asset is gone stays to be reported.
    """

    def entries(
        self, project_id: UUID, schema_version: int, label_class: str
    ) -> list[ExampleBankEntry]:
        """Every entry of the bank, positives first, each in source, position and key order."""
        ...

    def add(self, project_id: UUID, entry: ExampleBankEntry) -> bool:
        """Store the entry; ``False`` and nothing written when its key is already held."""
        ...

    def remove(
        self,
        project_id: UUID,
        schema_version: int,
        label_class: str,
        polarity: ExamplePolarity,
        occurrence_id: UUID,
        entry_key: str,
    ) -> bool:
        """Delete one entry by its key; ``False`` when it was not there."""
        ...


class CurationViewRepository(Protocol):
    """A project's saved curation views, their revisions and their items.

    Addressed by project and name. A revision and its items are added together and never
    changed afterwards, except an item's review status. Everything cascades from the project,
    and a view's revisions and items from the view.
    """

    def views(self, project_id: UUID) -> list[CurationView]:
        """Every view of the project, oldest first, each with its revision count."""
        ...

    def view(self, project_id: UUID, name: str) -> CurationView | None: ...

    def add_view(self, view: CurationView) -> CurationView: ...

    def delete_view(self, view_id: UUID) -> bool:
        """Delete the view, its revisions and its items; ``False`` when it was not there."""
        ...

    def revision(self, view_id: UUID, number: int | None = None) -> CurationViewRevision | None:
        """The revision of that number, or the newest when ``number`` is ``None``."""
        ...

    def add_revision(
        self, revision: CurationViewRevision, items: Sequence[CurationItem], *, at: datetime
    ) -> CurationViewRevision:
        """Store a revision with its items, and mark the view updated ``at``."""
        ...

    def items(
        self,
        revision_id: UUID,
        *,
        status: CurationItemStatus | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[CurationItem]:
        """The revision's items in position order, optionally of one status."""
        ...

    def counts(self, revision_id: UUID) -> dict[CurationItemStatus, int]:
        """How many of the revision's items hold each status, every status listed."""
        ...

    def statuses(self, view_id: UUID) -> dict[str, tuple[CurationItemStatus, datetime | None]]:
        """Each item key's most recently set status across the view's revisions.

        ``pending`` set by a person counts; an item nobody set (no ``status_at``) does not.
        """
        ...

    def set_status(
        self, revision_id: UUID, key: str, status: CurationItemStatus, at: datetime
    ) -> CurationItem | None:
        """Record an item's review status; ``None`` when the revision holds no such key."""
        ...


class AssetDepthRepository(Protocol):
    """The one depth map descriptor an asset may carry, addressed by the asset.

    Not a ``Repository``: the identity is the asset's own id, an asset carries
    at most one map, and attaching another replaces it, so ``put`` is the write
    and there is no separate id to add under. Any write may raise
    ``ConstraintViolated`` when the asset is not stored.
    """

    def get(self, asset_id: UUID) -> AssetDepth | None: ...

    def get_many(self, asset_ids: Sequence[UUID]) -> dict[UUID, AssetDepth]:
        """The descriptors of those assets that carry one, keyed by asset id, in one read."""
        ...

    def put(self, depth: AssetDepth) -> AssetDepth:
        """Store the descriptor, replacing the one the asset carried, if any."""
        ...

    def delete(self, asset_id: UUID) -> bool:
        """Remove the asset's descriptor; returns False if it carried none."""
        ...


class IngestInputRepository(Protocol):
    """What each ingest attempt read, addressed by the attempt: an ingest job or a video import.

    Not a ``Repository``: an input has one of two parents, and a caller holding an attempt's id
    need not know which. Rows are written when the attempt completes, and go with it.
    """

    def record(self, attempt_id: UUID, inputs: Sequence[IngestInput]) -> None:
        """Store what the attempt read, in bulk, in place of anything recorded for it before.

        An asset deleted since the caller resolved it is stored as ``None`` rather than refused,
        so call it with the write lock held.
        """
        ...

    def tally(self, attempt_id: UUID) -> IngestInputTally | None:
        """The attempt's inputs, counted by outcome, or ``None`` when it has no row."""
        ...

    def page(
        self, attempt_id: UUID, *, outcome: IngestInputOutcome | None, limit: int, offset: int
    ) -> list[IngestInput]:
        """The attempt's inputs of that outcome, or all of them, by position."""
        ...

    def first_reads(self, batch_id: UUID) -> dict[UUID, dict[UUID, IngestInputOutcome]]:
        """Per source: each asset the batch holds now that an attempt of ``batch_attempts`` read
        from it, ``NEW`` when one of them created it and ``REUSED`` otherwise.

        One row per source and asset, however many attempts read it.
        """
        ...


@runtime_checkable
class UnitOfWork(Protocol):
    """One transaction, with a repository per entity type.

    The scope of a unit of work is one operation on a Project aggregate: open
    it, do the whole operation, let it close. Everything inside commits together
    or not at all — a batch approval that partitions into jobs must never leave
    half its jobs behind.

    The repositories are read-only properties rather than attributes because a
    mutable protocol attribute is invariant: an adapter would then have to hand
    back exactly ``Repository[Project]`` and never its own implementation of it.
    """

    @property
    def workspaces(self) -> Repository[Workspace]: ...

    @property
    def projects(self) -> Repository[Project]: ...

    @property
    def schemas(self) -> Repository[AnnotationSchema]: ...

    @property
    def schema_drafts(self) -> Repository[SchemaDraft]: ...

    @property
    def sources(self) -> Repository[Source]: ...

    @property
    def ingest_jobs(self) -> Repository[IngestJob]: ...

    @property
    def video_imports(self) -> Repository[VideoImport]:
        """Browser-driven import sessions, parented on the project.

        A session is the other ingestion shape and deliberately not an
        ``IngestJob``: it has a middle — frames arrive into it over many calls —
        where a run is one call that either finishes or does not.
        """
        ...

    @property
    def video_import_frames(self) -> Repository[StagedFrame]:
        """The frames staged for one session, parented on the session.

        Read whole — ``list(import_id)`` is the only shape any caller wants,
        both to adjudicate an append and to build the assets at commit — so a
        lookup by ordinal is a dict the service builds rather than a query the
        port grows.
        """
        ...

    @property
    def frame_occurrences(self) -> Repository[FrameOccurrence]:
        """Each source's extraction-grid positions, parented on the source.

        Unique on ``(source_id, position)``. An asset reached at two positions has
        two occurrences, so this, not the asset, is what says where a frame sat.
        """
        ...

    @property
    def ingest_inputs(self) -> IngestInputRepository:
        """The items each finished ingest job or video import read."""
        ...

    @property
    def tracks(self) -> Repository[Track]:
        """Tracks, parented on their source. ``external_id`` is unique per source."""
        ...

    @property
    def track_observations(self) -> Repository[TrackObservation]:
        """Observations, parented on their track.

        Unique on ``(track_id, occurrence_id)`` and on ``annotation_id``.
        """
        ...

    @property
    def assets(self) -> Repository[Asset]: ...

    @property
    def asset_depths(self) -> AssetDepthRepository:
        """Each image asset's depth map descriptor. Cascades from the asset."""
        ...

    @property
    def embeddings(self) -> EmbeddingRepository:
        """Each asset's stored embedding descriptors. Cascades from the asset."""
        ...

    @property
    def example_banks(self) -> ExampleBankRepository:
        """The class example banks' entries. Cascades from the project."""
        ...

    @property
    def batches(self) -> Repository[Batch]: ...

    @property
    def task_groups(self) -> Repository[TaskGroup]: ...

    @property
    def annotation_jobs(self) -> Repository[AnnotationJob]: ...

    @property
    def annotations(self) -> Repository[Annotation]: ...

    @property
    def datasets(self) -> Repository[Dataset]: ...

    @property
    def dataset_members(self) -> Repository[DatasetMember]: ...

    @property
    def dataset_changes(self) -> Repository[DatasetChange]: ...

    @property
    def releases(self) -> Repository[Release]: ...

    @property
    def preprocessing_recipes(self) -> Repository[PreprocessingRecipe]:
        """A project's named pre-processing recipes, parented on the project.

        ``list(project_id)`` is the read a name lookup goes through — a project
        holds a handful of recipes, and a query by name on the port would be the
        query language the port does not have.
        """
        ...

    @property
    def curation_views(self) -> CurationViewRepository:
        """The project's saved curation views. Cascades from the project."""
        ...

    @property
    def jobs(self) -> Repository[BackgroundJob]:
        """The background executor's queue.

        The **second** root entity, after ``Workspace``, and the only other place
        ``list()`` with no argument is the correct call — a job has no parent, so
        there is nothing to scope it by. See ``JobRow`` for why it carries no
        foreign key, and ``BACKGROUND_JOBS`` in ``_mappers`` for the trap that
        makes this worth saying out loud.
        """
        ...

    @property
    def inference_connections(self) -> Repository[InferenceConnection]:
        """Where inference may be asked to run, as configured by a person.

        The **third** root entity, and a root for the same reason the second is:
        a connection belongs to the workspace, the workspace is this file, so
        ``list()`` with no argument is the correct read rather than the
        every-row-in-the-table trap it is on a scoped entity.

        A plain repository and no narrow write beside it: nothing here is
        contended the way progress and the job queue are, because a connection is
        edited by a person in a form rather than by two writers racing.
        """
        ...

    def claim_job(
        self, *, worker: str, now: datetime, job_id: UUID | None = None
    ) -> BackgroundJob | None:
        """Take the oldest queued job, atomically, or answer ``None``.

        ``job_id`` narrows the candidate to that one row: an inline caller taking
        over a queued run nobody else has claimed. The guard is the same.

        **The second write here that is not a repository**, and it is here for
        exactly :meth:`set_asset_progress`' reason: ``Repository.update``
        replaces a whole entity read a moment earlier, and between that read and
        that write is a window a second dispatcher fits into — with the symptom
        being one job run twice and one row reporting whichever finished last.
        Narrowing it to a guarded ``UPDATE`` makes two claims disjoint by
        construction.

        The guard is ``state = 'queued'`` on the row the sub-select picked, so
        the choosing and the taking happen in one statement. ``rowcount`` is the
        answer, the way it is for progress: one means this caller holds the job,
        zero means somebody else got there first and the caller simply asks again.

        ``now`` is passed in rather than read here, because this is the layer that
        must not decide anything: the same instant stamps ``started_at`` and is
        reported in whatever the caller logs, and a store reaching for a clock is
        a store a test cannot pin.

        Answers ``None`` when the queue is empty **and** when a race was lost.
        The two are indistinguishable to a dispatcher and both mean "poll again",
        so distinguishing them would be a return value nobody could act on.
        """
        ...

    def abandon_job(
        self,
        job_id: UUID,
        *,
        worker: str | None,
        reason: str,
        now: datetime,
        error_code: str | None = None,
    ) -> bool:
        """Settle a ``running`` row ``failed`` if ``worker`` still holds it; say whether it did.

        A guarded ``UPDATE`` for :meth:`claim_job`'s reason: the row is settled
        only while it is still ``running`` under that worker (``None``: a row
        naming none), so a run that settled, or was claimed again, in between
        is left as it is. Progress, result and failures stay as they were.
        """
        ...

    def settle_job(
        self, job_id: UUID, outcome: BackgroundJobOutcome, *, worker: str | None, now: datetime
    ) -> bool:
        """Write ``outcome`` on a ``running`` row, held by ``worker`` when one is named.

        One guarded ``UPDATE``: a row settled, or held by somebody else, in between
        is left as it is, so a superseded run can never overwrite the receipt
        somebody else wrote. ``total`` ``None`` keeps the stored one, and so
        does an empty ``result``: what the run recorded while it ran outlives a
        failure that produced no answer. Answers whether this call settled it.
        """
        ...

    def record_job_result(
        self, job_id: UUID, result: Mapping[str, JsonValue], *, worker: str
    ) -> bool:
        """Write ``result`` on a ``running`` row held by ``worker``, and nothing else.

        For what a run records about itself before it has an answer — a
        pre-label run's inputs, say — so that a run that dies still leaves it.
        One guarded ``UPDATE``; answers whether the row took it.
        """
        ...

    def require_live_run(self, fence: RunFence) -> None:
        """Refuse unless ``fence``'s row is still ``running`` under its worker.

        A no-op guarded ``UPDATE``, so it also takes the write lock: issued as
        the **first** statement of a transaction, nothing can settle the row
        between this check and the transaction's commit.

        Raises:
            PreLabelRunSuperseded: the row is gone, settled, or held by another worker.
        """
        ...

    def request_job_cancel(self, job_id: UUID, *, now: datetime) -> BackgroundJob | None:
        """Settle a queued job ``cancelled``, flag a running one, leave a settled one.

        Guarded ``UPDATE`` statements, for :meth:`claim_job`'s reason: a ``Repository.update``
        built from an earlier read writes that read's ``state`` back, so a finish
        landing in between was undone (the row ran again, ``running`` and never
        settled) and a claim landing in between was settled ``cancelled`` under
        the dispatcher holding it. Each statement re-tests ``state`` on the row
        it changes, so whatever moved the row first wins.

        Answers the row as it now stands, or ``None`` when there is no such job.
        """
        ...

    def record_job_progress(
        self,
        job_id: UUID,
        *,
        processed: int,
        total: int | None,
        failures: Sequence[ItemFailure],
    ) -> bool:
        """Write a job's progress columns and nothing else; ``total=None`` keeps the stored one.

        Never a whole-row write, so a cancel requested while a run reports is
        never overwritten by the reporter's earlier read of the flag. Only a
        ``running`` row takes it, so a settled row's final numbers stay final.
        Answers whether the row took it.
        """
        ...

    def job_head(self, job_id: UUID) -> AnnotationJob | None:
        """The job without its progress map: ``progress`` is ``{}``, whatever is stored.

        For a write that needs the job's state and identity and, through
        :meth:`progress_of`, only the assets it touches. ``Repository.get``
        hydrates every asset's progress, a cost that grows with the job, and a
        write paying it per call is what made an annotation write slower in a
        large job.

        A head is not a job: never hand it to anything that reads ``progress``
        as the whole map, and never write it back with ``Repository.update``.
        """
        ...

    def batch_head(self, batch_id: UUID) -> Batch | None:
        """The batch without its membership: ``asset_ids`` is ``[]``, whatever is stored.

        :meth:`job_head`'s counterpart, for a caller that needs the batch's
        state, project and pinned schema and never its members.
        """
        ...

    def progress_of(self, job_id: UUID, asset_ids: Collection[UUID]) -> dict[UUID, AssetProgress]:
        """The stored progress of each named asset the job carries.

        An asset the job does not carry is absent from the answer, which is how a
        caller tells "not in this job" from any progress value.
        """
        ...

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
        """Move one asset's progress, and only if it is still where it was read.

        **A write that is not a repository**, like :meth:`claim_job`, and for the
        same reason: ``Repository`` replaces a whole entity by id, and an
        ``AnnotationJob`` carries every asset's progress. Two annotators moving
        *different* assets of one job would therefore write the same entity, and
        the second would put back the copy of the map the first had already
        changed — a lost update that answers ``200`` on the wire. Narrowing the
        write to one asset makes those two disjoint by construction, and there is
        no way to say that in terms of ``Repository`` without giving projects and
        tokens a per-asset method as well.

        ``expected`` is what the caller read before it decided, and it is checked
        **in the same statement that writes**, so nothing can move in between. It
        is the version stamp this row already has: the contended datum is the
        progress itself, so a separate version column would only be a second name
        for it — and a second thing to keep in step.

        Returns ``None`` when the write landed. Returns the **stored** value when
        it did not, which is the whole answer the caller needs: it says both that
        the write was refused and where the asset actually is. A caller finding
        its own target there has nothing left to do.

        ``touched_at`` is stamped on the row **in the same statement**, so the
        record of when somebody worked this frame is as atomic as the move it
        records and there is no window in which one landed without the other. It
        is passed in rather than read here, on ``claim_job``'s terms: an adapter
        that reaches for a clock is one a test cannot place in time.

        A refused write stamps nothing, which is the behaviour worth having:
        losing a race is not work, and a caller whose move was rejected did not
        touch the frame.

        ``bulk`` is stamped the same way: true only for a bulk confirmation of a
        job's pre-labeled frames, so every other move, including the next one
        on a frame a bulk confirmation moved, records that it was not one.

        ``pre_labeled_revision`` is stamped the same way: a label write passes it
        to record, or to keep, the labels an acceptance landed over, and every
        other move clears it. See :meth:`pre_labeled_revision`.

        Raises ``EntityNotFound`` if the job does not carry that asset at all,
        matching ``Repository.update`` on an id that is not stored.
        """
        ...

    def pre_labeled_revision(self, job_id: UUID, asset_id: UUID) -> str | None:
        """The ``labels_revision`` this asset held when an acceptance took it over, or ``None``.

        ``None`` when no acceptance moved it off ``pre_labeled``, or when anything
        but a person's label write has touched it since.
        """
        ...

    def read_snapshot(self) -> None:
        """Fix what every later read of this unit of work sees to one moment.

        For a read that joins several rows a writer may change between reads.
        Called before the unit of work's first read, and it takes no write lock,
        so it neither waits for nor holds off a writer.

        Raises ``RuntimeError`` on a second call, or after a write, because a
        transaction is already open. A call after a plain read is not detected:
        a read opens no transaction, so the snapshot then starts late.
        """
        ...

    def evidence_mark(self, dataset_id: UUID) -> str | None:
        """An opaque value that moves with every write the dataset's evidence depends on.

        Two equal marks mean the members, labels, review state and occurrences are as they were.
        A write that changes none of those may move it too, and it never returns to an earlier
        value. ``None`` means unknown, so nothing may be reused for it.
        """
        ...

    def hold_writes(self) -> None:
        """Take the store's write lock now, and keep it until this unit of work ends.

        For a check-then-write whose check is not a guarded write of its own:
        reads before a unit of work's first write may see a state another
        writer is about to change, so a caller whose decision rests on a read
        takes the lock first and reads after it. Writes nothing a reader sees.
        """
        ...

    def set_job_state(
        self,
        job_id: UUID,
        *,
        expected: AnnotationJobState,
        state: AnnotationJobState,
    ) -> AnnotationJobState | None:
        """Move a job's own state, and only if it is still where it was read.

        :meth:`set_asset_progress`'s sibling for the job row. ``Repository.update``
        replaces the whole job, so a ``start`` decided against a stale read could
        put a ``completed`` job back to ``in_progress`` and answer success.

        ``expected`` is checked in the statement that writes. Only the ``state``
        column is written, so the assignee and the per-asset progress, which other
        writers own, are never put back as they were read.

        Returns ``None`` when the write landed, and the **stored** state when it
        did not.

        Raises ``EntityNotFound`` if there is no such job.
        """
        ...

    def set_batch_state(
        self,
        batch_id: UUID,
        *,
        expected: BatchState,
        state: BatchState,
    ) -> BatchState | None:
        """Move a batch's state, and only if it is still where it was read.

        :meth:`set_job_state` for the batch row. ``expected == state`` is a
        deliberate use: it writes nothing new, but holds the write lock on a
        state that has just been confirmed, so a membership edit or a delete
        decided against that state cannot land after somebody else moved it.

        Returns ``None`` when the write landed, and the **stored** state when it
        did not.

        Raises ``EntityNotFound`` if there is no such batch.
        """
        ...

    def set_batch_name(self, batch_id: UUID, name: str) -> bool:
        """Write a batch's name and no other column.

        ``Repository.update`` replaces the whole row, so a rename decided on an
        older read could put back an older state or pin. ``False`` when there is
        no such batch.
        """
        ...

    def set_batch_schema_version(self, batch_id: UUID, schema_version: int) -> bool:
        """Write a batch's schema pin and no other column.

        :meth:`set_batch_name`'s sibling, for the same reason in the other
        direction. Unguarded: a pin that may orphan annotations moves through
        :meth:`repin_batch_unless_annotated`. ``False`` when there is no such batch.
        """
        ...

    def set_video_import_state(
        self,
        import_id: UUID,
        *,
        expected: VideoImportState,
        state: VideoImportState,
    ) -> VideoImportState | None:
        """Move a video import's state, and only if it is still where it was read.

        :meth:`set_batch_state` for the session row, and for the same reason: two
        terminal calls that both read the session ``open`` must not both act on
        it, and the only place that is decided is the write, under the lock.

        Returns ``None`` when the write landed, and the **stored** state when it
        did not.

        Raises ``EntityNotFound`` if there is no such session.
        """
        ...

    def last_touched(self, job_id: UUID) -> datetime | None:
        """When somebody last moved any of this job's assets, or NULL if nobody has.

        The read side of :meth:`set_asset_progress`'s stamp, and a named
        aggregate rather than a repository scan for ``annotation_totals``'
        reason: ``Repository[AnnotationJob]`` answers whole jobs, and a caller
        ranking every open batch in a workspace by recency wants one number per
        job rather than every asset's progress map.

        NULL means the whole job predates the column or nobody has worked it
        since — deliberately one answer rather than two, because a caller ranking
        by recency treats both the same way and telling them apart would need a
        second timestamp nobody records.

        A caller ranking many jobs pays one query each. That is the same N+1 the
        workspace summary already accepts elsewhere, and if it starts to cost the
        fix is a form of this method taking several job ids — never a SQLAlchemy
        import in a service.
        """
        ...

    def asset_touched(self, job_id: UUID, asset_id: UUID) -> datetime | None:
        """When somebody last moved this one asset in this job, or NULL if nobody has.

        :meth:`last_touched` narrowed to one row.
        """
        ...

    def progress_held(
        self,
        asset_ids: Collection[UUID],
        *,
        progress: Collection[AssetProgress],
        outside_batch: UUID,
    ) -> list[ProgressHeld]:
        """Every job outside ``outside_batch`` holding one of these assets at one of these states.

        One read over ``annotation_job_asset`` joined to its batch, rather than a
        walk from each asset to its batches and from each batch to its jobs: a
        replacing pre-label run asks this for every frame it would supersede,
        under the write lock (#1212). Unordered.
        """
        ...

    def open_batch_work_on_members(self, dataset_id: UUID) -> list[OpenBatchWork]:
        """Members of this dataset somebody has worked in an open batch.

        One read: the dataset's members joined to the jobs of every batch in the
        dataset's project that is not ``completed``, keeping the rows whose
        ``touched_at`` is set. Seeding never writes ``touched_at``, so a batch
        nobody has worked, and a draft with no jobs, return nothing.
        One row per (batch, asset); unordered.
        """
        ...

    def members_emptied_under_open_work(self, dataset_id: UUID) -> list[OpenBatchWork]:
        """Members of this dataset that lost every label under open work.

        The rows of :meth:`open_batch_work_on_members` whose asset carried a
        label when the job was cut over it (``began_labeled``) and carries none
        now. A row older than that column carries no evidence and is never
        returned. One row per (batch, asset); unordered.
        """
        ...

    def emptied_without_review(self, asset_ids: Collection[UUID]) -> list[EmptiedAsset]:
        """Those of ``asset_ids`` whose labels were removed and that nobody has settled since.

        The one implementation of the rule. An asset is judged only while it carries no label:

        - **Evidence** that it was emptied is a job row that began labelled (``began_labeled``)
          and was worked (``touched_at``), either in a completed batch that did not settle it as
          ``PROMOTABLE_PROGRESS``, or in a batch not completed, at any progress. The row
          :meth:`delete_batch` keeps of a deleted batch is evidence too.
        - **A judgment** is any other worked row at ``PROMOTABLE_PROGRESS``. A seeded row nobody
          worked judges nothing.

        The asset is returned when no judgment is later than its newest evidence. A row written
        before ``began_labeled`` existed is no evidence. Any number of ids; unordered.
        """
        ...

    def add_batch_assets(self, batch_id: UUID, asset_ids: Sequence[UUID]) -> list[UUID]:
        """Append assets to a batch's membership, skipping any it already holds.

        **The membership twin of :meth:`set_asset_progress`, and it exists for
        the identical reason.** ``batch_asset`` is keyed ``(batch_id,
        asset_id)`` — one row per member, which is exactly the shape a disjoint
        write wants — but a ``Batch`` carries every member, so two callers
        adding *different* assets to one draft would write the same entity
        through ``Repository.update`` and the second would put back the membership
        the first had already changed, both answering ``200``. Narrowing the write
        to one row makes those two disjoint by construction.

        There is **no ``expected``** here, and that is the difference from
        ``set_asset_progress`` rather than an omission: progress is a value that
        moves between states, so the caller has one to have read. Membership is
        row *existence*, which is its own version stamp — the row is either
        there or it is not, and the insert says which. That is also why no
        version column appears: it would be a second name for the same fact.

        Returns the ids this call actually wrote, in the order given. An id the
        batch already holds is **absent from the return and is not an error**:
        adding a member twice is not new information, and a caller that lost the
        race to a writer aiming at the same asset finds its target already true,
        which is nothing left to do. The count is what a surface reports.

        Position — and so the batch's asset order — is assigned by appending
        after the current maximum, evaluated inside the writing statement rather
        than read first, so two concurrent appends cannot land on one number.

        Raises ``EntityNotFound`` if there is no such batch, matching
        ``Repository.update`` on an id that is not stored. Assets are *not*
        checked against the project here: that is a domain rule and belongs to
        the service that already reads them.
        """
        ...

    def remove_batch_assets(self, batch_id: UUID, asset_ids: Sequence[UUID]) -> list[UUID]:
        """Drop assets from a batch's membership, ignoring any it does not hold.

        The other half of :meth:`add_batch_assets`, and symmetric with it: one
        row per asset, so two callers removing different assets cannot undo each
        other. Returns the ids this call actually removed; an id the batch does
        not hold is absent from the return and is **not** an error, for the same
        reason a repeated add is not — the state the caller wanted already
        holds.

        Positions are left as they are rather than closed up. They order the
        membership and nothing reads them as a dense sequence, so renumbering
        would be a whole-collection write reintroduced to tidy a gap nobody can
        see.

        Raises ``EntityNotFound`` if there is no such batch.
        """
        ...

    def batch_assets_once_in_dataset(self, batch_id: UUID) -> list[UUID]:
        """Assets only this batch holds that the project's dataset log names.

        The assets deleting the batch would take that a release may still name: a
        release names what was in the dataset, and every asset that entered it is in
        its log. The caller settles which by reading the manifests, which are blobs.
        """
        ...

    def batch_deletion(self, batch_id: UUID, *, released: Collection[UUID]) -> BatchDeletion:
        """What :meth:`delete_batch` would delete and keep, by the same predicate.

        An unknown batch answers zeros.
        """
        ...

    def delete_batch(self, batch_id: UUID, *, released: Collection[UUID]) -> BatchDeletion:
        """Delete the batch and every asset it holds that nothing else uses.

        An asset is kept when another batch or a dataset holds it, or when
        ``released`` names it. A deleted asset takes its annotations, depth,
        embeddings, occurrences and observations with it, and a track left with no
        observation by that goes too. Blobs are not touched. A kept asset the batch
        began labelled and was worked in leaves the evidence
        :meth:`emptied_without_review` reads, whatever labels it holds now.

        Decided inside the statements, so the caller must already hold the write
        lock: the answer to ``released`` is only as current as the lock it was read
        under.
        """
        ...

    def recount_video_import_frames(self, import_id: UUID, *, at: datetime) -> int:
        """Set a session's ``received_frame_count`` to the rows it actually holds.

        **A derivation written in SQL, for :meth:`add_batch_assets`' reason.** The
        count is ``COUNT(*)`` over ``video_import_frame``, evaluated inside the
        updating statement rather than read before it. Read first and written
        second, it is a plain lost update: two appends of different frames to one
        session both read the same number, both add to it, and the session ends
        holding fewer than it stores — which is unrecoverable, because re-sending
        a staged frame is idempotent and never increments.

        A value that is recomputed from the rows cannot drift from them at all,
        so there is no ``expected`` here and nothing to reconcile; ``at`` stamps
        ``updated_at`` in the same statement so the row takes one write.

        Returns the count it stored. Raises ``EntityNotFound`` if there is no such
        session.
        """
        ...

    def batches_holding(self, asset_id: UUID) -> list[UUID]:
        """Which batches carry this asset, oldest membership first.

        **A read here that is not a repository**, and it is the shape
        ``Repository`` deliberately cannot express: membership is a join table
        with a composite key, and every scoped read the repositories serve is one
        ``parent_id`` filter in the other direction — a batch's assets. This is
        the same edge walked backwards, which is a different question and has no
        parent to filter on.

        A method rather than a widened ``Repository[Batch]``: that protocol is
        generic over every entity, so a batch-specific lookup on it would appear
        on projects and releases and tokens as well.

        Ids, not entities, for the reason ``member_asset_ids`` returns ids: the
        join table already holds exactly this and hydrating a batch to answer
        "which ones" is work the caller may not need. ``BatchService.holding``
        does the hydration for the callers that do.

        An asset in no batch answers ``[]`` — the ordinary state of anything
        freshly ingested into a project whose ingest targeted nothing, not an
        error.
        """
        ...

    def batch_attempts(self, batch_id: UUID) -> list[BatchAttemptRecord]:
        """The completed ingest jobs and committed video imports linked to the batch.

        A job names its target from the moment it is queued, so one that is pending or failed is
        left out. Jobs come first, then imports, each by source registration and then by age. No
        failure report is loaded.
        """
        ...

    def batch_surroundings(self, batch_id: UUID) -> BatchSurroundings:
        """How much the batch's project holds, and how much of the batch other batches hold too.

        Counts only, so asking about a small batch never reads a large project's rows. An unknown
        batch answers zeros.
        """
        ...

    def occurrences_of(self, asset_id: UUID) -> list[FrameOccurrence]:
        """Every frame occurrence of this asset, by source registration, then position.

        Not a repository read for ``batches_holding``'s reason: occurrences are
        parented on their source, and this walks the edge from the asset. An
        asset no sequence holds answers ``[]``.
        """
        ...

    def occurrences_showing(self, asset_ids: Sequence[UUID]) -> list[FrameOccurrence]:
        """Every frame occurrence of any of ``asset_ids``, in bulk and in no promised order.

        Costs what the named assets show, not what the project's sequences hold.
        """
        ...

    def source_overlap_tally(self, source_id: UUID) -> SourceOverlapTally:
        """How one source's frames are shared with the project's other sequence sources.

        Not a repository read for ``batches_holding``'s reason: it joins
        occurrences, assets and sources and answers counts. Every count is over
        the source's own project — assets are project-scoped, so another
        project's identical bytes are different assets and never appear. A
        source with no occurrences answers zeros and no others.
        """
        ...

    def observation_of(self, annotation_id: UUID) -> TrackObservation | None:
        """The observation of this annotation, or ``None`` when no track observes it.

        Not a repository read for ``batches_holding``'s reason: observations are
        parented on their track, and this walks the edge from the annotation.
        """
        ...

    def add_schema_version_unless_annotated(
        self, schema: AnnotationSchema, guards: frozenset[OrphanGuard]
    ) -> AnnotationSchema | None:
        """Publish the version, and only if no annotation matches one of ``guards``.

        ``Repository.add`` with the orphan check moved **inside the statement that
        writes**, which is :meth:`set_asset_progress`' bargain and is here for the
        same reason. ``SchemaService`` reads how many annotations use each class
        it is about to drop and then inserts; those two sit in one
        ``unit_of_work``, but a unit of work is not a snapshot — the reads run
        before this transaction has written anything, so a label committed
        between them is invisible to the count and orphaned by the insert. The
        window is one walk over every asset in the project, so it is wide, and it
        grows with the project.

        ``guards`` is what the caller decided it may strand, so the contended
        datum is *whether any annotation matches one of them* — a predicate, not
        a row, which is why there is no version column to compare: a stamp on the
        schema would say nothing about the annotations, and a stamp on every
        annotation would be a second name for the rows themselves.

        **At the change's own grain, never the class name.** An annotation carries
        one class, one shape and its attribute values, and a destructive change
        dooms it only through the one of those it is about; guarding by name
        refuses a change that takes one shape, or one optional attribute nobody
        set, from a class whose labels are all otherwise valid — which orphans
        nothing. ``OrphanGuard`` is that grain and ``SchemaDiff.guards`` computes
        the set.

        Empty ``guards`` means an unguarded insert. A change that removes
        nothing has nothing to orphan, and a predicate over an empty set would
        refuse to say so.

        Answers the stored version when the write landed and ``None`` when the
        guard refused it, on ``claim_job``'s terms: the caller knows what it
        proposed, so the refusal carries no payload and the caller re-reads the
        counts to say which class it lost to. Nothing is written either way — a
        refused publish leaves no version behind.

        **What this relies on**, stated because it is not "SQLite serializes
        writers": a single ``INSERT`` whose ``WHERE NOT EXISTS`` is evaluated as
        part of the same statement. Every SQL engine evaluates a statement
        atomically against committed state, so the predicate cannot be true when
        it is tested and false when the row lands. On a backend with snapshot
        isolation a concurrent *uncommitted* annotation is still invisible to the
        predicate and would commit afterwards; closing that needs a shared row
        both transactions touch, which would put a write on every annotation, and
        is deliberately not done here.
        """
        ...

    def repin_batch_unless_annotated(
        self, batch_id: UUID, schema_version: int, guards: frozenset[OrphanGuard]
    ) -> bool:
        """Move the batch's pin, and only if no annotation *here* matches one of ``guards``.

        :meth:`add_schema_version_unless_annotated` one scope down, and the scope
        is the whole difference: a re-pin can only orphan labels written into
        this batch, so the predicate walks its membership rather than the
        project. ``BatchService.repin`` has the same read-then-write window for
        the same reason.

        ``True`` when the pin moved, ``False`` when the guard refused it. Empty
        ``guards`` is an unguarded update, as above, and the change's own grain
        rather than the class name is the grain here too.

        Raises ``EntityNotFound`` if there is no such batch — which tells that
        apart from a guard that fired, since both would otherwise write nothing.
        """
        ...

    def annotation_totals(self, project_id: UUID) -> AnnotationTotals:
        """How much of this project is labeled, in two numbers.

        **The method two service docstrings already asked for by name.** Both
        ``ProjectService.stats`` and ``JobService.project_progress`` describe the
        same remedy in the same words — *"when it does start to cost, the fix is
        a method on the port implemented in the adapter, never a SQLAlchemy
        import in a service"* — and this is that method, taken when a caller
        finally appeared that walks every project at once.

        The cost it removes is not incidental. ``Repository[Annotation]`` is
        parented on the **asset**, so counting a project's labels through the
        repositories is one query per asset; a workspace summary doing that for
        every project reads the whole store to produce a single number. Here it
        is one aggregate.

        Counts rather than the rows, because the caller wants the numbers: the
        rows are the expensive half and nothing that asks this needs them.

        Not a widened ``Repository``: that protocol is generic over every entity,
        so a project-scoped count on it would appear on tokens and releases as
        well and mean nothing there. ``batches_holding`` is the precedent for a
        read that lives here instead.

        A project with no assets, or with assets nobody has labeled, answers two
        zeros — the ordinary state of a fresh ingest, not an error. An unknown
        project answers two zeros too: existence is the caller's question and
        every caller has already resolved the project before asking this.
        """
        ...

    def bulk_confirmed(self, batch_id: UUID) -> frozenset[UUID]:
        """The assets of one batch whose current progress a bulk confirmation set.

        One read joined through the batch's task groups, for ``annotation_summary``'s
        reason. An unknown batch, or one nothing was bulk-confirmed in, answers an
        empty set.
        """
        ...

    def annotation_summary(self, batch_id: UUID) -> Mapping[UUID, AnnotationSummary]:
        """Per asset of one batch: how many labels, and the lowest model confidence.

        One aggregate joined through membership, for the reason ``annotation_totals``
        gives: ``Repository[Annotation]`` is parented on the asset, so a gallery page
        asking per card reads the batch once per frame. Assets carrying no label are
        absent from the mapping; an unknown batch answers an empty one.
        """
        ...

    def observed_labels(
        self, asset_ids: Sequence[UUID]
    ) -> Mapping[UUID, tuple[ObservedLabel, ...]]:
        """Per asset named: each of its annotations a track observes, from any source.

        One read for a page of assets rather than one per asset, and only the
        page's: a dense tracked batch holds tens of thousands of observations. An
        asset is content, so a track of another sequence that decoded to the same
        bytes observes its annotations too. Assets with none are absent; labels
        are in annotation id order.
        """
        ...

    def batch_modalities(self, project_id: UUID) -> Mapping[UUID, tuple[Modality, ...]]:
        """Per batch of one project: the modalities of the assets it holds, sorted.

        One aggregate joined through membership, for the reason ``annotation_totals``
        gives: a batch listing asking per row would read every batch's assets. A
        batch holding nothing is absent from the mapping; an unknown project
        answers an empty one.
        """
        ...

    @property
    def tokens(self) -> Repository[Token]:
        """API credentials, parented on the workspace rather than on a project.

        The only repository here whose parent is the workspace itself, which is
        why ``list(workspace_id)`` and not ``list()`` is the correct read: a
        ``parent_id`` of ``None`` is not an error on a scoped entity, it means
        *every row in the table*.
        """
        ...


@runtime_checkable
class MetadataStore(Protocol):
    """Persistence for domain entities (projects, assets, annotations, ...).

    ``format_version`` is the stored schema generation. It is what makes a
    workspace readable — or knowably unreadable — by a different VisionSet
    build, and it is checked on every open, not only at creation.
    """

    @property
    def format_version(self) -> int:
        """The stored schema generation, or ``UNINITIALIZED`` if there is none.

        Raises ``WorkspaceCorrupt`` if the backing store cannot be read at all.
        """
        ...

    def initialize(self, *, creating: bool = False) -> None:
        """Create or upgrade the storage schema, in one transaction. Idempotent.

        Raises ``WorkspaceFormatTooNew`` if the store was written by a later build:
        upgrades only ever run forward. Raises ``WorkspaceCorrupt`` or
        ``WorkspaceSchemaMismatch`` for a store this build cannot account for, before
        anything is written, and ``WorkspaceBusy`` if another opener holds it or it
        changed since :meth:`check_upgrade` classified it. On an empty store,
        ``WorkspaceAlreadyExists`` if someone else gave it a schema first, as is any store
        but an empty one when ``creating``. A ``creating`` call that fails removes a store
        it made, unless another creator's schema is in it by then; it never removes one
        that existed before it.
        """
        ...

    def check_upgrade(self, *, workspace_row: bool = False) -> bool:
        """Raise what ``initialize`` would refuse, changing nothing; ``True`` if it upgrades.

        Lets a caller refuse a store it cannot upgrade before writing anything else on
        its behalf, such as a pre-migration backup. ``workspace_row`` also refuses a
        store whose ``workspace`` table holds other than one row, or a row it cannot read.
        """
        ...

    def writer_exclusion(self) -> AbstractContextManager[None]:
        """Hold the store against every other opener from here to the upgrade's commit.

        Raises ``WorkspaceBusy`` when another process or handle has the store open, or
        its markers changed since :meth:`check_upgrade`, and ``WorkspaceNotWritable`` when
        the store's directory cannot be opened to hold it.
        """
        ...

    def unit_of_work(self) -> AbstractContextManager[UnitOfWork]:
        """Open a transaction; commit on clean exit, roll back on any exception."""
        ...

    def change_marker(self) -> Hashable | None:
        """A value that is equal to an earlier one only if nothing was committed in between.

        Whoever committed: this process or another. Equal markers prove that what was read
        after the first still holds; different ones prove nothing. Means something only while
        this store stays open and only against its own earlier markers, so it is never stored,
        put in a token or used to name evidence. ``None`` when the store cannot tell. Writes
        nothing.
        """
        ...

    def close(self) -> None: ...
