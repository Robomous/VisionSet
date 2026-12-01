# usage: from visionset.kernel.domain import VariantPlan, sample_plan, sample_step
"""One variant's draws, sampled once and read by both sides of the export seam.

A :class:`VariantPlan` is everything random about variant ``k`` of one image
under one recipe: a :data:`StepDraw` per augmentation step, in recipe order.
It is a value — a function of ``(recipe, content hash, k)`` and nothing else —
so the geometry transform and the pixel driver read the same plan whether it
was sampled once and handed to both or sampled on each side: there is nothing
else it could be. A preview shows one, and a per-output provenance record can
serialize one. A recipe holding a step that reads labels adds one input, the
:class:`ObjectSnapshot` of the image's labels, read once and carried on the
plan, so its plan is a function of ``(recipe, content hash, snapshot, k)``.

The legacy operations keep reading the fixed words of the variant seed they
always read — brightness word 1, contrast word 2, rot90 word 3 — so every
plan draws exactly what the seed-reading functions in
:mod:`~visionset.kernel.domain.preprocessing` drew before plans existed. An
operation registered after them reads its own :class:`StepStream` instead,
derived from the seed and the step's ``(op, version)`` under a domain tag, so
under one variant seed a step's draw never depends on which other steps the
recipe holds. (The seed itself digests the recipe hash, so changing the steps
changes every seed, as it always has.)
Nothing here keeps state, reads a clock or touches a global random source.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from math import ceil, exp, floor, log, sqrt
from typing import Annotated, Final, Literal, assert_never

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain.affine import Affine, scaling, shearing, translation
from visionset.kernel.domain.preprocessing import (
    CUTOFF,
    FILL,
    HOLES,
    MAX_ASPECT,
    MAX_DEGREES,
    MAX_GAMMA,
    MAX_HUE,
    MAX_LENGTH,
    MAX_RADIUS,
    MAX_SATURATION,
    MAX_SHEAR,
    MAX_SHIFT,
    MAX_SIGMA,
    MAX_SIZE,
    MAX_STRENGTH,
    MAX_TRANSLATE,
    MAX_ZOOM,
    MIN_AREA,
    MIN_QUALITY,
    MIN_SCALE,
    MIN_SIZE,
    OBJECT_MIN_SIZE,
    PAD_FILL,
    SHOWCASE_SEED,
    AugmentOp,
    AugmentParameter,
    AugmentStep,
    RecipeSpec,
    brightness_contrast_factors,
    recipe_hash,
    recipe_reads_labels,
    rot90_quarter_turns,
    variant_seed,
)
from visionset.kernel.domain.release import canonical_bytes, sha256_hex

STEP_STREAM_DOMAIN: Final = b"visionset:augment:step-stream:1\x00"
"""The tag every step stream's key is digested under, apart from every other digest here."""

OBJECT_SNAPSHOT_DOMAIN: Final = b"visionset:augment:object-snapshot:1\x00"
"""The tag an :class:`ObjectSnapshot`'s digest is taken under, apart from every other digest."""

JPEG_MAX_QUALITY: Final = 95
"""The highest quality a ``jpeg`` step draws, the quality a JPEG source is re-encoded at."""


class HflipDraw(BaseModel):
    """``hflip`` draws nothing: every variant mirrors."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.HFLIP] = AugmentOp.HFLIP
    version: int = Field(default=1, ge=1)


class BrightnessContrastDraw(BaseModel):
    """The two enhancement factors, brightness applied before contrast."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.BRIGHTNESS_CONTRAST] = AugmentOp.BRIGHTNESS_CONTRAST
    version: int = Field(default=1, ge=1)
    brightness: float
    contrast: float


class Rot90Draw(BaseModel):
    """How many counter-clockwise quarter turns: never 0, which would be the base image."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.ROT90] = AugmentOp.ROT90
    version: int = Field(default=1, ge=1)
    quarter_turns: int = Field(ge=1, le=3)


class VflipDraw(BaseModel):
    """``vflip`` draws nothing: every variant mirrors top to bottom."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.VFLIP] = AugmentOp.VFLIP
    version: int = Field(default=1, ge=1)


class RotateDraw(BaseModel):
    """The angle one variant turns by, in degrees, counter-clockwise on screen when positive.

    Never 0, which would be the base image, and never beyond the step's
    ``max_degrees``. The turn is about the image centre and keeps the canvas size.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.ROTATE] = AugmentOp.ROTATE
    version: int = Field(default=1, ge=1)
    degrees: float = Field(allow_inf_nan=False)

    @field_validator("degrees")
    @classmethod
    def _turns(cls, value: float) -> float:
        if value == 0.0:
            raise ValueError("a rotate draw of 0 degrees would be the base image")
        if MAX_DEGREES.maximum is not None and abs(value) > MAX_DEGREES.maximum:
            raise ValueError(f"a rotate draw turns at most {MAX_DEGREES.maximum} degrees")
        return value


_Fraction = Annotated[float, Field(ge=0.0, le=1.0, allow_inf_nan=False)]


class HueSaturationDraw(BaseModel):
    """The hue turn in degrees and the saturation factor, hue applied first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.HUE_SATURATION] = AugmentOp.HUE_SATURATION
    version: int = Field(default=1, ge=1)
    hue_degrees: float = Field(ge=-180.0, le=180.0, allow_inf_nan=False)
    saturation: float = Field(ge=0.0, le=2.0, allow_inf_nan=False)


class GammaDraw(BaseModel):
    """The exponent every colour channel is raised to, over values scaled to ``[0, 1]``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.GAMMA] = AugmentOp.GAMMA
    version: int = Field(default=1, ge=1)
    gamma: float = Field(gt=0.0, allow_inf_nan=False)


class GrayscaleDraw(BaseModel):
    """``grayscale`` draws nothing: every variant loses its colour."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.GRAYSCALE] = AugmentOp.GRAYSCALE
    version: int = Field(default=1, ge=1)


class ChannelShiftDraw(BaseModel):
    """One gain per colour channel."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.CHANNEL_SHIFT] = AugmentOp.CHANNEL_SHIFT
    version: int = Field(default=1, ge=1)
    red: float = Field(ge=0.0, le=2.0, allow_inf_nan=False)
    green: float = Field(ge=0.0, le=2.0, allow_inf_nan=False)
    blue: float = Field(ge=0.0, le=2.0, allow_inf_nan=False)


class AutocontrastDraw(BaseModel):
    """``autocontrast`` draws nothing; the cutoff is the step's, carried so the plan says it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.AUTOCONTRAST] = AugmentOp.AUTOCONTRAST
    version: int = Field(default=1, ge=1)
    cutoff: float = Field(ge=0.0, le=49.0, allow_inf_nan=False)


class GaussianBlurDraw(BaseModel):
    """The Gaussian blur radius, in pixels."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.GAUSSIAN_BLUR] = AugmentOp.GAUSSIAN_BLUR
    version: int = Field(default=1, ge=1)
    radius: float = Field(gt=0.0, allow_inf_nan=False)


class MotionBlurDraw(BaseModel):
    """How many pixels a variant is smeared over, and along which axis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.MOTION_BLUR] = AugmentOp.MOTION_BLUR
    version: int = Field(default=1, ge=1)
    length: int = Field(ge=3)
    axis: Literal["horizontal", "vertical"]


class NoiseDraw(BaseModel):
    """The noise's standard deviation in grey levels, and the key its samples are derived from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.NOISE] = AugmentOp.NOISE
    version: int = Field(default=1, ge=1)
    sigma: float = Field(gt=0.0, allow_inf_nan=False)
    key: int = Field(ge=0, le=0xFFFFFFFF)


class JpegDraw(BaseModel):
    """The JPEG quality a variant is compressed at."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.JPEG] = AugmentOp.JPEG
    version: int = Field(default=1, ge=1)
    quality: int = Field(ge=1, le=95)


class DownscaleDraw(BaseModel):
    """The factor a variant is shrunk by before it is scaled back to its own size."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.DOWNSCALE] = AugmentOp.DOWNSCALE
    version: int = Field(default=1, ge=1)
    scale: float = Field(gt=0.0, lt=1.0, allow_inf_nan=False)


class DropoutHole(BaseModel):
    """One filled rectangle, as fractions of the canvas it lands on, so it fits any size."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    x: _Fraction
    y: _Fraction
    width: _Fraction
    height: _Fraction


class CoarseDropoutDraw(BaseModel):
    """The rectangles a variant fills, and the grey it fills them with."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.COARSE_DROPOUT] = AugmentOp.COARSE_DROPOUT
    version: int = Field(default=1, ge=1)
    holes: tuple[DropoutHole, ...] = Field(min_length=1)
    fill: int = Field(ge=0, le=255)


class ShadowDraw(BaseModel):
    """How dark the shadowed side is, and where it lies.

    ``degrees`` points from the shadowed side to the lit one, counter-clockwise
    on screen from the positive x axis, so 0 shadows the left edge.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.SHADOW] = AugmentOp.SHADOW
    version: int = Field(default=1, ge=1)
    strength: float = Field(gt=0.0, lt=1.0, allow_inf_nan=False)
    degrees: float = Field(ge=0.0, lt=360.0, allow_inf_nan=False)


class TranslateDraw(BaseModel):
    """How far one variant moves, as shares of the canvas's width and height, and its fill."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.TRANSLATE] = AugmentOp.TRANSLATE
    version: int = Field(default=1, ge=1)
    x: float = Field(ge=-0.5, le=0.5, allow_inf_nan=False)
    y: float = Field(ge=-0.5, le=0.5, allow_inf_nan=False)
    fill: int = Field(ge=0, le=255)


class ZoomDraw(BaseModel):
    """The factor one variant is scaled by about the canvas centre, never 1, and its fill."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.ZOOM] = AugmentOp.ZOOM
    version: int = Field(default=1, ge=1)
    factor: float = Field(ge=0.5, le=1.5, allow_inf_nan=False)
    fill: int = Field(ge=0, le=255)

    @field_validator("factor")
    @classmethod
    def _scales(cls, value: float) -> float:
        if value == 1.0:
            raise ValueError("a zoom draw of 1 would be the base image")
        return value


class ShearDraw(BaseModel):
    """The angle one variant is sheared by along one axis, never 0, and its fill."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.SHEAR] = AugmentOp.SHEAR
    version: int = Field(default=1, ge=1)
    degrees: float = Field(allow_inf_nan=False)
    axis: Literal["horizontal", "vertical"]
    fill: int = Field(ge=0, le=255)

    @field_validator("degrees")
    @classmethod
    def _shears(cls, value: float) -> float:
        if value == 0.0:
            raise ValueError("a shear draw of 0 degrees would be the base image")
        if MAX_SHEAR.maximum is not None and abs(value) > MAX_SHEAR.maximum:
            raise ValueError(f"a shear draw leans at most {MAX_SHEAR.maximum} degrees")
        return value


class CropWindow(BaseModel):
    """A window as shares of the canvas it lands on, so it fits any size, and lies on it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    x: _Fraction
    y: _Fraction
    width: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)
    height: float = Field(gt=0.0, le=1.0, allow_inf_nan=False)


class RandomCropDraw(BaseModel):
    """The window one variant keeps; the variant is the window's size."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.RANDOM_CROP] = AugmentOp.RANDOM_CROP
    version: int = Field(default=1, ge=1)
    window: CropWindow


class ObjectSafeCropDraw(BaseModel):
    """The window one variant keeps, chosen to hold one object whole; the variant is its size.

    ``objects`` is how many objects the snapshot held and ``target`` the one
    the window holds, counted from 1 in the snapshot's order. ``fallback``
    says the draw alone did not choose the window: ``no_objects`` - the image
    holds none, and the window is the first draw's size, centred - or
    ``widened`` - no window drawn within the bounded attempts held the object
    drawn with it, and the first is widened to hold the first object drawn.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.OBJECT_SAFE_CROP] = AugmentOp.OBJECT_SAFE_CROP
    version: int = Field(default=1, ge=1)
    window: CropWindow
    objects: int = Field(ge=0)
    target: int | None = Field(default=None, ge=1)
    fallback: Literal["no_objects", "widened"] | None = None


class RandomResizedCropDraw(BaseModel):
    """The window one variant keeps, scaled back to the canvas it was cut from.

    ``fallback`` says no draw fitted the canvas within the bounded attempts and
    the window is the first draw's area at the canvas's own ratio, centred.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: Literal[AugmentOp.RANDOM_RESIZED_CROP] = AugmentOp.RANDOM_RESIZED_CROP
    version: int = Field(default=1, ge=1)
    window: CropWindow
    fallback: bool = False


StepDraw = Annotated[
    HflipDraw
    | BrightnessContrastDraw
    | Rot90Draw
    | VflipDraw
    | RotateDraw
    | HueSaturationDraw
    | GammaDraw
    | GrayscaleDraw
    | ChannelShiftDraw
    | AutocontrastDraw
    | GaussianBlurDraw
    | MotionBlurDraw
    | NoiseDraw
    | JpegDraw
    | DownscaleDraw
    | CoarseDropoutDraw
    | ShadowDraw
    | TranslateDraw
    | ZoomDraw
    | ShearDraw
    | RandomCropDraw
    | RandomResizedCropDraw
    | ObjectSafeCropDraw,
    Field(discriminator="op"),
]
"""What one augmentation step drew for one variant, discriminated by ``op``."""


_Coordinate = Annotated[float, Field(allow_inf_nan=False)]
ObjectBox = tuple[_Coordinate, _Coordinate, _Coordinate, _Coordinate]
"""One object's axis-aligned bounding box, ``(left, top, right, bottom)`` in canvas pixels."""


class ObjectSnapshot(BaseModel):
    """The labels a step that reads them chooses its draw from, as it reads them.

    ``width × height`` is the canvas the step runs on - the image after the
    resize, before any step that moves a label - and ``boxes`` holds every
    object's bounding box on it in the pixel-edge frame, sorted, so the order
    labels were written in never changes a draw. A label with no position, an
    image-level tag or a keypoint set wholly unlabeled, is not an object, and
    neither is one lying partly off the canvas, which no window holds whole. The
    snapshot is read from the immutable manifest once per image, and
    :meth:`digest` names it in the variant's seed and in its content key.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    width: int = Field(ge=1)
    height: int = Field(ge=1)
    boxes: tuple[ObjectBox, ...] = ()

    @field_validator("boxes")
    @classmethod
    def _canonical(cls, value: tuple[ObjectBox, ...]) -> tuple[ObjectBox, ...]:
        for left, top, right, bottom in value:
            if right < left or bottom < top:
                raise ValueError("an object box's right and bottom lie at or past its left and top")
        return tuple(sorted(value))

    @model_validator(mode="after")
    def _on_the_canvas(self) -> ObjectSnapshot:
        for left, top, right, bottom in self.boxes:
            if left < 0 or top < 0 or right > self.width or bottom > self.height:
                raise ValueError("an object box lies wholly on the canvas")
        return self

    def digest(self) -> str:
        """The sha256 of the snapshot's canonical bytes, under :data:`OBJECT_SNAPSHOT_DOMAIN`."""
        return sha256_hex(OBJECT_SNAPSHOT_DOMAIN + canonical_bytes(self))


class VariantPlan(BaseModel):
    """Every draw of variant ``variant`` of one image under one recipe.

    ``draws`` holds one entry per augmentation step, in the recipe's order.
    ``showcase`` says the draws are each step at its declared strength — a
    preview's plan — rather than seeded ones; an export's plans never set it.
    ``objects`` is the snapshot a recipe holding a step that reads labels was
    sampled from, and is ``None``, and left out of the serialized plan, for
    every other recipe.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    recipe_hash: str
    content_hash: str
    variant: int = Field(ge=1)
    showcase: bool = False
    objects: ObjectSnapshot | None = Field(default=None, exclude_if=lambda value: value is None)
    draws: tuple[StepDraw, ...]

    def seed(self) -> bytes:
        """The digest this plan was sampled from: the variant seed, or :data:`SHOWCASE_SEED`."""
        if self.showcase:
            return SHOWCASE_SEED
        return variant_seed(
            self.recipe_hash,
            self.content_hash,
            self.variant,
            None if self.objects is None else self.objects.digest(),
        )

    def draw_for(self, step: AugmentStep) -> StepDraw:
        """The draw for one of the recipe's augmentation steps.

        Raises:
            ValueError: the plan holds no draw for that step's op and version.
        """
        for draw in self.draws:
            if draw.op is step.op and draw.version == step.version:
                return draw
        raise ValueError(f"this plan holds no draw for {step.op.value} version {step.version}")


@dataclass(frozen=True)
class StepStream:
    """An unbounded, index-addressed sequence of 32-bit words for one step of one variant.

    Word ``i`` is word ``i % 8`` of ``sha256(key || i // 8)``, where ``key`` is
    ``sha256(STEP_STREAM_DOMAIN || op || 0 || version || 0 || seed)``. Reading
    is by position, never by cursor, so a parameter's draw stays at the word it
    was given whatever else the operation reads.
    """

    key: bytes = field(repr=False)

    @classmethod
    def of(cls, seed: bytes, op: str, version: int) -> StepStream:
        """The stream of the step ``(op, version)`` under one variant seed."""
        material = b"\x00".join((op.encode(), str(version).encode(), seed))
        return cls(key=hashlib.sha256(STEP_STREAM_DOMAIN + material).digest())

    def word(self, index: int) -> int:
        """Word ``index`` of the stream, in ``[0, 2**32)``."""
        if index < 0:
            raise ValueError(f"a stream word index is never negative, not {index}")
        block = hashlib.sha256(self.key + (index // 8).to_bytes(8, "big")).digest()
        offset = 4 * (index % 8)
        return int.from_bytes(block[offset : offset + 4], "big")

    def fraction(self, index: int) -> float:
        """Word ``index`` as a fraction in ``[0, 1]``, the legacy draws' scaling."""
        return self.word(index) / 0xFFFFFFFF

    def uniform(self, index: int, low: float, high: float) -> float:
        """A value in ``[low, high]`` read from word ``index``."""
        return low + (high - low) * self.fraction(index)


def step_stream(seed: bytes, step: AugmentStep) -> StepStream:
    """The independent stream an operation registered after the legacy three draws from.

    A sampler for such an operation must answer :data:`SHOWCASE_SEED` with its
    declared strength before it reads the stream, as the legacy draws do.
    """
    return StepStream.of(seed, step.op.value, step.version)


#: Which words of its own stream ``rotate`` v1 reads: the magnitude, then the sign.
_ROTATE_MAGNITUDE_WORD: Final = 0
_ROTATE_SIGN_WORD: Final = 1


def rotate_degrees(step: AugmentStep, seed: bytes) -> float:
    """The angle a ``rotate`` step turns this variant by, in ``[-max_degrees, max_degrees]``.

    The magnitude is ``max_degrees · (w + 1) / 2**32`` for word 0 of the
    step's stream, so it lies in ``(0, max_degrees]`` and is never 0; the low
    bit of word 1 is the sign, odd for counter-clockwise. :data:`SHOWCASE_SEED`
    answers ``max_degrees``, the declared strength, turning counter-clockwise.
    """
    max_degrees = float(step.parameter_value(MAX_DEGREES.name))
    if seed == SHOWCASE_SEED:
        return max_degrees
    stream = step_stream(seed, step)
    magnitude = max_degrees * (stream.word(_ROTATE_MAGNITUDE_WORD) + 1) / 2**32
    return magnitude if stream.word(_ROTATE_SIGN_WORD) & 1 else -magnitude


def _parameter(step: AugmentStep, parameter: AugmentParameter) -> float:
    return float(step.parameter_value(parameter.name))


def _whole(step: AugmentStep, parameter: AugmentParameter) -> int:
    return int(step.parameter_value(parameter.name))


def _open_below(stream: StepStream, index: int, bound: float) -> float:
    """A value in ``(0, bound]`` from word ``index``: never 0, so a draw always does something."""
    return bound * (stream.word(index) + 1) / 2**32


def _hue_saturation(step: AugmentStep, seed: bytes) -> HueSaturationDraw:
    hue, saturation = _parameter(step, MAX_HUE), _parameter(step, MAX_SATURATION)
    if seed == SHOWCASE_SEED:
        return HueSaturationDraw(version=step.version, hue_degrees=hue, saturation=1 + saturation)
    stream = step_stream(seed, step)
    return HueSaturationDraw(
        version=step.version,
        hue_degrees=stream.uniform(0, -hue, hue),
        saturation=stream.uniform(1, 1 - saturation, 1 + saturation),
    )


def _gamma(step: AugmentStep, seed: bytes) -> GammaDraw:
    bound = _parameter(step, MAX_GAMMA)
    if seed == SHOWCASE_SEED:
        return GammaDraw(version=step.version, gamma=bound)
    exponent = step_stream(seed, step).uniform(0, -1.0, 1.0)
    return GammaDraw(version=step.version, gamma=bound**exponent)


def _channel_shift(step: AugmentStep, seed: bytes) -> ChannelShiftDraw:
    shift = _parameter(step, MAX_SHIFT)
    if seed == SHOWCASE_SEED:
        return ChannelShiftDraw(version=step.version, red=1 + shift, green=1.0, blue=1 - shift)
    stream = step_stream(seed, step)
    red, green, blue = (stream.uniform(index, 1 - shift, 1 + shift) for index in range(3))
    return ChannelShiftDraw(version=step.version, red=red, green=green, blue=blue)


def _motion_blur(step: AugmentStep, seed: bytes) -> MotionBlurDraw:
    longest = _whole(step, MAX_LENGTH)
    if seed == SHOWCASE_SEED:
        return MotionBlurDraw(version=step.version, length=longest, axis="horizontal")
    stream = step_stream(seed, step)
    return MotionBlurDraw(
        version=step.version,
        length=3 + stream.word(0) % (longest - 2),
        axis="vertical" if stream.word(1) & 1 else "horizontal",
    )


def _noise(step: AugmentStep, seed: bytes) -> NoiseDraw:
    sigma = _parameter(step, MAX_SIGMA)
    if seed == SHOWCASE_SEED:
        return NoiseDraw(version=step.version, sigma=sigma, key=0)
    stream = step_stream(seed, step)
    return NoiseDraw(version=step.version, sigma=_open_below(stream, 0, sigma), key=stream.word(1))


def _jpeg(step: AugmentStep, seed: bytes) -> JpegDraw:
    lowest = _whole(step, MIN_QUALITY)
    if seed == SHOWCASE_SEED:
        return JpegDraw(version=step.version, quality=lowest)
    return JpegDraw(
        version=step.version,
        quality=lowest + step_stream(seed, step).word(0) % (JPEG_MAX_QUALITY + 1 - lowest),
    )


def _downscale(step: AugmentStep, seed: bytes) -> DownscaleDraw:
    lowest = _parameter(step, MIN_SCALE)
    if seed == SHOWCASE_SEED:
        return DownscaleDraw(version=step.version, scale=lowest)
    word = step_stream(seed, step).word(0)
    return DownscaleDraw(version=step.version, scale=lowest + (1.0 - lowest) * word / 2**32)


def _coarse_dropout(step: AugmentStep, seed: bytes) -> CoarseDropoutDraw:
    count, size, fill = _whole(step, HOLES), _parameter(step, MAX_SIZE), _whole(step, FILL)
    holes: list[DropoutHole] = []
    if seed == SHOWCASE_SEED:
        for index in range(count):
            along = (1.0 - size) * (index + 0.5) / count
            holes.append(DropoutHole(x=along, y=along, width=size, height=size))
        return CoarseDropoutDraw(version=step.version, holes=tuple(holes), fill=fill)
    stream = step_stream(seed, step)
    for index in range(count):
        width = _open_below(stream, 4 * index, size)
        height = _open_below(stream, 4 * index + 1, size)
        holes.append(
            DropoutHole(
                x=(1.0 - width) * stream.fraction(4 * index + 2),
                y=(1.0 - height) * stream.fraction(4 * index + 3),
                width=width,
                height=height,
            )
        )
    return CoarseDropoutDraw(version=step.version, holes=tuple(holes), fill=fill)


def _shadow(step: AugmentStep, seed: bytes) -> ShadowDraw:
    strength = _parameter(step, MAX_STRENGTH)
    if seed == SHOWCASE_SEED:
        return ShadowDraw(version=step.version, strength=strength, degrees=0.0)
    stream = step_stream(seed, step)
    return ShadowDraw(
        version=step.version,
        strength=_open_below(stream, 0, strength),
        degrees=360.0 * stream.word(1) / 2**32,
    )


def _translate(step: AugmentStep, seed: bytes) -> TranslateDraw:
    bound, fill = _parameter(step, MAX_TRANSLATE), _whole(step, PAD_FILL)
    if seed == SHOWCASE_SEED:
        return TranslateDraw(version=step.version, x=bound, y=bound, fill=fill)
    stream = step_stream(seed, step)
    return TranslateDraw(
        version=step.version,
        x=stream.uniform(0, -bound, bound),
        y=stream.uniform(1, -bound, bound),
        fill=fill,
    )


def _zoom(step: AugmentStep, seed: bytes) -> ZoomDraw:
    bound, fill = _parameter(step, MAX_ZOOM), _whole(step, PAD_FILL)
    if seed == SHOWCASE_SEED:
        return ZoomDraw(version=step.version, factor=1 + bound, fill=fill)
    stream = step_stream(seed, step)
    # The magnitude is in (0, bound], so the factor is never 1.
    magnitude = _open_below(stream, 0, bound)
    factor = 1 + magnitude if stream.word(1) & 1 else 1 - magnitude
    return ZoomDraw(version=step.version, factor=factor, fill=fill)


def _shear(step: AugmentStep, seed: bytes) -> ShearDraw:
    bound, fill = _parameter(step, MAX_SHEAR), _whole(step, PAD_FILL)
    if seed == SHOWCASE_SEED:
        return ShearDraw(version=step.version, degrees=bound, axis="horizontal", fill=fill)
    stream = step_stream(seed, step)
    magnitude = _open_below(stream, 0, bound)
    return ShearDraw(
        version=step.version,
        degrees=magnitude if stream.word(1) & 1 else -magnitude,
        axis="vertical" if stream.word(2) & 1 else "horizontal",
        fill=fill,
    )


def _random_crop(step: AugmentStep, seed: bytes) -> RandomCropDraw:
    smallest = _parameter(step, MIN_SIZE)
    if seed == SHOWCASE_SEED:
        margin = (1.0 - smallest) / 2
        window = CropWindow(x=margin, y=margin, width=smallest, height=smallest)
        return RandomCropDraw(version=step.version, window=window)
    stream = step_stream(seed, step)
    size = smallest + (1.0 - smallest) * stream.word(0) / 2**32
    window = CropWindow(
        x=(1.0 - size) * stream.fraction(1),
        y=(1.0 - size) * stream.fraction(2),
        width=size,
        height=size,
    )
    return RandomCropDraw(version=step.version, window=window)


#: How many windows ``random_resized_crop`` v1 draws before it falls back, and
#: so how many words of its stream it may read: four per attempt.
RESIZED_CROP_ATTEMPTS: Final = 10


def _random_resized_crop(step: AugmentStep, seed: bytes) -> RandomResizedCropDraw:
    smallest, widest = _parameter(step, MIN_AREA), _parameter(step, MAX_ASPECT)
    if seed == SHOWCASE_SEED:
        side = sqrt(smallest)
        margin = (1.0 - side) / 2
        window = CropWindow(x=margin, y=margin, width=side, height=side)
        return RandomResizedCropDraw(version=step.version, window=window)
    stream = step_stream(seed, step)
    first_area = 0.0
    for attempt in range(RESIZED_CROP_ATTEMPTS):
        base = 4 * attempt
        area = smallest + (1.0 - smallest) * stream.word(base) / 2**32
        first_area = first_area or area
        ratio = exp(stream.uniform(base + 1, -log(widest), log(widest)))
        width, height = sqrt(area * ratio), sqrt(area / ratio)
        if width <= 1.0 and height <= 1.0:
            window = CropWindow(
                x=(1.0 - width) * stream.fraction(base + 2),
                y=(1.0 - height) * stream.fraction(base + 3),
                width=width,
                height=height,
            )
            return RandomResizedCropDraw(version=step.version, window=window)
    side = sqrt(first_area)
    margin = (1.0 - side) / 2
    window = CropWindow(x=margin, y=margin, width=side, height=side)
    return RandomResizedCropDraw(version=step.version, window=window, fallback=True)


#: How many windows ``object_safe_crop`` v1 draws before it widens the first,
#: and so how many words of its stream it may read: four per attempt.
OBJECT_CROP_ATTEMPTS: Final = 10

_Hull = tuple[int, int, int, int]


def _hull(box: ObjectBox, width: int, height: int) -> _Hull:
    """The whole-pixel box holding ``box``, on the canvas."""
    left, top, right, bottom = box
    near_x = min(max(floor(left), 0), width)
    near_y = min(max(floor(top), 0), height)
    far_x = max(min(ceil(right), width), near_x)
    return near_x, near_y, far_x, max(min(ceil(bottom), height), near_y)


def _start(near: int, far: int, size: int, extent: int, word: int | None) -> int:
    """Where a ``size``-pixel window on ``[0, extent]`` starts so it holds ``[near, far]``.

    Drawn uniformly over every whole-pixel start that holds it, from ``word``;
    with ``word`` ``None``, the start that centres it as nearly as the canvas allows.
    """
    low, high = max(0, far - size), min(near, extent - size)
    if word is None:
        return min(max(round((near + far - size) / 2), low), high)
    return low + (word * (high - low + 1) >> 32)


def _object_window(
    hull: _Hull, size: tuple[int, int], snapshot: ObjectSnapshot, words: tuple[int, int] | None
) -> CropWindow:
    left, top, right, bottom = hull
    window_width, window_height = size
    x = _start(left, right, window_width, snapshot.width, None if words is None else words[0])
    y = _start(top, bottom, window_height, snapshot.height, None if words is None else words[1])
    return _pixel_window((x, y, window_width, window_height), snapshot)


def _pixel_window(rect: tuple[int, int, int, int], snapshot: ObjectSnapshot) -> CropWindow:
    """A whole-pixel ``(x, y, width, height)`` as the shares :func:`crop_rect` rounds back to it."""
    x, y, window_width, window_height = rect
    return CropWindow(
        x=x / snapshot.width,
        y=y / snapshot.height,
        width=window_width / snapshot.width,
        height=window_height / snapshot.height,
    )


def _object_safe_crop(
    step: AugmentStep, seed: bytes, snapshot: ObjectSnapshot
) -> ObjectSafeCropDraw:
    smallest = _parameter(step, OBJECT_MIN_SIZE)
    width, height = snapshot.width, snapshot.height
    hulls = [_hull(box, width, height) for box in snapshot.boxes]
    count = len(hulls)

    def sized(share: float) -> tuple[int, int]:
        return max(1, round(share * width)), max(1, round(share * height))

    def centred(size: tuple[int, int]) -> ObjectSafeCropDraw:
        x, y = (width - size[0]) // 2, (height - size[1]) // 2
        window = _pixel_window((x, y, *size), snapshot)
        return ObjectSafeCropDraw(
            version=step.version, window=window, objects=0, fallback="no_objects"
        )

    def widened(index: int, size: tuple[int, int], fallback: bool) -> ObjectSafeCropDraw:
        left, top, right, bottom = hulls[index]
        fitted = (max(size[0], right - left), max(size[1], bottom - top))
        return ObjectSafeCropDraw(
            version=step.version,
            window=_object_window(hulls[index], fitted, snapshot, None),
            objects=count,
            target=index + 1,
            fallback="widened" if fallback and fitted != size else None,
        )

    if seed == SHOWCASE_SEED:
        return centred(sized(smallest)) if not hulls else widened(0, sized(smallest), False)
    stream = step_stream(seed, step)
    first: tuple[int, tuple[int, int]] | None = None
    for attempt in range(OBJECT_CROP_ATTEMPTS):
        base = 4 * attempt
        size = sized(smallest + (1.0 - smallest) * stream.word(base) / 2**32)
        if not hulls:
            return centred(size)
        index = stream.word(base + 1) % count
        first = first or (index, size)
        left, top, right, bottom = hulls[index]
        if right - left <= size[0] and bottom - top <= size[1]:
            words = (stream.word(base + 2), stream.word(base + 3))
            return ObjectSafeCropDraw(
                version=step.version,
                window=_object_window(hulls[index], size, snapshot, words),
                objects=count,
                target=index + 1,
            )
    assert first is not None
    return widened(*first, True)


def crop_rect(window: CropWindow, width: int, height: int) -> tuple[int, int, int, int]:
    """``window`` on a ``width × height`` canvas, as ``(left, top, right, bottom)``.

    Whole pixel edges, right and bottom exclusive, at least one pixel each way
    and on the canvas, rounded the way :func:`dropout_rects` rounds a hole.
    """
    left = min(max(round(window.x * width), 0), width - 1)
    top = min(max(round(window.y * height), 0), height - 1)
    right = min(max(round((window.x + window.width) * width), left + 1), width)
    bottom = min(max(round((window.y + window.height) * height), top + 1), height)
    return left, top, right, bottom


SpatialDraw = (
    TranslateDraw
    | ZoomDraw
    | ShearDraw
    | RandomCropDraw
    | RandomResizedCropDraw
    | ObjectSafeCropDraw
)
"""The draws whose pixels and labels move through one affine map onto a canvas."""


@dataclass(frozen=True)
class SpatialMap:
    """Where one spatial draw carries a ``width × height`` canvas, read by both sides of the seam.

    ``transform`` sends a source point to the output canvas, ``width × height``
    big; the pixel driver resamples through its inverse and the geometry
    transform moves every label through it, so neither rounds on its own.
    ``similarity`` is ``(scale, turn in radians)`` when the map is a uniform
    scale, a turn and a move, which keeps a rotated box a rotated box, and
    ``None`` when it shears or scales the axes apart. ``whole_pixels`` says the
    map moves every pixel centre onto a pixel centre, so a nearest resample is
    an exact copy. ``fill`` is the grey the bare canvas is filled with.
    """

    transform: Affine
    width: int
    height: int
    similarity: tuple[float, float] | None
    whole_pixels: bool
    fill: int = 0


def spatial_map(draw: SpatialDraw, width: int, height: int) -> SpatialMap:
    """The one map a spatial draw makes of a ``width × height`` canvas."""
    centre = (width / 2, height / 2)
    match draw:
        case TranslateDraw():
            move = translation(float(round(draw.x * width)), float(round(draw.y * height)))
            return SpatialMap(move, width, height, (1.0, 0.0), True, draw.fill)
        case ZoomDraw():
            zoom = scaling(draw.factor, draw.factor, about=centre)
            return SpatialMap(zoom, width, height, (draw.factor, 0.0), False, draw.fill)
        case ShearDraw():
            lean = shearing(draw.degrees, draw.axis, about=centre)
            return SpatialMap(lean, width, height, None, False, draw.fill)
        case RandomCropDraw() | ObjectSafeCropDraw():
            left, top, right, bottom = crop_rect(draw.window, width, height)
            cut = translation(float(-left), float(-top))
            return SpatialMap(cut, right - left, bottom - top, (1.0, 0.0), True)
        case RandomResizedCropDraw():
            left, top, right, bottom = crop_rect(draw.window, width, height)
            cut = translation(float(-left), float(-top)).then(
                scaling(width / (right - left), height / (bottom - top))
            )
            return SpatialMap(cut, width, height, None, False)
        case _:
            assert_never(draw)


def dropout_rects(
    draw: CoarseDropoutDraw, width: int, height: int
) -> tuple[tuple[int, int, int, int], ...]:
    """Each hole of ``draw`` on a ``width × height`` canvas, as ``(left, top, right, bottom)``.

    Whole pixel edges, right and bottom exclusive, each at least one pixel and
    on the canvas. The geometry transform judges labels against these and the
    pixel driver fills these, so a label and the pixels hiding it cannot
    disagree by a rounding.
    """
    rects: list[tuple[int, int, int, int]] = []
    for hole in draw.holes:
        left = min(max(round(hole.x * width), 0), width - 1)
        top = min(max(round(hole.y * height), 0), height - 1)
        right = min(max(round((hole.x + hole.width) * width), left + 1), width)
        bottom = min(max(round((hole.y + hole.height) * height), top + 1), height)
        rects.append((left, top, right, bottom))
    return tuple(rects)


def sample_step(
    step: AugmentStep, seed: bytes, *, objects: ObjectSnapshot | None = None
) -> StepDraw:
    """What one augmentation step draws from one variant seed.

    ``objects`` is the snapshot a step that reads labels chooses from; every
    other step ignores it.

    Raises:
        ValueError: the step reads labels and ``objects`` is ``None``.
    """
    match step.op:
        case AugmentOp.HFLIP:
            return HflipDraw(version=step.version)
        case AugmentOp.BRIGHTNESS_CONTRAST:
            brightness, contrast = brightness_contrast_factors(seed, step.amount)
            return BrightnessContrastDraw(
                version=step.version, brightness=brightness, contrast=contrast
            )
        case AugmentOp.ROT90:
            return Rot90Draw(version=step.version, quarter_turns=rot90_quarter_turns(seed))
        case AugmentOp.VFLIP:
            return VflipDraw(version=step.version)
        case AugmentOp.ROTATE:
            return RotateDraw(version=step.version, degrees=rotate_degrees(step, seed))
        case AugmentOp.HUE_SATURATION:
            return _hue_saturation(step, seed)
        case AugmentOp.GAMMA:
            return _gamma(step, seed)
        case AugmentOp.GRAYSCALE:
            return GrayscaleDraw(version=step.version)
        case AugmentOp.CHANNEL_SHIFT:
            return _channel_shift(step, seed)
        case AugmentOp.AUTOCONTRAST:
            return AutocontrastDraw(version=step.version, cutoff=_parameter(step, CUTOFF))
        case AugmentOp.GAUSSIAN_BLUR:
            radius = _parameter(step, MAX_RADIUS)
            if seed != SHOWCASE_SEED:
                radius = _open_below(step_stream(seed, step), 0, radius)
            return GaussianBlurDraw(version=step.version, radius=radius)
        case AugmentOp.MOTION_BLUR:
            return _motion_blur(step, seed)
        case AugmentOp.NOISE:
            return _noise(step, seed)
        case AugmentOp.JPEG:
            return _jpeg(step, seed)
        case AugmentOp.DOWNSCALE:
            return _downscale(step, seed)
        case AugmentOp.COARSE_DROPOUT:
            return _coarse_dropout(step, seed)
        case AugmentOp.SHADOW:
            return _shadow(step, seed)
        case AugmentOp.TRANSLATE:
            return _translate(step, seed)
        case AugmentOp.ZOOM:
            return _zoom(step, seed)
        case AugmentOp.SHEAR:
            return _shear(step, seed)
        case AugmentOp.RANDOM_CROP:
            return _random_crop(step, seed)
        case AugmentOp.RANDOM_RESIZED_CROP:
            return _random_resized_crop(step, seed)
        case AugmentOp.OBJECT_SAFE_CROP:
            if objects is None:
                raise ValueError(
                    "object_safe_crop chooses its window from the labels, and no snapshot "
                    "of them was given"
                )
            return _object_safe_crop(step, seed, objects)
        case _:
            assert_never(step.op)


DrawValue = bool | int | float | str
"""One sampled value of a draw, as :func:`draw_values` lists it."""


def draw_values(draw: StepDraw) -> dict[str, DrawValue]:
    """What one draw sampled, as scalars under dotted names, without ``op`` and ``version``.

    A nested value is named by its path: a crop's ``window.x``, the second
    dropout hole's ``holes.2.width``, counting from 1; a ``None`` value is left out,
    and no draw holds one today. Generic over every draw,
    so an operation registered later is listed without a change here.
    """
    values: dict[str, DrawValue] = {}

    def walk(name: str, value: object) -> None:
        if isinstance(value, dict):
            for key, inner in value.items():
                walk(f"{name}.{key}" if name else str(key), inner)
        elif isinstance(value, list | tuple):
            for index, inner in enumerate(value, start=1):
                walk(f"{name}.{index}", inner)
        elif isinstance(value, bool | int | float | str):
            values[name] = value

    walk("", draw.model_dump(mode="json", exclude={"op", "version"}))
    return values


def sample_plan(
    spec: RecipeSpec,
    *,
    content_hash: str,
    variant: int,
    showcase: bool = False,
    spec_hash: str | None = None,
    objects: ObjectSnapshot | None = None,
) -> VariantPlan:
    """The plan of augmented variant ``variant`` (``1..n``) of one image.

    ``spec_hash`` is ``recipe_hash(spec)`` for a caller sampling many variants
    of one spec, which saves re-encoding it per variant; it is computed when
    omitted. Variant 0 is the base image, which draws nothing and has no plan.

    ``objects`` is the image's :class:`ObjectSnapshot`, which a recipe holding
    a step that reads labels needs and every other recipe ignores: its plan
    neither carries one nor seeds from one, so its draws are what they always were.

    Raises:
        ValueError: ``variant`` is below 1, or the recipe reads labels and
            ``objects`` is ``None``.
    """
    if variant < 1:
        raise ValueError(f"variant 0 is the base image and has no plan, and {variant} is below it")
    snapshot = objects if recipe_reads_labels(spec) else None
    if snapshot is None and recipe_reads_labels(spec):
        raise ValueError("this recipe chooses draws from the labels, and no snapshot was given")
    plan_hash = recipe_hash(spec) if spec_hash is None else spec_hash
    seed = (
        SHOWCASE_SEED
        if showcase
        else variant_seed(
            plan_hash, content_hash, variant, None if snapshot is None else snapshot.digest()
        )
    )
    return VariantPlan(
        recipe_hash=plan_hash,
        content_hash=content_hash,
        variant=variant,
        showcase=showcase,
        objects=snapshot,
        draws=tuple(
            sample_step(step, seed, objects=snapshot)
            for step in spec.steps
            if isinstance(step, AugmentStep)
        ),
    )
