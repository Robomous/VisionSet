"""The Pillow driver's ``chromatic_aberration``, read back pixel by pixel."""

from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image

from visionset.kernel.domain import (
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    ChromaticAberrationDraw,
    variant_seed,
)
from visionset.preprocessing.pillow import PillowAugmentDriver

AUGMENT = PillowAugmentDriver()
STEP = AugmentStep(op=AugmentOp.CHROMATIC_ABERRATION, params={"max_shift": 0.005})
WIDTH, HEIGHT = 1000, 6


def _bytes_of(size: int, tag: str) -> bytes:
    return hashlib.shake_256(tag.encode()).digest(size)


def _source(mode: str = "RGB", fmt: str = "PNG") -> bytes:
    bands = len(mode)
    image = Image.frombytes(mode, (WIDTH, HEIGHT), _bytes_of(WIDTH * HEIGHT * bands, mode))
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _rows(band: Image.Image) -> list[bytes]:
    data = band.tobytes()
    return [data[y * WIDTH : (y + 1) * WIDTH] for y in range(HEIGHT)]


def test_the_showcase_moves_red_right_and_blue_left_by_two_pixels_and_keeps_green() -> None:
    source = _source()
    out = _open(AUGMENT.apply(STEP, source, seed=SHOWCASE_SEED, variant=1))

    with _open(source) as before:
        red, green, blue = before.split()
        moved_red, kept_green, moved_blue = out.split()
    assert kept_green.tobytes() == green.tobytes()
    for row, after in zip(_rows(red), _rows(moved_red), strict=True):
        assert after == row[:1] * 2 + row[:-2]
    for row, after in zip(_rows(blue), _rows(moved_blue), strict=True):
        assert after == row[2:] + row[-1:] * 2


def test_a_seeded_variant_is_the_same_bytes_every_time_and_differs_from_the_source() -> None:
    source = _source()
    seed = variant_seed("recipe", "content", 2)

    first = AUGMENT.apply(STEP, source, seed=seed, variant=2)
    second = AUGMENT.apply(STEP, source, seed=seed, variant=2)

    assert first == second
    assert _open(first).tobytes() != _open(source).tobytes()


@pytest.mark.parametrize(("mode", "fmt"), [("RGBA", "PNG"), ("RGB", "JPEG")])
def test_a_variant_keeps_its_size_format_and_alpha(mode: str, fmt: str) -> None:
    source = _source(mode, fmt)
    out = _open(AUGMENT.apply(STEP, source, seed=SHOWCASE_SEED, variant=1))

    with _open(source) as before:
        assert (out.format, out.size, out.mode) == (fmt, before.size, before.mode)
        if mode == "RGBA":
            assert out.getchannel("A").tobytes() == before.getchannel("A").tobytes()


def test_a_grey_picture_has_no_colour_to_separate() -> None:
    source = _source("L")
    out = _open(AUGMENT.apply(STEP, source, seed=SHOWCASE_SEED, variant=1))
    assert out.tobytes() == _open(source).tobytes()


def test_the_driver_applies_the_draw_it_is_handed() -> None:
    source = _source()
    down = ChromaticAberrationDraw(shift=0.005, degrees=270.0)
    out = _open(AUGMENT.apply(STEP, source, seed=SHOWCASE_SEED, variant=1, draw=down))

    with _open(source) as before:
        red = before.getchannel("R").tobytes()
    moved = out.getchannel("R").tobytes()
    # 270 degrees leaves a cosine of about 1e-16, so a value may round one level apart.
    pairs = zip(moved[2 * WIDTH :], red[: (HEIGHT - 2) * WIDTH], strict=True)
    assert max(abs(after - before) for after, before in pairs) <= 1
    assert moved[:WIDTH] == moved[WIDTH : 2 * WIDTH] == red[:WIDTH]
