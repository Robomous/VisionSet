"""What a recipe does to a depth map: each step's declared rule, and never a blended distance.

The rasters here hold a distinct distance per pixel, so a value that was
interpolated or blended is a value no source pixel held and the inclusion
checks catch it, and invalid pixels on a stride, so a NaN averaged into a
neighbour would surface as one more or one fewer invalid pixel.
"""

from __future__ import annotations

import struct
from collections import Counter
from math import isfinite, isnan, nan
from typing import Final

import pytest

from visionset.kernel.domain import (
    AUGMENT_DEPTH,
    AugmentOp,
    AugmentStep,
    DepthRaster,
    DepthRule,
    RecipeSpec,
    ResizeStep,
    augment_operations,
    depth_carried,
    depth_dropped_by,
    depth_resampled_by,
    encode_depth,
)
from visionset.kernel.domain.export_target import ResizeStrategy
from visionset.kernel.domain.preprocessing_plan import (
    CropWindow,
    HflipDraw,
    ObjectSafeCropDraw,
    RandomCropDraw,
    Rot90Draw,
    StepDraw,
    TranslateDraw,
    VariantPlan,
    VflipDraw,
    sample_plan,
)

WIDTH, HEIGHT = 41, 33

#: The rule every op is held to: a change here is a decision, made in review.
RULES: Final = {
    AugmentOp.HFLIP: DepthRule.RESAMPLED,
    AugmentOp.BRIGHTNESS_CONTRAST: DepthRule.UNCHANGED,
    AugmentOp.ROT90: DepthRule.RESAMPLED,
    AugmentOp.VFLIP: DepthRule.RESAMPLED,
    AugmentOp.ROTATE: DepthRule.RESAMPLED,
    AugmentOp.HUE_SATURATION: DepthRule.UNCHANGED,
    AugmentOp.GAMMA: DepthRule.UNCHANGED,
    AugmentOp.GRAYSCALE: DepthRule.UNCHANGED,
    AugmentOp.CHANNEL_SHIFT: DepthRule.UNCHANGED,
    AugmentOp.AUTOCONTRAST: DepthRule.UNCHANGED,
    AugmentOp.GAUSSIAN_BLUR: DepthRule.UNCHANGED,
    AugmentOp.MOTION_BLUR: DepthRule.UNCHANGED,
    AugmentOp.NOISE: DepthRule.UNCHANGED,
    AugmentOp.JPEG: DepthRule.UNCHANGED,
    AugmentOp.DOWNSCALE: DepthRule.UNCHANGED,
    AugmentOp.COARSE_DROPOUT: DepthRule.UNCHANGED,
    AugmentOp.SHADOW: DepthRule.UNCHANGED,
    AugmentOp.VIGNETTE: DepthRule.UNCHANGED,
    AugmentOp.TRANSLATE: DepthRule.RESAMPLED,
    AugmentOp.ZOOM: DepthRule.RESAMPLED,
    AugmentOp.SHEAR: DepthRule.RESAMPLED,
    AugmentOp.RANDOM_CROP: DepthRule.RESAMPLED,
    AugmentOp.RANDOM_RESIZED_CROP: DepthRule.RESAMPLED,
    AugmentOp.OBJECT_SAFE_CROP: DepthRule.RESAMPLED,
    AugmentOp.MOSAIC: DepthRule.DROPPED,
    AugmentOp.FOG: DepthRule.UNCHANGED,
    AugmentOp.PERSPECTIVE: DepthRule.DROPPED,
    AugmentOp.CHROMATIC_ABERRATION: DepthRule.UNCHANGED,
}

#: Ops whose sampled draws need no label or donor snapshot.
SAMPLED: Final = [
    op
    for op, rule in RULES.items()
    if rule is DepthRule.RESAMPLED and op is not AugmentOp.OBJECT_SAFE_CROP
]

RESIZES: Final = [
    ResizeStep(strategy=strategy, width=width, height=height)
    for strategy in ResizeStrategy
    for width, height in ((64, 64), (32, 48), (80, 40))
]


def _raster(width: int = WIDTH, height: int = HEIGHT) -> DepthRaster:
    return DepthRaster.of(
        width,
        height,
        (
            nan if (x + 2 * y) % 7 == 0 else 1.0 + 0.001 * (y * width + x)
            for y in range(height)
            for x in range(width)
        ),
    )


def _valid(raster: DepthRaster) -> list[float]:
    return [value for value in raster.values if isfinite(value)]


def _invalid(raster: DepthRaster) -> int:
    return sum(1 for value in raster.values if isnan(value))


def _augmented(op: AugmentOp) -> RecipeSpec:
    return RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=1)


def _plan(spec: RecipeSpec, *draws: StepDraw) -> VariantPlan:
    return VariantPlan(recipe_hash="r", content_hash="c", variant=1, draws=draws)


def _sampled(op: AugmentOp, k: int) -> tuple[RecipeSpec, VariantPlan]:
    spec = _augmented(op)
    return spec, sample_plan(spec, content_hash=f"{k:064x}", variant=k)


def test_every_op_declares_its_depth_rule_and_none_falls_through() -> None:
    assert set(AUGMENT_DEPTH) == set(AugmentOp)
    assert {operation.op: operation.depth for operation in augment_operations()} == RULES


def test_the_base_image_keeps_its_map_whatever_a_dropping_step_does() -> None:
    spec = RecipeSpec(
        target=None,
        steps=(AugmentStep(op=AugmentOp.HFLIP), AugmentStep(op=AugmentOp.PERSPECTIVE)),
        variants_per_asset=1,
    )
    raster = _raster()
    plan = sample_plan(spec, content_hash="0" * 64, variant=1)

    assert depth_carried(raster, spec, None) is raster
    assert depth_carried(raster, spec, plan) is None
    assert depth_dropped_by(spec) == ("perspective",)
    assert depth_resampled_by(spec) == ("hflip",)


@pytest.mark.parametrize("op", [op for op, rule in RULES.items() if rule is DepthRule.UNCHANGED])
def test_a_step_moving_no_pixel_leaves_the_map_as_it_is(op: AugmentOp) -> None:
    raster = _raster()
    spec, plan = _sampled(op, 3)

    assert depth_carried(raster, spec, plan) is raster


@pytest.mark.parametrize("op", SAMPLED)
@pytest.mark.parametrize("k", range(1, 7))
def test_a_moving_step_writes_only_distances_the_map_measured(op: AugmentOp, k: int) -> None:
    raster = _raster()
    spec, plan = _sampled(op, k)

    carried = depth_carried(raster, spec, plan)

    assert carried is not None
    assert set(_valid(carried)) <= set(_valid(raster))


@pytest.mark.parametrize(
    "resize", RESIZES, ids=lambda step: f"{step.strategy}-{step.width}x{step.height}"
)
def test_a_resize_writes_only_distances_the_map_measured(resize: ResizeStep) -> None:
    raster = _raster()

    carried = depth_carried(raster, RecipeSpec(target=None, steps=(resize,)), None)

    assert carried is not None
    assert (carried.width, carried.height) == (resize.width, resize.height)
    assert set(_valid(carried)) <= set(_valid(raster))


@pytest.mark.parametrize(
    "draw",
    [
        HflipDraw(),
        VflipDraw(),
        Rot90Draw(quarter_turns=1),
        Rot90Draw(quarter_turns=2),
        Rot90Draw(quarter_turns=3),
    ],
    ids=lambda draw: f"{draw.op}-{getattr(draw, 'quarter_turns', '')}",
)
def test_a_mirror_or_a_quarter_turn_permutes_every_pixel(draw: StepDraw) -> None:
    raster = _raster()
    spec = _augmented(draw.op)

    carried = depth_carried(raster, spec, _plan(spec, draw))

    assert carried is not None
    assert Counter(_valid(carried)) == Counter(_valid(raster))
    assert _invalid(carried) == _invalid(raster)
    assert sorted((carried.width, carried.height)) == sorted((WIDTH, HEIGHT))


@pytest.mark.parametrize(
    "draw",
    [
        RandomCropDraw(window=CropWindow(x=0.25, y=0.1, width=0.5, height=0.7)),
        ObjectSafeCropDraw(
            window=CropWindow(x=0.0, y=0.3, width=0.6, height=0.6), objects=0, fallback="no_objects"
        ),
        TranslateDraw(x=0.2, y=-0.3, fill=0),
    ],
    ids=lambda draw: str(draw.op),
)
def test_a_whole_pixel_cut_or_move_keeps_each_distance_at_most_once(draw: StepDraw) -> None:
    raster = _raster()
    spec = _augmented(draw.op)

    carried = depth_carried(raster, spec, _plan(spec, draw))

    assert carried is not None
    kept, held = Counter(_valid(carried)), Counter(_valid(raster))
    assert all(count <= held[value] for value, count in kept.items())


def test_a_move_leaves_the_bare_canvas_without_a_measurement() -> None:
    raster = DepthRaster.of(WIDTH, HEIGHT, [2.5] * (WIDTH * HEIGHT))
    spec = _augmented(AugmentOp.TRANSLATE)
    draw = TranslateDraw(x=0.2, y=0.0, fill=0)

    carried = depth_carried(raster, spec, _plan(spec, draw))

    shift = round(0.2 * WIDTH)
    assert carried is not None
    assert carried.valid_pixel_count == (WIDTH - shift) * HEIGHT
    assert all(isnan(carried.values[y * WIDTH + x]) for y in range(HEIGHT) for x in range(shift))


@pytest.mark.parametrize("draw", [HflipDraw(), VflipDraw()], ids=lambda draw: str(draw.op))
def test_a_mirror_twice_is_the_map_itself(draw: StepDraw) -> None:
    raster = _raster()
    spec = _augmented(draw.op)
    once = depth_carried(raster, spec, _plan(spec, draw))
    assert once is not None

    twice = depth_carried(once, spec, _plan(spec, draw))

    assert once.values != raster.values
    assert twice is not None and encode_depth(twice) == encode_depth(raster)


def test_four_quarter_turns_are_the_map_itself() -> None:
    raster = _raster()
    spec = _augmented(AugmentOp.ROT90)
    one, three = Rot90Draw(quarter_turns=1), Rot90Draw(quarter_turns=3)

    turned = depth_carried(raster, spec, _plan(spec, one))
    assert turned is not None
    back = depth_carried(turned, spec, _plan(spec, three))

    assert back is not None and encode_depth(back) == encode_depth(raster)


def test_padding_then_cropping_back_is_the_map_itself() -> None:
    raster = _raster()
    padded = depth_carried(
        raster,
        RecipeSpec(
            target=None,
            steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=65, height=49),),
        ),
        None,
    )
    assert padded is not None
    assert padded.valid_pixel_count == raster.valid_pixel_count
    assert _invalid(padded) == _invalid(raster) + 65 * 49 - WIDTH * HEIGHT

    cropped = depth_carried(
        padded,
        RecipeSpec(
            target=None,
            steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=WIDTH, height=HEIGHT),),
        ),
        None,
    )

    assert cropped is not None and encode_depth(cropped) == encode_depth(raster)


def test_a_letterbox_pads_with_no_measurement() -> None:
    raster = DepthRaster.of(WIDTH, HEIGHT, [4.0] * (WIDTH * HEIGHT))
    step = ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64)

    carried = depth_carried(raster, RecipeSpec(target=None, steps=(step,)), None)

    assert carried is not None
    rows = [carried.values[y * 64 : (y + 1) * 64] for y in range(64)]
    bare = [row for row in rows if all(isnan(value) for value in row)]
    measured = [row for row in rows if all(value == 4.0 for value in row)]
    assert len(bare) + len(measured) == 64 and bare and measured


@pytest.mark.parametrize("op", SAMPLED)
def test_the_same_plan_carries_the_same_bytes(op: AugmentOp) -> None:
    spec, plan = _sampled(op, 5)

    first = depth_carried(_raster(), spec, plan)
    second = depth_carried(_raster(), spec, plan)

    assert first is not None and second is not None
    assert encode_depth(first) == encode_depth(second)


def test_every_invalid_pixel_is_written_as_the_one_quiet_nan() -> None:
    spec, plan = _sampled(AugmentOp.ROTATE, 2)
    carried = depth_carried(_raster(), spec, plan)
    assert carried is not None

    samples = encode_depth(carried)[16:]
    words = {
        samples[at : at + 4]
        for at in range(0, len(samples), 4)
        if isnan(struct.unpack("<f", samples[at : at + 4])[0])
    }

    assert words == {struct.pack("<I", 0x7FC00000)}
