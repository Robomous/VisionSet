"""``vflip`` and ``rotate`` pixels land where the kernel moved the labels."""

from __future__ import annotations

import io
import random

import pytest
from PIL import Image

from visionset.kernel.domain import (
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    BboxGeometry,
    RecipeSpec,
    RotateDraw,
    mask_bitmap,
    mask_from_bitmap,
    mask_transformed,
    rotation_about_centre,
    variant_seed,
)
from visionset.kernel.domain.preprocessing_transform import _turned_box as _turned_label
from visionset.kernel.services.release_service import transformed_bytes
from visionset.preprocessing.pillow import ROTATE_FILL, PillowAugmentDriver, PillowResizeDriver

AUGMENT = PillowAugmentDriver()
DRIVERS = {"resize": PillowResizeDriver(), "augment": AUGMENT}
ROTATE = AugmentStep(op=AugmentOp.ROTATE, params={"max_degrees": 45.0})


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _with_box(size: tuple[int, int], box: tuple[int, int, int, int]) -> bytes:
    image = Image.new("L", size, 0)
    image.paste(255, box)
    return _png(image)


def _turned_box(size: tuple[int, int], box: BboxGeometry, degrees: float) -> BboxGeometry:
    turned, _ = _turned_label(
        box, rotation_about_centre(*size, degrees), float(size[0]), float(size[1])
    )
    assert isinstance(turned, BboxGeometry)
    return turned


@pytest.mark.parametrize(
    ("size", "box", "degrees"),
    [
        ((200, 100), (120, 30, 150, 50), 20.0),
        ((200, 100), (70, 30, 110, 50), -37.0),
        ((101, 63), (40, 20, 61, 43), 45.0),
        ((64, 64), (10, 40, 30, 50), 3.5),
    ],
)
def test_every_lit_pixel_of_a_turned_box_lies_inside_the_turned_label(
    size: tuple[int, int], box: tuple[int, int, int, int], degrees: float
) -> None:
    label = BboxGeometry(x=box[0], y=box[1], width=box[2] - box[0], height=box[3] - box[1])
    turned = _turned_box(size, label, degrees)

    out = _open(
        AUGMENT.apply(
            ROTATE, _with_box(size, box), seed=b"", variant=1, draw=RotateDraw(degrees=degrees)
        )
    )

    assert out.size == size
    lit = [(x, y) for y in range(size[1]) for x in range(size[0]) if out.getpixel((x, y))]
    assert lit
    for x, y in lit:
        assert turned.x - 1 <= x + 0.5 <= turned.x + turned.width + 1
        assert turned.y - 1 <= y + 0.5 <= turned.y + turned.height + 1
    centre = rotation_about_centre(*size, degrees)(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
    assert out.getpixel((int(centre[0]), int(centre[1]))) == 255


def test_the_uncovered_corners_fill_black_and_alpha_stays_opaque() -> None:
    image = Image.new("RGBA", (60, 40), (200, 150, 100, 255))
    out = _open(
        AUGMENT.apply(ROTATE, _png(image), seed=b"", variant=1, draw=RotateDraw(degrees=30.0))
    )
    assert out.mode == "RGBA"
    assert out.getpixel((0, 0)) == (ROTATE_FILL, ROTATE_FILL, ROTATE_FILL, 255)
    assert out.getpixel((30, 20)) == (200, 150, 100, 255)


@pytest.mark.parametrize("degrees", [30.0, -12.5])
@pytest.mark.parametrize(
    ("mode", "corner"),
    [
        ("L", 114),
        ("LA", (114, 255)),
        ("RGB", (114, 114, 114)),
        ("RGBA", (114, 114, 114, 255)),
        ("P", (114, 114, 114)),
        ("I;16", (114, 114, 114)),
    ],
)
def test_a_version_two_turn_fills_the_corners_with_its_grey_in_every_mode(
    mode: str, corner: object, degrees: float
) -> None:
    step = AugmentStep(op=AugmentOp.ROTATE, version=2, params={"max_degrees": 45.0, "fill": 114})
    draw = RotateDraw(version=2, degrees=degrees, fill=114)
    out = _open(
        AUGMENT.apply(step, _png(Image.new(mode, (60, 40))), seed=b"", variant=1, draw=draw)
    )
    assert out.size == (60, 40)
    for at in ((0, 0), (59, 0), (0, 39), (59, 39)):
        assert out.getpixel(at) == corner
    assert out.getpixel((30, 20)) != corner


def test_a_version_two_turn_filled_black_writes_the_pixels_version_one_writes() -> None:
    image = _png(Image.effect_noise((60, 40), 60).convert("RGB"))
    step = AugmentStep(op=AugmentOp.ROTATE, version=2)
    second = RotateDraw(version=2, degrees=30.0, fill=0)
    assert AUGMENT.apply(step, image, seed=b"", variant=1, draw=second) == AUGMENT.apply(
        ROTATE, image, seed=b"", variant=1, draw=RotateDraw(degrees=30.0)
    )


@pytest.mark.parametrize("degrees", [7.25, -19.0, 33.3, 45.0])
@pytest.mark.parametrize("size", [(37, 23), (40, 30)])
def test_the_kernel_mask_turn_reads_the_pixel_pillow_nearest_reads_up_to_its_rounding(
    degrees: float, size: tuple[int, int]
) -> None:
    width, height = size
    rng = random.Random(width * 1000 + int(degrees))
    bitmap = bytearray(rng.randint(0, 1) for _ in range(width * height))
    mask = mask_from_bitmap(bitmap, height=height, width=width)
    picture = Image.new("L", size)
    picture.putdata([255 * bitmap[x * height + y] for y in range(height) for x in range(width)])

    turn = rotation_about_centre(width, height, degrees)
    pillow = picture.transform(
        size, Image.Transform.AFFINE, turn.inverse().coefficients(), Image.Resampling.NEAREST
    )
    kernel = mask_bitmap(mask_transformed(mask, turn))

    # Pillow's nearest path steps in 16.16 fixed point, so a sample within a
    # few of its ulps of a pixel edge may round to the neighbour; nowhere else.
    inverse = turn.inverse()
    for x in range(width):
        for y in range(height):
            if (1 if pillow.getpixel((x, y)) else 0) != kernel[x * height + y]:
                sx, sy = inverse((x + 0.5, y + 0.5))
                assert min(abs(sx - round(sx)), abs(sy - round(sy))) < 2**-12


def test_vflip_mirrors_top_to_bottom_whatever_the_seed() -> None:
    image = Image.new("L", (40, 30), 0)
    image.putpixel((3, 7), 255)
    step = AugmentStep(op=AugmentOp.VFLIP)
    for k in (1, 2, 3):
        out = _open(AUGMENT.apply(step, _png(image), seed=variant_seed("r", "c", k), variant=k))
        assert [(x, y) for y in range(30) for x in range(40) if out.getpixel((x, y))] == [(3, 22)]


def test_vflip_twice_is_the_source_pixels() -> None:
    image = Image.new("RGB", (37, 23))
    image.putdata(
        [((x * 7) % 256, (y * 11) % 256, (x * y) % 256) for y in range(23) for x in range(37)]
    )
    step = AugmentStep(op=AugmentOp.VFLIP)
    once = AUGMENT.apply(step, _png(image), seed=SHOWCASE_SEED, variant=1)
    twice = _open(AUGMENT.apply(step, once, seed=SHOWCASE_SEED, variant=1))
    assert twice.tobytes() == image.tobytes()


def test_variant_zero_is_byte_identical_to_a_recipe_without_the_spatial_steps() -> None:
    source = _with_box((60, 40), (10, 10, 20, 20))
    spatial = RecipeSpec(
        target=None,
        steps=(ROTATE, AugmentStep(op=AugmentOp.VFLIP)),
        variants_per_asset=2,
    )
    content = "ef" * 32
    assert transformed_bytes(spatial, DRIVERS, source, content_hash=content, variant=0) == source
    assert transformed_bytes(spatial, DRIVERS, source, content_hash=content, variant=1) != source
