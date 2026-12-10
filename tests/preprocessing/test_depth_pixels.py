"""The depth map lands where the Pillow driver puts the picture, pixel for pixel.

Only whole-pixel maps are compared: the driver resamples every other map with a
filter, so its picture has no single source pixel to compare a distance with.
The picture's red and green name each pixel's source column and row, and the
map's distance names them too.
"""

from __future__ import annotations

from io import BytesIO
from math import isnan

import pytest
from PIL import Image

from visionset.kernel.domain import (
    AugmentStep,
    DepthRaster,
    RecipeSpec,
    ResizeStep,
    depth_carried,
)
from visionset.kernel.domain.export_target import ResizeStrategy
from visionset.kernel.domain.preprocessing_plan import (
    CropWindow,
    HflipDraw,
    RandomCropDraw,
    Rot90Draw,
    StepDraw,
    TranslateDraw,
    VariantPlan,
    VflipDraw,
)
from visionset.preprocessing.pillow import PillowAugmentDriver, PillowResizeDriver

WIDTH, HEIGHT = 41, 33


def _coordinates(width: int, height: int) -> tuple[bytes, DepthRaster]:
    """A picture whose red and green name each pixel's column and row, and a map saying so."""
    picture = Image.new("RGB", (width, height))
    picture.putdata([(x, y, 0) for y in range(height) for x in range(width)])
    buffer = BytesIO()
    picture.save(buffer, format="PNG")
    raster = DepthRaster.of(
        width, height, (1.0 + x + 1000.0 * y for y in range(height) for x in range(width))
    )
    return buffer.getvalue(), raster


@pytest.mark.parametrize(
    "draw",
    [
        HflipDraw(),
        VflipDraw(),
        Rot90Draw(quarter_turns=1),
        Rot90Draw(quarter_turns=3),
        TranslateDraw(x=-0.25, y=0.2, fill=0),
        RandomCropDraw(window=CropWindow(x=0.3, y=0.2, width=0.5, height=0.6)),
    ],
    ids=lambda draw: f"{draw.op}-{getattr(draw, 'quarter_turns', '')}",
)
def test_a_whole_pixel_map_moves_the_depth_map_where_the_driver_moves_the_picture(
    draw: StepDraw,
) -> None:
    image, raster = _coordinates(WIDTH, HEIGHT)
    step = AugmentStep(op=draw.op)
    spec = RecipeSpec(target=None, steps=(step,), variants_per_asset=1)
    plan = VariantPlan(recipe_hash="r", content_hash="c", variant=1, draws=(draw,))

    moved = PillowAugmentDriver().apply(step, image, seed=b"", variant=1, draw=draw)
    carried = depth_carried(raster, spec, plan)

    with Image.open(BytesIO(moved)) as picture:
        data = picture.convert("RGB").tobytes()
        pixels = [tuple(data[at : at + 3]) for at in range(0, len(data), 3)]
        size = picture.size
    assert carried is not None and size == (carried.width, carried.height)
    checked = 0
    for index, value in enumerate(carried.values):
        if isnan(value):
            continue
        column, row = (int(value) - 1) % 1000, (int(value) - 1) // 1000
        assert pixels[index][:2] == (column, row)
        checked += 1
    assert checked > 0


def test_a_center_crop_moves_the_depth_map_where_the_driver_moves_the_picture() -> None:
    image, raster = _coordinates(WIDTH, HEIGHT)
    step = ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=32, height=32)

    resized = PillowResizeDriver().apply(step, image, seed=b"", variant=0)
    carried = depth_carried(raster, RecipeSpec(target=None, steps=(step,)), None)

    with Image.open(BytesIO(resized)) as picture:
        data = picture.convert("RGB").tobytes()
        pixels = [tuple(data[at : at + 3]) for at in range(0, len(data), 3)]
    assert carried is not None
    for index, value in enumerate(carried.values):
        if not isnan(value):
            assert pixels[index][:2] == ((int(value) - 1) % 1000, (int(value) - 1) // 1000)
