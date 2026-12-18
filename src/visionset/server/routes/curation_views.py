# usage: from visionset.server.routes import curation_views
"""Saved curation views: a project's named, revisioned specs over its analytics and quality reads.

Addressed by name under the project, as recipes are. A read never recomputes; ``run`` and
``freeze`` compute and add a revision. Nothing here writes to a label, a job, a dataset or a
release. Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Path, Query, status

from visionset.inference import workspace_embedder
from visionset.kernel.domain import (
    CURATION_VIEW_DEFAULT_LIMIT,
    CURATION_VIEW_MAX_LIMIT,
    CurationItemStatus,
    CurationViewSpec,
)
from visionset.kernel.services import CurationViewService, WorkspaceService
from visionset.server.curation_models import (
    CurationItemOut,
    CurationItemStatusBody,
    CurationSpecBody,
    CurationViewCreate,
    CurationViewDetailOut,
    CurationViewOut,
    CurationViewPage,
    CurationViewRevise,
    CurationViewStateOut,
)
from visionset.server.dependencies import WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import OffsetQuery

router = protected_router(prefix="/projects/{project_id}/curation-views", tags=["curation"])

NamePath = Annotated[str, Path()]


@router.post("", status_code=status.HTTP_201_CREATED, responses=documented(404, 409))
def create_curation_view(
    workspace: WorkspaceDep, project_id: UUID, body: CurationViewCreate
) -> CurationViewStateOut:
    """Store a view under a name; `mode=frozen` computes and freezes its result now.

    The spec is stored with every default written out. Refusals and each kind's
    parameters: `docs/content/curation.md`.
    """
    views = CurationViewService(workspace)
    spec = _spec(workspace, body.spec)
    return CurationViewStateOut.of(views.create(project_id, body.name, spec, mode=body.mode))


@router.get("", responses=documented(404))
def list_curation_views(workspace: WorkspaceDep, project_id: UUID) -> CurationViewPage:
    """Every view of the project, oldest first."""
    found = CurationViewService(workspace).list(project_id)
    return CurationViewPage(items=[CurationViewOut.of(one) for one in found], total=len(found))


@router.get("/{name}", responses=documented(404))
def get_curation_view(
    workspace: WorkspaceDep,
    project_id: UUID,
    name: NamePath,
    revision: Annotated[int | None, Query(ge=1)] = None,
    item_status: Annotated[CurationItemStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=CURATION_VIEW_MAX_LIMIT)] = CURATION_VIEW_DEFAULT_LIMIT,
    offset: OffsetQuery = 0,
) -> CurationViewDetailOut:
    """A revision, its evidence against the workspace now, and a page of its items. Read-only.

    Never recomputes: missing or stale evidence is reported, not refreshed.
    """
    detail = CurationViewService(workspace).show(
        project_id, name, revision=revision, status=item_status, limit=limit, offset=offset
    )
    return CurationViewDetailOut.of(detail)


@router.put("/{name}", responses=documented(404, 409))
def revise_curation_view(
    workspace: WorkspaceDep, project_id: UUID, name: NamePath, body: CurationViewRevise
) -> CurationViewStateOut:
    """Add a revision with a new spec; earlier revisions are kept unchanged."""
    spec = _spec(workspace, body.spec)
    revised = CurationViewService(workspace).revise(project_id, name, spec, mode=body.mode)
    return CurationViewStateOut.of(revised)


@router.post("/{name}/run", responses=documented(404, 409))
def run_curation_view(
    workspace: WorkspaceDep, project_id: UUID, name: NamePath
) -> CurationViewStateOut:
    """Compute the newest spec again and store the result as a new revision.

    A view whose newest revision is frozen is refused: freeze it instead.
    """
    return CurationViewStateOut.of(CurationViewService(workspace).run(project_id, name))


@router.post("/{name}/freeze", responses=documented(404, 409))
def freeze_curation_view(
    workspace: WorkspaceDep, project_id: UUID, name: NamePath
) -> CurationViewStateOut:
    """Compute the newest spec and store its ordered result as a frozen revision."""
    return CurationViewStateOut.of(CurationViewService(workspace).freeze(project_id, name))


@router.post("/{name}/item-status", responses=documented(404))
def set_curation_item_status(
    workspace: WorkspaceDep, project_id: UUID, name: NamePath, body: CurationItemStatusBody
) -> CurationItemOut:
    """Record one item's review status. Bookkeeping on the view only: nothing else changes."""
    found = CurationViewService(workspace).set_item_status(
        project_id, name, body.key, body.status, revision=body.revision
    )
    return CurationItemOut.of(found)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT, responses=documented(404))
def delete_curation_view(workspace: WorkspaceDep, project_id: UUID, name: NamePath) -> None:
    """Remove the view, its revisions and their items, and nothing a view names."""
    CurationViewService(workspace).delete(project_id, name)


def _spec(workspace: WorkspaceService, body: CurationSpecBody) -> CurationViewSpec:
    return body.to_spec(workspace_embedder(workspace).model if body.needs_model() else None)
