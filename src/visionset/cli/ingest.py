# usage: from visionset.cli.ingest import backfill_thumbnails, ingest
"""``visionset ingest`` — a directory in, a batch out. And the preview backfill.

**The one command in the CLI that is two service calls**, and it earns it:
``SourceService.register_images`` records the origin and ``IngestService.ingest``
reads it, and nobody typing a path wants to say that twice.

**A video is refused here, by name.** Nothing in this process decodes one: a
clip is imported in the browser, which reads it locally and uploads the frames,
so the honest answer to ``visionset ingest drive.mp4`` is a sentence pointing at
that screen. Falling back to "treat it as an image" would put a refusal from a
decoder where a refusal from the product belongs.

Registering twice is free: registration is idempotent on the directory, so
running this again on the same folder finds the same source. Ingesting again is
nearly free too —
content addressing means a re-run creates no assets it created before, and a
run with nothing new creates no batch either — which is also the remedy for the one
gap this command has: interrupting it leaves the job row at ``running``, and
there is no ``--resume``, because re-running does the right thing and needs no
new vocabulary.

**The run is synchronous, and nothing polls it.** The kernel writes progress to
the job row for a *second process* to read (that is what ``visionset server`` and
``GET /ingest-jobs/{id}`` are for); a CLI that queued the work would have no
worker to run it. So this blocks, says so on stderr first, and prints the batch
id when it is done.

**The batch id goes to stdout, alone** — it is what the next command in a script
needs, which is the whole one-datum rule::

    BATCH=$(visionset ingest ./incoming --project road-signs)

``--start`` keeps that rule and takes the batch through ``approve`` (one job)
and ``start`` in the same run, borrowing ``cli/batches.py``'s two halves so the
lines it prints are the ones those commands print. The ingest has committed
before approval is attempted; a project with no schema refuses there and leaves
the draft the ingest made, which the output names.

``backfill-thumbnails`` lives here rather than under a group because it has no
object group to join and it is the other half of what ingest writes: a preview is
a cache, so a missing one is a thing to fill in later rather than a failure to
report at the time.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Final

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, note, table
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import (
    approved_note,
    batch_document,
    second_step,
    start_after_approval,
)
from visionset.jobs import ingest as ingest_job
from visionset.jobs.inline import Surface, tracked_run
from visionset.kernel.domain import BatchState, IngestResult, ScanFrame
from visionset.kernel.services import (
    BatchService,
    IngestService,
    ProjectService,
    SourceService,
)

_FAILURE_COLUMNS: Final = ("FILE", "KIND", "REASON")

#: What ``ingest`` says when it is handed something other than a directory.
#:
#: The video case is the one people will hit, so the sentence names it and names
#: where to go; it stays true of a lone JPEG, which is the other way to get here.
#: Shared with ``visionset.mcp.sources`` in intent only — each surface spells its
#: own remedy, because "open the Ingest screen" and "there is no tool for this"
#: are answers to different readers.
VIDEO_IS_A_BROWSER_IMPORT: Final = (
    "ingest takes a directory of still images, or of point-cloud scans with "
    "--point-clouds. A video is imported in the browser: "
    "run `visionset server`, open the project's Ingest screen and choose the clip "
    "there — it is decoded on your machine and uploaded as frames. Nothing in this "
    "process decodes video."
)


def _report(result: IngestResult) -> None:
    """Say what the run did, on stderr, with the refused files named one per line.

    On stderr and never on stdout, which carries the batch id alone — a directory
    with one unreadable file still fills a batch, so
    ``BATCH=$(visionset ingest …)`` has to keep working through the report.
    """
    counts = f"Ingested {result.created} new and {result.deduplicated} already-known assets"
    if result.batch_id is None:
        note(f"{counts}. Nothing new, so no batch was created.")
    else:
        note(f"{counts} into batch {result.batch_id}.")
    if result.kept_other_label:
        note(
            f"{result.kept_other_label} already-known asset(s) keep the capture group they"
            f" arrived with rather than {result.group_label!r}."
        )
    if result.failures:
        note(f"{result.failed} file(s) could not be used:")
        for failure in result.failures:
            note(f"  {failure.name}  {failure.kind.value}  {failure.reason}")


def ingest(
    source: Annotated[
        Path,
        typer.Argument(
            exists=True,
            readable=True,
            help="A directory of still images, or of point-cloud scans with --point-clouds.",
        ),
    ],
    project: ProjectOption,
    point_clouds: Annotated[
        ScanFrame | None,
        typer.Option(
            "--point-clouds",
            help="Read the directory as PCD and PLY scans written in this frame: "
            "lidar_flu (x forward, y left, z up), camera_rdf (x right, y down, z forward) "
            "or lidar_rfu (x right, y forward, z up).",
        ),
    ] = None,
    batch_name: Annotated[
        str | None,
        typer.Option(
            "--batch-name",
            help="Name the batch this run fills. Defaults to the source's own name.",
        ),
    ] = None,
    group_label: Annotated[
        str | None,
        typer.Option(
            "--group-label",
            help="Declare this run one capture group (a clip, a scene, a session): every new "
            "asset carries it, and a split with --group-by group_label keeps them in one fold.",
        ),
    ] = None,
    start: Annotated[
        bool,
        typer.Option(
            "--start",
            help="Also approve the batch as one job and open it for annotation, as "
            "`batch approve --start` would. With --json, prints the started batch.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Register a directory of still images and ingest it, into one batch. Not video.

    Video import is a browser feature: this command refuses a video file.

    The directory is read top level only, sorted, with no filter on the suffix —
    anything that is not an image, cannot be opened, or is not a regular file
    (a subdirectory, a broken link) is reported per file and the run carries on.

    A video file is refused: importing one happens in the browser, which decodes
    it locally and uploads the frames.

    Files are addressed by content, so ingesting the same bytes twice gives one
    asset. That is what makes re-running this safe after an interruption. A run
    that finds nothing new creates no batch unless `--batch-name` asks for one,
    and prints no batch id.

    `--point-clouds FRAME` reads the directory as single PCD and PLY scans
    instead, each one a point-cloud asset, and declares the frame their
    coordinates and 3D labels are written in.

    `--group-label NAME` declares the run one capture group. Only assets this
    run creates take it: one the project already held keeps the group it arrived
    with, none included, and the report counts those. A label cannot be changed
    after ingest.

    `--start` follows with `batch approve` (one job) and `batch start`. The
    ingest is committed before approval is attempted, so a refused approval — a
    project with no schema — leaves a draft batch, and the output names it.
    """
    if not source.is_dir():
        raise typer.BadParameter(f"{source} is not a directory. {VIDEO_IS_A_BROWSER_IMPORT}")

    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        sources = SourceService(service)
        registered = (
            sources.register_images(resolved.id, source)
            if point_clouds is None
            else sources.register_point_clouds(resolved.id, source, frame=point_clouds)
        )
        note(f"Reading {registered.kind.value.replace('_', ' ')} {source}…")
        with tracked_run(Surface.CLI, ingest_job.JOB_TYPE) as run:
            result = IngestService(service).ingest(
                registered.id, batch_name=batch_name, group_label=group_label
            )
            run.ingested(result, service)
        batch_id = result.batch_id
        if start and batch_id is None:
            note("No batch to start.")
            start = False
        if start and batch_id is not None:
            if not json_out:
                _report(result)
            with second_step("approve", batch_id, BatchState.DRAFT.value):
                approved = BatchService(service).approve(batch_id, None)
            if not json_out:
                approved_note(service, approved)
            started = start_after_approval(service, approved)
            started_document = batch_document(service, started)

    if start:
        if json_out:
            document(started_document)
            return
        note(f"Batch {started.id} is now {started.state.value}.")
        typer.echo(str(started.id))
        return
    if json_out:
        document(
            {
                "source": wire.source(registered),
                "job_id": str(result.job_id),
                "batch_id": None if result.batch_id is None else str(result.batch_id),
                "created": result.created,
                "deduplicated": result.deduplicated,
                "group_label": result.group_label,
                "kept_other_label": result.kept_other_label,
                "failed": result.failed,
                "failures": [wire.ingest_failure(f) for f in result.failures],
            }
        )
        return
    _report(result)
    if result.batch_id is not None:
        typer.echo(str(result.batch_id))


def backfill_thumbnails(
    project: ProjectOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Render the missing previews of a project's assets.

    A preview is a cache, not an identity — its hash is in no release manifest
    and no verification recomputes it — so an asset whose bytes will not render
    keeps a null one and is reported here rather than having failed its ingest.
    Idempotent: assets that already have one are not re-rendered.

    `missing` and `unreadable` are different damage. The first is a content blob
    that is gone, which no preview pass can repair; the second is bytes that are
    there and will not decode.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        report = IngestService(service).backfill_thumbnails(resolved.id)
    if json_out:
        document(wire.thumbnail_backfill(report))
        return
    note(
        f"Examined {report.examined} asset(s) without a preview in {resolved.name!r}: "
        f"{len(report.filled)} filled, {len(report.missing)} with no content blob, "
        f"{len(report.unreadable)} unreadable."
    )
    if report.unreadable:
        table(
            _FAILURE_COLUMNS,
            [(f.name, f.kind.value, f.reason) for f in report.unreadable],
        )
