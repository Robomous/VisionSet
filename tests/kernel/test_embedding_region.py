"""How a region becomes the window and mask a model reads (#1747)."""

from __future__ import annotations

import pytest

from visionset.kernel import EmbeddingInvalid
from visionset.kernel.domain import (
    BboxGeometry,
    ClassificationGeometry,
    KeypointsGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    RegionExtraction,
    VertexVisibility,
    mask_from_bitmap,
    region_crop,
)
from visionset.kernel.domain.rle import bitmap_from_runs, runs_area, runs_bounds

PLAIN = RegionExtraction(context_margin=0.0, min_side=1, square=False)


def _plain(**changes) -> RegionExtraction:
    return PLAIN.model_copy(update=changes)


def _crop(geometry, extraction=PLAIN, width: int = 100, height: int = 100):
    return region_crop(geometry, width=width, height=height, extraction=extraction)


def _window(crop) -> tuple[int, int, int, int]:
    return crop.x, crop.y, crop.width, crop.height


def test_a_context_margin_grows_each_side_by_a_share_of_the_region() -> None:
    crop = _crop(
        BboxGeometry(x=40, y=40, width=20, height=10),
        _plain(context_margin=0.5),
    )

    assert _window(crop) == (30, 35, 40, 20)


def test_a_small_region_is_grown_to_the_minimum_side_around_its_centre() -> None:
    crop = _crop(BboxGeometry(x=45, y=45, width=10, height=10), _plain(min_side=32))

    assert _window(crop) == (34, 34, 32, 32)


def test_a_square_window_takes_the_longer_side() -> None:
    crop = _crop(BboxGeometry(x=40, y=40, width=20, height=10), _plain(square=True))

    assert crop.width == crop.height == 20 and crop.y == 35


def test_a_window_at_a_corner_slides_inward_and_keeps_its_size() -> None:
    crop = _crop(
        BboxGeometry(x=0, y=0, width=10, height=10),
        _plain(context_margin=1.0),
    )

    assert _window(crop) == (0, 0, 30, 30)
    far = _crop(
        BboxGeometry(x=90, y=90, width=10, height=10),
        _plain(context_margin=1.0),
    )
    assert _window(far) == (70, 70, 30, 30)


def test_a_window_larger_than_the_asset_is_the_asset() -> None:
    crop = _crop(
        BboxGeometry(x=10, y=10, width=5, height=5),
        RegionExtraction(context_margin=0.0, min_side=500, square=True),
        width=100,
        height=80,
    )

    assert _window(crop) == (0, 0, 100, 80)


def test_a_region_hanging_off_the_asset_keeps_a_window_inside_it() -> None:
    crop = _crop(BboxGeometry(x=-20, y=90, width=40, height=40))

    assert _window(crop) == (0, 60, 40, 40)


def test_a_fractional_extent_is_rounded_outwards() -> None:
    crop = _crop(BboxGeometry(x=10.4, y=10.4, width=5.2, height=5.2))

    assert _window(crop) == (10, 10, 6, 6)


def test_the_window_covers_the_edges_of_a_region_that_is_not_pixel_aligned() -> None:
    crop = _crop(BboxGeometry(x=10.9, y=20.0, width=10.2, height=4.0))

    assert (crop.x, crop.x + crop.width) == (10, 22)


def test_unlabeled_vertices_do_not_stretch_the_window() -> None:
    placed = KeypointsGeometry(
        points=[(10, 10), (14, 12), (90, 90)], visibility=[2, 1, VertexVisibility.UNLABELED]
    )
    line = PolylineGeometry(points=[(5, 5), (0, 0), (15, 25)], visibility=[2, 0, 2])

    assert _window(_crop(placed)) == (10, 10, 4, 2)
    assert _window(_crop(line)) == (5, 5, 10, 20)


def test_a_region_with_no_labeled_vertex_is_refused() -> None:
    nothing = KeypointsGeometry(points=[(10, 10), (14, 12)], visibility=[0, 0])

    with pytest.raises(EmbeddingInvalid, match="no labeled vertex"):
        _crop(nothing)


@pytest.mark.parametrize(
    ("geometry", "window"),
    [
        (PolygonGeometry(points=[(10, 10), (30, 12), (20, 40)]), (10, 10, 20, 30)),
        (PolylineGeometry(points=[(5, 50), (25, 50), (25, 70)]), (5, 50, 20, 20)),
        (KeypointsGeometry(points=[(10, 10), (14, 20), (12, 16)]), (10, 10, 4, 10)),
        (ObbGeometry(cx=50, cy=50, width=20, height=10, angle=0.0), (40, 45, 20, 10)),
    ],
    ids=["polygon", "polyline", "keypoints", "obb"],
)
def test_every_pixel_geometry_has_the_window_of_its_extent(geometry, window) -> None:
    assert _window(_crop(geometry)) == window


def test_a_mask_window_follows_the_foreground_not_the_whole_asset() -> None:
    mask = _mask_at(5, 6, 5, 6)

    assert _window(_crop(mask, width=20, height=20)) == (5, 6, 5, 6)


def test_the_same_inputs_give_the_same_crop() -> None:
    polygon = PolygonGeometry(points=[(10.2, 10.7), (30.1, 12.3), (20.9, 40.4)])
    spec = RegionExtraction(context_margin=0.15, min_side=24, mask_outside=True)

    assert _crop(polygon, spec) == _crop(polygon, spec)


def test_unmasked_extraction_carries_no_mask() -> None:
    assert _crop(BboxGeometry(x=10, y=10, width=10, height=10)).mask_runs is None


def test_a_masked_box_lights_exactly_the_box_inside_the_window() -> None:
    spec = RegionExtraction(context_margin=0.5, min_side=1, square=False, mask_outside=True)

    crop = _crop(BboxGeometry(x=40, y=40, width=20, height=20), spec)

    assert _window(crop) == (30, 30, 40, 40) and crop.mask_runs is not None
    assert sum(crop.mask_runs) == 1600
    assert runs_area(crop.mask_runs) == 400
    assert runs_bounds(crop.mask_runs, crop.height) == (10, 10, 30, 30)


def test_a_masked_polygon_is_expressed_in_window_coordinates() -> None:
    spec = RegionExtraction(context_margin=0.0, min_side=1, square=False, mask_outside=True)
    polygon = PolygonGeometry(points=[(10, 10), (30, 10), (30, 20), (10, 20)])

    crop = _crop(polygon, spec)

    assert crop.mask_runs == (0, 200)


def test_a_masked_triangle_leaves_the_rest_of_its_window_dark() -> None:
    spec = RegionExtraction(context_margin=0.0, min_side=1, square=False, mask_outside=True)

    crop = _crop(PolygonGeometry(points=[(0, 0), (40, 0), (0, 40)]), spec)

    assert crop.mask_runs is not None
    assert 0 < runs_area(crop.mask_runs) < crop.width * crop.height


def test_a_masked_mask_is_cropped_to_the_window() -> None:
    spec = RegionExtraction(context_margin=1.0, min_side=1, square=False, mask_outside=True)
    mask = _mask_at(5, 6, 5, 6)

    crop = _crop(mask, spec, width=20, height=20)

    assert _window(crop) == (0, 0, 15, 18) and crop.mask_runs is not None
    assert runs_area(crop.mask_runs) == 30
    assert runs_bounds(crop.mask_runs, crop.height) == (5, 6, 10, 12)
    assert sum(crop.mask_runs) == crop.width * crop.height
    assert len(bitmap_from_runs(crop.mask_runs)) == 15 * 18


def test_keypoints_and_polylines_never_carry_a_mask() -> None:
    spec = RegionExtraction(mask_outside=True)

    assert _crop(KeypointsGeometry(points=[(10, 10)]), spec).mask_runs is None
    assert _crop(PolylineGeometry(points=[(10, 10), (20, 20)]), spec).mask_runs is None


def test_the_extraction_hash_depends_on_every_field() -> None:
    base = RegionExtraction()
    variants = {
        base.model_copy(update={"context_margin": 0.2}).canonical_hash(),
        base.model_copy(update={"min_side": 64}).canonical_hash(),
        base.model_copy(update={"square": False}).canonical_hash(),
        base.model_copy(update={"mask_outside": True}).canonical_hash(),
    }

    assert base.canonical_hash() == RegionExtraction().canonical_hash()
    assert base.canonical_hash() not in variants and len(variants) == 4


def test_geometries_with_no_pixels_are_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="no region of pixels"):
        _crop(ClassificationGeometry())
    with pytest.raises(EmbeddingInvalid, match="empty mask"):
        _crop(mask_from_bitmap(bytes(400), height=20, width=20), width=20, height=20)


def test_a_mask_of_another_size_than_its_asset_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="not the"):
        _crop(_mask_at(1, 1, 2, 2), width=30, height=20)


def _mask_at(x: int, y: int, width: int, height: int, *, side: int = 20):
    bitmap = bytearray(side * side)
    for column in range(x, x + width):
        bitmap[column * side + y : column * side + y + height] = b"\x01" * height
    return mask_from_bitmap(bitmap, height=side, width=side)
