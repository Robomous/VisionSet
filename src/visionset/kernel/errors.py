# usage: from visionset.kernel import EntityNotFound, VisionSetError
"""Domain errors raised by the kernel.

Every error the kernel raises derives from ``VisionSetError``, so a delivery
surface can translate the whole family to an HTTP status or an exit code with a
single ``except`` clause. The kernel NEVER raises a framework exception —
``HTTPException`` and friends belong to the boundary, not here.

Persistence, workspace, project, schema, batch, job, annotation, dataset, release,
media and token errors live here; later services add their own as they land.
"""

from __future__ import annotations


class VisionSetError(Exception):
    """Base class for every error the kernel raises."""

    index: int | None = None
    """Which item of a sequence the caller passed is the one at fault.

    A typed class-level default rather than a constructor parameter, so every
    error in this module is still constructible from one message and nothing in
    the hierarchy has to opt in. A service that takes a ``Sequence`` — today
    only ``AnnotationService.add``/``update``/``delete`` — sets it on the way
    out of its per-item loop; everything else leaves it ``None``.

    It is a kernel fact, not a delivery one: "the third annotation you gave me"
    is about the call, and a surface reporting a bulk write cannot recover the
    position afterwards because the refusal is raised before anything is
    written. ``error_codes.error_detail`` publishes it as ``detail.index``.
    """


class EntityNotFound(VisionSetError):
    """An operation addressed an entity id that is not in the store."""


class EntityAlreadyExists(VisionSetError):
    """An insert collided with an existing primary key."""


class ConstraintViolated(VisionSetError):
    """The store refused a write that broke one of its constraints.

    A foreign key with no parent, or a uniqueness rule the store enforces on the
    services' behalf. The translation happens in the adapter so that no
    SQLAlchemy exception ever escapes the kernel.

    A violation ends the transaction it happened in: SQLAlchemy refuses further
    work on it, so a service cannot catch this and carry on. That is why service
    rules check *before* writing rather than relying on the write to fail.
    """


class NotAWorkspace(VisionSetError):
    """There is no VisionSet workspace at that path.

    Either nothing is there, or the directory holds no metadata store — the
    presence of the database file is what makes a directory a workspace.
    """


class WorkspaceNotEmpty(VisionSetError):
    """``init`` refused to create a workspace over existing content.

    Initializing never writes into a directory that already holds something.
    The safe failure is refusing, not merging.
    """


class WorkspaceAlreadyExists(VisionSetError):
    """``init`` was pointed at a directory that is already a workspace.

    Separate from ``WorkspaceNotEmpty`` because the remedy differs: open it.
    """


class WorkspaceCorrupt(VisionSetError):
    """The workspace layout is present but unusable, whatever the cause.

    A metadata store that is not a readable database, that carries no VisionSet
    schema, or that does not hold exactly one workspace row — and also the
    environmental failures that leave nothing to work with: a file that cannot
    be opened, a disk I/O error. Distinct from ``NotAWorkspace``
    (nothing there), from ``WorkspaceFormatTooNew`` (readable, merely newer than
    this build), and from ``WorkspaceBusy`` (fine, just held by someone else).

    "Corrupt" is the widest of these on purpose: it is where the adapter files
    everything it could not open, read or write for a reason the caller cannot
    fix by waiting. The two environmental failures with a remedy of their own
    are the exceptions, because their remedy is not "look at the file":
    ``WorkspaceDiskFull`` and ``WorkspaceNotWritable``.
    """


class WorkspaceDiskFull(VisionSetError):
    """The disk holding the workspace has no space left for this write.

    Nothing is damaged, and it is not transient the way ``WorkspaceBusy`` is:
    retrying unchanged fails again until someone frees space. Deliberately not a
    ``WorkspaceCorrupt``, whose remedy is to inspect the file; here the remedy is
    to free space on the disk and repeat the operation. The message names what
    was being written, never a path.
    """


class WorkspaceNotWritable(VisionSetError):
    """The operating system refused a write into the workspace.

    A permission failure, or a read-only file system. Nothing is damaged: the
    process that runs VisionSet cannot write where it needs to. The message names
    the part of the workspace that refused (its database, blob store, exports or
    uploads) and not a path, because an absolute path is a server-side detail.
    """


class WorkspaceBusy(VisionSetError):
    """Another connection holds the workspace and the wait ran out.

    Transient, unlike ``WorkspaceCorrupt``: nothing is wrong with the file,
    something else is writing to it. The remedy is to retry, which is the whole
    reason this is its own error rather than a flavour of corruption — a surface
    can answer it with a retry-after where corruption gets a hard failure.

    Raised when a write waited out the store's ``busy_timeout`` behind another
    writer. Under WAL a reader never reaches here, because readers do not
    contend with the writer at all.
    """

    #: As ``PreLabelRunConflict.launched``, for a queued pre-label launch.
    launched: object | None = None


class WorkspaceFormatTooNew(VisionSetError):
    """The stored ``format_version`` is newer than this VisionSet understands.

    Migrations only ever run forward, so a workspace written by a later version
    is unreadable rather than silently downgraded.
    """


class WorkspaceSchemaMismatch(VisionSetError):
    """The workspace's schema is not the one its stamped generation names.

    ``format_version`` says which generation a file holds, and the whole of that
    claim rests on every schema change arriving with a version to go with it.
    When one does not, a file carries the old shape under the current number and
    nothing about the stamp can tell it apart from a current file — the store
    opens it, and the first statement naming a column the file lacks fails deep
    inside a request, as an opaque 500 from a route with no connection to the
    real problem.

    So the store compares what it found against what it declares, and refuses
    here instead. Deliberately not a ``WorkspaceCorrupt``: nothing is damaged.
    This is a valid database of a different generation, and saying "corrupt"
    would send whoever reads it looking at their disk. It is also not a
    ``WorkspaceFormatTooNew``, which is about a *stated* difference; this is the
    difference nobody stated.

    The message names the table and the column, because the remedy depends on
    which way the gap runs and neither answer is guessable from "it broke".

    Two more doors raise it, before anything is written: a migration that finds a
    table or declared column missing, and a 0.0.1b1 or 0.0.1b2 workspace whose
    tables are not the ones those builds wrote, which the converter will not carry.
    """


class BackupDestinationRefused(VisionSetError):
    """A backup cannot be written where it was asked to go.

    The destination already holds something, is a file, or lies inside the
    workspace being backed up — a backup inside its own workspace would be copied
    into the next one. A backup never merges into or overwrites anything, so the
    remedy is a different path, or an empty directory.
    """


class BackupVerificationFailed(VisionSetError):
    """A backup does not match its own manifest, so it is not restored.

    A file is missing, changed or unlisted, the database fails its integrity
    check, or the manifest itself cannot be read. Nothing was written. Run
    ``verify`` on the backup to see every finding; the remedy is another backup.
    """


class RestoreDestinationRefused(VisionSetError):
    """A restore writes only into a fresh directory, and this one is not.

    The destination already holds something, is a file, or lies inside the
    backup. A restore never overwrites a workspace, including the one the backup
    was taken from: restore beside it and swap the directories yourself. A recovery
    refuses its destination the same way, or one inside the workspace it recovers.
    """


class WorkspaceRecoveryNotNeeded(VisionSetError):
    """A recovery was asked for a workspace this build opens as it is.

    It is current, or an ordinary upgrade brings it there. Nothing was written: open it.
    """


class InvalidName(VisionSetError):
    """A name was blank once surrounding whitespace was removed, too long, held a
    control character or half a character, or — for a release tag — was not a slug."""


class ProjectNameTaken(VisionSetError):
    """Another project in this workspace already uses that name.

    Names are unique per workspace, ignoring case and surrounding whitespace.
    The rule is enforced twice on purpose — see ``WorkspaceService``.
    """


class ProjectNotFound(VisionSetError):
    """No project with that id lives in this workspace.

    Deliberately not an ``EntityNotFound``: that one means a row was missing
    where the store required one (an ``update`` against a vanished primary key),
    which is a programming error. This one is the ordinary answer to a caller
    naming a project that was never created, or was deleted, or belongs to a
    different workspace — a delivery surface turns it into a 404, not a 500.
    """


class ConfirmationRequired(VisionSetError):
    """A destructive operation was called without ``confirm=True``.

    The guard is a parameter rather than a prompt because the kernel has no
    terminal and no user: every surface — CLI, REST, MCP — asks in its own
    idiom and then passes the answer down. Refusing by default means a caller
    that forgets to ask cannot delete anything by accident.

    This guards the destruction of *data*. Narrowing a *contract* — a schema
    version that removes a class — is guarded by ``allow_destructive`` and
    ``DestructiveSchemaChange`` instead, because the two have different
    remedies and should not be caught by one ``except``.

    These methods are deliberately exempt, and each is somebody's ordinary edit
    loop rather than the destruction of a lifecycle entity:

    - ``AnnotationService.delete`` — drawing a box, looking at it and taking it
      off again is annotating. The batch gate is the guard: once the work closes,
      nothing can touch those labels at all.
    - ``DatasetService.remove_asset`` — curating the trunk. Nothing is destroyed:
      the asset, its annotations and its blob all stay, and the append-only
      change log records the removal, so the state before it is still on record
      and re-promoting is an informed decision rather than an undo nobody kept.
    - ``TrackService.delete`` and ``delete_with_annotations`` — a track is a
      link between annotations, and both pass the same write gate as
      ``AnnotationService.delete`` over every observation, which the second
      calls for the annotations themselves.

    An exemption is a decision written down here. Do not add another without one.
    """


class InvalidSchema(VisionSetError):
    """A proposed schema version is not a valid schema.

    Rules that span the whole version: two classes sharing a name, a geometry
    with no implementation. Per-class and per-attribute validity is pydantic's,
    enforced in ``domain/schema.py`` — a malformed ``LabelClass`` cannot be
    constructed in the first place, so it never reaches a service to be
    reported here.
    """


class UnsupportedGeometry(InvalidSchema):
    """A class was bound to a ``GeometryType`` that has no implementation.

    ``GeometryType`` names the whole roadmap; ``IMPLEMENTED_GEOMETRIES`` names
    the part of it an Annotation can actually carry. Declaring a class outside
    that set would create a class nobody could ever label, so it is refused at
    the schema rather than discovered at the first annotation.
    """


class SchemaNotFound(VisionSetError):
    """The project has no schema at all, or not the version that was asked for.

    A project is created without a schema — ``SchemaService.create_version``
    makes version 1 — so this is the ordinary answer for a project nobody has
    given an ontology to yet, not a sign of damage.
    """


class SchemaDraftNotFound(VisionSetError):
    """The project has no draft of that kind.

    Its own refusal rather than ``SchemaNotFound``, which says the project has no
    published *version*. The two are answered by different things and have
    different remedies — one is fixed by publishing, the other by starting a
    draft — and a client that could not tell them apart would offer the wrong
    one. Most projects have no draft most of the time, which is why
    ``SchemaDraftService.get`` answers ``None`` instead and only a caller that
    *needs* one raises this.
    """


class DestructiveSchemaChange(VisionSetError):
    """A proposed version narrows the contract and was not allowed to.

    Destructive means an annotation that was valid under the previous version
    would not be valid under this one: a class removed, a geometry changed, a
    required attribute added, a ``select`` narrowed. Pass
    ``allow_destructive=True`` to proceed — the flag exists so that narrowing
    is always a decision somebody made, never a side effect of an edit.
    """

    #: Which classes the change narrows — a ``tuple[str, ...]``, the blast radius
    #: a confirmation has to name.
    #:
    #: Names only, with no counts, and that is the whole difference from
    #: ``SchemaChangeWouldOrphan.blockers``. This refusal is about *intent* and is
    #: raised before anything on disk is consulted, so attaching counts here would
    #: put a walk over every asset in the project in front of the one refusal that
    #: does not need it — and would invert the "intent first, then facts on disk"
    #: ordering the two gates are built on. A caller who wants the counts asks
    #: ``SchemaService.preview``, which is what it is for.
    #:
    #: A class attribute rather than a constructor parameter, for the reason
    #: ``SchemaChangeWouldOrphan.blockers`` gives.
    classes: object | None = None

    def __init__(self, message: str, *, classes: object | None = None) -> None:
        super().__init__(message)
        if classes is not None:
            self.classes = classes


class SchemaChangeWouldOrphan(VisionSetError):
    """A destructive change was refused because annotations already depend on it.

    Deliberately NOT a subclass of ``DestructiveSchemaChange``: there is no flag
    that overrides this one, and a caller that caught the base class and retried
    with ``allow_destructive=True`` would loop. Migrating existing annotations
    onto a new version is out of scope for M1, and until it exists the kernel
    refuses rather than leaving labels pointing at a class the contract no
    longer describes.
    """

    #: Which classes stand in the way, and how many labels each carries — a
    #: ``tuple[ClassCount, ...]``.
    #:
    #: A class attribute with a ``None`` default and **not** a constructor
    #: parameter, exactly as ``VisionSetError.index`` and
    #: ``LossyExportNotConsented.compatibility`` are — so this error is still
    #: constructible from one message, ``ERROR_RULES``' exact-correspondence test
    #: is untouched, and ``test_every_mapped_error_can_be_constructed_with_one_argument``
    #: still holds. The service sets it as a keyword.
    #:
    #: Typed ``object`` because this module may not import a domain model; the
    #: type comes back at the boundary through an ``isinstance`` narrowing, which
    #: is the same round trip ``compatibility`` makes.
    blockers: object | None = None

    def __init__(self, message: str, *, blockers: object | None = None) -> None:
        super().__init__(message)
        if blockers is not None:
            self.blockers = blockers


class ReleaseContentWouldViolateSchema(VisionSetError):
    """A release's active schema does not describe its candidate annotations."""

    blockers: object | None = None

    def __init__(self, message: str, *, blockers: object | None = None) -> None:
        super().__init__(message)
        if blockers is not None:
            self.blockers = blockers


class InvalidTransition(VisionSetError):
    """A state machine was asked to make a move that is not in its table.

    The legal moves are data — ``BATCH_TRANSITIONS`` and its siblings — so this
    is raised by consulting the table, never by a chain of hand-written guards
    that could disagree with it.
    """


class StaleWrite(VisionSetError):
    """Something moved between the caller's read and the caller's write.

    The concurrency sibling of ``InvalidTransition``: there the move was never in
    the table, here it was legal from the state the caller read and that state is
    no longer the stored one. Two annotators on one frame, or an agent and a
    person on one job — the second write was decided against an answer that had
    already expired.

    Refused rather than applied, because applying it is the defect this exists to
    close: a write judged against a state nobody is in any more lands on top of
    somebody else's and reports success for both. The message names where
    the asset actually is, so the remedy is exactly one round trip — read again,
    decide again, resubmit — and the caller never has to guess whether its own
    write survived.

    Deliberately **not** raised when the stored value is already the one asked
    for. Concurrency does not change what ``JobService.mark`` means: re-stating a
    state an asset is already in is a no-op, whoever else put it there.
    """


class BatchNotFound(VisionSetError):
    """No batch with that id lives in this workspace.

    Like ``ProjectNotFound``, and for the same reason: a batch belonging to
    another workspace reads as missing rather than as forbidden, and a delivery
    surface turns it into a 404 rather than a 500.
    """


class BatchNotEditable(VisionSetError):
    """Membership was changed on a batch that is no longer a draft.

    Deliberately not an ``InvalidTransition``: nothing is transitioning, and the
    remedy is different. After approval the batch is partitioned into jobs
    against a pinned schema, so adding or removing an asset would leave a job
    describing work that no longer exists. Excluding an asset from that point on
    is a per-asset ``skipped`` decision, which is recorded rather than erased.
    """


class BatchImmutable(VisionSetError):
    """A completed batch was told to delete itself.

    ``DELETABLE_STATES`` is everything except ``completed``, and this holds
    **regardless of ``confirm``** — confirmation is for destroying something the
    caller is allowed to destroy, and answering ``ConfirmationRequired`` here
    would name a flag that does not work.

    ``BATCH_TRANSITIONS`` already says a completed batch has no exit. A delete
    that emptied one anyway would be an exit through the back door, and it would
    take the record with it: which assets were labeled, against which pinned
    schema version, and which were deliberately skipped. Releases, promotion and
    any later correction are all read against that.

    Separate from ``BatchNotEditable``, which is about *membership* in a batch
    that is very much still alive. This one says the batch itself stays.
    """


class EmptyBatch(VisionSetError):
    """Approval was asked for on a batch with no assets.

    It would partition into no jobs at all, and a batch completes when all its
    jobs complete — so an empty approved batch is one that can never finish.
    """


class BatchNotComplete(VisionSetError):
    """The batch is not finished, said by whichever service needed it to be.

    Several readings, one refusal, on purpose — the precedent is
    ``BatchNotInAnnotation``, which ``JobService`` and ``AnnotationService``
    share rather than spelling twice:

    - ``BatchService.complete`` raises it when a job is still outstanding.
      Completion is *derived*: the service recomputes it from the jobs rather
      than taking the caller's word.
    - ``BatchService.finish`` raises it when an asset of the batch is still
      unsettled, so the batch does not declare ``complete``.
    - ``DatasetService.promote`` raises it when the batch never reached
      ``completed`` at all.

    All say the same thing to a caller — this batch's work is not done — and
    all have the same remedy, which is to finish it. A second error would only
    make a surface catch two names for one condition. And the reason the gate is
    there in the first place is the last reading: a completed batch is exactly
    what lets its annotated assets into the Dataset.
    """


class JobNotFound(VisionSetError):
    """No annotation job with that id lives in this workspace.

    Like ``BatchNotFound`` and ``ProjectNotFound``: a job belonging to another
    workspace reads as missing rather than as forbidden.
    """


class BatchNotInAnnotation(VisionSetError):
    """Work was attempted on a job whose batch is not open for annotation.

    A batch is open only while it is ``in_annotation``. Before that it is still
    being curated or has only just been approved; after it, the work is closed.
    Either way, recording progress would be describing work on a batch nobody is
    working on.

    ``AnnotationService`` raises this too — writing an annotation into a job
    whose batch is not ``in_annotation`` is the same refusal, and there should be
    one error for it rather than two.
    """


class PreLabelRunConflict(VisionSetError):
    """A pre-labeling run of this job is already live, asked with different settings.

    One live run per annotation job, whoever launched it: an equivalent request
    joins the live run, and one asking for another connection, floor, task,
    prompt, shape selection, label policy or replacement is refused rather than
    started beside it or silently answered with a run it did not ask for. The
    remedy is to wait for the live run to settle, or cancel it, and ask again.
    """

    #: The rows a queued fan-out launch had already queued or joined when this
    #: was met — a ``tuple`` of JSON-ready mappings — so a caller is told of every
    #: row it left live. Set by the launch, not the constructor.
    launched: object | None = None


class PreLabelInputsStale(VisionSetError):
    """This job's interrupted pre-labeling run was made against other inputs than this one.

    Resuming is running again over what is still untouched, and a resumed run
    must answer the way the interrupted one did: the same pinned schema version,
    model revision, floors and range, over a window whose assets hold the same
    content. One that differs is refused rather than mixing two runs' answers in
    one job. The remedy is to ask as the interrupted run was asked, or to ask
    with ``replace_model_labels``, which supersedes its unreviewed labels.
    """


class InvalidPreLabelRange(VisionSetError):
    """A pre-label range covers no position of the job, or too many.

    A range is a window over one job's assets in the job's order, starting at a
    position the job holds and covering a bounded number of them, so one run
    stays a bounded amount of work.
    """


class PreLabelRunFailed(VisionSetError):
    """The live pre-labeling run a request joined, owned by another caller, failed.

    Raised only where a surface wants an error from a fan-out report: the
    joined run's own row carries its reason and code. Asking again starts a new run.
    """


class PreLabelRunSuperseded(VisionSetError):
    """This pre-labeling run's row was settled under it, so it may write nothing more.

    A run writes only while its own row is still ``running`` under the worker
    that holds it. Once somebody settled the row - an explicit recovery, or a
    sweep that found its owner gone - the run stops at its next write and
    leaves that row as it was; what it committed before stays. Asking again
    starts a new run over what is still unlabeled.
    """


class PreLabelRunStale(VisionSetError):
    """The pre-labeling run named is not the job's running run, held by the owner named.

    An explicit recovery is scoped to what its caller saw: the run id and its
    owner. A run that settled, a newer run, a run still queued or another owner
    means the caller acted on an old reading. Read the job's run again.
    """


class PreLabelRunOwnerAlive(VisionSetError):
    """The pre-labeling run's owner process is provably still running on this machine.

    Abandoning is for a run nobody can show is alive. One whose process is
    running here is stopped with a cancel, which it honours at its next asset.
    """


class JobFinished(VisionSetError):
    """Work was attempted on a job that has already been completed.

    ``OPEN_JOB_STATES`` is the two states this allows. A ``completed`` job is a
    statement that every asset in it was dealt with, and ``JOB_TRANSITIONS``
    gives it no way back — so a label written into one, or a progress marker
    moved inside one, would be work the statement does not cover.

    Not a ``BatchNotInAnnotation``, on ``AssetNotWritable``'s reasoning. That one
    is about the *batch* — nobody opened it, or everybody closed it — and applies
    to every job in it at once. This one is about *this job* inside a batch that
    is still open, which is the ordinary case: a batch is partitioned into jobs
    that finish at different times, and the first to finish freezes its own
    frames while its neighbours carry on.

    The remedy is not a move: nothing re-opens a job. Correcting finished work is
    a correction batch, the same forward-only route a completed batch offers.
    """


class JobNotComplete(VisionSetError):
    """A job was told to complete while one of its assets is still unsettled.

    Sibling of ``BatchNotComplete``, and separate from it because the remedy
    differs: there, finish the jobs; here, deal with the assets — label them,
    skip them, or get the outstanding reviews done. ``SETTLED_PROGRESS`` names
    what counts as dealt with.
    """


class AssetNotInJob(VisionSetError):
    """An asset id was addressed in a job that does not carry it.

    A job's assets are fixed at approval, when the batch was partitioned. An
    asset outside that segment belongs to a different job, or to no job at all.
    """


class AssetNotInBatch(VisionSetError):
    """An asset was named for a correction of a batch that never carried it.

    A correction batch is a correction *of what was in* its parent, so admitting
    an asset the parent never held would make the lineage a claim about nothing —
    the child would say "I correct that batch" while working on frames that batch
    never saw.

    The sibling of :class:`AssetNotInJob`, one level up: that one is about a
    partition, this one about membership. Two errors rather than one because the
    remedies differ — an asset outside a job is in another job of the same batch,
    while an asset outside a batch wants an ordinary new batch instead.
    """


class AnnotationNotFromModel(VisionSetError):
    """A label without model provenance was offered to the unreviewed entry path.

    That path exists so unattended prediction can write labels nobody has judged,
    and it moves an asset straight to ``pre_labeled`` — a state the ordinary
    writes cannot reach. Admitting a hand-made label through it would make it a
    way around the write gate rather than a narrow door beside one, so provenance
    is what the door checks.
    """


class AssetNotWritable(VisionSetError):
    """Labels were written onto an asset whose progress says labeling is over.

    ``WRITABLE_PROGRESS`` is the three states this allows — ``unannotated``,
    ``pre_labeled`` and ``annotated`` — and the other three each record a
    decision: skipped, awaiting review, accepted by one. The write is refused
    rather than stored, because stored is worse: a ``skipped`` asset is left out
    of ``PROMOTABLE_PROGRESS``, so the labels would be accepted, kept, and then
    dropped at promotion with nothing telling anybody it happened.

    Not a ``BatchNotInAnnotation``, though the two fire on the same call and one
    reads much like the other. That one is about the *batch* — nobody opened it —
    and its remedy is to start it. This one is about *this asset* inside an open
    batch, and its remedy is to move the progress back where the transition table
    allows (``skipped -> unannotated``) or, where it does not, to correct the work
    in a new batch rather than behind the record's back.

    Not an ``InvalidAnnotation`` either: nothing is wrong with the annotation.
    Catching that base is safe precisely because every member of it is a defect
    in the payload, and this is a defect in the timing.
    """


class InvalidPartition(VisionSetError):
    """The proposed segments are not an exact partition of the batch.

    An asset in two jobs is two annotators labeling it unaware of each other; an
    asset in no job is a batch that can never complete. Both are silent failures,
    so the segments are checked against the batch rather than trusted.
    """


class AssetNotFound(VisionSetError):
    """An asset id does not belong to the project it was used in.

    Same rule as every other cross-scope reference in the kernel: an asset in a
    different project reads as missing, not as forbidden.
    """


class SourceNotFound(VisionSetError):
    """A source id does not belong to the project or workspace it was used in.

    Same rule as every other cross-scope reference in the kernel: a source in a
    different project reads as missing, not as forbidden.

    Note what this is *not*. A path that does not exist on disk is a
    ``FileNotFoundError`` and a path that is a file where a directory was wanted
    is a ``NotADirectoryError`` — both are about the machine, not about the
    workspace, and both stay outside the ``VisionSetError`` tree for the reason
    ``LocalInferenceUnavailable`` stays outside ``MediaError``: they answer
    "what is wrong with this machine?", never "what is wrong with this file?".
    """


class CalibrationResolutionMismatch(VisionSetError):
    """A calibration was measured at a resolution the asset it would apply to does not have.

    Intrinsics scale with the image, so focal lengths measured on a 1920x1080
    frame are wrong for the same camera's 960x540 frame. The remedy is a
    calibration measured at, or rescaled to, the asset's own size.
    """


class CalibrationInUse(VisionSetError):
    """A calibration or scan frame that labels are read against cannot change this way.

    Removing the last calibration an annotated asset resolves to is refused, and
    so is replacing it with a different one, or clearing an asset's override
    onto a different source calibration, since the labels were drawn against
    it. Storing the identical calibration again is not a replacement. The remedy
    is to delete those labels first, or, before clearing or replacing a source's
    calibration, to pin its current values on those assets as their own override.
    Labels in a dataset cannot be deleted, so pinning is the only route there.
    Declaring another scan frame for a point-cloud source whose scans hold 3D
    labels is refused the same way, since those labels would be re-read in other
    axes. An import of scans never re-declares a frame: one into a directory
    whose source declares another frame is refused even while none of its scans
    holds a label, and so is one labelling a scan whose source declares another;
    registering the directory again with the import's frame, which is allowed
    while nothing depends on the old one, is the remedy there.
    """


class CalibrationMissing(VisionSetError):
    """A 3D label or a ray depth map was offered for an asset with nothing to read it against.

    On an image that is a calibration: the asset's own override, else its
    source's, and the remedy is to set one on either, then resubmit the
    identical request. A depth map measured along the ray needs one to become
    z-depth. On a point cloud it is the scan frame its source declares, and the
    remedy is to ingest the scan from a source that declares one.
    """


class CalibrationNotApplicable(VisionSetError):
    """A camera calibration was stated for something that has no camera intrinsics.

    A point-cloud asset, and the point-cloud directory it came from, are read
    against a declared scan frame instead. The remedy is to calibrate the image
    assets this was meant for, not the scans.
    """


class DepthMapInvalid(VisionSetError):
    """A depth map is not a metric depth raster this build can store.

    Its bytes do not decode as one - a wrong magic, a header naming another size
    than the samples hold, an image that is not single-channel float or 16-bit
    integer - an integer image came without its scale and invalid value, a
    pixel holds zero or a negative distance, or a map measured along the ray
    has a calibration whose lens distortion cannot be undone at a measured
    pixel, so that pixel's z-depth is unknown. A pixel without a measurement is
    non-finite (NaN or an infinity), never zero. The remedy is to write invalid
    pixels as NaN and every other one in metres, or to state the scale and the
    invalid count of an integer image, or to correct the distortion or supply
    z-depth, then resubmit.
    """


class DepthResolutionMismatch(VisionSetError):
    """A depth map is not the pixel size of the asset it would be attached to.

    A depth map sits on the asset's own pixel grid and is never resampled on
    write. The remedy is a map measured at, or resampled to, the asset's size.
    """


class DepthNotApplicable(VisionSetError):
    """A depth map was offered for an asset that has no pixel grid to carry one.

    A point-cloud asset holds its own geometry, and depth is a layer on an
    image. The remedy is to attach the map to the image asset it was measured for.
    """


class DepthNotFound(VisionSetError):
    """The asset carries no depth map."""


class EmbeddingInvalid(VisionSetError):
    """An embedding request, subject, model identity or vector is not one this build can use.

    An empty request, a blank model id, revision or preprocessing hash, a vector
    that is empty, holds a NaN or an infinity, or does not match its stated
    dimension, or a provider that answered other subjects than it was asked for.
    The remedy is to correct the request, or the provider that produced the vector.
    """


class EmbeddingNotFound(VisionSetError):
    """The asset holds no stored embedding under that key."""


class TextQueryInvalid(VisionSetError):
    """A text query is not one the text encoder reads: empty, too long, or not plain text.

    Blank once trimmed, longer than the character bound or the encoder's token window,
    holding a control character, or not a string at all. A query is never truncated. The
    remedy is a shorter, plain description.
    """


class TextEncoderUnsupported(VisionSetError):
    """The text encoder is not the curated, admitted pair of the stored image vectors.

    Another checkpoint, one whose admission is not ``admitted``, or one whose text lands
    in another space than the vectors searched: incompatible spaces are never compared.
    Refused before any model runs.
    """


class DepthWouldReplaceSupplied(VisionSetError):
    """A model's estimate would replace a depth map that was supplied, measured or imported.

    An estimate is not a measurement, and replacing a supplied map with one loses
    the map a person or sensor provided. Overridable: the acknowledgement is
    ``replace_supplied``, a decision for the person who supplied the map. The
    remedy is to keep the supplied map, or to estimate again with that
    acknowledgement.
    """


class IngestJobNotFound(VisionSetError):
    """No ingest job with that id lives in this workspace.

    Deliberately **not** ``JobNotFound``, which is an *annotation* job. The two
    are different entities with different lifecycles, and a single ``except``
    catching both would be catching two things because they share a word.
    """


class BackgroundJobNotFound(VisionSetError):
    """No background job with that id lives in this workspace.

    The third error in this file saying "no job", and the third *entity* it says
    it about. ``JobNotFound`` is an annotation job — a slice of human work;
    ``IngestJobNotFound`` is one ingestion run; this is a row on the generic
    executor's queue. They share a word and nothing else, so they stay three
    classes for the reason ``IngestJobNotFound`` gives: one ``except`` catching
    all three would be catching them because of the English.
    """


class UnknownJobType(VisionSetError):
    """Nothing is registered to run work of that type.

    Raised at **enqueue**, not at dispatch, and that placement is the whole
    value: at enqueue there is still a caller to tell, while a job that reaches
    the dispatcher and finds no handler can only be marked failed on a row
    somebody has to go and read. It is therefore a refusal of the request rather
    than an outcome of the work.

    In practice it means one of two things and the message says which is likelier:
    a typo in a job type, or a handler module that was never imported — the
    registry is populated by import, so a type is only known once something has
    named it.
    """


class SchemaVersionConflict(VisionSetError):
    """Two writers raced for the same next version number, and this one lost.

    Version ``N + 1`` is computed from the versions already stored, so two
    concurrent ``create_version`` calls can agree on it; the unique index on
    ``(project_id, version)`` refuses the second. The remedy is to retry, which
    re-reads the maximum and lands on ``N + 2``.
    """


class InvalidAnnotation(VisionSetError):
    """An annotation does not satisfy the schema version its batch pinned.

    The base of the five refusals below, so a delivery surface can turn the
    whole family into one 422 without enumerating them. Catching it is safe in
    a way catching ``DestructiveSchemaChange`` is not: there is no flag that
    overrides any of these, so a caller that catches the base cannot retry its
    way into a loop. The remedy is always to fix the annotation, or to write a
    schema version that describes it.

    Per-*value* validity is not here — an annotation whose ``confidence`` is
    outside [0, 1], or whose ``provenance`` is ``'model'`` with no
    ``model_ref``, cannot be constructed at all (``domain/annotation.py``), so
    it never reaches a service. This family is what needs the schema to judge.
    """


class LabelClassNotInSchema(InvalidAnnotation):
    """The annotation names a class the pinned version does not declare.

    Matched by exact name, like everything else that resolves a class — see
    ``domain/schema_diff.py``. A class the *project* has since added does not
    help: the batch pinned a version at approval, and that is what its work is
    judged against.
    """


class DisallowedGeometry(InvalidAnnotation):
    """The annotation's geometry is not one its class accepts.

    A ``LabelClass`` declares a set of ``geometries``, so this is membership in
    **that class's** set. ``SchemaService.allowed_geometries`` is the union
    across a version's classes — the right answer to "what may this project
    draw?" and the wrong one here, where a polygon under a boxes-only class
    would sail through.
    """


class KeypointCountMismatch(InvalidAnnotation):
    """A keypoints annotation does not carry one point per keypoint its class names.

    The class's keypoint spec fixes the count and the order, so a missing or extra
    point cannot be placed: nothing pads, truncates or reorders the points.
    """


class AnnotationGeometryOutOfBounds(InvalidAnnotation):
    """A spatial annotation has no overlap with its measured asset, or a mask is not its size."""


class DuplicateClassificationTag(InvalidAnnotation):
    """This asset already carries a tag of this class.

    A ``ClassificationGeometry`` has **zero fields** and is frozen, so two tags
    of one class on one asset are the same statement made twice — not two facts
    the way two boxes under one class are. A partial unique index on
    ``(asset_id, label_class)``, restricted to tag geometry, makes it
    unrepresentable; this refusal is so a caller meets a sentence rather than a
    raw ``ConstraintViolated``.

    Deliberately inside the :class:`InvalidAnnotation` family even though it is
    the only one of the six that reads the *store* rather than the schema. What
    puts it here is the remedy, which is the family's rule: fix the annotation.
    There is no flag that overrides it and no state to change first — the tag is
    already there, which is what "already tagged" means.

    Raised for a duplicate **within one call** as well as against what is
    stored. ``add`` writes its whole list or none of it, so a request carrying
    the same tag twice would otherwise be refused by the index at commit time,
    where nothing can say which position was at fault.
    """


class MissingRequiredAttribute(InvalidAnnotation):
    """The class asks for an attribute value the annotation does not carry.

    ``required`` and ``default`` are independent: a default is what a surface
    should offer, not a value the kernel fills in. Substituting one here would
    invent data nobody entered.
    """


class UnknownAttribute(InvalidAnnotation):
    """The annotation carries an attribute the class does not declare.

    Refused rather than dropped, for the same reason ``extra='forbid'`` is on
    the schema models: a misspelled key that stores quietly is a value the
    annotator believes they recorded and nobody will ever read.
    """


class InvalidAttributeValue(InvalidAnnotation):
    """An attribute value is the wrong type, or outside a ``select``'s options.

    The judgement is ``Attribute.rejects``, the same method the attribute's own
    ``default`` is checked with, so a value and a default can never be held to
    different standards.
    """


class DatasetNotFound(VisionSetError):
    """No dataset with that id lives in this workspace.

    Like ``ProjectNotFound`` and its siblings: a dataset belonging to another
    workspace reads as missing rather than as forbidden.

    Distinct from the ``WorkspaceCorrupt`` a project with no dataset raises. That
    one means the 1:1 invariant broke on disk — every project is created with a
    dataset, in the same transaction — whereas this is the ordinary answer to a
    caller naming an id that was never a dataset, or whose project is gone.
    """


class AssetNotInDataset(VisionSetError):
    """An asset was addressed through a dataset whose trunk does not hold it.

    The asset may well exist — skipped at annotation, or taken out by a curator —
    so this is not ``AssetNotFound``. It is the sibling of ``AssetNotInJob`` one
    gate later: the trunk's view of an asset is only for assets in the trunk.
    """


class AnnotationNotFound(VisionSetError):
    """No annotation with that id lives in this workspace.

    Like ``ProjectNotFound`` and ``JobNotFound``: an annotation belonging to
    another workspace reads as missing rather than as forbidden.
    """


class TrackNotFound(VisionSetError):
    """No track with that id lives in this workspace.

    A track belonging to another workspace reads as missing rather than as
    forbidden.
    """


class FrameOccurrenceNotFound(VisionSetError):
    """No frame occurrence with that id lives in this workspace."""


class ObservationNotFound(VisionSetError):
    """The track observes no annotation at that occurrence."""


class TrackExternalIdTaken(VisionSetError):
    """Another track of the same source already carries that external id.

    An imported identity names one object within one source. The remedy is a
    different id, or none.
    """


class SourceNotSequence(VisionSetError):
    """A track was asked of a source that is not a sequence.

    A sequence is a video, image-sequence or point-cloud-sequence source and its
    frame occurrences; an image directory or a point-cloud directory has none for
    a track to observe.
    """


class TrackSourceMismatch(VisionSetError):
    """A track was asked to reach an occurrence or a track of another source.

    A track belongs to exactly one source and never spans two, so merging tracks
    of two sources, or observing another source's occurrence, is refused.
    """


class KeyframeSourceMismatch(VisionSetError):
    """A keyframe was asked of an occurrence that belongs to another source than the one named."""


class KeyframeClassMismatch(VisionSetError):
    """A keyframe was asked for one class and the annotation at the occurrence is another."""


class NegativeExampleContradicted(VisionSetError):
    """A negative example names a frame, or a region of it, that a label of its class covers.

    A whole-frame negative is refused while the asset carries a label of the
    class, and a region negative whose geometry equals such a label's.
    """


class ClassExampleBankFull(VisionSetError):
    """A class example bank already holds the most positives or negatives it may.

    Nothing is evicted to make room: remove an entry the caller no longer wants,
    then add again. An add that would pass the limit is refused whole.
    """


class ExampleBankStale(VisionSetError):
    """A snapshot of a class example bank was asked while an entry's evidence has moved.

    An entry was edited, deleted, withdrawn or contradicted since it was banked.
    Read the check to see which, remove them, and add the current evidence.
    """


class ExampleNotEligible(VisionSetError):
    """An example cannot be banked: no confirmation stands on its frame, or it is of another class.

    A frame a model pre-labeled and nobody confirmed, one another batch wrote to
    since, and an annotation of another class or schema version than the bank's
    are not examples.
    """


class ExampleModelMismatch(VisionSetError):
    """A bank's embeddings were made by another model, or another region rule, than the one asked.

    A candidate is only comparable to an example embedded the same way. Nothing is
    re-embedded to make them agree: ask with the bank's own model and extraction
    rule, or rebuild the bank under the current ones.
    """


class ExampleBankNotEmbedded(VisionSetError):
    """A class example bank holds no positive with a stored embedding to compare against.

    Bank the positives again with an embedding model once their region vectors are
    stored.
    """


class SuggestionCandidatesExceeded(VisionSetError):
    """A suggestion request names more candidate regions than one call may score."""


class AnalyticsScopeUnsupported(VisionSetError):
    """An analytics call names a scope it does not serve: the reserved `view`, or a preview's."""


class AnalyticsTokenInvalid(VisionSetError):
    """An analytics selection token or cursor is malformed, tampered with, or not this query's."""


class AnalyticsComparisonRefused(VisionSetError):
    """The two sides of an analytics comparison belong to different projects.

    Each side is measured within its own project; compare sides of one project.
    """


class AnalyticsSelectionStale(VisionSetError):
    """A selection token was minted at another evidence revision than its scope holds now.

    Run the query again and use the token it returns.
    """


class NothingToCorrect(VisionSetError):
    """Every asset of a selection sent to correction is left out, so no batch would be created.

    The message counts them by reason. An asset already in an open batch is corrected there.
    """


class DiscoveryScopeNotReady(VisionSetError):
    """A missing-object discovery named a scope with no schema pin to judge against yet.

    A draft batch is pinned only at approval, and a project with no schema version has no
    classes at all. Approve the batch, or publish a schema, and the identical request is
    answered.
    """


class EmptyDiscoveryScope(VisionSetError):
    """A missing-object discovery selection names no asset and no frame occurrence.

    Refused rather than answered with an empty report, which would read as "nothing is
    missing". Evidence that names nothing is not this refusal: it gives an empty report.
    """


class DiscoveryScopeStale(VisionSetError):
    """A missing-object discovery expected a scope revision or schema pin that has moved.

    Discover again and use the revision and pin the new report carries.
    """


class AnnotationNotAtOccurrence(VisionSetError):
    """The annotation sits on an asset other than the one the occurrence decoded to."""


class TrackClassMismatch(VisionSetError):
    """An annotation's class, or a merge partner's, is not the track's class.

    Every observed annotation carries the track's class. The remedy is to change
    the annotation's class, or the track's through its own class change.
    """


class TrackGeometryMismatch(VisionSetError):
    """An annotation's geometry type, or a merge partner's, is not the track's.

    Every observation of one track has the same geometry type, a rotated box
    counting as a box, so a track never mixes boxes and polygons, or boxes and
    cuboids. The remedy is to observe
    the object with a label of the track's geometry, or start another track.
    """


class OccurrenceAlreadyObserved(VisionSetError):
    """The track already observes that occurrence.

    A track has at most one observation per occurrence, so observing it again,
    or merging a track that observes it too, is refused. Unobserve it first.
    """


class AnnotationAlreadyObserved(VisionSetError):
    """Another observation already names that annotation.

    An annotation is observed at most once, so an asset that appears at two
    occurrences needs one annotation per occurrence it is tracked at.
    """


class AssetNotJudged(VisionSetError):
    """A track was asked to observe a label on an asset nobody has judged yet.

    A ``pre_labeled`` asset holds a model's unattended output, and a replacing
    pre-label run deletes it without asking, so an observation of it would go
    with it. A person's edit or confirm moves the asset to ``annotated``, and
    the identical observe then succeeds.
    """


class TrackSplitEmpty(VisionSetError):
    """A split at that occurrence would leave one of the two tracks with no observation.

    The cut occurrence starts the new track, so it must fall after the track's
    first observation and at or before its last.
    """


class TrackMergeWithItself(VisionSetError):
    """A track was asked to merge with itself."""


class ReleaseNotFound(VisionSetError):
    """No release with that id lives in this workspace.

    Like ``DatasetNotFound`` and its siblings: a release belonging to another
    workspace reads as missing rather than as forbidden.
    """


class ReleaseTagTaken(VisionSetError):
    """Another release of this dataset already carries that tag.

    The ``ProjectNameTaken`` rule, one scope down, and enforced twice for the
    same reason: the service checks before writing so the caller gets a sentence,
    and a unique index refuses the write so a race cannot slip past the check.

    Case-sensitive, unlike a project name. A tag is an identifier a person types
    once and a script repeats — closer to a git tag than to a display name — so
    ``v1.0`` and ``V1.0`` are two releases, and the pre-check compares exactly
    what the index compares.
    """


class ReleaseHasUnreviewedWork(VisionSetError):
    """Assets this release would snapshot hold work nobody has reviewed.

    A release freezes the live labels of every member of the dataset, and a
    member worked in a batch that is not yet ``completed`` may carry labels
    nobody has reviewed. The rule: a batch in the dataset's project that is not
    ``completed`` blocks when at least one of its jobs holds a current member of
    the dataset with a recorded move (``touched_at`` set) - a person edited,
    confirmed, skipped, deleted or changed a track there, or a model's proposal
    was saved. A draft, an approved batch, and a batch whose assets are all
    still at their seeded state block nothing. Finishing (completing) the batch
    lifts the guard, including when a model proposal was moved to skipped
    before completing, so those labels stay in the trunk as they stand.

    A member that carries no label now blocks as well when its labels were
    deleted in a batch that never settled it as empty: the batch skipped it and
    was completed, or was deleted. A later batch that marks it annotated, or
    labels it again, and is completed lifts that; so does removing it.

    Overridable: the consent is ``allow_unreviewed``, a decision for the person
    responsible for the release, and the manifest records it as
    ``unreviewed_consent``. Otherwise finish the batch (and promote it) or leave
    it untouched, and settle an emptied member in a correction. Nothing is
    written either way until the guard passes.
    """

    #: ``UnreviewedBatch`` entries, one per batch, capped by the service. A deleted
    #: batch is listed under the id and name it had.
    batches: object | None = None
    #: Distinct batches with unreviewed work, uncapped.
    batch_total: int = 0
    #: Distinct affected assets across every batch, uncapped.
    asset_total: int = 0

    def __init__(
        self,
        message: str,
        *,
        batches: object | None = None,
        batch_total: int = 0,
        asset_total: int = 0,
    ) -> None:
        super().__init__(message)
        if batches is not None:
            self.batches = batches
        self.batch_total = batch_total
        self.asset_total = asset_total


class ReleaseHasDeletedLabels(VisionSetError):
    """A member's labels were deleted in an open batch, so a release would ship it as a negative.

    The rule: a batch in the dataset's project that is not ``completed`` blocks
    when one of its jobs holds a current member of the dataset with a recorded
    move (``touched_at`` set), the asset carried at least one annotation when
    that job was cut over it, and it carries none now. A release would freeze
    such an asset with an empty label list, which reads as a reviewed negative
    although nobody has reviewed the deletion. An asset that had no labels when
    the job began — a genuine negative somebody labeled and cleared again — is
    not blocked by this rule.

    Not overridable: ``allow_unreviewed`` does not lift it. Mark the asset
    annotated and complete the batch, which confirms the deletion, label the
    asset again, or remove it from the dataset. Completing the batch with the
    asset skipped, or deleting it, confirms nothing: the asset is then
    :class:`ReleaseHasUnreviewedWork`'s. A job cut before workspace format 30
    recorded nothing about the labels it began with, so its rows never block
    here.
    """

    #: ``UnreviewedBatch`` entries, one per open batch, capped by the service.
    batches: object | None = None
    #: Distinct open batches holding such an asset, uncapped.
    batch_total: int = 0
    #: Distinct affected assets across every batch, uncapped.
    asset_total: int = 0

    def __init__(
        self,
        message: str,
        *,
        batches: object | None = None,
        batch_total: int = 0,
        asset_total: int = 0,
    ) -> None:
        super().__init__(message)
        if batches is not None:
            self.batches = batches
        self.batch_total = batch_total
        self.asset_total = asset_total


class EmptyRelease(VisionSetError):
    """Publication was asked for on a dataset with nothing in it.

    The ``EmptyBatch`` sibling: a release of no assets is an artifact nobody can
    train on, and the remedy is to promote a completed batch first.

    A release with assets but no *annotations* is a different matter and is
    allowed — unlabeled images are legitimate training data, and refusing them
    would rule out the background-and-negatives set on purpose.
    """


class NoSplitRecipe(VisionSetError):
    """A split was asked of a release that was published without a recipe.

    Not an error in the release: a release with no recipe is the ordinary
    default, and it means the whole snapshot is one undivided set. Inventing an
    all-train assignment here would answer a question nobody asked, and the
    caller cannot tell the invention from a real recipe afterwards.
    """


class SequenceSplitRefused(VisionSetError):
    """A recipe grouping by sequence cannot cut this release without leaking or emptying a fold.

    Refused at publication rather than warned about, because the recipe exists
    to keep neighbouring frames out of each other's folds: with no asset in a
    sequence it would cut frame by frame, and with sequences too short for the
    block size it would publish an evaluation fold holding nothing. The message
    says which, and what to change.
    """

    #: A ``SequenceSplitRefusal``, counting what the message says.
    refusal: object | None = None

    def __init__(self, message: str, *, refusal: object | None = None) -> None:
        super().__init__(message)
        self.refusal = refusal


class ExportFormatNotFound(VisionSetError):
    """No exporter is registered under that format name.

    Raised by the plugin registry in ``visionset.formats``, which is a *delivery*
    module and not the kernel — the kernel may not import it, and takes an
    ``Exporter`` instance rather than a name for exactly that reason. The class
    lives here anyway, with every other refusal, because a surface that invented
    its own error shape for this would be a second error contract.

    A missing format is the caller naming something that is not there, not a
    machine that is missing a tool: the sibling to compare it with is
    ``SourceNotFound``, not ``LocalInferenceUnavailable``. Installing a distribution
    that registers the format is what fixes it.
    """


class ExportTargetNotFound(VisionSetError):
    """No installed exporter declares a target with that name.

    ``ExportFormatNotFound``'s sibling one vocabulary over: a format is what an
    exporter calls itself, a target is a model the exporter declares it can
    write for, and a caller may name either. Like that one, this is the caller
    naming something that is not there — installing a distribution whose
    exporter declares the target is what fixes it.
    """

    installed: tuple[str, ...] | None = None
    """Every target name the installed exporters declare, sorted.

    A class attribute with a ``None`` default and **not** a constructor
    parameter, exactly as ``LossyExportNotConsented.compatibility`` is — so this
    error stays constructible from one message. ``resolve_target`` sets it as a
    keyword.
    """

    def __init__(self, message: str, *, installed: tuple[str, ...] | None = None) -> None:
        super().__init__(message)
        if installed is not None:
            self.installed = installed


class ExportTargetConflict(VisionSetError):
    """Two installed exporters declare a target under one name.

    Names resolve to exactly one exporter, so a duplicated one no longer
    identifies anything and picking either plugin would be a guess. Not a
    ``ExportTargetNotFound``: the target is very much there, twice, and the
    remedy is to remove one of the distributions rather than to install one.
    The message names the formats making the claim.
    """


class InvalidClassSelection(VisionSetError):
    """An export's class selection cannot be applied to the release.

    It names a class the release's frozen classes do not declare, both includes
    and excludes, names a blank class, leaves no class, removes every label a
    labelled release holds, or removes a class the export's recipe balances
    toward. The release is never changed; the message names what was wrong.
    """


class InvalidImageSignalThresholds(VisionSetError):
    """An image-signal threshold is out of range, not finite, or contradicts another.

    The message names the threshold and its allowed range. Nothing is measured.
    """


class ImageMeasurementSuperseded(VisionSetError):
    """The images this measuring run was started for are no longer the ones to measure.

    The dataset's images or the decoder changed since it was asked for, or its background job
    was settled under it. What it kept before stays and is reused. The remedy is to start
    the measurement again, which measures only what has no measurement yet.
    """


class VectorComparisonSuperseded(VisionSetError):
    """The vectors this comparison was started for are no longer the ones to compare.

    The scope's members or their stored vectors changed since it was asked for, or its
    background job was settled under it. Nothing was kept. The remedy is to start the
    comparison again.
    """


class AnalyticsRefreshSuperseded(VisionSetError):
    """The dataset changed while its analytics answers were being computed.

    Or the background job computing them was settled under it. Nothing was kept, and queries
    measure as before. The remedy is to start the refresh again.
    """


class InvalidOutlierParameters(VisionSetError):
    """An embedding-outlier parameter is out of range or not finite.

    The message names the parameter and its allowed range. Nothing is read.
    """


class InvalidRepresentativenessParameters(VisionSetError):
    """An embedding-representativeness parameter is out of range, not finite, or contradicts
    the kind (grouping by class needs region vectors).

    The message names the parameter and its allowed range. Nothing is read.
    """


class InvalidProjectionParameters(VisionSetError):
    """A projection parameter is out of range, needs a ``limit`` it was not given, contradicts the
    kind (a class minimum needs region vectors), or asks for class minimums above the ``limit``.

    The message names the constraint and the numbers it was judged against. Nothing is projected.
    """


class InvalidSubsetParameters(VisionSetError):
    """A subset-selection parameter is out of range, contradicts another, contradicts the kind
    (class constraints need region vectors), or asks for more than the vectors can give.

    The message names the constraint and the numbers it was judged against. Nothing is selected.
    """


class InvalidMissingThresholds(VisionSetError):
    """A missing-annotation threshold is out of range or not finite, or names a bad class.

    The message names the threshold and its allowed range. Nothing is weighed.
    """


class InvalidReviewQueueParameters(VisionSetError):
    """A review-queue parameter or weight is out of range or not finite, or every weight is 0.

    The message names the parameter and its allowed range. Nothing is ranked.
    """


class InvalidSuspicionThresholds(VisionSetError):
    """A suspect-annotation threshold is out of range, not finite, or contradicts another.

    The message names the threshold and its allowed range. Nothing is weighed.
    """


class InvalidExportTarget(VisionSetError):
    """An exporter's target declaration is defective.

    Either it declares no target at all — the target control is the one
    gesture every surface renders, so such a format is installed yet
    unreachable — or a target's ``supported_geometries`` reach outside the
    declaring exporter's own. The second matters because the target is a
    promise about that exporter's output, and one claiming a geometry the
    exporter never writes would make the catalog describe files that do not
    appear. Raised by ``validate_targets``, which is a check on the
    *declaration*: nothing about the caller's request is wrong, the installed
    plugin is.
    """


class ExportSourceUnreadable(VisionSetError):
    """A release names bytes an export cannot use: gone, or not decodable.

    For a missing or corrupt blob the remedy is ``ReleaseService.verify``, which
    says which, and then restoring it. For a pre-processing recipe given to an
    export that writes scans, the remedy is to export without the recipe; for
    a scan the format cannot decode, or a release the format has no layout for
    (a pose export holding boxes too, or two keypoint counts), another format
    or target. An export that would write none of the release's labels is
    refused here too, whatever the consent, and its remedy is a target or
    format that carries what the release holds. A release is immutable, so the
    export cannot route around the asset — and it must not: a training set that
    is quietly one image short is worse than one that refused to be written, and
    that exact silence is what a previous generation of this tool shipped, an
    exporter whose blob read was wrapped in ``except Exception: pass``.

    **409 rather than 500**, the ``UnserializableManifest`` call: the request is
    well-formed and the defect is in stored state, so the message names the asset
    and reaches the caller instead of becoming an incident id. It names the asset
    id and the content hash and nothing else — a workspace path is not a client's
    business.

    Raised by a format plugin, through the reader ``ReleaseService.export``
    composes for it, which is why an implementation never sees a
    ``FileNotFoundError``.
    """


class ExportDestinationRefused(VisionSetError):
    """The directory an export was asked to write into cannot take one.

    Relative, inside or containing the workspace, a file, impossible to
    create, or reserved by another export still writing into it. Nothing
    overrides it: the remedy is a different path, or waiting for the other export.
    """


class ExportBudgetExceeded(VisionSetError):
    """An export that runs a recipe would write more than its budget allows.

    Raised before anything is written. The remedy is fewer ``variants_per_asset``
    or a larger budget (``VISIONSET_EXPORT_MAX_FILES`` and
    ``VISIONSET_EXPORT_MAX_BYTES`` for a server). ``files`` is the number of
    files handed to the format, which a format that leaves an image out writes
    fewer of, so an upper bound. ``estimated_bytes`` is an estimate over the
    same files, and ``None`` when a source's size is unknown.
    """

    files: int
    """How many files the export would hand its format."""

    max_files: int
    """The file limit it was held to."""

    estimated_bytes: int | None
    """The estimated size, or ``None`` when it could not be estimated."""

    max_bytes: int
    """The size limit it was held to."""

    def __init__(
        self,
        message: str,
        *,
        files: int = 0,
        max_files: int = 0,
        estimated_bytes: int | None = None,
        max_bytes: int = 0,
    ) -> None:
        super().__init__(message)
        self.files = files
        self.max_files = max_files
        self.estimated_bytes = estimated_bytes
        self.max_bytes = max_bytes


class ExportBudgetInvalid(VisionSetError):
    """``VISIONSET_EXPORT_MAX_FILES`` or ``VISIONSET_EXPORT_MAX_BYTES`` is not a positive integer.

    A deployment fault, not a request's: the message names the variable. An
    empty value counts as unset.
    """


class ExportDestinationNotEmpty(VisionSetError):
    """The export directory already holds files, and the caller has not said that is fine.

    Writing into it would mix two exports — files the new one does not
    overwrite stay beside it and are counted with it. Overridable with
    ``allow_non_empty``; clearing the directory is the caller's business.
    """


class ExportReportUnreadable(VisionSetError):
    """The document handed over is not an export report this build can read.

    Not JSON, not an object, or missing what every report version carries. The
    message names what failed; the remedy is the ``visionset-export-report.json``
    the export wrote, unedited.
    """


class ExportReportVersionUnsupported(ExportReportUnreadable):
    """The export report names a report version newer than this build reads.

    ``WorkspaceFormatTooNew``'s rule for a report: a document written by a
    later version is refused rather than read with its newer fields dropped.
    """

    report_version: int | None = None
    """The version the report declared."""

    supported_version: int | None = None
    """The newest version this build reads."""

    def __init__(
        self,
        message: str,
        *,
        report_version: int | None = None,
        supported_version: int | None = None,
    ) -> None:
        super().__init__(message)
        if report_version is not None:
            self.report_version = report_version
        if supported_version is not None:
            self.supported_version = supported_version


class LossyExportNotConsented(VisionSetError):
    """The chosen format cannot carry everything this release holds.

    A format declares ``lossy`` once, on the ``Exporter`` port, because it is a
    property of the format and not of a particular release — a bbox-only format
    drops a polygon whether or not today's dataset happens to contain one.

    Overridable, and the flag is ``allow_lossy`` rather than ``confirm``. Those
    two words guard different things and are never one ``except``: ``confirm=``
    guards destroying data and ``allow_destructive=`` guards narrowing a
    contract, while this guards *emitting an incomplete copy* of something that
    stays intact. Nothing in the workspace changes either way.
    """

    #: What the format would drop.
    #:
    #: A class attribute with a ``None`` default and **not** a constructor
    #: parameter, exactly as ``VisionSetError.index`` is — so this error is still
    #: constructible from one message, ``ERROR_RULES``' exact-correspondence test
    #: is untouched, and ``test_every_mapped_error_can_be_constructed_with_one_argument``
    #: still holds. The service sets it as a keyword.
    compatibility: object | None = None

    def __init__(self, message: str, *, compatibility: object | None = None) -> None:
        super().__init__(message)
        if compatibility is not None:
            self.compatibility = compatibility


class ImportFormatNotFound(VisionSetError):
    """No importer is registered under that format name.

    ``ExportFormatNotFound``'s sibling for the other port: raised by the plugin
    registry in ``visionset.formats``, because the kernel takes an ``Importer``
    instance and never resolves a name.
    """


class ImportNotConsented(VisionSetError):
    """The import would drop something and the caller did not consent to that kind.

    ``LossyExportNotConsented``'s sibling, with consent given per loss kind
    rather than per format: whether an import is lossy depends on the file in
    hand, so it is computed from the content. ``ImportService.inspect`` returns
    the same report without writing anything.
    """

    #: The loss report, the full one rather than only the uncovered kinds.
    losses: object | None = None

    def __init__(self, message: str, *, losses: object | None = None) -> None:
        super().__init__(message)
        if losses is not None:
            self.losses = losses


class ImportSourceUnreadable(VisionSetError):
    """The dataset to import is malformed, unsafe or not readable.

    A file that does not parse, an image path that leaves the source directory,
    or an image whose bytes disagree with what the annotation file says about
    it. Nothing is written.
    """


class ThumbnailNotCached(VisionSetError):
    """No preview has been rendered for this asset.

    Not damage. ``Asset.thumbnail_hash`` is a cache key, so NULL has one meaning
    with three causes — an asset written before the cache existed, one whose
    bytes would not render, and one no run has reached yet — and none of them
    says anything about whether the content is still there.

    A 404 rather than an empty success because a caller asked for a specific
    thing that is not there, and because the remedy is a real one:
    ``IngestService.backfill_thumbnails`` reads exactly this state and fills what
    it can.
    """


class UnserializableManifest(VisionSetError):
    """A manifest holds a value canonical JSON cannot express.

    A NaN or infinite number, or text UTF-8 cannot encode. Both are refused where
    they are written, so this guards what reaches a manifest another way. Refused rather than
    written as ``null`` or as the token ``NaN`` — the first loses data silently
    and the second produces a document no other tool can parse, in a file whose
    whole purpose is to be verifiable.
    """


class MediaError(VisionSetError):
    """A media file could not be turned into an asset, and this says which one.

    The base of the two refusals below, so an ingest run can catch the family
    once, record the failure against the item it was reading, and carry on with
    the next file — which is the whole point of a *per-file* error. Catching the
    base is safe in the way catching ``InvalidAnnotation`` is safe and catching
    ``DestructiveSchemaChange`` is not: neither child has a flag that overrides
    it, so nothing here can be retried into a loop.

    Structured, unlike every other error in this module, and the only one with a
    constructor. Two concrete reasons. An ingest job persists a per-file error
    report, and rebuilding one by re-parsing ``str(exc)`` means parsing a
    sentence written for a human. And ``Exception.args[0]`` is ``Any``, so under
    mypy-strict a typed report needs typed attributes to read.

    ``name`` is whatever the caller called the stream — a path for a file on
    disk, something like ``clip.mp4#frame=42`` for a decoded video frame,
    ``None`` for bytes nobody named. It is **reporting, never identity**: nothing
    looks a file up by it, and a caller that already knows which item it was
    iterating should key its report on that rather than on this. ``reason`` never
    repeats the name; the name is a field, and a report that spelled it into every
    sentence would be a list of strings rather than a table.

    Named for media rather than for images because the split is by *remedy* and
    not by modality: "intact and not for us" and "for us and broken" are the two
    situations, whatever a future decoder is pointed at. A modality split would
    have produced four errors describing the same two.
    """

    def __init__(self, reason: str, *, name: str | None = None) -> None:
        super().__init__(f"{name or '<unnamed stream>'}: {reason}")
        self.name = name
        self.reason = reason


class UnsupportedMedia(MediaError):
    """The bytes are not something VisionSet accepts, and never will be as they are.

    Three readings, one refusal: not an image at all (a README that happened to
    be in the folder), an image in a format outside ``ImageFormat``, and an image
    declaring so many pixels that decoding it is a denial of service rather than
    an ingest. All three end the same way — the file does not enter the dataset —
    and all three are the operator's to fix, by not pointing at it, by converting
    it, or by asking for the format to be accepted.

    Deliberately not split into ``NotAnImage`` and ``UnsupportedFormat``. A
    decoder cannot reliably tell them apart: an unidentifiable container and an
    exotic one both come back as "I do not know what this is", so the split would
    be a distinction the kernel guesses at and a caller cannot act on.

    Distinct from ``CorruptMedia`` because the remedies are opposite. This one
    says the file is intact and is not for us; that one says the file is for us
    and is broken. An ingest report that could not separate the two would bury
    real data loss under ordinary operator noise.
    """


class CorruptMedia(MediaError):
    """An accepted format whose bytes will not decode.

    A truncated download, a half-written copy, a bad sector. The header is
    convincing enough to identify — which is why this is not ``UnsupportedMedia``
    — and the pixels are what fail.

    Raised by *decoding*, never by inspecting. A header says what a file claims
    to be, and admitting a file on that claim is how a dataset acquires an asset
    whose bytes nobody can read until a training run trips over it. That is why
    probing pays for a full decode per file instead of sniffing.
    """


class VideoNotDecodable(UnsupportedMedia):
    """The file handed to a server-side video ingest is not a clip the decoder can read.

    Not a regular file, a container the decoder refuses, no video stream, or a
    stream with no usable size or duration. Raised by the probe, before any
    import session exists, so nothing was written.
    """


class VideoDecodeFailed(CorruptMedia):
    """The decoder accepted the clip and then failed while drawing its frames.

    It exited with an error, ran past its time bound, produced a frame over the
    import's byte ceiling, or ended with grid points still missing. The import
    session it was filling is aborted, so no frame reaches the project.
    """


class TokenNotFound(VisionSetError):
    """No API token with that id or name lives in this workspace.

    The ``ProjectNotFound`` rule at workspace scope: a token belonging to a
    different workspace reads as *missing*, never as forbidden.

    Note what this is **not**. Presenting a token that does not verify — unknown,
    malformed or revoked — raises nothing at all: ``AuthProvider.verify`` answers
    ``False`` and the surface decides what that means. This error is for
    *administering* a token an operator named, not for failing to authenticate
    with one. Conflating the two would let a 404 on this error become an oracle
    for which secrets exist.
    """


class TokenNameTaken(VisionSetError):
    """Another token in this workspace already uses that name.

    The ``ProjectNameTaken`` rule, one entity over, and enforced twice for the
    same reason: the service checks before writing so the caller gets a sentence,
    and a unique index refuses the write so a race cannot slip past the check.

    Case-insensitive, like a project name and unlike a release tag. A token name
    is a label an operator reads back in a list and types into ``token revoke``,
    so ``ci`` and ``CI`` naming two credentials is a trap rather than a feature —
    and the name has to resolve to exactly one token for revocation by name to
    mean anything.
    """


class InferenceConnectionNotFound(VisionSetError):
    """No inference connection with that id or name lives in this workspace.

    The ``TokenNotFound`` rule, one entity over: a connection is workspace-scoped
    by living in this file, so "not here" and "never existed" are the same
    sentence and neither is a permission answer.
    """


class InferenceConnectionNameTaken(VisionSetError):
    """Another inference connection in this workspace already uses that name.

    Case-insensitive, on ``TokenNameTaken``'s terms and for its reason: the name
    is what a person reads in a list and types at a terminal, so ``local`` and
    ``Local`` naming two connections is a trap rather than a feature. Enforced
    twice — the service checks so the caller gets a sentence, and
    ``uq_inference_connection_name`` refuses the write so a race cannot pass the
    check.
    """


class InferenceConnectionInvalid(VisionSetError):
    """The parameters do not describe a usable connection of that kind.

    A local connection with no device, an HTTP one with no endpoint, or either
    carrying the other's parameters — the cross-field rule
    ``InferenceConnection`` enforces, in the kernel's own vocabulary.

    It exists because that rule is a *pydantic* refusal at the point it is
    caught, and letting a ``ValidationError`` out would break the rule
    ``_read_manifest`` states: no exception from outside the kernel's vocabulary
    escapes the kernel. The wire model cannot answer this instead — restating a
    cross-field rule on ``ConnectionCreate`` would be a second encoding of a
    domain invariant, which is the mirror this repo has paid for twice.
    """


class UnsupportedPrompt(VisionSetError):
    """The provider was asked in a way this model does not answer.

    A detector handed points, or a segmenter handed words. Not a harder question
    — a *different* one — and a provider that guessed which box the click meant
    would be inventing an answer nobody could check.

    A payload error rather than a state one, on ``DuplicateClassificationTag``'s
    reading: nothing about the connection needs to change and no wait helps, so
    "change the state and resubmit" would be a promise that cannot be kept. What
    is wrong is the request, and the remedy is a different prompt or a different
    connection.

    Sits beside ``UnsupportedGeometry`` and ``UnsupportedMedia`` on purpose:
    all three say "this is well formed and this build has nothing that consumes
    it", which is one thought worth spelling one way.
    """


class PromptPointOutOfBounds(VisionSetError):
    """A prompt point or a sequence seed names a place that is not on the asset.

    Prompt coordinates are in the asset's own pixel frame, so a point past its
    width or height is a question about nothing. A segmenter handed one does not
    fail — it returns a mask with a confidence attached — and that confidence is
    about a place nobody asked about, which is worse than an error because it
    looks like an answer.

    Not clamped onto the nearest edge, and the difference from a drag is the
    whole reason: a drag that left the picture still means "make the box this
    big", while a point off the picture is not a point on anything, and moving
    it would place a prompt somebody never gave.

    ``UnsupportedPrompt``'s sibling in status and its opposite in remedy — that
    one wants a different kind of prompt or a different connection, this one
    wants a different coordinate with everything else unchanged — which is why
    it carries its own code rather than folding into it.
    """


class InferenceConnectionNotDownloadable(VisionSetError):
    """This connection cannot be asked to fetch weights.

    Two ways to arrive and one answer, because the remedy for both is to stop
    asking: the connection is already set up, so there is nothing left to fetch;
    or it is an ``http`` connection, which has no weights of its own at all. The
    message says which.

    The refusal `CONNECTION_GATES` and `CONNECTION_KINDS` describe, raised
    through ``connection_actions`` rather than beside it — so a client that
    renders ``allowed_actions`` and a caller that asks anyway get the same
    answer from the same table, and narrowing the gate narrows both.
    """


class WeightsDamaged(VisionSetError):
    """Cached files of a snapshot do not match what the hub published.

    The verdict of an integrity check, or the refusal of a download or a load over a
    snapshot such a verdict stands against. Nothing in the shared cache is removed:
    the check records the verdict beside the cache and stands the connection down,
    and the remedy is ``download_weights`` with ``repair``, which re-fetches exactly
    the damaged files through the Hub library and verifies them again.

    Not a sibling of ``WeightsUnverifiable``, which is an absence of evidence and
    changes nothing; this is evidence. The message names the files.
    """


class WeightsIncomplete(VisionSetError):
    """A cached snapshot is missing files the revision names, and nothing present is damaged.

    An integrity verdict distinct from ``WeightsDamaged`` because the remedy is
    lighter: a plain ``download_weights`` fetches what is absent, and no repair is
    needed. The connection is stood down; nothing is removed. Also the refusal of a
    set-up that cannot reach the hub over a snapshot the shared cache holds only
    part of, or none of; that leaves the connection as it was.
    """


class WeightsUnverifiable(VisionSetError):
    """There is no evidence to check a cached snapshot against.

    No usable digest record was kept at download, and the hub's listing could not be
    read or did not digest every file. Not a verdict about the files: nothing is
    changed and nothing is removed. The remedy is to check again where the hub can be
    reached, or to download the weights again so their digests are recorded. Also the
    refusal of a set-up that cannot reach the hub over cached files nothing on this
    machine lists, so their completeness cannot be shown.
    """


class InferenceConnectionNotCheckable(VisionSetError):
    """This connection's weights cannot be re-read, because they are not here.

    ``InferenceConnectionNotDownloadable``'s sibling and not its synonym.
    Two ways to arrive, and unlike that one they do not share a remedy: an
    ``http`` connection has no files here in any state, while a ``local`` one at
    ``not_set_up`` is one download away from being checkable. The message says
    which, and names the download where there is one.

    The refusal ``CONNECTION_GATES`` and ``CONNECTION_KINDS`` describe for
    ``check_integrity``, raised through ``connection_actions`` rather than beside
    it — so the declaration a client rendered and the answer a caller gets come
    from the same table.
    """


class InferenceConnectionModelFixed(VisionSetError):
    """This connection is set up, so which model it names cannot change.

    The refusal ``CONNECTION_GATES`` describes for ``update_model``, raised
    through ``connection_actions`` rather than beside it. Once the weights are
    here the connection *is* those weights — labels carry its id as provenance,
    the family and the driver were read out of that model's config — so a
    different model is a new connection rather than an edit to this one. The
    name, the device and the precision remain editable.
    """


class InferenceConnectionNotTestable(VisionSetError):
    """This connection has no endpoint to ask.

    ``InferenceConnectionNotCheckable``'s mirror image: that one refuses an
    ``http`` connection because its files are elsewhere, this one refuses a
    ``local`` connection because its model is here and there is no endpoint to
    put a question to. The refusal ``CONNECTION_KINDS`` describes for
    ``test_endpoint``, raised through ``connection_actions`` rather than beside
    it, so the declaration a client rendered and the answer a caller gets come
    from the same table.
    """


class InferenceConnectionNotSetUp(VisionSetError):
    """A connection was asked to predict before it was set up.

    A local one before its weights arrived; an http one before anything asked
    its endpoint what it answers. Genuinely change-the-state-and-resubmit, which
    is what separates it from ``InferenceConnectionNotRunnable`` below: the
    state to change is real, the action that changes it is ``download_weights``
    or ``test_endpoint``, and the identical request succeeds afterwards. The
    message names that action, because "not set up" on its own tells an
    operator what they already knew.
    """


class InferenceConnectionNotRunnable(VisionSetError):
    """Nothing in this build can run a connection of that kind.

    The ``LocalInferenceUnavailable`` reading, one layer up: this answers "what is
    missing from this software?" rather than "what is wrong with this
    connection?". A model family no installed driver serves, a recorded driver
    that is not installed or does not serve what the model declares — no amount
    of editing the row, waiting, or retrying changes that. It is deliberately
    **not** a sibling of ``InferenceConnectionNotSetUp``: one is a state a user
    can leave, the other is a version of this program they do not have.

    The message carries what a reader can act on: which family or driver was
    asked for, and what this build does serve or has installed.
    """


class RuntimeRefusal(Exception):
    """A local-inference refusal that carries a structured account of this machine.

    Not a ``VisionSetError`` itself, so it holds no code of its own: it only gives
    the refusals below one keyword-only ``details`` mapping beside their sentence.
    The kernel does not know the keys — the runtime layer in
    ``visionset.inference`` writes them, as JSON-ready primitives — and
    ``error_codes.error_detail`` publishes them unchanged on every surface.
    """

    details: dict[str, object] | None = None

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.details = details


class LocalInferenceUnavailable(RuntimeRefusal, VisionSetError):
    """Running a model locally needs the inference runtime, and it is absent.

    **The kernel's one "what is wrong with this machine?" error**, and the
    reference the others in this file point at. Three things follow from that
    reading. It never means "what is wrong with this connection?" — so a run
    that hits it records one fatal cause rather than blaming the configuration
    it was handed, instead of being caught per item and blamed on five thousand
    innocent ones. It is not transient, so it is not a 503: retrying never
    succeeds until somebody installs the runtime. And the **message is the
    remedy**, carrying the exact command, because an error that merely says
    "unavailable" has told an operator nothing they had not already worked out.

    Which command that is lives at the raise site, in ``visionset.inference``,
    and is named for the capability rather than for the package: the kernel does
    not know what the extra is called, and should not learn — it knows only that
    something outside it declined to be importable.

    Being raised at all is a fact about the *installation*, never about the
    domain, which is why no capability is gated on it: ``download_weights`` is
    declared on a connection whose state permits it and refused here if the
    machine cannot carry it out. Hiding the control instead would be the bare
    disabled control design principle 9 forbids, and would leave the install
    command with nowhere to be shown.
    """


class UnsupportedPlatform(RuntimeRefusal, VisionSetError):
    """This machine's platform has no supported local inference runtime.

    ``LocalInferenceUnavailable``'s reading — a fact about the installation, not
    the request — with a different remedy: installing again changes nothing,
    because no supported runtime is published for this operating system,
    architecture or interpreter. The message names the platform and where local
    inference does run; remote and manual flows are unaffected.
    """


class UnsupportedRuntimeVersion(RuntimeRefusal, VisionSetError):
    """The installed inference runtime is a combination VisionSet does not support.

    Every package is present and imports, but the versions together are neither
    the modern profile nor this platform's legacy one. The message names the
    versions found and the profile expected.
    """


class InferenceDeviceUnavailable(RuntimeRefusal, VisionSetError):
    """The device a connection explicitly asks for is not present on this machine.

    Refused rather than quietly run on the CPU: a silent fallback is a run fifty
    times slower than the one configured. The remedy is to edit the connection's
    device or run where that device exists.
    """


class BrokenRuntimeDependency(RuntimeRefusal, VisionSetError):
    """The inference runtime is installed but broken: a package is missing beside
    the others, reports a version that cannot be read, or fails to import.

    ``LocalInferenceUnavailable`` stays the answer for a runtime that is wholly
    absent; this one says a reinstall of the named package is the remedy. A
    readable but unsupported pairing of versions is ``UnsupportedRuntimeVersion``.
    """


class InferenceSecurityRestricted(RuntimeRefusal, VisionSetError):
    """A published security advisory stands against loading this model here.

    Either the installed runtime carries a model-loading advisory — torch older
    than 2.10 (CVE-2025-32434, CVE-2026-24747), torch 2.14.x
    (GHSA-v32g-mr63-3j83), or transformers older than 5.17 — so every local run is
    refused on it, the last runtime published for Intel Macs included; or the
    model's revision publishes no safetensors weights, and no other checkpoint
    format is downloaded or loaded. Remote, in-browser and manual labeling are
    unaffected.
    """


class VideoDecoderUnavailable(VisionSetError):
    """A server-side video ingest needs a system video decoder, and none is usable here.

    The ``LocalInferenceUnavailable`` reading: a fact about the installation,
    not about the clip, and not transient. The decoder is never bundled, so the
    message is the remedy: what is missing, how to install it, and the variable
    that points VisionSet at a copy outside ``PATH``. Raised before an import
    session is opened, so a refusal writes nothing.
    """


class ModelNotFound(VisionSetError):
    """The hub has no model under that id and revision.

    ``LocalInferenceUnavailable``'s other neighbour: that one says the *machine*
    cannot run models, and this says the *reference* is wrong — a mistyped or
    malformed id, a revision that does not resolve, or a repository that is
    private. The hub answers all three with one "not found", so the sentence
    names all three. Raised from the same two calls (the size read and the
    download), but it must not arrive as "the extra is not installed", which sends
    a reader to install something they already have.
    """


class InferenceOutOfMemory(VisionSetError):
    """The device ran out of memory part-way through running a model.

    ``LocalInferenceUnavailable``'s neighbour and not its synonym. Both answer
    "what is wrong with this machine?" rather than "what is wrong with this
    connection?", and both are exposed 500s for the same reason: the message
    *is* the remedy. What separates them is which remedy. That one carries a
    ``pip install`` for a runtime that is absent; this one is raised on a machine
    where the runtime is present, installed and working, so a caller told to
    install the extra it already has has been told nothing.

    Not transient, so not a 503, on ``LocalInferenceUnavailable``'s licence: freeing a
    device is something a person does rather than something a wait does, and the
    same request against the same model on the same device fails again.

    The message names the device the run actually resolved to and drops the
    remedies that device does not have — there is nowhere to move a connection
    already on the CPU. Which device that was lives at the raise site, in
    ``visionset.inference``, for the reason ``LocalInferenceUnavailable``'s
    command does: the kernel does not know what ran where, only that something
    outside it could not fit.
    """


class InferenceEndpointUnavailable(VisionSetError):
    """An ``http`` connection's endpoint did not answer the contract.

    Unreachable, timed out, a status outside 2xx, or a body this build cannot
    read as the contract — one class, because every reading has the same
    remedy: look at the endpoint, not at this connection or this machine. The
    message names the endpoint and what happened, and it is the whole story:
    a surface has nothing to add to it. Not a sibling of
    ``InferenceConnectionNotRunnable`` (this software *can* run it, the other
    end did not answer) nor of ``LocalInferenceUnavailable`` (nothing is
    missing from this installation).
    """


class TrackingUnavailable(VisionSetError):
    """Experiment tracking is turned on, and this installation cannot carry it out.

    Raised when tracking was asked for and cannot run: the enabling flag is set to
    something that is neither blank nor a boolean, or tracking is enabled and the
    experiment name, the tracking URI or the installed client is unusable. With
    tracking off — the flag unset, blank or false — nothing else is read, so nothing
    else can raise it. A fact about the installation, on ``LocalInferenceUnavailable``'s
    terms, so the message is the remedy — the variable to set or the command to
    install — and never echoes the configured URI, which may name a private host.

    A tracking server that is down or slow is not this error. Delivery is
    best-effort once tracking has started, so a network failure is a warning and
    never a refusal.
    """


class SchemaHasNoDetectableClass(VisionSetError):
    """The pinned schema declares no class a detection could be written as.

    No class admits any shape this model produces — or every class that does
    requires an attribute, since a model's answer carries no attribute values to
    satisfy one. The run is refused rather than started, because starting it
    would spend the inference to write nothing and report success.
    """


class GeometryNotProduced(VisionSetError):
    """A pre-labeling run was asked to write a shape this model does not answer in.

    A run may be narrowed to some of the shapes its model declares; it cannot be
    widened past them, and it cannot be narrowed to nothing. A selection naming
    a shape outside the declaration, or naming no shape at all, is refused
    before anything runs — a silent run writing nothing would report success
    over an empty batch.

    ``UnsupportedPrompt``'s sibling in status: nothing about the connection needs
    to change and no wait helps, so the remedy is a different selection, or no
    selection, which means every shape the model produces.
    """


class InvalidConfidenceFloor(VisionSetError):
    """A per-class confidence floor is out of range, not finite, or names a class no run writes.

    The message names the class and what is wrong. A floor is a cut on an
    uncalibrated model score in [0, 1]; it is refused before any model loads, so
    a run is never started over a threshold that could not mean what it says.
    """


class UnsupportedTask(VisionSetError):
    """The request names a task this model does not answer, or no model may be asked for.

    ``UnsupportedPrompt``'s sibling one axis over: the prompt may be fine and the
    model still has no offer for the task, so a detector asked to segment is
    refused before anything loads rather than answering boxes nobody asked for.
    The remedy is another task, or a connection whose model declares this one.
    """


class PipelineConnectionReused(VisionSetError):
    """One connection was named as both the detector and the segmenter of a pipeline.

    A detector-and-segmenter pipeline runs two models, one prompting the other, so
    each stage needs a connection of its own. The remedy is to name a different
    connection for one of them, or to ask the one model alone.
    """


class InvalidPipeline(VisionSetError):
    """A pipeline specification is not a well-formed chain of typed stages.

    It does not parse, a stage reads from a stage that is not there or from
    itself, the stages do not form one chain from the image in the order they are
    listed, a role appears twice, a stage reads a port of the wrong type, or a
    stage parameter is not a replayable value. Nothing was looked up or run; the
    remedy is to correct the specification.
    """


class PipelineStageUnsupported(VisionSetError):
    """A well-formed pipeline names a composition or a stage parameter this build does not run.

    A pipeline is a detector followed by one segmenter or one pose estimator, and
    each stage takes only the parameters its runner reads. Nothing was looked up
    or run; the remedy is to ask the one model alone, or to drop the parameter.
    """


class PipelineRevisionMismatch(VisionSetError):
    """A pipeline stage pins a model revision its connection no longer runs.

    The pin is the revision the specification was written against, and the
    connection now runs another, so running it would record a model the pipeline
    did not name. Nothing was run; the remedy is to update the pin, or point the
    connection back at the pinned revision.
    """


class SegmenterAnswerMisaligned(VisionSetError):
    """A segmenter answered a box prompt without exactly one segment per box.

    The position of each segment is what says which box it belongs to, so an
    answer with more or fewer than were asked cannot be matched to the detections
    that prompted it. The driver broke the port's contract; nothing was proposed.
    """


class KeypointSkeletonMismatch(VisionSetError):
    """No keypoints class of the pinned schema names the joints a pose model answers.

    A pose model answers a fixed set of joints in a fixed order, and a keypoints
    class's spec names its points in order. They match only when the names agree
    one for one; joints are never reordered, mirrored or guessed onto a spec that
    names others, because a left wrist written as a right wrist is a label nobody
    can see is wrong. The remedy is a class whose spec names the model's joints in
    its order, or another model.
    """


class PoseAnswerMisaligned(VisionSetError):
    """A pose estimator answered without exactly one pose per box, or one pose without
    exactly one point per joint.

    The position of each pose is what says which box it belongs to, and the
    position of each point which joint it is, so such an answer cannot be matched
    to the detections that prompted it. The driver broke the port's contract;
    nothing was proposed.
    """


class ProposalStale(VisionSetError):
    """What a proposal was made against has changed since it was made.

    The asset's content, the batch's pinned schema version, or the connection's
    model, revision or recorded driver moved, or the connection is gone. Accepting it now would
    write a label judged against a state nobody is in any more, so it is refused
    and the remedy is to propose again.
    """


class ProposalMismatch(VisionSetError):
    """A proposal sent for acceptance is not one that was proposed.

    Its id is derived from what it says and what it was proposed against, so an
    edited region, a different class, or a proposal for another job or asset no
    longer matches. Accept it unchanged and edit it afterwards, or write it as
    an ordinary annotation.
    """


class TrackingModeUnsupported(VisionSetError):
    """A tracking mode was asked for that this build names but does not run.

    Prompted mask propagation is the one today: tracking opens no sequence session.
    Refused before any model loads; the remedy is ``detection_association``, or
    keyframe propagation to carry a reviewed box or mask through frames.
    """


class InvalidSequenceRange(VisionSetError):
    """A sequence range does not start and end at held positions, or covers too many.

    Both ends of a range are positions the source holds, and one run covers a
    bounded number of occurrences, so its answer stays a bounded result.
    """


class SequenceSessionUnsupported(VisionSetError):
    """The connection's runner opens no sequence session; use one that does."""


class InvalidSequenceRequest(VisionSetError):
    """A sequence request is malformed, or not one source's ordered frames, seeded on them."""


class SequenceLimitExceeded(VisionSetError):
    """A sequence request carries more frames or seeds than one session may hold; send fewer."""


class SequenceAnswerMisaligned(VisionSetError):
    """A sequence session answered out of step with its frames."""


class KeyframesNotInterpolable(VisionSetError):
    """Two keyframes carry geometry that cannot be interpolated into each other.

    Only an axis-aligned box into a box, or keypoints into keypoints of the same
    count and visibility, is interpolated. A mask, a polygon or any other type, or
    two keyframes of different types, is refused rather than approximated.
    """


class TrackProposalsNotReady(VisionSetError):
    """A tracking run was read for its proposals before it succeeded.

    It is still queued or running, or it failed or was cancelled, which proposes
    nothing. Poll the run until it succeeds, or run it again.
    """


class AugmentationRequiresSplit(VisionSetError):
    """An augmenting recipe met a release that was published without a split recipe.

    Augmented variants are written for the train fold only — a model must
    never validate on a variant of an image it trained on — and a release
    without a split recipe has no folds, so "the train fold" names nothing.
    Raised at pre-flight and again at export, so a consent dialog and a job
    runner give the same answer. The remedy is a release published with a
    split recipe, or a recipe that does not augment.
    """


class AugmentationDonorsInsufficient(VisionSetError):
    """A recipe composing train images met a train fold with too few to compose.

    A ``mosaic`` variant tiles its base with three other train images, chosen
    from the distinct images of the release's train fold, and a fold holding
    fewer than three beside the base has nothing to choose. Raised at pre-flight
    and again at export, before anything is written; the remedy is a release
    whose train fold holds more images, or a recipe without the step.
    """


class AugmentationPreviewUnsupported(VisionSetError):
    """A preview asked for an augmented variant of a step one asset cannot show.

    A ``mosaic`` variant composes its base with three other train images of a
    release, and a preview renders one asset of a project with no release or
    fold behind it. Its base variant still renders; what an augmented one holds
    is answered by the export's pre-flight and report instead.
    """


class AugmentationTracksUnsupported(VisionSetError):
    """A recipe composing train images met a train fold holding frames of a sequence.

    A composed variant tiles four images into one, and a track's observations
    or a source's frame positions name one image each; neither says what a
    tile of a frame beside three other pictures is. Refused rather than written
    with the identity dropped, before anything is written.
    """


class PreprocessingStepUnsupportedGeometry(VisionSetError):
    """A recipe step met an annotation geometry it cannot transform.

    A refusal, never a consent: pre-processing moves images and their labels
    together, so an export that dropped or guessed a label it could not move
    would ship a training set silently disagreeing with its own images —
    which is exactly what the lossy-consent path exists to prevent, one stage
    earlier. Today's one case is ``rot90`` over a polyline, whose point order
    carries meaning relative to the frame's axes.
    """

    step: str | None = None
    """Which step refused — a step kind or an augmentation op name."""

    geometry: str | None = None
    """Which geometry it could not transform, as the ``GeometryType`` value."""

    asset_id: str | None = None
    """The first manifest asset carrying the geometry, for the report.

    All three are class attributes with ``None`` defaults and **not**
    constructor parameters, exactly as ``LossyExportNotConsented.compatibility``
    is — so this error stays constructible from one message.
    ``transform_manifest`` sets them as keywords.
    """

    def __init__(
        self,
        message: str,
        *,
        step: str | None = None,
        geometry: str | None = None,
        asset_id: str | None = None,
    ) -> None:
        super().__init__(message)
        if step is not None:
            self.step = step
        if geometry is not None:
            self.geometry = geometry
        if asset_id is not None:
            self.asset_id = asset_id


class AugmentationIncompatible(VisionSetError):
    """A recipe step cannot serve a label the export carries, for a reason beyond its geometry.

    The compatibility resolver's refusal for whatever the older refusals do not
    already name. Today that is one cause: the export's target trains a label
    for a task the step does not declare, such as a flip over keypoints a
    target trains for pose. A refusal, never a consent, for
    ``PreprocessingStepUnsupportedGeometry``'s reason: the export would
    otherwise ship labels that disagree with their images, or drop them
    silently. The remedy is a recipe without the step, or
    an export target that does not train the task.
    """

    offenders: object | None = None
    """Every refused entry of the resolution, as ``StepCompatibility`` values.

    A class attribute with a ``None`` default and **not** a constructor
    parameter, as ``LossyExportNotConsented.compatibility`` is, so this error
    stays constructible from one message. The service sets it as a keyword.
    """

    def __init__(self, message: str, *, offenders: object | None = None) -> None:
        super().__init__(message)
        if offenders is not None:
            self.offenders = offenders


class PreprocessingDriverNotFound(VisionSetError):
    """No installed driver applies steps of that kind.

    ``ExportFormatNotFound``'s shape for the pre-processing registry, which
    lives in ``visionset.preprocessing`` for the same reason the format
    registry lives outside the kernel: the kernel takes driver *instances* and
    may not scan entry points itself. The class lives here anyway, with every
    other refusal, so that no surface invents a second error shape for it.

    Unlike a format, a step kind is not something a caller can mistype — the
    recipe grammar admits only the kinds this distribution ships drivers for —
    so reaching this means the installation is missing a plugin it was built
    with. What is wrong is the machine, on ``LocalInferenceUnavailable``'s terms,
    and the message names the kind and lists the drivers that are installed.
    """

    installed: tuple[str, ...] | None = None
    """Every step kind an installed driver applies, sorted.

    A class attribute with a ``None`` default and not a constructor parameter,
    as ``ExportTargetNotFound.installed`` is, so this error stays constructible
    from one message. The registry sets it as a keyword.
    """

    def __init__(self, message: str, *, installed: tuple[str, ...] | None = None) -> None:
        super().__init__(message)
        if installed is not None:
            self.installed = installed


class PreprocessingRecipeNotFound(VisionSetError):
    """The project has no pre-processing recipe under that name.

    Names are unique per project and compared exactly, so this is the one
    answer to a name nobody created, a name deleted since, and a name that
    belongs to another project.
    """


class PreprocessingRecipeNameTaken(VisionSetError):
    """Another recipe of this project already carries that name.

    The ``ReleaseTagTaken`` rule for a recipe: checked before writing so the
    caller gets a sentence, and refused by a unique index so a race cannot slip
    past the check. Renaming onto a taken name is the same refusal.
    """


class CurationViewNotFound(VisionSetError):
    """The project has no curation view under that name, or the view no such revision.

    Names are unique per project and compared exactly, so this is also the answer to a
    view of another project.
    """


class CurationViewNameTaken(VisionSetError):
    """Another curation view of this project already carries that name."""


class CurationViewSpecInvalid(VisionSetError):
    """A curation view's spec cannot be stored or run as written.

    An unknown or missing parameter, a value out of its range, a scope its kind does not
    read, a model its kind needs and was not named, an analytics answer that is not
    available over its scope, or a result over the item bound.
    """


class CurationViewFrozen(VisionSetError):
    """The view's newest revision is frozen, so it is not rerun.

    Freeze again to capture a new selection, or revise the view to make it a query.
    """


class CurationItemNotFound(VisionSetError):
    """The view's revision holds no item under that key."""


class VideoImportNotFound(VisionSetError):
    """No video-import session with that id lives in this workspace.

    The ``IngestJobNotFound`` rule for the other ingestion shape, and a separate
    class for the same reason: a browser import and a server-driven ingest run
    are different entities with different lifecycles, and one ``except`` catching
    both would be catching two things because they share a word.

    A session belonging to another workspace reads as missing rather than as
    forbidden, like every other cross-scope reference in the kernel.
    """


class VideoImportNotOpen(VisionSetError):
    """The session has already been committed or aborted, and is final either way.

    Both ends of ``VideoImportState`` are terminal, so this is the answer to
    appending to a session somebody cancelled, aborting one that already became
    a batch, and committing one that was thrown away. The remedy is always a new
    session, never a move backwards: the frames of a committed session are
    assets that may already be annotated, and an aborted session's frames are
    gone.

    Deliberately **not** ``InvalidTransition``, which reports a move refused by a
    declared transition table. There is no table here — see
    ``VideoImportState`` — so an error naming one would point at a declaration
    that does not exist.
    """


class FrameOrdinalOutOfRange(VisionSetError):
    """A frame was offered at a grid position the session does not have.

    An ordinal is an **extraction-grid index** — ``ordinal / extraction_fps``
    seconds into the clip, counted from the clip's start and not the selection's
    — so the session's own ranges are what say whether it holds one. An index
    outside them is not a frame nobody wants; it is evidence that the client's
    grid and the server's disagree. Refusing it is what keeps
    ``received_frame_count == expected`` from being satisfiable by frames that
    are not on the selected grid at all.

    Deliberately **not** bounded by ``expected_frame_count``. That is a count,
    not an index bound, and the two coincide only for a selection starting at
    zero: a cut from 5 s at 1 fps expects three frames whose indices are 5, 6
    and 7, every one of which a count bound refuses.
    """


class FrameTimestampOffGrid(VisionSetError):
    """A frame's declared timestamp is not the one its ordinal names.

    An ordinal is an **extraction-grid index**, so the grid point it names is
    ``ordinal / extraction_fps`` — a number the server divides out of the
    session's own provenance, never one it takes from the descriptor beside the
    ordinal. A descriptor claiming anything else contradicts the ordinal it
    arrived with, and the server has no way to pick which of the two halves to
    believe: the ordinal decides where the frame is staged, the timestamp
    decides what the asset records it as, and one of them is wrong. Correcting
    it silently is the one thing that must not happen, because the result is a
    stored provenance nobody produced.

    ``source_timestamp`` is bounded the same way and on one side only. It is the
    presentation time of the sample the decoder actually drew for that grid
    point, which is the last sample at or before it — so one *after* the grid
    point is not a late frame but a number that cannot have come from that
    sampling at all.

    Not a :class:`FrameOrdinalOutOfRange`: the index itself is fine here, and the
    session does hold it. Not a :class:`FrameContentConflict` either — nothing
    disagrees about bytes, and there is no earlier frame to be in conflict with.
    """


class FrameContentConflict(VisionSetError):
    """Two different frames were offered at one grid position.

    Re-posting a frame is ordinary: a chunked upload that lost its connection
    retries, and the same bytes at the same ordinal are a no-op. Different bytes
    at the same ordinal are not a retry, and the session cannot choose between
    them — one of the two is wrong and the server has no way to know which.

    Adjudicated on the hash the **server** computed from what it received, never
    on one the client supplied; see ``IncomingFrame``.
    """


class VideoImportTooLarge(VisionSetError):
    """The declaration would stage more than one import may hold — in frames or in pixels.

    A bound on the *work*, not a statement about the clip, and two of them
    because a declaration commissions work along two axes. A **selected cut**
    holding more grid points than anybody can send is one: the count over the
    canonical ranges, so a long recording is not refused for being long — ten
    seconds of a two-hour drive is an ordinary import, and narrowing a selection
    is a remedy rather than advice. A geometry whose product is absurd is the
    other: it promises frames no decoder here could open, and leaves the per-part
    size ceiling — which is derived from that geometry — with nothing bounding
    it. Both are refused at ``start``, before a source row, a session row or a
    single frame exists.

    It is a refusal of the declaration rather than of any one frame, which is why
    it is not a ``FrameOrdinalOutOfRange``: nothing was offered yet. The remedy
    is a narrower selection or a lower rate, both of which the caller already
    has, and both of which ``expected_frame_count`` makes checkable in advance.
    """


class TooManyOpenVideoImports(VisionSetError):
    """This project already holds as many open import sessions as it may.

    Every ``start`` writes a source and a session row before a frame arrives,
    and an abandoned session — a closed tab, a decoder that gave up — is never
    reported by anybody. The cap is what keeps "open a session" from being an
    unbounded write for whoever holds a token, and it counts only sessions that
    are still ``open``: a committed one is a dataset's provenance and an aborted
    one is swept on its own schedule.

    The remedy is to finish or abort a session that is already open, or to wait
    for the abandoned ones to be swept.
    """


class UploadTooLarge(VisionSetError):
    """An upload holds more bytes or files than one request may, or a part over its cap.

    Raised by the REST server while it reads or stages an upload: a declared
    ``Content-Length`` over the request cap, a body that grows past it without
    declaring one, more files than a request may carry, or a part past the
    per-part cap. It is the request's size
    that is wrong and not its content, which is why it is not
    ``UnsupportedMedia``: the bytes were never looked at. Nothing is staged, and
    the remedy is to send fewer or smaller files per request.
    """


class VideoImportIncomplete(VisionSetError):
    """The session was asked to commit before every expected frame arrived.

    The gate that makes a browser-materialized batch trustworthy. A
    materialization can die halfway — a closed tab, a decoder that gave up, an
    upload that stalled — and committing what arrived would produce a batch
    silently missing a stretch of its clip, which nothing downstream could ever
    detect. The remedy is to finish appending, or to abort.
    """
