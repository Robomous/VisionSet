"""Measure near-duplicate precision and recall on labeled pairs of synthetic images.

On demand only: never wired into CI, and nothing here is a calibration for real data. Each
of ``--scenes`` seeded scenes (a gradient and a few flat shapes, drawn with Pillow) yields:

- ``base``, and three images labeled as its near duplicates: ``frame`` (the next frame of a
  slow pan, each shape moved a pixel or three and the light 3 % brighter), ``crop`` (the
  central 85 % scaled back up) and ``reencode`` (the base as a JPEG at quality 70, so other
  bytes and the same picture);
- ``sibling``, a hard negative: the same background, palette and shape kinds laid out anew,
  visually similar and not the same scene;
- ``exact``, the base's own bytes again, stored as the base asset as ingest stores identical
  bytes once: a digest duplicate never reaches the vector comparison.

Every image goes into one throwaway workspace, is promoted to the dataset trunk and embedded,
and ``QualityService.assess_near_duplicates`` runs once per threshold. A predicted pair is any
pair the report names, inside a group or as a bridge; a threshold whose report is cut at the
200 groups or bridges it lists is recorded as cut, not scored. Positives are the six pairs
within one scene's base, frame, crop and reencode; hard negatives are those four against the
scene's sibling; every other pair is an easy negative::

    python scripts/eval_near_duplicates.py [--embedder siglip|pixels] [--scenes 16] \
        [--thresholds 0.8,0.9,0.95] [--candidates 10] [--device cpu] [--out eval.json]

``siglip`` embeds with the curated SigLIP 2 checkpoint, which must already be in the Hub cache
(``HF_HUB_OFFLINE`` is set; nothing downloads). ``pixels`` is a baseline that needs no model:
a 16 by 16 greyscale thumbnail, centred on its mean, so its cosine is a pixel correlation.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from itertools import combinations
from pathlib import Path
from typing import Any
from uuid import UUID

from PIL import Image, ImageDraw, ImageEnhance

REPO_ROOT = Path(__file__).resolve().parents[1]
SIDE = 224
SEED = 1774
POSITIVE_KINDS = ("base", "frame", "crop", "reencode")
KINDS = (*POSITIVE_KINDS, "sibling")
DEFAULT_THRESHOLDS = (0.8, 0.85, 0.9, 0.92, 0.95, 0.97, 0.99)
PIXELS_SIDE = 16


@dataclass(frozen=True)
class Shape:
    kind: str
    x: float
    y: float
    size: float
    color: tuple[int, int, int]
    drift: tuple[float, float]


@dataclass(frozen=True)
class Scene:
    top: tuple[int, int, int]
    bottom: tuple[int, int, int]
    shapes: tuple[Shape, ...]


def _color(rng: random.Random) -> tuple[int, int, int]:
    return (rng.randrange(256), rng.randrange(256), rng.randrange(256))


def scene(seed: int) -> Scene:
    rng = random.Random(seed)
    top, bottom = _color(rng), _color(rng)
    palette = [_color(rng) for _ in range(3)]
    count = rng.randint(5, 8)
    kinds = [rng.choice(("ellipse", "rectangle", "triangle")) for _ in range(count)]
    return Scene(top, bottom, _layout(rng, kinds, palette))


def sibling(of: Scene, seed: int) -> Scene:
    """The same background, palette and shape kinds, laid out anew."""
    rng = random.Random(seed)
    palette = sorted({shape.color for shape in of.shapes})
    return Scene(of.top, of.bottom, _layout(rng, [shape.kind for shape in of.shapes], palette))


def _layout(
    rng: random.Random, kinds: Sequence[str], palette: Sequence[tuple[int, int, int]]
) -> tuple[Shape, ...]:
    return tuple(
        Shape(
            kind=kind,
            x=rng.uniform(20, SIDE - 20),
            y=rng.uniform(20, SIDE - 20),
            size=rng.uniform(18, 60),
            color=rng.choice(list(palette)),
            drift=(rng.uniform(-3, 3), rng.uniform(-3, 3)),
        )
        for kind in kinds
    )


def render(of: Scene, *, frame: int = 0) -> Image.Image:
    """The scene at ``frame`` of a pan: one frame moves the view 3 pixels right."""
    image = Image.new("RGB", (SIDE, SIDE))
    draw = ImageDraw.Draw(image)
    for row in range(SIDE):
        share = row / (SIDE - 1)
        draw.line(
            [(0, row), (SIDE, row)],
            fill=tuple(round(a + (b - a) * share) for a, b in zip(of.top, of.bottom, strict=True)),
        )
    for shape in of.shapes:
        x = shape.x + frame * (shape.drift[0] - 3)
        y = shape.y + frame * shape.drift[1]
        box = (x - shape.size / 2, y - shape.size / 2, x + shape.size / 2, y + shape.size / 2)
        if shape.kind == "ellipse":
            draw.ellipse(box, fill=shape.color)
        elif shape.kind == "rectangle":
            draw.rectangle(box, fill=shape.color)
        else:
            draw.polygon([(x, box[1]), (box[2], box[3]), (box[0], box[3])], fill=shape.color)
    return image


def _png(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def images(index: int, seed: int = SEED) -> dict[str, bytes]:
    """The labeled images of scene ``index``: every kind, and ``exact``."""
    made = scene(seed * 1000 + index)
    base = render(made)
    jpeg = BytesIO()
    base.save(jpeg, format="JPEG", quality=70)
    margin = round(SIDE * 0.075)
    crop = base.crop((margin, margin, SIDE - margin, SIDE - margin)).resize(
        (SIDE, SIDE), Image.Resampling.BICUBIC
    )
    frame = ImageEnhance.Brightness(render(made, frame=1)).enhance(1.03)
    found = {
        "base": _png(base),
        "frame": _png(frame),
        "crop": _png(crop),
        "reencode": jpeg.getvalue(),
        "sibling": _png(render(sibling(made, seed * 1000 + index + 500))),
    }
    found["exact"] = found["base"]
    return found


def label(left: tuple[int, str], right: tuple[int, str]) -> str:
    """``positive``, ``hard`` or ``easy`` for two ``(scene, kind)`` images."""
    if left[0] != right[0]:
        return "easy"
    if "sibling" in (left[1], right[1]):
        return "hard"
    return "positive"


class PixelEmbedder:
    """A model-free baseline: a centred 16 by 16 greyscale thumbnail."""

    def __init__(self, read: Any) -> None:
        from visionset.kernel.domain import EmbeddingModel

        self._read = read
        self.model = EmbeddingModel(
            model_id="baseline/pixels-16", revision="0" * 40, preprocessing_hash="grey-16-centred"
        )

    def embed(self, request: Any) -> Iterator[Any]:
        from visionset.kernel.domain import EmbeddingResult, EmbeddingVector

        for target in request.assets:
            with Image.open(BytesIO(self._read(target.content_hash))) as opened:
                grey = opened.convert("L").resize((PIXELS_SIDE, PIXELS_SIDE), Image.Resampling.BOX)
                values = [float(value) for value in grey.tobytes()]
            mean = sum(values) / len(values)
            centred = [value - mean for value in values]
            if not any(centred):
                centred[0] = 1.0
            yield EmbeddingResult(target.asset_key, EmbeddingVector.of(centred))


def build(root: Path, scenes: int, embedder: str, device: str, seed: int = SEED) -> dict[str, Any]:
    """A workspace of every scene's images, promoted and embedded; what each asset is."""
    from visionset.kernel.domain import (
        Asset,
        AssetProgress,
        EmbeddingSubject,
        GeometryType,
        LabelClass,
    )
    from visionset.kernel.services import (
        BatchService,
        DatasetService,
        EmbeddingService,
        JobService,
        ProjectService,
        SchemaService,
        WorkspaceService,
    )

    workspace = WorkspaceService.init(root)
    project = ProjectService(workspace).create("near-duplicates")
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name="scene", geometries=(GeometryType.CLASSIFICATION_TAG,))]
    )
    truth: dict[UUID, tuple[int, str]] = {}
    exact = 0
    with workspace.unit_of_work() as uow:
        stored: dict[str, UUID] = {}
        for index in range(scenes):
            for kind, body in images(index, seed).items():
                content = workspace.blob_store.put(BytesIO(body))
                if content in stored:
                    exact += kind == "exact"
                    continue
                with Image.open(BytesIO(body)) as opened:
                    width, height = opened.size
                asset = uow.assets.add(
                    Asset(
                        project_id=project.id,
                        content_hash=content,
                        uri=f"synthetic/{index}-{kind}",
                        width=width,
                        height=height,
                    )
                )
                stored[content] = asset.id
                truth[asset.id] = (index, kind)
    ids = sorted(truth, key=str)
    batches, jobs = BatchService(workspace), JobService(workspace)
    batch = batches.create(project.id, "synthetic", ids)
    batches.approve(batch.id)
    batches.start(batch.id)
    (job,) = batches.jobs(batch.id)
    jobs.start(job.id)
    for asset_id in ids:
        jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    batches.finish(batch.id)
    DatasetService(workspace).promote(batch.id)
    provider = _provider(workspace, embedder, device)
    started = time.perf_counter()
    EmbeddingService(workspace).embed(
        project.id, [EmbeddingSubject.of_asset(one) for one in ids], provider.model, provider
    )
    return {
        "workspace": workspace,
        "project_id": project.id,
        "model": provider.model,
        "truth": truth,
        "exact_deduplicated": exact,
        "embed_s": round(time.perf_counter() - started, 3),
    }


def _provider(workspace: Any, embedder: str, device: str) -> Any:
    from visionset.inference.siglip_embedder import blob_reader

    if embedder == "pixels":
        return PixelEmbedder(blob_reader(workspace))
    os.environ["HF_HUB_OFFLINE"] = "1"
    from visionset.inference.siglip_embedder import workspace_embedder

    return workspace_embedder(workspace, device=device)


def score(truth: dict[UUID, tuple[int, str]], predicted: set[frozenset[UUID]]) -> dict[str, Any]:
    """Pair precision and recall, recall per near-duplicate kind, and the negatives taken."""
    counts = {"positive": 0, "hard": 0, "easy": 0}
    hits = {"positive": 0, "hard": 0, "easy": 0}
    by_kind: dict[str, list[int]] = {}
    for left, right in combinations(sorted(truth, key=str), 2):
        kind = label(truth[left], truth[right])
        counts[kind] += 1
        found = frozenset((left, right)) in predicted
        hits[kind] += found
        if kind == "positive":
            pair = "~".join(sorted((truth[left][1], truth[right][1]), key=KINDS.index))
            tally = by_kind.setdefault(pair, [0, 0])
            tally[0] += found
            tally[1] += 1
    taken = sum(hits.values())
    return {
        "positives": counts["positive"],
        "hard_negatives": counts["hard"],
        "easy_negatives": counts["easy"],
        "true_positives": hits["positive"],
        "false_positives_hard": hits["hard"],
        "false_positives_easy": hits["easy"],
        "precision": round(hits["positive"] / taken, 4) if taken else None,
        "recall": round(hits["positive"] / counts["positive"], 4) if counts["positive"] else None,
        "recall_by_pair": {
            pair: round(found / total, 4) for pair, (found, total) in sorted(by_kind.items())
        },
    }


def measure(built: dict[str, Any], threshold: float, candidates: int) -> dict[str, Any]:
    from visionset.kernel.domain import NEAR_DUPLICATE_MAX_LIMIT, NearDuplicateQuery
    from visionset.kernel.services import QualityService

    query = NearDuplicateQuery(
        threshold=threshold, candidates=candidates, limit=NEAR_DUPLICATE_MAX_LIMIT
    )
    started = time.perf_counter()
    report = QualityService(built["workspace"]).assess_near_duplicates(
        built["project_id"], query, built["model"]
    )
    elapsed = time.perf_counter() - started
    pairs = [*report.bridges, *(pair for group in report.groups for pair in group.pairs)]
    predicted = {frozenset((pair.left.asset_id, pair.right.asset_id)) for pair in pairs}
    truth = built["truth"]
    pure = sum(
        len({truth[one.asset_id][0] for one in group.members}) == 1
        and all(truth[one.asset_id][1] != "sibling" for one in group.members)
        for group in report.groups
    )
    measured = {} if report.truncated else score(truth, predicted)
    return {
        "threshold": threshold,
        "candidates": candidates,
        "truncated": report.truncated,
        "report_s": round(elapsed, 3),
        "vectors": report.vectors,
        "saturated": report.saturated,
        "groups": report.groups_total,
        "pure_groups": pure,
        "chained_groups": sum(group.chained for group in report.groups),
        "bridges": report.bridges_total,
        **measured,
    }


def run(
    scenes: int,
    thresholds: Sequence[float],
    candidates: int,
    embedder: str,
    device: str,
    work: Path,
    seed: int = SEED,
) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        built = build(Path(scratch) / "ws", scenes, embedder, device, seed)
        try:
            rows = [measure(built, threshold, candidates) for threshold in thresholds]
        finally:
            built["workspace"].close()
    return {
        "embedder": embedder,
        "model": built["model"].model_dump(mode="json"),
        "scenes": scenes,
        "seed": seed,
        "images": len(built["truth"]),
        "exact_deduplicated": built["exact_deduplicated"],
        "embed_s": built["embed_s"],
        "rows": rows,
    }


def environment() -> dict[str, Any]:
    done = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True
    )
    return {
        "python": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "logical_cpus": os.cpu_count(),
        "commit": done.stdout.strip() or None,
        "date": datetime.now(UTC).date().isoformat(),
    }


def markdown(outcome: dict[str, Any]) -> str:
    lines = [
        f"{outcome['embedder']}: {outcome['images']} images from {outcome['scenes']} scenes, "
        f"{outcome['exact_deduplicated']} exact copies stored as their base",
        "",
        "| Threshold | Precision | Recall | Hard FP | Easy FP | Groups | Pure | Chained "
        "| base~frame | base~crop | base~reencode |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in outcome["rows"]:
        if row["truncated"]:
            lines.append(
                f"| {row['threshold']} | cut: {row['groups']} groups and {row['bridges']} "
                "bridges exceed the 200 a report lists | | | | | | | | | |"
            )
            continue
        by = row["recall_by_pair"]
        lines.append(
            f"| {row['threshold']} | {row['precision']} | {row['recall']} "
            f"| {row['false_positives_hard']}/{row['hard_negatives']} "
            f"| {row['false_positives_easy']}/{row['easy_negatives']} | {row['groups']} "
            f"| {row['pure_groups']} | {row['chained_groups']} | {by.get('base~frame')} "
            f"| {by.get('base~crop')} | {by.get('base~reencode')} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--embedder", choices=("siglip", "pixels"), default="siglip")
    parser.add_argument("--scenes", type=int, default=16)
    parser.add_argument("--thresholds", default=",".join(str(one) for one in DEFAULT_THRESHOLDS))
    parser.add_argument("--candidates", type=int, default=10)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--work", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    work = args.work or Path(tempfile.gettempdir())
    outcome = run(
        args.scenes,
        [float(one) for one in args.thresholds.split(",")],
        args.candidates,
        args.embedder,
        args.device,
        work,
        args.seed,
    )
    report = {"environment": environment(), "command": " ".join(sys.argv), **outcome}
    if args.out is not None:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(markdown(outcome))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
