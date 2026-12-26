"""``vflip`` and ``rotate``: the shared affine arithmetic, the draws, and where labels land.

The asset is 200×100 throughout unless a test says otherwise, so its centre is
``(100, 50)`` and a turn of ``θ`` counter-clockwise on screen sends ``(x, y)``
to ``(100 + c·dx + s·dy, 50 - s·dx + c·dy)`` with ``(dx, dy)`` measured from it.
A preview's showcase plan draws a ``rotate`` at exactly ``max_degrees``, which
is how each test chooses its angle.
"""

from __future__ import annotations

import math
import random
from uuid import uuid4

import pytest
from tests.fixtures.calibration import calibration

from visionset.kernel.domain import (
    IDENTITY,
    SHOWCASE_SEED,
    THREE_D,
    Affine,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    ReasonCode,
    RecipeSpec,
    RotateDraw,
    SplitAssignment,
    Task,
    TransformedFile,
    VertexVisibility,
    augmentation_matrix,
    horizontal_flip,
    mask_area,
    mask_bitmap,
    mask_from_bitmap,
    mask_rotated_once,
    mask_transformed,
    obb_corners,
    rasterize_polygon,
    rotate_degrees,
    rotation,
    rotation_about_centre,
    sample_plan,
    sample_step,
    transform_manifest,
    translation,
    variant_seed,
    vertical_flip,
)
from visionset.kernel.domain.preprocessing_transform import _ring_area
from visionset.kernel.errors import PreprocessingStepUnsupportedGeometry

WIDTH, HEIGHT = 200, 100
ROOT3 = math.sqrt(3.0)


def _asset(*geometries: Geometry, width: int = WIDTH, height: int = HEIGHT) -> ManifestAsset:
    three_d = any(GeometryType(one.type) in THREE_D for one in geometries)
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash="ab" * 32,
        uri="/img/ab.png",
        width=width,
        height=height,
        calibration=calibration(width=width, height=height) if three_d else None,
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4(),
                label_class="thing",
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for geometry in geometries
        ),
    )


def _rotate(max_degrees: float = 15.0) -> AugmentStep:
    return AugmentStep(op=AugmentOp.ROTATE, params={"max_degrees": max_degrees})


def _spec(*steps: AugmentStep, variants: int = 1) -> RecipeSpec:
    return RecipeSpec(target=None, steps=steps, variants_per_asset=variants)


def _variant(
    asset: ManifestAsset, *steps: AugmentStep, showcase: bool = True, variants: int = 1
) -> tuple[TransformedFile, ...]:
    manifest = Manifest(schema_version=1, assets=(asset,))
    folds = SplitAssignment(train=(asset.asset_id,))
    files = transform_manifest(manifest, _spec(*steps, variants=variants), folds, showcase=showcase)
    return tuple(one for one in files.files if one.variant > 0)


def _turned(asset: ManifestAsset, degrees: float) -> TransformedFile:
    (file,) = _variant(asset, _rotate(degrees))
    return file


def _geometry(file: TransformedFile) -> Geometry:
    (annotation,) = file.annotations
    return annotation.geometry


# --- the affine arithmetic -----------------------------------------------------


def test_a_turn_is_counter_clockwise_on_screen_about_its_centre() -> None:
    turn = rotation(90.0, about=(10.0, 10.0))
    x, y = turn((20.0, 10.0))
    assert (x, y) == pytest.approx((10.0, 0.0))
    assert turn((10.0, 10.0)) == pytest.approx((10.0, 10.0))


@pytest.mark.parametrize(("width", "height"), [(200, 100), (7, 5), (8, 8), (9, 4)])
def test_the_image_centre_is_fixed_whatever_the_parity(width: int, height: int) -> None:
    turn = rotation_about_centre(width, height, 33.0)
    assert turn((width / 2, height / 2)) == pytest.approx((width / 2, height / 2))


def test_a_map_composes_and_inverts() -> None:
    turn = rotation(17.0, about=(3.0, -2.0)).then(translation(5.0, 1.5))
    point = (12.25, -7.5)
    assert turn.inverse()(turn(point)) == pytest.approx(point)
    assert turn.then(turn.inverse()).coefficients() == pytest.approx(IDENTITY.coefficients())
    assert turn.determinant == pytest.approx(1.0)


def test_a_singular_map_has_no_inverse() -> None:
    with pytest.raises(ValueError, match="singular"):
        Affine(1.0, 2.0, 0.0, 2.0, 4.0, 0.0).inverse()


def test_the_flips_mirror_about_the_canvas_and_undo_themselves() -> None:
    assert horizontal_flip(200.0)((30.0, 40.0)) == (170.0, 40.0)
    assert vertical_flip(100.0)((30.0, 40.0)) == (30.0, 60.0)
    assert vertical_flip(100.0).then(vertical_flip(100.0)) == IDENTITY


# --- draws -----------------------------------------------------------------------


def test_rotate_draws_within_its_bound_never_zero_and_both_ways() -> None:
    step = _rotate(10.0)
    angles = [rotate_degrees(step, variant_seed("r" * 64, "c" * 64, k)) for k in range(1, 400)]
    assert all(0.0 < abs(angle) <= 10.0 for angle in angles)
    assert any(angle > 0 for angle in angles) and any(angle < 0 for angle in angles)


def test_rotate_defaults_to_fifteen_degrees_and_the_showcase_draws_the_bound() -> None:
    assert rotate_degrees(AugmentStep(op=AugmentOp.ROTATE), SHOWCASE_SEED) == 15.0
    assert rotate_degrees(_rotate(40.0), SHOWCASE_SEED) == 40.0


def test_a_rotate_draw_is_deterministic_and_its_own() -> None:
    seed = variant_seed("r" * 64, "c" * 64, 3)
    step = _rotate(30.0)
    assert sample_step(step, seed) == sample_step(step, seed)
    spec = _spec(AugmentStep(op=AugmentOp.HFLIP), step)
    plan = sample_plan(spec, content_hash="c" * 64, variant=1)
    assert plan == sample_plan(spec, content_hash="c" * 64, variant=1)
    assert plan.draw_for(step) == RotateDraw(degrees=rotate_degrees(step, plan.seed()))


@pytest.mark.parametrize("degrees", [0.0, 45.5, -46.0, float("nan")])
def test_a_rotate_draw_refuses_no_turn_or_a_turn_past_the_bound(degrees: float) -> None:
    with pytest.raises(ValueError):
        RotateDraw(degrees=degrees)


def test_only_a_version_two_rotate_carries_a_fill_and_version_one_serializes_as_it_did() -> None:
    seed = variant_seed("r" * 64, "c" * 64, 3)
    first = sample_step(_rotate(30.0), seed)
    assert set(first.model_dump(mode="json")) == {"op", "version", "degrees"}
    for params, fill in (({}, 0), ({"fill": 114}, 114)):
        step = AugmentStep(op=AugmentOp.ROTATE, version=2, params=params)
        draw = sample_step(step, seed)
        assert draw == RotateDraw(version=2, degrees=rotate_degrees(step, seed), fill=fill)
        assert RotateDraw.model_validate_json(draw.model_dump_json()) == draw
    with pytest.raises(ValueError, match="no parameter 'fill'"):
        AugmentStep(op=AugmentOp.ROTATE, params={"fill": 114})


@pytest.mark.parametrize(
    "geometry",
    [
        BboxGeometry(x=5.0, y=5.0, width=60.0, height=40.0),
        rasterize_polygon(
            PolygonGeometry(points=[(0.0, 0.0), (200.0, 0.0), (200.0, 100.0), (0.0, 100.0)]),
            height=100,
            width=200,
        ),
    ],
    ids=["bbox", "mask"],
)
def test_a_rotate_fill_reaches_no_label(geometry: Geometry) -> None:
    def turned(fill: int) -> object:
        step = AugmentStep(
            op=AugmentOp.ROTATE, version=2, params={"max_degrees": 30.0, "fill": fill}
        )
        return _geometry(_variant(_asset(geometry), step, showcase=True)[0])

    assert turned(0) == turned(255)
    if isinstance(geometry, MaskGeometry):
        result = turned(255)
        assert isinstance(result, MaskGeometry)
        assert mask_bitmap(result)[0] == 0


@pytest.mark.parametrize("max_degrees", [0.0, -1.0, 45.1, 5e-324, 0.009])
def test_max_degrees_is_bounded(max_degrees: float) -> None:
    with pytest.raises(ValueError, match="max_degrees"):
        _rotate(max_degrees)


# --- boxes ------------------------------------------------------------------------


def test_a_centred_box_turned_45_degrees_is_refitted_by_hand() -> None:
    box = BboxGeometry(x=90.0, y=40.0, width=20.0, height=20.0)
    file = _turned(_asset(box), 45.0)
    half = 10.0 * math.sqrt(2.0)
    turned = _geometry(file)
    assert isinstance(turned, BboxGeometry)
    assert (turned.x, turned.y, turned.width, turned.height) == pytest.approx(
        (100.0 - half, 50.0 - half, 2 * half, 2 * half)
    )
    assert file.augment_losses == ()


def test_an_off_centre_box_turned_30_degrees_is_refitted_by_hand() -> None:
    """Corners at dx 20..40, dy -10..0 from the centre; c = √3/2, s = 1/2."""
    box = BboxGeometry(x=120.0, y=40.0, width=20.0, height=10.0)
    turned = _geometry(_turned(_asset(box), 30.0))
    assert isinstance(turned, BboxGeometry)
    assert (turned.x, turned.y, turned.width, turned.height) == pytest.approx(
        (95.0 + 10.0 * ROOT3, 30.0 - 5.0 * ROOT3, 5.0 + 10.0 * ROOT3, 10.0 + 5.0 * ROOT3)
    )


def test_a_box_touching_the_corner_is_clipped_to_the_canvas_and_counted() -> None:
    box = BboxGeometry(x=0.0, y=0.0, width=40.0, height=20.0)
    asset = _asset(box)
    file = _turned(asset, 10.0)
    turned = _geometry(file)
    assert isinstance(turned, BboxGeometry)
    assert turned.x >= 0.0 and turned.y >= 0.0
    assert turned.x + turned.width <= WIDTH and turned.y + turned.height <= HEIGHT
    ((loss),) = file.augment_losses
    assert (loss.annotation_id, loss.op, loss.dropped) == (
        asset.annotations[0].id,
        AugmentOp.ROTATE,
        False,
    )


def test_a_box_turned_wholly_off_the_canvas_is_dropped_and_counted() -> None:
    """At 45 degrees the far corner of a 200×100 canvas sweeps out past every edge."""
    box = BboxGeometry(x=196.0, y=0.0, width=4.0, height=4.0)
    asset = _asset(box)
    (file,) = _variant(asset, _rotate(45.0))
    assert file.annotations == ()
    ((loss),) = file.augment_losses
    assert loss.dropped and loss.annotation_id == asset.annotations[0].id


def test_a_one_pixel_box_at_the_centre_survives_with_positive_area() -> None:
    box = BboxGeometry(x=100.0, y=50.0, width=1.0, height=1.0)
    turned = _geometry(_turned(_asset(box), 30.0))
    assert isinstance(turned, BboxGeometry)
    assert turned.width == pytest.approx((ROOT3 + 1) / 2)
    assert turned.height == pytest.approx((ROOT3 + 1) / 2)


def test_an_angle_near_zero_leaves_an_inner_box_where_it_was() -> None:
    box = BboxGeometry(x=20.0, y=30.0, width=40.0, height=10.0)
    file = _turned(_asset(box), 0.01)
    turned = _geometry(file)
    assert isinstance(turned, BboxGeometry)
    assert (turned.x, turned.y, turned.width, turned.height) == pytest.approx(
        (20, 30, 40, 10), abs=0.05
    )
    assert file.augment_losses == ()


# --- rotated boxes, polygons, keypoints, masks -----------------------------------------


def test_a_rotated_box_turns_exactly_and_its_angle_accumulates() -> None:
    obb = ObbGeometry(cx=100.0, cy=50.0, width=20.0, height=10.0, angle=0.1)
    turned = _geometry(_turned(_asset(obb), 30.0))
    assert isinstance(turned, ObbGeometry)
    assert (turned.cx, turned.cy) == pytest.approx((100.0, 50.0))
    assert (turned.width, turned.height) == (20.0, 10.0)
    assert turned.angle == pytest.approx(0.1 - math.pi / 6)


def test_a_rotated_box_at_the_edge_is_dropped_whole() -> None:
    obb = ObbGeometry(cx=10.0, cy=50.0, width=20.0, height=10.0, angle=0.0)
    asset = _asset(obb)
    file = _turned(asset, 5.0)
    assert file.annotations == ()
    assert [loss.dropped for loss in file.augment_losses] == [True]


def _u_shape() -> PolygonGeometry:
    """Two prongs on the canvas joined by a base just below its bottom edge."""
    return PolygonGeometry(
        points=[
            (10.0, 40.0),
            (20.0, 40.0),
            (20.0, 102.0),
            (40.0, 102.0),
            (40.0, 40.0),
            (80.0, 40.0),
            (80.0, 105.0),
            (10.0, 105.0),
        ]
    )


def test_a_polygon_cut_into_pieces_keeps_its_largest_and_counts_the_cut() -> None:
    file = _turned(_asset(_u_shape()), 0.01)
    turned = _geometry(file)
    assert isinstance(turned, PolygonGeometry)
    assert abs(_ring_area(turned.points)) == pytest.approx(40.0 * 60.0, rel=1e-3)
    assert all(40.0 - 0.1 <= x <= 80.0 + 0.1 for x, _ in turned.points)
    assert [loss.dropped for loss in file.augment_losses] == [False]


def test_a_polygon_turned_on_the_canvas_moves_every_vertex() -> None:
    polygon = PolygonGeometry(points=[(90.0, 40.0), (110.0, 40.0), (100.0, 60.0)])
    turned = _geometry(_turned(_asset(polygon), 30.0))
    turn = rotation_about_centre(WIDTH, HEIGHT, 30.0)
    assert isinstance(turned, PolygonGeometry)
    expected = [turn(point) for point in polygon.points]
    assert [value for point in turned.points for value in point] == pytest.approx(
        [value for point in expected for value in point]
    )


def test_keypoints_carried_off_the_canvas_drop_the_annotation_but_unlabeled_ones_do_not() -> None:
    inside = KeypointsGeometry(points=[(100.0, 50.0), (110.0, 55.0)])
    corner = KeypointsGeometry(points=[(100.0, 50.0), (0.0, 0.0)])
    unlabeled = KeypointsGeometry(
        points=[(100.0, 50.0), (0.0, 0.0)],
        visibility=(VertexVisibility.VISIBLE, VertexVisibility.UNLABELED),
    )
    asset = _asset(inside, corner, unlabeled)
    file = _turned(asset, 20.0)
    kept = {annotation.id.split("-aug")[0] for annotation in file.annotations}

    def id_of(geometry: Geometry) -> str:
        (match,) = [str(one.id) for one in asset.annotations if one.geometry == geometry]
        return match

    assert kept == {id_of(inside), id_of(unlabeled)}
    assert [str(loss.annotation_id) for loss in file.augment_losses] == [id_of(corner)]
    for annotation in file.annotations:
        assert isinstance(annotation.geometry, KeypointsGeometry)
        assert all(0 <= x <= WIDTH and 0 <= y <= HEIGHT for x, y in annotation.geometry.points)


def _square_mask(width: int, height: int, x0: int, y0: int, x1: int, y1: int) -> MaskGeometry:
    bitmap = bytearray(width * height)
    for x in range(x0, x1):
        for y in range(y0, y1):
            bitmap[x * height + y] = 1
    return mask_from_bitmap(bitmap, height=height, width=width)


@pytest.mark.parametrize(("width", "height"), [(9, 9), (10, 10), (13, 13)])
def test_the_mask_arithmetic_turns_a_quarter_exactly_like_the_quarter_turn(
    width: int, height: int
) -> None:
    rng = random.Random(width)
    bitmap = bytearray(rng.randint(0, 1) for _ in range(width * height))
    mask = mask_from_bitmap(bitmap, height=height, width=width)
    turned = mask_transformed(mask, rotation_about_centre(width, height, 90.0))
    assert turned == mask_rotated_once(mask)


def test_a_mask_turns_nearest_neighbour_and_the_corners_fill_with_background() -> None:
    mask = _square_mask(WIDTH, HEIGHT, 0, 0, WIDTH, HEIGHT)
    file = _turned(_asset(mask), 20.0)
    turned = _geometry(file)
    assert isinstance(turned, MaskGeometry)
    assert turned.size == (HEIGHT, WIDTH)
    bitmap = mask_bitmap(turned)
    assert bitmap[0] == 0 and bitmap[WIDTH * HEIGHT - 1] == 0
    assert bitmap[100 * HEIGHT + 50] == 1
    assert [loss.dropped for loss in file.augment_losses] == [False]


def test_a_mask_inside_the_canvas_is_not_counted_as_cut() -> None:
    mask = _square_mask(WIDTH, HEIGHT, 95, 45, 105, 55)
    file = _turned(_asset(mask), 30.0)
    turned = _geometry(file)
    assert isinstance(turned, MaskGeometry)
    assert mask_area(turned) == pytest.approx(100, abs=12)
    assert file.augment_losses == ()


def test_a_mask_turned_off_the_canvas_is_dropped() -> None:
    mask = _square_mask(WIDTH, HEIGHT, 196, 0, 200, 4)
    file = _turned(_asset(mask), 45.0)
    assert file.annotations == ()
    assert [loss.dropped for loss in file.augment_losses] == [True]


def test_a_classification_passes_untouched() -> None:
    file = _turned(_asset(ClassificationGeometry()), 45.0)
    assert _geometry(file) == ClassificationGeometry()


# --- refusals ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "geometry",
    [
        PolylineGeometry(points=[(1.0, 1.0), (50.0, 20.0)]),
        Cuboid3DGeometry(center=(0.0, 1.0, 9.0), size=(4.0, 2.0, 1.5), yaw=0.2),
    ],
)
def test_rotate_refuses_a_path_and_every_3d_label(geometry: Geometry) -> None:
    with pytest.raises(PreprocessingStepUnsupportedGeometry, match="'rotate' step"):
        _variant(_asset(geometry), _rotate())


def test_vflip_refuses_3d_and_moves_a_path() -> None:
    cuboid = Cuboid3DGeometry(center=(0.0, 1.0, 9.0), size=(4.0, 2.0, 1.5), yaw=0.2)
    with pytest.raises(PreprocessingStepUnsupportedGeometry, match="'vflip' step"):
        _variant(_asset(cuboid), AugmentStep(op=AugmentOp.VFLIP))
    path = PolylineGeometry(points=[(1.0, 1.0), (50.0, 20.0)])
    flipped = _geometry(_variant(_asset(path), AugmentStep(op=AugmentOp.VFLIP))[0])
    assert isinstance(flipped, PolylineGeometry)
    assert flipped.points == [(1.0, 99.0), (50.0, 80.0)]


def test_the_resolver_refuses_lanes_and_pose_and_asks_consent_for_the_rest() -> None:
    cells = {
        (cell.kind.value, cell.op): cell
        for cell in augmentation_matrix(frozenset({Task.POSE}))
        if cell.op in {"rotate", "vflip"}
    }
    assert cells[("lane", "rotate")].reasons[0] is ReasonCode.GEOMETRY_UNSUPPORTED
    assert ReasonCode.TASK_UNSUPPORTED in cells[("keypoints", "rotate")].reasons
    assert ReasonCode.TASK_UNSUPPORTED in cells[("keypoints", "vflip")].reasons
    assert ReasonCode.LOSS_REQUIRES_CONSENT not in cells[("bbox", "vflip")].reasons


# --- vflip ------------------------------------------------------------------------------


def _flip_twice(asset: ManifestAsset) -> list[Geometry]:
    vflip = AugmentStep(op=AugmentOp.VFLIP)
    manifest = Manifest(schema_version=1, assets=(asset,))
    folds = SplitAssignment(train=(asset.asset_id,))
    once = transform_manifest(manifest, _spec(vflip), folds).files[1]
    again = asset.model_copy(
        update={
            "annotations": tuple(
                one.model_copy(update={"geometry": flipped.geometry})
                for one, flipped in zip(asset.annotations, once.annotations, strict=True)
            )
        }
    )
    twice = transform_manifest(
        Manifest(schema_version=1, assets=(again,)), _spec(vflip), folds
    ).files[1]
    return [one.geometry for one in twice.annotations]


def test_vflip_is_an_involution_on_every_pixel_geometry() -> None:
    geometries: list[Geometry] = [
        BboxGeometry(x=4.5, y=3.25, width=12.5, height=9.0),
        ObbGeometry(cx=20.0, cy=14.0, width=16.0, height=6.0, angle=0.25),
        PolygonGeometry(points=[(2.0, 2.0), (30.0, 5.5), (12.0, 27.0)]),
        PolylineGeometry(points=[(1.0, 1.0), (20.0, 15.0)]),
        KeypointsGeometry(points=[(3.0, 4.0)]),
        _square_mask(WIDTH, HEIGHT, 3, 2, 17, 11),
        ClassificationGeometry(),
    ]
    asset = _asset(*geometries)
    assert _flip_twice(asset) == [one.geometry for one in asset.annotations]


def test_vflip_mirrors_a_box_top_to_bottom_and_negates_a_rotated_boxs_angle() -> None:
    box = BboxGeometry(x=4.0, y=10.0, width=12.0, height=20.0)
    flipped = _geometry(_variant(_asset(box), AugmentStep(op=AugmentOp.VFLIP))[0])
    assert flipped == BboxGeometry(x=4.0, y=70.0, width=12.0, height=20.0)
    obb = ObbGeometry(cx=20.0, cy=14.0, width=16.0, height=6.0, angle=0.3)
    flipped_obb = _geometry(_variant(_asset(obb), AugmentStep(op=AugmentOp.VFLIP))[0])
    assert isinstance(flipped_obb, ObbGeometry)
    assert (flipped_obb.cy, flipped_obb.angle) == pytest.approx((86.0, -0.3))


# --- folds, determinism, and validity under every draw ------------------------------------


def test_base_and_non_train_files_are_exactly_what_a_recipe_without_rotate_writes() -> None:
    train = _asset(BboxGeometry(x=0.0, y=0.0, width=40.0, height=20.0))
    val = _asset(BboxGeometry(x=10.0, y=10.0, width=10.0, height=10.0))
    manifest = Manifest(schema_version=1, assets=(train, val))
    folds = SplitAssignment(train=(train.asset_id,), val=(val.asset_id,))
    rotated = transform_manifest(manifest, _spec(_rotate(45.0), variants=3), folds)
    plain = transform_manifest(manifest, RecipeSpec(target=None, steps=()), folds)
    assert [one for one in rotated.files if one.variant == 0] == list(plain.files)
    assert {(one.asset_id, one.fold) for one in rotated.files if one.variant > 0} == {
        (train.asset_id, "train")
    }


def test_the_same_recipe_over_the_same_manifest_draws_the_same_view() -> None:
    asset = _asset(BboxGeometry(x=0.0, y=0.0, width=40.0, height=20.0), _u_shape())
    first = _variant(asset, _rotate(45.0), showcase=False, variants=4)
    second = _variant(asset, _rotate(45.0), showcase=False, variants=4)
    assert first == second


def _random_label(rng: random.Random) -> Geometry:
    kind = rng.choice(["bbox", "obb", "polygon", "keypoints"])
    x, y = rng.uniform(-10, WIDTH + 10), rng.uniform(-10, HEIGHT + 10)
    if kind == "bbox":
        return BboxGeometry(x=x, y=y, width=rng.uniform(0.5, 80), height=rng.uniform(0.5, 60))
    if kind == "obb":
        return ObbGeometry(
            cx=x, cy=y, width=rng.uniform(1, 60), height=rng.uniform(1, 40), angle=rng.random()
        )
    if kind == "polygon":
        return PolygonGeometry(
            points=[
                (
                    x + 30 * math.cos(t) * rng.uniform(0.3, 1),
                    y + 30 * math.sin(t) * rng.uniform(0.3, 1),
                )
                for t in sorted(rng.uniform(0, 2 * math.pi) for _ in range(7))
            ]
        )
    return KeypointsGeometry(points=[(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT))])


@pytest.mark.parametrize(("width", "height"), [(200, 100), (101, 63)])
def test_no_draw_ever_emits_a_label_off_the_canvas_or_without_area(width: int, height: int) -> None:
    for rng in map(random.Random, range(12)):
        asset = _asset(*(_random_label(rng) for _ in range(25)), width=width, height=height)
        files = _variant(asset, _rotate(45.0), showcase=False, variants=6)
        for file in files:
            assert len(file.annotations) + sum(loss.dropped for loss in file.augment_losses) == 25
            for annotation in file.annotations:
                geometry = annotation.geometry
                if isinstance(geometry, BboxGeometry):
                    assert geometry.width > 0 and geometry.height > 0
                    assert geometry.x >= 0 and geometry.x + geometry.width <= width
                    assert geometry.y >= 0 and geometry.y + geometry.height <= height
                elif isinstance(geometry, ObbGeometry):
                    for x, y in obb_corners(geometry):
                        assert -1e-9 <= x <= width + 1e-9 and -1e-9 <= y <= height + 1e-9
                elif isinstance(geometry, PolygonGeometry):
                    assert len(geometry.points) >= 3
                    assert abs(_ring_area(geometry.points)) > 0
                    assert all(0 <= x <= width and 0 <= y <= height for x, y in geometry.points)
                elif isinstance(geometry, KeypointsGeometry):
                    assert all(0 <= x <= width and 0 <= y <= height for x, y in geometry.points)


def test_the_view_counts_what_rotate_cut() -> None:
    asset = _asset(
        BboxGeometry(x=196.0, y=0.0, width=4.0, height=4.0),
        BboxGeometry(x=0.0, y=0.0, width=40.0, height=20.0),
        BboxGeometry(x=90.0, y=40.0, width=20.0, height=20.0),
    )
    manifest = Manifest(schema_version=1, assets=(asset,))
    folds = SplitAssignment(train=(asset.asset_id,))
    view = transform_manifest(manifest, _spec(_rotate(45.0)), folds, showcase=True)
    assert (view.augment_dropped_count, view.augment_clipped_count) == (1, 1)
    assert (view.dropped_count, view.clipped_count) == (0, 0)


def test_a_variant_without_coordinates_needs_no_size() -> None:
    asset = _asset(ClassificationGeometry()).model_copy(update={"width": None, "height": None})
    (file,) = _variant(asset, _rotate(), AugmentStep(op=AugmentOp.VFLIP))
    assert (file.width, file.height) == (None, None)


def test_every_pixel_geometry_is_declared_or_refused_for_rotate() -> None:
    declared = AugmentStep(op=AugmentOp.ROTATE).supported_geometries
    assert GeometryType.POLYLINE not in declared
    assert GeometryType.KEYPOINTS in declared and GeometryType.MASK in declared


def test_the_smallest_max_degrees_still_draws_a_turn() -> None:
    step = _rotate(0.01)
    angles = [rotate_degrees(step, variant_seed("r" * 64, "c" * 64, k)) for k in range(1, 50)]
    assert all(0.0 < abs(angle) <= 0.01 for angle in angles)
    assert all(
        isinstance(sample_step(step, variant_seed("r" * 64, "c" * 64, k)), RotateDraw)
        for k in range(1, 5)
    )


@pytest.mark.parametrize(
    ("pixel", "degrees"), [((60, 30), 25.0), ((60, 30), 30.0), ((130, 70), 45.0)]
)
def test_a_one_pixel_mask_on_the_canvas_is_kept_whole_and_not_counted(
    pixel: tuple[int, int], degrees: float
) -> None:
    """Nearest-neighbour resampling can miss a lone pixel; the turn has cut nothing."""
    mask = _square_mask(WIDTH, HEIGHT, pixel[0], pixel[1], pixel[0] + 1, pixel[1] + 1)
    file = _turned(_asset(mask), degrees)
    turned = _geometry(file)
    assert isinstance(turned, MaskGeometry)
    assert mask_area(turned) >= 1
    assert file.augment_losses == ()


def test_a_mask_is_dropped_only_by_the_share_of_its_pixels_the_turn_carries_off() -> None:
    """A 4×4 block in the far corner: at 45 degrees every pixel centre leaves the canvas."""
    mask = _square_mask(WIDTH, HEIGHT, 196, 0, 200, 4)
    assert [loss.dropped for loss in _turned(_asset(mask), 45.0).augment_losses] == [True]
