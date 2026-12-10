# usage: from visionset.kernel.domain import depth_carried
"""A depth map through a recipe: each step's declared :class:`DepthRule`, applied.

The pixels of a depth map move as the picture's do, through the map the
geometry transform carries labels by, and are sampled the way a mask is: each
output pixel takes the source pixel under the point its centre came from,
``floor`` of the inverse map at ``(x + 0.5, y + 0.5)``, and holds no
measurement where that point is off the source or the canvas is bare. Nothing
is interpolated and no two pixels are blended, so every distance written is one
the source held, and a pixel without a measurement stays NaN. A step whose rule
is ``dropped`` ends the map: the variant is written without one.

Each step resamples on its own, in the recipe's order, because the pixel driver
resamples the picture step by step; composing the maps first would sample other
pixels than the picture's.
"""

from __future__ import annotations

from array import array
from math import floor, nan

from visionset.kernel.domain.affine import (
    Affine,
    horizontal_flip,
    rotation_about_centre,
    vertical_flip,
)
from visionset.kernel.domain.depth import DepthRaster
from visionset.kernel.domain.export_target import ResizeStrategy
from visionset.kernel.domain.preprocessing import (
    AugmentStep,
    DepthRule,
    RecipeSpec,
    ResizeStep,
)
from visionset.kernel.domain.preprocessing_plan import (
    HflipDraw,
    ObjectSafeCropDraw,
    RandomCropDraw,
    RandomResizedCropDraw,
    Rot90Draw,
    RotateDraw,
    ShearDraw,
    StepDraw,
    TranslateDraw,
    VariantPlan,
    VflipDraw,
    ZoomDraw,
    spatial_map,
)
from visionset.kernel.domain.preprocessing_transform import canvas_fit


def depth_carried(
    raster: DepthRaster, spec: RecipeSpec, plan: VariantPlan | None
) -> DepthRaster | None:
    """The depth map of one written file, or ``None`` when a step drops it.

    ``plan`` is the variant's plan, and ``None`` for the base image, which only
    a resize moves: augmentations run over variants alone.

    Raises:
        ValueError: a step declared ``resampled`` has a draw no map is defined for.
    """
    for step in spec.steps:
        if isinstance(step, ResizeStep):
            raster = _resized(raster, step)
            continue
        if plan is None or step.depth is DepthRule.UNCHANGED:
            continue
        if step.depth is DepthRule.DROPPED:
            return None
        raster = _moved(raster, step, plan.draw_for(step))
    return raster


def _resized(raster: DepthRaster, step: ResizeStep) -> DepthRaster:
    if step.strategy is ResizeStrategy.STRETCH:
        placement = Affine(
            step.width / raster.width, 0.0, 0.0, 0.0, step.height / raster.height, 0.0
        )
    else:
        fit = canvas_fit(
            raster.width,
            raster.height,
            strategy=step.strategy,
            target_width=step.width,
            target_height=step.height,
        )
        placement = Affine(fit.scale, 0.0, float(fit.offset_x), 0.0, fit.scale, float(fit.offset_y))
    return resampled(raster, placement, step.width, step.height)


def _moved(raster: DepthRaster, step: AugmentStep, draw: StepDraw) -> DepthRaster:
    width, height = raster.width, raster.height
    match draw:
        case HflipDraw():
            return resampled(raster, horizontal_flip(width), width, height)
        case VflipDraw():
            return resampled(raster, vertical_flip(height), width, height)
        case Rot90Draw(quarter_turns=turns):
            for _ in range(turns):
                # One counter-clockwise quarter turn, (x, y) -> (y, W - x), exact in floats.
                turn = Affine(0.0, 1.0, 0.0, -1.0, 0.0, float(raster.width))
                raster = resampled(raster, turn, raster.height, raster.width)
            return raster
        case RotateDraw(degrees=degrees):
            return resampled(raster, rotation_about_centre(width, height, degrees), width, height)
        case (
            TranslateDraw()
            | ZoomDraw()
            | ShearDraw()
            | RandomCropDraw()
            | RandomResizedCropDraw()
            | ObjectSafeCropDraw()
        ):
            mapped = spatial_map(draw, width, height)
            assert isinstance(mapped.transform, Affine), "an affine draw maps affinely"
            return resampled(raster, mapped.transform, mapped.width, mapped.height)
        case _:
            raise ValueError(
                f"{step.name} is declared to resample a depth map, and its draw "
                f"{type(draw).__name__} has no map for one"
            )


def resampled(raster: DepthRaster, transform: Affine, width: int, height: int) -> DepthRaster:
    """``raster`` carried through ``transform`` onto a ``width × height`` canvas, nearest-neighbour.

    Each output pixel holds the source sample under ``floor`` of the inverse map
    at its centre, or NaN where that point is off the source. Every value
    written is a source sample, copied, so no measurement is blended with
    another or with an invalid one.
    """
    inverse = transform.inverse()
    source, source_width, source_height = raster.values, raster.width, raster.height
    values = array("f", [nan]) * (width * height)
    if inverse.b == 0.0 and inverse.d == 0.0:
        columns = [floor(inverse.a * (x + 0.5) + inverse.c) for x in range(width)]
        kept = [(x, column) for x, column in enumerate(columns) if 0 <= column < source_width]
        for y in range(height):
            row = floor(inverse.e * (y + 0.5) + inverse.f)
            if not 0 <= row < source_height:
                continue
            start, at = row * source_width, y * width
            for x, column in kept:
                values[at + x] = source[start + column]
    else:
        for y in range(height):
            cy = y + 0.5
            for x in range(width):
                sx, sy = inverse((x + 0.5, cy))
                column, row = floor(sx), floor(sy)
                if 0 <= column < source_width and 0 <= row < source_height:
                    values[y * width + x] = source[row * source_width + column]
    return DepthRaster(width=width, height=height, values=values)
