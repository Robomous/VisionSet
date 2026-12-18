"""Measure text-to-image retrieval on held-out synthetic scenes with relevance judgments.

On demand only: never wired into CI, and nothing here is fitted or tuned; the set is drawn
from ``--seed`` and judged by construction. Every image is one scene of a light grey ground
and one, two or three flat shapes of one kind and one colour, all in its left or right half:

- four factors: ``shape`` (circle, square, triangle), ``colour`` (red, green, blue, yellow),
  ``count`` (one, two, three) and ``side`` (left, right), 72 combinations;
- ``--per-caption`` images per combination, each laid out anew (ground shade, sizes and
  places), so a query never names one picture;
- one query per combination, its generated caption, such as ``two red circles on the left``;
  read as written, with no prompt template;
- **relevant**: the images of the query's own combination; **hard negatives**: those that
  differ from it in exactly one factor, a swapped colour, shape, count or side.

Recall@K is the share of queries with at least one relevant image in the first K;
nDCG@10 uses binary relevance over every relevant image. "Hard top-1" is the share of queries
whose first image is a hard negative, and each factor column the share whose first image agrees
with the query on that factor::

    python scripts/eval_text_search.py [--method siglip|pixels|chance] [--per-caption 2] \
        [--seed 1772] [--device cpu] [--out eval.json]

``siglip`` goes through the SDK: the images are ingested, promoted and embedded by the
curated SigLIP 2 checkpoint, and each query is a ``VectorIndexService.search`` with the
checkpoint's own text tower (``HF_HUB_OFFLINE`` is set; nothing downloads). ``pixels`` is a
floor that needs no model: the share of an image's pixels within 60 of the query's colour word,
blind to shape, count and side except through how much colour there is. ``chance`` is the exact
expectation of a uniformly random ranking.

``--photos DIR`` (default ``$VISIONSET_TEXT_SEARCH_PHOTOS``) measures the SigLIP 2 pair on
photographs instead: ``DIR/captions.json`` maps an image file name to its English captions, and
a caption's relevant images are every file listing it. Nothing of them is committed.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from itertools import product
from pathlib import Path
from typing import Any
from uuid import UUID

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[1]
SIDE = 224
SEED = 1772
KS = (1, 5, 10)
SHAPES = ("circle", "square", "triangle")
COLOURS: dict[str, tuple[int, int, int]] = {
    "red": (220, 30, 30),
    "green": (30, 160, 50),
    "blue": (30, 60, 220),
    "yellow": (240, 210, 20),
}
COUNTS = (1, 2, 3)
SIDES = ("left", "right")
FACTORS = ("colour", "shape", "count", "side")
COUNT_WORDS = {1: "a", 2: "two", 3: "three"}
PHOTOS_ENV = "VISIONSET_TEXT_SEARCH_PHOTOS"
PHOTO_SUFFIXES = (".png", ".jpg", ".jpeg")
COLOUR_RADIUS = 60


@dataclass(frozen=True)
class Truth:
    """What one image shows."""

    shape: str
    colour: str
    count: int
    side: str

    def factors(self) -> dict[str, object]:
        return {"colour": self.colour, "shape": self.shape, "count": self.count, "side": self.side}

    def caption(self) -> str:
        noun = self.shape if self.count == 1 else f"{self.shape}s"
        return f"{COUNT_WORDS[self.count]} {self.colour} {noun} on the {self.side}"


def combinations() -> list[Truth]:
    return [
        Truth(shape, colour, count, side)
        for shape, colour, count, side in product(SHAPES, COLOURS, COUNTS, SIDES)
    ]


def render(truth: Truth, rng: random.Random) -> Image.Image:
    shade = rng.randint(205, 245)
    image = Image.new("RGB", (SIDE, SIDE), (shade, shade, shade))
    draw = ImageDraw.Draw(image)
    low, high = (8, SIDE // 2 - 8) if truth.side == "left" else (SIDE // 2 + 8, SIDE - 8)
    placed: list[tuple[float, float, float]] = []
    while len(placed) < truth.count:
        size = rng.uniform(28, 44)
        x = rng.uniform(low + size / 2, high - size / 2)
        y = rng.uniform(8 + size / 2, SIDE - 8 - size / 2)
        if all(math.hypot(x - a, y - b) > (size + s) / 2 + 4 for a, b, s in placed):
            placed.append((x, y, size))
    fill = COLOURS[truth.colour]
    for x, y, size in placed:
        box = (x - size / 2, y - size / 2, x + size / 2, y + size / 2)
        if truth.shape == "circle":
            draw.ellipse(box, fill=fill)
        elif truth.shape == "square":
            draw.rectangle(box, fill=fill)
        else:
            draw.polygon([(x, box[1]), (box[2], box[3]), (box[0], box[3])], fill=fill)
    return image


def png(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def dataset(per_caption: int, seed: int = SEED) -> tuple[list[bytes], list[Truth], list[str]]:
    """The images, what each shows, and the queries, all from ``seed``."""
    rng = random.Random(seed)
    bodies: list[bytes] = []
    truths: list[Truth] = []
    for truth in combinations():
        for _ in range(per_caption):
            bodies.append(png(render(truth, rng)))
            truths.append(truth)
    return bodies, truths, [truth.caption() for truth in combinations()]


def judged(truths: Sequence[Truth], query: Truth) -> tuple[set[int], set[int]]:
    """The relevant images of ``query`` and its hard negatives, by position."""
    relevant = {at for at, one in enumerate(truths) if one == query}
    asked = query.factors()
    hard = {
        at
        for at, one in enumerate(truths)
        if sum(value != asked[name] for name, value in one.factors().items()) == 1
    }
    return relevant, hard


def ndcg_at(ranking: Sequence[int], relevant: set[int], k: int = 10) -> float:
    gained = sum(1 / math.log2(rank + 2) for rank, at in enumerate(ranking[:k]) if at in relevant)
    ideal = sum(1 / math.log2(rank + 2) for rank in range(min(len(relevant), k)))
    return gained / ideal if ideal else 0.0


def score(
    rankings: Sequence[Sequence[int]],
    queries: Sequence[Truth],
    truths: Sequence[Truth],
) -> dict[str, Any]:
    """Recall@K, nDCG@10, hard top-1 and per-factor top-1 agreement, averaged over queries."""
    recall = dict.fromkeys(KS, 0.0)
    ndcg = hard_top = 0.0
    agree = dict.fromkeys(FACTORS, 0.0)
    for ranking, query in zip(rankings, queries, strict=True):
        relevant, hard = judged(truths, query)
        for k in KS:
            recall[k] += any(at in relevant for at in ranking[:k])
        ndcg += ndcg_at(ranking, relevant)
        top = ranking[0]
        hard_top += top in hard
        for name in FACTORS:
            agree[name] += truths[top].factors()[name] == query.factors()[name]
    n = len(queries)
    return {
        **{f"recall@{k}": round(recall[k] / n, 4) for k in KS},
        "ndcg@10": round(ndcg / n, 4),
        "hard_top1": round(hard_top / n, 4),
        **{name: round(agree[name] / n, 4) for name in FACTORS},
    }


def chance(queries: Sequence[Truth], truths: Sequence[Truth]) -> dict[str, Any]:
    """The exact expectation of every column under a uniformly random ranking."""
    total = len(truths)
    recall = dict.fromkeys(KS, 0.0)
    ndcg = hard_top = 0.0
    agree = dict.fromkeys(FACTORS, 0.0)
    for query in queries:
        relevant, hard = judged(truths, query)
        r = len(relevant)
        for k in KS:
            recall[k] += 1 - math.comb(total - r, k) / math.comb(total, k)
        ideal = sum(1 / math.log2(rank + 2) for rank in range(min(r, 10)))
        ndcg += (r / total) * sum(1 / math.log2(rank + 2) for rank in range(10)) / ideal
        hard_top += len(hard) / total
        for name in FACTORS:
            asked = query.factors()[name]
            agree[name] += sum(one.factors()[name] == asked for one in truths) / total
    n = len(queries)
    return {
        **{f"recall@{k}": round(recall[k] / n, 4) for k in KS},
        "ndcg@10": round(ndcg / n, 4),
        "hard_top1": round(hard_top / n, 4),
        **{name: round(agree[name] / n, 4) for name in FACTORS},
    }


def colour_share(body: bytes, colour: tuple[int, int, int]) -> float:
    with Image.open(BytesIO(body)) as opened:
        raw = opened.convert("RGB").tobytes()
    pixels = [raw[at : at + 3] for at in range(0, len(raw), 3)]
    near = sum(math.dist(pixel, colour) <= COLOUR_RADIUS for pixel in pixels)
    return near / len(pixels)


def pixel_rankings(bodies: Sequence[bytes], queries: Sequence[Truth]) -> list[list[int]]:
    """Each query's images by the share of its colour word's pixels, ties by position."""
    shares = {
        name: [colour_share(body, value) for body in bodies] for name, value in COLOURS.items()
    }
    return [
        sorted(range(len(bodies)), key=lambda at, s=shares[query.colour]: (-s[at], at))
        for query in queries
    ]


def build(
    root: Path,
    bodies: Sequence[bytes],
    device: str,
    embedder: Callable[[Any], Any] | None = None,
) -> dict[str, Any]:
    """A workspace of ``bodies``, promoted to the dataset trunk and embedded whole."""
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
    project = ProjectService(workspace).create("text-search")
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name="scene", geometries=(GeometryType.CLASSIFICATION_TAG,))]
    )
    positions: dict[UUID, int] = {}
    with workspace.unit_of_work() as uow:
        for at, body in enumerate(bodies):
            with Image.open(BytesIO(body)) as opened:
                width, height = opened.size
            asset = uow.assets.add(
                Asset(
                    project_id=project.id,
                    content_hash=workspace.blob_store.put(BytesIO(body)),
                    uri=f"synthetic/{at}",
                    width=width,
                    height=height,
                )
            )
            positions[asset.id] = at
    ids = sorted(positions, key=str)
    batches, jobs = BatchService(workspace), JobService(workspace)
    batch = batches.create(project.id, "eval", ids)
    batches.approve(batch.id)
    batches.start(batch.id)
    (job,) = batches.jobs(batch.id)
    jobs.start(job.id)
    for asset_id in ids:
        jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)
    batches.finish(batch.id)
    DatasetService(workspace).promote(batch.id)
    if embedder is None:
        from visionset.inference.siglip_embedder import workspace_embedder

        provider = workspace_embedder(workspace, device=device)
    else:
        provider = embedder(workspace)
    started = time.perf_counter()
    EmbeddingService(workspace).embed(
        project.id, [EmbeddingSubject.of_asset(one) for one in ids], provider.model, provider
    )
    return {
        "workspace": workspace,
        "project_id": project.id,
        "model": provider.model,
        "positions": positions,
        "embed_s": round(time.perf_counter() - started, 3),
    }


def sdk_rankings(built: dict[str, Any], texts: Sequence[str], encoder: Any) -> list[list[int]]:
    """Each text's first ten images, by ``VectorIndexService.search`` with ``encoder``."""
    from visionset.kernel.domain import SimilarityQuery
    from visionset.kernel.services import VectorIndexService

    service = VectorIndexService(built["workspace"])
    rankings = []
    for text in texts:
        query = SimilarityQuery.checked(text=text, limit=max(KS))
        found = service.search(built["project_id"], query, built["model"], encoder=encoder)
        rankings.append([built["positions"][hit.asset_id] for hit in found.hits])
    return rankings


def siglip_encoder(device: str) -> Any:
    os.environ["HF_HUB_OFFLINE"] = "1"
    from visionset.inference.siglip_embedder import shared_classifier
    from visionset.inference.siglip_text_encoder import SiglipTextEncoder

    return SiglipTextEncoder(device=device, classifier=shared_classifier(device))


def run(
    method: str,
    per_caption: int,
    device: str,
    work: Path,
    seed: int = SEED,
    *,
    embedder: Callable[[Any], Any] | None = None,
    encoder: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """One method's scores on the set drawn from ``seed``.

    ``embedder`` and ``encoder`` stand in for the curated pair, the first given the workspace.
    """
    bodies, truths, texts = dataset(per_caption, seed)
    queries = combinations()
    outcome: dict[str, Any] = {
        "method": method,
        "seed": seed,
        "per_caption": per_caption,
        "images": len(bodies),
        "queries": len(queries),
        "prompt_template": None,
        "language": "en",
    }
    if method == "chance":
        return {**outcome, **chance(queries, truths)}
    if method == "pixels":
        return {**outcome, **score(pixel_rankings(bodies, queries), queries, truths)}
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        if embedder is None:
            os.environ["HF_HUB_OFFLINE"] = "1"
        built = build(Path(scratch) / "ws", bodies, device, embedder)
        try:
            text_encoder = (encoder or (lambda: siglip_encoder(device)))()
            started = time.perf_counter()
            rankings = sdk_rankings(built, texts, text_encoder)
            searched = round(time.perf_counter() - started, 3)
        finally:
            built["workspace"].close()
    return {
        **outcome,
        "model": built["model"].model_dump(mode="json"),
        "text_model": text_encoder.pair.text.model_dump(mode="json"),
        "embed_s": built["embed_s"],
        "search_s": searched,
        **score(rankings, queries, truths),
    }


def photos(directory: Path, device: str, work: Path) -> dict[str, Any]:
    """Recall@K and nDCG@10 of the SigLIP 2 pair on captioned photographs the caller supplies."""
    captions: dict[str, list[str]] = json.loads((directory / "captions.json").read_text())
    names = sorted(
        name
        for name in captions
        if (directory / name).is_file() and Path(name).suffix.lower() in PHOTO_SUFFIXES
    )
    bodies = [(directory / name).read_bytes() for name in names]
    texts = sorted({text for name in names for text in captions[name]})
    relevant = {
        text: {at for at, name in enumerate(names) if text in captions[name]} for text in texts
    }
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        built = build(Path(scratch) / "ws", bodies, device)
        try:
            rankings = sdk_rankings(built, texts, siglip_encoder(device))
        finally:
            built["workspace"].close()
    n = len(texts)
    return {
        "method": "siglip-photos",
        "images": len(bodies),
        "queries": n,
        **{
            f"recall@{k}": round(
                sum(
                    any(at in relevant[t] for at in r[:k])
                    for t, r in zip(texts, rankings, strict=True)
                )
                / n,
                4,
            )
            for k in KS
        },
        "ndcg@10": round(
            sum(ndcg_at(r, relevant[t]) for t, r in zip(texts, rankings, strict=True)) / n, 4
        ),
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


HEADER = (
    "| Method | Images | Queries | R@1 | R@5 | R@10 | nDCG@10 | Hard top-1 "
    "| Colour | Shape | Count | Side |\n"
    "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
)


def markdown(outcome: dict[str, Any]) -> str:
    cells = [
        outcome["method"],
        outcome["images"],
        outcome["queries"],
        *(outcome[f"recall@{k}"] for k in KS),
        outcome["ndcg@10"],
        *(outcome.get(name, "-") for name in ("hard_top1", *FACTORS)),
    ]
    return "| " + " | ".join(str(cell) for cell in cells) + " |"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--method", choices=("siglip", "pixels", "chance"), action="append")
    parser.add_argument("--per-caption", type=int, default=2)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--photos", type=Path, default=os.environ.get(PHOTOS_ENV))
    parser.add_argument("--work", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    work = args.work or Path(tempfile.gettempdir())
    if args.photos is not None:
        outcomes = [photos(Path(args.photos), args.device, work)]
    else:
        outcomes = [
            run(method, args.per_caption, args.device, work, args.seed)
            for method in args.method or ("siglip", "pixels", "chance")
        ]
    report = {"environment": environment(), "command": " ".join(sys.argv), "runs": outcomes}
    if args.out is not None:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(HEADER)
    for outcome in outcomes:
        print(markdown(outcome))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
