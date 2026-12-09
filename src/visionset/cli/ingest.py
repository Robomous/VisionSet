# usage: from visionset.cli.ingest import backfill_thumbnails, ingest
"""``visionset ingest`` — a directory or a clip in, a batch out. And the preview backfill.

**The one command in the CLI that is two service calls**, and it earns it:
``SourceService.register_images`` records the origin and ``IngestService.ingest``
reads it, and nobody typing a path wants to say that twice.

**A regular file is a clip**, handed to ``VideoIngestService`` with the system
video decoder (``visionset.video``): the same video-import session the browser fills, so the
grid, the provenance and the cleanup are that session's. The path is the one the
person typed, which is the whole of this surface's authorization; a URL or
protocol spelling is refused before anything resolves it. Ctrl-C is a
cancellation, not a crash: the decode stops at the next frame and the session is
aborted, so nothing reaches the project.

Registering twice is free: registration is idempotent on the directory, so
running this again on the same folder finds the same source. Ingesting again is
nearly free too —
content addressing means a re-run creates no assets it created before, and a
run with nothing new creates no batch either — which is why there is no
``--resume``: re-running does the right thing and needs no new vocabulary.

**Ctrl-C on a folder settles the run.** The first interrupt unwinds the read, the
kernel records the job ``failed`` on its way out, and further interrupts are held
off until that write is done, so an interrupted ingest is never left at
``running`` where nothing could resume it (``POST /ingest-jobs/{id}/resume`` takes
the ``failed`` row; this command just runs again).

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

import re
import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

import typer
from pydantic import ValidationError

from visionset import wire
from visionset.cli._errors import validation_summary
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
from visionset.kernel.domain import (
    DEFAULT_EXTRACTION_FPS,
    BatchState,
    IngestResult,
    SampleRange,
    ScanFrame,
    VideoIngestResult,
    VideoSampling,
    overlap_notes,
    require_one_batch_target,
    video_sampling,
)
from visionset.kernel.ports import names_a_protocol
from visionset.kernel.services import (
    BatchService,
    IngestService,
    ProjectService,
    SourceService,
    VideoIngestService,
    WorkspaceService,
)
from visionset.video import default_decoder

_FAILURE_COLUMNS: Final = ("FILE", "KIND", "REASON")

NOT_A_DIRECTORY_OR_CLIP: Final = (
    "ingest takes a directory of still images (or of point-cloud scans with --point-clouds),"
    " or one video file, decoded by the system video decoder (see VIDEO_DECODER_UNAVAILABLE"
    " for what to install)."
)

#: Exit status of a cancelled clip ingest: a failure, in the CLI's three-code contract.
EXIT_CANCELLED: Final = 1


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
            help="A directory of still images, or of point-cloud scans with --point-clouds;"
            " or one video file, decoded by the system video decoder.",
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
    batch_id: Annotated[
        UUID | None,
        typer.Option(
            "--batch-id",
            help="Add what this run gathers to this existing draft batch of the project instead"
            " of creating one. Excludes --batch-name.",
        ),
    ] = None,
    source_name: Annotated[
        str | None,
        typer.Option(
            "--source-name",
            help="What to call the source, in place of the folder's or file's own name.",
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
    fps: Annotated[
        float | None,
        typer.Option(
            "--fps",
            help=f"Video only: frames drawn per second of clip [default: {DEFAULT_EXTRACTION_FPS:g}"
            " unless counts are given].",
        ),
    ] = None,
    sample_ranges: Annotated[
        list[str] | None,
        typer.Option(
            "--range",
            metavar="START:END[@COUNT]",
            help="Video only, repeatable: ingest only [START, END) seconds of the clip; an empty"
            " START or END is the clip's own. With @COUNT, exactly COUNT evenly spaced samples"
            " instead of the --fps grid; give every range a count, or none.",
        ),
    ] = None,
    count: Annotated[
        int | None,
        typer.Option(
            "--count",
            min=1,
            help="Video only: exactly this many evenly spaced samples over the whole clip,"
            " instead of the --fps grid.",
        ),
    ] = None,
    start_seconds: Annotated[
        float | None,
        typer.Option(
            "--start-seconds",
            min=0,
            help="Video only: ingest from this many seconds into the clip.",
        ),
    ] = None,
    end_seconds: Annotated[
        float | None,
        typer.Option("--end-seconds", help="Video only: stop at this many seconds into the clip."),
    ] = None,
    scale: Annotated[
        int,
        typer.Option(
            "--scale",
            min=1,
            max=100,
            help="Video only: store frames at this percent of the clip's size (1-100).",
        ),
    ] = 100,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Ingest a directory of still images, or one video file, into one batch.

    A video file is decoded on this machine by the system video decoder, found on
    PATH or at VISIONSET_FFMPEG and VISIONSET_FFPROBE; without one the refusal says
    what to install, and the browser import needs none. `--fps` frames
    per second, optionally only between `--start-seconds` and `--end-seconds` or
    within repeated `--range START:END` stretches, at `--scale` percent. Exact
    counts replace the rate: `--count N` over the whole clip, or
    `--range START:END@N` on every range. Its frames go through the same video-import session as a
    browser import and land as one batch; the decoder build is recorded as the
    source's provenance. Ctrl-C cancels: the import is aborted and nothing is
    added. A second Ctrl-C interrupts at once, and the import is still aborted.

    The directory is read top level only, sorted, with no filter on the suffix —
    anything that is not an image, cannot be opened, or is not a regular file
    (a subdirectory, a broken link) is reported per file and the run carries on.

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

    `--batch-id ID` adds the run to that existing draft batch of the project instead
    of creating one; it excludes `--batch-name`. `--source-name NAME` calls the
    source that instead of its folder or file name.

    `--start` follows with `batch approve` (one job) and `batch start`. The
    ingest is committed before approval is attempted, so a refused approval — a
    project with no schema — leaves a draft batch, and the output names it.
    """
    try:
        require_one_batch_target(batch_id, batch_name)
    except ValueError as exc:
        raise typer.BadParameter(f"--batch-id and --batch-name are alternatives: {exc}") from exc
    if names_a_protocol(str(source)):
        raise typer.BadParameter(
            f"{source} is a URL or protocol, not a file. {NOT_A_DIRECTORY_OR_CLIP}"
        )
    if source.is_file():
        if point_clouds is not None:
            raise typer.BadParameter("--point-clouds reads a directory of scans, not one file.")
        try:
            sampling = video_sampling(
                [_sample_range(text) for text in sample_ranges or ()],
                extraction_fps=fps,
                sample_count=count,
                start_seconds=start_seconds,
                end_seconds=end_seconds,
            )
        except ValueError as exc:
            raise typer.BadParameter(str(exc)) from exc
        _ingest_clip(
            source.resolve(),
            project,
            sampling=sampling,
            scale=scale,
            batch_id=batch_id,
            batch_name=batch_name,
            source_name=source_name,
            group_label=group_label,
            start=start,
            json_out=json_out,
            workspace=workspace,
        )
        return
    if not source.is_dir():
        raise typer.BadParameter(
            f"{source} is neither a directory nor a regular file. {NOT_A_DIRECTORY_OR_CLIP}"
        )

    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        sources = SourceService(service)
        registered = (
            sources.register_images(resolved.id, source, display_name=source_name)
            if point_clouds is None
            else sources.register_point_clouds(
                resolved.id, source, frame=point_clouds, display_name=source_name
            )
        )
        note(f"Reading {registered.kind.value.replace('_', ' ')} {source}…")
        with _interrupt_settles(), tracked_run(Surface.CLI, ingest_job.JOB_TYPE) as run:
            result = IngestService(service).ingest(
                registered.id, batch_id=batch_id, batch_name=batch_name, group_label=group_label
            )
            run.ingested(result, service)
        job = IngestService(service).get(result.job_id)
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
        document(wire.ingest_outcome(result, job, registered))
        return
    _report(result)
    if result.batch_id is not None:
        typer.echo(str(result.batch_id))


@contextmanager
def _interrupt_settles() -> Iterator[None]:
    """Let the first Ctrl-C unwind a folder ingest and hold off the rest until it has.

    The kernel records the run ``failed`` as the interrupt passes through it. A
    second Ctrl-C landing in that write would leave the row at ``running``, which
    nothing resumes, so once the first has been raised the handler only says it is
    waiting. The previous handler is back when the block is left.
    """
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    previous = signal.getsignal(signal.SIGINT)

    def waiting(signum: int, frame: object) -> None:
        note("Recording the interrupted ingest; one moment.")

    def interrupt(signum: int, frame: object) -> None:
        signal.signal(signal.SIGINT, waiting)
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, interrupt)
    try:
        yield
    except KeyboardInterrupt:
        note("Interrupted: the ingest job was recorded as failed; run the command again to finish.")
        raise typer.Exit(code=EXIT_CANCELLED) from None
    finally:
        signal.signal(signal.SIGINT, previous)


@contextmanager
def _interrupt_cancels() -> Iterator[Callable[[], bool]]:
    """``should_stop`` that turns the first Ctrl-C into a cancellation.

    The second Ctrl-C gets the handler that was there before, so a decode that
    will not stop can still be interrupted; the use case aborts the session on
    that path too.
    """
    asked = threading.Event()
    if threading.current_thread() is not threading.main_thread():
        yield asked.is_set
        return
    previous = signal.getsignal(signal.SIGINT)

    def cancel(signum: int, frame: object) -> None:
        asked.set()
        note("Cancelling; the import will be aborted. Press Ctrl-C again to interrupt now.")
        signal.signal(signal.SIGINT, previous)

    signal.signal(signal.SIGINT, cancel)
    try:
        yield asked.is_set
    finally:
        signal.signal(signal.SIGINT, previous)


_RANGE: Final = re.compile(r"(?P<start>[^:@]*):(?P<end>[^:@]*)(?:@(?P<count>[^:@]*))?")


def _sample_range(text: str) -> SampleRange:
    """One ``--range START:END[@COUNT]``, seconds as decimals and the count a whole number."""
    match = _RANGE.fullmatch(text.strip())
    if match is None:
        raise typer.BadParameter(
            f"{text!r} is not START:END or START:END@COUNT, in seconds", param_hint="--range"
        )
    start, end, count = (part.strip() if part else part for part in match.groups())
    try:
        bounds = [None if not value else float(value) for value in (start, end)]
    except ValueError as exc:
        raise typer.BadParameter(
            f"the bounds in {text!r} must be numbers of seconds", param_hint="--range"
        ) from exc
    if count is not None and not count.isdecimal():
        raise typer.BadParameter(
            f"the count in {text!r} must be a whole number of samples", param_hint="--range"
        )
    try:
        return SampleRange(
            start_seconds=bounds[0] or 0.0,
            end_seconds=bounds[1],
            count=None if count is None else int(count),
        )
    except ValidationError as exc:
        raise typer.BadParameter(validation_summary(exc), param_hint="--range") from exc


def _ingest_clip(
    clip: Path,
    project: str,
    *,
    sampling: VideoSampling,
    scale: int,
    batch_id: UUID | None,
    batch_name: str | None,
    source_name: str | None,
    group_label: str | None,
    start: bool,
    json_out: bool,
    workspace: Path | None,
) -> None:
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        cut = (
            f"into {sum(r.count or 0 for r in sampling.ranges)} sample(s)"
            if sampling.counted
            else f"at {sampling.extraction_fps or DEFAULT_EXTRACTION_FPS:g} fps"
        )
        note(f"Decoding {clip.name} {cut} with the system video decoder…")
        with _interrupt_cancels() as should_stop:
            try:
                result = VideoIngestService(service, default_decoder()).ingest(
                    resolved.id,
                    clip,
                    sampling=sampling,
                    scale_percent=scale,
                    display_name=source_name,
                    batch_id=batch_id,
                    batch_name=batch_name,
                    group_label=group_label,
                    should_stop=should_stop,
                )
            except ValidationError as exc:
                raise typer.BadParameter(validation_summary(exc)) from exc
            except ValueError as exc:
                raise typer.BadParameter(str(exc)) from exc
        if result.cancelled:
            if json_out:
                document(wire.video_ingest(result))
            note(f"Cancelled: import {result.import_id} was aborted and nothing was added.")
            raise typer.Exit(code=EXIT_CANCELLED)
        if start and result.batch_id is not None:
            _report_clip(result, json_out=json_out)
            _start_batch(service, result, json_out=json_out)
            return
    if json_out:
        document(wire.video_ingest(result))
        return
    _report_clip(result, json_out=False)
    typer.echo(str(result.batch_id))


def _report_clip(result: VideoIngestResult, *, json_out: bool) -> None:
    if not json_out:
        note(
            f"Ingested {result.frame_count} frame(s) into batch {result.batch_id},"
            f" decoded by {result.materializer}."
        )
        for line in overlap_notes(result.overlap):
            note(line)


def _start_batch(service: WorkspaceService, result: VideoIngestResult, *, json_out: bool) -> None:
    assert result.batch_id is not None
    with second_step("approve", result.batch_id, BatchState.DRAFT.value):
        approved = BatchService(service).approve(result.batch_id, None)
    if not json_out:
        approved_note(service, approved)
    started = start_after_approval(service, approved)
    if json_out:
        document(batch_document(service, started))
        return
    note(f"Batch {started.id} is now {started.state.value}.")
    typer.echo(str(started.id))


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
