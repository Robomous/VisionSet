# usage: from visionset.formats.ultralytics import UltralyticsExporter, UltralyticsImporter
"""The Ultralytics dialect: ``data.yaml`` with indexed ``names`` and no ``path``, or a class tree.

The primary export of the thirty-minute flow, and the format every YOLO
trainer from YOLOv3 to YOLO26 reads. Four decisions carried over from the
first exporter in this repository, each the negation of a defect a previous
generation of this tool shipped:

**Classes come from the frozen schema, never from the annotations present.**
Building the class index by walking the annotations has two failure modes and
no warning for either: a class nobody labelled yet vanishes from ``data.yaml``,
and the *indices shift* the moment somebody draws the first box of a new
class, so two exports of two releases of one project disagree about what class
``0`` means. Here the order is ``Manifest.classes``, the project's authored
schema order frozen at publication, and every class gets an index whether or
not anything uses it.

**A read failure aborts.** Every read goes through the ``ContentReader``
``ReleaseService`` composes, which raises :class:`ExportSourceUnreadable`
naming the asset, so a lost blob cannot produce a training set silently short
of an image while its labels claim otherwise.

**Pixel dimensions are required, not defaulted.** An asset with no recorded
size is refused by name, because a fallback of ``(1, 1)`` does not fail — it
divides by one and writes pixels where a fraction was promised.

**Files are named by content hash.** Stable across machines and runs, and it
cannot collide.

**The task is derived, never chosen.** One export is written for exactly one
of the trainer's tasks: ``pose`` when the manifest carries any keypoints label,
``segment`` when it carries any polygon,
``classify`` when it carries classification tags and no box or polygon, and
``detect`` otherwise. A segment export writes every polygon as its vertices
and every box as its four corners, so nothing located is reduced; a classify
export is the class tree the trainer reads, one copy of an image per tag it
carries. What one export cannot carry — a tag beside a box, an attribute, a
confidence — is what ``lossy = True`` says, and ``loses`` names it, so consent
is asked when the release holds any of it.

**A pose export is keypoints only.** Every row is ``class cx cy w h`` and one
``x y v`` per point, the box the labeled points' tight extent, ``kpt_shape``
``[N, 3]`` and no ``flip_idx``. A box or polygon beside the keypoints, or two
keypoint counts, has no pose layout, so the export is refused naming the
classes rather than written partly; a target without pose drops the keypoints
instead and writes the rest.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Final
from uuid import UUID

from visionset.formats._extent import CUT, past_edge_notes
from visionset.formats._layout import folds_of, refusal_of, write_image
from visionset.formats._targets import ultralytics_target
from visionset.formats._yolo_writer import (
    DATA_FILENAME,
    LABELS_DIRNAME,
    class_index,
    class_names,
    derive_task,
    detect_rows,
    pose_keypoint_count,
    pose_rows,
    segment_rings,
    segment_rows,
    write_data_yaml,
    write_label_layout,
)
from visionset.formats.ultralytics.reader import UltralyticsImporter
from visionset.kernel.domain import (
    ClassificationGeometry,
    ExportFacet,
    ExportTarget,
    GeometryType,
    Manifest,
    Release,
    SplitAssignment,
    Task,
)
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import ContentReader

__all__ = [
    "DATA_FILENAME",
    "LABELS_DIRNAME",
    "TARGETS",
    "UltralyticsExporter",
    "UltralyticsImporter",
]

#: The tasks this dialect can lay out. A target narrower than this still gets
#: the layout its task set allows; a target wider than this is a promise the
#: format cannot keep, which ``validate_targets`` refuses.
TASKS: Final = frozenset({Task.DETECT, Task.SEGMENT, Task.CLASSIFY, Task.POSE})

_LOCATED: Final = frozenset({GeometryType.BBOX, GeometryType.POLYGON})
_EVERYTHING: Final = _LOCATED | {GeometryType.CLASSIFICATION_TAG}
_WITH_POSE: Final = _EVERYTHING | {GeometryType.KEYPOINTS}


#: The models this dialect writes for, with the tasks an export for each serves.
#:
#: ``tasks`` is the trainer's vocabulary cut to what this dialect writes: a
#: trainer's obb task is served by the ``yolo-obb`` dialect's targets, and its
#: semantic and depth tasks by no target, so none is listed here. Keypoints ride
#: exactly on the targets whose trainer has a pose task.
TARGETS: Final[frozenset[ExportTarget]] = frozenset(
    {
        ultralytics_target("yolo26", "YOLO26", TASKS, _WITH_POSE),
        ultralytics_target("yolo12", "YOLO12", TASKS, _WITH_POSE),
        ultralytics_target("yolo11", "YOLO11", TASKS, _WITH_POSE),
        ultralytics_target(
            "yolov10", "YOLOv10", frozenset({Task.DETECT}), frozenset({GeometryType.BBOX})
        ),
        ultralytics_target("yolov9", "YOLOv9", frozenset({Task.DETECT, Task.SEGMENT}), _LOCATED),
        ultralytics_target("yolov8", "YOLOv8", TASKS, _WITH_POSE),
        ultralytics_target(
            "yolov6", "YOLOv6", frozenset({Task.DETECT}), frozenset({GeometryType.BBOX})
        ),
        ultralytics_target(
            "yolov5", "YOLOv5", frozenset({Task.DETECT, Task.SEGMENT, Task.CLASSIFY}), _EVERYTHING
        ),
        ultralytics_target(
            "yolov3", "YOLOv3", frozenset({Task.DETECT}), frozenset({GeometryType.BBOX})
        ),
    }
)


class UltralyticsExporter:
    """Writes a release as an Ultralytics dataset, for the task the manifest implies."""

    format_name = "ultralytics"
    writes_composites = True

    #: A label row is a class index and coordinates, and a class tree is a
    #: directory name: attributes, confidence and per-annotation provenance are
    #: dropped from every export, and so are tracks, sequences, groups,
    #: calibration and keypoint names; a tag beside a located label has no
    #: layout to land in, which the report counts.
    lossy = True

    loses = frozenset(ExportFacet)

    #: Boxes and polygons arrive intact — a box in a segment export is its own
    #: four corners, which loses nothing — a tag arrives intact in the class
    #: tree a tags-only release is written as (see ``solitary_geometries``), and
    #: keypoints arrive intact in a pose export.
    supported_geometries = _WITH_POSE

    #: Nothing is written in a reduced form: a polygon in this dialect is
    #: always written as its vertices, because its presence is what selects
    #: the segment layout.
    degraded_geometries: frozenset[GeometryType] = frozenset()

    #: A tag is written only as the class tree of a tags-only export; beside a
    #: box or polygon it has no layout and is dropped, and the report says so.
    solitary_geometries = frozenset({GeometryType.CLASSIFICATION_TAG})

    #: A YOLO dataset is a directory of pictures.
    supported_modalities = frozenset({"image"})

    targets = TARGETS

    def drops_in(self, manifest: Manifest) -> frozenset[UUID]:
        """The labels with no width or height, or covering no area of their picture."""
        return frozenset(
            annotation.id
            for asset in manifest.assets
            for annotation in asset.annotations
            if annotation.geometry.type in _LOCATED and not segment_rings(annotation, asset)
        )

    def notes_in(self, manifest: Manifest) -> tuple[str, ...]:
        """How many polygons a segment export cuts, and how many it joins from several pieces."""
        if derive_task(manifest, TASKS) is not Task.SEGMENT:
            return ()
        cut = past_edge_notes(manifest, {GeometryType.POLYGON}, CUT)
        several = sum(
            len(segment_rings(annotation, asset)) > 1
            for asset in manifest.assets
            for annotation in asset.annotations
        )
        if not several:
            return cut
        return (
            *cut,
            f"{several} polygon(s) cut into several pieces are written as one outline joining them",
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
        task, keypoints = _task_of(manifest)
        if task is Task.CLASSIFY:
            _write_class_tree(manifest, dest, content, assignment)
            return
        rows = (
            pose_rows
            if task is Task.POSE
            else segment_rows
            if task is Task.SEGMENT
            else detect_rows
        )
        folds = write_label_layout(manifest, dest, content, assignment, rows)
        if folds:
            write_data_yaml(dest / DATA_FILENAME, class_names(manifest), folds, keypoints=keypoints)

    def refusal_in(self, manifest: Manifest) -> str | None:
        """Why the derived task's layout cannot hold the labels, as :meth:`export` raises it."""
        return refusal_of(_task_of, manifest)


def _task_of(manifest: Manifest) -> tuple[Task, int | None]:
    """The derived task and a pose export's keypoint count, or refuse what its layout cannot hold.

    Raises:
        ExportSourceUnreadable: from :func:`pose_keypoint_count` or :func:`_tree_classes`.
    """
    task = derive_task(manifest, TASKS)
    if task is Task.CLASSIFY:
        _tree_classes(manifest)
    return task, pose_keypoint_count(manifest) if task is Task.POSE else None


def _tree_classes(manifest: Manifest) -> list[str]:
    """Every tag-capable class, or refuse one that cannot name a directory."""
    vocabulary = [
        one.name for one in manifest.classes if GeometryType.CLASSIFICATION_TAG in one.geometries
    ]
    for name in vocabulary:
        if not _is_a_directory_name(name):
            raise ExportSourceUnreadable(
                f"class {name!r} cannot name a directory, so it cannot be written as a "
                f"class of an image-classification tree"
            )
    return vocabulary


def _write_class_tree(
    manifest: Manifest, dest: Path, content: ContentReader, assignment: SplitAssignment | None
) -> None:
    """The classify layout: ``<fold>/<class>/<image>``, one copy of an image per tag.

    The trainer reads the class list off the ``train`` directory's
    subdirectories, so every tag-capable class gets one under every fold
    present, whether or not anything was tagged with it — the same slot-keeping
    rule the label index follows. A class that cannot carry a tag never appears,
    because a directory for it would let a trainer allocate an output nothing
    can fill. An asset carrying no tag has no directory to land in and is not
    written.
    """
    vocabulary = _tree_classes(manifest)
    index_of = {name: index for index, name in enumerate(class_names(manifest))}
    folds = folds_of(manifest, assignment)
    for fold in set(folds.values()):
        for name in vocabulary:
            (dest / fold / name).mkdir(parents=True, exist_ok=True)
    for asset in manifest.assets:
        fold = folds[asset.asset_id]
        for annotation in asset.annotations:
            class_index(asset, annotation, index_of)
            if isinstance(annotation.geometry, ClassificationGeometry):
                write_image(asset, dest / fold / annotation.label_class, content)


def _is_a_directory_name(name: str) -> bool:
    """Whether a class name can be one path segment."""
    return (
        name not in {".", ".."}
        and "/" not in name
        and "\\" not in name
        and not any(unicodedata.category(char) == "Cc" for char in name)
    )
