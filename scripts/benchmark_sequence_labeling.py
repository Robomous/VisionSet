"""Benchmark sequence auto-labeling arms on held-out synthetic sequences, reproducibly.

Every sequence is generated at run time from a fixed seed (the #1729 scene: a striped
ellipse ``car`` and a checkered square ``sign`` moving over blurred noise, beside a
static ellipse that nobody labels), split into train and evaluation sequences that
share no source and no frame. Each evaluation sequence is imported into a scratch
workspace, seeded on its own first and middle frames, and every arm is scored on the
other frames only. Nothing the arms propose is accepted, and the report says so.

Usage:
    uv run python scripts/benchmark_sequence_labeling.py fixtures --out ~/.cache/visionset-bench
    uv run python scripts/benchmark_sequence_labeling.py run --out report
    uv run python scripts/benchmark_sequence_labeling.py run --arms propagation --out report \\
        --real --device cuda:0 --baseline earlier.json
    uv run python scripts/benchmark_sequence_labeling.py compare earlier.json report.json

Without ``--real`` the detector is this build's stand-in and propagation is refused by
it, which the report records; ``--real`` runs D-FINE and SAM 2.1 from the Hub cache and
downloads nothing. See docs/content/performance.md#benchmarking-sequence-auto-labeling.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

FIXTURE_ID = "synthetic-shapes-v1"
SEED = 1784
NAMESPACE = UUID("2b8f0c4e-7d1a-4c55-9e3b-1784c0ffee00")
CLASSES = ("car", "sign")
ARMS = ("detector", "interpolation", "propagation", "example_conditioned")
EXAMPLE_CONDITIONED_SEAM = (
    "no example-conditioned generator on this build yet (#1748); it will read exemplars "
    "from the train split only"
)
DETECTOR = ("ustc-community/dfine-small-coco", "f79e65b5fbb33ceb9d3ebba042955d7410c608f8")
SAM_MODELS = (
    "facebook/sam2.1-hiera-tiny",
    "facebook/sam2.1-hiera-small",
    "facebook/sam2.1-hiera-base-plus",
    "facebook/sam2.1-hiera-large",
)


class BenchmarkError(ValueError):
    """Input the benchmark cannot measure; the message names what is wrong."""


# --- fixture -----------------------------------------------------------------------------


@dataclass(frozen=True)
class FixtureSpec:
    seed: int = SEED
    train: int = 2
    evaluation: int = 4
    frames: int = 16
    width: int = 384
    height: int = 288

    def check(self) -> None:
        if self.train < 0 or self.evaluation < 1:
            raise BenchmarkError("at least one evaluation sequence is required")
        if self.frames < 3:
            raise BenchmarkError("a sequence needs at least 3 frames: two seeds and one scored")
        if not (64 <= self.width <= 1920 and 48 <= self.height <= 1080):
            raise BenchmarkError("frames must be 64x48 to 1920x1080 pixels")

    @property
    def seed_positions(self) -> tuple[int, int]:
        return 0, self.frames // 2


@dataclass
class Clip:
    """One generated sequence: JPEG frames and each object's visible pixels per frame."""

    name: str
    split: str
    frames: list[bytes]
    #: ``truth[object][position]``: a row-major boolean array.
    truth: dict[str, list[Any]]
    width: int
    height: int
    _geometry: dict[tuple[str, int, str], Any] = field(default_factory=dict, repr=False)

    @property
    def source_id(self) -> UUID:
        return uuid5(NAMESPACE, f"source:{self.name}")

    @cached_property
    def hashes(self) -> tuple[str, ...]:
        return tuple(hashlib.sha256(frame).hexdigest() for frame in self.frames)

    def visible(self, name: str, position: int) -> bool:
        return bool(self.truth[name][position].any())

    def geometry(self, name: str, position: int, kind: str) -> Any:
        """The object's ``bbox``, ``mask`` or ``polygon`` at ``position``, from its pixels."""
        key = (name, position, kind)
        if key not in self._geometry:
            self._geometry[key] = _geometry_of(self.truth[name][position], kind)
        return self._geometry[key]


def _geometry_of(binary: Any, kind: str) -> Any:
    import numpy as np

    from visionset.kernel.domain import BboxGeometry
    from visionset.kernel.domain.raster_mask import mask_from_bitmap, trace_mask

    height, width = binary.shape
    if kind == "bbox":
        ys, xs = np.nonzero(binary)
        x0, y0 = float(xs.min()), float(ys.min())
        return BboxGeometry(
            x=x0, y=y0, width=float(xs.max() + 1) - x0, height=float(ys.max() + 1) - y0
        )
    mask = mask_from_bitmap(
        np.ascontiguousarray(binary.T).astype(np.uint8).tobytes(), height=height, width=width
    )
    if kind == "mask":
        return mask
    regions = trace_mask(mask)
    return max(regions, key=lambda one: len(one.outer.points)).outer


def generate(spec: FixtureSpec) -> list[Clip]:
    """Every sequence of the fixture, train first; the same spec always draws the same bytes."""
    spec.check()
    names = [("train", f"train-{i}") for i in range(spec.train)]
    names += [("evaluation", f"eval-{i}") for i in range(spec.evaluation)]
    return [_clip(spec, index, split, name) for index, (split, name) in enumerate(names)]


def _clip(spec: FixtureSpec, index: int, split: str, name: str) -> Clip:
    import numpy as np
    from PIL import Image, ImageFilter

    width, height, last = spec.width, spec.height, spec.frames - 1
    rng = np.random.default_rng([spec.seed, index])
    noise = rng.integers(40, 216, (max(2, height // 12), max(2, width // 12), 3), dtype=np.uint8)
    background = np.array(
        Image.fromarray(noise)
        .resize((width, height), Image.BICUBIC)
        .filter(ImageFilter.GaussianBlur(3))
    )
    yy, xx = np.mgrid[0:height, 0:width]
    stripes = ((xx + yy) // 6) % 2 == 0
    checks = ((xx // 8) + (yy // 8)) % 2 == 0
    draw = rng.uniform(size=6)
    car_x0, car_y = width * (0.12 + 0.08 * draw[0]), height * (0.3 + 0.12 * draw[1])
    car_travel = width * (0.4 + 0.12 * draw[2])
    side = int(width * 0.135)
    sign_x0, sign_y0 = width * (0.7 + 0.08 * draw[3]), height * (0.06 + 0.08 * draw[4])
    sign_dx, sign_dy = -width * (0.3 + 0.1 * draw[5]), height * 0.4

    def ellipse(cx: float, cy: float, rx: float, ry: float) -> Any:
        return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0

    frames: list[bytes] = []
    truth: dict[str, list[Any]] = {"car": [], "sign": []}
    for t in range(spec.frames):
        f = t / last
        pixels = background.copy()
        distractor = ellipse(width * 0.83, height * 0.8, width * 0.078, height * 0.07)
        car = ellipse(
            car_x0 + car_travel * f, car_y, width * (0.073 + 0.04 * f), height * (0.07 + 0.03 * f)
        )
        left, top = int(sign_x0 + sign_dx * f), int(sign_y0 + sign_dy * f)
        sign = (xx >= left) & (xx < left + side) & (yy >= top) & (yy < top + side)
        for shape in (distractor, car):
            pixels[shape & stripes] = (230, 60, 40)
            pixels[shape & ~stripes] = (250, 210, 60)
        pixels[sign & checks] = (30, 80, 220)
        pixels[sign & ~checks] = (40, 200, 190)
        buffer = BytesIO()
        Image.fromarray(pixels).save(buffer, format="JPEG", quality=95)
        frames.append(buffer.getvalue())
        truth["car"].append(car & ~sign)
        truth["sign"].append(sign)
    return Clip(name, split, frames, truth, width, height)


def split_of(clips: Sequence[Clip]) -> Any:
    from visionset.kernel.domain.sequence_benchmark import BenchmarkSequence, BenchmarkSplit

    def record(clip: Clip) -> BenchmarkSequence:
        return BenchmarkSequence(
            name=clip.name, source_id=clip.source_id, content_hashes=clip.hashes
        )

    return BenchmarkSplit(
        train=tuple(record(c) for c in clips if c.split == "train"),
        evaluation=tuple(record(c) for c in clips if c.split == "evaluation"),
    )


def fixture_document(spec: FixtureSpec, clips: Sequence[Clip]) -> dict[str, Any]:
    """The fixture as JSON: its spec, and per frame the content hash and every label."""
    sequences = []
    for clip in clips:
        frames = []
        for position, digest in enumerate(clip.hashes):
            labels = {
                name: {
                    kind: clip.geometry(name, position, kind).model_dump(mode="json")
                    for kind in ("bbox", "mask")
                }
                for name in CLASSES
                if clip.visible(name, position)
            }
            frames.append({"position": position, "sha256": digest, "labels": labels})
        sequences.append(
            {
                "name": clip.name,
                "split": clip.split,
                "source_id": str(clip.source_id),
                "frames": frames,
            }
        )
    return {
        "id": FIXTURE_ID,
        "seed": spec.seed,
        "frames": spec.frames,
        "size": [spec.width, spec.height],
        "seed_positions": list(spec.seed_positions),
        "sequences": sequences,
    }


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True) + "\n"


# --- arms --------------------------------------------------------------------------------


@dataclass(frozen=True)
class ModelChoice:
    model_id: str
    revision: str
    device: str = "cpu"
    precision: str = "fp32"


@dataclass(frozen=True)
class Models:
    """The connection each model-backed arm runs on, and how its admission is described."""

    detector: ModelChoice
    propagation: ModelChoice
    #: ``stub``, ``real``, or ``injected`` when a caller hands its own pool.
    mode: str = "stub"


def stub_models() -> Models:
    from visionset.inference.stub_provider import STUB_MODEL_ID, STUB_MULTI_REVISION

    stand_in = ModelChoice(STUB_MODEL_ID, STUB_MULTI_REVISION)
    return Models(detector=stand_in, propagation=stand_in, mode="stub")


@dataclass
class _Prediction:
    position: int
    label_class: str
    geometry: Any
    confidence: float | None


@dataclass
class _ArmRun:
    arm: str
    seeded_with: str | None
    predictions: dict[str, list[_Prediction]] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=dict)
    model: Any = None
    refusal: str | None = None
    unchanged: bool | None = None

    def count(self, reason: str, n: int = 1) -> None:
        if n:
            self.skipped[reason] = self.skipped.get(reason, 0) + n


class _World:
    """A scratch workspace holding every evaluation sequence, seeded in one geometry."""

    def __init__(
        self, root: Path, clips: Sequence[Clip], spec: FixtureSpec, models: Models
    ) -> None:
        from visionset.kernel.domain import ConnectionType, GeometryType, LabelClass
        from visionset.kernel.services import (
            InferenceConnectionService,
            ProjectService,
            SchemaService,
            WorkspaceService,
        )

        self.spec = spec
        self.models = models
        self.workspace = WorkspaceService.init(root)
        project = ProjectService(self.workspace).create("benchmark")
        SchemaService(self.workspace).create_version(
            project.id,
            [
                LabelClass(name=name, geometries=(GeometryType.BBOX, GeometryType.MASK))
                for name in CLASSES
            ],
        )
        self.clips = {clip.name: clip for clip in clips}
        self.jobs: dict[str, UUID] = {}
        self.sources: dict[str, UUID] = {}
        self.occurrences: dict[str, list[Any]] = {}
        for clip in clips:
            self._import(project.id, clip)
        connections = InferenceConnectionService(self.workspace)
        self.connections = {}
        for arm, choice in (("detector", models.detector), ("propagation", models.propagation)):
            self.connections[arm] = connections.create(
                arm,
                connection_type=ConnectionType.LOCAL,
                model_id=choice.model_id,
                model_revision=choice.revision,
                device=choice.device,
                precision=choice.precision,
            )
        self.seeds: dict[tuple[str, str], list[Any]] = {}

    def _import(self, project_id: UUID, clip: Clip) -> None:
        from visionset.kernel.domain import IncomingFrame, VideoMetadata
        from visionset.kernel.services import (
            BatchService,
            JobService,
            SourceService,
            VideoImportService,
        )

        imports = VideoImportService(self.workspace)
        session = imports.start(
            project_id,
            display_name=f"{clip.name}.webm",
            metadata=VideoMetadata(
                width=clip.width,
                height=clip.height,
                fps=1.0,
                duration_seconds=float(len(clip.frames)),
                codec="vp9",
            ),
            extraction_fps=1.0,
            materializer="benchmark",
            batch_name=clip.name,
        )
        imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=n,
                    requested_timestamp=float(n),
                    source_timestamp=None,
                    width=clip.width,
                    height=clip.height,
                    content=BytesIO(content),
                )
                for n, content in enumerate(clip.frames)
            ],
        )
        batch = imports.commit(session.id)
        source_id = imports.get(session.id).source_id
        assert source_id is not None
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        jobs.start(job.id)
        self.jobs[clip.name] = job.id
        self.sources[clip.name] = source_id
        occurrences = sorted(
            SourceService(self.workspace).occurrences(source_id), key=lambda o: o.position
        )
        stored = self._hashes([o.asset_id for o in occurrences])
        if [stored[o.asset_id] for o in occurrences] != list(clip.hashes):
            raise BenchmarkError(f"{clip.name}: the imported frames are not the fixture's bytes")
        self.occurrences[clip.name] = occurrences

    def _hashes(self, asset_ids: Sequence[UUID]) -> dict[UUID, str]:
        with self.workspace.unit_of_work() as uow:
            return {one: uow.assets.get(one).content_hash for one in asset_ids}

    def ready(self, fetch: Callable[[Any, UUID], Any]) -> None:
        for arm, connection in list(self.connections.items()):
            self.connections[arm] = fetch(self.workspace, connection.id)

    def seed(self, kind: str) -> None:
        """Label each object on its sequence's seed frames, as a person would, and resolve them."""
        from visionset.kernel.domain import Annotation
        from visionset.kernel.services import AnnotationService
        from visionset.kernel.services.keyframe_service import KeyframeService

        annotations, keyframes = AnnotationService(self.workspace), KeyframeService(self.workspace)
        for name, clip in self.clips.items():
            for label_class in CLASSES:
                resolved = []
                for position in self.spec.seed_positions:
                    if not clip.visible(label_class, position):
                        raise BenchmarkError(
                            f"{name}: {label_class} is not visible on seed frame {position}"
                        )
                    occurrence = self.occurrences[name][position]
                    (stored,) = annotations.add(
                        self.jobs[name],
                        [
                            Annotation(
                                asset_id=occurrence.asset_id,
                                label_class=label_class,
                                schema_version=1,
                                geometry=clip.geometry(label_class, position, kind),
                                provenance="human",
                            )
                        ],
                    )
                    resolved.append(keyframes.resolve(self.jobs[name], occurrence.id, stored.id))
                self.seeds[(name, label_class)] = resolved

    def stored(self) -> list[tuple[str, str, str]]:
        """Every stored label, as a comparable fact: id, asset and geometry."""
        found = []
        with self.workspace.unit_of_work() as uow:
            for occurrences in self.occurrences.values():
                for asset_id in sorted({o.asset_id for o in occurrences}):
                    for one in uow.annotations.list(asset_id):
                        found.append((str(one.id), str(asset_id), one.geometry.model_dump_json()))
        return sorted(found)

    def close(self) -> None:
        self.workspace.close()


def _refusal(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


def _detector(world: _World, pool: Any, run: _ArmRun) -> None:
    from visionset.inference import propose_tracks
    from visionset.kernel.domain import SequenceRange

    for name, clip in world.clips.items():
        proposed = propose_tracks(
            world.workspace,
            job_id=world.jobs[name],
            connection_id=world.connections["detector"].id,
            sequence=SequenceRange(
                source_id=world.sources[name], start=0, end=len(clip.frames) - 1
            ),
            pool=pool,
        )
        assert proposed is not None
        run.count("detections_discarded", proposed.detections_discarded)
        run.count("detections_out_of_bounds", proposed.detections_out_of_bounds)
        run.count("detections_unlinked", proposed.detections_unlinked)
        found = run.predictions.setdefault(name, [])
        for track in proposed.tracks:
            for frame in track.frames:
                found.append(
                    _Prediction(frame.position, track.label_class, frame.geometry, frame.confidence)
                )
        run.model = (proposed.origin.model_ref, getattr(proposed.origin, "runtime", None))


def _interpolation(world: _World, pool: Any, run: _ArmRun) -> None:
    from visionset.kernel.services.interpolation_service import InterpolationService

    service = InterpolationService(world.workspace)
    for name in world.clips:
        found = run.predictions.setdefault(name, [])
        for label_class in CLASSES:
            seeds = world.seeds[(name, label_class)]
            for start, end in zip(seeds, seeds[1:], strict=False):
                proposed = service.propose(world.jobs[name], start, end)
                run.count("occurrences_skipped", len(proposed.skipped))
                found += [
                    _Prediction(p.position, label_class, p.geometry, None)
                    for p in proposed.proposals
                ]


def _propagation(world: _World, pool: Any, run: _ArmRun) -> None:
    from visionset.inference import SequenceLabeling
    from visionset.kernel.domain import PropagationDirection, ProposeSequenceRequest, SequenceRange

    labeling = SequenceLabeling(world.workspace, pool=pool)
    for name, clip in world.clips.items():
        found = run.predictions.setdefault(name, [])
        for label_class in CLASSES:
            seeds = world.seeds[(name, label_class)]
            result = labeling.propose(
                ProposeSequenceRequest(
                    job_id=world.jobs[name],
                    connection_id=world.connections["propagation"].id,
                    seeds=tuple(seeds),
                    sequence=SequenceRange(
                        source_id=world.sources[name], start=0, end=len(clip.frames) - 1
                    ),
                    direction=PropagationDirection.BIDIRECTIONAL,
                )
            )
            proposals = result.proposals
            run.count("answers_discarded", proposals.discarded)
            run.count("occurrences_skipped", len(proposals.skipped))
            run.count("frames_unanswered", result.unanswered)
            run.count("lower_rank_answers", sum(1 for p in proposals.proposals if p.rank > 0))
            found += [
                _Prediction(p.position, label_class, p.geometry, p.confidence)
                for p in proposals.proposals
                if p.rank == 0
            ]
            run.model = (proposals.origin.model_ref, proposals.origin.runtime)


RUNNERS: dict[str, Callable[[_World, Any, _ArmRun], None]] = {
    "detector": _detector,
    "interpolation": _interpolation,
    "propagation": _propagation,
}


def _guarded(world: _World, pool: Any, run: _ArmRun) -> None:
    from visionset.kernel.errors import VisionSetError

    before = world.stored()
    try:
        RUNNERS[run.arm](world, pool, run)
    except VisionSetError as exc:
        run.refusal = _refusal(exc)
        run.predictions.clear()
    run.unchanged = world.stored() == before
    if not run.unchanged:
        raise BenchmarkError(f"the {run.arm} arm changed a stored label; nothing is reported")


# --- scoring -----------------------------------------------------------------------------


def _distance(position: int, seeds: Sequence[int]) -> int:
    return min(abs(position - one) for one in seeds)


def _scored_frames(world: _World, run: _ArmRun, geometry: Any) -> list[Any]:
    from visionset.kernel.domain import Annotation, GeometryType
    from visionset.kernel.domain.prediction_comparison import ComparedPrediction
    from visionset.kernel.domain.sequence_benchmark import ScoredFrame

    kind = {GeometryType.BBOX: "bbox", GeometryType.MASK: "mask", GeometryType.POLYGON: "polygon"}[
        geometry
    ]
    seeds = world.spec.seed_positions
    frames = []
    for name, clip in sorted(world.clips.items()):
        answered = run.predictions.get(name, [])
        for occurrence in world.occurrences[name]:
            position = occurrence.position
            if position in seeds:
                continue
            truths = tuple(
                Annotation(
                    id=uuid5(NAMESPACE, f"truth:{name}:{position}:{label_class}:{kind}"),
                    asset_id=occurrence.asset_id,
                    label_class=label_class,
                    schema_version=1,
                    geometry=clip.geometry(label_class, position, kind),
                    provenance="human",
                )
                for label_class in CLASSES
                if clip.visible(label_class, position)
            )
            here = sorted(
                (p for p in answered if p.position == position and p.geometry.type is geometry),
                key=lambda p: (p.label_class, -(p.confidence or 0.0), p.geometry.model_dump_json()),
            )
            predictions = tuple(
                ComparedPrediction(
                    id=uuid5(NAMESPACE, f"prediction:{run.arm}:{name}:{position}:{rank}"),
                    unit_id=occurrence.id,
                    label_class=p.label_class,
                    geometry=p.geometry,
                    confidence=p.confidence,
                )
                for rank, p in enumerate(here)
            )
            frames.append(
                ScoredFrame(
                    sequence=name,
                    position=position,
                    distance=_distance(position, seeds),
                    unit_id=occurrence.id,
                    asset_id=occurrence.asset_id,
                    truths=truths,
                    predictions=predictions,
                )
            )
    return frames


def _arm_report(world: _World, run: _ArmRun, record: Any) -> Any:
    from visionset.kernel.domain import GeometryType
    from visionset.kernel.domain.sequence_benchmark import (
        METRIC_OF,
        ArmReport,
        ArmStatus,
        score_geometry,
    )

    seeded = None if run.seeded_with is None else GeometryType(run.seeded_with)
    excluded = len(world.clips) * len(world.spec.seed_positions)
    if run.refusal is not None:
        return ArmReport(
            arm=run.arm,
            seeded_with=seeded,
            status=ArmStatus.UNSUPPORTED,
            reason=run.refusal,
            model=record,
            seed_frames_excluded=excluded,
            stored_labels_unchanged=run.unchanged,
        )
    answered = {p.geometry.type for found in run.predictions.values() for p in found}
    on_seeds = sum(
        1
        for found in run.predictions.values()
        for p in found
        if p.position in world.spec.seed_positions
    )
    unscorable = sum(
        1 for found in run.predictions.values() for p in found if p.geometry.type not in METRIC_OF
    )
    run.count("answers_on_seed_frames", on_seeds)
    run.count("unsupported_geometry", unscorable)
    scored = sorted(answered & set(METRIC_OF)) or ([seeded] if seeded else [GeometryType.BBOX])
    geometries = tuple(score_geometry(g, _scored_frames(world, run, g)) for g in scored)
    return ArmReport(
        arm=run.arm,
        seeded_with=seeded,
        status=ArmStatus.MEASURED,
        model=record,
        geometries=geometries,
        frames_scored=len(geometries[0].frames),
        seed_frames_excluded=excluded,
        skipped=dict(sorted(run.skipped.items())),
        stored_labels_unchanged=run.unchanged,
    )


def _model_record(world: _World, arm: str, run: _ArmRun) -> Any:
    from visionset.kernel.domain.sequence_benchmark import ModelRecord

    if arm == "interpolation":
        return None
    connection = world.connections[arm]
    runtime = None if run.model is None else run.model[1]
    return ModelRecord(
        model_id=connection.model_id,
        revision=connection.model_revision,
        family=connection.model_family,
        runtime=runtime,
        precision=connection.precision,
        admission=_admission(world.models.mode, arm, connection),
    )


def _admission(mode: str, arm: str, connection: Any) -> str:
    if mode == "stub":
        return "not gated: this build's stand-in needs no runtime and is never offered"
    if mode != "real":
        return "not gated: a caller-supplied test double"
    from visionset.inference.runtime import admit

    decision = admit(connection)
    verdict = f"device admitted ({decision.tier})"
    if arm == "propagation":
        from visionset.inference.sam_video import SEQUENCE_ADMITTED, runtime_of

        runtime = runtime_of(connection.device or "cpu", connection.precision)
        admitted = runtime in SEQUENCE_ADMITTED.get(
            (connection.model_id, connection.model_revision), ()
        )
        verdict += f"; sequence session {'admitted' if admitted else 'refused'} on {runtime}"
    return verdict


def run_benchmark(
    spec: FixtureSpec,
    arms: Sequence[str],
    *,
    models: Models | None = None,
    pool: Any = None,
    fetch: Callable[[Any, UUID], Any] | None = None,
    workdir: Path | None = None,
) -> Any:
    """Generate the fixture, run each requested arm, and score it into a ``BenchmarkReport``.

    ``pool`` stands in for the provider pool (tests hand a fake one); ``fetch`` makes each
    connection ready, ``fetch_weights`` when not given.
    """
    from visionset.kernel.domain.sequence_benchmark import (
        ArmReport,
        ArmStatus,
        BenchmarkReport,
        FixtureRecord,
        ProtocolRecord,
    )

    unknown = sorted(set(arms) - set(ARMS))
    if unknown or not arms:
        raise BenchmarkError(
            f"arms must be among {', '.join(ARMS)}, got {', '.join(unknown) or 'none'}"
        )
    clips = generate(spec)
    split = split_of(clips)
    split.assert_disjoint()
    held_out = [clip for clip in clips if clip.split == "evaluation"]
    chosen = models or stub_models()
    if fetch is None:
        from visionset.inference.weights import fetch_weights

        fetch = fetch_weights
    reports: list[Any] = []
    variants = [("bbox", ("detector", "interpolation", "propagation")), ("mask", ("propagation",))]
    with tempfile.TemporaryDirectory(dir=workdir) as scratch:
        for kind, wanted in variants:
            wanted = tuple(arm for arm in wanted if arm in arms)
            if not wanted:
                continue
            world = _World(Path(scratch) / kind, held_out, spec, chosen)
            try:
                world.ready(fetch)
                runs = []
                if "detector" in wanted:
                    runs.append(_ArmRun("detector", None))
                    _guarded(world, pool, runs[-1])
                world.seed(kind)
                for arm in ("interpolation", "propagation"):
                    if arm in wanted:
                        runs.append(_ArmRun(arm, kind))
                        _guarded(world, pool, runs[-1])
                for run in runs:
                    reports.append(_arm_report(world, run, _model_record(world, run.arm, run)))
            finally:
                world.close()
    if "example_conditioned" in arms:
        reports.append(
            ArmReport(
                arm="example_conditioned",
                status=ArmStatus.NOT_AVAILABLE,
                reason=EXAMPLE_CONDITIONED_SEAM,
            )
        )
    document = fixture_document(spec, clips)
    return BenchmarkReport(
        fixture=FixtureRecord(
            id=FIXTURE_ID,
            sha256=hashlib.sha256(_dump(document).encode()).hexdigest(),
            seed=spec.seed,
            frames=spec.frames,
            width=spec.width,
            height=spec.height,
        ),
        protocol=ProtocolRecord(),
        split=split,
        arms=tuple(reports),
    )


# --- real weights ------------------------------------------------------------------------


def real_models(sam_model: str, device: str, precision: str) -> Models:
    """D-FINE and SAM 2.1 at their pinned revisions, read from the Hub cache only.

    The process is put offline before the hub library loads, so making a connection ready
    downloads nothing and refuses a revision the cache cannot show complete.
    """
    os.environ["HF_HUB_OFFLINE"] = "1"
    from huggingface_hub import constants

    from visionset.inference.sam_video import SEQUENCE_ADMITTED

    if not constants.HF_HUB_OFFLINE:
        raise BenchmarkError("the hub library loaded before it could be put offline")
    revisions = {model_id: revision for (model_id, revision) in SEQUENCE_ADMITTED}
    if sam_model not in revisions:
        raise BenchmarkError(f"{sam_model} has no admitted sequence session on this build")
    return Models(
        detector=ModelChoice(*DETECTOR, device=device),
        propagation=ModelChoice(
            sam_model, revisions[sam_model], device=device, precision=precision
        ),
        mode="real",
    )


# --- output ------------------------------------------------------------------------------


def _cell(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f}"


def markdown(report: Any) -> str:
    fixture = report.fixture
    lines = [
        "# Sequence auto-labeling benchmark",
        "",
        f"Fixture `{fixture.id}` ({fixture.frames} frames of {fixture.width} x {fixture.height}, "
        f"seed {fixture.seed}), SHA-256 `{fixture.sha256}`. "
        f"{len(report.split.evaluation)} evaluation and {len(report.split.train)} train sequences, "
        "disjoint by name, source and frame. Seeds: each sequence's first and middle frames, "
        "never scored.",
        "",
        "| arm | seeded with | status | geometry | precision | recall | F1 | mean IoU | mAP "
        "| AP50 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm in report.arms:
        seeded = "—" if arm.seeded_with is None else arm.seeded_with.value
        if not arm.geometries:
            lines.append(f"| {arm.arm} | {seeded} | {arm.status.value} | — | | | | | | |")
            continue
        for scored in arm.geometries:
            t = scored.totals
            lines.append(
                f"| {arm.arm} | {seeded} | {arm.status.value} | {scored.geometry.value} | "
                f"{_cell(t.precision)} | {_cell(t.recall)} | {_cell(t.f1)} | {_cell(t.mean_iou)} | "
                f"{_cell(t.ap)} | {_cell(t.ap50)} |"
            )
    reasons = [(arm.arm, arm.reason) for arm in report.arms if arm.reason]
    if reasons:
        lines += ["", *(f"- **{arm}**: {reason}" for arm, reason in reasons)]
    lines += ["", "Recall by distance from the nearest seed:", ""]
    for arm in report.arms:
        for scored in arm.geometries:
            cells = ", ".join(f"{d.distance}: {_cell(d.scores.recall)}" for d in scored.distances)
            seeded = "unseeded" if arm.seeded_with is None else arm.seeded_with.value
            lines.append(f"- {arm.arm} [{seeded}] {scored.geometry.value}: {cells}")
    if report.baseline is not None:
        lines += ["", *comparison_lines(report.baseline)]
    return "\n".join(lines) + "\n"


def comparison_lines(comparison: Any) -> list[str]:
    lines = [f"Against the baseline (tolerance {comparison.tolerance}):", ""]
    if comparison.model_differences:
        lines += [
            "The models differ, so these deltas compare two models and are not a like-for-like "
            "regression check:",
            "",
            *(f"- {one}" for one in comparison.model_differences),
            "",
        ]
    lines += [f"- regression: {one}" for one in comparison.regressions] or ["- no regression"]
    return lines


def load_report(path: Path) -> Any:
    from pydantic import ValidationError

    from visionset.kernel.domain.sequence_benchmark import BenchmarkReport

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BenchmarkError(f"{path.name}: no such file") from exc
    except json.JSONDecodeError as exc:
        raise BenchmarkError(f"{path.name}: not JSON ({exc.msg})") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise BenchmarkError(f"{path.name}: cannot be read ({exc})") from exc
    try:
        return BenchmarkReport.model_validate(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "report"
        raise BenchmarkError(f"{path.name}: {where}: {first['msg']}") from exc


def report_json(report: Any) -> str:
    return _dump(report.model_dump(mode="json", by_alias=True))


def _comparison(baseline: Any, current: Any, tolerance: float) -> Any:
    from visionset.kernel.domain.sequence_benchmark import BenchmarkMismatch, compare_reports

    try:
        return compare_reports(baseline, current, tolerance)
    except (BenchmarkMismatch, ValueError) as exc:
        raise BenchmarkError(str(exc)) from exc


def _iter_arms(text: str) -> Iterator[str]:
    for one in text.split(","):
        if one.strip():
            yield one.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    defaults = FixtureSpec()

    def fixture_flags(command: argparse.ArgumentParser) -> None:
        command.add_argument("--seed", type=int, default=defaults.seed)
        command.add_argument("--train", type=int, default=defaults.train)
        command.add_argument("--evaluation", type=int, default=defaults.evaluation)
        command.add_argument("--frames", type=int, default=defaults.frames)
        command.add_argument("--width", type=int, default=defaults.width)
        command.add_argument("--height", type=int, default=defaults.height)

    fixtures_cmd = commands.add_parser("fixtures", help="write the fixture's frames and labels")
    fixtures_cmd.add_argument("--out", type=Path, required=True, help="a directory")
    fixture_flags(fixtures_cmd)

    run_cmd = commands.add_parser("run", help="run arms and write a report")
    run_cmd.add_argument("--out", type=Path, required=True, help="report path stem")
    run_cmd.add_argument("--arms", default=",".join(ARMS), help="comma-separated")
    run_cmd.add_argument("--baseline", type=Path, help="an earlier report to compare with")
    run_cmd.add_argument("--tolerance", type=float, default=0.0)
    run_cmd.add_argument("--real", action="store_true", help="D-FINE and SAM 2.1 from the cache")
    run_cmd.add_argument("--sam-model", choices=SAM_MODELS, default=SAM_MODELS[0])
    run_cmd.add_argument("--device", default="cuda:0")
    run_cmd.add_argument("--precision", default="fp32")
    fixture_flags(run_cmd)

    compare_cmd = commands.add_parser("compare", help="compare a report with a baseline")
    compare_cmd.add_argument("baseline", type=Path)
    compare_cmd.add_argument("current", type=Path)
    compare_cmd.add_argument("--tolerance", type=float, default=0.0)
    compare_cmd.add_argument(
        "--out", type=Path, help="also write the comparison as JSON and Markdown"
    )

    from visionset.kernel.domain.sequence_benchmark import BenchmarkLeakage
    from visionset.kernel.errors import VisionSetError

    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            result = _comparison(
                load_report(args.baseline), load_report(args.current), args.tolerance
            )
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                Path(f"{args.out}.json").write_text(_dump(result.model_dump(mode="json")))
                Path(f"{args.out}.md").write_text("\n".join(comparison_lines(result)) + "\n")
            for one in result.model_differences:
                print(f"note: {one}", file=sys.stderr)
            print(_dump(result.model_dump(mode="json")), end="")
            for one in result.regressions:
                print(f"regression: {one}", file=sys.stderr)
            return 1 if result.regressions else 0
        spec = FixtureSpec(
            seed=args.seed,
            train=args.train,
            evaluation=args.evaluation,
            frames=args.frames,
            width=args.width,
            height=args.height,
        )
        if args.command == "fixtures":
            clips = generate(spec)
            split_of(clips).assert_disjoint()
            args.out.mkdir(parents=True, exist_ok=True)
            for clip in clips:
                folder = args.out / clip.name
                folder.mkdir(exist_ok=True)
                for position, content in enumerate(clip.frames):
                    (folder / f"{position:04d}.jpg").write_bytes(content)
            (args.out / "fixture.json").write_text(
                _dump(fixture_document(spec, clips)), encoding="utf-8"
            )
            print(f"fixture {FIXTURE_ID}: {args.out}")
            return 0
        if not 0.0 <= args.tolerance <= 1.0:
            raise BenchmarkError("the tolerance must lie within [0, 1]")
        out_json, out_md = Path(f"{args.out}.json"), Path(f"{args.out}.md")
        if args.baseline is not None and args.baseline.resolve() in {
            out_json.resolve(),
            out_md.resolve(),
        }:
            raise BenchmarkError(f"{out_json.name} would overwrite the baseline")
        baseline = load_report(args.baseline) if args.baseline else None
        models = real_models(args.sam_model, args.device, args.precision) if args.real else None
        report = run_benchmark(spec, list(_iter_arms(args.arms)), models=models)
        if baseline is not None:
            report = report.model_copy(
                update={"baseline": _comparison(baseline, report, args.tolerance)}
            )
    except (BenchmarkError, BenchmarkLeakage, VisionSetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(report_json(report), encoding="utf-8")
    out_md.write_text(markdown(report), encoding="utf-8")
    print(markdown(report))
    print(f"report: {out_json} and {out_md}")
    return 1 if report.baseline is not None and report.baseline.regressions else 0


if __name__ == "__main__":
    sys.exit(main())
