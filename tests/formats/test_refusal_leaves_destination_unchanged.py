"""A refused export through the service leaves the destination as it found it (#1373).

The real TuSimple and Ultralytics exporters both refuse *after* the service has
prepared the destination; the service, not the exporter, owns the cleanup.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.formats.test_report_agreement import LANE_CLASSES, _polyline
from tests.formats.test_ultralytics import CLASSES, Fixture

from visionset.formats.lanes import TuSimpleExporter
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.kernel import ExportDestinationNotEmpty, ExportSourceUnreadable
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    GeometryType,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
)
from visionset.kernel.ports import Exporter

POSE_CLASSES = (
    *CLASSES,
    LabelClass(
        name="face",
        geometries=(GeometryType.KEYPOINTS,),
        keypoints=KeypointSpec(names=("left_eye", "right_eye", "nose")),
    ),
)

Case = tuple[Fixture, UUID, Exporter, str]


def _tusimple(tmp_path: Path) -> Case:
    fixture = Fixture(tmp_path, images=1, classes=LANE_CLASSES)
    fixture.label({0: [_polyline([(10.0, 40.0), (20.0, 10.0)])]})
    return fixture, fixture.publish(), TuSimpleExporter(), "ascending Y"


def _pose(tmp_path: Path) -> Case:
    fixture = Fixture(tmp_path, images=1, classes=POSE_CLASSES)
    box = Annotation(
        asset_id=uuid4(),
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=4, y=4, width=10, height=10),
        provenance="human",
    )
    face = Annotation(
        asset_id=uuid4(),
        label_class="face",
        schema_version=1,
        geometry=KeypointsGeometry(points=[(16.0, 12.0), (40.0, 40.0), (32.0, 36.0)]),
        provenance="human",
    )
    fixture.label({0: [box, face]})
    return fixture, fixture.publish(), UltralyticsExporter(), "pose export"


CASES: list[Callable[[Path], Case]] = [_tusimple, _pose]


def _refuse(case: Case, dest: Path, *, allow_non_empty: bool = False) -> None:
    fixture, release_id, exporter, message = case
    with pytest.raises(ExportSourceUnreadable, match=message):
        fixture.releases.export(
            release_id, exporter, dest, allow_lossy=True, allow_non_empty=allow_non_empty
        )


@pytest.fixture(params=CASES, ids=lambda build: build.__name__.lstrip("_"))
def case(request: pytest.FixtureRequest, tmp_path: Path) -> Case:
    built: Case = request.param(tmp_path)
    yield built  # type: ignore[misc]
    built[0].close()


def test_a_refusal_into_a_new_destination_leaves_no_destination(case: Case, tmp_path: Path) -> None:
    dest = tmp_path / "out"
    _refuse(case, dest)
    assert not dest.exists()


def test_a_refusal_into_an_empty_destination_leaves_it_empty(case: Case, tmp_path: Path) -> None:
    dest = tmp_path / "out"
    dest.mkdir()
    _refuse(case, dest)
    assert list(dest.iterdir()) == []


def test_a_refusal_into_a_used_destination_keeps_only_what_was_there(
    case: Case, tmp_path: Path
) -> None:
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "keep.txt").write_text("mine", encoding="utf-8")
    _refuse(case, dest, allow_non_empty=True)
    assert [path.name for path in dest.rglob("*")] == ["keep.txt"]
    assert (dest / "keep.txt").read_text(encoding="utf-8") == "mine"


def test_a_second_refusal_is_not_met_by_a_non_empty_destination(case: Case, tmp_path: Path) -> None:
    dest = tmp_path / "out"
    _refuse(case, dest)
    try:
        _refuse(case, dest)
    except ExportDestinationNotEmpty:
        pytest.fail("the first refusal left files behind")
