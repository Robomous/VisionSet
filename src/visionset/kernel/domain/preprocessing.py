# usage: from visionset.kernel.domain import RecipeSpec, recipe_hash, variant_seed
"""Pre-processing recipes: resize and augmentation, declared and hashed.

A recipe is a value, not a process: :class:`RecipeSpec` says what an export
does to every image, and :func:`recipe_hash` names that value the way
``canonical_bytes`` names a manifest — so two exports carrying the same spec
carry the same hash whatever order the fields were written in.

Everything random about a variant is derived, never drawn: :func:`variant_seed`
turns ``(recipe, image, k)`` into a digest, and the two draw functions read
fixed positions of that digest — ``hflip`` draws nothing, because a variant
that drew no mirror would be the base image under a variant's name. The
geometry transform and the pixel driver read the same positions, which is what
keeps a variant's annotations on its pixels. Byte stability is promised within
one environment only; the geometry arithmetic here is exact everywhere.

What each augmentation *is* lives in one registry, :data:`AUGMENT_OPERATIONS`:
an :class:`AugmentOperation` per ``(op, version)`` declaring its typed
parameters, the modalities, geometries and trainer tasks it can serve, what it
does to a label's meaning, whether it can lose a label, which built-in driver
applies it and whether a preview can show it. Nothing about an operation is
inferred from the code that happens to run it; a capability the registry does
not declare is one the operation does not have.

A preview that wants to *show* a step rather than one draw of it passes
:data:`SHOWCASE_SEED` where a variant seed goes: both draw functions answer it
with the step at its declared strength — one quarter turn, brightness and
contrast at ``1 + amount`` — through the same code path an export takes, so
nothing about the pixel or geometry side is special-cased for a screen.

Every step declares the geometries it can transform, the way an exporter
declares ``supported_geometries``: :data:`AUGMENT_GEOMETRIES` is the table per
augmentation and :data:`RESIZE_GEOMETRIES` the one per resize strategy, and
each step reads its row back as ``supported_geometries``. The
geometry transform refuses a manifest geometry outside that set, so a step's
reach is declared here once and never inferred from which branch of the
arithmetic happens to handle it.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Final, Literal, TypeVar
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    ValidationInfo,
    field_validator,
    model_validator,
)

from visionset.kernel.domain.calibration import Modality
from visionset.kernel.domain.export_target import ResizeStrategy, Task
from visionset.kernel.domain.names import UNENCODABLE_TEXT, is_encodable
from visionset.kernel.domain.release import canonical_bytes, sha256_hex
from visionset.kernel.domain.schema import GeometryType

EVERY_GEOMETRY: Final[frozenset[GeometryType]] = frozenset(GeometryType)
"""What a step that leaves every coordinate where it is can carry."""

THREE_D: Final[frozenset[GeometryType]] = frozenset(
    {GeometryType.CUBOID_3D, GeometryType.POLYLINE_3D}
)
"""Geometries in the sensor frame, which no pixel-moving step can follow.

A resize changes the intrinsics a 3D label is read through and a mirror or a
quarter turn changes the frame's handedness or axes, so each would need a new
calibration per variant. Only a step that leaves the pixels' positions alone
keeps them.
"""

PIXEL_GEOMETRIES: Final[frozenset[GeometryType]] = EVERY_GEOMETRY - THREE_D
"""What a step that moves every pixel coordinate the same way can transform."""

SHOWCASE_SEED: Final = b"showcase"
"""The seed a preview passes to see a step at its declared strength.

Eight bytes where :func:`variant_seed` always digests thirty-two, so no
export can produce it by accident. Never written by an export.
"""


RESIZABLE_GEOMETRIES: Final[frozenset[GeometryType]] = PIXEL_GEOMETRIES
"""What a resize can transform at all.

A mask is resampled nearest-neighbour, so it stays one class's pixels and
never gains a value between two; a feature thinner than the step between
sampled pixel centres can thin or thicken, and one the resample would lose
entirely is kept as the pixels under its own carried centres.
"""

_UNCROPPABLE: Final = frozenset({GeometryType.POLYLINE, GeometryType.OBB, GeometryType.KEYPOINTS})

RESIZE_GEOMETRIES: Final[Mapping[ResizeStrategy, frozenset[GeometryType]]] = {
    # Scaling the axes apart turns a rotated rectangle into a parallelogram.
    ResizeStrategy.STRETCH: RESIZABLE_GEOMETRIES - {GeometryType.OBB},
    ResizeStrategy.LETTERBOX: RESIZABLE_GEOMETRIES,
    # A crop can cut a path into pieces, and which piece is the lane is not a
    # question the arithmetic can answer; a rotated rectangle cut by the canvas
    # edge is no longer a rectangle; a keypoint cut away keeps its slot, and
    # nothing in the crop can say whether it became occluded or unlabeled.
    ResizeStrategy.FILL: RESIZABLE_GEOMETRIES - _UNCROPPABLE,
    ResizeStrategy.CENTER_CROP: RESIZABLE_GEOMETRIES - _UNCROPPABLE,
}
"""Which geometries each resize strategy can transform, per :class:`ResizeStrategy`."""

CROPPING_STRATEGIES: Final[frozenset[ResizeStrategy]] = frozenset(
    {ResizeStrategy.FILL, ResizeStrategy.CENTER_CROP}
)
"""The strategies that cut pixels away, and so can clip or drop a label."""


class ResizeStep(BaseModel):
    """Bring every exported image to one size, by one strategy.

    ``pad_value`` is the grey a letterbox pads with — 114 is the value YOLO
    trainers letterbox with themselves — and the grey ``center_crop`` pads an
    axis the source is too small to fill; ``stretch`` and ``fill`` cover the
    whole canvas and ignore it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["resize"] = "resize"
    strategy: ResizeStrategy
    width: int = Field(ge=32, le=8192)
    height: int = Field(ge=32, le=8192)
    pad_value: int = Field(default=114, ge=0, le=255)

    @property
    def name(self) -> str:
        """What a refusal calls this step: its kind."""
        return self.kind

    @property
    def supported_geometries(self) -> frozenset[GeometryType]:
        """What this strategy can transform, read from :data:`RESIZE_GEOMETRIES`."""
        return RESIZE_GEOMETRIES[self.strategy]

    @property
    def depth(self) -> DepthRule:
        """What this step does to a depth map: :data:`RESIZE_DEPTH`, whatever the strategy."""
        return RESIZE_DEPTH


class AugmentOp(StrEnum):
    """An augmentation a recipe can apply when generating variants."""

    HFLIP = "hflip"
    BRIGHTNESS_CONTRAST = "brightness_contrast"
    ROT90 = "rot90"
    VFLIP = "vflip"
    ROTATE = "rotate"
    HUE_SATURATION = "hue_saturation"
    GAMMA = "gamma"
    GRAYSCALE = "grayscale"
    CHANNEL_SHIFT = "channel_shift"
    AUTOCONTRAST = "autocontrast"
    GAUSSIAN_BLUR = "gaussian_blur"
    MOTION_BLUR = "motion_blur"
    NOISE = "noise"
    JPEG = "jpeg"
    DOWNSCALE = "downscale"
    COARSE_DROPOUT = "coarse_dropout"
    SHADOW = "shadow"
    VIGNETTE = "vignette"
    TRANSLATE = "translate"
    ZOOM = "zoom"
    SHEAR = "shear"
    RANDOM_CROP = "random_crop"
    RANDOM_RESIZED_CROP = "random_resized_crop"
    OBJECT_SAFE_CROP = "object_safe_crop"
    MOSAIC = "mosaic"
    FOG = "fog"
    PERSPECTIVE = "perspective"
    CHROMATIC_ABERRATION = "chromatic_aberration"


#: The ops that change pixel values and never a coordinate, so they keep every
#: label where it is, a 3D label's calibration included.
PIXEL_VALUE_OPS: Final[frozenset[AugmentOp]] = frozenset(
    {
        AugmentOp.BRIGHTNESS_CONTRAST,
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
        AugmentOp.SHADOW,
        AugmentOp.VIGNETTE,
        AugmentOp.FOG,
    }
)

#: The ops that move no label coordinate, so a step that reads labels where the
#: resize left them, or composes them, can share a recipe with them. Beside the
#: pixel-value ops, ``chromatic_aberration`` moves two colour channels by at most
#: :data:`ABERRATION_MAX_PIXELS` and every label stays where it was.
LABEL_KEEPING_OPS: Final[frozenset[AugmentOp]] = PIXEL_VALUE_OPS | {AugmentOp.CHROMATIC_ABERRATION}

ABERRATION_MAX_PIXELS: Final = 2.0
"""The most pixels ``chromatic_aberration`` moves a channel by, whatever the image's width."""

#: What a hole punched in the pixels can be judged against: a label whose
#: hidden share is measurable and whose kept form makes no claim about which
#: pixels are the object. A mask or polygon kept over a hole would still name
#: the hidden pixels as the object; a path or a tag has no area to measure.
OCCLUDABLE_GEOMETRIES: Final[frozenset[GeometryType]] = frozenset(
    {GeometryType.BBOX, GeometryType.OBB, GeometryType.KEYPOINTS}
)


AUGMENT_GEOMETRIES: Final[Mapping[AugmentOp, frozenset[GeometryType]]] = {
    # A mask mirrors and turns exactly, pixel for pixel.
    AugmentOp.HFLIP: PIXEL_GEOMETRIES,
    AugmentOp.BRIGHTNESS_CONTRAST: EVERY_GEOMETRY,
    # A polyline's point order carries meaning relative to the frame's axes,
    # and a quarter turn re-axes the frame under it.
    AugmentOp.ROT90: PIXEL_GEOMETRIES - {GeometryType.POLYLINE},
    AugmentOp.VFLIP: PIXEL_GEOMETRIES,
    # An arbitrary turn re-axes a path's frame as a quarter turn does, and can
    # carry part of it off the canvas, where which piece is the lane is not a
    # question the arithmetic can answer.
    AugmentOp.ROTATE: PIXEL_GEOMETRIES - {GeometryType.POLYLINE},
    **{
        op: EVERY_GEOMETRY
        for op in AugmentOp
        if op in PIXEL_VALUE_OPS and op is not AugmentOp.BRIGHTNESS_CONTRAST
    },
    AugmentOp.COARSE_DROPOUT: OCCLUDABLE_GEOMETRIES,
    # A move or a uniform zoom keeps the frame's axes, so a path keeps its
    # meaning; a path, a rotated box or a keypoint set it cuts is dropped whole.
    AugmentOp.TRANSLATE: PIXEL_GEOMETRIES,
    AugmentOp.ZOOM: PIXEL_GEOMETRIES,
    # A sheared rotated rectangle is a parallelogram, which no rotated box is.
    AugmentOp.SHEAR: PIXEL_GEOMETRIES - {GeometryType.OBB},
    # A crop can keep a window holding none of what an image-level tag names.
    AugmentOp.RANDOM_CROP: PIXEL_GEOMETRIES - {GeometryType.CLASSIFICATION_TAG},
    # Scaled back to the canvas, the window's two axes scale apart.
    AugmentOp.RANDOM_RESIZED_CROP: PIXEL_GEOMETRIES
    - {GeometryType.CLASSIFICATION_TAG, GeometryType.OBB},
    AugmentOp.OBJECT_SAFE_CROP: PIXEL_GEOMETRIES - {GeometryType.CLASSIFICATION_TAG},
    # Four pictures share one canvas: only an axis-aligned box keeps its meaning
    # through the cover-fit scale and the cut at its tile's edge.
    AugmentOp.MOSAIC: frozenset({GeometryType.BBOX}),
    # A homography has no faithful box or rotated-rectangle image: an axis-aligned
    # box and a rotated box are both refused rather than refitted.
    AugmentOp.PERSPECTIVE: PIXEL_GEOMETRIES - {GeometryType.BBOX, GeometryType.OBB},
    # Moving channels apart means not every pixel of a calibrated image stays
    # where its projection put it, so a 3D label is refused.
    AugmentOp.CHROMATIC_ABERRATION: PIXEL_GEOMETRIES,
}
"""Which geometries each augmentation can transform, per :class:`AugmentOp`."""


class DepthRule(StrEnum):
    """What a recipe step does to an image's depth map, declared rather than inferred.

    ``unchanged``: the step moves no pixel, so every pixel keeps its distance.
    ``resampled``: the step moves pixels by an affine map, and the depth map
    follows through the same map nearest-neighbour, so each output pixel holds
    one source pixel's distance or none, never a blend, and a pixel the map
    leaves bare holds none. An affine map of the image plane keeps its third
    row, so the camera's forward axis stays where it was and every carried
    distance is still the z-depth of the point it measures; the intrinsics
    change, and no variant carries a calibration. ``dropped``: the step's
    variants are written without a depth map, because no such map exists for
    it - a projective warp is a different view, whose z-depths differ, and a
    mosaic holds four cameras in one picture.
    """

    UNCHANGED = "unchanged"
    RESAMPLED = "resampled"
    DROPPED = "dropped"


AUGMENT_DEPTH: Final[Mapping[AugmentOp, DepthRule]] = {
    **{op: DepthRule.UNCHANGED for op in LABEL_KEEPING_OPS},
    # A hole hides the picture, not the scene: the distance under it is still measured.
    AugmentOp.COARSE_DROPOUT: DepthRule.UNCHANGED,
    **{
        op: DepthRule.RESAMPLED
        for op in (
            AugmentOp.HFLIP,
            AugmentOp.VFLIP,
            AugmentOp.ROT90,
            AugmentOp.ROTATE,
            AugmentOp.TRANSLATE,
            AugmentOp.ZOOM,
            AugmentOp.SHEAR,
            AugmentOp.RANDOM_CROP,
            AugmentOp.RANDOM_RESIZED_CROP,
            AugmentOp.OBJECT_SAFE_CROP,
        )
    },
    AugmentOp.PERSPECTIVE: DepthRule.DROPPED,
    AugmentOp.MOSAIC: DepthRule.DROPPED,
}
"""What each augmentation does to an image's depth map, per :class:`AugmentOp`.

An op this table does not name drops the map: unknown is unsupported.
"""

RESIZE_DEPTH: Final = DepthRule.RESAMPLED
"""What every resize strategy does to a depth map: scale and place it nearest-neighbour."""


#: The ops that move pixels by an affine or projective map that can carry part of the
#: picture off the canvas, so a label can be cut down or away.
CUTTING_SPATIAL_OPS: Final[frozenset[AugmentOp]] = frozenset(
    {
        AugmentOp.ROTATE,
        AugmentOp.TRANSLATE,
        AugmentOp.ZOOM,
        AugmentOp.SHEAR,
        AugmentOp.RANDOM_CROP,
        AugmentOp.RANDOM_RESIZED_CROP,
        AugmentOp.OBJECT_SAFE_CROP,
        AugmentOp.MOSAIC,
        AugmentOp.PERSPECTIVE,
    }
)


ParameterValue = float | int | bool
"""What one augmentation parameter can hold: a JSON number or a boolean."""


class ParameterKind(StrEnum):
    """The JSON type an augmentation parameter takes."""

    FLOAT = "float"
    INT = "int"
    BOOL = "bool"


class AugmentParameter(BaseModel):
    """One typed parameter an augmentation declares, with its range and default.

    ``minimum`` and ``maximum`` bound a number inclusively unless
    ``exclusive_minimum`` says the lower bound is open. ``inert`` marks a
    parameter the step carries and validates but the operation never reads:
    ``amount`` is a field of every :class:`AugmentStep`, so ``hflip`` and
    ``rot90`` must say what it means to them, and what it means is nothing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    kind: ParameterKind
    default: ParameterValue
    minimum: float | int | None = None
    maximum: float | int | None = None
    exclusive_minimum: bool = False
    inert: bool = False
    description: str

    def checked(self, value: object, operation: str) -> ParameterValue:
        """``value`` as this parameter holds it, or the reason it cannot.

        A float parameter given an integer holds it as a float, so ``1`` and
        ``1.0`` cannot hash a recipe two ways.

        Raises:
            ValueError: the value has the wrong type or lies outside the range.
        """
        where = f"{operation} parameter {self.name!r}"
        if self.kind is ParameterKind.BOOL:
            if not isinstance(value, bool):
                raise ValueError(f"{where} is a boolean, not {value!r}")
            return value
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"{where} is a number, not {value!r}")
        if self.kind is ParameterKind.INT:
            if not isinstance(value, int):
                raise ValueError(f"{where} is a whole number, not {value!r}")
            number: float | int = value
        else:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError(f"{where} must be finite, not {value!r}")
        below = self.minimum is not None and (
            number <= self.minimum if self.exclusive_minimum else number < self.minimum
        )
        if below or (self.maximum is not None and number > self.maximum):
            raise ValueError(f"{where} must lie in {self.range_text()}, not {value!r}")
        return number

    def range_text(self) -> str:
        """The range in interval notation, the way a refusal states it."""
        opening = "(" if self.exclusive_minimum else "["
        low = "-inf" if self.minimum is None else repr(self.minimum)
        high = "inf" if self.maximum is None else repr(self.maximum)
        return f"{opening}{low}, {high}]"


class AugmentFamily(StrEnum):
    """Whether an augmentation moves pixels or only changes their values."""

    SPATIAL = "spatial"
    PHOTOMETRIC = "photometric"


class SemanticEffect(StrEnum):
    """What an augmentation does to what a label *means*, beyond where it is.

    ``preserves`` changes no meaning. ``mirrors`` swaps the frame's handedness,
    so a class or keypoint named for a side — ``left_turn``, ``right_eye`` —
    now names the other one. ``reorients`` turns the frame's axes, so a class
    whose meaning is tied to up, down or reading direction may not survive it.
    ``recolors`` changes hue, saturation or colour balance, so a class defined
    by its colour — a traffic light's state, a ripe fruit — may not survive it.
    ``occludes`` hides part of the picture, so what a label covers may no
    longer be visible. ``obscures`` lowers the whole picture's visibility, so
    an image-level class of weather or visibility - a clear day, light haze -
    may no longer be true of it. A compatibility check reads this; the
    operation never renames anything.
    """

    PRESERVES = "preserves"
    MIRRORS = "mirrors"
    REORIENTS = "reorients"
    RECOLORS = "recolors"
    OCCLUDES = "occludes"
    OBSCURES = "obscures"


class LossPolicy(StrEnum):
    """Whether an augmentation can cut a label it supports down or away.

    ``lossless`` never does, over every geometry it declares. ``lossy`` may,
    and a recipe holding it asks for the same explicit consent a cropping
    resize does.
    """

    LOSSLESS = "lossless"
    LOSSY = "lossy"


_Ordered = TypeVar("_Ordered", GeometryType, Task)


def _in_declaration_order(
    members: Iterable[_Ordered], vocabulary: type[_Ordered]
) -> tuple[_Ordered, ...]:
    chosen = set(members)
    return tuple(member for member in vocabulary if member in chosen)


class AugmentOperation(BaseModel):
    """What one version of one augmentation is, declared rather than inferred.

    ``geometries`` is read from :data:`AUGMENT_GEOMETRIES`, the table every
    step's ``supported_geometries`` and the geometry transform's refusal
    already read, so the registry restates nothing. ``modalities`` and
    ``tasks`` are what the operation can serve; a modality or task not listed
    is unsupported, never assumed. ``depth`` is what it does to an image's
    depth map, read from :data:`AUGMENT_DEPTH`. ``drivers`` names the built-in drivers that
    apply it, and ``preview`` says whether a preview's ``showcase`` can show it
    at its declared strength. ``reads_labels`` says its draw is chosen from the
    labels as well as the seed, so a variant's identity carries the digest of
    the :class:`~visionset.kernel.domain.preprocessing_plan.ObjectSnapshot` it
    read. ``reads_donors`` says it composes other train images of the release
    into the variant, so a variant's identity carries the digest of the
    :class:`~visionset.kernel.domain.preprocessing_plan.MosaicSnapshot` naming
    them. Every collection is a tuple in its vocabulary's
    declaration order, so the serialized registry is byte-stable.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    op: AugmentOp
    version: int = Field(ge=1)
    family: AugmentFamily
    parameters: tuple[AugmentParameter, ...]
    modalities: tuple[Modality, ...]
    geometries: tuple[GeometryType, ...]
    tasks: tuple[Task, ...]
    semantics: SemanticEffect
    loss: LossPolicy
    depth: DepthRule
    drivers: tuple[str, ...]
    preview: bool
    reads_labels: bool = False
    reads_donors: bool = False

    def parameter(self, name: str) -> AugmentParameter | None:
        """The declared parameter of that name, if the operation has one."""
        return next((one for one in self.parameters if one.name == name), None)

    def checked_params(self, params: Mapping[str, object]) -> dict[str, ParameterValue]:
        """``params`` as a step holds them, in name order, or the reason they are refused.

        ``amount`` is a field of the step itself, never a member of ``params``.

        Raises:
            ValueError: a name the operation does not declare, ``amount``, or a
                value its parameter refuses.
        """
        checked: dict[str, ParameterValue] = {}
        for name in sorted(params):
            declared = self.parameter(name)
            if name == AMOUNT.name or declared is None:
                accepted = sorted(one.name for one in self.parameters if one.name != AMOUNT.name)
                raise ValueError(
                    f"{self.op.value} has no parameter {name!r} in params; "
                    f"it accepts {', '.join(map(repr, accepted)) or 'none'}"
                    + (" (amount is the step's own field)" if name == AMOUNT.name else "")
                )
            checked[name] = declared.checked(params[name], self.op.value)
        return checked


AMOUNT: Final = AugmentParameter(
    name="amount",
    kind=ParameterKind.FLOAT,
    default=0.2,
    minimum=0.0,
    maximum=0.5,
    exclusive_minimum=True,
    description="Brightness and contrast factors are each drawn from [1 - amount, 1 + amount].",
)
"""The one parameter every legacy step carries, as a field of :class:`AugmentStep`."""

_INERT_AMOUNT: Final = AMOUNT.model_copy(
    update={
        "inert": True,
        "description": "Carried and validated; this operation reads nothing from it.",
    }
)

#: Every trainer task a step that moves no label coordinate can serve. ``depth``
#: is absent: no label the system carries is a depth map, and no target trains
#: the task yet. What a step does to an image's depth map is its ``depth`` rule.
_COORDINATE_FREE_TASKS: Final = frozenset(Task) - {Task.DEPTH, Task.TEXT_RECOGNIZE}

#: A step that moves pixels cannot serve ``pose`` until keypoints declare which
#: point becomes which under a mirror or a turn, and no geometry does.
_SPATIAL_TASKS: Final = _COORDINATE_FREE_TASKS - {Task.POSE}

_CROP_TASKS: Final = _COORDINATE_FREE_TASKS - {Task.CLASSIFY}


MAX_DEGREES: Final = AugmentParameter(
    name="max_degrees",
    kind=ParameterKind.FLOAT,
    default=15.0,
    # A floor well above zero, so every draw - at least max_degrees / 2**32 -
    # is a real, nonzero turn in float arithmetic.
    minimum=0.01,
    maximum=45.0,
    description=(
        "Each variant turns by an angle drawn from [-max_degrees, max_degrees] degrees, "
        "never 0, counter-clockwise when positive, about the image centre."
    ),
)
"""``rotate``'s bound on the angle it draws."""


def _float(
    name: str, default: float, minimum: float, maximum: float, description: str
) -> AugmentParameter:
    return AugmentParameter(
        name=name,
        kind=ParameterKind.FLOAT,
        default=default,
        minimum=minimum,
        maximum=maximum,
        description=description,
    )


def _int(name: str, default: int, minimum: int, maximum: int, description: str) -> AugmentParameter:
    return AugmentParameter(
        name=name,
        kind=ParameterKind.INT,
        default=default,
        minimum=minimum,
        maximum=maximum,
        description=description,
    )


MAX_HUE: Final = _float(
    "max_hue",
    10.0,
    0.0,
    180.0,
    "Each variant turns every hue by an angle drawn from [-max_hue, max_hue] degrees.",
)
MAX_SATURATION: Final = _float(
    "max_saturation",
    0.3,
    0.0,
    0.9,
    "Each variant scales saturation by a factor drawn from "
    "[1 - max_saturation, 1 + max_saturation].",
)
MAX_GAMMA: Final = _float(
    "max_gamma",
    1.5,
    1.01,
    3.0,
    "Each variant raises every channel to a gamma drawn log-uniformly from "
    "[1 / max_gamma, max_gamma]; above 1 darkens the mid-tones, below 1 lifts them.",
)
MAX_SHIFT: Final = _float(
    "max_shift",
    0.1,
    0.01,
    0.5,
    "Each variant scales the red, green and blue channels by three gains drawn apart "
    "from [1 - max_shift, 1 + max_shift], a white-balance error.",
)
CUTOFF: Final = _float(
    "cutoff",
    1.0,
    0.0,
    20.0,
    "The percent of the darkest and of the lightest pixels clipped before the tones "
    "are stretched to the full range; hue is kept.",
)
MAX_RADIUS: Final = _float(
    "max_radius",
    2.0,
    0.1,
    10.0,
    "Each variant blurs with a Gaussian radius drawn from (0, max_radius] pixels.",
)
MAX_LENGTH: Final = _int(
    "max_length",
    9,
    3,
    63,
    "Each variant smears along one axis, horizontal or vertical, over a length drawn "
    "from [3, max_length] pixels.",
)
MAX_SIGMA: Final = _float(
    "max_sigma",
    10.0,
    0.5,
    50.0,
    "Each variant adds noise of a standard deviation drawn from (0, max_sigma] grey "
    "levels, independently per channel.",
)
MIN_QUALITY: Final = _int(
    "min_quality",
    30,
    5,
    95,
    "Each variant is JPEG-compressed at a quality drawn from [min_quality, 95].",
)
MIN_SCALE: Final = _float(
    "min_scale",
    0.5,
    0.1,
    0.9,
    "Each variant is shrunk by a factor drawn from [min_scale, 1) and scaled back up "
    "to its own size, losing detail and keeping every coordinate.",
)
HOLES: Final = _int("holes", 4, 1, 8, "How many rectangles each variant fills; they may overlap.")
MAX_SIZE: Final = _float(
    "max_size",
    0.2,
    0.02,
    0.5,
    "Each rectangle's width and height are drawn from (0, max_size] of the image's.",
)
FILL: Final = _int("fill", 0, 0, 255, "The grey the rectangles are filled with.")
PAD_FILL: Final = _int(
    "fill",
    0,
    0,
    255,
    "The grey the part of the canvas the moved picture leaves bare is filled with.",
)
MAX_TRANSLATE: Final = _float(
    "max_translate",
    0.1,
    0.01,
    0.5,
    "Each variant moves by a share of the image's width and a share of its height, each "
    "drawn from [-max_translate, max_translate] and rounded to whole pixels.",
)
MAX_ZOOM: Final = _float(
    "max_zoom",
    0.2,
    0.01,
    0.5,
    "Each variant is scaled about its centre by a factor drawn from "
    "[1 - max_zoom, 1 + max_zoom]; above 1 crops the edges away, below 1 pads them.",
)
MAX_SHEAR: Final = _float(
    "max_shear",
    10.0,
    0.01,
    30.0,
    "Each variant is sheared along one axis, horizontal or vertical, by an angle drawn from "
    "[-max_shear, max_shear] degrees, never 0, about its centre.",
)
MAX_DISTORTION: Final = _float(
    "max_distortion",
    0.08,
    0.01,
    0.25,
    "Each variant moves each of the image's four corners by an offset no longer than this "
    "share of its short side, drawn per corner, and warps the picture onto them.",
)
MIN_SIZE: Final = _float(
    "min_size",
    0.6,
    0.1,
    0.95,
    "Each variant keeps a window whose width and height are the same share of the image's, "
    "drawn from [min_size, 1), placed anywhere on it; the variant is the window's size.",
)
MIN_AREA: Final = _float(
    "min_area",
    0.5,
    0.1,
    0.95,
    "Each variant keeps a window covering a share of the image's area drawn from "
    "[min_area, 1), scaled back to the image's size.",
)
MAX_ASPECT: Final = _float(
    "max_aspect",
    1.33,
    1.0,
    2.0,
    "The window's width-to-height ratio, relative to the image's own, is drawn "
    "log-uniformly from [1 / max_aspect, max_aspect]; a window that does not fit is drawn "
    "again, at most 10 times, and then the window of the first area with the image's own "
    "ratio is kept, centred.",
)
MAX_STRENGTH: Final = _float(
    "max_strength",
    0.5,
    0.05,
    0.8,
    "Each variant darkens one side of the frame by a share drawn from (0, max_strength], "
    "fading linearly to none on the opposite side, in a direction drawn from a full turn.",
)
VIGNETTE_STRENGTH: Final = _float(
    "max_strength",
    0.4,
    0.01,
    0.8,
    "Each variant darkens the frame toward its edges by a share drawn from (0, max_strength], "
    "leaving the centre as it was.",
)
ABERRATION_MAX_SHIFT: Final = _float(
    "max_shift",
    0.002,
    0.0005,
    0.005,
    "Each variant moves the red channel one way and the blue the other by a share of the "
    "image's width drawn from (0, max_shift], never more than 2 pixels, in a direction drawn "
    "from a full turn; green stays.",
)
"""``chromatic_aberration``'s bound on how far apart it moves the colour channels."""


OBJECT_MIN_SIZE: Final = _float(
    "min_size",
    0.6,
    0.1,
    0.95,
    "Each variant keeps a window whose width and height are the same share of the image's, "
    "drawn from [min_size, 1) and placed so it holds one object's bounding box whole; a "
    "window too small for the objects drawn is drawn again, at most 10 times, and then widened "
    "to hold the first one. The variant is the window's size.",
)

MIN_VISIBLE: Final = AugmentParameter(
    name="min_visible",
    kind=ParameterKind.FLOAT,
    default=0.25,
    minimum=0.0,
    maximum=1.0,
    exclusive_minimum=True,
    description=(
        "Each variant tiles four train images around a centre drawn in the middle half of "
        "the canvas, each scaled to cover its tile and cut at its edge; a box keeps at least "
        "this share of its area or is dropped."
    ),
)
"""``mosaic``'s share of a box's area its tile must keep for the box to be kept."""

MAX_DENSITY: Final = _float(
    "max_density",
    0.3,
    0.01,
    0.7,
    "Each variant blends every pixel toward a uniform light grey haze (200 of 255) by a "
    "share drawn from (0, max_density].",
)


def _operation(
    op: AugmentOp,
    *,
    version: int = 1,
    family: AugmentFamily,
    amount: AugmentParameter,
    tasks: frozenset[Task],
    semantics: SemanticEffect,
    parameters: tuple[AugmentParameter, ...] = (),
    loss: LossPolicy = LossPolicy.LOSSLESS,
    reads_labels: bool = False,
    reads_donors: bool = False,
) -> AugmentOperation:
    return AugmentOperation(
        op=op,
        version=version,
        family=family,
        parameters=(amount, *parameters),
        modalities=("image",),
        geometries=_in_declaration_order(AUGMENT_GEOMETRIES[op], GeometryType),
        tasks=_in_declaration_order(tasks, Task),
        semantics=semantics,
        loss=loss,
        depth=AUGMENT_DEPTH.get(op, DepthRule.DROPPED),
        drivers=("pillow",),
        # A preview shows one asset, and a step composing others has none beside it.
        preview=not reads_donors,
        reads_labels=reads_labels,
        reads_donors=reads_donors,
    )


AUGMENT_OPERATIONS: Final[Mapping[tuple[AugmentOp, int], AugmentOperation]] = {
    (operation.op, operation.version): operation
    for operation in (
        _operation(
            AugmentOp.HFLIP,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            tasks=_SPATIAL_TASKS,
            semantics=SemanticEffect.MIRRORS,
        ),
        _operation(
            AugmentOp.BRIGHTNESS_CONTRAST,
            family=AugmentFamily.PHOTOMETRIC,
            amount=AMOUNT,
            tasks=_COORDINATE_FREE_TASKS,
            semantics=SemanticEffect.PRESERVES,
        ),
        _operation(
            AugmentOp.ROT90,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            tasks=_SPATIAL_TASKS,
            semantics=SemanticEffect.REORIENTS,
        ),
        _operation(
            AugmentOp.VFLIP,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            tasks=_SPATIAL_TASKS,
            semantics=SemanticEffect.MIRRORS,
        ),
        *(
            _operation(
                AugmentOp.ROTATE,
                version=version,
                family=AugmentFamily.SPATIAL,
                amount=_INERT_AMOUNT,
                tasks=_SPATIAL_TASKS,
                semantics=SemanticEffect.REORIENTS,
                parameters=parameters,
                # The turned canvas no longer covers every corner of the source, so
                # a label near an edge can be cut down or cut away.
                loss=LossPolicy.LOSSY,
            )
            for version, parameters in ((1, (MAX_DEGREES,)), (2, (MAX_DEGREES, PAD_FILL)))
        ),
        *(
            _operation(
                op,
                family=AugmentFamily.PHOTOMETRIC,
                amount=_INERT_AMOUNT,
                tasks=_COORDINATE_FREE_TASKS,
                semantics=semantics,
                parameters=parameters,
            )
            for op, semantics, parameters in (
                (AugmentOp.HUE_SATURATION, SemanticEffect.RECOLORS, (MAX_HUE, MAX_SATURATION)),
                (AugmentOp.GAMMA, SemanticEffect.PRESERVES, (MAX_GAMMA,)),
                (AugmentOp.GRAYSCALE, SemanticEffect.RECOLORS, ()),
                (AugmentOp.CHANNEL_SHIFT, SemanticEffect.RECOLORS, (MAX_SHIFT,)),
                (AugmentOp.AUTOCONTRAST, SemanticEffect.PRESERVES, (CUTOFF,)),
                (AugmentOp.GAUSSIAN_BLUR, SemanticEffect.PRESERVES, (MAX_RADIUS,)),
                (AugmentOp.MOTION_BLUR, SemanticEffect.PRESERVES, (MAX_LENGTH,)),
                (AugmentOp.NOISE, SemanticEffect.PRESERVES, (MAX_SIGMA,)),
                (AugmentOp.JPEG, SemanticEffect.PRESERVES, (MIN_QUALITY,)),
                (AugmentOp.DOWNSCALE, SemanticEffect.PRESERVES, (MIN_SCALE,)),
            )
        ),
        _operation(
            AugmentOp.COARSE_DROPOUT,
            family=AugmentFamily.PHOTOMETRIC,
            amount=_INERT_AMOUNT,
            # Segmentation is absent: its polygons and masks are refused, and a
            # box kept over a hole is a detection label, never a pixel claim.
            tasks=frozenset({Task.DETECT, Task.OBB, Task.POSE}),
            semantics=SemanticEffect.OCCLUDES,
            parameters=(HOLES, MAX_SIZE, FILL),
            loss=LossPolicy.LOSSY,
        ),
        _operation(
            AugmentOp.SHADOW,
            family=AugmentFamily.PHOTOMETRIC,
            amount=_INERT_AMOUNT,
            tasks=_COORDINATE_FREE_TASKS,
            semantics=SemanticEffect.PRESERVES,
            parameters=(MAX_STRENGTH,),
        ),
        _operation(
            AugmentOp.VIGNETTE,
            family=AugmentFamily.PHOTOMETRIC,
            amount=_INERT_AMOUNT,
            tasks=_COORDINATE_FREE_TASKS,
            semantics=SemanticEffect.PRESERVES,
            parameters=(VIGNETTE_STRENGTH,),
        ),
        *(
            _operation(
                op,
                family=AugmentFamily.SPATIAL,
                amount=_INERT_AMOUNT,
                # Neither mirrors nor re-axes the frame, so every keypoint keeps
                # its identity and a pose label can follow.
                tasks=tasks,
                semantics=SemanticEffect.PRESERVES,
                parameters=parameters,
                loss=LossPolicy.LOSSY,
            )
            for op, tasks, parameters in (
                (AugmentOp.TRANSLATE, _COORDINATE_FREE_TASKS, (MAX_TRANSLATE, PAD_FILL)),
                (AugmentOp.ZOOM, _COORDINATE_FREE_TASKS, (MAX_ZOOM, PAD_FILL)),
                (AugmentOp.SHEAR, _COORDINATE_FREE_TASKS, (MAX_SHEAR, PAD_FILL)),
                # A crop does not say whether what an image-level class names is
                # still in the window, so it serves no classifier.
                (AugmentOp.RANDOM_CROP, _CROP_TASKS, (MIN_SIZE,)),
                (AugmentOp.RANDOM_RESIZED_CROP, _CROP_TASKS, (MIN_AREA, MAX_ASPECT)),
            )
        ),
        _operation(
            AugmentOp.OBJECT_SAFE_CROP,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            # Holding one object whole says nothing about the others an
            # image-level class may name, so it serves no classifier either.
            tasks=_CROP_TASKS,
            semantics=SemanticEffect.PRESERVES,
            parameters=(OBJECT_MIN_SIZE,),
            loss=LossPolicy.LOSSY,
            reads_labels=True,
        ),
        _operation(
            AugmentOp.MOSAIC,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            tasks=frozenset({Task.DETECT}),
            semantics=SemanticEffect.PRESERVES,
            parameters=(MIN_VISIBLE,),
            loss=LossPolicy.LOSSY,
            reads_donors=True,
        ),
        _operation(
            AugmentOp.FOG,
            family=AugmentFamily.PHOTOMETRIC,
            amount=_INERT_AMOUNT,
            tasks=_COORDINATE_FREE_TASKS,
            semantics=SemanticEffect.OBSCURES,
            parameters=(MAX_DENSITY,),
        ),
        _operation(
            AugmentOp.PERSPECTIVE,
            family=AugmentFamily.SPATIAL,
            amount=_INERT_AMOUNT,
            # Neither mirrors nor re-axes the frame, so a keypoint keeps its
            # identity; a box or a rotated box is refused, so neither task is served.
            tasks=_COORDINATE_FREE_TASKS - {Task.DETECT, Task.OBB},
            semantics=SemanticEffect.PRESERVES,
            parameters=(MAX_DISTORTION, PAD_FILL),
            loss=LossPolicy.LOSSY,
        ),
        _operation(
            AugmentOp.CHROMATIC_ABERRATION,
            family=AugmentFamily.PHOTOMETRIC,
            amount=_INERT_AMOUNT,
            tasks=_COORDINATE_FREE_TASKS,
            semantics=SemanticEffect.PRESERVES,
            parameters=(ABERRATION_MAX_SHIFT,),
        ),
    )
}
"""Every registered version of every augmentation, keyed ``(op, version)``.

Ordered by :class:`AugmentOp` and then version, and exhaustive: every op has
at least one version, which a test holds. A version, once registered, is never
removed or changed — a stored recipe names it, and the recipe's hash and every
variant it drew depend on it staying what it was. A behaviour change is a new
version beside it.
"""


def augment_operations() -> tuple[AugmentOperation, ...]:
    """The registry in its stable order: by op as :class:`AugmentOp` declares them, then version."""
    return tuple(AUGMENT_OPERATIONS.values())


def augment_operation(op: AugmentOp, version: int = 1) -> AugmentOperation:
    """The registered operation for ``(op, version)``.

    Raises:
        ValueError: no such version of the op is registered.
    """
    operation = AUGMENT_OPERATIONS.get((op, version))
    if operation is None:
        known = sorted(v for o, v in AUGMENT_OPERATIONS if o is op)
        raise ValueError(
            f"{op.value} has no version {version}; registered versions: "
            f"{', '.join(map(str, known)) or 'none'}"
        )
    return operation


class AugmentStep(BaseModel):
    """One augmentation in a recipe.

    ``amount`` bounds the brightness and contrast factors — each is drawn
    uniformly from ``[1 - amount, 1 + amount]`` — and means nothing to
    ``hflip``, which always mirrors, or ``rot90``, whose draw has no magnitude.

    ``version`` names which registered :class:`AugmentOperation` the step
    runs and ``params`` holds the parameters that operation declares beyond
    ``amount``; an unknown version, an undeclared parameter or a value out of
    range is refused. Both are left out of the serialized step while they hold
    their legacy values — version 1, no params — which is what keeps every
    recipe written before they existed at the same canonical bytes and hash.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["augment"] = "augment"
    op: AugmentOp
    amount: float = Field(default=AMOUNT.default, gt=AMOUNT.minimum, le=AMOUNT.maximum)
    version: int = Field(default=1, ge=1, strict=True, exclude_if=lambda value: value == 1)
    params: dict[str, StrictBool | StrictInt | StrictFloat] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )

    @field_validator("version")
    @classmethod
    def _version_is_registered(cls, value: int, info: ValidationInfo) -> int:
        op = info.data.get("op")
        if isinstance(op, AugmentOp):
            augment_operation(op, value)
        return value

    @field_validator("params")
    @classmethod
    def _params_are_declared(
        cls, value: dict[str, ParameterValue], info: ValidationInfo
    ) -> dict[str, ParameterValue]:
        op, version = info.data.get("op"), info.data.get("version")
        if not isinstance(op, AugmentOp) or not isinstance(version, int):
            return value
        return augment_operation(op, version).checked_params(value)

    def __hash__(self) -> int:
        return hash(
            (self.kind, self.op, self.amount, self.version, tuple(sorted(self.params.items())))
        )

    @property
    def name(self) -> str:
        """What a refusal calls this step: its augmentation op."""
        return self.op.value

    @property
    def operation(self) -> AugmentOperation:
        """The registered operation this step runs."""
        return augment_operation(self.op, self.version)

    def parameter_value(self, name: str) -> ParameterValue:
        """The value of a declared parameter: as the step holds it, or its declared default.

        Raises:
            ValueError: the operation declares no parameter of that name.
        """
        if name == AMOUNT.name:
            return self.amount
        if name in self.params:
            return self.params[name]
        declared = self.operation.parameter(name)
        if declared is None:
            raise ValueError(f"{self.op.value} declares no parameter {name!r}")
        return declared.default

    @property
    def supported_geometries(self) -> frozenset[GeometryType]:
        """What this augmentation can transform, read from :data:`AUGMENT_GEOMETRIES`."""
        return AUGMENT_GEOMETRIES[self.op]

    @property
    def depth(self) -> DepthRule:
        """What this augmentation does to a depth map, as its registered operation declares."""
        return self.operation.depth


Step = Annotated[ResizeStep | AugmentStep, Field(discriminator="kind")]
"""Every step a recipe can hold, discriminated the way ``Geometry`` is."""


class BalancePolicy(StrEnum):
    """How a balanced recipe sets each class's target count of training labels.

    ``uniform`` raises every class toward the train fold's largest class.
    ``class_target`` raises the classes it names toward the counts it names,
    and leaves every other class to whatever co-occurrence gives it.
    """

    UNIFORM = "uniform"
    CLASS_TARGET = "class_target"


#: How many classes a ``class_target`` balance can name.
MAX_BALANCE_TARGETS: Final = 1000


class ClassBalance(BaseModel):
    """Which train images a recipe draws variants for, and how many each.

    Without it every train image gets ``variants_per_asset`` variants. With
    it, ``variants_per_asset`` is the most any one image gets and the counts
    are planned per image toward each class's target, counted in labels;
    ``max_variants`` caps the variants the whole export draws. ``targets``
    holds the count per class for ``class_target`` and is empty for
    ``uniform``. Both are left out of the serialized balance while they hold
    their defaults.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy: BalancePolicy
    targets: dict[str, Annotated[StrictInt, Field(ge=1, le=100_000_000)]] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    max_variants: StrictInt | None = Field(
        default=None, ge=1, le=100_000_000, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def _targets_fit_the_policy(self) -> ClassBalance:
        if self.policy is BalancePolicy.UNIFORM and self.targets:
            raise ValueError("a uniform balance targets the largest class and names no targets")
        if self.policy is BalancePolicy.CLASS_TARGET and not self.targets:
            raise ValueError("a class_target balance names at least one class and its target")
        if len(self.targets) > MAX_BALANCE_TARGETS:
            raise ValueError(f"a balance names at most {MAX_BALANCE_TARGETS} classes")
        if any(not name.strip() for name in self.targets):
            raise ValueError("a balance target names a class, not an empty string")
        if not all(is_encodable(name) for name in self.targets):
            raise ValueError(f"a balance target must not hold {UNENCODABLE_TEXT}")
        return self

    def __hash__(self) -> int:
        return hash((self.policy, tuple(sorted(self.targets.items())), self.max_variants))


class RecipeSpec(BaseModel):
    """The value an export snapshots: the steps, and how many variants they make.

    ``target`` records which export target's hints the recipe was written from
    and is informational — nothing resolves it, and a recipe applies to any
    export. ``variants_per_asset`` counts *augmented* outputs: variant 0 is the
    base image and always exists, variants 1..n exist only when augmentation
    does, which is what the cross-field rules below hold in both directions.

    ``balance`` plans how many of those variants each train image gets; see
    :class:`ClassBalance`. It is left out of the serialized spec while it is
    ``None``, so every recipe written before it existed keeps its hash.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    target: str | None
    steps: tuple[Step, ...]
    variants_per_asset: int = Field(default=0, ge=0, le=8)
    balance: ClassBalance | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _steps_and_variants_agree(self) -> RecipeSpec:
        resize_positions = [
            index for index, step in enumerate(self.steps) if isinstance(step, ResizeStep)
        ]
        if len(resize_positions) > 1:
            raise ValueError("a recipe holds at most one resize step")
        if resize_positions and resize_positions[0] != 0:
            raise ValueError("a resize step comes before every augmentation step")
        ops = [step.op for step in self.steps if isinstance(step, AugmentStep)]
        if len(set(ops)) != len(ops):
            raise ValueError("a recipe applies each augmentation at most once")
        if ops and self.variants_per_asset < 1:
            raise ValueError(
                "augmentation steps with variants_per_asset 0 would never run; "
                "ask for at least one variant or drop the steps"
            )
        if AugmentOp.COARSE_DROPOUT in ops:
            # A share hidden is judged once, so a later cut could leave a kept
            # label showing less than the keep fraction.
            for op in ops[ops.index(AugmentOp.COARSE_DROPOUT) + 1 :]:
                if op in CUTTING_SPATIAL_OPS:
                    raise ValueError(
                        f"coarse_dropout comes after {op.value} in a recipe holding both"
                    )
        if AugmentOp.OBJECT_SAFE_CROP in ops:
            # The window is chosen from the labels where the resize left them,
            # so no step may move them before it draws.
            for op in ops[: ops.index(AugmentOp.OBJECT_SAFE_CROP)]:
                if op not in LABEL_KEEPING_OPS:
                    raise ValueError(
                        f"object_safe_crop comes before {op.value} in a recipe holding both: "
                        "it chooses its window from the labels where the resize left them"
                    )
        if AugmentOp.MOSAIC in ops:
            if ops[0] is not AugmentOp.MOSAIC:
                raise ValueError(
                    f"mosaic comes after {ops[0].value} in a recipe holding both: it composes "
                    "the images where the resize left them, and only a resize may precede it"
                )
            for op in ops[1:]:
                if op not in LABEL_KEEPING_OPS and op is not AugmentOp.COARSE_DROPOUT:
                    raise ValueError(
                        f"mosaic and {op.value} cannot share a recipe: after a mosaic only steps "
                        "that move no label, or coarse_dropout, may run"
                    )
            if self.balance is not None:
                raise ValueError(
                    "a balance counts each variant as a copy of its image's labels, and a "
                    "mosaic variant holds four images' labels; drop the balance or the mosaic"
                )
        if self.variants_per_asset >= 1 and not ops:
            raise ValueError(
                "variants_per_asset asks for augmented outputs and no augmentation "
                "step says what they are; add one or set it to 0"
            )
        if self.balance is not None and self.variants_per_asset < 1:
            raise ValueError(
                "a balance plans augmented variants and variants_per_asset 0 allows none; "
                "set variants_per_asset to the most one image may get"
            )
        return self


class PreprocessingRecipe(BaseModel):
    """A stored, named recipe: project resource around a :class:`RecipeSpec`.

    The spec is what an export snapshots by value; the wrapper is what a
    project lists and edits. Editing or deleting one never alters a past
    export, because the export kept the spec, not the name.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    name: str
    spec: RecipeSpec
    created_at: datetime
    updated_at: datetime


def recipe_hash(spec: RecipeSpec) -> str:
    """The one name of a spec's content, over its canonical bytes.

    The same encoder and digest the manifest uses, so key order, construction
    path and whitespace cannot make two equal specs hash apart.
    """
    return sha256_hex(canonical_bytes(spec))


def variant_seed(recipe_hash: str, content_hash: str, k: int, objects: str | None = None) -> bytes:
    """The digest every draw for variant ``k`` of one image reads from.

    ``sha256(f"{recipe_hash}:{content_hash}:{k}")`` — the recipe, the image and
    the variant index, nothing else, so the same recipe over the same bytes
    draws the same variant on any machine. Variant 0 is the base image and
    never draws; variants are ``1..n``.

    A recipe holding a step that reads labels passes ``objects``, the digest of
    the snapshot its plan read, and the seed is
    ``sha256(f"{recipe_hash}:{content_hash}:{objects}:{k}")``, so one image
    under two different labels draws two different variants.
    """
    if objects is None:
        return hashlib.sha256(f"{recipe_hash}:{content_hash}:{k}".encode()).digest()
    return hashlib.sha256(f"{recipe_hash}:{content_hash}:{objects}:{k}".encode()).digest()


def recipe_reads_labels(spec: RecipeSpec) -> bool:
    """Whether a step of ``spec`` chooses its draw from the labels as well as the seed."""
    return any(step.operation.reads_labels for step in spec.steps if isinstance(step, AugmentStep))


def depth_dropped_by(spec: RecipeSpec) -> tuple[str, ...]:
    """The steps of ``spec`` whose variants are written without a depth map, in recipe order.

    Only augmentations can drop one, and they run over variants alone, so the
    base images keep theirs whatever this holds.
    """
    return tuple(step.name for step in spec.steps if step.depth is DepthRule.DROPPED)


def depth_resampled_by(spec: RecipeSpec) -> tuple[str, ...]:
    """The steps of ``spec`` that move a depth map's pixels nearest-neighbour, in recipe order."""
    return tuple(step.name for step in spec.steps if step.depth is DepthRule.RESAMPLED)


def recipe_reads_donors(spec: RecipeSpec) -> bool:
    """Whether a step of ``spec`` composes other train images of the release into a variant."""
    return any(step.operation.reads_donors for step in spec.steps if isinstance(step, AugmentStep))


def brightness_contrast_factors(seed: bytes, amount: float) -> tuple[float, float]:
    """This variant's brightness and contrast factors, in ``[1 - amount, 1 + amount]``.

    Brightness reads word 1 of the seed and contrast word 2 — fixed positions,
    whatever other steps the recipe holds, so adding a step never re-rolls the
    others. Word 0 is read by nothing; the positions here are load-bearing,
    because moving one would re-roll every variant an export already wrote.
    :data:`SHOWCASE_SEED` answers ``(1 + amount, 1 + amount)``.
    """
    if seed == SHOWCASE_SEED:
        return (1.0 + amount, 1.0 + amount)
    return (
        1.0 - amount + 2.0 * amount * _fraction(seed, 1),
        1.0 - amount + 2.0 * amount * _fraction(seed, 2),
    )


def rot90_quarter_turns(seed: bytes) -> int:
    """How many counter-clockwise quarter turns this variant rotates: 1, 2 or 3.

    Never 0 — a rot90 step that drew no rotation would emit the base image
    under a variant's name. Reads word 3 of the seed; :data:`SHOWCASE_SEED`
    answers one turn.
    """
    if seed == SHOWCASE_SEED:
        return 1
    return 1 + _word(seed, 3) % 3


def _word(seed: bytes, index: int) -> int:
    return int.from_bytes(seed[4 * index : 4 * index + 4], "big")


def _fraction(seed: bytes, index: int) -> float:
    return _word(seed, index) / 0xFFFFFFFF
