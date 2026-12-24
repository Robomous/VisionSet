# usage: from visionset.kernel.services import JobService
"""Jobs: the work of annotating, tracked apart from what the annotating produced.

A job is what an annotator is handed — a segment of an approved batch, plus a
per-asset record of whether each one has been dealt with. That record is
deliberately not the annotations: an asset can be *skipped* (a decision, with no
labels), or *annotated and sent back for rework* (labels, but not done), and
neither of those is expressible in a pile of ``Annotation`` rows.

Three things shape this module:

- **Two state machines, both tables.** ``JOB_TRANSITIONS`` and
  ``ASSET_PROGRESS_TRANSITIONS`` live in ``domain/task.py``; this service
  consults them — ``mark`` through ``MARK_TRANSITIONS``, the asset table
  derived — through ``domain.require_move`` and never restates them.
  Adding a state is one edit there.
- **Work only happens inside an open batch, and inside an open job.** Every
  write here requires the job's batch to be ``in_annotation`` and the job itself
  not to have been completed. ``AnnotationService`` needs both gates, and rather
  than restate them, it calls :meth:`JobService.require_job`,
  :meth:`JobService.require_open_batch` and :meth:`JobService.require_open_job` —
  public, and the first two taking a unit of work, because the caller has to run
  them inside its own transaction. One ladder from job to batch, one wording of
  ``BatchNotInAnnotation`` and one of ``JobFinished``, in both services.
- **Nothing here completes a batch.** ``BatchService.complete`` derives that from
  its jobs when asked. Cascading upward from here would put the batch's machine
  in two places, and the two would eventually disagree. The ladder *down* to a
  batch is borrowed rather than rewritten: ``BatchService.require_batch`` and the
  module-level ``jobs_of`` beside it, because the service that creates the jobs
  is the one that should say how they are found.

Composition follows the rule in ``docs/content/workspaces.md``: this service takes an
open :class:`WorkspaceService` and nothing else, and never names an adapter.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from visionset.kernel.adapters.process_owner import describe_owner, liveness
from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    ASSET_MOVES,
    BATCH_JOB_KEY,
    JOB_TRANSITIONS,
    LIVE_JOB_STATES,
    MARK_TRANSITIONS,
    OPEN_JOB_STATES,
    PRE_LABEL_JOB_TYPE,
    PRE_LABELABLE_STATES,
    SETTLED_PROGRESS,
    AnnotationJob,
    AnnotationJobState,
    Asset,
    AssetAction,
    AssetProgress,
    BackgroundJob,
    BackgroundJobState,
    Batch,
    BatchState,
    Liveness,
    Modality,
    PreLabelConfirmation,
    PreLabelFingerprint,
    PreLabelRun,
    normalize_name,
    require_move,
)
from visionset.kernel.domain.pre_label_resume import PRE_LABEL_WRITES_KEY
from visionset.kernel.error_codes import PRE_LABEL_RUN_ABANDONED
from visionset.kernel.errors import (
    AssetNotInJob,
    BatchNotInAnnotation,
    ConfirmationRequired,
    EntityNotFound,
    JobFinished,
    JobNotComplete,
    JobNotFound,
    PreLabelRunOwnerAlive,
    PreLabelRunStale,
    ProjectNotFound,
    StaleWrite,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services import _job_start as job_start
from visionset.kernel.services._job_start import JobStart
from visionset.kernel.services.batch_service import (
    BatchService,
    jobs_of,
    pre_label_run_of,
    tally,
)
from visionset.kernel.services.workspace_service import WorkspaceService


@dataclass(frozen=True, slots=True)
class HoldingBatch:
    """One batch that carries an asset, with the facts a batch listing publishes."""

    batch: Batch
    progress: dict[AssetProgress, int]
    pre_label_run: PreLabelRun | None
    modalities: tuple[Modality, ...]


NEXT_PENDING_DEFAULT = 10
"""How many waiting assets a surface hands out when the caller names no count."""


class JobService:
    """Move annotation jobs and the assets inside them through their states."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._batches = BatchService(workspace)

    # --- reading -----------------------------------------------------------

    def get(self, job_id: UUID) -> AnnotationJob:
        """The job with that id.

        Raises:
            JobNotFound: no such job in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return self.require_job(uow, job_id)

    def batch(self, job_id: UUID) -> Batch:
        """The batch this job is a segment of.

        An ``AnnotationJob`` records only its task group, so a caller holding a
        job id and nothing else cannot find the batch — and therefore cannot
        find the schema version its work is judged against. One read rather than
        a task-group lookup on every surface that needs it.

        Raises:
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
        """
        with self._workspace.unit_of_work() as uow:
            return self.batch_of(uow, self.require_job(uow, job_id))

    def require_pre_labelable(self, job_id: UUID) -> tuple[AnnotationJob, Batch]:
        """The job and its batch, if a model may pre-label the job right now.

        ``BatchService.require_pre_labelable``'s construction, one level down:
        the batch has to be open for annotation and the job must not be
        finished. Everything else pre-labeling can be refused for is a fact
        this service cannot see.

        Raises:
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
            BatchNotInAnnotation: the batch is not ``in_annotation``.
            JobFinished: the job is ``completed``.
        """
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            batch = self.batch_of(uow, job)
        if batch.state not in PRE_LABELABLE_STATES:
            raise BatchNotInAnnotation(
                f"batch {batch.name!r} is {batch.state.value!r}, not "
                f"{BatchState.IN_ANNOTATION.value!r}; a model can only pre-label a "
                f"job of a batch that is in annotation"
            )
        self.require_open_job(job)
        return job, batch

    def live_job(self, job_id: UUID, *, job_type: str) -> BackgroundJob | None:
        """That kind of work already under way against this job, if any."""
        for row in self._workspace.job_queue.list(states=LIVE_JOB_STATES, types={job_type}):
            if row.payload.get(ANNOTATION_JOB_KEY) == str(job_id):
                return row
        return None

    def latest_pre_label_run(self, job_id: UUID) -> PreLabelRun | None:
        """This job's most recent pre-labeling run, live or settled, if it has one."""
        return self.pre_label_runs().get(job_id)

    def pre_label_runs(self) -> Mapping[UUID, PreLabelRun]:
        """Every job's most recent pre-labeling run, read from the queue at once.

        ``BatchService.pre_label_runs`` keyed by the annotation job instead of
        the batch; the same one read for a whole listing. The queue answers
        newest-first, so the first row seen for a job is that job's latest.
        """
        latest: dict[UUID, PreLabelRun] = {}
        for row in self._workspace.job_queue.list(types={PRE_LABEL_JOB_TYPE}):
            named = row.payload.get(ANNOTATION_JOB_KEY)
            if not isinstance(named, str) or not isinstance(row.payload.get(BATCH_JOB_KEY), str):
                continue
            job_id = UUID(named)
            if job_id not in latest:
                latest[job_id] = pre_label_run_of(row)
        return latest

    def interrupted_pre_label_run(self, job_id: UUID) -> tuple[UUID, PreLabelFingerprint] | None:
        """The run this job's next run resumes, and the inputs it recorded; ``None`` when none.

        Read newest first over the runs that recorded their inputs: a settled run
        that did not succeed, or a ``running`` one whose process is provably gone.
        Runs that wrote no labels, as proven by their receipt, are passed over.
        A successful whole-job run resolves what came before it; a successful
        window resolves only earlier runs with the exact same fingerprint. An
        unresolved whole-job run stays the reference, otherwise the newest
        unresolved window does.
        """
        latest: tuple[UUID, PreLabelFingerprint] | None = None
        resolved_windows: list[PreLabelFingerprint] = []
        for row in self._workspace.job_queue.list(types={PRE_LABEL_JOB_TYPE}):
            if row.payload.get(ANNOTATION_JOB_KEY) != str(job_id):
                continue
            if not row.settled and liveness(row.worker) is not Liveness.GONE:
                continue
            fingerprint = PreLabelFingerprint.read(row.result)
            if fingerprint is None:
                continue
            whole = fingerprint.asset_range is None
            if row.state is BackgroundJobState.SUCCEEDED:
                if whole:
                    break
                resolved_windows.append(fingerprint)
                continue
            if (
                row.result.get(PRE_LABEL_WRITES_KEY) is False
                or (
                    row.result.get("annotations_written") == 0
                    and row.result.get("annotations_replaced") == 0
                )
                or fingerprint in resolved_windows
            ):
                continue
            if whole:
                return row.id, fingerprint
            latest = latest or (row.id, fingerprint)
        return latest

    def cancel_pre_label(self, job_id: UUID) -> PreLabelRun | None:
        """Ask this job's live pre-labeling run to stop, and answer its latest run.

        The queue's own ``request_cancel``, addressed by annotation job rather
        than by row, so a surface holding only a job id can reach a run started
        anywhere — the dispatcher, the CLI or MCP. A ``queued`` run settles
        ``cancelled`` outright; a ``running`` one is flagged and stops at its
        next asset boundary, after the frame in flight commits or rolls back
        whole. With no live run this changes nothing and answers the latest
        settled one, or ``None``: cancelling twice is not an error.

        The store holds at most one live run per job (``uq_job_live_pre_label``);
        every live row found is asked all the same, so a row the index never saw
        cannot outlive a cancel.

        **Asking is all this does.** A ``running`` row whose process is gone has
        nobody to read the flag, and stays ``running`` until it is recovered: a
        row whose process is provably gone on this machine, by the next launch
        that meets it or a server's start-up sweep, which also settles a server's
        own row it cannot prove alive; an inline row whose owner cannot be shown
        alive or gone — another machine, a refused probe, no recorded start time —
        only by :meth:`abandon_pre_label_run`, which a person asks for.

        Raises:
            JobNotFound: no such job in this workspace.
        """
        self.get(job_id)
        queue = self._workspace.job_queue
        for row in queue.list(states=LIVE_JOB_STATES, types={PRE_LABEL_JOB_TYPE}):
            if row.payload.get(ANNOTATION_JOB_KEY) == str(job_id):
                queue.request_cancel(row.id)
        return self.latest_pre_label_run(job_id)

    def abandon_pre_label_run(
        self, job_id: UUID, *, run_id: UUID, owner: str, confirm: bool = False
    ) -> PreLabelRun:
        """Settle this job's running pre-label run ``failed``, deliberately, and answer it.

        For a run nobody can show is alive: its owner gone, on another
        machine, or a process the platform will not be asked about. Scoped to
        what the caller saw — ``run_id`` and ``owner``, the stored ``worker``
        — so acting on an old reading is refused rather than settling a newer
        run. The settle is one guarded write on both, so of two concurrent
        calls exactly one lands and the other is refused stale.

        Kills nothing and re-queues nothing. What the run committed stays; the
        next launch starts a new run over what is still unlabeled. The row
        settled, the run's process — should it still be running — writes
        nothing more: every write it makes checks that its row still runs
        under it. Supported for one workspace on one machine's pid space,
        sharing one SQLite file; a run of a build older than that check has no
        such fence.

        Raises:
            JobNotFound: no such job in this workspace.
            PreLabelRunStale: ``run_id`` is not this job's pre-label run, is
                queued (``cancel_pre_label`` settles that) or settled, is held
                by another owner than ``owner``, or settled while this was asked.
            PreLabelRunOwnerAlive: the owner's process is provably running on
                this machine; cancel the run instead.
            ConfirmationRequired: ``confirm`` was not ``True``. Checked after the
                two refusals above, so it never names a flag that would not help.
        """
        self.get(job_id)
        queue = self._workspace.job_queue
        row = queue.get(run_id)
        if (
            row is None
            or row.type != PRE_LABEL_JOB_TYPE
            or row.payload.get(ANNOTATION_JOB_KEY) != str(job_id)
        ):
            raise PreLabelRunStale(f"job {job_id} has no pre-label run {run_id}")
        if row.state is BackgroundJobState.QUEUED:
            raise PreLabelRunStale(
                f"pre-label run {run_id} is queued, so no process holds it; "
                "cancel_pre_label settles a queued run"
            )
        if row.state is not BackgroundJobState.RUNNING:
            raise PreLabelRunStale(f"pre-label run {run_id} is already {row.state.value}")
        if row.worker != owner:
            raise PreLabelRunStale(
                f"pre-label run {run_id} is held by {row.worker!r}, not {owner!r}; "
                "read the run again"
            )
        verdict = liveness(owner)
        if verdict is Liveness.ALIVE:
            raise PreLabelRunOwnerAlive(
                f"pre-label run {run_id} is held by {describe_owner(owner)}, which is running "
                "on this machine; cancel_pre_label stops it at its next asset"
            )
        if not confirm:
            raise ConfirmationRequired(
                f"abandoning pre-label run {run_id}, held by {owner!r}, settles it failed "
                "for good; confirm to proceed"
            )
        reason = (
            f"abandoned deliberately: its owner, {describe_owner(owner)} ({owner}), could not "
            f"be shown to be running here ({verdict.value}); nothing was stopped, and what "
            "it entered stays"
        )
        if not queue.abandon(
            run_id, worker=owner, reason=reason, error_code=PRE_LABEL_RUN_ABANDONED
        ):
            raise PreLabelRunStale(
                f"pre-label run {run_id} settled or changed hands while it was being abandoned"
            )
        settled = queue.get(run_id)
        if settled is None:
            raise PreLabelRunStale(f"pre-label run {run_id} disappeared once it was abandoned")
        return pre_label_run_of(settled)

    def next_pending(self, job_id: UUID, count: int) -> list[Asset]:
        """The next assets waiting to be annotated, in the batch's own order.

        Only ``unannotated`` assets: this answers the annotator's question, and
        ``review_pending`` is waiting on a reviewer, not on labeling. Order is
        the stored ``position``, so the same call twice returns the same assets
        in the same order — and marking an unrelated asset does not reshuffle
        what is left.

        Returns fewer than ``count`` when fewer remain, and nothing at all once
        the job is done.

        Raises:
            JobNotFound: no such job in this workspace.
            ValueError: ``count`` is not positive.
            WorkspaceCorrupt: the job names an asset that is not stored.
        """
        if count <= 0:
            raise ValueError(f"count must be positive; got {count}")
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            waiting = [
                asset_id
                for asset_id, progress in job.progress.items()
                if progress is AssetProgress.UNANNOTATED
            ][:count]
            return [_require_asset(uow, job, asset_id) for asset_id in waiting]

    # --- aggregation: derived on read, never stored ------------------------

    def job_progress(self, job_id: UUID) -> dict[AssetProgress, int]:
        """How many of this job's assets are in each state.

        Every state is a key, including the ones nobody is in, so a caller
        charting progress never has to guard a lookup.

        Raises:
            JobNotFound: no such job in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return tally([self.require_job(uow, job_id)])

    def batch_progress(self, batch_id: UUID) -> dict[AssetProgress, int]:
        """The same tally across every job of one batch.

        Raises:
            BatchNotFound: no such batch in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            return tally(jobs_of(uow, self._batches.require_batch(uow, batch_id)))

    def batches_holding(self, project_id: UUID, asset_id: UUID) -> list[HoldingBatch]:
        """Every batch that carries this asset, oldest membership first, each with its progress.

        The caller resolves the asset in its project first, so an unknown or
        foreign asset is refused before this reads membership.

        Raises:
            BatchNotFound: a batch was deleted between the membership read and its progress.
        """
        found = self._batches.holding(asset_id)
        runs = self._batches.pre_label_runs()
        modalities = self._batches.modalities(project_id)
        return [
            HoldingBatch(
                batch=batch,
                progress=self.batch_progress(batch.id),
                pre_label_run=runs.get(batch.id),
                modalities=tuple(modalities.get(batch.id, ())),
            )
            for batch in found
        ]

    def project_progress(self, project_id: UUID) -> dict[AssetProgress, int]:
        """The same tally across every batch of one project.

        Walks batches, then task groups, then jobs, because the persistence port
        has no cross-table query — ``Repository.list`` takes a single
        ``parent_id``. That is N + 1 reads, deliberately: keeping a query
        language out of the port is worth more at M1 scale than the round trips
        cost. When it does start to cost, the fix is a method on the port
        implemented in the adapter, never a SQLAlchemy import in a service.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            return tally(
                [job for batch in uow.batches.list(project_id) for job in jobs_of(uow, batch)]
            )

    # --- the job's own lifecycle -------------------------------------------

    def start(self, job_id: UUID) -> AnnotationJob:
        """Take the job from ``pending`` to ``in_progress``.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            InvalidTransition: the job is not ``pending``.
        """
        return self._move(job_id, AnnotationJobState.IN_PROGRESS)

    @contextmanager
    def starting_on_write(self, job_id: UUID) -> Iterator[JobStart]:
        """Let the writes inside this block start the job, in their own transactions.

        For a surface whose caller should never have to say "I am working on
        this": a writer that holds the job open (:meth:`hold_open_job` — every
        annotation write, :meth:`mark`, :meth:`confirm_pre_labeled`, an accepted
        proposal, a track write) moves it from ``pending`` to ``in_progress``
        inside the same transaction as the write, and :meth:`complete` starts it
        on the way to ``completed``. A write refused or rolled back takes the
        start with it, so a refusal never leaves a job started. A write that
        changes nothing and so holds nothing — an empty ``add``, a ``mark`` to
        the state the asset already holds — starts nothing. A write that
        holds the job and then finds nothing to do (a confirmation with no
        frame to confirm, an acceptance of proposals already stored) still
        starts it.

        Only ``job_id`` is started, only from ``pending``, and only by the
        ``JOB_TRANSITIONS`` edge: a job already ``in_progress`` (including one a
        concurrent caller started first) reports no start, and a ``completed``
        one is left for the write's own gate to refuse. ``started`` on the
        handle reads ``True`` once a transaction that made the move has
        committed, and is final when the block exits.

        Scoped to the calling thread or task, and undone on exit even when the
        block raises.
        """
        claim = JobStart(job_id=job_id)
        token = job_start.ACTIVE.set(claim)
        try:
            yield claim
        finally:
            job_start.ACTIVE.reset(token)

    def complete(self, job_id: UUID) -> AnnotationJob:
        """Close the job, if every asset in it has been dealt with.

        Dealt with means ``SETTLED_PROGRESS``: labeled, skipped, or accepted. An
        ``unannotated`` asset means the work is not done, a ``pre_labeled`` one
        means a model's guess is still unjudged, and a ``review_pending`` one
        means the review is not.

        Completing a job does **not** complete its batch. ``BatchService`` derives
        that from its jobs when asked, and one machine in two places is one too
        many.

        Under :meth:`starting_on_write` a ``pending`` job is started and
        completed in this one transaction, so a refusal leaves it ``pending``.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            InvalidTransition: the job is not ``in_progress`` (nor ``pending``
                under :meth:`starting_on_write`).
            JobNotComplete: an asset is still unsettled.
            StaleWrite: the job moved while this call was deciding.
        """
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            self.require_open_batch(uow, job)
            claim = job_start.claim_for(job.id) if job.state is AnnotationJobState.PENDING else None
            if claim is not None:
                require_move(
                    JOB_TRANSITIONS, job.state, AnnotationJobState.IN_PROGRESS, f"job {job.id}"
                )
                job = job.model_copy(update={"state": AnnotationJobState.IN_PROGRESS})
            require_move(JOB_TRANSITIONS, job.state, AnnotationJobState.COMPLETED, f"job {job.id}")

            _require_settled(job)
            if claim is not None:
                stored = self._start_claimed(uow, job.id, claim)
                if stored is not None and stored is not AnnotationJobState.IN_PROGRESS:
                    raise StaleWrite(
                        f"job {job.id} was 'pending' when this move was decided and is "
                        f"{stored.value!r} now, so completing it would overwrite a change "
                        f"nobody here saw; read it again and decide again"
                    )
            self._require_state_write(uow, job, AnnotationJobState.COMPLETED)
            # Judged again under the write lock just taken: a mark that committed
            # after the first read would otherwise complete a job holding it.
            completed = self.require_job(uow, job_id)
            _require_settled(completed)
            return completed

    def assign(self, job_id: UUID, assignee: str | None) -> AnnotationJob:
        """Name who is working this job, or clear it with ``None``.

        No state gate, deliberately: assignment is coordination metadata rather
        than work, so it is legal on a pending, open, or completed job and in
        any batch state — naming who did a finished job is attribution, not a
        reopening. Nothing enforces that only the assignee writes; there is no
        identity model to enforce against.

        Raises:
            JobNotFound: no such job in this workspace.
            InvalidName: the name is blank.
        """
        name = None if assignee is None else normalize_name(assignee, what="assignee name")
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            return uow.annotation_jobs.update(job.model_copy(update={"assignee": name}))

    # --- per-asset progress: the one door -----------------------------------

    def mark(self, job_id: UUID, asset_id: UUID, progress: AssetProgress) -> AnnotationJob:
        """Record where one asset of this job has got to.

        Marking a state the asset is already in is a **no-op**, not a refusal:
        progress is a marker driven by what annotators do, and re-stating it is
        not a move. That is deliberately unlike ``BatchService.approve``, where a
        second call would re-partition the batch. It is also why such a call
        leaves ``touched_at`` alone: it returns above the write, and a client
        re-sending a value the asset already holds is a retry rather than
        somebody working the frame. The exception is ``annotated`` on a frame an
        acceptance settled: that is a person standing behind all its labels, so it
        is written, and undoing the acceptance no longer returns the frame to
        ``pre_labeled``.

        One method rather than five intent-named ones, because
        ``MARK_TRANSITIONS`` is the whole of what is legal and a second
        spelling of it would only drift. Friendlier wrappers belong on the
        surfaces — a CLI ``visionset job skip`` maps onto this. It is
        ``ASSET_PROGRESS_TRANSITIONS`` without the entry into ``pre_labeled``,
        which only an unjudged write (a pre-label run) or a batch cut over
        all-model-labeled assets makes.

        Raises:
            JobNotFound: no such job in this workspace.
            AssetNotInJob: the job does not carry that asset.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            InvalidTransition: the asset cannot move from where it is to there.
            StaleWrite: somebody moved this asset while this call was deciding.
        """
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            current = job.progress.get(asset_id)
            if current is None:
                raise AssetNotInJob(
                    f"job {job.id} does not carry asset {asset_id}; a job's assets are fixed "
                    f"when its batch is approved"
                )
            # Both gates come before the no-op check on purpose: a caller
            # writing into a closed batch — or into a job that has already been
            # finished — has a bug whether or not the value would change,
            # and hearing about it only when it happens to differ would hide it.
            self.require_open_batch(uow, job)
            self.require_open_job(job)
            if current is progress:
                if (
                    progress is not AssetProgress.ANNOTATED
                    or uow.pre_labeled_revision(job.id, asset_id) is None
                ):
                    return job
            else:
                require_move(
                    MARK_TRANSITIONS, current, progress, f"asset {asset_id} in job {job.id}"
                )
            self.hold_open_job(uow, job)
            # One asset's row, guarded on the value this transition was judged
            # against — never ``annotation_jobs.update``, which replaces the whole
            # job and would put back every *other* asset as it was read. A
            # returning value means the guard failed, i.e. somebody moved this
            # asset while the lines above were deciding.
            stored = uow.set_asset_progress(
                job.id,
                asset_id,
                expected=current,
                progress=progress,
                touched_at=datetime.now(UTC),
            )
            if stored is not None:
                if stored is progress:
                    # Somebody else made the same move first. The caller's intent
                    # holds, which is the no-op above arriving a moment later.
                    return self.require_job(uow, job_id)
                raise StaleWrite(
                    f"asset {asset_id} in job {job.id} was {current.value!r} when this move was "
                    f"decided and is {stored.value!r} now, so moving it to {progress.value!r} "
                    f"would overwrite a change nobody here saw; read it again and decide again"
                )
            # Re-read rather than patching the map in hand: this transaction holds
            # the write lock, so what it sees now is its own write plus everything
            # that committed before it — the freshest honest answer there is.
            return self.require_job(uow, job_id)

    def confirm_pre_labeled(
        self, job_id: UUID, *, min_confidence: float | None = None
    ) -> PreLabelConfirmation:
        """Confirm, in one transaction, every frame of this job a model labeled and nobody judged.

        Each ``pre_labeled`` frame rides the ``confirm`` edge to ``annotated`` —
        the move a person makes on one frame — and nothing else: never
        ``accepted``, which is a reviewer taking submitted work, so this is not a
        review and records none. The labels are not touched and stay
        ``provenance="model"``. Each moved row is stamped ``bulk``, which is what
        tells a frame somebody confirmed while looking at it from one this call
        confirmed unseen; the next move on the frame clears it.

        ``min_confidence`` confirms only frames whose every model label carries a
        score at or above it; a frame with an unscored model label is passed over,
        because no threshold vouches for it. A ``pre_labeled`` frame carrying no
        label, or one a model did not write, is passed over whatever the threshold:
        another batch's job can leave one there, and confirming it would claim a
        reviewed negative, or a person's label, nobody judged here. Frames in any
        other state are left alone, and a job with nothing ``pre_labeled`` is a successful call that
        confirms nothing.

        Raises:
            ValueError: ``min_confidence`` is outside [0, 1]; the surfaces bound it.
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is ``completed``.
            StaleWrite: a frame moved under this call, which then wrote nothing.
        """
        if min_confidence is not None and not 0.0 <= min_confidence <= 1.0:
            raise ValueError(f"min_confidence must be in [0, 1], got {min_confidence}")
        confirm = ASSET_MOVES[AssetAction.CONFIRM]
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            self.require_open_batch(uow, job)
            # The write lock is taken before the frames are read, so the set
            # judged below is the set written: no other writer can move one in
            # between.
            self.hold_open_job(uow, job)
            job = self.require_job(uow, job_id)
            confirmed: list[UUID] = []
            below = unscored = not_model_labeled = 0
            touched_at = datetime.now(UTC)
            for asset_id, current in job.progress.items():
                if current not in confirm.origins:
                    continue
                labels = uow.annotations.list(asset_id)
                if not labels or any(label.provenance != "model" for label in labels):
                    not_model_labeled += 1
                    continue
                if min_confidence is not None:
                    scores = [label.confidence for label in labels]
                    if any(score is None for score in scores):
                        unscored += 1
                        continue
                    if any(score < min_confidence for score in scores if score is not None):
                        below += 1
                        continue
                require_move(
                    MARK_TRANSITIONS, current, confirm.to, f"asset {asset_id} in job {job.id}"
                )
                stored = uow.set_asset_progress(
                    job.id,
                    asset_id,
                    expected=current,
                    progress=confirm.to,
                    touched_at=touched_at,
                    bulk=True,
                )
                if stored is not None:
                    raise StaleWrite(
                        f"asset {asset_id} in job {job.id} was {current.value!r} when this "
                        f"confirmation was decided and is {stored.value!r} now; nothing was "
                        f"confirmed, read the job again and decide again"
                    )
                confirmed.append(asset_id)
            return PreLabelConfirmation(
                job_id=job.id,
                min_confidence=min_confidence,
                confirmed=tuple(confirmed),
                below_threshold=below,
                unscored=unscored,
                not_model_labeled=not_model_labeled,
            )

    # --- lookups shared by the operations above ----------------------------

    def _move(self, job_id: UUID, to: AnnotationJobState) -> AnnotationJob:
        with self._workspace.unit_of_work() as uow:
            job = self.require_job(uow, job_id)
            self.require_open_batch(uow, job)
            require_move(JOB_TRANSITIONS, job.state, to, f"job {job.id}")
            self._require_state_write(uow, job, to)
            return self.require_job(uow, job_id)

    def _require_state_write(
        self, uow: UnitOfWork, job: AnnotationJob, to: AnnotationJobState
    ) -> None:
        stored = self._set_state(uow, job.id, expected=job.state, state=to)
        if stored is not None:
            raise StaleWrite(
                f"job {job.id} was {job.state.value!r} when this move was decided and is "
                f"{stored.value!r} now, so moving it to {to.value!r} would overwrite a change "
                f"nobody here saw; read it again and decide again"
            )

    def hold_open_job(self, uow: UnitOfWork, job: AnnotationJob) -> None:
        """:meth:`require_open_job`, held until the caller's transaction ends.

        For a caller about to write into the job, past :meth:`require_open_batch`.
        A guarded write of the state just read takes the write lock, so a
        ``complete`` committing between the read and the caller's write refuses
        that write instead of finishing a job that then changes under it.

        Under :meth:`starting_on_write` naming this job, a ``pending`` job is
        moved to ``in_progress`` by that same guarded write, so it commits or
        rolls back with the caller's transaction.

        Raises:
            JobFinished: the job is ``completed``.
        """
        self.require_open_job(job)
        claim = job_start.claim_for(job.id)
        state = job.state
        while True:
            if claim is not None and state is AnnotationJobState.PENDING:
                stored = self._start_claimed(uow, job.id, claim)
            else:
                stored = self._set_state(uow, job.id, expected=state, state=state)
            if stored is None:
                return
            self.require_open_job(job.model_copy(update={"state": stored}))
            state = stored

    def _start_claimed(
        self, uow: UnitOfWork, job_id: UUID, claim: JobStart
    ) -> AnnotationJobState | None:
        require_move(
            JOB_TRANSITIONS,
            AnnotationJobState.PENDING,
            AnnotationJobState.IN_PROGRESS,
            f"job {job_id}",
        )
        stored = self._set_state(
            uow,
            job_id,
            expected=AnnotationJobState.PENDING,
            state=AnnotationJobState.IN_PROGRESS,
        )
        if stored is None:
            job_start.wrote_start(claim, uow)
        return stored

    def _set_state(
        self,
        uow: UnitOfWork,
        job_id: UUID,
        *,
        expected: AnnotationJobState,
        state: AnnotationJobState,
    ) -> AnnotationJobState | None:
        try:
            return uow.set_job_state(job_id, expected=expected, state=state)
        except EntityNotFound as exc:
            raise JobNotFound(
                f"no job {job_id} in workspace {self._workspace.workspace.name!r}"
            ) from exc

    def _require_project(self, uow: UnitOfWork, project_id: UUID) -> None:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )

    def require_job(self, uow: UnitOfWork, job_id: UUID) -> AnnotationJob:
        """The job, reached through its task group and batch.

        A job in another workspace reads as missing rather than as forbidden —
        the rule every other service here follows.

        Public, and taking a ``uow``, for the reason
        ``WorkspaceService.require_project_name`` is: ``AnnotationService``
        needs this exact lookup *inside its own transaction*, and a second
        spelling of it in a second service is the drift this codebase refuses.

        Raises:
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
        """
        job = uow.annotation_jobs.get(job_id)
        if job is None:
            raise JobNotFound(f"no job {job_id} in workspace {self._workspace.workspace.name!r}")
        self.batch_of(uow, job)
        return job

    def batch_of(self, uow: UnitOfWork, job: AnnotationJob) -> Batch:
        """The batch this job belongs to, via its task group.

        A job whose task group is gone is not a missing job — it is a job that
        should have been cascaded away with its group and was not. That is broken
        on disk, so it is reported as such rather than as a 404.

        Public, and taking a ``uow``, for the reason :meth:`require_job` is:
        :meth:`batch` needs it and so does anything else that has a job in hand
        inside a transaction of its own. Promoted rather than copied.

        Raises:
            BatchNotFound: the batch is not in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
        """
        group = uow.task_groups.get(job.task_group_id)
        if group is None:
            raise WorkspaceCorrupt(
                f"job {job.id} points at task group {job.task_group_id}, which does not exist"
            )
        return self._batches.require_batch(uow, group.batch_id)

    def require_open_batch(self, uow: UnitOfWork, job: AnnotationJob) -> Batch:
        """The job's batch, refused unless it is open for annotation.

        Public alongside :meth:`require_job`, and for the same reason: this is
        the gate ``AnnotationService`` has to pass too, and there should be one
        wording of "work only happens in a batch that is in annotation", not two.

        Raises:
            BatchNotInAnnotation: the batch is not ``in_annotation``.
            WorkspaceCorrupt: the job's task group is gone.
        """
        batch = self.batch_of(uow, job)
        self._require_in_annotation(batch)
        return batch

    @staticmethod
    def _require_in_annotation(batch: Batch) -> None:
        if batch.state is not BatchState.IN_ANNOTATION:
            raise BatchNotInAnnotation(
                f"batch {batch.name!r} is {batch.state.value!r}, not "
                f"{BatchState.IN_ANNOTATION.value!r}; "
                "work only happens in a batch that is in annotation"
            )

    def require_writable_job(self, uow: UnitOfWork, job_id: UUID) -> tuple[AnnotationJob, Batch]:
        """:meth:`require_job` then :meth:`require_open_batch`, reading only what a write needs.

        Both come back as heads: the job's ``progress`` is ``{}`` and the batch's
        ``asset_ids`` is ``[]``, so the read does not grow with either. A caller
        loads the progress of the assets it touches with :meth:`with_progress`.
        The refusals and their order are those of the two methods it replaces.

        Raises:
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
            BatchNotFound: the batch is not in this workspace.
            BatchNotInAnnotation: the batch is not ``in_annotation``.
        """
        job = uow.job_head(job_id)
        if job is None:
            raise JobNotFound(f"no job {job_id} in workspace {self._workspace.workspace.name!r}")
        group = uow.task_groups.get(job.task_group_id)
        if group is None:
            raise WorkspaceCorrupt(
                f"job {job.id} points at task group {job.task_group_id}, which does not exist"
            )
        batch = self._batches.require_batch_head(uow, group.batch_id)
        self._require_in_annotation(batch)
        return job, batch

    @staticmethod
    def with_progress(
        uow: UnitOfWork, job: AnnotationJob, asset_ids: Iterable[UUID]
    ) -> AnnotationJob:
        """The job head carrying the progress of those assets, and only those it holds."""
        return job.model_copy(update={"progress": uow.progress_of(job.id, list(asset_ids))})

    @staticmethod
    def require_open_job(job: AnnotationJob) -> None:
        """Refuse a job that has already been completed.

        Public beside :meth:`require_open_batch`, for the same reason and as the
        level below it: ``AnnotationService`` has to pass this gate too, and "a
        finished job is finished" should have one wording rather than four.

        No ``uow``, unlike its neighbour — the job is already in hand and its own
        state is the whole of the question. That is also why it is a
        ``staticmethod``: nothing here reaches the workspace.

        The batch gate does not imply this one and cannot. A job completing does
        not complete its batch (see :meth:`complete`), so the ordinary state of a
        finished job is *inside an open batch* — and without this gate its frames
        go on accepting labels.

        Raises:
            JobFinished: the job is ``completed``.
        """
        if job.state not in OPEN_JOB_STATES:
            raise JobFinished(
                f"job {job.id} is {job.state.value!r}, so its assets are settled and its work "
                f"is over; a completed job does not re-open — correct the labels in a new batch"
            )


def _require_asset(uow: UnitOfWork, job: AnnotationJob, asset_id: UUID) -> Asset:
    """The asset, or report that the job is tracking one that is not there.

    ``annotation_job_asset.asset_id`` cascades from ``asset``, so a deleted asset
    takes its progress row with it and this cannot happen while foreign keys are
    on. Dropping the id quietly would turn that guarantee failing into a job that
    silently has fewer assets than it says.
    """
    asset = uow.assets.get(asset_id)
    if asset is None:
        raise WorkspaceCorrupt(f"job {job.id} tracks asset {asset_id}, which is not stored")
    return asset


def _require_settled(job: AnnotationJob) -> None:
    unsettled = _unsettled(job)
    if unsettled:
        detail = ", ".join(f"{count} {state.value}" for state, count in sorted(unsettled.items()))
        raise JobNotComplete(
            f"job {job.id} has {sum(unsettled.values())} of {len(job.progress)} assets "
            f"still unsettled ({detail}); every asset must be annotated, skipped or "
            f"accepted first"
        )


def _unsettled(job: AnnotationJob) -> dict[AssetProgress, int]:
    """The states blocking this job's completion, and how many assets are in each."""
    counts: dict[AssetProgress, int] = {}
    for progress in job.progress.values():
        if progress not in SETTLED_PROGRESS:
            counts[progress] = counts.get(progress, 0) + 1
    return counts
