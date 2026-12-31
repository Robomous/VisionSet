# usage: from visionset.formats.icdar import IcdarImporter
"""ICDAR 2015 in: pictures and their ``gt_<stem>.txt`` rows of corners and a transcription.

The inverse of :class:`IcdarExporter`. Every picture under the source is paired
with its ground-truth file, looked for beside it as ``gt_<stem>.txt``, in the
``gt/`` directory that replaces the last ``images/`` segment of its path, and
else as the one file of that name in the whole source, which is how the
competition's own ``ch4_training_*`` folders lay out.

A row is eight coordinates and the rest of the line, commas included, as the
transcription. Four corners become a four-point polygon exactly as written,
quadrilateral or not; the region is never fitted to a rectangle. The transcription
``###`` marks an unreadable region and becomes ``legible = false`` with no
transcription; any other becomes ``text`` with ``legible = true``, and an empty
one is a reading of nothing. One class, ``word``, designates both.

A row of any other shape, coordinates that are not numbers, a region of no area
and a region wholly outside its measured picture are each a lost label. A picture
with no ground-truth file is imported unlabelled, a ground-truth file with no
picture loses its rows, and the split is not imported.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Final

from visionset.formats._reading import (
    IMAGE_SUFFIXES,
    Losses,
    files_under,
    measure,
    number,
    read_text,
    relative,
    to_dataset,
)
from visionset.kernel.domain import (
    Attribute,
    AttributeValue,
    GeometryType,
    ImportedClass,
    ImportedDataset,
    ImportedImage,
    ImportedLabel,
    ImportLossKind,
    PolygonGeometry,
    TextSpec,
    extent_of,
)
from visionset.kernel.domain.geometry import geometry_intersects_asset
from visionset.kernel.domain.ring_area import covered_area
from visionset.kernel.errors import ImportSourceUnreadable

IMAGES_DIRNAME: Final = "images"
GT_DIRNAME: Final = "gt"
GT_PREFIX: Final = "gt_"
UNREADABLE_MARK: Final = "###"

WORD: Final = "word"
TEXT: Final = "text"
LEGIBLE: Final = "legible"

_LABEL: Final = "ICDAR 2015"
_SUFFIX: Final = ".txt"
_FIELDS: Final = 9
_WORD_CLASS: Final = ImportedClass(
    name=WORD,
    geometries=(GeometryType.POLYGON,),
    attributes=(Attribute(name=TEXT, kind="string"), Attribute(name=LEGIBLE, kind="boolean")),
    text=TextSpec(transcription=TEXT, legibility=LEGIBLE),
)


class IcdarImporter:
    """Reads an ICDAR 2015 ground-truth dataset into an ``ImportedDataset``."""

    format_name = "icdar2015"

    def read(self, src: Path) -> ImportedDataset:
        if not src.is_dir():
            raise ImportSourceUnreadable(f"the ICDAR 2015 source {src.name!r} is not a directory")
        found = {
            PurePosixPath(relative(src, path)): path
            for path in files_under(src, src, IMAGE_SUFFIXES | {_SUFFIX})
        }
        pictures = [name for name in found if name.suffix.lower() in IMAGE_SUFFIXES]
        if not pictures:
            raise ImportSourceUnreadable(f"the ICDAR 2015 source {src.name!r} holds no pictures")
        label_files = {
            name: path
            for name, path in found.items()
            if name.suffix.lower() == _SUFFIX and name.name.startswith(GT_PREFIX)
        }
        by_name: defaultdict[str, list[PurePosixPath]] = defaultdict(list)
        for name in label_files:
            by_name[name.name].append(name)

        losses: Losses = Losses()
        images: list[ImportedImage] = []
        claimed: set[PurePosixPath] = set()
        for picture in pictures:
            label_path = _label_path_of(picture, label_files, by_name)
            if label_path is None:
                images.append(ImportedImage(path=picture))
                continue
            if label_path in claimed:
                raise ImportSourceUnreadable(
                    f"ground-truth file {str(label_path)!r} is claimed by more than one picture"
                )
            claimed.add(label_path)
            rows = _rows(label_files[label_path], str(label_path))
            size = measure(src / picture) if rows else None
            labels = tuple(
                label for row in rows if (label := _label(row, size, losses)) is not None
            )
            width, height = size if size is not None else (None, None)
            images.append(ImportedImage(path=picture, width=width, height=height, labels=labels))

        for label_path in sorted(set(label_files) - claimed):
            count = len(_rows(label_files[label_path], str(label_path)))
            losses[
                (ImportLossKind.LABEL, str(label_path), "a ground-truth file with no picture")
            ] += count
        return to_dataset((_WORD_CLASS,), images, losses, _LABEL)


def _label_path_of(
    picture: PurePosixPath,
    label_files: dict[PurePosixPath, Path],
    by_name: dict[str, list[PurePosixPath]],
) -> PurePosixPath | None:
    name = f"{GT_PREFIX}{picture.stem}{_SUFFIX}"
    candidates = [picture.with_name(name)]
    if IMAGES_DIRNAME in picture.parts[:-1]:
        parts = list(picture.parts)
        last = len(parts) - 2 - parts[-2::-1].index(IMAGES_DIRNAME)
        parts[last] = GT_DIRNAME
        candidates.insert(0, PurePosixPath(*parts).with_name(name))
    for candidate in candidates:
        if candidate in label_files:
            return candidate
    sole = by_name.get(name, [])
    return sole[0] if len(sole) == 1 else None


def _rows(path: Path, where: str) -> list[list[str]]:
    rows = []
    for line in read_text(path, where).split("\n"):
        line = line.removesuffix("\r")
        if line.strip():
            rows.append(line.split(",", _FIELDS - 1))
    return rows


def _label(fields: list[str], size: tuple[int, int] | None, losses: Losses) -> ImportedLabel | None:
    if len(fields) != _FIELDS:
        losses[
            (ImportLossKind.LABEL, "label row", "its row is not four corners and a transcription")
        ] += 1
        return None
    values = [number(token.strip(), "an ICDAR 2015 row") for token in fields[:8]]
    if any(value is None for value in values):
        losses[(ImportLossKind.LABEL, WORD, "its coordinates are not finite numbers")] += 1
        return None
    coordinates = [float(value) for value in values if value is not None]
    points = list(zip(coordinates[::2], coordinates[1::2], strict=True))
    geometry = PolygonGeometry(points=points)
    if covered_area(points) <= 0.0 or extent_of(geometry) is None:
        losses[(ImportLossKind.LABEL, WORD, "its four corners enclose no area")] += 1
        return None
    width, height = size if size is not None else (None, None)
    if not geometry_intersects_asset(geometry, width=width, height=height):
        losses[(ImportLossKind.LABEL, WORD, "it lies wholly outside its picture")] += 1
        return None
    transcription = fields[8]
    attributes: dict[str, AttributeValue] = (
        {LEGIBLE: False}
        if transcription == UNREADABLE_MARK
        else {TEXT: transcription, LEGIBLE: True}
    )
    return ImportedLabel(class_name=WORD, geometry=geometry, attributes=attributes)
