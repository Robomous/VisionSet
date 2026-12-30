"""The Pillow driver's photometric, degradation and occlusion ops, read back pixel by pixel."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pytest
from PIL import Image, ImageStat
from tests.fixtures.augmentation_goldens import source_image
from tests.fixtures.media import write_jpeg_with_a_mistyped_exif_tag

from visionset.kernel.domain import (
    PIXEL_VALUE_OPS,
    SHOWCASE_SEED,
    AugmentOp,
    AugmentStep,
    CoarseDropoutDraw,
    FogDraw,
    JpegDraw,
    NoiseDraw,
    ShadowDraw,
    VignetteDraw,
    dropout_rects,
    sample_step,
    variant_seed,
)
from visionset.preprocessing.pillow import PillowAugmentDriver

AUGMENT = PillowAugmentDriver()
NEW_OPS = tuple(
    op for op in AugmentOp if op in PIXEL_VALUE_OPS and op is not AugmentOp.BRIGHTNESS_CONTRAST
) + (AugmentOp.COARSE_DROPOUT,)


def _encoded(image: Image.Image, fmt: str, **options: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **options)  # type: ignore[arg-type]
    return buffer.getvalue()


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _rgba() -> bytes:
    with _open(source_image()) as rgb:
        image = rgb.convert("RGBA")
    image.putalpha(Image.linear_gradient("L").resize(image.size))
    return _encoded(image, "PNG")


@pytest.mark.parametrize("op", NEW_OPS, ids=str)
def test_a_variant_keeps_its_size_format_and_alpha(op: AugmentOp) -> None:
    for fmt in ("PNG", "JPEG"):
        source = _rgba() if fmt == "PNG" else source_image()
        if fmt == "JPEG":
            with _open(source) as rgb:
                source = _encoded(rgb, "JPEG", quality=95)
        seed = variant_seed("recipe", "content", 3)

        with (
            _open(source) as before,
            _open(AUGMENT.apply(AugmentStep(op=op), source, seed=seed, variant=3)) as after,
        ):
            assert (after.format, after.size, after.mode) == (fmt, before.size, before.mode)
            # A hole is filled opaque, as the corners a turn uncovers are.
            if fmt == "PNG" and op is not AugmentOp.COARSE_DROPOUT:
                assert after.getchannel("A").tobytes() == before.getchannel("A").tobytes()


def test_grayscale_leaves_every_pixel_grey() -> None:
    out = _open(
        AUGMENT.apply(
            AugmentStep(op=AugmentOp.GRAYSCALE), source_image(), seed=SHOWCASE_SEED, variant=1
        )
    )
    assert out.mode == "RGB"
    red, green, blue = (band.tobytes() for band in out.split())
    assert red == green == blue


def test_a_grey_picture_has_no_colour_to_shift() -> None:
    grey = _encoded(Image.linear_gradient("L").resize((37, 23)), "PNG")
    for op in (AugmentOp.HUE_SATURATION, AugmentOp.CHANNEL_SHIFT, AugmentOp.GRAYSCALE):
        out = AUGMENT.apply(AugmentStep(op=op), grey, seed=SHOWCASE_SEED, variant=1)
        assert _open(out).tobytes() == _open(grey).tobytes()


def test_the_holes_are_filled_and_nothing_else_moves() -> None:
    step = AugmentStep(op=AugmentOp.COARSE_DROPOUT, params={"fill": 77})
    seed = variant_seed("recipe", "content", 5)
    draw = sample_step(step, seed)
    assert isinstance(draw, CoarseDropoutDraw)
    source = _open(source_image())
    out = _open(AUGMENT.apply(step, source_image(), seed=seed, variant=5))
    rects = dropout_rects(draw, source.width, source.height)

    for y in range(source.height):
        for x in range(source.width):
            inside = any(
                left <= x < right and top <= y < bottom for left, top, right, bottom in rects
            )
            assert out.getpixel((x, y)) == ((77, 77, 77) if inside else source.getpixel((x, y)))


def test_noise_is_derived_from_its_draw_alone_and_has_the_drawn_spread() -> None:
    flat = _encoded(Image.new("L", (128, 128), 128), "PNG")
    step = AugmentStep(op=AugmentOp.NOISE)

    def noisy(sigma: float, key: int) -> Image.Image:
        draw = NoiseDraw(sigma=sigma, key=key)
        return _open(AUGMENT.apply(step, flat, seed=b"\0" * 32, variant=1, draw=draw))

    first, again, other = noisy(20.0, 7), noisy(20.0, 7), noisy(20.0, 8)
    assert first.tobytes() == again.tobytes() != other.tobytes()
    stats = ImageStat.Stat(first)
    assert stats.mean[0] == pytest.approx(128, abs=1.0)
    assert stats.stddev[0] == pytest.approx(20.0, rel=0.1)


def test_a_jpeg_source_is_compressed_once_at_the_drawn_quality() -> None:
    with _open(source_image()) as rgb:
        source = _encoded(rgb, "JPEG", quality=95)
    with _open(source) as decoded:
        expected = _encoded(decoded, "JPEG", quality=20, subsampling=2)

    out = AUGMENT.apply(
        AugmentStep(op=AugmentOp.JPEG),
        source,
        seed=b"\0" * 32,
        variant=1,
        draw=JpegDraw(quality=20),
    )

    assert out == expected


def test_a_png_source_keeps_the_compression_artefacts_losslessly() -> None:
    out = AUGMENT.apply(
        AugmentStep(op=AugmentOp.JPEG),
        source_image(),
        seed=b"\0" * 32,
        variant=1,
        draw=JpegDraw(quality=5),
    )
    with _open(out) as compressed, _open(source_image()) as source:
        assert compressed.format == "PNG"
        assert compressed.tobytes() != source.tobytes()


def test_a_shadow_darkens_the_side_it_names_and_leaves_the_other() -> None:
    flat = _encoded(Image.new("RGB", (64, 32), (200, 200, 200)), "PNG")
    out = _open(
        AUGMENT.apply(
            AugmentStep(op=AugmentOp.SHADOW),
            flat,
            seed=b"\0" * 32,
            variant=1,
            draw=ShadowDraw(strength=0.5, degrees=0.0),
        )
    )
    left, right = out.getpixel((0, 16)), out.getpixel((63, 16))
    assert left[0] == pytest.approx(100, abs=4)
    assert right[0] == pytest.approx(200, abs=4)


def test_a_vignette_darkens_the_edges_and_leaves_the_centre() -> None:
    flat = _encoded(Image.new("RGB", (64, 64), (200, 200, 200)), "PNG")
    out = _open(
        AUGMENT.apply(
            AugmentStep(op=AugmentOp.VIGNETTE),
            flat,
            seed=b"\0" * 32,
            variant=1,
            draw=VignetteDraw(strength=0.5),
        )
    )
    assert out.getpixel((32, 32))[0] == pytest.approx(200, abs=4)
    assert out.getpixel((0, 32))[0] == pytest.approx(100, abs=4)
    assert out.getpixel((0, 0))[0] == pytest.approx(100, abs=4)


def test_a_vignette_is_byte_identical_across_runs() -> None:
    step = AugmentStep(op=AugmentOp.VIGNETTE)
    seed = variant_seed("recipe", "content", 2)

    first = AUGMENT.apply(step, source_image(), seed=seed, variant=2)
    again = AUGMENT.apply(step, source_image(), seed=seed, variant=2)

    assert first == again
    assert (
        hashlib.sha256(_open(first).tobytes()).hexdigest()
        == "587572c220817495f851065cfaa24cfb64bf69c38df8aedeec5dbc9e21a15120"
    )


@pytest.mark.parametrize("mode", ["RGB", "L"])
def test_fog_blends_every_pixel_toward_the_grey_haze_by_its_density(mode: str) -> None:
    levels = (0, 100, 255)
    source = Image.new(mode, (3, 1))
    for x, level in enumerate(levels):
        source.putpixel((x, 0), (level,) * len(source.getbands()) if mode == "RGB" else level)
    step = AugmentStep(op=AugmentOp.FOG)

    def fogged() -> bytes:
        return AUGMENT.apply(
            step, _encoded(source, "PNG"), seed=b"\0" * 32, variant=1, draw=FogDraw(density=0.5)
        )

    first = fogged()
    out = _open(first)
    assert out.mode == mode
    for x, level in enumerate(levels):
        expected = round(level * 0.5 + 200 * 0.5)
        pixel = out.getpixel((x, 0))
        assert (pixel if mode == "L" else pixel[0]) == pytest.approx(expected, abs=1)
    assert fogged() == first


def test_a_mistyped_exif_tag_still_gives_an_upright_variant(tmp_path: Path) -> None:
    content = write_jpeg_with_a_mistyped_exif_tag(tmp_path / "a.jpg").read_bytes()

    out = AUGMENT.apply(AugmentStep(op=AugmentOp.GRAYSCALE), content, seed=SHOWCASE_SEED, variant=1)

    assert _open(out).size == (24, 32)
