"""``translate``, ``zoom``, ``shear`` and the crops: one affine map, labels and masks through it.

The asset is 200×100 unless a test says otherwise, so a square-pixel bug in a
non-square frame shows. A preview's showcase plan draws each step at its
declared strength, which is how a test chooses its map.
"""

from __future__ import annotations

import math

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
    Geometry,
    GeometryType,
    KeypointsGeometry,
    LabelKind,
    Manifest,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    RandomResizedCropDraw,
    ReasonCode,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    SplitAssignment,
    Task,
    TransformedFile,
    VertexVisibility,
    crop_rect,
    mask_area,
    mask_bitmap,
    mask_from_bitmap,
    resolve_augmentation,
    sample_step,
    scaling,
    shearing,
    spatial_map,
    transform_manifest,
    variant_seed,
)
from visionset.kernel.errors import PreprocessingStepUnsupportedGeometry


def _step(op: AugmentOp, **params: float | int) -> AugmentStep:
    return AugmentStep(op=op, params=params)


def _only(
    geometry: Geometry, *steps: AugmentStep, width: int = WIDTH, height: int = HEIGHT
) -> TransformedFile:
    (file,) = _variant(_asset(geometry, width=width, height=height), *steps)
    return file


# --- the arithmetic --------------------------------------------------------------------


def test_a_scale_and_a_shear_fix_the_point_they_are_about_and_invert() -> None:
    zoom = scaling(2.0, 3.0, about=(10.0, 5.0))
    assert zoom((10.0, 5.0)) == (10.0, 5.0)
    assert zoom((11.0, 6.0)) == (12.0, 8.0)
    lean = shearing(45.0, "horizontal", about=(100.0, 50.0))
    assert lean((100.0, 50.0)) == (100.0, 50.0)
    assert lean((100.0, 60.0)) == pytest.approx((110.0, 60.0))
    upright = shearing(45.0, "vertical", about=(100.0, 50.0))
    assert upright((110.0, 50.0)) == pytest.approx((110.0, 60.0))
    for one in (zoom, lean, upright):
        back = one.then(one.inverse())
        assert back((3.0, 4.0)) == pytest.approx((3.0, 4.0))


# --- translate -------------------------------------------------------------------------


def test_a_move_is_whole_pixels_on_each_axis_of_a_non_square_frame() -> None:
    box = BboxGeometry(x=10.0, y=10.0, width=20.0, height=20.0)
    file = _only(box, _step(AugmentOp.TRANSLATE, max_translate=0.25))
    # A quarter of 200 is 50 across and a quarter of 100 is 25 down.
    assert _geometry(file) == BboxGeometry(x=60.0, y=35.0, width=20.0, height=20.0)
    assert (file.width, file.height) == (WIDTH, HEIGHT)
    assert file.augment_losses == ()


def test_a_box_moved_to_exactly_half_on_the_canvas_is_kept_and_counted_as_cut() -> None:
    box = BboxGeometry(x=130.0, y=10.0, width=40.0, height=20.0)
    file = _only(box, _step(AugmentOp.TRANSLATE, max_translate=0.25))
    assert _geometry(file) == BboxGeometry(x=180.0, y=35.0, width=20.0, height=20.0)
    (loss,) = file.augment_losses
    assert loss.dropped is False


def test_a_box_moved_past_half_off_the_canvas_is_dropped_and_counted() -> None:
    box = BboxGeometry(x=131.0, y=10.0, width=40.0, height=20.0)
    file = _only(box, _step(AugmentOp.TRANSLATE, max_translate=0.25))
    assert file.annotations == ()
    (loss,) = file.augment_losses
    assert loss.dropped is True


def test_a_moved_mask_is_the_same_pixels_shifted_exactly() -> None:
    bitmap = bytearray(40 * 30)
    for x, y in ((0, 0), (5, 7), (9, 3)):
        bitmap[x * 30 + y] = 1
    mask = mask_from_bitmap(bitmap, height=30, width=40)
    file = _only(mask, _step(AugmentOp.TRANSLATE, max_translate=0.25), width=40, height=30)
    moved = _geometry(file)
    assert isinstance(moved, MaskGeometry)
    lit = {divmod(index, 30) for index, value in enumerate(mask_bitmap(moved)) if value}
    # A quarter of 40 is 10 across; a quarter of 30 is 7.5, which rounds to 8.
    assert lit == {(10, 8), (15, 15), (19, 11)}


# --- zoom ------------------------------------------------------------------------------


def test_a_zoom_scales_a_rotated_box_about_the_centre_and_keeps_its_angle() -> None:
    obb = ObbGeometry(cx=110.0, cy=50.0, width=20.0, height=10.0, angle=0.3)
    file = _only(obb, _step(AugmentOp.ZOOM, max_zoom=0.5))
    assert _geometry(file) == ObbGeometry(cx=115.0, cy=50.0, width=30.0, height=15.0, angle=0.3)


def test_a_zoom_that_carries_a_rotated_box_corner_off_the_canvas_drops_it() -> None:
    obb = ObbGeometry(cx=170.0, cy=50.0, width=20.0, height=10.0, angle=0.0)
    file = _only(obb, _step(AugmentOp.ZOOM, max_zoom=0.5))
    assert file.annotations == ()
    assert [loss.dropped for loss in file.augment_losses] == [True]


def test_a_zoom_keeps_a_lanes_point_order_and_drops_a_lane_it_cuts() -> None:
    lane = PolylineGeometry(points=[(100.0, 80.0), (90.0, 60.0), (95.0, 30.0)])
    moved = _geometry(_only(lane, _step(AugmentOp.ZOOM, max_zoom=0.5)))
    assert isinstance(moved, PolylineGeometry)
    assert moved.points == [(100.0, 95.0), (85.0, 65.0), (92.5, 20.0)]
    edge = PolylineGeometry(points=[(100.0, 99.0), (100.0, 50.0)])
    file = _only(edge, _step(AugmentOp.ZOOM, max_zoom=0.5))
    assert file.annotations == ()
    assert [loss.dropped for loss in file.augment_losses] == [True]


def test_keypoints_keep_every_visibility_and_only_a_point_with_a_position_can_drop_them() -> None:
    seen = KeypointsGeometry(
        points=[(100.0, 50.0), (0.0, 0.0), (120.0, 40.0)],
        visibility=[
            VertexVisibility.VISIBLE,
            VertexVisibility.UNLABELED,
            VertexVisibility.OCCLUDED,
        ],
    )
    moved = _geometry(_only(seen, _step(AugmentOp.ZOOM, max_zoom=0.5)))
    assert isinstance(moved, KeypointsGeometry)
    assert moved.visibility == seen.visibility
    assert moved.points[0] == (100.0, 50.0)
    assert moved.points[2] == (130.0, 35.0)
    off = seen.model_copy(update={"points": [(100.0, 50.0), (0.0, 0.0), (190.0, 40.0)]})
    file = _only(off, _step(AugmentOp.ZOOM, max_zoom=0.5))
    assert file.annotations == ()


# --- shear -----------------------------------------------------------------------------


def test_a_shear_refits_a_box_to_its_leaning_corners() -> None:
    box = BboxGeometry(x=90.0, y=40.0, width=20.0, height=20.0)
    file = _only(box, _step(AugmentOp.SHEAR, max_shear=30.0))
    lean = math.tan(math.radians(30.0)) * 10.0
    moved = _geometry(file)
    assert isinstance(moved, BboxGeometry)
    assert (moved.x, moved.width) == pytest.approx((90.0 - lean, 20.0 + 2 * lean))
    assert (moved.y, moved.height) == (40.0, 20.0)


def test_a_shear_refuses_a_rotated_box_a_parallelogram_cannot_be() -> None:
    obb = ObbGeometry(cx=100.0, cy=50.0, width=20.0, height=10.0, angle=0.3)
    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        _variant(_asset(obb), _step(AugmentOp.SHEAR))
    assert (caught.value.step, caught.value.geometry) == ("shear", "obb")


# --- crops -----------------------------------------------------------------------------


def test_a_random_crop_is_the_window_and_moves_labels_into_it() -> None:
    box = BboxGeometry(x=60.0, y=30.0, width=20.0, height=10.0)
    file = _only(box, _step(AugmentOp.RANDOM_CROP, min_size=0.5))
    # The showcase window is the centred half: columns 50..150, rows 25..75.
    assert (file.width, file.height) == (100, 50)
    assert _geometry(file) == BboxGeometry(x=10.0, y=5.0, width=20.0, height=10.0)


def test_a_seeded_crop_window_always_lies_on_the_canvas_and_names_the_variant_size() -> None:
    step = _step(AugmentOp.RANDOM_CROP, min_size=0.1)
    for k in range(1, 200):
        draw = sample_step(step, variant_seed("r", "c", k))
        left, top, right, bottom = crop_rect(draw.window, 37, 23)  # type: ignore[union-attr]
        assert 0 <= left < right <= 37 and 0 <= top < bottom <= 23
        mapped = spatial_map(draw, 37, 23)  # type: ignore[arg-type]
        assert (mapped.width, mapped.height) == (right - left, bottom - top)


def test_a_crop_refuses_an_image_level_tag_rather_than_claim_it_survives() -> None:
    for op in (AugmentOp.RANDOM_CROP, AugmentOp.RANDOM_RESIZED_CROP):
        with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
            _variant(_asset(ClassificationGeometry()), _step(op))
        assert caught.value.geometry == "classification_tag"


def test_a_resized_crop_that_never_fits_falls_back_to_a_centred_window_of_its_first_area() -> None:
    step = _step(AugmentOp.RANDOM_RESIZED_CROP, min_area=0.95, max_aspect=2.0)
    draws = [sample_step(step, variant_seed("r", "c", k)) for k in range(1, 300)]
    assert all(isinstance(one, RandomResizedCropDraw) for one in draws)
    for draw in draws:
        window = draw.window  # type: ignore[union-attr]
        assert window.x + window.width <= 1.0 + 1e-12
        assert window.y + window.height <= 1.0 + 1e-12
    fallen = [one for one in draws if one.fallback]  # type: ignore[union-attr]
    assert fallen and len(fallen) < len(draws)
    for draw in fallen:
        window = draw.window  # type: ignore[union-attr]
        assert window.width == window.height >= math.sqrt(0.95)
        assert window.x == pytest.approx((1.0 - window.width) / 2)


def test_a_resized_crop_scales_the_window_back_to_the_canvas() -> None:
    polygon = PolygonGeometry(points=[(90.0, 40.0), (110.0, 40.0), (100.0, 60.0)])
    file = _only(polygon, _step(AugmentOp.RANDOM_RESIZED_CROP, min_area=0.25))
    # The showcase window is the centred half of each side, doubled back.
    assert (file.width, file.height) == (WIDTH, HEIGHT)
    assert _geometry(file) == PolygonGeometry(points=[(80.0, 30.0), (120.0, 30.0), (100.0, 70.0)])
    obb = ObbGeometry(cx=100.0, cy=50.0, width=4.0, height=2.0, angle=0.0)
    with pytest.raises(PreprocessingStepUnsupportedGeometry):
        _variant(_asset(obb), _step(AugmentOp.RANDOM_RESIZED_CROP))


# --- masks keep one label's pixels, and two labels never share one -----------------------


@pytest.mark.parametrize(
    "step",
    [
        _step(AugmentOp.ZOOM, max_zoom=0.37),
        _step(AugmentOp.SHEAR, max_shear=23.0),
        _step(AugmentOp.RANDOM_RESIZED_CROP, min_area=0.4, max_aspect=1.7),
        _step(AugmentOp.TRANSLATE, max_translate=0.13),
    ],
    ids=lambda step: step.op.value,
)
def test_two_disjoint_masks_stay_disjoint_and_binary(step: AugmentStep) -> None:
    left, right = bytearray(40 * 30), bytearray(40 * 30)
    for x in range(8, 30):
        for y in range(5, 25):
            (left if x < 19 else right)[x * 30 + y] = 1
    masks = [mask_from_bitmap(one, height=30, width=40) for one in (left, right)]
    asset = _asset(*masks, width=40, height=30)
    for k in range(1, 6):
        files = transform_manifest(
            Manifest(schema_version=1, assets=(asset,)),
            RecipeSpec(target=None, steps=(step,), variants_per_asset=k),
            SplitAssignment(train=(asset.asset_id,)),
        ).files
        for file in files[1:]:
            moved = [one.geometry for one in file.annotations]
            assert all(isinstance(one, MaskGeometry) for one in moved)
            bitmaps = [mask_bitmap(one) for one in moved]  # type: ignore[arg-type]
            assert all(set(one) <= {0, 1} for one in bitmaps)
            if len(bitmaps) == 2:
                assert not any(a and b for a, b in zip(*bitmaps, strict=True))


# --- the recipe and the resolver ---------------------------------------------------------


def test_a_dropout_is_judged_after_every_step_that_can_cut() -> None:
    dropout = AugmentStep(op=AugmentOp.COARSE_DROPOUT)
    for op in (AugmentOp.TRANSLATE, AugmentOp.RANDOM_CROP, AugmentOp.ROTATE):
        with pytest.raises(ValueError, match=f"coarse_dropout comes after {op.value}"):
            RecipeSpec(target=None, steps=(dropout, AugmentStep(op=op)), variants_per_asset=1)
        RecipeSpec(target=None, steps=(AugmentStep(op=op), dropout), variants_per_asset=1)


def _carried(geometry: GeometryType) -> CarriedExport:
    return CarriedExport(
        split=True,
        labels=(
            CarriedLabels(
                label_class="thing", geometry=geometry, modality="image", annotations=2, augmented=1
            ),
        ),
    )


def test_masks_written_as_panoptic_segments_keep_only_the_listed_steps_before_writing() -> None:
    recipe = RecipeSpec(
        target=None,
        steps=(
            ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64),
            AugmentStep(op=AugmentOp.HFLIP),
            AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST),
            AugmentStep(op=AugmentOp.ZOOM),
            AugmentStep(op=AugmentOp.COARSE_DROPOUT),
        ),
        variants_per_asset=1,
    )
    plain = resolve_augmentation(recipe, _carried(GeometryType.MASK))
    assert [one.step for one in plain.refusals()] == ["coarse_dropout"]
    panoptic = resolve_augmentation(
        recipe, _carried(GeometryType.MASK), judged_as={GeometryType.MASK: LabelKind.PANOPTIC}
    )
    assert [(one.step, one.reasons) for one in panoptic.refusals()] == [
        ("resize", (ReasonCode.UNKNOWN_COMBINATION,)),
        ("zoom", (ReasonCode.UNKNOWN_COMBINATION,)),
        (
            "coarse_dropout",
            (ReasonCode.UNKNOWN_COMBINATION, ReasonCode.SEMANTICS_UNREPRESENTABLE),
        ),
    ]
    assert all("panoptic" in one.message for one in panoptic.refusals())
    with pytest.raises(ValueError, match="gated"):
        resolve_augmentation(
            recipe, _carried(GeometryType.MASK), judged_as={GeometryType.MASK: LabelKind.MASK}
        )


def test_a_mirror_over_pose_says_why_and_a_move_serves_pose() -> None:
    pose = frozenset({Task.POSE})
    for op in (AugmentOp.HFLIP, AugmentOp.VFLIP):
        recipe = RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=1)
        (entry,) = resolve_augmentation(
            recipe, _carried(GeometryType.KEYPOINTS), target_tasks=pose
        ).refusals()
        assert entry.reasons == (ReasonCode.TASK_UNSUPPORTED,)
        assert "left/right pairs" in entry.message
    for op in (AugmentOp.TRANSLATE, AugmentOp.ZOOM, AugmentOp.SHEAR, AugmentOp.RANDOM_CROP):
        recipe = RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=1)
        resolution = resolve_augmentation(
            recipe, _carried(GeometryType.KEYPOINTS), target_tasks=pose
        )
        assert resolution.refusals() == ()
        assert [one.reasons for one in resolution.conditional()] == [
            (ReasonCode.LOSS_REQUIRES_CONSENT,)
        ]


def test_the_showcase_draws_each_step_at_its_declared_strength() -> None:
    assert sample_step(_step(AugmentOp.ZOOM, max_zoom=0.3), SHOWCASE_SEED).factor == 1.3  # type: ignore[union-attr]
    shear = sample_step(_step(AugmentOp.SHEAR, max_shear=12.0), SHOWCASE_SEED)
    assert (shear.degrees, shear.axis) == (12.0, "horizontal")  # type: ignore[union-attr]


def test_a_mask_kept_as_its_carried_centres_never_takes_another_masks_pixel() -> None:
    lone, pair = bytearray(64 * 64), bytearray(64 * 64)
    lone[0] = 1
    for x in (1, 2):
        pair[x * 64 + x] = 1
    masks = [mask_from_bitmap(one, height=64, width=64) for one in (lone, pair)]
    asset = _asset(*masks, width=64, height=64)
    step = ResizeStep(strategy=ResizeStrategy.STRETCH, width=32, height=32)
    (file,) = transform_manifest(
        Manifest(schema_version=1, assets=(asset,)),
        RecipeSpec(target=None, steps=(step,)),
        None,
    ).files
    # Halved, the lone pixel's resample is empty and its centre lands on the
    # pixel the pair's resample already lights: it is dropped, not overlaid.
    ids = {annotation.geometry: annotation.id for annotation in asset.annotations}
    (kept,) = file.annotations
    assert kept.id == str(ids[masks[1]])
    assert file.dropped == (ids[masks[0]],)
    assert mask_area(kept.geometry) == 1  # type: ignore[arg-type]
