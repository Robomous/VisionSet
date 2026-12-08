# usage: from visionset.mcp import projects
"""Project tools: create, list, read, rename and describe, delete.

``get_project`` folds three parity candidates into one call. ``get_project``,
``get_project_dataset`` and ``get_dataset`` are three round trips for facts an
agent invariably wants together — the dataset id is the handle every release tool
needs, and it is 1:1 with the project, so making an agent fetch it separately buys
nothing but a chance to lose it. The progress counts come along for the same
reason: "what is in this project and how far along is it" is one question.

A rename is ``update_project`` with ``name``, not a tool of its own. It changes
no id and destroys nothing, and renaming back undoes it, so it is not gated.

``delete_project`` **is** here, and it is the widest of the two tools in this
surface that destroy data (``delete_batch`` is the other). It carries ``confirm``,
and like its sibling it is registered only under ``--allow-destructive``.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import ConfigDict, Field, StrictBool, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.kernel.services import (
    JobService,
    ProjectService,
)
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes


@with_config(ConfigDict(extra="forbid"))
class ProjectCreated(TypedDict):
    project: shapes.Project
    dataset: shapes.Dataset


@with_config(ConfigDict(extra="forbid"))
class ProjectDetail(TypedDict):
    project: shapes.Project
    dataset: shapes.Dataset
    progress: shapes.ProgressCounts


@with_config(ConfigDict(extra="forbid"))
class ProjectDeleted(TypedDict):
    deleted: shapes.Project


def create_project(
    name: Annotated[
        str,
        Field(description="A name for the project, unique in this workspace case-insensitively."),
    ],
    description: Annotated[
        str | None, Field(description="Optional free text describing the project.")
    ] = None,
) -> ProjectCreated:
    """Create a project, together with the empty dataset that is its trunk.

    Use this first: every other tool is scoped to a project. Returns the project
    and its dataset id. Refuses with a message if the name is blank or already
    taken — names are compared case-insensitively, so "Road-Signs" collides with
    "road-signs". A new project has no annotation schema; call
    `create_schema_version` before ingesting anything you intend to label.
    """
    with opened_workspace() as workspace:
        projects = ProjectService(workspace)
        created = projects.create(name, description)
        dataset = projects.get_dataset(created.id)
    # A project created this instant has no batches, so its preview is settled.
    return {"project": wire.project(created, None), "dataset": wire.dataset(dataset)}


def list_projects() -> shapes.Page[shapes.ProjectListItem]:
    """List every project in this workspace, in creation order.

    Use this to discover what exists before naming one. Returns
    `{"items": [...], "total": n}`; an empty workspace is `total: 0` and not an
    error. Each item carries a `digest`: size, how far labeling has got, the
    newest release and the project's `stage`, a description and never a gate.
    """
    with opened_workspace() as workspace:
        found = ProjectService(workspace)
        projects = found.list()
        previews = found.previews()
        digests = found.digests()
    # A project deleted between the reads has no digest and is left out, as
    # `GET /projects` leaves it out.
    return wire.page(
        [
            wire.project_list_item(p, previews.get(p.id), digests[p.id])
            for p in projects
            if p.id in digests
        ]
    )


def get_project(project: ProjectRef) -> ProjectDetail:
    """Read a project, its dataset id, and how far its annotation work has got.

    The one call that answers "what is this and where does it stand". `progress`
    counts every asset in the project by state, across all its batches, so
    `unannotated` is what is left to do. `dataset.id` is the handle
    `dataset_stats`, `publish_release` and `list_releases` take.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        projects = ProjectService(workspace)
        dataset = projects.get_dataset(resolved.id)
        preview = projects.preview(resolved.id)
        counts = JobService(workspace).project_progress(resolved.id)
    return {
        "project": wire.project(resolved, preview),
        "dataset": wire.dataset(dataset),
        "progress": wire.progress_counts(counts),
    }


def update_project(
    project: ProjectRef,
    name: Annotated[
        str | None,
        Field(
            description=(
                "A new name, unique in this workspace case-insensitively. The dataset is "
                "renamed with it. Omit to keep the name."
            )
        ),
    ] = None,
    description: Annotated[
        str | None,
        Field(
            description=(
                "The new free-text description. An empty string clears it. Omit to keep it."
            )
        ),
    ] = None,
) -> shapes.Project:
    """Rename a project, change its description, or both. Returns the updated project.

    The id never changes, and nothing under the project moves. A rename is refused
    if the name is blank or another project holds it, compared case-insensitively;
    then nothing is changed, the description included. Renaming back undoes it.
    Passing neither field changes nothing. An unknown project is reported as missing.
    """
    with opened_workspace() as workspace:
        projects = ProjectService(workspace)
        resolved = projects.resolve(project)
        updated = projects.update(resolved.id, name=name, description=description)
        preview = projects.preview(updated.id)
    return wire.project(updated, preview)


def delete_project(
    project: ProjectRef,
    confirm: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to actually delete. False returns a refusal and changes nothing."
            )
        ),
    ] = False,
) -> ProjectDeleted:
    """Delete a project and everything under it. Destructive; requires `confirm=true`.

    Takes with it the schema versions, sources, assets, annotations, batches,
    jobs, the dataset and every release — irreversibly, and with no undo. The
    image bytes themselves survive in the workspace's blob store, because content
    is shared and addressed by hash, but nothing points at them any more.

    Called without `confirm=true` it changes nothing and tells you so; that
    refusal is the intended way to check what you are about to do. An unknown
    project is reported as missing whether or not `confirm` was passed.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        projects = ProjectService(workspace)
        # Resolved before the delete, which takes the batches with it: the echo
        # names what was destroyed, and a null read after the fact could not.
        preview = projects.preview(resolved.id)
        projects.delete(resolved.id, confirm=confirm)
    return {"deleted": wire.project(resolved, preview)}
