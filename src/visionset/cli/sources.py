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
from visionset.kernel.domain import Source
from visionset.kernel.services import ProjectService, SourceService

source_app = typer.Typer(help="Inspect a project's sources.", no_args_is_help=True)

_COLUMNS: Final = ("ID", "KIND", "NAME", "FRAME", "REGISTERED")

ProjectArgument = Annotated[str, typer.Argument(help="The project, by name or by id.")]
SourceArgument = Annotated[UUID, typer.Argument(help="The source, by id.")]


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
