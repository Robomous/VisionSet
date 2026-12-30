# usage: from visionset.formats._extent import box_on_picture, without_a_box
"""The box a boxes format writes for a label, and which labels have none to write."""

from __future__ import annotations

from uuid import UUID

from visionset.kernel.domain import (
    BboxGeometry,
    Geometry,
    GeometryType,
    Manifest,
    ManifestAsset,
    extent_of,
)
from visionset.kernel.domain.geometry import clipped_to_asset

__all__ = ["box_on_picture", "without_a_box"]


def box_on_picture(geometry: Geometry, asset: ManifestAsset) -> BboxGeometry | None:
    """The axis-aligned box around ``geometry``, unclipped.

    ``None`` when it has no width or no height, or covers no area of the picture.
    """
    box = extent_of(geometry)
    if box is None or clipped_to_asset(box, width=asset.width, height=asset.height) is None:
        return None
    return box


def without_a_box(manifest: Manifest, geometries: frozenset[GeometryType]) -> frozenset[UUID]:
    """The labels of ``geometries`` that :func:`box_on_picture` answers ``None`` for."""
    return frozenset(
        annotation.id
        for asset in manifest.assets
        for annotation in asset.annotations
        if annotation.geometry.type in geometries
        and box_on_picture(annotation.geometry, asset) is None
    )
