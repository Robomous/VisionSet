"""The Pillow driver moves pixels through the same map the labels moved by.

A marked pixel's centre is carried through the kernel's ``spatial_map``; the
driver's output must be brightest where it lands, on a non-square image, and
an exact copy wherever the map moves whole pixels.
"""

from __future__ import annotations

import io
from math import floor

import pytest
from PIL import Image

from visionset.kernel.domain import (
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    PerspectiveDraw,
    TranslateDraw,
    sample_step,
    spatial_map,
    variant_seed,
)
from visionset.preprocessing.pillow import PillowAugmentDriver

AUGMENT = PillowAugmentDriver()
SIZE = (53, 31)
MARKER = (30, 12)


def _marked(fill: int = 0) -> bytes:
    image = Image.new("L", SIZE, fill)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            image.putpixel((MARKER[0] + dx, MARKER[1] + dy), 255)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


@pytest.mark.parametrize(
    "op",
    [
        AugmentOp.TRANSLATE,
        AugmentOp.ZOOM,
        AugmentOp.SHEAR,
        AugmentOp.RANDOM_CROP,
        AugmentOp.RANDOM_RESIZED_CROP,
        AugmentOp.PERSPECTIVE,
    ],
)
def test_the_marked_pixel_lands_where_the_map_carries_its_centre(op: AugmentOp) -> None:
    for k in (1, 2, 3):
        step = AugmentStep(op=op)
        seed = variant_seed("pixels", "marked", k)
        draw = sample_step(step, seed)
        mapped = spatial_map(draw, *SIZE)  # type: ignore[arg-type]
        x, y = mapped.transform((MARKER[0] + 0.5, MARKER[1] + 0.5))

        with _open(AUGMENT.apply(step, _marked(), seed=seed, variant=k, draw=draw)) as result:
            assert result.size == (mapped.width, mapped.height)
            if not (0 <= x < mapped.width and 0 <= y < mapped.height):
                continue
            assert result.getpixel((floor(x), floor(y))) >= 200


def test_a_move_is_an_exact_copy_and_fills_what_it_leaves_bare() -> None:
    step = AugmentStep(op=AugmentOp.TRANSLATE, params={"fill": 77})
    draw = TranslateDraw(x=0.1, y=-0.2, fill=77)
    with _open(AUGMENT.apply(step, _marked(), seed=b"\0" * 32, variant=1, draw=draw)) as result:
        dx, dy = round(0.1 * SIZE[0]), round(-0.2 * SIZE[1])
        assert result.getpixel((MARKER[0] + dx, MARKER[1] + dy)) == 255
        assert result.getpixel((MARKER[0] + dx + 2, MARKER[1] + dy)) == 0
        assert result.getpixel((0, SIZE[1] - 1)) == 77
        assert sorted(set(result.tobytes())) == [0, 77, 255]


def test_a_crop_is_an_exact_copy_of_its_window() -> None:
    step = AugmentStep(op=AugmentOp.RANDOM_CROP)
    seed = variant_seed("pixels", "crop", 1)
    draw = sample_step(step, seed)
    mapped = spatial_map(draw, *SIZE)  # type: ignore[arg-type]
    left, top = -mapped.transform.c, -mapped.transform.f
    with (
        _open(_marked()) as source,
        _open(AUGMENT.apply(step, _marked(), seed=seed, variant=1, draw=draw)) as result,
    ):
        window = source.crop(
            (int(left), int(top), int(left) + result.width, int(top) + result.height)
        )
        assert result.tobytes() == window.tobytes()


def test_a_perspective_keystone_fills_the_corners_it_leaves_bare_and_repeats_exactly() -> None:
    step = AugmentStep(op=AugmentOp.PERSPECTIVE, params={"max_distortion": 0.25, "fill": 77})
    draw = sample_step(step, SHOWCASE_SEED)
    assert isinstance(draw, PerspectiveDraw)
    image = Image.new("L", SIZE, 200)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    first = AUGMENT.apply(step, buffer.getvalue(), seed=SHOWCASE_SEED, variant=1, draw=draw)
    again = AUGMENT.apply(step, buffer.getvalue(), seed=SHOWCASE_SEED, variant=1, draw=draw)
    assert first == again
    with _open(first) as result:
        assert result.size == SIZE
        assert result.getpixel((0, 0)) == 77
        assert result.getpixel((SIZE[0] - 1, 0)) == 77
        assert result.getpixel((SIZE[0] // 2, SIZE[1] // 2)) == 200
        assert result.getpixel((0, SIZE[1] - 1)) == 200
