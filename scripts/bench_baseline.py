"""Measure VisionSet's SDK services against synthetic datasets of a chosen size.

Generates every byte it reads at run time under a work directory, drives the
kernel services the REST, CLI and MCP surfaces call, and writes a JSON report
and a Markdown table. Each scenario runs in a fresh child process, so its peak
RSS is its own rather than the high-water mark of everything before it.

Usage:
    uv run python scripts/bench_baseline.py --profile quick
    uv run python scripts/bench_baseline.py --profile baseline --workdir /path/on/disk
    uv run python scripts/bench_baseline.py --compare old/report.json --headroom 3
    uv run python scripts/bench_baseline.py --profile analytics --workdir /path/on/disk \\
        --budgets scripts/analytics_budgets.json

See docs/content/performance.md for what is measured, the recorded baseline and
the thresholds derived from it.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import resource
import shlex
import shutil
import signal
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from array import array
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

REPORT_SCHEMA = 1
SCRIPT = Path(__file__).resolve()
REPO_ROOT = SCRIPT.parent.parent
DISK_SAMPLE_INTERVAL_S = 0.25
# The sampler waits this many times its own last walk, so walking a large blob tree
# never takes more than about 5% of the GIL from the work being timed.
DISK_SAMPLE_BACKOFF = 20
SPLIT_FOLDS = (0.7, 0.2, 0.1)
SPLIT_SEED = 1321
BOXES_PER_IMAGE = 3
ANNOTATE_SAMPLES = 50
BROWSE_PAGE = 100
BROWSE_MAX_PAGES = 50
BROWSE_FILTERED_SAMPLES = 5
CHILD_TIMEOUT_S = 3600
ANALYTICS_SAMPLES = 5
ANALYTICS_PAGE = 50
ANALYTICS_VECTOR_DIMENSIONS = 768

# The `analytics` profile. The gallery page is GALLERY_PAGE in the frontend's analyticsState.ts.
GALLERY_PAGE = 48
GALLERY_PAGES = 5
OVERVIEW_BUCKETS = 200
WARMUP_CALLS = 2
WARM_REPETITIONS = 10
COLD_PROCESSES = 5
CANCEL_REPETITIONS = 10
CANCEL_SEED = 2083
SETTLE_POLL_S = 0.005
SETTLE_TIMEOUT_S = 900.0
# Below this many images a job ends before it can be sampled or cancelled.
JOB_MIN_ITEMS = 200

# What the server is asked for when the Dataset screen opens on Analytics. Each name is a method
# of `AnalyticsSession` making the service calls its route makes; `page_assets` is one request per
# distinct asset on the first gallery page, and `page_thumbnails` one per tile.
OVERVIEW_REQUESTS = (
    "project_dataset",
    "schema",
    "dataset_stats",
    "releases",
    "batches",
    "changes",
    "quality",
    "metrics",
    "class_counts",
    "first_occurrences",
    "page_assets",
    "page_thumbnails",
)
ANALYTICS_OPERATIONS = (
    "query",
    "query_kept",
    "drill_down",
    "compare",
    "gallery",
    "gallery_next",
    "overview",
    "decoded_images",
    "compared_vectors",
)

BUDGET_SCHEMA = 1
BUDGET_HEADROOM = 3.0
BUDGET_BYTES_HEADROOM = 1.1
COUNTED = ("statements", "decodes")


@dataclass(frozen=True)
class Profile:
    images: tuple[int, ...]
    image_size: tuple[int, int]
    sequence_frames: int
    sequence_tracks: int
    sequence_size: tuple[int, int]
    scans: int
    scan_points: int
    recipe_variants: int
    analytics_vectors: bool
    image_scenarios: tuple[str, ...]


IMAGE_SCENARIOS = (
    "ingest",
    "import",
    "curate",
    "browse",
    "publish",
    "verify",
    "analytics",
    "assess",
    "export",
    "export-recipe",
    "recovery",
)
ANALYTICS_SCENARIOS = (
    "import",
    "curate",
    "publish",
    "analytics-counts",
    "analytics-warm",
    "analytics-cold",
    "analytics-jobs",
)

PROFILES: dict[str, Profile] = {
    "quick": Profile(
        images=(12,),
        image_size=(96, 72),
        sequence_frames=24,
        sequence_tracks=3,
        sequence_size=(96, 54),
        scans=3,
        scan_points=2_000,
        recipe_variants=1,
        analytics_vectors=False,
        image_scenarios=(*IMAGE_SCENARIOS, "analytics-counts"),
    ),
    "baseline": Profile(
        images=(500, 2_000, 5_000),
        image_size=(640, 480),
        sequence_frames=3_000,
        sequence_tracks=12,
        sequence_size=(640, 360),
        scans=60,
        scan_points=120_000,
        recipe_variants=2,
        analytics_vectors=True,
        image_scenarios=IMAGE_SCENARIOS,
    ),
    "analytics": Profile(
        images=(500, 5_000, 10_000),
        image_size=(640, 480),
        sequence_frames=0,
        sequence_tracks=0,
        sequence_size=(640, 360),
        scans=0,
        scan_points=0,
        recipe_variants=1,
        analytics_vectors=True,
        image_scenarios=ANALYTICS_SCENARIOS,
    ),
}

TIER_NAMES = ("small", "medium", "large")

SEQUENCE_SCENARIOS = ("import", "curate", "publish", "verify", "export")
SCAN_SCENARIOS = ("ingest", "points", "curate", "publish", "verify")


# --- synthetic data --------------------------------------------------------


def _boxes(rng: random.Random, width: int, height: int) -> list[tuple[int, int, int, int]]:
    boxes = []
    for _ in range(BOXES_PER_IMAGE):
        w = rng.randint(max(4, width // 10), max(5, width // 3))
        h = rng.randint(max(4, height // 10), max(5, height // 3))
        boxes.append((rng.randint(0, width - w - 1), rng.randint(0, height - h - 1), w, h))
    return boxes


def _picture(size: tuple[int, int], seed: int, boxes: list[tuple[int, int, int, int]]) -> bytes:
    from io import BytesIO

    from PIL import Image, ImageDraw

    width, height = size
    rng = random.Random(seed)
    base = Image.linear_gradient("L").resize(size)
    shifted = base.rotate(rng.randint(0, 359), expand=False)
    image = Image.merge("RGB", (base, shifted, base.transpose(Image.Transpose.FLIP_LEFT_RIGHT)))
    draw = ImageDraw.Draw(image)
    for _ in range(12):
        x, y = rng.randint(0, width - 1), rng.randint(0, height - 1)
        r = rng.randint(2, max(3, width // 8))
        draw.ellipse((x - r, y - r, x + r, y + r), fill=_colour(rng))
    for x, y, w, h in boxes:
        draw.rectangle((x, y, x + w, y + h), fill=_colour(rng), outline=(0, 0, 0))
    grain = Image.frombytes("L", size, rng.randbytes(width * height)).convert("RGB")
    image = Image.blend(image, grain, 0.2)
    out = BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


def _colour(rng: random.Random) -> tuple[int, int, int]:
    return (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))


def generate_images(root: Path, count: int, size: tuple[int, int]) -> dict[str, Any]:
    """A COCO-instances source: ``images/`` beside ``annotations/instances_default.json``."""
    images_dir = root / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    (root / "annotations").mkdir(exist_ok=True)
    width, height = size
    images: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []
    for index in range(count):
        rng = random.Random(index)
        boxes = _boxes(rng, width, height)
        name = f"img-{index:06d}.jpg"
        (images_dir / name).write_bytes(_picture(size, index, boxes))
        images.append({"id": index + 1, "file_name": name, "width": width, "height": height})
        for box_index, (x, y, w, h) in enumerate(boxes):
            annotations.append(
                {
                    "id": len(annotations) + 1,
                    "image_id": index + 1,
                    "category_id": 1 + box_index % 2,
                    "bbox": [x, y, w, h],
                    "area": w * h,
                    "iscrowd": 0,
                }
            )
    document = {
        "images": images,
        "annotations": annotations,
        "categories": [{"id": 1, "name": "vehicle"}, {"id": 2, "name": "person"}],
    }
    (root / "annotations" / "instances_default.json").write_text(json.dumps(document))
    return {
        "items": count,
        "width": width,
        "height": height,
        "encoding": "JPEG q85",
        "labels": len(annotations),
        "bytes": tree_bytes([root]),
    }


def generate_sequence(
    root: Path, frames: int, tracks: int, size: tuple[int, int]
) -> dict[str, Any]:
    """One MOTChallenge sequence: ``tracks`` boxes moving across every frame."""
    width, height = size
    seq = root / "BENCH-01"
    (seq / "img1").mkdir(parents=True, exist_ok=True)
    (seq / "gt").mkdir(exist_ok=True)
    (seq / "seqinfo.ini").write_text(
        "[Sequence]\nname=BENCH-01\nimDir=img1\nframeRate=30\n"
        f"seqLength={frames}\nimWidth={width}\nimHeight={height}\nimExt=.jpg\n"
    )
    (seq / "gt" / "labels.txt").write_text("pedestrian\n")
    rng = random.Random(1321)
    starts = [
        (rng.randint(0, width // 2), rng.randint(0, height // 2), rng.uniform(-1, 1))
        for _ in range(tracks)
    ]
    box_w, box_h = max(4, width // 12), max(4, height // 6)
    rows = []
    for frame in range(1, frames + 1):
        boxes = []
        for track, (x0, y0, dx) in enumerate(starts, start=1):
            x = int(x0 + dx * frame) % (width - box_w - 1)
            boxes.append((x, y0, box_w, box_h))
            rows.append(f"{frame},{track},{x},{y0},{box_w},{box_h},1,1,-1")
        (seq / "img1" / f"{frame:06d}.jpg").write_bytes(_picture(size, frame, boxes))
    (seq / "gt" / "gt.txt").write_text("\n".join(rows) + "\n")
    return {
        "items": frames,
        "width": width,
        "height": height,
        "encoding": "JPEG q85",
        "tracks": tracks,
        "labels": len(rows),
        "bytes": tree_bytes([root]),
    }


def generate_scans(root: Path, count: int, points: int) -> dict[str, Any]:
    """Binary PCD scans of ``x y z intensity`` float32 points; each one distinct."""
    root.mkdir(parents=True, exist_ok=True)
    rng = random.Random(1321)
    base = array("f")
    for _ in range(points):
        base.extend((rng.uniform(-60, 60), rng.uniform(-60, 60), rng.uniform(-2, 4), rng.random()))
    header = (
        "# .PCD v0.7 - Point Cloud Data file format\n"
        "VERSION 0.7\nFIELDS x y z intensity\nSIZE 4 4 4 4\nTYPE F F F F\nCOUNT 1 1 1 1\n"
        f"WIDTH {points}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {points}\nDATA binary\n"
    ).encode("ascii")
    for index in range(count):
        scan = array("f", base)
        scan[0], scan[1], scan[2] = float(index), float(-index), 0.5
        (root / f"scan-{index:05d}.pcd").write_bytes(header + scan.tobytes())
    return {
        "items": count,
        "points_per_scan": points,
        "encoding": "PCD binary xyzi float32",
        "bytes": tree_bytes([root]),
    }


# --- measurement -----------------------------------------------------------


def tree_bytes(roots: list[Path]) -> int:
    total = 0
    stack = [r for r in roots if r.exists()]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                    except FileNotFoundError:
                        continue
        except (FileNotFoundError, NotADirectoryError):
            continue
    return total


def _maxrss_bytes() -> int:
    # ru_maxrss survives fork+exec, so it would report the parent's high-water mark.
    # VmHWM belongs to the new address space.
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


class Meter:
    """Times one region and samples the disk under ``roots`` while it runs."""

    def __init__(self, roots: list[Path]) -> None:
        self.roots = roots
        self.wall_s = 0.0
        self.base_bytes = 0
        self.peak_bytes = 0
        self.final_bytes = 0
        self._stop = threading.Event()

    def _sample(self) -> None:
        interval = DISK_SAMPLE_INTERVAL_S
        while not self._stop.wait(interval):
            started = time.perf_counter()
            self.peak_bytes = max(self.peak_bytes, tree_bytes(self.roots))
            walk = time.perf_counter() - started
            interval = max(DISK_SAMPLE_INTERVAL_S, DISK_SAMPLE_BACKOFF * walk)

    def __enter__(self) -> Meter:
        self.base_bytes = tree_bytes(self.roots)
        self.peak_bytes = self.base_bytes
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()
        self._started = time.perf_counter()
        return self

    def __exit__(self, *exc: object) -> None:
        self.wall_s = time.perf_counter() - self._started
        self._stop.set()
        self._thread.join()
        self.final_bytes = tree_bytes(self.roots)
        self.peak_bytes = max(self.peak_bytes, self.final_bytes)


def _percentiles(samples_ms: list[float]) -> dict[str, float]:
    ordered = sorted(samples_ms)
    p95 = ordered[min(len(ordered) - 1, max(0, round(0.95 * len(ordered)) - 1))]
    return {
        "p50_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(ordered[-1], 2),
        "samples": len(ordered),
    }


# --- scenarios (run inside a child process) ---------------------------------


@dataclass
class Ctx:
    kind: str
    data: Path
    workspace: Path
    scratch: Path
    state: dict[str, Any]
    variants: int


Scenario = Callable[[Ctx, Meter], dict[str, Any]]


@contextmanager
def _open(ctx: Ctx) -> Iterator[Any]:
    from visionset.kernel.services import WorkspaceService

    with WorkspaceService.open(ctx.workspace) as workspace:
        yield workspace


def _recipe(variants: int) -> Any:
    from visionset.kernel.domain import (
        AugmentOp,
        AugmentStep,
        RecipeSpec,
        ResizeStep,
        ResizeStrategy,
    )

    return RecipeSpec(
        target=None,
        steps=(
            ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640),
            AugmentStep(op=AugmentOp.HFLIP),
            AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.2),
        ),
        variants_per_asset=variants,
    )


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def sc_ingest(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from visionset.kernel.domain import GeometryType, LabelClass, ScanFrame
    from visionset.kernel.services import (
        IngestService,
        ProjectService,
        SchemaService,
        SourceService,
        WorkspaceService,
    )

    with WorkspaceService.init(ctx.workspace, name="bench") as workspace:
        project = ProjectService(workspace).create("bench")
        sources = SourceService(workspace)
        if ctx.kind == "scans":
            cuboid = LabelClass(name="car", geometries=(GeometryType.CUBOID_3D,))
            SchemaService(workspace).create_version(project.id, (cuboid,))
            source = sources.register_point_clouds(project.id, ctx.data, frame=ScanFrame.LIDAR_FLU)
        else:
            source = sources.register_images(project.id, ctx.data / "images")
        with meter:
            result = IngestService(workspace).ingest(source.id, batch_name="bench")
    expected = ctx.state["items"]
    _check(result.created == expected and result.failed == 0, f"ingest created {result.created}")
    return {
        "details": {"created": result.created, "failed": result.failed},
        "state": {"project_id": str(project.id), "batch_id": str(result.batch_id)},
    }


def sc_import(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from visionset.formats.registry import importer
    from visionset.kernel.domain import ImportConsent
    from visionset.kernel.services import ImportService, ProjectService, WorkspaceService

    plugin = importer("coco" if ctx.kind == "images" else "mot")
    with WorkspaceService.init(ctx.workspace, name="bench") as workspace:
        project = ProjectService(workspace).create("bench")
        imports = ImportService(workspace)
        with meter:
            started = time.perf_counter()
            plan = imports.inspect(project.id, plugin, ctx.data)
            inspect_s = time.perf_counter() - started
            consent = ImportConsent(kinds=frozenset(loss.kind for loss in plan.losses))
            run = imports.commit(project.id, plugin, ctx.data, consent=consent)
        dataset = ProjectService(workspace).get_dataset(project.id)
    _check(len(run.asset_ids) == ctx.state["items"], f"imported {len(run.asset_ids)} assets")
    _check(run.annotations_written == ctx.state["labels"], f"wrote {run.annotations_written}")
    return {
        "details": {
            "inspect_s": round(inspect_s, 3),
            "commit_s": round(meter.wall_s - inspect_s, 3),
            "assets": len(run.asset_ids),
            "annotations": run.annotations_written,
            "losses": len(run.losses),
            "tracks": plan.tracks,
        },
        "state": {
            "project_id": str(project.id),
            "dataset_id": str(dataset.id),
            "batch_id": str(run.batch_id),
        },
    }


def sc_curate(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.kernel.domain import Annotation, AssetProgress, BboxGeometry
    from visionset.kernel.services import (
        AnnotationService,
        BatchService,
        DatasetService,
        JobService,
        ProjectService,
    )

    batch_id = UUID(ctx.state["batch_id"])
    annotate: list[float] = []
    with _open(ctx) as workspace:
        batches, jobs = BatchService(workspace), JobService(workspace)
        annotations = AnnotationService(workspace)
        project_id = UUID(ctx.state["project_id"])
        dataset = ProjectService(workspace).get_dataset(project_id)
        with meter:
            if batches.get(batch_id).state.value == "draft":
                batches.approve(batch_id)
            batches.start(batch_id)
            for job in batches.jobs(batch_id):
                jobs.start(job.id)
                for asset_id, progress in jobs.get(job.id).progress.items():
                    if ctx.kind == "images" and len(annotate) < ANNOTATE_SAMPLES:
                        box = Annotation(
                            asset_id=asset_id,
                            label_class="vehicle",
                            schema_version=1,
                            geometry=BboxGeometry(x=1.0, y=1.0, width=8.0, height=8.0),
                            provenance="human",
                        )
                        started = time.perf_counter()
                        annotations.add(job.id, [box])
                        annotate.append((time.perf_counter() - started) * 1000)
                    elif progress is not AssetProgress.ANNOTATED:
                        jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
                jobs.complete(job.id)
            batches.complete(batch_id)
            promoted = DatasetService(workspace).promote(batch_id, actor="bench")
    _check(len(promoted) == ctx.state["items"], f"promoted {len(promoted)}")
    details: dict[str, Any] = {"promoted": len(promoted)}
    if annotate:
        details["annotate_write"] = _percentiles(annotate)
    return {"details": details, "state": {"dataset_id": str(dataset.id)}}


def sc_browse(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.kernel.services import DatasetService

    dataset_id = UUID(ctx.state["dataset_id"])
    pages: list[float] = []
    with _open(ctx) as workspace:
        datasets = DatasetService(workspace)
        total = ctx.state["items"]
        offsets = list(range(0, total, BROWSE_PAGE))
        step = max(1, len(offsets) // BROWSE_MAX_PAGES)
        with meter:
            for offset in offsets[::step]:
                started = time.perf_counter()
                window, size = datasets.asset_page(dataset_id, limit=BROWSE_PAGE, offset=offset)
                pages.append((time.perf_counter() - started) * 1000)
                _check(size == total and len(window) > 0, f"page at {offset} held {len(window)}")
        filtered: list[float] = []
        for _ in range(BROWSE_FILTERED_SAMPLES):
            started = time.perf_counter()
            datasets.asset_page(dataset_id, limit=BROWSE_PAGE, label_classes=("person",))
            filtered.append((time.perf_counter() - started) * 1000)
    return {
        "details": {
            "page_size": BROWSE_PAGE,
            "asset_page": _percentiles(pages),
            "asset_page_by_class": _percentiles(filtered),
        },
        "state": {},
    }


def sc_publish(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.kernel.domain import SplitRecipe
    from visionset.kernel.services import ReleaseService

    with _open(ctx) as workspace, meter:
        release = ReleaseService(workspace).publish(
            UUID(ctx.state["dataset_id"]),
            "bench-v1",
            split=SplitRecipe(
                train=SPLIT_FOLDS[0], val=SPLIT_FOLDS[1], test=SPLIT_FOLDS[2], seed=SPLIT_SEED
            ),
        )
    _check(release.asset_count == ctx.state["items"], f"released {release.asset_count}")
    return {
        "details": {"assets": release.asset_count, "annotations": release.annotation_count},
        "state": {"release_id": str(release.id)},
    }


def sc_verify(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.kernel.services import ReleaseService

    release_id = UUID(ctx.state["release_id"])
    with _open(ctx) as workspace:
        releases = ReleaseService(workspace)
        with meter:
            verification = releases.verify(release_id)
            started = time.perf_counter()
            folds = releases.assignment(release_id)
            split_s = time.perf_counter() - started
    sizes = (len(folds.train), len(folds.val), len(folds.test))
    _check(verification.ok, "verification failed")
    _check(sum(sizes) == ctx.state["items"], f"folds {sizes}")
    return {
        "details": {
            "blobs_checked": verification.checked,
            "split_s": round(split_s, 3),
            "folds": sizes,
        },
        "state": {},
    }


def sc_assess(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.formats.registry import exporter
    from visionset.kernel.services import ReleaseService
    from visionset.preprocessing.registry import drivers

    release_id = UUID(ctx.state["release_id"])
    recipe = _recipe(ctx.variants)
    plugin = exporter("ultralytics")
    installed = drivers()
    with _open(ctx) as workspace:
        releases = ReleaseService(workspace)
        with meter:
            first = releases.assess_recipe(release_id, plugin, recipe, drivers=installed)
        started = time.perf_counter()
        releases.assess_recipe(release_id, plugin, recipe, drivers=installed)
        repeat_s = time.perf_counter() - started
    if first.counts is None:
        raise AssertionError(f"assessment refused: {first.refusal}")
    return {
        "details": {
            "repeat_s": round(repeat_s, 3),
            "source_files": first.counts.source_files,
            "augmented_files": first.counts.augmented_files,
        },
        "state": {"augmented_files": first.counts.augmented_files},
    }


def _export(ctx: Ctx, meter: Meter, *, recipe: bool) -> dict[str, Any]:
    from uuid import UUID

    from visionset.formats.registry import exporter
    from visionset.kernel.services import ReleaseService
    from visionset.preprocessing.registry import drivers

    release_id = UUID(ctx.state["release_id"])
    fmt = "ultralytics" if ctx.kind == "images" else "mot"
    dest = ctx.scratch / ("export-recipe" if recipe else "export")
    shutil.rmtree(dest, ignore_errors=True)
    dest.with_suffix(".zip").unlink(missing_ok=True)
    with _open(ctx) as workspace, meter:
        started = time.perf_counter()
        result = ReleaseService(workspace).export(
            release_id,
            exporter(fmt),
            dest,
            allow_lossy=True,
            recipe=_recipe(ctx.variants) if recipe else None,
            drivers=drivers() if recipe else None,
        )
        write_s = time.perf_counter() - started
        shutil.make_archive(str(dest), "zip", root_dir=dest)
    expected = ctx.state["items"] + (ctx.state.get("augmented_files", 0) if recipe else 0)
    written = result.source_file_count + result.augmented_file_count
    _check(written == expected, f"exported {written} images, expected {expected}")
    details = {
        "format": fmt,
        "write_s": round(write_s, 3),
        "archive_s": round(meter.wall_s - write_s, 3),
        "files": result.file_count,
        "images": written,
    }
    shutil.rmtree(dest, ignore_errors=True)
    dest.with_suffix(".zip").unlink(missing_ok=True)
    return {"details": details, "state": {}}


def sc_export(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    return _export(ctx, meter, recipe=False)


def sc_export_recipe(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    return _export(ctx, meter, recipe=True)


def sc_points(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.kernel.services import IngestService

    project_id = UUID(ctx.state["project_id"])
    cold: list[float] = []
    with _open(ctx) as workspace:
        ingest = IngestService(workspace)
        assets = ingest.assets(project_id)
        with meter:
            for asset in assets:
                started = time.perf_counter()
                sample = ingest.points(project_id, asset.id)
                cold.append((time.perf_counter() - started) * 1000)
        warm: list[float] = []
        for _ in range(20):
            started = time.perf_counter()
            ingest.points(project_id, assets[0].id)
            warm.append((time.perf_counter() - started) * 1000)
    _check(len(sample.encode()) > 0, "empty point sample")
    return {
        "details": {"cold": _percentiles(cold), "cached": _percentiles(warm)},
        "state": {},
    }


class _RandomVectors:
    """An embedding provider answering each asset key a seeded random vector."""

    def embed(self, request: Any) -> Iterator[Any]:
        from visionset.kernel.domain import EmbeddingResult, EmbeddingVector

        for key in request.expected_keys():
            rng = random.Random(key)
            values = [rng.gauss(0.0, 1.0) for _ in range(ANALYTICS_VECTOR_DIMENSIONS)]
            yield EmbeddingResult(key, EmbeddingVector.of(values))


def _timed(samples: list[float], act: Callable[[], Any]) -> Any:
    started = time.perf_counter()
    answer = act()
    samples.append((time.perf_counter() - started) * 1000)
    return answer


def _bounded_query(
    details: dict[str, Any], name: str, service: Any, query: Any, items: int, bound: int
) -> None:
    """At or under ``bound`` every item is measured; over it, nothing is, and the reason says so."""
    started = time.perf_counter()
    answer = service.query(query)
    details[f"{name}_s"] = round(time.perf_counter() - started, 3)
    outcome = details[name] = {
        "status": answer.status.value,
        "measured": None if answer.coverage is None else answer.coverage.measured,
        "reason": answer.reason,
    }
    if items <= bound:
        _check(outcome["status"] == "available", f"refused at {items}: {outcome['reason']}")
        _check(outcome["measured"] == items, f"measured {outcome['measured']} of {items}")
    else:
        _check(outcome["status"] == "unavailable", f"{items} over {bound} answered")
        _check(outcome["reason"].startswith("scope too large"), outcome["reason"])


def sc_analytics(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.inference import workspace_embedder
    from visionset.kernel.domain import (
        AnalyticsComparisonQuery,
        AnalyticsMetric,
        AnalyticsMode,
        AnalyticsQuery,
        AnalyticsScopeKind,
        AnalyticsScopeRef,
        EmbeddingSubject,
    )
    from visionset.kernel.domain.analytics import (
        ANALYTICS_MAX_COMPARED_VECTORS,
        ANALYTICS_MAX_DECODED_IMAGES,
    )
    from visionset.kernel.services import AnalyticsService, EmbeddingService, IngestService

    dataset = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=UUID(ctx.state["dataset_id"]))
    release = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=UUID(ctx.state["release_id"]))
    counts = AnalyticsQuery(scope=dataset, metric=AnalyticsMetric.CLASS_COUNTS)
    comparison = AnalyticsComparisonQuery(
        baseline={"scope": release}, proposed={"scope": dataset}, metric="class_counts"
    )
    items = ctx.state["items"]
    queried: list[float] = []
    drilled: list[float] = []
    compared: list[float] = []
    details: dict[str, Any] = {"samples": ANALYTICS_SAMPLES}
    with _open(ctx) as workspace:
        service = AnalyticsService(workspace)
        with meter:
            for _ in range(ANALYTICS_SAMPLES):
                answer = _timed(queried, partial(service.query, counts))
                if answer.selection is None:
                    raise AssertionError(f"class_counts answered {answer.status.value}")
                token = answer.selection.token
                workspace.selections.clear()
                resolve = partial(service.resolve_selection, token, limit=ANALYTICS_PAGE, offset=0)
                page = _timed(drilled, resolve)
                difference = _timed(compared, partial(service.compare, comparison))
            _bounded_query(
                details,
                "decoded_images",
                service,
                AnalyticsQuery(
                    scope=dataset,
                    metric=AnalyticsMetric.QUALITY_ISSUE_COUNTS,
                    mode=AnalyticsMode.COMPUTE,
                ),
                items,
                ANALYTICS_MAX_DECODED_IMAGES,
            )
        if ctx.state.get("analytics_vectors"):
            project_id = UUID(ctx.state["project_id"])
            model = workspace_embedder(workspace).model
            subjects = [
                EmbeddingSubject.of_asset(one.id)
                for one in IngestService(workspace).assets(project_id)
            ]
            EmbeddingService(workspace).embed(project_id, subjects, model, _RandomVectors())
            _bounded_query(
                details,
                "compared_vectors",
                service,
                AnalyticsQuery(
                    scope=dataset, metric=AnalyticsMetric.DIVERSITY, embedding_model=model
                ),
                items,
                ANALYTICS_MAX_COMPARED_VECTORS,
            )
    _check(answer.coverage.total == items, f"class_counts covered {answer.coverage.total}")
    _check(page.total == items, f"the selection resolved to {page.total}")
    _check(difference.overlap.shared.assets == items, "the release and trunk differ in assets")
    details |= {
        "query": _percentiles(queried),
        "drill_down": _percentiles(drilled),
        "compare": _percentiles(compared),
        "query_bytes": len(answer.model_dump_json()),
        "drill_down_bytes": len(page.model_dump_json()),
        "compare_bytes": len(difference.model_dump_json()),
    }
    return {"details": details, "state": {}}


class AnalyticsSession:
    """The analytics calls the server makes, each through a new service as a request does.

    A method answers ``(kind, answer)`` pairs, one per HTTP response; ``_body`` turns a pair
    into the bytes the route sends.
    """

    def __init__(self, workspace: Any, state: dict[str, Any]) -> None:
        from uuid import UUID

        from visionset.kernel.domain import AnalyticsScopeKind, AnalyticsScopeRef, EmbeddingModel

        self.workspace = workspace
        self.project_id = UUID(state["project_id"])
        self.dataset_id = UUID(state["dataset_id"])
        self.items: int = state["items"]
        self.token: str | None = state.get("analytics_token")
        model = state.get("analytics_model")
        self.model = None if model is None else EmbeddingModel.model_validate(model)
        self.trunk = AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=self.dataset_id)
        self.release = AnalyticsScopeRef(
            kind=AnalyticsScopeKind.RELEASE, id=UUID(state["release_id"])
        )
        self._opened: Any = None

    def prepare(self, operation: str) -> None:
        """Put what the workspace keeps where ``operation`` starts from. Never timed.

        ``gallery_next`` starts with the first page read and ``query_kept`` with the dataset's
        answers kept; every other operation starts with no selection and no answer kept, so a
        repeated call pays for its own evidence read.
        """
        from visionset.kernel.services import AnalyticsRefreshService

        self.workspace.selections.clear()
        if operation == "query_kept":
            AnalyticsRefreshService(self.workspace).refresh(self.dataset_id)
            return
        _check(self.workspace.derived_results.clear(), "the kept answers could not be cleared")
        if operation == "gallery_next":
            self.gallery()

    def _service(self) -> Any:
        from visionset.kernel.services import AnalyticsService

        return AnalyticsService(self.workspace)

    def _query(self, metric: str, **knobs: Any) -> list[tuple[str, Any]]:
        from visionset.kernel.domain import AnalyticsMetric, AnalyticsQuery

        query = AnalyticsQuery(scope=self.trunk, metric=AnalyticsMetric(metric), **knobs)
        return [("query", self._service().query(query))]

    def _page(self, token: str | None, limit: int, offset: int = 0) -> list[tuple[str, Any]]:
        if token is None:
            raise AssertionError("no selection token: run analytics-counts first")
        page = self._service().resolve_selection(token, limit=limit, offset=offset)
        return [("occurrences", page)]

    def query(self) -> list[tuple[str, Any]]:
        return self._query("class_counts")

    def query_kept(self) -> list[tuple[str, Any]]:
        return self.query()

    def drill_down(self) -> list[tuple[str, Any]]:
        return self._page(self.token, ANALYTICS_PAGE)

    def compare(self) -> list[tuple[str, Any]]:
        from visionset.kernel.domain import AnalyticsComparisonQuery

        query = AnalyticsComparisonQuery.model_validate(
            {
                "baseline": {"scope": self.release},
                "proposed": {"scope": self.trunk},
                "metric": "class_counts",
            }
        )
        return [("compare", self._service().compare(query))]

    def gallery(self, page: int = 0) -> list[tuple[str, Any]]:
        return self._page(self.token, GALLERY_PAGE, page * GALLERY_PAGE)

    def gallery_next(self, page: int = 1) -> list[tuple[str, Any]]:
        """A later page of a selection whose first page was read. One-page selections repeat it."""
        return self.gallery(page % self.gallery_pages())

    def next_pages(self) -> range:
        return range(1, max(2, self.gallery_pages()))

    def decoded_images(self) -> list[tuple[str, Any]]:
        return self._query("quality_issue_counts", mode="compute")

    def compared_vectors(self) -> list[tuple[str, Any]]:
        return self._query("diversity", embedding_model=self.model)

    def overview(self) -> list[tuple[str, Any]]:
        return [pair for request in OVERVIEW_REQUESTS for pair in getattr(self, request)()]

    def project_dataset(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import ProjectService

        return [("dataset", ProjectService(self.workspace).get_dataset(self.project_id))]

    def dataset_stats(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import DatasetService

        return [("stats", DatasetService(self.workspace).stats(self.dataset_id))]

    def releases(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import ReleaseService

        return [("releases", ReleaseService(self.workspace).list(self.dataset_id))]

    def schema(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import SchemaService

        return [("schema", SchemaService(self.workspace).get_active(self.project_id))]

    def batches(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import BatchService, DatasetService, JobService

        jobs, batches = JobService(self.workspace), BatchService(self.workspace)
        found = batches.list(self.project_id)
        promoted = DatasetService(self.workspace).promoted_asset_ids(self.project_id)
        runs = batches.pre_label_runs()
        modalities = batches.modalities(self.project_id)
        rows = [
            (
                batch,
                jobs.batch_progress(batch.id),
                {
                    "promoted": promoted,
                    "pre_label_run": runs.get(batch.id),
                    "modalities": modalities.get(batch.id, ()),
                },
            )
            for batch in found
        ]
        return [("batches", rows)]

    def changes(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import DatasetService

        return [("changes", DatasetService(self.workspace).changes(self.dataset_id))]

    def quality(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import QualityService

        return [("quality", QualityService(self.workspace).assess_dataset(self.dataset_id))]

    def metrics(self) -> list[tuple[str, Any]]:
        return [("metrics", self._service().list_metrics(self.trunk))]

    def class_counts(self) -> list[tuple[str, Any]]:
        answers = self._query("class_counts", limit=OVERVIEW_BUCKETS)
        self._opened = answers[0][1].selection.token
        return answers

    def first_occurrences(self) -> list[tuple[str, Any]]:
        answers = self._page(self._opened, GALLERY_PAGE)
        self._opened = answers[0][1]
        return answers

    def page_assets(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import IngestService

        asset_ids = dict.fromkeys(one.asset_id for one in self._opened.items)
        return [
            ("asset", IngestService(self.workspace).asset(self.project_id, asset_id))
            for asset_id in asset_ids
        ]

    def page_thumbnails(self) -> list[tuple[str, Any]]:
        from visionset.kernel.services import IngestService

        answers: list[tuple[str, Any]] = []
        for tile in self._opened.items:
            ingest = IngestService(self.workspace)
            with ingest.open_thumbnail(ingest.asset(self.project_id, tile.asset_id)) as stream:
                answers.append(("thumbnail", stream.read()))
        return answers

    def gallery_pages(self) -> int:
        return min(GALLERY_PAGES, math.ceil(self.items / GALLERY_PAGE))


def _body(kind: str, answer: Any) -> bytes:
    if kind == "thumbnail":
        return bytes(answer)
    from visionset.server.analytics_models import (
        AnalyticsComparisonOut,
        AnalyticsMetricInfoOut,
        AnalyticsMetricPage,
        AnalyticsResultOut,
        OccurrenceRefPage,
    )
    from visionset.server.models import (
        AssetOut,
        BatchOut,
        BatchPage,
        DatasetChangeOut,
        DatasetChangePage,
        DatasetOut,
        DatasetStatsOut,
        QualityReportOut,
        ReleaseOut,
        ReleasePage,
        SchemaVersionOut,
    )

    shapes: dict[str, Callable[[Any], Any]] = {
        "asset": AssetOut.of,
        "batches": lambda rows: BatchPage(
            items=[BatchOut.of(batch, progress, **facts) for batch, progress, facts in rows],
            total=len(rows),
        ),
        "changes": lambda found: DatasetChangePage(
            items=[DatasetChangeOut.of(one) for one in found], total=len(found)
        ),
        "compare": AnalyticsComparisonOut.of,
        "dataset": DatasetOut.of,
        "metrics": lambda found: AnalyticsMetricPage(
            items=[AnalyticsMetricInfoOut.of(one) for one in found], total=len(found)
        ),
        "occurrences": OccurrenceRefPage.of,
        "quality": QualityReportOut.of,
        "query": AnalyticsResultOut.of,
        "releases": lambda found: ReleasePage(
            items=[ReleaseOut.of(one) for one in found], total=len(found)
        ),
        "schema": SchemaVersionOut.of,
        "stats": DatasetStatsOut.of,
    }
    body: str = shapes[kind](answer).model_dump_json()
    return body.encode()


class _Tally:
    """SQL statements sent by any engine, and image signal decodes, while it is open."""

    def __init__(self) -> None:
        self.statements = 0
        self.decodes = 0

    def __enter__(self) -> _Tally:
        from sqlalchemy import Engine, event

        from visionset.kernel.services import quality_service

        quality: Any = quality_service
        self._quality = quality
        tally = self
        meter: Any = quality.PillowImageSignalMeter
        self._meter = meter

        class Counting(meter):  # type: ignore[valid-type, misc]
            def measure(self, *args: Any, **kwargs: Any) -> Any:
                tally.decodes += 1
                return super().measure(*args, **kwargs)

        quality.PillowImageSignalMeter = Counting
        event.listen(Engine, "before_cursor_execute", self._record)
        return self

    def __exit__(self, *exc: object) -> None:
        from sqlalchemy import Engine, event

        event.remove(Engine, "before_cursor_execute", self._record)
        self._quality.PillowImageSignalMeter = self._meter

    def _record(self, *args: Any) -> None:
        self.statements += 1


def _counted(act: Callable[[], list[tuple[str, Any]]]) -> dict[str, Any]:
    with _Tally() as tally:
        answers = act()
    return {
        "requests": len(answers),
        "statements": tally.statements,
        "decodes": tally.decodes,
        "bytes": sum(len(_body(kind, answer)) for kind, answer in answers),
        "status": [str(a.status) for kind, a in answers if kind == "query"],
    }


def sc_analytics_counts(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    """Store a vector per asset, then count each operation once. Nothing here is a timing."""
    from visionset.inference import workspace_embedder
    from visionset.kernel.domain import EmbeddingSubject
    from visionset.kernel.domain.analytics import (
        ANALYTICS_MAX_COMPARED_VECTORS,
        ANALYTICS_MAX_DECODED_IMAGES,
    )
    from visionset.kernel.services import EmbeddingService, IngestService

    with _open(ctx) as workspace, meter:
        session = AnalyticsSession(workspace, ctx.state)
        session.model = workspace_embedder(workspace).model
        subjects = [
            EmbeddingSubject.of_asset(one.id)
            for one in IngestService(workspace).assets(session.project_id)
        ]
        EmbeddingService(workspace).embed(
            session.project_id, subjects, session.model, _RandomVectors()
        )
        session.token = session.query()[0][1].selection.token
        operations = {}
        for name in ANALYTICS_OPERATIONS:
            session.prepare(name)
            if name != "gallery_next":
                operations[name] = _counted(getattr(session, name))
                continue
            pages = [_counted(partial(session.gallery_next, page)) for page in session.next_pages()]
        first_page = session.gallery()[0][1]
    _check(
        all(one.source_id is None for one in first_page.items),
        "a tile names a source, so the view also asks for the sources and overview must too",
    )
    _check(
        len({(page["statements"], page["decodes"]) for page in pages}) == 1,
        f"later gallery pages cost different counts: {pages}",
    )
    operations["gallery_next"] = max(pages, key=lambda page: page["bytes"])
    items = ctx.state["items"]
    for name, bound in (
        ("decoded_images", ANALYTICS_MAX_DECODED_IMAGES),
        ("compared_vectors", ANALYTICS_MAX_COMPARED_VECTORS),
    ):
        expected = ["available" if items <= bound else "unavailable"]
        _check(operations[name]["status"] == expected, f"{name} answered {operations[name]}")
    return {
        "details": {"gallery_pages": session.gallery_pages(), "operations": operations},
        "state": {
            "analytics_token": session.token,
            "analytics_model": session.model.model_dump(mode="json"),
        },
    }


def _warm(calls: list[Callable[[], Any]], prepare: Callable[[], None]) -> list[float]:
    """``calls`` in turn, over and over: the first ``WARMUP_CALLS`` are not sampled."""
    for call in range(WARMUP_CALLS):
        prepare()
        calls[call % len(calls)]()
    samples: list[float] = []
    for call in range(WARM_REPETITIONS):
        prepare()
        _timed(samples, calls[call % len(calls)])
    return samples


def sc_analytics_warm(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    meter.roots = [ctx.scratch]
    details: dict[str, Any] = {"warmup": WARMUP_CALLS, "repetitions": WARM_REPETITIONS}
    with _open(ctx) as workspace, meter:
        session = AnalyticsSession(workspace, ctx.state)
        for name in ANALYTICS_OPERATIONS:
            calls: list[Callable[[], Any]] = [getattr(session, name)]
            if name == "gallery_next":
                calls = [partial(session.gallery_next, page) for page in session.next_pages()]
            details[name] = _percentiles(_warm(calls, partial(session.prepare, name)))
    return {"details": details, "state": {}}


def sc_analytics_cold(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    """The first call of one operation in this process; the parent repeats the process."""
    meter.roots = [ctx.scratch]
    samples: list[float] = []
    with _open(ctx) as workspace, meter:
        session = AnalyticsSession(workspace, ctx.state)
        session.prepare(ctx.state["operation"])
        _timed(samples, getattr(session, ctx.state["operation"]))
    return {"details": {"ms": samples[0]}, "state": {}}


def _settle(queue: Any, job_id: Any) -> Any:
    deadline = time.monotonic() + SETTLE_TIMEOUT_S
    while time.monotonic() < deadline:
        job = queue.get(job_id)
        if job.settled:
            return job
        time.sleep(SETTLE_POLL_S)
    raise AssertionError(f"job {job_id} never settled")


def _launch(workspace: Any, runner: Any, job_type: str, payload: dict[str, Any]) -> Any:
    from visionset.kernel.domain import BackgroundJobSpec

    job = workspace.job_queue.enqueue(BackgroundJobSpec(type=job_type, payload=payload))
    runner.wake()
    return job


def _await(queue: Any, job_id: Any, ready: Callable[[Any], bool]) -> Any:
    deadline = time.monotonic() + SETTLE_TIMEOUT_S
    while time.monotonic() < deadline:
        job = queue.get(job_id)
        if ready(job):
            return job
        _check(not job.settled, f"{job.type} settled {job.state.value} too early: {job.error}")
        time.sleep(SETTLE_POLL_S)
    raise AssertionError(f"job {job_id} never got going")


def _query_beside_a_job(
    ctx: Ctx, workspace: Any, runner: Any, act: Callable[[], Any]
) -> tuple[list[float], int]:
    """Warm samples taken wholly while a thumbnail backfill runs in the worker process."""
    from uuid import UUID

    from visionset.jobs.thumbnails import JOB_TYPE, payload_for

    queue = workspace.job_queue
    payload = payload_for(UUID(ctx.state["project_id"]))
    samples: list[float] = []
    jobs = 0
    while len(samples) < WARM_REPETITIONS:
        _check(jobs < WARM_REPETITIONS, f"{jobs} jobs overlapped only {len(samples)} queries")
        with sqlite3.connect(ctx.workspace / "visionset.db", timeout=30) as connection:
            connection.execute("UPDATE asset SET thumbnail_hash = NULL")
        connection.close()
        job = _launch(workspace, runner, JOB_TYPE, payload)
        jobs += 1
        _await(queue, job.id, lambda row: row.state.value == "running")
        while len(samples) < WARM_REPETITIONS:
            one: list[float] = []
            _timed(one, act)
            if queue.get(job.id).settled:
                break
            samples += one
        done = _settle(queue, job.id)
        _check(done.state.value == "succeeded", f"the backfill ended {done.state}: {done.error}")
    return samples, jobs


def _cancellations(ctx: Ctx, workspace: Any, runner: Any) -> list[float]:
    """From ``request_cancel`` to the row settling, on a recipe export already rendering."""
    from uuid import UUID

    from visionset.jobs.export import JOB_TYPE, payload_for

    queue = workspace.job_queue
    payload = payload_for(
        UUID(ctx.state["release_id"]),
        "ultralytics",
        target=None,
        allow_lossy=True,
        recipe=("bench", _recipe(ctx.variants)),
    )
    rng = random.Random(CANCEL_SEED)
    samples: list[float] = []
    for _ in range(CANCEL_REPETITIONS):
        job = _launch(workspace, runner, JOB_TYPE, payload)
        _await(queue, job.id, lambda row: row.state.value == "running" and row.processed > 0)
        # The worker reads the flag once per interval, in step with the progress write just seen.
        time.sleep(rng.uniform(0.0, runner_intervals()["progress_min_interval_s"]))
        seen = queue.get(job.id)
        _check(
            seen.state.value == "running" and 0 < seen.processed < seen.total,
            f"the export was not mid-run when cancelled: {seen.state} {seen.processed}",
        )
        started = time.perf_counter()
        queue.request_cancel(job.id)
        done = _settle(queue, job.id)
        samples.append((time.perf_counter() - started) * 1000)
        _check(
            done.state.value == "cancelled" and done.processed < done.total,
            f"the export ended {done.state} at {done.processed} of {done.total}",
        )
    return samples


def runner_intervals() -> dict[str, float]:
    from visionset.jobs.settings import job_settings

    settings = job_settings()
    return {
        "poll_interval_s": settings.job_poll_interval_s,
        "progress_min_interval_s": settings.job_progress_min_interval_s,
    }


def sc_analytics_jobs(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.jobs import JobRunner
    from visionset.jobs.thumbnails import JOB_TYPE, payload_for

    meter.roots = [ctx.scratch]
    intervals = runner_intervals()
    with _open(ctx) as workspace:
        session = AnalyticsSession(workspace, ctx.state)
        runner = JobRunner(
            workspace.job_queue,
            workspace.root,
            workers=1,
            poll_interval_s=intervals["poll_interval_s"],
            progress_min_interval_s=intervals["progress_min_interval_s"],
        )
        runner.start()
        try:
            # A first job, with nothing to render, pays for starting the worker process.
            first = _launch(workspace, runner, JOB_TYPE, payload_for(UUID(ctx.state["project_id"])))
            _settle(workspace.job_queue, first.id)
            with meter:
                alone = _warm([session.query], partial(session.prepare, "query"))
                beside, jobs = _query_beside_a_job(ctx, workspace, runner, session.query)
                cancelled = _cancellations(ctx, workspace, runner)
        finally:
            runner.stop()
    return {
        "details": {
            "background_job": "assets.backfill_thumbnails",
            "background_jobs_run": jobs,
            "cancelled_job": "export.release",
            "query_alone": _percentiles(alone),
            "query_beside_job": _percentiles(beside),
            "cancel": _percentiles(cancelled),
        },
        "state": {},
    }


class _DiesHalfway:
    """An image processor that SIGKILLs its own process on the ``fatal``-th decode."""

    def __init__(self, inner: Any, fatal: int) -> None:
        self._inner = inner
        self._fatal = fatal
        self._calls = 0

    def stills(self, *args: Any, **kwargs: Any) -> Any:
        self._calls += 1
        if self._calls == self._fatal:
            os.kill(os.getpid(), signal.SIGKILL)
        return self._inner.stills(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def crash_child(ctx: Ctx) -> None:
    """Claim an ingest job as the runner does, run it as its handler does, and die halfway."""
    from visionset.jobs.ingest import JOB_TYPE, payload_for
    from visionset.kernel.adapters import PillowImageProcessor
    from visionset.kernel.domain import BackgroundJobSpec
    from visionset.kernel.services import (
        IngestService,
        ProjectService,
        SourceService,
        WorkspaceService,
    )

    fatal = max(2, ctx.state["items"] // 2 + 1)
    with WorkspaceService.init(
        ctx.workspace,
        name="bench",
        image_processor_factory=lambda: _DiesHalfway(PillowImageProcessor(), fatal),
    ) as workspace:
        project = ProjectService(workspace).create("bench")
        source = SourceService(workspace).register_images(project.id, ctx.data / "images")
        ingest = IngestService(workspace)
        ingest_job = ingest.enqueue(source.id, batch_name="bench")
        workspace.job_queue.enqueue(
            BackgroundJobSpec(type=JOB_TYPE, payload=payload_for(ingest_job.id))
        )
        assert workspace.job_queue.claim("bench-crash") is not None
        (ctx.scratch / "crash.json").write_text(
            json.dumps({"source_id": str(source.id), "ingest_job_id": str(ingest_job.id)})
        )
        ingest.resume(ingest_job.id)


def sc_recovery(ctx: Ctx, meter: Meter) -> dict[str, Any]:
    from uuid import UUID

    from visionset.jobs.runner import ORPHAN_REASON
    from visionset.kernel.services import IngestService, WorkspaceService

    crash = json.loads((ctx.scratch / "crash.json").read_text())
    started = time.perf_counter()
    with WorkspaceService.open(ctx.workspace) as workspace:
        open_s = time.perf_counter() - started
        ingest = IngestService(workspace)
        with meter:
            started = time.perf_counter()
            orphans = workspace.job_queue.sweep_orphans(reason=ORPHAN_REASON)
            sweep_s = time.perf_counter() - started
            stuck = ingest.get(UUID(crash["ingest_job_id"]))
            started = time.perf_counter()
            result = ingest.ingest(UUID(crash["source_id"]), batch_name="bench")
            reingest_s = time.perf_counter() - started
    strays = [path for path in (ctx.workspace / "blobs").iterdir() if path.is_file()]
    _check(len(orphans) == 1, f"swept {len(orphans)} orphans")
    _check(stuck.state.value == "running", f"crashed ingest job is {stuck.state.value}")
    _check(len(result.assets) == ctx.state["items"], f"recovered {len(result.assets)} assets")
    return {
        "details": {
            "open_s": round(open_s, 3),
            "sweep_s": round(sweep_s, 3),
            "reingest_s": round(reingest_s, 3),
            "orphans": len(orphans),
            "crashed_at_processed": stuck.processed,
            "recovered_assets": len(result.assets),
            "created_on_reingest": result.created,
            "workspace_bytes": tree_bytes([ctx.workspace]),
            "stray_temp_files": len(strays),
            "stray_temp_bytes": sum(path.stat().st_size for path in strays),
        },
        "state": {},
    }


SCENARIOS: dict[str, Scenario] = {
    "ingest": sc_ingest,
    "import": sc_import,
    "curate": sc_curate,
    "browse": sc_browse,
    "publish": sc_publish,
    "verify": sc_verify,
    "assess": sc_assess,
    "export": sc_export,
    "export-recipe": sc_export_recipe,
    "points": sc_points,
    "analytics": sc_analytics,
    "analytics-counts": sc_analytics_counts,
    "analytics-warm": sc_analytics_warm,
    "analytics-cold": sc_analytics_cold,
    "analytics-jobs": sc_analytics_jobs,
    "recovery": sc_recovery,
}


def child_main(scenario: str, ctx_path: Path, result_path: Path) -> None:
    raw = json.loads(ctx_path.read_text())
    ctx = Ctx(
        kind=raw["kind"],
        data=Path(raw["data"]),
        workspace=Path(raw["workspace"]),
        scratch=Path(raw["scratch"]),
        state=raw["state"],
        variants=raw["variants"],
    )
    if scenario == "crash":
        crash_child(ctx)
        return
    startup_rss = _maxrss_bytes()
    meter = Meter([ctx.workspace, ctx.scratch])
    outcome = SCENARIOS[scenario](ctx, meter)
    result = {
        "wall_s": round(meter.wall_s, 3),
        "peak_rss_mb": round(_maxrss_bytes() / 2**20, 1),
        "startup_rss_mb": round(startup_rss / 2**20, 1),
        "peak_disk_mb": round((meter.peak_bytes - meter.base_bytes) / 2**20, 1),
        "final_disk_mb": round((meter.final_bytes - meter.base_bytes) / 2**20, 1),
        "details": outcome["details"],
        "state": outcome["state"],
    }
    result_path.write_text(json.dumps(result))


# --- orchestration (the parent process) ------------------------------------


@dataclass
class Dataset:
    name: str
    kind: str
    data: Path
    workspace: Path
    scratch: Path
    characteristics: dict[str, Any]
    scenarios: tuple[str, ...]
    state: dict[str, Any] = field(default_factory=dict)


def _ctx_file(dataset: Dataset, variants: int, workspace: Path | None = None) -> Path:
    path = dataset.scratch / "ctx.json"
    path.write_text(
        json.dumps(
            {
                "kind": dataset.kind,
                "data": str(dataset.data),
                "workspace": str(workspace or dataset.workspace),
                "scratch": str(dataset.scratch),
                "state": dataset.state,
                "variants": variants,
            }
        )
    )
    return path


def _run_child(args: list[str]) -> int:
    process = subprocess.Popen([sys.executable, str(SCRIPT), *args], cwd=REPO_ROOT)
    try:
        return process.wait(timeout=CHILD_TIMEOUT_S)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def _measured(dataset: Dataset, scenario: str, variants: int, workspace: Path) -> dict[str, Any]:
    ctx_path = _ctx_file(dataset, variants, workspace)
    result_path = dataset.scratch / f"result-{scenario}.json"
    result_path.unlink(missing_ok=True)
    code = _run_child(["--child", scenario, "--ctx", str(ctx_path), "--result", str(result_path)])
    if code != 0 or not result_path.exists():
        raise SystemExit(f"{dataset.name}/{scenario} failed with exit code {code}")
    result: dict[str, Any] = json.loads(result_path.read_text())
    return result


def _cold(dataset: Dataset, variants: int) -> dict[str, Any]:
    """Every operation in its own process, ``COLD_PROCESSES`` times, as one report row."""
    runs: dict[str, list[dict[str, Any]]] = {name: [] for name in ANALYTICS_OPERATIONS}
    for _ in range(COLD_PROCESSES):
        for name in ANALYTICS_OPERATIONS:
            dataset.state["operation"] = name
            runs[name].append(_measured(dataset, "analytics-cold", variants, dataset.workspace))
    del dataset.state["operation"]
    every = [run for repeats in runs.values() for run in repeats]
    details: dict[str, Any] = {"processes": COLD_PROCESSES}
    for name, repeats in runs.items():
        details[name] = _percentiles([run["details"]["ms"] for run in repeats]) | {
            "peak_rss_mb": max(run["peak_rss_mb"] for run in repeats)
        }
    return {
        "wall_s": round(sum(run["wall_s"] for run in every), 3),
        **{
            key: max(run[key] for run in every)
            for key in ("peak_rss_mb", "startup_rss_mb", "peak_disk_mb", "final_disk_mb")
        },
        "details": details,
    }


def run_scenario(dataset: Dataset, scenario: str, variants: int) -> dict[str, Any]:
    workspace = dataset.workspace
    crash: dict[str, Any] = {}
    if scenario == "ingest":
        workspace = dataset.workspace.with_name(dataset.workspace.name + "-ingest")
    elif scenario == "recovery":
        workspace = dataset.workspace.with_name(dataset.workspace.name + "-crash")
        crash = _crash(dataset, workspace, variants)
    if scenario in ("ingest", "import"):
        shutil.rmtree(workspace, ignore_errors=True)
    if scenario == "analytics-cold":
        return _cold(dataset, variants)
    result = _measured(dataset, scenario, variants, workspace)
    if scenario == "ingest":
        if dataset.kind == "scans":
            dataset.workspace = workspace
        else:
            shutil.rmtree(workspace, ignore_errors=True)
    if scenario == "recovery":
        result["details"].update(crash)
        shutil.rmtree(workspace, ignore_errors=True)
    dataset.state.update(result.pop("state"))
    return result


def _crash(dataset: Dataset, workspace: Path, variants: int) -> dict[str, Any]:
    shutil.rmtree(workspace, ignore_errors=True)
    (dataset.scratch / "crash.json").unlink(missing_ok=True)
    ctx_path = _ctx_file(dataset, variants, workspace)
    started = time.perf_counter()
    code = _run_child(["--child", "crash", "--ctx", str(ctx_path)])
    if code != -signal.SIGKILL:
        raise SystemExit(f"{dataset.name}/recovery: the crash child exited {code}, not SIGKILL")
    return {
        "killed_after_s": round(time.perf_counter() - started, 3),
        "killed_at_processed": _ingest_progress(workspace / "visionset.db"),
    }


def _ingest_progress(db: Path) -> int:
    if not db.exists():
        return 0
    try:
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=0.1) as connection:
            row = connection.execute("SELECT max(processed) FROM ingest_job").fetchone()
    except sqlite3.Error:
        return 0
    return int(row[0] or 0) if row else 0


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def _memory_gib() -> float | None:
    try:
        pages = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (ValueError, OSError, AttributeError):
        return None
    return round(pages / 2**30, 1)


def _filesystem(path: Path) -> str | None:
    try:
        mounts = Path("/proc/mounts").read_text().splitlines()
    except OSError:
        return None
    best, kind = "", None
    resolved = str(path.resolve())
    for line in mounts:
        parts = line.split()
        if len(parts) > 2 and resolved.startswith(parts[1]) and len(parts[1]) > len(best):
            best, kind = parts[1], parts[2]
    return kind


def environment(workdir: Path) -> dict[str, Any]:
    from visionset import __version__

    commit = _git("rev-parse", "HEAD")
    dirty = _git("status", "--porcelain")
    return {
        "visionset": __version__,
        "commit": commit,
        "dirty": bool(dirty) if dirty is not None else None,
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpu": _cpu_model(),
        "logical_cpus": os.cpu_count(),
        "memory_gib": _memory_gib(),
        "workdir_filesystem": _filesystem(workdir),
    }


def build_datasets(profile: Profile, data_root: Path, only: set[str]) -> list[Dataset]:
    datasets: list[Dataset] = []

    def make(
        name: str, kind: str, scenarios: tuple[str, ...], generate: Callable[[Path], dict[str, Any]]
    ) -> None:
        if not only & {kind, name}:
            return
        base = data_root / name
        shutil.rmtree(base, ignore_errors=True)
        data = base / "source"
        (base / "scratch").mkdir(parents=True)
        started = time.perf_counter()
        characteristics = generate(data)
        characteristics["generate_s"] = round(time.perf_counter() - started, 2)
        print(f"generated {name}: {characteristics}", flush=True)
        datasets.append(
            Dataset(
                name=name,
                kind=kind,
                data=data,
                workspace=base / "workspace",
                scratch=base / "scratch",
                characteristics=characteristics,
                scenarios=scenarios,
                state={
                    "items": characteristics["items"],
                    "labels": characteristics.get("labels", 0),
                    "analytics_vectors": profile.analytics_vectors,
                },
            )
        )

    largest = max(profile.images) if profile.images else 0
    for index, count in enumerate(profile.images):
        tier = TIER_NAMES[index] if index < len(TIER_NAMES) else f"tier{index + 1}"
        scenarios = tuple(
            name
            for name in profile.image_scenarios
            if not (name == "recovery" and count != largest)
            and not (name == "analytics-jobs" and count < JOB_MIN_ITEMS)
        )
        make(
            f"images-{tier}",
            "images",
            scenarios,
            partial(generate_images, count=count, size=profile.image_size),
        )
    if profile.sequence_frames:
        make(
            "sequence",
            "sequence",
            SEQUENCE_SCENARIOS,
            lambda root: generate_sequence(
                root, profile.sequence_frames, profile.sequence_tracks, profile.sequence_size
            ),
        )
    if profile.scans:
        make(
            "scans",
            "scans",
            SCAN_SCENARIOS,
            lambda root: generate_scans(root, profile.scans, profile.scan_points),
        )
    return datasets


def markdown(report: dict[str, Any]) -> str:
    env = report["environment"]
    lines = [
        f"# VisionSet benchmark - profile `{report['profile']}`",
        "",
        f"- commit `{env['commit']}`{' (dirty)' if env['dirty'] else ''}, "
        f"VisionSet {env['visionset']}",
        f"- {env['cpu']}, {env['logical_cpus']} logical CPUs, {env['memory_gib']} GiB RAM",
        f"- {env['os']} {env['machine']}, Python {env['python']}, "
        f"workdir on {env['workdir_filesystem']}",
        "",
        "| Dataset | Items | Scenario | Wall (s) | Peak RSS (MiB) | Peak extra disk (MiB) "
        "| Notes |",
        "| --- | ---: | --- | ---: | ---: | ---: | --- |",
    ]
    for row in report["results"]:
        lines.append(
            f"| {row['dataset']} | {row['items']} | {row['scenario']} | {row['wall_s']:.2f} "
            f"| {row['peak_rss_mb']:.0f} | {row['peak_disk_mb']:.1f} | {_notes(row['details'])} |"
        )
    lines += _analytics_table(report)
    lines += ["", "Reproduce:", "", "```", report["command"], "```", ""]
    return "\n".join(lines)


def _analytics_table(report: dict[str, Any]) -> list[str]:
    lines = [
        "",
        "| Images | Operation | Cold p50 / p95 (ms) | Warm p50 / p95 (ms) | Peak RSS (MiB) "
        "| SQL statements | Decodes | Bytes |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    header = len(lines)
    for items, measured in analytics_metrics(report).items():
        counts = analytics_counts(report).get(items, {})
        for name, found in measured.items():
            if "cold_p50_ms" not in found or "warm_p50_ms" not in found or name not in counts:
                continue
            lines.append(
                f"| {items:,} | {name} | {_ms(found['cold_p50_ms'])} / {_ms(found['cold_p95_ms'])} "
                f"| {_ms(found['warm_p50_ms'])} / {_ms(found['warm_p95_ms'])} "
                f"| {found['peak_rss_mb']:.0f} | {counts[name]['statements']:,} "
                f"| {counts[name]['decodes']:,} | {counts[name]['bytes']:,} |"
            )
    return lines if len(lines) > header else []


def _ms(value: float) -> str:
    return f"{value:.2f}" if value < 1 else f"{value:.0f}"


def _notes(details: dict[str, Any]) -> str:
    parts = []
    for key, value in details.items():
        if isinstance(value, dict) and "p50_ms" in value:
            parts.append(f"{key} p50 {value['p50_ms']} / p95 {value['p95_ms']} ms")
        elif key.endswith("_s"):
            parts.append(f"{key} {value}")
    return "; ".join(parts)


def compare(
    report: dict[str, Any],
    baseline_path: Path,
    headroom: float,
    scenarios: set[str] | None = None,
) -> list[str]:
    """Breaches of ``headroom`` against a baseline, and baseline rows the new run lacks.

    A baseline row is expected again when its dataset ran at the same size and its
    scenario was not excluded by ``scenarios``; datasets left out by ``--only`` are not.
    """
    baseline = json.loads(baseline_path.read_text())
    current = {(row["dataset"], row["scenario"]): row for row in report["results"]}
    sizes = {d["name"]: d["items"] for d in report.get("datasets", [])}
    breaches = []
    for old in baseline["results"]:
        key = (old["dataset"], old["scenario"])
        row = current.get(key)
        if row is None:
            if sizes.get(old["dataset"]) == old["items"] and (
                scenarios is None or old["scenario"] in scenarios
            ):
                breaches.append(f"{key[0]}/{key[1]} is in the baseline and missing from this run")
            continue
        if old["items"] != row["items"]:
            continue
        for metric in ("wall_s", "peak_rss_mb"):
            if old[metric] > 0 and row[metric] > headroom * old[metric]:
                breaches.append(
                    f"{key[0]}/{key[1]} {metric} {row[metric]} > {headroom} x {old[metric]}"
                )
    return breaches


# --- analytics budgets -------------------------------------------------------


def _analytics_rows(report: dict[str, Any]) -> dict[int, dict[str, dict[str, Any]]]:
    tiers: dict[int, dict[str, dict[str, Any]]] = {}
    for row in report["results"]:
        if row["scenario"] in ANALYTICS_SCENARIOS and row["scenario"].startswith("analytics-"):
            tiers.setdefault(row["items"], {})[row["scenario"]] = row
    return tiers


def analytics_counts(report: dict[str, Any]) -> dict[int, dict[str, dict[str, Any]]]:
    """Images -> operation -> its exact counts, for each size that counted them."""
    return {
        items: rows["analytics-counts"]["details"]["operations"]
        for items, rows in _analytics_rows(report).items()
        if "analytics-counts" in rows
    }


def analytics_metrics(report: dict[str, Any]) -> dict[int, dict[str, dict[str, float]]]:
    """Images -> operation or scenario -> each measured value a budget is derived from."""
    tiers: dict[int, dict[str, dict[str, float]]] = {}
    for items, rows in _analytics_rows(report).items():
        found: dict[str, dict[str, float]] = {}
        for scenario, prefix in (
            ("analytics-cold", "cold_"),
            ("analytics-warm", "warm_"),
            ("analytics-jobs", ""),
        ):
            if scenario not in rows:
                continue
            for name, value in rows[scenario]["details"].items():
                if isinstance(value, dict):
                    entry = found.setdefault(name, {})
                    entry |= {f"{prefix}{q}_ms": value[f"{q}_ms"] for q in ("p50", "p95")}
                    if "peak_rss_mb" in value:
                        entry["peak_rss_mb"] = value["peak_rss_mb"]
            if scenario != "analytics-cold":
                found[scenario] = {"peak_rss_mb": rows[scenario]["peak_rss_mb"]}
        for name, counted in analytics_counts(report).get(items, {}).items():
            found.setdefault(name, {})["bytes"] = counted["bytes"]
        tiers[items] = found
    return tiers


def expected_count(forms: list[dict[str, Any]], counted: str, items: int) -> int:
    """The first form whose ``max_assets`` holds ``items``; the last one has no bound."""
    form = next(f for f in forms if f["max_assets"] is None or items <= f["max_assets"])[counted]
    total: int = (
        form["fixed"]
        + form["per_asset"] * items
        + form["per_500_assets"] * math.ceil(items / 500)
        + form["per_first_page_asset"] * min(items, GALLERY_PAGE)
    )
    return total


def count_breaches(report: dict[str, Any], budgets: dict[str, Any]) -> list[str]:
    breaches = []
    for items, operations in analytics_counts(report).items():
        for name, forms in budgets["counts"].items():
            if name not in operations:
                breaches.append(f"{items} images/{name} was not counted")
                continue
            for counted in COUNTED:
                actual = operations[name][counted]
                budget = expected_count(forms, counted, items)
                if actual > budget:
                    breaches.append(f"{items} images/{name} {counted} {actual} > {budget}")
                elif actual < budget:
                    breaches.append(
                        f"{items} images/{name} {counted} {actual} is below its budget of "
                        f"{budget}: lower the budget to record the improvement"
                    )
        breaches += [
            f"{items} images/{name} has no count budget"
            for name in operations
            if name not in budgets["counts"]
        ]
    return breaches


def _machine(environment: dict[str, Any]) -> tuple[Any, ...]:
    """What makes timings comparable: a kernel or Python patch update does not change it."""
    return (
        environment["cpu"],
        environment["logical_cpus"],
        environment["os"].split()[0],
        environment["python"].split(".")[:2],
    )


def check_budgets(report: dict[str, Any], budgets: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Breaches, and notes on what was not compared."""
    breaches = count_breaches(report, budgets)
    notes = []
    same = budgets["reference"] is not None and _machine(report["environment"]) == _machine(
        budgets["reference"]
    )
    if not same:
        notes.append(
            "timings and RSS were NOT compared: the budgets were recorded on another machine, "
            "or not yet"
        )
    if not budgets["tiers"]:
        breaches.append("the budgets file holds no tier: record one with --write-budgets")
    counts = analytics_counts(report)
    measured = analytics_metrics(report)
    for items in measured:
        if str(items) not in budgets["tiers"]:
            notes.append(f"{items} images has no recorded tier: only its counts were compared")
        if items not in counts:
            breaches.append(f"{items} images has no operation counts in this run")
    for tier, recorded in budgets["tiers"].items():
        found = measured.get(int(tier))
        if found is None:
            breaches.append(f"{tier} images is budgeted and missing from this run")
            continue
        for name, ceilings in recorded["budget"].items():
            for metric, ceiling in ceilings.items():
                value = found.get(name, {}).get(metric)
                if value is None:
                    breaches.append(f"{tier} images/{name} {metric} is missing from this run")
                elif value > ceiling and (same or metric == "bytes"):
                    breaches.append(f"{tier} images/{name} {metric} {value} > {ceiling}")
    return breaches, notes


def _ceiling(metric: str, value: float) -> int:
    """Timing and RSS at 3x, bytes at 1.1x, rounded up as docs/content/performance.md states."""
    if metric == "bytes":
        return math.ceil(value * BUDGET_BYTES_HEADROOM / 100) * 100
    raised = value * BUDGET_HEADROOM
    step = 1 if metric.endswith("_ms") and raised < 10 else 10
    return math.ceil(raised / step) * step


def derive_budgets(report: dict[str, Any], counts: dict[str, Any]) -> dict[str, Any]:
    """A budgets file from one report. The count formulas are kept, never fitted."""
    environment = report["environment"]
    return {
        "schema": BUDGET_SCHEMA,
        "derivation": {
            "timing_and_rss": f"{BUDGET_HEADROOM:g} x baseline, rounded up to the next 10 "
            "(a timing under 10 ms: to the next 1)",
            "bytes": f"{BUDGET_BYTES_HEADROOM:g} x baseline, rounded up to the next 100",
            "counts": "exact: a count above or below its formula is a breach",
        },
        "reference": {key: environment[key] for key in ("cpu", "logical_cpus", "os", "python")},
        "source": {
            "commit": environment["commit"],
            "dirty": environment["dirty"],
            "generated_at": report["generated_at"],
            "command": report["command"],
            "measurement": report["measurement"],
        },
        "counts": counts,
        "tiers": {
            str(items): {
                "baseline": found,
                "budget": {
                    name: {metric: _ceiling(metric, value) for metric, value in values.items()}
                    for name, values in found.items()
                },
            }
            for items, found in analytics_metrics(report).items()
        },
    }


def unmeasured(report: dict[str, Any]) -> list[str]:
    """What a baseline would lack: every tier needs all four analytics scenarios."""
    wanted = [name for name in ANALYTICS_SCENARIOS if name.startswith("analytics-")]
    tiers = _analytics_rows(report)
    if not tiers:
        return ["the run measured no analytics tier"]
    return [
        f"{items} images/{name} did not run"
        for items, rows in tiers.items()
        for name in wanted
        if name not in rows
    ]


def measurement() -> dict[str, Any]:
    return {
        "warmup_calls": WARMUP_CALLS,
        "warm_repetitions": WARM_REPETITIONS,
        "cold_processes": COLD_PROCESSES,
        "cancel_repetitions": CANCEL_REPETITIONS,
        "gallery_page": GALLERY_PAGE,
        "gallery_pages": GALLERY_PAGES,
        "overview_requests": list(OVERVIEW_REQUESTS),
        "settle_poll_s": SETTLE_POLL_S,
        "job_runner": runner_intervals(),
        "seeds": {
            "images": "the image's index",
            "split": SPLIT_SEED,
            "vectors": "the asset's embedding key",
            "cancel_delay": CANCEL_SEED,
        },
    }


def _size(text: str) -> tuple[int, int]:
    width, _, height = text.partition("x")
    return int(width), int(height)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--profile", choices=sorted(PROFILES), default="quick")
    parser.add_argument("--images", help="comma-separated image collection sizes, e.g. 500,2000")
    parser.add_argument("--image-size", type=_size, help="WIDTHxHEIGHT of the generated images")
    parser.add_argument("--sequence-frames", type=int)
    parser.add_argument("--scans", type=int)
    parser.add_argument("--scan-points", type=int)
    parser.add_argument(
        "--only",
        default="images,sequence,scans",
        help="datasets to run: kinds (images, sequence, scans) or names (images-small, ...)",
    )
    parser.add_argument("--scenarios", help="comma-separated scenario names to keep")
    parser.add_argument(
        "--workdir", type=Path, help="where data and workspaces go (default: a temp dir)"
    )
    parser.add_argument("--report", type=Path, help="report path stem (default: <workdir>/report)")
    parser.add_argument("--keep", action="store_true", help="keep generated data and workspaces")
    parser.add_argument("--compare", type=Path, help="a previous report.json to compare against")
    parser.add_argument("--headroom", type=float, default=3.0)
    parser.add_argument(
        "--budgets", type=Path, help="analytics budgets to hold this run to; exits 1 on a breach"
    )
    parser.add_argument(
        "--write-budgets",
        type=Path,
        help="rewrite this budgets file from this run, keeping its count formulas",
    )
    parser.add_argument("--child", help=argparse.SUPPRESS)
    parser.add_argument("--ctx", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--result", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.child:
        child_main(args.child, args.ctx, args.result)
        return 0

    base = PROFILES[args.profile]
    profile = Profile(
        images=tuple(int(n) for n in args.images.split(",")) if args.images else base.images,
        image_size=args.image_size or base.image_size,
        sequence_frames=args.sequence_frames or base.sequence_frames,
        sequence_tracks=base.sequence_tracks,
        sequence_size=base.sequence_size,
        scans=args.scans or base.scans,
        scan_points=args.scan_points or base.scan_points,
        recipe_variants=base.recipe_variants,
        analytics_vectors=base.analytics_vectors,
        image_scenarios=base.image_scenarios,
    )
    workdir = (args.workdir or Path(tempfile.mkdtemp(prefix="visionset-bench-"))).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    data_root = workdir / "data"
    if _filesystem(workdir) == "tmpfs":
        print(
            f"warning: {workdir} is on tmpfs; disk timings will not reflect a real disk", flush=True
        )
    keep = set(args.scenarios.split(",")) if args.scenarios else None
    stem = args.report or workdir / "report"
    if args.compare and not args.compare.is_file():
        parser.error(f"--compare: no such file {args.compare}")
    if args.compare and args.compare.resolve() == stem.with_suffix(".json").resolve():
        parser.error("--compare names the file --report would overwrite")
    if args.budgets and args.write_budgets:
        parser.error("--budgets checks a file and --write-budgets replaces it; give one")
    budgets_path = args.budgets or args.write_budgets
    budgets: dict[str, Any] = json.loads(budgets_path.read_text()) if budgets_path else {}

    started = time.perf_counter()
    datasets = build_datasets(profile, data_root, set(args.only.split(",")))
    results = []
    for dataset in datasets:
        for scenario in dataset.scenarios:
            if keep is not None and scenario not in keep:
                continue
            outcome = run_scenario(dataset, scenario, profile.recipe_variants)
            row = {
                "dataset": dataset.name,
                "items": dataset.state["items"],
                "scenario": scenario,
                **outcome,
            }
            results.append(row)
            print(
                f"{dataset.name:>14} {scenario:<14} {row['wall_s']:>8.2f}s "
                f"rss {row['peak_rss_mb']:>7.1f} MiB disk +{row['peak_disk_mb']:.1f} MiB",
                flush=True,
            )

    command = shlex.join(
        [
            "uv",
            "run",
            "python",
            "scripts/bench_baseline.py",
            *(argv if argv is not None else sys.argv[1:]),
        ]
    )
    report = {
        "schema": REPORT_SCHEMA,
        "profile": args.profile,
        "parameters": asdict(profile),
        "measurement": measurement(),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total_s": round(time.perf_counter() - started, 1),
        "environment": environment(workdir),
        "datasets": [{"name": d.name, "kind": d.kind, **d.characteristics} for d in datasets],
        "results": results,
        "command": command,
    }
    breaches = compare(report, args.compare, args.headroom, keep) if args.compare else []
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(markdown(report))
    print(markdown(report))
    print(f"report: {stem.with_suffix('.json')} and {stem.with_suffix('.md')}")
    if not args.keep:
        shutil.rmtree(data_root, ignore_errors=True)

    if args.budgets:
        found, notes = check_budgets(report, budgets)
        breaches += found
        for note in notes:
            print(f"note: {note}")
    if args.write_budgets:
        refused = unmeasured(report) + count_breaches(report, budgets)
        if not refused:
            derived = derive_budgets(report, budgets["counts"])
            args.write_budgets.write_text(json.dumps(derived, indent=2) + "\n")
            print(f"budgets: {args.write_budgets}")
        breaches += [f"budgets not written: {reason}" for reason in refused]
    for breach in breaches:
        print(f"over budget: {breach}")
    return 1 if breaches else 0


if __name__ == "__main__":
    sys.exit(main())
