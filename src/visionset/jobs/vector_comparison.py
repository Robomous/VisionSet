# usage: registered as job type "analytics.compare_vectors"
"""The vector-comparison handler: find which stored vectors of a scope are near-duplicates.

``VectorComparisonService.compare`` is the whole of it. A run stopped by a cancel or a crash keeps
nothing, and running it again starts over to the same answer. The payload carries the revision of
the vectors it was asked about, and a run whose vectors moved fails
``VECTOR_COMPARISON_SUPERSEDED`` rather than comparing others.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

from pydantic import JsonValue

from visionset.inference.vector_blocks import vector_block_comparer
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import (
    VECTOR_COMPARISON_JOB_TYPE,
    AnalyticsScopeRef,
    BackgroundJobState,
    EmbeddingModel,
    RunFence,
)
from visionset.kernel.ports import ProgressReporter
from visionset.kernel.services import VectorComparisonService, WorkspaceService
from visionset.kernel.services.vector_comparison_service import MODEL_KEY, REVISION_KEY, SCOPE_KEY
from visionset.wire import vector_comparison_run

JOB_TYPE = VECTOR_COMPARISON_JOB_TYPE

HANDLER = register(
    HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True, reports_stop=True)
)


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Compare the named scope's vectors and say what that came to. Progress counts pairs."""
    workspace = workspace_for(workspace_root)
    outcome = VectorComparisonService(workspace, comparer=vector_block_comparer()).compare(
        AnalyticsScopeRef.model_validate(payload[SCOPE_KEY]),
        EmbeddingModel.model_validate(payload[MODEL_KEY]),
        revision=str(payload[REVISION_KEY]),
        on_progress=lambda done, total: reporter.report(processed=done, total=total),
        should_stop=reporter.is_cancelled,
        still_held=lambda: _holds(workspace, reporter),
    )
    return cast("dict[str, JsonValue]", vector_comparison_run(outcome))


def _holds(workspace: WorkspaceService, reporter: ProgressReporter) -> bool:
    """Whether the row this run executes under is still its own."""
    fence = getattr(reporter, "fence", None)
    if not isinstance(fence, RunFence):
        return True
    row = workspace.job_queue.get(fence.job_id)
    return (
        row is not None and row.state is BackgroundJobState.RUNNING and row.worker == fence.worker
    )
