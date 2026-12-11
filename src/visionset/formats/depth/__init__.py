# usage: from visionset.formats.depth import DepthTiffExporter, YoloDepthExporter
"""Depth maps as per-picture depth images, beside the pictures and a descriptor.

Three formats share one layout: ``images/<fold>/<content hash>.<ext>``, the
picture's depth map at ``depth/<fold>/<content hash>.<suffix>``, one
``<fold>.txt`` split list per fold naming each picture and its depth map
(``yolo-depth`` excepted), and
:data:`DESCRIPTOR_FILENAME` at the top stating the unit, the axis and the
encoding, so the importers read an export back with nothing guessed.

- ``depth-tiff`` is lossless: a single-channel 32-bit float TIFF of the stored
  metres, NaN where nothing was measured.
- ``kitti-depth`` quantises, as KITTI depth completion does: a 16-bit PNG whose
  count is ``round(metres * 256)`` and whose ``0`` is no measurement. Values are
  kept within 1/512 m, and a distance no count can hold, beyond ``65535 / 256``
  m or of 1/512 m or less, is written ``0``; the descriptor counts those pixels per
  map. The compatibility report names the loss as ``depth_precision``.
- ``yolo-depth`` is lossless and is the layout Ultralytics' depth trainer
  reads: each map a 2D little-endian ``float32`` NPY of the stored metres, NaN
  where nothing was measured, which the trainer reads as its own ``0``, no
  measurement. A ``data.yaml`` names the folds and no split list is written,
  because Ultralytics reads a ``.txt`` split as a list of pictures only.

The descriptor names each map's ``sources`` and ``origins`` (``measured``,
``imported`` or ``estimated``) by its path, as the release states them.

A depth map is z-depth in metres along the camera's forward axis. Neither format
writes a label, so a release's labels are reported dropped, and a picture with
no depth map is written without one.
"""

from __future__ import annotations

import json
import sys
from array import array
from math import isfinite
from pathlib import Path
from typing import Any, Final

from visionset.formats._layout import FOLDS, IMAGES_DIRNAME, folds_of, write_image
from visionset.formats._targets import depth_target, self_target, ultralytics_target
from visionset.formats._yolo_writer import DATA_FILENAME
from visionset.formats.depth.reader import (
    DEPTH_DIRNAME,
    DEPTH_TIFF,
    DESCRIPTOR_FILENAME,
    DESCRIPTOR_VERSION,
    KITTI_DEPTH,
    KITTI_INVALID,
    KITTI_SCALE,
    DepthTiffImporter,
    KittiDepthImporter,
    read_descriptor,
)
from visionset.kernel.domain import (
    DepthRaster,
    DepthWriting,
    ExportFacet,
    Manifest,
    ManifestAsset,
    Release,
    SplitAssignment,
    Task,
    read_depth,
)
from visionset.kernel.errors import DepthMapInvalid, ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

#: The largest distance a ``kitti-depth`` count holds, ``65535 / 256`` metres.
KITTI_MAX_DEPTH_M: Final = 65535 * KITTI_SCALE

#: The distance at or under which a ``kitti-depth`` count rounds to ``0``.
KITTI_MIN_DEPTH_M: Final = KITTI_SCALE / 2

_LOSES: Final = frozenset(ExportFacet) - {ExportFacet.DEPTH, ExportFacet.DEPTH_PRECISION}

YOLO_DEPTH: Final = "yolo-depth"

#: The distance at or under which Ultralytics' depth loss and metrics count a
#: pixel as no measurement.
ULTRALYTICS_MIN_DEPTH_M: Final = 0.001

#: The same bound as the ``float32`` the trainer compares a stored distance to.
_ULTRALYTICS_MIN_F32: Final = array("f", [ULTRALYTICS_MIN_DEPTH_M])[0]

_NPY_MAGIC: Final = b"\x93NUMPY\x01\x00"

__all__ = [
    "DEPTH_DIRNAME",
    "DESCRIPTOR_FILENAME",
    "KITTI_MAX_DEPTH_M",
    "KITTI_MIN_DEPTH_M",
    "KITTI_SCALE",
    "DepthTiffExporter",
    "DepthTiffImporter",
    "KittiDepthExporter",
    "KittiDepthImporter",
    "ULTRALYTICS_MIN_DEPTH_M",
    "YOLO_DEPTH",
    "YoloDepthExporter",
    "quantised",
    "read_descriptor",
]


def quantised(raster: DepthRaster) -> tuple[array[int], int]:
    """A raster as ``kitti-depth`` counts, and how many measured pixels no count holds."""
    counts = array("H")
    unrepresentable = 0
    for value in raster.values:
        if not isfinite(value):
            counts.append(KITTI_INVALID)
            continue
        count = round(value / KITTI_SCALE)
        if count < 1 or count > 65535:
            unrepresentable += 1
            count = KITTI_INVALID
        counts.append(count)
    return counts, unrepresentable


class _DepthExporter:
    format_name: str
    writes_depth: DepthWriting
    suffix: str
    encoding: str
    split_lists = True

    lossy = True
    loses = _LOSES
    supported_geometries: frozenset[Any] = frozenset()
    degraded_geometries: frozenset[Any] = frozenset()
    supported_modalities = frozenset({"image"})

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        folds = folds_of(manifest, assignment)
        lists: dict[str, list[str]] = {}
        sources: dict[str, str] = {}
        origins: dict[str, str] = {}
        unrepresentable: dict[str, int] = {}
        for asset in manifest.assets:
            fold = folds[asset.asset_id]
            name = write_image(asset, dest / IMAGES_DIRNAME / fold, content)
            line = f"{IMAGES_DIRNAME}/{fold}/{name}"
            if asset.depth is not None:
                where = f"{DEPTH_DIRNAME}/{fold}/{asset.content_hash}{self.suffix}"
                lost = self._write(_raster_of(asset, content), dest / where)
                if lost:
                    unrepresentable[where] = lost
                if asset.depth.source is not None:
                    sources[where] = asset.depth.source
                if asset.depth.origin is not None:
                    origins[where] = asset.depth.origin.value
                line = f"{line} {where}"
            lists.setdefault(fold, []).append(line)
        if self.split_lists:
            for fold, lines in lists.items():
                (dest / f"{fold}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self._finish(dest, set(lists))
        descriptor: dict[str, Any] = {
            "format": self.format_name,
            "version": DESCRIPTOR_VERSION,
            "unit": "m",
            "axis": "z",
            "encoding": self.encoding,
            **self._encoding(),
            "images": IMAGES_DIRNAME,
            "depth": DEPTH_DIRNAME,
            "splits": [fold for fold in FOLDS if fold in lists],
            "sources": sources,
            "origins": origins,
            "visionset": {
                "release_id": str(release.id),
                "release_tag": release.tag,
                "manifest_hash": release.manifest_hash,
                **self._report(unrepresentable),
            },
        }
        (dest / DESCRIPTOR_FILENAME).write_text(
            json.dumps(descriptor, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def _encoding(self) -> dict[str, Any]:
        raise NotImplementedError

    def _finish(self, dest: Path, folds: set[str]) -> None:
        return None

    def _report(self, unrepresentable: dict[str, int]) -> dict[str, Any]:
        return {}

    def _write(self, raster: DepthRaster, target: Path) -> int:
        raise NotImplementedError


def _raster_of(asset: ManifestAsset, content: ContentReader) -> DepthRaster:
    assert asset.depth is not None
    try:
        with content(asset.depth.content_hash) as stream:
            raster = read_depth(stream)
    except DepthMapInvalid as exc:
        raise ExportSourceUnreadable(
            f"the depth map of asset {asset.asset_id} is not one: {exc}"
        ) from None
    if (raster.width, raster.height) != (asset.width, asset.height):
        raise ExportSourceUnreadable(
            f"the depth map of asset {asset.asset_id} is {raster.width}x{raster.height}, "
            f"not the {asset.width}x{asset.height} of its picture"
        )
    return raster


class DepthTiffExporter(_DepthExporter):
    """Writes each picture's depth map as a 32-bit float TIFF of metres, NaN for none."""

    format_name = DEPTH_TIFF
    writes_depth = DepthWriting.EXACT
    suffix = ".tiff"
    encoding = "float32"
    targets = depth_target(DEPTH_TIFF)

    def _encoding(self) -> dict[str, Any]:
        return {"invalid": "nan"}

    def _write(self, raster: DepthRaster, target: Path) -> int:
        from PIL import Image

        target.parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes("F", (raster.width, raster.height), raster.values.tobytes()).save(
            target, format="TIFF"
        )
        return 0


class KittiDepthExporter(_DepthExporter):
    """Writes each picture's depth map as KITTI depth completion's 16-bit PNG of 1/256 m."""

    format_name = KITTI_DEPTH
    writes_depth = DepthWriting.QUANTISED
    suffix = ".png"
    encoding = "uint16"
    targets = depth_target(KITTI_DEPTH)

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        held = [asset.depth for asset in manifest.assets if asset.depth is not None]
        if not held:
            return ()
        notes = [
            "kitti-depth writes each depth map as 16-bit counts of 1/256 m: every distance is "
            "rounded to the nearest count, within 1/512 m, and 0 means no measurement"
        ]
        beyond = sum(
            1
            for depth in held
            if depth.max_depth_m is not None
            and depth.min_depth_m is not None
            and (
                round(depth.max_depth_m / KITTI_SCALE) > 65535
                or round(depth.min_depth_m / KITTI_SCALE) < 1
            )
        )
        if beyond:
            notes.append(
                f"{beyond} depth map(s) hold a distance beyond {KITTI_MAX_DEPTH_M:g} m or "
                f"of {KITTI_MIN_DEPTH_M:g} m or less, which no count holds; those pixels are "
                f"written 0, no measurement, and {DESCRIPTOR_FILENAME} counts them per map"
            )
        return tuple(notes)

    def _encoding(self) -> dict[str, Any]:
        return {"scale": KITTI_SCALE, "invalid": KITTI_INVALID}

    def _report(self, unrepresentable: dict[str, int]) -> dict[str, Any]:
        return {"unrepresentable_pixels": unrepresentable}

    def _write(self, raster: DepthRaster, target: Path) -> int:
        from PIL import Image

        counts, lost = quantised(raster)
        if sys.byteorder == "big":
            counts.byteswap()
        target.parent.mkdir(parents=True, exist_ok=True)
        Image.frombytes("I;16", (raster.width, raster.height), counts.tobytes()).save(
            target, format="PNG"
        )
        return lost


class YoloDepthExporter(_DepthExporter):
    """Writes each picture's depth map as Ultralytics' depth layout: a float32 NPY of metres."""

    format_name = YOLO_DEPTH
    writes_depth = DepthWriting.EXACT
    suffix = ".npy"
    encoding = "float32"
    split_lists = False
    targets = self_target(YOLO_DEPTH, frozenset(), carries_depth=True) | frozenset(
        {
            ultralytics_target(
                "yolo26-depth", "YOLO26-Depth", frozenset({Task.DEPTH}), frozenset(), depth=True
            )
        }
    )

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        held = [asset.depth for asset in manifest.assets if asset.depth is not None]
        if not held:
            return ()
        notes = []
        bare = len(manifest.assets) - len(held)
        if bare:
            notes.append(
                f"{bare} picture(s) carry no depth map; they are written, and Ultralytics' "
                f"depth trainer skips a picture with no map"
            )
        near = sum(
            1
            for depth in held
            if depth.min_depth_m is not None and depth.min_depth_m <= _ULTRALYTICS_MIN_F32
        )
        if near:
            notes.append(
                f"{near} depth map(s) hold a distance of {ULTRALYTICS_MIN_DEPTH_M:g} m or less, "
                f"which is written exactly and which Ultralytics' depth loss and metrics count "
                f"as no measurement"
            )
        return tuple(notes)

    def _encoding(self) -> dict[str, Any]:
        return {"invalid": "nan"}

    def _finish(self, dest: Path, folds: set[str]) -> None:
        if not folds:
            return
        train = f"{IMAGES_DIRNAME}/train" if "train" in folds else f"{IMAGES_DIRNAME}/{min(folds)}"
        lines = [
            "# Written by VisionSet. Depth maps are float32 metres in depth/, NaN for none.",
            f"train: {train}",
            f"val: {IMAGES_DIRNAME}/val" if "val" in folds else f"val: {train}",
        ]
        if "test" in folds:
            lines.append(f"test: {IMAGES_DIRNAME}/test")
        lines += ["names:", "  0: depth"]
        (dest / DATA_FILENAME).write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _write(self, raster: DepthRaster, target: Path) -> int:
        values = array("f", raster.values)
        if sys.byteorder == "big":
            values.byteswap()
        shape = f"({raster.height}, {raster.width})"
        header = f"{{'descr': '<f4', 'fortran_order': False, 'shape': {shape}, }}"
        padding = -(len(_NPY_MAGIC) + 2 + len(header) + 1) % 64
        header = header + " " * padding + "\n"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            _NPY_MAGIC
            + len(header).to_bytes(2, "little")
            + header.encode("latin1")
            + values.tobytes()
        )
        return 0
