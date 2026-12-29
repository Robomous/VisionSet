# usage: registered as job type "analytics.refresh_answers"
"""The answer-refresh handler: compute and keep a dataset's default analytics answers.

``AnalyticsRefreshService.refresh`` is the whole of it. A run stopped by a cancel or a crash
keeps nothing, and running it again starts over. It reads the dataset as it is when it starts,
not as it was when queued, and fails ``ANALYTICS_REFRESH_SUPERSEDED`` if it changes meanwhile.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast
from uuid import UUID

from pydantic import JsonValue

from visionset.jobs.context import still_holds, workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import ANALYTICS_REFRESH_JOB_TYPE
from visionset.kernel.ports import ProgressReporter
from visionset.kernel.services import AnalyticsRefreshService
from visionset.kernel.services.analytics_refresh_service import DATASET_KEY
from visionset.wire import analytics_refresh_run

JOB_TYPE = ANALYTICS_REFRESH_JOB_TYPE

HANDLER = register(
    HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True, reports_stop=True)
)


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Refresh the named dataset's answers and say what that came to. Progress counts answers."""
    workspace = workspace_for(workspace_root)
    outcome = AnalyticsRefreshService(workspace).refresh(
        UUID(str(payload[DATASET_KEY])),
        on_progress=lambda done, total: reporter.report(processed=done, total=total),
        should_stop=reporter.is_cancelled,
        still_held=lambda: still_holds(workspace, reporter),
    )
    return cast("dict[str, JsonValue]", analytics_refresh_run(outcome))
