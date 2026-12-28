# usage: from visionset.preprocessing.pillow import PillowResizeDriver, PillowAugmentDriver
"""The built-in drivers: Pillow doing the pixels for every v1 recipe step.

Both drivers decode, orient, transform and re-encode; they never move a
coordinate. The orientation step mirrors ingest — ``PillowImageProcessor``
bakes the EXIF turn in before it measures, so the manifest's width and height
already describe the oriented picture, and a driver that skipped the turn
would resize a picture the kernel's geometry never saw. Where a letterbox,
fill or centre crop lands and what a variant draws are read from the kernel,
never recomputed: an augmentation applies its step's draw from the variant's
plan.

Re-encoding keeps the source's format: a JPEG comes back a JPEG at quality 95
with its chroma subsampling kept, a PNG comes back a lossless PNG, and any
other encoding comes back a PNG. No metadata travels — the EXIF that named
the orientation is gone because the orientation is now in the pixels, and an
ICC profile or a text chunk would be a second input to bytes that should
depend on the pixels alone. Byte stability is promised within one environment
only: the same Pillow, the same codecs.
"""

from __future__ import annotations

import hashlib
import io
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final, assert_never

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps
from PIL.JpegImagePlugin import get_sampling

from visionset import __version__
from visionset.kernel.adapters.pillow_image_processor import eight_bit
from visionset.kernel.domain import (
    AugmentOp,
    AugmentStep,
    AutocontrastDraw,
    BrightnessContrastDraw,
    ChannelShiftDraw,
    ChromaticAberrationDraw,
    CoarseDropoutDraw,
    DownscaleDraw,
    FogDraw,
    GammaDraw,
    GaussianBlurDraw,
    GrayscaleDraw,
    HflipDraw,
    Homography,
    HueSaturationDraw,
    JpegDraw,
    MosaicDraw,
    MosaicTile,
    MotionBlurDraw,
    NoiseDraw,
    ObjectSafeCropDraw,
    PerspectiveDraw,
    RandomCropDraw,
    RandomResizedCropDraw,
    ResizeStep,
    ResizeStrategy,
    Rot90Draw,
    RotateDraw,
    ShadowDraw,
    ShearDraw,
    Step,
    StepDraw,
    TranslateDraw,
    VflipDraw,
    VignetteDraw,
    ZoomDraw,
    aberration_offset,
    canvas_fit,
    dropout_rects,
    rotation_about_centre,
    sample_step,
    spatial_map,
)
from visionset.kernel.errors import UnsupportedMedia

JPEG_QUALITY: Final = 95

#: The grey ``rotate`` v1, which declares no fill, gives the corners its turned
#: canvas no longer covers: black, opaque where the image has alpha.
ROTATE_FILL: Final = 0

#: The bytes a driver returns are always in one of these, keyed by Pillow's name.
#: Anything else the decoder can open — an MPO is a JPEG container — is written
#: as a PNG, the one lossless encoding every reader has.
MEDIA_TYPES: Final[dict[str, str]] = {"JPEG": "image/jpeg", "PNG": "image/png"}

#: Modes the transforms keep as they are. Everything else — palette, bilevel,
#: 16-bit, CMYK — is converted first: Pillow silently resamples a palette image
#: nearest-neighbour, and a letterbox canvas needs a mode a grey can be spelled in.
_KEPT_MODES: Final = frozenset({"L", "LA", "RGB", "RGBA"})
_ALPHA_MODES: Final = frozenset({"RGBA", "LA", "PA"})

_QUARTER_TURNS: Final = {
    1: Image.Transpose.ROTATE_90,
    2: Image.Transpose.ROTATE_180,
    3: Image.Transpose.ROTATE_270,
}


@dataclass(frozen=True)
class _Decoded:
    """An oriented, transform-ready image and what its bytes were encoded as."""

    image: Image.Image
    pillow_format: str
    jpeg_sampling: int


def _decode(data: bytes) -> _Decoded:
    with Image.open(io.BytesIO(data)) as opened:
        pillow_format = "JPEG" if opened.format == "MPO" else (opened.format or "")
        opened.load()
        sampling = get_sampling(opened) if pillow_format == "JPEG" else -1
        ImageOps.exif_transpose(opened, in_place=True)
        image = opened if opened.mode in _KEPT_MODES else _converted(opened)
        image = image.copy() if image is opened else image
    return _Decoded(image=image, pillow_format=pillow_format, jpeg_sampling=sampling)


def _converted(image: Image.Image) -> Image.Image:
    image = eight_bit(image)
    has_alpha = image.mode in _ALPHA_MODES or "transparency" in image.info
    return image.convert("RGBA" if has_alpha else "RGB")


def _encode(image: Image.Image, decoded: _Decoded) -> bytes:
    buffer = io.BytesIO()
    if decoded.pillow_format == "JPEG":
        options: dict[str, object] = {"quality": JPEG_QUALITY}
        if decoded.jpeg_sampling >= 0:
            options["subsampling"] = decoded.jpeg_sampling
        image.convert("RGB").save(buffer, format="JPEG", **options)
    else:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def media_type(data: bytes) -> str:
    """The media type of bytes a driver returned, or would return for this source."""
    with Image.open(io.BytesIO(data)) as opened:
        pillow_format = "JPEG" if opened.format == "MPO" else (opened.format or "")
    return MEDIA_TYPES.get(pillow_format, MEDIA_TYPES["PNG"])


def _pad_colour(mode: str, pad_value: int) -> tuple[int, ...]:
    bands = Image.getmodebands(mode)
    if mode in _ALPHA_MODES:
        return (pad_value,) * (bands - 1) + (255,)
    return (pad_value,) * bands


def _resample(source: tuple[int, int], target: tuple[int, int]) -> Image.Resampling:
    downscaling = target[0] * target[1] < source[0] * source[1]
    return Image.Resampling.LANCZOS if downscaling else Image.Resampling.BICUBIC


def _resized(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    if size[0] < 1 or size[1] < 1:
        raise UnsupportedMedia(
            f"letterboxing a {image.width}×{image.height} image leaves no pixels on one "
            f"side; choose a canvas closer to its aspect ratio or use the stretch strategy"
        )
    return image.resize(size, _resample(image.size, size), reducing_gap=None)


class PillowResizeDriver:
    """``resize`` steps: stretch to the size, or place on a canvas of it.

    Stretch is one ``Image.resize`` per axis, LANCZOS when the pixel count
    shrinks and BICUBIC when it grows. Letterbox, fill and center_crop read
    ``canvas_fit`` for the content size and offset and paste the resized
    content there on a canvas filled with ``pad_value`` — the same numbers the
    kernel used to place the annotations, so pixels and labels cannot disagree
    by a rounding. A negative offset puts part of the content off the canvas,
    which is the crop. None reads the seed or the variant: a resize is the same
    for every variant of an image.
    """

    step_kinds: frozenset[str] = frozenset({"resize"})
    version: str = __version__

    def apply(
        self,
        step: Step,
        image: bytes,
        *,
        seed: bytes,
        variant: int,
        draw: StepDraw | None = None,
    ) -> bytes:
        """The image at ``step.width × step.height``, re-encoded in its own format.

        Raises:
            UnsupportedMedia: a letterbox whose aspect ratio rounds one side of
                the content to zero pixels.
        """
        if not isinstance(step, ResizeStep):
            raise TypeError(f"{type(self).__name__} applies resize steps, not {step.kind!r}")
        decoded = _decode(image)
        with decoded.image as source:
            if step.strategy is ResizeStrategy.STRETCH:
                result = _resized(source, (step.width, step.height))
            else:
                result = _placed(source, step)
        with result:
            return _encode(result, decoded)


def _placed(source: Image.Image, step: ResizeStep) -> Image.Image:
    fit = canvas_fit(
        source.width,
        source.height,
        strategy=step.strategy,
        target_width=step.width,
        target_height=step.height,
    )
    canvas = Image.new(
        source.mode, (step.width, step.height), _pad_colour(source.mode, step.pad_value)
    )
    content = (fit.content_width, fit.content_height)
    if content == source.size:
        canvas.paste(source, (fit.offset_x, fit.offset_y))
        return canvas
    left, top = max(0, -fit.offset_x), max(0, -fit.offset_y)
    right = min(fit.content_width, step.width - fit.offset_x)
    bottom = min(fit.content_height, step.height - fit.offset_y)
    if (left, top, right, bottom) == (0, 0, *content):
        with _resized(source, content) as resized:
            canvas.paste(resized, (fit.offset_x, fit.offset_y))
        return canvas
    # Only the part of the content the canvas keeps is resampled, so a fill
    # of an extreme aspect ratio never builds its whole overflow in memory;
    # Pillow's box resample reads the same source pixels for those outputs.
    to_source_x = source.width / fit.content_width
    to_source_y = source.height / fit.content_height
    box = (left * to_source_x, top * to_source_y, right * to_source_x, bottom * to_source_y)
    with source.resize(
        (right - left, bottom - top), _resample(source.size, content), box=box, reducing_gap=None
    ) as window:
        canvas.paste(window, (fit.offset_x + left, fit.offset_y + top))
    return canvas


class PillowAugmentDriver:
    """``augment`` steps: a mirror, a turn, or a change of pixel values that moves nothing.

    The driver applies the step's ``draw`` from the variant's plan — the value
    the geometry transform moved the labels by — and samples it with the
    kernel's ``sample_step`` only when called without one, so the pixels land
    where the labels are either way. Variant 0 is the base image and is
    returned untouched apart from orientation and re-encoding, which is what a
    step applied to it means. ``operations`` is every ``(op, version)`` it
    applies, which the registry's ``drivers`` column is held to.

    ``rotate`` resamples bilinearly through the inverse of the kernel's own
    :func:`rotation_about_centre` map — the map the labels moved by — on a
    canvas of the source's size, the uncovered corners the draw's fill, or
    :data:`ROTATE_FILL` for version 1.
    ``translate``, ``zoom``, ``shear``, ``random_crop``,
    ``random_resized_crop`` and ``perspective`` resample through the inverse of
    the kernel's :func:`spatial_map` onto the canvas it names - Pillow's
    perspective transform for ``perspective``'s projective map, its affine one
    otherwise - the bare canvas the draw's fill: nearest for a map that moves
    whole pixels, which is then an exact copy, and bilinear otherwise.
    ``mosaic`` takes the three donor images as ``donors``, already through the
    recipe's resize, and pastes each source's
    tile of its draw: the source resized to the tile's scaled size as a resize
    step resizes, then cut at the tile's crop offset. A donor is converted to
    the base's mode, and the result is encoded in the base's format.

    Every other op keeps the canvas and every pixel's position. Alpha is carried
    untouched except where ``coarse_dropout`` fills a hole, which is opaque. A
    colour change leaves a grey picture as it is. ``jpeg`` hands a JPEG source
    back as the compressed bytes themselves, so it is encoded once, not twice.
    """

    step_kinds: frozenset[str] = frozenset({"augment"})
    version: str = __version__
    operations: frozenset[tuple[AugmentOp, int]] = frozenset(
        (op, 1)
        for op in (
            AugmentOp.HFLIP,
            AugmentOp.BRIGHTNESS_CONTRAST,
            AugmentOp.ROT90,
            AugmentOp.VFLIP,
            AugmentOp.ROTATE,
            AugmentOp.HUE_SATURATION,
            AugmentOp.GAMMA,
            AugmentOp.GRAYSCALE,
            AugmentOp.CHANNEL_SHIFT,
            AugmentOp.AUTOCONTRAST,
            AugmentOp.GAUSSIAN_BLUR,
            AugmentOp.MOTION_BLUR,
            AugmentOp.NOISE,
            AugmentOp.JPEG,
            AugmentOp.DOWNSCALE,
            AugmentOp.COARSE_DROPOUT,
            AugmentOp.SHADOW,
            AugmentOp.VIGNETTE,
            AugmentOp.TRANSLATE,
            AugmentOp.ZOOM,
            AugmentOp.SHEAR,
            AugmentOp.RANDOM_CROP,
            AugmentOp.RANDOM_RESIZED_CROP,
            AugmentOp.OBJECT_SAFE_CROP,
            AugmentOp.MOSAIC,
            AugmentOp.FOG,
            AugmentOp.PERSPECTIVE,
            AugmentOp.CHROMATIC_ABERRATION,
        )
    ) | {(AugmentOp.ROTATE, 2)}

    def apply(
        self,
        step: Step,
        image: bytes,
        *,
        seed: bytes,
        variant: int,
        draw: StepDraw | None = None,
        donors: Sequence[bytes] = (),
    ) -> bytes:
        """The variant this draw describes for one augmentation, in the source's format.

        ``donors`` are the images a ``mosaic`` draw composes beside this one, in
        the order its plan's snapshot names them; every other draw ignores them.
        """
        if not isinstance(step, AugmentStep):
            raise TypeError(f"{type(self).__name__} applies augment steps, not {step.kind!r}")
        if variant != 0:
            draw = sample_step(step, seed) if draw is None else draw
            if (draw.op, draw.version) != (step.op, step.version):
                raise ValueError(
                    f"a {draw.op.value} v{draw.version} draw cannot apply a "
                    f"{step.op.value} v{step.version} step"
                )
        decoded = _decode(image)
        with decoded.image as source:
            if isinstance(draw, JpegDraw):
                return _compressed(source, decoded, draw.quality)
            if isinstance(draw, MosaicDraw):
                return _encode(_composed(source, draw, donors), decoded)
            result = source if draw is None else _augmented(source, draw)
            return _encode(result, decoded)


def _composed(source: Image.Image, draw: MosaicDraw, donors: Sequence[bytes]) -> Image.Image:
    if len(donors) != len(draw.tiles) - 1:
        raise ValueError(
            f"a mosaic composes {len(draw.tiles) - 1} donor images, and {len(donors)} were given"
        )
    pictures = [source]
    for donor in donors:
        with _decode(donor).image as decoded:
            pictures.append(decoded.convert(source.mode))
    canvas = Image.new(source.mode, source.size, _pad_colour(source.mode, 0))
    for tile in draw.tiles:
        if tile.width == 0 or tile.height == 0:
            continue
        with _visible(pictures[tile.source], tile) as cut:
            canvas.paste(cut, (tile.x, tile.y))
    return canvas


def _visible(picture: Image.Image, tile: MosaicTile) -> Image.Image:
    # Only the window a tile shows is resampled: scaling a long, thin donor whole
    # to cover a tile can need orders of magnitude more pixels than the canvas.
    across = tile.scaled_width / picture.width
    down = tile.scaled_height / picture.height
    window = (
        tile.crop_x / across,
        tile.crop_y / down,
        (tile.crop_x + tile.width) / across,
        (tile.crop_y + tile.height) / down,
    )
    scaled = (tile.scaled_width, tile.scaled_height)
    return picture.resize(
        (tile.width, tile.height),
        _resample(picture.size, scaled),
        box=window,
        reducing_gap=None,
    )


def _augmented(source: Image.Image, draw: StepDraw) -> Image.Image:
    match draw:
        case HflipDraw():
            return ImageOps.mirror(source)
        case BrightnessContrastDraw(brightness=brightness, contrast=contrast):
            brightened = ImageEnhance.Brightness(source).enhance(brightness)
            return ImageEnhance.Contrast(brightened).enhance(contrast)
        case Rot90Draw(quarter_turns=turns):
            return source.transpose(_QUARTER_TURNS[turns])
        case VflipDraw():
            return ImageOps.flip(source)
        case RotateDraw(degrees=degrees, fill=fill):
            turn = rotation_about_centre(source.width, source.height, degrees)
            return source.transform(
                source.size,
                Image.Transform.AFFINE,
                turn.inverse().coefficients(),
                resample=Image.Resampling.BILINEAR,
                fillcolor=_pad_colour(source.mode, ROTATE_FILL if fill is None else fill),
            )
        case HueSaturationDraw(hue_degrees=hue, saturation=saturation):
            return _on_colour(source, lambda rgb: _hue_saturated(rgb, hue, saturation))
        case GammaDraw(gamma=gamma):
            table = [round(255 * (value / 255) ** gamma) for value in range(256)]
            return _on_bands(source, lambda grey: grey.point(table))
        case GrayscaleDraw():
            return _on_colour(source, lambda rgb: rgb.convert("L").convert("RGB"))
        case ChannelShiftDraw(red=red, green=green, blue=blue):
            return _on_colour(source, lambda rgb: rgb.point(_gains(red, green, blue)))
        case AutocontrastDraw(cutoff=cutoff):
            return _on_bands(
                source,
                lambda colour: ImageOps.autocontrast(colour, cutoff=cutoff, preserve_tone=True),
                whole=True,
            )
        case GaussianBlurDraw(radius=radius):
            return _on_bands(
                source, lambda one: one.filter(ImageFilter.GaussianBlur(radius)), whole=True
            )
        case MotionBlurDraw(length=length, axis=axis):
            half = (length - 1) / 2
            spread = (half, 0.0) if axis == "horizontal" else (0.0, half)
            return _on_bands(
                source, lambda one: one.filter(ImageFilter.BoxBlur(spread)), whole=True
            )
        case NoiseDraw(sigma=sigma, key=key):
            return _on_bands(source, lambda one: _noisy(one, sigma, key), whole=True)
        case JpegDraw():
            raise AssertionError("a jpeg draw is applied before decoding returns")
        case DownscaleDraw(scale=scale):
            return _on_bands(source, lambda one: _downscaled(one, scale), whole=True)
        case CoarseDropoutDraw() as dropout:
            filled = source.copy()
            colour = _pad_colour(source.mode, dropout.fill)
            for rect in dropout_rects(dropout, source.width, source.height):
                filled.paste(colour, rect)
            return filled
        case ShadowDraw(strength=strength, degrees=degrees):
            return _on_bands(source, lambda one: _shadowed(one, strength, degrees), whole=True)
        case VignetteDraw(strength=strength):
            return _on_bands(source, lambda one: _vignetted(one, strength), whole=True)
        case FogDraw(density=density):
            return _on_bands(source, lambda one: _hazed(one, density), whole=True)
        case ChromaticAberrationDraw() as aberration:
            dx, dy = aberration_offset(aberration, source.width)
            return _on_colour(source, lambda rgb: _fringed(rgb, dx, dy))
        case MosaicDraw():
            raise AssertionError("a mosaic draw is applied with its donors before this")
        case (
            TranslateDraw()
            | ZoomDraw()
            | ShearDraw()
            | RandomCropDraw()
            | RandomResizedCropDraw()
            | ObjectSafeCropDraw()
            | PerspectiveDraw()
        ):
            mapped = spatial_map(draw, source.width, source.height)
            projective = isinstance(mapped.transform, Homography)
            return source.transform(
                (mapped.width, mapped.height),
                Image.Transform.PERSPECTIVE if projective else Image.Transform.AFFINE,
                mapped.transform.inverse().coefficients(),
                resample=(
                    Image.Resampling.NEAREST if mapped.whole_pixels else Image.Resampling.BILINEAR
                ),
                fillcolor=_pad_colour(source.mode, mapped.fill),
            )
        case unreachable:
            assert_never(unreachable)


def _split_alpha(image: Image.Image) -> tuple[Image.Image, Image.Image | None]:
    if image.mode == "RGBA":
        return image.convert("RGB"), image.getchannel("A")
    if image.mode == "LA":
        return image.convert("L"), image.getchannel("A")
    return image, None


def _with_alpha(image: Image.Image, alpha: Image.Image | None) -> Image.Image:
    if alpha is None:
        return image
    image.putalpha(alpha)
    return image


def _on_colour(source: Image.Image, change: Callable[[Image.Image], Image.Image]) -> Image.Image:
    """``change`` applied to the colour of an RGB picture; a grey picture has none and is kept."""
    if source.mode not in ("RGB", "RGBA"):
        return source.copy()
    colour, alpha = _split_alpha(source)
    return _with_alpha(change(colour), alpha)


def _on_bands(
    source: Image.Image,
    change: Callable[[Image.Image], Image.Image],
    *,
    whole: bool = False,
) -> Image.Image:
    """``change`` applied to every band but alpha, which is carried untouched.

    ``whole`` hands it the colour image at once rather than one band at a time.
    """
    colour, alpha = _split_alpha(source)
    if whole or colour.mode == "L":
        return _with_alpha(change(colour), alpha)
    return _with_alpha(Image.merge(colour.mode, [change(band) for band in colour.split()]), alpha)


def _hue_saturated(rgb: Image.Image, hue_degrees: float, saturation: float) -> Image.Image:
    turn = round(hue_degrees / 360 * 256)
    hue, chroma, value = rgb.convert("HSV").split()
    hue = hue.point([(level + turn) % 256 for level in range(256)])
    chroma = chroma.point([min(255, round(level * saturation)) for level in range(256)])
    return Image.merge("HSV", (hue, chroma, value)).convert("RGB")


def _gains(*gains: float) -> list[int]:
    return [min(255, round(level * gain)) for gain in gains for level in range(256)]


#: How many uniform draws each noise sample averages: the mean of four is close
#: to normal, and its standard deviation over bytes is ``256 / sqrt(12 * 4)``.
_NOISE_TERMS: Final = 4
_NOISE_SPREAD: Final = 256 / math.sqrt(12 * _NOISE_TERMS)


#: Rows of noise derived at a time, so a large picture never holds its whole
#: noise field four times over.
_NOISE_STRIP: Final = 256


def _noisy(colour: Image.Image, sigma: float, key: int) -> Image.Image:
    """``colour`` plus near-Gaussian noise of ``sigma`` grey levels, derived from ``key`` alone.

    Every sample is the mean of four bytes of SHAKE-256 output keyed by the
    draw and the strip of rows it lies in, so the same draw adds the same noise
    on every machine without a random source; independently per band.
    """
    bands = len(colour.getbands())
    scale = sigma / _NOISE_SPREAD
    # Two halvings that each floor leave the mean of four bytes at 127.0, not 127.5.
    table = [max(0, min(255, 128 + round((level - 127.0) * scale))) for level in range(256)]
    noise = Image.new(colour.mode, colour.size)
    for top in range(0, colour.height, _NOISE_STRIP):
        size = (colour.width, min(_NOISE_STRIP, colour.height - top))
        count = size[0] * size[1] * bands
        terms = [
            Image.frombytes(
                colour.mode,
                size,
                hashlib.shake_256(f"visionset:noise:{key}:{top}:{term}".encode()).digest(count),
            )
            for term in range(_NOISE_TERMS)
        ]
        mean = ImageChops.add(
            ImageChops.add(terms[0], terms[1], scale=2.0),
            ImageChops.add(terms[2], terms[3], scale=2.0),
            scale=2.0,
        )
        noise.paste(mean.point(table * bands), (0, top))
    return ImageChops.add(colour, noise, scale=1.0, offset=-128)


def _compressed(source: Image.Image, decoded: _Decoded, quality: int) -> bytes:
    """The picture through a JPEG at ``quality``, encoded once more only if the source is not one.

    A JPEG source comes back as the compressed bytes themselves, its chroma
    subsampling kept; anything else is decoded from them and re-encoded in its
    own format, its alpha carried untouched.
    """
    colour, alpha = _split_alpha(source)
    buffer = io.BytesIO()
    options: dict[str, object] = {"quality": quality}
    if decoded.jpeg_sampling >= 0:
        options["subsampling"] = decoded.jpeg_sampling
    colour.save(buffer, format="JPEG", **options)
    if decoded.pillow_format == "JPEG" and alpha is None:
        return buffer.getvalue()
    with Image.open(io.BytesIO(buffer.getvalue())) as compressed:
        compressed.load()
        result = _with_alpha(compressed.convert(colour.mode), alpha)
    return _encode(result, decoded)


def _downscaled(source: Image.Image, scale: float) -> Image.Image:
    small = (max(1, round(source.width * scale)), max(1, round(source.height * scale)))
    with source.resize(small, Image.Resampling.BOX, reducing_gap=None) as shrunk:
        return shrunk.resize(source.size, Image.Resampling.BILINEAR, reducing_gap=None)


def _vignetted(colour: Image.Image, strength: float) -> Image.Image:
    """``colour`` darkened by up to ``strength`` toward its edges, untouched at the centre.

    Pillow's radial gradient is stretched to the frame, reaches full strength
    at the edge midpoints and is squared in integers, so the falloff is gentle
    near the centre and no float noise enters the mask.
    """
    with Image.radial_gradient("L") as radial:
        ramp = radial.resize(colour.size, Image.Resampling.BILINEAR).point(
            [min(255, level * 181 // 128) ** 2 // 255 for level in range(256)]
        )
    darker = ImageEnhance.Brightness(colour).enhance(1.0 - strength)
    return Image.composite(darker, colour, ramp)


#: The grey level every band is blended toward under fog, a light neutral haze.
_HAZE: Final = 200


def _hazed(colour: Image.Image, density: float) -> Image.Image:
    haze = Image.new(colour.mode, colour.size, (_HAZE,) * len(colour.getbands()))
    return Image.blend(colour, haze, density)


def _fringed(rgb: Image.Image, dx: float, dy: float) -> Image.Image:
    """``rgb`` with red moved by ``(dx, dy)`` pixels and blue by the negation; green stays."""
    red, green, blue = rgb.split()
    return Image.merge("RGB", (_moved(red, dx, dy), green, _moved(blue, -dx, -dy)))


def _moved(band: Image.Image, dx: float, dy: float) -> Image.Image:
    """``band`` moved by ``(dx, dy)`` pixels, its edge rows and columns repeated into the gap.

    The edge is repeated rather than filled, so a moved channel never brings a
    coloured stripe in at the border.
    """
    pad = math.ceil(max(abs(dx), abs(dy))) + 1
    width, height = band.size
    padded = Image.new(band.mode, (width + 2 * pad, height + 2 * pad))
    padded.paste(band, (pad, pad))
    for column, at in ((0, 0), (width - 1, width + pad)):
        edge = band.crop((column, 0, column + 1, height))
        padded.paste(edge.resize((pad, height), Image.Resampling.NEAREST), (at, pad))
    for row, at in ((pad, 0), (pad + height - 1, pad + height)):
        edge = padded.crop((0, row, width + 2 * pad, row + 1))
        padded.paste(edge.resize((width + 2 * pad, pad), Image.Resampling.NEAREST), (0, at))
    return padded.transform(
        band.size,
        Image.Transform.AFFINE,
        (1.0, 0.0, pad - dx, 0.0, 1.0, pad - dy),
        resample=Image.Resampling.BILINEAR,
    )


def _shadowed(colour: Image.Image, strength: float, degrees: float) -> Image.Image:
    """``colour`` darkened by ``strength`` at one side, fading linearly to nothing at the other.

    The ramp is Pillow's 256-level linear gradient sampled along the draw's
    direction, scaled so the frame's extent along it spans the gradient.
    """
    width, height = colour.size
    cos, sin = math.cos(math.radians(degrees)), -math.sin(math.radians(degrees))
    extent = abs(width * cos) + abs(height * sin) or 1.0
    step = 254 / extent
    offset = 128 - step * (width / 2 * cos + height / 2 * sin)
    ramp = Image.linear_gradient("L").transform(
        colour.size,
        Image.Transform.AFFINE,
        (0.0, 0.0, 128.0, step * cos, step * sin, offset),
        resample=Image.Resampling.BILINEAR,
    )
    darker = ImageEnhance.Brightness(colour).enhance(1.0 - strength)
    return Image.composite(colour, darker, ramp)
