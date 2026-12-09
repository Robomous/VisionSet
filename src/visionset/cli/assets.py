# usage: from visionset.cli.assets import asset_app
"""``visionset asset`` — what a project has ingested, and the bytes behind each asset.

Read-only. ``--json`` prints what the REST routes return for the same asset, page
and batches. ``list`` takes the REST listing's own ``--limit`` and ``--offset``
and ``--source``, and answers in the same order: newest ingest first, stable
inside one run.

**``content``, ``thumbnail`` and ``points`` write bytes, and only to a file you
name.** ``--output PATH`` is required: a binary stream into a terminal is never
what anyone meant. ``--output -`` writes to stdout for a pipe, and is refused when
stdout is a terminal or when ``--json`` would share it. A file is copied in chunks
from the blob store's handle and replaced atomically, so a failed copy leaves
nothing half-written. Native pixel coordinates are untouched: these are the
stored bytes, not a re-encode. ``points`` answers the REST route's VSPC buffer,
thinned to ``--max-points``.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path
from typing import Annotated, BinaryIO, Final
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, moment, note, table
from visionset.cli._shapes import (
    AssetContentWritten,
    AssetFileWritten,
    AssetPointsWritten,
    AssetThumbnailWritten,
)
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.batches import batch_document
from visionset.kernel import SourceNotFound
from visionset.kernel.domain import (
    DEFAULT_POINT_BUDGET,
    MAX_POINT_BUDGET,
    MEDIA_TYPES,
    MIN_POINT_BUDGET,
    OCTET_STREAM,
    Asset,
    media_type_of,
)
from visionset.kernel.ports import THUMBNAIL_FORMAT
from visionset.kernel.services import (
    BatchService,
    IngestService,
    ProjectService,
    ReleaseService,
    SourceService,
    WorkspaceService,
)

asset_app = typer.Typer(help="Inspect a project's assets.", no_args_is_help=True)

_COLUMNS: Final = ("ID", "MODALITY", "FORMAT", "SIZE", "SOURCE", "FRAME", "INGESTED")
_BATCH_COLUMNS: Final = ("ID", "NAME", "STATE", "ASSETS")
_RELEASE_COLUMNS: Final = ("ID", "TAG", "ASSETS", "CREATED")
_CHUNK: Final = 1024 * 1024
STDOUT: Final = "-"

ProjectArgument = Annotated[str, typer.Argument(help="The project, by name or by id.")]
AssetArgument = Annotated[UUID, typer.Argument(help="The asset, by id.")]
OutputOption = Annotated[
    str,
    typer.Option(
        "--output",
        "-o",
        help="Where to write the bytes: a file path, or `-` for stdout (refused on a terminal).",
    ),
]


def _row(asset: Asset) -> tuple[str, ...]:
    size = "" if asset.width is None else f"{asset.width}x{asset.height}"
    return (
        str(asset.id),
        asset.modality,
        "" if asset.format is None else asset.format.value,
        size,
        "" if asset.source_id is None else str(asset.source_id),
        "" if asset.frame_index is None else str(asset.frame_index),
        moment(asset.ingested_at),
    )


@asset_app.command("list")
def asset_list(
    project: ProjectArgument,
    source: Annotated[
        UUID | None, typer.Option("--source", help="Only the assets this source produced.")
    ] = None,
    limit: Annotated[
        int | None,
        typer.Option("--limit", min=1, help="How many assets to return; all if omitted."),
    ] = None,
    offset: Annotated[int, typer.Option("--offset", min=0, help="How many assets to skip.")] = 0,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List a project's assets, newest ingest first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        if source is not None:
            _own_source(service, resolved.id, source, resolved.name)
        found = IngestService(service).assets(resolved.id, source_id=source)
    end = None if limit is None else offset + limit
    shown = found[offset:end]
    if json_out:
        document({"items": [wire.asset(one) for one in shown], "total": len(found)})
        return
    table(_COLUMNS, [_row(one) for one in shown])
    if not shown:
        note(f"No assets to show; the project has {len(found)} matching.")


def _own_source(
    service: WorkspaceService, project_id: UUID, source_id: UUID, project_name: str
) -> None:
    if SourceService(service).get(source_id).project_id != project_id:
        raise SourceNotFound(f"no source {source_id} in project {project_name!r}")


@asset_app.command("show")
def asset_show(
    project: ProjectArgument,
    asset: AssetArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print one asset."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = IngestService(service).asset(resolved.id, asset)
    if json_out:
        document(wire.asset(found))
        return
    table(_COLUMNS, [_row(found)])


@asset_app.command("batches")
def asset_batches(
    project: ProjectArgument,
    asset: AssetArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the batches that carry an asset, oldest membership first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = IngestService(service).asset(resolved.id, asset)
        held = BatchService(service).holding(found.id)
        documents = [batch_document(service, one) for one in held]
    if json_out:
        document(wire.page(documents))
        return
    table(
        _BATCH_COLUMNS,
        [(d["id"], d["name"], d["state"], str(d["asset_count"])) for d in documents],
    )
    if not documents:
        note(f"Asset {asset} is in no batch.")


@asset_app.command("releases")
def asset_releases(
    project: ProjectArgument,
    asset: AssetArgument,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """List the releases that froze an asset, oldest first."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = IngestService(service).asset(resolved.id, asset)
        dataset = ProjectService(service).get_dataset(resolved.id)
        releases = ReleaseService(service)
        tags = releases.tags_naming(dataset.id, [found.id]).get(found.id, ())
        held = [one for one in releases.list(dataset.id) if one.tag in tags]
    if json_out:
        document(wire.page([wire.release(one) for one in held]))
        return
    table(
        _RELEASE_COLUMNS,
        [(str(one.id), one.tag, str(one.asset_count), moment(one.created_at)) for one in held],
    )
    if not held:
        note(f"Asset {asset} is in no release.")


def _stdout_is_terminal() -> bool:
    return sys.stdout.isatty()


def _destination(output: str, *, json_out: bool) -> Path | None:
    """The file to write, or ``None`` for stdout; a refusal when stdout is not safe."""
    if output != STDOUT:
        return Path(output)
    if json_out:
        raise typer.BadParameter(
            "--output - writes bytes to stdout, which --json needs for its document.",
            param_hint="--output",
        )
    if _stdout_is_terminal():
        raise typer.BadParameter(
            "refusing to write binary data to a terminal; name a file or pipe it.",
            param_hint="--output",
        )
    return None


def _write(source: BinaryIO, destination: Path | None) -> int:
    """Copy ``source`` in chunks; a file is replaced atomically. Returns the bytes written."""
    if destination is None:
        out = typer.get_binary_stream("stdout")
        written = _copy(source, out)
        out.flush()
        return written
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=destination.parent, prefix=f".{destination.name}.")
    try:
        with os.fdopen(handle, "wb") as out:
            written = _copy(source, out)
        os.replace(temporary, destination)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return written


def _copy(source: BinaryIO, out: BinaryIO) -> int:
    total = 0
    while chunk := source.read(_CHUNK):
        out.write(chunk)
        total += len(chunk)
    return total


def _report(receipt: AssetFileWritten | None, json_out: bool) -> None:
    if receipt is None:
        return
    if json_out:
        document(receipt)
        return
    note(f"Wrote {receipt['bytes']} bytes ({receipt['media_type']}) to {receipt['path']}.")
    typer.echo(receipt["path"])


@asset_app.command("content")
def asset_content(
    project: ProjectArgument,
    asset: AssetArgument,
    output: OutputOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write the asset's own bytes, exactly as ingested."""
    destination = _destination(output, json_out=json_out)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        ingest = IngestService(service)
        found = ingest.asset(resolved.id, asset)
        with ingest.open_content(found) as stream:
            written = _write(stream, destination)
    _report(
        None
        if destination is None
        else AssetContentWritten(
            path=str(destination),
            bytes=written,
            media_type=media_type_of(found.format),
            asset_id=str(found.id),
            content_hash=found.content_hash,
        ),
        json_out,
    )


@asset_app.command("thumbnail")
def asset_thumbnail(
    project: ProjectArgument,
    asset: AssetArgument,
    output: OutputOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write the asset's cached JPEG preview; one that was never rendered is refused."""
    destination = _destination(output, json_out=json_out)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        ingest = IngestService(service)
        found = ingest.asset(resolved.id, asset)
        with ingest.open_thumbnail(found) as stream:
            written = _write(stream, destination)
    _report(
        None
        if destination is None
        else AssetThumbnailWritten(
            path=str(destination),
            bytes=written,
            media_type=MEDIA_TYPES[THUMBNAIL_FORMAT],
            asset_id=str(found.id),
            thumbnail_hash=found.thumbnail_hash,
        ),
        json_out,
    )


@asset_app.command("points")
def asset_points(
    project: ProjectArgument,
    asset: AssetArgument,
    output: OutputOption,
    max_points: Annotated[
        int,
        typer.Option(
            "--max-points",
            min=MIN_POINT_BUDGET,
            max=MAX_POINT_BUDGET,
            help="The most points to keep; the scan is thinned by a whole stride to fit.",
        ),
    ] = DEFAULT_POINT_BUDGET,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write a point-cloud scan thinned to a budget, as the REST route's VSPC buffer."""
    destination = _destination(output, json_out=json_out)
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        buffer = IngestService(service).points(resolved.id, asset, max_points=max_points).encode()
    written = _write(io.BytesIO(buffer), destination)
    _report(
        None
        if destination is None
        else AssetPointsWritten(
            path=str(destination),
            bytes=written,
            media_type=OCTET_STREAM,
            asset_id=str(asset),
            max_points=max_points,
        ),
        json_out,
    )
