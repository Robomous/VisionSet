"""Measure how far the real SigLIP 2 embedding drifts between runs, batches and devices.

On demand only: never wired into CI. The curated checkpoint must already be in the Hub cache
at its pinned revision; nothing here downloads (``HF_HUB_OFFLINE`` is set). The images are
real photographs the caller supplies, never committed: a directory of PNG or JPEG files, for
example a dozen frames taken from a video with any frame extractor::

    python scripts/verify_real_embedding.py --frames frames/ [--devices cpu,cuda:0,cuda:1] \
        [--out drift.json]

``--frames`` defaults to ``$VISIONSET_EMBEDDING_FRAMES``. Every image is embedded through the
shipped ``SiglipEmbedder`` as three subjects: the whole asset, a box region under the default
extraction rule, and a polygon region under a masking rule, each crop computed by the
kernel's ``region_crop``. Each device embeds the whole request ``--repeats`` times and then
once per image, alone.

Each comparison reports, over every vector: the largest absolute component difference, the
largest norm-relative difference ``|a - b| / |b|``, the largest cosine distance, and the
largest share of ``EMBEDDING_TOLERANCE`` used under its rule ``|a - b| <= tol + tol * |b|``.
For scale it also reports the smallest cosine distance between two different subjects.
Repeats on one device must be within ``EMBEDDING_TOLERANCE``; another batch or device must be
within ``CROSS_DEVICE_COSINE`` and ``CROSS_DEVICE_RELATIVE``, and every vector's nearest
neighbour on the other side must be itself. Exit status 1 when any check failed, 2 when
there is nothing to measure.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, uuid5

CROSS_DEVICE_COSINE = 1e-4
"""Largest cosine distance between one subject's vectors from another batch or device."""

CROSS_DEVICE_RELATIVE = 1e-2
"""Largest ``|a - b| / |b|`` between one subject's vectors from another batch or device."""

FRAMES_ENV = "VISIONSET_EMBEDDING_FRAMES"
SUFFIXES = (".png", ".jpg", ".jpeg")
SUBJECTS_PER_IMAGE = 3


@dataclass(frozen=True)
class Drift:
    """How far one set of vectors is from another, subject by subject."""

    max_abs: float
    max_rel: float
    max_cosine: float
    tolerance_used: float
    within_tolerance: bool
    nearest_is_self: bool

    def within_cross_device(self) -> bool:
        return (
            self.max_cosine <= CROSS_DEVICE_COSINE
            and self.max_rel <= CROSS_DEVICE_RELATIVE
            and self.nearest_is_self
        )


def frames_in(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if p.suffix.lower() in SUFFIXES)


def _norm(values: Sequence[float]) -> float:
    return math.sqrt(math.fsum(v * v for v in values))


def cosine_distance(left: Sequence[float], right: Sequence[float]) -> float:
    dot = math.fsum(a * b for a, b in zip(left, right, strict=True))
    return 1.0 - dot / (_norm(left) * _norm(right))


def drift(left: Sequence[Sequence[float]], right: Sequence[Sequence[float]]) -> Drift:
    """Compare ``left`` to ``right``, the reference, vector by vector."""
    from visionset.kernel.domain import (
        EMBEDDING_TOLERANCE,
        EmbeddingVector,
        embeddings_within_tolerance,
    )

    max_abs = max_rel = max_cosine = used = 0.0
    within = True
    for a, b in zip(left, right, strict=True):
        difference = [x - y for x, y in zip(a, b, strict=True)]
        max_abs = max(max_abs, max(abs(d) for d in difference))
        max_rel = max(max_rel, _norm(difference) / _norm(b))
        max_cosine = max(max_cosine, cosine_distance(a, b))
        used = max(
            used,
            max(
                abs(d) / (EMBEDDING_TOLERANCE + EMBEDDING_TOLERANCE * abs(y))
                for d, y in zip(difference, b, strict=True)
            ),
        )
        within = within and embeddings_within_tolerance(
            EmbeddingVector.of(a), EmbeddingVector.of(b)
        )
    nearest = True
    for i, a in enumerate(left):
        distances = [cosine_distance(a, b) for b in right]
        nearest = nearest and distances.index(min(distances)) == i
    return Drift(max_abs, max_rel, max_cosine, used, within, nearest)


def separation(vectors: Sequence[Sequence[float]]) -> float:
    """The smallest cosine distance between two different subjects."""
    return min(
        cosine_distance(vectors[i], vectors[j])
        for i in range(len(vectors))
        for j in range(i + 1, len(vectors))
    )


def targets(frames: Sequence[Path], model: Any) -> tuple[dict[str, bytes], list[Any]]:
    """The blob store and one ``AssetTarget`` per image: the asset, a box and a masked polygon."""
    import hashlib

    from PIL import Image

    from visionset.kernel.domain import (
        AssetTarget,
        BboxGeometry,
        PolygonGeometry,
        RegionExtraction,
        RegionTarget,
        asset_embedding_key,
        region_crop,
        region_embedding_key,
    )

    box_rule = RegionExtraction()
    masked_rule = RegionExtraction(mask_outside=True)
    blobs: dict[str, bytes] = {}
    assets = []
    for frame in frames:
        content = frame.read_bytes()
        content_hash = hashlib.sha256(content).hexdigest()
        blobs[content_hash] = content
        with Image.open(frame) as image:
            width, height = image.size
        box = BboxGeometry(x=width * 0.30, y=height * 0.25, width=width * 0.25, height=height * 0.4)
        polygon = PolygonGeometry(
            points=[
                (width * 0.55, height * 0.20),
                (width * 0.85, height * 0.45),
                (width * 0.70, height * 0.85),
                (width * 0.50, height * 0.60),
            ]
        )
        regions = []
        for name, geometry, rule in (("box", box, box_rule), ("polygon", polygon, masked_rule)):
            annotation = uuid5(NAMESPACE_URL, f"{frame.name}#{name}")
            regions.append(
                RegionTarget(
                    region_embedding_key(content_hash, annotation, None, geometry, model, rule),
                    annotation,
                    None,
                    geometry,
                    region_crop(geometry, width=width, height=height, extraction=rule),
                )
            )
        assets.append(
            AssetTarget(
                uuid5(NAMESPACE_URL, frame.name),
                content_hash,
                asset_embedding_key(content_hash, model),
                tuple(regions),
            )
        )
    return blobs, assets


def environment(devices: Sequence[str]) -> dict[str, Any]:
    import torch
    import transformers

    import visionset

    names = {
        device: (
            torch.cuda.get_device_name(torch.device(device)) if device.startswith("cuda") else "cpu"
        )
        for device in devices
    }
    return {
        "visionset": getattr(visionset, "__version__", "unknown"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "torch": torch.__version__,
        "transformers": transformers.__version__,
        "cuda": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version() if torch.cuda.is_available() else None,
        "cpu_threads": torch.get_num_threads(),
        "float32_matmul_precision": torch.get_float32_matmul_precision(),
        "cuda_matmul_allow_tf32": torch.backends.cuda.matmul.allow_tf32,
        "cudnn_allow_tf32": torch.backends.cudnn.allow_tf32,
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
        "devices": names,
    }


def measure(frames: Sequence[Path], devices: Sequence[str], repeats: int) -> dict[str, Any]:
    """Embed every subject on every device and compare; the record ``main`` prints."""
    from visionset.inference.siglip_embedder import (
        DEFAULT_MODEL_ID,
        DEFAULT_REVISION,
        SiglipEmbedder,
        preprocessing_hash,
    )
    from visionset.kernel.domain import EmbeddingModel, EmbeddingRequest

    def vectors(embedder: SiglipEmbedder, assets: Sequence[Any]) -> list[list[float]]:
        request = EmbeddingRequest(embedder.model, tuple(assets))
        return [list(result.vector.values) for result in embedder.embed(request)]

    model = EmbeddingModel(
        model_id=DEFAULT_MODEL_ID,
        revision=DEFAULT_REVISION,
        preprocessing_hash=preprocessing_hash(DEFAULT_MODEL_ID, DEFAULT_REVISION),
    )
    blobs, assets = targets(frames, model)
    runs: dict[str, list[list[list[float]]]] = {}
    alone: dict[str, list[list[float]]] = {}
    for device in devices:
        embedder = SiglipEmbedder(blobs.__getitem__, device=device)
        runs[device] = [vectors(embedder, assets) for _ in range(repeats)]
        alone[device] = [row for asset in assets for row in vectors(embedder, [asset])]
        del embedder

    reference = devices[0]
    comparisons: list[dict[str, Any]] = []

    def compare(kind: str, left: str, right: str, a: Any, b: Any) -> None:
        measured = drift(a, b)
        bound = "tolerance" if kind == "repeat" else "cross-device"
        passed = measured.within_tolerance if kind == "repeat" else measured.within_cross_device()
        comparisons.append(
            {"kind": kind, "left": left, "right": right, "bound": bound, "passed": passed}
            | asdict(measured)
        )

    for device in devices:
        for again in runs[device][1:]:
            compare("repeat", device, device, again, runs[device][0])
        compare("batch", f"{device} alone", device, alone[device], runs[device][0])
    for i, left in enumerate(devices):
        for right in devices[i + 1 :]:
            compare("device", left, right, runs[left][0], runs[right][0])
    return {
        "environment": environment(devices),
        "images": len(frames),
        "subjects": len(runs[reference][0]),
        "dimension": len(runs[reference][0][0]),
        "repeats": repeats,
        "separation": separation(runs[reference][0]),
        "cross_device_cosine": CROSS_DEVICE_COSINE,
        "cross_device_relative": CROSS_DEVICE_RELATIVE,
        "comparisons": comparisons,
        "passed": all(c["passed"] for c in comparisons),
    }


def available_devices() -> list[str]:
    import torch

    return ["cpu"] + [f"cuda:{i}" for i in range(torch.cuda.device_count())]


def main() -> int:
    from visionset.kernel.domain import EMBEDDING_TOLERANCE

    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--frames", type=Path, default=os.environ.get(FRAMES_ENV))
    parser.add_argument("--devices", help="comma-separated; default: cpu and every CUDA device")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cudnn-tf32", choices=("default", "off"), default="default")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.frames is None or not args.frames.is_dir() or not frames_in(args.frames):
        print(f"no frames: pass --frames DIR or set {FRAMES_ENV}", file=sys.stderr)
        return 2
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch

    if args.cudnn_tf32 == "off":
        torch.backends.cudnn.allow_tf32 = False
    devices = args.devices.split(",") if args.devices else available_devices()
    record = measure(frames_in(args.frames), devices, max(args.repeats, 2))
    print(json.dumps(record["environment"], indent=2))
    print(
        f"{record['images']} images, {record['subjects']} subjects of {record['dimension']} "
        f"values; nearest distinct subjects at cosine distance {record['separation']:.3e}; "
        f"tolerance {EMBEDDING_TOLERANCE:g}, cross-device cosine {CROSS_DEVICE_COSINE:g} "
        f"and relative {CROSS_DEVICE_RELATIVE:g}"
    )
    print(
        f"{'kind':7} {'left':>14} {'right':>8} {'max abs':>9} {'max rel':>9} "
        f"{'cosine':>9} {'tol used':>9} {'nn':>3} result"
    )
    for c in record["comparisons"]:
        print(
            f"{c['kind']:7} {c['left']:>14} {c['right']:>8} {c['max_abs']:9.2e} "
            f"{c['max_rel']:9.2e} {c['max_cosine']:9.2e} {c['tolerance_used']:9.2f} "
            f"{'ok' if c['nearest_is_self'] else 'NO':>3} {'pass' if c['passed'] else 'FAIL'}"
        )
    if args.out is not None:
        args.out.write_text(json.dumps(record, indent=2) + "\n")
    return 0 if record["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
