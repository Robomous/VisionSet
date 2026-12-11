# usage: from visionset.mcp import depth
"""Depth tools: read, attach, estimate and clear the one depth map an image asset carries.

``set_depth`` reads a file on this machine, as ``ingest`` reads a directory: the
samples are never passed inline. The stored samples are not served here; the
descriptor says what they measure.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

from pydantic import Field

from visionset import wire
from visionset.inference import estimate_depth as run_depth_estimate
from visionset.kernel.domain import DepthConvention
from visionset.kernel.ports import names_a_protocol
from visionset.kernel.services import DepthService, InferenceConnectionService, ProjectService
from visionset.mcp._errors import Refusal, refused
from visionset.mcp._resolve import ConnectionRef, ProjectRef, identifier
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

AssetIdRef = Annotated[str, Field(description="The image asset, by id.")]


def get_depth(project: ProjectRef, asset_id: AssetIdRef) -> shapes.AssetDepth | Refusal:
    """Read the descriptor of an image asset's depth map.

    Values are z-depth in metres. `valid_pixel_count` counts pixels holding a
    measurement; `min_depth_m` and `max_depth_m` are over those, null when none
    is valid. An asset with no depth map is refused with `DEPTH_NOT_FOUND`.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        aid = identifier(asset_id, what="asset_id")
        return wire.asset_depth(DepthService(workspace).get(resolved.id, aid))


def set_depth(
    project: ProjectRef,
    asset_id: AssetIdRef,
    path: Annotated[
        str,
        Field(
            description=(
                "A file on this machine: VSDEPTH1 bytes, a 32-bit float image (a float TIFF) "
                "in metres, or a 16-bit integer image (a PNG) of counts. `~` is expanded. "
                "Never a URL."
            )
        ),
    ],
    convention: Annotated[
        DepthConvention,
        Field(
            description=(
                "`z` (default): distance along the camera's forward axis. `ray`: distance "
                "along each pixel's ray, converted to z with the asset's calibration."
            )
        ),
    ] = DepthConvention.Z,
    scale: Annotated[
        float | None,
        Field(description="Metres per count. Required for an integer image, refused otherwise."),
    ] = None,
    invalid_value: Annotated[
        int | None,
        Field(description="The count meaning no measurement, often 0. Integer image only."),
    ] = None,
    source: Annotated[
        str | None, Field(description="The sensor or model the map came from.")
    ] = None,
) -> shapes.DepthAttachment | Refusal:
    """Attach the depth map of an image asset, replacing any it carried.

    Non-finite pixels are invalid. Zero or a negative distance is refused with
    `DEPTH_MAP_INVALID`, a map of another size than the asset with
    `DEPTH_RESOLUTION_MISMATCH`, a scan with `DEPTH_NOT_APPLICABLE`. A `ray` map
    without a calibration on the asset or its source is `CALIBRATION_MISSING`:
    `set_calibration` first. Every conversion made on the way in is listed in
    `losses`; empty means the stored map holds the supplied values.
    """
    if names_a_protocol(path):
        return refused(f"{path!r} is a URL or protocol, not a path to a file on this machine")
    file = Path(path).expanduser().resolve()
    if not file.exists():
        return refused(f"no such path: {file}")
    if not file.is_file():
        return refused(f"{file} is not a file on this machine")
    if not os.access(file, os.R_OK):
        return refused("permission denied: this process cannot read that file")
    try:
        data = file.read_bytes()
    except OSError as exc:
        return refused(f"{file} could not be read: {exc.strerror or exc.__class__.__name__}")
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        aid = identifier(asset_id, what="asset_id")
        return wire.depth_attachment(
            DepthService(workspace).attach(
                resolved.id,
                aid,
                data,
                source=source,
                convention=convention,
                scale=scale,
                invalid_value=invalid_value,
            )
        )


def estimate_depth(
    project: ProjectRef, asset_id: AssetIdRef, connection: ConnectionRef
) -> shapes.DepthAttachment | Refusal:
    """Attach the depth a model estimates for an image asset, replacing any it carried.

    The connection must be offered `depth`: a local connection to a curated
    checkpoint admitted as metric; anything else is refused with `UNSUPPORTED_TASK`.
    The result is the model's estimate, not a measurement: the map's `source` is
    `<model_id>@<revision>`. `losses` lists what was changed on the way in, such as
    the model's answer resampled to the asset's grid (`model_resampled`).
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        aid = identifier(asset_id, what="asset_id")
        connection_id = InferenceConnectionService(workspace).resolve(connection).id
        return wire.depth_attachment(
            run_depth_estimate(
                workspace, project_id=resolved.id, asset_id=aid, connection_id=connection_id
            )
        )


def clear_depth(project: ProjectRef, asset_id: AssetIdRef) -> shapes.DepthRemoval | Refusal:
    """Remove an image asset's depth map. None is not an error: `removed` is false.

    A published release keeps the copy it froze.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        aid = identifier(asset_id, what="asset_id")
        return wire.depth_removal(aid, DepthService(workspace).remove(resolved.id, aid))
