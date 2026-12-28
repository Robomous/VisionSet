# usage: registered as job type "analytics.measure_images"
"""The image-measurement handler: measure what a dataset has no kept measurement for.

``ImageMeasurementService.measure`` is what the CLI and the MCP tool run too. A run stopped by a
cancel or a crash leaves the measurements it kept, so running it again continues from there. The
payload carries the revision of the images it was asked about, and a run whose images or decoder
moved fails ``IMAGE_MEASUREMENT_SUPERSEDED`` rather than measuring something else.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast
from uuid import UUID

from pydantic import JsonValue

from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import (
    IMAGE_MEASUREMENT_JOB_TYPE,
    BackgroundJobState,
    ItemFailure,
    RunFence,
    UnmeasuredCounts,
)
from visionset.kernel.ports import ProgressReporter
from visionset.kernel.services import ImageMeasurementService, WorkspaceService
from visionset.kernel.services.image_measurement_service import DATASET_KEY, REVISION_KEY
from visionset.wire import image_measurement_run

JOB_TYPE = IMAGE_MEASUREMENT_JOB_TYPE

HANDLER = register(
    HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True, reports_stop=True)
)


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Measure the named dataset's images and say what that came to.

    Progress counts distinct image contents. Its failures are one line per reason, not per
    image, because a dataset may hold thousands that cannot be measured.
    """
    workspace = workspace_for(workspace_root)

    def progress(done: int, total: int, unmeasured: UnmeasuredCounts) -> None:
        reporter.report(
            processed=done,
            total=total,
            failures=[
                ItemFailure(name=name, reason=f"{count} image(s)")
                for name, count in unmeasured.model_dump().items()
                if count
            ],
        )

    outcome = ImageMeasurementService(workspace).measure(
        UUID(str(payload[DATASET_KEY])),
        revision=str(payload[REVISION_KEY]),
        on_progress=progress,
        should_stop=reporter.is_cancelled,
        still_held=lambda: _holds(workspace, reporter),
    )
    return cast("dict[str, JsonValue]", image_measurement_run(outcome))


def _holds(workspace: WorkspaceService, reporter: ProgressReporter) -> bool:
    """Whether the row this run executes under is still its own."""
    fence = getattr(reporter, "fence", None)
    if not isinstance(fence, RunFence):
        return True
    row = workspace.job_queue.get(fence.job_id)
    return (
        row is not None and row.state is BackgroundJobState.RUNNING and row.worker == fence.worker
    )
