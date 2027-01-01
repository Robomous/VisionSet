# usage: from visionset.formats._yolo_writer import derive_task, write_label_layout
"""What the YOLO dialects write the same way.

A YOLO dataset is images laid out per fold, one label file per image, and a
descriptor naming the folds and the classes. The two dialects shipped here
differ only in the descriptor's grammar, so the layout, the label arithmetic
and the task derivation live once, here, and each dialect writes its own
``data.yaml`` on top.

Private to :mod:`visionset.formats`, like ``_layout``: importable, but not part
of the ``Exporter`` contract.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Final, assert_never

from visionset.formats._extent import (
    Point,
    box_on_picture,
    joined,
    pieces_on_picture,
    reaches_past_edge,
)
from visionset.formats._keypoints import labeled_extent, states
from visionset.formats._layout import IMAGES_DIRNAME, dimensions_of, folds_of, write_image
from visionset.kernel.domain import (
    BboxGeometry,
    ClassificationGeometry,
    Cuboid3DGeometry,
    Geometry,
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
    SplitAssignment,
    Task,
    VertexVisibility,
)
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

#: Where the label file for an image goes, relative to ``dest``.
#:
#: Ultralytics finds labels by replacing the last ``/images/`` segment of an image
#: path with ``/labels/`` — it is a string substitution on the path, not a
#: configured location — so these two names are load-bearing rather than
#: conventional. Renaming either produces an export that loads with zero labels
#: and no error.
LABELS_DIRNAME: Final = "labels"

DATA_FILENAME: Final = "data.yaml"

HEADER_COMMENT: Final = "# Written by VisionSet. Class order is the release's frozen schema."

#: How many digits a normalized coordinate is written with.
#:
#: Six, which is the format's de-facto convention. It resolves a single pixel
#: on an image up to a million pixels wide, so the rounding is below what the
#: annotation itself can express.
PRECISION: Final = 6

Rows = Callable[[ManifestAsset, Mapping[str, int]], Iterable[str]]
"""How one asset's annotations become label lines: the half a task decides."""


def derive_task(manifest: Manifest, accepted: frozenset[Task]) -> Task:
    """The one task an export of this manifest is written for.

    Derived, never chosen: ``pose`` when the accepting side takes it and any
    keypoints label is present, ``segment`` when it takes that and any polygon
    is present, ``classify`` when it takes that and the manifest holds
    classification tags and no box or polygon, otherwise ``detect``.
    """
    has_polygon = has_box = has_tag = has_keypoints = False
    for asset in manifest.assets:
        for annotation in asset.annotations:
            geometry: Geometry = annotation.geometry
            match geometry:
                case PolygonGeometry():
                    has_polygon = True
                case BboxGeometry():
                    has_box = True
                case ClassificationGeometry():
                    has_tag = True
                case KeypointsGeometry():
                    has_keypoints = True
                case (
                    ObbGeometry()
                    | PolylineGeometry()
                    | Polyline3DGeometry()
                    | Cuboid3DGeometry()
                    | MaskGeometry()
                ):
                    pass
                case _:
                    assert_never(geometry)
    if Task.POSE in accepted and has_keypoints:
        return Task.POSE
    if Task.SEGMENT in accepted and has_polygon:
        return Task.SEGMENT
    if Task.CLASSIFY in accepted and has_tag and not (has_box or has_polygon):
        return Task.CLASSIFY
    return Task.DETECT


def class_names(manifest: Manifest) -> list[str]:
    """Every declared class, in the release's frozen schema order.

    Indices are the positions here, so they are contiguous from zero by
    construction: a class carries no number of its own, and one nobody
    labelled keeps its slot rather than shifting every later index.
    """
    return [declared.name for declared in manifest.classes]


def write_label_layout(
    manifest: Manifest,
    dest: Path,
    content: ContentReader,
    assignment: SplitAssignment | None,
    rows: Rows,
) -> set[str]:
    """Images under ``images/<fold>``, labels under ``labels/<fold>``; answer the folds present."""
    index_of = {name: index for index, name in enumerate(class_names(manifest))}
    folds = folds_of(manifest, assignment)
    for asset in manifest.assets:
        fold = folds[asset.asset_id]
        write_image(asset, dest / IMAGES_DIRNAME / fold, content)
        _write_labels(
            asset,
            (dest / LABELS_DIRNAME / fold / asset.content_hash).with_suffix(".txt"),
            rows(asset, index_of),
        )
    return set(folds.values())


def _write_labels(asset: ManifestAsset, target: Path, lines: Iterable[str]) -> None:
    """One line per exportable annotation, or an empty file.

    **An asset with nothing to say still gets a file**, and it is empty rather
    than absent: ultralytics reads a missing label file as an unlabelled image
    and an empty one as an image with no objects, and those are different
    training signals. A frame somebody looked at and found nothing in is the
    second.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(f"{row}\n" for row in lines), encoding="utf-8")


def detect_rows(
    asset: ManifestAsset, index_of: Mapping[str, int], *, obb_as_box: bool = False
) -> Iterable[str]:
    """``class cx cy w h`` per box; a polygon contributes its axis-aligned bounds.

    A rotated box contributes the axis-aligned box around it only with
    ``obb_as_box``, which a dialect passes exactly when it declares ``obb`` in
    ``degraded_geometries``; otherwise it is dropped, as declared. A shape with no
    width or height, or covering no area of its picture, has no box and no row.
    """
    width, height = dimensions_of(asset)
    for annotation in asset.annotations:
        index = class_index(asset, annotation, index_of)
        box = _as_box(annotation, asset, obb_as_box=obb_as_box)
        if box is None:
            continue
        yield f"{index} {' '.join(_normalized_box(box, width, height))}"


def segment_rows(asset: ManifestAsset, index_of: Mapping[str, int]) -> Iterable[str]:
    """``class x1 y1 … xn yn`` per polygon; a box is written as its four corners.

    A row holds one ring, so the pieces of a polygon the edge cuts into several are
    joined into one. A label :func:`segment_rings` answers nothing for has no row.
    """
    width, height = dimensions_of(asset)
    for annotation in asset.annotations:
        index = class_index(asset, annotation, index_of)
        rings = segment_rings(annotation, asset)
        if not rings:
            continue
        yield f"{index} {' '.join(_normalized_points(joined(rings), width, height))}"


def segment_rings(annotation: ManifestAnnotation, asset: ManifestAsset) -> list[list[Point]]:
    """The rings of a label's segment row: a polygon cut to its picture, a box's corners.

    Empty for a label with no width or height, one covering no area of its picture, and
    a geometry a segment row cannot hold.
    """
    ring = _as_ring(annotation)
    if ring is None or box_on_picture(annotation.geometry, asset) is None:
        return []
    if annotation.geometry.type is GeometryType.POLYGON and reaches_past_edge(
        annotation.geometry, asset
    ):
        return pieces_on_picture(ring, *dimensions_of(asset))
    return [ring]


def pose_keypoint_count(manifest: Manifest) -> int:
    """The one keypoint count a pose export writes, or refuse a manifest that has none.

    A pose label file has one row shape and ``kpt_shape`` one count, so every
    row-writing label must be a keypoints label and all of them must agree on
    their point count. A box or a polygon beside them has no pose row, and two
    counts have no single ``kpt_shape``; either is refused, naming the classes,
    rather than guessed. A tag, which no label file holds, is not a row.

    Raises:
        ExportSourceUnreadable: a box or polygon beside the keypoints, or two
            keypoint counts.
    """
    counts: dict[int, set[str]] = {}
    others: dict[str, set[str]] = {}
    for asset in manifest.assets:
        for annotation in asset.annotations:
            geometry: Geometry = annotation.geometry
            if isinstance(geometry, KeypointsGeometry):
                counts.setdefault(len(geometry.points), set()).add(annotation.label_class)
            elif isinstance(geometry, BboxGeometry | PolygonGeometry):
                others.setdefault(annotation.label_class, set()).add(geometry.type.value)
    if others:
        shown = ", ".join(
            f"{name!r} ({', '.join(sorted(kinds))})" for name, kinds in sorted(others.items())
        )
        raise ExportSourceUnreadable(
            f"a pose export writes keypoints labels only, and the release also holds "
            f"labels of {shown}; export to a target without pose, or to a format that "
            f"writes both"
        )
    if len(counts) != 1:
        shown = "; ".join(
            f"{count} for {', '.join(repr(name) for name in sorted(names))}"
            for count, names in sorted(counts.items())
        )
        raise ExportSourceUnreadable(
            f"a pose export writes one keypoint count, and the release's keypoints labels "
            f"have several: {shown}"
        )
    return next(iter(counts))


def pose_rows(asset: ManifestAsset, index_of: Mapping[str, int]) -> Iterable[str]:
    """``class cx cy w h x1 y1 v1 … xn yn vn`` per keypoints label.

    The box is the labeled points' tight extent; an unlabeled point is written
    ``0 0 0``, and a label recording no visibility has every point ``2``.
    """
    width, height = dimensions_of(asset)
    for annotation in asset.annotations:
        index = class_index(asset, annotation, index_of)
        geometry: Geometry = annotation.geometry
        if not isinstance(geometry, KeypointsGeometry):
            continue
        box = _normalized_extent(*labeled_extent(geometry, width, height), width, height)
        values: list[str] = []
        for point, state in zip(geometry.points, states(geometry), strict=True):
            if state is VertexVisibility.UNLABELED:
                values.extend((f"{0.0:.{PRECISION}f}", f"{0.0:.{PRECISION}f}", "0"))
                continue
            values.extend(_normalized_points([point], width, height))
            values.append(str(int(state)))
        yield f"{index} {' '.join(box)} {' '.join(values)}"


def class_index(
    asset: ManifestAsset, annotation: ManifestAnnotation, index_of: Mapping[str, int]
) -> int:
    """The index a label row starts with, or refuse a class the schema never declared.

    Publication rejects new inconsistent manifests, but archived or externally
    supplied manifests can still be malformed, and an invented index would
    silently mislabel a file a trainer reads as ground truth.
    """
    index = index_of.get(annotation.label_class)
    if index is None:
        raise ExportSourceUnreadable(
            f"asset {asset.asset_id} carries class {annotation.label_class!r}, "
            f"which the release's schema does not declare"
        )
    return index


def degraded_detect_rows(asset: ManifestAsset, index_of: Mapping[str, int]) -> Iterable[str]:
    """:func:`detect_rows` for a dialect declaring ``obb`` degraded."""
    return detect_rows(asset, index_of, obb_as_box=True)


def _as_box(
    annotation: ManifestAnnotation, asset: ManifestAsset, *, obb_as_box: bool = False
) -> BboxGeometry | None:
    """The box this annotation contributes, or ``None`` if it contributes none.

    A polygon becomes its axis-aligned bounding box, reachable only under
    consent because the dialects writing it declare it degraded. A
    classification tag has no location at all, so a detection dataset has
    nowhere to put it and it is dropped rather than given an invented box
    covering the whole image.
    """
    geometry: Geometry = annotation.geometry
    match geometry:
        case BboxGeometry() | PolygonGeometry():
            return box_on_picture(geometry, asset)
        case ObbGeometry():
            return box_on_picture(geometry, asset) if obb_as_box else None
        case (
            ClassificationGeometry()
            | PolylineGeometry()
            | KeypointsGeometry()
            | Polyline3DGeometry()
            | Cuboid3DGeometry()
            | MaskGeometry()
        ):
            return None
        case _:
            assert_never(geometry)


def _as_ring(annotation: ManifestAnnotation) -> list[tuple[float, float]] | None:
    geometry: Geometry = annotation.geometry
    match geometry:
        case PolygonGeometry():
            return list(geometry.points)
        case BboxGeometry():
            left, top = geometry.x, geometry.y
            right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
            return [(left, top), (right, top), (right, bottom), (left, bottom)]
        case (
            ObbGeometry()
            | ClassificationGeometry()
            | PolylineGeometry()
            | KeypointsGeometry()
            | Polyline3DGeometry()
            | Cuboid3DGeometry()
            | MaskGeometry()
        ):
            return None
        case _:
            assert_never(geometry)


def _normalized_box(box: BboxGeometry, width: int, height: int) -> list[str]:
    """``cx cy w h`` as fractions of the image, clamped into it.

    Clamped because the domain does not require a box to be inside its image —
    an annotator dragging past the edge produces a legitimate stored label — while
    YOLO requires every number in ``[0, 1]`` and ultralytics refuses a dataset
    that breaks it. The centre is clamped after the extent, so a box that hangs
    off an edge keeps as much of itself as fits rather than being moved.
    """
    return _normalized_extent(box.x, box.y, box.width, box.height, width, height)


def _normalized_extent(
    x: float, y: float, box_width: float, box_height: float, width: int, height: int
) -> list[str]:
    left = max(0.0, min(x, float(width)))
    top = max(0.0, min(y, float(height)))
    right = max(left, min(x + box_width, float(width)))
    bottom = max(top, min(y + box_height, float(height)))
    values = (
        ((left + right) / 2) / width,
        ((top + bottom) / 2) / height,
        (right - left) / width,
        (bottom - top) / height,
    )
    return [f"{value:.{PRECISION}f}" for value in values]


def _normalized_points(points: list[tuple[float, float]], width: int, height: int) -> list[str]:
    """Each vertex as fractions of the image, clamped into it, under the same rule as a box."""
    return [
        f"{value:.{PRECISION}f}"
        for x, y in points
        for value in (
            max(0.0, min(x, float(width))) / width,
            max(0.0, min(y, float(height))) / height,
        )
    ]


def yaml_scalar(name: str) -> str:
    """A class name as a JSON string literal, which YAML accepts.

    No YAML library: a runtime dependency for one descriptor would be a
    dependency for one function. YAML 1.2 is a superset of JSON and pyyaml's
    1.1 loader accepts double-quoted scalars with the same escapes, so a name
    holding a colon, a quote or a leading ``*`` cannot break the file.
    """
    return json.dumps(name)


def fold_path(folds: set[str], wanted: str, fallback: str, *, prefix: str = "") -> str:
    """Where a required key points when its own fold holds nothing.

    A fold with no assets has no directory, and ultralytics checks that ``val``
    exists before it will load anything — so an empty ``val`` points at the
    training images rather than at a path nobody created.
    """
    return f"{prefix}{IMAGES_DIRNAME}/{wanted}" if wanted in folds else fallback


def write_data_yaml(
    target: Path, names: list[str], folds: set[str], *, keypoints: int | None = None
) -> None:
    """The descriptor: one key per fold present, ``names`` as a mapping, and no ``path``.

    **``path`` is omitted on purpose.** An explicit ``path: .`` is taken by
    ultralytics relative to the loading process's working directory; without
    the key it falls back to the directory holding the yaml, so the export
    loads wherever it is moved, renamed or extracted and no absolute path is
    baked into it.

    ``names`` is a mapping from index rather than a list, because the index is
    the thing that matters and a list makes it positional and invisible. No
    ``nc``: the trainer counts the mapping, and a second number is one that can
    disagree with it.

    ``train`` and ``val`` are both required by the trainer, which raises naming
    the missing key rather than defaulting — so a release published with no
    recipe, one undivided set, still declares a ``val`` and points it at the
    training images. That says "there is no held-out set", where omitting the
    key says "this file is malformed". ``test`` is written only when it has
    something in it.

    ``keypoints`` is a pose export's point count, written as ``kpt_shape: [N, 3]``.
    No ``flip_idx``: the domain records no left-right pairing of points.
    """
    present = sorted(folds)
    train = fold_path(folds, "train", present[0])
    lines = [
        HEADER_COMMENT,
        f"train: {train}",
        f"val: {fold_path(folds, 'val', train)}",
    ]
    if "test" in folds:
        lines.append(f"test: {IMAGES_DIRNAME}/test")
    if keypoints is not None:
        lines.append(f"kpt_shape: [{keypoints}, 3]")
    lines.append("names:")
    lines.extend(f"  {index}: {yaml_scalar(name)}" for index, name in enumerate(names))
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
