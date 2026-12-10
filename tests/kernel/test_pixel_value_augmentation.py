"""The photometric, camera-degradation and occlusion ops: bounded draws, unmoved labels, holes.

Every op here changes pixel values and never a coordinate. ``coarse_dropout`` is
the one that can lose a label: what its holes hide is judged against the label,
and the boundary between kept and dropped is :data:`CROP_KEEP_FRACTION`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.fixtures.augmentation_goldens import (
    GEOMETRY_HEIGHT,
    GEOMETRY_WIDTH,
    geometry_samples,
)
from tests.fixtures.samples import EXPORT_COMPATIBILITY

from visionset.kernel.domain import (
    PIXEL_VALUE_OPS,
    REPORT_VERSION,
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    ClassificationGeometry,
    CoarseDropoutDraw,
    ExportEnvironment,
    ExportFileMapping,
    ExportPlan,
    ExportPreprocessing,
    ExportReport,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ManifestObservation,
    ManifestTrack,
    ObbGeometry,
    PolygonGeometry,
    RecipeSpec,
    ReplayOutcome,
    SplitAssignment,
    StepDraw,
    VertexVisibility,
    dropout_rects,
    plugin_manifest,
    read_export_report,
    recipe_hash,
    replay_export_report,
    sample_plan,
    sample_step,
    transform_manifest,
    variant_seed,
)
from visionset.kernel.errors import PreprocessingStepUnsupportedGeometry

NEW_OPS = tuple(
    op for op in AugmentOp if op in PIXEL_VALUE_OPS and op is not AugmentOp.BRIGHTNESS_CONTRAST
) + (AugmentOp.COARSE_DROPOUT,)

SEEDS = [variant_seed("recipe", "ab" * 32, k) for k in range(1, 65)]

#: What each op's draw may hold under its default parameters, by hand.
IN_RANGE: dict[AugmentOp, Callable[[StepDraw], bool]] = {
    AugmentOp.HUE_SATURATION: lambda d: (
        -10.0 <= d.hue_degrees <= 10.0 and 0.7 <= d.saturation <= 1.3  # type: ignore[union-attr]
    ),
    AugmentOp.GAMMA: lambda d: 1 / 1.5 <= d.gamma <= 1.5,  # type: ignore[union-attr]
    AugmentOp.GRAYSCALE: lambda d: True,
    AugmentOp.CHANNEL_SHIFT: lambda d: all(
        0.9 <= gain <= 1.1
        for gain in (d.red, d.green, d.blue)  # type: ignore[union-attr]
    ),
    AugmentOp.AUTOCONTRAST: lambda d: d.cutoff == 1.0,  # type: ignore[union-attr]
    AugmentOp.GAUSSIAN_BLUR: lambda d: 0.0 < d.radius <= 2.0,  # type: ignore[union-attr]
    AugmentOp.MOTION_BLUR: lambda d: 3 <= d.length <= 9,  # type: ignore[union-attr]
    AugmentOp.NOISE: lambda d: 0.0 < d.sigma <= 10.0,  # type: ignore[union-attr]
    AugmentOp.JPEG: lambda d: 30 <= d.quality <= 95,  # type: ignore[union-attr]
    AugmentOp.DOWNSCALE: lambda d: 0.5 <= d.scale < 1.0,  # type: ignore[union-attr]
    AugmentOp.SHADOW: lambda d: (
        0.0 < d.strength <= 0.5 and 0.0 <= d.degrees < 360.0  # type: ignore[union-attr]
    ),
    AugmentOp.VIGNETTE: lambda d: 0.0 < d.strength <= 0.4,  # type: ignore[union-attr]
    AugmentOp.FOG: lambda d: 0.0 < d.density <= 0.3,  # type: ignore[union-attr]
    AugmentOp.COARSE_DROPOUT: lambda d: (
        len(d.holes) == 4  # type: ignore[union-attr]
        and d.fill == 0  # type: ignore[union-attr]
        and all(
            0.0 < hole.width <= 0.2 and 0.0 < hole.height <= 0.2 and hole.x + hole.width <= 1.0
            for hole in d.holes  # type: ignore[union-attr]
        )
    ),
}


@pytest.mark.parametrize("op", NEW_OPS, ids=str)
def test_every_seeded_draw_stays_inside_its_declared_bounds_and_repeats(op: AugmentOp) -> None:
    step = AugmentStep(op=op)
    draws = [sample_step(step, seed) for seed in SEEDS]

    assert all(IN_RANGE[op](draw) for draw in draws)
    assert draws == [sample_step(step, seed) for seed in SEEDS]
    if op not in (AugmentOp.GRAYSCALE, AugmentOp.AUTOCONTRAST):
        assert len({draw.model_dump_json() for draw in draws}) > 1


def test_a_showcase_draw_is_each_step_at_its_declared_strength() -> None:
    def showcase(op: AugmentOp, **params: float | int) -> StepDraw:
        return sample_step(AugmentStep(op=op, params=params), SHOWCASE_SEED)

    assert showcase(AugmentOp.HUE_SATURATION, max_hue=40.0).hue_degrees == 40.0  # type: ignore[union-attr]
    assert showcase(AugmentOp.GAMMA, max_gamma=2.0).gamma == 2.0  # type: ignore[union-attr]
    assert showcase(AugmentOp.GAUSSIAN_BLUR, max_radius=4.0).radius == 4.0  # type: ignore[union-attr]
    assert showcase(AugmentOp.JPEG, min_quality=10).quality == 10  # type: ignore[union-attr]
    assert showcase(AugmentOp.DOWNSCALE, min_scale=0.25).scale == 0.25  # type: ignore[union-attr]
    assert showcase(AugmentOp.SHADOW, max_strength=0.7).strength == 0.7  # type: ignore[union-attr]
    assert showcase(AugmentOp.VIGNETTE, max_strength=0.7).strength == 0.7  # type: ignore[union-attr]
    assert showcase(AugmentOp.FOG, max_density=0.6).density == 0.6  # type: ignore[union-attr]
    dropout = showcase(AugmentOp.COARSE_DROPOUT, holes=2, max_size=0.3)
    assert isinstance(dropout, CoarseDropoutDraw)
    assert [(hole.width, hole.height) for hole in dropout.holes] == [(0.3, 0.3)] * 2


def test_fog_refuses_a_density_too_small_to_draw_and_draws_above_zero_at_its_floor() -> None:
    with pytest.raises(ValidationError, match="max_density"):
        AugmentStep(op=AugmentOp.FOG, params={"max_density": 5e-324})
    floor = AugmentStep(op=AugmentOp.FOG, params={"max_density": 0.01})
    seeds = [*SEEDS, b"\0" * 32]
    assert all(0.0 < sample_step(floor, seed).density <= 0.01 for seed in seeds)  # type: ignore[union-attr]


def test_a_parameter_bounds_the_draw_it_names() -> None:
    step = AugmentStep(op=AugmentOp.MOTION_BLUR, params={"max_length": 3})
    assert {sample_step(step, seed).length for seed in SEEDS} == {3}  # type: ignore[union-attr]
    narrow = AugmentStep(op=AugmentOp.JPEG, params={"min_quality": 95})
    assert {sample_step(narrow, seed).quality for seed in SEEDS} == {95}  # type: ignore[union-attr]


# --- labels -------------------------------------------------------------------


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


TRAIN = SplitAssignment(train=(UUID(int=0xC0),))


@pytest.mark.parametrize("op", NEW_OPS[:-1], ids=str)
def test_a_pixel_value_op_moves_no_label_and_keeps_every_geometry(op: AugmentOp) -> None:
    samples = geometry_samples()
    three = (GeometryType.CUBOID_3D, GeometryType.POLYLINE_3D)
    flat = _manifest(*(g for t, g in samples.items() if t not in three))
    three_d = _manifest(*(samples[t] for t in three), calibrated=True)

    for manifest in (flat, three_d):
        view = transform_manifest(manifest, _spec(AugmentStep(op=op)), TRAIN)
        base, *variants = view.files
        hazed_tags = [
            (UUID(one.id), op, False)
            for one in base.annotations
            if op is AugmentOp.FOG and isinstance(one.geometry, ClassificationGeometry)
        ]
        assert len(variants) == 3
        for variant in variants:
            assert [one.geometry for one in variant.annotations] == [
                one.geometry for one in base.annotations
            ]
            assert (variant.width, variant.height) == (base.width, base.height)
            assert [
                (loss.annotation_id, loss.op, loss.dropped) for loss in variant.augment_losses
            ] == hazed_tags


def test_a_vignette_variant_carries_no_track_observation() -> None:
    manifest = _manifest(geometry_samples()[GeometryType.BBOX])
    base_annotation = manifest.assets[0].annotations[0].id
    tracked = manifest.model_copy(
        update={
            "tracks": (
                ManifestTrack(
                    id=UUID(int=0x77),
                    source_id=UUID(int=0x55),
                    label_class="thing",
                    observations=(
                        ManifestObservation(
                            position=0,
                            timestamp=0.0,
                            asset_id=manifest.assets[0].asset_id,
                            annotation_id=base_annotation,
                        ),
                    ),
                ),
            )
        }
    )

    view = transform_manifest(tracked, _spec(AugmentStep(op=AugmentOp.VIGNETTE)), TRAIN)
    out = plugin_manifest(tracked, view)

    assert len(out.assets) == 4
    assert [one.annotation_id for track in out.tracks for one in track.observations] == [
        base_annotation
    ]


# A single showcase hole of max_size 0.5 on the 40 x 30 canvas lands on the
# pixel-edge rectangle [10, 30) x [8, 22): its fractions are 0.25 to 0.75.
HOLE = AugmentStep(op=AugmentOp.COARSE_DROPOUT, params={"holes": 1, "max_size": 0.5})


def test_the_showcase_hole_is_the_rectangle_the_boundary_cases_are_drawn_against() -> None:
    draw = sample_step(HOLE, SHOWCASE_SEED)
    assert isinstance(draw, CoarseDropoutDraw)
    assert dropout_rects(draw, GEOMETRY_WIDTH, GEOMETRY_HEIGHT) == ((10, 8, 30, 22),)


@pytest.mark.parametrize(
    ("geometry", "kept", "hidden"),
    [
        (BboxGeometry(x=0.0, y=8.0, width=9.0, height=14.0), True, False),
        (BboxGeometry(x=0.0, y=8.0, width=20.0, height=14.0), True, True),
        (BboxGeometry(x=0.0, y=8.0, width=20.5, height=14.0), False, True),
        (BboxGeometry(x=12.0, y=10.0, width=4.0, height=4.0), False, True),
        (BboxGeometry(x=-30.0, y=8.0, width=60.0, height=14.0), False, True),
        (ObbGeometry(cx=10.0, cy=15.0, width=20.0, height=14.0, angle=0.0), True, True),
        (ObbGeometry(cx=10.5, cy=15.0, width=20.0, height=14.0, angle=0.0), False, True),
        (KeypointsGeometry(points=[(5.0, 5.0), (35.0, 25.0)]), True, False),
        (KeypointsGeometry(points=[(5.0, 5.0), (12.0, 12.0)]), False, True),
        (
            KeypointsGeometry(
                points=[(5.0, 5.0), (12.0, 12.0)],
                visibility=[VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED],
            ),
            True,
            False,
        ),
    ],
    ids=[
        "box-clear",
        "box-exactly-half-hidden",
        "box-past-half",
        "box-wholly-hidden",
        "box-mostly-off-canvas",
        "obb-exactly-half",
        "obb-past-half",
        "points-clear",
        "visible-point-hidden",
        "occluded-point-hidden",
    ],
)
def test_a_hole_keeps_a_label_unchanged_or_drops_it_at_the_keep_boundary(
    geometry: Geometry, kept: bool, hidden: bool
) -> None:
    view = transform_manifest(_manifest(geometry), _spec(HOLE, variants=1), TRAIN, showcase=True)
    (variant,) = view.files[1:]

    assert [one.geometry for one in variant.annotations] == ([geometry] if kept else [])
    assert [(loss.op, loss.dropped) for loss in variant.augment_losses] == (
        [(AugmentOp.COARSE_DROPOUT, not kept)] if hidden else []
    )


def test_overlapping_holes_are_not_counted_twice() -> None:
    twice = AugmentStep(op=AugmentOp.COARSE_DROPOUT, params={"holes": 2, "max_size": 0.5})
    draw = sample_step(twice, SHOWCASE_SEED)
    assert isinstance(draw, CoarseDropoutDraw)
    assert dropout_rects(draw, GEOMETRY_WIDTH, GEOMETRY_HEIGHT) == (
        (5, 4, 25, 19),
        (15, 11, 35, 26),
    )
    # Each hole is 300 square pixels and they share 80: the union hides 520 of
    # this box's 1120, under half, where the two areas summed would be over it.
    box = BboxGeometry(x=0.0, y=0.0, width=40.0, height=28.0)
    view = transform_manifest(_manifest(box), _spec(twice, variants=1), TRAIN, showcase=True)
    (loss,) = view.files[1].augment_losses
    assert not loss.dropped


@pytest.mark.parametrize(
    "geometry",
    [
        PolygonGeometry(points=[(2.0, 2.0), (30.0, 5.0), (12.0, 27.0)]),
        ClassificationGeometry(),
        geometry_samples()[GeometryType.MASK],
        geometry_samples()[GeometryType.POLYLINE],
    ],
    ids=["polygon", "tag", "mask", "polyline"],
)
def test_coarse_dropout_refuses_a_label_it_cannot_judge_rather_than_claim_it(
    geometry: Geometry,
) -> None:
    with pytest.raises(PreprocessingStepUnsupportedGeometry) as caught:
        transform_manifest(_manifest(geometry), _spec(HOLE, variants=1), TRAIN)
    assert caught.value.step == "coarse_dropout"


def test_coarse_dropout_before_rotate_is_refused_when_the_recipe_is_written() -> None:
    rotate = AugmentStep(op=AugmentOp.ROTATE)
    with pytest.raises(ValueError, match="coarse_dropout comes after rotate"):
        _spec(HOLE, rotate)
    assert _spec(rotate, HOLE).steps == (rotate, HOLE)


# --- the report ---------------------------------------------------------------


def test_every_new_op_replays_from_a_written_report() -> None:
    spec = _spec(*(AugmentStep(op=op) for op in NEW_OPS), variants=2)
    source = "ab" * 32
    plans = tuple(
        ExportPlan(
            content_hash=source,
            variant=k,
            draws=sample_plan(spec, content_hash=source, variant=k).draws,
        )
        for k in (1, 2)
    )
    report = ExportReport(
        report_version=REPORT_VERSION,
        compatibility=EXPORT_COMPATIBILITY,
        preprocessing=ExportPreprocessing(
            recipe_name="every-op",
            spec=spec,
            recipe_hash=recipe_hash(spec),
            pillow_version="12.0.0",
            mapping=tuple(
                ExportFileMapping(
                    file=f"{source}-aug{k}.png",
                    source_content_hash=source,
                    exported_sha256="ef" * 32,
                    variant=k,
                )
                for k in (1, 2)
            ),
            plans=plans,
        ),
    )

    read = read_export_report(json.dumps(report.document(), sort_keys=True))
    result = replay_export_report(read, ExportEnvironment(pillow_version="12.0.0", drivers=()))

    assert read == report
    assert result.outcome is ReplayOutcome.MATCH
    assert result.plans_checked == 2
    assert {draw.op for plan in read.preprocessing.plans for draw in plan.draws} == set(NEW_OPS)  # type: ignore[union-attr]
