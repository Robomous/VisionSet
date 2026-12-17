# usage: from visionset.cli.projects import project_app
"""``visionset project`` — the container everything else hangs off.

``create``, ``list``, ``update`` and ``delete`` are each one ``ProjectService``
call, and the rules behind them — a name unique per workspace case-insensitively, a
dataset created in the same transaction and renamed with the project, a blank name
refused, a delete that needs ``confirm`` — are the kernel's and not one of them is
restated here. ``pre-label`` hangs off ``project`` rather than off a group of its
own because its subject is the project, the same way ``batch pre-label``'s subject
is the batch.

``create`` takes its name **positionally** where ``token create`` takes ``--name``,
and the difference is what the name is. A token's name is metadata attached to a
credential whose actual output is the secret; a project's name *is* the project,
the way ``token revoke NAME`` already treats one. Its id goes to stdout alone, so
``P=$(visionset project create road-signs)`` works — though every other command
also takes the name, which is usually what a person types.

``delete`` states the cascade before it asks, and a declined or unanswerable
prompt is passed down as ``confirm=False``, so the refusal is the kernel's
``CONFIRMATION_REQUIRED`` on every surface.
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
    prepare_project_launch,
    run_launch,
)
from visionset.jobs.inline import Surface, pre_label_observer
from visionset.kernel.domain import LabelPolicy
from visionset.kernel.services import (
    InferenceConnectionService,
    JobService,
    ProjectService,
)

project_app = typer.Typer(
    help="Create, list, describe, rename and delete projects.", no_args_is_help=True
)

_COLUMNS: Final = ("ID", "NAME", "DESCRIPTION")

_NONE: Final = "-"
"""What an absent description shows, so the column never collapses."""


@project_app.command("create")
def project_create(
    name: Annotated[str, typer.Argument(help="Unique in this workspace, ignoring case.")],
    description: Annotated[
        str | None, typer.Option("--description", help="Free text, for people.")
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Create a project and its empty dataset."""
    with opened_workspace(workspace) as service:
        created = ProjectService(service).create(name, description)
    if json_out:
        # A project created this instant has no batches, so its preview is settled.
        document(wire.project(created, None))
        return
    note(f"Created project {created.name!r}.")
    typer.echo(str(created.id))


@project_app.command("list")
def project_list(
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List this workspace's projects, oldest first."""
    with opened_workspace(workspace) as service:
        found = ProjectService(service)
        projects = found.list()
        previews = found.previews() if json_out else {}
        digests = found.digests() if json_out else {}
        root = service.root
    if json_out:
        document(
            wire.page(
                [
                    wire.project_list_item(p, previews.get(p.id), digests[p.id])
                    for p in projects
                    if p.id in digests
                ]
            )
        )
        return
    table(_COLUMNS, [(str(p.id), p.name, p.description or _NONE) for p in projects])
    if not projects:
        note(f"No projects in {root}.")


ProjectArgument = Annotated[str, typer.Argument(help="The project, by name or by id.")]


@project_app.command("show")
def project_show(
    project: ProjectArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Describe one project: its id, name, description and preview.

    Reads the same project `GET /projects/{id}` returns. The project's dataset
    is `project dataset`, and what it holds counted is `project stats`.
    """
    with opened_workspace(workspace) as service:
        projects = ProjectService(service)
        resolved = projects.resolve(project)
        preview = projects.preview(resolved.id)
    if json_out:
        document(wire.project(resolved, preview))
        return
    table(_COLUMNS, [(str(resolved.id), resolved.name, resolved.description or _NONE)])


@project_app.command("dataset")
def project_dataset(
    project: ProjectArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print the project's dataset identity: the one id `dataset` commands report.

    There is exactly one dataset per project, created with it and renamed with it.
    """
    with opened_workspace(workspace) as service:
        projects = ProjectService(service)
        found = projects.get_dataset(projects.resolve(project).id)
    if json_out:
        document(wire.dataset(found))
        return
    table(("ID", "NAME"), [(str(found.id), found.name)])


@project_app.command("stats")
def project_stats(
    project: ProjectArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Count what the project holds: everything ingested, overall and per class.

    Counts every asset whatever its batch and whether or not it was promoted, so
    it disagrees by design with `dataset stats`, which counts the curated trunk.
    """
    with opened_workspace(workspace) as service:
        projects = ProjectService(service)
        stats = projects.stats(projects.resolve(project).id)
    if json_out:
        document(wire.project_stats(stats))
        return
    shown = wire.project_stats(stats)
    table(
        ("METRIC", "VALUE"),
        [
            ("assets", str(shown["asset_count"])),
            ("annotated assets", str(shown["annotated_asset_count"])),
            ("annotations", str(shown["annotation_count"])),
            ("schema classes", str(shown["class_count"])),
            ("annotated %", f"{shown['annotated_pct']:.1f}"),
            ("last ingest", shown["last_ingest_at"] or _NONE),
        ],
    )
    if shown["classes"]:
        typer.echo("")
        table(
            ("CLASS", "ANNOTATIONS", "ASSETS"),
            [(c["label_class"], str(c["annotations"]), str(c["assets"])) for c in shown["classes"]],
        )


@project_app.command("progress")
def project_progress(
    project: ProjectArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Count the project's assets in each annotation state, across every batch."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        counts = JobService(service).project_progress(resolved.id)
    shown = wire.progress_counts(counts)
    if json_out:
        document(shown)
        return
    table(("STATE", "ASSETS"), [(state, str(count)) for state, count in shown.items()])


@project_app.command("update")
def project_update(
    project: Annotated[str, typer.Argument(help="The project, by name or by id.")],
    name: Annotated[
        str | None,
        typer.Option(
            "--name",
            help="A new name, unique in this workspace ignoring case. The dataset follows it.",
        ),
    ] = None,
    description: Annotated[
        str | None,
        typer.Option("--description", help="Free text, for people. An empty string clears it."),
    ] = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Rename a project, change its description, or both.

    The id never changes, so scripts holding it keep working.
    """
    if name is None and description is None:
        raise typer.BadParameter("Give --name, --description or both.")
    with opened_workspace(workspace) as service:
        projects = ProjectService(service)
        resolved = projects.resolve(project)
        updated = projects.update(resolved.id, name=name, description=description)
        preview = projects.preview(updated.id) if json_out else None
    if json_out:
        document(wire.project(updated, preview))
        return
    note(f"Updated project {updated.name!r}.")
    typer.echo(str(updated.id))


_CASCADE: Final = (
    "This removes its schema versions and drafts, sources, assets, annotations, batches, "
    "jobs, preprocessing recipes, video imports, tracks and frame occurrences, its "
    "dataset with the dataset's membership and change log, and every release, published "
    "ones included. Stored image bytes are shared by content hash across projects and "
    "are kept in the workspace's blob store. It cannot be undone."
)


@project_app.command("delete")
def project_delete(
    project: Annotated[str, typer.Argument(help="The project, by name or by id.")],
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask.")] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Delete a project and everything under it, releases included.

    States what goes, then asks unless --yes is given. Declining, or a session
    that cannot answer, refuses with CONFIRMATION_REQUIRED and deletes nothing.
    """
    with opened_workspace(workspace) as service:
        projects = ProjectService(service)
        resolved = projects.resolve(project)
        note(f"Deleting project {resolved.name!r}. {_CASCADE}")
        confirmed = yes or _confirmed(f"Delete project {resolved.name!r}?")
        preview = projects.preview(resolved.id) if json_out else None
        projects.delete(resolved.id, confirm=confirmed)
    if json_out:
        document({"deleted": wire.project(resolved, preview)})
        return
    note(f"Deleted project {resolved.name!r}.")
    typer.echo(str(resolved.id))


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


@project_app.command("pre-label")
def project_pre_label(
    project: Annotated[str, typer.Argument(help="The project, by name or by id.")],
    connection: ConnectionArgument,
    batch: Annotated[
        list[UUID] | None,
        typer.Option(
            "--batch",
            help="Only this batch, by id; repeat for several. Omit for every open batch.",
        ),
    ] = None,
    minimum_confidence: MinimumConfidenceOption = None,
    class_minimum_confidence: ClassMinimumConfidenceOption = None,
    label_policy: LabelPolicyOption = LabelPolicy.MULTI_LABEL,
    geometry: GeometryOption = None,
    task: TaskOption = None,
    prompt: PromptOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ask a model to label every untouched asset across a project's open batches.

    One batch after another, each the same run `batch pre-label` makes; blocks
    because a terminal has no dispatcher. The connection is checked first: an
    unknown connection, one not set up yet, a `--task` or `--prompt` it does
    not offer, or a `--geometry` it does not produce is refused before
    the selection is read. The selection is refused whole before the first
    forward pass: a batch outside the project, a named batch that is not open,
    a project with no open batch, or a pinned schema with no class a shape
    this run writes can be written as.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        launch = prepare_project_launch(
            service,
            resolved.id,
            PreLabelParameters(
                connection_id=InferenceConnectionService(service).resolve(connection).id,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_floors_of(class_minimum_confidence),
                geometries=geometry_selection(geometry),
                task=named_task(task),
                prompt=named_prompt(prompt),
                label_policy=label_policy,
            ),
            batch_ids=batch,
        )
        with Progress() as progress:
            report = run_launch(
                service,
                launch,
                on_batch=progress.interrupting(lambda one: note(f"Batch {one.name!r}:")),
                on_plan=progress.interrupting(
                    lambda _one, index, plan: announce_plan(plan) if index == 0 else None
                ),
                on_progress=lambda one, done, total: progress.update(one.name, done, total),
                on_join=progress.interrupting(announce_join),
                observer=pre_label_observer(Surface.CLI),
            )
    finish_pre_label(report, json_out=json_out, per_batch=True)
