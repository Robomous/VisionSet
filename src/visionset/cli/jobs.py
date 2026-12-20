# usage: from visionset.cli.jobs import job_app
"""``visionset job`` — the annotator's unit of work, driven from a shell.

Twelve commands: ``list``, ``show``, ``assign``, ``next``, ``progress``, ``start``, ``mark``,
``confirm-pre-labeled``, ``complete``, ``pre-label``, which invokes shared
inference inline because a terminal has no dispatcher — ``batch pre-label``'s pattern,
one job down — ``cancel-pre-label``, which stops a run started anywhere, and
``abandon-pre-label``, which settles a run nobody can show is alive.

``next`` and ``mark`` are what make "the full cycle without touching Python"
true: a batch cannot be completed until every asset has settled, and nothing else
here settles one. ``next`` is how a shell learns which asset ids are still
outstanding without this module rebuilding the job-to-asset join the API does
server-side.

**Say the wart out loud.** ``--progress annotated`` records that somebody labeled
an asset and writes no label; labels come from ``pre-label`` or ``visionset
annotation``. A release published off a batch driven only with ``mark`` carries
``annotation_count: 0``, and that is what its manifest honestly says.

Ids only, for jobs and assets both: neither has a name, and both ids come off the
previous command's stdout.
"""

from __future__ import annotations

import sys
from contextlib import redirect_stdout
from typing import Annotated, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._progress import Progress
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import (
    ClassMinimumConfidenceOption,
    GeometryOption,
    LabelPolicyOption,
    MinimumConfidenceOption,
    PromptOption,
    TaskOption,
    announce_join,
    announce_plan,
    class_floors_of,
    finish_pre_label,
)
from visionset.cli.inference import ConnectionArgument
from visionset.inference import (
    PreLabelParameters,
    geometry_selection,
    named_prompt,
    named_task,
    prepare_job_launch,
    run_launch,
)
from visionset.jobs.inline import Surface, pre_label_observer
from visionset.kernel.domain import (
    MARK_TRANSITIONS,
    MAX_PRE_LABEL_RANGE,
    AssetProgress,
    BackgroundJobState,
    LabelPolicy,
    PreLabelRange,
    PreLabelRun,
)
from visionset.kernel.errors import InvalidPreLabelRange
from visionset.kernel.services import BatchService, InferenceConnectionService, JobService
from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT

job_app = typer.Typer(help="Drive annotation jobs.", no_args_is_help=True)

JobArgument = Annotated[UUID, typer.Argument(help="The annotation job, by id.")]
"""Module-level for the ``get_type_hints`` reason ``WorkspaceOption`` is."""

_COLUMNS: Final = ("ID", "STATE", "ASSETS", "ASSIGNEE")

_ASSET_COLUMNS: Final = ("ID", "CONTENT_HASH", "WIDTH", "HEIGHT")

_PROGRESS_COLUMNS: Final = tuple(state.value.upper() for state in AssetProgress) + ("TOTAL",)
"""Read off the enum, so a sixth state cannot be silently missing from the table."""

_MARKABLE: Final = [
    state.value
    for state in AssetProgress
    if any(state in landed for landed in MARK_TRANSITIONS.values())
]
"""Only the states ``mark`` can land, read off the kernel's table."""


_MARK_MOVES: Final = "; ".join(
    f"{current.value} -> {', '.join(sorted(state.value for state in landed))}"
    for current, landed in MARK_TRANSITIONS.items()
    if landed
)
"""The legal moves, read off the kernel's table, for ``mark``'s help."""


def _markable(value: str) -> AssetProgress:
    if value not in _MARKABLE:
        raise typer.BadParameter(f"{value!r} is not one of {', '.join(_MARKABLE)}")
    return AssetProgress(value)


_UNKNOWN: Final = "-"
"""What an asset with no recorded dimensions — or a job with no assignee — shows."""


@job_app.command("list")
def job_list(
    batch: Annotated[UUID, typer.Option("--batch", help="The batch whose jobs to list.")],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a batch's jobs, in segment order. A draft batch has none."""
    with opened_workspace(workspace) as service:
        batches = BatchService(service)
        # The batch itself, not only the id the flag carried: both job actions
        # need the batch open, so ``allowed_actions`` cannot be answered without it.
        found = batches.get(batch)
        jobs = batches.jobs(batch)
        runs = JobService(service).pre_label_runs()
    if json_out:
        document(
            wire.page(
                [
                    wire.job(
                        j, batch_id=found.id, batch_state=found.state, pre_labeled=runs.get(j.id)
                    )
                    for j in jobs
                ]
            )
        )
        return
    table(
        _COLUMNS,
        [(str(j.id), j.state.value, str(len(j.progress)), j.assignee or _UNKNOWN) for j in jobs],
    )
    if not jobs:
        note(f"Batch {batch} has no jobs; approve it first.")


@job_app.command("show")
def job_show(
    job: JobArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show one job: its state, assignee, counts, and the batch and schema it answers to."""
    with opened_workspace(workspace) as service:
        jobs = JobService(service)
        found = jobs.get(job)
        batch = jobs.batch(job)
        progress = wire.progress_counts(jobs.job_progress(job))
        payload = {
            **wire.job(
                found,
                batch_id=batch.id,
                batch_state=batch.state,
                pre_labeled=jobs.latest_pre_label_run(job),
            ),
            "batch_state": batch.state.value,
            "schema_version": batch.schema_version,
            "progress": progress,
        }
    if json_out:
        document(payload)
        return
    typer.echo(f"Job {found.id}")
    typer.echo(f"State: {found.state.value}")
    typer.echo(f"Assignee: {found.assignee or _UNKNOWN}")
    typer.echo(f"Batch: {batch.id} ({batch.state.value})")
    typer.echo(
        "Schema version: "
        + (_UNKNOWN if batch.schema_version is None else str(batch.schema_version))
    )
    typer.echo(
        "Progress: "
        + ", ".join(f"{progress[state.value]} {state.value}" for state in AssetProgress)
    )


@job_app.command("assign")
def job_assign(
    job: JobArgument,
    assignee: Annotated[
        str | None,
        typer.Option("--assignee", help="Who is working this job. A name, not an account."),
    ] = None,
    clear: Annotated[
        bool, typer.Option("--clear", help="Clear the assignee instead of setting one.")
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Name who is working a job, or clear it. Legal in any job or batch state."""
    if clear == (assignee is not None):
        raise typer.BadParameter("pass exactly one of --assignee NAME or --clear")
    with opened_workspace(workspace) as service:
        jobs = JobService(service)
        assigned = jobs.assign(job, None if clear else assignee)
        batch = jobs.batch(job)
        payload = wire.job(
            assigned,
            batch_id=batch.id,
            batch_state=batch.state,
            pre_labeled=jobs.latest_pre_label_run(job),
        )
    if json_out:
        document(payload)
        return
    note(
        f"Cleared the assignee of job {assigned.id}."
        if assigned.assignee is None
        else f"Job {assigned.id} is assigned to {assigned.assignee!r}."
    )
    typer.echo(str(assigned.id))


@job_app.command("next")
def job_next(
    job: JobArgument,
    count: Annotated[
        int,
        typer.Option("--count", "-n", min=1, help="How many to hand back."),
    ] = NEXT_PENDING_DEFAULT,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """The next assets of a job still awaiting annotation, in batch order.

    Order is the stored position, not insertion luck, so two callers asking for
    the next ten get the same ten.
    """
    # ``min=1`` because ``next_pending`` refuses a non-positive count with a bare
    # ``ValueError``, which would surface only as a generic failure, not a reason.
    with opened_workspace(workspace) as service:
        assets = JobService(service).next_pending(job, count)
    if json_out:
        document(wire.page([wire.asset(a) for a in assets]))
        return
    table(
        _ASSET_COLUMNS,
        [
            (
                str(a.id),
                a.content_hash,
                _UNKNOWN if a.width is None else str(a.width),
                _UNKNOWN if a.height is None else str(a.height),
            )
            for a in assets
        ],
    )
    if not assets:
        note(f"Job {job} has nothing left awaiting annotation.")


@job_app.command("progress")
def job_progress(
    job: JobArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """How many of a job's assets sit in each state."""
    with opened_workspace(workspace) as service:
        counts = JobService(service).job_progress(job)
    if json_out:
        document(wire.progress_counts(counts))
        return
    table(
        _PROGRESS_COLUMNS,
        [tuple(str(counts[state]) for state in AssetProgress) + (str(sum(counts.values())),)],
    )


@job_app.command("start")
def job_start(
    job: JobArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Take a pending job."""
    with opened_workspace(workspace) as service:
        service_jobs = JobService(service)
        started = service_jobs.start(job)
        batch = service_jobs.batch(started.id)
        run = service_jobs.latest_pre_label_run(started.id)
    if json_out:
        document(wire.job(started, batch_id=batch.id, batch_state=batch.state, pre_labeled=run))
        return
    note(f"Job {started.id} is now {started.state.value}.")
    typer.echo(str(started.id))


@job_app.command("mark")
def job_mark(
    job: JobArgument,
    asset: Annotated[UUID, typer.Argument(help="The asset in that job.")],
    progress: Annotated[
        AssetProgress,
        typer.Option(
            "--progress",
            help=f"Where the asset has got to. Legal moves: {_MARK_MOVES}.",
            parser=_markable,
            metavar=f"[{'|'.join(_MARKABLE)}]",
        ),
    ],
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Record where one asset of a job has got to.

    Marking a state the asset already holds is a no-op — but the batch gate
    fires first, so writing into a batch that is not in annotation is refused even when the
    value would not change. To keep a model's labels on every pre-labeled asset
    at once, use `job confirm-pre-labeled`.
    """
    with opened_workspace(workspace) as service:
        JobService(service).mark(job, asset, progress)
    if json_out:
        document(wire.asset_progress(asset, progress))
        return
    note(f"Asset {asset} is now {progress.value}.")


@job_app.command("confirm-pre-labeled")
def job_confirm_pre_labeled(
    job: JobArgument,
    min_confidence: Annotated[
        float | None,
        typer.Option(
            "--min-confidence",
            min=0.0,
            max=1.0,
            help="Confirm only assets whose every model label scores at least this, in [0, 1].",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Keep a model's labels on every pre-labeled asset of a job, in one transaction.

    This skips human review: nobody looks at the assets. Each moves
    pre_labeled -> annotated, the move `job mark --progress annotated` makes on
    one asset; its labels keep provenance=model, nothing becomes accepted, and
    `batch assets --json` shows it bulk_confirmed until its next move.
    """
    with opened_workspace(workspace) as service:
        found = JobService(service).confirm_pre_labeled(job, min_confidence=min_confidence)
    if json_out:
        document(wire.pre_label_confirmation(found))
        return
    passed = found.below_threshold + found.unscored + found.not_model_labeled
    skipped = (
        f"; left {passed} pre-labeled ({found.below_threshold} below the threshold, "
        f"{found.unscored} unscored, {found.not_model_labeled} not labeled by a model alone)"
        if passed
        else ""
    )
    note(f"Confirmed {len(found.confirmed)} pre-labeled asset(s) unseen{skipped}.")
    typer.echo(str(len(found.confirmed)))


@job_app.command("complete")
def job_complete(
    job: JobArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Close a job, once every one of its assets has settled.

    Settled means annotated, skipped or accepted — review is optional, so a
    reviewed-and-accepted asset and a plainly annotated one both count.
    Completing a job never completes its batch; `batch complete` derives that.
    """
    with opened_workspace(workspace) as service:
        service_jobs = JobService(service)
        completed = service_jobs.complete(job)
        batch = service_jobs.batch(completed.id)
        run = service_jobs.latest_pre_label_run(completed.id)
    if json_out:
        document(wire.job(completed, batch_id=batch.id, batch_state=batch.state, pre_labeled=run))
        return
    note(f"Job {completed.id} is now {completed.state.value}.")
    typer.echo(str(completed.id))


@job_app.command("cancel-pre-label")
def job_cancel_pre_label(
    job: JobArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Stop the pre-labeling run under way on a job, wherever it was started.

    Reaches a run another terminal, an agent, the browser or the API started. A
    queued run is cancelled outright; a running one stops at an asset boundary, so
    the frame in flight lands or rolls back whole and earlier frames keep their
    pre_labeled labels. A job with no live run is left as it is.
    """
    with opened_workspace(workspace) as service:
        service_jobs = JobService(service)
        run = service_jobs.cancel_pre_label(job)
        found = service_jobs.get(job)
        batch = service_jobs.batch(job)
    if json_out:
        document(wire.job(found, batch_id=batch.id, batch_state=batch.state, pre_labeled=run))
        return
    if run is None:
        note(f"Job {job} has no pre-labeling run.")
    elif run.state is BackgroundJobState.RUNNING:
        note(
            f"Asked pre-labeling run {run.job_id} to stop; it stops at an asset boundary. "
            f"Its owner {run.owner or _UNKNOWN} reads {_liveness(run)}. A run whose process "
            "is gone stays running until it is recovered: one provably gone here, by the next "
            "launch or server start; one that cannot be shown alive, by "
            "`job abandon-pre-label`."
        )
    else:
        note(f"Pre-labeling run {run.job_id} on job {job} is {run.state.value}.")
    typer.echo(str(job))


@job_app.command("abandon-pre-label")
def job_abandon_pre_label(
    job: JobArgument,
    run: Annotated[
        UUID,
        typer.Option("--run", help="The run's id: pre_label_run.job_id in `job list --json`."),
    ],
    owner: Annotated[
        str,
        typer.Option("--owner", help="The run's owner: pre_label_run.owner in `job list --json`."),
    ],
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask.")] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Settle a running pre-label run failed when nobody can show its process is alive.

    For a run whose owner is gone, on another machine, or a process this platform
    will not be asked about. Scoped to --run and --owner as last read: a run that
    settled, a newer run or another owner is refused PRE_LABEL_RUN_STALE, and an
    owner provably running here PRE_LABEL_RUN_OWNER_ALIVE (use `job
    cancel-pre-label`). Kills nothing; what the run entered stays pre_labeled, and
    the next `job pre-label` resumes the rest. Asks unless --yes is given;
    declining refuses with CONFIRMATION_REQUIRED.
    """
    with opened_workspace(workspace) as service:
        service_jobs = JobService(service)
        note(
            f"Abandoning pre-labeling run {run} on job {job}, held by {owner}. Nothing is "
            "stopped; the run is settled failed and anything it still tries to write is refused."
        )
        confirmed = yes or _confirmed(f"Abandon pre-labeling run {run} held by {owner}?")
        abandoned = service_jobs.abandon_pre_label_run(
            job, run_id=run, owner=owner, confirm=confirmed
        )
        found = service_jobs.get(job)
        batch = service_jobs.batch(job)
    if json_out:
        document(wire.job(found, batch_id=batch.id, batch_state=batch.state, pre_labeled=abandoned))
        return
    note(f"Pre-labeling run {abandoned.job_id} on job {job} is {abandoned.state.value}.")
    typer.echo(str(abandoned.job_id))


def _liveness(run: PreLabelRun) -> str:
    return _UNKNOWN if run.owner_liveness is None else run.owner_liveness.value


def _stdin_is_terminal() -> bool:
    return sys.stdin.isatty()


def _confirmed(question: str) -> bool:
    if not _stdin_is_terminal():
        return False
    # The prompt's input() writes part of the prompt to stdout, which must stay data;
    # and end of input is an abort, which is no consent.
    try:
        with redirect_stdout(sys.stderr):
            return typer.confirm(question, default=False, err=True)
    except typer.Abort:
        typer.echo(err=True)
        return False


def _range_of(start: int | None, count: int | None) -> PreLabelRange | None:
    if start is None and count is None:
        return None
    if start is None or count is None:
        raise InvalidPreLabelRange("--range-start and --range-count name a range together")
    return PreLabelRange(start=start, count=count)


@job_app.command("pre-label")
def job_pre_label(
    job: JobArgument,
    connection: ConnectionArgument,
    minimum_confidence: MinimumConfidenceOption = None,
    class_minimum_confidence: ClassMinimumConfidenceOption = None,
    label_policy: LabelPolicyOption = LabelPolicy.MULTI_LABEL,
    replace_model_labels: Annotated[
        bool,
        typer.Option(
            "--replace-model-labels",
            help="Also rewrite the model labels on frames still pre-labeled (nobody has "
            "touched them). Cannot be undone.",
        ),
    ] = False,
    geometry: GeometryOption = None,
    task: TaskOption = None,
    prompt: PromptOption = None,
    range_start: Annotated[
        int | None,
        typer.Option(
            "--range-start",
            help="First position of the job's assets to consider, from 0, in the job's stored "
            "membership order. Given with --range-count.",
        ),
    ] = None,
    range_count: Annotated[
        int | None,
        typer.Option(
            "--range-count",
            help=f"How many positions from --range-start to consider, 1 to {MAX_PRE_LABEL_RANGE}.",
        ),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a model to label every untouched asset in one job of an open batch.

    Blocks because a terminal has no dispatcher to claim an enqueued run. Run it
    again to resume a stopped run; one asked differently from a run that stopped
    part-way is refused PRE_LABEL_INPUTS_STALE unless --replace-model-labels is given.
    """
    with opened_workspace(workspace) as service:
        asset_range = _range_of(range_start, range_count)
        launch = prepare_job_launch(
            service,
            job,
            PreLabelParameters(
                connection_id=InferenceConnectionService(service).resolve(connection).id,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors_of(class_minimum_confidence),
                replace_model_labels=replace_model_labels,
                geometries=geometry_selection(geometry),
                task=named_task(task),
                prompt=named_prompt(prompt),
                label_policy=label_policy,
                asset_range=asset_range,
            ),
        )
        with Progress() as progress:
            report = run_launch(
                service,
                launch,
                on_plan=progress.interrupting(lambda _batch, _index, plan: announce_plan(plan)),
                on_progress=lambda _batch, done, total: progress.update(None, done, total),
                on_join=progress.interrupting(announce_join),
                observer=pre_label_observer(Surface.CLI),
            )
    finish_pre_label(report, json_out=json_out)
