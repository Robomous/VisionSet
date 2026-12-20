# usage: from visionset.inference import prepare_batch_launch, run_launch, enqueue_or_join_launch
"""One pre-labeling launch, whichever surface asks: its checks, one live run per job, a report.

**Checked whole, before anything happens.** ``prepare_job_launch``,
``prepare_batch_launch`` and ``prepare_project_launch`` resolve the connection
through the pool's ``served`` (set-up, runtime, device and weights, nothing
built), the offers through ``resolve_offers``, then the batches, jobs and pinned
schemas, and finally whether any selected job already has a live run asked
differently. Every refusal arrives before a provider is built, a row is written
or an annotation moves, so a refused launch leaves the workspace as it found it.

**One live run per annotation job, across processes.** The REST launch, the CLI
and MCP share one SQLite file, and a read followed by an insert is not atomic
across processes. The store's partial unique index ``uq_job_live_pre_label``
makes the insert itself the test: ``JobQueue.add_live`` answers ``None`` to the
loser, which then reads the live run and either joins it, when it was asked the
same way (``pre_label_run_differences`` is empty), or is refused
``PreLabelRunConflict`` naming what differs. Nothing here claims more than one
workspace on one machine.

**Joining.** ``enqueue_or_join`` answers the live row for REST to poll. An inline
caller waits for it to settle, honouring its own ``should_stop`` without
cancelling the other caller's run, and reports it ``joined``; a live row still
``queued`` is claimed and run here, since an inline caller may have no
dispatcher to wait for. Stopped by its claimer, such a row is handed back: it
settles and an equivalent queued row takes its place.

**A stale row.** An inline row is ``running`` from the moment it is written, a
dispatched one from its claim, and either names its process in ``worker``
(``process_owner.owner_tag``). A row whose process is provably gone on this
machine is settled ``failed`` by whoever meets it next, here or in a server's
start-up sweep, which leaves a live owner's row alone. An inline row whose owner
cannot be shown alive or gone — another machine, a probe the platform refused, no
recorded start time — is never settled automatically:
``JobService.abandon_pre_label_run`` settles it when a person asks. A server's
own row it cannot prove alive is settled by that server's start-up sweep.

**A run writes only while its row holds.** Every frame's write checks, as its
transaction's first statement, that the row is still ``running`` under this run's
worker. A row settled under its run stops the run at its next write with
``PreLabelRunSuperseded``; its receipt is never written over the settled row, a
handed-back row is never re-queued, and its report says failed, never completed.

**Fan-out.** ``run_launch`` runs the targets one after another and always returns
a :class:`PreLabelFanOutReport`: a job that fails is reported ``failed`` with its
code, a cancelled one ``cancelled``, and every job after either ``skipped``.
Jobs before it keep what they entered — the report never claims atomicity.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from pydantic import JsonValue

from visionset.inference.prelabel import (
    OutputSelection,
    PreLabelOutcome,
    PreLabelParameters,
    PreLabelPlan,
    PreLabelTarget,
    PreparedConnection,
    execute_pre_label,
    open_jobs_of,
    outcome_of,
    outcome_result,
    plan_for,
    prepare_connection,
    require_class_floors,
    require_detectable_schema,
    require_resumable,
    resolve_offers,
    select_pre_labelable,
    target_for,
)
from visionset.inference.prelabel_statistics import PreLabelStatistics
from visionset.inference.providers import ProviderPool
from visionset.kernel.adapters.process_owner import describe_owner, is_gone, owner_tag
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    CONNECTION_JOB_KEY,
    LIVE_JOB_STATES,
    PRE_LABEL_GEOMETRIES_KEY,
    PRE_LABEL_JOB_TYPE,
    PRE_LABEL_LABEL_POLICY_KEY,
    PRE_LABEL_PROMPT_KEY,
    PRE_LABEL_TASK_KEY,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    Batch,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    RunFence,
    Task,
    pre_label_job_payload,
    pre_label_run_differences,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import (
    BackgroundJobNotFound,
    InvalidPreLabelRange,
    InvalidTransition,
    PreLabelRunConflict,
    PreLabelRunFailed,
    PreLabelRunSuperseded,
    VisionSetError,
    WorkspaceBusy,
)
from visionset.kernel.services import BatchService, JobService, WorkspaceService

INLINE_WORKER: Final = "inline"
"""The kind an inline run's ``worker`` names before its host and process."""

ABANDONED_REASON: Final = "the process running this pre-label run ended without settling it"

JOIN_POLL_INTERVAL_S: Final = 0.5
"""How often an inline caller reads the live run it joined."""

_ATTEMPTS: Final = 8
"""Insert-or-read rounds before giving up: each lost round means the live run settled in between."""


class RecordedRunObserver(Protocol):
    """Told when an inline run's row is written and when it is settled. Never raises."""

    def recorded(self, row: BackgroundJob) -> None: ...

    def settled(
        self, row: BackgroundJob, outcome: BackgroundJobOutcome, error: BaseException | None
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class PreLabelLaunch:
    """A launch that passed every check: what it asks, and the jobs it runs over, in order."""

    parameters: PreLabelParameters
    prepared: PreparedConnection
    batches: tuple[Batch, ...]
    targets: tuple[PreLabelTarget, ...]

    def payload_for(self, target: PreLabelTarget) -> dict[str, JsonValue]:
        """The row payload a run of ``target`` carries: as asked, its floor resolved."""
        asked = self.parameters
        return pre_label_job_payload(
            target.job.id,
            target.batch.id,
            asked.connection_id,
            self.prepared.minimum_confidence,
            asked.replace_model_labels,
            asked.geometries,
            task=asked.task,
            prompt=asked.prompt,
            label_policy=asked.label_policy,
            class_minimum_confidence=asked.class_minimum_confidence,
            asset_range=asked.asset_range,
        )

    def resolved(self, payload: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
        """``payload`` with its task, prompt and shapes as this connection's offers resolve them.

        What two runs are compared on: a request leaving the task, prompt or
        shapes unset matches one naming what they resolve to — the prompt kind,
        every shape the offers produce, and the task when they answer one. A
        payload naming another connection, or a selection the model no longer
        answers, is left as written; it differs on that anyway.
        """
        declared = self.prepared.declared
        connection = self.prepared.connection
        if declared is None or payload.get(CONNECTION_JOB_KEY) != str(connection.id):
            return dict(payload)
        try:
            offers = resolve_offers(
                declared, _selection_of(payload), connection_name=connection.name
            )
        except (ValueError, VisionSetError):
            return dict(payload)
        tasks = offers.tasks
        task = tasks[0] if len(tasks) == 1 else payload.get(PRE_LABEL_TASK_KEY)
        produces: list[JsonValue] = [shape.value for shape in sorted(offers.produces)]
        return {
            **payload,
            PRE_LABEL_GEOMETRIES_KEY: produces,
            PRE_LABEL_TASK_KEY: task.value if isinstance(task, Task) else task,
            PRE_LABEL_PROMPT_KEY: offers.prompt.value,
        }


def _selection_of(payload: Mapping[str, JsonValue]) -> OutputSelection:
    shapes = payload.get(PRE_LABEL_GEOMETRIES_KEY)
    task = payload.get(PRE_LABEL_TASK_KEY)
    prompt = payload.get(PRE_LABEL_PROMPT_KEY)
    policy = payload.get(PRE_LABEL_LABEL_POLICY_KEY)
    return OutputSelection(
        task=None if task is None else Task(str(task)),
        prompt=None if prompt is None else ModelCapability(str(prompt)),
        geometries=(
            None
            if not isinstance(shapes, list)
            else frozenset(GeometryType(str(shape)) for shape in shapes)
        ),
        label_policy=LabelPolicy.MULTI_LABEL if policy is None else LabelPolicy(str(policy)),
    )


class PreLabelJobStatus(StrEnum):
    """What became of one job of a launch."""

    COMPLETED = "completed"
    #: Another caller's equivalent run covered this job and succeeded.
    JOINED = "joined"
    FAILED = "failed"
    CANCELLED = "cancelled"
    #: Not attempted, because an earlier job failed or the launch was stopped.
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class PreLabelError:
    """A failure as every surface publishes it: the stable code, if any, and the sentence."""

    code: str | None
    message: str


@dataclass(frozen=True, slots=True)
class PreLabelJobReport:
    """One job of a launch: what became of it, the run that covered it, and what that run did.

    ``joined`` is true when the run belonged to another caller's launch: waited
    for (``status`` ``joined``), or a queued row claimed and run here
    (``completed``, since this process ran it). ``outcome`` is ``None`` for a job
    never run, for a failure that never reached a result, and for a wait on
    another caller's run that this caller stopped (``cancelled``). ``exception``
    is the original error of a failure raised in this process, for a caller that
    re-raises it.
    """

    batch: Batch
    job_id: UUID
    status: PreLabelJobStatus
    joined: bool = False
    run_id: UUID | None = None
    plan: PreLabelPlan | None = None
    outcome: PreLabelOutcome | None = None
    error: PreLabelError | None = None
    exception: BaseException | None = field(default=None, compare=False, repr=False)

    @property
    def batch_id(self) -> UUID:
        return self.batch.id


@dataclass(frozen=True, slots=True)
class PreLabelFanOutReport:
    """Every job of a launch, in launch order. Empty for a launch with no open job."""

    items: tuple[PreLabelJobReport, ...] = ()
    #: The caller's ``should_stop`` ended the launch.
    stopped: bool = False

    @property
    def counts(self) -> dict[PreLabelJobStatus, int]:
        return {
            status: sum(1 for item in self.items if item.status is status)
            for status in PreLabelJobStatus
        }

    @property
    def annotations_written(self) -> int:
        """Labels entered by every run this launch ran or joined."""
        return sum(item.outcome.annotations_written for item in self.items if item.outcome)

    @property
    def statistics_by_project(self) -> dict[UUID, PreLabelStatistics]:
        """Class breakdown per project, so equal names in two projects stay apart.

        Jobs whose outcome predates statistics contribute nothing; see
        :attr:`statistics_unavailable`.
        """
        grouped: dict[UUID, list[PreLabelStatistics]] = {}
        for item in self.items:
            if item.outcome is not None and item.outcome.statistics is not None:
                grouped.setdefault(item.batch.project_id, []).append(item.outcome.statistics)
        return {key: PreLabelStatistics.merge(parts) for key, parts in grouped.items()}

    @property
    def statistics_unavailable(self) -> int:
        """Jobs with a recorded outcome that carries no statistics (an older row)."""
        return sum(
            1 for item in self.items if item.outcome is not None and item.outcome.statistics is None
        )

    @property
    def failure(self) -> PreLabelJobReport | None:
        return next((item for item in self.items if item.status is PreLabelJobStatus.FAILED), None)

    def raise_for_failure(self) -> None:
        """Raise the failed job's error, for a surface that answers a failure as an error.

        The original exception when it was raised in this process; otherwise —
        a joined run that failed elsewhere, or a refusal met mid-launch —
        ``PreLabelRunFailed`` carrying its code and sentence.
        """
        failed = self.failure
        if failed is None:
            return
        if failed.exception is not None:
            raise failed.exception
        error = failed.error or PreLabelError(None, "the pre-label run failed")
        code = f" ({error.code})" if error.code else ""
        raise PreLabelRunFailed(
            f"job {failed.job_id}: run {failed.run_id} failed{code}: {error.message}"
        )


@dataclass(frozen=True, slots=True)
class PreLabelEnqueued:
    """One job of a queued launch: the row that will run it, and whether it was already live."""

    target: PreLabelTarget
    row: BackgroundJob
    joined: bool


# --- checking ---------------------------------------------------------------


def prepare_job_launch(
    workspace: WorkspaceService,
    job_id: UUID,
    parameters: PreLabelParameters,
    *,
    pool: ProviderPool | None = None,
) -> PreLabelLaunch:
    """A launch over one job, checked whole.

    Raises:
        Everything :func:`prepare_connection`, :func:`target_for` and
            :func:`require_resumable` raise.
        PreLabelRunConflict: the job has a live run asked differently.
    """
    prepared = prepare_connection(workspace, parameters, pool=pool)
    target = target_for(
        workspace, prepared, job_id, class_minimum_confidence=parameters.class_minimum_confidence
    )
    require_resumable(workspace, prepared, parameters, target)
    return _checked(workspace, PreLabelLaunch(parameters, prepared, (target.batch,), (target,)))


def prepare_batch_launch(
    workspace: WorkspaceService,
    batch_id: UUID,
    parameters: PreLabelParameters,
    *,
    pool: ProviderPool | None = None,
) -> PreLabelLaunch:
    """A launch over every open job of one batch, checked whole. No open job is no target.

    Raises:
        Everything :func:`prepare_connection` raises.
        BatchNotFound: no such batch.
        BatchNotInAnnotation: the batch is not open for annotation.
        WorkspaceCorrupt: the batch is open but pinned no schema version.
        SchemaHasNoDetectableClass: its pinned schema holds no class to ask for.
        PreLabelRunConflict: an open job has a live run asked differently.
    """
    prepared = prepare_connection(workspace, parameters, pool=pool)
    batch = BatchService(workspace).require_pre_labelable(batch_id)
    return _checked(workspace, _launch_over(workspace, parameters, prepared, [batch]))


def prepare_project_launch(
    workspace: WorkspaceService,
    project_id: UUID,
    parameters: PreLabelParameters,
    *,
    batch_ids: Sequence[UUID] | None = None,
    pool: ProviderPool | None = None,
) -> PreLabelLaunch:
    """A launch over a project's open batches, or the named ones, checked whole.

    Raises:
        Everything :func:`prepare_connection` and ``select_pre_labelable`` raise.
        PreLabelRunConflict: an open job has a live run asked differently.
    """
    prepared = prepare_connection(workspace, parameters, pool=pool)
    selected = select_pre_labelable(
        workspace, project_id, prepared.offers.produces, batch_ids, prepared.offers.tasks
    )
    return _checked(workspace, _launch_over(workspace, parameters, prepared, selected))


def prepare_selection_launch(
    workspace: WorkspaceService,
    batches: Sequence[Batch],
    parameters: PreLabelParameters,
    *,
    pool: ProviderPool | None = None,
) -> PreLabelLaunch:
    """A launch over batches a caller already selected, each read and checked again."""
    prepared = prepare_connection(workspace, parameters, pool=pool)
    service = BatchService(workspace)
    fresh = [service.require_pre_labelable(batch.id) for batch in batches]
    return _checked(workspace, _launch_over(workspace, parameters, prepared, fresh))


def _launch_over(
    workspace: WorkspaceService,
    parameters: PreLabelParameters,
    prepared: PreparedConnection,
    batches: Sequence[Batch],
) -> PreLabelLaunch:
    if parameters.asset_range is not None:
        raise InvalidPreLabelRange(
            "a range is a window over one job's assets, so a batch or project launch takes "
            "none; launch each ranged run on its job"
        )
    targets: list[PreLabelTarget] = []
    for batch in batches:
        schema = require_detectable_schema(
            workspace, batch, prepared.offers.produces, prepared.offers.tasks
        )
        plan = plan_for(schema, prepared.offers)
        require_class_floors(schema, plan, parameters.class_minimum_confidence)
        for index, job in enumerate(open_jobs_of(workspace, batch.id)):
            target = PreLabelTarget(batch, job, index, schema, plan)
            require_resumable(workspace, prepared, parameters, target)
            targets.append(target)
    return PreLabelLaunch(parameters, prepared, tuple(batches), tuple(targets))


def _checked(workspace: WorkspaceService, launch: PreLabelLaunch) -> PreLabelLaunch:
    live: dict[str, BackgroundJob] = {}
    for row in workspace.job_queue.list(states=LIVE_JOB_STATES, types={PRE_LABEL_JOB_TYPE}):
        named = row.payload.get(ANNOTATION_JOB_KEY)
        if isinstance(named, str):
            live.setdefault(named, row)
    for target in launch.targets:
        found = live.get(str(target.job.id))
        if found is not None and not _abandoned(found):
            _require_equivalent(launch, found, launch.payload_for(target), target.job.id)
    return launch


def _require_equivalent(
    launch: PreLabelLaunch, live: BackgroundJob, payload: dict[str, JsonValue], job_id: UUID
) -> None:
    there, here = launch.resolved(live.payload), launch.resolved(payload)
    differing = pre_label_run_differences(there, here)
    if not differing:
        return
    details = "; ".join(
        f"{key} {there.get(key)!r} there, {here.get(key)!r} here" for key in differing
    )
    raise PreLabelRunConflict(
        f"job {job_id} already has a pre-label run {live.id} {live.state.value}, asked "
        f"differently ({details}); wait for it to finish or cancel it, then ask again"
    )


def _abandoned(row: BackgroundJob) -> bool:
    return row.state is BackgroundJobState.RUNNING and is_gone(row.worker)


def _recover(workspace: WorkspaceService, row: BackgroundJob) -> None:
    if row.worker is not None:
        workspace.job_queue.abandon(row.id, worker=row.worker, reason=ABANDONED_REASON)


def _busy(job_id: UUID) -> WorkspaceBusy:
    return WorkspaceBusy(
        f"job {job_id}'s pre-label runs kept settling and starting while this one was "
        "launched; ask again"
    )


# --- queueing ---------------------------------------------------------------


def enqueue_or_join(
    workspace: WorkspaceService, launch: PreLabelLaunch, target: PreLabelTarget
) -> tuple[BackgroundJob, bool]:
    """The queued row for ``target``, or the live equivalent run's; true when it was live already.

    Raises:
        PreLabelRunConflict: the job's live run was asked differently.
        WorkspaceBusy: the job's live run kept changing under this call.
    """
    payload = launch.payload_for(target)
    queue = workspace.job_queue
    jobs = JobService(workspace)
    for _ in range(_ATTEMPTS):
        created = queue.add_live(
            BackgroundJob(type=PRE_LABEL_JOB_TYPE, payload=payload, idempotent=True)
        )
        if created is not None:
            return created, False
        live = jobs.live_job(target.job.id, job_type=PRE_LABEL_JOB_TYPE)
        if live is None:
            continue
        if _abandoned(live):
            _recover(workspace, live)
            continue
        _require_equivalent(launch, live, payload, target.job.id)
        return live, True
    raise _busy(target.job.id)


def enqueue_or_join_launch(
    workspace: WorkspaceService, launch: PreLabelLaunch
) -> tuple[PreLabelEnqueued, ...]:
    """:func:`enqueue_or_join` for every target, in order.

    The launch was checked for conflicts whole; a conflicting run that appears
    after that check refuses the job it meets, and the rows queued or joined
    before it stay live. The refusal carries them in ``launched`` — job, row and
    whether it was joined — so its caller can report every row it left live.

    Raises:
        PreLabelRunConflict, WorkspaceBusy: as :func:`enqueue_or_join`, with
            ``launched`` set.
    """
    done: list[PreLabelEnqueued] = []
    try:
        for target in launch.targets:
            done.append(PreLabelEnqueued(target, *enqueue_or_join(workspace, launch, target)))
    except (PreLabelRunConflict, WorkspaceBusy) as exc:
        exc.launched = tuple(
            {
                "batch_id": str(one.target.batch.id),
                "annotation_job_id": str(one.target.job.id),
                "job_id": str(one.row.id),
                "joined": one.joined,
            }
            for one in done
        )
        raise
    return tuple(done)


# --- running here -----------------------------------------------------------


def run_launch(
    workspace: WorkspaceService,
    launch: PreLabelLaunch,
    *,
    on_batch: Callable[[Batch], None] | None = None,
    on_plan: Callable[[Batch, int, PreLabelPlan], None] | None = None,
    on_progress: Callable[[Batch, int, int], None] | None = None,
    on_join: Callable[[Batch, UUID, UUID, str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    observer: RecordedRunObserver | None = None,
    pool: ProviderPool | None = None,
    poll_interval_s: float = JOIN_POLL_INTERVAL_S,
    sleep: Callable[[float], None] = time.sleep,
) -> PreLabelFanOutReport:
    """Run every target here, one after another, and report each.

    ``on_plan`` is handed a job's plan once its run is owned or joined, before
    the first forward pass; ``on_progress`` counts the job's assets, a joined
    run's as its row reports them. ``on_join`` is told — job, run id and who
    holds it — once this caller starts waiting on another caller's run.
    ``should_stop`` stops the run in flight at its next asset, or stops waiting
    for a joined one without touching it. ``observer`` hears only of rows run
    here.

    **A wait has no bound of its own.** A joined run is waited on until it
    settles: one an inline process holds until that process finishes it, or is
    found gone; one a server's dispatcher holds until that server finishes it, or
    restarts and sweeps it. Only ``should_stop`` ends the wait sooner.

    **A queued row claimed here is still the other caller's run.** If this
    caller's own ``should_stop``, ``KeyboardInterrupt`` or ``SystemExit`` ends it,
    the row is settled ``failed`` saying it was handed back, and an equivalent
    idempotent row is queued in its place for a dispatcher; a cancel request on
    the row itself, or a failure of the run, settles it as usual.

    A ``KeyboardInterrupt`` or ``SystemExit`` settles the run in flight and
    propagates; every other failure is reported.
    """
    items: list[PreLabelJobReport] = []
    halted = stopped = False
    for batch in launch.batches:
        targets = [target for target in launch.targets if target.batch.id == batch.id]
        if not halted and on_batch is not None:
            on_batch(batch)
        for target in targets:
            if not halted and _asked(should_stop):
                halted = stopped = True
            if halted:
                items.append(PreLabelJobReport(batch, target.job.id, PreLabelJobStatus.SKIPPED))
                continue
            item = _run_target(
                workspace,
                launch,
                target,
                on_plan=on_plan,
                on_progress=on_progress,
                on_join=on_join,
                should_stop=should_stop,
                observer=observer,
                pool=pool,
                poll_interval_s=poll_interval_s,
                sleep=sleep,
            )
            items.append(item)
            # A cancel request on one job's row stops that job alone; the caller's
            # own ``should_stop`` stops the launch.
            if item.status is PreLabelJobStatus.FAILED:
                halted = True
            elif item.status is PreLabelJobStatus.CANCELLED and _asked(should_stop):
                halted = stopped = True
    return PreLabelFanOutReport(tuple(items), stopped=stopped)


def _asked(should_stop: Callable[[], bool] | None) -> bool:
    return should_stop is not None and should_stop()


def _failed(
    target: PreLabelTarget,
    exc: BaseException,
    *,
    run_id: UUID | None = None,
    joined: bool = False,
) -> PreLabelJobReport:
    return PreLabelJobReport(
        target.batch,
        target.job.id,
        PreLabelJobStatus.FAILED,
        joined=joined,
        run_id=run_id,
        plan=target.plan,
        error=PreLabelError(error_code(exc), str(exc) or type(exc).__name__),
        exception=exc,
    )


@dataclass(slots=True)
class _Callbacks:
    on_plan: Callable[[Batch, int, PreLabelPlan], None] | None
    on_progress: Callable[[Batch, int, int], None] | None
    on_join: Callable[[Batch, UUID, UUID, str], None] | None
    should_stop: Callable[[], bool] | None
    observer: RecordedRunObserver | None
    pool: ProviderPool | None
    poll_interval_s: float
    sleep: Callable[[float], None]
    announced: bool = False
    waiting: bool = False

    def plan(self, target: PreLabelTarget) -> None:
        if self.on_plan is not None and not self.announced:
            self.on_plan(target.batch, target.index, target.plan)
        self.announced = True

    def progress(self, target: PreLabelTarget, done: int, total: int) -> None:
        if self.on_progress is not None:
            self.on_progress(target.batch, done, total)

    def joined(self, target: PreLabelTarget, row: BackgroundJob) -> None:
        if self.on_join is not None and not self.waiting:
            self.on_join(target.batch, target.job.id, row.id, describe_owner(row.worker))
        self.waiting = True

    def stopping(self) -> bool:
        return self.should_stop is not None and self.should_stop()


def _run_target(
    workspace: WorkspaceService,
    launch: PreLabelLaunch,
    target: PreLabelTarget,
    *,
    on_plan: Callable[[Batch, int, PreLabelPlan], None] | None,
    on_progress: Callable[[Batch, int, int], None] | None,
    on_join: Callable[[Batch, UUID, UUID, str], None] | None,
    should_stop: Callable[[], bool] | None,
    observer: RecordedRunObserver | None,
    pool: ProviderPool | None,
    poll_interval_s: float,
    sleep: Callable[[float], None],
) -> PreLabelJobReport:
    calls = _Callbacks(
        on_plan, on_progress, on_join, should_stop, observer, pool, poll_interval_s, sleep
    )
    jobs = JobService(workspace)
    try:
        jobs.require_pre_labelable(target.job.id)
    except VisionSetError as exc:
        return _failed(target, exc)
    payload = launch.payload_for(target)
    owner = owner_tag(INLINE_WORKER)
    for _ in range(_ATTEMPTS):
        row = workspace.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=payload,
                state=BackgroundJobState.RUNNING,
                # Not idempotent: a crash must not make the next server start re-run
                # work nobody asked it to; the orphan sweep settles it instead.
                idempotent=False,
                attempt=1,
                worker=owner,
                started_at=datetime.now(UTC),
            )
        )
        if row is not None:
            return _run_owned(workspace, launch, target, row, calls, joined=False)
        live = jobs.live_job(target.job.id, job_type=PRE_LABEL_JOB_TYPE)
        if live is None:
            continue
        if _abandoned(live):
            _recover(workspace, live)
            continue
        try:
            _require_equivalent(launch, live, payload, target.job.id)
        except PreLabelRunConflict as exc:
            return _failed(target, exc)
        joined = _join(workspace, launch, target, live, calls, owner)
        if joined is not None:
            return joined
    return _failed(target, _busy(target.job.id))


def _join(
    workspace: WorkspaceService,
    launch: PreLabelLaunch,
    target: PreLabelTarget,
    live: BackgroundJob,
    calls: _Callbacks,
    owner: str,
) -> PreLabelJobReport | None:
    """Wait for ``live`` to settle and report it; ``None`` once a dead owner's row was settled."""
    queue = workspace.job_queue
    calls.plan(target)
    current: BackgroundJob | None = live
    while current is not None and not current.settled:
        if current.state is BackgroundJobState.QUEUED:
            claimed = queue.claim(owner, job_id=current.id)
            if claimed is not None:
                return _run_owned(workspace, launch, target, claimed, calls, joined=True)
        elif _abandoned(current):
            _recover(workspace, current)
            return None
        calls.joined(target, current)
        if current.total is not None:
            calls.progress(target, min(current.processed, current.total), current.total)
        if calls.stopping():
            return PreLabelJobReport(
                target.batch,
                target.job.id,
                PreLabelJobStatus.CANCELLED,
                joined=True,
                run_id=current.id,
                plan=target.plan,
            )
        calls.sleep(calls.poll_interval_s)
        current = queue.get(current.id)
    if current is None:
        return PreLabelJobReport(
            target.batch,
            target.job.id,
            PreLabelJobStatus.FAILED,
            joined=True,
            run_id=live.id,
            plan=target.plan,
            error=PreLabelError(None, f"pre-label run {live.id} disappeared while joined"),
        )
    return _settled_report(target, current)


def _settled_report(target: PreLabelTarget, row: BackgroundJob) -> PreLabelJobReport:
    outcome = outcome_of(row.result)
    if row.state is BackgroundJobState.SUCCEEDED:
        status = PreLabelJobStatus.JOINED
    elif row.state is BackgroundJobState.CANCELLED:
        status = PreLabelJobStatus.CANCELLED
    else:
        status = PreLabelJobStatus.FAILED
    return PreLabelJobReport(
        target.batch,
        target.job.id,
        status,
        joined=True,
        run_id=row.id,
        plan=target.plan,
        outcome=outcome,
        error=(
            PreLabelError(row.error_code, row.error or "the joined pre-label run failed")
            if status is PreLabelJobStatus.FAILED
            else None
        ),
    )


def _run_owned(
    workspace: WorkspaceService,
    launch: PreLabelLaunch,
    target: PreLabelTarget,
    row: BackgroundJob,
    calls: _Callbacks,
    *,
    joined: bool,
) -> PreLabelJobReport:
    """Run ``target`` on a row this process holds, and settle the row with the receipt.

    ``joined`` is a row another caller queued and this one claimed: stopped by
    this caller rather than by a cancel on the row, it is handed back.
    """
    queue = workspace.job_queue
    reporter = SqliteProgressReporter(workspace.metadata_store, row.id)
    if calls.observer is not None:
        calls.observer.recorded(row)
    calls.plan(target)
    hand_back = joined and row.idempotent
    caller_stopped = False
    fence = None if row.worker is None else RunFence(job_id=row.id, worker=row.worker)

    def progress(done: int, total: int) -> None:
        reporter.report(processed=done, total=total)
        calls.progress(target, done, total)

    def stop() -> bool:
        nonlocal caller_stopped
        if reporter.is_cancelled():
            return True
        caller_stopped = calls.stopping()
        return caller_stopped

    def superseded_error() -> PreLabelRunSuperseded:
        return PreLabelRunSuperseded(
            f"pre-label run {row.id} was settled under this process before it finished; "
            "its outcome was not written"
        )

    def settle(
        outcome: BackgroundJobOutcome, error: BaseException | None = None
    ) -> VisionSetError | None:
        refusal: VisionSetError | None = None
        told, cause = outcome, error
        try:
            # A row that will not take its receipt — settled by a sweep that took
            # this process for dead, say — must not cost the run its result.
            queue.finish(row.id, outcome, worker=row.worker)
        except VisionSetError as exc:
            refusal = exc
            if _superseded_by(exc):
                cause = superseded_error()
                told = BackgroundJobOutcome(
                    state=BackgroundJobState.FAILED,
                    error=str(cause),
                    error_code=error_code(cause),
                    processed=reporter.reported_processed,
                    total=reporter.reported_total,
                )
        finally:
            if calls.observer is not None:
                calls.observer.settled(row, told, cause)
        return refusal

    def superseded() -> PreLabelJobReport:
        return _failed(target, superseded_error(), run_id=row.id, joined=joined)

    try:
        outcome = execute_pre_label(
            workspace,
            launch.parameters,
            launch.prepared,
            target,
            on_progress=progress,
            should_stop=stop,
            pool=calls.pool,
            fence=fence,
        )
    except BaseException as exc:
        if hand_back and not isinstance(exc, Exception):
            _hand_back(workspace, row, reporter, settle, exc)
            raise
        settle(
            BackgroundJobOutcome(
                state=BackgroundJobState.FAILED,
                error=str(exc) or type(exc).__name__,
                error_code=error_code(exc),
                processed=reporter.reported_processed,
                total=reporter.reported_total,
            ),
            exc,
        )
        if not isinstance(exc, Exception):
            raise
        return _failed(target, exc, run_id=row.id, joined=joined)
    # ``stopped_early`` is only ever set by ``stop``, and both of its sources are
    # a cancellation: a request on the row, or the caller's own.
    cancelled = outcome.stopped_early
    if cancelled and caller_stopped and hand_back:
        refused, requeued = _hand_back(workspace, row, reporter, settle, None)
        if _superseded_by(refused):
            return superseded()
        return PreLabelJobReport(
            target.batch,
            target.job.id,
            PreLabelJobStatus.CANCELLED,
            joined=True,
            run_id=row.id if requeued is None else requeued.id,
            plan=target.plan,
            outcome=outcome,
        )
    refused = settle(
        BackgroundJobOutcome(
            state=BackgroundJobState.CANCELLED if cancelled else BackgroundJobState.SUCCEEDED,
            result=outcome_result(outcome, job_id=target.job.id, batch_id=target.batch.id),
            processed=reporter.reported_processed,
            total=reporter.reported_total,
        )
    )
    if _superseded_by(refused):
        return superseded()
    return PreLabelJobReport(
        target.batch,
        target.job.id,
        PreLabelJobStatus.CANCELLED if cancelled else PreLabelJobStatus.COMPLETED,
        joined=joined,
        run_id=row.id,
        plan=target.plan,
        outcome=outcome,
    )


HANDED_BACK_REASON: Final = (
    "the inline caller that took this queued run over was stopped before finishing it; "
    "an equivalent run was queued in its place"
)


def _superseded_by(refusal: VisionSetError | None) -> bool:
    """Whether a refused receipt means the row was settled, or vanished, under its run."""
    return isinstance(refusal, InvalidTransition | BackgroundJobNotFound)


def _hand_back(
    workspace: WorkspaceService,
    row: BackgroundJob,
    reporter: SqliteProgressReporter,
    settle: Callable[[BackgroundJobOutcome, BaseException | None], VisionSetError | None],
    error: BaseException | None,
) -> tuple[VisionSetError | None, BackgroundJob | None]:
    """Settle a claimed row this caller stopped, and queue its equivalent for a dispatcher.

    The state machine never takes a row back to ``queued``, so the run continues
    as a new row, as the start-up sweep re-queues an idempotent orphan; what the
    stopped attempt entered stays, and the new row resumes over what is left.

    Only a settle that landed queues the equivalent: a row settled under this
    caller belongs to whoever settled it, and is never re-queued from here.
    Answers the settle's refusal, if any, and the queued row, if any.
    """
    refused = settle(
        BackgroundJobOutcome(
            state=BackgroundJobState.FAILED,
            error=HANDED_BACK_REASON,
            processed=reporter.reported_processed,
            total=reporter.reported_total,
        ),
        error,
    )
    if refused is not None:
        return refused, None
    with suppress(VisionSetError):
        return None, workspace.job_queue.add_live(
            BackgroundJob(type=row.type, payload=dict(row.payload), idempotent=True)
        )
    return None, None


# --- the earlier spellings ------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PreLabeledJob:
    """One job a selection run finished, with its batch and the plan it asked under."""

    batch: Batch
    job_id: UUID
    outcome: PreLabelOutcome
    plan: PreLabelPlan


def pre_label_recorded(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    connection_id: UUID,
    minimum_confidence: float | None = None,
    replace_model_labels: bool = False,
    geometries: frozenset[GeometryType] | None = None,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    on_plan: Callable[[PreLabelPlan], None] | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    pool: ProviderPool | None = None,
    observer: RecordedRunObserver | None = None,
) -> PreLabelOutcome:
    """One job's launch run here, its failure raised: :func:`run_launch` for a single job.

    A run stopped while waiting on a joined one answers an empty outcome with
    ``stopped_early``.
    """
    launch = prepare_job_launch(
        workspace,
        job_id,
        PreLabelParameters(
            connection_id=connection_id,
            minimum_confidence=minimum_confidence,
            replace_model_labels=replace_model_labels,
            geometries=geometries,
            task=task,
            prompt=prompt,
            label_policy=label_policy,
            class_minimum_confidence=class_minimum_confidence,
        ),
        pool=pool,
    )
    report = run_launch(
        workspace,
        launch,
        on_plan=None if on_plan is None else lambda _batch, _index, plan: on_plan(plan),
        on_progress=(
            None if on_progress is None else lambda _batch, done, total: on_progress(done, total)
        ),
        should_stop=should_stop,
        observer=observer,
        pool=pool,
    )
    report.raise_for_failure()
    (item,) = report.items
    return item.outcome or PreLabelOutcome(0, 0, 0, stopped_early=True)


def pre_label_selection(
    workspace: WorkspaceService,
    selected: Sequence[Batch],
    *,
    connection_id: UUID,
    minimum_confidence: float | None = None,
    geometries: frozenset[GeometryType] | None = None,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    on_batch: Callable[[Batch], None] | None = None,
    on_plan: Callable[[Batch, int, PreLabelPlan], None] | None = None,
    on_progress: Callable[[Batch, int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    pool: ProviderPool | None = None,
    observer: RecordedRunObserver | None = None,
) -> list[PreLabeledJob]:
    """:func:`run_launch` over batches already selected, its failure raised.

    What earlier jobs entered stays entered. Answers the jobs that ran to an outcome.
    """
    launch = prepare_selection_launch(
        workspace,
        selected,
        PreLabelParameters(
            connection_id=connection_id,
            minimum_confidence=minimum_confidence,
            geometries=geometries,
            task=task,
            prompt=prompt,
            label_policy=label_policy,
            class_minimum_confidence=class_minimum_confidence,
        ),
        pool=pool,
    )
    report = run_launch(
        workspace,
        launch,
        on_batch=on_batch,
        on_plan=on_plan,
        on_progress=on_progress,
        should_stop=should_stop,
        observer=observer,
        pool=pool,
    )
    report.raise_for_failure()
    return [
        PreLabeledJob(item.batch, item.job_id, item.outcome, item.plan)
        for item in report.items
        if item.outcome is not None and item.plan is not None
    ]
