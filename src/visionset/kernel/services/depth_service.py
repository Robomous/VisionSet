# usage: from visionset.kernel.services import DepthService
"""Depth maps: the one writer of an image asset's depth layer.

An asset carries at most one depth map. Attaching stores the encoded samples as
a content-addressed blob and the descriptor row beside the asset; attaching
again replaces the row, and removing deletes it. Blobs are never deleted, so a
release that froze a map keeps reading it whatever happens to the asset after.

The live layer is not gated by batch, job or progress state, as an asset's own
calibration is not: a depth map is measured by a sensor or a metric model and
is not a label a person judges in a batch. What a release must never see move is
its own copy, and the manifest's content hash is that copy.

Composition follows ``CalibrationService``: an open ``WorkspaceService`` and
nothing else.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO
from typing import BinaryIO
from uuid import UUID

from visionset.kernel.adapters.pillow_depth_reader import read_depth_image
from visionset.kernel.domain import (
    DEPTH_MAGIC,
    MAX_DEPTH_SOURCE_LENGTH,
    Asset,
    AssetDepth,
    Calibration,
    DepthAttachment,
    DepthConvention,
    DepthLoss,
    DepthOrigin,
    DepthRaster,
    decode_depth,
    depth_from_image,
    describe_depth,
    effective_calibration,
    encode_depth,
    ray_to_z,
    ray_to_z_loss,
    read_depth,
    sha256_hex,
)
from visionset.kernel.errors import (
    AssetNotFound,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    DepthMapInvalid,
    DepthNotApplicable,
    DepthNotFound,
    DepthResolutionMismatch,
    DepthWouldReplaceSupplied,
    InvalidName,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.workspace_service import WorkspaceService


class DepthService:
    """Attach, read and remove the depth map of an image asset."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def attach(
        self,
        project_id: UUID,
        asset_id: UUID,
        depth: bytes | BinaryIO | DepthRaster,
        *,
        source: str | None = None,
        convention: DepthConvention = DepthConvention.Z,
        scale: float | None = None,
        invalid_value: int | None = None,
        origin: DepthOrigin = DepthOrigin.IMPORTED,
    ) -> DepthAttachment:
        """Store a supplied ``depth`` as the asset's depth map, replacing any it carried.

        ``depth`` is the stored encoding (see ``visionset.kernel.domain.depth``)
        or an image file, as bytes or an open seekable stream, or a raster
        already in memory. An image is 32-bit float in metres, or integer (a
        16-bit PNG) counts, which need ``scale`` in metres per count and the
        ``invalid_value`` count that means no measurement. ``convention`` says
        whether the values are z-depth or distance along each pixel's ray; a ray
        map is converted to z-depth with the asset's calibration. Every
        conversion is reported in ``losses``. The blob written is the canonical
        encoding, so equal maps share one blob.

        ``origin`` is recorded on the stored map: a supplied map is ``imported``
        unless its supplier declares it ``measured``. It is never ``estimated``,
        which only :meth:`attach_estimate` writes, so no caller supplying a file
        can label it a model's estimate; passing it is a programming error.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthMapInvalid: the bytes are neither a depth map nor a single-channel
                float or integer image, ``scale`` or ``invalid_value`` is missing
                for counts or given for metres, a pixel is zero or negative, or a
                ray map's calibration has a lens distortion that cannot be undone.
            DepthNotApplicable: the asset is not an image with a pixel size.
            DepthResolutionMismatch: the map is not the asset's pixel size.
            CalibrationMissing: a ray map, and the asset has no calibration of
                its own and its source has none.
            CalibrationResolutionMismatch: a ray map, and the calibration that
                applies was measured at a size other than the asset's.
            InvalidName: ``source`` is longer than ``MAX_DEPTH_SOURCE_LENGTH``.
        """
        origin = DepthOrigin(origin)
        if origin is DepthOrigin.ESTIMATED:
            raise ValueError("an estimate is attached with attach_estimate, never as supplied")
        return self._store(
            project_id,
            asset_id,
            depth,
            source=source,
            convention=convention,
            scale=scale,
            invalid_value=invalid_value,
            origin=origin,
            replace_supplied=False,
        )

    def attach_estimate(
        self,
        project_id: UUID,
        asset_id: UUID,
        depth: DepthRaster,
        *,
        source: str,
        replace_supplied: bool = False,
    ) -> DepthAttachment:
        """Store a model's estimate as the asset's depth map, recorded ``estimated``.

        It replaces an estimate the asset carried. A ``measured`` or ``imported``
        map is replaced only with ``replace_supplied``, the acknowledgement that
        the supplied map is discarded.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthNotApplicable: the asset is not an image with a pixel size.
            DepthResolutionMismatch: the map is not the asset's pixel size.
            InvalidName: ``source`` is longer than ``MAX_DEPTH_SOURCE_LENGTH``.
            DepthWouldReplaceSupplied: the asset carries a measured or imported
                map and ``replace_supplied`` is not set.
        """
        return self._store(
            project_id,
            asset_id,
            depth,
            source=source,
            convention=DepthConvention.Z,
            scale=None,
            invalid_value=None,
            origin=DepthOrigin.ESTIMATED,
            replace_supplied=replace_supplied,
        )

    def _store(
        self,
        project_id: UUID,
        asset_id: UUID,
        depth: bytes | BinaryIO | DepthRaster,
        *,
        source: str | None,
        convention: DepthConvention,
        scale: float | None,
        invalid_value: int | None,
        origin: DepthOrigin,
        replace_supplied: bool,
    ) -> DepthAttachment:
        if source is not None and len(source.strip()) > MAX_DEPTH_SOURCE_LENGTH:
            raise InvalidName(
                f"a depth map's source is at most {MAX_DEPTH_SOURCE_LENGTH} characters"
            )
        convention = DepthConvention(convention)
        with self._workspace.unit_of_work() as uow:
            asset = self._require_asset(uow, project_id, asset_id)
            size = _require_grid(asset)
            _require_replaceable(uow, asset, origin, replace_supplied=replace_supplied)
        raster, losses = supplied_depth(depth, size=size, scale=scale, invalid_value=invalid_value)
        if convention is DepthConvention.RAY:
            with self._workspace.unit_of_work() as uow:
                asset = self._require_asset(uow, project_id, asset_id)
                _require_fits(asset, raster)
                calibration = _ray_calibration(uow, asset)
            converted = ray_to_z(raster, calibration)
            losses = (*losses, ray_to_z_loss())
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            asset = self._require_asset(uow, project_id, asset_id)
            _require_fits(asset, raster)
            _require_replaceable(uow, asset, origin, replace_supplied=replace_supplied)
            if convention is DepthConvention.RAY:
                held = _ray_calibration(uow, asset)
                if held != calibration:
                    converted = ray_to_z(raster, held)
                raster = converted
            content_hash = self._workspace.blob_store.put(BytesIO(encode_depth(raster)))
            stored = uow.asset_depths.put(
                describe_depth(
                    asset.id,
                    raster,
                    content_hash,
                    source=source,
                    origin=origin,
                    created_at=datetime.now(UTC),
                )
            )
            return DepthAttachment(depth=stored, losses=losses)

    def require_estimate_may_replace(
        self, project_id: UUID, asset_id: UUID, *, replace_supplied: bool = False
    ) -> None:
        """Refuse now what attaching an estimate to this asset would refuse.

        Lets depth estimation decline before it runs a model;
        :meth:`attach_estimate` checks again when it writes.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthWouldReplaceSupplied: as :meth:`attach_estimate`.
        """
        with self._workspace.unit_of_work() as uow:
            asset = self._require_asset(uow, project_id, asset_id)
            _require_replaceable(
                uow, asset, DepthOrigin.ESTIMATED, replace_supplied=replace_supplied
            )

    def get(self, project_id: UUID, asset_id: UUID) -> AssetDepth:
        """The descriptor of the asset's depth map.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthNotFound: the asset carries no depth map.
        """
        with self._workspace.unit_of_work() as uow:
            return self._require_depth(uow, project_id, asset_id)

    def read(self, project_id: UUID, asset_id: UUID) -> DepthRaster:
        """The asset's depth map, decoded from its blob and checked against its hash.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthNotFound: the asset carries no depth map.
            WorkspaceCorrupt: the blob is gone, no longer hashes to its name,
                or does not decode to the size the descriptor records.
        """
        with self._workspace.unit_of_work() as uow:
            descriptor = self._require_depth(uow, project_id, asset_id)
        subject = f"the depth map of asset {asset_id} ({descriptor.content_hash})"
        try:
            with self._workspace.blob_store.get(descriptor.content_hash) as stream:
                data = stream.read()
        except FileNotFoundError as exc:
            raise WorkspaceCorrupt(f"{subject} is not in the blob store") from exc
        if sha256_hex(data) != descriptor.content_hash:
            raise WorkspaceCorrupt(f"{subject} no longer matches its content hash")
        raster = decode_depth(data)
        if (raster.width, raster.height) != (descriptor.width, descriptor.height):
            raise WorkspaceCorrupt(
                f"{subject} is {raster.width}x{raster.height}, and its descriptor says "
                f"{descriptor.width}x{descriptor.height}"
            )
        return raster

    def remove(self, project_id: UUID, asset_id: UUID) -> bool:
        """Remove the asset's depth map; ``False`` when it carried none, which is not an error.

        The blob stays: a release may name it.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
        """
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            asset = self._require_asset(uow, project_id, asset_id)
            return uow.asset_depths.delete(asset.id)

    def _require_depth(self, uow: UnitOfWork, project_id: UUID, asset_id: UUID) -> AssetDepth:
        asset = self._require_asset(uow, project_id, asset_id)
        depth = uow.asset_depths.get(asset.id)
        if depth is None:
            raise DepthNotFound(f"asset {asset.id} carries no depth map")
        return depth

    def _require_asset(self, uow: UnitOfWork, project_id: UUID, asset_id: UUID) -> Asset:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        asset = uow.assets.get(asset_id)
        if asset is None or asset.project_id != project.id:
            raise AssetNotFound(f"no asset {asset_id} in project {project.name!r}")
        return asset


def supplied_depth(
    depth: bytes | BinaryIO | DepthRaster,
    *,
    size: tuple[int, int],
    scale: float | None,
    invalid_value: int | None,
) -> tuple[DepthRaster, tuple[DepthLoss, ...]]:
    """The raster ``depth`` holds, refused before decoding when its header is not ``size``.

    Raises:
        DepthMapInvalid: as :meth:`DepthService.attach`.
        DepthResolutionMismatch: the map is not ``(width, height)`` ``size``.
    """
    if isinstance(depth, DepthRaster):
        stored: DepthRaster | None = depth
        if (depth.width, depth.height) != size:
            raise DepthResolutionMismatch(
                f"the picture is {size[0]}x{size[1]}; the depth map is {depth.width}x{depth.height}"
            )
    else:
        stream = BytesIO(depth) if isinstance(depth, bytes) else depth
        stream.seek(0)
        stored = None
        if stream.read(len(DEPTH_MAGIC)) == DEPTH_MAGIC:
            stream.seek(0)
            stored = read_depth(stream, size=size)
        else:
            stream.seek(0)
    if stored is not None:
        if scale is not None or invalid_value is not None:
            raise DepthMapInvalid(
                "a VSDEPTH1 depth map is in metres already; scale and invalid_value apply "
                "only to an integer image"
            )
        return stored, ()
    return depth_from_image(
        read_depth_image(stream, size=size), scale=scale, invalid_value=invalid_value
    )


def _ray_calibration(uow: UnitOfWork, asset: Asset) -> Calibration:
    source = None if asset.source_id is None else uow.sources.get(asset.source_id)
    calibration = effective_calibration(asset, source)
    if calibration is None:
        raise CalibrationMissing(
            f"asset {asset.id} has no calibration of its own and "
            + ("no source" if source is None else f"its source {source.id} has none")
            + "; a depth map measured along the ray is converted to z-depth with one, so set "
            "it on the asset or its source first, or supply z-depth"
        )
    if not calibration.fits(asset.width, asset.height):
        intrinsics = calibration.intrinsics
        raise CalibrationResolutionMismatch(
            f"asset {asset.id} is {asset.width}x{asset.height} and the calibration that "
            f"applies to it was measured at {intrinsics.width}x{intrinsics.height}"
        )
    return calibration


def _require_replaceable(
    uow: UnitOfWork, asset: Asset, origin: DepthOrigin, *, replace_supplied: bool
) -> None:
    if origin is not DepthOrigin.ESTIMATED or replace_supplied:
        return
    held = uow.asset_depths.get(asset.id)
    if held is not None and held.origin is not DepthOrigin.ESTIMATED:
        raise DepthWouldReplaceSupplied(
            f"asset {asset.id} carries a {held.origin.value} depth map, and an estimate does "
            "not replace a supplied map unless you pass replace_supplied"
        )


def _require_grid(asset: Asset) -> tuple[int, int]:
    if asset.modality != "image" or asset.width is None or asset.height is None:
        raise DepthNotApplicable(
            f"asset {asset.id} is a {asset.modality} with no pixel grid; a depth map is a "
            f"layer on an image"
        )
    return asset.width, asset.height


def _require_fits(asset: Asset, raster: DepthRaster) -> None:
    if (raster.width, raster.height) != _require_grid(asset):
        raise DepthResolutionMismatch(
            f"asset {asset.id} is {asset.width}x{asset.height}; the depth map is "
            f"{raster.width}x{raster.height}"
        )
