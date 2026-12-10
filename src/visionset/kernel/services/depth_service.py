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
from uuid import UUID

from visionset.kernel.domain import (
    MAX_DEPTH_SOURCE_LENGTH,
    Asset,
    AssetDepth,
    DepthRaster,
    decode_depth,
    describe_depth,
    encode_depth,
    sha256_hex,
)
from visionset.kernel.errors import (
    AssetNotFound,
    DepthNotApplicable,
    DepthNotFound,
    DepthResolutionMismatch,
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
        depth: bytes | DepthRaster,
        *,
        source: str | None = None,
    ) -> AssetDepth:
        """Store ``depth`` as the asset's depth map, replacing any it carried.

        ``depth`` is the stored encoding (see ``visionset.kernel.domain.depth``)
        or a raster already in memory; either way the blob written is the
        canonical encoding, so equal maps share one blob.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            DepthMapInvalid: the bytes do not decode as a depth map, or a pixel
                is zero or negative.
            DepthNotApplicable: the asset is not an image with a pixel size.
            DepthResolutionMismatch: the map is not the asset's pixel size.
            InvalidName: ``source`` is longer than ``MAX_DEPTH_SOURCE_LENGTH``.
        """
        if source is not None and len(source.strip()) > MAX_DEPTH_SOURCE_LENGTH:
            raise InvalidName(
                f"a depth map's source is at most {MAX_DEPTH_SOURCE_LENGTH} characters"
            )
        raster = decode_depth(depth) if isinstance(depth, bytes) else depth
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            asset = self._require_asset(uow, project_id, asset_id)
            _require_fits(asset, raster)
            content_hash = self._workspace.blob_store.put(BytesIO(encode_depth(raster)))
            return uow.asset_depths.put(
                describe_depth(
                    asset.id,
                    raster,
                    content_hash,
                    source=source,
                    created_at=datetime.now(UTC),
                )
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


def _require_fits(asset: Asset, raster: DepthRaster) -> None:
    if asset.modality != "image" or asset.width is None or asset.height is None:
        raise DepthNotApplicable(
            f"asset {asset.id} is a {asset.modality} with no pixel grid; a depth map is a "
            f"layer on an image"
        )
    if (raster.width, raster.height) != (asset.width, asset.height):
        raise DepthResolutionMismatch(
            f"asset {asset.id} is {asset.width}x{asset.height}; the depth map is "
            f"{raster.width}x{raster.height}"
        )
