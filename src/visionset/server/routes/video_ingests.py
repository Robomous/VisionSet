# usage: from visionset.server.routes import video_ingests
"""Video ingests: upload one clip, and this server decodes it with the system video decoder.

**Upload-only.** The clip arrives as a multipart part and is staged in a private
directory under the workspace (``uploads.stage_clip``); no field names a path on
this machine or a URL, so a token holder can make the server decode only bytes
they sent. The decoder adds its own limits — a regular file, no protocol but
``file``, a fixed list of containers — see the decision
``docs/content/architecture/decisions/a-server-decoder-is-an-optional-system-program.md``.

**A background job, not a long request.** Decoding is minutes of work for a long
clip, so this follows the export's launch-and-poll contract: 202 with the job to
poll, cancelled through ``POST /background-jobs/{id}/cancel``, which stops the
decode at the next frame and aborts the import. What a request can refuse it
refuses here, before a job exists: an unknown project, a missing decoder, a file
the decoder cannot read, a window holding no frame. The batch target and the
session limits are checked when the job opens the session, and a refusal there
fails the job with the same code.

**The staged clip never outlives its job.** Every refusal here removes it; the
job removes it however it ends; one whose job never ran its handler — cancelled
while queued, or failed by the orphan sweep — is removed by ``sweep_unused_clips``
at the next upload or server start. The frames are what is kept, as blobs.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

from fastapi import File, Form, Response, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import TypeAdapter, ValidationError

from visionset.jobs.video_ingest import HANDLER as video_ingest_handler
from visionset.jobs.video_ingest import JOB_TYPE as video_ingest_job_type
from visionset.jobs.video_ingest import discard, payload_for
from visionset.kernel.domain import (
    DEFAULT_EXTRACTION_FPS,
    BackgroundJob,
    BackgroundJobSpec,
    SampleRange,
    VideoSampling,
    video_sampling,
)
from visionset.kernel.services import ProjectService, VideoIngestService
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import WIRE_TEXT_MAX_LENGTH, BackgroundJobOut
from visionset.server.uploads import CappedUploadRoute, stage_clip, sweep_unused_clips
from visionset.video import default_decoder

project_router = protected_router(
    prefix="/projects/{project_id}/video-ingests",
    tags=["video imports"],
    route_class=CappedUploadRoute,
)


@project_router.post("", status_code=status.HTTP_202_ACCEPTED, responses=documented(404, 413))
def start_video_ingest(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    project_id: UUID,
    file: Annotated[UploadFile, File(description="The clip, as one multipart part.")],
    fps: Annotated[
        float | None,
        Form(
            gt=0,
            allow_inf_nan=False,
            description=f"Frames drawn per second of clip; {DEFAULT_EXTRACTION_FPS:g} when"
            " omitted and no counts are given.",
        ),
    ] = None,
    ranges: Annotated[
        str | None,
        Form(
            description="A JSON array of `{start_seconds, end_seconds, count}` objects, each"
            " a half-open stretch of the clip; an omitted bound is the clip's own. Without"
            " `count` they are cut on the `fps` grid; with `count` each is exactly that many"
            " evenly spaced samples and must not overlap another. Every range has a count, or"
            " none does. Excludes `start_seconds` and `end_seconds`.",
        ),
    ] = None,
    sample_count: Annotated[
        int | None,
        Form(
            ge=1,
            description="Exactly this many evenly spaced samples over the whole clip, instead"
            " of the `fps` grid. Excludes `fps`, `ranges` and the window.",
        ),
    ] = None,
    start_seconds: Annotated[
        float | None,
        Form(ge=0, allow_inf_nan=False, description="Ingest from this many seconds into the clip."),
    ] = None,
    end_seconds: Annotated[
        float | None,
        Form(gt=0, allow_inf_nan=False, description="Stop at this many seconds into the clip."),
    ] = None,
    scale: Annotated[
        int,
        Form(ge=1, le=100, description="Store frames at this percent of the clip's size."),
    ] = 100,
    batch_name: Annotated[
        str | None,
        Form(
            max_length=WIRE_TEXT_MAX_LENGTH,
            description="Name the batch the frames land in. Defaults to the clip's name.",
        ),
    ] = None,
    group_label: Annotated[
        str | None,
        Form(
            max_length=WIRE_TEXT_MAX_LENGTH,
            description="Declare the clip one capture group, written on every new frame.",
        ),
    ] = None,
) -> BackgroundJobOut:
    """Upload a clip and queue its decoding on this server; answer at once with the job to poll.

    Needs the system video decoder on the server (on `PATH`, or at
    `VISIONSET_FFMPEG` and `VISIONSET_FFPROBE`); without it this is 500
    `VIDEO_DECODER_UNAVAILABLE`, whose message names what to install. The browser
    import (`POST /projects/{project_id}/video-imports`) needs no decoder here.

    The frames are drawn on the browser's grid — `fps` per second, only between
    `start_seconds` and `end_seconds` or within `ranges` when given, at `scale`
    percent — or as exact counts instead: `sample_count` over the whole clip, or
    a `count` on every range. Either way they go through the same video-import
    session, so the source, provenance and batch are the ones a browser import
    makes, with the decoder build as `materializer`. The same build and options
    give the same frames.

    Poll `GET /background-jobs/{id}` — the `Location` header names it — until
    `state` is `succeeded`; `result` then holds `import_id`, `source_id`,
    `batch_id`, `frame_count`, `materializer` and `cancelled`. `processed` and
    `total` count frames. `POST /background-jobs/{id}/cancel` stops the decode
    at the next frame, aborts the import, and nothing reaches the project. A
    cancel that arrives after the last frame, while the import commits, can find
    the batch already made: the job then reads `cancelled` while `result` names
    the `batch_id` with `cancelled` false, and the batch is the one to discard.

    Refused before a job exists: an unknown project is 404 `PROJECT_NOT_FOUND`,
    a file that is not a clip the decoder reads is 422 `VIDEO_NOT_DECODABLE`; a
    window or ranges holding no frame or ending before they start, overlapping
    counted ranges, and counts combined with `fps`, uncounted ranges or a window
    are 422 `VALIDATION_ERROR`; and an upload over the size caps is 413
    `UPLOAD_TOO_LARGE`. A blank `batch_name`,
    a cut over the import limits, or a project holding too many open imports
    fails the job with the code a video import would answer. The uploaded clip
    is deleted however the request or the job ends.
    """
    ProjectService(workspace).get(project_id)
    _require_window(start_seconds, end_seconds)
    sampling = _sampling(fps, ranges, sample_count, start_seconds, end_seconds)
    sweep_unused_clips(workspace)
    clip = stage_clip(workspace.root, file)
    try:
        job = _launch(
            workspace,
            project_id,
            clip,
            sampling=sampling,
            scale=scale,
            batch_name=batch_name,
            group_label=group_label,
        )
    except BaseException:
        discard(clip)
        raise
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


def _launch(
    workspace: WorkspaceDep,
    project_id: UUID,
    clip: Path,
    *,
    sampling: VideoSampling,
    scale: int,
    batch_name: str | None,
    group_label: str | None,
) -> BackgroundJob:
    try:
        VideoIngestService(workspace, default_decoder()).check(
            clip,
            sampling=sampling,
            scale_percent=scale,
        )
    except ValidationError as exc:
        raise _invalid(str(exc.errors()[0]["msg"]).removeprefix("Value error, ")) from exc
    except ValueError as exc:
        raise _invalid(str(exc)) from exc
    return workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=video_ingest_job_type,
            payload=payload_for(
                project_id,
                clip.relative_to(workspace.root).as_posix(),
                display_name=clip.name,
                sampling=sampling,
                scale_percent=scale,
                batch_name=batch_name,
                group_label=group_label,
            ),
            idempotent=video_ingest_handler.idempotent,
        )
    )


def _require_window(start_seconds: float | None, end_seconds: float | None) -> None:
    if start_seconds is not None and end_seconds is not None and end_seconds <= start_seconds:
        raise RequestValidationError(
            [
                {
                    "type": "value_error",
                    "loc": ("body", "end_seconds"),
                    "msg": "end_seconds must be after start_seconds",
                    "input": end_seconds,
                }
            ]
        )


_SAMPLE_RANGES: Final = TypeAdapter(list[SampleRange])


def _sampling(
    fps: float | None,
    ranges: str | None,
    sample_count: int | None,
    start_seconds: float | None,
    end_seconds: float | None,
) -> VideoSampling:
    try:
        parsed = _SAMPLE_RANGES.validate_json(ranges) if ranges is not None else []
    except ValidationError as exc:
        error = exc.errors()[0]
        raise RequestValidationError(
            [
                {
                    "type": error["type"],
                    "loc": ("body", "ranges", *error["loc"]),
                    "msg": error["msg"],
                    "input": ranges,
                }
            ]
        ) from exc
    try:
        return video_sampling(
            parsed,
            extraction_fps=fps,
            sample_count=sample_count,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
        )
    except ValueError as exc:
        raise _invalid(str(exc)) from exc


def _invalid(message: str) -> RequestValidationError:
    """A kernel refusal of the cut, as a 422 that names no kernel field."""
    return RequestValidationError(
        [{"type": "value_error", "loc": ("body",), "msg": message, "input": None}]
    )
