# usage: from visionset.mcp import sources
"""Ingest tools: one directory in, one batch out. And what was registered before.

**Two parity candidates collapse into ``ingest``.** ``register_image_source``
and ``start_ingest`` are two tools describing one intention, and the split exists
in the kernel because a source outlives the run that reads it. An agent holding a
path does not care. A point-cloud directory is the same intention with a declared
frame, so it is ``ingest`` with ``frame`` rather than a tool of its own.

**There is no video tool, and there is deliberately no way to ask for one.** A
clip is decoded by the client that holds it — a browser, locally — and arrives
here as frames that were already images. An agent that hands this tool an ``.mp4``
gets a sentence saying so, because the alternative is an agent inventing a
workaround: re-encoding the clip itself, or shelling out to a decoder beside the
workspace, both of which would put bytes nobody audited into a dataset.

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
argument that gave the CLI no ``--resume``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated, Final

from pydantic import ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.jobs import ingest as ingest_job
from visionset.jobs.inline import Surface, tracked_run
from visionset.kernel.domain import ScanFrame
from visionset.kernel.services import (
    IngestService,
    ProjectService,
    SourceService,
)
from visionset.mcp._errors import Refusal, refused
from visionset.mcp._resolve import ProjectRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

#: What ``ingest`` answers when it is handed anything but a directory.
#:
#: It closes the door rather than only shutting it: an agent told "not supported"
#: looks for another way in, so the sentence says where video import actually
#: lives and that no tool here reaches it. True of a lone JPEG too, which is the
#: other way to arrive at this branch.
VIDEO_IS_A_BROWSER_IMPORT: Final = (
    "ingest takes a directory of still images, or of point-cloud scans when `frame` "
    "is given. A video is imported in the browser, "
    "which decodes it on the user's own machine and uploads the frames: ask the user "
    "to open the project's Ingest screen in the VisionSet UI. No tool here decodes "
    "video, and re-encoding the clip yourself is not a substitute."
)


closed = with_config(ConfigDict(extra="forbid"))


@closed
class Ingested(TypedDict):
    source: shapes.Source
    ingest_job_id: str
    batch_id: str | None
    created: int
    deduplicated: int
    group_label: str | None
    kept_other_label: int
    failed: int
    failures: list[shapes.IngestFailure]


def ingest(
    project: ProjectRef,
    path: Annotated[
        str,
        Field(
            description=(
                "A path on this machine to a directory of still images, or of point-cloud "
                "scans when `frame` is given; `~` is expanded, and a relative path is read "
                "against the server's working directory."
            )
        ),
    ],
    batch_name: Annotated[
        str | None,
        Field(description="Name the batch this run fills. Defaults to the source's own name."),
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
) -> Ingested | Refusal:
    """Register a directory of images or point-cloud scans into one batch. Blocks until done.

    The directory is read top level only, in filename order, with no filter on
    the suffix — anything that is not usable, cannot be opened, or is not a
    regular file (a subdirectory, a broken link) is reported in `failures`, by
    `kind`, and the run carries on. With `frame`, each file is one PCD or PLY scan.

    **Video is not ingested here.** A clip is imported through the browser, which
    decodes it on the user's machine and uploads the frames; pointed at one, this
    refuses and says so. There is no other tool for it.

    Assets are addressed by content, so ingesting the same bytes twice yields one
    asset. `created` counts new assets and `deduplicated` counts ones already
    known — a repeat within the run included; both went into the batch. That is
    also why re-running this after an interrupted call is safe and nearly free.

    A run that finds nothing new creates no batch unless `batch_name` asks for
    one, and a run that read nothing never does: `batch_id` is then null. The
    `batch_id` it returns otherwise is what `approve_batch` takes next.

    `ingest_job_id` names *this run* and nothing else — there is no tool that
    reads it back, and it is not an annotation job. Annotation jobs do not exist
    yet at this point: `approve_batch` is what cuts them, and the ids it returns
    are the ones `get_job` and the rest of the loop take.

    Refuses before any work if the path does not exist, is not a directory,
    or cannot be read.
    """
    # Absolute before anything is said about it: a relative path means the server
    # process's working directory, which is not the agent's, and an error echoing
    # it unresolved would not say which directory was meant.
    source_path = Path(path).expanduser().resolve()
    # Refusals the kernel raises *outside* the VisionSetError tree, which
    # `guarded` would only report as a generic INTERNAL_ERROR: `canonical_path`
    # resolves strictly (FileNotFoundError), `register_images` wants a directory
    # (NotADirectoryError), and listing an unreadable one is a PermissionError.
    if not source_path.exists():
        return refused(f"no such path: {source_path}")
    if not source_path.is_dir():
        return refused(f"{source_path} is not a directory. {VIDEO_IS_A_BROWSER_IMPORT}")
    if not os.access(source_path, os.R_OK | os.X_OK):
        return refused("permission denied: this process cannot read that directory")

    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        sources = SourceService(workspace)
        registered = (
            sources.register_images(resolved.id, source_path)
            if frame is None
            else sources.register_point_clouds(resolved.id, source_path, frame=frame)
        )
        with tracked_run(Surface.MCP, ingest_job.JOB_TYPE) as run:
            result = IngestService(workspace).ingest(
                registered.id, batch_name=batch_name, group_label=group_label
            )
            run.ingested(result, workspace)
    return {
        "source": wire.source(registered),
        # Not `job_id`: an agent reading that key tries it on `get_job` and is
        # refused, because the two words name different things and only one of
        # them is reachable. Observed on a real agent run.
        "ingest_job_id": str(result.job_id),
        "batch_id": None if result.batch_id is None else str(result.batch_id),
        "created": result.created,
        "deduplicated": result.deduplicated,
        "group_label": result.group_label,
        "kept_other_label": result.kept_other_label,
        "failed": result.failed,
        "failures": [wire.ingest_failure(f) for f in result.failures],
    }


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
