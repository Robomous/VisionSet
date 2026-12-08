"""Run the released models for real, from an installed VisionSet, and record what happened.

On demand only: never wired into CI. It downloads real weights, so it refuses to run
under ``HF_HUB_OFFLINE``. Install the candidate wheel with the ``local-inference`` extra
into a fresh environment and run this file with that environment's interpreter::

    python scripts/verify_real_inference.py --out evidence/ [--models slimsam,sam2.1]
        [--devices cpu,cuda] [--wheel dist/visionset-*.whl]

Each model gets a throwaway workspace: connections are created at the curated pinned
revision and downloaded and integrity-checked through the installed ``visionset`` CLI;
the fixture is ingested, proposals are made through the public SDK, accepted, reviewed
and released; and the release manifest is read back for the model provenance. One JSON
record per model is written to ``--out``. Exit status 1 when any check failed. The
workspaces go under ``TMPDIR``, which needs about 4 GB free for SAM 3.

The fixture is the EfficientSAM parity image (``scripts/browser_models/efficientsam/
fixture.py``): 512x384, plus its transpose at 384x512, so a swapped width and height
cannot pass. Its two hard-edged regions are the known answers.

Grounding DINO needs a photograph and the repository holds no licensed one, so it runs
only when ``--detection-image`` names one and ``--detection-licence`` states its terms.
``--detection-image fixture`` runs it on the synthetic fixture instead, which proves the
pipeline and coordinate mapping, not detection quality.

OWLv2 and OWL-ViT run the same flow as Grounding DINO. Their sigmoid scores run lower
than Grounding DINO's, so ``--detection-floor`` sets the ``minimum_confidence`` the
interactive detection and ``batch pre-label`` ask with (default: each surface's own).
``--detection-absent PHRASE`` names something the photograph does not show; every
text-prompted model must then answer it with no candidate on every image.

The RF-DETR checkpoints detect COCO categories only, so they need a photograph and a
``--detection-phrase`` that names a COCO category (``cup``, ``person``); the synthetic
fixture holds none and is skipped for them. They are asked with the schema's class list:
one proposal on the first image is accepted through ``inference propose`` and
``inference accept --only``, and ``batch pre-label`` labels the rest.

The D-FINE COCO checkpoints run the RF-DETR flow unchanged. Their heads spell six COCO
categories the older way (``sofa``, ``diningtable``, ``tvmonitor``, ``pottedplant``,
``motorbike``, ``aeroplane``), so ``--detection-phrase`` must use that spelling for those.

The RF-DETR-Seg checkpoints run the same flow and answer in masks. With no answer key
for a photograph, each mask is checked to be the picture's size and non-empty, the
proposals to be distinct instances, and the best mask of the phrase's class on the
transpose, transposed back, to cover the photograph's best one at mask IoU of at
least 0.8, which a swapped axis in the upsampling could not reach.

The UperNet ConvNeXt checkpoints run the same flow for ``semantic`` and answer ADE20K's
150 categories, so ``--detection-phrase`` names one of them (``wall``, ``floor``) and
``--semantic-classes`` adds more to the schema. Each picture's masks must be one per
class, at the picture's size, with no pixel in two. The transpose's agreement is
recorded but not held to a floor: a scene parser labels a room turned on its side
differently, so it measures the model rather than the coordinate mapping.

SigLIP 2 tags whole images, so it needs photographs with an answer key:
``--classification-key KEY.json`` names images in its own directory, the labels each
one shows (``present``), labels none of them shows (``absent``) and their ``licence``.
The schema is every label named. On each device, before any weights load, ``detect``,
``segment`` and a bbox-only ask are refused with typed errors; then each image's top
label must be one it shows and every absent label must score under
``CLASSIFY_LOW_FLOOR``; raising the floor must shrink the tag set; ``single_label``
answers at most the argmax; case and separator variants of a label are tagged once,
under the schema's spelling; a second runner reproduces the scores within
``CLASSIFY_REPEAT_TOLERANCE``; an fp16 connection is measured against fp32 on CUDA;
``propose`` and ``batch pre-label`` write exactly the runner's tags.

RTMPose-m (``rtmpose-m``) is a top-down pose model, so it runs behind D-FINE small as a
detector-and-pose pipeline: it needs a photograph of people and ``--detection-phrase
person``. The schema is one ``person`` keypoints class with COCO's 17 names. Its
environment needs ONNX Runtime besides the ``local-inference`` runtime: ``pip install
"visionset[onnx]"`` for the CPU, or for CUDA ``pip uninstall -y onnxruntime && pip
install "onnxruntime-gpu[cuda,cudnn]==1.29.0"``. On each device ``inference propose
--pose`` must answer at least one person on the photograph and on its transpose, each
proposal 17 points inside the picture, a confidence in (0, 1], no visibility, and both
stages in ``origin.components``. Every proposal is accepted and released. The
transpose's best pose, transposed back, is compared to the photograph's and recorded,
not held to a floor: a person on their side is a different picture to a pose model.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
FIXTURE_MODULE = REPO / "scripts" / "browser_models" / "efficientsam" / "fixture.py"
SAM_IOU_FLOOR = 0.8
DINO_IOU_FLOOR = 0.5
SEG_TRANSPOSE_IOU_FLOOR = 0.8
CLASSIFY_LOW_FLOOR = 0.001
CLASSIFY_HIGH_FLOOR = 0.3
CLASSIFY_REPEAT_TOLERANCE = 1e-5


@dataclass(frozen=True)
class ModelSpec:
    key: str
    model_id: str
    capability: str
    access: str
    produces: str = "bbox"
    task: str = ""


MODELS: tuple[ModelSpec, ...] = (
    ModelSpec("slimsam", "Zigeng/SlimSAM-uniform-77", "point_suggest", "open"),
    ModelSpec("sam2.1", "facebook/sam2.1-hiera-tiny", "point_suggest", "open"),
    ModelSpec(
        "sam3",
        "facebook/sam3",
        "point_suggest",
        "gated: accept the SAM licence on the model page, then set HF_TOKEN",
    ),
    ModelSpec("grounding-dino", "IDEA-Research/grounding-dino-tiny", "text_detect", "open"),
    ModelSpec("rf-detr-nano", "Roboflow/rf-detr-nano", "class_list", "open"),
    ModelSpec("rf-detr-small", "Roboflow/rf-detr-small", "class_list", "open"),
    ModelSpec("rf-detr-medium", "Roboflow/rf-detr-medium", "class_list", "open"),
    ModelSpec("rf-detr-large", "Roboflow/rf-detr-large", "class_list", "open"),
    *(
        ModelSpec(
            f"rf-detr-seg-{size}", f"Roboflow/rf-detr-seg-{size}", "class_list", "open", "mask"
        )
        for size in ("nano", "small", "medium", "large", "xlarge", "xxlarge")
    ),
    *(
        ModelSpec(f"dfine-{size}", f"ustc-community/dfine-{size}-coco", "class_list", "open")
        for size in ("small", "medium", "large", "xlarge")
    ),
    ModelSpec(
        "siglip2-base",
        "google/siglip2-base-patch16-224",
        "text_classify",
        "open",
        "classification_tag",
    ),
    ModelSpec("owlv2-base", "google/owlv2-base-patch16-ensemble", "text_detect", "open"),
    ModelSpec("owlvit-base", "google/owlvit-base-patch32", "text_detect", "open"),
    *(
        ModelSpec(
            f"upernet-convnext-{size}",
            f"openmmlab/upernet-convnext-{size}",
            "class_list",
            "open",
            "mask",
            "semantic",
        )
        for size in ("tiny", "base")
    ),
    ModelSpec(
        "rtmpose-m",
        "robomous/rtmpose-m-coco-256x192",
        "box_suggest",
        "open",
        "keypoints",
        "pose",
    ),
)
POSE_DETECTOR = next(spec for spec in MODELS if spec.key == "dfine-small")
COCO_KEYPOINTS = (
    "nose",
    "left_eye",
    "right_eye",
    "left_ear",
    "right_ear",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
    "left_hip",
    "right_hip",
    "left_knee",
    "right_knee",
    "left_ankle",
    "right_ankle",
)


@dataclass(frozen=True)
class Region:
    label: str
    mask: np.ndarray
    click: tuple[float, float]

    def box(self) -> tuple[float, float, float, float]:
        ys, xs = np.nonzero(self.mask)
        return (float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1))

    def box_mask(self) -> np.ndarray:
        ys, xs = np.nonzero(self.mask)
        extent = np.zeros_like(self.mask)
        extent[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1] = True
        return extent


@dataclass(frozen=True)
class FixtureImage:
    name: str
    pixels: np.ndarray
    regions: tuple[Region, ...]
    licence: str

    @property
    def width(self) -> int:
        return int(self.pixels.shape[1])

    @property
    def height(self) -> int:
        return int(self.pixels.shape[0])


@dataclass
class Record:
    model: ModelSpec
    revision: str | None = None
    commands: list[str] = field(default_factory=list)
    runs: list[dict[str, Any]] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    blocker: str | None = None
    skipped: str | None = None


class Check(Exception):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise Check(message)


# --- fixture ----------------------------------------------------------------


def _fixture_module() -> Any:
    spec = importlib.util.spec_from_file_location("efficientsam_fixture", FIXTURE_MODULE)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {FIXTURE_MODULE}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_images() -> tuple[FixtureImage, ...]:
    f = _fixture_module()
    pixels = f.reference_image()
    digest = hashlib.sha256(pixels.tobytes()).hexdigest()
    if digest != f.REFERENCE_IMAGE_SHA256:
        raise SystemExit(f"fixture drifted: {digest} != {f.REFERENCE_IMAGE_SHA256}")
    yy, xx = np.mgrid[0 : f.HEIGHT, 0 : f.WIDTH]
    circle = (xx - f.CIRCLE_CENTER_X) ** 2 + (yy - f.CIRCLE_CENTER_Y) ** 2 <= f.CIRCLE_RADIUS**2
    rect = (xx >= f.RECT_X0) & (xx < f.RECT_X1) & (yy >= f.RECT_Y0) & (yy < f.RECT_Y1)
    rect_click = ((f.RECT_X0 + f.RECT_X1) / 2, (f.RECT_Y0 + f.RECT_Y1) / 2)
    circle_click = (float(f.CIRCLE_CENTER_X), float(f.CIRCLE_CENTER_Y))
    licence = "generated by scripts/browser_models/efficientsam/fixture.py (repository licence)"
    landscape = FixtureImage(
        "a-landscape.png",
        pixels,
        (Region("rectangle", rect, rect_click), Region("circle", circle, circle_click)),
        licence,
    )
    portrait = FixtureImage(
        "b-portrait.png",
        np.ascontiguousarray(pixels.transpose(1, 0, 2)),
        (Region("rectangle", rect.T, (rect_click[1], rect_click[0])),),
        licence,
    )
    return landscape, portrait


def detection_images(path: str, licence: str | None, phrase: str) -> tuple[FixtureImage, ...]:
    if path == "fixture":
        return fixture_images()
    if not licence:
        raise SystemExit("--detection-licence is required with a --detection-image")
    with Image.open(path) as opened:
        pixels = np.asarray(opened.convert("RGB"))
    empty = np.zeros(pixels.shape[:2], dtype=bool)
    region = Region(phrase, empty, (0.0, 0.0))
    original = FixtureImage("a-photo.png", pixels, (region,), licence)
    mirrored = FixtureImage(
        "b-photo-transposed.png",
        np.ascontiguousarray(pixels.transpose(1, 0, 2)),
        (Region(phrase, empty.T, (0.0, 0.0)),),
        licence,
    )
    return original, mirrored


@dataclass(frozen=True)
class ClassificationKey:
    present: dict[str, tuple[str, ...]]
    absent: tuple[str, ...]

    @property
    def labels(self) -> tuple[str, ...]:
        named = {label for shown in self.present.values() for label in shown}
        return tuple(sorted(named | set(self.absent)))


def classification_images(key_path: Path) -> tuple[tuple[FixtureImage, ...], ClassificationKey]:
    document = json.loads(key_path.read_text(encoding="utf-8"))
    licence = document.get("licence")
    if not licence:
        raise SystemExit(f"{key_path} states no licence")
    images: list[FixtureImage] = []
    present: dict[str, tuple[str, ...]] = {}
    for filename, shown in sorted(document["present"].items()):
        with Image.open(key_path.parent / filename) as opened:
            pixels = np.asarray(opened.convert("RGB"))
        name = f"{Path(filename).stem}.png"
        images.append(FixtureImage(name, pixels, (), licence))
        present[name] = tuple(shown)
    key = ClassificationKey(present, tuple(document["absent"]))
    overlap = set(key.absent) & {label for shown in present.values() for label in shown}
    if overlap:
        raise SystemExit(f"{key_path}: {sorted(overlap)} both present and absent")
    return tuple(images), key


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = int(np.logical_or(a, b).sum())
    return int(np.logical_and(a, b).sum()) / union if union else 0.0


def raster(geometry: Any, width: int, height: int) -> np.ndarray:
    canvas = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(canvas)
    if geometry.type == "polygon":
        draw.polygon([(float(x), float(y)) for x, y in geometry.points], fill=1)
    elif geometry.type == "bbox":
        x, y, w, h = geometry.x, geometry.y, geometry.width, geometry.height
        draw.rectangle([x, y, x + w - 1, y + h - 1], fill=1)
    elif geometry.type == "mask":
        from visionset.kernel.domain import mask_rows

        if tuple(geometry.size) != (height, width):
            raise Check(f"a {geometry.size} mask on a {height}x{width} picture")
        return (
            np.frombuffer(b"".join(mask_rows(geometry)), dtype=np.uint8)
            .reshape(height, width)
            .astype(bool)
        )
    else:
        raise Check(f"unexpected geometry {geometry.type!r}")
    return np.asarray(canvas, dtype=bool)


# --- the installed package --------------------------------------------------


def installed_versions() -> dict[str, Any]:
    import huggingface_hub
    import torch
    import transformers

    import visionset

    origin = Path(visionset.__file__).resolve()
    if REPO / "src" in origin.parents:
        raise SystemExit(f"visionset imports from the source tree ({origin}); install the wheel")
    gpus = [
        {"index": i, "name": torch.cuda.get_device_name(i)}
        for i in range(torch.cuda.device_count())
    ]
    return {
        "visionset": getattr(visionset, "__version__", None),
        "visionset_path": str(origin.parent),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "torch": torch.__version__,
        "torch_cuda": torch.version.cuda,
        "transformers": transformers.__version__,
        "huggingface_hub": huggingface_hub.__version__,
        "gpus": gpus,
    }


@dataclass
class Cli:
    workspace: Path
    record: Record
    secrets: tuple[str, ...]

    def run(self, *args: str, workspace: bool = True) -> Any:
        executable = Path(sys.executable).parent / "visionset"
        tail = ["--json", *(["--workspace"] if workspace else [])]
        argv = [str(executable), *args, *tail, *([str(self.workspace)] if workspace else [])]
        self.record.commands.append(
            " ".join(["visionset", *args, *tail, *(["<workspace>"] if workspace else [])])
        )
        done = subprocess.run(argv, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            detail = self.scrub(done.stderr.strip()[-2000:])
            raise Check(f"visionset {' '.join(args)} exited {done.returncode}: {detail}")
        return json.loads(done.stdout)

    def scrub(self, text: str) -> str:
        for secret in self.secrets:
            if secret:
                text = text.replace(secret, "<redacted>")
        return text


@contextmanager
def timed(into: dict[str, float], name: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        into[name] = round(time.perf_counter() - start, 3)


def curated_revision(cli: Cli, model_id: str) -> str:
    providers = cli.run("inference", "providers", workspace=False)
    for provider in providers["items"]:
        for entry in provider["curated"]:
            if entry["model_id"] == model_id:
                return str(entry["model_revision"])
    raise Check(f"{model_id} is not curated by any installed provider")


def connection_for(
    cli: Cli,
    spec: ModelSpec,
    revision: str,
    device: str,
    timings: dict[str, float],
    precision: str = "fp32",
) -> tuple[UUID, int]:
    name = f"{spec.key}-{device}" + ("" if precision == "fp32" else f"-{precision}")
    created = cli.run(
        "inference",
        "create",
        name,
        "--type",
        "local",
        "--model",
        spec.model_id,
        "--revision",
        revision,
        "--device",
        device,
        "--precision",
        precision,
    )
    with timed(timings, "download_s"):
        ready = cli.run("inference", "download", name)
    require(ready["model_revision"] == revision, "download changed the pinned revision")
    with timed(timings, "check_integrity_s"):
        report = cli.run("inference", "check-integrity", name)
    files = int(report.get("files_checked", 0))
    require(files > 0, f"check-integrity read no files: {report}")
    return UUID(created["id"]), files


# --- the workflow -----------------------------------------------------------


@dataclass(frozen=True)
class Project:
    project_id: UUID
    dataset_id: UUID
    batch_id: UUID
    job_id: UUID
    assets: dict[str, UUID]


def make_project(
    workspace_root: Path,
    name: str,
    images: Sequence[FixtureImage],
    geometry: Any,
    labels: Sequence[str] | None = None,
    keypoints: Sequence[str] | None = None,
) -> Project:
    from visionset.kernel.domain import BySize, KeypointSpec, LabelClass
    from visionset.kernel.services import (
        BatchService,
        IngestService,
        JobService,
        ProjectService,
        SchemaService,
        SourceService,
        WorkspaceService,
    )

    incoming = workspace_root.parent / f"incoming-{name}"
    incoming.mkdir(parents=True)
    for image in images:
        Image.fromarray(image.pixels).save(incoming / image.name)
    if labels is None:
        labels = sorted({region.label for image in images for region in image.regions})
    with WorkspaceService.open(workspace_root) as workspace:
        projects = ProjectService(workspace)
        project = projects.create(name)
        SchemaService(workspace).create_version(
            project.id,
            tuple(
                LabelClass(
                    name=label,
                    geometries=(geometry,),
                    keypoints=None if keypoints is None else KeypointSpec(names=tuple(keypoints)),
                )
                for label in labels
            ),
        )
        source = SourceService(workspace).register_images(project.id, incoming)
        ingested = IngestService(workspace).ingest(source.id, batch_name="evidence")
        batch_id = ingested.batch_id
        if batch_id is None:
            raise Check("ingest made no batch")
        batches = BatchService(workspace)
        batches.approve(batch_id, BySize(size=len(images)))
        batches.start(batch_id)
        (job,) = batches.jobs(batch_id)
        JobService(workspace).start(job.id)
        by_name = {Path(asset.uri).name: asset for asset in ingested.assets}
        for image in images:
            asset = by_name[image.name]
            require(
                (asset.width, asset.height) == (image.width, image.height),
                f"{image.name} ingested as {asset.width}x{asset.height}",
            )
        return Project(
            project.id,
            projects.get_dataset(project.id).id,
            batch_id,
            job.id,
            {image.name: by_name[image.name].id for image in images},
        )


def review_and_release(
    workspace_root: Path, project: Project, expected_ref: str, tag: str
) -> dict[str, Any]:
    from visionset.kernel.domain import AssetProgress
    from visionset.kernel.services import (
        BatchService,
        DatasetService,
        JobService,
        ProjectService,
        ReleaseService,
        WorkspaceService,
    )

    with WorkspaceService.open(workspace_root) as workspace:
        jobs = JobService(workspace)
        for asset_id in project.assets.values():
            progress = jobs.get(project.job_id).progress[asset_id]
            if progress is AssetProgress.PRE_LABELED:
                jobs.mark(project.job_id, asset_id, AssetProgress.ANNOTATED)
            jobs.mark(project.job_id, asset_id, AssetProgress.REVIEW_PENDING)
            jobs.mark(project.job_id, asset_id, AssetProgress.ACCEPTED)
        jobs.complete(project.job_id)
        BatchService(workspace).complete(project.batch_id)
        promoted = DatasetService(workspace).promote(
            project.batch_id, actor="verify_real_inference"
        )
        require(len(promoted) == len(project.assets), f"promoted {len(promoted)} assets")
        releases = ReleaseService(workspace)
        release = releases.publish(project.dataset_id, tag)
        verification = releases.verify(release.id)
        require(verification.ok, f"release verification failed: {verification}")
        manifest = releases.manifest(release.id)
        labels = [label for asset in manifest.assets for label in asset.annotations]
        require(bool(labels), "the release holds no annotations")
        for label in labels:
            require(label.provenance == "model", f"manifest provenance {label.provenance!r}")
            require(label.model_ref == expected_ref, f"manifest model_ref {label.model_ref!r}")
            require(
                label.confidence is not None and 0.0 <= label.confidence <= 1.0,
                f"manifest confidence {label.confidence!r}",
            )
        stored = ReleaseService(workspace).list(
            ProjectService(workspace).get_dataset(project.project_id).id
        )
        require(any(r.id == release.id for r in stored), "release not listed")
        return {
            "tag": release.tag,
            "manifest_hash": release.manifest_hash,
            "manifest_version": manifest.manifest_version,
            "assets": release.asset_count,
            "annotations": release.annotation_count,
            "model_refs": sorted({label.model_ref or "" for label in labels}),
            "verified_blobs": verification.checked,
        }


def suggest_and_accept(
    workspace_root: Path,
    project: Project,
    connection_id: UUID,
    images: Sequence[FixtureImage],
    expected_ref: str,
) -> list[dict[str, Any]]:
    from visionset.inference import suggest
    from visionset.kernel.domain import Annotation, GeometryType, PointPrompt, PolygonGeometry
    from visionset.kernel.services import AnnotationService, WorkspaceService

    results: list[dict[str, Any]] = []
    with WorkspaceService.open(workspace_root) as workspace:
        annotations = AnnotationService(workspace)
        for image in images:
            for region in image.regions:
                start = time.perf_counter()
                answer = suggest(
                    workspace,
                    project_id=project.project_id,
                    asset_id=project.assets[image.name],
                    connection_id=connection_id,
                    prompt=PointPrompt(positive=(region.click,)),
                    allowed=(GeometryType.POLYGON,),
                )
                seconds = round(time.perf_counter() - start, 3)
                where = f"{image.name} {region.label} click {region.click}"
                require(
                    answer.model_ref == expected_ref, f"{where}: model_ref {answer.model_ref!r}"
                )
                require(bool(answer.shapes), f"{where}: no shape proposed")
                require(0.0 <= answer.confidence <= 1.0, f"{where}: confidence {answer.confidence}")
                geometry = answer.shapes[0].geometry
                if not isinstance(geometry, PolygonGeometry):
                    raise Check(f"{where}: asked for a polygon, got {geometry.type!r}")
                mask = raster(geometry, image.width, image.height)
                score = iou(mask, region.mask)
                ys, xs = np.nonzero(mask)
                results.append(
                    {
                        "image": image.name,
                        "size": [image.width, image.height],
                        "region": region.label,
                        "click": list(region.click),
                        "iou": round(score, 4),
                        "confidence": round(float(answer.confidence), 4),
                        "shapes": len(answer.shapes),
                        "vertices": len(geometry.points),
                        "mask_extent": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
                        "expected_extent": list(region.box()),
                        "seconds": seconds,
                    }
                )
                require(score >= SAM_IOU_FLOOR, f"{where}: IoU {score:.3f} < {SAM_IOU_FLOOR}")
                annotations.add(
                    project.job_id,
                    [
                        Annotation(
                            asset_id=project.assets[image.name],
                            label_class=region.label,
                            schema_version=1,
                            geometry=geometry,
                            provenance="model",
                            model_ref=answer.model_ref,
                            confidence=answer.confidence,
                        )
                    ],
                )
    return results


def detect_interactive(
    workspace_root: Path,
    project: Project,
    connection_id: UUID,
    images: Sequence[FixtureImage],
    expected_ref: str,
    known: bool,
    floor: float | None = None,
    absent: str | None = None,
) -> list[dict[str, Any]]:
    from visionset.inference import detect
    from visionset.kernel.domain import BboxGeometry, GeometryType
    from visionset.kernel.services import WorkspaceService

    results: list[dict[str, Any]] = []
    with WorkspaceService.open(workspace_root) as workspace:
        for image in images:
            for region in image.regions:
                start = time.perf_counter()
                floor_kwargs = {} if floor is None else {"minimum_confidence": floor}
                answer = detect(
                    workspace,
                    project_id=project.project_id,
                    asset_id=project.assets[image.name],
                    connection_id=connection_id,
                    label_class=region.label,
                    allowed=(GeometryType.BBOX,),
                    **floor_kwargs,
                )
                seconds = round(time.perf_counter() - start, 3)
                where = f"{image.name} detect {region.label!r}"
                require(
                    answer.model_ref == expected_ref, f"{where}: model_ref {answer.model_ref!r}"
                )
                require(bool(answer.candidates), f"{where}: no candidate")
                top = answer.candidates[0]
                require(0.0 <= top.confidence <= 1.0, f"{where}: confidence {top.confidence}")
                box = top.geometry
                if not isinstance(box, BboxGeometry):
                    raise Check(f"{where}: asked for a box, got {box.type!r}")
                require(
                    box.x >= 0
                    and box.y >= 0
                    and box.x + box.width <= image.width + 0.5
                    and box.y + box.height <= image.height + 0.5,
                    f"{where}: box {box} outside {image.width}x{image.height}",
                )
                entry: dict[str, Any] = {
                    "image": image.name,
                    "size": [image.width, image.height],
                    "phrase": answer.phrase,
                    "candidates": len(answer.candidates),
                    "top_confidence": round(top.confidence, 4),
                    "top_box": [round(v, 1) for v in (box.x, box.y, box.width, box.height)],
                    "seconds": seconds,
                }
                if absent is not None:
                    start = time.perf_counter()
                    nothing = detect(
                        workspace,
                        project_id=project.project_id,
                        asset_id=project.assets[image.name],
                        connection_id=connection_id,
                        label_class=region.label,
                        allowed=(GeometryType.BBOX,),
                        phrase=absent,
                        **floor_kwargs,
                    )
                    entry["absent"] = {
                        "phrase": absent,
                        "candidates": len(nothing.candidates),
                        "seconds": round(time.perf_counter() - start, 3),
                    }
                    require(
                        not nothing.candidates,
                        f"{image.name} detect {absent!r}: {len(nothing.candidates)} candidates "
                        f"for a phrase the picture does not show",
                    )
                if known:
                    best = max(
                        iou(raster(c.geometry, image.width, image.height), region.box_mask())
                        for c in answer.candidates
                    )
                    entry["best_iou"] = round(best, 4)
                    entry["expected_extent"] = list(region.box())
                    results.append(entry)
                    require(best >= DINO_IOU_FLOOR, f"{where}: best IoU {best:.3f}")
                else:
                    results.append(entry)
    return results


def propose_and_accept(
    cli: Cli,
    connection: str,
    project: Project,
    image: FixtureImage,
    expected_ref: str,
    produces: str = "bbox",
    prefer: str | None = None,
) -> dict[str, Any]:
    """Proposals for one picture; the top one is accepted, of class ``prefer`` when there is one."""
    from visionset.kernel.domain import MaskGeometry

    asset = str(project.assets[image.name])
    start = time.perf_counter()
    document = cli.run("inference", "propose", str(project.job_id), asset, connection)
    seconds = round(time.perf_counter() - start, 3)
    proposals = document.get("proposals", [])
    require(bool(proposals), f"{image.name}: nothing proposed")
    for proposal in proposals:
        require(
            proposal["geometry"]["type"] == produces,
            f"{image.name}: a {proposal['geometry']['type']} proposal",
        )
    require(
        len({proposal["id"] for proposal in proposals}) == len(proposals),
        f"{image.name}: two proposals share an id",
    )
    require(
        document["origin"]["model_ref"] == expected_ref,
        f"{image.name}: proposal model_ref {document['origin']['model_ref']!r}",
    )
    source = cli.workspace.parent / f"proposal-{connection}.json"
    source.write_text(json.dumps(document), encoding="utf-8")
    top = max(
        proposals,
        key=lambda proposal: (proposal["label_class"] == prefer, proposal["confidence"]),
    )
    accepted = cli.run("inference", "accept", str(source), "--only", top["id"])
    written = accepted.get("written", [])
    require([one["id"] for one in written] == [top["id"]], f"{image.name}: accept wrote {accepted}")
    return {
        "image": image.name,
        "seconds": seconds,
        "proposed": [
            {
                "label": proposal["label_class"],
                "confidence": round(proposal["confidence"], 4),
                **(
                    _mask_summary(MaskGeometry.model_validate(proposal["geometry"]), image)
                    if produces == "mask"
                    else {
                        "box": [
                            round(proposal["geometry"][key], 1)
                            for key in ("x", "y", "width", "height")
                        ]
                    }
                ),
            }
            for proposal in proposals
        ],
        "accepted": 1,
    }


def _mask_summary(geometry: Any, image: FixtureImage) -> dict[str, Any]:
    pixels = raster(geometry, image.width, image.height)
    area = int(pixels.sum())
    require(area > 0, f"{image.name}: an empty mask")
    ys, xs = np.nonzero(pixels)
    return {
        "mask_area": area,
        "mask_box": [
            int(xs.min()),
            int(ys.min()),
            int(xs.max() - xs.min() + 1),
            int(ys.max() - ys.min() + 1),
        ],
    }


def transposed_mask_agreement(
    workspace_root: Path,
    project: Project,
    images: Sequence[FixtureImage],
    phrase: str,
    gate: bool = True,
) -> dict[str, Any]:
    """The best mask of ``phrase`` on the transpose, transposed back, against the photograph's.

    Recorded without a floor when ``gate`` is off: a scene parser labels a room turned on
    its side differently, so the agreement measures the model, not the coordinate mapping.
    """
    from visionset.kernel.services import AnnotationService, WorkspaceService

    original, transposed = images
    best: list[np.ndarray] = []
    with WorkspaceService.open(workspace_root) as workspace:
        annotations = AnnotationService(workspace)
        for image in (original, transposed):
            labels = [
                label
                for label in annotations.for_asset(project.job_id, project.assets[image.name])
                if label.label_class == phrase and label.geometry.type == "mask"
            ]
            require(bool(labels), f"{image.name}: no {phrase} mask")
            top = max(labels, key=lambda label: label.confidence or 0.0)
            best.append(raster(top.geometry, image.width, image.height))
    agreement = iou(best[0], best[1].T)
    require(
        not gate or agreement >= SEG_TRANSPOSE_IOU_FLOOR,
        f"the transpose's {phrase} mask covers the photograph's at IoU {agreement:.3f}",
    )
    return {"transpose_mask_iou": round(agreement, 4)}


def exclusive_masks(
    workspace_root: Path, project: Project, images: Sequence[FixtureImage]
) -> list[dict[str, Any]]:
    """Each picture's semantic masks: native size, one class each, no pixel owned twice."""
    from visionset.kernel.services import AnnotationService, WorkspaceService

    results: list[dict[str, Any]] = []
    with WorkspaceService.open(workspace_root) as workspace:
        annotations = AnnotationService(workspace)
        for image in images:
            labels = annotations.for_asset(project.job_id, project.assets[image.name])
            masks = [label for label in labels if label.geometry.type == "mask"]
            require(len(masks) == len(labels), f"{image.name}: a semantic label that is no mask")
            classes = [label.label_class for label in masks]
            require(len(set(classes)) == len(classes), f"{image.name}: two masks of one class")
            owned = np.zeros((image.height, image.width), dtype=np.int32)
            for label in masks:
                owned += raster(label.geometry, image.width, image.height)
            require(int(np.max(owned)) <= 1, f"{image.name}: a pixel owned by two masks")
            results.append(
                {
                    "image": image.name,
                    "size": [image.width, image.height],
                    "classes": sorted(classes),
                    "owned_fraction": round(float(owned.mean()), 4),
                }
            )
    return results


def pre_label_batch(
    cli: Cli,
    connection: str,
    workspace_root: Path,
    project: Project,
    images: Sequence[FixtureImage],
    expected_ref: str,
    known: bool,
    floor: float | None = None,
) -> dict[str, Any]:
    from visionset.kernel.domain import AssetProgress
    from visionset.kernel.services import AnnotationService, JobService, WorkspaceService

    start = time.perf_counter()
    floor_args = () if floor is None else ("--minimum-confidence", str(floor))
    outcome = cli.run("batch", "pre-label", str(project.batch_id), connection, *floor_args)
    seconds = round(time.perf_counter() - start, 3)
    require(outcome["annotations_written"] > 0, f"pre-label wrote nothing: {outcome}")
    per_asset: list[dict[str, Any]] = []
    with WorkspaceService.open(workspace_root) as workspace:
        jobs = JobService(workspace)
        annotations = AnnotationService(workspace)
        progress = jobs.get(project.job_id).progress
        for image in images:
            asset_id = project.assets[image.name]
            labels = annotations.for_asset(project.job_id, asset_id)
            require(
                progress[asset_id] is AssetProgress.PRE_LABELED,
                f"{image.name} is {progress[asset_id].value} after pre-label",
            )
            require(bool(labels), f"{image.name}: pre-label wrote no label")
            for label in labels:
                require(label.provenance == "model", f"{image.name}: provenance {label.provenance}")
                require(label.model_ref == expected_ref, f"{image.name}: {label.model_ref!r}")
            entry: dict[str, Any] = {
                "image": image.name,
                "labels": len(labels),
                "boxes": [
                    [label.label_class, round(label.confidence or 0.0, 4)]
                    + [
                        round(getattr(label.geometry, key), 1)
                        for key in ("x", "y", "width", "height")
                    ]
                    for label in labels
                    if label.geometry.type == "bbox"
                ],
                "masks": [
                    [label.label_class, round(label.confidence or 0.0, 4)]
                    + list(_mask_summary(label.geometry, image).values())
                    for label in labels
                    if label.geometry.type == "mask"
                ],
            }
            if known:
                for region in image.regions:
                    mine = [label for label in labels if label.label_class == region.label]
                    best = max(
                        (
                            iou(raster(lb.geometry, image.width, image.height), region.box_mask())
                            for lb in mine
                        ),
                        default=0.0,
                    )
                    entry[f"best_iou_{region.label}"] = round(best, 4)
                    require(best >= DINO_IOU_FLOOR, f"{image.name} {region.label}: IoU {best:.3f}")
            per_asset.append(entry)
    return {
        "seconds": seconds,
        "annotations_written": outcome["annotations_written"],
        "assets": per_asset,
    }


def classify_checks(
    workspace_root: Path,
    project: Project,
    connections: dict[str, tuple[str, UUID]],
    images: Sequence[FixtureImage],
    key: ClassificationKey,
    expected_ref: str,
    device: str,
) -> dict[str, Any]:
    import torch

    from visionset.inference import ProviderPool, propose, resident
    from visionset.inference.rfdetr_provider import normalized
    from visionset.kernel.domain import (
        GeometryType,
        LabelPolicy,
        PredictionRequest,
        PredictionTarget,
        Task,
        TextPrompt,
    )
    from visionset.kernel.errors import GeometryNotProduced, UnsupportedTask
    from visionset.kernel.services import (
        InferenceConnectionService,
        IngestService,
        WorkspaceService,
    )

    cuda = device.startswith("cuda")
    index = torch.device(device).index or 0
    labels = key.labels
    result: dict[str, Any] = {"labels": list(labels)}
    with WorkspaceService.open(workspace_root) as workspace:
        connected = InferenceConnectionService(workspace)
        connection = connected.get(connections["fp32"][1])
        ingest = IngestService(workspace)
        targets = []
        for image in images:
            asset = ingest.asset(project.project_id, project.assets[image.name])
            with ingest.open_content(asset) as handle:
                content = handle.read()
            targets.append(
                PredictionTarget(asset_id=asset.id, content=content, media_type="image/png")
            )

        def ask(
            runner: Any,
            phrases: Sequence[str],
            floor: float,
            policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
        ) -> list[dict[str, float]]:
            request = PredictionRequest(
                targets=tuple(targets),
                prompt=TextPrompt(phrases=tuple(phrases)),
                minimum_confidence=floor,
                label_policy=policy,
            )
            answers = list(runner.predict(request))
            require(
                [a.asset_id for a in answers] == [t.asset_id for t in targets],
                "answers out of order",
            )
            for answer in answers:
                require(answer.model_ref == expected_ref, f"model_ref {answer.model_ref!r}")
                for tag in answer.regions:
                    require(tag.geometry.type == "classification_tag", f"a {tag.geometry.type}")
                    require(tag.confidence >= floor, f"{tag.label} {tag.confidence} under {floor}")
            return [{tag.label: tag.confidence for tag in answer.regions} for answer in answers]

        first = project.assets[images[0].name]
        isolated = ProviderPool()
        allocated = torch.cuda.memory_allocated(index) if cuda else None
        refusals: dict[str, str] = {}
        asks: tuple[tuple[str, dict[str, Any], type[Exception]], ...] = (
            ("propose task=detect", {"task": Task.DETECT}, UnsupportedTask),
            ("propose task=segment", {"task": Task.SEGMENT}, UnsupportedTask),
            (
                "propose geometries=bbox",
                {"geometries": frozenset({GeometryType.BBOX})},
                GeometryNotProduced,
            ),
        )
        for name, extra, expected in asks:
            try:
                propose(
                    workspace,
                    job_id=project.job_id,
                    asset_id=first,
                    connection_id=connection.id,
                    pool=isolated,
                    **extra,
                )
            except expected as exc:
                refusals[name] = type(exc).__name__
            else:
                raise Check(f"{name} was not refused")
        require(isolated.builds == 0, f"a refused propose built {isolated.builds} runner(s)")
        unloaded: Any = isolated.get(connection, workspace_root=workspace.root)
        for task in (Task.DETECT, Task.SEGMENT):
            request = PredictionRequest(
                targets=tuple(targets[:1]), prompt=TextPrompt(phrases=labels), task=task
            )
            try:
                next(iter(unloaded.predict(request)))
            except UnsupportedTask as exc:
                refusals[f"predict task={task.value}"] = type(exc).__name__
            else:
                raise Check(f"predict task={task.value} was not refused")
        if cuda:
            after = torch.cuda.memory_allocated(index)
            require(after == allocated, f"refusals allocated {after - (allocated or 0)} bytes")
        result["refusals"] = refusals
        result["refusal_memory_delta_bytes"] = 0 if cuda else None

        live = resident().get(connection, workspace_root=workspace.root)
        start = time.perf_counter()
        scores = ask(live, labels, 0.0)
        result["first_predict_s"] = round(time.perf_counter() - start, 3)
        start = time.perf_counter()
        repeated = ask(live, labels, 0.0)
        result["warm_predict_s"] = round(time.perf_counter() - start, 3)
        reloaded = ask(unloaded, labels, 0.0)
        del unloaded, isolated
        if cuda:
            torch.cuda.empty_cache()

        def deviation(a: list[dict[str, float]], b: list[dict[str, float]]) -> float:
            return max(
                abs(x[label] - y[label]) for x, y in zip(a, b, strict=True) for label in labels
            )

        result["repeat_max_abs_diff"] = deviation(scores, repeated)
        result["reload_max_abs_diff"] = deviation(scores, reloaded)
        require(
            result["repeat_max_abs_diff"] <= CLASSIFY_REPEAT_TOLERANCE
            and result["reload_max_abs_diff"] <= CLASSIFY_REPEAT_TOLERANCE,
            f"scores moved between runs: {result['repeat_max_abs_diff']}, "
            f"{result['reload_max_abs_diff']}",
        )

        table = []
        for image, row in zip(images, scores, strict=True):
            top = next(iter(row))
            table.append(
                {
                    "image": image.name,
                    "top": top,
                    "scores": {label: round(row[label], 6) for label in labels},
                }
            )
            require(top in key.present[image.name], f"{image.name}: top label {top!r}")
            for label in key.absent:
                require(row[label] < CLASSIFY_LOW_FLOOR, f"{image.name}: {label} {row[label]}")
        result["scores"] = table

        tagged: dict[float, list[dict[str, float]]] = {}
        for floor in (CLASSIFY_LOW_FLOOR, CLASSIFY_HIGH_FLOOR):
            tagged[floor] = ask(live, labels, floor)
            single = ask(live, labels, floor, LabelPolicy.SINGLE_LABEL)
            for image, row, multi, one in zip(images, scores, tagged[floor], single, strict=True):
                above = {label for label, score in row.items() if score >= floor}
                require(set(multi) == above, f"{image.name} at {floor}: {sorted(multi)}")
                top = next(iter(row))
                require(
                    list(one) == ([top] if row[top] >= floor else []),
                    f"{image.name} single_label at {floor}: {list(one)}",
                )
            result[f"tags_at_{floor}"] = {
                image.name: list(multi) for image, multi in zip(images, tagged[floor], strict=True)
            }
            result[f"single_label_at_{floor}"] = {
                image.name: list(one) for image, one in zip(images, single, strict=True)
            }
        low, high = tagged[CLASSIFY_LOW_FLOOR], tagged[CLASSIFY_HIGH_FLOOR]
        require(
            all(set(h) <= set(lo) for h, lo in zip(high, low, strict=True)),
            "a higher floor added a tag",
        )
        require(
            any(set(h) != set(lo) for h, lo in zip(high, low, strict=True)),
            "the floor changed nothing",
        )

        variants = [
            *labels,
            *(label.upper() for label in labels),
            *(label.title().replace(" ", "_") for label in labels),
            *(label.replace(" ", "-") for label in labels),
        ]
        doubled = ask(live, variants, CLASSIFY_LOW_FLOOR)
        for image, row, plain in zip(images, doubled, low, strict=True):
            require(
                len({normalized(label) for label in row}) == len(row),
                f"{image.name}: a class tagged twice: {list(row)}",
            )
            require(list(row) == list(plain), f"{image.name}: variants gave {list(row)}")
        result["variant_phrases"] = len(variants)

        if "fp16" in connections:
            half = resident().get(
                connected.get(connections["fp16"][1]), workspace_root=workspace.root
            )
            halved = ask(half, labels, 0.0)
            agree = sum(next(iter(a)) == next(iter(b)) for a, b in zip(scores, halved, strict=True))
            result["fp16"] = {
                "max_abs_score_diff": deviation(scores, halved),
                "top_label_agrees": f"{agree}/{len(images)}",
                "scores": {
                    image.name: {label: round(row[label], 6) for label in labels}
                    for image, row in zip(images, halved, strict=True)
                },
            }
            require(agree == len(images), f"fp16 changed the top label on {len(images) - agree}")

        proposed: dict[str, list[str]] = {}
        for image, expected_tags in zip(images, low, strict=True):
            answer = propose(
                workspace,
                job_id=project.job_id,
                asset_id=project.assets[image.name],
                connection_id=connection.id,
                task=Task.CLASSIFY,
                minimum_confidence=CLASSIFY_LOW_FLOOR,
            )
            require(answer.origin.model_ref == expected_ref, f"{answer.origin.model_ref!r}")
            names = [proposal.label_class for proposal in answer.proposals]
            require(
                sorted(names) == sorted(expected_tags),
                f"{image.name}: proposed {names}, the runner tagged {list(expected_tags)}",
            )
            require(
                all(p.geometry.type == "classification_tag" for p in answer.proposals),
                f"{image.name}: a proposal that is not a tag",
            )
            proposed[image.name] = names
            sole = propose(
                workspace,
                job_id=project.job_id,
                asset_id=project.assets[image.name],
                connection_id=connection.id,
                task=Task.CLASSIFY,
                minimum_confidence=CLASSIFY_LOW_FLOOR,
                label_policy=LabelPolicy.SINGLE_LABEL,
            )
            chosen = [proposal.label_class for proposal in sole.proposals]
            require(
                chosen == result[f"single_label_at_{CLASSIFY_LOW_FLOOR}"][image.name],
                f"{image.name}: single_label proposed {chosen}",
            )
        result["proposed_at_low_floor"] = proposed
        default = propose(
            workspace,
            job_id=project.job_id,
            asset_id=project.assets[images[0].name],
            connection_id=connection.id,
            task=Task.CLASSIFY,
        )
        result["proposed_at_default_floor"] = {
            images[0].name: [p.label_class for p in default.proposals]
        }
    return result


def pre_label_tags(
    cli: Cli,
    connection: str,
    workspace_root: Path,
    project: Project,
    images: Sequence[FixtureImage],
    expected_ref: str,
    expected: Sequence[Sequence[str]],
) -> dict[str, Any]:
    from visionset.kernel.domain import AssetProgress
    from visionset.kernel.services import AnnotationService, JobService, WorkspaceService

    start = time.perf_counter()
    outcome = cli.run(
        "batch",
        "pre-label",
        str(project.batch_id),
        connection,
        "--task",
        "classify",
        "--minimum-confidence",
        str(CLASSIFY_LOW_FLOOR),
    )
    seconds = round(time.perf_counter() - start, 3)
    written: dict[str, list[list[Any]]] = {}
    with WorkspaceService.open(workspace_root) as workspace:
        progress = JobService(workspace).get(project.job_id).progress
        annotations = AnnotationService(workspace)
        for image, tags in zip(images, expected, strict=True):
            asset_id = project.assets[image.name]
            labels = annotations.for_asset(project.job_id, asset_id)
            require(
                progress[asset_id] is AssetProgress.PRE_LABELED,
                f"{image.name} is {progress[asset_id].value} after pre-label",
            )
            for label in labels:
                require(label.provenance == "model", f"{image.name}: provenance {label.provenance}")
                require(label.model_ref == expected_ref, f"{image.name}: {label.model_ref!r}")
                require(label.geometry.type == "classification_tag", f"a {label.geometry.type}")
            names = [label.label_class for label in labels]
            require(
                sorted(names) == sorted(tags),
                f"{image.name}: pre-labeled {names}, the runner tagged {list(tags)}",
            )
            written[image.name] = sorted(
                ([label.label_class, round(label.confidence or 0.0, 6)] for label in labels),
                key=lambda one: -one[1],
            )
    return {
        "seconds": seconds,
        "annotations_written": outcome["annotations_written"],
        "tags": written,
    }


# --- per model --------------------------------------------------------------


def gpu_memory(device: str) -> dict[str, Any] | None:
    if not device.startswith("cuda"):
        return None
    import torch

    index = torch.device(device).index or 0
    return {
        "device_name": torch.cuda.get_device_name(index),
        "max_memory_allocated_mb": round(torch.cuda.max_memory_allocated(index) / 2**20, 1),
    }


def _pose_of(proposal: dict[str, Any]) -> np.ndarray:
    return np.asarray(proposal["geometry"]["points"], dtype=float)


def pose_propose_and_accept(
    cli: Cli,
    detector: str,
    estimator: str,
    project: Project,
    images: Sequence[FixtureImage],
    expected_ref: str,
) -> dict[str, Any]:
    """Every person D-FINE finds on each picture, posed by RTMPose, checked and accepted."""
    found: dict[str, list[dict[str, Any]]] = {}
    timings: list[dict[str, Any]] = []
    for image in images:
        asset = str(project.assets[image.name])
        start = time.perf_counter()
        document = cli.run(
            "inference", "propose", str(project.job_id), asset, detector, "--pose", estimator
        )
        seconds = round(time.perf_counter() - start, 3)
        proposals = document.get("proposals", [])
        require(bool(proposals), f"{image.name}: nobody posed")
        origin = document["origin"]
        require(origin["model_ref"] == expected_ref, f"{image.name}: {origin['model_ref']!r}")
        require(
            [one["component"]["role"] for one in origin["components"]]
            == ["detector", "pose_estimator"],
            f"{image.name}: components {origin['components']}",
        )
        for proposal in proposals:
            geometry = proposal["geometry"]
            require(geometry["type"] == "keypoints", f"{image.name}: a {geometry['type']}")
            require(geometry.get("visibility") is None, f"{image.name}: a visibility was set")
            points = _pose_of(proposal)
            require(points.shape == (17, 2), f"{image.name}: {points.shape[0]} points")
            require(
                bool((points[:, 0] >= 0).all() and (points[:, 0] <= image.width).all())
                and bool((points[:, 1] >= 0).all() and (points[:, 1] <= image.height).all()),
                f"{image.name}: a point outside the picture",
            )
            require(0.0 < proposal["confidence"] <= 1.0, f"{image.name}: confidence")
        source = cli.workspace.parent / f"proposal-{estimator}-{image.name}.json"
        source.write_text(json.dumps(document), encoding="utf-8")
        accepted = cli.run("inference", "accept", str(source))
        require(
            sorted(one["id"] for one in accepted.get("written", []))
            == sorted(one["id"] for one in proposals),
            f"{image.name}: accept wrote {accepted}",
        )
        found[image.name] = proposals
        timings.append({"image": image.name, "seconds": seconds})
    original, transposed = (found[image.name] for image in images[:2])
    best = max(original, key=lambda one: one["confidence"])
    turned = max(transposed, key=lambda one: one["confidence"])
    back = _pose_of(turned)[:, ::-1]
    extent = np.ptp(_pose_of(best), axis=0).max()
    return {
        "people": {image.name: len(found[image.name]) for image in images},
        "seconds": timings,
        "best": {
            "confidence": round(best["confidence"], 4),
            "points": [[round(x, 1), round(y, 1)] for x, y in _pose_of(best).tolist()],
        },
        "transpose_mean_joint_error_over_extent": round(
            float(np.linalg.norm(_pose_of(best) - back, axis=1).mean() / max(extent, 1.0)), 4
        ),
        "accepted": sum(len(found[image.name]) for image in images),
    }


def run_pose(
    spec: ModelSpec,
    devices: Sequence[str],
    root: Path,
    images: tuple[FixtureImage, ...],
    secrets: tuple[str, ...],
) -> Record:
    from visionset.kernel.domain import GeometryType
    from visionset.kernel.services import WorkspaceService

    record = Record(spec)
    workspace_root = root / spec.key / "workspace"
    workspace_root.parent.mkdir(parents=True)
    with WorkspaceService.init(workspace_root, name=f"evidence-{spec.key}"):
        pass
    cli = Cli(workspace_root, record, secrets)
    try:
        record.revision = curated_revision(cli, spec.model_id)
        detector_revision = curated_revision(cli, POSE_DETECTOR.model_id)
    except Check as exc:
        record.failures.append(str(exc))
        return record
    expected_ref = f"{spec.model_id}@{record.revision}"
    label = images[0].regions[0].label
    for device in devices:
        run: dict[str, Any] = {"device": device, "precision": "fp32", "timings": {}}
        record.runs.append(run)
        started = time.perf_counter()
        try:
            _, files = connection_for(cli, spec, record.revision, device, run["timings"])
            run["files_checked"] = files
            connection_for(cli, POSE_DETECTOR, detector_revision, device, run["timings"])
            project = make_project(
                workspace_root,
                f"{spec.key}-{device}",
                images,
                GeometryType.KEYPOINTS,
                (label,),
                COCO_KEYPOINTS,
            )
            run["poses"] = pose_propose_and_accept(
                cli,
                f"{POSE_DETECTOR.key}-{device}",
                f"{spec.key}-{device}",
                project,
                images,
                expected_ref,
            )
            run["release"] = review_and_release(
                workspace_root, project, expected_ref, f"evidence-{device.replace(':', '-')}"
            )
            run["result"] = "pass"
        except Check as exc:
            run["result"] = "fail"
            run["error"] = str(exc)
            record.failures.append(f"{device}: {exc}")
        except Exception as exc:  # noqa: BLE001 - recorded, then the next device runs
            message = cli.scrub(f"{type(exc).__name__}: {exc}")
            run["result"] = "fail"
            run["error"] = message
            record.failures.append(f"{device}: {message}")
        run["wall_s"] = round(time.perf_counter() - started, 3)
    return record


def images_for(
    spec: ModelSpec,
    detection: tuple[FixtureImage, ...] | None,
    classification: tuple[tuple[FixtureImage, ...], ClassificationKey] | None,
) -> tuple[FixtureImage, ...] | None:
    if spec.capability == "point_suggest":
        return fixture_images()
    if spec.capability == "text_classify":
        return classification[0] if classification is not None else None
    return detection


def run_model(
    spec: ModelSpec,
    devices: Sequence[str],
    root: Path,
    detection: tuple[FixtureImage, ...] | None,
    detection_known: bool,
    secrets: tuple[str, ...],
    classification: tuple[tuple[FixtureImage, ...], ClassificationKey] | None = None,
    floor: float | None = None,
    absent: str | None = None,
    semantic_classes: tuple[str, ...] = (),
) -> Record:
    from visionset.kernel.domain import GeometryType
    from visionset.kernel.services import WorkspaceService

    record = Record(spec)
    images = images_for(spec, detection, classification)
    if spec.task == "pose":
        if images is None or detection_known:
            record.skipped = (
                "a pose model needs a photograph of people: pass --detection-image PATH "
                "--detection-licence TEXT --detection-phrase person"
            )
            return record
        return run_pose(spec, devices, root, images, secrets)
    if spec.capability == "text_classify" and classification is None:
        record.skipped = "no answer key: pass --classification-key KEY.json"
        return record
    if spec.capability == "class_list" and detection_known:
        record.skipped = (
            "the synthetic fixture holds no COCO category: pass --detection-image PATH "
            "--detection-licence TEXT --detection-phrase CATEGORY"
        )
        return record
    if images is None:
        record.skipped = (
            "no licensed photograph: pass --detection-image PATH --detection-licence TEXT, "
            "or --detection-image fixture for a pipeline check on the synthetic fixture"
        )
        return record
    workspace_root = root / spec.key / "workspace"
    workspace_root.parent.mkdir(parents=True)
    with WorkspaceService.init(workspace_root, name=f"evidence-{spec.key}"):
        pass
    cli = Cli(workspace_root, record, secrets)
    try:
        record.revision = curated_revision(cli, spec.model_id)
    except Check as exc:
        record.failures.append(str(exc))
        return record
    expected_ref = f"{spec.model_id}@{record.revision}"

    for device in devices:
        run: dict[str, Any] = {"device": device, "precision": "fp32", "timings": {}}
        record.runs.append(run)
        started = time.perf_counter()
        if device.startswith("cuda"):
            import torch

            torch.cuda.reset_peak_memory_stats(torch.device(device).index or 0)
        try:
            connection_id, files = connection_for(
                cli, spec, record.revision, device, run["timings"]
            )
            run["files_checked"] = files
            geometry = (
                GeometryType.POLYGON
                if spec.capability == "point_suggest"
                else GeometryType(spec.produces)
            )
            key = classification[1] if classification is not None else None
            labels = key.labels if key is not None else None
            if spec.task == "semantic" and semantic_classes:
                labels = (images[0].regions[0].label, *semantic_classes)
            project = make_project(workspace_root, f"{spec.key}-{device}", images, geometry, labels)
            if spec.capability == "text_classify":
                assert key is not None
                connections = {"fp32": (f"{spec.key}-{device}", connection_id)}
                if device.startswith("cuda"):
                    half_id, _ = connection_for(
                        cli, spec, record.revision, device, run["timings"], "fp16"
                    )
                    connections["fp16"] = (f"{spec.key}-{device}-fp16", half_id)
                run["classify"] = classify_checks(
                    workspace_root, project, connections, images, key, expected_ref, device
                )
                tagged = run["classify"][f"tags_at_{CLASSIFY_LOW_FLOOR}"]
                run["pre_label"] = pre_label_tags(
                    cli,
                    connections["fp32"][0],
                    workspace_root,
                    project,
                    images,
                    expected_ref,
                    [tagged[image.name] for image in images],
                )
            elif spec.capability == "point_suggest":
                run["suggestions"] = suggest_and_accept(
                    workspace_root, project, connection_id, images, expected_ref
                )
            else:
                if spec.capability == "class_list":
                    run["proposal"] = propose_and_accept(
                        cli,
                        f"{spec.key}-{device}",
                        project,
                        images[0],
                        expected_ref,
                        spec.produces,
                        images[0].regions[0].label,
                    )
                else:
                    run["detections"] = detect_interactive(
                        workspace_root,
                        project,
                        connection_id,
                        images,
                        expected_ref,
                        detection_known,
                        floor,
                        absent,
                    )
                run["pre_label"] = pre_label_batch(
                    cli,
                    f"{spec.key}-{device}",
                    workspace_root,
                    project,
                    images,
                    expected_ref,
                    detection_known,
                    floor if spec.capability == "text_detect" else None,
                )
                if spec.produces == "mask":
                    run["masks"] = transposed_mask_agreement(
                        workspace_root,
                        project,
                        images,
                        images[0].regions[0].label,
                        gate=spec.task != "semantic",
                    )
                if spec.task == "semantic":
                    run["semantic"] = exclusive_masks(workspace_root, project, images)
            run["release"] = review_and_release(
                workspace_root, project, expected_ref, f"evidence-{device.replace(':', '-')}"
            )
            run["gpu"] = gpu_memory(device)
            run["result"] = "pass"
        except Check as exc:
            run["result"] = "fail"
            run["error"] = str(exc)
            record.failures.append(f"{device}: {exc}")
            if "access" in str(exc).lower() or "gated" in str(exc).lower():
                record.blocker = str(exc)
        except Exception as exc:  # noqa: BLE001 - recorded, then the next device runs
            message = cli.scrub(f"{type(exc).__name__}: {exc}")
            run["result"] = "fail"
            run["error"] = message
            record.failures.append(f"{device}: {message}")
        run["wall_s"] = round(time.perf_counter() - started, 3)
    return record


# --- entry point ------------------------------------------------------------


def _offline() -> bool:
    return os.environ.get("HF_HUB_OFFLINE", "").strip().lower() in {"1", "true", "yes", "on"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _commit() -> str | None:
    done = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    )
    return done.stdout.strip() or None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="where the JSON records go")
    parser.add_argument("--models", default=",".join(spec.key for spec in MODELS))
    parser.add_argument("--devices", default="cpu", help="comma-separated, e.g. cpu,cuda")
    parser.add_argument("--wheel", type=Path, help="the installed wheel, to record its digest")
    parser.add_argument("--detection-image", help="a photograph path, or 'fixture'")
    parser.add_argument("--detection-licence", help="the photograph's licence and source")
    parser.add_argument("--detection-phrase", default="object", help="what to detect in it")
    parser.add_argument(
        "--detection-floor",
        type=float,
        help="minimum_confidence for text-prompted detection and its pre-label",
    )
    parser.add_argument(
        "--detection-absent", help="a phrase the photograph does not show, asked for no box"
    )
    parser.add_argument(
        "--classification-key", type=Path, help="an answer key for photographs to classify"
    )
    parser.add_argument(
        "--semantic-classes",
        default="",
        help="comma-separated schema classes a semantic model is asked for beside the phrase",
    )
    parser.add_argument("--keep", action="store_true", help="keep the throwaway workspaces")
    args = parser.parse_args(argv)

    if _offline():
        print(
            "refusing to run: HF_HUB_OFFLINE is set, and this downloads real weights",
            file=sys.stderr,
        )
        return 2
    chosen = [key.strip() for key in args.models.split(",") if key.strip()]
    unknown = set(chosen) - {spec.key for spec in MODELS}
    if unknown:
        parser.error(f"unknown model(s): {', '.join(sorted(unknown))}")
    devices = [device.strip() for device in args.devices.split(",") if device.strip()]

    versions = installed_versions()
    detection = (
        detection_images(args.detection_image, args.detection_licence, args.detection_phrase)
        if args.detection_image
        else None
    )
    classification = (
        classification_images(args.classification_key) if args.classification_key else None
    )
    secrets = tuple(
        value for name, value in os.environ.items() if "TOKEN" in name or "SECRET" in name
    )
    args.out.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="visionset-real-inference-"))
    invocation = "python scripts/verify_real_inference.py " + " ".join(
        a for a in (argv if argv is not None else sys.argv[1:])
    )
    failed = False
    try:
        for spec in MODELS:
            if spec.key not in chosen:
                continue
            print(f"== {spec.key} ({spec.model_id})", file=sys.stderr)
            started = time.perf_counter()
            record = run_model(
                spec,
                devices,
                root,
                detection,
                args.detection_image == "fixture",
                secrets,
                classification,
                args.detection_floor,
                args.detection_absent,
                tuple(
                    name.strip()
                    for name in args.semantic_classes.split(",")
                    if name.strip() and name.strip() != args.detection_phrase
                ),
            )
            images = images_for(spec, detection, classification) or ()
            document = {
                "model_key": spec.key,
                "model_id": spec.model_id,
                "model_revision": record.revision,
                "capability": spec.capability,
                "access": spec.access,
                "date": datetime.now(UTC).isoformat(timespec="seconds"),
                "candidate": {
                    "commit": _commit(),
                    "wheel": args.wheel.name if args.wheel else None,
                    "wheel_sha256": _sha256(args.wheel) if args.wheel else None,
                },
                "versions": versions,
                "fixture": [
                    {
                        "name": image.name,
                        "size": [image.width, image.height],
                        "sha256": hashlib.sha256(image.pixels.tobytes()).hexdigest(),
                        "licence": image.licence,
                    }
                    for image in images
                ],
                "invocation": invocation,
                "commands": record.commands,
                "runs": record.runs,
                "result": ("skipped" if record.skipped else "fail" if record.failures else "pass"),
                "failures": record.failures,
                "blocker": record.blocker,
                "skipped": record.skipped,
                "wall_s": round(time.perf_counter() - started, 3),
            }
            text = json.dumps(document, indent=2)
            for secret in secrets:
                if secret:
                    text = text.replace(secret, "<redacted>")
            (args.out / f"{spec.key}.json").write_text(text + "\n", encoding="utf-8")
            print(f"   {document['result']}: {args.out / f'{spec.key}.json'}", file=sys.stderr)
            failed = failed or bool(record.failures)
    finally:
        if args.keep:
            print(f"workspaces kept at {root}", file=sys.stderr)
        else:
            shutil.rmtree(root, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
