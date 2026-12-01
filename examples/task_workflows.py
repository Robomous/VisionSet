#!/usr/bin/env python3
"""One complete path per labeling task, ending in a tool that is not VisionSet.

Nine tasks, and a tenth run of detection that augments, one workspace, one
lifecycle. Each gets its own project and walks the same stages:

    generated media -> ingest under capture groups -> author -> review (one label
    sent back and corrected) -> accept -> promote -> quality report -> curate
    (one asset removed) -> correction batch -> publish with a grouped split ->
    verify -> pre-processing recipe where the task allows one -> preflight ->
    export -> an independent consumer reads it

The media is generated at run time: stills for the image tasks, frames of a
short clip for tracking (posted the way the browser posts the frames it
decoded), and PCD scans with a car-sized cluster of points for the 3D task.
Nothing is downloaded and nothing is committed.

``augmentation`` is detection again, imbalanced on purpose, exported through
the ``detection`` preset behind an ``object_safe_crop`` and a ``uniform``
balance: refused without consent, then written with exactly the consent the
preflight asked for, its held-out folds byte-identical to a plain export, its
variants where the preflight planned them, and its report replayed.

Labels are written through the SDK, the route every surface shares. Keypoints,
masks and scans have no browser editor for some steps and the SDK (or REST or
MCP) is their real route; boxes, polygons, oriented boxes, polylines, tags,
tracks and cuboids can also be drawn in the browser.

**Consumers.** Each export is read by something other than VisionSet's own
importer. Where a third-party library is installed it is used, and the run
records how deep it went: ``loaded`` (the library parsed the layout),
``scored`` (it computed a metric over it) or ``trained`` (a short CPU training
step finished with a finite loss). Where no third-party tool exists the
example parses the published layout itself and records ``parsed (example
reader)``, which is weaker evidence and says so. A missing library is
``skipped``, unless ``VISIONSET_REQUIRE_READERS=1`` is set, which turns every
skip into a failure.

    python examples/task_workflows.py [DESTINATION] [--train] [--only TASK,...]

``--train`` adds the training steps (ultralytics on CPU for one epoch, and a
small torch loop over the semantic masks). The readers come from the ``yolo``,
``coco`` and ``mot`` dependency groups; ``pykitti`` is optional and not in any
group.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import struct
import sys
import xml.etree.ElementTree as ElementTree
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from PIL import Image

from visionset import __version__
from visionset.formats import registry
from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    Asset,
    AssetProgress,
    AugmentOp,
    AugmentStep,
    BalancePolicy,
    BboxGeometry,
    ClassBalance,
    ClassificationGeometry,
    Cuboid3DGeometry,
    ExportReport,
    GeometryType,
    IncomingFrame,
    KeypointsGeometry,
    KeypointSpec,
    LabelClass,
    ObbGeometry,
    PolygonGeometry,
    PolylineGeometry,
    RecipeAssessment,
    RecipeSpec,
    Release,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    ScanFrame,
    SplitAssignment,
    SplitGrouping,
    SplitRecipe,
    VertexVisibility,
    VideoMetadata,
    mask_from_bitmap,
    read_export_report,
    recipe_preset,
    replay_export_report,
)
from visionset.kernel.errors import LossyExportNotConsented, VisionSetError
from visionset.kernel.ports import resolve_target
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    PreprocessingRecipeService,
    ProjectService,
    QualityService,
    ReleaseService,
    SchemaService,
    SourceService,
    TrackService,
    VideoImportService,
    WorkspaceService,
    export_environment,
)
from visionset.preprocessing import registry as preprocessing_registry

DEFAULT_DEST = Path(__file__).resolve().parent / "workspace-data" / "task-workflows"

REQUIRE_ENV = "VISIONSET_REQUIRE_READERS"

SIZE = 64
GROUPS = ("scene-a", "scene-b", "scene-c", "scene-d")
PER_GROUP = 3
#: Four capture groups under 0.5/0.25/0.25 land two, one and one whole groups per fold.
SPLIT = SplitRecipe(train=0.5, val=0.25, test=0.25, seed=7, group_by=SplitGrouping.GROUP_LABEL)

TASKS = (
    "classification",
    "detection",
    "instance-segmentation",
    "semantic-segmentation",
    "obb",
    "pose",
    "lanes",
    "tracking",
    "point-cloud",
    "augmentation",
)


# --- evidence ---------------------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    task: str
    output: str
    consumer: str
    depth: str
    detail: str


@dataclass
class Run:
    dest: Path
    train: bool
    evidence: list[Evidence] = field(default_factory=list)
    releases: dict[str, Release] = field(default_factory=dict)

    def record(self, task: str, output: str, consumer: str, depth: str, detail: str) -> None:
        self.evidence.append(Evidence(task, output, consumer, depth, detail))
        print(f"    [{depth}] {output} <- {consumer}: {detail}", flush=True)


class ReaderMissing(Exception):
    """A consumer's library is not installed."""


def _require(module: str, group: str) -> Any:
    try:
        return __import__(module, fromlist=["_"])
    except ImportError:
        raise ReaderMissing(f"{module} is not installed ({group})") from None


@contextlib.contextmanager
def consumer(run: Run, task: str, output: str, name: str) -> Iterator[None]:
    """Run one consumer; a missing library is a skip unless the readers are required."""
    try:
        yield
    except ReaderMissing as missing:
        if os.environ.get(REQUIRE_ENV) == "1":
            raise SystemExit(f"{task}: {missing}, and {REQUIRE_ENV}=1 is set") from None
        run.record(task, output, name, "skipped", str(missing))


# --- media -------------------------------------------------------------------


def write_stills(directory: Path, first: int, count: int) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    for index in range(first, first + count):
        pixels = bytes(
            channel
            for y in range(SIZE)
            for x in range(SIZE)
            for channel in (
                (x * 3 + index * 41) % 256,
                (y * 3 + index * 17) % 256,
                (index * 53) % 256,
            )
        )
        Image.frombytes("RGB", (SIZE, SIZE), pixels).save(directory / f"still-{index:03d}.png")
    return directory


def car_boxes(position: int) -> tuple[tuple[float, float], ...]:
    """Where the clip's two cars are at a frame: one drives right, one left."""
    return ((4.0 + 8 * position, 12.0), (44.0 - 8 * position, 40.0))


def jpeg_frame(seed: int, position: int) -> bytes:
    image = Image.new("RGB", (SIZE, SIZE), ((seed * 31) % 256, 90, 120))
    for left, top in car_boxes(position):
        for x in range(int(left), int(left) + 16):
            for y in range(int(top), int(top) + 12):
                image.putpixel((x, y), (230, 40, 40))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


#: The car every scan holds, in the lidar's forward-left-up frame: centre, (l, w, h), yaw.
CAR = ((8.0, 1.5, -0.9), (4.0, 1.8, 1.5), 0.4)


def pcd_scan(seed: int) -> bytes:
    """A binary PCD: a ground grid and a car-shaped block of points inside :data:`CAR`."""
    points: list[tuple[float, float, float, float]] = []
    for gx in range(-10, 30, 2):
        for gy in range(-10, 10, 2):
            points.append((gx + 0.1 * seed, float(gy), -1.7, 0.2))
    (cx, cy, cz), (length, width, height), yaw = CAR
    cos, sin = math.cos(yaw), math.sin(yaw)
    for i in range(6):
        for j in range(4):
            for k in range(3):
                u = (i + 0.5) / 6 * length * 0.9 - length * 0.45
                v = (j + 0.5) / 4 * width * 0.9 - width * 0.45
                w = (k + 0.5) / 3 * height * 0.9 - height * 0.45
                points.append((cx + u * cos - v * sin, cy + u * sin + v * cos, cz + w, 0.8))
    header = (
        "# .PCD v0.7\nVERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\n"
        f"COUNT 1 1 1 1\nWIDTH {len(points)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\n"
        f"POINTS {len(points)}\nDATA binary\n"
    ).encode("ascii")
    return header + b"".join(struct.pack("<ffff", *point) for point in points)


# --- the lifecycle -------------------------------------------------------------

Annotate = Callable[[AnnotationJob, list[Asset]], None]
Correct = Callable[[Annotation], Annotation]


@dataclass(frozen=True)
class Lifecycle:
    project_id: UUID
    release: Release
    removed: UUID


def lifecycle(
    workspace: WorkspaceService,
    name: str,
    classes: Sequence[LabelClass],
    gather: Callable[[UUID], UUID],
    annotate: Annotate,
    correct: Correct,
) -> Lifecycle:
    """Drive one project from its media to a verified, grouped release."""
    projects = ProjectService(workspace)
    batches = BatchService(workspace)
    jobs = JobService(workspace)
    annotations = AnnotationService(workspace)
    datasets = DatasetService(workspace)
    releases = ReleaseService(workspace)

    project = projects.create(name)
    SchemaService(workspace).create_version(project.id, list(classes))
    batch_id = gather(project.id)

    batches.approve(batch_id)
    batches.start(batch_id)
    (job,) = batches.jobs(batch_id)
    jobs.start(job.id)
    assets = batches.assets(batch_id)
    annotate(job, assets)

    for asset in assets:
        jobs.mark(job.id, asset.id, AssetProgress.REVIEW_PENDING)
    sent_back = assets[0]
    jobs.mark(job.id, sent_back.id, AssetProgress.ANNOTATED)
    first = annotations.for_asset(job.id, sent_back.id)[0]
    annotations.update(job.id, [correct(first)])
    jobs.mark(job.id, sent_back.id, AssetProgress.REVIEW_PENDING)
    for asset in assets:
        jobs.mark(job.id, asset.id, AssetProgress.ACCEPTED)
    jobs.complete(job.id)
    batches.complete(batch_id)
    datasets.promote(batch_id)

    dataset = projects.get_dataset(project.id)
    report = QualityService(workspace).assess_dataset(dataset.id)
    blocking = [issue for issue in report.issues if issue.severity == "blocking"]
    if blocking:
        raise SystemExit(f"{name}: the quality report blocks publishing: {blocking}")
    removed = assets[-1].id
    if not datasets.remove_asset(dataset.id, removed):
        raise SystemExit(f"{name}: curation removed nothing")

    corrected = assets[1].id
    fix = batches.create_correction(batch_id, f"{name}-correction", [corrected])
    batches.approve(fix.id)
    batches.start(fix.id)
    (fix_job,) = batches.jobs(fix.id)
    jobs.start(fix_job.id)
    label = annotations.for_asset(fix_job.id, corrected)[0]
    annotations.update(fix_job.id, [correct(label)])
    jobs.mark(fix_job.id, corrected, AssetProgress.REVIEW_PENDING)
    jobs.mark(fix_job.id, corrected, AssetProgress.ACCEPTED)
    jobs.complete(fix_job.id)
    batches.complete(fix.id)
    datasets.promote(fix.id)

    release = releases.publish(dataset.id, "v1", split=SPLIT)
    if not releases.verify(release.id).ok:
        raise SystemExit(f"{name}: the release does not verify")
    folds = releases.assignment(release.id)
    print(
        f"    released {release.asset_count} assets, {release.annotation_count} labels; "
        f"folds {_fold_sizes(folds)}; quality: {report.assets} assets, "
        f"{len(report.issues)} issue(s)",
        flush=True,
    )
    return Lifecycle(project.id, release, removed)


def _fold_sizes(assignment: SplitAssignment) -> str:
    return f"train={len(assignment.train)}, val={len(assignment.val)}, test={len(assignment.test)}"


def gather_stills(workspace: WorkspaceService, dest: Path, name: str) -> Callable[[UUID], UUID]:
    """Ingest one folder per capture group into one draft batch."""

    def gather(project_id: UUID) -> UUID:
        sources, ingest = SourceService(workspace), IngestService(workspace)
        batch_id: UUID | None = None
        for position, group in enumerate(GROUPS):
            folder = write_stills(
                dest / "incoming" / name / group,
                position * PER_GROUP + 100 * TASKS.index(name),
                PER_GROUP,
            )
            source = sources.register_images(project_id, folder)
            run = ingest.ingest(
                source.id,
                batch_id=batch_id,
                batch_name=None if batch_id else name,
                group_label=group,
            )
            if run.failed or run.batch_id is None:
                raise SystemExit(f"{name}: ingest failed: {run.failures}")
            batch_id = run.batch_id
        assert batch_id is not None
        return batch_id

    return gather


def drawing(workspace: WorkspaceService, draw: Callable[[int, UUID], list[Annotation]]) -> Annotate:
    def annotate(job: AnnotationJob, assets: list[Asset]) -> None:
        annotations = AnnotationService(workspace)
        for index, asset in enumerate(assets):
            if drawn := draw(index, asset.id):
                annotations.add(job.id, drawn)
            else:
                JobService(workspace).mark(job.id, asset.id, AssetProgress.ANNOTATED)

    return annotate


def label(asset_id: UUID, label_class: str, geometry: Any) -> Annotation:
    return Annotation(
        asset_id=asset_id,
        label_class=label_class,
        schema_version=1,
        geometry=geometry,
        provenance="human",
    )


def moved(annotation: Annotation, **changes: Any) -> Annotation:
    geometry = annotation.geometry.model_copy(update=changes)
    return annotation.model_copy(
        update={"geometry": type(geometry).model_validate(geometry.model_dump())}
    )


# --- export ---------------------------------------------------------------------


def export(
    run: Run,
    workspace: WorkspaceService,
    task: str,
    release: Release,
    name: str,
    *,
    target: bool = False,
    recipe: tuple[str, RecipeSpec] | None = None,
    project_id: UUID | None = None,
    folder: str | None = None,
) -> Path:
    """Preflight, then export with consent given only for what the preflight reported."""
    installed = registry.exporters()
    if target:
        plugin, addressed = resolve_target(installed, name)
    else:
        plugin, addressed = registry.pick(installed, name)[0], None
    releases = ReleaseService(workspace)
    spec = None
    drivers = None
    if recipe is not None:
        assert project_id is not None
        recipes = PreprocessingRecipeService(workspace)
        if recipe[0] not in {saved.name for saved in recipes.list(project_id)}:
            recipes.create(project_id, recipe[0], recipe[1])
        spec = recipes.for_release(release.id, recipe[0]).spec
        drivers = preprocessing_registry.drivers()
    report = releases.check_export(
        release.id, plugin, target=addressed, recipe=spec, drivers=drivers
    )
    print(
        f"    preflight {name}{' + ' + recipe[0] if recipe else ''}: "
        f"consent_required={report.consent_required}, excluded={report.excluded_annotations}, "
        f"degraded={report.degraded_annotations}",
        flush=True,
    )
    out = run.dest / "exports" / task / (folder or name)
    result = releases.export(
        release.id,
        plugin,
        out,
        allow_lossy=report.consent_required,
        target=addressed,
        recipe=spec,
        recipe_name=None if recipe is None else recipe[0],
        drivers=drivers,
    )
    if recipe is not None:
        print(
            f"    {name}: {result.source_file_count} source and "
            f"{result.augmented_file_count} augmented file(s)",
            flush=True,
        )
    return result.directory


FLIP = AugmentStep(op=AugmentOp.HFLIP)


def flip_recipe(*, resize: bool) -> RecipeSpec:
    steps: tuple[Any, ...] = (FLIP,)
    if resize:
        steps = (ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=SIZE, height=SIZE), FLIP)
    return RecipeSpec(target=None, steps=steps, variants_per_asset=1)


# --- shared consumers -------------------------------------------------------------


def ultralytics_load(run: Run, task: str, output: str, data: Path, kind: str) -> None:
    with consumer(run, task, output, "ultralytics"):
        os.environ.setdefault("YOLO_OFFLINE", "true")
        utils = _require("ultralytics.data.utils", "uv sync --group yolo")
        if kind == "classify":
            loaded = utils.check_cls_dataset(str(data))
            run.record(task, output, "ultralytics", "loaded", f"{loaded['nc']} classes")
            return
        with contextlib.chdir(data.parent):
            loaded = utils.check_det_dataset(data.name, autodownload=False)
        run.record(task, output, "ultralytics", "loaded", f"{loaded['nc']} classes")


def ultralytics_train(run: Run, task: str, output: str, data: Path, model_yaml: str) -> None:
    if not run.train:
        return
    with consumer(run, task, output, "ultralytics trainer"):
        os.environ.setdefault("YOLO_OFFLINE", "true")
        ultralytics = _require("ultralytics", "uv sync --group yolo")
        model = ultralytics.YOLO(model_yaml)
        workdir = data if data.is_dir() else data.parent
        with contextlib.chdir(workdir):
            model.train(
                data=str(data),
                epochs=1,
                imgsz=SIZE,
                batch=2,
                device="cpu",
                workers=0,
                plots=False,
                amp=False,
                pretrained=False,
                verbose=False,
                seed=0,
                deterministic=True,
                project=str(run.dest / "runs"),
                name=f"{task}-{output}",
                exist_ok=True,
            )
        losses = (
            {key: float(value) for key, value in model.trainer.tloss.items()}
            if isinstance(model.trainer.tloss, dict)
            else {"loss": float(model.trainer.tloss.sum())}
        )
        if not all(math.isfinite(value) for value in losses.values()):
            raise SystemExit(f"{task}: training produced a non-finite loss: {losses}")
        run.record(
            task,
            output,
            "ultralytics trainer",
            "trained",
            "one CPU epoch, losses " + ", ".join(f"{k}={v:.3f}" for k, v in losses.items()),
        )


def pycocotools_folds(export_dir: Path) -> Iterator[tuple[str, Any]]:
    coco = _require("pycocotools.coco", "uv sync --group coco")
    for path in sorted((export_dir / "annotations").glob("*.json")):
        with contextlib.redirect_stdout(sys.stderr):
            yield path.stem, coco.COCO(str(path))


# --- the image tasks --------------------------------------------------------------


def classification(run: Run, workspace: WorkspaceService) -> None:
    task = "classification"
    classes = (
        LabelClass(name="sunny", geometries=(GeometryType.CLASSIFICATION_TAG,)),
        LabelClass(name="rainy", geometries=(GeometryType.CLASSIFICATION_TAG,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        return [label(asset_id, classes[index % 2].name, ClassificationGeometry())]

    def correct(annotation: Annotation) -> Annotation:
        other = "rainy" if annotation.label_class == "sunny" else "sunny"
        return annotation.model_copy(update={"label_class": other})

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    tree = export(
        run,
        workspace,
        task,
        done.release,
        "classification-dir",
        recipe=("flip", flip_recipe(resize=True)),
        project_id=done.project_id,
    )
    ultralytics_load(run, task, "classification-dir", tree, "classify")
    ultralytics_train(run, task, "classification-dir", tree, "yolo11n-cls.yaml")
    yolo = export(run, workspace, task, done.release, "yolo11", target=True)
    ultralytics_load(run, task, "yolo11 (classify)", yolo, "classify")


def detection(run: Run, workspace: WorkspaceService) -> None:
    task = "detection"
    classes = (
        LabelClass(name="car", geometries=(GeometryType.BBOX,)),
        LabelClass(name="sign", geometries=(GeometryType.BBOX,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        shift = float(index % 4) * 3
        return [
            label(asset_id, "car", BboxGeometry(x=6.0 + shift, y=30.0, width=24.0, height=16.0)),
            label(asset_id, "sign", BboxGeometry(x=40.0, y=6.0 + shift, width=10.0, height=14.0)),
        ]

    def correct(annotation: Annotation) -> Annotation:
        return moved(annotation, x=annotation.geometry.x + 1.0)  # type: ignore[union-attr]

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    coco = export(run, workspace, task, done.release, "coco")
    with consumer(run, task, "coco", "pycocotools"):
        counts = {fold: len(api.getAnnIds()) for fold, api in pycocotools_folds(coco)}
        if sum(counts.values()) != done.release.annotation_count:
            raise SystemExit(
                f"{task}: pycocotools found {counts}, not {done.release.annotation_count}"
            )
        run.record(task, "coco", "pycocotools", "loaded", f"boxes per fold {counts}")
    yolo = export(
        run,
        workspace,
        task,
        done.release,
        "yolo11",
        target=True,
        recipe=("letterbox-flip", flip_recipe(resize=True)),
        project_id=done.project_id,
    )
    ultralytics_load(run, task, "yolo11 (detect)", yolo / "data.yaml", "detect")
    ultralytics_train(run, task, "yolo11 (detect)", yolo / "data.yaml", "yolo11n.yaml")


def instance_segmentation(run: Run, workspace: WorkspaceService) -> None:
    task = "instance-segmentation"
    classes = (
        LabelClass(name="car", geometries=(GeometryType.POLYGON,)),
        LabelClass(name="puddle", geometries=(GeometryType.MASK,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        shift = float(index % 4) * 3
        car = PolygonGeometry(
            points=[(6 + shift, 30), (34 + shift, 30), (30 + shift, 46), (8 + shift, 46)]
        )
        bitmap = bytearray(SIZE * SIZE)
        for y in range(48, 60):
            for x in range(36, 58):
                bitmap[y * SIZE + x] = 1
        puddle = mask_from_bitmap(bytes(bitmap), height=SIZE, width=SIZE)
        return [label(asset_id, "car", car), label(asset_id, "puddle", puddle)]

    def correct(annotation: Annotation) -> Annotation:
        if annotation.geometry.type is GeometryType.POLYGON:
            points = [(x + 1.0, y) for x, y in annotation.geometry.points]  # type: ignore[union-attr]
            return moved(annotation, points=points)
        return annotation

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    coco = export(run, workspace, task, done.release, "coco")
    with consumer(run, task, "coco", "pycocotools"):
        areas: dict[str, int] = {}
        for _fold, api in pycocotools_folds(coco):
            names = {c["id"]: c["name"] for c in api.loadCats(api.getCatIds())}
            for annotation in api.loadAnns(api.getAnnIds()):
                pixels = int(api.annToMask(annotation).sum())
                if pixels == 0:
                    raise SystemExit(f"{task}: pycocotools decoded an empty mask")
                areas[names[annotation["category_id"]]] = pixels
        run.record(
            task, "coco", "pycocotools", "loaded", f"decoded masks, pixels per class {areas}"
        )
    yolo = export(
        run,
        workspace,
        task,
        done.release,
        "yolo11",
        target=True,
        recipe=("letterbox-flip", flip_recipe(resize=True)),
        project_id=done.project_id,
    )
    ultralytics_load(run, task, "yolo11 (segment)", yolo / "data.yaml", "segment")
    ultralytics_train(run, task, "yolo11 (segment)", yolo / "data.yaml", "yolo11n-seg.yaml")


def semantic_segmentation(run: Run, workspace: WorkspaceService) -> None:
    task = "semantic-segmentation"
    classes = (
        LabelClass(name="road", geometries=(GeometryType.MASK,)),
        LabelClass(name="car", geometries=(GeometryType.POLYGON,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        bitmap = bytearray(SIZE * SIZE)
        for y in range(40, SIZE):
            for x in range(SIZE):
                bitmap[y * SIZE + x] = 1
        road = mask_from_bitmap(bytes(bitmap), height=SIZE, width=SIZE)
        shift = float(index % 4) * 3
        car = PolygonGeometry(
            points=[(8 + shift, 20), (30 + shift, 20), (30 + shift, 38), (8 + shift, 38)]
        )
        return [label(asset_id, "road", road), label(asset_id, "car", car)]

    def correct(annotation: Annotation) -> Annotation:
        if annotation.geometry.type is GeometryType.POLYGON:
            points = [(x, y + 1.0) for x, y in annotation.geometry.points]  # type: ignore[union-attr]
            return moved(annotation, points=points)
        return annotation

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    out = export(
        run,
        workspace,
        task,
        done.release,
        "segmentation-png",
        recipe=("flip", flip_recipe(resize=False)),
        project_id=done.project_id,
    )
    pairs = _semantic_pairs(out)
    ids = sorted(
        {
            value
            for _image, mask in pairs
            for _count, value in mask.getcolors(maxcolors=1 << 16) or ()
        }
    )
    if ids != [0, 1, 2]:
        raise SystemExit(f"{task}: the masks hold class ids {ids}, not background, road and car")
    run.record(
        task,
        "segmentation-png",
        "Pillow",
        "parsed (example reader)",
        f"{len(pairs)} image/mask pairs, class ids {ids}",
    )
    if run.train:
        with consumer(run, task, "segmentation-png", "torch"):
            first, last = _train_semantic(pairs, classes=3)
            run.record(
                task,
                "segmentation-png",
                "torch",
                "trained",
                f"40 steps of a 2-layer conv net, cross-entropy {first:.3f} -> {last:.3f}",
            )


def _semantic_pairs(out: Path) -> list[tuple[Image.Image, Image.Image]]:
    pairs: list[tuple[Image.Image, Image.Image]] = []
    for mask_path in sorted((out / "masks").rglob("*.png")):
        fold = mask_path.parent.name
        (image_path,) = (out / "images" / fold).glob(mask_path.stem + ".*")
        pairs.append((Image.open(image_path).convert("RGB"), Image.open(mask_path)))
    return pairs


def _train_semantic(
    pairs: list[tuple[Image.Image, Image.Image]], *, classes: int
) -> tuple[float, float]:
    torch = _require("torch", "uv sync --group yolo")
    numpy = _require("numpy", "numpy")
    torch.manual_seed(0)
    images = torch.tensor(numpy.stack([numpy.asarray(i, dtype="float32") / 255 for i, _m in pairs]))
    targets = torch.tensor(numpy.stack([numpy.asarray(m, dtype="int64") for _i, m in pairs]))
    images = images.permute(0, 3, 1, 2)
    model = torch.nn.Sequential(
        torch.nn.Conv2d(3, 8, 3, padding=1), torch.nn.ReLU(), torch.nn.Conv2d(8, classes, 1)
    )
    optimizer = torch.optim.Adam(model.parameters(), lr=0.05)
    losses = []
    for _step in range(40):
        optimizer.zero_grad()
        loss = torch.nn.functional.cross_entropy(model(images), targets)
        loss.backward()
        optimizer.step()
        losses.append(float(loss))
    if not (math.isfinite(losses[-1]) and losses[-1] < losses[0]):
        raise SystemExit(f"semantic training did not reduce the loss: {losses[0]} -> {losses[-1]}")
    return losses[0], losses[-1]


#: The categories ultralytics' DOTA converter knows; a DOTA export must use its names.
DOTA_NAMES = (
    "plane",
    "ship",
    "storage-tank",
    "baseball-diamond",
    "tennis-court",
    "basketball-court",
    "ground-track-field",
    "harbor",
    "bridge",
    "large-vehicle",
    "small-vehicle",
    "helicopter",
    "roundabout",
    "soccer-ball-field",
    "swimming-pool",
    "container-crane",
    "airport",
    "helipad",
)


def obb(run: Run, workspace: WorkspaceService) -> None:
    task = "obb"
    classes = (
        LabelClass(name="ship", geometries=(GeometryType.OBB,)),
        LabelClass(name="plane", geometries=(GeometryType.OBB,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        angle = 0.3 + 0.1 * (index % 3)
        return [
            label(
                asset_id,
                "ship",
                ObbGeometry(cx=22.0, cy=24.0, width=26.0, height=10.0, angle=angle),
            ),
            label(
                asset_id,
                "plane",
                ObbGeometry(cx=44.0, cy=44.0, width=16.0, height=12.0, angle=-angle),
            ),
        ]

    def correct(annotation: Annotation) -> Annotation:
        return moved(annotation, cx=annotation.geometry.cx + 1.0)  # type: ignore[union-attr]

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    dota = export(
        run,
        workspace,
        task,
        done.release,
        "dota",
        recipe=("flip", flip_recipe(resize=False)),
        project_id=done.project_id,
    )
    yolo = export(run, workspace, task, done.release, "yolo-obb")
    ultralytics_load(run, task, "yolo-obb", yolo / "data.yaml", "obb")
    with consumer(run, task, "dota", "ultralytics convert_dota_to_yolo_obb"):
        converter = _require("ultralytics.data.converter", "uv sync --group yolo")
        root = _dota_root(dota, run.dest / "exports" / task / "dota-as-ultralytics")
        with contextlib.redirect_stderr(sys.stdout):
            converter.convert_dota_to_yolo_obb(str(root))
        rows = _compare_dota_with_yolo_obb(root, yolo)
        run.record(
            task,
            "dota",
            "ultralytics convert_dota_to_yolo_obb",
            "loaded",
            f"{rows} boxes converted, each matching the yolo-obb export's corners",
        )
        ultralytics_train(run, task, "dota (converted)", root / "data.yaml", "yolo11n-obb.yaml")


def _dota_root(dota: Path, root: Path) -> Path:
    """Lay the DOTA export out the way the converter expects; files are copied, not parsed."""
    shutil.rmtree(root, ignore_errors=True)
    for fold in ("train", "val"):
        shutil.copytree(dota / fold / "images", root / "images" / fold)
        shutil.copytree(dota / fold / "labelTxt", root / "labels" / f"{fold}_original")
    names = "\n".join(f"  {index}: {name}" for index, name in enumerate(DOTA_NAMES))
    (root / "data.yaml").write_text(
        f"path: {root}\ntrain: images/train\nval: images/val\nnames:\n{names}\n", encoding="utf-8"
    )
    return root


def _compare_dota_with_yolo_obb(root: Path, yolo: Path) -> int:
    yolo_names = _data_yaml_names(yolo / "data.yaml")
    compared = 0
    for converted in sorted((root / "labels" / "val").glob("*.txt")):
        theirs = _corner_rows(converted, lambda index: DOTA_NAMES[index])
        ours = _corner_rows(
            yolo / "labels" / "val" / converted.name, lambda index: yolo_names[index]
        )
        if sorted(theirs) != sorted(ours):
            raise SystemExit(
                f"obb: {converted.name}: the converter read {theirs}, yolo-obb wrote {ours}"
            )
        compared += len(theirs)
    if compared == 0:
        raise SystemExit("obb: the converter produced no validation labels to compare")
    return compared


def _corner_rows(
    path: Path, name: Callable[[int], str]
) -> list[tuple[str, tuple[tuple[float, float], ...]]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        index, *values = line.split()
        corners = [
            (round(float(values[i]), 3), round(float(values[i + 1]), 3)) for i in range(0, 8, 2)
        ]
        rows.append((name(int(index)), tuple(sorted(corners))))
    return rows


def _data_yaml_names(data: Path) -> list[str]:
    names: list[str] = []
    inside = False
    for line in data.read_text(encoding="utf-8").splitlines():
        if line.startswith("names:"):
            inside = True
        elif inside and line.startswith("  "):
            names.append(line.split(":", 1)[1].strip().strip('"'))
        elif inside:
            break
    return names


def pose(run: Run, workspace: WorkspaceService) -> None:
    task = "pose"
    classes = (
        LabelClass(
            name="person",
            geometries=(GeometryType.KEYPOINTS,),
            keypoints=KeypointSpec(names=("head", "left_hand", "right_hand")),
        ),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        shift = float(index % 4) * 3
        points = [(30.0 + shift, 12.0), (18.0 + shift, 32.0), (42.0 + shift, 32.0)]
        return [
            label(
                asset_id,
                "person",
                KeypointsGeometry(points=points, visibility=(VertexVisibility.VISIBLE,) * 3),
            )
        ]

    def correct(annotation: Annotation) -> Annotation:
        geometry = annotation.geometry
        assert isinstance(geometry, KeypointsGeometry)
        return annotation.model_copy(
            update={"geometry": geometry.through([(x + 1.0, y) for x, y in geometry.points])}
        )

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    coco = export(run, workspace, task, done.release, "coco")
    with consumer(run, task, "coco", "pycocotools COCOeval"):
        cocoeval = _require("pycocotools.cocoeval", "uv sync --group coco")
        numpy = _require("numpy", "numpy")
        scores = {}
        for fold, api in pycocotools_folds(coco):
            if not api.getAnnIds():
                continue
            detections = [dict(a, score=1.0) for a in api.loadAnns(api.getAnnIds())]
            with contextlib.redirect_stdout(sys.stderr):
                evaluation = cocoeval.COCOeval(api, api.loadRes(detections), "keypoints")
                evaluation.params.kpt_oks_sigmas = numpy.full(3, 0.05)
                evaluation.evaluate()
                evaluation.accumulate()
                evaluation.summarize()
            scores[fold] = round(float(evaluation.stats[0]), 3)
        if not scores or any(score != 1.0 for score in scores.values()):
            raise SystemExit(f"{task}: COCOeval scored the export against itself as {scores}")
        run.record(
            task, "coco", "pycocotools COCOeval", "scored", f"keypoint AP against itself {scores}"
        )
    yolo = export(
        run,
        workspace,
        task,
        done.release,
        "yolo11",
        target=True,
        recipe=(
            "brightness",
            RecipeSpec(
                target=None,
                steps=(AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST),),
                variants_per_asset=1,
            ),
        ),
        project_id=done.project_id,
    )
    ultralytics_load(run, task, "yolo11 (pose)", yolo / "data.yaml", "pose")
    ultralytics_train(run, task, "yolo11 (pose)", yolo / "data.yaml", "yolo11n-pose.yaml")


def lanes(run: Run, workspace: WorkspaceService) -> None:
    task = "lanes"
    classes = (LabelClass(name="lane", geometries=(GeometryType.POLYLINE,)),)
    #: Two straight lanes, bottom to top, as (x at the bottom, x at the top).
    lane_ends = ((10.0, 26.0), (54.0, 38.0))

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        return [
            label(asset_id, "lane", PolylineGeometry(points=[(top, 8.0), (bottom, 63.0)]))
            for bottom, top in lane_ends
        ]

    def correct(annotation: Annotation) -> Annotation:
        geometry = annotation.geometry
        assert isinstance(geometry, PolylineGeometry)
        nudged = geometry.through([(x + 0.5, y) for x, y in geometry.points])
        return annotation.model_copy(update={"geometry": nudged})

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    tusimple = export(
        run,
        workspace,
        task,
        done.release,
        "tusimple",
        recipe=("flip", flip_recipe(resize=False)),
        project_id=done.project_id,
    )
    checked = _check_tusimple(tusimple, lane_ends)
    run.record(
        task,
        "tusimple",
        "json",
        "parsed (example reader)",
        f"{checked} frames, each sampled x within 1 px of a drawn lane, variants mirrored",
    )
    culane = export(run, workspace, task, done.release, "culane")
    lines = sorted(culane.rglob("*.lines.txt"))
    for path in lines:
        rows = [row.split() for row in path.read_text(encoding="utf-8").splitlines() if row.strip()]
        if len(rows) != len(lane_ends) or any(len(row) % 2 for row in rows):
            raise SystemExit(f"{task}: {path} is not two lanes of x y pairs")
    run.record(task, "culane", "text", "parsed (example reader)", f"{len(lines)} .lines.txt files")
    export(run, workspace, task, done.release, "openlane-2d")


def _check_tusimple(out: Path, lane_ends: Sequence[tuple[float, float]]) -> int:
    """Every sampled X lies on a drawn lane, mirrored in a flipped variant."""
    frames = 0
    for document in sorted(out.glob("label_data_*.json")):
        for line in document.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            mirrored = "-aug" in row["raw_file"]
            if len(row["lanes"]) != len(lane_ends):
                raise SystemExit(f"lanes: {row['raw_file']} holds {len(row['lanes'])} lanes")
            for lane in row["lanes"]:
                samples = [(x, y) for x, y in zip(lane, row["h_samples"], strict=True) if x >= 0]
                if not samples:
                    raise SystemExit(f"lanes: {row['raw_file']} has a lane with no sampled row")
                if not any(
                    all(abs(x - _lane_x(ends, y, mirrored=mirrored)) <= 1.0 for x, y in samples)
                    for ends in lane_ends
                ):
                    raise SystemExit(
                        f"lanes: {row['raw_file']} has a lane on no drawn lane: {samples}"
                    )
            frames += 1
    if frames == 0:
        raise SystemExit("lanes: the tusimple export holds no frames")
    return frames


def _lane_x(ends: tuple[float, float], y: float, *, mirrored: bool) -> float:
    top, bottom = ends[1], ends[0]
    x = top + (bottom - top) * (y - 8.0) / 55.0
    return SIZE - x if mirrored else x


# --- tracking ---------------------------------------------------------------------

CLIP_FRAMES = 4


def tracking(run: Run, workspace: WorkspaceService) -> None:
    task = "tracking"
    classes = (LabelClass(name="car", geometries=(GeometryType.BBOX,)),)
    clips: dict[UUID, list[Any]] = {}

    def gather(project_id: UUID) -> UUID:
        imports = VideoImportService(workspace)
        batch_id: UUID | None = None
        for number, group in enumerate(GROUPS):
            session = imports.start(
                project_id,
                display_name=f"{group}.webm",
                metadata=VideoMetadata(
                    width=SIZE,
                    height=SIZE,
                    fps=10.0,
                    duration_seconds=CLIP_FRAMES / 10,
                    codec="vp9",
                ),
                extraction_fps=10.0,
                materializer="example-generated-frames",
                batch_id=batch_id,
                batch_name=None if batch_id else task,
                group_label=group,
            )
            imports.append_frames(
                session.id,
                [
                    IncomingFrame(
                        ordinal=n,
                        requested_timestamp=n / 10,
                        source_timestamp=None,
                        width=SIZE,
                        height=SIZE,
                        content=BytesIO(jpeg_frame(number * 10 + n, n)),
                    )
                    for n in range(CLIP_FRAMES)
                ],
            )
            batch_id = imports.commit(session.id).id
            source_id = imports.get(session.id).source_id
            clips[source_id] = SourceService(workspace).occurrences(source_id)
        assert batch_id is not None
        return batch_id

    def annotate(job: AnnotationJob, assets: list[Asset]) -> None:
        annotations, tracks = AnnotationService(workspace), TrackService(workspace)
        for source_id, occurrences in clips.items():
            for car in range(2):
                track = tracks.create(source_id, "car").track
                for occurrence in occurrences:
                    left, top = car_boxes(occurrence.position)[car]
                    box = annotations.add(
                        job.id,
                        [
                            label(
                                occurrence.asset_id,
                                "car",
                                BboxGeometry(x=left, y=top, width=16.0, height=12.0),
                            )
                        ],
                    )[0]
                    tracks.observe(job.id, track.id, occurrence.id, box.id)

    def correct(annotation: Annotation) -> Annotation:
        return moved(annotation, height=annotation.geometry.height + 1.0)  # type: ignore[union-attr]

    done = lifecycle(workspace, task, classes, gather, annotate, correct)
    mot = export(run, workspace, task, done.release, "mot")
    with consumer(run, task, "mot", "motmetrics"):
        sequences, scored = _score_mot(mot)
        run.record(task, "mot", "motmetrics", "scored", f"{sequences} sequence(s); {scored}")
    cvat = export(run, workspace, task, done.release, "cvat-video")
    tracks = sum(
        len(ElementTree.parse(path).getroot().findall("track")) for path in cvat.rglob("*.xml")
    )
    if tracks == 0:
        raise SystemExit(f"{task}: the cvat-video export holds no tracks")
    run.record(task, "cvat-video", "xml.etree", "parsed (example reader)", f"{tracks} track(s)")


def _score_mot(mot: Path) -> tuple[int, str]:
    """Score each sequence against itself, and against a copy with two identities swapped.

    ``motmetrics.loadtxt`` parses the file and its accumulator and metrics score it.
    Its own IoU helper calls ``np.asfarray``, which NumPy 2 removed, so the IoU
    distances are computed here and handed to the accumulator.
    """
    mm = _require("motmetrics", "uv sync --group mot")
    numpy = _require("numpy", "numpy")
    results = []
    sequences = sorted(mot.rglob("gt/gt.txt"))
    if not sequences:
        raise SystemExit("tracking: the mot export holds no gt.txt")
    for gt_path in sequences:
        truth = mm.io.loadtxt(str(gt_path), fmt="mot15-2D")
        for swapped in (False, True):
            accumulator = mm.MOTAccumulator(auto_id=False)
            ids = sorted(truth.index.get_level_values("Id").unique())
            frames = sorted(truth.index.get_level_values("FrameId").unique())
            for frame in frames:
                rows = truth.xs(frame, level="FrameId")
                boxes = rows[["X", "Y", "Width", "Height"]].to_numpy()
                hypotheses = list(rows.index)
                if swapped and len(ids) > 1 and frame == frames[-1]:
                    hypotheses = [
                        ids[1] if h == ids[0] else ids[0] if h == ids[1] else h for h in hypotheses
                    ]
                accumulator.update(
                    list(rows.index), hypotheses, _iou_distance(numpy, boxes, boxes), frameid=frame
                )
            summary = mm.metrics.create().compute(
                accumulator,
                metrics=["mota", "idf1", "num_switches"],
                name=gt_path.parent.parent.name,
            )
            mota, idf1, switches = (
                float(summary[m].iloc[0]) for m in ("mota", "idf1", "num_switches")
            )
            if not swapped and (mota != 1.0 or idf1 != 1.0):
                raise SystemExit(
                    f"tracking: {gt_path} scored MOTA {mota}, IDF1 {idf1} against itself"
                )
            if swapped and len(ids) > 1 and switches == 0:
                raise SystemExit(f"tracking: swapping two identities in {gt_path} cost nothing")
            results.append((swapped, mota, idf1, int(switches)))
    switches = sum(r[3] for r in results if r[0])
    return len(sequences), (
        "MOTA and IDF1 1.0 against itself; swapping two identities on the last frame "
        f"costs {switches} switch(es) over the sequences"
    )


def _iou_distance(numpy: Any, a: Any, b: Any) -> Any:
    ax2, ay2 = a[:, 0] + a[:, 2], a[:, 1] + a[:, 3]
    bx2, by2 = b[:, 0] + b[:, 2], b[:, 1] + b[:, 3]
    width = numpy.clip(
        numpy.minimum(ax2[:, None], bx2) - numpy.maximum(a[:, None, 0], b[:, 0]), 0, None
    )
    height = numpy.clip(
        numpy.minimum(ay2[:, None], by2) - numpy.maximum(a[:, None, 1], b[:, 1]), 0, None
    )
    overlap = width * height
    union = (a[:, 2] * a[:, 3])[:, None] + b[:, 2] * b[:, 3] - overlap
    distance = 1.0 - overlap / union
    return numpy.where(distance > 0.5, numpy.nan, distance)


# --- point clouds -------------------------------------------------------------------


def point_cloud(run: Run, workspace: WorkspaceService) -> None:
    task = "point-cloud"
    classes = (LabelClass(name="car", geometries=(GeometryType.CUBOID_3D,)),)

    def gather(project_id: UUID) -> UUID:
        sources, ingest = SourceService(workspace), IngestService(workspace)
        batch_id: UUID | None = None
        for number, group in enumerate(GROUPS):
            folder = run.dest / "incoming" / task / group
            folder.mkdir(parents=True, exist_ok=True)
            for n in range(PER_GROUP):
                (folder / f"scan-{n}.pcd").write_bytes(pcd_scan(number * PER_GROUP + n))
            source = sources.register_point_clouds(project_id, folder, frame=ScanFrame.LIDAR_FLU)
            result = ingest.ingest(
                source.id,
                batch_id=batch_id,
                batch_name=None if batch_id else task,
                group_label=group,
            )
            if result.failed or result.batch_id is None:
                raise SystemExit(f"{task}: ingest failed: {result.failures}")
            batch_id = result.batch_id
        assert batch_id is not None
        return batch_id

    (center, size, yaw) = CAR

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        return [label(asset_id, "car", Cuboid3DGeometry(center=center, size=size, yaw=yaw))]

    def correct(annotation: Annotation) -> Annotation:
        geometry = annotation.geometry
        assert isinstance(geometry, Cuboid3DGeometry)
        x, y, z = geometry.center
        return moved(annotation, center=(x, y, z + 0.01))

    done = lifecycle(workspace, task, classes, gather, drawing(workspace, draw), correct)
    refused = _recipe_refused(workspace, done)
    run.record(task, "kitti + recipe", "preflight", "refused", refused)
    kitti = export(run, workspace, task, done.release, "kitti")
    inside, frames, reader = _check_kitti(kitti)
    run.record(
        task,
        "kitti",
        reader,
        "parsed (example reader)",
        f"{frames} frames; each exported box encloses the {inside} points the drawn cuboid does",
    )


def _recipe_refused(workspace: WorkspaceService, done: Lifecycle) -> str:
    try:
        ReleaseService(workspace).check_export(
            done.release.id,
            registry.exporter("kitti"),
            recipe=RecipeSpec(target=None, steps=(FLIP,), variants_per_asset=1),
            drivers=preprocessing_registry.drivers(),
        )
    except VisionSetError as refusal:
        return str(refusal).split(", and ", 1)[-1]
    raise SystemExit("point-cloud: a recipe over a scan export was not refused")


Vector = tuple[float, float, float]


def _check_kitti(out: Path) -> tuple[int, int, str]:
    """Count the scan's points inside each exported box, in the camera frame the label uses.

    The box is the one the devkit's ``readme.txt`` describes: ``h w l`` and a
    bottom-centre ``location`` in the rectified camera frame, turned by
    ``rotation_y`` about the camera's y axis. The points are moved there with
    ``R0_rect @ Tr_velo_to_cam``. ``pykitti`` reads the calibration and the scan
    when it is installed; the label row is parsed here either way.
    """
    try:
        kitti = __import__("pykitti.utils", fromlist=["_"])
    except ImportError:
        kitti, reader = None, "example reader"
    else:
        reader = "pykitti + example label parser"
    frames, enclosed = 0, set()
    for label_path in sorted(out.rglob("label_2/*.txt")):
        stem, fold = label_path.stem, label_path.parent.parent
        calib_path, scan_path = fold / "calib" / f"{stem}.txt", fold / "velodyne" / f"{stem}.bin"
        if kitti is not None:
            calib = {
                k: [float(v) for v in values]
                for k, values in kitti.read_calib_file(str(calib_path)).items()
            }
            scan: list[Vector] = [
                (float(row[0]), float(row[1]), float(row[2]))
                for row in kitti.load_velo_scan(str(scan_path))
            ]
        else:
            calib = _read_calib(calib_path)
            scan = _load_velo(scan_path)
        rect, velo = calib["R0_rect"], calib["Tr_velo_to_cam"]
        (row,) = [line.split() for line in label_path.read_text(encoding="utf-8").splitlines()]
        h, w, length = (float(v) for v in row[8:11])
        x, y, z = (float(v) for v in row[11:14])
        ry = float(row[14])
        c, s = math.cos(ry), math.sin(ry)
        inside = 0
        for point in scan:
            cam = [
                sum(velo[r * 4 + k] * point[k] for k in range(3)) + velo[r * 4 + 3]
                for r in range(3)
            ]
            cam = [sum(rect[r * 3 + k] * cam[k] for k in range(3)) for r in range(3)]
            dx, dy, dz = cam[0] - x, cam[1] - (y - h / 2), cam[2] - z
            along, across = dx * c - dz * s, dx * s + dz * c
            inside += abs(along) <= length / 2 and abs(across) <= w / 2 and abs(dy) <= h / 2
        drawn = sum(_inside_drawn_cuboid(point) for point in scan)
        if inside != drawn or inside == 0:
            raise SystemExit(
                f"point-cloud: {label_path} encloses {inside} points, the drawn cuboid {drawn}"
            )
        enclosed.add(inside)
        frames += 1
    if frames == 0:
        raise SystemExit("point-cloud: the kitti export holds no labels")
    return min(enclosed), frames, reader


def _inside_drawn_cuboid(point: Vector) -> bool:
    (cx, cy, cz), (length, width, height), yaw = CAR
    dx, dy, dz = point[0] - cx, point[1] - cy, point[2] - cz
    c, s = math.cos(yaw), math.sin(yaw)
    along, across = dx * c + dy * s, -dx * s + dy * c
    return abs(along) <= length / 2 and abs(across) <= width / 2 and abs(dz) <= height / 2


def _read_calib(path: Path) -> dict[str, list[float]]:
    calib = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if ":" in line:
            key, values = line.split(":", 1)
            calib[key] = [float(v) for v in values.split()]
    return calib


def _load_velo(path: Path) -> list[Vector]:
    data = path.read_bytes()
    return [struct.unpack_from("<fff", data, offset) for offset in range(0, len(data), 16)]


# --- augmentation and class balance -------------------------------------------------

BALANCED = "detection-balanced"


def balanced_detection_recipe() -> RecipeSpec:
    """The ``detection`` preset behind an ``object_safe_crop``, balanced toward the largest class.

    The crop must come before every step that moves a label, so it goes first.
    """
    preset = recipe_preset("detection").spec
    return RecipeSpec(
        target=None,
        steps=(AugmentStep(op=AugmentOp.OBJECT_SAFE_CROP), *preset.steps),
        variants_per_asset=4,
        balance=ClassBalance(policy=BalancePolicy.UNIFORM),
    )


def augmentation(run: Run, workspace: WorkspaceService) -> None:
    """Detection, imbalanced on purpose: many cars, few signs, some images with nothing."""
    task = "augmentation"
    classes = (
        LabelClass(name="car", geometries=(GeometryType.BBOX,)),
        LabelClass(name="sign", geometries=(GeometryType.BBOX,)),
    )

    def draw(index: int, asset_id: UUID) -> list[Annotation]:
        if index % 3 == 2:
            return []
        if index % 3 == 1:
            return [
                label(asset_id, "car", BboxGeometry(x=x, y=36.0, width=18.0, height=14.0))
                for x in (2.0, 23.0, 44.0)
            ]
        return [
            label(asset_id, "car", BboxGeometry(x=6.0, y=30.0, width=24.0, height=16.0)),
            label(asset_id, "sign", BboxGeometry(x=44.0, y=6.0, width=10.0, height=14.0)),
        ]

    def correct(annotation: Annotation) -> Annotation:
        return moved(annotation, x=annotation.geometry.x + 1.0)  # type: ignore[union-attr]

    done = lifecycle(
        workspace,
        task,
        classes,
        gather_stills(workspace, run.dest, task),
        drawing(workspace, draw),
        correct,
    )
    spec = balanced_detection_recipe()
    PreprocessingRecipeService(workspace).create(done.project_id, BALANCED, spec)
    run.record(
        task,
        "coco + recipe",
        "export without allow_lossy",
        "refused",
        _refused_without_consent(run, workspace, task, done.release, spec),
    )
    coco = export(
        run,
        workspace,
        task,
        done.release,
        "coco",
        recipe=(BALANCED, spec),
        project_id=done.project_id,
        folder="coco-balanced",
    )
    expected = _written_labels(_report(coco), done.release.annotation_count)
    with consumer(run, task, "coco + recipe", "pycocotools"):
        counts, variants_outside_train = {}, 0
        for fold, api in pycocotools_folds(coco):
            counts[fold] = len(api.getAnnIds())
            if not fold.endswith("train"):
                images = api.dataset["images"]
                variants_outside_train += sum("-aug" in image["file_name"] for image in images)
        if sum(counts.values()) != expected or variants_outside_train:
            raise SystemExit(
                f"{task}: pycocotools found {counts} labels and {variants_outside_train} "
                f"variants outside train; the report says {expected} labels, train only"
            )
        run.record(task, "coco + recipe", "pycocotools", "loaded", f"labels per fold {counts}")

    drivers = preprocessing_registry.drivers()
    plugin, target = resolve_target(registry.exporters(), "yolo11")
    assessment = ReleaseService(workspace).assess_recipe(
        done.release.id, plugin, spec, target=target, drivers=drivers
    )
    if assessment.counts is None or assessment.balance is None:
        raise SystemExit(f"{task}: the assessment refused the recipe: {assessment.refusal}")
    plain = export(run, workspace, task, done.release, "yolo11", target=True, folder="plain")
    augmented = export(
        run,
        workspace,
        task,
        done.release,
        "yolo11",
        target=True,
        recipe=(BALANCED, spec),
        project_id=done.project_id,
        folder="balanced",
    )
    run.record(
        task,
        "yolo11 + recipe",
        "example checks",
        "parsed (example reader)",
        _check_balanced_export(task, plain, augmented, assessment, drivers),
    )
    ultralytics_load(run, task, "yolo11 + recipe", augmented / "data.yaml", "detect")
    ultralytics_train(run, task, "yolo11 + recipe", augmented / "data.yaml", "yolo11n.yaml")


def _refused_without_consent(
    run: Run, workspace: WorkspaceService, task: str, release: Release, spec: RecipeSpec
) -> str:
    """``coco`` writes every box, so the consent the recipe asks for is the crop's alone."""
    releases, plugin = ReleaseService(workspace), registry.exporter("coco")
    drivers = preprocessing_registry.drivers()
    if releases.check_export(release.id, plugin).consent_required:
        raise SystemExit(f"{task}: coco asks for consent without a recipe")
    report = releases.check_export(release.id, plugin, recipe=spec, drivers=drivers)
    if not report.consent_required:
        raise SystemExit(f"{task}: a cropping recipe asked for no consent")
    unconsented = run.dest / "exports" / task / "coco-unconsented"
    try:
        releases.export(release.id, plugin, unconsented, recipe=spec, drivers=drivers)
    except LossyExportNotConsented:
        pass
    else:
        raise SystemExit(f"{task}: the export wrote a lossy recipe without consent")
    if unconsented.exists():
        raise SystemExit(f"{task}: the refused export left {unconsented} behind")
    return (
        f"LossyExportNotConsented for {report.excluded_annotations} dropped and "
        f"{report.degraded_annotations} cut-down label(s); {unconsented.name} never created"
    )


def _report(out: Path) -> ExportReport:
    return read_export_report((out / "visionset-export-report.json").read_bytes())


def _written_labels(report: ExportReport, release_labels: int) -> int:
    """The release's labels, plus every planned variant copy, less what the augmentation cut."""
    pre = report.preprocessing
    assert pre is not None and pre.balance is not None
    copies = sum(c.after - c.before for c in pre.balance.classes)
    return release_labels + copies - pre.augment_dropped_annotations


def _check_balanced_export(
    task: str,
    plain: Path,
    augmented: Path,
    assessment: RecipeAssessment,
    drivers: Mapping[str, Any],
) -> str:
    """Validation and test untouched, variants in train only, and the preflight's numbers kept."""

    def files(root: Path) -> dict[Path, bytes]:
        return {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def held_out(tree: dict[Path, bytes]) -> dict[Path, bytes]:
        return {path: data for path, data in tree.items() if {"val", "test"} & set(path.parts)}

    before, after = files(plain), files(augmented)
    if not held_out(before) or held_out(before) != held_out(after):
        raise SystemExit(f"{task}: validation or test differs from the export without a recipe")
    variants = [path for path in after if "-aug" in path.name]
    if any("train" not in path.parts for path in variants):
        raise SystemExit(f"{task}: a variant was written outside the train fold")

    report = _report(augmented)
    pre, counts, balance = report.preprocessing, assessment.counts, assessment.balance
    assert pre is not None and counts is not None and balance is not None
    images = [path for path in after if path.parts[0] == "images"]
    written = {
        fold: sum(fold in path.parts for path in images) for fold in ("train", "val", "test")
    }
    planned = {"train": counts.train_images, "val": counts.val_images, "test": counts.test_images}
    variant_rows = sum(row.variant > 0 for row in pre.mapping)
    if (
        pre.balance != balance
        or written != planned
        or variant_rows != counts.augmented_files
        or len([p for p in variants if p.parts[0] == "images"]) != counts.augmented_files
        or pre.augment_dropped_annotations != counts.augment_dropped_labels
    ):
        raise SystemExit(
            f"{task}: the preflight planned {planned} images, {counts.augmented_files} variants "
            f"and {counts.augment_dropped_labels} dropped copies; the export wrote {written}, "
            f"{variant_rows} and {pre.augment_dropped_annotations}"
        )
    sign = next(c for c in balance.classes if c.label_class == "sign")
    assert sign.target is not None
    if abs(sign.target - sign.after) >= abs(sign.target - sign.before):
        raise SystemExit(f"{task}: the balance did not move sign toward its target: {sign}")

    names = _data_yaml_names(augmented / "data.yaml")
    per_class: dict[str, int] = dict.fromkeys(names, 0)
    for path, data in after.items():
        if path.parts[0] == "labels" and "-aug" in path.name:
            for row in data.decode("utf-8").splitlines():
                per_class[names[int(row.split()[0])]] += 1
    copies = {c.label_class: c.after - c.before for c in balance.classes}
    if (
        any(per_class[name] > copies[name] for name in per_class)
        or sum(per_class.values()) != sum(copies.values()) - pre.augment_dropped_annotations
    ):
        raise SystemExit(
            f"{task}: variant labels written {per_class}, planned copies {copies}, "
            f"{pre.augment_dropped_annotations} dropped"
        )

    replay = replay_export_report(report, export_environment(drivers))
    if replay.outcome is not ReplayOutcome.MATCH:
        raise SystemExit(f"{task}: the export report does not replay: {replay.outcome}")
    classes = ", ".join(
        f"{c.label_class} {c.before}->{c.after} (target {c.target})" for c in balance.classes
    )
    return (
        f"held-out folds byte-identical to a plain export; {counts.augmented_files} variants, "
        f"train only, as planned; {classes}; variant labels written {per_class} "
        f"({pre.augment_dropped_annotations} cut); report replays: {replay.plans_checked} plans"
    )


# --- running it ---------------------------------------------------------------------

STEPS: dict[str, Callable[[Run, WorkspaceService], None]] = {
    "classification": classification,
    "detection": detection,
    "instance-segmentation": instance_segmentation,
    "semantic-segmentation": semantic_segmentation,
    "obb": obb,
    "pose": pose,
    "lanes": lanes,
    "tracking": tracking,
    "point-cloud": point_cloud,
    "augmentation": augmentation,
}


def main(dest: Path, *, train: bool = False, only: Sequence[str] = TASKS) -> Run:
    run = Run(dest=dest, train=train)
    print(f"VisionSet {__version__} - task workflows into {dest}", flush=True)
    with WorkspaceService.init(dest / "workspace", name="task-workflows") as workspace:
        for task in only:
            print(f"==> {task}", flush=True)
            STEPS[task](run, workspace)
            run.releases[task] = ReleaseService(workspace).resolve(task, "v1")
    return run


def _clear_previous_run(dest: Path) -> None:
    if not dest.exists():
        return
    stray = {entry.name for entry in dest.iterdir()} - {"workspace", "incoming", "exports", "runs"}
    if stray:
        raise SystemExit(f"refusing to remove {dest}: it holds {', '.join(sorted(stray))}")
    shutil.rmtree(dest)


def _arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("destination", nargs="?", type=Path)
    parser.add_argument("--train", action="store_true", help="add the short CPU training steps")
    parser.add_argument("--only", default=",".join(TASKS), help="comma-separated tasks to run")
    return parser.parse_args(argv)


if __name__ == "__main__":
    arguments = _arguments(sys.argv[1:])
    tasks = [task for task in arguments.only.split(",") if task]
    unknown = sorted(set(tasks) - set(TASKS))
    if unknown:
        raise SystemExit(f"unknown task(s) {unknown}; choose from {', '.join(TASKS)}")
    if arguments.destination is None:
        destination = DEFAULT_DEST
        _clear_previous_run(destination)
    else:
        destination = arguments.destination.resolve()
    result = main(destination, train=arguments.train, only=tasks)
    print("\nEvidence:")
    for item in result.evidence:
        print(f"  {item.task:22} {item.output:26} {item.depth:24} {item.consumer}")
