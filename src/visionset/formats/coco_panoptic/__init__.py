# usage: from visionset.formats.coco_panoptic import CocoPanopticExporter, CocoPanopticImporter
"""COCO panoptic: an RGB segment PNG per picture, and a JSON per split saying what each segment is.

Independent of the ``coco`` instances format: its own files, and its PNGs are
segment maps, never class-index masks.

**Out.** ``annotations/panoptic_<fold>.json`` with ``info``, ``licenses``,
``images``, ``annotations`` and ``categories``; ``annotations/panoptic_<fold>/<hash>.png``
per picture; the pictures under ``images/<fold>/``. Every class whose declared
geometries include a mask or a polygon is a category, ids ``1`` upward in the
schema's order, with ``supercategory`` its own name and ``isthing`` ``1``:
VisionSet has no thing/stuff flag, and a mask is one object.

Each mask or polygon of a picture is one segment, ids ``1`` upward in the
manifest's order of its annotations, so two exports of one release agree. The
PNG holds each pixel's segment id as ``R + 256 * G + 65536 * B``, and ``0``,
void, where no segment is. ``segments_info`` gives each segment its
``category_id``, its ``bbox`` and ``area`` read off its pixels, and ``iscrowd``
``0``. A polygon is rasterized at pixel centres, so it is declared degraded;
boxes, tags and every other geometry are dropped, and attributes, confidence
and provenance have nowhere to go, so the format is lossy.

Refused by asset, over the whole manifest before anything is written, and by the
compatibility check in the same sentence (``refusal_in``): two segments claiming
one pixel, since a panoptic map gives each pixel one owner; a mask or polygon
covering no pixel; a mask not the size of its picture.

A recipe's steps are judged over every geometry written as a segment - masks
and polygons alike - as over panoptic segments (``judged_as``): only the
operations that keep each pixel's owner are allowed.
"""

from __future__ import annotations

import json
from array import array
from collections.abc import Iterator, Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any, Final, NamedTuple

from visionset import __version__
from visionset.formats._layout import FOLDS, IMAGES_DIRNAME, dimensions_of, folds_of, write_image
from visionset.formats._targets import self_target
from visionset.formats.coco_panoptic.reader import (
    ANNOTATIONS_DIRNAME,
    FORMAT_NAME,
    MAX_SEGMENT_ID,
    PANOPTIC_PREFIX,
    CocoPanopticImporter,
    read_segment_map,
)
from visionset.kernel.domain import (
    ExportFacet,
    GeometryType,
    LabelKind,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    MaskEncodingError,
    MaskGeometry,
    PolygonGeometry,
    Release,
    SplitAssignment,
    rasterize_polygon,
)
from visionset.kernel.domain.geometry import mask_runs
from visionset.kernel.domain.preprocessing_transform import VARIANT_MARKER
from visionset.kernel.domain.rle import check_mask_size, runs_area, runs_bounds
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

ISTHING: Final = 1
_WRITTEN: Final = frozenset({GeometryType.MASK, GeometryType.POLYGON})
_NAMED_IMAGES: Final = 3

__all__ = [
    "ANNOTATIONS_DIRNAME",
    "ISTHING",
    "PANOPTIC_PREFIX",
    "CocoPanopticExporter",
    "CocoPanopticImporter",
    "read_segment_map",
    "rgb_of",
]


class CocoPanopticExporter:
    """Writes a release's masks and polygons as COCO panoptic segment PNGs and JSON."""

    format_name = FORMAT_NAME

    lossy = True

    loses = frozenset(ExportFacet)

    supported_geometries = frozenset({GeometryType.MASK})

    #: Rasterized at pixel centres: what is finer than a pixel is lost.
    degraded_geometries = frozenset({GeometryType.POLYGON})

    supported_modalities = frozenset({"image"})

    targets = self_target(FORMAT_NAME, _WRITTEN)

    judged_as = dict.fromkeys(_WRITTEN, LabelKind.PANOPTIC)

    def refusal_in(self, manifest: Manifest) -> str | None:
        """Why some picture has no segment map, the sentence :meth:`export` raises."""
        ids, declared = _categories(manifest)
        named: list[str] = []
        remedies: dict[str, None] = {}
        refused = 0
        for asset in manifest.assets:
            try:
                _segments_of(asset, ids, declared)
            except _Unmappable as fault:
                refused += 1
                remedies.setdefault(fault.remedy)
                if len(named) < _NAMED_IMAGES:
                    named.append(f"{_subject(asset)} {fault.problem}")
        if not refused:
            return None
        if refused > len(named):
            named.append(f"and {refused - len(named)} more")
        return (
            f"{refused} image(s) cannot be written as a panoptic segment map: "
            f"{'; '.join(named)}. To export, {'; '.join(remedies)}"
        )

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        refusal = self.refusal_in(manifest)
        if refusal is not None:
            raise ExportSourceUnreadable(refusal)
        ids, declared = _categories(manifest)
        categories = [
            {"id": category_id, "name": name, "supercategory": name, "isthing": ISTHING}
            for name, category_id in ids.items()
        ]
        folds = folds_of(manifest, assignment)
        present = set(folds.values())
        documents: dict[str, dict[str, Any]] = {
            fold: {
                "info": _info(release, manifest),
                "licenses": [{"id": 1, "name": "unspecified", "url": ""}],
                "images": [],
                "annotations": [],
                "categories": categories,
            }
            for fold in FOLDS
            if fold in present
        }
        for asset in manifest.assets:
            fold = folds[asset.asset_id]
            document = documents[fold]
            image_id = len(document["images"]) + 1
            name = write_image(asset, dest / IMAGES_DIRNAME / fold, content)
            width, height = dimensions_of(asset)
            png = f"{asset.content_hash}.png"
            segments = _write_segments(
                asset,
                ids,
                declared,
                dest / ANNOTATIONS_DIRNAME / f"{PANOPTIC_PREFIX}{fold}" / png,
            )
            document["images"].append(
                {
                    "id": image_id,
                    "file_name": name,
                    "width": width,
                    "height": height,
                    "license": 1,
                }
            )
            document["annotations"].append(
                {"image_id": image_id, "file_name": png, "segments_info": segments}
            )
        for fold, document in documents.items():
            target = dest / ANNOTATIONS_DIRNAME / f"{PANOPTIC_PREFIX}{fold}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(document, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                encoding="utf-8",
            )


def _info(release: Release, manifest: Manifest) -> dict[str, Any]:
    return {
        "description": f"VisionSet release {release.tag}",
        "version": release.tag,
        "year": release.created_at.year,
        "contributor": f"VisionSet {__version__}",
        "date_created": release.created_at.isoformat(),
        "url": "",
        "visionset": {
            "release_id": str(release.id),
            "manifest_hash": release.manifest_hash,
            "manifest_version": manifest.manifest_version,
            "schema_version": manifest.schema_version,
        },
    }


def _write_segments(
    asset: ManifestAsset, ids: dict[str, int], declared: set[str], target: Path
) -> list[dict[str, Any]]:
    """Write one picture's segment PNG, and answer its ``segments_info``."""
    from PIL import Image

    width, height = dimensions_of(asset)
    owner, segments = _segment_map(asset, ids, declared)
    row_major = array("I")
    for y in range(height):
        row_major.extend(owner[y::height])
    target.parent.mkdir(parents=True, exist_ok=True)
    Image.frombytes("RGB", (width, height), rgb_of(row_major)).save(target, format="PNG")
    return segments


def _segment_map(
    asset: ManifestAsset, ids: dict[str, int], declared: set[str]
) -> tuple[array[int], list[dict[str, Any]]]:
    """One picture's segment id per pixel, column-major, and its ``segments_info``."""
    width, height = dimensions_of(asset)
    owner = array("I", [0]) * (width * height)
    segments: list[dict[str, Any]] = []
    for segment_id, (annotation, runs) in enumerate(_segments_of(asset, ids, declared), start=1):
        for start, end in _spans(runs):
            owner[start:end] = array("I", [segment_id]) * (end - start)
        bounds = runs_bounds(runs, height)
        assert bounds is not None
        left, top, right, bottom = bounds
        segments.append(
            {
                "id": segment_id,
                "category_id": ids[annotation.label_class],
                "area": runs_area(runs),
                "bbox": [left, top, right - left, bottom - top],
                "iscrowd": 0,
            }
        )
    return owner, segments


def rgb_of(ids: Sequence[int]) -> bytes:
    """Segment ids as RGB pixels, ``R + 256 * G + 65536 * B`` each."""
    pixels = bytearray(3 * len(ids))
    pixels[0::3] = bytes(value & 0xFF for value in ids)
    pixels[1::3] = bytes(value >> 8 & 0xFF for value in ids)
    pixels[2::3] = bytes(value >> 16 & 0xFF for value in ids)
    return bytes(pixels)


def _categories(manifest: Manifest) -> tuple[dict[str, int], set[str]]:
    """The category id of each class written, and the name of every class declared."""
    written = [one.name for one in manifest.classes if _WRITTEN & set(one.geometries)]
    ids = {name: index for index, name in enumerate(written, start=1)}
    return ids, {one.name for one in manifest.classes}


class _Unmappable(Exception):
    """A picture no segment map can hold."""

    def __init__(self, problem: str, remedy: str) -> None:
        super().__init__(problem)
        self.problem = problem
        self.remedy = remedy


class _Segment(NamedTuple):
    annotation: ManifestAnnotation
    runs: tuple[int, ...]


def _segments_of(asset: ManifestAsset, ids: dict[str, int], declared: set[str]) -> list[_Segment]:
    """One picture's segments in the order they are numbered, as column-major runs.

    Raises:
        _Unmappable: no segment map can hold this picture's labels.
    """
    if asset.width is None or asset.height is None:
        raise _Unmappable(
            "has no recorded pixel size", "leave out each image with no recorded pixel size"
        )
    width, height = asset.width, asset.height
    try:
        check_mask_size(height, width)
    except MaskEncodingError as exc:
        raise _Unmappable(
            f"is too large: {exc}", "leave out each image that is too large"
        ) from None
    segments: list[_Segment] = []
    for annotation in asset.annotations:
        mask = _mask_of(annotation, ids, declared, width=width, height=height)
        if mask is None:
            continue
        runs = mask_runs(mask)
        if not runs_area(runs):
            raise _Unmappable(
                f"has annotation {_named(annotation)}, which covers no pixel",
                "remove or redraw each label that covers no pixel",
            )
        segments.append(_Segment(annotation, runs))
    if len(segments) > MAX_SEGMENT_ID:
        raise _Unmappable(
            f"has more than {MAX_SEGMENT_ID} segments",
            f"keep at most {MAX_SEGMENT_ID} segments on an image",
        )
    _require_one_owner(asset, segments)
    return segments


def _require_one_owner(asset: ManifestAsset, segments: Sequence[_Segment]) -> None:
    claimed = sorted(
        (start, end, index)
        for index, segment in enumerate(segments)
        for start, end in _spans(segment.runs)
    )
    for (_, end, one), (start, _, other) in pairwise(claimed):
        if start < end:
            first, second = (segments[index].annotation for index in sorted((one, other)))
            raise _Unmappable(
                f"has annotations {_named(first)} and {_named(second)}, which claim the same "
                "pixels",
                "on each augmented copy, a polygon edge through pixel centres rasterizes to its "
                "other side after the flip or turn, so drop that step, or redraw the polygon as "
                "a mask"
                if VARIANT_MARKER in asset.content_hash
                else "remove each overlap, or export to coco, which keeps overlapping masks",
            )


def _spans(runs: Sequence[int]) -> Iterator[tuple[int, int]]:
    """Each foreground run's first pixel and the one after its last."""
    start = 0
    for index, run in enumerate(runs):
        if index % 2:
            yield start, start + run
        start += run


def _subject(asset: ManifestAsset) -> str:
    copy = " (an augmented copy)" if VARIANT_MARKER in asset.content_hash else ""
    return f"asset {asset.asset_id}{copy}"


def _named(annotation: ManifestAnnotation) -> str:
    return f"{annotation.id} ({annotation.label_class!r})"


def _mask_of(
    annotation: ManifestAnnotation,
    ids: dict[str, int],
    declared: set[str],
    *,
    width: int,
    height: int,
) -> MaskGeometry | None:
    name = annotation.label_class
    if name not in declared:
        raise _Unmappable(
            f"carries class {name!r}, which the release's schema does not declare",
            "declare each class in the schema and publish again",
        )
    geometry = annotation.geometry
    if not isinstance(geometry, MaskGeometry | PolygonGeometry):
        return None
    if name not in ids:
        raise _Unmappable(
            f"carries a {geometry.type.value} of class {name!r}, which the release's schema "
            "does not declare one for",
            "declare the geometry for each class in the schema and publish again",
        )
    if isinstance(geometry, PolygonGeometry):
        return rasterize_polygon(geometry, height=height, width=width)
    if geometry.size != (height, width):
        raise _Unmappable(
            f"carries a {geometry.size[0]} by {geometry.size[1]} mask, which is not the size of "
            "its picture",
            "redraw each mask that is not the size of its picture",
        )
    return geometry
