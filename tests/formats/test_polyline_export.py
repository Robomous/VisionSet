"""2D polylines through every shipped exporter: who writes them, who reduces them, who drops them.

The polylines are written through the annotation service, promoted and frozen into a release
before any export. What each lane format puts on disk is ``test_lanes.py``'s; this pins the
whole matrix in one place and checks each verdict against the bytes.
"""

from __future__ import annotations

import xml.etree.ElementTree as ElementTree
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.exporting import export_or_refused
from tests.formats.test_report_agreement import COUNTERS, LANE_CLASSES, LANE_COUNTERS, _polyline
from tests.formats.test_ultralytics import Fixture

from visionset.formats.registry import exporters
from visionset.kernel.domain import (
    Annotation,
    ClassExportStatus,
    ExportFacet,
    GeometryType,
    PolylineGeometry,
    VertexVisibility,
)
from visionset.kernel.errors import ExportSourceUnreadable, LossyExportNotConsented

SHIPPED = sorted(
    name
    for name, plugin in exporters().items()
    if type(plugin).__module__.startswith("visionset.formats.")
)

#: Every exporter that writes a polyline; each other shipped one drops it.
WRITING = {
    "bdd100k-lane": ClassExportStatus.SUPPORTED,
    "culane": ClassExportStatus.SUPPORTED,
    "curvelanes": ClassExportStatus.SUPPORTED,
    "openlane-2d": ClassExportStatus.SUPPORTED,
    "cvat-images": ClassExportStatus.SUPPORTED,
    "tusimple": ClassExportStatus.DEGRADED,
}
#: Declares polyline supported, but writes a label only where a track observes it.
TRACK_ONLY = frozenset({"cvat-video"})
#: Writes scans only, so no image label reaches it.
SCAN_ONLY = frozenset({"kitti"})

#: Y-ascending, because TuSimple refuses anything else.
PATHS = [
    [(6.0, 4.0), (18.0, 22.0), (30.0, 44.0)],
    [(2.0, 2.0), (10.0, 20.0), (16.0, 46.0)],
]


@pytest.fixture
def released(tmp_path: Path) -> tuple[Fixture, UUID]:
    fixture = Fixture(tmp_path, images=2, classes=LANE_CLASSES)
    fixture.label({0: [_lane(PATHS[0])], 1: [_lane(PATHS[1])]})
    return fixture, fixture.publish()


def _lane(points: list[tuple[float, float]]) -> Annotation:
    """A lane recording visibility, which the formats with no per-vertex slot drop."""
    lane = _polyline(points)
    lane.geometry = PolylineGeometry(
        points=points,
        visibility=(VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED, VertexVisibility.VISIBLE),
    )
    return lane


def _written(format_name: str, dest: Path) -> int:
    if not dest.exists():
        return 0
    if format_name in LANE_COUNTERS:
        return LANE_COUNTERS[format_name](dest)
    if format_name in SCAN_ONLY:
        return 0
    return COUNTERS[format_name](dest)["centerline"]


def test_the_declarations_match_the_pinned_matrix() -> None:
    for name in SHIPPED:
        plugin = exporters()[name]
        if name in WRITING and WRITING[name] is ClassExportStatus.SUPPORTED or name in TRACK_ONLY:
            assert GeometryType.POLYLINE in plugin.supported_geometries, name
        elif name in WRITING:
            assert GeometryType.POLYLINE in plugin.degraded_geometries, name
        else:
            declared = plugin.supported_geometries | plugin.degraded_geometries
            assert GeometryType.POLYLINE not in declared, name


@pytest.mark.parametrize("format_name", SHIPPED)
def test_each_exporter_writes_reduces_or_drops_polylines_as_pinned(
    tmp_path: Path, released: tuple[Fixture, UUID], format_name: str
) -> None:
    fixture, release_id = released
    dest = tmp_path / "out"
    report = export_or_refused(fixture.releases, release_id, exporters()[format_name], dest)
    written = _written(format_name, dest)
    fixture.close()

    # The release holds polylines only, so a format writing none is refused.
    assert dest.exists() is (format_name in WRITING)
    (lane,) = [one for one in report.classes if one.label_class == "centerline"]
    assert lane.status is WRITING.get(format_name, ClassExportStatus.DROPPED)
    assert lane.annotations == (0 if format_name in SCAN_ONLY else 2)
    assert written == (0 if lane.status is ClassExportStatus.DROPPED else 2)
    assert report.excluded_annotations == (0 if format_name in WRITING else 2)
    if format_name in TRACK_ONLY:
        assert lane.reason is not None and "track" in lane.reason
    elif lane.status is ClassExportStatus.DROPPED:
        assert lane.reason is not None and "polyline" in lane.reason


#: Writes everything these human, judged polylines hold, so it asks nothing.
CARRIES_ALL = frozenset({"openlane-2d"})


@pytest.mark.parametrize("format_name", sorted(set(SHIPPED) - CARRIES_ALL))
def test_every_exporter_needs_lossy_consent_for_a_polyline_release(
    tmp_path: Path, released: tuple[Fixture, UUID], format_name: str
) -> None:
    """A format writing a polyline asks for consent; one writing none refuses even with it."""
    fixture, release_id = released
    dest = tmp_path / "out"

    refusal = LossyExportNotConsented if format_name in WRITING else ExportSourceUnreadable
    with pytest.raises(refusal):
        fixture.releases.export(release_id, exporters()[format_name], dest)
    fixture.close()

    assert not dest.exists()


@pytest.mark.parametrize("format_name", sorted(CARRIES_ALL))
def test_a_format_carrying_every_judged_vertex_exports_without_consent(
    tmp_path: Path, released: tuple[Fixture, UUID], format_name: str
) -> None:
    fixture, release_id = released
    report = fixture.releases.check_export(release_id, exporters()[format_name])
    fixture.releases.export(release_id, exporters()[format_name], tmp_path / "out")
    fixture.close()

    assert report.uncarried == ()
    assert not report.consent_required


def test_cvat_images_writes_each_polyline_vertex_by_vertex(
    tmp_path: Path, released: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = released
    dest = tmp_path / "out"
    fixture.releases.export(release_id, exporters()["cvat-images"], dest, allow_lossy=True)
    fixture.close()

    root = ElementTree.parse(dest / "annotations.xml").getroot()
    written = sorted(
        [
            tuple(float(value) for value in pair.split(","))
            for pair in line.attrib["points"].split(";")
        ]
        for line in root.iter("polyline")
    )
    assert written == sorted(PATHS)


NO_VERTEX_SLOT = ("tusimple", "culane", "curvelanes", "bdd100k-lane")


@pytest.mark.parametrize("format_name", NO_VERTEX_SLOT)
def test_a_format_with_no_vertex_slot_reports_the_visibility_it_drops(
    released: tuple[Fixture, UUID], format_name: str
) -> None:
    fixture, release_id = released
    report = fixture.releases.check_export(release_id, exporters()[format_name])
    assert ExportFacet.VERTEX_VISIBILITY in report.uncarried
    assert report.consent_required
    fixture.close()


def test_a_lane_that_records_no_visibility_holds_no_such_facet(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=LANE_CLASSES)
    fixture.label({0: [_polyline(PATHS[0])]})
    report = fixture.releases.check_export(fixture.publish(), exporters()["culane"])
    assert ExportFacet.VERTEX_VISIBILITY not in report.uncarried
    fixture.close()


@pytest.fixture
def unjudged(tmp_path: Path) -> tuple[Fixture, UUID]:
    fixture = Fixture(tmp_path, images=1, classes=LANE_CLASSES)
    lane = _polyline(PATHS[0])
    lane.geometry = PolylineGeometry(
        points=PATHS[0],
        visibility=(
            VertexVisibility.VISIBLE,
            VertexVisibility.UNLABELED,
            VertexVisibility.OCCLUDED,
        ),
    )
    fixture.label({0: [lane]})
    return fixture, fixture.publish()


def test_openlane_reports_an_unjudged_vertex_its_binary_flag_writes_as_visible(
    tmp_path: Path, unjudged: tuple[Fixture, UUID]
) -> None:
    fixture, release_id = unjudged
    exporter = exporters()["openlane-2d"]
    report = fixture.releases.check_export(release_id, exporter)
    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(release_id, exporter, tmp_path / "refused")
    fixture.close()

    assert report.uncarried == (ExportFacet.UNJUDGED_VERTICES,)
    assert report.consent_required
    assert not (tmp_path / "refused").exists()


@pytest.mark.parametrize("format_name", NO_VERTEX_SLOT)
def test_a_format_dropping_visibility_whole_does_not_also_report_the_unjudged_vertex(
    unjudged: tuple[Fixture, UUID], format_name: str
) -> None:
    fixture, release_id = unjudged
    report = fixture.releases.check_export(release_id, exporters()[format_name])
    fixture.close()

    assert ExportFacet.VERTEX_VISIBILITY in report.uncarried
    assert ExportFacet.UNJUDGED_VERTICES not in report.uncarried
