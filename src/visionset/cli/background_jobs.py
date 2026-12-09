# usage: from visionset.cli.background_jobs import background_job_app
"""``visionset background-job`` — the generic queue: what ran, where it is, what it left.

Not ``job``, which is a slice of annotation work. A background job is a launched
export, ingest or tracking run; this reads the queue and copies out the one file
a finished job names, and launches nothing.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.kernel.domain import BackgroundJob, BackgroundJobState
from visionset.kernel.errors import BackgroundJobNotFound
from visionset.kernel.services import WorkspaceService

background_job_app = typer.Typer(
    help="Read the background queue and fetch what a finished job produced.",
    no_args_is_help=True,
)

JobArgument = Annotated[UUID, typer.Argument(help="The background job, by id.")]

_COLUMNS: Final = ("ID", "TYPE", "STATE", "PROCESSED", "TOTAL", "CREATED")
_NONE: Final = "-"


def _moment(when: Any) -> str | None:
    return None if when is None else wire._moment(when)  # noqa: SLF001


def _document(job: BackgroundJob) -> dict[str, Any]:
    return {
        "id": str(job.id),
        "type": job.type,
        "state": job.state.value,
        "processed": job.processed,
        "total": job.total,
        "failures": [{"name": f.name, "reason": f.reason} for f in job.failures],
        "error": job.error,
        "error_code": job.error_code,
        "result": job.result,
        "cancel_requested": job.cancel_requested,
        "attempt": job.attempt,
        "created_at": _moment(job.created_at),
        "started_at": _moment(job.started_at),
        "finished_at": _moment(job.finished_at),
    }


def _row(job: BackgroundJob) -> tuple[str, ...]:
    return (
        str(job.id),
        job.type,
        job.state.value,
        str(job.processed),
        _NONE if job.total is None else str(job.total),
        _moment(job.created_at) or _NONE,
    )


def _require(workspace: WorkspaceService, job_id: UUID) -> BackgroundJob:
    job = workspace.job_queue.get(job_id)
    if job is None:
        raise BackgroundJobNotFound(f"no background job {job_id} in this workspace")
    return job


@background_job_app.command("list")
def background_job_list(
    state: Annotated[
        list[BackgroundJobState] | None,
        typer.Option("--state", help="Only jobs in this state. Repeat for several."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List every job this workspace has run, newest first."""
    with opened_workspace(workspace) as service:
        found = service.job_queue.list(states=state)
    if json_out:
        document(wire.page([_document(job) for job in found]))
        return
    table(_COLUMNS, [_row(job) for job in found])


@background_job_app.command("show")
def background_job_show(
    job: JobArgument, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """Print where a job is now: progress, failures, error and result."""
    with opened_workspace(workspace) as service:
        found = _require(service, job)
    if json_out:
        document(_document(found))
        return
    table(_COLUMNS, [_row(found)])
    if found.error:
        note(f"Error: {found.error}")


@background_job_app.command("artifact")
def background_job_artifact(
    job: JobArgument,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Where to write the file. Default: its name, here."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Copy out the file a succeeded job produced, today an export archive.

    Refuses a job that has not succeeded, one that produced no file, a file no
    longer on disk, and a destination that already exists.
    """
    with opened_workspace(workspace) as service:
        found = _require(service, job)
        if found.state is not BackgroundJobState.SUCCEEDED:
            raise typer.BadParameter(
                f"job {job} is {found.state.value} and has produced no artifact"
            )
        relative = found.result.get("archive")
        if not isinstance(relative, str):
            raise typer.BadParameter(f"job {job} produced no downloadable artifact")
        root = service.root
        source = (root / relative).resolve()
        if not source.is_relative_to(root) or not source.is_file():
            raise typer.BadParameter(f"the artifact for job {job} is no longer on disk")
        destination = out if out is not None else Path(source.name)
        if destination.exists() or destination.is_symlink():
            raise typer.BadParameter(f"{destination} already exists; choose another --out")
        with source.open("rb") as reader, destination.open("xb") as writer:
            shutil.copyfileobj(reader, writer)
    if json_out:
        document(
            {"job_id": str(job), "path": str(destination), "bytes": destination.stat().st_size}
        )
        return
    typer.echo(str(destination))
