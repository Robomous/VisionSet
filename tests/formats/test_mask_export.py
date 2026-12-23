"""A raster mask through every exporter: the mask writers write it, every other report drops it.

The mask is written through the annotation service, promoted, frozen into a release and
read back before any export, so this is also the store and release round trip.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.formats.test_report_agreement import COUNTERS
from tests.formats.test_ultralytics import CLASSES, IMAGE_SIZE, Fixture, _box

from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    MASK_MANIFEST_VERSION,
    Annotation,
    ClassExportStatus,
    GeometryType,
    LabelClass,
    MaskGeometry,
    rasterize_rings,
)
from visionset.kernel.errors import AnnotationGeometryOutOfBounds

ROAD = LabelClass(name="road", geometries=(GeometryType.MASK,))
WIDTH, HEIGHT = IMAGE_SIZE
# A ring with a hole beside a second region, at the fixture's image size.
MASK = rasterize_rings(
    [
        [(4.0, 4.0), (24.0, 4.0), (24.0, 24.0), (4.0, 24.0)],
        [(10.0, 10.0), (18.0, 10.0), (18.0, 18.0), (10.0, 18.0)],
        [(40.0, 30.0), (60.0, 30.0), (60.0, 44.0), (40.0, 44.0)],
    ],
    height=HEIGHT,
    width=WIDTH,
)


#: Every exporter this distribution ships; a test plugin installed beside it is not one.
SHIPPED = sorted(
    name
    for name, plugin in exporters().items()
    if type(plugin).__module__.startswith("visionset.formats.")
)


#: The exporters that write a mask; every other one drops it.
MASK_WRITERS = frozenset({"coco", "coco-panoptic", "segmentation-png"})


def _road(geometry: MaskGeometry = MASK) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="road",
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


#: Formats writing neither the box nor the shape under test: refused whatever the consent.
WRITING_NO_LABEL = frozenset(
    {
        "classification",
        "classification-dir",
        "cvat-video",
        "dota",
        "icdar2015",
        "mot",
        "yolo-obb",
    }
)


@pytest.fixture(scope="module")
def released(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    fixture = Fixture(tmp_path_factory.mktemp("released"), classes=(*CLASSES, ROAD))
    fixture.label({0: [_box(x=8, y=6, width=20, height=22), _road()], 1: [_road()]})
    yield fixture, fixture.publish()
    fixture.close()


def test_the_mask_survives_the_store_and_the_release_unchanged(
    released: tuple[Fixture, UUID],
) -> None:
    fixture, release_id = released
    manifest = fixture.releases.manifest(release_id)

    assert manifest.manifest_version == MASK_MANIFEST_VERSION
    held = [one.geometry for asset in manifest.assets for one in asset.annotations]
    assert held.count(MASK) == 2


def test_a_mask_of_another_size_than_its_asset_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(*CLASSES, ROAD))
    fixture.batches.approve(fixture.batch_id)
    (job,) = fixture.batches.jobs(fixture.batch_id)
    fixture.batches.start(fixture.batch_id)
    fixture.jobs.start(job.id)
    (asset,) = fixture.batches.assets(fixture.batch_id)
    transposed = MaskGeometry(size=(WIDTH, HEIGHT), counts=MASK.counts)

    with pytest.raises(AnnotationGeometryOutOfBounds, match=r"\[height, width\]"):
        fixture.annotations.add(
            job.id, [_road(transposed).model_copy(update={"asset_id": asset.id})]
        )
    assert fixture.annotations.for_asset(job.id, asset.id) == []
    fixture.close()


def test_no_other_exporter_declares_a_mask() -> None:
    assert set(COUNTERS) <= set(SHIPPED)
    for format_name in set(SHIPPED) - MASK_WRITERS:
        plugin = exporters()[format_name]
        declared = plugin.supported_geometries | plugin.degraded_geometries
        assert GeometryType.MASK not in declared, format_name


@pytest.mark.parametrize("format_name", sorted(MASK_WRITERS))
def test_a_mask_writer_writes_every_mask_and_reports_it_supported(
    tmp_path: Path, released: tuple[Fixture, UUID], format_name: str
) -> None:
    plugin = exporters()[format_name]
    assert GeometryType.MASK in plugin.supported_geometries
    fixture, release_id = released
    dest = tmp_path / f"out-{format_name}"
    report = fixture.releases.export(release_id, plugin, dest, allow_lossy=True).compatibility
    written = COUNTERS[format_name](dest)

    (road,) = [one for one in report.classes if one.label_class == "road"]
    assert road.status is ClassExportStatus.SUPPORTED
    assert written["road"] == road.annotations == 2


def test_every_other_exporter_drops_the_mask_and_says_so(
    tmp_path: Path, released: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = released
    for format_name in sorted(set(SHIPPED) - MASK_WRITERS):
        plugin = exporters()[format_name]
        if format_name not in COUNTERS:
            report = fixture.releases.check_export(release_id, plugin)
        else:
            dest = tmp_path / f"out-{format_name}"
            report = export_or_refused(fixture.releases, release_id, plugin, dest)
            written = COUNTERS[format_name](dest) if dest.exists() else Counter()
            assert dest.exists() is (format_name not in WRITING_NO_LABEL), format_name
            assert written["road"] == 0, format_name
            assert report.excluded_annotations >= 2, format_name

        (road,) = [one for one in report.classes if one.label_class == "road"]
        assert road.status is ClassExportStatus.DROPPED, format_name
        if format_name in COUNTERS:
            assert road.annotations == 2, format_name
            assert road.reason is not None and "mask" in road.reason, format_name
