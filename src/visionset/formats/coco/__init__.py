# usage: from visionset.formats.coco import CocoExporter, CocoImporter
"""COCO instances: one JSON per split, boxes and polygon segmentation together.

The second exporter, and the one that makes the plugin architecture do something
with *n > 1*. It is also where v1's shape breaks down entirely rather than merely
being wrong in details.

**v1 has two COCO exporters and neither describes a dataset.**
``CocoDetectionExporter`` skips every annotation whose ``type`` is not ``bbox``;
``CocoSegmentationExporter`` skips every one that is not ``polygon``. A project
holding both — which is the ordinary case, and the reason a schema declares a
geometry per class — must pick one export and silently lose the other half. There
is **one** exporter here, and a box and a polygon land in the same
``instances_*.json`` as they should: COCO has always carried both, and ``bbox`` is
a required field on every annotation whether or not it also has a
``segmentation``.

**``area`` is the polygon's area, not its bounding box's.** v1 wrote ``bw * bh``
for a segmentation, which overstates a triangle by a factor of two and any
concave shape by more. That number is not decoration: ``pycocotools`` buckets
detections into small/medium/large by it, so every evaluation run against such a
file reports the wrong breakdown and nothing says so. Here a polygon's area is
what its ring covers under the even-odd rule, the shoelace formula unless the ring
crosses itself, and a box's is its width times its height.

Three faults are inherited from v1's shared base class and fixed the same way the
YOLO exporter fixes them — categories from the frozen schema rather than from the
annotations present, a read failure that aborts rather than being swallowed, and
pixel dimensions that are required rather than defaulted to ``(1, 1)``. See
:mod:`visionset.formats.ultralytics` for what each of those costs when it is wrong.

**A mask is written as COCO's compressed RLE**, ``{"size": [height, width],
"counts": "..."}``, with its ``bbox`` and ``area`` read off its pixels and
``iscrowd`` ``0``: VisionSet has no crowd flag, a mask is one object, and
``pycocotools`` decodes an RLE ``segmentation`` whatever ``iscrowd`` says. The
counts are the stored ones, so an export read back is the same mask pixel for
pixel.

**A box or a polygon reaching past the picture's edge is cut to the picture.** A
polygon is written as one ring per piece the cut leaves, ``bbox`` around them all and
``area`` the sum of what they cover; an importer reads several rings back as one mask.
A label with nothing left on the picture is not written. The compatibility report
counts the first and reports the second dropped.

**Keypoints are COCO's keypoint rows**, written beside the other classes in the
same file. A class with a keypoint spec carries its ``keypoints`` names and its
``skeleton`` as 1-based pairs on its category; a keypoints class without a spec
gets the names ``kp1`` to ``kpN``, and is refused if its labels disagree about
``N``, because a category names one list. A row is ``(x, y, v)`` per point, ``v``
the visibility (``2`` for every point of a label that records none), and an
unlabeled point is written ``0, 0, 0`` as COCO writes one. ``num_keypoints``
counts the labeled points; ``bbox`` is their tight extent clamped to the image,
since the domain keeps no box beside the points, and ``area`` is that box's. The
points themselves are never moved, so one past the edge is written where it was drawn.

**This format is not lossy, and that is the point of having it.**
``supported_geometries`` is ``{bbox, polygon, mask, keypoints}``, and everything COCO has no field
for — attributes, confidence, provenance, the annotation's own id — is carried in
a ``"visionset"`` object on each annotation. COCO is JSON and every reader
tolerates keys it does not know; one nested object cannot collide with a future
COCO field the way four top-level ones could. So a release of boxes and polygons
exports **clean**, with no consent required, and the compatibility report is what
refuses a release holding a classification tag — which COCO genuinely has nowhere
to put.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Final, NamedTuple, assert_never
from uuid import UUID

from visionset import __version__
from visionset.formats._extent import CUT, past_edge_notes, reaches_past_edge
from visionset.formats._keypoints import labeled_extent, states
from visionset.formats._layout import (
    FOLDS,
    IMAGES_DIRNAME,
    dimensions_of,
    folds_of,
    write_image,
)
from visionset.formats._targets import self_target
from visionset.formats.coco.reader import CocoImporter
from visionset.kernel.domain import (
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    GeometryType,
    KeypointsGeometry,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    Polyline3DGeometry,
    PolylineGeometry,
    Release,
    SplitAssignment,
    VertexVisibility,
    mask_area,
    mask_enclosing_box,
)
from visionset.kernel.domain.geometry import clipped_to_asset
from visionset.kernel.domain.preprocessing_transform import clip_ring
from visionset.kernel.domain.ring_area import covered_area
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

#: Where the instance files go, relative to ``dest``.
#:
#: ``annotations/instances_<fold>.json``, which is COCO's own layout — the name
#: ``pycocotools`` examples and every tutorial assume, and what makes an export
#: usable without a README.
ANNOTATIONS_DIRNAME: Final = "annotations"

#: How many digits a coordinate keeps.
#:
#: Four, v1's, and enough: the domain stores pixel coordinates, so this is a ten
#: thousandth of a pixel. Rounded at all because a float repr like
#: ``11.399999999999999`` in a document somebody diffs is noise, not precision.
PRECISION: Final = 4

#: The single license entry, and it is honest rather than decorative.
#:
#: COCO's ``licenses`` block exists so an image can name its terms. VisionSet
#: records no licensing information about an asset anywhere — not on ingest, not
#: in the manifest — so inventing one would be a claim nobody made. One entry
#: saying so, referenced by every image, keeps the block well-formed and says
#: exactly what is known.
LICENSE_ID: Final = 1
LICENSE_NAME: Final = "unspecified"

Point = tuple[float, float]

__all__ = ["ANNOTATIONS_DIRNAME", "CocoExporter", "CocoImporter"]


class CocoExporter:
    """Writes a release as COCO instances JSON, one file per split."""

    format_name = "coco"
    writes_composites = True

    #: Nothing the domain can represent is dropped: geometry is native, and
    #: everything COCO has no field for rides in a ``visionset`` object per
    #: annotation. A release of boxes and polygons therefore exports without
    #: consent, which is the contrast with the YOLO dialects and the reason both exist.
    lossy = False

    #: Every attribute rides whole in the ``visionset`` object and is read back, so a
    #: transcription and its legibility survive; a class's text designation does not.
    keeps_text_attributes = True

    #: The geometries COCO instances and keypoints describe. A classification tag has no
    #: location, and COCO has no place for a label that is about the whole image —
    #: that is a different task with a different file — so the compatibility
    #: report is what refuses a release holding one, by class and with a count.
    supported_geometries = frozenset(
        {GeometryType.BBOX, GeometryType.POLYGON, GeometryType.MASK, GeometryType.KEYPOINTS}
    )

    #: Empty, and it is the interesting empty set of the four: COCO writes a
    #: polygon *as a polygon*, with its own area rather than the box's, and a
    #: mask as its own RLE, so it reduces nothing.
    degraded_geometries: frozenset[GeometryType] = frozenset()

    supported_modalities = frozenset({"image"})

    targets = self_target(format_name, supported_geometries)

    def drops_in(self, manifest: Manifest) -> frozenset[UUID]:
        """The boxes and polygons with nothing left once cut to their picture."""
        return frozenset(
            annotation.id
            for asset in manifest.assets
            for annotation in asset.annotations
            if isinstance(annotation.geometry, BboxGeometry | PolygonGeometry)
            and reaches_past_edge(annotation.geometry, asset)
            and _outline(annotation.geometry, asset) is None
        )

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many labels are cut to their picture, and how many keypoints labels are not."""
        cut = past_edge_notes(manifest, {GeometryType.BBOX, GeometryType.POLYGON}, CUT)
        points = past_edge_notes(
            manifest,
            {GeometryType.KEYPOINTS},
            "keep their keypoints as drawn, with the bbox cut to it",
        )
        return (*cut, *points)

    def export(
        self,
        release: Release,
        manifest: Manifest,
        dest: Path,
        *,
        content: ContentReader,
        assignment: SplitAssignment | None,
    ) -> None:
        categories = _categories(manifest, _keypoint_names(manifest))
        category_of = {declared["name"]: declared["id"] for declared in categories}
        folds = folds_of(manifest, assignment)

        documents: dict[str, dict[str, Any]] = {
            fold: {
                "info": _info(release, manifest),
                "licenses": [{"id": LICENSE_ID, "name": LICENSE_NAME, "url": ""}],
                "images": [],
                "annotations": [],
                "categories": categories,
            }
            for fold in FOLDS
            if fold in set(folds.values())
        }

        # Ids are 1-based, **per fold**, and assigned in manifest order — which is
        # canonical, sorted by content hash — so two exports of one release agree
        # on every number in every file. Per fold because `pycocotools` loads one
        # file at a time and each is its own dataset: ids continuing across folds
        # would leave `instances_val.json` starting at some arbitrary number,
        # which reads as a file with rows missing. A uuid would be more obviously
        # stable and is not allowed — COCO ids are integers, and `pycocotools`
        # indexes with them.
        image_ids = dict.fromkeys(documents, 0)
        annotation_ids = dict.fromkeys(documents, 0)
        for asset in manifest.assets:
            fold = folds[asset.asset_id]
            document = documents[fold]
            image_ids[fold] += 1
            image_id = image_ids[fold]
            name = write_image(asset, dest / IMAGES_DIRNAME / fold, content)
            width, height = dimensions_of(asset)
            document["images"].append(
                {
                    "id": image_id,
                    "file_name": name,
                    "width": width,
                    "height": height,
                    "license": LICENSE_ID,
                    # The asset this row came from, so a reader can get back to
                    # the workspace. COCO has no field for it; see the class
                    # docstring for why one nested object rather than four keys.
                    "visionset": {
                        "asset_id": str(asset.asset_id),
                        "content_hash": asset.content_hash,
                    },
                }
            )
            for annotation in asset.annotations:
                row = _annotation(annotation, category_of, asset)
                if row is None:
                    continue
                annotation_ids[fold] += 1
                document["annotations"].append(
                    {"id": annotation_ids[fold], "image_id": image_id, **row}
                )

        target = dest / ANNOTATIONS_DIRNAME
        target.mkdir(parents=True, exist_ok=True)
        for fold, document in documents.items():
            _write_json(target / f"instances_{fold}.json", document)


def _keypoint_names(manifest: Manifest) -> dict[str, tuple[str, ...]]:
    """The keypoint names each keypoints class's category carries.

    A class's spec when it has one, else ``kp1`` to ``kpN`` for the one count
    its labels share. A class whose labels disagree with its spec, or with each
    other when it has none, cannot be one category and is refused before
    anything is written.
    """
    counts: dict[str, set[int]] = {}
    for asset in manifest.assets:
        for annotation in asset.annotations:
            if isinstance(annotation.geometry, KeypointsGeometry):
                counts.setdefault(annotation.label_class, set()).add(
                    len(annotation.geometry.points)
                )
    names: dict[str, tuple[str, ...]] = {}
    for declared in manifest.classes:
        seen = counts.get(declared.name, set())
        if declared.keypoints is not None:
            names[declared.name] = declared.keypoints.names
            expected = {len(declared.keypoints.names)}
        elif seen:
            expected = {min(seen)}
            names[declared.name] = tuple(f"kp{index}" for index in range(1, min(seen) + 1))
        else:
            continue
        if seen - expected:
            shown = ", ".join(str(count) for count in sorted(seen))
            raise ExportSourceUnreadable(
                f"class {declared.name!r} has keypoints labels of {shown} points, and a COCO "
                f"category names one list of {next(iter(expected))} keypoints"
            )
    return names


def _categories(
    manifest: Manifest, keypoint_names: dict[str, tuple[str, ...]]
) -> list[dict[str, Any]]:
    """Every class the release's frozen schema declares, in its authored order.

    **Not the classes the annotations happen to use.** v1 built this list by
    sorting the names it found, so a class nobody had labelled yet vanished — and
    since ``category_id`` is the list position, the first box of a new class
    renumbered every other category. A model trained against one export and
    evaluated against the next is then wrong with nothing to report it.

    Ids are 1-based, which is COCO's convention and not ours: id ``0`` is
    conventionally background, and ``pycocotools`` treats a missing category id as
    an error rather than as a default.

    ``supercategory`` is the class name repeated, because VisionSet has no notion
    of a class hierarchy and the field is required by enough readers to be worth
    filling honestly rather than omitting.

    A keypoints class adds ``keypoints``, its point names, and ``skeleton``, its
    spec's edges as 1-based pairs, which is how COCO numbers them.
    """
    categories: list[dict[str, Any]] = []
    for index, declared in enumerate(manifest.classes, start=1):
        category: dict[str, Any] = {
            "id": index,
            "name": declared.name,
            "supercategory": declared.name,
        }
        if declared.name in keypoint_names:
            category["keypoints"] = list(keypoint_names[declared.name])
            skeleton = declared.keypoints.skeleton if declared.keypoints is not None else ()
            category["skeleton"] = [[first + 1, second + 1] for first, second in skeleton]
        categories.append(category)
    return categories


def _info(release: Release, manifest: Manifest) -> dict[str, Any]:
    """The provenance block: which release this is, and what it was cut against.

    Everything here comes off the release or the manifest, so two exports of one
    release produce byte-identical documents. **Nothing reads the clock** —
    ``date_created`` is the release's own publication moment, not this run's,
    which is what makes that true and is also the more useful answer.
    """
    return {
        "description": f"VisionSet release {release.tag}",
        "version": release.tag,
        "year": release.created_at.year,
        "contributor": f"VisionSet {__version__}",
        "date_created": release.created_at.isoformat(),
        "url": "",
        # The three numbers that identify what this file was cut from. The
        # manifest hash is the important one: it names the exact frozen document,
        # so an export can be traced back to a release that can be re-verified.
        "visionset": {
            "release_id": str(release.id),
            "manifest_hash": release.manifest_hash,
            "manifest_version": manifest.manifest_version,
            "schema_version": manifest.schema_version,
        },
    }


def _annotation(
    annotation: ManifestAnnotation,
    category_of: dict[str, int],
    asset: ManifestAsset,
) -> dict[str, Any] | None:
    """One COCO annotation row, or ``None`` if this label has no place in one."""
    category_id = category_of.get(annotation.label_class)
    # Publication rejects new inconsistent manifests, but archived or externally
    # supplied manifests can still be malformed. An invented category id would
    # silently mislabel a file a trainer reads as ground truth.
    if category_id is None:
        raise ExportSourceUnreadable(
            f"asset {asset.asset_id} carries class {annotation.label_class!r}, "
            f"which the release's schema does not declare"
        )

    geometry = annotation.geometry
    keypoints: dict[str, Any] = {}
    match geometry:
        case BboxGeometry():
            outline = _outline(geometry, asset)
            if outline is None:
                return None
            box, area = outline.bbox, outline.area
            # **An empty `segmentation`, deliberately.** COCO allows one, and the
            # alternative — writing the box's own rectangle — would claim the object
            # fills its bounding box, which a mask consumer would take literally. A
            # box says where something is, not what shape it is.
            segmentation: list[list[float]] | dict[str, Any] = []
        case PolygonGeometry():
            outline = _outline(geometry, asset)
            if outline is None:
                return None
            box, area = outline.bbox, outline.area
            segmentation = [
                [round(value, PRECISION) for point in ring for value in point]
                for ring in outline.rings
            ]
        case MaskGeometry():
            if geometry.size != tuple(reversed(dimensions_of(asset))):
                raise ExportSourceUnreadable(
                    f"asset {asset.asset_id} carries a {geometry.size[0]} by {geometry.size[1]} "
                    f"mask, which is not the size of its picture"
                )
            enclosing = mask_enclosing_box(geometry)
            box = (
                (0.0, 0.0, 0.0, 0.0)
                if enclosing is None
                else (enclosing.x, enclosing.y, enclosing.width, enclosing.height)
            )
            segmentation = {"size": list(geometry.size), "counts": geometry.counts}
            area = float(mask_area(geometry))
        case KeypointsGeometry():
            extent = labeled_extent(geometry, *dimensions_of(asset))
            box = _within(_rounded(extent), *dimensions_of(asset))
            segmentation = []
            area = round(extent[2] * extent[3], PRECISION)
            keypoints = _keypoint_fields(geometry)
        case (
            ObbGeometry()
            | ClassificationGeometry()
            | PolylineGeometry()
            | Polyline3DGeometry()
            | Cuboid3DGeometry()
        ):
            return None
        case _:
            assert_never(geometry)

    return {
        "category_id": category_id,
        "bbox": list(box),
        "area": area,
        "segmentation": segmentation,
        # Zero always: `iscrowd=1` marks a region covering many instances, which
        # the domain cannot represent — a polygon or a mask here is one object,
        # and saying otherwise would have every evaluation ignore it.
        "iscrowd": 0,
        **keypoints,
        "visionset": {
            "annotation_id": str(annotation.id),
            "schema_version": annotation.schema_version,
            "provenance": annotation.provenance,
            "model_ref": annotation.model_ref,
            "confidence": annotation.confidence,
            "attributes": annotation.attributes,
        },
    }


class _Outline(NamedTuple):
    """What a row says of a box or a polygon; a box has no rings."""

    bbox: tuple[float, ...]
    rings: list[list[Point]]
    area: float


def _outline(geometry: BboxGeometry | PolygonGeometry, asset: ManifestAsset) -> _Outline | None:
    """The label cut to its picture, or ``None`` when none of it is on it."""
    past = reaches_past_edge(geometry, asset)
    width, height = dimensions_of(asset)
    rings: list[list[Point]] = []
    if isinstance(geometry, BboxGeometry):
        box = clipped_to_asset(geometry, width=width, height=height) if past else geometry
        if box is None:
            return None
        extent = (box.x, box.y, box.width, box.height)
        area = box.width * box.height
    else:
        rings = _pieces(geometry.points, width, height) if past else [geometry.points]
        if not rings:
            return None
        xs = [x for ring in rings for x, _ in ring]
        ys = [y for ring in rings for _, y in ring]
        extent = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        area = sum(covered_area(ring) for ring in rings)
    bbox = _within(_rounded(extent), width, height)
    if past and (bbox[2] <= 0.0 or bbox[3] <= 0.0):
        return None
    return _Outline(bbox, rings, round(area, PRECISION))


def _pieces(points: list[Point], width: int, height: int) -> list[list[Point]]:
    """The rings a polygon leaves on the picture, rounded, without any that covers nothing."""
    cut = [
        [(round(x, PRECISION), round(y, PRECISION)) for x, y in ring]
        for ring in clip_ring(points, float(width), float(height))
    ]
    pieces = [ring for ring in cut if round(covered_area(ring), PRECISION) > 0.0]
    if len(pieces) < 2:
        return pieces
    # Pieces of a ring that crosses itself can overlap, and a reader unions rings where
    # the ring itself is even-odd. One ring through them all, each link walked both
    # ways, keeps the even-odd area.
    heads = [ring[0] for ring in pieces]
    joined = [point for ring in pieces for point in (*ring, ring[0])] + heads[-2:0:-1]
    overlap = sum(covered_area(ring) for ring in pieces) - covered_area(joined)
    return [joined] if round(overlap, PRECISION) > 0.0 else pieces


def _within(box: tuple[float, ...], width: int, height: int) -> tuple[float, ...]:
    """A rounded ``x, y, width, height`` that rounding has not pushed past the picture."""
    x, y, across, down = box
    if x + across > width:
        across = round(width - x, PRECISION)
    if y + down > height:
        down = round(height - y, PRECISION)
    return (x, y, across, down)


def _keypoint_fields(geometry: KeypointsGeometry) -> dict[str, Any]:
    """``keypoints`` as ``(x, y, v)`` triplets and ``num_keypoints``, the labeled count."""
    flat: list[float | int] = []
    labeled = 0
    for (x, y), state in zip(geometry.points, states(geometry), strict=True):
        if state is VertexVisibility.UNLABELED:
            flat.extend((0, 0, 0))
            continue
        labeled += 1
        flat.extend((round(x, PRECISION), round(y, PRECISION), int(state)))
    return {"keypoints": flat, "num_keypoints": labeled}


def _rounded(values: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(round(value, PRECISION) for value in values)


def _write_json(target: Path, document: dict[str, Any]) -> None:
    """One instances file.

    ``sort_keys`` is deliberately **off**: this document has a conventional key
    order that every example follows, and a reader opening
    ``instances_train.json`` should see ``info`` first, not ``annotations``. The
    determinism that matters comes from the ids and the ordering being derived
    from the manifest, which is canonical already.

    ``ensure_ascii`` is off so a class name in any script is readable rather than
    escaped; the file is written UTF-8, which JSON's own default encoding is.
    """
    target.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
