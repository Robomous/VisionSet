"""Do the exported SAM 2.1 graphs track as well in a browser as the server's admitted driver?

The clip, the seeds and the IoU thresholds are the ones `facebook/sam2.1-hiera-tiny` was admitted on
for mask propagation, imported from `scripts/verify_real_propagation.py`. The reference is the
shipped driver, `LocalSam2VideoProvider`, on that checkpoint. The browser side is `host_loop.mjs`
around the graphs `export.py` wrote, in Chrome, twice per provider with sessions and embeddings of
its own each time, on one page and one ONNX Runtime instance. WebGPU needs a visible window: closing
it ends the run.

A provider is a `go` when all of these hold and a `no-go` otherwise, or `incomplete` when the
browser went away before it reported, which says nothing about the graphs:

- both runs answered every frame of every object, with the same masks and no non-finite value;
- in *motion*, each object's IoU against ground truth averages at least `MEAN_IOU` and no frame is
  below `MIN_IOU`;
- in both scenarios, each object agrees with the server driver to a mean IoU of `PARITY_IOU`;
- in both scenarios, each object's seeded frame agrees with the server driver's to `PARITY_IOU`.

An object seeded by a box is judged as boxes, as the driver answers it; its mask agreement is
recorded beside that. Quality in *occluder* is recorded, not gated, as it was for the server.

    uv sync --locked --group browser-models
    uv run python scripts/browser_models/sam21/export.py
    uv run python scripts/browser_models/sam21/parity.py
    uv run python scripts/browser_models/sam21/quality.py --scratch <scratch> --out report.json

`--scratch` is a directory outside the repository whose `node_modules` holds `playwright` and
`onnxruntime-web`. The checkpoint must already be in the Hub cache; nothing here downloads. Exits 1
unless every provider is a go. WebAssembly takes about twenty minutes, WebGPU two.
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.browser_models.sam21 import export as export_module  # noqa: E402
from scripts.browser_models.sam21 import host_loop  # noqa: E402

from scripts import verify_real_propagation as admission  # noqa: E402

SERVER_MODEL = "facebook/sam2.1-hiera-tiny"
PROVIDERS = ("webgpu", "wasm")
RUNS = 2
CONTROL = ("motion", "ellipse@0")  # one forward pass, the shape `host_loop.track` runs

# scenario -> object -> one (HEIGHT, WIDTH) bool mask per frame, None where there was no answer
Masks = Mapping[str, Mapping[str, Sequence[np.ndarray | None]]]


def answer_of(mask: np.ndarray, kind: str) -> Any:
    """The mask as the driver would answer it: a box for a box seed, None when it is empty."""
    from visionset.kernel.domain import BboxGeometry

    if not mask.any():
        return None
    if kind == "mask":
        return admission.mask_geometry(mask)
    x0, y0, x1, y1 = admission.box_of(mask)
    return BboxGeometry(x=x0, y=y0, width=x1 - x0, height=y1 - y0)


def mask_iou(a: np.ndarray, b: np.ndarray) -> float:
    union = np.logical_or(a, b).sum()
    return float(np.logical_and(a, b).sum() / union) if union else 1.0


def compare(run: Masks, server: Masks, truth: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Per-frame scores of one run. A frame with no answer scores None."""
    found: dict[str, Any] = {}
    for scenario in admission.SCENARIOS:
        found[scenario] = {}
        for name, (shape, seed_frame, kind) in admission.SEEDS.items():
            ours = list(run.get(scenario, {}).get(name, ()))
            ours += [None] * (admission.FRAMES - len(ours))
            scores: dict[str, list[float | None]] = {
                "truth_iou": [],
                "server_agreement": [],
                "server_mask_iou": [],
            }
            both_empty = []
            for at, mask in enumerate(ours):
                reference = server[scenario][name][at]
                if reference is None:
                    raise ValueError(f"the server reference has no {scenario} {name} frame {at}")
                if mask is None:
                    for values in scores.values():
                        values.append(None)
                    continue
                if not mask.any() and not reference.any():
                    both_empty.append(at)
                answer = answer_of(mask, kind)
                visible = truth[scenario][shape][at]
                scores["truth_iou"].append(admission.iou(answer, visible))
                scores["server_agreement"].append(admission.agreement(answer, reference))
                scores["server_mask_iou"].append(mask_iou(mask, reference))
            found[scenario][name] = {
                "seed_frame": seed_frame,
                "judged_as": kind,
                "both_empty_frames": both_empty,
                **scores,
            }
    return found


def differing_pixels(first: Masks, second: Masks) -> int | None:
    """None when either run left a frame unanswered."""
    total = 0
    for scenario in admission.SCENARIOS:
        for name in admission.SEEDS:
            for at in range(admission.FRAMES):
                try:
                    a, b = first[scenario][name][at], second[scenario][name][at]
                except (KeyError, IndexError):
                    return None
                if a is None or b is None:
                    return None
                total += int((a != b).sum())
    return total


def gate_failures(
    comparisons: Sequence[dict[str, Any]], differing: int | None, non_finite: int | None
) -> list[str]:
    """Every gate is written `not (x >= limit)`, so a NaN fails it."""
    failures = []
    if len(comparisons) != RUNS:
        failures.append(f"{len(comparisons)} of {RUNS} runs finished")
    if differing != 0:
        failures.append(f"the runs were not identical: {differing} differing pixels")
    if non_finite != 0:
        failures.append(f"non-finite output values: {non_finite}")
    for run, comparison in enumerate(comparisons):
        for scenario in admission.SCENARIOS:
            for name in admission.SEEDS:
                where = f"run {run + 1}, {scenario}, {name}"
                one = comparison.get(scenario, {}).get(name)
                if one is None:
                    failures.append(f"{where}: never compared")
                    continue
                truth, agreed = one["truth_iou"], one["server_agreement"]
                if len(truth) != admission.FRAMES or None in truth or None in agreed:
                    failures.append(f"{where}: not every frame was answered")
                    continue
                if scenario == "motion":
                    mean, lowest = float(np.mean(truth)), float(np.min(truth))
                    if not mean >= admission.MEAN_IOU:
                        failures.append(f"{where}: mean IoU {mean:.4f} < {admission.MEAN_IOU}")
                    if not lowest >= admission.MIN_IOU:
                        failures.append(f"{where}: a frame IoU {lowest:.4f} < {admission.MIN_IOU}")
                mean = float(np.mean(agreed))
                if not mean >= admission.PARITY_IOU:
                    failures.append(
                        f"{where}: mean server agreement {mean:.4f} < {admission.PARITY_IOU}"
                    )
                seeded = agreed[one["seed_frame"]]
                if not seeded >= admission.PARITY_IOU:
                    failures.append(
                        f"{where}: seeded-frame agreement {seeded:.4f} < {admission.PARITY_IOU}"
                    )
    return failures


def summary(comparison: dict[str, Any]) -> dict[str, Any]:
    """Means and lowest frames, and agreement again without the frames both left empty."""

    def of(values: list[float | None]) -> dict[str, float | None]:
        if None in values or not values:
            return {"mean": None, "lowest": None}
        return {"mean": round(float(np.mean(values)), 4), "lowest": round(float(np.min(values)), 4)}

    return {
        scenario: {
            name: {
                **{
                    key: of(one[key])
                    for key in ("truth_iou", "server_agreement", "server_mask_iou")
                },
                "both_empty_frames": len(one["both_empty_frames"]),
                "server_agreement_not_empty": of(
                    [
                        v
                        for at, v in enumerate(one["server_agreement"])
                        if at not in one["both_empty_frames"]
                    ]
                ),
            }
            for name, one in objects.items()
        }
        for scenario, objects in comparison.items()
    }


def verified_graphs(model_dir: Path) -> dict[str, Any]:
    """The build report, refused unless it describes these graphs and they passed parity."""
    path = model_dir / "build-report.json"
    if not path.exists():
        raise SystemExit(f"{path} is missing -- run export.py and parity.py first")
    report: dict[str, Any] = json.loads(path.read_text())
    if report.get("parity", {}).get("status") != "pass":
        raise SystemExit("these graphs have not passed parity.py")
    if report["artifacts"] != export_module.artifact_hashes(model_dir):
        raise SystemExit(f"{model_dir} holds graphs its build-report.json does not describe")
    return report


def write_clip(clips: Mapping[str, tuple[list[bytes], dict[str, list[Any]]]], data: Path) -> None:
    scenarios: dict[str, Any] = {}
    for scenario, (frames, truth) in clips.items():
        folder = data / scenario
        folder.mkdir(parents=True)
        for at, content in enumerate(frames):
            (folder / f"{at}.png").write_bytes(content)
        scenarios[scenario] = {}
        for name, (shape, frame, kind) in admission.SEEDS.items():
            seed: dict[str, Any] = {"frame": frame, "kind": kind}
            if kind == "box":
                seed["box"] = admission.box_of(truth[shape][frame])
            else:
                mask = truth[shape][frame].astype(np.uint8)
                (folder / f"{name}.mask.bin").write_bytes(mask.tobytes())
            scenarios[scenario][name] = seed
    size = {"width": admission.WIDTH, "height": admission.HEIGHT}
    clip = {"scenarios": scenarios, "size": size, "frames": admission.FRAMES}
    (data / "clip.json").write_text(json.dumps(clip))


def server_masks(
    provider: Any, frames: list[bytes], truth: dict[str, list[Any]]
) -> dict[str, list[np.ndarray | None]]:
    """The shipped driver's answer for every object and frame, box seeds as masks too."""
    from visionset.inference import sam_video
    from visionset.inference.sequence import propagate_sequence

    asked, objects = admission.request(frames, truth)
    names = {object_id: name for name, object_id in objects.items()}
    masks: dict[str, list[np.ndarray | None]] = {
        name: [None] * admission.FRAMES for name in admission.SEEDS
    }
    now: list[str] = []
    carry, region = sam_video.Sam2VideoSession._carry, sam_video._region

    def named_carry(self: Any, held: Any, object_id: Any, *rest: Any) -> Any:
        now[:] = [names[object_id]]
        yield from carry(self, held, object_id, *rest)

    def kept_region(held: Any, output: Any, frame: Any, **asked_as: Any) -> Any:
        lifted = held.processor.post_process_masks(
            [output.pred_masks], original_sizes=[[frame.height, frame.width]], binarize=False
        )[0]
        mask = (lifted.reshape(frame.height, frame.width) > 0).cpu().numpy()
        masks[now[0]][frame.occurrence.position] = mask
        return region(held, output, frame, **asked_as)

    sam_video.Sam2VideoSession._carry = named_carry  # type: ignore[method-assign]
    sam_video._region = kept_region
    try:
        answers = list(propagate_sequence(provider, asked))
    finally:
        sam_video.Sam2VideoSession._carry = carry  # type: ignore[method-assign]
        sam_video._region = region

    for at, answer in enumerate(answers):
        given = {names[one.object_id]: one.region.geometry for one in answer.regions}
        for name, (_, _, kind) in admission.SEEDS.items():
            mask = masks[name][at]
            if mask is None or answer_of(mask, kind) != given.get(name):
                raise RuntimeError(f"the kept mask is not the driver's answer: {name}, frame {at}")
    return masks


def server_pixels(provider: Any, frames: list[bytes]) -> list[np.ndarray]:
    """Each frame as the driver's own processor hands it to the model."""
    from PIL import Image

    processor = provider._load_video()[0]
    pixels = []
    for content in frames:
        image = Image.open(BytesIO(content)).convert("RGB")
        resized = processor.video_processor(videos=[image], device="cpu", return_tensors="pt")
        pixels.append(resized.pixel_values_videos[0][0][None].numpy())
    return pixels


def python_loop_logits(model_dir: Path, pixels: list[np.ndarray], mask: np.ndarray) -> np.ndarray:
    """`host_loop.py` on ONNX Runtime Python: what the port should reproduce."""
    import onnxruntime
    import torch

    graphs = {graph.name: graph for graph in export_module.GRAPHS}
    sessions = {
        name: onnxruntime.InferenceSession(
            str(model_dir / graph.filename), providers=["CPUExecutionProvider"]
        )
        for name, graph in graphs.items()
    }

    def run(name: str, *inputs: np.ndarray) -> list[np.ndarray]:
        feeds = {t.name: value for t, value in zip(graphs[name].inputs, inputs, strict=True)}
        outputs: list[np.ndarray] = sessions[name].run(None, feeds)
        return outputs

    lifted = torch.nn.functional.interpolate(
        torch.from_numpy(mask)[None, None].float(),
        size=(1024, 1024),
        mode="bilinear",
        align_corners=False,
        antialias=True,
    )
    seed = host_loop.Seed(mask=(lifted[0, 0] >= 0.5).numpy())
    results = host_loop.track(run, pixels, seed, 0)
    return np.stack([results[at].low_res_mask[0, 0] for at in range(len(pixels))])


def read_run(folder: Path) -> tuple[Masks, dict[str, dict[str, list[np.ndarray | None]]]]:
    """What the page saved for one run: masks at the frame's size, and the 256 px logits."""

    def read(path: Path, dtype: Any, shape: tuple[int, int]) -> np.ndarray | None:
        if not path.exists():
            return None
        values = np.frombuffer(path.read_bytes(), dtype=dtype)
        if values.size != shape[0] * shape[1]:
            raise RuntimeError(f"{path.name} holds {values.size} values, not {shape}")
        return values.reshape(shape)

    masks: dict[str, dict[str, list[np.ndarray | None]]] = {}
    logits: dict[str, dict[str, list[np.ndarray | None]]] = {}
    for scenario in admission.SCENARIOS:
        masks[scenario], logits[scenario] = {}, {}
        for name in admission.SEEDS:
            at = folder / scenario / name
            size = (admission.HEIGHT, admission.WIDTH)
            frames = range(admission.FRAMES)
            stored = [read(at / f"{t}.mask.bin", np.uint8, size) for t in frames]
            masks[scenario][name] = [None if m is None else m.astype(bool) for m in stored]
            logits[scenario][name] = [
                read(at / f"{t}.logits.bin", np.float32, (256, 256)) for t in frames
            ]
    return masks, logits


def lift_differing_pixels(masks: Masks, logits: Masks) -> int:
    """How many mask pixels differ from the page's own logits lifted as the driver lifts them."""
    import torch

    total = 0
    size = (admission.HEIGHT, admission.WIDTH)
    for scenario, objects in masks.items():
        for name, frames in objects.items():
            for mask, low in zip(frames, logits[scenario][name], strict=True):
                if mask is None or low is None:
                    continue
                lifted = torch.nn.functional.interpolate(
                    torch.from_numpy(low.copy())[None, None], size, mode="bilinear"
                )
                total += int((mask != (lifted[0, 0] > 0).numpy()).sum())
    return total


def latency(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Median milliseconds per graph, and memory attention's by the size of the bank."""
    graphs: dict[str, list[float]] = {}
    banks: dict[tuple[int, int], list[float]] = {}
    for step in steps:
        for name, spent in step["ms"].items():
            graphs.setdefault(name, []).append(spent)
        if "memory_attention" in step["ms"]:
            bank = (step["memories"], step["pointers"])
            banks.setdefault(bank, []).append(step["ms"]["memory_attention"])
    return {
        "median_ms": {name: round(median(values), 1) for name, values in graphs.items()},
        "memory_attention_by_bank": [
            {
                "memories": memories,
                "pointers": pointers,
                "first_ms": round(values[0], 1),
                "median_ms_after_first": (
                    round(median(values[1:]), 1) if len(values) > 1 else None
                ),
            }
            for (memories, pointers), values in sorted(banks.items())
        ],
    }


def measure(
    provider: str,
    args: argparse.Namespace,
    model_dir: Path,
    data: Path,
    out: Path,
    server: Masks,
    truth: Mapping[str, Mapping[str, Any]],
    control: np.ndarray,
    pixels: np.ndarray,
) -> dict[str, Any]:
    out.mkdir()
    command = ["node", str(Path(__file__).with_name("quality_run.mjs"))]
    command += ["--scratch", str(args.scratch), "--graphs", str(model_dir), "--data", str(data)]
    command += ["--out", str(out), "--provider", provider, "--runs", str(RUNS)]
    if args.threads:
        command += ["--threads", str(args.threads)]
    done = subprocess.run(command, check=False)
    if done.returncode != 0 or not (out / "page.json").exists():
        failure = f"the browser run did not finish (exit {done.returncode})"
        return {"verdict": "incomplete", "gate_failures": [failure]}

    page = json.loads((out / "page.json").read_text())
    runs = [read_run(out / str(run)) for run in range(RUNS)]
    masks = [one[0] for one in runs]
    finished = masks[: len(page["runs"])]
    comparisons = [compare(one, server, truth) for one in finished]
    differing = differing_pixels(masks[0], masks[1])
    non_finite = sum(one["nonFinite"] for one in page["runs"]) if page["runs"] else None
    failures = gate_failures(comparisons, differing, non_finite)
    if page["error"]:
        failures.insert(0, f"the browser reported: {page['error']}")

    record: dict[str, Any] = {
        "verdict": "no-go" if failures else "go",
        "gate_failures": failures,
        "environment": page["environment"],
        "summary": [summary(one) for one in comparisons],
        "per_frame": comparisons,
        "pixels_differing_between_runs": differing,
        "non_finite_values": non_finite,
        "lift_differing_pixels": lift_differing_pixels(*runs[0]),
        "latency": [latency(one["steps"]) for one in page["runs"]],
        "create_ms": [one["createMs"] for one in page["runs"]],
        "steps": [one["steps"] for one in page["runs"]],
    }
    stored = out / "0" / CONTROL[0] / "pixels.bin"
    if stored.exists():
        ours = np.frombuffer(stored.read_bytes(), dtype=np.float32).reshape(pixels.shape)
        record["preprocess_max_abs_diff"] = float(np.abs(ours - pixels).max())
    ported = runs[0][1][CONTROL[0]][CONTROL[1]]
    answered = [one for one in ported if one is not None]
    if len(answered) == admission.FRAMES:
        theirs = np.stack(answered)
        record["against_python_loop"] = {
            "case": " ".join(CONTROL),
            "max_abs_logit_diff": float(np.abs(theirs - control).max()),
            "differing_mask_pixels": int(((theirs > 0) != (control > 0)).sum()),
            "lowest_frame_iou": min(
                mask_iou(a > 0, b > 0) for a, b in zip(theirs, control, strict=True)
            ),
        }
    return record


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--provider", action="append", choices=PROVIDERS)
    parser.add_argument("--device", default="cuda:0", help="the server driver's device")
    parser.add_argument("--threads", type=int, help="WebAssembly threads")
    parser.add_argument("--artifacts-dir", type=Path, default=export_module.DEFAULT_ARTIFACTS_DIR)
    args = parser.parse_args()
    args.scratch = args.scratch.resolve()
    if args.scratch.is_relative_to(REPO_ROOT):
        raise SystemExit("--scratch must be outside the repository")
    model_dir = args.artifacts_dir.resolve() / export_module.MODEL_ID
    build = verified_graphs(model_dir)

    import torch
    import transformers

    from visionset.inference.sam_video import SEQUENCE_ADMITTED, LocalSam2VideoProvider

    revision = admission.MODELS[SERVER_MODEL]
    driver = LocalSam2VideoProvider(
        SERVER_MODEL,
        revision,
        family="sam2_video",
        device=args.device,
        precision=None,
        runtimes=SEQUENCE_ADMITTED[(SERVER_MODEL, revision)],
    )
    clips = {name: admission.fixture(name == "occluder") for name in admission.SCENARIOS}
    truth = {name: clip[1] for name, clip in clips.items()}
    server = {name: server_masks(driver, *clip) for name, clip in clips.items()}
    pixels = server_pixels(driver, clips[CONTROL[0]][0])
    shape, _, _ = admission.SEEDS[CONTROL[1]]
    control = python_loop_logits(model_dir, pixels, truth[CONTROL[0]][shape][0])

    report: dict[str, Any] = {
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "gates": {
            "mean_iou": admission.MEAN_IOU,
            "min_iou": admission.MIN_IOU,
            "parity_iou": admission.PARITY_IOU,
        },
        "graphs": build["artifacts"],
        "server": {
            "model_id": SERVER_MODEL,
            "revision": revision,
            "device": args.device,
            "device_name": (
                torch.cuda.get_device_name(args.device)
                if args.device.startswith("cuda")
                else platform.processor()
            ),
            "torch": torch.__version__,
            "transformers": transformers.__version__,
            "summary": summary(compare(server, server, truth)),
        },
        "providers": {},
    }
    with tempfile.TemporaryDirectory(dir=args.scratch) as kept:
        data = Path(kept) / "data"
        write_clip(clips, data)
        for provider in args.provider or PROVIDERS:
            record = measure(
                provider,
                args,
                model_dir,
                data,
                Path(kept) / provider,
                server,
                truth,
                control,
                pixels[0],
            )
            report["providers"][provider] = record
            args.out.write_text(json.dumps(report, indent=2) + "\n")
            print(f"{provider}: {record['verdict']}")
            for failure in record["gate_failures"]:
                print(f"  GATE FAILURE: {failure}")
    return int(any(one["verdict"] != "go" for one in report["providers"].values()))


if __name__ == "__main__":
    sys.exit(main())
