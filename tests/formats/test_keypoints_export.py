"""Keypoints through every exporter: COCO and Ultralytics write them, every other report drops them.

The keypoints are written through the annotation service, promoted and frozen into a
release before any export, so this is also the store and release round trip. What the
two pose writers put on disk is ``test_coco_keypoints.py``'s and ``test_yolo_pose.py``'s.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.formats.test_report_agreement import COUNTERS
from tests.formats.test_ultralytics import CLASSES, Fixture, _box

from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    KEYPOINTS_MANIFEST_VERSION,
    Annotation,
    ClassExportStatus,
    ExportCompatibility,
    GeometryType,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    VertexVisibility,
)
from visionset.kernel.errors import LossyExportNotConsented

FACE = LabelClass(
    name="face",
    geometries=(GeometryType.KEYPOINTS,),
    keypoints=KeypointSpec(names=("left_eye", "right_eye", "nose"), skeleton=((0, 1), (2, 0))),
)
KEYPOINTS = KeypointsGeometry(
    points=[(10.0, 8.0), (10.0, 8.0), (30.5, 20.25)],
    visibility=(VertexVisibility.VISIBLE, VertexVisibility.UNLABELED, VertexVisibility.OCCLUDED),
)

#: Every exporter this distribution ships; a test plugin installed beside it is not one.
SHIPPED = sorted(
    name
    for name, plugin in exporters().items()
    if type(plugin).__module__.startswith("visionset.formats.")
)

#: The exporters that write keypoints whole: COCO keypoints and Ultralytics pose.
WRITING_KEYPOINTS = frozenset({"coco", "ultralytics"})


def _face() -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="face",
        schema_version=1,
        geometry=KEYPOINTS,
        provenance="human",
    )


#: Formats writing neither the box nor the shape under test: refused whatever the consent.
WRITING_NO_LABEL = frozenset(
    {
        "classification",
        "classification-dir",
        "coco-panoptic",
        "cvat-video",
        "dota",
        "icdar2015",
        "mot",
        "segmentation-png",
        "yolo-obb",
    }
)


@pytest.fixture(scope="module")
def released(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    fixture = Fixture(tmp_path_factory.mktemp("released"), classes=(*CLASSES, FACE))
    fixture.label({0: [_box(x=8, y=6, width=20, height=22), _face()], 1: [_face()]})
    yield fixture, fixture.publish()
    fixture.close()


def test_keypoints_and_the_spec_survive_the_store_and_the_release_unchanged(
    released: tuple[Fixture, UUID],
) -> None:
    fixture, release_id = released
    manifest = fixture.releases.manifest(release_id)

    assert manifest.manifest_version == KEYPOINTS_MANIFEST_VERSION
    assert FACE in manifest.classes
    held = [one.geometry for asset in manifest.assets for one in asset.annotations]
    assert held.count(KEYPOINTS) == 2


def test_only_the_keypoint_writers_declare_keypoints_and_written_whole() -> None:
    for format_name in SHIPPED:
        plugin = exporters()[format_name]
        written = GeometryType.KEYPOINTS in plugin.supported_geometries
        assert written is (format_name in WRITING_KEYPOINTS), format_name
        assert GeometryType.KEYPOINTS not in plugin.degraded_geometries, format_name


def test_coco_writes_every_keypoints_label_and_reports_the_class_supported(
    tmp_path: Path, released: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = released
    dest = tmp_path / "out"
    report = fixture.releases.export(release_id, exporters()["coco"], dest).compatibility
    written = COUNTERS["coco"](dest)

    (face,) = [one for one in report.classes if one.label_class == "face"]
    assert face.status is ClassExportStatus.SUPPORTED
    assert written["face"] == 2
    assert report.compatible


def test_every_other_exporter_drops_the_keypoints_and_says_so(
    tmp_path: Path, released: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = released
    for format_name in sorted(set(SHIPPED) - WRITING_KEYPOINTS):
        plugin = exporters()[format_name]
        if format_name not in COUNTERS:
            report = fixture.releases.check_export(release_id, plugin)
        else:
            dest = tmp_path / f"out-{format_name}"
            report = export_or_refused(fixture.releases, release_id, plugin, dest)
            written = COUNTERS[format_name](dest) if dest.exists() else Counter()
            assert dest.exists() is (format_name not in WRITING_NO_LABEL), format_name
            assert written["face"] == 0, format_name
            assert report.excluded_annotations >= 2, format_name

        (face,) = [one for one in report.classes if one.label_class == "face"]
        assert face.status is ClassExportStatus.DROPPED, format_name
        if format_name in COUNTERS:
            assert face.annotations == 2, format_name
            assert face.reason is not None and "keypoints" in face.reason, format_name


def test_an_export_dropping_keypoints_is_refused_without_consent(
    tmp_path: Path, released: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = released
    dest = tmp_path / "out"

    with pytest.raises(LossyExportNotConsented) as refused:
        fixture.releases.export(release_id, exporters()["voc"], dest)

    assert not dest.exists()
    compatibility = refused.value.compatibility
    assert isinstance(compatibility, ExportCompatibility)
    (face,) = [one for one in compatibility.classes if one.label_class == "face"]
    assert face.status is ClassExportStatus.DROPPED
