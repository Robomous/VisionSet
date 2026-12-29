# usage: from visionset.cli.sources import source_app
"""``visionset source`` — the origins a project's assets were ingested from.

Read-only, and the kind of a source is what says its modality: an image
directory, a video or an image sequence holds images; a point-cloud directory or
sequence holds scans. ``--json`` prints what ``GET /projects/{id}/sources``
returns, so a program reads one shape from every surface.

A source of another project reads as missing, not as forbidden, the rule every
cross-scope reference follows.
"""

from __future__ import annotations

from typing import Annotated, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.kernel import SourceNotFound
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    IngestEntryOutcome,
    Source,
)
from visionset.kernel.services import IngestProfileService, ProjectService, SourceService
from visionset.wire import ingest_profile as wire_profile

source_app = typer.Typer(help="Inspect a project's sources.", no_args_is_help=True)

_COLUMNS: Final = ("ID", "KIND", "NAME", "FRAME", "REGISTERED")

ProjectArgument = Annotated[str, typer.Argument(help="The project, by name or by id.")]
SourceArgument = Annotated[UUID, typer.Argument(help="The source, by id.")]
AttemptArgument = Annotated[UUID, typer.Argument(help="An ingest job's or a video import's id.")]

_NOT_RECORDED: Final = "not recorded"


def _count(value: int | None) -> str:
    return _NOT_RECORDED if value is None else str(value)


def _row(source: Source) -> tuple[str, ...]:
    return (
        str(source.id),
        source.kind.value,
        source.name,
        "" if source.frame is None else source.frame.value,
        moment(source.registered_at),
    )


@source_app.command("list")
def source_list(
    project: ProjectArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's sources in registration order."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = SourceService(service).list(resolved.id)
    if json_out:
        document(wire.page([wire.source(one) for one in found]))
        return
    table(_COLUMNS, [_row(one) for one in found])
    if not found:
        note(f"Project {resolved.name!r} has no sources yet.")


@source_app.command("show")
def source_show(
    project: ProjectArgument,
    source: SourceArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print one source of a project."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = SourceService(service).get(source)
        if found.project_id != resolved.id:
            raise SourceNotFound(f"no source {source} in project {resolved.name!r}")
    if json_out:
        document(wire.source(found))
        return
    table(_COLUMNS, [_row(found)])


@source_app.command("ingest-profile")
def source_ingest_profile(
    attempt: AttemptArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show what one ingest attempt was offered, read and added."""
    with opened_workspace(workspace) as service:
        found = IngestProfileService(service).attempt(attempt)
    if json_out:
        document(wire_profile.attempt_profile(found))
        return
    entries, items = found.entries, found.items
    typer.echo(f"Attempt {found.attempt_id}  {found.kind.value}, {found.state.value}")
    typer.echo(f"Source: {found.source_name!r} ({found.source_kind.value}) {found.source_id}")
    typer.echo(f"Batch: {'-' if found.batch_id is None else found.batch_id}")
    typer.echo(
        f"Entries: offered {_count(entries.offered)}, processed {_count(entries.processed)}, "
        f"read {_count(entries.read)}, failed {entries.failed}, skipped {entries.skipped}"
    )
    by_kind = entries.failed_by_kind
    typer.echo(
        f"Failed by kind: {by_kind.unsupported} unsupported, {by_kind.corrupt} corrupt, "
        f"{by_kind.unreadable} unreadable"
    )
    if entries.reason is not None:
        typer.echo(f"Entries note: {entries.reason}")
    typer.echo(
        f"Items: total {_count(items.total)}, new {_count(items.new)}, "
        f"reused {_count(items.reused)}, repeated {_count(items.repeated)}"
    )
    typer.echo(
        f"Unique assets: {_count(items.unique_assets)}, "
        f"deleted since: {_count(items.assets_deleted_since)}"
    )
    if items.not_recorded_reason is not None:
        typer.echo(f"Items not recorded: {items.not_recorded_reason.value}")
    occurrences = found.occurrences
    typer.echo(
        f"Frame positions: {_count(occurrences.count)}"
        + ("" if occurrences.reason is None else f" ({occurrences.reason})")
    )


@source_app.command("ingest-inputs")
def source_ingest_inputs(
    attempt: AttemptArgument,
    outcome: Annotated[
        IngestEntryOutcome | None, typer.Option(help="Keep one kind of input.")
    ] = None,
    limit: Annotated[
        int, typer.Option(min=1, max=ANALYTICS_MAX_LIMIT, help="How many inputs to list.")
    ] = ANALYTICS_DEFAULT_LIMIT,
    offset: Annotated[int, typer.Option(min=0, help="How many to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List what an attempt read, in order, then the entries it could not."""
    with opened_workspace(workspace) as service:
        found = IngestProfileService(service).inputs(
            attempt, outcome=outcome, limit=limit, offset=offset
        )
    if json_out:
        document(wire_profile.input_page(found))
        return
    table(
        ("NAME", "OUTCOME", "POSITION", "ASSET", "FAILURE", "REASON"),
        [
            (
                one.name,
                one.outcome.value,
                "-" if one.position is None else str(one.position),
                "-" if one.asset_id is None else str(one.asset_id),
                "-" if one.failure is None else one.failure.value,
                one.reason or "-",
            )
            for one in found.items
        ],
    )
    note(f"{len(found.items)} of {found.total} input(s).")
    if found.not_recorded_reason is not None:
        note(
            f"Items read are not recorded ({found.not_recorded_reason.value}); "
            "only entries that were not read are listed."
        )
