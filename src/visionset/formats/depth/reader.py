# usage: from visionset.formats.depth import DepthTiffImporter, KittiDepthImporter
"""Depth maps in: pictures beside per-picture depth images, as a descriptor states them.

Nothing about a depth map is guessed. The source holds :data:`DESCRIPTOR_FILENAME`
at its top, and the import is refused without one. It states the unit (metres),
the axis the distances are measured along, the encoding and, for integer
counts, the metres per count and the count meaning no measurement:

- ``depth-tiff``: ``"encoding": "float32"``, one single-channel 32-bit float
  TIFF of metres per picture, NaN where nothing was measured.
- ``kitti-depth``: ``"encoding": "uint16"``, one 16-bit PNG of counts per
  picture. ``scale`` defaults to KITTI depth completion's ``1/256`` m and
  ``invalid`` to its ``0``; a descriptor may state others.

Only z-depth is read. A descriptor saying the distances run along each pixel's
ray is refused: converting one needs the camera's calibration, and an asset the
import creates has none. Pictures live under ``<images>/<split>/`` and depth maps
under ``<depth>/<split>/`` for each split the descriptor lists, or directly
under them when it lists none; a picture's depth map has its relative path with
the encoding's suffix. A picture with no depth map is imported without one; a
depth map with no picture is a ``label`` loss. Reading the samples, refusing a
zero or negative distance and checking the size against the picture is the
import's, so every surface refuses them alike. The split is not imported.

A descriptor may state each map's ``origins`` (``measured``, ``imported`` or
``estimated``), as an export writes them; a map it states none for is
``imported``. An estimate exported and read back stays an estimate.
"""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.formats._reading import (
    IMAGE_SUFFIXES,
    Losses,
    files_under,
    read_text,
    relative,
    to_dataset,
)
from visionset.kernel.domain import (
    MAX_DEPTH_SOURCE_LENGTH,
    DepthOrigin,
    ImportedDataset,
    ImportedDepth,
    ImportedImage,
    ImportLossKind,
    require_relative_path,
)
from visionset.kernel.errors import ImportSourceUnreadable

DESCRIPTOR_FILENAME: Final = "depth.json"
DESCRIPTOR_VERSION: Final = 1
DEPTH_DIRNAME: Final = "depth"

DEPTH_TIFF: Final = "depth-tiff"
KITTI_DEPTH: Final = "kitti-depth"

#: KITTI depth completion's encoding: ``count / 256`` metres, ``0`` for no measurement.
KITTI_SCALE: Final = 1 / 256
KITTI_INVALID: Final = 0

Encoding = Literal["float32", "uint16"]

_SUFFIXES: Final[dict[str, frozenset[str]]] = {
    "float32": frozenset({".tiff", ".tif"}),
    "uint16": frozenset({".png"}),
}

_EXAMPLES: Final[dict[str, str]] = {
    "float32": '{"unit": "m", "axis": "z", "encoding": "float32", "invalid": "nan"}',
    "uint16": '{"unit": "m", "axis": "z", "encoding": "uint16", "scale": 0.00390625, "invalid": 0}',
}


class DepthDescriptor(BaseModel):
    """What :data:`DESCRIPTOR_FILENAME` states; ``invalid`` is ``"nan"`` or a count."""

    model_config = ConfigDict(frozen=True, extra="ignore", allow_inf_nan=False)

    unit: Literal["m"]
    axis: Literal["z", "ray"]
    encoding: Encoding
    scale: float | None = Field(default=None, gt=0)
    invalid: Literal["nan"] | int | None = None
    images: str = "images"
    depth: str = DEPTH_DIRNAME
    splits: tuple[str, ...] = ()
    sources: dict[str, str] = Field(default_factory=dict)
    origins: dict[str, DepthOrigin] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _consistent(self) -> DepthDescriptor:
        if self.encoding == "float32":
            if self.scale is not None:
                raise ValueError("float32 samples are metres already and take no scale")
            if self.invalid not in (None, "nan"):
                raise ValueError("a float32 depth map marks no measurement as NaN")
        elif self.invalid == "nan":
            raise ValueError(
                "an integer count cannot be NaN; name the count meaning no measurement"
            )
        for directory in (self.images, self.depth):
            require_relative_path(directory)
        images, depth = PurePosixPath(self.images), PurePosixPath(self.depth)
        if images.is_relative_to(depth) or depth.is_relative_to(images):
            raise ValueError("images and depth are different directories, neither inside the other")
        if len(set(self.splits)) != len(self.splits) or not all(
            split and "/" not in split and require_relative_path(split) for split in self.splits
        ):
            raise ValueError("splits are distinct single directory names")
        for path in self.origins:
            require_relative_path(path)
        for path, source in self.sources.items():
            require_relative_path(path)
            if len(source.strip()) > MAX_DEPTH_SOURCE_LENGTH:
                raise ValueError(
                    f"a depth map's source is at most {MAX_DEPTH_SOURCE_LENGTH} characters"
                )
        return self


def read_descriptor(src: Path, encoding: Encoding) -> DepthDescriptor:
    """The source's descriptor, refused with how to write one when absent or invalid."""
    path = src / DESCRIPTOR_FILENAME
    example = _EXAMPLES[encoding]
    if not path.is_file():
        raise ImportSourceUnreadable(
            f"the depth source {src.name!r} has no {DESCRIPTOR_FILENAME} at its top. A depth "
            f"map's unit, axis and encoding are not guessed: write one, for example {example}"
        )
    try:
        descriptor = DepthDescriptor.model_validate(
            json.loads(read_text(path, DESCRIPTOR_FILENAME))
        )
    except (OSError, ValueError, RecursionError) as exc:
        reason = exc if not isinstance(exc, ValidationError) else _first_errors(exc)
        raise ImportSourceUnreadable(
            f"{DESCRIPTOR_FILENAME} is not a valid descriptor: {reason}. For example {example}"
        ) from None
    if descriptor.encoding != encoding:
        raise ImportSourceUnreadable(
            f"{DESCRIPTOR_FILENAME} states {descriptor.encoding} samples; this format reads "
            f"{encoding}"
        )
    if descriptor.axis == "ray":
        raise ImportSourceUnreadable(
            f"{DESCRIPTOR_FILENAME} states distances along each pixel's ray. A depth map is "
            f"z-depth, and converting one needs the camera's calibration, which an asset the "
            f"import creates does not have: convert the maps to z-depth first, or import the "
            f"pictures, calibrate them and attach each map with convention ray"
        )
    return descriptor


def _first_errors(exc: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc']) or 'descriptor'}: {error['msg']}"
        for error in exc.errors()[:3]
    )


class _DepthImporter:
    format_name: str
    encoding: Encoding
    default_scale: float | None = None
    default_invalid: int | None = None

    def read(self, src: Path) -> ImportedDataset:
        if not src.is_dir():
            raise ImportSourceUnreadable(f"the depth source {src.name!r} is not a directory")
        descriptor = read_descriptor(src, self.encoding)
        scale = descriptor.scale if descriptor.scale is not None else self.default_scale
        invalid = descriptor.invalid if isinstance(descriptor.invalid, int) else None
        if self.encoding == "uint16":
            invalid = self.default_invalid if invalid is None else invalid
            if scale is None or invalid is None:
                raise ImportSourceUnreadable(
                    f"{DESCRIPTOR_FILENAME} states uint16 counts without the scale in metres "
                    f"per count and the count meaning no measurement; for example "
                    f"{_EXAMPLES['uint16']}"
                )
        losses: Losses = Losses()
        images: list[ImportedImage] = []
        for split in descriptor.splits or ("",):
            images.extend(self._split(src, descriptor, split, scale, invalid, losses))
        return to_dataset((), images, losses, self.format_name)

    def _split(
        self,
        src: Path,
        descriptor: DepthDescriptor,
        split: str,
        scale: float | None,
        invalid: int | None,
        losses: Losses,
    ) -> list[ImportedImage]:
        image_root = _directory(src, descriptor.images, split)
        depth_root = _directory(src, descriptor.depth, split, required=False)
        maps: dict[PurePosixPath, Path] = {}
        if depth_root.is_dir():
            for path in files_under(src, depth_root, _SUFFIXES[self.encoding]):
                key = PurePosixPath(path.relative_to(depth_root).as_posix()).with_suffix("")
                if key in maps:
                    raise ImportSourceUnreadable(
                        f"depth maps {relative(src, maps[key])!r} and {relative(src, path)!r} "
                        f"are both the depth map of {str(key)!r}"
                    )
                maps[key] = path
        images: list[ImportedImage] = []
        claimed: set[PurePosixPath] = set()
        for picture in files_under(src, image_root, IMAGE_SUFFIXES):
            key = PurePosixPath(picture.relative_to(image_root).as_posix()).with_suffix("")
            if key in claimed:
                raise ImportSourceUnreadable(
                    f"two pictures under {relative(src, image_root)!r} claim the depth map "
                    f"of {str(key)!r}"
                )
            claimed.add(key)
            found = maps.get(key)
            depth = None
            if found is not None:
                where = relative(src, found)
                depth = ImportedDepth(
                    path=PurePosixPath(where),
                    scale=scale if self.encoding == "uint16" else None,
                    invalid_value=invalid if self.encoding == "uint16" else None,
                    source=descriptor.sources.get(where),
                    origin=descriptor.origins.get(where, DepthOrigin.IMPORTED),
                )
            images.append(ImportedImage(path=PurePosixPath(relative(src, picture)), depth=depth))
        stray = len(set(maps) - claimed)
        if stray:
            losses[
                (ImportLossKind.LABEL, relative(src, depth_root), "a depth map with no picture")
            ] += stray
        return images


def _directory(src: Path, directory: str, split: str, *, required: bool = True) -> Path:
    path = src / directory / split if split else src / directory
    if required and not path.is_dir():
        raise ImportSourceUnreadable(
            f"the descriptor names {relative(src, path)!r}, which the source does not hold"
        )
    return path


class DepthTiffImporter(_DepthImporter):
    """Reads pictures and their 32-bit float TIFF depth maps in metres."""

    format_name = DEPTH_TIFF
    encoding: Encoding = "float32"


class KittiDepthImporter(_DepthImporter):
    """Reads pictures and their KITTI depth-completion style 16-bit PNG depth maps."""

    format_name = KITTI_DEPTH
    encoding: Encoding = "uint16"
    default_scale = KITTI_SCALE
    default_invalid = KITTI_INVALID
