# usage: from visionset.kernel.services import AnnotationService
"""Annotations: the labels themselves, and the one door they come through.

Everything else in the kernel exists to protect what lands here. A batch pins a
schema version so that work in flight is judged by a contract that stopped
moving; a job says who is labeling which assets. This service is where those two
meet the thing they were guarding.

Five things shape this module:

- **Schema violations are a hard reject, at write time, in the kernel.** Not a
  warning, not a surface's good faith, not a nightly report. An annotation whose
  class is not in the version, whose geometry is not the one that class declares,
  or whose attributes do not match what it asks for, is refused and the whole
  call rolls back. The five refusals share a base, ``InvalidAnnotation``, so one
  ``except`` covers the family — and each carries ``index``, the position of the
  offending annotation in the sequence the caller passed, because nothing was
  written and the message alone cannot say which one it was.
- **The version is the batch's, not the project's.** Every write is judged
  against ``Batch.schema_version`` — pinned at approval and moved only by an
  explicit ``BatchService.repin`` — so a ``create_version`` while annotators are
  working does not change the rules under them. The service *stamps* that version
  onto what it stores, the way it lets ``id`` generate itself: whatever a caller
  put in the field is replaced, because the pin is a fact about the batch, not an
  opinion of the writer. The one exception is ``add_imported``: a draft has no
  pin yet, so an import's labels are judged against the project's active
  version, which is the one approval then pins.
- **There is no ``InvalidProvenance``.** ``provenance='model'`` requiring a
  ``model_ref``, and ``confidence`` inside [0, 1], are validators on the model
  (``domain/annotation.py``). An ``Annotation`` that breaks either cannot be
  constructed, so it can never reach a service to be reported here. That is the
  division ``docs/content/schemas.md`` draws: per-value validity is pydantic's, validity
  that needs another object is the service's.
- **Progress follows the annotations, for three of its states under ``add``,
  ``update`` and ``delete`` — and it gates them.** The first annotation on an
  asset moves it ``unannotated -> annotated``, or, on a model's still-untouched
  guess, ``pre_labeled -> annotated``; deleting the last moves either back to
  ``unannotated``. ``skipped``, ``review_pending`` and ``accepted`` are people's
  decisions and stay with ``JobService.mark``. The rule is
  ``progress_after_annotating`` in ``domain/task.py``, and it is applied through
  this service's own unit of work so that labels and progress commit together.
  ``unannotated``, ``pre_labeled`` and ``annotated`` are ``WRITABLE_PROGRESS``,
  and a write through ``add``, ``update`` or ``delete`` onto any of the other
  three is refused with ``AssetNotWritable``: the progress machine has no
  account of it, and for a ``skipped`` asset the labels would be stored and then
  dropped at promotion with nothing saying so.
- **A model can also write straight to ``pre_labeled``, unattended.**
  ``enter_unreviewed`` is the fourth write and the narrowest: every annotation
  must carry ``provenance='model'``, the asset must be exactly ``unannotated``
  AND carry no annotations at all — a labeled-then-skipped-then-restored asset
  reads ``unannotated`` again without its boxes having gone anywhere, so
  progress alone cannot prove untouched — and the labels commit with the move
  to ``pre_labeled`` in the same transaction. It is the only door unattended
  prediction uses — accepting a model's *suggestion* is still a person's hand,
  and still goes through ``add``, landing at ``annotated`` the same way any
  other edit does. The same door supersedes its own earlier writes: a frame
  still ``pre_labeled`` can have its model labels replaced, labels out and
  labels in and progress in one transaction, and nothing a person touched is
  ever named there.
- **Undoing an acceptance undoes what it settled.** Accepting a model's shapes on
  a ``pre_labeled`` frame moves it to ``annotated`` and records the labels it
  held. While only a person's label writes follow, the write that leaves exactly those
  labels returns the frame to ``pre_labeled``, because nobody judged them.
  Nothing a caller passes asks for it.

Both gates above the asset are ``JobService``'s, reused rather than restated:
this service calls ``require_job``, ``require_open_batch`` and
``require_open_job``, so "work only happens in a batch that is in annotation" and "a
finished job is finished" each have exactly one wording. The second is not
implied by the first: a job completing does not complete its batch, so the
ordinary state of a finished job is inside an open one, and without its own gate
its frames go on accepting labels.

Composition follows the rule in ``docs/content/workspaces.md``: this service takes an
open :class:`WorkspaceService` and nothing else, and never names an adapter.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

from visionset.kernel.domain import (
    CONFIRMED_PROGRESS,
    PROMOTABLE_STATES,
    WRITABLE_PROGRESS,
    Annotation,
    AnnotationJob,
    AnnotationOperation,
    AnnotationReplacement,
    AnnotationSchema,
    AnnotationsWritten,
    Asset,
    AssetProgress,
    Batch,
    BrowserSuggestionSource,
    ClassificationGeometry,
    ConflictingSources,
    Dataset,
    GeometryType,
    InferenceConnection,
    LabelSource,
    PolygonGeometry,
    RunFence,
    ServedCapability,
    Source,
    SuggestionSource,
    browser_inference,
    extent_of,
    geometry_fits_modality,
    geometry_reference,
    progress_after_annotating,
    require_calibration,
    require_scan_frame,
    suggestion_inference,
    track_geometry_kind,
)
from visionset.kernel.domain.geometry import (
    MaskGeometry,
    geometry_intersects_asset,
    mask_fits_asset,
)
from visionset.kernel.domain.keyframe import labels_revision
from visionset.kernel.domain.pre_label_resume import PRE_LABEL_WRITES_KEY
from visionset.kernel.domain.schema_validation import validate_schema_annotation
from visionset.kernel.errors import (
    AnnotationGeometryOutOfBounds,
    AnnotationNotFound,
    AnnotationNotFromModel,
    AssetNotInBatch,
    AssetNotInJob,
    AssetNotWritable,
    DuplicateClassificationTag,
    InvalidAnnotation,
    StaleWrite,
    TrackClassMismatch,
    TrackGeometryMismatch,
    VisionSetError,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.batch_service import BatchService
from visionset.kernel.services.dataset_service import member_asset_ids_of
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.project_service import ProjectService
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.workspace_service import WorkspaceService


class AnnotationService:
    """Read and write the annotations of one workspace, against its schemas."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._schemas = SchemaService(workspace)
        self._batches = BatchService(workspace)

    # --- reading -----------------------------------------------------------

    def get(self, annotation_id: UUID) -> Annotation:
        """The annotation with that id.

        Not gated on a batch: reading a label is legitimate long after the work
        that produced it closed. The gate stands in front of writes.

        Raises:
            AnnotationNotFound: no such annotation in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            return self.require_annotation(uow, annotation_id)

    def for_asset(self, job_id: UUID, asset_id: UUID) -> list[Annotation]:
        """Every annotation on one asset of a job, in the order they were added.

        Empty for an asset nobody has labeled yet — the ordinary starting state,
        not an error.

        Raises:
            JobNotFound: no such job in this workspace.
            AssetNotInJob: the job does not carry that asset.
        """
        with self._workspace.unit_of_work() as uow:
            job = self._jobs.require_job(uow, job_id)
            require_asset_in_job(job, asset_id)
            return uow.annotations.list(asset_id)

    # --- writing: every one of them all-or-nothing -------------------------

    def add(
        self,
        job_id: UUID,
        annotations: Sequence[Annotation],
        *,
        suggested_by: Sequence[LabelSource | None] = (),
        offers_of: Callable[[str | None], Sequence[ServedCapability]] | None = None,
    ) -> list[Annotation]:
        """Store new annotations, judged against the version the batch pinned.

        The whole call is one transaction and every annotation is validated
        before any of them is written, so a payload with one bad box stores
        nothing at all — a half-labeled asset is not a state a caller can reach.

        Each stored annotation carries the pinned ``schema_version``, whatever
        the caller put in that field, and its own ``id`` — already generated by
        the model if the caller did not supply one.

        One :class:`AnnotationsWritten` follows the commit — one per call, not
        one per box, because the call is the thing that happened.

        An empty ``annotations`` is a no-op: the job must still exist and be
        writable, so every refusal above that does not name an annotation still
        applies, but nothing is stored, no event is announced and no state
        changes.

        ``suggested_by`` is a client's claim about the model behind each label,
        position for position (shorter is padded with ``None``). Each one named
        is resolved inside this transaction against the stored connection and
        ``offers_of`` its model family, and replaces whatever ``inference`` the
        annotation carried; see :func:`suggestion_inference`. A
        :class:`BrowserSuggestionSource` names no connection, needs no
        ``offers_of`` and is recorded unverified; see :func:`browser_inference`.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            AssetNotInJob: an annotation names an asset the job does not carry.
            AssetNotWritable: an asset's progress says its labeling is over.
            InvalidAnnotation: an annotation does not satisfy the pinned version,
                or its ``suggested_by`` names no connection, another model, a
                prompt or task the connection does not offer, or a pipeline stage
                whose connection is gone or no longer runs what the stage claims;
                a browser claim sits on a label that is not a model's or whose
                ``model_ref`` is not ``model_id@revision``; or both claims are
                made for one label.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            WorkspaceCorrupt: the open batch has no pinned schema version.
        """
        if len(suggested_by) > len(annotations):
            raise ValueError("suggested_by has more entries than there are annotations")
        if offers_of is None and any(isinstance(s, SuggestionSource) for s in suggested_by):
            raise ValueError("suggested_by needs offers_of to judge what a connection answers")
        with self._workspace.unit_of_work() as uow:
            job, batch = self._jobs.require_writable_job(uow, job_id)
            if not annotations:
                self._jobs.require_open_job(job)
                return []
            self._jobs.hold_open_job(uow, job)
            job = self._jobs.with_progress(uow, job, (a.asset_id for a in annotations))
            if suggested_by:
                annotations = _attributed(uow, annotations, suggested_by, offers_of)
            stored = self.add_in(uow, job, batch, annotations)

        self.announce(job.id, batch.id, AnnotationOperation.ADD, stored)
        return stored

    def add_in(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        batch: Batch,
        annotations: Sequence[Annotation],
    ) -> list[Annotation]:
        """:meth:`add` inside a caller's transaction.

        The caller has passed the batch gate, holds the job open with the
        progress of every asset it touches loaded, and announces the write once
        its transaction commits.

        Raises:
            AssetNotInJob: an annotation names an asset the job does not carry.
            AssetNotWritable: an asset's progress says its labeling is over.
            InvalidAnnotation: an annotation does not satisfy the pinned version.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            WorkspaceCorrupt: the open batch has no pinned schema version.
        """
        _require_underived(annotations)
        return self.add_accepted_in(uow, job, batch, annotations)

    def add_accepted_in(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        batch: Batch,
        annotations: Sequence[Annotation],
    ) -> list[Annotation]:
        """:meth:`add_in` for a proposal acceptance, the one caller whose labels carry a
        ``derivation`` record it built itself.

        Raises:
            As :meth:`add_in`.
        """
        schema = self.pinned_schema(batch)

        # `job_id` is stamped exactly like `schema_version`, and for the same
        # reason: the service knows which round this is and the caller does
        # not get to claim otherwise. Without it the column would only ever
        # hold what the migration could reconstruct, and every label written
        # from now on would be as unattributable as the ambiguous ones.
        proposed = [
            annotation.model_copy(update={"schema_version": schema.version, "job_id": job.id})
            for annotation in annotations
        ]
        tagged = _tags_already_on(uow, {a.asset_id for a in proposed})
        reads = _AssetReads(uow)
        for index, annotation in enumerate(proposed):
            with _blaming(index):
                require_writable(job, annotation.asset_id)
                _validate(annotation, schema)
                require_geometry_on_asset(uow, annotation, reads)
                # Checked inside this transaction and against a set that grows
                # as the loop goes, so a request carrying the same tag twice is
                # refused at the *second* position rather than by the index at
                # commit time, where nothing could say which one was at fault.
                _require_untagged(tagged, annotation)

        accepted_over = _pre_labels_accepted_over(uow, job, proposed)
        stored = uow.annotations.add_many(proposed)
        _refresh_progress(uow, job, (a.asset_id for a in proposed), accepted_over=accepted_over)
        return stored

    def enter_unreviewed(
        self,
        job_id: UUID,
        annotations: Sequence[Annotation],
        *,
        replacing: Collection[UUID] = (),
        fence: RunFence | None = None,
    ) -> list[Annotation]:
        """Store a model's labels on untouched assets, unattended, atomically.

        The fourth write and the narrowest. Labels and the move to
        ``pre_labeled`` commit in one transaction, so a run that dies has
        either not touched an asset or fully entered it — never left it at
        ``annotated`` carrying labels nobody has looked at.

        Two gates narrower than the other three. The asset must be
        ``unannotated`` AND carry no annotations at all — unless it is named in
        ``replacing``, below — so nothing a person has touched in this batch
        is written over, not even an asset that was labeled, skipped
        and restored, which reads ``unannotated`` again without erasing the
        boxes already on it. Nor may another batch have judged the frame: one
        still open, or a completed one while the frame is not in the dataset
        (:func:`confirmed_elsewhere`). Every annotation must also carry model
        provenance, which is what keeps this from being a way around the
        write gate rather than a door beside it. ``model_ref`` and
        ``confidence`` come checked by ``Annotation`` itself.

        An asset a model found nothing on is not passed here at all: "found
        nothing" and "reviewed and found empty" are different facts.

        ``replacing`` names frames this door itself labeled earlier and
        nobody has touched since — each must be ``pre_labeled``, **outside
        the trunk** and **confirmed in no other batch**, completed or still
        open, unless every model row on it is this job's own and was written
        after that confirmation, because a confirmed frame's labels were
        judged and no run in another batch may delete them — whose
        ``provenance='model'`` rows go in the same transaction as the new
        ones land; an empty ``annotations`` with a non-empty ``replacing`` is
        a run that found nothing any more, and the frame returns to
        ``unannotated``.

        ``fence`` names the run writing: its row must still be ``running``
        under the worker holding it, checked as the transaction's first
        statement, so a run settled under its process writes nothing more.

        Raises:
            PreLabelRunSuperseded: ``fence``'s row is no longer running under its worker.
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            AssetNotInJob: an annotation names an asset the job does not carry.
            AssetNotWritable: an asset is not ``unannotated``, or already
                carries annotations from a skipped-and-restored round, or was
                judged in another batch as above, or a
                frame named in ``replacing`` is not ``pre_labeled`` —
                somebody has taken it over — or is already in the dataset's
                trunk or confirmed in another batch, whose labels a person
                judged there.
            AnnotationNotFromModel: an annotation does not carry model provenance.
            InvalidAnnotation: an annotation does not satisfy the pinned version.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            StaleWrite: an asset moved between this call's read and its write.
            WorkspaceCorrupt: the open batch has no pinned schema version, or the
                project has no dataset.
        """
        with self._workspace.unit_of_work() as uow:
            if fence is not None:
                # First, so the write lock is taken on a fresh snapshot before
                # anything is read: nothing can settle the row until this commits.
                uow.require_live_run(fence)
            job = self._jobs.require_job(uow, job_id)
            batch = self._jobs.require_open_batch(uow, job)
            self._jobs.hold_open_job(uow, job)
            stored, outgoing = self.enter_unreviewed_in(
                uow, job, batch, annotations, replacing=replacing
            )
            if fence is not None and (stored or outgoing):
                # A crash cannot leave committed labels with a false no-write receipt.
                run = uow.jobs.get(fence.job_id)
                if run is not None and run.result.get(PRE_LABEL_WRITES_KEY) is False:
                    # `require_live_run` took the row's write lock above, so the row
                    # cannot have been settled since and this cannot be refused.
                    uow.record_job_result(
                        fence.job_id,
                        {**run.result, PRE_LABEL_WRITES_KEY: True},
                        worker=fence.worker,
                    )

        if stored or not outgoing:
            self.announce(job.id, batch.id, AnnotationOperation.ADD, stored)
        else:
            self.announce(job.id, batch.id, AnnotationOperation.DELETE, outgoing)
        return stored

    def enter_unreviewed_in(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        batch: Batch,
        annotations: Sequence[Annotation],
        *,
        replacing: Collection[UUID] = (),
    ) -> tuple[list[Annotation], list[Annotation]]:
        """:meth:`enter_unreviewed` inside a caller's transaction: what landed, what went.

        The caller has passed the batch gate, holds the job open with its whole
        progress loaded, and announces the write once its transaction commits.

        Raises:
            AssetNotInJob: an annotation names an asset the job does not carry.
            AssetNotWritable: an asset is not ``unannotated``, already carries
                annotations or was judged in another batch, or a frame named in
                ``replacing`` may not be superseded.
            AnnotationNotFromModel: an annotation does not carry model provenance.
            InvalidAnnotation: an annotation does not satisfy the pinned version.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            StaleWrite: an asset moved between this call's read and its write.
            WorkspaceCorrupt: the open batch has no pinned schema version, or the
                project has no dataset.
        """
        _require_underived(annotations)
        return self.enter_accepted_unreviewed_in(uow, job, batch, annotations, replacing=replacing)

    def enter_accepted_unreviewed_in(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        batch: Batch,
        annotations: Sequence[Annotation],
        *,
        replacing: Collection[UUID] = (),
    ) -> tuple[list[Annotation], list[Annotation]]:
        """:meth:`enter_unreviewed_in` for a proposal acceptance, whose labels carry a
        ``derivation`` record it built itself.

        Raises:
            As :meth:`enter_unreviewed_in`.
        """
        schema = self.pinned_schema(batch)
        dataset = ProjectService(self._workspace).require_dataset(uow, batch.project_id)

        superseded = tuple(dict.fromkeys(replacing))
        for asset_id in superseded:
            _require_unjudged(job, asset_id)
        if superseded:
            _require_outside_trunk(superseded, member_asset_ids_of(uow, dataset))
            _require_unconfirmed(superseded, confirmed_elsewhere(uow, job, batch.id, superseded))
        outgoing = [
            stored
            for asset_id in superseded
            for stored in uow.annotations.list(asset_id)
            if stored.provenance == "model"
        ]
        proposed = [
            annotation.model_copy(update={"schema_version": schema.version, "job_id": job.id})
            for annotation in annotations
        ]
        tagged = _tags_already_on(
            uow, {a.asset_id for a in proposed}, ignoring={a.id for a in outgoing}
        )
        reads = _AssetReads(uow)
        entering = {a.asset_id for a in proposed}.difference(superseded)
        judged_elsewhere = confirmed_elsewhere(
            uow, job, batch.id, entering, first_write_into=dataset
        )
        for index, annotation in enumerate(proposed):
            with _blaming(index):
                _require_model_made(annotation)
                if annotation.asset_id not in superseded:
                    _require_untouched(uow, job, annotation.asset_id)
                    _require_not_judged_elsewhere(annotation.asset_id, judged_elsewhere)
                _validate(annotation, schema)
                require_geometry_on_asset(uow, annotation, reads)
                _require_untagged(tagged, annotation)

        for old in outgoing:
            uow.annotations.delete(old.id)
        stored = uow.annotations.add_many(proposed)
        _refresh_progress(uow, job, (*superseded, *(a.asset_id for a in proposed)), judged=False)
        return stored, outgoing

    def add_imported(self, batch_id: UUID, annotations: Sequence[Annotation]) -> list[Annotation]:
        """Store labels an import brought, on assets of a batch nobody has approved yet.

        The fifth write, and the only one with no job: a draft has none. It
        exists so an imported dataset enters through the ordinary lifecycle —
        labels first, then approval, which seeds each labeled asset
        ``annotated`` — and never into a batch already being worked or into the
        trunk. See ``an-import-is-a-labeled-batch``.

        Kernel-only. Every annotation must carry ``provenance='import'``; each
        is judged against the project's active schema and stamped with its
        version and ``job_id=None``. All or nothing.

        Raises:
            BatchNotFound: no such batch in this workspace.
            BatchNotEditable: the batch is past ``draft``.
            AssetNotInBatch: an annotation names an asset the batch does not hold.
            AssetNotWritable: an asset is in the dataset's trunk or in another batch.
            InvalidAnnotation: an annotation is not an import's, or does not
                satisfy the active schema.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            SchemaNotFound: the project has no schema yet.
        """
        with self._workspace.unit_of_work() as uow:
            return self.add_imported_in(uow, batch_id, annotations)

    def add_imported_in(
        self, uow: UnitOfWork, batch_id: UUID, annotations: Sequence[Annotation]
    ) -> list[Annotation]:
        """:meth:`add_imported` inside a caller's own transaction.

        Raises:
            BatchNotFound: no such batch in this workspace.
            BatchNotEditable: the batch is past ``draft``.
            AssetNotInBatch: an annotation names an asset the batch does not hold.
            AssetNotWritable: an asset is in the dataset's trunk or in another batch.
            InvalidAnnotation: an annotation is not an import's, or does not
                satisfy the active schema.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            SchemaNotFound: the project has no schema yet.
        """
        self._batches.hold_draft(uow, batch_id)
        # Membership re-read under the lock hold_draft took, as approve_in does.
        batch = self._batches.require_batch(uow, batch_id)
        schema = self._schemas.require_active(uow, batch.project_id)
        members = set(batch.asset_ids)
        trunk = member_asset_ids_of(
            uow, ProjectService(self._workspace).require_dataset(uow, batch.project_id)
        )
        elsewhere = {
            asset_id
            for other in uow.batches.list(batch.project_id)
            if other.id != batch.id
            for asset_id in other.asset_ids
        }

        proposed = [
            annotation.model_copy(update={"schema_version": schema.version, "job_id": None})
            for annotation in annotations
        ]
        tagged = _tags_already_on(uow, {a.asset_id for a in proposed})
        reads = _AssetReads(uow)
        for index, annotation in enumerate(proposed):
            with _blaming(index):
                _require_imported(annotation)
                _require_underived((annotation,))
                _require_held_only_here(annotation.asset_id, batch, members, trunk, elsewhere)
                _validate(annotation, schema)
                require_geometry_on_asset(uow, annotation, reads)
                _require_untagged(tagged, annotation)
        return uow.annotations.add_many(proposed)

    def update(
        self, job_id: UUID, annotations: Sequence[Annotation | AnnotationReplacement]
    ) -> list[Annotation]:
        """Replace stored annotations, judged against the same pinned version.

        Addressed by ``id`` and by nothing else — annotations are never reached
        by index or by position. The stored ``asset_id`` wins over whatever the
        replacement carries: moving a label from one asset to another is not an
        edit, it is a delete and an add, and doing it silently would take an
        asset's last annotation away without anything saying so. ``provenance``,
        ``model_ref``, ``confidence``, ``inference`` and ``derivation`` are kept
        from the stored annotation the same way: an edit changes what a label
        says, never who made it or what it was derived from. A
        replacement claiming a different ``provenance``, ``model_ref`` or
        ``confidence`` is refused rather than silently corrected, so a caller
        that meant to re-stamp hears about it; an :class:`AnnotationReplacement`
        that leaves ``model_ref`` or ``confidence`` out keeps the stored one.

        All-or-nothing, like :meth:`add`.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            AnnotationNotFound: an id is not stored in this workspace.
            AssetNotInJob: a stored annotation sits on an asset outside this job.
            AssetNotWritable: an asset's progress says its labeling is over.
            InvalidAnnotation: a replacement does not satisfy the pinned version,
                or claims a ``provenance``, ``model_ref`` or ``confidence`` other
                than the stored one, or gives an annotation a track observes a
                geometry no track follows.
            TrackClassMismatch: a replacement changes the class of an annotation
                a track observes to one other than the track's.
            TrackGeometryMismatch: a replacement changes the geometry type of an
                annotation a track observes to one its other observations lack.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            WorkspaceCorrupt: the open batch has no pinned schema version.
        """
        with self._workspace.unit_of_work() as uow:
            job, batch = self._jobs.require_writable_job(uow, job_id)
            self._jobs.hold_open_job(uow, job)
            job = self._jobs.with_progress(
                uow, job, _assets_of_stored(uow, (a.id for a in annotations))
            )
            stored = self.update_in(uow, job, batch, annotations)

        self.announce(job.id, batch.id, AnnotationOperation.UPDATE, stored)
        return stored

    def update_in(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        batch: Batch,
        annotations: Sequence[Annotation | AnnotationReplacement],
    ) -> list[Annotation]:
        """:meth:`update` inside a caller's transaction.

        The caller has passed the batch gate and holds the job open, and
        announces the write once its transaction commits.

        Raises:
            AnnotationNotFound: an id is not stored in this workspace.
            AssetNotInJob: a stored annotation sits on an asset outside this job.
            AssetNotWritable: an asset's progress says its labeling is over.
            InvalidAnnotation: a replacement does not satisfy the pinned version,
                or claims a ``provenance``, ``model_ref`` or ``confidence`` other
                than the stored one, or gives an annotation a track observes a
                geometry no track follows.
            TrackClassMismatch: a replacement changes the class of an annotation
                a track observes to one other than the track's.
            TrackGeometryMismatch: a replacement changes the geometry type of an
                annotation a track observes to one its other observations lack.
            CalibrationMissing: a 3D label names an asset with no calibration,
                neither its own nor its source's.
            CalibrationResolutionMismatch: a 3D label names an asset whose
                calibration was measured at another size.
            WorkspaceCorrupt: the open batch has no pinned schema version.
        """
        schema = self.pinned_schema(batch)
        replacements = []
        reads = _AssetReads(uow)
        for index, annotation in enumerate(annotations):
            with _blaming(index):
                current = self.require_annotation(uow, annotation.id)
                require_writable(job, current.asset_id)
                _require_same_maker(current, annotation)
                # `job_id` is stamped with the job doing the replacing, not
                # carried over from `current` the way `asset_id` is — and the
                # two go opposite ways on purpose. `asset_id` answers *what
                # this label is on*, which an edit must not silently move.
                # `job_id` answers *which round produced the label as it now
                # stands*, and a replacement is a thing this round produced.
                # Preserving the original would make the field mean "first
                # written in", which is a different fact and the less useful
                # one: it goes stale the moment a correction round edits.
                # Who made a label is a fact about the stored row, so an edit
                # keeps it: a box a person moved is still a model's box.
                replacement = Annotation(
                    id=current.id,
                    asset_id=current.asset_id,
                    label_class=annotation.label_class,
                    schema_version=schema.version,
                    geometry=annotation.geometry,
                    attributes=annotation.attributes,
                    provenance=current.provenance,
                    model_ref=current.model_ref,
                    confidence=current.confidence,
                    job_id=job.id,
                    inference=current.inference,
                    derivation=current.derivation,
                )
                _require_track_class(uow, current, replacement)
                _validate(replacement, schema)
                require_geometry_on_asset(uow, replacement, reads)
            replacements.append(replacement)

        # After the loop, because an update may *move* a tag: the row being
        # replaced is one of the ones already stored, so it has to leave the
        # set before the replacement is judged against it.
        moved = {a.id for a in replacements}
        tagged = _tags_already_on(uow, {a.asset_id for a in replacements}, ignoring=moved)
        for index, replacement in enumerate(replacements):
            with _blaming(index):
                _require_untagged(tagged, replacement)

        stored = [uow.annotations.update(annotation) for annotation in replacements]
        _refresh_progress(uow, job, (a.asset_id for a in replacements))
        return stored

    def delete(self, job_id: UUID, annotation_ids: Sequence[UUID]) -> int:
        """Remove annotations, and return how many went.

        No ``confirm=`` here, deliberately, and it is the one exception to the
        rule ``ConfirmationRequired`` describes. Deleting a box is the ordinary
        annotator edit loop — draw it, look at it, take it off again — not the
        destruction of a lifecycle entity the way deleting a project or a batch
        is. The batch gate is the guard: once the work closes, nothing here can
        touch it at all.

        Repeating an id in the call is not two deletions; the count is of
        distinct annotations removed — and the :class:`AnnotationsWritten` that
        follows the commit names those distinct ids.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            AnnotationNotFound: an id is not stored in this workspace.
            AssetNotInJob: an annotation sits on an asset outside this job.
            AssetNotWritable: an asset's progress says its labeling is over.
        """
        with self._workspace.unit_of_work() as uow:
            job, batch = self._jobs.require_writable_job(uow, job_id)
            self._jobs.hold_open_job(uow, job)
            job = self._jobs.with_progress(uow, job, _assets_of_stored(uow, annotation_ids))
            doomed = self.delete_in(uow, job, annotation_ids)

        self.announce(job.id, batch.id, AnnotationOperation.DELETE, doomed)
        return len(doomed)

    def delete_in(
        self, uow: UnitOfWork, job: AnnotationJob, annotation_ids: Sequence[UUID]
    ) -> list[Annotation]:
        """:meth:`delete` inside a caller's transaction, answering the distinct annotations removed.

        The caller has passed the batch gate and holds the job open, and
        announces the write once its transaction commits.

        Raises:
            AnnotationNotFound: an id is not stored in this workspace.
            AssetNotInJob: an annotation sits on an asset outside this job.
            AssetNotWritable: an asset's progress says its labeling is over.
        """
        # No schema is read: removing a label never has to satisfy a
        # contract, and a version that has since been narrowed must not stop
        # somebody deleting the annotations that narrowing would orphan.
        #
        # ``first_seen`` is ``dict.fromkeys`` with the caller's own position
        # kept alongside each id, so a refusal blames the argument the
        # caller wrote rather than its offset in the deduplicated list —
        # which for ``[a, a, b]`` are two different numbers.
        first_seen: dict[UUID, int] = {}
        for index, annotation_id in enumerate(annotation_ids):
            first_seen.setdefault(annotation_id, index)

        doomed = []
        for annotation_id, index in first_seen.items():
            with _blaming(index):
                doomed.append(self.require_annotation(uow, annotation_id))
        for annotation, index in zip(doomed, first_seen.values(), strict=True):
            with _blaming(index):
                require_writable(job, annotation.asset_id)

        for annotation in doomed:
            uow.annotations.delete(annotation.id)
        _refresh_progress(uow, job, (a.asset_id for a in doomed))
        return doomed

    # --- announcing --------------------------------------------------------

    def announce(
        self,
        job_id: UUID,
        batch_id: UUID,
        operation: AnnotationOperation,
        written: Sequence[Annotation],
    ) -> None:
        """Say what this call did, after its transaction committed.

        Called from outside the ``unit_of_work`` block by all four writes, and
        that placement is the whole point: an announcement is about work that
        happened, and a subscriber that raises out here has nothing left to
        undo. They share one emitter rather than four that could drift, and
        ``enter_unreviewed`` announces ``ADD`` or ``DELETE`` depending on which
        of its own two writes actually landed rows — because
        :class:`AnnotationOperation` names the shape of the write, not the
        progress it happened to leave behind.

        ``asset_ids`` is deduplicated and keeps the order the annotations came
        in — several boxes on one image are one asset touched, not several.
        """
        self._workspace.event_bus.publish(
            AnnotationsWritten(
                job_id=job_id,
                batch_id=batch_id,
                operation=operation,
                asset_ids=tuple(dict.fromkeys(a.asset_id for a in written)),
                annotation_ids=tuple(a.id for a in written),
            )
        )

    # --- lookups shared by the operations above ----------------------------

    def pinned_schema(self, batch: Batch) -> AnnotationSchema:
        """The version this batch's work is judged against.

        A nested read, which is why every caller does it before its first write:
        ``unit_of_work()`` opens a fresh session per call, and a second *writer*
        on the same file is how a ``WorkspaceBusy`` happens.

        ``Batch.schema_version`` is ``None`` only while a batch is a draft, and
        the caller has already established that this one is ``in_annotation``.
        A ``None`` here is therefore a broken invariant rather than a missing
        schema — the same reading ``JobService`` gives a job whose task group is
        gone.
        """
        if batch.schema_version is None:
            raise WorkspaceCorrupt(
                f"batch {batch.name!r} is {batch.state.value!r} but pinned no schema version; "
                f"approval is what pins one, and it is never unset"
            )
        return self._schemas.get(batch.project_id, batch.schema_version)

    def require_annotation(self, uow: UnitOfWork, annotation_id: UUID) -> Annotation:
        """The annotation, checked through its asset's project.

        An annotation in another workspace reads as missing rather than as
        forbidden — the rule every other service here follows. A *stored*
        annotation whose asset or project is gone is neither: those are
        ``ON DELETE CASCADE`` guarantees failing, so they are reported as
        corruption.
        """
        annotation = uow.annotations.get(annotation_id)
        if annotation is None:
            raise AnnotationNotFound(
                f"no annotation {annotation_id} in workspace {self._workspace.workspace.name!r}"
            )
        asset = uow.assets.get(annotation.asset_id)
        if asset is None:
            raise WorkspaceCorrupt(
                f"annotation {annotation.id} points at asset {annotation.asset_id}, "
                f"which does not exist"
            )
        project = uow.projects.get(asset.project_id)
        if project is None:
            raise WorkspaceCorrupt(
                f"asset {asset.id} points at project {asset.project_id}, which does not exist"
            )
        if project.workspace_id != self._workspace.workspace_id:
            raise AnnotationNotFound(
                f"no annotation {annotation_id} in workspace {self._workspace.workspace.name!r}"
            )
        return annotation


def _attributed(
    uow: UnitOfWork,
    annotations: Sequence[Annotation],
    suggested_by: Sequence[LabelSource | None],
    offers_of: Callable[[str | None], Sequence[ServedCapability]] | None,
) -> list[Annotation]:
    attributed = list(annotations)
    read: dict[UUID, tuple[InferenceConnection, Sequence[ServedCapability]] | None] = {}

    def resolved(
        connection_id: UUID,
    ) -> tuple[InferenceConnection, Sequence[ServedCapability]] | None:
        if connection_id not in read:
            found = uow.inference_connections.get(connection_id)
            assert offers_of is not None
            read[connection_id] = None if found is None else (found, offers_of(found.model_family))
        return read[connection_id]

    for index, source in enumerate(suggested_by):
        if source is None:
            continue
        with _blaming(index):
            if isinstance(source, ConflictingSources):
                raise InvalidAnnotation(
                    "a label carries suggested_by or suggested_in_browser, never both: "
                    "the model ran on the server or in the browser"
                )
            if isinstance(source, BrowserSuggestionSource):
                record = browser_inference(attributed[index], source)
                attributed[index] = attributed[index].model_copy(update={"inference": record})
                continue
            known = resolved(source.connection_id)
            if known is None:
                raise InvalidAnnotation(
                    f"suggested_by names connection {source.connection_id}, which does not "
                    "exist; leave suggested_by out to write the label without a record"
                )
            connection, offers = known
            stages: list[InferenceConnection] = []
            for stage in source.components:
                ran = resolved(stage.connection_id)
                if ran is None:
                    raise InvalidAnnotation(
                        f"connection {stage.connection_id} ran the "
                        f"{stage.component.role.value} of this label, which does not exist "
                        "any more; leave suggested_by out to write the label without a record"
                    )
                stages.append(ran[0])
            annotation = attributed[index]
            record = suggestion_inference(annotation, source, connection, offers, stages)
            attributed[index] = annotation.model_copy(update={"inference": record})
    return attributed


@contextmanager
def _blaming(index: int) -> Iterator[None]:
    """Name item ``index`` as the one at fault in whatever escapes this block.

    All four writes here are all-or-nothing over a ``Sequence``, so a caller
    that gets a refusal has no way to work out *which* annotation caused it —
    nothing was written, and the message names a class or an attribute rather
    than a position. ``VisionSetError.index`` is that position, and setting it
    here rather than at each raise site keeps the five refusals in ``_validate``
    ignorant of the loop they happen to be called from.

    A no-op on success, and it re-raises rather than swallowing.
    """
    try:
        yield
    except VisionSetError as exc:
        exc.index = index
        raise


def require_asset_in_job(job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse an asset this job does not carry, in ``JobService``'s vocabulary."""
    if asset_id not in job.progress:
        raise AssetNotInJob(
            f"job {job.id} does not carry asset {asset_id}; a job's assets are fixed "
            f"when its batch is approved"
        )


def _assets_of_stored(uow: UnitOfWork, annotation_ids: Iterable[UUID]) -> set[UUID]:
    """The assets the stored annotations among these ids sit on; an unknown id adds none."""
    stored = (uow.annotations.get(annotation_id) for annotation_id in annotation_ids)
    return {annotation.asset_id for annotation in stored if annotation is not None}


def require_writable(job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse an asset whose progress says its labeling is over.

    The membership check first, because "this job does not carry that asset" is
    the more basic complaint and answering it second would report an asset's
    progress as the reason a *different* job's asset was refused.

    Only ``add``, ``update`` and ``delete`` call this — ``enter_unreviewed``
    has its own, narrower checks, ``_require_untouched`` and
    ``_require_unjudged`` below, because ``unannotated`` is legal here but is
    the *only* thing legal there.
    :meth:`AnnotationService.for_asset` reads through ``require_asset_in_job``
    alone, because reading back what a reviewer accepted is exactly what a
    reviewer does.
    """
    require_asset_in_job(job, asset_id)
    progress = job.progress[asset_id]
    if progress not in WRITABLE_PROGRESS:
        legal = ", ".join(sorted(state.value for state in WRITABLE_PROGRESS))
        raise AssetNotWritable(
            f"asset {asset_id} in job {job.id} is {progress.value!r}, so its labels are "
            f"settled; annotations are only written while an asset is {legal}"
        )


class _AssetReads:
    """Each asset, and each source, read from the store once per call.

    One per write, built after its lock is taken and dropped when it returns.
    Its caller holds the write lock and writes nothing between the first read
    and the last check, and nothing in this service writes an asset or a
    source, so a remembered row is the row the store would answer with again.
    """

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._assets: dict[UUID, Asset | None] = {}
        self._sources: dict[UUID, Source | None] = {}

    def asset(self, asset_id: UUID) -> Asset | None:
        if asset_id not in self._assets:
            self._assets[asset_id] = self._uow.assets.get(asset_id)
        return self._assets[asset_id]

    def source(self, source_id: UUID) -> Source | None:
        if source_id not in self._sources:
            self._sources[source_id] = self._uow.sources.get(source_id)
        return self._sources[source_id]


def require_geometry_on_asset(
    uow: UnitOfWork, annotation: Annotation, reads: _AssetReads | None = None
) -> None:
    """Refuse a spatial annotation wholly outside its measured asset, a polygon
    with no width or no height, a 3D one on an image with no calibration that
    fits it or on a scan whose source declares no frame, and a pixel-space one
    on a point cloud.

    Every caller holds the write lock before this runs, so the calibration read
    here cannot be changed before the label commits; ``CalibrationService``'s
    sets and clears take the same lock before checking for 3D labels. A caller
    checking many labels passes one ``reads`` so each asset is read once.

    Raises:
        CalibrationMissing: a 3D label on an image with no effective
            calibration, or on a scan with no declared frame.
        CalibrationResolutionMismatch: the effective calibration was measured at
            a size other than the asset's.
        InvalidAnnotation: a pixel-space shape on a point cloud, or a polygon
            with no width or no height.
        AnnotationGeometryOutOfBounds: a shape with no overlap with its asset's
            frame, a box that only touches the frame's border, or a mask that is
            not the asset's size.
    """
    if reads is None:
        reads = _AssetReads(uow)
    asset = reads.asset(annotation.asset_id)
    if asset is None:
        raise WorkspaceCorrupt(
            f"annotation {annotation.id} names asset {annotation.asset_id}, which does not exist"
        )
    if not geometry_fits_modality(annotation.geometry, modality=asset.modality):
        raise InvalidAnnotation(
            f"asset {asset.id} is a {asset.modality}, which has no pixels for a "
            f"{annotation.geometry.type.value} to be drawn in; label a scan in 3D or with a tag"
        )
    reference = geometry_reference(annotation.geometry, modality=asset.modality)
    if reference is not None:
        source = None if asset.source_id is None else reads.source(asset.source_id)
        if reference == "calibration":
            require_calibration(asset, source)
        else:
            require_scan_frame(asset, source)
    if isinstance(annotation.geometry, MaskGeometry) and not mask_fits_asset(
        annotation.geometry, width=asset.width, height=asset.height
    ):
        height, width = annotation.geometry.size
        raise AnnotationGeometryOutOfBounds(
            f"a {height} by {width} mask cannot label asset {asset.id}, whose pixel frame is "
            f"{asset.height} by {asset.width}; a mask's size is its asset's [height, width]"
        )
    if isinstance(annotation.geometry, PolygonGeometry) and extent_of(annotation.geometry) is None:
        raise InvalidAnnotation(
            f"a polygon annotation on asset {asset.id} has no width or no height, "
            "so it covers nothing"
        )
    if not geometry_intersects_asset(annotation.geometry, width=asset.width, height=asset.height):
        raise AnnotationGeometryOutOfBounds(
            f"a {annotation.geometry.type.value} annotation on asset {asset.id} has no overlap "
            f"with its {asset.width} by {asset.height} pixel frame"
        )


def _require_same_maker(
    current: Annotation, replacement: Annotation | AnnotationReplacement
) -> None:
    """Refuse an edit that claims a label was made by something else, or scored otherwise."""
    if replacement.provenance != current.provenance:
        raise InvalidAnnotation(
            f"annotation {current.id} is {current.provenance!r} and an edit cannot make it "
            f"{replacement.provenance!r}; who made a label is kept, so send the stored provenance"
        )
    for field, sent, stored in (
        ("model_ref", replacement.model_ref, current.model_ref),
        ("confidence", replacement.confidence, current.confidence),
    ):
        if sent is not None and sent != stored:
            raise InvalidAnnotation(
                f"annotation {current.id} has {field} {stored!r} and an edit cannot make it "
                f"{sent!r}; who made a label is kept, so send the stored {field} or leave it out"
            )


def _require_track_class(uow: UnitOfWork, current: Annotation, replacement: Annotation) -> None:
    """Refuse an edit that would take an observed annotation off its track's class or geometry."""
    observation = uow.observation_of(current.id)
    if observation is None:
        return
    track = uow.tracks.get(observation.track_id)
    if track is not None and track.label_class != replacement.label_class:
        raise TrackClassMismatch(
            f"annotation {current.id} is observed by track {track.id}, which is "
            f"{track.label_class!r}; change the track's class to change it"
        )
    require_trackable(uow, replacement)
    if track_geometry_kind(replacement.geometry.type) is not track_geometry_kind(
        current.geometry.type
    ):
        require_track_geometry(
            uow, observation.track_id, replacement.geometry.type, besides=current.id
        )


def require_trackable(uow: UnitOfWork, annotation: Annotation) -> None:
    """Refuse an annotation a track may not observe.

    A track follows a 2D label on an image and a ``cuboid_3d`` on a scan.

    Raises:
        InvalidAnnotation: the annotation is a 3D label on an image, or a scan
            label other than a cuboid.
    """
    asset = uow.assets.get(annotation.asset_id)
    if asset is None:
        raise WorkspaceCorrupt(
            f"annotation {annotation.id} names asset {annotation.asset_id}, which does not exist"
        )
    if asset.modality == "point_cloud":
        if annotation.geometry.type is not GeometryType.CUBOID_3D:
            raise InvalidAnnotation(
                f"annotation {annotation.id} is a {annotation.geometry.type.value} on a scan, "
                f"and a track follows a scan's cuboid_3d labels only"
            )
    elif geometry_reference(annotation.geometry, modality=asset.modality) is not None:
        raise InvalidAnnotation(
            f"annotation {annotation.id} is a {annotation.geometry.type.value}, and a "
            f"track follows an image's 2D labels only"
        )


def require_track_geometry(
    uow: UnitOfWork, track_id: UUID, geometry: GeometryType, *, besides: UUID | None = None
) -> None:
    """Refuse a geometry kind the track's other observations do not have.

    Every observation of one track has one geometry kind, its type with a
    rotated box counted as a box, so the first one other than ``besides``
    answers for all of them. A track that mixed kinds before the rule keeps
    them; only a write that adds an observation or changes one's kind is judged.

    Raises:
        TrackGeometryMismatch: the track observes another geometry type.
    """
    for observation in uow.track_observations.list(track_id):
        if observation.annotation_id == besides:
            continue
        observed = uow.annotations.get(observation.annotation_id)
        if observed is None:
            raise WorkspaceCorrupt(
                f"track {track_id} observes annotation {observation.annotation_id}, "
                f"which does not exist"
            )
        if track_geometry_kind(observed.geometry.type) is not track_geometry_kind(geometry):
            raise TrackGeometryMismatch(
                f"track {track_id} follows {observed.geometry.type.value} labels, and this "
                f"one is a {geometry.value}; a track never mixes geometry types"
            )
        return


def _require_model_made(annotation: Annotation) -> None:
    """Refuse a label this door was not built for."""
    if annotation.provenance != "model":
        raise AnnotationNotFromModel(
            f"annotation {annotation.id} is {annotation.provenance!r}, and only a model's "
            f"labels enter unattended; a person's labels are written through add"
        )


def _require_underived(annotations: Sequence[Annotation]) -> None:
    """Refuse a caller-supplied derivation record: only an acceptance writes one."""
    for index, annotation in enumerate(annotations):
        if annotation.derivation is not None:
            error = InvalidAnnotation(
                f"annotation {annotation.id} carries a derivation record, which only accepting "
                "a proposal writes; leave derivation out"
            )
            error.index = index
            raise error


def _require_imported(annotation: Annotation) -> None:
    if annotation.provenance != "import":
        raise InvalidAnnotation(
            f"annotation {annotation.id} is {annotation.provenance!r}, and only an import's "
            f"labels enter a batch before approval"
        )


def _require_held_only_here(
    asset_id: UUID,
    batch: Batch,
    members: set[UUID],
    trunk: frozenset[UUID],
    elsewhere: set[UUID],
) -> None:
    """Refuse an asset whose labels another batch, or the trunk, already answers for.

    Annotations hang off the asset, so a label written here would also appear
    in every other batch holding it and, for a trunk member, in the dataset
    itself without review.
    """
    if asset_id not in members:
        raise AssetNotInBatch(f"asset {asset_id} is not in batch {batch.name!r}")
    if asset_id in trunk:
        raise AssetNotWritable(
            f"asset {asset_id} is already in the dataset; an import never writes labels "
            f"into the trunk"
        )
    if asset_id in elsewhere:
        raise AssetNotWritable(
            f"asset {asset_id} is also in another batch, so labels written here would land "
            f"in that batch's work too; an import only labels assets no other batch holds"
        )


def _require_untouched(uow: UnitOfWork, job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse an asset somebody has already worked, without erasing what they did.

    The membership check first, on ``require_writable``'s reasoning: "this job
    does not carry that asset" is the more basic complaint.

    Progress alone does not prove untouched: ``annotated -> skipped ->
    unannotated`` is a legal sequence under ``JobService.mark`` that deletes no
    labels, so a restored asset can read ``unannotated`` while a person's boxes
    still sit on it. This checks both, in the same transaction, so a model's
    labels are refused from landing beside a person's rather than only from
    landing on a progress value that lied about it.
    """
    require_asset_in_job(job, asset_id)
    progress = job.progress[asset_id]
    if progress is not AssetProgress.UNANNOTATED:
        raise AssetNotWritable(
            f"asset {asset_id} in job {job.id} is {progress.value!r}, so somebody has "
            f"already worked it; a model's labels only enter an asset nothing has touched"
        )
    if uow.annotations.list(asset_id):
        raise AssetNotWritable(
            f"asset {asset_id} in job {job.id} reads 'unannotated' but already carries "
            f"annotations from work that was skipped and then restored; a model's labels "
            f"only enter an asset nothing has touched, including its history"
        )


def _require_unjudged(job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse to supersede labels on a frame anybody has judged.

    ``pre_labeled`` is the only progress where every label is a model's and no
    person has touched the frame; a confirmed, edited or skipped frame records
    a decision, and a re-run must not undo one.
    """
    require_asset_in_job(job, asset_id)
    progress = job.progress[asset_id]
    if progress is not AssetProgress.PRE_LABELED:
        raise AssetNotWritable(
            f"asset {asset_id} in job {job.id} is {progress.value!r}, so somebody has judged "
            f"it; a model's labels only replace labels nobody has judged"
        )


def _require_outside_trunk(asset_ids: Iterable[UUID], trunk: frozenset[UUID]) -> None:
    """Refuse to supersede labels on a frame that is already in the trunk.

    ``pre_labeled`` is read per job, and a batch cut over an already-promoted
    asset opens it ``pre_labeled`` because every label on it is a model's — so
    that progress alone cannot tell "a model's guess nobody judged" from "a
    model's box a person confirmed in an earlier batch". Trunk membership can:
    promotion is only ever from a completed batch, so a member's labels were
    judged. Replacing them would delete confirmed work, and a release cut before
    the next batch settles would carry what the replacement wrote instead.
    """
    for asset_id in asset_ids:
        if asset_id in trunk:
            raise AssetNotWritable(
                f"asset {asset_id} is already in the dataset, so its labels were confirmed in "
                f"a completed batch; a model's labels only replace labels nobody has judged"
            )


def confirmed_elsewhere(
    uow: UnitOfWork,
    job: AnnotationJob,
    batch_id: UUID,
    asset_ids: Collection[UUID],
    *,
    first_write_into: Dataset | None = None,
) -> frozenset[UUID]:
    """Those of ``asset_ids`` a confirmation in another batch protects from ``job``.

    A confirmation is another batch's job holding the frame at a
    ``CONFIRMED_PROGRESS`` state that a person put it in — its move is stamped —
    or that its batch's completion settled (#1211). A state seeded at approval
    and never moved in a batch still open is nobody's confirmation.

    It protects unless ``job`` provably wrote the frame after it. ``job``'s
    stamp is its last write there, and every model label on the frame dates from
    that write or later, since a write lands only on an empty frame or replaces
    every model label. A stamped confirmation older than it judged other labels.
    An unstamped one was seeded at approval or predates the stamp, so it is not
    a person's judgment of anything this job wrote. A tie, or a ``job`` with no
    stamp, protects.

    ``first_write_into``, the project's dataset, asks about a frame ``job`` holds
    no model label on (#1801). ``job``'s own stamp excuses nothing there, since a
    person's delete here is a write that says nothing about what the other batch
    judged. A completed batch counts only while the frame is outside that dataset:
    until then promoting the batch would admit the model's label as judged.
    Completing does not promote, so batch state alone cannot tell.
    """
    held = uow.progress_held(asset_ids, progress=CONFIRMED_PROGRESS, outside_batch=batch_id)
    confirmations: dict[UUID, list[datetime | None]] = {}
    in_open_batch: set[UUID] = set()
    for each in held:
        completed = each.batch_state in PROMOTABLE_STATES
        if each.touched_at is not None or completed:
            confirmations.setdefault(each.asset_id, []).append(each.touched_at)
            if not completed:
                in_open_batch.add(each.asset_id)
    if first_write_into is not None:
        only_completed = confirmations.keys() - in_open_batch
        if only_completed:
            only_completed -= member_asset_ids_of(uow, first_write_into)
        return frozenset(in_open_batch | only_completed)
    return frozenset(
        asset_id
        for asset_id, stamps in confirmations.items()
        if not _written_after(uow.asset_touched(job.id, asset_id), stamps)
    )


def _written_after(written: datetime | None, confirmations: Iterable[datetime | None]) -> bool:
    return written is not None and all(
        confirmed is None or confirmed < written for confirmed in confirmations
    )


def _require_not_judged_elsewhere(asset_id: UUID, judged: frozenset[UUID]) -> None:
    if asset_id in judged:
        raise AssetNotWritable(
            f"asset {asset_id} was confirmed in another batch (annotated, under review or "
            f"accepted there) that is still open or not yet promoted; a model's labels cannot "
            f"enter an asset whose labels that batch could still promote as judged"
        )


def _require_unconfirmed(asset_ids: Iterable[UUID], confirmed: frozenset[UUID]) -> None:
    """Refuse to supersede labels another batch confirmed, open, completed or promoted.

    ``_require_outside_trunk`` closes the case after promotion; this closes it
    from the moment of confirmation on.
    """
    for asset_id in asset_ids:
        if asset_id in confirmed:
            raise AssetNotWritable(
                f"asset {asset_id} was confirmed in another batch (annotated, under review or "
                f"accepted there); a model's labels only replace labels nobody has judged"
            )


def _tags_already_on(
    uow: UnitOfWork,
    asset_ids: set[UUID],
    *,
    ignoring: set[UUID] | None = None,
) -> set[tuple[UUID, str]]:
    """Which ``(asset, class)`` pairs already carry a classification tag.

    Read once for the whole call rather than per annotation: the port's only
    query shape is one ``parent_id``, so this is one ``list`` per asset touched,
    and a per-annotation check would repeat them.

    ``ignoring`` is what makes an *update* able to move a tag: the row being
    replaced is itself one of the stored ones, and judging a replacement against
    a set that still contains it would refuse every no-op edit.

    Reads the store, which is the one thing ``validate_schema_annotation``
    deliberately never does — so it lives here, beside its callers, rather
    than inside it. Schema judgement is a pure function of the annotation and
    the version.
    """
    skip = ignoring or set()
    return {
        (stored.asset_id, stored.label_class)
        for asset_id in asset_ids
        for stored in uow.annotations.list(asset_id)
        if stored.id not in skip and isinstance(stored.geometry, ClassificationGeometry)
    }


def _require_untagged(tagged: set[tuple[UUID, str]], annotation: Annotation) -> None:
    """Refuse a second tag of one class on one asset, and record the first.

    Mutates ``tagged`` on the way through, which is what catches a duplicate
    *within* one request — ``add`` is all-or-nothing, so without it the index
    would refuse at commit time, where the ``index`` a caller is told about
    cannot be reconstructed.
    """
    if not isinstance(annotation.geometry, ClassificationGeometry):
        return
    key = (annotation.asset_id, annotation.label_class)
    if key in tagged:
        raise DuplicateClassificationTag(
            f"asset {annotation.asset_id} already carries a "
            f"{annotation.label_class!r} classification tag"
        )
    tagged.add(key)


def _validate(annotation: Annotation, schema: AnnotationSchema) -> None:
    validate_schema_annotation(
        label_class=annotation.label_class,
        geometry=annotation.geometry,
        attributes=annotation.attributes,
        schema=schema,
    )


def _pre_labels_accepted_over(
    uow: UnitOfWork, job: AnnotationJob, proposed: Sequence[Annotation]
) -> dict[UUID, str]:
    """The labels each ``pre_labeled`` asset holds before a write adding only a model's shapes.

    An asset that also receives a person's own label is left out: drawing on a
    frame is taking it over, not accepting.
    """
    by_hand = {a.asset_id for a in proposed if a.provenance != "model"}
    return {
        asset_id: labels_revision(uow.annotations.list(asset_id))
        for asset_id in dict.fromkeys(a.asset_id for a in proposed)
        if asset_id not in by_hand and job.progress[asset_id] is AssetProgress.PRE_LABELED
    }


def _refresh_progress(
    uow: UnitOfWork,
    job: AnnotationJob,
    asset_ids: Iterable[UUID],
    *,
    judged: bool = True,
    accepted_over: Mapping[UUID, str] | None = None,
) -> None:
    """Move each touched asset to wherever its annotations now put it.

    Inside the caller's transaction, so labels and progress commit together —
    never by calling ``JobService.mark``, which would open a second session and
    write from it while this one is still open.

    ``SqlRepository.add`` and ``delete`` flush, so the re-read below sees what
    this call just did.

    The write is ``set_asset_progress``, guarded on the value this move was
    derived from, and **not** ``annotation_jobs.update`` — that replaces the whole
    job, so two annotators labeling two different assets of one job would each put
    back the other's progress as they read it. A guard that fails aborts
    the whole call, and that is the right outcome rather than a harsh one: this
    service is all-or-nothing, so the labels roll back with it, and a caller that
    reads again derives its progress from a state that is actually there.

    **The write happens even when the progress does not move**, which is the one
    place this function does something for a reason other than progress. Most
    labeling leaves an asset exactly where it was — the second box on a frame
    that was already ``annotated`` — and that is still somebody working in this
    batch. Writing the value it already holds is what stamps ``touched_at``, and
    it costs nothing else: the guard is ``progress = current``, which is
    satisfied by construction unless somebody moved the asset underneath this
    call — in which case the refusal below is exactly as welcome as it is for a
    move that changes something.

    One timestamp for the whole call rather than one per asset, because a caller
    that labeled six frames in one request did that at one moment.

    ``judged`` is passed through to the domain rule rather than decided here: which
    of two entry states a write earns is a domain question, and this function's job
    is to commit whatever answer comes back inside the caller's transaction.

    ``accepted_over`` is what :func:`_pre_labels_accepted_over` read before an
    acceptance. It stays on the asset through every judged label write, wherever the
    write moves it: one save sends its deletes, edits and creations as separate calls,
    so the frame may pass through ``unannotated`` or ``pre_labeled`` on the way to the
    labels the person meant. A write that leaves exactly the recorded labels has undone
    the acceptance. A label a track observes counts as judged, because observing one is
    a person's act on the frame and a re-run would delete it from the track.
    """
    entered = accepted_over or {}
    touched_at = datetime.now(UTC)
    for asset_id in dict.fromkeys(asset_ids):
        remaining = uow.annotations.list(asset_id)
        current = job.progress[asset_id]
        accepted = entered.get(asset_id)
        if accepted is None and judged:
            accepted = uow.pre_labeled_revision(job.id, asset_id)
        undone = (
            accepted is not None
            and accepted == labels_revision(remaining)
            and all(uow.observation_of(one.id) is None for one in remaining)
        )
        if undone and current is AssetProgress.PRE_LABELED:
            # Already back in review, and written again as it stands: a person's own
            # edit takes the frame over, and repeating it must not hand it back.
            accepted = None
        moved = progress_after_annotating(
            current,
            has_annotations=bool(remaining),
            judged=judged,
            acceptance_undone=undone,
        )
        target = current if moved is None else moved
        stored = uow.set_asset_progress(
            job.id,
            asset_id,
            expected=current,
            progress=target,
            touched_at=touched_at,
            pre_labeled_revision=accepted,
        )
        if stored is not None and stored is not target:
            raise StaleWrite(
                f"asset {asset_id} in job {job.id} was {current.value!r} when these labels were "
                f"written and is {stored.value!r} now; nothing was saved — read it again and "
                f"write again"
            )
