# usage: from visionset.formats.yolo_obb import YoloObbExporter, YoloObbImporter
"""The Ultralytics OBB dialect: ``class x1 y1 x2 y2 x3 y3 x4 y4`` per rotated box.

The layout of the ``ultralytics`` detection export — ``images/<fold>``,
``labels/<fold>``, one label file per picture (empty when it holds nothing) and
a ``data.yaml`` naming the folds and the classes by index in the release's
frozen schema order — with a row that is a class index and the rotated box's
four corners in order round the rectangle, each a fraction of the picture's
width or height. Ultralytics' OBB models (``yolo11n-obb`` and its siblings)
train on it.

**Rotated boxes only.** Every other geometry is dropped and the export report
says so; nothing is converted. A four-point polygon that happens to be a
rectangle is a polygon, and is dropped like any other. Corners are written to
twelve decimals and are not clamped into the picture, because clamping one
corner of a rotated box that crosses the edge bends it into a shape that is no
longer a rectangle; Ultralytics' own DOTA converter does not clamp either.
The compatibility report counts the boxes that cross it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Final

from visionset.formats._extent import AS_DRAWN, past_edge_notes
from visionset.formats._layout import dimensions_of
from visionset.formats._obb import decimal, obb_of
from visionset.formats._targets import self_target, ultralytics_target
from visionset.formats._yolo_writer import (
    DATA_FILENAME,
    LABELS_DIRNAME,
    class_index,
    class_names,
    write_data_yaml,
    write_label_layout,
)
from visionset.formats.yolo_obb.reader import YoloObbImporter
from visionset.kernel.domain import (
    ExportFacet,
    GeometryType,
    Manifest,
    ManifestAsset,
    Release,
    SplitAssignment,
    Task,
    obb_corners,
)
from visionset.kernel.ports import ContentReader

__all__ = ["DATA_FILENAME", "LABELS_DIRNAME", "TARGETS", "YoloObbExporter", "YoloObbImporter"]

#: Twelve decimals of a fraction keep a box drawn on a picture a hundred thousand
#: pixels wide a rectangle to within the reader's tolerance.
PRECISION: Final = 12

_ROTATED: Final = frozenset({GeometryType.OBB})

#: ``yolo-obb`` itself, and the Ultralytics models whose trainer has an obb task:
#: that task is served here, never by the ``ultralytics`` dialect.
TARGETS: Final = self_target("yolo-obb", _ROTATED) | frozenset(
    ultralytics_target(name, label, frozenset({Task.OBB}), _ROTATED)
    for name, label in (
        ("yolov8-obb", "YOLOv8-OBB"),
        ("yolo11-obb", "YOLO11-OBB"),
        ("yolo12-obb", "YOLO12-OBB"),
        ("yolo26-obb", "YOLO26-OBB"),
    )
)


class YoloObbExporter:
    """Writes a release's rotated boxes as an Ultralytics OBB dataset."""

    format_name = "yolo-obb"

    #: A row is a class index and four corners: every other geometry, and every
    #: facet a release holds beside one, is dropped.
    lossy = True

    loses = frozenset(ExportFacet)

    supported_geometries = _ROTATED

    degraded_geometries: frozenset[GeometryType] = frozenset()

    supported_modalities = frozenset({"image"})

    targets = TARGETS

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many boxes reach past their picture's edge, which is where they are written."""
        return past_edge_notes(manifest, self.supported_geometries, AS_DRAWN)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        folds = write_label_layout(manifest, dest, content, assignment, obb_rows)
        if folds:
            write_data_yaml(dest / DATA_FILENAME, class_names(manifest), folds)


def obb_rows(asset: ManifestAsset, index_of: Mapping[str, int]) -> Iterable[str]:
    """``class x1 y1 x2 y2 x3 y3 x4 y4`` per rotated box, as fractions of the picture."""
    width, height = dimensions_of(asset)
    for annotation in asset.annotations:
        index = class_index(asset, annotation, index_of)
        geometry = obb_of(annotation)
        if geometry is None:
            continue
        values = (
            decimal(value, PRECISION)
            for x, y in obb_corners(geometry)
            for value in (x / width, y / height)
        )
        yield f"{index} {' '.join(values)}"
