# usage: from visionset.kernel.domain import RegionExtraction, region_crop
"""How a region of an asset becomes the pixels a model is shown.

An embedding of a region is only reproducible if "the region" means the same pixels
every time, so the rule is declared here and is part of the vector's identity
(:func:`~visionset.kernel.domain.embedding.region_embedding_key` folds in
:meth:`RegionExtraction.canonical_hash`). A changed rule is a new key; nothing stored is
rewritten.

:func:`region_crop` is pure and deterministic. It turns a geometry, the asset's size and a
:class:`RegionExtraction` into a :class:`RegionCrop`: an integer window inside the asset
and, when the rule masks, the geometry's pixels in window coordinates as column-major
runs, first run background, the convention of :mod:`~visionset.kernel.domain.rle`. A
driver reads the pixels of the window and applies the crop; it never derives either again.
Resizing and normalising stay the driver's, declared by the model's ``preprocessing_hash``.

**The window.** The geometry's extent grows by ``context_margin`` of its own width and
height on each side, then to at least ``min_side`` pixels, then to a square when
``square``. It is rounded outwards to whole pixels and kept inside the asset by sliding it
inward, and only shrunk when it is larger than the asset, so a region at an edge keeps
its size where the asset allows it. An asset smaller than a square window leaves the
window non-square; the driver pads.

**The mask** is the pixels of an area geometry (box, rotated box, polygon, mask), lit at
pixel centres as :func:`~visionset.kernel.domain.raster_mask.rasterize_rings` does.
Keypoints and polylines enclose no area, so they never carry one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, floor
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.geometry import (
    BboxGeometry,
    Geometry,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    mask_enclosing_box,
    mask_fits_asset,
    mask_runs,
    obb_corners,
)
from visionset.kernel.domain.raster_mask import mask_bitmap, rasterize_rings
from visionset.kernel.domain.release import canonical_bytes, sha256_hex
from visionset.kernel.domain.rle import MaskEncodingError, runs_from_bitmap
from visionset.kernel.errors import EmbeddingInvalid

_EXTRACTION_DOMAIN: Final = b"visionset.embedding.region.v1\x00"

_ROUNDING_DIGITS: Final = 6

MAX_CONTEXT_MARGIN: Final = 4.0

MAX_MIN_SIDE: Final = 4096


class RegionExtraction(BaseModel):
    """The rule that turns a region into model input, one value for a whole request.

    ``context_margin`` is the share of the region's width and height added on each side,
    ``min_side`` the smallest side in pixels of the window, ``square`` whether the window is
    grown to a square, and ``mask_outside`` whether the pixels of the window outside the
    geometry are to be hidden, which makes :func:`region_crop` return the mask.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    context_margin: float = Field(default=0.1, ge=0.0, le=MAX_CONTEXT_MARGIN)
    min_side: int = Field(default=32, ge=1, le=MAX_MIN_SIDE)
    square: bool = True
    mask_outside: bool = False

    def canonical_hash(self) -> str:
        return sha256_hex(_EXTRACTION_DOMAIN + canonical_bytes(self))


DEFAULT_REGION_EXTRACTION: Final = RegionExtraction()


@dataclass(frozen=True, slots=True)
class RegionCrop:
    """An integer window of the asset and, when the rule masks, the region inside it.

    ``mask_runs`` is over the window's ``width * height`` pixels, column-major, first run
    background, and is ``None`` when the rule does not mask or the geometry has no area.
    """

    x: int
    y: int
    width: int
    height: int
    mask_runs: tuple[int, ...] | None = None


def region_crop(
    geometry: Geometry, *, width: int, height: int, extraction: RegionExtraction
) -> RegionCrop:
    """The window of a ``width`` by ``height`` asset a region is embedded from.

    Raises:
        EmbeddingInvalid: the geometry has no pixels to crop (a tag or an empty mask), a
            mask of another size than the asset, or a window too large to mask.
    """
    x0, y0, x1, y1 = _extent(geometry, width, height)
    pad_x = (x1 - x0) * extraction.context_margin
    pad_y = (y1 - y0) * extraction.context_margin
    centre_x, centre_y = (x0 + x1) / 2, (y0 + y1) / 2
    span_x = max(round(x1 - x0 + 2 * pad_x, _ROUNDING_DIGITS), float(extraction.min_side))
    span_y = max(round(y1 - y0 + 2 * pad_y, _ROUNDING_DIGITS), float(extraction.min_side))
    if extraction.square:
        span_x = span_y = max(span_x, span_y)
    size_x, start_x = _axis(centre_x, span_x, width)
    size_y, start_y = _axis(centre_y, span_y, height)
    runs = None
    if extraction.mask_outside:
        runs = _mask_runs(geometry, start_x, start_y, size_x, size_y)
    return RegionCrop(start_x, start_y, size_x, size_y, runs)


def _axis(centre: float, span: float, limit: int) -> tuple[int, int]:
    size = min(ceil(span), limit)
    start = min(max(floor(centre - size / 2), 0), limit - size)
    return size, start


def _extent(geometry: Geometry, width: int, height: int) -> tuple[float, float, float, float]:
    match geometry:
        case BboxGeometry():
            return geometry.x, geometry.y, geometry.x + geometry.width, geometry.y + geometry.height
        case ObbGeometry():
            return _bounds(obb_corners(geometry))
        case PolygonGeometry() | PolylineGeometry() | KeypointsGeometry():
            return _bounds(geometry.points)
        case MaskGeometry():
            if not mask_fits_asset(geometry, width=width, height=height):
                raise EmbeddingInvalid(
                    f"a mask of size {geometry.size} is not the {height} by {width} asset's"
                )
            box = mask_enclosing_box(geometry)
            if box is None:
                raise EmbeddingInvalid("an empty mask has no region of pixels to embed")
            return box.x, box.y, box.x + box.width, box.y + box.height
        case _:
            raise EmbeddingInvalid(
                f"a {geometry.type.value} annotation has no region of pixels to embed"
            )


def _bounds(points: Sequence[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def _mask_runs(
    geometry: Geometry, start_x: int, start_y: int, width: int, height: int
) -> tuple[int, ...] | None:
    try:
        if isinstance(geometry, MaskGeometry):
            column = geometry.size[0]
            bitmap = mask_bitmap(geometry)
            window = bytearray()
            for x in range(start_x, start_x + width):
                begin = x * column + start_y
                window += bitmap[begin : begin + height]
            return runs_from_bitmap(window)
        if isinstance(geometry, BboxGeometry):
            ring: list[tuple[float, float]] = [
                (geometry.x, geometry.y),
                (geometry.x + geometry.width, geometry.y),
                (geometry.x + geometry.width, geometry.y + geometry.height),
                (geometry.x, geometry.y + geometry.height),
            ]
        elif isinstance(geometry, ObbGeometry):
            ring = list(obb_corners(geometry))
        elif isinstance(geometry, PolygonGeometry):
            ring = geometry.points
        else:
            return None
        shifted = [(x - start_x, y - start_y) for x, y in ring]
        return mask_runs(rasterize_rings([shifted], height=height, width=width))
    except MaskEncodingError as exc:
        raise EmbeddingInvalid(f"the window of this region cannot be masked: {exc}") from exc
