# usage: from visionset.mcp import datasets
"""Dataset tools: what is in the trunk, and what was done to it.

Two tools. The dataset is 1:1 with its project and is reached through it here,
rather than by a ``dataset_id`` an agent would have to fetch and carry — which is
also why ``get_dataset`` and ``get_project_dataset`` fold into ``get_project``.

``list_dataset_changes`` is the log an agent reads to explain how the trunk came
to hold what it holds, paged because the log only grows.

Two parity candidates are **dropped**. ``list_dataset_assets`` walks the trunk,
and the annotation loop iterates *batches*. ``remove_dataset_asset`` is curation:
deciding what a dataset should contain is a person's judgement, not a step in
producing one, so editing the trunk's membership is not an agent workflow.
``promote_batch``, the write that fills the trunk, lives in ``batches`` because
``DatasetService.promote`` takes a *batch* id.
"""

from __future__ import annotations

from typing import Annotated, Final

from pydantic import Field

from visionset import wire
from visionset.kernel.services import (
    DatasetService,
    ProjectService,
)
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

CHANGES_PAGE: Final = 100
CHANGES_PAGE_MAX: Final = 1000


def dataset_stats(project: ProjectRef) -> shapes.DatasetStats:
    """Count what is in a project's dataset, class by class.

    The "is this dataset ready to train on" question. `classes` gives both totals
    per class and they answer different things: a thousand labels over a thousand
    images and the same thousand over ten are the same `annotations` and a very
    different dataset. A class the schema declares but nobody has used does not
    appear at all.

    Derived on every call from current membership, so it moves as batches are
    promoted. A release freezes its own counts at publication and those never
    move. `asset_count` minus `annotated_asset_count` is how many promoted assets
    carry no labels.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        stats = DatasetService(workspace).stats(dataset.id)
    return wire.dataset_stats(stats)


def list_dataset_changes(
    project: ProjectRef,
    limit: Annotated[
        int,
        Field(ge=1, le=CHANGES_PAGE_MAX, description="How many entries to return at most."),
    ] = CHANGES_PAGE,
    offset: Annotated[int, Field(ge=0, description="How many entries to skip.")] = 0,
) -> shapes.Page[shapes.DatasetChange]:
    """Read a project's dataset change log, oldest entry first. Writes nothing.

    Append-only: one entry per promotion that added assets (`subject_ids` is the
    batch, then the assets it contributed) and per removal that took one out (the
    asset). `actor` is the surface that made the change. `operation` is an open
    string, so show an unfamiliar one rather than failing on it. `total` is the
    whole log and does not change as you page; an offset past the end is an
    empty page, not an error.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        dataset = ProjectService(workspace).get_dataset(resolved.id)
        found = DatasetService(workspace).changes(dataset.id)
    return {
        "items": [wire.dataset_change(one) for one in found[offset : offset + limit]],
        "total": len(found),
    }
