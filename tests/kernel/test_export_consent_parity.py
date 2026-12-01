"""``check_export`` and ``export_release`` answer the consent question the same way.

For every installed format, whether the check says consent is required is exactly
whether the export, run without ``allow_lossy``, refuses - and a refusal writes nothing.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.fixtures.exporting import WRITES_NO_LABEL, writes_no_label
from tests.formats.test_obb_export import ROTATED, SHIP
from tests.formats.test_report_agreement import DRAWING, Fixture, _box
from tests.formats.test_ultralytics import _target

from visionset.formats.registry import exporters
from visionset.kernel import ExportSourceUnreadable, LossyExportNotConsented
from visionset.kernel.domain import Annotation, ClassExportStatus

BOXES_ONLY: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22)],
    1: [_box(x=2, y=2, width=10, height=10)],
    2: [_box(x=1, y=1, width=8, height=8)],
}

RELEASES = {"mixed": DRAWING, "boxes-only": BOXES_ONLY}

_LANES = {"bdd100k-lane", "culane", "curvelanes", "openlane-2d", "tusimple"}
_NO_BOX = {"cvat-video", "dota", "kitti", "mot", "yolo-obb"}

#: The formats that would write none of each release's labels, whatever the consent.
WRITING_NO_LABEL = {
    "mixed": frozenset(_LANES | _NO_BOX),
    "boxes-only": frozenset(
        _LANES
        | _NO_BOX
        | {"classification", "classification-dir", "coco-panoptic", "segmentation-png"}
    ),
}


def _release(tmp_path: Path, drawing: dict[int, list[Annotation]]) -> tuple[Fixture, UUID]:
    fixture = Fixture(tmp_path)
    fixture.label(drawing)
    return fixture, fixture.publish()


@pytest.mark.parametrize("release_name", RELEASES)
@pytest.mark.parametrize("format_name", sorted(exporters()))
def test_the_check_and_the_gate_agree_for_every_format(
    tmp_path: Path, format_name: str, release_name: str
) -> None:
    fixture, release_id = _release(tmp_path, RELEASES[release_name])
    plugin = exporters()[format_name]
    report = fixture.releases.check_export(release_id, plugin)
    refused_dest = tmp_path / "refused"

    refused_whole = format_name in WRITING_NO_LABEL[release_name]
    assert writes_no_label(report) is refused_whole
    if refused_whole:
        # No consent accepts an export of no labels: the gate refuses with or without it.
        for allow_lossy in (False, True):
            with pytest.raises(ExportSourceUnreadable, match=WRITES_NO_LABEL) as refusal:
                fixture.releases.export(release_id, plugin, refused_dest, allow_lossy=allow_lossy)
            assert str(refusal.value) == report.refusal
        assert not refused_dest.exists()
        assert not report.consent_required
        fixture.close()
        return
    try:
        fixture.releases.export(release_id, plugin, refused_dest)
    except LossyExportNotConsented as refusal:
        refused = True
        assert refusal.compatibility == report
        assert not refused_dest.exists() or not any(refused_dest.iterdir())
    else:
        refused = False

    assert report.refusal is None
    assert report.consent_required is refused
    assert report.consent_required == (plugin.lossy or not report.compatible)
    if refused:
        consented = tmp_path / "consented"
        fixture.releases.export(release_id, plugin, consented, allow_lossy=True)
        assert any(consented.iterdir())
    fixture.close()


def test_a_declared_lossy_format_over_a_clean_release_is_compatible_and_asks(
    tmp_path: Path,
) -> None:
    fixture, release_id = _release(tmp_path, BOXES_ONLY)
    report = fixture.releases.check_export(release_id, exporters()["cvat-images"])
    fixture.close()

    assert report.compatible
    assert report.excluded_annotations == 0 and report.degraded_annotations == 0
    assert report.format_is_lossy and report.consent_required


def test_a_lossless_declared_format_that_drops_a_geometry_asks(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path, DRAWING)
    report = fixture.releases.check_export(release_id, exporters()["coco"])
    fixture.close()

    assert not report.format_is_lossy
    assert not report.compatible and report.consent_required


def test_a_lossless_declared_format_over_a_clean_release_does_not_ask(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path, BOXES_ONLY)
    report = fixture.releases.check_export(release_id, exporters()["coco"])
    fixture.close()

    assert report.compatible and not report.consent_required


def test_the_check_names_the_refusal_an_obb_release_meets_at_a_detect_target(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, classes=(SHIP,))
    ship = Annotation(
        asset_id=uuid4(),
        label_class="ship",
        schema_version=1,
        geometry=ROTATED,
        provenance="human",
    )
    fixture.label({0: [ship]})
    release_id = fixture.publish()
    plugin, target = exporters()["ultralytics"], _target("yolo11")

    report = fixture.releases.check_export(release_id, plugin, target=target)
    for allow_lossy in (False, True):
        with pytest.raises(ExportSourceUnreadable) as refusal:
            fixture.releases.export(
                release_id, plugin, tmp_path / "out", allow_lossy=allow_lossy, target=target
            )
        assert str(refusal.value) == report.refusal
    fixture.close()

    assert report.refusal is not None and WRITES_NO_LABEL in report.refusal
    assert not report.consent_required and not report.compatible
    (row,) = report.classes
    assert row.status is ClassExportStatus.DROPPED
    assert row.reason == "ultralytics cannot place an obb and drops it"
