# usage: from visionset.formats._extent import box_on_picture, past_edge_notes, without_a_box
"""Where a label stands against its picture: its box, and whether it reaches past the edge.

The domain stores a label straddling the edge as drawn, so each format either cuts it
to the picture or writes it whole and says so through :func:`past_edge_notes`.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Final
from uuid import UUID

from visionset.formats._keypoints import labeled_points
from visionset.kernel.domain import (
    BboxGeometry,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    Manifest,
    ManifestAsset,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    extent_of,
    obb_corners,
)
from visionset.kernel.domain.geometry import clipped_to_asset
from visionset.kernel.domain.preprocessing_transform import on_canvas

__all__ = [
    "AS_DRAWN",
    "CUT",
    "box_on_picture",
    "past_edge_notes",
    "reaches_past_edge",
    "without_a_box",
]

#: What a format does with a label reaching past the edge, as :func:`past_edge_notes` ends.
AS_DRAWN: Final = "are written as drawn"
CUT: Final = "are written cut to it"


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


def reaches_past_edge(geometry: Geometry, asset: ManifestAsset) -> bool:
    """Whether any of a label lies outside its picture.

    ``False`` when the picture's size is unknown, and for a shape with no point to be
    outside: a tag, a mask, a 3D label, an unlabeled keypoint.
    """
    if asset.width is None or asset.height is None:
        return False
    return any(not on_canvas(x, y, asset.width, asset.height) for x, y in _points_of(geometry))


def past_edge_notes(
    manifest: Manifest, geometries: Collection[GeometryType], written: str
) -> tuple[str, ...]:
    """The ``notes_in`` sentence counting the labels that reach past the edge, or none.

    ``geometries`` are the ones the format writes, and ``written`` what it does with
    such a label: :data:`CUT` or :data:`AS_DRAWN`.
    """
    count = sum(
        1
        for asset in manifest.assets
        for annotation in asset.annotations
        if annotation.geometry.type in geometries and reaches_past_edge(annotation.geometry, asset)
    )
    return (f"{count} label(s) reach past the picture's edge and {written}",) if count else ()


def _points_of(geometry: Geometry) -> Collection[tuple[float, float]]:
    match geometry:
        case BboxGeometry():
            return (
                (geometry.x, geometry.y),
                (geometry.x + geometry.width, geometry.y + geometry.height),
            )
        case ObbGeometry():
            return obb_corners(geometry)
        case PolygonGeometry() | PolylineGeometry():
            return geometry.points
        case KeypointsGeometry():
            return labeled_points(geometry)
        case _:
            return ()
