"""``perspective``: four corners moved, one projective map, labels and masks through it.

The asset is 200×100 unless a test says otherwise. The showcase draw is a
keystone - the top edge pulled in by the full reach at each end - which is how
a test chooses its map.
"""

from __future__ import annotations

import pytest
from tests.kernel.test_spatial_augmentation import HEIGHT, WIDTH, _asset, _geometry, _variant

from visionset.kernel.domain import (
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    CarriedExport,
    CarriedLabels,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    GeometryType,
    Homography,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PerspectiveCorner,
    PerspectiveDraw,
    PolygonGeometry,
    PolylineGeometry,
    ReasonCode,
    RecipeSpec,
    Task,
    TransformedFile,
    VertexVisibility,
    augment_operation,
    mask_bitmap,
    mask_from_bitmap,
    quad_warp,
    resolve_augmentation,
    sample_plan,
    sample_step,
    spatial_map,
    translation,
    variant_seed,
)
from visionset.kernel.errors import PreprocessingStepUnsupportedGeometry


def _step(**params: float | int) -> AugmentStep:
    return AugmentStep(op=AugmentOp.PERSPECTIVE, params=params)


def _only(
    geometry: Geometry, *steps: AugmentStep, width: int = WIDTH, height: int = HEIGHT
) -> TransformedFile:
    (file,) = _variant(_asset(geometry, width=width, height=height), *steps)
    return file


def _seeded(
    geometry: Geometry, images: int = 6, width: int = WIDTH, height: int = HEIGHT
) -> list[tuple[TransformedFile, Homography]]:
    files: list[TransformedFile] = []
    for image in range(images):
        asset = _asset(geometry, width=width, height=height)
        asset = asset.model_copy(update={"content_hash": f"{image:064x}"})
        files.extend(_variant(asset, _step(max_distortion=0.25), showcase=False, variants=8))
    seeded = []
    for file in files:
        assert file.plan is not None
        warp = spatial_map(file.plan.draws[0], width, height).transform  # type: ignore[arg-type]
        assert isinstance(warp, Homography)
        seeded.append((file, warp))
    return seeded


def _flat(points: list[tuple[float, float]]) -> list[float]:
    return [value for point in points for value in point]


def _on_canvas(point: tuple[float, float], width: int = WIDTH, height: int = HEIGHT) -> bool:
    return 0.0 <= point[0] <= width and 0.0 <= point[1] <= height


def _keystone(reach: float, width: int = WIDTH, height: int = HEIGHT) -> Homography:
    draw = sample_step(_step(max_distortion=reach), SHOWCASE_SEED)
    mapped = spatial_map(draw, width, height)  # type: ignore[arg-type]
    assert isinstance(mapped.transform, Homography)
    return mapped.transform


# --- the arithmetic --------------------------------------------------------------------


def test_a_quad_warp_takes_each_canvas_corner_to_its_own_and_inverts() -> None:
    corners = ((7.0, 3.0), (190.0, -4.0), (205.0, 96.0), (-6.0, 104.0))
    warp = quad_warp(200.0, 100.0, corners)
    for source, landed in zip(((0, 0), (200, 0), (200, 100), (0, 100)), corners, strict=True):
        assert warp((float(source[0]), float(source[1]))) == pytest.approx(landed)
    back = warp.inverse()
    for point in ((0.0, 0.0), (37.5, 81.25), (200.0, 100.0)):
        assert back(warp(point)) == pytest.approx(point)


def test_a_projective_map_keeps_a_straight_line_straight_but_not_parallels_parallel() -> None:
    warp = _keystone(0.25)
    a, b, c = (warp((x, 50.0)) for x in (0.0, 80.0, 200.0))
    assert (b[0] - a[0]) * (c[1] - a[1]) == pytest.approx((c[0] - a[0]) * (b[1] - a[1]))
    left = (warp((0.0, 0.0)), warp((0.0, 100.0)))
    right = (warp((200.0, 0.0)), warp((200.0, 100.0)))
    assert left[0][0] - left[1][0] != pytest.approx(right[0][0] - right[1][0])


def test_four_equal_offsets_are_a_whole_translation() -> None:
    corner = PerspectiveCorner(x=0.05, y=-0.1)
    draw = PerspectiveDraw(corners=(corner, corner, corner, corner), fill=0)
    warp = spatial_map(draw, WIDTH, HEIGHT).transform
    move = translation(5.0, -10.0)
    for point in ((0.0, 0.0), (13.0, 71.0), (200.0, 100.0)):
        assert warp(point) == pytest.approx(move(point))


def test_the_inverse_coefficients_are_the_eight_pillow_reads_over_the_last() -> None:
    back = _keystone(0.1).inverse()
    a, b, c, d, e, f, g, h = back.coefficients()
    x, y = 31.0, 17.0
    w = g * x + h * y + 1.0
    assert ((a * x + b * y + c) / w, (d * x + e * y + f) / w) == pytest.approx(back((x, y)))


# --- the draw ----------------------------------------------------------------------------


def test_the_showcase_is_a_keystone_at_the_declared_reach() -> None:
    draw = sample_step(_step(max_distortion=0.2, fill=9), SHOWCASE_SEED)
    assert isinstance(draw, PerspectiveDraw)
    assert [(one.x, one.y) for one in draw.corners] == [(0.2, 0.0), (-0.2, 0.0), (0.0, 0.0)] + [
        (0.0, 0.0)
    ]
    assert draw.fill == 9
    warp = _keystone(0.2)
    # A fifth of the short side, 100, at each end of the top edge.
    assert warp((0.0, 0.0)) == pytest.approx((20.0, 0.0))
    assert warp((200.0, 0.0)) == pytest.approx((180.0, 0.0))


def test_a_seeded_draw_moves_each_corner_within_its_reach_and_is_a_value() -> None:
    step = _step(max_distortion=0.25)
    for k in range(1, 300):
        seed = variant_seed("r", "c", k)
        draw = sample_step(step, seed)
        assert isinstance(draw, PerspectiveDraw)
        assert draw == sample_step(step, seed)
        assert all((one.x**2 + one.y**2) ** 0.5 <= 0.25 + 1e-12 for one in draw.corners)
        assert any(one.x != 0.0 or one.y != 0.0 for one in draw.corners)


def test_a_draw_reads_its_own_stream_whatever_else_the_recipe_holds() -> None:
    alone = RecipeSpec(target=None, steps=(_step(),), variants_per_asset=1)
    seed = variant_seed("r", "c", 1)
    beside = (AugmentStep(op=AugmentOp.GAMMA), _step())
    assert sample_step(_step(), seed) == sample_step(beside[1], seed)
    plan = sample_plan(alone, content_hash="c" * 64, variant=1)
    assert plan == sample_plan(alone, content_hash="c" * 64, variant=1)


def test_a_draw_that_moves_nothing_or_a_corner_too_far_is_refused() -> None:
    still = PerspectiveCorner(x=0.0, y=0.0)
    with pytest.raises(ValueError, match="base image"):
        PerspectiveDraw(corners=(still, still, still, still), fill=0)
    with pytest.raises(ValueError, match="at most 0.25"):
        PerspectiveCorner(x=0.2, y=0.2)


@pytest.mark.parametrize(("width", "height"), [(200, 100), (100, 100), (1000, 7), (9, 640)])
def test_the_horizon_stays_off_the_canvas_both_ways_at_the_widest_reach(
    width: int, height: int
) -> None:
    step = _step(max_distortion=0.25)
    canvas = ((0.0, 0.0), (width, 0.0), (width, height), (0.0, height))
    for k in range(1, 400):
        warp = spatial_map(sample_step(step, variant_seed("h", "z", k)), width, height).transform  # type: ignore[arg-type]
        assert isinstance(warp, Homography)
        back = warp.inverse()
        for x, y in canvas:
            assert warp.g * x + warp.h * y + warp.i > 0
            assert back.g * x + back.h * y + back.i > 0


# --- labels ------------------------------------------------------------------------------


def test_a_polygon_maps_its_vertices_exactly() -> None:
    polygon = PolygonGeometry(points=[(90.0, 40.0), (110.0, 40.0), (100.0, 60.0)])
    moved = _geometry(_only(polygon, _step(max_distortion=0.2)))
    warp = _keystone(0.2)
    assert isinstance(moved, PolygonGeometry)
    assert _flat(moved.points) == pytest.approx(_flat([warp(point) for point in polygon.points]))


def test_a_polygon_the_warp_cuts_is_clipped_onto_the_canvas_and_counted_as_cut() -> None:
    polygon = PolygonGeometry(points=[(0.0, 10.0), (60.0, 10.0), (60.0, 30.0), (0.0, 30.0)])
    cut = whole = 0
    for file, warp in _seeded(polygon):
        moved = [warp(point) for point in polygon.points]
        if all(_on_canvas(point) for point in moved):
            whole += 1
            assert _flat(_geometry(file).points) == pytest.approx(_flat(moved))  # type: ignore[union-attr]
            assert file.augment_losses == ()
            continue
        cut += 1
        (loss,) = file.augment_losses
        assert loss.op is AugmentOp.PERSPECTIVE
        if not loss.dropped:
            kept = _geometry(file)
            assert isinstance(kept, PolygonGeometry)
            assert all(_on_canvas(point) for point in kept.points)
    assert cut and whole


def test_keypoints_map_exactly_keep_every_visibility_and_drop_whole_when_cut() -> None:
    seen = KeypointsGeometry(
        points=[(100.0, 50.0), (0.0, 0.0), (120.0, 40.0)],
        visibility=[
            VertexVisibility.VISIBLE,
            VertexVisibility.UNLABELED,
            VertexVisibility.OCCLUDED,
        ],
    )
    moved = _geometry(_only(seen, _step(max_distortion=0.25)))
    warp = _keystone(0.25)
    assert isinstance(moved, KeypointsGeometry)
    assert moved.visibility == seen.visibility
    assert moved.points[0] == pytest.approx(warp((100.0, 50.0)))
    assert moved.points[2] == pytest.approx(warp((120.0, 40.0)))
    # The unlabeled point has no position to lose; the corner one decides.
    edge = seen.model_copy(update={"points": [(100.0, 50.0), (0.0, 0.0), (199.0, 1.0)]})
    cut = whole = 0
    for file, warp in _seeded(edge):
        if _on_canvas(warp((199.0, 1.0))):
            whole += 1
            assert isinstance(_geometry(file), KeypointsGeometry)
            continue
        cut += 1
        assert file.annotations == ()
        assert [loss.dropped for loss in file.augment_losses] == [True]
    assert cut and whole


def test_a_lane_keeps_its_point_order_and_is_dropped_whole_when_cut() -> None:
    lane = PolylineGeometry(points=[(100.0, 90.0), (95.0, 60.0), (100.0, 30.0)])
    moved = _geometry(_only(lane, _step(max_distortion=0.25)))
    warp = _keystone(0.25)
    assert isinstance(moved, PolylineGeometry)
    assert _flat(moved.points) == pytest.approx(_flat([warp(point) for point in lane.points]))
    corner = PolylineGeometry(points=[(100.0, 90.0), (2.0, 2.0)])
    cut = 0
    for file, warp in _seeded(corner):
        if all(_on_canvas(warp(point)) for point in corner.points):
            assert isinstance(_geometry(file), PolylineGeometry)
            continue
        cut += 1
        assert file.annotations == ()
        assert [loss.dropped for loss in file.augment_losses] == [True]
    assert cut


def test_a_mask_is_resampled_through_the_warp_and_its_cut_counted() -> None:
    bitmap = bytearray(40 * 30)
    for x in range(0, 6):
        for y in range(0, 6):
            bitmap[x * 30 + y] = 1
    for x in range(14, 24):
        for y in range(10, 20):
            bitmap[x * 30 + y] = 1
    mask = mask_from_bitmap(bitmap, height=30, width=40)
    cut = 0
    for file, warp in _seeded(mask, width=40, height=30):
        moved = _geometry(file)
        assert isinstance(moved, MaskGeometry)
        assert set(mask_bitmap(moved)) <= {0, 1}
        x, y = warp((19.5, 15.5))
        assert mask_bitmap(moved)[int(x) * 30 + int(y)] == 1
        corner_off = not all(
            _on_canvas(warp((px + 0.5, py + 0.5)), 40, 30) for px in range(6) for py in range(6)
        )
        if corner_off:
            cut += 1
            (loss,) = file.augment_losses
            assert loss.op is AugmentOp.PERSPECTIVE and loss.dropped is False
        else:
            assert file.augment_losses == ()
    assert cut


def test_an_image_level_tag_passes_untouched() -> None:
    tag = ClassificationGeometry()
    file = _only(tag, _step())
    assert _geometry(file) == tag
    assert file.augment_losses == ()


@pytest.mark.parametrize(
    "geometry",
    [
        BboxGeometry(x=90.0, y=40.0, width=20.0, height=20.0),
        ObbGeometry(cx=100.0, cy=50.0, width=20.0, height=10.0, angle=0.3),
        Cuboid3DGeometry(center=(0.0, 1.0, 9.0), size=(4.0, 2.0, 1.5), yaw=0.2),
    ],
    ids=lambda geometry: geometry.type,
)
def test_a_box_a_rotated_box_and_a_3d_label_are_refused_by_name(geometry: Geometry) -> None:
    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        _variant(_asset(geometry), _step())
    assert (caught.value.step, caught.value.geometry) == ("perspective", geometry.type)


# --- the registry and the resolver ---------------------------------------------------------


def _carried(geometry: GeometryType) -> CarriedExport:
    return CarriedExport(
        split=True,
        labels=(
            CarriedLabels(
                label_class="thing", geometry=geometry, modality="image", annotations=2, augmented=1
            ),
        ),
    )


def test_the_registry_declares_what_the_decision_on_boxes_says() -> None:
    operation = augment_operation(AugmentOp.PERSPECTIVE)
    assert GeometryType.BBOX not in operation.geometries
    assert GeometryType.OBB not in operation.geometries
    assert Task.DETECT not in operation.tasks and Task.OBB not in operation.tasks


@pytest.mark.parametrize(
    ("geometry", "verdict"),
    [
        (GeometryType.BBOX, (ReasonCode.GEOMETRY_UNSUPPORTED,)),
        (GeometryType.OBB, (ReasonCode.GEOMETRY_UNSUPPORTED,)),
        (GeometryType.POLYGON, None),
        (GeometryType.MASK, None),
        (GeometryType.KEYPOINTS, None),
        (GeometryType.POLYLINE, None),
        (GeometryType.CLASSIFICATION_TAG, ()),
    ],
)
def test_the_resolver_refuses_boxes_and_asks_consent_for_what_the_warp_can_cut(
    geometry: GeometryType, verdict: tuple[ReasonCode, ...] | None
) -> None:
    recipe = RecipeSpec(target=None, steps=(_step(),), variants_per_asset=1)
    resolution = resolve_augmentation(recipe, _carried(geometry))
    refused = [one.reasons for one in resolution.refusals()]
    conditional = [one.reasons for one in resolution.conditional()]
    if verdict is None:
        assert refused == [] and conditional == [(ReasonCode.LOSS_REQUIRES_CONSENT,)]
    elif verdict == ():
        assert refused == [] and conditional == []
    else:
        assert refused == [verdict] and conditional == []


def test_a_polygon_trained_for_detection_is_refused_rather_than_boxed() -> None:
    recipe = RecipeSpec(target=None, steps=(_step(),), variants_per_asset=1)
    (entry,) = resolve_augmentation(
        recipe, _carried(GeometryType.POLYGON), target_tasks=frozenset({Task.DETECT})
    ).refusals()
    assert ReasonCode.TASK_UNSUPPORTED in entry.reasons
