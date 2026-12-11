"""Does the trainer this dialect exists for load what we wrote?

Everything in ``test_ultralytics.py`` is this repository checking its own
arithmetic against its own expectations. That cannot answer the one question
that matters: ultralytics finds label files by string-substituting ``/images/``
for ``/labels/`` in an image path, resolves ``path`` on its own terms, requires
both a ``train`` and a ``val`` key, and reads a classify dataset off a
directory tree — contracts nothing in this codebase can restate without
eventually being wrong about one of them.

So this exports one fixture release per derived task — detect, segment,
classify, pose, depth — loads each with the real library, and asserts the class map and the
label counts it found are the manifest's, or for depth the metres it reads. No weights, no
training.

**Skips locally, fails in CI**, the rule every optional-binary check here follows:
a silently skipped round trip looks exactly like a passing one. CI installs the
``yolo`` dependency group and sets ``VISIONSET_REQUIRE_ULTRALYTICS=1``.

**This module deliberately imports nothing from ``tests.``, and that is not
style.** The ``ultralytics`` wheel ships a top-level ``tests`` package — with an
``__init__.py`` and a ``conftest.py`` of its own — which installs into
site-packages and **shadows this repository's namespace-package ``tests/``**. A
regular package wins over a namespace portion wherever it is found on the path,
so no ordering fixes it: in an environment holding ultralytics, ``import
tests.formats`` resolves ultralytics' ``tests`` and raises. That is why the CI job
runs *this file* rather than the suite, why the ``yolo`` group is not in ``dev``,
and why the fixture below is duplication rather than an import. Do not "clean it
up".

**The descriptor has no ``path`` key, so it resolves against its own directory.**
``check_det_dataset`` keeps an explicit relative ``path`` as it is when it
exists, and ``.`` always exists, so ``path: .`` resolved against the loader's
working directory (#1670). Without the key it uses the yaml's parent. Every load
below therefore passes an absolute yaml path from an unrelated working directory.
"""

from __future__ import annotations

import os
from array import array
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image

from visionset.formats.depth import YoloDepthExporter
from visionset.formats.dota import DotaExporter
from visionset.formats.ultralytics import DATA_FILENAME, UltralyticsExporter
from visionset.kernel.domain import (
    Annotation,
    BboxGeometry,
    ClassificationGeometry,
    DepthOrigin,
    DepthRaster,
    GeometryType,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    Manifest,
    ObbGeometry,
    PolygonGeometry,
    SplitRecipe,
    VertexVisibility,
    obb_corners,
)
from visionset.kernel.ports import Exporter
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    DepthService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    SourceService,
    WorkspaceService,
)

ULTRALYTICS_REQUIRED_ENV = "VISIONSET_REQUIRE_ULTRALYTICS"

ULTRALYTICS_MISSING_HINT = (
    "ultralytics is not installed; run `uv sync --group yolo` to include it. "
    "It brings torch, and its wheel shadows this repository's `tests` package, "
    "so it is deliberately not in the default dev group."
)

#: The same three classes ``test_ultralytics.py`` uses, in the same authored order.
#:
#: Duplicated rather than imported — see the module docstring. The order is the
#: point: this asserts ultralytics reads back the schema's order and not the
#: alphabet's.
CLASSES = (
    LabelClass(name="sign", geometries=(GeometryType.BBOX,)),
    LabelClass(name="lane", geometries=(GeometryType.POLYGON,)),
    LabelClass(name="weather", geometries=(GeometryType.CLASSIFICATION_TAG,)),
)

#: The pose fixture's classes: the three above and one keypoints class after them,
#: so the class index a pose row starts with is not zero.
POSE_CLASSES = (
    *CLASSES,
    LabelClass(
        name="face",
        geometries=(GeometryType.KEYPOINTS,),
        keypoints=KeypointSpec(names=("left_eye", "right_eye", "nose")),
    ),
)

IMAGE_SIZE = (64, 48)

Drawing = Callable[[int, UUID], list[Annotation]]
Depths = Callable[[int, str], DepthRaster | None]


def require_ultralytics() -> None:
    """Skip locally, fail in CI — the ``require_local_inference`` rule, one subsystem over."""
    try:
        import ultralytics  # noqa: F401
    except ImportError:
        if os.environ.get(ULTRALYTICS_REQUIRED_ENV) == "1":
            raise RuntimeError(
                f"{ULTRALYTICS_MISSING_HINT} "
                f"({ULTRALYTICS_REQUIRED_ENV}=1 is set, so a missing library is an "
                f"error, not a skip.)"
            ) from None
        pytest.skip(ULTRALYTICS_MISSING_HINT, allow_module_level=True)


require_ultralytics()

from ultralytics.data.utils import (  # noqa: E402
    check_cls_dataset,
    check_det_dataset,
    img2label_paths,
)


def _export(
    tmp_path: Path,
    drawing: Drawing,
    classes: tuple[LabelClass, ...] = CLASSES,
    exporter: Exporter | None = None,
    depths: Depths | None = None,
) -> tuple[Path, Manifest]:
    """A four-image release with a split, labelled by ``drawing``, written out.

    Built through the real services rather than from a hand-made ``Manifest``,
    because what is under test includes the class order and the folds, and both
    are properties of what the kernel froze.
    """
    root = tmp_path / "ws"
    workspace = WorkspaceService.init(root)
    try:
        projects = ProjectService(workspace)
        project = projects.create("road-signs")
        SchemaService(workspace).create_version(project.id, list(classes))

        incoming = tmp_path / "incoming"
        incoming.mkdir()
        for index in range(4):
            Image.new("RGB", IMAGE_SIZE, (index * 40, 80, 160)).save(
                incoming / f"still-{index}.png"
            )
        source = SourceService(workspace).register_images(project.id, incoming)
        run = IngestService(workspace).ingest(source.id, batch_name="first")
        assert run.failed == 0
        batch_id = run.batch_id
        assert batch_id is not None

        batches = BatchService(workspace)
        jobs = JobService(workspace)
        batches.approve(batch_id)
        (job,) = batches.jobs(batch_id)
        batches.start(batch_id)
        jobs.start(job.id)
        for position, asset in enumerate(batches.assets(batch_id)):
            AnnotationService(workspace).add(job.id, drawing(position, asset.id))
        jobs.complete(job.id)
        batches.complete(batch_id)
        DatasetService(workspace).promote(batch_id)
        if depths is not None:
            for position, asset in enumerate(batches.assets(batch_id)):
                raster = depths(position, asset.content_hash)
                if raster is None:
                    continue
                if position % 2:
                    DepthService(workspace).attach_estimate(
                        project.id, asset.id, raster, source="model"
                    )
                else:
                    DepthService(workspace).attach(
                        project.id, asset.id, raster, origin=DepthOrigin.MEASURED
                    )

        releases = ReleaseService(workspace)
        release = releases.publish(
            projects.get_dataset(project.id).id,
            "v1",
            split=SplitRecipe(train=0.5, val=0.25, test=0.25, seed=3),
        )
        out = tmp_path / "out"
        releases.export(release.id, exporter or UltralyticsExporter(), out, allow_lossy=True)
        return out, releases.manifest(release.id)
    finally:
        workspace.close()


def _annotation(asset_id: UUID, label_class: str, geometry: object) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,  # type: ignore[arg-type]
        provenance="human",
    )


def _boxes(position: int, asset_id: UUID) -> list[Annotation]:
    return [_annotation(asset_id, "sign", BboxGeometry(x=8.0, y=12.0, width=16.0, height=24.0))]


def _boxes_and_polygons(position: int, asset_id: UUID) -> list[Annotation]:
    lane = PolygonGeometry(points=[(8.0, 12.0), (24.0, 12.0), (16.0, 36.0)])
    return [*_boxes(position, asset_id), _annotation(asset_id, "lane", lane)]


def _faces(position: int, asset_id: UUID) -> list[Annotation]:
    face = KeypointsGeometry(
        points=[(16.0, 12.0), (40.0, 40.0), (32.0, 36.0)],
        visibility=(
            VertexVisibility.VISIBLE,
            VertexVisibility.UNLABELED,
            VertexVisibility.OCCLUDED,
        ),
    )
    return [_annotation(asset_id, "face", face)]


def _tags(position: int, asset_id: UUID) -> list[Annotation]:
    return [_annotation(asset_id, "weather", ClassificationGeometry())]


def _manifest_counts(manifest: Manifest, *kinds: type) -> Counter[str]:
    return Counter(
        annotation.label_class
        for asset in manifest.assets
        for annotation in asset.annotations
        if isinstance(annotation.geometry, kinds)
    )


def _label_counts(loaded: dict[str, object]) -> Counter[str]:
    """Every label row under every fold, by the class name ultralytics maps its index to."""
    names = loaded["names"]
    assert isinstance(names, dict)
    found: Counter[str] = Counter()
    for fold in ("train", "val", "test"):
        images = sorted(Path(str(loaded[fold])).iterdir())
        for label in img2label_paths([str(path) for path in images]):
            assert Path(label).is_file(), label
            for line in Path(label).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    found[names[int(line.split()[0])]] += 1
    return found


# --- detect and segment --------------------------------------------------------


@pytest.mark.parametrize(
    ("drawing", "columns"),
    [(_boxes, {5}), (_boxes_and_polygons, {7, 9})],
    ids=["detect", "segment"],
)
def test_ultralytics_loads_the_export_and_reads_back_the_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, drawing: Drawing, columns: set[int]
) -> None:
    """``check_det_dataset`` is what a training run does before it starts.

    It resolves ``path``, requires ``train`` and ``val``, checks the validation
    images exist and normalizes ``names`` — the set of mistakes a format plugin
    makes and its own tests cannot see. The class map is asserted by index, so
    this is the schema's *order* and not merely the set of names; the label
    counts are read off the files the trainer would read.
    """
    exported, manifest = _export(tmp_path, drawing)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    loaded = check_det_dataset(str(exported / DATA_FILENAME), autodownload=False)

    assert loaded["nc"] == len(CLASSES)
    assert [loaded["names"][index] for index in range(len(CLASSES))] == [
        declared.name for declared in CLASSES
    ]
    for fold in ("train", "val", "test"):
        resolved = Path(str(loaded[fold]))
        assert resolved.is_dir(), fold
        assert any(resolved.iterdir()), fold

    assert _label_counts(loaded) == _manifest_counts(manifest, BboxGeometry, PolygonGeometry)
    widths = {
        len(line.split())
        for fold in ("train", "val", "test")
        for label in img2label_paths([str(p) for p in Path(str(loaded[fold])).iterdir()])
        for line in Path(label).read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    assert widths == columns


def test_ultralytics_loads_the_export_after_it_is_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exported, _ = _export(tmp_path, _boxes)
    moved = tmp_path / "a moved copy" / "renamed"
    moved.parent.mkdir()
    exported.rename(moved)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    loaded = check_det_dataset(str(moved / DATA_FILENAME), autodownload=False)

    for fold in ("train", "val", "test"):
        assert Path(str(loaded[fold])).parent.parent == moved.resolve()


# --- classify ------------------------------------------------------------------


def test_ultralytics_reads_the_class_tree_a_tags_only_release_becomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``check_cls_dataset`` reads a directory, never a yaml.

    The class list comes off the ``train`` subdirectories, which the tree
    names alphabetically — so the *set* of classes is asserted against the
    schema's tag-capable classes, and the count of images under each against
    the manifest's tags.
    """
    exported, manifest = _export(tmp_path, _tags)
    monkeypatch.chdir(exported)

    loaded = check_cls_dataset(exported)

    tag_capable = {
        declared.name
        for declared in CLASSES
        if GeometryType.CLASSIFICATION_TAG in declared.geometries
    }
    assert set(loaded["names"].values()) == tag_capable
    assert loaded["nc"] == len(tag_capable)
    written: Counter[str] = Counter()
    for fold in ("train", "val", "test"):
        for class_dir in Path(str(loaded[fold])).iterdir():
            written[class_dir.name] += sum(1 for _ in class_dir.iterdir())
    assert written == _manifest_counts(manifest, ClassificationGeometry)


# --- pose ----------------------------------------------------------------------


def test_ultralytics_reads_the_pose_rows_a_keypoints_release_becomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``YOLODataset`` with ``task="pose"`` verifies every row against ``kpt_shape``.

    It refuses a row of the wrong length or a coordinate outside ``[0, 1]`` and
    reads the visibility column, so what it hands a trainer is the class index,
    the points in order and their visibility, all read by the library itself.
    """
    import numpy as np
    from ultralytics.data.dataset import YOLODataset

    exported, manifest = _export(tmp_path, _faces, POSE_CLASSES)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    loaded = check_det_dataset(str(exported / DATA_FILENAME), autodownload=False)

    assert list(loaded["kpt_shape"]) == [3, 3]
    assert [loaded["names"][index] for index in range(len(POSE_CLASSES))] == [
        declared.name for declared in POSE_CLASSES
    ]
    rows = 0
    for fold in ("train", "val", "test"):
        dataset = YOLODataset(
            img_path=str(loaded[fold]), data=loaded, task="pose", augment=False, imgsz=64
        )
        for label in dataset.labels:
            assert label["cls"].ravel().tolist() == [3.0]
            (keypoints,) = label["keypoints"]
            assert keypoints[:, 2].tolist() == [2.0, 0.0, 1.0]
            np.testing.assert_allclose(
                keypoints[:, :2], [[0.25, 0.25], [0.0, 0.0], [0.5, 0.75]], atol=1e-6
            )
            rows += 1
    assert rows == sum(_manifest_counts(manifest, KeypointsGeometry).values()) == 4


# --- DOTA ----------------------------------------------------------------------

#: The categories ``convert_dota_to_yolo_obb`` maps, in its index order. A class the
#: converter does not know raises ``KeyError`` there, so the fixture uses two of these.
DOTA_CATEGORIES = (
    "plane", "ship", "storage-tank", "baseball-diamond", "tennis-court", "basketball-court",
    "ground-track-field", "harbor", "bridge", "large-vehicle", "small-vehicle", "helicopter",
    "roundabout", "soccer-ball-field", "swimming-pool", "container-crane", "airport", "helipad",
)  # fmt: skip

OBB_CLASSES = (
    LabelClass(name="small vehicle", geometries=(GeometryType.OBB,)),
    LabelClass(name="ship", geometries=(GeometryType.OBB,)),
)


def _rotated(position: int, asset_id: UUID) -> list[Annotation]:
    angle = 0.2 + 0.3 * position
    return [
        _annotation(
            asset_id,
            "small vehicle",
            ObbGeometry(cx=20.0, cy=18.0, width=18.0, height=8.0, angle=angle),
        ),
        _annotation(
            asset_id, "ship", ObbGeometry(cx=44.0, cy=30.0, width=14.0, height=10.0, angle=-angle)
        ),
    ]


def test_ultralytics_converts_the_dota_export_into_the_rotated_boxes_it_was_built_from(
    tmp_path: Path,
) -> None:
    """``convert_dota_to_yolo_obb`` is ultralytics' own reader of the DOTA layout.

    It reads ``labelTxt`` rows by DOTA's category names, normalizes the eight
    corner values by the picture's size and writes YOLO OBB rows. The export's
    folds are copied into the tree it expects - ``images/<fold>`` and
    ``labels/<fold>_original`` - without parsing anything, and every row it writes
    must be one of the release's rectangles: the class through the converter's
    own category table, the corners as a set, since DOTA does not fix where a
    ring starts. The class name with a space checks the hyphen DOTA spells it with.
    """
    exported, manifest = _export(tmp_path, _rotated, OBB_CLASSES, DotaExporter())
    root = tmp_path / "DOTA"
    folds = ("train", "val")
    for fold in folds:
        (root / "images").mkdir(parents=True, exist_ok=True)
        (exported / fold / "images").rename(root / "images" / fold)
        (root / "labels").mkdir(exist_ok=True)
        (exported / fold / "labelTxt").rename(root / "labels" / f"{fold}_original")

    from ultralytics.data.converter import convert_dota_to_yolo_obb

    convert_dota_to_yolo_obb(str(root))

    def corners(values: list[float]) -> list[tuple[float, float]]:
        return sorted((values[i], values[i + 1]) for i in range(0, 8, 2))

    written = {
        (fold, path.stem): sorted(
            (DOTA_CATEGORIES[int(row.split()[0])], corners([float(v) for v in row.split()[1:]]))
            for row in path.read_text(encoding="utf-8").splitlines()
        )
        for fold in folds
        for path in (root / "labels" / fold).glob("*.txt")
    }
    expected = {}
    for asset in manifest.assets:
        assert asset.width is not None and asset.height is not None
        rows = []
        for annotation in asset.annotations:
            assert isinstance(annotation.geometry, ObbGeometry)
            points = [
                value
                for x, y in obb_corners(annotation.geometry)
                for value in (x / asset.width, y / asset.height)
            ]
            rows.append((annotation.label_class.replace(" ", "-"), corners(points)))
        expected[asset.content_hash] = sorted(rows)
    assert written, "the converter wrote no labels"
    for (_fold, stem), rows in written.items():
        assert [name for name, _ in rows] == [name for name, _ in expected[stem]], stem
        assert [v for _, ring in rows for point in ring for v in point] == pytest.approx(
            [v for _, ring in expected[stem] for point in ring for v in point], abs=1e-5
        ), stem


# --- depth ---------------------------------------------------------------------


def _depth(position: int) -> DepthRaster | None:
    """Three maps, the last picture bare; a NaN pixel and a far one in each."""
    if position == 3:
        return None
    width, height = IMAGE_SIZE
    values = [
        0.5 + position + 0.001 * ((x * 31 + y * 17) % 1000)
        for y in range(height)
        for x in range(width)
    ]
    values[5] = float("nan")
    values[7] = 123.456789
    return DepthRaster.of(width, height, values)


def test_ultralytics_reads_the_depth_export_as_the_stored_metres(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``DepthDataset`` is what the YOLO26 depth trainer loads its targets through.

    It pairs ``images/<fold>/<stem>`` with ``depth/<fold>/<stem>.npy`` by path
    substitution and reads the NPY as float metres, NaN as its own ``0``. Each map
    it loads must be the stored ``float32`` metres bit for bit, the bare picture
    must be skipped as one with no map, and the dataset yaml must resolve from an
    unrelated working directory.
    """
    stored: dict[str, DepthRaster | None] = {}

    def depths(position: int, content_hash: str) -> DepthRaster | None:
        stored[content_hash] = _depth(position)
        return stored[content_hash]

    exported, _ = _export(tmp_path, _tags, exporter=YoloDepthExporter(), depths=depths)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)

    from ultralytics.cfg import get_cfg
    from ultralytics.data.build import build_yolo_dataset
    from ultralytics.data.dataset import DepthDataset

    loaded = check_det_dataset(str(exported / DATA_FILENAME), autodownload=False)
    assert (loaded["nc"], loaded["names"]) == (1, {0: "depth"})

    cfg = get_cfg(overrides={"task": "depth", "imgsz": 64, "cache": False})
    read: dict[str, array[float]] = {}
    bare: list[str] = []
    for fold in ("train", "val", "test"):
        dataset = build_yolo_dataset(cfg, str(loaded[fold]), 1, loaded, mode="val")
        assert isinstance(dataset, DepthDataset)
        bare += [
            Path(image).stem
            for image in dataset.depth_files_by_image
            if image not in dataset.im_files
        ]
        for index, image in enumerate(dataset.im_files):
            depth = dataset._load_depth(index, full=True)
            assert depth.shape == (IMAGE_SIZE[1], IMAGE_SIZE[0])
            read[Path(image).stem] = array("f", depth.astype("<f4").ravel().tobytes())

    expected = {key: raster for key, raster in stored.items() if raster is not None}
    assert set(read) == set(expected)
    assert bare == [key for key, raster in stored.items() if raster is None]
    for key, raster in expected.items():
        assert (
            read[key].tobytes()
            == array("f", [0.0 if value != value else value for value in raster.values]).tobytes()
        ), key
