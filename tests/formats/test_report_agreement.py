"""The export report against the bytes on disk, for every installed exporter.

A file of its own rather than three more tests in ``test_yolo.py``, because the
defect it guards is not an exporter doing the wrong thing — YOLO's own
``test_a_polygon_is_written_as_its_bounding_box`` passes either way, since writing
the box is what that exporter is *for*. The defect is that nothing compares the
report to the output, so the two can describe the same release differently and
every test agrees with the half it is looking at.

**Every count here is read back out of the written artifacts.** Nothing asserts
"the report says 1 and 1 is what we expect"; it asserts "the report says 1, and
counting the rows in the label files finds exactly the annotations it did not
claim". That is the only shape of test that catches this class of defect.

The dispatch table is the fifth criterion: a fourth exporter registering into the
``visionset.formats`` group either lands a counter here or is declared as one
that writes nothing, and ``test_every_installed_exporter_is_accounted_for``
fails until somebody chooses. A format cannot be added and quietly skipped.
"""

from __future__ import annotations

import ast
import csv
import json
import xml.etree.ElementTree as ElementTree
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NamedTuple
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.fixtures.exporting import export_or_refused
from tests.formats.test_cvat import TRACKS, World, _video_source
from tests.formats.test_kitti_export import Released
from tests.formats.test_tfrecord import _parse_example, _parse_records
from tests.formats.test_ultralytics import CLASSES, Fixture, _box

from visionset import formats
from visionset.formats.classification import LABELS_FILENAME as CLASSIFICATION_LABELS
from visionset.formats.coco import ANNOTATIONS_DIRNAME as COCO_ANNOTATIONS_DIRNAME
from visionset.formats.coco_panoptic import read_segment_map
from visionset.formats.createml import ANNOTATIONS_FILENAME as CREATEML_ANNOTATIONS
from visionset.formats.cvat import CvatVideoImporter
from visionset.formats.lanes import LABELS_DIRNAME as LANE_LABELS_DIRNAME
from visionset.formats.open_images import DESCRIPTIONS_FILENAME as OPEN_IMAGES_DESCRIPTIONS
from visionset.formats.registry import exporters
from visionset.formats.segmentation_png import DESCRIPTOR_FILENAME as SEGMENTATION_DESCRIPTOR
from visionset.formats.ultralytics import DATA_FILENAME, LABELS_DIRNAME
from visionset.formats.ultralytics import TARGETS as ULTRALYTICS_TARGETS
from visionset.formats.voc import ANNOTATIONS_DIRNAME as VOC_ANNOTATIONS_DIRNAME
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    ClassExportStatus,
    ClassificationGeometry,
    ExportCompatibility,
    ExportTarget,
    Geometry,
    GeometryType,
    KeypointsGeometry,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    TextSpec,
)
from visionset.kernel.domain.schema import Attribute
from visionset.kernel.errors import ExportSourceUnreadable, LossyExportNotConsented
from visionset.kernel.ports import Exporter, resolve_target
from visionset.kernel.services import (
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
    annotation_service,
)
from visionset.kernel.services.release_service import _handed
from visionset.preprocessing import registry as preprocessing_registry

#: Formats that write no annotations at all, and are therefore outside the
#: report-versus-output comparison.
#:
#: Named rather than skipped by a heuristic. ``DummyExporter`` exists to prove
#: entry-point discovery works and writes nothing; it also declares every
#: geometry supported, so its report promises everything and its output holds
#: nothing. That is a contradiction the comparison below would catch, and it is
#: not a defect — it is what "no-op" means. An exporter joins this set only by
#: somebody deciding it should.
NON_WRITING = frozenset({"dummy"})

#: Formats that write pictures and depth maps but no label. A release without a
#: depth map gives them nothing to write, so they are refused as writing no
#: label; ``tests/formats/test_depth_formats.py`` compares them to their output.
DEPTH_ONLY = frozenset({"depth-tiff", "kitti-depth", "yolo-depth"})


def _polygon(points: list[tuple[float, float]] | None = None) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="lane",
        schema_version=1,
        geometry=PolygonGeometry(points=points or [(8.0, 12.0), (24.0, 12.0), (8.0, 36.0)]),
        provenance="human",
    )


def _tag() -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="weather",
        schema_version=1,
        geometry=ClassificationGeometry(),
        provenance="human",
    )


#: The release every test here exports: three boxes, two polygons, one tag,
#: spread over three assets so ``assets`` counts differ from ``annotations``.
#:
#: The shape the report and the output are most likely to disagree over: three
#: annotations reported excluded against four rows on disk where two were
#: expected.
DRAWING: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22), _polygon()],
    1: [_box(x=2, y=2, width=10, height=10), _polygon([(30.0, 4.0), (44.0, 4.0), (44.0, 20.0)])],
    2: [_box(x=1, y=1, width=8, height=8), _tag()],
}


def _yolo_counts(root: Path) -> Counter[str]:
    """Every label row, by class name, resolved through ``data.yaml``'s own index.

    Through the index rather than by position, because reading the file the way
    a trainer reads it is the point: a row's meaning is ``names[index]``, and a
    test that assumed the schema order would agree with a wrong export. Both
    spellings of ``names`` are read — the ``ultralytics`` mapping and the
    ``yolov5-yaml`` list — so one counter serves both dialects.
    """
    names: dict[int, str] = {}
    for line in (root / DATA_FILENAME).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("names: ["):
            names = dict(enumerate(json.loads(stripped.removeprefix("names:").strip())))
        elif stripped[:1].isdigit() and ":" in stripped:
            index, name = stripped.split(":", 1)
            names[int(index)] = json.loads(name.strip())
    found: Counter[str] = Counter()
    for path in sorted((root / LABELS_DIRNAME).rglob("*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found[names[int(line.split()[0])]] += 1
    return found


def _darknet_counts(root: Path) -> Counter[str]:
    """Every label row, by the line of ``obj.names`` its index points at."""
    names = (root / "obj.names").read_text(encoding="utf-8").splitlines()
    found: Counter[str] = Counter()
    for path in sorted((root / LABELS_DIRNAME).rglob("*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found[names[int(line.split()[0])]] += 1
    return found


def _voc_counts(root: Path) -> Counter[str]:
    """Every ``<object>``, by the ``<name>`` a devkit consumer reads it under."""
    found: Counter[str] = Counter()
    for path in sorted((root / VOC_ANNOTATIONS_DIRNAME).rglob("*.xml")):
        for element in ElementTree.parse(path).getroot().findall("object"):
            name = element.findtext("name")
            assert name is not None
            found[name] += 1
    return found


def _coco_counts(root: Path) -> Counter[str]:
    """Every instance, by the category name its ``category_id`` points at."""
    found: Counter[str] = Counter()
    for path in sorted((root / COCO_ANNOTATIONS_DIRNAME).rglob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        names = {one["id"]: one["name"] for one in document["categories"]}
        for annotation in document["annotations"]:
            found[names[annotation["category_id"]]] += 1
    return found


def _classification_counts(root: Path) -> Counter[str]:
    """Every label row, by the class name in its own column.

    Read with ``csv`` rather than split on commas, for the reason the exporter
    writes with it: a class name may hold one.
    """
    with (root / CLASSIFICATION_LABELS).open(encoding="utf-8", newline="") as handle:
        return Counter(row["class"] for row in csv.DictReader(handle))


def _classification_dir_counts(root: Path) -> Counter[str]:
    """Every picture, by the class directory it sits in under its fold."""
    return Counter(path.parent.name for path in root.glob("*/*/*") if path.is_file())


def _mot_counts(root: Path) -> Counter[str]:
    """Every ``gt.txt`` row, by the line of its sequence's ``labels.txt`` its class points at.

    ``DRAWING`` holds no track, so this one finds nothing and the report must
    call every box dropped; ``test_mot.py`` compares a tracked release.
    """
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*/gt/gt.txt")):
        names = (path.parent / "labels.txt").read_text(encoding="utf-8").splitlines()
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found[names[int(line.split(",")[7]) - 1]] += 1
    return found


def _cvat_images_counts(root: Path) -> Counter[str]:
    """Every shape and tag under an ``<image>``, by its ``label``."""
    found: Counter[str] = Counter()
    for image in ElementTree.parse(root / "annotations.xml").getroot().findall("image"):
        for shape in image:
            found[shape.attrib["label"]] += 1
    return found


def _cvat_video_counts(root: Path) -> Counter[str]:
    """Every shape a track holds inside its object, by the track's ``label``.

    ``DRAWING`` holds no track, so this one finds nothing, as for ``mot``.
    """
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*/annotations.xml")):
        for track in ElementTree.parse(path).getroot().findall("track"):
            found[track.attrib["label"]] += sum(
                1 for shape in track if shape.attrib.get("outside") == "0"
            )
    return found


def _dota_counts(root: Path) -> Counter[str]:
    """Every ``labelTxt`` row, by the category token that names its class."""
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*/labelTxt/*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found[line.split()[8]] += 1
    return found


def _icdar_counts(root: Path) -> Counter[str]:
    """Every ground-truth row, counted under the one class an ICDAR 2015 import names."""
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*/gt/gt_*.txt")):
        found["word"] += sum(1 for line in path.read_text(encoding="utf-8").split("\n") if line)
    return found


def _labelme_counts(root: Path) -> Counter[str]:
    """Every shape in a LabelMe document, by its ``label``; other JSON is not a document."""
    found: Counter[str] = Counter()
    for path in sorted(root.rglob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(document, dict) and "shapes" in document:
            found.update(shape["label"] for shape in document["shapes"])
    return found


def _createml_counts(root: Path) -> Counter[str]:
    """Every annotation in a Create ML array, by its ``label``; other JSON is not a document."""
    found: Counter[str] = Counter()
    for path in sorted(root.rglob(CREATEML_ANNOTATIONS)):
        for entry in json.loads(path.read_text(encoding="utf-8")):
            found.update(annotation["label"] for annotation in entry["annotations"])
    return found


def _coco_panoptic_counts(root: Path) -> Counter[str]:
    """Every ``segments_info`` entry, by its category's name, each one a segment of the PNG."""
    found: Counter[str] = Counter()
    for path in sorted((root / COCO_ANNOTATIONS_DIRNAME).glob("panoptic_*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        names = {one["id"]: one["name"] for one in document["categories"]}
        for annotation in document["annotations"]:
            _, _, values = read_segment_map(
                path.parent / path.stem / annotation["file_name"], annotation["file_name"]
            )
            present = set(values)
            found.update(
                names[one["category_id"]]
                for one in annotation["segments_info"]
                if one["id"] in present
            )
    return found


def _open_images_counts(root: Path) -> Counter[str]:
    """Every box row of every split's CSV, by the ``DisplayName`` its ``LabelName`` maps to."""
    with (root / OPEN_IMAGES_DESCRIPTIONS).open(newline="", encoding="utf-8") as handle:
        names = {row["LabelName"]: row["DisplayName"] for row in csv.DictReader(handle)}
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*-annotations-bbox.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            found.update(names[row["LabelName"]] for row in csv.DictReader(handle))
    return found


def _tfrecord_counts(root: Path) -> Counter[str]:
    """Every box of every split's records, by its ``image/object/class/text``."""
    found: Counter[str] = Counter()
    for path in sorted(root.glob("*.tfrecord")):
        for record in _parse_records(path.read_bytes()):
            _, texts = _parse_example(record)["image/object/class/text"]
            found.update(text.decode("utf-8") for text in texts)
    return found


def _segmentation_png_counts(root: Path) -> Counter[str]:
    """Every class present in a mask, once per mask, by the name the descriptor gives its id.

    A class map cannot tell two instances of one class apart, so this counts what
    it can: each class a picture's mask holds. ``DRAWING`` puts at most one
    polygon of a class on a picture, so that equals the annotations written.
    """
    descriptor = json.loads((root / SEGMENTATION_DESCRIPTOR).read_text(encoding="utf-8"))
    names = {int(key): name for key, name in descriptor["classes"].items()}
    found: Counter[str] = Counter()
    for path in sorted((root / descriptor["masks"]).rglob("*.png")):
        with Image.open(path) as image:
            present = set(image.tobytes())
        found.update(names[value] for value in present if value in names)
    return found


#: How to count what each format actually wrote, keyed by ``format_name``.
COUNTERS: dict[str, Callable[[Path], Counter[str]]] = {
    "ultralytics": _yolo_counts,
    "yolov5-yaml": _yolo_counts,
    "darknet": _darknet_counts,
    "yolo-obb": _yolo_counts,
    "dota": _dota_counts,
    "icdar2015": _icdar_counts,
    "voc": _voc_counts,
    "coco": _coco_counts,
    "coco-panoptic": _coco_panoptic_counts,
    "classification": _classification_counts,
    "classification-dir": _classification_dir_counts,
    "mot": _mot_counts,
    "cvat-images": _cvat_images_counts,
    "cvat-video": _cvat_video_counts,
    "segmentation-png": _segmentation_png_counts,
    "labelme": _labelme_counts,
    "createml": _createml_counts,
    "open-images": _open_images_counts,
    "tfrecord": _tfrecord_counts,
}

#: Formats whose layout depends on what the release holds, and are therefore
#: compared per layout rather than against ``DRAWING``.
#:
#: The ``ultralytics`` dialect derives its task from the manifest: any polygon
#: makes a segment export, tags with no located label make a class tree, and
#: anything else is detect. Its geometry declarations are what each layout
#: carries intact, so ``DRAWING`` — a tag beside boxes — is the one shape whose
#: report cannot be read off those declarations: the tag is dropped by the
#: derivation while the declaration calls it supported. That shape is pinned
#: below as what it is; the per-layout comparisons follow it.
TASK_SWITCHING = frozenset({"ultralytics"})

#: The formats ``DRAWING`` is compared against in the parametrized tests.
STATIC = sorted(set(COUNTERS) - TASK_SWITCHING)


def _installed() -> dict[str, Exporter]:
    return exporters()


def _export(
    fixture: Fixture, release_id: UUID, plugin: Exporter, dest: Path
) -> ExportCompatibility:
    return export_or_refused(fixture.releases, release_id, plugin, dest)


def _count(counter: Callable[[Path], Counter[str]], dest: Path) -> Counter[str]:
    """What a format wrote, by class; nothing where the export was refused."""
    return counter(dest) if dest.exists() else Counter()


@pytest.fixture(scope="module")
def labelled(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Fixture]:
    fixture = Fixture(tmp_path_factory.mktemp("labelled"))
    fixture.label(DRAWING)
    yield fixture
    fixture.close()


@pytest.fixture(scope="module")
def drawn(labelled: Fixture) -> tuple[Fixture, UUID]:
    """``DRAWING`` published once; an export only reads it."""
    return labelled, labelled.publish()


# --- the guard ----------------------------------------------------------------


def test_every_installed_exporter_is_accounted_for() -> None:
    """A fourth format cannot disagree with its own report by not being looked at.

    The one assertion here that is about this file rather than about the code: a
    new exporter either gets a counter and is compared against its own output, or
    is declared non-writing on purpose. Silence is not an option.
    """
    assert (
        set(_installed())
        == set(COUNTERS) | set(LANE_COUNTERS) | set(SCAN_COUNTERS) | NON_WRITING | DEPTH_ONLY
    )


def test_a_non_writing_exporter_really_writes_nothing(
    tmp_path: Path, drawn: tuple[Fixture, UUID]
) -> None:
    """The exemption above, checked rather than trusted."""
    fixture, release_id = drawn
    for name in NON_WRITING:
        dest = tmp_path / f"out-{name}"
        _export(fixture, release_id, _installed()[name], dest)
        # The kernel's own report is the one file in there, and it is written
        # after the plugin runs.
        assert [path.name for path in dest.iterdir()] == ["visionset-export-report.json"]


@pytest.mark.parametrize("format_name", STATIC)
def test_the_report_agrees_with_what_the_format_wrote(
    tmp_path: Path, drawn: tuple[Fixture, UUID], format_name: str
) -> None:
    """Report versus artifact, per class, for every writing format.

    Each claim is read off the bytes:

    - a **dropped** class contributes nothing to the output;
    - a **degraded** class contributes every one of its annotations, because it
      is converted rather than removed — this is exactly the row YOLO and VOC
      used to write while the report called it excluded;
    - a **supported** class contributes every one of its annotations too;
    - the number a caller consents to losing is everything the release held,
      minus everything on disk;
    - a written class's reason does not deny being written.
    """
    fixture, release_id = drawn
    dest = tmp_path / f"out-{format_name}"
    report = _export(fixture, release_id, _installed()[format_name], dest)
    written = _count(COUNTERS[format_name], dest)

    for declared in report.classes:
        expected = 0 if declared.status is ClassExportStatus.DROPPED else declared.annotations
        assert written[declared.label_class] == expected, (
            f"{format_name} reports {declared.label_class!r} as {declared.status.value} "
            f"with {declared.annotations} annotation(s), and wrote "
            f"{written[declared.label_class]}"
        )
        if declared.status is ClassExportStatus.SUPPORTED:
            assert declared.reason is None
            continue
        assert declared.reason is not None
        if declared.status is ClassExportStatus.DEGRADED:
            assert "cannot" not in declared.reason
            assert "lost" in declared.reason
        else:
            assert "drops it" in declared.reason
    # Nothing appeared under a name the report never mentioned.
    assert set(written) <= {one.label_class for one in report.classes}
    held = sum(one.annotations for one in report.classes)
    assert report.excluded_annotations == held - sum(written.values())


def test_a_flattened_polygon_is_degraded_and_only_what_is_not_written_is_excluded(
    tmp_path: Path, drawn: tuple[Fixture, UUID]
) -> None:
    """The verdicts pinned: YOLO and VOC reduce the polygons, COCO keeps them, and
    ``classification`` is the mirror image, writing the tag and dropping the rest."""
    fixture, release_id = drawn
    located = Counter({"sign": 3, "lane": 2})
    expected = {
        "yolov5-yaml": (located, ["weather"], ["lane"], 1, 2),
        "voc": (located, ["weather"], ["lane"], 1, 2),
        "coco": (located, ["weather"], [], 1, 0),
        "classification": (Counter({"weather": 1}), ["lane", "sign"], [], 5, 0),
    }
    for name, (rows, excluded, degraded, excluded_count, degraded_count) in expected.items():
        dest = tmp_path / name
        report = _export(fixture, release_id, _installed()[name], dest)
        assert COUNTERS[name](dest) == rows, name
        assert sorted(one.label_class for one in report.excluded) == excluded, name
        assert [one.label_class for one in report.degraded] == degraded, name
        assert report.excluded_annotations == excluded_count, name
        assert report.degraded_annotations == degraded_count, name
        assert not report.compatible, name


# --- the lane family ----------------------------------------------------------
#
# Five more installed exporters, and none of them can be counted the way the
# three above are. A YOLO row starts with a class index, a VOC `<object>` has a
# `<name>` and a COCO instance has a `category_id` — so "what did this format
# write, per class" is a question their artifacts answer. A lane file does not:
# TuSimple and CurveLanes and CULane record no class at all, and BDD100K and
# OpenLane record their *own* category derived from style and colour. That is a
# property of single-purpose formats, not an oversight.
#
# So they are compared at the granularity their output supports — every lane on
# disk against every lane the report did not call dropped — which keeps the
# guarantee (the report is checked against the bytes) without inventing a class
# attribution the files do not carry.


def _polyline(points: list[tuple[float, float]] | None = None) -> Annotation:
    """One lane. Y-ascending, because TuSimple refuses anything else."""
    return Annotation(
        asset_id=uuid4(),
        label_class="centerline",
        schema_version=1,
        geometry=PolylineGeometry(points=points or [(6.0, 4.0), (18.0, 22.0), (30.0, 44.0)]),
        provenance="human",
    )


#: The same shape as ``DRAWING``, plus three lanes. Kept separate rather than
#: folded in, because the three reproduction tests above assert exact counters
#: chosen to make a report disagree, and widening their release would rewrite the
#: reproduction they exist to preserve.
LANE_DRAWING: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22), _polyline()],
    1: [
        _polyline([(2.0, 2.0), (10.0, 20.0), (16.0, 46.0)]),
        _polyline([(40.0, 3.0), (48.0, 25.0), (56.0, 45.0)]),
    ],
    2: [_box(x=1, y=1, width=8, height=8), _tag()],
}

LANE_CLASSES = (*CLASSES, LabelClass(name="centerline", geometries=(GeometryType.POLYLINE,)))


def _tusimple_lanes(root: Path) -> int:
    total = 0
    for path in sorted(root.glob("label_data_*.json")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                total += len(json.loads(line)["lanes"])
    return total


def _curvelanes_lanes(root: Path) -> int:
    return sum(
        len(json.loads(path.read_text(encoding="utf-8"))["Lines"])
        for path in sorted((root / LANE_LABELS_DIRNAME).rglob("*.lines.json"))
    )


def _bdd100k_lanes(root: Path) -> int:
    return sum(
        len(json.loads(path.read_text(encoding="utf-8"))["labels"])
        for path in sorted((root / LANE_LABELS_DIRNAME).rglob("*.json"))
    )


def _culane_lanes(root: Path) -> int:
    return sum(
        len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])
        for path in sorted((root / LANE_LABELS_DIRNAME).rglob("*.lines.txt"))
    )


def _openlane_lanes(root: Path) -> int:
    return sum(
        len(json.loads(path.read_text(encoding="utf-8"))["lane_lines"])
        for path in sorted((root / LANE_LABELS_DIRNAME).rglob("*.json"))
    )


#: How to count the lanes each lane format wrote, keyed by ``format_name``.
LANE_COUNTERS: dict[str, Callable[[Path], int]] = {
    "tusimple": _tusimple_lanes,
    "curvelanes": _curvelanes_lanes,
    "bdd100k-lane": _bdd100k_lanes,
    "culane": _culane_lanes,
    "openlane-2d": _openlane_lanes,
}


@pytest.fixture(scope="module")
def laned(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    fixture = Fixture(tmp_path_factory.mktemp("laned"), classes=LANE_CLASSES)
    fixture.label(LANE_DRAWING)
    yield fixture, fixture.publish()
    fixture.close()


@pytest.mark.parametrize("format_name", sorted(LANE_COUNTERS))
def test_a_lane_format_writes_exactly_the_lanes_it_did_not_call_dropped(
    tmp_path: Path, laned: tuple[Fixture, UUID], format_name: str
) -> None:
    """Report versus artifact for the class-blind formats.

    The three lanes in ``LANE_DRAWING`` are the only thing any of these can hold,
    so this is also the assertion that a lane format does **not** quietly write a
    box or a tag it declared dropped.

    TuSimple writes X-at-each-row and not the vertices it was given, so its lanes
    are ``DEGRADED``; the other four write the vertices. Every one is ``lossy``.
    """
    fixture, release_id = laned
    dest = tmp_path / f"out-{format_name}"
    report = _export(fixture, release_id, _installed()[format_name], dest)
    written = LANE_COUNTERS[format_name](dest)

    kept = sum(
        one.annotations for one in report.classes if one.status is not ClassExportStatus.DROPPED
    )
    assert written == kept == 3
    assert report.excluded_annotations == 3  # two boxes and a tag
    assert sorted(one.label_class for one in report.excluded) == ["sign", "weather"]
    (lane,) = [one for one in report.classes if one.label_class == "centerline"]
    assert lane.status is (
        ClassExportStatus.DEGRADED if format_name == "tusimple" else ClassExportStatus.SUPPORTED
    )
    assert not report.compatible
    assert _installed()[format_name].lossy


def test_the_general_formats_declare_polyline_truthfully(
    tmp_path: Path, laned: tuple[Fixture, UUID]
) -> None:
    """What the YOLO dialects, COCO and VOC can do with an open path: nothing.

    A box round an open path is an invention rather than a reduction, and COCO's
    ``segmentation`` is a closed ring. So the report calls the class dropped and
    the label files contain no trace of it.
    """
    fixture, release_id = laned
    for format_name in ("ultralytics", "yolov5-yaml", "darknet", "coco", "voc"):
        plugin = _installed()[format_name]
        dest = tmp_path / f"out-{format_name}"
        report = _export(fixture, release_id, plugin, dest)
        written = _count(COUNTERS[format_name], dest)

        assert GeometryType.POLYLINE not in plugin.supported_geometries, format_name
        assert GeometryType.POLYLINE not in plugin.degraded_geometries, format_name
        (lane,) = [one for one in report.classes if one.label_class == "centerline"]
        assert lane.status is ClassExportStatus.DROPPED, format_name
        assert lane.annotations == 3, format_name
        assert written["centerline"] == 0, format_name


# --- one class, two shapes ----------------------------------------------------

#: A single class labelled both ways, which is what #584 made expressible. YOLO
#: writes the boxes whole and reduces the polygons; COCO carries both intact.
MIXED_CLASSES = (LabelClass(name="sign", geometries=(GeometryType.BBOX, GeometryType.POLYGON)),)

#: Two boxes and one polygon, all under ``sign``, on two assets.
MIXED_DRAWING: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22), _polygon()],
    1: [_box(x=2, y=2, width=10, height=10)],
}


@pytest.fixture(scope="module")
def mixed(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    fixture = Fixture(tmp_path_factory.mktemp("mixed"), classes=MIXED_CLASSES)
    fixture.label(
        {
            position: [one.model_copy(update={"label_class": "sign"}) for one in drawn]
            for position, drawn in MIXED_DRAWING.items()
        }
    )
    yield fixture, fixture.publish()
    fixture.close()


@pytest.mark.parametrize("format_name", STATIC)
def test_a_class_labelled_two_ways_gets_a_report_row_for_each(
    tmp_path: Path, mixed: tuple[Fixture, UUID], format_name: str
) -> None:
    """The defect a per-class report cannot express, and the reason it is per shape.

    Under YOLO one class here is two different answers at once — the boxes are
    written whole, the polygons are written as their bounding box and lose their
    shape. A report with one row per class could carry only one of those verdicts,
    and would describe half its own output wrongly whichever it picked.

    The rows a format wrote under the class name, read off the artifact, must
    equal the sum of the rows it did not report as dropped.
    """
    fixture, release_id = mixed
    dest = tmp_path / f"out-{format_name}"
    report = _export(fixture, release_id, _installed()[format_name], dest)
    written = _count(COUNTERS[format_name], dest)

    rows = [one for one in report.classes if one.label_class == "sign"]
    assert {one.geometry for one in rows} == {GeometryType.BBOX, GeometryType.POLYGON}
    assert sum(one.annotations for one in rows) == 3

    carried = sum(one.annotations for one in rows if one.status is not ClassExportStatus.DROPPED)
    assert written["sign"] == carried, (
        f"{format_name} reports {[(one.geometry.value, one.status.value) for one in rows]} "
        f"and wrote {written['sign']} row(s)"
    )
    if format_name == "yolov5-yaml":
        assert {one.geometry: one.status for one in rows} == {
            GeometryType.BBOX: ClassExportStatus.SUPPORTED,
            GeometryType.POLYGON: ClassExportStatus.DEGRADED,
        }
        # Nothing is lost, and a degraded export is still not a compatible one.
        assert report.excluded_annotations == 0
        assert report.degraded_annotations == 1
        assert report.compatible is False


# --- the task-switching dialect ----------------------------------------------
#
# ``ultralytics`` is compared per layout: the report is read off static
# declarations and the layout is derived from the release, so the comparison
# holds a release at a time. Three releases, one per task, and then the one
# shape the declarations cannot describe.

#: Boxes and polygons and nothing else: a segment export.
LOCATED_DRAWING: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22), _polygon()],
    1: [_box(x=2, y=2, width=10, height=10), _polygon([(30.0, 4.0), (44.0, 4.0), (44.0, 20.0)])],
    2: [_box(x=1, y=1, width=8, height=8)],
}

#: Tags and nothing else: a class tree.
TAGGED_DRAWING: dict[int, list[Annotation]] = {0: [_tag()], 1: [_tag()], 2: [_tag()]}


def _class_tree_counts(root: Path) -> Counter[str]:
    """Every image under every ``<fold>/<class>`` directory, by the class the directory names."""
    found: Counter[str] = Counter()
    for fold in ("train", "val", "test"):
        if not (root / fold).is_dir():
            continue
        for class_dir in (root / fold).iterdir():
            found[class_dir.name] += sum(1 for _ in class_dir.iterdir())
    return found


def _assert_agrees(report: ExportCompatibility, written: Counter[str]) -> None:
    for declared in report.classes:
        expected = 0 if declared.status is ClassExportStatus.DROPPED else declared.annotations
        assert written[declared.label_class] == expected, (
            f"ultralytics reports {declared.label_class!r} as {declared.status.value} "
            f"with {declared.annotations} annotation(s), and wrote "
            f"{written[declared.label_class]}"
        )
    assert set(written) <= {one.label_class for one in report.classes}
    held = sum(one.annotations for one in report.classes)
    assert report.excluded_annotations == held - sum(written.values())


def test_ultralytics_segment_export_agrees_with_its_report(tmp_path: Path) -> None:
    """Boxes and polygons both arrive intact, and the report says so."""
    fixture = Fixture(tmp_path)
    fixture.label(LOCATED_DRAWING)
    release_id = fixture.publish()
    dest = tmp_path / "out"
    report = _export(fixture, release_id, _installed()["ultralytics"], dest)
    written = _yolo_counts(dest)
    fixture.close()

    assert written == Counter({"sign": 3, "lane": 2})
    assert (report.excluded_annotations, report.degraded_annotations) == (0, 0)
    _assert_agrees(report, written)


def test_ultralytics_detect_export_agrees_with_its_report(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path)
    fixture.label(
        {0: [_box(x=8, y=6, width=20, height=22)], 1: [_box(x=2, y=2, width=10, height=10)]}
    )
    release_id = fixture.publish()
    dest = tmp_path / "out"
    report = _export(fixture, release_id, _installed()["ultralytics"], dest)
    written = _yolo_counts(dest)
    fixture.close()

    assert written == Counter({"sign": 2})
    _assert_agrees(report, written)


def test_ultralytics_classify_export_agrees_with_its_report(tmp_path: Path) -> None:
    """One image per tag under the class directory, so the tree counts annotations."""
    fixture = Fixture(tmp_path)
    fixture.label(TAGGED_DRAWING)
    release_id = fixture.publish()
    dest = tmp_path / "out"
    report = _export(fixture, release_id, _installed()["ultralytics"], dest)
    written = _class_tree_counts(dest)
    fixture.close()

    assert written == Counter({"weather": 3})
    _assert_agrees(report, written)


def test_ultralytics_reports_a_tag_beside_a_box_as_dropped(
    tmp_path: Path, drawn: tuple[Fixture, UUID]
) -> None:
    """A tag beside located labels has no layout to land in, and the report says so,
    a target keeping tags included."""
    fixture, release_id = drawn
    dest = tmp_path / "out"
    report = _export(fixture, release_id, _installed()["ultralytics"], dest)
    written = _yolo_counts(dest)

    assert written == Counter({"sign": 3, "lane": 2})
    (tag,) = [one for one in report.classes if one.label_class == "weather"]
    assert tag.status is ClassExportStatus.DROPPED
    assert tag.reason is not None and "nothing else" in tag.reason
    assert not report.compatible
    _assert_agrees(report, written)

    plugin, target = resolve_target(_installed(), "yolo11")
    by_target = fixture.releases.check_export(release_id, plugin, target=target)
    (tag,) = [one for one in by_target.classes if one.label_class == "weather"]
    assert tag.status is ClassExportStatus.DROPPED


@pytest.mark.parametrize("name", ["yolov4", "voc"])
def test_a_target_not_carrying_a_shape_its_format_reduces_drops_it_and_refuses_alone(
    tmp_path: Path, name: str
) -> None:
    """The format writes a polygon as its box; the target carries boxes only and is handed none."""
    fixture = Fixture(tmp_path)
    fixture.label({0: [_polygon()]})
    release_id = fixture.publish()
    plugin, target = resolve_target(_installed(), name)
    by_format = fixture.releases.check_export(release_id, plugin)
    by_target = fixture.releases.check_export(release_id, plugin, target=target)
    with pytest.raises(ExportSourceUnreadable, match="would write none of the 1 label"):
        fixture.releases.export(
            release_id, plugin, tmp_path / "out", allow_lossy=True, target=target
        )
    fixture.close()

    ((_, by_format_status),) = [
        (one.label_class, one.status) for one in by_format.classes if one.annotations
    ]
    (lane,) = [one for one in by_target.classes if one.annotations]
    assert by_format_status is ClassExportStatus.DEGRADED
    assert lane.status is ClassExportStatus.DROPPED
    assert not (tmp_path / "out").exists()


# --- a recipe at export ---------------------------------------------------------
#
# The accounting a recipe adds: every fold's images and labels on disk are the
# fold's source files plus the augmented variants the recipe made for it, and
# the report's mapping traces each one. Real pixels, through the installed
# Pillow drivers, because the seam's own tests use a marking double.


def _fold_files(root: Path, fold: str, suffix: str) -> list[Path]:
    return (
        sorted((root / "images" / fold).glob(f"*{suffix}"))
        if suffix != ".txt"
        else sorted((root / LABELS_DIRNAME / fold).glob("*.txt"))
    )


def test_written_files_are_source_plus_augmented_per_fold(
    tmp_path: Path, labelled: Fixture
) -> None:
    from PIL import Image

    from visionset.kernel.domain import (
        AugmentOp,
        AugmentStep,
        RecipeSpec,
        ResizeStep,
        ResizeStrategy,
        SplitRecipe,
        source_of_content_hash,
    )
    from visionset.preprocessing.registry import drivers

    release_id = labelled.publish("split", split=SplitRecipe(train=0.6, val=0.2, test=0.2, seed=3))
    folds = labelled.releases.assignment(release_id)
    recipe = RecipeSpec(
        target="yolo11",
        steps=(
            ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64),
            AugmentStep(op=AugmentOp.HFLIP),
        ),
        variants_per_asset=1,
    )
    dest = tmp_path / "out"

    result = labelled.releases.export(
        release_id,
        _installed()["ultralytics"],
        dest,
        allow_lossy=True,
        recipe=recipe,
        recipe_name="flip",
        drivers=drivers(),
    )

    per_fold = {"train": len(folds.train), "val": len(folds.val), "test": len(folds.test)}
    assert result.source_file_count == sum(per_fold.values()) == 3
    assert result.augmented_file_count == per_fold["train"]
    for fold, sources in per_fold.items():
        augmented = sources if fold == "train" else 0
        images = _fold_files(dest, fold, ".png")
        labels = _fold_files(dest, fold, ".txt")
        assert len(images) == sources + augmented, fold
        assert len(labels) == sources + augmented, fold
        variants = [path for path in images if source_of_content_hash(path.stem)[1] == 1]
        assert len(variants) == augmented, fold
        for path in images:
            with Image.open(path) as image:
                assert image.size == (64, 64)
    assert any(path.stem.endswith("-aug1") for path in _fold_files(dest, "train", ".txt"))

    report = json.loads((dest / "visionset-export-report.json").read_text(encoding="utf-8"))
    assert report["preprocessing"]["recipe_name"] == "flip"
    assert report["preprocessing"]["recipe_hash"] == result.preprocessing.recipe_hash
    mapping = report["preprocessing"]["mapping"]
    assert len(mapping) == result.source_file_count + result.augmented_file_count
    assert {row["variant"] for row in mapping} == {0, 1}
    for row in mapping:
        assert (dest / row["file"]).is_file()


# --- scans --------------------------------------------------------------------


def _kitti_counts(root: Path) -> Counter[str]:
    """Every ``label_2`` line, by its first token, the KITTI ``type``."""
    found: Counter[str] = Counter()
    for path in sorted(root.rglob("label_2/*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                found[line.split()[0]] += 1
    return found


#: How to count what each scan format wrote, keyed by ``format_name``. Compared
#: against an imported KITTI split rather than ``DRAWING``, which holds no scan.
SCAN_COUNTERS: dict[str, Callable[[Path], Counter[str]]] = {"kitti": _kitti_counts}


@pytest.mark.parametrize("format_name", sorted(SCAN_COUNTERS))
def test_a_scan_format_writes_exactly_the_cuboids_it_reports_supported(
    tmp_path: Path, format_name: str
) -> None:
    released = Released(tmp_path)
    try:
        dest = tmp_path / f"out-{format_name}"
        result = released.releases.export(
            released.release_id, _installed()[format_name], dest, allow_lossy=True
        )
    finally:
        released.workspace.close()
    report = result.compatibility

    written = SCAN_COUNTERS[format_name](dest)
    supported = Counter(
        {
            one.label_class: one.annotations
            for one in report.classes
            if one.status is ClassExportStatus.SUPPORTED
        }
    )
    assert written == supported == Counter({"Car": 1, "Pedestrian": 1})
    assert report.excluded_annotations == 0


# --- labels no box can be drawn for -------------------------------------------
#
# The write door refuses these now; a release published before it did holds them.

BOXES_FORMATS = ("darknet", "tfrecord", "ultralytics", "voc", "yolov5-yaml")

FLAT = [(5.0, 5.0), (9.0, 5.0), (20.0, 5.0)]


def _label_as_before_the_refusal(
    fixture: Fixture, drawing: dict[int, list[Annotation]], monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patched:
        patched.setattr(annotation_service, "require_geometry_on_asset", lambda *_: None)
        fixture.label(drawing)


def _border_box() -> Annotation:
    return _box(x=64, y=6, width=8, height=8)


@pytest.fixture(scope="module")
def boxless(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    fixture = Fixture(tmp_path_factory.mktemp("boxless"))
    with pytest.MonkeyPatch.context() as monkeypatch:
        _label_as_before_the_refusal(
            fixture,
            {
                0: [_box(x=8, y=6, width=20, height=22), _border_box(), _polygon(FLAT)],
                1: [_polygon()],
            },
            monkeypatch,
        )
    yield fixture, fixture.publish()
    fixture.close()


def _letterboxed() -> RecipeSpec:
    """A canvas wider than the picture, so the border box lands on its padding."""
    return RecipeSpec(
        target=None,
        steps=(ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=96, height=48),),
    )


@pytest.mark.parametrize("recipe", [None, _letterboxed()], ids=["as-is", "letterboxed"])
@pytest.mark.parametrize("format_name", BOXES_FORMATS)
def test_a_label_with_no_box_is_left_out_and_reported_dropped(
    tmp_path: Path, boxless: tuple[Fixture, UUID], format_name: str, recipe: RecipeSpec | None
) -> None:
    fixture, release_id = boxless
    assert fixture.releases.verify(release_id).ok
    plugin = _installed()[format_name]
    dest = tmp_path / "out"
    report = fixture.releases.export(
        release_id,
        plugin,
        dest,
        allow_lossy=True,
        recipe=recipe,
        drivers=preprocessing_registry.drivers(),
    ).compatibility
    checked = fixture.releases.check_export(release_id, plugin, recipe=recipe)
    assert checked == report
    assert report.consent_required

    writes_polygons = format_name != "tfrecord"
    assert COUNTERS[format_name](dest) == (
        Counter({"sign": 1, "lane": 1}) if writes_polygons else Counter({"sign": 1})
    )
    dropped = {
        row.label_class: row.annotations
        for row in report.classes
        if row.status is ClassExportStatus.DROPPED and row.annotations
    }
    assert dropped == {"sign": 1, "lane": 1 if writes_polygons else 2}
    (sign,) = (row for row in report.excluded if row.label_class == "sign")
    assert sign.reason is not None and "cover no area of the picture" in sign.reason
    assert report.excluded_annotations == sum(dropped.values())


def test_a_tag_beside_only_a_flat_polygon_is_still_written_as_a_class_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    _label_as_before_the_refusal(fixture, {0: [_polygon(FLAT), _tag()]}, monkeypatch)
    release_id = fixture.publish()
    dest = tmp_path / "out"
    report = _export(fixture, release_id, _installed()["ultralytics"], dest)
    fixture.close()

    assert report.excluded_annotations == 1
    assert not (dest / "data.yaml").exists()
    assert len(list(dest.glob("*/*/*.png"))) == 1


def test_an_export_of_only_a_flat_polygon_is_refused_saying_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path)
    _label_as_before_the_refusal(fixture, {0: [_polygon(FLAT)]}, monkeypatch)
    release_id = fixture.publish()
    report = fixture.releases.check_export(release_id, _installed()["voc"])
    fixture.close()

    assert report.refusal is not None
    assert "1 of them have no width or no height" in report.refusal


# --- labels reaching past the picture's edge ----------------------------------

#: How each installed format's report counts one label of each 2D shape crossing the edge.
#: A format joins ``INSIDE`` only by never writing a coordinate outside its picture.
PAST_EDGE = {
    "coco": (
        "2 label(s) reach past the picture's edge and are written cut to it",
        "1 label(s) reach past the picture's edge and keep their keypoints as drawn, "
        "with the bbox cut to it",
    ),
    "createml": ("1 label(s) reach past the picture's edge and are written cut to it",),
    "tusimple": (
        "1 label(s) reach past the picture's edge and are sampled as drawn, so a row they "
        "cross there holds an X outside the picture",
    ),
} | {
    name: (f"{count} label(s) reach past the picture's edge and are written as drawn",)
    for name, count in {
        "bdd100k-lane": 1,
        "culane": 1,
        "curvelanes": 1,
        "cvat-images": 4,
        "cvat-video": 4,
        "dota": 1,
        "icdar2015": 3,
        "labelme": 2,
        "mot": 1,
        "open-images": 1,
        "openlane-2d": 1,
        "yolo-obb": 1,
    }.items()
}
INSIDE = {
    *("ultralytics", "yolov5-yaml", "darknet", "voc", "tfrecord"),
    *("coco-panoptic", "segmentation-png", "classification", "classification-dir"),
    *SCAN_COUNTERS,
    *NON_WRITING,
    *DEPTH_ONLY,
}

SHAPES = {
    "inside": (
        BboxGeometry(x=44, y=28, width=20, height=20),
        ObbGeometry(cx=30, cy=20, width=20, height=10, angle=0.3),
        PolygonGeometry(points=[(0, 0), (64, 0), (64, 48)]),
        PolylineGeometry(points=[(10, 5), (64, 48)]),
        KeypointsGeometry(points=[(0, 0), (64, 48), (99, 99)], visibility=(2, 1, 0)),
    ),
    "past": (
        BboxGeometry(x=50, y=20, width=30, height=12),
        ObbGeometry(cx=60, cy=20, width=20, height=10, angle=0.3),
        PolygonGeometry(points=[(50, 10), (80, 10), (50, 40)]),
        PolylineGeometry(points=[(50, 5), (80, 45)]),
        KeypointsGeometry(points=[(10, 10), (70, 20)]),
    ),
}


def _shapes(name: str) -> Manifest:
    word = LabelClass(
        name="word",
        geometries=(GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON),
        attributes=(Attribute(name="text", kind="string"),),
        text=TextSpec(transcription="text"),
    )
    path = LabelClass(name="path", geometries=(GeometryType.POLYLINE, GeometryType.KEYPOINTS))
    asset = ManifestAsset(
        asset_id=uuid4(),
        content_hash="a" * 64,
        uri="/a.png",
        width=64,
        height=48,
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4(),
                label_class="word" if geometry.type in word.geometries else "path",
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for geometry in SHAPES[name]
        ),
    )
    return Manifest(schema_version=1, classes=(word, path), assets=(asset,))


@pytest.mark.parametrize("name", SHAPES)
def test_every_format_reports_the_labels_it_cuts_or_writes_past_the_edge(name: str) -> None:
    assert set(PAST_EDGE) | INSIDE == set(_installed())
    found = {
        format_name: tuple(note for note in notes_in(_shapes(name)) if "past the picture" in note)
        for format_name, plugin in _installed().items()
        if (notes_in := getattr(plugin, "notes_in", None)) is not None
    }
    expected = PAST_EDGE if name == "past" else {}
    assert {key: notes for key, notes in found.items() if notes} == expected


def test_a_box_past_the_edge_is_cut_or_written_as_drawn_and_counted_either_way(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=1, size=(1280, 720))
    fixture.label({0: [_box(x=1200, y=500, width=300, height=120)]})
    release_id = fixture.publish()
    notes = {}
    for name in ("coco", "createml", "cvat-images", "mot"):
        dest = tmp_path / name
        report = fixture.releases.check_export(release_id, _installed()[name])
        notes[name] = report.format_notes
        if report.refusal is None:
            assert report.consent_required is (name != "coco")
            _export(fixture, release_id, _installed()[name], dest)
    fixture.close()

    cut = ("1 label(s) reach past the picture's edge and are written cut to it",)
    drawn = ("1 label(s) reach past the picture's edge and are written as drawn",)
    # No track observes the box, so a MOT export would not write it.
    assert notes == {"coco": cut, "createml": cut, "cvat-images": drawn, "mot": ()}

    (coco,) = json.loads(
        (tmp_path / "coco" / COCO_ANNOTATIONS_DIRNAME / "instances_train.json").read_text()
    )["annotations"]
    assert (coco["bbox"], coco["area"]) == ([1200, 500, 80, 120], 9600)
    (entry,) = json.loads((tmp_path / "createml" / CREATEML_ANNOTATIONS).read_text())
    assert [one["coordinates"] for one in entry["annotations"]] == [
        {"x": 1240, "y": 560, "width": 80, "height": 120}
    ]
    (box,) = ElementTree.parse(tmp_path / "cvat-images" / "annotations.xml").iter("box")
    assert [float(box.attrib[key]) for key in ("xtl", "ytl", "xbr", "ybr")] == [
        *(1200, 500),
        *(1500, 620),
    ]


def test_a_recipe_is_judged_by_the_canvas_it_makes(tmp_path: Path) -> None:
    """A 64 by 48 picture letterboxed to 96 by 48 has 16 pixels of padding a side."""
    fixture = Fixture(tmp_path)
    fixture.label(
        {
            0: [
                _box(x=50, y=6, width=20, height=8),
                _box(x=50, y=20, width=40, height=8),
            ]
        }
    )
    release_id = fixture.publish()
    drivers = preprocessing_registry.drivers()
    dest = tmp_path / "out"
    report = fixture.releases.export(
        release_id, _installed()["coco"], dest, recipe=_letterboxed(), drivers=drivers
    ).compatibility
    checked = fixture.releases.check_export(
        release_id, _installed()["coco"], recipe=_letterboxed(), drivers=drivers
    )
    cropped = fixture.releases.check_export(
        release_id,
        _installed()["cvat-images"],
        recipe=RecipeSpec(
            target=None,
            steps=(ResizeStep(strategy=ResizeStrategy.CENTER_CROP, width=60, height=48),),
        ),
    )
    fixture.close()

    document = json.loads(
        (dest / COCO_ANNOTATIONS_DIRNAME / "instances_train.json").read_text(encoding="utf-8")
    )
    assert sorted(row["bbox"] for row in document["annotations"]) == [
        [66, 6, 20, 8],
        [66, 20, 30, 8],
    ]
    assert checked == report
    assert report.format_notes == (
        "1 label(s) reach past the picture's edge and are written cut to it",
    )
    # The crop has already cut both, so nothing it leaves reaches past the canvas.
    assert cropped.format_notes == ()


@pytest.mark.parametrize("recipe", [None, _letterboxed()], ids=["as-is", "letterboxed"])
@pytest.mark.parametrize("format_name", ["coco", "ultralytics"])
def test_a_polygon_whose_extent_alone_is_on_the_picture_is_dropped_and_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, format_name: str, recipe: RecipeSpec | None
) -> None:
    fixture = Fixture(tmp_path)
    beside = _polygon([(60.0, -20.0), (90.0, -20.0), (90.0, 20.0)])
    _label_as_before_the_refusal(fixture, {0: [beside, _polygon()]}, monkeypatch)
    release_id = fixture.publish()
    plugin = _installed()[format_name]
    drivers = preprocessing_registry.drivers()
    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(
            release_id, plugin, tmp_path / "refused", recipe=recipe, drivers=drivers
        )
    dest = tmp_path / "out"
    report = fixture.releases.export(
        release_id, plugin, dest, allow_lossy=True, recipe=recipe, drivers=drivers
    ).compatibility
    assert fixture.releases.check_export(release_id, plugin, recipe=recipe) == report
    fixture.close()

    assert COUNTERS[format_name](dest) == Counter({"lane": 1})
    assert report.excluded_annotations == 1
    assert report.format_notes == ()
    (lane,) = report.excluded
    assert lane.reason is not None and "cover no area of the picture" in lane.reason


# --- what an export refuses, the check says first -----------------------------

FACE = LabelClass(name="face", geometries=(GeometryType.KEYPOINTS,))
HAND = LabelClass(name="hand", geometries=(GeometryType.KEYPOINTS,))
WORD = LabelClass(
    name="word",
    geometries=(GeometryType.BBOX,),
    attributes=(Attribute(name="content", kind="string"),),
    text=TextSpec(transcription="content"),
)
ROTATED = ObbGeometry(cx=20, cy=20, width=10, height=6, angle=0.3)


def _of(label_class: str, geometry: Geometry, **attributes: str) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        attributes=dict(attributes),
        provenance="human",
    )


def _points(label_class: str, count: int) -> Annotation:
    return _of(label_class, KeypointsGeometry(points=[(10.0, 8.0)] * count))


def _named(*names: str, geometry: GeometryType) -> tuple[LabelClass, ...]:
    return tuple(LabelClass(name=name, geometries=(geometry,)) for name in names)


class Refused(NamedTuple):
    format_name: str
    classes: tuple[LabelClass, ...]
    labels: tuple[Annotation, ...]
    message: str
    target: str | None = None
    size: tuple[int, int] = (64, 48)


TAG = GeometryType.CLASSIFICATION_TAG

REFUSED = {
    "pose-beside-a-box": Refused(
        "ultralytics",
        (*CLASSES, FACE),
        (_box(x=4, y=4, width=10, height=10), _points("face", 3)),
        "a pose export writes keypoints labels only",
        target="yolo26",
    ),
    "pose-of-two-counts": Refused(
        "ultralytics",
        (FACE, HAND),
        (_points("face", 3), _points("hand", 5)),
        "a pose export writes one keypoint count",
        target="yolo26",
    ),
    "class-tree": Refused(
        "ultralytics",
        _named("day/night", geometry=TAG),
        (_of("day/night", ClassificationGeometry()),),
        "'day/night' cannot name a directory",
    ),
    "coco-of-two-counts": Refused(
        "coco",
        (FACE,),
        (_points("face", 3), _points("face", 5)),
        "'face' has keypoints labels of 3, 5 points",
    ),
    "classification": Refused(
        "classification",
        _named("day\nnight", geometry=TAG),
        (_of("day\nnight", ClassificationGeometry()),),
        "holds a control character",
    ),
    "classification-dir": Refused(
        "classification-dir",
        _named(".night", geometry=TAG),
        (_of(".night", ClassificationGeometry()),),
        "starts with a dot",
    ),
    "dota": Refused(
        "dota",
        _named("small vehicle", "small-vehicle", geometry=GeometryType.OBB),
        (_of("small vehicle", ROTATED), _of("small-vehicle", ROTATED)),
        "written as DOTA category 'small-vehicle'",
    ),
    "segmentation-png": Refused(
        "segmentation-png",
        CLASSES,
        (_polygon([(1.0, 1.0), (6.0, 1.0), (6.0, 6.0)]),),
        "cannot have a class map",
        size=(32_769, 8),
    ),
    "tfrecord": Refused(
        "tfrecord",
        CLASSES,
        (_box(x=5, y=5, width=1e-6, height=4),),
        "a box with no pixel inside its picture",
    ),
    "cvat-images-option": Refused(
        "cvat-images",
        (
            CLASSES[0].model_copy(
                update={"attributes": (Attribute(name="hue", kind="select", options=("a\nb",)),)}
            ),
        ),
        (_box(x=4, y=4, width=10, height=10),),
        "one non-empty line of <values>",
    ),
    "cvat-images-text": Refused(
        "cvat-images",
        (WORD,),
        (_of("word", BboxGeometry(x=4, y=4, width=10, height=10), content="a\x01b"),),
        "holds a control character XML cannot carry",
    ),
    "tusimple": Refused(
        "tusimple",
        LANE_CLASSES,
        (_polyline([(10.0, 40.0), (20.0, 10.0)]),),
        "not sorted by ascending Y",
    ),
    "culane": Refused(
        "culane",
        _named("ego_left", geometry=GeometryType.POLYLINE),
        (
            _of("ego_left", PolylineGeometry(points=[(10.0, 10.0), (12.0, 40.0)])),
            _of("ego_left", PolylineGeometry(points=[(30.0, 10.0), (32.0, 40.0)])),
        ),
        "two lanes in the 'ego_left' position",
    ),
    "icdar2015": Refused(
        "icdar2015",
        (WORD,),
        (_of("word", BboxGeometry(x=4, y=4, width=10, height=10)),),
        "has no transcription",
    ),
    "coco-panoptic": Refused(
        "coco-panoptic", CLASSES, (_polygon(), _polygon()), "claim the same pixels"
    ),
}


def _assert_check_says_what_export_raises(
    releases: ReleaseService,
    release_id: UUID,
    plugin: Exporter,
    message: str,
    dest: Path,
    target: ExportTarget | None = None,
) -> None:
    report = releases.check_export(release_id, plugin, target=target)
    assert report.refusal is not None and message in report.refusal
    assert not report.consent_required
    with pytest.raises(ExportSourceUnreadable) as asked:
        releases.export(release_id, plugin, dest, target=target)
    assert str(asked.value) == report.refusal
    assert not dest.exists()

    # The service answers with the check's own sentence, so the plugin is asked directly too.
    dest.mkdir()
    with pytest.raises(ExportSourceUnreadable) as raised:
        plugin.export(
            releases.get(release_id),
            _handed(releases.manifest(release_id), plugin, target),
            dest,
            content=lambda _: pytest.fail("a picture was read before the refusal"),
            assignment=None,
        )
    assert str(raised.value) == report.refusal
    assert list(dest.iterdir()) == []


@pytest.mark.parametrize("name", REFUSED)
def test_the_check_says_what_the_export_raises(tmp_path: Path, name: str) -> None:
    case = REFUSED[name]
    fixture = Fixture(tmp_path, images=1, classes=case.classes, size=case.size)
    fixture.label({0: list(case.labels)})
    release_id = fixture.publish()
    target = None
    if case.target is not None:
        (target,) = (one for one in ULTRALYTICS_TARGETS if one.name == case.target)
    _assert_check_says_what_export_raises(
        fixture.releases,
        release_id,
        _installed()[case.format_name],
        case.message,
        tmp_path / "out",
        target,
    )
    fixture.close()


def test_the_check_says_what_a_kitti_export_raises(tmp_path: Path) -> None:
    fixture = Released(tmp_path)
    release_id = _republished(
        fixture.workspace,
        fixture.release_id,
        _named("a cone", "a_cone", geometry=GeometryType.CUBOID_3D),
    )
    _assert_check_says_what_export_raises(
        fixture.releases,
        release_id,
        _installed()["kitti"],
        "written as KITTI type 'a_cone'",
        tmp_path / "out",
    )
    fixture.workspace.close()


@pytest.mark.parametrize(
    ("format_name", "extra", "message"),
    [
        ("mot", (), "the timing of frame 1 is unknown"),
        ("cvat-video", _named("a\x01b", geometry=GeometryType.BBOX), "control character"),
    ],
)
def test_the_check_says_what_a_tracked_export_raises(
    tmp_path: Path, format_name: str, extra: tuple[LabelClass, ...], message: str
) -> None:
    world = World(tmp_path)
    project_id, run = world.run(
        "cvat", CvatVideoImporter(), _video_source(tmp_path / "src", TRACKS)
    )
    release_id = _republished(world.workspace, world.release(project_id, run), extra)
    _assert_check_says_what_export_raises(
        world.releases, release_id, _installed()[format_name], message, tmp_path / "out"
    )
    world.workspace.close()


def _republished(
    workspace: WorkspaceService, release_id: UUID, extra: tuple[LabelClass, ...]
) -> UUID:
    """The same dataset published again, its schema widened by ``extra`` classes."""
    releases = ReleaseService(workspace)
    classes = releases.manifest(release_id).classes
    (project,) = ProjectService(workspace).list()
    if extra:
        SchemaService(workspace).create_version(project.id, [*classes, *extra])
    return releases.publish(releases.get(release_id).dataset_id, "v2").id


#: The check reports it, through the format's ``refusal_in``.
REPORTED = "reported"
UNDECLARED = "publishing refuses a label its schema does not declare"
NO_SIZE = "every ingested picture has a recorded size"
MASK_SIZE = "storing a mask refuses one not the size of its picture"
GEOMETRY = "the format is handed, or calls it with, only the geometries it writes"
BYTES = "only the stored file says it, and the check reads the manifest alone"

#: Every function of a format that raises ``ExportSourceUnreadable``, and why the check
#: does not report it when it does not.
RAISES = {
    "_layout:_suffix_for": BYTES,
    "_layout:dimensions_of": NO_SIZE,
    "_yolo_writer:class_index": UNDECLARED,
    "_yolo_writer:pose_keypoint_count": REPORTED,
    "classification:_vocabulary": REPORTED,
    "classification:export": UNDECLARED,
    "classification_dir:_directories": REPORTED,
    "classification_dir:export": UNDECLARED,
    "coco:_annotation": f"{UNDECLARED}; {MASK_SIZE}",
    "coco:_keypoint_names": REPORTED,
    "coco_panoptic:export": REPORTED,
    "createml:_annotations": UNDECLARED,
    "cvat._document:_require_text": f"{REPORTED}; a release tag is not in the manifest",
    "cvat._document:require_writable": REPORTED,
    "cvat._document:write_shape": GEOMETRY,
    "cvat.video:_document": BYTES,
    "cvat.video:_written_task": REPORTED,
    "depth:_raster_of": BYTES,
    "dota:_rows": UNDECLARED,
    "dota:category_tokens": REPORTED,
    "icdar:_corners": GEOMETRY,
    "icdar:_regions": REPORTED,
    "icdar:_text": REPORTED,
    "kitti.writer:_scan_bytes": BYTES,
    "kitti.writer:class_tokens": REPORTED,
    "kitti.writer:export": UNDECLARED,
    "labelme:_document": UNDECLARED,
    "lanes:_culane_slots": REPORTED,
    "lanes:_require_ascending": REPORTED,
    "lanes:_validate_manifest_classes": UNDECLARED,
    "mot.writer:_frame_rate": REPORTED,
    "mot.writer:_row": UNDECLARED,
    "mot.writer:_seqinfo": BYTES,
    "mot.writer:_sequence": REPORTED,
    "open_images:_rows": UNDECLARED,
    "segmentation_png:_map_size": REPORTED,
    "segmentation_png:_mapped_classes": REPORTED,
    "segmentation_png:_write_mask": f"{UNDECLARED}; {MASK_SIZE}",
    "tfrecord:_corners": REPORTED,
    "tfrecord:_features": UNDECLARED,
    "tfrecord:_format_of": BYTES,
    "ultralytics:_tree_classes": REPORTED,
    "voc:_as_box": UNDECLARED,
}


def _raising_functions() -> set[str]:
    root = Path(formats.__file__).parent
    found = set()
    for path in root.rglob("*.py"):
        module = ".".join(path.relative_to(root).with_suffix("").parts).removesuffix(".__init__")
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(function, ast.FunctionDef):
                continue
            for node in ast.walk(function):
                if (
                    isinstance(node, ast.Raise)
                    and isinstance(node.exc, ast.Call)
                    and isinstance(node.exc.func, ast.Name)
                    and node.exc.func.id in {"ExportSourceUnreadable", "refuse"}
                ):
                    found.add(f"{module}:{function.name}")
    return found


def test_every_refusal_a_format_raises_is_reported_by_the_check_or_listed() -> None:
    assert _raising_functions() == set(RAISES)


def test_every_format_that_answers_refusal_in_is_compared_with_its_export() -> None:
    answering = {name for name, one in _installed().items() if hasattr(one, "refusal_in")}
    compared = {case.format_name for case in REFUSED.values()} | {"kitti", "mot", "cvat-video"}
    assert answering == compared
