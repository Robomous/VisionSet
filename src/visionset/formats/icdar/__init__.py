# usage: from visionset.formats.icdar import IcdarExporter, IcdarImporter
"""ICDAR 2015 incidental scene text: ``x1,y1,x2,y2,x3,y3,x4,y4,transcription`` per region.

The ground truth of the ICDAR 2015 robust-reading localization and recognition
task: ``<fold>/images/<picture>`` and ``<fold>/gt/gt_<picture stem>.txt``, one
file per picture (empty when it holds nothing). A row is four corners in whole
pixels, in order round the region, and the transcription as the rest of the
line, commas included. The marker ``###`` says the region is a do-not-care one:
unreadable, to be ignored in training and evaluation.

**Text regions only.** A label is written only when its class designates a
transcription (``LabelClass.text``) and it is drawn as ``bbox``, ``obb`` or
``polygon``. A label of a class that designates none, or of another geometry, is
dropped and the export report says so, never written with an invented string.

**What a row cannot say, and what the export does.**

- A region whose boolean legibility attribute is ``false`` is written as ``###``.
  Any transcription it also carries is not written.
- A region with no transcription that is not marked unreadable is refused: the
  format has no spelling for "not read yet", and ``###`` would call it unreadable.
- A genuine transcription of ``###`` is refused: the format has no escape for it.
- A transcription holding a line break is refused: a row is one line.
- Corners are rounded half up to whole pixels, as the format spells them. A
  ``bbox`` and an ``obb`` are written as their four corners; a ``polygon`` of four
  vertices as it stands, and one of any other count as its bounding box
  (a degraded geometry).
- Reading order and every attribute but the transcription and legibility are not
  written; the report says so as ``attributes`` uncarried.

An import reads every row as a four-point ``polygon`` of one class, ``word``,
whose ``text`` attribute is the transcription and whose ``legible`` attribute is
``true``, or ``false`` for a ``###`` row, which carries no transcription. A
file's byte-order mark and CRLF line ends are accepted.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from math import floor
from pathlib import Path
from typing import Final

from visionset.formats._layout import folds_of, write_image
from visionset.formats._targets import self_target
from visionset.formats.icdar.reader import (
    GT_DIRNAME,
    GT_PREFIX,
    IMAGES_DIRNAME,
    LEGIBLE,
    TEXT,
    UNREADABLE_MARK,
    WORD,
    IcdarImporter,
)
from visionset.kernel.domain import (
    BboxGeometry,
    ExportFacet,
    GeometryType,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ObbGeometry,
    PolygonGeometry,
    Release,
    SplitAssignment,
    TextReading,
    obb_corners,
    read_text_region,
)
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

__all__ = [
    "GT_DIRNAME",
    "GT_PREFIX",
    "IMAGES_DIRNAME",
    "LEGIBLE",
    "TEXT",
    "UNREADABLE_MARK",
    "WORD",
    "IcdarExporter",
    "IcdarImporter",
]

_REGION_GEOMETRIES: Final = frozenset({GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON})
_LINE_BREAKS: Final = frozenset("\n\r\v\f\x1c\x1d\x1e\x85  ")


@dataclass(frozen=True, slots=True)
class _Region:
    annotation: ManifestAnnotation
    label_class: LabelClass
    reading: TextReading


class IcdarExporter:
    """Writes a release's text regions as ICDAR 2015 ground truth."""

    format_name = "icdar2015"

    lossy = True

    #: Reading order, confidence, provenance and every attribute but the two
    #: the format spells are not written.
    loses = frozenset(ExportFacet) - {ExportFacet.TRANSCRIPTION}

    writes_text = True

    text_only = True

    supported_geometries = frozenset({GeometryType.BBOX, GeometryType.OBB})

    degraded_geometries = frozenset({GeometryType.POLYGON})

    supported_modalities = frozenset({"image"})

    targets = self_target("icdar2015", frozenset({GeometryType.BBOX, GeometryType.OBB}))

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        regions = list(_regions(manifest, manifest.assets, strict=False))
        if not regions:
            return ()
        notes = [
            "corners are written in whole pixels, rounded half up; reading order and every "
            "attribute but the transcription and legibility are not written"
        ]
        silenced = sum(
            1 for one in regions if one.reading.unreadable and one.reading.transcription is not None
        )
        if silenced:
            notes.append(
                f"{silenced} region(s) marked unreadable carry a transcription, which ### replaces"
            )
        unread = sum(1 for one in regions if one.reading.needs_transcription)
        if unread:
            notes.append(
                f"{unread} region(s) await a transcription, and the export is refused until each "
                "is read or marked unreadable"
            )
        return tuple(notes)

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
        for asset in manifest.assets:
            rows = [_row(one) for one in _regions(manifest, (asset,))]
            fold = dest / folds[asset.asset_id]
            name = write_image(asset, fold / IMAGES_DIRNAME, content)
            target = fold / GT_DIRNAME / f"{GT_PREFIX}{Path(name).stem}.txt"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")


def _regions(
    manifest: Manifest, assets: Iterable[ManifestAsset], *, strict: bool = True
) -> Iterator[_Region]:
    classes = {one.name: one for one in manifest.classes}
    for asset in assets:
        for annotation in asset.annotations:
            if annotation.geometry.type not in _REGION_GEOMETRIES:
                continue
            label_class = classes.get(annotation.label_class)
            if label_class is None:
                if strict:
                    raise ExportSourceUnreadable(
                        f"asset {asset.asset_id} carries class {annotation.label_class!r}, "
                        "which the release's schema does not declare"
                    )
                continue
            reading = read_text_region(label_class, annotation.attributes)
            if reading is None:
                continue
            yield _Region(annotation, label_class, reading)


def _row(region: _Region) -> str:
    corners = ",".join(str(value) for corner in _corners(region.annotation) for value in corner)
    return f"{corners},{_text(region)}"


def _text(region: _Region) -> str:
    reading = region.reading
    if reading.unreadable:
        return UNREADABLE_MARK
    where = f"region {region.annotation.id} of class {region.label_class.name!r}"
    text = reading.transcription
    if text is None:
        raise ExportSourceUnreadable(
            f"{where} has no transcription and is not marked unreadable; ICDAR 2015 has no "
            "spelling for a region not yet read, so read it or mark it unreadable first"
        )
    if text == UNREADABLE_MARK:
        raise ExportSourceUnreadable(
            f"{where} reads {UNREADABLE_MARK!r}, which ICDAR 2015 reserves for an unreadable "
            "region and has no escape for"
        )
    if not _LINE_BREAKS.isdisjoint(text):
        raise ExportSourceUnreadable(
            f"{where} holds a line break, which a row of ICDAR 2015 cannot carry"
        )
    return text


def _corners(annotation: ManifestAnnotation) -> tuple[tuple[int, int], ...]:
    geometry = annotation.geometry
    points: tuple[tuple[float, float], ...]
    if isinstance(geometry, BboxGeometry):
        right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
        points = (
            (geometry.x, geometry.y),
            (right, geometry.y),
            (right, bottom),
            (geometry.x, bottom),
        )
    elif isinstance(geometry, ObbGeometry):
        points = obb_corners(geometry)
    elif isinstance(geometry, PolygonGeometry) and len(geometry.points) == 4:
        points = tuple(geometry.points)
    elif isinstance(geometry, PolygonGeometry):
        left = min(x for x, _ in geometry.points)
        right = max(x for x, _ in geometry.points)
        top = min(y for _, y in geometry.points)
        bottom = max(y for _, y in geometry.points)
        points = ((left, top), (right, top), (right, bottom), (left, bottom))
    else:
        raise ExportSourceUnreadable(f"annotation {annotation.id} is not a text region geometry")
    return tuple((_whole(x), _whole(y)) for x, y in points)


def _whole(value: float) -> int:
    return floor(value + 0.5)
