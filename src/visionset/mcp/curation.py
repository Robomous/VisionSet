# usage: from visionset.mcp import curation
"""Saved curation view tools: create, list, read, revise, run, freeze, review and delete.

Thin over ``CurationViewService``. A view's scope is named as an analytics query's is: a
release ``tag``, or the dataset's trunk when it is omitted. Reading a view never recomputes
it. ``set_curation_item_status`` is bookkeeping on the view and writes nothing else, so an
agent can work through a queue without touching a label. ``delete_curation_view`` is
offered only under ``--allow-destructive``, with ``confirm``, as every other delete is.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import Field, StrictBool

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    CURATION_VIEW_DEFAULT_LIMIT,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    CurationItemStatus,
    CurationViewKind,
    CurationViewMode,
    CurationViewSpec,
)
from visionset.kernel.errors import ConfirmationRequired
from visionset.kernel.services import (
    CurationViewService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.mcp._errors import from_arguments
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import curation as shapes
from visionset.wire.curation import CurationSpecInput

ViewName = Annotated[
    str,
    Field(
        description=(
            "The view's name: lowercase letters, digits, dots, hyphens and underscores, "
            "unique within the project."
        )
    ),
]
Kind = Annotated[
    CurationViewKind,
    Field(
        description="What the view computes: `analytics_selection`, `review_queue`, "
        "`subset_preview`, `near_duplicates` or `split_leakage`."
    ),
]
Tag = Annotated[
    str | None,
    Field(description="A release tag. Omit for the dataset's trunk as it stands."),
]
Spec = Annotated[
    CurationSpecInput | None,
    Field(description="Filters, sort, thresholds, weights, seed and parameters; omit for none."),
]
Mode = Annotated[
    CurationViewMode,
    Field(description="`frozen` computes the result now and keeps its ordered ids."),
]


def _spec(
    workspace: WorkspaceService,
    project: str,
    kind: CurationViewKind,
    tag: str | None,
    spec: CurationSpecInput | None,
) -> CurationViewSpec:
    if tag is not None:
        release = ReleaseService(workspace).resolve(project, tag)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
    else:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        scope = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=dataset.id)
    given = spec or CurationSpecInput()
    with from_arguments():
        return given.to_spec(kind, scope, workspace_embedder(workspace).model)


def create_curation_view(
    project: ProjectRef,
    name: ViewName,
    kind: Kind,
    tag: Tag = None,
    spec: Spec = None,
    mode: Mode = CurationViewMode.QUERY,
) -> shapes.CurationViewState:
    """Save a curation view: what to compute, over which scope, with which parameters.

    The spec is stored with every default written out, so reading it back restores the
    same query. A `query` view is computed by `run_curation_view`; a `frozen` one is
    computed now and keeps its ordered ids. A spec its kind refuses is
    `CURATION_VIEW_SPEC_INVALID`; a name in use is `CURATION_VIEW_NAME_TAKEN`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        built = _spec(workspace, project, kind, tag, spec)
        made = CurationViewService(workspace).create(resolved.id, name, built, mode=mode)
    return shapes.state(made)


def list_curation_views(project: ProjectRef) -> shapes.CurationViewPage:
    """List a project's saved curation views, oldest first, each with its revision count."""
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        return shapes.view_page(CurationViewService(workspace).list(resolved.id))


def get_curation_view(
    project: ProjectRef,
    name: ViewName,
    revision: Annotated[
        int | None, Field(description="A revision number; omit for newest.")
    ] = None,
    status: Annotated[
        CurationItemStatus | None, Field(description="Only items in this review status.")
    ] = None,
    limit: Annotated[int, Field(description="How many items to return: 1 to 500.")] = (
        CURATION_VIEW_DEFAULT_LIMIT
    ),
    offset: Annotated[int, Field(description="How many items to skip.")] = 0,
) -> shapes.CurationViewDetail:
    """Read a saved view: its spec, a page of its ordered items, and whether it is current.

    Never recomputes. `evidence` compares what the revision was computed from (the
    scope's evidence revision, the algorithm and, for a vector kind, the stored vectors)
    with the workspace now: `freshness` is `missing` for a revision never computed,
    `stale` when anything moved, `fresh` otherwise. `run_curation_view` refreshes it.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        with from_arguments():
            found = CurationViewService(workspace).show(
                resolved.id, name, revision=revision, status=status, limit=limit, offset=offset
            )
    return shapes.detail(found)


def revise_curation_view(
    project: ProjectRef,
    name: ViewName,
    kind: Kind,
    tag: Tag = None,
    spec: Spec = None,
    mode: Mode = CurationViewMode.QUERY,
) -> shapes.CurationViewState:
    """Add a revision with a new spec. Earlier revisions and their items are kept unchanged."""
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        built = _spec(workspace, project, kind, tag, spec)
        revised = CurationViewService(workspace).revise(resolved.id, name, built, mode=mode)
    return shapes.state(revised)


def run_curation_view(project: ProjectRef, name: ViewName) -> shapes.CurationViewState:
    """Compute a view's newest spec again and store the result as a new revision.

    Review statuses carry over to items with the same key. A view whose newest revision
    is frozen is `CURATION_VIEW_FROZEN`: use `freeze_curation_view` to refreeze it.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        return shapes.state(CurationViewService(workspace).run(resolved.id, name))


def freeze_curation_view(project: ProjectRef, name: ViewName) -> shapes.CurationViewState:
    """Compute a view's newest spec and keep its ordered result as a frozen revision."""
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        return shapes.state(CurationViewService(workspace).freeze(resolved.id, name))


def set_curation_item_status(
    project: ProjectRef,
    name: ViewName,
    key: Annotated[str, Field(description="The item's `key`, as `get_curation_view` lists it.")],
    status: Annotated[CurationItemStatus, Field(description="`pending`, `reviewed` or `skipped`.")],
    revision: Annotated[
        int | None, Field(description="A revision number; omit for newest.")
    ] = None,
) -> shapes.CurationItem:
    """Record one item's review status on the view.

    Bookkeeping only: no label, job, dataset or release changes. An unknown key is
    `CURATION_ITEM_NOT_FOUND`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        found = CurationViewService(workspace).set_item_status(
            resolved.id, name, key, status, revision=revision
        )
    return shapes.item(found)


def delete_curation_view(
    project: ProjectRef,
    name: ViewName,
    confirm: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to actually delete. False returns a refusal and changes nothing."
            )
        ),
    ] = False,
) -> shapes.CurationViewDeleted:
    """Delete a saved curation view. Destructive; requires `confirm=true`.

    Removes the view, its revisions and their review statuses, and nothing a view names.
    An unknown project or view is reported as missing whether or not `confirm` was passed.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        views = CurationViewService(workspace)
        if not confirm:
            stored = views.show(resolved.id, name, limit=1).view
            raise ConfirmationRequired(
                f"deleting curation view {stored.name!r} needs confirm=true; nothing was changed"
            )
        removed = views.delete(resolved.id, name)
    return {"deleted": shapes.view(removed)}
