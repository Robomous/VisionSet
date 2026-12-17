"""Measure split-leakage precision and recall on labeled synthetic leaks and look-alikes.

On demand only: never wired into CI, and nothing here is a calibration for real data. Each of
``--scenes`` seeded scenes (drawn as in ``eval_near_duplicates.py``) yields:

- a clip of ``--frames`` frames of a slow pan, imported as one image sequence (positions 0 to
  ``frames - 1``);
- ``crop`` (frame 0's central 85 % scaled back up) and ``reencode`` (frame 0 as a JPEG at
  quality 70), standalone images with no sequence;
- ``sibling``, a legitimate look-alike: the same background, palette and shape kinds laid out
  anew, standalone.

Every image goes into one throwaway workspace, is promoted, and the dataset is published with
an ungrouped train/val/test recipe, so each clip's frames scatter across folds as a recipe that
ignores sequences would scatter them. With an embedder the images are embedded, and
``QualityService.assess_split_leakage`` runs once per threshold. Only pairs in two different
folds are judged: a **leak** is two images of one scene, neither of them its sibling; a **hard
negative** pairs a scene's image with its sibling; every other pair is an easy negative. A
predicted pair is any finding. Scored: pair precision and recall, recall by kind of pair, and
asset recall (the share of leaking images named by at least one true finding, since the report
lists a sequence's neighbouring positions, not every pair of it)::

    python scripts/eval_split_leakage.py [--embedder pixels|siglip|none] [--scenes 16] \
        [--frames 4] [--thresholds 0.9,0.95] [--candidates 10] [--out eval.json]

``none`` compares no vectors, so only identical bytes and shared sequences are evidence.
``pixels`` and ``siglip`` are the embedders of ``eval_near_duplicates.py``.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections.abc import Sequence
from io import BytesIO
from itertools import combinations
from pathlib import Path
from typing import Any
from uuid import UUID

from PIL import Image, ImageEnhance

REPO_ROOT = Path(__file__).resolve().parents[1]

# A sibling script, reached the way a test reaches it; under pytest the root is already there.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.eval_near_duplicates import (  # noqa: E402
    SIDE,
    _png,
    _provider,
    environment,
    render,
    scene,
    sibling,
)

SEED = 1778
SPLIT = {"train": 0.6, "val": 0.2, "test": 0.2}
DEFAULT_THRESHOLDS = (0.85, 0.9, 0.95, 0.97, 0.99)
STANDALONE = ("crop", "reencode", "sibling")


def images(index: int, frames: int, seed: int = SEED) -> dict[str, bytes]:
    """The labeled images of scene ``index``: ``frame-<k>`` for each frame, and the standalones."""
    made = scene(seed * 1000 + index)
    clip = [
        ImageEnhance.Brightness(render(made, frame=k)).enhance(1 + 0.03 * k) for k in range(frames)
    ]
    first = clip[0]
    jpeg = BytesIO()
    first.save(jpeg, format="JPEG", quality=70)
    margin = round(SIDE * 0.075)
    crop = first.crop((margin, margin, SIDE - margin, SIDE - margin)).resize(
        (SIDE, SIDE), Image.Resampling.BICUBIC
    )
    found = {f"frame-{k}": _png(one) for k, one in enumerate(clip)}
    found["crop"] = _png(crop)
    found["reencode"] = jpeg.getvalue()
    found["sibling"] = _png(render(sibling(made, seed * 1000 + index + 500)))
    return found


def label(left: tuple[int, str], right: tuple[int, str]) -> str:
    """``leak``, ``hard`` or ``easy`` for two ``(scene, kind)`` images in different folds."""
    if left[0] != right[0]:
        return "easy"
    if "sibling" in (left[1], right[1]):
        return "hard"
    return "leak"


def _family(kind: str) -> str:
    return "frame" if kind.startswith("frame-") else kind


def build(
    root: Path, scenes: int, frames: int, embedder: str, device: str, seed: int = SEED
) -> dict[str, Any]:
    """A workspace of every scene, promoted, published with ``SPLIT`` and maybe embedded."""
    from visionset.kernel.domain import (
        Asset,
        AssetProgress,
        EmbeddingSubject,
        GeometryType,
        LabelClass,
        SplitRecipe,
    )
    from visionset.kernel.services import (
        BatchService,
        DatasetService,
        EmbeddingService,
        JobService,
        ProjectService,
        ReleaseService,
        SchemaService,
        SourceService,
        WorkspaceService,
    )

    workspace = WorkspaceService.init(root)
    project = ProjectService(workspace).create("split-leakage")
    SchemaService(workspace).create_version(
        project.id, [LabelClass(name="scene", geometries=(GeometryType.CLASSIFICATION_TAG,))]
    )
    truth: dict[UUID, tuple[int, str]] = {}
    sources = SourceService(workspace)
    with workspace.unit_of_work() as uow:
        for index in range(scenes):
            clip: list[tuple[int, float | None, UUID]] = []
            for kind, body in images(index, frames, seed).items():
                with Image.open(BytesIO(body)) as opened:
                    width, height = opened.size
                asset = uow.assets.add(
                    Asset(
                        project_id=project.id,
                        content_hash=workspace.blob_store.put(BytesIO(body)),
                        uri=f"synthetic/{index}-{kind}",
                        width=width,
                        height=height,
                    )
                )
                truth[asset.id] = (index, kind)
                if kind.startswith("frame-"):
                    clip.append((int(kind.removeprefix("frame-")), None, asset.id))
            source = sources.add_image_sequence_in(uow, project.id, f"clip {index}")
            sources.add_occurrences_in(uow, source, clip)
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
    dataset = ProjectService(workspace).get_dataset(project.id)
    releases = ReleaseService(workspace)
    release = releases.publish(
        dataset.id, "eval", split=SplitRecipe.model_validate({**SPLIT, "seed": seed})
    )
    assignment = releases.assignment(release.id)
    folds = {asset_id: fold for fold in SPLIT for asset_id in getattr(assignment, fold)}
    model = None
    started = time.perf_counter()
    if embedder != "none":
        provider = _provider(workspace, embedder, device)
        model = provider.model
        EmbeddingService(workspace).embed(
            project.id, [EmbeddingSubject.of_asset(one) for one in ids], model, provider
        )
    return {
        "workspace": workspace,
        "project_id": project.id,
        "release_id": release.id,
        "model": model,
        "truth": truth,
        "folds": folds,
        "embed_s": round(time.perf_counter() - started, 3),
    }


def score(
    truth: dict[UUID, tuple[int, str]],
    folds: dict[UUID, str],
    predicted: set[frozenset[UUID]],
) -> dict[str, Any]:
    """Pair precision and recall across folds, recall by kind of pair, and asset recall."""
    counts = {"leak": 0, "hard": 0, "easy": 0}
    hits = {"leak": 0, "hard": 0, "easy": 0}
    by_kind: dict[str, list[int]] = {}
    leaking: set[UUID] = set()
    named: set[UUID] = set()
    for left, right in combinations(sorted(truth, key=str), 2):
        if folds[left] == folds[right]:
            continue
        kind = label(truth[left], truth[right])
        counts[kind] += 1
        found = frozenset((left, right)) in predicted
        hits[kind] += found
        if kind == "leak":
            leaking.update((left, right))
            if found:
                named.update((left, right))
            pair = "~".join(sorted((_family(truth[left][1]), _family(truth[right][1]))))
            tally = by_kind.setdefault(pair, [0, 0])
            tally[0] += found
            tally[1] += 1
    taken = sum(hits.values())
    return {
        "leaks": counts["leak"],
        "hard_negatives": counts["hard"],
        "easy_negatives": counts["easy"],
        "true_positives": hits["leak"],
        "false_positives_hard": hits["hard"],
        "false_positives_easy": hits["easy"],
        "precision": round(hits["leak"] / taken, 4) if taken else None,
        "recall": round(hits["leak"] / counts["leak"], 4) if counts["leak"] else None,
        "asset_recall": round(len(named) / len(leaking), 4) if leaking else None,
        "recall_by_pair": {
            pair: round(found / total, 4) for pair, (found, total) in sorted(by_kind.items())
        },
    }


def measure(built: dict[str, Any], threshold: float, candidates: int) -> dict[str, Any]:
    from visionset.kernel.domain import (
        NEAR_DUPLICATE_MAX_LIMIT,
        AnalyticsScopeKind,
        AnalyticsScopeRef,
        SplitLeakageQuery,
    )
    from visionset.kernel.services import QualityService

    query = SplitLeakageQuery(
        scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=built["release_id"]),
        threshold=threshold,
        candidates=candidates,
        limit=NEAR_DUPLICATE_MAX_LIMIT,
    )
    started = time.perf_counter()
    report = QualityService(built["workspace"]).assess_split_leakage(
        built["project_id"], query, built["model"]
    )
    elapsed = time.perf_counter() - started
    predicted = {frozenset((one.left.asset_id, one.right.asset_id)) for one in report.findings}
    measured = {} if report.truncated else score(built["truth"], built["folds"], predicted)
    return {
        "threshold": threshold,
        "candidates": candidates,
        "truncated": report.truncated,
        "report_s": round(elapsed, 3),
        "near_duplicate_status": report.near_duplicate_status.value,
        "vectors": report.vectors,
        "saturated": report.saturated,
        "findings": report.findings_total,
        "exact_identity": report.exact_identity_total,
        "shared_sequence": report.shared_sequence_total,
        "near_duplicate": report.near_duplicate_total,
        **measured,
    }


def run(
    scenes: int,
    frames: int,
    thresholds: Sequence[float],
    candidates: int,
    embedder: str,
    device: str,
    work: Path,
    seed: int = SEED,
) -> dict[str, Any]:
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as scratch:
        built = build(Path(scratch) / "ws", scenes, frames, embedder, device, seed)
        try:
            rows = [measure(built, threshold, candidates) for threshold in thresholds]
        finally:
            built["workspace"].close()
    sizes = {fold: sum(one == fold for one in built["folds"].values()) for fold in SPLIT}
    return {
        "embedder": embedder,
        "model": None if built["model"] is None else built["model"].model_dump(mode="json"),
        "scenes": scenes,
        "frames": frames,
        "seed": seed,
        "images": len(built["truth"]),
        "folds": sizes,
        "embed_s": built["embed_s"],
        "rows": rows,
    }


def markdown(outcome: dict[str, Any]) -> str:
    folds = ", ".join(f"{fold} {count}" for fold, count in outcome["folds"].items())
    lines = [
        f"{outcome['embedder']}: {outcome['images']} images from {outcome['scenes']} scenes "
        f"of {outcome['frames']} frames; {folds}",
        "",
        "| Threshold | Precision | Recall | Asset recall | Hard FP | Easy FP "
        "| frame~frame | crop~frame | frame~reencode |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in outcome["rows"]:
        if row["truncated"]:
            lines.append(
                f"| {row['threshold']} | cut: {row['findings']} findings exceed the 200 a "
                "report lists | | | | | | | |"
            )
            continue
        by = row["recall_by_pair"]
        lines.append(
            f"| {row['threshold']} | {row['precision']} | {row['recall']} "
            f"| {row['asset_recall']} "
            f"| {row['false_positives_hard']}/{row['hard_negatives']} "
            f"| {row['false_positives_easy']}/{row['easy_negatives']} "
            f"| {by.get('frame~frame')} | {by.get('crop~frame')} | {by.get('frame~reencode')} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--embedder", choices=("pixels", "siglip", "none"), default="pixels")
    parser.add_argument("--scenes", type=int, default=16)
    parser.add_argument("--frames", type=int, default=4)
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
        args.frames,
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
