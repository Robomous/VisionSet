# usage: from visionset.cli.curation import curation_app
"""``visionset curation view`` — saved, revisioned curation views over analytics and quality reads.

Thin over ``CurationViewService``. A view's scope is named as ``analytics query`` names
one: ``--release TAG``, or the dataset's trunk. ``show`` never recomputes. A spec the
domain refuses exits 1 with ``CURATION_VIEW_SPEC_INVALID``, and a spec file that is not
the input shape exits 1 with ``VALIDATION_ERROR``, as REST answers 422.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError

from visionset.cli._errors import refused_input, validation_summary
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    CURATION_VIEW_DEFAULT_LIMIT,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationCoverage,
    CurationItemStatus,
    CurationViewDetail,
    CurationViewKind,
    CurationViewMode,
    CurationViewSpec,
    CurationViewState,
)
from visionset.kernel.errors import ConfirmationRequired
from visionset.kernel.services import (
    CurationViewService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.wire import curation as wire_curation
from visionset.wire.curation import CurationSpecInput

curation_app = typer.Typer(
    help="Curation: saved views over analytics and quality reads.", no_args_is_help=True
)
view_app = typer.Typer(
    help="Saved curation views: create, run, freeze, review and read them.",
    no_args_is_help=True,
)
curation_app.add_typer(view_app, name="view")

NameArgument = Annotated[str, typer.Argument(help="The view's name, unique within the project.")]
KindOption = Annotated[CurationViewKind, typer.Option("--kind", help="What the view computes.")]
ReleaseOption = Annotated[
    str | None,
    typer.Option("--release", help="A release tag; omit for the dataset's trunk as it stands."),
]
SpecOption = Annotated[
    Path | None,
    typer.Option(
        "--spec",
        exists=True,
        dir_okay=False,
        help="A JSON file with filters, sort, thresholds, weights, seed and parameters.",
    ),
]
FrozenOption = Annotated[
    bool, typer.Option("--frozen", help="Compute the result now and keep its ordered ids.")
]
RevisionOption = Annotated[
    int | None, typer.Option("--revision", help="A revision number; omit for the newest.")
]


def _spec(
    workspace: WorkspaceService,
    project: str,
    kind: CurationViewKind,
    release: str | None,
    spec: Path | None,
) -> CurationViewSpec:
    if release is not None:
        found = ReleaseService(workspace).resolve(project, release)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=found.id)
    else:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset.id)
    try:
        given = CurationSpecInput.model_validate(_document(spec))
        return given.to_spec(kind, scope, workspace_embedder(workspace).model)
    except ValidationError as exc:
        raise refused_input(validation_summary(exc)) from exc


def _document(path: Path | None) -> Any:
    if path is None:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{path} is not JSON: {exc}") from exc


def _mode(frozen: bool) -> CurationViewMode:
    return CurationViewMode.FROZEN if frozen else CurationViewMode.QUERY


def _print_state(found: CurationViewState) -> None:
    revision = found.revision
    typer.echo(
        f"{found.view.name}: revision {revision.number} ({revision.mode.value}, "
        f"{revision.spec.kind.value}), {revision.items} item(s)"
    )
    if revision.evidence is None:
        typer.echo("not computed: `curation view run` computes it")
    _print_coverage(revision.coverage)


def _print_coverage(coverage: CurationCoverage | None) -> None:
    if coverage is None:
        return
    line = f"coverage: {coverage.vectors} vector(s) compared, {coverage.unembedded} without one"
    if coverage.saturated:
        line += f", {coverage.saturated} at the candidate limit, so more pairs may exist"
    typer.echo(line)


@view_app.command("create")
def view_create(
    name: NameArgument,
    project: ProjectOption,
    kind: KindOption,
    release: ReleaseOption = None,
    spec: SpecOption = None,
    frozen: FrozenOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Save a view. The stored spec has every default written out.

    A query view is computed by `curation view run`; `--frozen` computes it now and
    keeps its ordered ids.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        built = _spec(service, project, kind, release, spec)
        made = CurationViewService(service).create(resolved.id, name, built, mode=_mode(frozen))
    if json_out:
        document(wire_curation.state(made))
        return
    _print_state(made)


@view_app.command("list")
def view_list(
    project: ProjectOption, json_out: JsonOption = False, workspace: WorkspaceOption = None
) -> None:
    """List the project's saved views, oldest first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = CurationViewService(service).list(resolved.id)
    if json_out:
        document(wire_curation.view_page(found))
        return
    table(
        ("NAME", "REVISIONS", "UPDATED"),
        [[one.name, str(one.revisions), one.updated_at.isoformat()] for one in found],
    )


@view_app.command("show")
def view_show(
    name: NameArgument,
    project: ProjectOption,
    revision: RevisionOption = None,
    status: Annotated[
        CurationItemStatus | None, typer.Option("--status", help="Only items in this status.")
    ] = None,
    limit: Annotated[int, typer.Option("--limit", help="How many items: 1 to 500.")] = (
        CURATION_VIEW_DEFAULT_LIMIT
    ),
    offset: Annotated[int, typer.Option("--offset", help="How many items to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Show a revision, its evidence against the workspace now, and its items. Read-only.

    Never recomputes: a stale or missing component is reported, not refreshed.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        try:
            found = CurationViewService(service).show(
                resolved.id, name, revision=revision, status=status, limit=limit, offset=offset
            )
        except ValidationError as exc:
            raise refused_input(validation_summary(exc)) from exc
    if json_out:
        document(wire_curation.detail(found))
        return
    _print_detail(found)


def _print_detail(found: CurationViewDetail) -> None:
    revision = found.revision
    typer.echo(
        f"{found.view.name}: revision {revision.number} of {found.view.revisions} "
        f"({revision.mode.value}, {revision.spec.kind.value}): {found.freshness.value}"
    )
    for check in found.evidence:
        typer.echo(f"{check.component}: {check.status.value}")
    _print_coverage(revision.coverage)
    counts = ", ".join(f"{count} {status.value}" for status, count in found.counts.items())
    typer.echo(f"items: {revision.items} ({counts})")
    table(
        ("POS", "KEY", "ASSET", "GROUP", "SCORE", "STATUS"),
        [
            [
                str(one.position),
                one.key,
                str(one.asset_id),
                one.group or "-",
                "-" if one.score is None else f"{one.score:g}",
                one.status.value,
            ]
            for one in found.items
        ],
    )


@view_app.command("revise")
def view_revise(
    name: NameArgument,
    project: ProjectOption,
    kind: KindOption,
    release: ReleaseOption = None,
    spec: SpecOption = None,
    frozen: FrozenOption = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Add a revision with a new spec. Earlier revisions are kept unchanged."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        built = _spec(service, project, kind, release, spec)
        revised = CurationViewService(service).revise(resolved.id, name, built, mode=_mode(frozen))
    if json_out:
        document(wire_curation.state(revised))
        return
    _print_state(revised)


@view_app.command("run")
def view_run(
    name: NameArgument,
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Compute the newest spec again and store the result as a new revision."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = CurationViewService(service).run(resolved.id, name)
    if json_out:
        document(wire_curation.state(found))
        return
    _print_state(found)


@view_app.command("freeze")
def view_freeze(
    name: NameArgument,
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Compute the newest spec and keep its ordered result as a frozen revision."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = CurationViewService(service).freeze(resolved.id, name)
    if json_out:
        document(wire_curation.state(found))
        return
    _print_state(found)


@view_app.command("status")
def view_status(
    name: NameArgument,
    key: Annotated[str, typer.Argument(help="The item's key, as `curation view show` lists it.")],
    status: Annotated[CurationItemStatus, typer.Argument(help="pending, reviewed or skipped.")],
    project: ProjectOption,
    revision: RevisionOption = None,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Record one item's review status. Bookkeeping on the view only: nothing else changes."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = CurationViewService(service).set_item_status(
            resolved.id, name, key, status, revision=revision
        )
    if json_out:
        document(wire_curation.item(found))
        return
    typer.echo(f"{found.key}: {found.status.value}")


@view_app.command("delete")
def view_delete(
    name: NameArgument,
    project: ProjectOption,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask.")] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Delete a view, its revisions and their review statuses; nothing a view names.

    Without `--yes` this asks first, and a non-interactive caller that cannot ask
    deletes nothing.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        views = CurationViewService(service)
        if not yes:
            stored = views.show(resolved.id, name, limit=1).view
            if json_out:
                raise ConfirmationRequired(
                    f"deleting curation view {stored.name!r} needs --yes; nothing was changed"
                )
            typer.confirm(
                f"Delete curation view {stored.name!r}? Its revisions and review statuses "
                "are destroyed; nothing it names changes.",
                abort=True,
            )
        removed = views.delete(resolved.id, name)
    if json_out:
        document({"deleted": wire_curation.view(removed)})
        return
    note(f"Deleted curation view {removed.name!r}.")
