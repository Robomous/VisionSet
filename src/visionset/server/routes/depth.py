# usage: from visionset.server.routes import depth
"""An image asset's depth map: z-depth in metres on its own pixel grid.

A sibling of ``assets.py`` rather than part of it, because the attach route takes
a multipart upload and needs ``CappedUploadRoute``. The part is read whole: a
depth map is decoded and validated in memory before anything is stored.
"""

from __future__ import annotations

from typing import Annotated, Any, Final
from uuid import UUID

from fastapi import File, Form, Request, Response, UploadFile, status

from visionset.inference import estimate_depth
from visionset.kernel.domain import (
    OCTET_STREAM,
    DepthConvention,
    DepthOrigin,
    encode_depth,
    sha256_hex,
)
from visionset.kernel.services import DepthService
from visionset.server.dependencies import WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import AssetDepthOut, DepthAttachmentOut, DepthEstimateRequest
from visionset.server.uploads import CappedUploadRoute

router = protected_router(
    prefix="/projects/{project_id}/assets", tags=["assets"], route_class=CappedUploadRoute
)

_DATA_RESPONSE: Final[dict[int | str, dict[str, Any]]] = {
    200: {"content": {OCTET_STREAM: {"schema": {}}}, "description": "The VSDEPTH1 bytes."}
}


@router.get("/{asset_id}/depth", responses=documented(404))
def get_asset_depth(workspace: WorkspaceDep, project_id: UUID, asset_id: UUID) -> AssetDepthOut:
    """The descriptor of the asset's depth map.

    None is 404 `DEPTH_NOT_FOUND`; an unknown project 404 `PROJECT_NOT_FOUND`, an
    unknown asset 404 `ASSET_NOT_FOUND`.
    """
    return AssetDepthOut.of(DepthService(workspace).get(project_id, asset_id))


@router.put("/{asset_id}/depth", responses=documented(404, 409, 413))
def set_asset_depth(
    workspace: WorkspaceDep,
    project_id: UUID,
    asset_id: UUID,
    file: Annotated[
        UploadFile,
        File(description="VSDEPTH1 bytes, a 32-bit float image, or a 16-bit integer image."),
    ],
    convention: Annotated[
        DepthConvention, Form(description="`z` (default) or `ray`: distance along the ray.")
    ] = DepthConvention.Z,
    scale: Annotated[
        float | None, Form(description="Metres per count; required for an integer image.")
    ] = None,
    invalid_value: Annotated[
        int | None, Form(description="The count meaning no measurement; integer image only.")
    ] = None,
    source: Annotated[str | None, Form(description="The sensor or model it came from.")] = None,
    measured: Annotated[
        bool, Form(description="Declare the map a measurement; otherwise it is `imported`.")
    ] = False,
) -> DepthAttachmentOut:
    """Attach the asset's depth map, replacing any it carried.

    Its `origin` is `measured` when `measured` is true, else `imported`; a
    supplied map is never recorded as `estimated`.

    Non-finite pixels are invalid; zero or negative is 422 `DEPTH_MAP_INVALID`,
    another size 422 `DEPTH_RESOLUTION_MISMATCH`, a scan 409
    `DEPTH_NOT_APPLICABLE`, a `source` over 200 characters 422 `INVALID_NAME`. A
    `ray` map is converted to z-depth with the asset's calibration: 409
    `CALIBRATION_MISSING` without one, 422 `CALIBRATION_RESOLUTION_MISMATCH` when
    it was measured at another size. Each conversion is listed in `losses`.
    """
    return DepthAttachmentOut.of(
        DepthService(workspace).attach(
            project_id,
            asset_id,
            file.file,
            source=source,
            convention=convention,
            scale=scale,
            invalid_value=invalid_value,
            origin=DepthOrigin.MEASURED if measured else DepthOrigin.IMPORTED,
        )
    )


@router.post("/{asset_id}/depth/estimate", responses=documented(404, 409))
def estimate_asset_depth(
    workspace: WorkspaceDep, project_id: UUID, asset_id: UUID, body: DepthEstimateRequest
) -> DepthAttachmentOut:
    """Attach the depth a model estimates for the asset, recorded with `origin` `estimated`.

    The connection must be offered `depth`. The map's
    `source` is `<model_id>@<revision>`: an estimate, not a measurement. It
    replaces an estimate; over a measured or imported map it is 409
    `DEPTH_WOULD_REPLACE_SUPPLIED` unless `replace_supplied` is true. An image with
    no pixel size is 409 `DEPTH_NOT_APPLICABLE`, a connection without its weights 409
    `INFERENCE_CONNECTION_NOT_SET_UP`.
    """
    return DepthAttachmentOut.of(
        estimate_depth(
            workspace,
            project_id=project_id,
            asset_id=asset_id,
            connection_id=body.connection_id,
            replace_supplied=body.replace_supplied,
        )
    )


@router.get(
    "/{asset_id}/depth/data",
    response_class=Response,
    response_model=None,
    responses={**documented(404), **_DATA_RESPONSE},
)
def get_asset_depth_data(
    workspace: WorkspaceDep, request: Request, project_id: UUID, asset_id: UUID
) -> Response:
    """The depth map's samples as VSDEPTH1: magic, u32 width and height, f32 metres row-major.

    The `ETag` is the content hash; a matching `If-None-Match` is 304.
    """
    depths = DepthService(workspace)
    etag = f'"{depths.get(project_id, asset_id).content_hash}"'
    headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
    tags = {
        one.strip().removeprefix("W/")
        for one in request.headers.get("if-none-match", "").split(",")
    }
    if etag in tags:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    data = encode_depth(depths.read(project_id, asset_id))
    headers["ETag"] = f'"{sha256_hex(data)}"'
    return Response(data, media_type=OCTET_STREAM, headers=headers)


@router.delete(
    "/{asset_id}/depth", status_code=status.HTTP_204_NO_CONTENT, responses=documented(404)
)
def clear_asset_depth(workspace: WorkspaceDep, project_id: UUID, asset_id: UUID) -> None:
    """Remove the asset's depth map. None is a 204 too; a release keeps the copy it froze."""
    DepthService(workspace).remove(project_id, asset_id)
