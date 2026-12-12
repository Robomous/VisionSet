"""Measure SAM 2.1 mask propagation on real weights, and record whether each checkpoint passes.

On demand only: never wired into CI. Every checkpoint must already be in the Hub cache at the
revision its manifest pins; nothing here downloads. Parity needs a checkout of
facebookresearch/sam2 (``--sam2-repo``) with hydra-core and iopath importable, and the ``.pt``
the same Hub revision publishes::

    python scripts/verify_real_propagation.py --out evidence/ --device cuda:0 \
        [--precision fp16] --sam2-repo ~/src/sam2

The fixture is generated, never read from disk: 16 frames of 384 x 288 over a blurred-noise
background, seeded by ``SEED``. A striped ellipse moves right and grows, a checkered square
moves down and left, and a second striped ellipse stands still as a distractor. The *motion*
scenario is that; *occluder* adds a grey pole the objects pass behind. Ground truth is each
object's visible pixels.

Each checkpoint runs in its own process, one after another, through the shipped driver
(``LocalSam2VideoProvider``). Three objects are seeded: the ellipse by its box on frame 8
(answered as boxes), the square by its mask on frame 8 and the ellipse again by its mask on
frame 0 (answered as masks). A checkpoint passes when two runs answer identically in both
scenarios; in *motion* every object's IoU against ground truth averages at least ``MEAN_IOU``
with no frame below ``MIN_IOU``; the driver agrees with the official ``SAM2VideoPredictor``
to a mean IoU of ``PARITY_IOU`` per object in both scenarios, and its seed-frame mask agrees
with the single-image path's (``Sam2Model``, the same box, the run's precision) to the same
bar; a caller stopping one forward-seeded object after three answers stops the model too, at
one conditioning forward and three tracked; and on CUDA, device memory left after each
session is the same and smaller than the weights. What is left is ``transformers``' own
position-embedding cache (``maxsize=1``, about 65 MiB in fp32), which is bounded and does not
grow. The
*occluder* quality is recorded, not gated: the official implementation loses a split object
too. One JSON record per checkpoint is written to ``--out``. Exit status 1 when any
checkpoint failed.
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import subprocess
import sys
import time
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

MODELS = {
    "facebook/sam2.1-hiera-tiny": "de431c4043854a71d8101e17995dfe596bf101a5",
    "facebook/sam2.1-hiera-small": "ee5bba1d82bb8749febdf90f45e84b687142ba03",
    "facebook/sam2.1-hiera-base-plus": "b7320756a13354e7530a63935656d35b2f91a290",
    "facebook/sam2.1-hiera-large": "665f8e2ad61cf5f53d65644ff27c8ee525124610",
}
WIDTH, HEIGHT, FRAMES, SEED = 384, 288, 16, 1729
MEAN_IOU, MIN_IOU, PARITY_IOU = 0.85, 0.70, 0.95
SCENARIOS = ("motion", "occluder")
NAMESPACE = UUID("6d1a7d57-2f1c-4b8e-9a51-1729c0ffee00")


def fixture(occluder: bool) -> tuple[list[bytes], dict[str, list[Any]]]:
    """The frames as PNG bytes, and each object's visible-pixel mask per frame."""
    import numpy as np
    from PIL import Image, ImageFilter

    rng = np.random.default_rng(SEED)
    noise = rng.integers(40, 216, (HEIGHT // 12, WIDTH // 12, 3), dtype=np.uint8)
    background = (
        Image.fromarray(noise)
        .resize((WIDTH, HEIGHT), Image.BICUBIC)
        .filter(ImageFilter.GaussianBlur(3))
    )
    yy, xx = np.mgrid[0:HEIGHT, 0:WIDTH]
    stripes = ((xx + yy) // 6) % 2 == 0
    checks = ((xx // 8) + (yy // 8)) % 2 == 0
    pole = (xx >= 196) & (xx < 214) & occluder

    def ellipse(cx: float, cy: float, rx: float, ry: float) -> Any:
        return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0

    frames: list[bytes] = []
    truth: dict[str, list[Any]] = {"ellipse": [], "square": []}
    for t in range(FRAMES):
        pixels = np.array(background)
        distractor = ellipse(320, 230, 30, 20)
        moving = ellipse(60 + 17 * t, 100, 28 + t, 20 + 0.6 * t)
        left, top = 300 - 9 * t, 30 + 8 * t
        square = (xx >= left) & (xx < left + 52) & (yy >= top) & (yy < top + 52)
        for shape in (distractor, moving):
            pixels[shape & stripes] = (230, 60, 40)
            pixels[shape & ~stripes] = (250, 210, 60)
        pixels[square & checks] = (30, 80, 220)
        pixels[square & ~checks] = (40, 200, 190)
        pixels[pole] = (128, 128, 128)
        buffer = BytesIO()
        Image.fromarray(pixels).save(buffer, format="PNG")
        frames.append(buffer.getvalue())
        truth["ellipse"].append(moving & ~pole & ~square)
        truth["square"].append(square & ~pole)
    return frames, truth


def mask_geometry(binary: Any) -> Any:
    import torch

    from visionset.inference.rfdetr_provider import mask_of

    return mask_of(torch.from_numpy(binary), torch=torch)


def box_of(binary: Any) -> tuple[float, float, float, float]:
    import numpy as np

    ys, xs = np.nonzero(binary)
    return float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)


def request(frames: list[bytes], truth: dict[str, list[Any]]) -> tuple[Any, dict[str, UUID]]:
    from visionset.kernel.domain import (
        BboxGeometry,
        FrameOccurrence,
        SequenceFrame,
        SequenceRequest,
        SequenceSeed,
    )

    source = uuid5(NAMESPACE, "source")
    occurrences = [
        FrameOccurrence(
            id=uuid5(NAMESPACE, f"occurrence:{t}"),
            source_id=source,
            position=t,
            timestamp=None,
            asset_id=uuid5(NAMESPACE, f"asset:{t}"),
        )
        for t in range(FRAMES)
    ]
    sequence = tuple(
        SequenceFrame(occurrence=o, content=c, media_type="image/png", width=WIDTH, height=HEIGHT)
        for o, c in zip(occurrences, frames, strict=True)
    )
    objects = {name: uuid5(NAMESPACE, name) for name in ("ellipse@8", "square@8", "ellipse@0")}
    x0, y0, x1, y1 = box_of(truth["ellipse"][8])
    seeds = (
        SequenceSeed(
            object_id=objects["ellipse@8"],
            occurrence_id=occurrences[8].id,
            label="ellipse",
            geometry=BboxGeometry(x=x0, y=y0, width=x1 - x0, height=y1 - y0),
        ),
        SequenceSeed(
            object_id=objects["square@8"],
            occurrence_id=occurrences[8].id,
            label="square",
            geometry=mask_geometry(truth["square"][8]),
        ),
        SequenceSeed(
            object_id=objects["ellipse@0"],
            occurrence_id=occurrences[0].id,
            label="ellipse",
            geometry=mask_geometry(truth["ellipse"][0]),
        ),
    )
    return SequenceRequest(frames=sequence, seeds=seeds), objects


def iou(answer: Any, truth: Any) -> float:
    import numpy as np

    from visionset.kernel.domain import BboxGeometry
    from visionset.kernel.domain.rle import bitmap_from_runs, decode_counts

    if answer is None:
        return 0.0
    if isinstance(answer, BboxGeometry):
        a = (answer.x, answer.y, answer.x + answer.width, answer.y + answer.height)
        b = box_of(truth)
        w = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
        h = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = w * h
        union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
        return inter / union
    height, width = answer.size
    bits = bitmap_from_runs(decode_counts(answer.counts, height, width))
    mask = np.frombuffer(bytes(bits), dtype=np.uint8).reshape(width, height).T.astype(bool)
    return float((mask & truth).sum() / (mask | truth).sum())


def parity(
    model_id: str,
    revision: str,
    frames: list[bytes],
    truth: dict[str, list[Any]],
    device: str,
    precision: str | None,
) -> float:
    """IoU of the video path's seed-frame mask and the single-image path's, from one box.

    Both load through the shipped providers, at the run's device and precision, and run
    inside the same ``forward_guard`` the drivers use.
    """
    import numpy as np
    import torch
    from PIL import Image

    from visionset.inference import _fp16
    from visionset.inference.sam_provider import LocalSamProvider

    image = Image.open(BytesIO(frames[8])).convert("RGB")
    box = list(box_of(truth["ellipse"][8]))
    loader = LocalSamProvider(
        model_id, revision, family="sam2_video", device=device, precision=precision
    )
    masks = []
    processor, model, resolved, half = loader._load_pair("Sam2Processor", "Sam2Model")
    guard = {"device_type": resolved.split(":")[0], "half": half}
    with _fp16.forward_guard(torch, **guard):
        inputs = processor(images=image, input_boxes=[[box]], return_tensors="pt").to(resolved)
        out = model(**inputs, multimask_output=False)
        lifted = processor.post_process_masks(
            out.pred_masks.float().cpu(), inputs["original_sizes"].cpu()
        )[0]
    masks.append(lifted.reshape(-1, HEIGHT, WIDTH)[0].numpy().astype(bool))
    del processor, model, out
    processor, video, resolved, half = loader._load_pair("Sam2VideoProcessor", "Sam2VideoModel")
    dtype = torch.float16 if half else torch.float32
    with _fp16.forward_guard(torch, **guard):
        session = processor.init_video_session(
            video=[image], inference_device=resolved, dtype=dtype
        )
        processor.add_inputs_to_inference_session(
            session, frame_idx=0, obj_ids=[1], input_boxes=[[box]]
        )
        out = video(inference_session=session, frame_idx=0)
        lifted = processor.post_process_masks(
            [out.pred_masks.float()], original_sizes=[[HEIGHT, WIDTH]], binarize=False
        )[0]
    masks.append((lifted.reshape(-1, HEIGHT, WIDTH)[0] > 0).cpu().numpy())
    del processor, video, session, out
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    a, b = masks
    return float(np.logical_and(a, b).sum() / np.logical_or(a, b).sum())


SEEDS = {
    "ellipse@8": ("ellipse", 8, "box"),
    "square@8": ("square", 8, "mask"),
    "ellipse@0": ("ellipse", 0, "mask"),
}
SIZES = {"tiny": "t", "small": "s", "base-plus": "b+", "large": "l"}


def reference(
    model_id: str,
    revision: str,
    frames: list[bytes],
    truth: dict[str, list[Any]],
    device: str,
    repo: Path,
) -> dict[str, list[Any]]:
    """Each seeded object's mask per frame from the official ``SAM2VideoPredictor``.

    ``repo`` is a checkout of facebookresearch/sam2 (the commit the admission evidence reads),
    importable with hydra-core and iopath on ``PYTHONPATH``; its checkpoint is the ``.pt`` the
    same pinned Hub revision publishes. Frames reach it as the same PNG pixels, resized and
    normalised the way its own frame loader does, in fp32 without autocast.
    """
    import numpy as np
    import torch
    from huggingface_hub import snapshot_download
    from PIL import Image

    sys.path.insert(0, str(repo))
    import sam2.sam2_video_predictor as predictor_module
    from sam2.build_sam import build_sam2_video_predictor

    size = model_id.split("hiera-")[1]
    snapshot = Path(
        snapshot_download(
            model_id, revision=revision, allow_patterns=["*.pt"], local_files_only=True
        )
    )
    checkpoint = snapshot / f"sam2.1_hiera_{size.replace('-', '_')}.pt"
    predictor = build_sam2_video_predictor(
        f"configs/sam2.1/sam2.1_hiera_{SIZES[size]}.yaml", str(checkpoint), device=device
    )
    mean = torch.tensor((0.485, 0.456, 0.406))[:, None, None]
    std = torch.tensor((0.229, 0.224, 0.225))[:, None, None]

    def loaded(video_path: Any, image_size: int, offload_video_to_cpu: bool, **_: Any) -> Any:
        images = []
        for content in frames:
            picture = Image.open(BytesIO(content)).convert("RGB").resize((image_size, image_size))
            images.append(torch.from_numpy(np.array(picture) / 255.0).permute(2, 0, 1))
        stacked = ((torch.stack(images).float() - mean) / std).to(device)
        return stacked, HEIGHT, WIDTH

    predictor_module.load_video_frames = loaded
    found: dict[str, list[Any]] = {}
    with torch.inference_mode():
        for name, (shape, seed, kind) in SEEDS.items():
            state = predictor.init_state(video_path="generated")
            if kind == "box":
                predictor.add_new_points_or_box(
                    state, frame_idx=seed, obj_id=1, box=np.array(box_of(truth[shape][seed]))
                )
            else:
                predictor.add_new_mask(state, frame_idx=seed, obj_id=1, mask=truth[shape][seed])
            masks: list[Any] = [None] * FRAMES
            for reverse in (False, True):
                for at, _, logits in predictor.propagate_in_video(
                    state, start_frame_idx=seed, reverse=reverse
                ):
                    masks[at] = (logits[0, 0] > 0).cpu().numpy()
            found[name] = masks
    del predictor
    if device.startswith("cuda"):
        torch.cuda.empty_cache()
    return found


def agreement(answer: Any, official: Any) -> float:
    """IoU of the driver's answer and the official mask, in the answer's own geometry."""
    if not official.any():
        return 1.0 if answer is None else 0.0
    return iou(answer, official)


def scenario(
    provider: Any, model_id: str, revision: str, device: str, occluder: bool, repo: Path | None
) -> dict[str, Any]:
    from visionset.inference.sequence import propagate_sequence
    from visionset.kernel.domain import OccurrencePrediction

    frames, truth = fixture(occluder)
    asked, objects = request(frames, truth)
    runs, seconds = [], []
    for _ in range(2):
        started = time.perf_counter()
        runs.append([one.model_dump(mode="json") for one in propagate_sequence(provider, asked)])
        seconds.append(round(time.perf_counter() - started, 2))
    answers = [OccurrencePrediction.model_validate(one) for one in runs[0]]
    official = reference(model_id, revision, frames, truth, device, repo) if repo else None
    quality: dict[str, list[float]] = {}
    official_quality: dict[str, list[float]] = {}
    agreed: dict[str, list[float]] = {}
    for name, object_id in objects.items():
        shape = SEEDS[name][0]
        geometries = []
        for answer in answers:
            region = next((r.region for r in answer.regions if r.object_id == object_id), None)
            geometries.append(None if region is None else region.geometry)
        quality[name] = [round(iou(g, truth[shape][t]), 4) for t, g in enumerate(geometries)]
        if official is not None:
            masks = official[name]
            official_quality[name] = [
                round(float((m & truth[shape][t]).sum() / (m | truth[shape][t]).sum()), 4)
                for t, m in enumerate(masks)
            ]
            agreed[name] = [round(agreement(g, masks[t]), 4) for t, g in enumerate(geometries)]
    return {
        "deterministic": runs[0] == runs[1],
        "seconds_per_run": seconds,
        "iou_per_frame": quality,
        "mean_iou": {k: round(sum(v) / len(v), 4) for k, v in quality.items()},
        "min_iou": {k: min(v) for k, v in quality.items()},
        "official_agreement_per_frame": agreed or None,
        "official_mean_agreement": {k: round(sum(v) / len(v), 4) for k, v in agreed.items()}
        or None,
        "official_min_agreement": {k: min(v) for k, v in agreed.items()} or None,
        "official_iou_per_frame": official_quality or None,
    }


def stopped_after_three(provider: Any) -> int:
    """Model forwards run when a caller stops after three answers: 1 conditioning + 3 tracked.

    One object seeded on the first frame, so its answers stream as it is tracked.
    """
    from visionset.inference.sequence import propagate_sequence
    from visionset.kernel.domain import SequenceRequest

    full, objects = request(*fixture(False))
    only = tuple(one for one in full.seeds if one.object_id == objects["ellipse@0"])
    forwards = {"count": 0}
    load = provider._load_video

    def counting() -> Any:
        loaded = load()
        loaded[1].register_forward_pre_hook(
            lambda *_: forwards.__setitem__("count", forwards["count"] + 1)
        )
        return loaded

    provider._load_video = counting
    told = {"answers": 0}

    def stop() -> bool:
        told["answers"] += 1
        return told["answers"] >= 3

    try:
        answers = list(
            propagate_sequence(
                provider, SequenceRequest(frames=full.frames, seeds=only), should_stop=stop
            )
        )
    finally:
        del provider._load_video
    return forwards["count"] if len(answers) == 3 else -1


def measure(
    model_id: str, revision: str, device: str, precision: str | None, repo: Path | None = None
) -> dict[str, Any]:
    import torch

    from visionset.inference.sam_video import CPU, CUDA, CUDA_FP16, LocalSam2VideoProvider
    from visionset.inference.sequence import propagate_sequence

    every = frozenset({CPU, CUDA, CUDA_FP16})
    provider = LocalSam2VideoProvider(
        model_id, revision, family="sam2_video", device=device, precision=precision, runtimes=every
    )
    cuda = device.startswith("cuda")
    before = 0
    if cuda:
        torch.cuda.init()
        before = torch.cuda.memory_allocated(device)
        torch.cuda.reset_peak_memory_stats(device)
    started = time.perf_counter()
    first = list(propagate_sequence(provider, request(*fixture(False))[0]))
    left = [torch.cuda.memory_allocated(device) if cuda else 0]
    peak = torch.cuda.max_memory_allocated(device) if cuda else None
    first_seconds = round(time.perf_counter() - started, 2)
    forwards = stopped_after_three(provider)
    left.append(torch.cuda.memory_allocated(device) if cuda else 0)
    results = {}
    for name in SCENARIOS:
        results[name] = scenario(provider, model_id, revision, device, name == "occluder", repo)
        left.append(torch.cuda.memory_allocated(device) if cuda else 0)
    seed_parity = parity(model_id, revision, *fixture(False), device, precision)
    weights = sum(p.numel() * p.element_size() for p in provider._load_video()[1].parameters())
    motion = results["motion"]
    agreed = [
        v for one in results.values() for v in (one["official_agreement_per_frame"] or {}).values()
    ]
    checks = {
        "deterministic": len(first) == FRAMES
        and all(one["deterministic"] for one in results.values()),
        "quality": all(
            sum(v) / len(v) >= MEAN_IOU and min(v) >= MIN_IOU
            for v in motion["iou_per_frame"].values()
        ),
        "parity": seed_parity >= PARITY_IOU
        and bool(agreed)
        and all(sum(v) / len(v) >= PARITY_IOU for v in agreed),
        "stopped_after_three": forwards == 4,
        "released": (not cuda) or (len(set(left)) == 1 and left[0] - before < weights),
    }
    return {
        "model_id": model_id,
        "revision": revision,
        "device": device,
        "device_name": torch.cuda.get_device_name(device) if cuda else platform.processor(),
        "precision": precision or "fp32",
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "torch": torch.__version__,
        "transformers": __import__("transformers").__version__,
        "frames": FRAMES,
        "size": [WIDTH, HEIGHT],
        "first_run_seconds": first_seconds,
        "forwards_when_stopped_after_three_answers": forwards,
        "peak_device_bytes": peak,
        "weights_bytes": weights,
        "device_bytes_before_and_after_each_session": [before, *left] if cuda else None,
        "peak_host_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "seed_frame_parity_iou": round(seed_parity, 4),
        "official_reference": None if repo is None else str(repo),
        "scenarios": results,
        "checks": checks,
        "passed": all(checks.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--precision", default=None)
    parser.add_argument("--model", action="append", choices=sorted(MODELS))
    parser.add_argument(
        "--sam2-repo", type=Path, help="a facebookresearch/sam2 checkout, for parity"
    )
    parser.add_argument("--one", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        record = measure(args.one, MODELS[args.one], args.device, args.precision, args.sam2_repo)
        print(json.dumps(record))
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    failed = False
    for model_id in args.model or list(MODELS):
        command = [
            sys.executable,
            __file__,
            "--out",
            str(args.out),
            "--device",
            args.device,
            "--one",
            model_id,
        ]
        if args.precision:
            command += ["--precision", args.precision]
        if args.sam2_repo:
            command += ["--sam2-repo", str(args.sam2_repo)]
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            print(done.stderr[-4000:], file=sys.stderr)
            failed = True
            continue
        record = json.loads(done.stdout.strip().splitlines()[-1])
        name = f"{model_id.split('/')[1]}-{args.device.replace(':', '')}-{record['precision']}.json"
        (args.out / name).write_text(json.dumps(record, indent=2) + "\n")
        print(model_id, "passed" if record["passed"] else f"FAILED {record['checks']}")
        failed |= not record["passed"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
