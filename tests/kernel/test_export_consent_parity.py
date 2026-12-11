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
from visionset.kernel.domain import (
    Annotation,
    Attribute,
    ClassExportStatus,
    ClassificationGeometry,
    ExportFacet,
    GeometryType,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    ManifestObservation,
    ManifestOccurrence,
    ManifestSource,
    ManifestTrack,
    held_facets,
)

BOXES_ONLY: dict[int, list[Annotation]] = {
    0: [_box(x=8, y=6, width=20, height=22)],
    1: [_box(x=2, y=2, width=10, height=10)],
    2: [_box(x=1, y=1, width=8, height=8)],
}

RELEASES = {"mixed": DRAWING, "boxes-only": BOXES_ONLY}

_LANES = {"bdd100k-lane", "culane", "curvelanes", "openlane-2d", "tusimple"}
_NO_BOX = {
    "cvat-video",
    "dota",
    "icdar2015",
    "kitti",
    "mot",
    "yolo-obb",
    "depth-tiff",
    "kitti-depth",
    "yolo-depth",
}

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
    blanket = plugin.lossy and getattr(plugin, "loses", None) is None
    assert report.consent_required == (blanket or bool(report.uncarried) or not report.compatible)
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


def _ship(**fields: object) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class="ship",
        schema_version=1,
        geometry=ROTATED,
        provenance="human",
    ).model_copy(update=fields)


def _obb_release(tmp_path: Path, ship: Annotation, classes: tuple[LabelClass, ...] = (SHIP,)):
    fixture = Fixture(tmp_path, classes=classes)
    fixture.label({0: [ship]})
    plugin = exporters()["yolo-obb"]
    (target,) = (one for one in plugin.targets if one.name == "yolo11-obb")
    return fixture, fixture.publish(), plugin, target


def test_a_lossy_format_asks_nothing_of_a_release_it_carries_whole(tmp_path: Path) -> None:
    fixture, release_id, plugin, target = _obb_release(tmp_path, _ship())

    report = fixture.releases.check_export(release_id, plugin, target=target)
    result = fixture.releases.export(release_id, plugin, tmp_path / "out", target=target)
    fixture.close()

    assert report.format_is_lossy and report.compatible
    assert not report.consent_required and report.uncarried == ()
    assert result.compatibility == report


_FLAGGED = LabelClass(
    name="ship",
    geometries=(GeometryType.OBB,),
    attributes=(Attribute(name="moored", kind="boolean"),),
)


@pytest.mark.parametrize(
    ("fields", "uncarried"),
    [
        ({"attributes": {"moored": True}}, (ExportFacet.ATTRIBUTES,)),
        (
            {"attributes": {"moored": True}, "provenance": "import", "confidence": 0.5},
            (ExportFacet.ATTRIBUTES, ExportFacet.CONFIDENCE, ExportFacet.PROVENANCE),
        ),
    ],
)
def test_a_lossy_format_asks_for_what_the_release_holds_and_it_drops(
    tmp_path: Path, fields: dict[str, object], uncarried: tuple[ExportFacet, ...]
) -> None:
    fixture, release_id, plugin, target = _obb_release(tmp_path, _ship(**fields), (_FLAGGED,))

    report = fixture.releases.check_export(release_id, plugin, target=target)
    with pytest.raises(LossyExportNotConsented) as refusal:
        fixture.releases.export(release_id, plugin, tmp_path / "refused", target=target)
    fixture.releases.export(
        release_id, plugin, tmp_path / "consented", allow_lossy=True, target=target
    )
    fixture.close()

    assert report.compatible and report.consent_required
    assert report.uncarried == uncarried
    assert refusal.value.compatibility == report  # type: ignore[attr-defined]
    assert "would not be written" in str(refusal.value)
    assert not (tmp_path / "refused").exists()


@pytest.mark.parametrize(
    ("fields", "uncarried"),
    [
        ({"provenance": "import"}, (ExportFacet.PROVENANCE,)),
        (
            {"provenance": "model", "model_ref": "yolo11n@sha256:abc", "confidence": 0.9},
            (ExportFacet.CONFIDENCE, ExportFacet.PROVENANCE),
        ),
    ],
)
def test_metadata_a_lossy_format_omits_is_reported_and_asks_nothing(
    tmp_path: Path, fields: dict[str, object], uncarried: tuple[ExportFacet, ...]
) -> None:
    fixture, release_id, plugin, target = _obb_release(tmp_path, _ship(**fields), (_FLAGGED,))

    report = fixture.releases.check_export(release_id, plugin, target=target)
    result = fixture.releases.export(release_id, plugin, tmp_path / "out", target=target)
    fixture.close()

    assert report.compatible and not report.consent_required
    assert report.uncarried == uncarried
    assert result.compatibility.uncarried == uncarried


def test_a_lossy_format_naming_nothing_it_loses_still_asks_every_time(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path, BOXES_ONLY)
    plugin = exporters()["cvat-images"]
    report = fixture.releases.check_export(release_id, plugin)
    fixture.close()

    assert getattr(plugin, "loses", None) is None
    assert report.compatible and report.consent_required and report.uncarried == ()


def test_a_class_tree_counts_the_untagged_pictures_it_leaves_out(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path, {0: [_tag("weather")], 1: [_tag("weather")]})
    plugin = exporters()["ultralytics"]

    report = fixture.releases.check_export(release_id, plugin)
    with pytest.raises(LossyExportNotConsented):
        fixture.releases.export(release_id, plugin, tmp_path / "out")
    fixture.close()

    assert report.untagged_assets == 1
    assert not report.compatible and report.consent_required


def test_a_class_tree_of_every_picture_asks_nothing(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path, {i: [_tag("weather")] for i in range(3)})
    plugin = exporters()["ultralytics"]

    report = fixture.releases.check_export(release_id, plugin)
    fixture.releases.export(release_id, plugin, tmp_path / "out")
    fixture.close()

    assert report.untagged_assets == 0
    assert report.compatible and not report.consent_required


def _tag(label_class: str) -> Annotation:
    return Annotation(
        asset_id=uuid4(),
        label_class=label_class,
        schema_version=1,
        geometry=ClassificationGeometry(),
        provenance="human",
    )


def _manifest_asset(**fields: object) -> ManifestAsset:
    return ManifestAsset(asset_id=uuid4(), content_hash="0" * 64, uri="a.png", **fields)


def _label(geometry: object, label_class: str = "ship") -> ManifestAnnotation:
    return ManifestAnnotation(
        id=uuid4(),
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


def test_the_facets_a_manifest_holds_beyond_its_labels() -> None:
    plain = _label(ROTATED)
    grouped = _manifest_asset(annotations=(plain,), group_label="scene-1")
    assert held_facets(Manifest(schema_version=1, assets=(grouped,)), frozenset({plain.id})) == {
        ExportFacet.GROUPS
    }

    face = LabelClass(
        name="face",
        geometries=(GeometryType.KEYPOINTS,),
        keypoints=KeypointSpec(names=("left", "right")),
    )
    points = _label(KeypointsGeometry(points=[(1.0, 1.0), (2.0, 2.0)]), "face")
    named = Manifest(
        schema_version=1, classes=(face,), assets=(_manifest_asset(annotations=(points,)),)
    )
    assert held_facets(named, frozenset({points.id})) == {ExportFacet.KEYPOINT_NAMES}
    assert held_facets(named, frozenset()) == frozenset()

    source_id = uuid4()
    asset = _manifest_asset(annotations=(plain,))
    sequenced = Manifest(
        schema_version=1,
        assets=(asset,),
        sources=(
            ManifestSource(
                source_id=source_id,
                occurrences=(
                    ManifestOccurrence(position=0, timestamp=None, asset_id=asset.asset_id),
                ),
            ),
        ),
        tracks=(
            ManifestTrack(
                id=uuid4(),
                source_id=source_id,
                label_class="ship",
                observations=(
                    ManifestObservation(
                        position=0, timestamp=None, asset_id=asset.asset_id, annotation_id=plain.id
                    ),
                ),
            ),
        ),
    )
    assert held_facets(sequenced, frozenset({plain.id})) == {
        ExportFacet.SEQUENCES,
        ExportFacet.TRACKS,
    }
    assert held_facets(sequenced, frozenset()) == {ExportFacet.SEQUENCES}
