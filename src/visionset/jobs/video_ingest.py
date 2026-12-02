# usage: registered as job type "video.ingest"
"""The video-ingest handler: decode one uploaded clip into a video import, then delete it.

**The clip is the route's upload, and this handler owns its deletion.** The route
stages the part under ``uploads/.video-<hex>/`` and hands over its path relative
to the workspace; whatever happens here — a batch, a refusal, a cancellation —
the directory is removed before the handler returns. A job that never ran its
handler (cancelled while queued, or failed by the orphan sweep after a crash)
leaves the directory to ``uploads.sweep_clips``, which removes every one that no
queued or running job names, at startup and before each new upload.

**Cancellable at every frame.** ``reporter.is_cancelled`` is the ``should_stop``
the decoder port was shaped after: the decode stops at the next frame, the
session is aborted, and the dispatcher settles the job as ``cancelled``.

**Not idempotent in the queue's sense.** A worker lost mid-run leaves the clip
half decoded and the session open; re-running would decode a file the first
attempt may already have deleted. The orphan sweep fails the job instead, and
the session is swept as abandoned.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Final, cast
from uuid import UUID

from pydantic import JsonValue, TypeAdapter

from visionset import wire
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import (
    BackgroundJob,
    SampleRange,
    VideoImport,
    VideoSampling,
    video_sampling,
)
from visionset.kernel.errors import VideoNotDecodable
from visionset.kernel.ports import ProgressReporter
from visionset.kernel.services import VideoIngestService
from visionset.video import default_decoder

JOB_TYPE = "video.ingest"
STAGING_PREFIX: Final = ".video-"
"""The private directory an uploaded clip is staged in, under the workspace's ``uploads/``."""

_STAGED: Final = re.compile(r"uploads/\.video-[0-9a-f]{32}/(?!\.\.?$)[^/]+")

_SAMPLE_RANGES: Final = TypeAdapter(list[SampleRange])

HANDLER = register(HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=False))


def payload_for(
    project_id: UUID,
    clip: str,
    *,
    display_name: str,
    sampling: VideoSampling,
    scale_percent: int,
    batch_name: str | None,
    group_label: str | None,
) -> dict[str, JsonValue]:
    """The payload this handler reads; ``clip`` is the staged file relative to the workspace."""
    return {
        "project_id": str(project_id),
        "clip": clip,
        "display_name": display_name,
        "extraction_fps": sampling.extraction_fps,
        "ranges": [r.model_dump(mode="json") for r in sampling.ranges],
        "start_seconds": sampling.start_seconds,
        "end_seconds": sampling.end_seconds,
        "scale_percent": scale_percent,
        "batch_name": batch_name,
        "group_label": group_label,
    }


def staged_clip(workspace_root: Path, relative: str) -> Path:
    """The staged clip a payload names, refused unless it is one this route staged."""
    if not _STAGED.fullmatch(relative):
        raise VideoNotDecodable("not a clip staged by a video-ingest upload", name="upload")
    return workspace_root / relative


def staging_in_use(jobs: Iterable[BackgroundJob]) -> frozenset[str]:
    """The staging directory names that queued or running video-ingest jobs still need."""
    return frozenset(
        PurePosixPath(str(job.payload.get("clip", ""))).parent.name
        for job in jobs
        if job.type == JOB_TYPE
    )


def discard(clip: Path) -> None:
    """Remove the clip's private staging directory, and nothing else."""
    if clip.parent.name.startswith(STAGING_PREFIX):
        shutil.rmtree(clip.parent, ignore_errors=True)


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Decode the staged clip named in ``payload`` into one batch, then delete it."""
    clip = staged_clip(workspace_root, str(payload["clip"]))
    try:
        if reporter.is_cancelled():
            return {}
        workspace = workspace_for(workspace_root)

        def staged(session: VideoImport) -> None:
            reporter.report(
                processed=session.received_frame_count, total=session.expected_frame_count
            )

        result = VideoIngestService(workspace, default_decoder()).ingest(
            UUID(str(payload["project_id"])),
            clip,
            display_name=str(payload["display_name"]),
            sampling=video_sampling(
                _SAMPLE_RANGES.validate_python(payload.get("ranges", [])),
                extraction_fps=_number(payload["extraction_fps"]),
                start_seconds=_number(payload["start_seconds"]),
                end_seconds=_number(payload["end_seconds"]),
            ),
            scale_percent=int(str(payload["scale_percent"])),
            batch_name=_text(payload["batch_name"]),
            group_label=_text(payload["group_label"]),
            should_stop=reporter.is_cancelled,
            on_progress=staged,
        )
    finally:
        discard(clip)
    return cast("dict[str, JsonValue]", wire.video_ingest(result))


def _number(value: JsonValue) -> float | None:
    return None if value is None else float(str(value))


def _text(value: JsonValue) -> str | None:
    return None if value is None else str(value)
