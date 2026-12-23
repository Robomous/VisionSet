"""``chromatic_aberration``: a bounded draw from its own stream, unmoved 2D labels, refused 3D."""

from __future__ import annotations

from math import isclose
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.fixtures.augmentation_goldens import (
    GEOMETRY_HEIGHT,
    GEOMETRY_WIDTH,
    geometry_samples,
)

from visionset.kernel.domain import (
    ABERRATION_MAX_PIXELS,
    AUGMENT_GEOMETRIES,
    LABEL_KEEPING_OPS,
    PIXEL_GEOMETRIES,
    PIXEL_VALUE_OPS,
    SHOWCASE_SEED,
    THREE_D,
    AugmentOp,
    AugmentStep,
    ChromaticAberrationDraw,
    Geometry,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    RecipeSpec,
    SplitAssignment,
    StepStream,
    aberration_offset,
    sample_plan,
    sample_step,
    transform_manifest,
    variant_seed,
)
from visionset.kernel.errors import PreprocessingStepUnsupportedGeometry

STEP = AugmentStep(op=AugmentOp.CHROMATIC_ABERRATION)
SEEDS = [variant_seed("recipe", "content", k) for k in range(1, 41)]
TRAIN = SplitAssignment(train=(UUID(int=0xC0),))


def _draw(step: AugmentStep, seed: bytes) -> ChromaticAberrationDraw:
    draw = sample_step(step, seed)
    assert isinstance(draw, ChromaticAberrationDraw)
    return draw


def test_it_moves_pixels_but_not_every_pixel_so_3d_is_left_out() -> None:
    assert AUGMENT_GEOMETRIES[AugmentOp.CHROMATIC_ABERRATION] == PIXEL_GEOMETRIES
    assert AugmentOp.CHROMATIC_ABERRATION not in PIXEL_VALUE_OPS
    assert AugmentOp.CHROMATIC_ABERRATION in LABEL_KEEPING_OPS


def test_every_draw_is_inside_its_bound_and_read_from_its_own_stream() -> None:
    for max_shift in (
        0.0005,
        0.002,
        0.005,
    ):
        step = AugmentStep(op=AugmentOp.CHROMATIC_ABERRATION, params={"max_shift": max_shift})
        draws = [_draw(step, seed) for seed in SEEDS]

        assert all(0.0 < one.shift <= max_shift and 0.0 <= one.degrees < 360.0 for one in draws), (
            max_shift
        )
        assert len({(one.shift, one.degrees) for one in draws}) == len(draws), max_shift
        for seed, draw in zip(SEEDS, draws, strict=True):
            stream = StepStream.of(seed, "chromatic_aberration", 1)
            assert draw.shift == max_shift * (stream.word(0) + 1) / 2**32
            assert draw.degrees == 360.0 * stream.word(1) / 2**32
        assert draws == [_draw(step, seed) for seed in SEEDS], max_shift


def test_the_showcase_draw_is_the_bound_to_the_right() -> None:
    step = AugmentStep(op=AugmentOp.CHROMATIC_ABERRATION, params={"max_shift": 0.004})
    assert _draw(step, SHOWCASE_SEED) == ChromaticAberrationDraw(shift=0.004, degrees=0.0)


def test_a_bound_outside_its_range_is_refused() -> None:
    for max_shift in (
        0.0004,
        0.0051,
        0.0,
    ):
        with pytest.raises(ValidationError, match="max_shift"):
            AugmentStep(op=AugmentOp.CHROMATIC_ABERRATION, params={"max_shift": max_shift})
            pytest.fail(f"{max_shift!r} was accepted")


def test_the_move_is_a_share_of_the_width_and_never_more_than_two_pixels() -> None:
    for shift, width, pixels in (
        (0.002, 500, 1.0),
        (0.005, 400, 2.0),
        (0.005, 4000, 2.0),
        (0.0005, 100_000, 2.0),
    ):
        dx, dy = aberration_offset(ChromaticAberrationDraw(shift=shift, degrees=0.0), width)
        assert (dx, dy) == (pytest.approx(pixels), 0.0), (shift, width, pixels)
        assert ABERRATION_MAX_PIXELS == 2.0, (shift, width, pixels)
        for seed in SEEDS:
            dx, dy = aberration_offset(_draw(STEP, seed), width)
            length = (dx * dx + dy * dy) ** 0.5
            assert length <= min(0.005 * width, ABERRATION_MAX_PIXELS) + 1e-12


def test_the_direction_is_counter_clockwise_on_screen() -> None:
    dx, dy = aberration_offset(ChromaticAberrationDraw(shift=0.005, degrees=90.0), 1000)
    assert isclose(dx, 0.0, abs_tol=1e-12) and dy == pytest.approx(-2.0)


def _manifest(*geometries: Geometry, calibrated: bool = False) -> Manifest:
    from tests.fixtures.calibration import calibration

    asset = ManifestAsset(
        asset_id=UUID(int=0xC0),
        content_hash="cd" * 32,
        uri="/img/a.png",
        width=GEOMETRY_WIDTH,
        height=GEOMETRY_HEIGHT,
        annotations=tuple(
            ManifestAnnotation(
                id=UUID(int=0xA0 + index),
                label_class="thing",
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for index, geometry in enumerate(geometries)
        ),
        calibration=(
            calibration(width=GEOMETRY_WIDTH, height=GEOMETRY_HEIGHT) if calibrated else None
        ),
    )
    types = tuple(dict.fromkeys(geometry.type for geometry in geometries))
    return Manifest(
        schema_version=1,
        classes=(LabelClass(name="thing", geometries=types),),
        assets=(asset,),
    )


def _spec(*steps: AugmentStep, variants: int = 3) -> RecipeSpec:
    return RecipeSpec(target=None, steps=steps, variants_per_asset=variants)


@pytest.mark.parametrize("showcase", [False, True])
def test_every_2d_label_is_written_where_it_was(showcase: bool) -> None:
    samples = geometry_samples()
    manifest = _manifest(*(g for t, g in samples.items() if t not in THREE_D))

    view = transform_manifest(manifest, _spec(STEP), TRAIN, showcase=showcase)
    base, *variants = view.files

    assert len(variants) == 3
    for variant in variants:
        assert [one.geometry for one in variant.annotations] == [
            one.geometry for one in base.annotations
        ]
        assert (variant.width, variant.height) == (base.width, base.height)
        assert variant.augment_losses == ()


@pytest.mark.parametrize("geometry_type", sorted(THREE_D), ids=str)
def test_a_3d_label_is_refused(geometry_type: GeometryType) -> None:
    manifest = _manifest(geometry_samples()[geometry_type], calibrated=True)

    with pytest.raises(PreprocessingStepUnsupportedGeometry):
        transform_manifest(manifest, _spec(STEP), TRAIN)


def test_one_plan_serves_every_reader() -> None:
    spec = _spec(STEP, AugmentStep(op=AugmentOp.HFLIP), variants=2)
    plan = sample_plan(spec, content_hash="cd" * 32, variant=1)

    assert plan.draw_for(STEP) == sample_step(STEP, plan.seed())


def test_it_may_precede_an_object_safe_crop_and_follow_a_mosaic() -> None:
    _spec(STEP, AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP))
    _spec(AugmentStep(op=AugmentOp.MOSAIC), STEP)
