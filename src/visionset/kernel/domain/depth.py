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
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from math import isfinite, nan
from typing import Final, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset.kernel.errors import DepthMapInvalid

DEPTH_MAGIC: Final = b"VSDEPTH1"

_HEADER: Final = struct.Struct("<8sII")

DEPTH_HEADER_SIZE: Final = _HEADER.size

_SAMPLE_SIZE: Final = 4

MAX_DEPTH_SOURCE_LENGTH: Final = 200

_BIG_ENDIAN: Final = sys.byteorder == "big"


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
    sensor or model the map came from.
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
        created_at=created_at,
    )


class ManifestDepth(BaseModel):
    """An asset's depth map as a release froze it: the blob and what it measured.

    The size is the asset's own and the blob states it again, so it is not
    repeated. ``source`` is **omitted** when the map names none.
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
        )
