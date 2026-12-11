"""Does the trainer this dialect exists for train on what we wrote?

``test_ultralytics_roundtrip.py`` proves ultralytics *loads* each export. Loading
stops short of the claim a user acts on: a dataset that parses can still fail in
the first batch, in the loss, or in validation. So this trains one epoch on every
ultralytics-consumable export — detect, segment, pose, OBB, depth and the class tree —
on CPU, at a tiny image size, from a model built from its yaml config, and
asserts the run finished with finite losses and the class map the export wrote.

**Smoke, not quality.** One epoch on a handful of synthetic pictures learns
nothing, and no accuracy is asserted. What this evidences is that the exported
layout survives dataloading, label parsing, the loss and the validator of the
real library. The weights are random: no pretrained checkpoint is requested, so
nothing is downloaded, and the network is made to fail loudly if anything tries.

**Skips locally, fails in CI**, like the loader module. This module imports
nothing from ``tests.``: the ``ultralytics`` wheel shadows that package, so the
fixture is duplicated from ``test_ultralytics_roundtrip.py`` on purpose.
"""

from __future__ import annotations

import math
import os
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from PIL import Image

from visionset.formats.classification_dir import ClassificationDirExporter
from visionset.formats.depth import YoloDepthExporter
from visionset.formats.ultralytics import DATA_FILENAME, UltralyticsExporter
from visionset.formats.yolo_obb import YoloObbExporter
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
    ObbGeometry,
    PolygonGeometry,
    SplitRecipe,
    VertexVisibility,
)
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

IMAGE_SIZE = 64
PICTURES = 8


def require_ultralytics() -> None:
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

from ultralytics import YOLO  # noqa: E402

Drawing = Callable[[int, UUID], list[Annotation]]


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError(f"a training smoke must not touch the network: {args!r}")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def _annotation(asset_id: UUID, label_class: str, geometry: object) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,  # type: ignore[arg-type]
        provenance="human",
    )


def _export(
    tmp_path: Path,
    exporter: Any,
    classes: tuple[LabelClass, ...],
    drawing: Drawing,
    *,
    depth: bool = False,
) -> Path:
    root = tmp_path / "ws"
    workspace = WorkspaceService.init(root)
    try:
        projects = ProjectService(workspace)
        project = projects.create("train-smoke")
        SchemaService(workspace).create_version(project.id, list(classes))

        incoming = tmp_path / "incoming"
        incoming.mkdir()
        for index in range(PICTURES):
            Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (index * 30, 80, 160 - index * 10)).save(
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
        if depth:
            for position, asset in enumerate(batches.assets(batch_id)):
                DepthService(workspace).attach(
                    project.id, asset.id, _depth_map(position), origin=DepthOrigin.MEASURED
                )

        releases = ReleaseService(workspace)
        release = releases.publish(
            projects.get_dataset(project.id).id,
            "v1",
            split=SplitRecipe(train=0.5, val=0.25, test=0.25, seed=3),
        )
        out = tmp_path / "out"
        releases.export(release.id, exporter, out, allow_lossy=True)
        return out
    finally:
        workspace.close()


def _depth_map(position: int) -> DepthRaster:
    values = [
        1.0 + position * 0.25 + (x + y) / IMAGE_SIZE
        for y in range(IMAGE_SIZE)
        for x in range(IMAGE_SIZE)
    ]
    values[0] = float("nan")
    return DepthRaster.of(IMAGE_SIZE, IMAGE_SIZE, values)


def _boxes(position: int, asset_id: UUID) -> list[Annotation]:
    shift = float(position % 3) * 4
    return [
        _annotation(asset_id, "sign", BboxGeometry(x=8.0 + shift, y=12.0, width=24.0, height=28.0)),
        _annotation(asset_id, "lane", BboxGeometry(x=36.0, y=8.0 + shift, width=20.0, height=24.0)),
    ]


def _polygons(position: int, asset_id: UUID) -> list[Annotation]:
    shift = float(position % 3) * 4
    sign = PolygonGeometry(
        points=[
            (8.0 + shift, 12.0),
            (32.0 + shift, 12.0),
            (32.0 + shift, 40.0),
            (8.0 + shift, 40.0),
        ]
    )
    lane = PolygonGeometry(points=[(36.0, 8.0), (56.0, 8.0), (46.0, 32.0)])
    return [_annotation(asset_id, "sign", sign), _annotation(asset_id, "lane", lane)]


def _faces(position: int, asset_id: UUID) -> list[Annotation]:
    shift = float(position % 3) * 4
    face = KeypointsGeometry(
        points=[(20.0 + shift, 20.0), (40.0 + shift, 20.0), (30.0 + shift, 36.0)],
        visibility=(VertexVisibility.VISIBLE,) * 3,
    )
    return [_annotation(asset_id, "face", face)]


def _ships(position: int, asset_id: UUID) -> list[Annotation]:
    angle = 0.3 + 0.1 * (position % 3)
    return [
        _annotation(
            asset_id, "ship", ObbGeometry(cx=24.0, cy=24.0, width=28.0, height=12.0, angle=angle)
        ),
        _annotation(
            asset_id, "boat", ObbGeometry(cx=44.0, cy=44.0, width=16.0, height=10.0, angle=-angle)
        ),
    ]


def _tags(position: int, asset_id: UUID) -> list[Annotation]:
    name = ("cat", "dog")[position % 2]
    return [_annotation(asset_id, name, ClassificationGeometry())]


BOX_CLASSES = (
    LabelClass(name="sign", geometries=(GeometryType.BBOX, GeometryType.POLYGON)),
    LabelClass(name="lane", geometries=(GeometryType.BBOX, GeometryType.POLYGON)),
)
POSE_CLASSES = (
    LabelClass(
        name="face",
        geometries=(GeometryType.KEYPOINTS,),
        keypoints=KeypointSpec(names=("left_eye", "right_eye", "nose")),
    ),
)
OBB_CLASSES = (
    LabelClass(name="ship", geometries=(GeometryType.OBB,)),
    LabelClass(name="boat", geometries=(GeometryType.OBB,)),
)
TAG_CLASSES = (
    LabelClass(name="cat", geometries=(GeometryType.CLASSIFICATION_TAG,)),
    LabelClass(name="dog", geometries=(GeometryType.CLASSIFICATION_TAG,)),
)


def _train(tmp_path: Path, model_yaml: str, data: str, **overrides: object) -> Any:
    model = YOLO(model_yaml)
    model.train(
        data=data,
        epochs=1,
        imgsz=IMAGE_SIZE,
        batch=2,
        device="cpu",
        workers=0,
        plots=False,
        amp=False,
        cache=False,
        pretrained=False,
        verbose=False,
        seed=0,
        deterministic=True,
        project=str(tmp_path / "runs"),
        name="smoke",
        **overrides,
    )
    return model


def _assert_finite_losses(trainer: Any, expected: set[str]) -> None:
    """The training and the validation loss each carry the task's terms, all finite."""
    for losses in (trainer.tloss, trainer.validator.loss):
        assert expected <= set(losses), sorted(losses)
        assert all(math.isfinite(float(value)) for value in losses.values()), losses
    assert all(math.isfinite(value) for value in trainer.metrics.values()), trainer.metrics


@pytest.mark.parametrize(
    ("model_yaml", "drawing", "classes", "loss_terms"),
    [
        ("yolo11n.yaml", _boxes, BOX_CLASSES, {"box_loss", "cls_loss", "dfl_loss"}),
        (
            "yolo11n-seg.yaml",
            _polygons,
            BOX_CLASSES,
            {"box_loss", "seg_loss", "cls_loss", "dfl_loss"},
        ),
        (
            "yolo11n-pose.yaml",
            _faces,
            POSE_CLASSES,
            {"box_loss", "pose_loss", "kobj_loss", "cls_loss"},
        ),
    ],
    ids=["detect", "segment", "pose"],
)
def test_ultralytics_trains_one_epoch_on_the_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    model_yaml: str,
    drawing: Drawing,
    classes: tuple[LabelClass, ...],
    loss_terms: set[str],
) -> None:
    exported = _export(tmp_path, UltralyticsExporter(), classes, drawing)
    monkeypatch.chdir(exported)

    model = _train(tmp_path, model_yaml, str(exported / DATA_FILENAME))

    trainer = model.trainer
    assert trainer.epoch == 0
    assert trainer.data["nc"] == len(classes)
    assert list(trainer.data["names"].values()) == [declared.name for declared in classes]
    _assert_finite_losses(trainer, loss_terms)


def test_ultralytics_trains_one_epoch_on_the_obb_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exported = _export(tmp_path, YoloObbExporter(), OBB_CLASSES, _ships)
    monkeypatch.chdir(exported)

    model = _train(tmp_path, "yolo11n-obb.yaml", str(exported / DATA_FILENAME))

    trainer = model.trainer
    assert trainer.data["nc"] == len(OBB_CLASSES)
    assert list(trainer.data["names"].values()) == [declared.name for declared in OBB_CLASSES]
    _assert_finite_losses(trainer, {"box_loss", "cls_loss", "dfl_loss", "angle_loss"})


def test_ultralytics_trains_one_epoch_on_the_class_directory_export(tmp_path: Path) -> None:
    exported = _export(tmp_path, ClassificationDirExporter(), TAG_CLASSES, _tags)

    model = _train(tmp_path, "yolo11n-cls.yaml", str(exported))

    trainer = model.trainer
    assert trainer.data["nc"] == len(TAG_CLASSES)
    assert sorted(trainer.data["names"].values()) == sorted(c.name for c in TAG_CLASSES)
    _assert_finite_losses(trainer, {"loss"})


def test_ultralytics_trains_one_epoch_on_the_depth_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exported = _export(tmp_path, YoloDepthExporter(), TAG_CLASSES, _tags, depth=True)
    monkeypatch.chdir(exported)

    model = _train(tmp_path, "yolo26n-depth.yaml", str(exported / DATA_FILENAME))

    trainer = model.trainer
    assert trainer.args.task == "depth"
    assert trainer.data["names"] == {0: "depth"}
    _assert_finite_losses(trainer, {"dlog_loss", "dgrad_loss"})
