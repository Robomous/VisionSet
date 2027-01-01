"""COCO panoptic: segments in and out, every refusal and loss, and the pixel-exact round trip."""

from __future__ import annotations

import json
import random
from collections import Counter
from collections.abc import Callable, Sequence
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.fixtures.media import write_image
from tests.formats.test_ultralytics import CLASSES, IMAGE_SIZE, Fixture, _box

from visionset.formats.coco_panoptic import (
    ISTHING,
    CocoPanopticExporter,
    CocoPanopticImporter,
    read_segment_map,
    rgb_of,
)
from visionset.formats.registry import exporters, importers
from visionset.kernel import AugmentationIncompatible, ImportSourceUnreadable
from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    AugmentOp,
    AugmentStep,
    ClassSelection,
    GeometryType,
    ImportConsent,
    ImportLossKind,
    LabelClass,
    Manifest,
    ManifestAnnotation,
    ManifestAsset,
    MaskGeometry,
    PolygonGeometry,
    RecipeRefusal,
    RecipeSpec,
    ResizeStep,
    ResizeStrategy,
    SplitRecipe,
    Verdict,
    mask_area,
    mask_enclosing_box,
    mask_flipped_vertically,
    mask_from_rows,
    mask_mirrored,
    mask_rotated_once,
    mask_rows,
    rasterize_polygon,
    rasterize_rings,
    split_class_map,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import Exporter, Importer
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    ImportService,
    JobService,
    ProjectService,
    ReleaseService,
    WorkspaceService,
)
from visionset.preprocessing import registry as preprocessing_registry

WIDTH, HEIGHT = 8, 6

#: Every asset in the train fold, the one fold variants are drawn for.
ALL_TRAIN = SplitRecipe(train=1.0, val=0.0, test=0.0)

#: Row-major segment ids: sky (7) and road (1) are stuff, road holding a hole that car 300
#: fills; car 70000 is a second car, its id in the blue channel; person 5 is a crowd; 0 is void.
MAP = [
    [7, 7, 7, 7, 7, 7, 7, 7],
    [1, 1, 1, 1, 1, 0, 0, 1],
    [1, 300, 300, 1, 1, 0, 0, 1],
    [1, 300, 300, 1, 70000, 70000, 5, 5],
    [1, 1, 1, 1, 70000, 70000, 5, 5],
    [1, 1, 1, 1, 1, 1, 1, 1],
]
FLAT = [value for row in MAP for value in row]
CATEGORIES = [
    {"id": 1, "name": "car", "supercategory": "car", "isthing": 1},
    {"id": 2, "name": "person", "supercategory": "person", "isthing": 1},
    {"id": 3, "name": "road", "supercategory": "road", "isthing": 0},
    {"id": 4, "name": "sky", "supercategory": "sky", "isthing": 0},
]
SEGMENTS = [
    {"id": 1, "category_id": 3, "iscrowd": 0},
    {"id": 7, "category_id": 4, "iscrowd": 0},
    {"id": 300, "category_id": 1, "iscrowd": 0},
    {"id": 70000, "category_id": 1, "iscrowd": 0},
    {"id": 5, "category_id": 2, "iscrowd": 1},
]
CLASS_OF = {1: "road", 7: "sky", 300: "car", 70000: "car", 5: "person"}


def _png(path: Path, values: list[int], size: tuple[int, int] = (WIDTH, HEIGHT)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = b"".join(bytes((v & 0xFF, v >> 8 & 0xFF, v >> 16 & 0xFF)) for v in values)
    Image.frombytes("RGB", size, rgb).save(path, format="PNG")


def _document(**changes: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "info": {},
        "images": [{"id": 139, "file_name": "a.png", "width": WIDTH, "height": HEIGHT}],
        "annotations": [
            {"image_id": 139, "file_name": "a.png", "segments_info": [dict(s) for s in SEGMENTS]}
        ],
        "categories": [dict(c) for c in CATEGORIES],
    }
    document.update(changes)
    return document


def _source(
    tmp_path: Path, document: dict[str, Any] | None = None, values: list[int] = FLAT
) -> Path:
    """The layout COCO itself ships: annotations/panoptic_val2017.json, its PNG directory
    beside it, and the pictures under val2017/."""
    src = tmp_path / "src"
    (src / "annotations").mkdir(parents=True)
    (src / "annotations" / "panoptic_val2017.json").write_text(
        json.dumps(document or _document()), encoding="utf-8"
    )
    write_image(src / "val2017" / "a.png", size=(WIDTH, HEIGHT))
    _png(src / "annotations" / "panoptic_val2017" / "a.png", values)
    return src


def _losses(src: Path) -> set[tuple[ImportLossKind, str, int]]:
    return {(one.kind, one.subject, one.count) for one in CocoPanopticImporter().read(src).losses}


def test_both_plugins_are_discovered_and_declare_what_they_write() -> None:
    exporter, importer = exporters()["coco-panoptic"], importers()["coco-panoptic"]
    assert isinstance(exporter, CocoPanopticExporter) and isinstance(exporter, Exporter)
    assert isinstance(importer, CocoPanopticImporter) and isinstance(importer, Importer)
    assert exporter.supported_geometries == {GeometryType.MASK}
    assert exporter.degraded_geometries == {GeometryType.POLYGON}
    assert exporter.lossy is True


# --- import ---------------------------------------------------------------------------


def test_each_segment_is_one_mask_of_its_category_with_stuff_crowd_and_void_reported(
    tmp_path: Path,
) -> None:
    dataset = CocoPanopticImporter().read(_source(tmp_path))

    (image,) = dataset.images
    assert (str(image.path), image.width, image.height) == ("val2017/a.png", WIDTH, HEIGHT)
    masks = split_class_map(FLAT, height=HEIGHT, width=WIDTH, ignore={0})
    assert [(label.class_name, label.geometry) for label in image.labels] == [
        (CLASS_OF[one["id"]], masks[one["id"]]) for one in SEGMENTS
    ]
    assert [(one.name, one.geometries) for one in dataset.classes] == [
        (name, (GeometryType.MASK,)) for name in ("car", "person", "road", "sky")
    ]
    assert {(one.kind, one.subject, one.count) for one in dataset.losses} == {
        (ImportLossKind.LABEL, "void", 1),
        (ImportLossKind.ATTRIBUTE, "person", 1),
        (ImportLossKind.ATTRIBUTE, "road", 1),
        (ImportLossKind.ATTRIBUTE, "sky", 1),
    }


def test_the_road_keeps_its_hole_and_the_car_in_it_owns_those_pixels(tmp_path: Path) -> None:
    (image,) = CocoPanopticImporter().read(_source(tmp_path)).images
    road, _, car, *_ = (label.geometry for label in image.labels)
    assert isinstance(road, MaskGeometry) and isinstance(car, MaskGeometry)

    assert mask_area(road) == FLAT.count(1)
    assert mask_area(car) == 4
    box = mask_enclosing_box(road)
    assert box is not None and (box.x, box.y, box.width, box.height) == (0, 1, 8, 5)


def test_an_unknown_category_is_a_label_loss_and_its_pixels_stay_unlabelled(
    tmp_path: Path,
) -> None:
    segments = [dict(one) for one in SEGMENTS]
    segments[4]["category_id"] = 99
    document = _document()
    document["annotations"][0]["segments_info"] = segments
    dataset = CocoPanopticImporter().read(_source(tmp_path, document))

    (image,) = dataset.images
    assert [label.class_name for label in image.labels] == ["road", "sky", "car", "car"]
    assert (ImportLossKind.LABEL, "segment", 1) in {
        (one.kind, one.subject, one.count) for one in dataset.losses
    }


def test_fields_with_no_home_are_attribute_losses(tmp_path: Path) -> None:
    categories = [
        {**CATEGORIES[0], "supercategory": "vehicle", "color": [220, 20, 60], "note": "x"},
        *CATEGORIES[1:],
    ]
    document = _document(categories=categories)
    document["annotations"][0]["segments_info"][2]["score"] = 0.9
    reasons = {
        one.reason
        for one in CocoPanopticImporter().read(_source(tmp_path, document)).losses
        if one.subject == "car"
    }

    assert reasons == {
        "its supercategory is not imported; a class has no parent",
        "its colour is not imported",
        "category field 'note' is not imported",
        "segment field 'score' is not imported",
    }


def test_a_segment_map_not_the_size_of_its_picture_is_a_label_loss(tmp_path: Path) -> None:
    document = _document(
        images=[{"id": 139, "file_name": "a.png", "width": WIDTH + 1, "height": HEIGHT}]
    )
    dataset = CocoPanopticImporter().read(_source(tmp_path, document))

    (image,) = dataset.images
    assert image.labels == () and (image.width, image.height) == (WIDTH + 1, HEIGHT)
    ((kind, reason),) = [
        (one.kind, one.reason)
        for one in dataset.losses
        if one.subject == "annotations/panoptic_val2017/a.png"
    ]
    assert kind is ImportLossKind.LABEL and "8 by 6 and its picture 9 by 6" in reason


def test_a_picture_with_no_annotation_is_imported_unlabelled(tmp_path: Path) -> None:
    images = [
        {"id": 139, "file_name": "a.png", "width": WIDTH, "height": HEIGHT},
        {"id": 140, "file_name": "b.png", "width": WIDTH, "height": HEIGHT},
    ]
    dataset = CocoPanopticImporter().read(_source(tmp_path, _document(images=images)))

    assert {str(one.path): len(one.labels) for one in dataset.images} == {
        "val2017/a.png": 5,
        "val2017/b.png": 0,
    }


def _without(document: dict[str, Any], segment_id: int) -> dict[str, Any]:
    document["annotations"][0]["segments_info"] = [
        one for one in document["annotations"][0]["segments_info"] if one["id"] != segment_id
    ]
    return document


def _with_segment(document: dict[str, Any], segment: dict[str, Any]) -> dict[str, Any]:
    document["annotations"][0]["segments_info"].append(segment)
    return document


def test_contradictory_or_malformed_metadata_is_refused(tmp_path: Path) -> None:
    for case0, (document, match) in enumerate(
        [
            (_without(_document(), 300), r"holds segment ids \[300\] that segments_info"),
            (
                _with_segment(_document(), {"id": 9, "category_id": 1}),
                r"lists segment ids \[9\] that PNG 'annotations/panoptic_val2017/a.png' does not",
            ),
            (_with_segment(_document(), {"id": 300, "category_id": 1}), "segment id 300 twice"),
            (_with_segment(_document(), {"id": 0, "category_id": 1}), "0 being void"),
            (
                _document(categories=[*CATEGORIES, {"id": 1, "name": "bus"}]),
                "category id 1 repeats",
            ),
            (
                _document(
                    images=[
                        {"id": 139, "file_name": "a.png", "width": WIDTH, "height": HEIGHT},
                        {"id": 139, "file_name": "b.png", "width": WIDTH, "height": HEIGHT},
                    ]
                ),
                "image id 139 repeats",
            ),
            (
                _document(annotations=[{"image_id": 1, "file_name": "a.png", "segments_info": []}]),
                "names image id 1, which its images do not list",
            ),
            (
                _document(
                    annotations=[
                        {"image_id": 139, "file_name": "a.png", "segments_info": SEGMENTS},
                        {"image_id": 139, "file_name": "a.png", "segments_info": SEGMENTS},
                    ]
                ),
                "has two annotations",
            ),
            (
                _document(
                    annotations=[{"image_id": 139, "file_name": "gone.png", "segments_info": []}]
                ),
                "names the segment PNG 'annotations/panoptic_val2017/gone.png', which the source",
            ),
            (
                _document(
                    annotations=[{"image_id": 139, "file_name": "../a.png", "segments_info": []}]
                ),
                "leaves the source directory",
            ),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        with pytest.raises(ImportSourceUnreadable, match=match):
            CocoPanopticImporter().read(_source(case_dir, document))


def test_a_segment_map_that_is_not_an_rgb_png_is_refused(tmp_path: Path) -> None:
    src = _source(tmp_path)
    png = src / "annotations" / "panoptic_val2017" / "a.png"
    Image.new("L", (WIDTH, HEIGHT)).save(png, format="PNG")
    with pytest.raises(ImportSourceUnreadable, match="is a L PNG; a panoptic segment map is RGB"):
        CocoPanopticImporter().read(src)

    png.write_bytes(b"not a png at all")
    with pytest.raises(ImportSourceUnreadable, match="is not readable"):
        CocoPanopticImporter().read(src)


def test_a_source_with_no_panoptic_json_is_refused_and_coco_instances_are_not_read(
    tmp_path: Path,
) -> None:
    src = tmp_path / "src"
    (src / "annotations").mkdir(parents=True)
    (src / "annotations" / "instances_val2017.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ImportSourceUnreadable, match=r"holds no panoptic_\*\.json"):
        CocoPanopticImporter().read(src)


def test_the_written_encoding_is_the_one_read_across_all_three_channels(tmp_path: Path) -> None:
    ids = [0, 1, 255, 256, 300, 65_535, 65_536, 70_000, 256**3 - 1]
    png = tmp_path / "map.png"
    Image.frombytes("RGB", (len(ids), 1), rgb_of(ids)).save(png, format="PNG")

    assert rgb_of([70_000]) == bytes((70_000 % 256, 70_000 // 256 % 256, 70_000 // 65_536))
    assert read_segment_map(png, "map.png") == (len(ids), 1, ids)


# --- export and the round trip ------------------------------------------------------

ROAD = LabelClass(name="road", geometries=(GeometryType.MASK,))
CAR = LabelClass(name="car", geometries=(GeometryType.MASK, GeometryType.POLYGON))
SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
W, H = IMAGE_SIZE
HOLED = rasterize_rings(
    [
        [(4.0, 4.0), (24.0, 4.0), (24.0, 24.0), (4.0, 24.0)],
        [(8.0, 8.0), (20.0, 8.0), (20.0, 20.0), (8.0, 20.0)],
        [(40.0, 30.0), (60.0, 30.0), (60.0, 44.0), (40.0, 44.0)],
    ],
    height=H,
    width=W,
)
ISLAND = rasterize_rings(
    [[(10.0, 10.0), (18.0, 10.0), (18.0, 18.0), (10.0, 18.0)]], height=H, width=W
)
TRIANGLE = PolygonGeometry(points=[(30.0, 2.0), (44.0, 2.0), (30.0, 20.0)])
# No pixel centre lies on its edges, so the raster of its flip is the flip of its raster.
WEDGE = PolygonGeometry(points=[(30.0, 2.0), (45.0, 2.0), (30.0, 20.0)])


def _annotation(name: str, geometry: Any) -> Annotation:
    return Annotation(
        asset_id=uuid4(), label_class=name, schema_version=1, geometry=geometry, provenance="human"
    )


def _stored(workspace: WorkspaceService, project_id: UUID) -> dict[str, Counter[tuple[str, str]]]:
    """Each asset's labels as a panoptic map holds them: polygons rasterized, boxes gone."""
    with workspace.unit_of_work() as uow:
        return {
            asset.content_hash: Counter(
                (label.label_class, _as_mask(label.geometry).model_dump_json())
                for label in uow.annotations.list(asset.id)
                if isinstance(label.geometry, MaskGeometry | PolygonGeometry)
            )
            for asset in uow.assets.list(project_id)
        }


def _as_mask(geometry: MaskGeometry | PolygonGeometry) -> MaskGeometry:
    if isinstance(geometry, PolygonGeometry):
        return rasterize_polygon(geometry, height=H, width=W)
    return geometry


def _segments_by_picture(src: Path) -> dict[bytes, Counter[tuple[str, str]]]:
    """Each picture's bytes, and the class and pixels of each segment it holds."""
    dataset = CocoPanopticImporter().read(src)
    return {
        (src / image.path).read_bytes(): Counter(
            (label.class_name, label.geometry.model_dump_json()) for label in image.labels
        )
        for image in dataset.images
    }


@pytest.fixture
def exported(tmp_path: Path) -> tuple[Path, dict[str, Counter[tuple[str, str]]]]:
    fixture = Fixture(tmp_path / "origin", classes=(*CLASSES, ROAD, CAR))
    fixture.label(
        {
            0: [
                _annotation("road", HOLED),
                _annotation("car", ISLAND),
                _annotation("car", TRIANGLE),
                _box(x=1, y=1, width=4, height=4),
            ],
            1: [_annotation("car", HOLED)],
        }
    )
    dest = tmp_path / "exported"
    fixture.releases.export(fixture.publish(), CocoPanopticExporter(), dest, allow_lossy=True)
    original = _stored(fixture.workspace, fixture.project.id)
    fixture.close()
    return dest, original


def test_the_export_writes_categories_segments_and_an_rgb_png_per_picture(
    exported: tuple[Path, Any],
) -> None:
    dest, _ = exported
    document = json.loads((dest / "annotations" / "panoptic_train.json").read_text("utf-8"))

    assert document["categories"] == [
        {"id": index, "name": name, "supercategory": name, "isthing": ISTHING}
        for index, name in enumerate(("lane", "road", "car"), start=1)
    ]
    assert [image["id"] for image in document["images"]] == [1, 2, 3]
    assert [one["image_id"] for one in document["annotations"]] == [1, 2, 3]
    for image, annotation in zip(document["images"], document["annotations"], strict=True):
        assert (dest / "images" / "train" / image["file_name"]).is_file()
        png = dest / "annotations" / "panoptic_train" / annotation["file_name"]
        with Image.open(png) as opened:
            assert (opened.format, opened.mode, opened.size) == ("PNG", "RGB", (W, H))
        width, height, values = read_segment_map(png, png.name)
        segments = annotation["segments_info"]
        assert [one["id"] for one in segments] == list(range(1, len(segments) + 1))
        assert set(values) - {0} == {one["id"] for one in segments}
        for segment in segments:
            pixels = [i for i, value in enumerate(values) if value == segment["id"]]
            xs, ys = [i % width for i in pixels], [i // width for i in pixels]
            assert segment["area"] == len(pixels)
            assert segment["bbox"] == [
                min(xs),
                min(ys),
                max(xs) - min(xs) + 1,
                max(ys) - min(ys) + 1,
            ]
            assert segment["iscrowd"] == 0
        assert height == H
    assert sorted(len(one["segments_info"]) for one in document["annotations"]) == [0, 1, 3]


def test_the_export_reimports_with_every_pixel_owned_by_the_same_class(
    tmp_path: Path, exported: tuple[Path, dict[str, Counter[tuple[str, str]]]]
) -> None:
    dest, expected = exported

    workspace = WorkspaceService.init(tmp_path / "copy")
    project = ProjectService(workspace).create("copy")
    imports = ImportService(workspace)
    consent = ImportConsent(kinds=frozenset({ImportLossKind.LABEL}))
    plan = imports.inspect(project.id, CocoPanopticImporter(), dest)
    imports.commit(project.id, CocoPanopticImporter(), dest, consent=consent)

    assert {(one.kind, one.subject) for one in plan.losses} == {(ImportLossKind.LABEL, "void")}
    assert _stored(workspace, project.id) == expected
    workspace.close()


def test_import_export_reimport_preserves_segment_classes_and_pixels(tmp_path: Path) -> None:
    src = _source(tmp_path)
    workspace = WorkspaceService.init(tmp_path / "ws")
    try:
        projects = ProjectService(workspace)
        project = projects.create("panoptic")
        consent = ImportConsent(kinds=frozenset({ImportLossKind.LABEL, ImportLossKind.ATTRIBUTE}))
        run = ImportService(workspace).commit(
            project.id, CocoPanopticImporter(), src, consent=consent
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
        release = releases.publish(projects.get_dataset(project.id).id, "v1")
        out = tmp_path / "out"
        releases.export(release.id, CocoPanopticExporter(), out, allow_lossy=True)
    finally:
        workspace.close()

    assert _segments_by_picture(out) == _segments_by_picture(src)
    (annotation,) = json.loads((out / "annotations" / "panoptic_train.json").read_text("utf-8"))[
        "annotations"
    ]
    assert len(annotation["segments_info"]) == len(SEGMENTS)


class _CountingExporter(CocoPanopticExporter):
    asked = 0

    def refusal_in(self, manifest: Manifest) -> str | None:
        self.asked += 1
        return super().refusal_in(manifest)


@pytest.mark.parametrize("second", [HOLED, TRIANGLE])
def test_two_overlapping_segments_refuse_the_export_naming_both(
    tmp_path: Path, second: MaskGeometry | PolygonGeometry
) -> None:
    fixture = Fixture(tmp_path / "origin", images=1, classes=(ROAD, CAR))
    first = HOLED if second is HOLED else rasterize_polygon(TRIANGLE, height=H, width=W)
    fixture.label({0: [_annotation("road", first), _annotation("car", second)]})
    release_id = fixture.publish()
    manifest = fixture.releases.manifest(release_id)
    road, car = (one.id for one in manifest.assets[0].annotations)
    exporter = _CountingExporter()

    report = fixture.releases.check_export(release_id, exporter)
    for allow_lossy in (False, True):
        with pytest.raises(ExportSourceUnreadable, match="claim the same pixels") as refusal:
            fixture.releases.export(release_id, exporter, tmp_path / "out", allow_lossy=allow_lossy)
        assert str(refusal.value) == report.refusal
    narrowed = fixture.releases.check_export(
        release_id, exporter, class_selection=ClassSelection.of(exclude=("road",))
    )
    fixture.close()

    assert not report.consent_required
    assert narrowed.refusal is None
    assert exporter.asked == 2, "one pass per question, however often it is asked"
    message = report.refusal or ""
    assert message.startswith("1 image(s) cannot be written")
    assert str(manifest.assets[0].asset_id) in message
    assert str(road) in message and str(car) in message


def test_two_polygons_that_share_an_edge_export_as_two_segments(tmp_path: Path) -> None:
    # Calculated from its other end, this edge lands a rounding error across a pixel centre.
    left = PolygonGeometry(points=[(0, 2), (13, 2), (0, 15)])
    right = PolygonGeometry(points=[(W, 15), (0, 15), (13, 2), (W, 2)])
    fixture = Fixture(tmp_path / "origin", images=1, classes=(CAR,))
    fixture.label({0: [_annotation("car", left), _annotation("car", right)]})
    fixture.releases.export(
        fixture.publish(), CocoPanopticExporter(), tmp_path / "out", allow_lossy=True
    )
    fixture.close()

    (segments,) = _segments_by_picture(tmp_path / "out").values()
    assert segments == Counter(
        [("car", _as_mask(left).model_dump_json()), ("car", _as_mask(right).model_dump_json())]
    )


def _picture(
    *annotations: tuple[str, Any], size: tuple[int | None, int | None] = (W, H)
) -> ManifestAsset:
    return ManifestAsset(
        asset_id=uuid4(),
        content_hash=uuid4().hex * 2,
        uri="still.png",
        width=size[0],
        height=size[1],
        annotations=tuple(
            ManifestAnnotation(
                id=uuid4(),
                label_class=name,
                schema_version=1,
                geometry=geometry,
                provenance="human",
            )
            for name, geometry in annotations
        ),
    )


def test_the_check_refuses_exactly_what_the_export_refuses(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path / "origin", images=1, classes=(ROAD, CAR, SIGN))
    fixture.label({0: [_annotation("car", ISLAND)]})
    release_id = fixture.publish()
    release, clean = fixture.releases.get(release_id), fixture.releases.manifest(release_id)
    overlap = (("road", HOLED), ("car", HOLED))
    sliver = PolygonGeometry(points=[(5.6, 5.6), (5.9, 5.6), (5.9, 5.9)])
    small = rasterize_polygon(TRIANGLE, height=H, width=W - 1)

    for assets, count, wording in [
        ([_picture(("road", HOLED), ("car", ISLAND), ("car", TRIANGLE))], 0, ""),
        ([_picture(*overlap)], 1, "claim the same pixels"),
        ([_picture(("car", sliver))], 1, "covers no pixel"),
        ([_picture(("car", small))], 1, "not the size of its picture"),
        ([_picture(size=(None, None))], 1, "no recorded pixel size"),
        ([_picture(size=(40_000, H))], 1, "too large"),
        ([_picture(("bus", ISLAND))], 1, "'bus', which the release's schema does not declare"),
        ([_picture(("sign", TRIANGLE))], 1, "a polygon of class 'sign'"),
        ([_picture(*overlap) for _ in range(5)], 5, "; and 2 more. To export, remove each overlap"),
    ]:
        manifest = clean.model_copy(update={"assets": (*clean.assets, *assets)})
        said = CocoPanopticExporter().refusal_in(manifest)
        if not count:
            assert said is None
            continue
        assert said is not None and said.startswith(f"{count} image(s) ") and wording in said
        assert [str(one.asset_id) in said for one in assets] == [at < 3 for at in range(count)]
        with pytest.raises(ExportSourceUnreadable) as raised:
            CocoPanopticExporter().export(
                release,
                manifest,
                tmp_path / "out",
                content=fixture.workspace.blob_store.get,
                assignment=None,
            )
        assert str(raised.value) == said
    fixture.close()


def test_an_overlap_on_any_picture_refuses_before_the_writer_writes_anything(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path / "origin", images=2, classes=(ROAD, CAR))
    fixture.label(
        {
            0: [_annotation("road", HOLED)],
            1: [_annotation("road", HOLED), _annotation("car", HOLED)],
        }
    )
    release_id = fixture.publish()
    release = fixture.releases.get(release_id)
    manifest = fixture.releases.manifest(release_id)
    clean_first = sorted(manifest.assets, key=lambda asset: len(asset.annotations))
    dest = tmp_path / "out"
    dest.mkdir()

    with pytest.raises(ExportSourceUnreadable, match="claim the same pixels"):
        CocoPanopticExporter().export(
            release,
            manifest.model_copy(update={"assets": tuple(clean_first)}),
            dest,
            content=fixture.workspace.blob_store.get,
            assignment=None,
        )
    fixture.close()

    assert list(dest.iterdir()) == []


LABELLED = {
    "masks": lambda: [_annotation("road", HOLED), _annotation("car", ISLAND)],
    "polygons": lambda: [_annotation("car", WEDGE)],
    "mixed": lambda: [_annotation("road", HOLED), _annotation("car", WEDGE)],
}
CATEGORIES_OF = {"masks": [1, 2], "polygons": [2], "mixed": [1, 2]}


def _flipped_recipe(op: AugmentOp) -> RecipeSpec:
    return RecipeSpec(target=None, steps=(AugmentStep(op=op),), variants_per_asset=1)


Grid = tuple[tuple[Any, ...], ...]


def _grid(values: Sequence[Any], width: int) -> Grid:
    return tuple(tuple(values[y : y + width]) for y in range(0, len(values), width))


def _hflip(grid: Grid) -> Grid:
    return tuple(row[::-1] for row in grid)


def _vflip(grid: Grid) -> Grid:
    return grid[::-1]


def _quarter_turn(grid: Grid) -> Grid:
    """One counter-clockwise quarter turn, as ``rot90`` turns with ``y`` down."""
    return tuple(zip(*grid, strict=True))[::-1]


def _turns(grid: Grid) -> list[Grid]:
    turned = [_quarter_turn(grid)]
    while len(turned) < 3:
        turned.append(_quarter_turn(turned[-1]))
    return turned


def _flat(grid: Grid) -> list[Any]:
    return [value for row in grid for value in row]


def _same_segments(
    expected: Grid, expected_categories: dict[int, int], ids: Grid, categories: dict[int, int]
) -> bool:
    """Whether ``ids`` holds ``expected``'s segments pixel for pixel, each under its category.

    Segment ids number one picture's segments, so a variant may number them differently.
    """
    if len(expected) != len(ids) or len(expected[0]) != len(ids[0]):
        return False
    pairs = set(zip(_flat(expected), _flat(ids), strict=True))
    one_to_one = len(pairs) == len({one for one, _ in pairs}) == len({other for _, other in pairs})
    return one_to_one and all(
        expected_categories.get(one) == categories.get(other) for one, other in pairs
    )


def _maps(dest: Path) -> dict[str, tuple[Grid, Grid, dict[int, int]]]:
    """Each written picture's pixels, segment-id map and segment categories, by picture name."""
    document = json.loads((dest / "annotations" / "panoptic_train.json").read_text("utf-8"))
    names = {image["id"]: image["file_name"] for image in document["images"]}
    maps = {}
    for annotation in document["annotations"]:
        png = dest / "annotations" / "panoptic_train" / annotation["file_name"]
        width, _, values = read_segment_map(png, png.name)
        segments = annotation["segments_info"]
        assert set(values) - {0} == {one["id"] for one in segments}
        for segment in segments:
            assert segment["area"] == values.count(segment["id"])
        with Image.open(dest / "images" / "train" / names[annotation["image_id"]]) as opened:
            rgb = opened.convert("RGB")
            assert rgb.size == (width, len(values) // width)
            data = rgb.tobytes()
            picture = _grid([data[i : i + 3] for i in range(0, len(data), 3)], width)
        maps[annotation["file_name"]] = (
            picture,
            _grid(values, width),
            {one["id"]: one["category_id"] for one in segments},
        )
    return maps


@pytest.mark.parametrize("labelled", LABELLED)
@pytest.mark.parametrize(
    ("op", "moved"),
    [
        (AugmentOp.HFLIP, lambda grid: [_hflip(grid)]),
        (AugmentOp.VFLIP, lambda grid: [_vflip(grid)]),
        (AugmentOp.ROT90, _turns),
        (AugmentOp.BRIGHTNESS_CONTRAST, lambda grid: [grid]),
    ],
)
def test_an_allowed_step_writes_each_variant_s_segments_moved_with_its_picture(
    tmp_path: Path, op: AugmentOp, moved: Callable[[Grid], list[Grid]], labelled: str
) -> None:
    """Each segment keeps its id and category and lands where the picture's pixels land."""
    fixture = Fixture(tmp_path / "origin", images=1, classes=(ROAD, CAR))
    fixture.label({0: LABELLED[labelled]()})
    release_id = fixture.publish(split=ALL_TRAIN)
    dest = tmp_path / "out"
    fixture.releases.export(
        release_id,
        CocoPanopticExporter(),
        dest,
        allow_lossy=True,
        recipe=_flipped_recipe(op),
        drivers=preprocessing_registry.drivers(),
    )
    fixture.close()

    maps = _maps(dest)
    (base,) = [name for name in maps if "-aug" not in name]
    (variant,) = [name for name in maps if "-aug" in name]
    base_picture, base_ids, base_categories = maps[base]
    picture, ids, categories = maps[variant]

    (turn,) = [
        index
        for index, candidate in enumerate(moved(base_ids))
        if _same_segments(candidate, base_categories, ids, categories)
    ]
    assert (
        sorted(base_categories.values()) == sorted(categories.values()) == CATEGORIES_OF[labelled]
    )
    if op is AugmentOp.BRIGHTNESS_CONTRAST:
        assert picture != base_picture
        assert len(picture) == len(base_picture) and len(picture[0]) == len(base_picture[0])
    else:
        assert moved(base_picture)[turn] == picture


def test_a_flip_or_turn_moves_every_mask_pixel_exactly_where_the_picture_s_pixel_goes() -> None:
    for width, height in [
        (1, 1),
        (4, 4),
        (5, 3),
        (3, 8),
        (7, 6),
    ]:
        rng = random.Random(width * 100 + height)
        rows = [[rng.randint(0, 1) for _ in range(width)] for _ in range(height)]
        mask = mask_from_rows(rows)
        picture = Image.frombytes("L", (width, height), bytes(255 * v for row in rows for v in row))

        for move, transpose in [
            (mask_mirrored, Image.Transpose.FLIP_LEFT_RIGHT),
            (mask_flipped_vertically, Image.Transpose.FLIP_TOP_BOTTOM),
            (mask_rotated_once, Image.Transpose.ROTATE_90),
        ]:
            moved, turned = move(mask), picture.transpose(transpose)
            assert moved.size == (turned.height, turned.width)
            assert b"".join(mask_rows(moved)) == bytes(v // 255 for v in turned.tobytes())


# Shares TRIANGLE's slanted edge, which runs through the pixel centres (40.5, 6.5) and (33.5, 15.5).
COMPLEMENT = PolygonGeometry(points=[(44.0, 2.0), (44.0, 20.0), (30.0, 20.0)])

Points = list[tuple[float, float]]
_STEPS: dict[
    str, tuple[Callable[[Points, int, int], Points], Callable[[MaskGeometry], MaskGeometry]]
] = {
    "h": (lambda points, w, h: [(w - x, y) for x, y in points], mask_mirrored),
    "v": (lambda points, w, h: [(x, h - y) for x, y in points], mask_flipped_vertically),
    "r": (lambda points, w, h: [(y, w - x) for x, y in points], mask_rotated_once),
}


def _moved(polygon: PolygonGeometry, steps: str) -> tuple[PolygonGeometry, MaskGeometry]:
    """The polygon moved by ``steps``, and its original raster moved pixel for pixel alike."""
    points, mask, (w, h) = (
        list(polygon.points),
        rasterize_polygon(polygon, height=H, width=W),
        (W, H),
    )
    for step in steps:
        move_points, move_mask = _STEPS[step]
        points, mask = move_points(points, w, h), move_mask(mask)
        w, h = (h, w) if step == "r" else (w, h)
    return PolygonGeometry(points=points), mask


def _centre_on_boundary(polygon: PolygonGeometry, x: int, y: int) -> bool:
    px, py = Fraction(2 * x + 1, 2), Fraction(2 * y + 1, 2)
    ring = [(Fraction(a), Fraction(b)) for a, b in polygon.points]
    for (x0, y0), (x1, y1) in zip(ring, [*ring[1:], *ring[:1]], strict=True):
        cross = (x1 - x0) * (py - y0) - (y1 - y0) * (px - x0)
        if cross == 0 and min(x0, x1) <= px <= max(x0, x1) and min(y0, y1) <= py <= max(y0, y1):
            return True
    return False


def _lit(mask: MaskGeometry) -> set[tuple[int, int]]:
    return {(x, y) for y, row in enumerate(mask_rows(mask)) for x, value in enumerate(row) if value}


def test_a_moved_polygon_s_raster_differs_only_where_a_pixel_centre_sits_on_its_edge() -> None:
    """A centre on a left or top edge is lit, so a flip can move that tie to the other side.

    The difference stays on the boundary, never empties a segment, and two polygons sharing
    that edge still claim each tied pixel once between them.
    """
    for steps in [
        "h",
        "v",
        "r",
        "rr",
        "rrr",
    ]:
        drawn = {}
        for polygon in (TRIANGLE, COMPLEMENT):
            moved, expected = _moved(polygon, steps)
            height, width = expected.size
            raster = rasterize_polygon(moved, height=height, width=width)
            assert raster.size == expected.size and mask_area(raster) > 0
            changed = _lit(raster) ^ _lit(expected)
            assert all(_centre_on_boundary(moved, x, y) for x, y in changed)
            assert abs(mask_area(raster) - mask_area(expected)) <= len(changed)
            drawn[polygon is TRIANGLE] = (raster, changed)

        assert not _lit(drawn[True][0]) & _lit(drawn[False][0])
        if steps in {"h", "rr"}:
            assert drawn[True][1] and drawn[False][1]


def test_a_flip_that_ties_a_polygon_onto_a_mask_s_pixels_refuses_before_writing(
    tmp_path: Path,
) -> None:
    fixture = Fixture(tmp_path / "origin", images=1, classes=(ROAD, CAR))
    fixture.label(
        {
            0: [
                _annotation("road", rasterize_polygon(COMPLEMENT, height=H, width=W)),
                _annotation("car", TRIANGLE),
            ]
        }
    )
    release_id = fixture.publish(split=ALL_TRAIN)
    export = partial(
        fixture.releases.export,
        release_id,
        CocoPanopticExporter(),
        allow_lossy=True,
        drivers=preprocessing_registry.drivers(),
    )
    check = partial(
        fixture.releases.check_export,
        release_id,
        CocoPanopticExporter(),
        drivers=preprocessing_registry.drivers(),
    )
    export(tmp_path / "vflipped", recipe=_flipped_recipe(AugmentOp.VFLIP))
    assert check(recipe=_flipped_recipe(AugmentOp.VFLIP)).refusal is None
    dest = tmp_path / "hflipped"

    with pytest.raises(ExportSourceUnreadable, match="claim the same pixels") as refusal:
        export(dest, recipe=_flipped_recipe(AugmentOp.HFLIP))
    preflight = check(recipe=_flipped_recipe(AugmentOp.HFLIP))
    assessed = fixture.releases.assess_recipe(
        release_id,
        CocoPanopticExporter(),
        _flipped_recipe(AugmentOp.HFLIP),
        drivers=preprocessing_registry.drivers(),
    )
    fixture.close()

    assert preflight.refusal == str(refusal.value) and not preflight.consent_required
    assert assessed.refusal is not None and assessed.refusal.message == preflight.refusal
    assert "drop that step, or redraw the polygon as a mask" in str(refusal.value)
    assert "augmented" in str(refusal.value)
    assert not dest.exists() or list(dest.iterdir()) == []


def _refusal(attempt: Callable[[], object]) -> RecipeRefusal | None:
    try:
        attempt()
    except AugmentationIncompatible as refused:
        return RecipeRefusal(code=error_code(refused) or "", message=str(refused))
    return None


RESIZED = RecipeSpec(
    target=None, steps=(ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=64, height=64),)
)


def test_preview_preflight_and_export_agree_on_what_a_panoptic_recipe_may_do(
    tmp_path: Path,
) -> None:
    """A step the panoptic row refuses is refused alike by all three, before a file is written.

    A polygon is written as a rasterized segment, so it is judged as one, as a mask is.
    """
    for case0, labelled in enumerate(LABELLED):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        fixture = Fixture(case_dir / "origin", images=1, classes=(ROAD, CAR))
        fixture.label({0: LABELLED[labelled]()})
        release_id = fixture.publish(split=ALL_TRAIN)
        exporter, drivers = CocoPanopticExporter(), preprocessing_registry.drivers()
        verdicts = {}
        for name, recipe in (
            ("hflip", _flipped_recipe(AugmentOp.HFLIP)),
            ("rotate", _flipped_recipe(AugmentOp.ROTATE)),
            ("resize", RESIZED),
        ):
            preview = fixture.releases.assess_recipe(release_id, exporter, recipe, drivers=drivers)
            assert preview.resolution == fixture.releases.recipe_compatibility(
                release_id, exporter, recipe, drivers=drivers
            )
            dest = case_dir / name
            dest.mkdir()
            preflight = fixture.releases.check_export(
                release_id, exporter, recipe=recipe, drivers=drivers
            )
            unconsented = (
                _refusal(
                    partial(
                        fixture.releases.export,
                        release_id,
                        exporter,
                        dest / "out",
                        recipe=recipe,
                        drivers=drivers,
                    )
                )
                if preview.refused
                else None
            )
            export = _refusal(
                partial(
                    fixture.releases.export,
                    release_id,
                    exporter,
                    dest / "out",
                    allow_lossy=True,
                    recipe=recipe,
                    drivers=drivers,
                )
            )
            assert export == preview.refusal
            if export is not None:
                assert unconsented == export
                assert preflight.refusal == export.message
                assert not preflight.consent_required
            else:
                assert preflight.refusal is None
                assert preflight.consent_required is (labelled != "masks")
            verdicts[name] = (
                {one.verdict for one in preview.resolution.entries},
                preview.refused,
                sorted(path.name for path in dest.iterdir()),
            )
        fixture.close()

        assert verdicts == {
            "hflip": ({Verdict.SUPPORTED}, False, ["out"]),
            "rotate": ({Verdict.REFUSED}, True, []),
            "resize": ({Verdict.REFUSED}, True, []),
        }


def test_the_report_degrades_polygons_and_drops_boxes(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path / "origin", classes=(*CLASSES, ROAD, CAR))
    fixture.label({0: [_annotation("car", TRIANGLE), _box(x=1, y=1, width=4, height=4)]})
    report = fixture.releases.check_export(fixture.publish(), CocoPanopticExporter())
    fixture.close()

    status = {(one.label_class, one.geometry): one.status.value for one in report.classes}
    assert status[("car", GeometryType.POLYGON)] == "degraded"
    assert status[("sign", GeometryType.BBOX)] == "dropped"
