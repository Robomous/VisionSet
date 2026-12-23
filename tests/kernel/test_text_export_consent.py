"""A transcription is written by one format, kept by two that prove it, asked about by the rest."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.exporting import writes_no_label
from tests.formats.test_icdar import SIGN, WORD
from tests.formats.test_ultralytics import Fixture
from tests.formats.test_yolo_obb import annotation

from visionset.formats.registry import exporters, importers
from visionset.kernel import ExportSourceUnreadable, LossyExportNotConsented
from visionset.kernel.domain import (
    BboxGeometry,
    ExportFacet,
    ImportConsent,
    ImportLossKind,
    ObbGeometry,
    PolygonGeometry,
)
from visionset.kernel.services import ImportService, ProjectService, SchemaService, WorkspaceService

CARRIERS = {"icdar2015"}
KEEPERS = {"coco", "cvat-images"}
STRINGS = ["Hello, World", "ünï \u2603 ok", ""]


def _release(tmp_path: Path, *, text: bool = True) -> tuple[Fixture, UUID]:
    fixture = Fixture(tmp_path, images=1, classes=(WORD, SIGN))
    attributes = {"text": "STOP"} if text else {}
    fixture.label(
        {
            0: [
                annotation("word", BboxGeometry(x=2, y=3, width=20, height=10), **attributes),
                annotation(
                    "word", ObbGeometry(cx=30, cy=20, width=20, height=10, angle=0.0), **attributes
                ),
                annotation(
                    "word",
                    PolygonGeometry(points=[(4.0, 6.0), (20.0, 2.0), (36.0, 6.0), (30.0, 20.0)]),
                    **attributes,
                ),
                annotation("sign", BboxGeometry(x=1, y=1, width=8, height=8)),
            ]
        }
    )
    return fixture, fixture.publish()


def test_the_formats_that_write_a_transcription_are_exactly_the_declared_ones() -> None:
    assert {
        name for name, plugin in exporters().items() if getattr(plugin, "writes_text", False)
    } == CARRIERS
    assert {
        name
        for name, plugin in exporters().items()
        if getattr(plugin, "keeps_text_attributes", False)
    } == KEEPERS


@pytest.mark.parametrize("format_name", sorted(KEEPERS))
def test_a_keeping_format_gives_the_string_and_legibility_back_but_not_the_designation(
    tmp_path: Path, format_name: str
) -> None:
    fixture = Fixture(tmp_path / "origin", images=1, classes=(WORD,))
    fixture.label(
        {
            0: [
                annotation(
                    "word",
                    BboxGeometry(x=2 + 20 * index, y=3, width=10, height=10),
                    text=text,
                    legible=bool(index % 2),
                )
                for index, text in enumerate(STRINGS)
            ]
        }
    )
    release_id = fixture.publish()
    plugin = exporters()[format_name]
    report = fixture.releases.check_export(release_id, plugin)
    out = tmp_path / "out"
    fixture.releases.export(release_id, plugin, out, allow_lossy=True)
    fixture.close()

    assert ExportFacet.TRANSCRIPTION not in report.uncarried
    assert any("text designation is not written" in note for note in report.format_notes)

    workspace = WorkspaceService.init(tmp_path / "copy")
    created = ProjectService(workspace).create("copy")
    ImportService(workspace).commit(
        created.id,
        importers()[format_name],
        out,
        consent=ImportConsent(kinds=frozenset(ImportLossKind)),
    )
    with workspace.unit_of_work() as uow:
        read = sorted(
            (label.geometry.x, label.attributes.get("text"), label.attributes.get("legible"))
            for asset in uow.assets.list(created.id)
            for label in uow.annotations.list(asset.id)
        )
    schema = SchemaService(workspace).get_active(created.id)
    workspace.close()

    assert read == [(2 + 20 * index, text, bool(index % 2)) for index, text in enumerate(STRINGS)]
    assert all(one.text is None for one in schema.classes)


def test_every_format_either_carries_the_transcription_or_asks_before_dropping_it(
    tmp_path: Path,
) -> None:
    fixture, release_id = _release(tmp_path)
    for format_name, plugin in exporters().items():
        report = fixture.releases.check_export(release_id, plugin)
        dest = tmp_path / format_name

        if format_name in CARRIERS | KEEPERS:
            assert ExportFacet.TRANSCRIPTION not in report.uncarried, format_name
        elif writes_no_label(report):
            assert report.refusal is not None, format_name
            with pytest.raises(ExportSourceUnreadable):
                fixture.releases.export(release_id, plugin, dest, allow_lossy=True)
        else:
            assert ExportFacet.TRANSCRIPTION in report.uncarried, format_name
            assert report.consent_required, format_name
            with pytest.raises(LossyExportNotConsented) as refusal:
                fixture.releases.export(release_id, plugin, dest)
            assert "transcription" in str(refusal.value), format_name
            assert refusal.value.compatibility == report, format_name
            assert not dest.exists() or not any(dest.iterdir()), format_name
    fixture.close()


def test_a_release_without_a_text_class_never_reports_the_transcription(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(SIGN,))
    fixture.label({0: [annotation("sign", BboxGeometry(x=1, y=1, width=8, height=8))]})
    release_id = fixture.publish()
    for format_name in set(exporters()) - CARRIERS - KEEPERS:
        report = fixture.releases.check_export(release_id, exporters()[format_name])
        assert ExportFacet.TRANSCRIPTION not in report.uncarried, format_name
    fixture.close()


def test_a_text_label_dropped_by_geometry_is_not_also_a_lost_transcription(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD,))
    fixture.label({0: [annotation("word", BboxGeometry(x=2, y=3, width=20, height=10), text="a")]})
    report = fixture.releases.check_export(fixture.publish(), exporters()["dota"])
    fixture.close()

    assert ExportFacet.TRANSCRIPTION not in report.uncarried
    assert report.excluded_annotations == 1


def test_a_consented_export_of_a_text_release_still_writes(tmp_path: Path) -> None:
    fixture, release_id = _release(tmp_path)
    fixture.releases.export(release_id, exporters()["coco"], tmp_path / "coco", allow_lossy=True)
    fixture.close()

    assert any((tmp_path / "coco").iterdir())
