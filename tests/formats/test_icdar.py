"""The ``icdar2015`` format: a text region's four corners, its transcription and ``###``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.media import write_image
from tests.formats.test_ultralytics import IMAGE_SIZE, Fixture
from tests.formats.test_yolo_obb import annotation

from visionset.formats.icdar import IcdarExporter, IcdarImporter
from visionset.formats.registry import exporters, importers
from visionset.kernel import ExportSourceUnreadable, ImportSourceUnreadable
from visionset.kernel.domain import (
    AssetProgress,
    Attribute,
    BboxGeometry,
    ClassExportStatus,
    ExportFacet,
    GeometryType,
    ImportConsent,
    ImportLossKind,
    LabelClass,
    ObbGeometry,
    PolygonGeometry,
    SplitRecipe,
    TargetFamily,
    TextSpec,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    ImportService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    WorkspaceService,
)

WORD = LabelClass(
    name="word",
    geometries=(GeometryType.BBOX, GeometryType.OBB, GeometryType.POLYGON),
    attributes=(
        Attribute(name="text", kind="string"),
        Attribute(name="legible", kind="boolean"),
        Attribute(name="order", kind="number"),
    ),
    text=TextSpec(transcription="text", legibility="legible", reading_order="order"),
)
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))

QUAD = PolygonGeometry(points=[(10.0, 8.0), (40.0, 12.0), (38.0, 30.0), (9.0, 26.0)])
FAN = PolygonGeometry(points=[(4.0, 6.0), (20.0, 2.5), (36.0, 6.0), (30.0, 20.0), (10.0, 20.0)])


def _word(geometry: Any, **attributes: Any) -> Any:
    return annotation("word", geometry, **attributes)


def _export(fixture: Fixture, dest: Path, *, split: SplitRecipe | None = None) -> Path:
    fixture.releases.export(fixture.publish(split=split), IcdarExporter(), dest, allow_lossy=True)
    return dest


def _gt_lines(root: Path) -> list[str]:
    return [
        line
        for path in sorted(root.glob("*/gt/gt_*.txt"))
        for line in path.read_text(encoding="utf-8").split("\n")
        if line
    ]


def _independent_parse(line: str) -> tuple[list[int], str]:
    fields = line.split(",", 8)
    assert len(fields) == 9
    return [int(value) for value in fields[:8]], fields[8]


def test_the_exporter_and_importer_are_discovered_under_one_name() -> None:
    assert isinstance(exporters()["icdar2015"], IcdarExporter)
    assert isinstance(importers()["icdar2015"], IcdarImporter)


def test_it_declares_that_it_writes_text_and_nothing_else() -> None:
    exporter = IcdarExporter()
    assert exporter.writes_text and exporter.text_only and exporter.lossy
    assert exporter.supported_geometries == {
        GeometryType.BBOX,
        GeometryType.OBB,
        GeometryType.POLYGON,
    }
    assert exporter.degraded_geometries == set()
    assert ExportFacet.TRANSCRIPTION not in exporter.loses
    (target,) = exporter.targets
    assert (target.name, target.family) == ("icdar2015", TargetFamily.OTHER)


def test_an_independent_reader_finds_every_region_string_and_unreadable_mark(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path, images=2, classes=(WORD,))
    fixture.label(
        {
            0: [
                _word(BboxGeometry(x=2, y=3, width=20, height=10), text="STOP"),
                _word(ObbGeometry(cx=30, cy=20, width=20, height=10, angle=0.0), text="a, b, c"),
                _word(QUAD, text="  spaced  "),
                _word(FAN, text="curved"),
                _word(BboxGeometry(x=1, y=1, width=5, height=5), legible=False),
                _word(BboxGeometry(x=6, y=6, width=5, height=5), text="", legible=True),
                _word(BboxGeometry(x=7, y=7, width=5, height=5), text="x", legible=False),
                _word(BboxGeometry(x=2.5, y=3.5, width=4, height=4), text="half"),
            ]
        }
    )
    out = _export(fixture, tmp_path / "out")
    fixture.close()

    pictures = sorted((out / "train" / "images").iterdir())
    files = sorted((out / "train" / "gt").iterdir())
    assert len(pictures) == len(files) == 2
    assert {path.name for path in files} == {f"gt_{path.stem}.txt" for path in pictures}
    parsed = [_independent_parse(line) for line in _gt_lines(out)]
    assert sorted(parsed) == sorted(
        [
            ([2, 3, 22, 3, 22, 13, 2, 13], "STOP"),
            ([20, 15, 40, 15, 40, 25, 20, 25], "a, b, c"),
            ([10, 8, 40, 12, 38, 30, 9, 26], "  spaced  "),
            ([4, 3, 36, 3, 36, 20, 4, 20], "curved"),
            ([1, 1, 6, 1, 6, 6, 1, 6], "###"),
            ([6, 6, 11, 6, 11, 11, 6, 11], ""),
            ([7, 7, 12, 7, 12, 12, 7, 12], "###"),
            ([3, 4, 7, 4, 7, 8, 3, 8], "half"),
        ]
    )


def test_the_split_lays_out_a_ground_truth_file_per_picture(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=6, classes=(WORD,))
    fixture.label({0: [_word(QUAD, text="one")]})
    out = _export(fixture, tmp_path / "out", split=SplitRecipe(train=0.5, val=0.25, test=0.25))
    fixture.close()

    for fold in ("train", "val", "test"):
        pictures = sorted(path.stem for path in (out / fold / "images").iterdir())
        labels = sorted(path.stem.removeprefix("gt_") for path in (out / fold / "gt").iterdir())
        assert pictures and pictures == labels
    assert len(_gt_lines(out)) == 1


def test_a_region_the_format_cannot_say_truthfully_refuses_the_export(tmp_path: Path) -> None:
    for case0, (attributes, wording) in enumerate(
        [
            ({"text": "###"}, "reserves"),
            ({"text": "two\nlines"}, "line break"),
            ({"text": "carriage\rreturn"}, "line break"),
            ({"text": "separator here"}, "line break"),
            ({}, "no transcription and is not marked unreadable"),
            ({"legible": True}, "no transcription and is not marked unreadable"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = Fixture(case_dir, images=1, classes=(WORD,))
        fixture.label({0: [_word(QUAD, **attributes)]})
        with pytest.raises(ExportSourceUnreadable, match=wording):
            _export(fixture, case_dir / "out")
        fixture.close()


def test_a_class_without_a_text_designation_is_dropped_and_reported(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD, SIGN))
    fixture.label(
        {
            0: [
                _word(QUAD, text="keep"),
                annotation("sign", BboxGeometry(x=1, y=1, width=8, height=8)),
            ]
        }
    )
    report = fixture.releases.export(
        fixture.publish(), IcdarExporter(), tmp_path / "out", allow_lossy=True
    ).compatibility
    fixture.close()

    by_class = {one.label_class: one for one in report.classes if one.annotations}
    assert by_class["sign"].status is ClassExportStatus.DROPPED
    assert "designates none" in (by_class["sign"].reason or "")
    assert by_class["word"].status is ClassExportStatus.SUPPORTED
    assert report.excluded_annotations == 1
    assert [_independent_parse(line)[1] for line in _gt_lines(tmp_path / "out")] == ["keep"]


def test_the_report_asks_consent_and_carries_the_transcription(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD,))
    fixture.label(
        {
            0: [
                _word(BboxGeometry(x=1, y=1, width=8, height=8), text="kept", legible=False),
                _word(BboxGeometry(x=11, y=1, width=8, height=8), text="read"),
            ]
        }
    )
    report = fixture.releases.check_export(fixture.publish(), IcdarExporter())
    fixture.close()

    assert report.compatible and report.consent_required
    assert ExportFacet.TRANSCRIPTION not in report.uncarried
    assert ExportFacet.ATTRIBUTES in report.uncarried
    assert any("replaces" in note for note in report.format_notes)


def test_only_a_polygon_of_another_count_than_four_is_degraded(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD,))
    fixture.label({0: [_word(QUAD, text="a"), _word(FAN, text="b")]})
    report = fixture.releases.check_export(fixture.publish(), IcdarExporter())
    fixture.close()

    assert report.degraded_annotations == 1
    rows = {one.status: one for one in report.classes if one.annotations}
    assert rows[ClassExportStatus.DEGRADED].annotations == 1
    assert rows[ClassExportStatus.SUPPORTED].annotations == 1


def test_attributes_are_lost_only_beside_a_region_that_holds_another(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD,))
    fixture.label({0: [_word(QUAD, text="a", legible=True)]})
    clean = fixture.releases.check_export(fixture.publish(), IcdarExporter())
    fixture.close()
    ordered = Fixture(tmp_path / "ordered", images=1, classes=(WORD,))
    ordered.label({0: [_word(QUAD, text="a", legible=True, order=2)]})
    held = ordered.releases.check_export(ordered.publish(), IcdarExporter())
    ordered.close()

    assert clean.uncarried == () and not clean.consent_required
    assert held.uncarried == (ExportFacet.ATTRIBUTES,) and held.consent_required


def test_an_imported_dataset_exports_with_no_loss_and_the_same_bytes(tmp_path: Path) -> None:
    gt = "10,8,40,12,38,30,9,26,Hello, World\n61,1,65,2,66,9,61,8,###\n"
    source = _source(tmp_path, {"gt/gt_a.txt": gt}, pictures=["images/a.png"])
    workspace = WorkspaceService.init(tmp_path / "copy")
    created = ProjectService(workspace).create("copy")
    run = ImportService(workspace).commit(
        created.id, IcdarImporter(), source, consent=ImportConsent()
    )
    batch_id = run.batch_id
    assert batch_id is not None
    batches, jobs = BatchService(workspace), JobService(workspace)
    batches.start(batch_id)
    for job in batches.jobs(batch_id):
        jobs.start(job.id)
        for asset_id, progress in jobs.get(job.id).progress.items():
            if progress is not AssetProgress.ANNOTATED:
                jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
        jobs.complete(job.id)
    batches.complete(batch_id)
    DatasetService(workspace).promote(batch_id)
    releases = ReleaseService(workspace)
    release_id = releases.publish(ProjectService(workspace).get_dataset(created.id).id, "v1").id
    report = releases.check_export(release_id, IcdarExporter())
    out = tmp_path / "out"
    releases.export(release_id, IcdarExporter(), out)
    workspace.close()

    assert report.compatible and not report.consent_required
    assert report.uncarried == (ExportFacet.PROVENANCE,) and report.degraded_annotations == 0
    assert sorted(_gt_lines(out)) == sorted(gt.splitlines())


def test_the_check_names_regions_still_to_be_read(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=1, classes=(WORD,))
    fixture.label({0: [_word(QUAD)]})
    report = fixture.releases.check_export(fixture.publish(), IcdarExporter())
    fixture.close()

    assert any("await a transcription" in note for note in report.format_notes)


def test_the_check_refuses_what_the_export_refuses(tmp_path: Path) -> None:
    for case0, attributes in enumerate(
        [
            {},
            {"text": "###"},
            {"text": "a\nb"},
            {"text": "a\u2028b"},
            {"text": "ok"},
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = Fixture(case_dir, images=1, classes=(WORD,))
        fixture.label({0: [_word(QUAD, **attributes)]})
        release_id = fixture.publish()
        report = fixture.releases.check_export(release_id, IcdarExporter())
        try:
            fixture.releases.export(release_id, IcdarExporter(), case_dir / "out", allow_lossy=True)
            raised = None
        except ExportSourceUnreadable as refusal:
            raised = str(refusal)
        fixture.close()

        assert report.refusal == raised
        assert (raised is None) == (attributes == {"text": "ok"})
        assert not report.consent_required or raised is None


def _read_back(
    tmp_path: Path, source: Path
) -> tuple[list[tuple[str, list[tuple[float, float]], dict[str, Any]]], Any]:
    workspace = WorkspaceService.init(tmp_path / "copy")
    created = ProjectService(workspace).create("copy")
    imports = ImportService(workspace)
    plan = imports.inspect(created.id, IcdarImporter(), source)
    imports.commit(created.id, IcdarImporter(), source, consent=ImportConsent())
    with workspace.unit_of_work() as uow:
        labels = [
            (label.label_class, label.geometry.points, dict(label.attributes))
            for asset in uow.assets.list(created.id)
            for label in uow.annotations.list(asset.id)
        ]
    schema = SchemaService(workspace).get_active(created.id)
    workspace.close()
    return labels, (plan, schema)


def test_an_export_reads_back_as_the_same_regions_strings_and_unreadable_marks(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path / "origin", images=1, classes=(WORD,))
    fixture.label(
        {
            0: [
                _word(QUAD, text="Hello, World"),
                _word(BboxGeometry(x=2, y=3, width=20, height=10), text=""),
                _word(BboxGeometry(x=1, y=1, width=5, height=5), legible=False),
            ]
        }
    )
    out = _export(fixture, tmp_path / "out")
    fixture.close()

    labels, (plan, schema) = _read_back(tmp_path, out)

    assert sorted(labels, key=lambda one: one[1]) == sorted(
        [
            (
                "word",
                [(10.0, 8.0), (40.0, 12.0), (38.0, 30.0), (9.0, 26.0)],
                {"text": "Hello, World", "legible": True},
            ),
            (
                "word",
                [(2.0, 3.0), (22.0, 3.0), (22.0, 13.0), (2.0, 13.0)],
                {"text": "", "legible": True},
            ),
            ("word", [(1.0, 1.0), (6.0, 1.0), (6.0, 6.0), (1.0, 6.0)], {"legible": False}),
        ],
        key=lambda one: one[1],
    )
    (word,) = schema.classes
    assert word.text == TextSpec(transcription="text", legibility="legible")
    assert plan.dataset.losses == ()


def _source(tmp_path: Path, files: dict[str, bytes | str], *, pictures: list[str]) -> Path:
    root = tmp_path / "source"
    for name in pictures:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        write_image(target, size=IMAGE_SIZE, seed=len(name))
    for name, body in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
    return root


def test_the_competitions_own_layout_a_byte_order_mark_and_crlf_are_read(tmp_path: Path) -> None:
    gt = "﻿37,11,46,11,46,13,37,13,Genaxis Theatre\r\n61,1,5,2,6,9,1,8,###\r\n"
    source = _source(
        tmp_path,
        {"ch4_training_localization_transcription_gt/gt_img_1.txt": gt},
        pictures=["ch4_training_images/img_1.png"],
    )

    labels, _ = _read_back(tmp_path, source)

    assert sorted(
        (points[0], attributes.get("text"), attributes["legible"])
        for _, points, attributes in labels
    ) == [((37.0, 11.0), "Genaxis Theatre", True), ((61.0, 1.0), None, False)]


def test_a_quadrilateral_is_kept_as_written_and_never_fitted_to_a_rectangle(
    tmp_path: Path,
) -> None:
    source = _source(
        tmp_path,
        {"gt/gt_a.txt": "10,8,40,12,38,30,9,26,skew\n10,10,30,30,30,10,10,30,crossed\n"},
        pictures=["images/a.png"],
    )

    labels, _ = _read_back(tmp_path, source)

    assert [points for _, points, _ in labels] == [
        [(10.0, 8.0), (40.0, 12.0), (38.0, 30.0), (9.0, 26.0)],
        [(10.0, 10.0), (30.0, 30.0), (30.0, 10.0), (10.0, 30.0)],
    ]


def test_rows_it_cannot_read_are_lost_and_counted(tmp_path: Path) -> None:
    gt = (
        "10,10,30,10,30,20,10,20,fine\n"
        "1,2,3,4,5,6,7,not-a-row\n"
        "a,b,c,d,e,f,g,h,letters\n"
        "5,5,5,5,5,5,5,5,flat\n"
        "10.1,33.3,20.3,33.3,30.7,33.3,15.9,33.3,level\n"
        "900,900,950,900,950,950,900,950,outside\n"
    )
    source = _source(
        tmp_path,
        {"gt/gt_a.txt": gt, "gt/gt_orphan.txt": "10,10,30,10,30,20,10,20,x\n"},
        pictures=["images/a.png", "images/b.png"],
    )

    plan = IcdarImporter().read(source)

    (kept,) = (image for image in plan.images if image.labels)
    assert [label.attributes["text"] for label in kept.labels] == ["fine"]
    losses = {(one.kind, one.reason): one.count for one in plan.losses}
    assert losses[(ImportLossKind.LABEL, "its row is not four corners and a transcription")] == 1
    assert losses[(ImportLossKind.LABEL, "its coordinates are not finite numbers")] == 1
    assert losses[(ImportLossKind.LABEL, "its four corners enclose no area")] == 2
    assert losses[(ImportLossKind.LABEL, "it lies wholly outside its picture")] == 1
    assert losses[(ImportLossKind.LABEL, "a ground-truth file with no picture")] == 1


def test_a_source_with_no_pictures_is_refused(tmp_path: Path) -> None:
    source = _source(tmp_path, {"gt/gt_a.txt": "1,2,3,4,5,6,7,8,x\n"}, pictures=[])
    with pytest.raises(ImportSourceUnreadable, match="no pictures"):
        IcdarImporter().read(source)
