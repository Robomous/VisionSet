# usage: from visionset.mcp import sources
"""Ingest tools: one directory or one clip in, one batch out. And what was registered before.

**Two parity candidates collapse into ``ingest``.** ``register_image_source``
and ``start_ingest`` are two tools describing one intention, and the split exists
in the kernel because a source outlives the run that reads it. An agent holding a
path does not care. A point-cloud directory is the same intention with a declared
frame, so it is ``ingest`` with ``frame`` rather than a tool of its own, and a
clip is the same intention with a rate, so it is ``ingest`` with ``fps``.

**A clip is decoded by the system video decoder, through ``VideoIngestService``**, into
the same video-import session the browser fills. The path argument is the whole
authorization: it must resolve, symlinks included, to a readable regular file,
and a URL or protocol spelling is refused before anything resolves it. A call the
client cancels stops the decode at the next frame and aborts the import; the
adapter's wall-clock bound covers a client that cannot cancel.

**A local path, never an upload.** ``server/uploads.py`` exists because HTTP has
bytes where the kernel has paths; an agent runs beside the workspace and has the
filesystem, so there is nothing to stage and that module must not grow a caller
here.

**The run is synchronous and there is nothing to poll**, which is why
``get_ingest_job``, ``list_ingest_jobs`` and ``resume_ingest`` are not tools. A
stdio server has no background worker: something has to do the decode, and
"resume" done by the agent would block for exactly as long as doing it in the
first place. The finished job comes back in the answer. If a call is cut off part
way, the remedy is to call ``ingest`` again — registration is idempotent on the
directory, content addressing means the re-run creates no asset it created
before, and a run that finds nothing new creates no batch. That is the same
argument that gave the CLI no ``--resume``. A run interrupted in a live process
settles its own row as ``failed`` on the way out; only a killed process leaves one
at ``running``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Any, Final
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import Field, ValidationError

from visionset import wire
from visionset.jobs import ingest as ingest_job
from visionset.jobs.inline import Surface, tracked_run
from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    DEFAULT_EXTRACTION_FPS,
    IngestEntryOutcome,
    SampleRange,
    ScanFrame,
    VideoImport,
    VideoSampling,
    require_one_batch_target,
    video_sampling,
)
from visionset.kernel.ports import names_a_protocol
from visionset.kernel.services import (
    IngestProfileService,
    IngestService,
    ProjectService,
    SourceService,
    VideoIngestService,
)
from visionset.mcp._errors import Refusal, from_arguments, refused
from visionset.mcp._progress import call_cancelled, reporting
from visionset.mcp._resolve import ProjectRef, identifier
from visionset.mcp._workspace import opened_workspace
from visionset.video import default_decoder
from visionset.wire import ingest_profile as wire_profile
from visionset.wire import shapes

#: What ``ingest`` answers when the path is neither a directory nor a clip.
NOT_A_DIRECTORY_OR_CLIP: Final = (
    "ingest takes a directory of still images (or of point-cloud scans when `frame` is "
    "given), or the path of one video file on this machine, which is decoded by the "
    "system video decoder. Re-encoding or extracting the clip yourself is not a substitute."
)


def ingest(
    project: ProjectRef,
    path: Annotated[
        str,
        Field(
            description=(
                "A path on this machine to a directory of still images, or of point-cloud "
                "scans when `frame` is given, or to one video file; `~` is expanded, and a "
                "relative path is read against the server's working directory. Never a URL."
            )
        ),
    ],
    batch_name: Annotated[
        str | None,
        Field(description="Name the batch this run fills. Defaults to the source's own name."),
    ] = None,
    batch_id: Annotated[
        str | None,
        Field(
            description=(
                "Put what this run gathers into this existing draft batch of the project "
                "instead of creating one - how a second source joins the first one's batch. "
                "Refused if the batch is not a draft or belongs to another project. Excludes "
                "`batch_name`."
            )
        ),
    ] = None,
    source_name: Annotated[
        str | None,
        Field(
            description=(
                "What to call the source, in place of the folder's or file's own name. "
                "Registering the same directory again with a new name renames it; omitted "
                "keeps the stored name."
            )
        ),
    ] = None,
    frame: Annotated[
        ScanFrame | None,
        Field(
            description=(
                "Read the directory as PCD and PLY point-cloud scans written in this frame: "
                "`lidar_flu` (x forward, y left, z up), `camera_rdf` (x right, y down, "
                "z forward) or `lidar_rfu` (x right, y forward, z up). Omit it for still "
                "images."
            )
        ),
    ] = None,
    group_label: Annotated[
        str | None,
        Field(
            description=(
                "Declare this run one capture group - a clip, a scene, a session; ingest "
                "each group in its own call. Every asset the run creates carries it, so a "
                'release split with `group_by: "group_label"` keeps them in one fold. An '
                "asset the project already held keeps the group it arrived with, none "
                "included, and `kept_other_label` counts those. It cannot be changed after "
                "ingest."
            )
        ),
    ] = None,
    fps: Annotated[
        float | None,
        Field(
            gt=0,
            description=(
                f"Video only: frames drawn per second of clip; {DEFAULT_EXTRACTION_FPS:g} when "
                "omitted and no counts are given."
            ),
        ),
    ] = None,
    ranges: Annotated[
        list[SampleRange] | None,
        Field(
            description=(
                "Video only: ingest only these half-open [start_seconds, end_seconds) "
                "stretches; an omitted bound is the clip's own. Without `count` they are cut on "
                "the `fps` grid and may overlap (merged, never sampled twice); with `count` each "
                "is exactly that many evenly spaced samples, must not overlap another, and "
                "excludes `fps`. Give every range a count, or none. Excludes `start_seconds` "
                "and `end_seconds`."
            )
        ),
    ] = None,
    sample_count: Annotated[
        int | None,
        Field(
            ge=1,
            strict=True,
            description=(
                "Video only: exactly this many evenly spaced samples over the whole clip, "
                "instead of the `fps` grid. Excludes `fps`, `ranges` and the window."
            ),
        ),
    ] = None,
    start_seconds: Annotated[
        float | None,
        Field(ge=0, description="Video only: ingest from this many seconds into the clip."),
    ] = None,
    end_seconds: Annotated[
        float | None,
        Field(gt=0, description="Video only: stop at this many seconds into the clip."),
    ] = None,
    scale: Annotated[
        int,
        Field(
            ge=1, le=100, description="Video only: store frames at this percent of the clip's size."
        ),
    ] = 100,
    ctx: Context[Any, Any] | None = None,
) -> shapes.IngestOutcome | shapes.VideoIngest | Refusal:
    """Ingest a directory of images or point-cloud scans, or one video file, into one batch.

    Blocks until done. Refused before any work if the path is a URL, is missing,
    is neither a directory nor a regular file, or cannot be read.

    **A video file** is decoded on this machine by the system video decoder;
    without it the refusal is `VIDEO_DECODER_UNAVAILABLE`, whose message names
    the program and version to install — tell the user, or suggest the browser
    import, which needs none. Do not extract
    frames yourself instead. `fps` frames a second, between `start_seconds` and
    `end_seconds` or within `ranges` when given, at `scale` percent; or exact
    counts instead of a rate — `sample_count` over the whole clip, or a `count`
    on every range. The answer has `frame_count`,
    `batch_id` and the decoder build (`materializer`): same build and options,
    same frames. Cancelling the call aborts the import; a `progressToken` follows
    the frames.

    **A directory** is read top level only, in filename order; anything unusable
    is reported in `failures`, by `kind`, and the run carries on. With `frame`,
    each file is one PCD or PLY scan. Assets are addressed by content: `created`
    counts new ones, `deduplicated` known ones, so re-running an interrupted call
    is safe. A run with nothing new creates no batch unless `batch_name` asks.

    `batch_id` is what `approve_batch` takes next. `ingest_job_id` names this run
    only: `get_ingest_profile` reads it back, and it is not an annotation job.
    """
    try:
        require_one_batch_target(batch_id, batch_name)
    except ValueError as exc:
        return refused(str(exc))
    if names_a_protocol(path):
        return refused(f"{path!r} is a URL or protocol, not a path. {NOT_A_DIRECTORY_OR_CLIP}")
    # Absolute before anything is said about it: a relative path means the server
    # process's working directory, which is not the agent's, and an error echoing
    # it unresolved would not say which directory was meant.
    source_path = Path(path).expanduser().resolve()
    target = None if batch_id is None else identifier(batch_id, what="batch_id")
    # Refusals the kernel raises *outside* the VisionSetError tree, which
    # `guarded` would only report as a generic INTERNAL_ERROR: `canonical_path`
    # resolves strictly (FileNotFoundError), `register_images` wants a directory
    # (NotADirectoryError), and listing an unreadable one is a PermissionError.
    if not source_path.exists():
        return refused(f"no such path: {source_path}")
    if source_path.is_file():
        if frame is not None:
            return refused("`frame` reads a directory of point-cloud scans, not one file")
        if not os.access(source_path, os.R_OK):
            return refused("permission denied: this process cannot read that file")
        try:
            sampling = video_sampling(
                ranges or (),
                extraction_fps=fps,
                sample_count=sample_count,
                start_seconds=start_seconds,
                end_seconds=end_seconds,
            )
        except ValueError as exc:
            return refused(str(exc))
        return _ingest_clip(
            project,
            source_path,
            sampling=sampling,
            scale=scale,
            batch_id=target,
            batch_name=batch_name,
            source_name=source_name,
            group_label=group_label,
            ctx=ctx,
        )
    if not source_path.is_dir():
        return refused(
            f"{source_path} is neither a directory nor a regular file. {NOT_A_DIRECTORY_OR_CLIP}"
        )
    if not os.access(source_path, os.R_OK | os.X_OK):
        return refused("permission denied: this process cannot read that directory")

    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        sources = SourceService(workspace)
        registered = (
            sources.register_images(resolved.id, source_path, display_name=source_name)
            if frame is None
            else sources.register_point_clouds(
                resolved.id, source_path, frame=frame, display_name=source_name
            )
        )
        with tracked_run(Surface.MCP, ingest_job.JOB_TYPE) as run:
            result = IngestService(workspace).ingest(
                registered.id, batch_id=target, batch_name=batch_name, group_label=group_label
            )
            run.ingested(result, workspace)
        job = IngestService(workspace).get(result.job_id)
    return wire.ingest_outcome(result, job, registered)


def _ingest_clip(
    project: ProjectRef,
    clip: Path,
    *,
    sampling: VideoSampling,
    scale: int,
    batch_id: UUID | None,
    batch_name: str | None,
    source_name: str | None,
    group_label: str | None,
    ctx: Context[Any, Any] | None,
) -> shapes.VideoIngest | Refusal:
    with opened_workspace() as workspace, reporting(ctx) as report:
        resolved = ProjectService(workspace).resolve(project)

        def staged(session: VideoImport) -> None:
            report(
                session.received_frame_count,
                session.expected_frame_count,
                f"decoded {session.received_frame_count} of {session.expected_frame_count} frames",
            )

        try:
            result = VideoIngestService(workspace, default_decoder()).ingest(
                resolved.id,
                clip,
                sampling=sampling,
                scale_percent=scale,
                display_name=source_name,
                batch_id=batch_id,
                batch_name=batch_name,
                group_label=group_label,
                should_stop=call_cancelled,
                on_progress=staged,
            )
        except ValidationError as exc:
            return refused(str(exc.errors()[0]["msg"]).removeprefix("Value error, "))
        except ValueError as exc:
            return refused(str(exc))
    return wire.video_ingest(result)


AttemptRef = Annotated[
    str,
    Field(description="`ingest_job_id` or `video_import_id` of an attempt, as `ingest` answers."),
]


def get_ingest_profile(attempt_id: AttemptRef) -> wire_profile.IngestAttemptProfile | Refusal:
    """What one ingest attempt was offered, read and added. Reads only.

    A null count was not recorded: never read it as zero. `list_ingest_inputs` names each one.
    """
    attempt = identifier(attempt_id, what="attempt_id")
    with opened_workspace() as workspace:
        found = IngestProfileService(workspace).attempt(attempt)
    return wire_profile.attempt_profile(found)


def list_ingest_inputs(
    attempt_id: AttemptRef,
    outcome: Annotated[
        IngestEntryOutcome | None, Field(description="Keep one kind of input.")
    ] = None,
    limit: Annotated[int, Field(description="How many to list, 1 to 200.")] = (
        ANALYTICS_DEFAULT_LIMIT
    ),
    offset: Annotated[int, Field(description="How many to skip.")] = 0,
) -> wire_profile.IngestInputPage | Refusal:
    """List what an attempt read, in order, then the entries it could not. Reads only.

    With `recorded` false the items read are unknown, and only unread entries are listed.
    """
    attempt = identifier(attempt_id, what="attempt_id")
    with opened_workspace() as workspace, from_arguments():
        found = IngestProfileService(workspace).inputs(
            attempt, outcome=outcome, limit=limit, offset=offset
        )
    return wire_profile.input_page(found)


def list_sources(project: ProjectRef) -> shapes.Page[shapes.Source]:
    """List the origins registered in a project — the folders and clips it was built from.

    Use it to see what has already been ingested before ingesting again. `name`
    is the path's last component only; the full path is not published, because it
    describes this machine's disk and not anything a caller can act on. A video
    source — one a browser import created — carries what its decoder read off the
    clip and the rate it was decomposed at, under `video`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        registered = SourceService(workspace).list(resolved.id)
    return wire.page([wire.source(s) for s in registered])


def backfill_thumbnails(project: ProjectRef) -> shapes.ThumbnailBackfill:
    """Render the previews that are missing for a project's assets.

    `get_asset_image` serves a cached preview and refuses rather than rendering
    one on demand; this is the tool that refusal names. Ingest caches a preview
    for everything it writes, so a missing one means an asset that predates the
    cache or whose bytes would not render.

    Idempotent — assets that already have one are not re-rendered. `missing` and
    `unreadable` are different damage: the first is a content blob that is gone,
    which no preview pass can repair, and the second is bytes that are present
    and will not decode. Neither is a failure of this call.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        report = IngestService(workspace).backfill_thumbnails(resolved.id)
    return wire.thumbnail_backfill(report)
