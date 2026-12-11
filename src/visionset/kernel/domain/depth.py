# usage: from visionset.kernel.domain import AssetDepth, DepthRaster, decode_depth, encode_depth
"""A depth map: one metric raster per image asset, stored beside it.

The decision is "A depth map is a per-asset raster, not an annotation" in
``docs/content/architecture/decisions/``. A value is z-depth in metres along
the camera's forward axis, on the asset's own pixel grid. A pixel without a
measurement is non-finite; zero and a negative distance are refused, never read
as "no measurement".

**The stored bytes describe themselves**: the 8-byte magic :data:`DEPTH_MAGIC`,
the width and the height as little-endian ``uint32``, then ``width * height``
little-endian ``float32`` samples in row-major order, ``values[y * width + x]``.
:func:`encode_depth` writes every invalid pixel as the one quiet NaN, so two maps
measuring the same distances are the same bytes and the same blob.

Pure Python over :mod:`array`, because numpy is not a dependency of the kernel.
"""

from __future__ import annotations

import struct
import sys
from array import array
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from math import isfinite, nan, sqrt
from typing import BinaryIO, Final, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.domain.calibration import Calibration, PlumbBobDistortion
from visionset.kernel.errors import DepthMapInvalid, DepthResolutionMismatch

DEPTH_MAGIC: Final = b"VSDEPTH1"

_HEADER: Final = struct.Struct("<8sII")

DEPTH_HEADER_SIZE: Final = _HEADER.size

_SAMPLE_SIZE: Final = 4

MAX_DEPTH_SOURCE_LENGTH: Final = 200

_BIG_ENDIAN: Final = sys.byteorder == "big"

#: The most fixed-point steps that undo a lens distortion before a ray is taken
#: as found; each step stops early once it moves less than ``_UNDISTORT_TOLERANCE``.
_UNDISTORT_STEPS: Final = 20

_UNDISTORT_TOLERANCE: Final = 1e-12

#: How far a found ray may land from the pixel it was traced from once distorted
#: again, in normalised image coordinates, before the lens is taken as not
#: invertible there.
_REDISTORT_TOLERANCE: Final = 1e-6

#: Samples read from a stream per step, so a header naming a huge size cannot
#: make one read allocate it.
_READ_CHUNK_SAMPLES: Final = 1 << 18


class DepthConvention(StrEnum):
    """What a supplied distance measures: along the camera's forward axis, or along the ray."""

    Z = "z"
    RAY = "ray"


class DepthLossKind(StrEnum):
    """A conversion made on the way in, so the stored map is not the supplied bytes."""

    RAY_TO_Z = "ray_to_z"
    INTEGER_COUNTS = "integer_counts"
    #: A model answered at its own input size and its adapter resampled the
    #: answer onto the asset's grid.
    MODEL_RESAMPLED = "model_resampled"


class DepthOrigin(StrEnum):
    """Where a stored depth map came from, recorded by the service that wrote it.

    ``measured`` is a supplied map its supplier declared a measurement, such as a
    sensor's; ``imported`` is a supplied map nobody declared measured;
    ``estimated`` is a model's answer, written only by depth estimation. No
    surface that takes a supplied file can record ``estimated``, and ``source``
    stays a free label beside it.
    """

    MEASURED = "measured"
    IMPORTED = "imported"
    ESTIMATED = "estimated"


class DepthWriting(StrEnum):
    """How an export format writes a depth map: the stored float32 metres, or quantised.

    An exporter declares it as the optional ``writes_depth``; one declaring none
    writes no depth map, and a release holding one reports it uncarried.
    """

    EXACT = "exact"
    QUANTISED = "quantised"


class DepthLoss(BaseModel):
    """One conversion an attach made, with what it did in words."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: DepthLossKind
    reason: str


@dataclass(frozen=True, eq=False)
class DepthImage:
    """The samples of a decoded image file, before they are read as metres.

    ``integer`` says the samples are counts that need a scale; otherwise they
    are already floating-point metres.
    """

    width: int
    height: int
    samples: Sequence[float]
    integer: bool


@dataclass(frozen=True, eq=False)
class DepthRaster:
    """A validated depth map in memory: ``values[y * width + x]`` metres, NaN where invalid.

    Construction copies ``values`` into a ``float32`` array, writes every
    non-finite sample as NaN, and refuses a zero or negative one, so a raster
    that exists is one that may be stored. The measured range is kept beside it.

    Raises:
        DepthMapInvalid: a side is not a positive integer, the sample count is
            not ``width * height``, or a sample is zero or negative.
    """

    width: int
    height: int
    values: array[float]
    valid_pixel_count: int = field(init=False)
    min_depth_m: float | None = field(init=False)
    max_depth_m: float | None = field(init=False)

    def __post_init__(self) -> None:
        for name, side in (("width", self.width), ("height", self.height)):
            if isinstance(side, bool) or not isinstance(side, int) or side < 1:
                raise DepthMapInvalid(f"a depth map's {name} is a positive integer, not {side!r}")
        if not isinstance(self.values, array) or self.values.typecode != "f":
            raise DepthMapInvalid("a depth map's samples are a float32 array")
        expected = self.width * self.height
        if len(self.values) != expected:
            raise DepthMapInvalid(
                f"a {self.width}x{self.height} depth map has {expected} samples, "
                f"not {len(self.values)}"
            )
        valid = [value for value in self.values if isfinite(value)]
        low = min(valid, default=None)
        if low is not None and low <= 0.0:
            index = next(
                at for at, value in enumerate(self.values) if isfinite(value) and value <= 0.0
            )
            raise DepthMapInvalid(
                f"pixel ({index % self.width}, {index // self.width}) holds "
                f"{self.values[index]!r} m; a distance is positive, and a pixel with no "
                f"measurement is NaN"
            )
        stored = array("f", self.values)
        if len(valid) != expected:
            stored = array("f", (value if isfinite(value) else nan for value in self.values))
        object.__setattr__(self, "values", stored)
        object.__setattr__(self, "valid_pixel_count", len(valid))
        object.__setattr__(self, "min_depth_m", low)
        object.__setattr__(self, "max_depth_m", max(valid, default=None))

    @classmethod
    def of(cls, width: int, height: int, values: Iterable[float]) -> Self:
        """A raster from metres as Python floats, refusing a finite one ``float32`` cannot hold.

        A positive value too small for ``float32`` rounds to zero and is refused
        as zero; one too large would become an infinity, read as "no
        measurement", and is refused instead of being silently dropped.

        Raises:
            DepthMapInvalid: as the constructor, or a finite value overflows ``float32``.
        """
        given = list(values)
        stored = array("f", given)
        for index, (before, after) in enumerate(zip(given, stored, strict=True)):
            if isfinite(before) and not isfinite(after):
                raise DepthMapInvalid(
                    f"sample {index} is {before!r} m, beyond what float32 can hold"
                )
        return cls(width=width, height=height, values=stored)


def encode_depth(raster: DepthRaster) -> bytes:
    """The stored bytes of a raster: header, then little-endian ``float32`` samples."""
    samples = array("f", raster.values)
    if _BIG_ENDIAN:
        samples.byteswap()
    return _HEADER.pack(DEPTH_MAGIC, raster.width, raster.height) + samples.tobytes()


def decode_depth(data: bytes) -> DepthRaster:
    """The raster stored bytes describe, validated as one built in memory is.

    Raises:
        DepthMapInvalid: the bytes are shorter than the header, carry another
            magic, name a size their samples do not fill exactly, or hold a
            zero or negative sample.
    """
    if len(data) < DEPTH_HEADER_SIZE:
        raise DepthMapInvalid(
            f"a depth map starts with a {DEPTH_HEADER_SIZE}-byte header; got {len(data)} byte(s)"
        )
    magic, width, height = _HEADER.unpack_from(data)
    if magic != DEPTH_MAGIC:
        raise DepthMapInvalid(f"a depth map starts with {DEPTH_MAGIC!r}, not {magic!r}")
    expected = width * height * _SAMPLE_SIZE
    held = len(data) - DEPTH_HEADER_SIZE
    if held != expected:
        raise DepthMapInvalid(
            f"a {width}x{height} depth map holds {expected} bytes of samples, not {held}"
        )
    samples = array("f")
    samples.frombytes(data[DEPTH_HEADER_SIZE:])
    if _BIG_ENDIAN:
        samples.byteswap()
    return DepthRaster(width=width, height=height, values=samples)


def depth_from_image(
    image: DepthImage, *, scale: float | None, invalid_value: int | None
) -> tuple[DepthRaster, tuple[DepthLoss, ...]]:
    """The raster an image file holds, and the conversion that took when its samples are counts.

    A floating-point image is metres already and takes neither ``scale`` nor
    ``invalid_value``. An integer image is counts: each is ``count * scale``
    metres, and a count equal to ``invalid_value`` is a pixel with no
    measurement. Both are required for one, since guessing either would invent
    a unit or a measurement.

    Raises:
        DepthMapInvalid: ``scale`` or ``invalid_value`` is missing for an
            integer image or given for a floating-point one, ``scale`` is not a
            positive finite number, or a sample is not a positive distance.
    """
    if not image.integer:
        if scale is not None or invalid_value is not None:
            raise DepthMapInvalid(
                "a floating-point depth image is in metres already; scale and invalid_value "
                "apply only to an integer one"
            )
        return DepthRaster.of(image.width, image.height, image.samples), ()
    if scale is None or invalid_value is None:
        raise DepthMapInvalid(
            "an integer depth image is counts, not metres: give scale (metres per count) and "
            "invalid_value (the count that means no measurement, often 0)"
        )
    if isinstance(scale, bool) or not isfinite(scale) or scale <= 0.0:
        raise DepthMapInvalid(f"scale is a positive number of metres per count, not {scale!r}")
    metres = [nan if count == invalid_value else count * scale for count in image.samples]
    raster = DepthRaster.of(image.width, image.height, metres)
    loss = DepthLoss(
        kind=DepthLossKind.INTEGER_COUNTS,
        reason=(
            f"integer counts were read as {scale!r} m each and stored as float32 metres; "
            f"a count of {invalid_value} was stored as no measurement"
        ),
    )
    return raster, (loss,)


def ray_to_z(raster: DepthRaster, calibration: Calibration) -> DepthRaster:
    """The z-depth of a raster that holds distance along each pixel's ray.

    The ray of pixel ``(x, y)`` passes its centre, ``(x + 0.5, y + 0.5)`` in the
    pixel-edge frame the calibration projects into, after any lens distortion
    is undone. A distance ``r`` along a ray with normalised direction
    ``(a, b, 1)`` is ``z = r / sqrt(1 + a^2 + b^2)``. Invalid pixels stay invalid.

    Raises:
        DepthMapInvalid: the lens distortion cannot be undone at a measured
            pixel, so its ray, and its z-depth, are unknown.
    """
    intrinsics = calibration.intrinsics
    distortion = calibration.distortion
    fx, fy, cx, cy, skew = (
        intrinsics.fx,
        intrinsics.fy,
        intrinsics.cx,
        intrinsics.cy,
        intrinsics.skew,
    )
    width = raster.width
    out = array("f", raster.values)
    for y in range(raster.height):
        b0 = (y + 0.5 - cy) / fy
        row = y * width
        for x in range(width):
            distance = out[row + x]
            if not isfinite(distance):
                continue
            a0 = (x + 0.5 - cx - skew * b0) / fx
            a, b = a0, b0
            if distortion is not None:
                found = _undistorted(a0, b0, distortion)
                if found is None:
                    raise DepthMapInvalid(
                        f"the calibration's lens distortion cannot be undone at pixel ({x}, {y}), "
                        f"so its ray is unknown and the map cannot become z-depth; correct the "
                        f"distortion coefficients or supply z-depth"
                    )
                a, b = found
            out[row + x] = distance / sqrt(1.0 + a * a + b * b)
    return DepthRaster(width=raster.width, height=raster.height, values=out)


def ray_to_z_loss() -> DepthLoss:
    return DepthLoss(
        kind=DepthLossKind.RAY_TO_Z,
        reason=(
            "distances along each pixel's ray were converted to z-depth with the asset's "
            "calibration; the stored map is no longer the supplied values"
        ),
    )


def _undistorted(
    a0: float, b0: float, distortion: PlumbBobDistortion
) -> tuple[float, float] | None:
    k1, k2, k3, p1, p2 = distortion.k1, distortion.k2, distortion.k3, distortion.p1, distortion.p2
    a, b = a0, b0
    try:
        for _ in range(_UNDISTORT_STEPS):
            r2 = a * a + b * b
            radial = 1.0 + ((k3 * r2 + k2) * r2 + k1) * r2
            if not radial > 0.0:
                return None
            da = 2.0 * p1 * a * b + p2 * (r2 + 2.0 * a * a)
            db = p1 * (r2 + 2.0 * b * b) + 2.0 * p2 * a * b
            na, nb = (a0 - da) / radial, (b0 - db) / radial
            moved = abs(na - a) + abs(nb - b)
            a, b = na, nb
            if moved < _UNDISTORT_TOLERANCE:
                break
        r2 = a * a + b * b
        radial = 1.0 + ((k3 * r2 + k2) * r2 + k1) * r2
        xd = a * radial + 2.0 * p1 * a * b + p2 * (r2 + 2.0 * a * a)
        yd = b * radial + p1 * (r2 + 2.0 * b * b) + 2.0 * p2 * a * b
    except OverflowError:
        return None
    if not radial > 0.0 or not abs(xd - a0) + abs(yd - b0) <= _REDISTORT_TOLERANCE:
        return None
    return a, b


def read_depth(stream: BinaryIO, *, size: tuple[int, int] | None = None) -> DepthRaster:
    """The raster an open VSDEPTH1 stream holds, read without a second copy of the bytes.

    With ``size``, a header naming any other ``(width, height)`` is refused
    before a sample is read.

    Raises:
        DepthMapInvalid: as :func:`decode_depth`.
        DepthResolutionMismatch: the header names a size other than ``size``.
    """
    header = stream.read(DEPTH_HEADER_SIZE)
    if len(header) < DEPTH_HEADER_SIZE:
        raise DepthMapInvalid(
            f"a depth map starts with a {DEPTH_HEADER_SIZE}-byte header; got {len(header)} byte(s)"
        )
    magic, width, height = _HEADER.unpack(header)
    if magic != DEPTH_MAGIC:
        raise DepthMapInvalid(f"a depth map starts with {DEPTH_MAGIC!r}, not {magic!r}")
    if size is not None and (width, height) != size:
        raise DepthResolutionMismatch(
            f"the picture is {size[0]}x{size[1]}; the depth map is {width}x{height}"
        )
    samples = array("f")
    remaining = width * height
    try:
        while remaining:
            step = min(remaining, _READ_CHUNK_SAMPLES)
            samples.fromfile(stream, step)
            remaining -= step
    except (EOFError, ValueError, OverflowError, MemoryError) as exc:
        raise DepthMapInvalid(
            f"a {width}x{height} depth map holds {width * height * _SAMPLE_SIZE} bytes of "
            f"samples, and the stream ends before them"
        ) from exc
    if stream.read(1):
        raise DepthMapInvalid(
            f"a {width}x{height} depth map holds {width * height * _SAMPLE_SIZE} bytes of "
            f"samples, and the stream runs past them"
        )
    if _BIG_ENDIAN:
        samples.byteswap()
    return DepthRaster(width=width, height=height, values=samples)


def _check_range(
    valid_pixel_count: int, min_depth_m: float | None, max_depth_m: float | None
) -> None:
    if (min_depth_m is None) != (max_depth_m is None):
        raise ValueError("a depth range names both ends or neither")
    if (valid_pixel_count == 0) != (min_depth_m is None):
        raise ValueError("a depth range is present exactly when a pixel is valid")
    if min_depth_m is not None and max_depth_m is not None and min_depth_m > max_depth_m:
        raise ValueError(f"a depth range runs low to high, not {min_depth_m} to {max_depth_m}")


def _clean_source(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class AssetDepth(BaseModel):
    """The descriptor of the one depth map an asset carries; the samples are a blob.

    ``asset_id`` is the identity: an asset carries at most one depth map, and
    attaching another replaces it. ``content_hash`` names the encoded bytes in
    the blob store. ``min_depth_m`` and ``max_depth_m`` are over valid pixels
    and are ``None`` when none is valid. ``source`` is a free label naming the
    sensor or model the map came from; ``origin`` is what the writing service
    recorded about it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    asset_id: UUID
    content_hash: str
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    valid_pixel_count: int = Field(ge=0)
    min_depth_m: float | None = Field(default=None, gt=0)
    max_depth_m: float | None = Field(default=None, gt=0)
    source: str | None = Field(default=None, max_length=MAX_DEPTH_SOURCE_LENGTH)
    origin: DepthOrigin
    created_at: datetime

    @field_validator("source", mode="before")
    @classmethod
    def _blank_source_is_none(cls, value: str | None) -> str | None:
        return _clean_source(value)

    @model_validator(mode="after")
    def _range_matches_the_count(self) -> AssetDepth:
        if self.valid_pixel_count > self.width * self.height:
            raise ValueError(
                f"a {self.width}x{self.height} depth map has at most "
                f"{self.width * self.height} valid pixels"
            )
        _check_range(self.valid_pixel_count, self.min_depth_m, self.max_depth_m)
        return self


def describe_depth(
    asset_id: UUID,
    raster: DepthRaster,
    content_hash: str,
    *,
    source: str | None,
    origin: DepthOrigin,
    created_at: datetime,
) -> AssetDepth:
    """The descriptor row of ``raster`` stored under ``content_hash``."""
    return AssetDepth(
        asset_id=asset_id,
        content_hash=content_hash,
        width=raster.width,
        height=raster.height,
        valid_pixel_count=raster.valid_pixel_count,
        min_depth_m=raster.min_depth_m,
        max_depth_m=raster.max_depth_m,
        source=source,
        origin=origin,
        created_at=created_at,
    )


class ManifestDepth(BaseModel):
    """An asset's depth map as a release froze it: the blob and what it measured.

    The size is the asset's own and the blob states it again, so it is not
    repeated. ``source`` is **omitted** when the map names none. ``origin`` is
    **omitted** only in a document written before origins were recorded
    (manifest version 16); every later one states it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    content_hash: str
    valid_pixel_count: int = Field(ge=0)
    min_depth_m: float | None = Field(gt=0)
    max_depth_m: float | None = Field(gt=0)
    source: str | None = Field(
        default=None,
        max_length=MAX_DEPTH_SOURCE_LENGTH,
        exclude_if=lambda value: value is None,
    )
    origin: DepthOrigin | None = Field(default=None, exclude_if=lambda value: value is None)

    @field_validator("source", mode="before")
    @classmethod
    def _blank_source_is_none(cls, value: str | None) -> str | None:
        return _clean_source(value)

    @model_validator(mode="after")
    def _range_matches_the_count(self) -> ManifestDepth:
        _check_range(self.valid_pixel_count, self.min_depth_m, self.max_depth_m)
        return self

    @classmethod
    def of(cls, depth: AssetDepth) -> ManifestDepth:
        return cls(
            content_hash=depth.content_hash,
            valid_pixel_count=depth.valid_pixel_count,
            min_depth_m=depth.min_depth_m,
            max_depth_m=depth.max_depth_m,
            source=depth.source,
            origin=depth.origin,
        )


class DepthAttachment(BaseModel):
    """What an attach stored, and every conversion it made on the way in.

    ``losses`` is empty exactly when the stored map holds the supplied values.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    depth: AssetDepth
    losses: tuple[DepthLoss, ...] = ()


@dataclass(frozen=True, slots=True)
class AssetDepthEstimate:
    """What a depth estimator answered for one image: metres on the image's own grid.

    ``model_ref`` is on the answer for ``AssetSegmentation``'s reason. ``depth``
    is a validated raster, so an estimate that exists is one that may be
    stored; whether it fits the asset is checked when it is attached.
    ``conversions`` names what the adapter did to reach that grid, and is
    reported with the attach.
    """

    asset_id: UUID
    model_ref: str
    depth: DepthRaster
    conversions: tuple[DepthLoss, ...] = ()
