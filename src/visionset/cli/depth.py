# usage: from visionset.cli.depth import depth_app
"""``visionset depth`` — the one depth map an image asset carries.

``set`` reads VSDEPTH1 bytes, a 32-bit float image in metres, or a 16-bit
integer image of counts, which needs ``--scale`` and ``--invalid-value``. A map
measured along the ray (``--convention ray``) is converted to z-depth with the
asset's calibration, and every conversion is printed. ``export`` writes the
stored VSDEPTH1 bytes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated
from uuid import UUID

import typer

from visionset import wire
from visionset.cli._output import JsonOption, document, note
from visionset.cli._resolve import ProjectOption
from visionset.cli._workspace import WorkspaceOption, opened_workspace
from visionset.cli.inference import ConnectionArgument
from visionset.inference import estimate_depth
from visionset.kernel.domain import AssetDepth, DepthConvention, DepthOrigin, encode_depth
from visionset.kernel.services import DepthService, InferenceConnectionService, ProjectService

depth_app = typer.Typer(
    help="Read, set, estimate, clear and export the depth map of an image asset.",
    no_args_is_help=True,
)

AssetOption = Annotated[UUID, typer.Option("--asset", help="The image asset, by id.")]


def _summary(depth: AssetDepth) -> str:
    measured = (
        "no valid pixel"
        if depth.min_depth_m is None
        else f"{depth.min_depth_m:g} to {depth.max_depth_m:g} m"
    )
    named = "" if depth.source is None else f", source {depth.source!r}"
    return (
        f"asset {depth.asset_id}: {depth.width}x{depth.height} {depth.origin.value} depth map, "
        f"{depth.valid_pixel_count} valid pixel(s), {measured}{named}"
    )


@depth_app.command("show")
def depth_show(
    project: ProjectOption,
    asset: AssetOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Print the asset's depth map descriptor: origin, size, valid pixels and range in metres."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        found = DepthService(service).get(resolved.id, asset)
    if json_out:
        document(wire.asset_depth(found))
        return
    typer.echo(_summary(found))


@depth_app.command("set")
def depth_set(
    file: Annotated[
        Path,
        typer.Argument(
            exists=True,
            dir_okay=False,
            help="VSDEPTH1 bytes, a 32-bit float image (metres) or a 16-bit integer image.",
        ),
    ],
    project: ProjectOption,
    asset: AssetOption,
    convention: Annotated[
        DepthConvention,
        typer.Option(help="`z`: along the camera's forward axis; `ray`: along each pixel's ray."),
    ] = DepthConvention.Z,
    scale: Annotated[
        float | None,
        typer.Option(help="Metres per count. Required for an integer image, refused otherwise."),
    ] = None,
    invalid_value: Annotated[
        int | None,
        typer.Option(help="The count meaning no measurement, often 0. Integer image only."),
    ] = None,
    source: Annotated[
        str | None, typer.Option("--source", help="The sensor or model it came from.")
    ] = None,
    measured: Annotated[
        bool,
        typer.Option("--measured", help="Declare the map a measurement; otherwise imported."),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Attach the asset's depth map, replacing any it carried.

    Non-finite pixels are invalid; zero or a negative distance is refused, and
    so is a map of another size than the asset. A `ray` map needs the asset's
    calibration, its own or its source's. The map is recorded `imported`, or
    `measured` with --measured; never `estimated`.
    """
    data = file.read_bytes()
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        attached = DepthService(service).attach(
            resolved.id,
            asset,
            data,
            source=source,
            convention=convention,
            scale=scale,
            invalid_value=invalid_value,
            origin=DepthOrigin.MEASURED if measured else DepthOrigin.IMPORTED,
        )
    if json_out:
        document(wire.depth_attachment(attached))
        return
    typer.echo(_summary(attached.depth))
    for loss in attached.losses:
        note(f"Converted ({loss.kind.value}): {loss.reason}.")


@depth_app.command("estimate")
def depth_estimate(
    connection: ConnectionArgument,
    project: ProjectOption,
    asset: AssetOption,
    replace_supplied: Annotated[
        bool,
        typer.Option(
            "--replace-supplied",
            help="Replace a measured or imported map with the estimate, discarding it.",
        ),
    ] = False,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Attach the depth a model estimates for the asset, recorded as estimated.

    The connection must be offered `depth`: a local connection to a curated
    checkpoint admitted as metric. The map's source is `<model_id>@<revision>`;
    it is the model's estimate, not a measurement. It replaces an estimate; a
    measured or imported map is kept and the estimate refused unless
    --replace-supplied is passed.
    """
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        connection_id = InferenceConnectionService(service).resolve(connection).id
        attached = estimate_depth(
            service,
            project_id=resolved.id,
            asset_id=asset,
            connection_id=connection_id,
            replace_supplied=replace_supplied,
        )
    if json_out:
        document(wire.depth_attachment(attached))
        return
    typer.echo(_summary(attached.depth))
    for loss in attached.losses:
        note(f"Converted ({loss.kind.value}): {loss.reason}.")


@depth_app.command("clear")
def depth_clear(
    project: ProjectOption,
    asset: AssetOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Remove the asset's depth map. None is not an error. A release keeps its own copy."""
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        removed = DepthService(service).remove(resolved.id, asset)
    if json_out:
        document(wire.depth_removal(asset, removed))
        return
    note("Cleared." if removed else "The asset carried no depth map.")


@depth_app.command("export")
def depth_export(
    output: Annotated[
        Path,
        typer.Argument(dir_okay=False, help="Where to write the VSDEPTH1 bytes; must not exist."),
    ],
    project: ProjectOption,
    asset: AssetOption,
    json_out: JsonOption = False,
    workspace: WorkspaceOption = None,
) -> None:
    """Write the asset's depth map as VSDEPTH1: magic, u32 width and height, f32 metres."""
    if output.exists():
        raise typer.BadParameter(f"{output} already exists; name a new file.")
    with opened_workspace(workspace) as service:
        resolved = ProjectService(service).resolve(project)
        depths = DepthService(service)
        found = depths.get(resolved.id, asset)
        data = encode_depth(depths.read(resolved.id, asset))
    with output.open("xb") as handle:
        handle.write(data)
    if json_out:
        document(wire.asset_depth(found))
        return
    note(f"Wrote {len(data)} bytes to {output}.")
