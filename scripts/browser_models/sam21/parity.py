"""Do the exported SAM 2.1 graphs compute what upstream computes, over a sequence?

Two comparisons, both gated, on the clip in `fixture.py`:

1. **Per graph.** Each graph under Python ONNX Runtime against its `wrapper.py` module run
   eagerly on the same inputs, which are the real activations of the tracking loop. This isolates
   the export step.
2. **Chained.** The whole loop on ONNX Runtime against upstream's own `SAM2Base.track_step`, on a
   model `wrapper.py` never touched. Each side carries its own memory from frame to frame, so a
   wrong slot, offset or rewrite accumulates instead of cancelling out.

The logit gate is the one that discriminates. A bank with its spatial axes swapped can still
score a frame IoU above 0.99 here while moving the logits by more than 20.

Run after `export.py`. Updates `build-report.json`, and writes `reference.json` only when every
gate passes; any other run removes it. A failing one prints each `GATE FAILURE` and exits 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.browser_models.sam21 import export as export_module  # noqa: E402
from scripts.browser_models.sam21 import fixture, host_loop  # noqa: E402
from scripts.browser_models.sam21.host_loop import FrameResult, Seed  # noqa: E402

# Largest absolute difference per output. One CPU measured each at least 9 times lower.
GRAPH_TOLERANCES: dict[str, dict[str, float]] = {
    "vision_encoder": {
        "image_embeddings": 1e-4,
        "image_embeddings_no_memory": 1e-4,
        "high_res_features_0": 1e-4,
        "high_res_features_1": 1e-4,
    },
    "mask_prompt": {"mask_prompt": 1e-5, "low_res_mask": 1e-5},
    "mask_decoder": {
        "low_res_mask": 2e-3,
        "iou_prediction": 5e-5,
        "object_pointer": 1e-4,
        "object_score_logits": 2e-4,
    },
    "memory_encoder": {"memory_features": 5e-4},
    "memory_attention": {"conditioned_embeddings": 1e-4},
}

SEQUENCE_TOLERANCES: dict[str, float] = {
    "low_res_mask": 0.05,
    "object_pointer": 5e-3,
    "object_score_logits": 1e-2,
    "memory_features": 1e-2,
}
FRAME_IOU_MINIMUM = 0.99
# At this size the IoU gate allows about ten differing pixels; far below it, one or two.
MASK_PIXELS_MINIMUM = 1000


@dataclass(frozen=True)
class Case:
    name: str
    seed: Seed
    seed_frame: int
    reverse: bool = False
    leaves: bool = False  # the object is gone from `fixture.ABSENT_FRAMES`


def build_cases(clip: list[fixture.Frame]) -> tuple[Case, ...]:
    first, last = clip[0].mask, clip[-1].mask
    ys, xs = np.nonzero(first)
    box = ((float(xs.min()), float(ys.min())), (float(xs.max()), float(ys.max())))
    return (
        Case("mask, forward", Seed(mask=first), 0),
        Case("box, forward", Seed(points=box, labels=(2, 3)), 0),
        Case("one point, forward", Seed(points=((200, 350),), labels=(1,)), 0),
        Case(
            "positive and negative point, forward",
            Seed(points=((200, 350), (800, 700)), labels=(1, 0)),
            0,
        ),
        Case("mask, backward", Seed(mask=last), len(clip) - 1, reverse=True),
        Case("object leaves and returns", Seed(points=((200, 350),), labels=(1,)), 0, leaves=True),
    )


def max_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape:
        raise AssertionError(f"shapes differ: {a.shape} and {b.shape}")
    return float(np.abs(a - b).max())


def mask_iou(a: np.ndarray, b: np.ndarray) -> float:
    """IoU of two logit maps cut at 0. Two empty masks score 0: nothing was compared."""
    a_lit, b_lit = a > 0, b > 0
    union = np.logical_or(a_lit, b_lit).sum()
    return float(np.logical_and(a_lit, b_lit).sum() / union) if union else 0.0


def absent_frames(results: dict[int, FrameResult]) -> list[int]:
    return [f for f, result in results.items() if not result.object_score_logits[0, 0] > 0]


def compare_sequences(
    expected: dict[int, FrameResult], actual: dict[int, FrameResult]
) -> dict[str, Any]:
    if list(expected) != list(actual):
        raise AssertionError(f"frames differ: {list(expected)} and {list(actual)}")
    pairs = [(expected[frame], actual[frame]) for frame in expected]
    absent = absent_frames(expected), absent_frames(actual)
    # An absent object has logits to compare but no mask to overlap.
    present = [pair for frame, pair in zip(expected, pairs, strict=True) if frame not in absent[0]]
    return {
        "frames": len(pairs),
        "max_abs_diff": {
            # np.max, not max(): a NaN must reach the gate.
            name: float(
                np.max([max_abs_diff(getattr(e, name), getattr(a, name)) for e, a in pairs])
            )
            for name in SEQUENCE_TOLERANCES
        },
        "lowest_frame_iou": min(
            (mask_iou(e.low_res_mask, a.low_res_mask) for e, a in present), default=0.0
        ),
        "differing_pixels": sum(
            int(((e.low_res_mask > 0) != (a.low_res_mask > 0)).sum()) for e, a in pairs
        ),
        "fewest_lit_pixels": min((int((a.low_res_mask > 0).sum()) for _, a in present), default=0),
        "absent_frames_upstream": absent[0],
        "absent_frames": absent[1],
    }


# Every gate is written `not (x <= limit)`, so a NaN fails it.


def graph_gate_failures(worst: dict[str, dict[str, float]]) -> list[str]:
    failures = []
    for graph, tolerances in GRAPH_TOLERANCES.items():
        for output, tolerance in tolerances.items():
            diff = worst.get(graph, {}).get(output)
            if diff is None:
                failures.append(f"{graph} {output}: never compared")
            elif not diff <= tolerance:
                failures.append(f"{graph} {output}: max|diff| {diff:.3e} > {tolerance:.0e}")
    return failures


def sequence_gate_failures(
    name: str, comparison: dict[str, Any], expected_absent: Sequence[int] = ()
) -> list[str]:
    failures = []
    for output, tolerance in SEQUENCE_TOLERANCES.items():
        diff = comparison["max_abs_diff"][output]
        if not diff <= tolerance:
            failures.append(f"{name}: {output} max|diff| {diff:.3e} > {tolerance:.0e}")
    if not comparison["lowest_frame_iou"] >= FRAME_IOU_MINIMUM:
        failures.append(
            f"{name}: lowest frame IoU {comparison['lowest_frame_iou']:.6f} < {FRAME_IOU_MINIMUM}"
        )
    lit = comparison["fewest_lit_pixels"]
    if not lit >= MASK_PIXELS_MINIMUM:
        failures.append(f"{name}: a mask has {lit} pixels, under {MASK_PIXELS_MINIMUM}")
    for side in ("absent_frames_upstream", "absent_frames"):
        if comparison[side] != list(expected_absent):
            failures.append(f"{name}: {side} {comparison[side]}, expected {list(expected_absent)}")
    return failures


def _to_numpy(value: Any) -> np.ndarray:
    return value.detach().numpy()


class UpstreamTracker:
    """`track_step` driven the way `SAM2VideoPredictor` drives it, in float32."""

    def __init__(self, model: Any) -> None:
        self.model = model
        self._features: dict[int, Any] = {}

    def _encode(self, pixels: np.ndarray) -> Any:
        import torch

        if id(pixels) not in self._features:
            backbone = self.model.forward_image(torch.from_numpy(pixels))
            self._features[id(pixels)] = self.model._prepare_backbone_features(backbone)[1:]
        return self._features[id(pixels)]

    def track(self, case: Case, pixels: list[np.ndarray]) -> dict[int, FrameResult]:
        import torch

        with torch.no_grad():
            return self._track(case, pixels)

    def _track(self, case: Case, pixels: list[np.ndarray]) -> dict[int, FrameResult]:
        import torch
        import torch.nn.functional as F

        history: dict[str, dict[int, Any]] = {
            "cond_frame_outputs": {},
            "non_cond_frame_outputs": {},
        }
        results = {}
        for frame in host_loop.tracking_order(case.seed_frame, len(pixels), case.reverse):
            features, positions, sizes = self._encode(pixels[frame])
            seeded = frame == case.seed_frame
            points = mask = None
            if seeded and case.seed.mask is not None:
                mask = torch.from_numpy(case.seed.mask_input())
            elif seeded:
                coords, labels = case.seed.point_inputs()
                points = {
                    "point_coords": torch.from_numpy(coords),
                    "point_labels": torch.from_numpy(labels).int(),
                }
            out = self.model.track_step(
                frame,
                seeded,
                features,
                positions,
                sizes,
                points,
                mask,
                history,
                len(pixels),
                track_in_reverse=case.reverse,
                run_mem_encoder=not seeded,
            )
            if seeded:
                # `propagate_in_video_preflight` encodes a seed from its 256 px mask.
                high_res = F.interpolate(
                    out["pred_masks"], size=(1024, 1024), mode="bilinear", align_corners=False
                )
                out["maskmem_features"], out["maskmem_pos_enc"] = self.model._encode_new_memory(
                    features, sizes, high_res, out["object_score_logits"], True
                )
            history["cond_frame_outputs" if seeded else "non_cond_frame_outputs"][frame] = out
            results[frame] = FrameResult(
                low_res_mask=_to_numpy(out["pred_masks"]),
                object_pointer=_to_numpy(out["obj_ptr"]),
                object_score_logits=_to_numpy(out["object_score_logits"]),
                memory_features=_to_numpy(out["maskmem_features"]),
            )
        return results


class GraphRunner:
    """Runs a graph on ONNX Runtime, and its eager module on the same inputs to compare them."""

    def __init__(self, artifacts_dir: Path, modules: dict[str, Any]) -> None:
        import onnxruntime

        self.graphs = {graph.name: graph for graph in export_module.GRAPHS}
        self.modules = modules
        self.sessions = {
            name: onnxruntime.InferenceSession(
                str(artifacts_dir / graph.filename), providers=["CPUExecutionProvider"]
            )
            for name, graph in self.graphs.items()
        }
        self.worst: dict[str, dict[str, float]] = {name: {} for name in self.graphs}
        self._encoded: dict[int, list[np.ndarray]] = {}

    def __call__(self, name: str, *inputs: np.ndarray) -> list[np.ndarray]:
        # The cases share the clip's frame arrays, so each frame is encoded once.
        if name == "vision_encoder":
            key = id(inputs[0])
            if key not in self._encoded:
                self._encoded[key] = self._run(name, *inputs)
            return self._encoded[key]
        return self._run(name, *inputs)

    def _run(self, name: str, *inputs: np.ndarray) -> list[np.ndarray]:
        import torch

        graph = self.graphs[name]
        feeds = {t.name: value for t, value in zip(graph.inputs, inputs, strict=True)}
        outputs = self.sessions[name].run(None, feeds)
        with torch.no_grad():
            eager = self.modules[name](*(torch.from_numpy(value) for value in inputs))
        eager = eager if isinstance(eager, tuple) else (eager,)
        for tensor, expected, actual in zip(graph.outputs, eager, outputs, strict=True):
            diff = max_abs_diff(_to_numpy(expected), actual)
            previous = self.worst[name].get(tensor.name, 0.0)
            self.worst[name][tensor.name] = float(np.maximum(previous, diff))
        return outputs


def _reference_frames(results: dict[int, FrameResult]) -> list[dict[str, Any]]:
    return [
        {
            "frame": frame,
            "mask_sha256": hashlib.sha256(
                (result.low_res_mask > 0).astype(np.uint8).tobytes()
            ).hexdigest(),
            "lit_pixels": int((result.low_res_mask > 0).sum()),
            "object_score": float(result.object_score_logits[0, 0]),
        }
        for frame, result in results.items()
    ]


def run_parity(artifacts_dir: Path, log: Callable[[str], None] = print) -> dict[str, Any]:
    model_dir = artifacts_dir / export_module.MODEL_ID
    _, checkpoint_path = export_module.ensure_sources(artifacts_dir)

    clip, leaving = fixture.clips()
    pixels = [host_loop.preprocess(frame.image) for frame in clip]
    # Every array lives as long as this call, so both runners may key what they encode by identity.
    leaving_pixels = [
        shared if frame is original else host_loop.preprocess(frame.image)
        for shared, original, frame in zip(pixels, clip, leaving, strict=True)
    ]
    upstream = UpstreamTracker(export_module.build_model(checkpoint_path))
    run = GraphRunner(
        model_dir, export_module.build_modules(export_module.build_model(checkpoint_path))
    )

    cases, reference_cases, failures = [], [], []
    for case in build_cases(clip):
        start = time.time()
        frames = leaving_pixels if case.leaves else pixels
        actual = host_loop.track(run, frames, case.seed, case.seed_frame, case.reverse)
        comparison = compare_sequences(upstream.track(case, frames), actual)
        failures += sequence_gate_failures(
            case.name, comparison, fixture.ABSENT_FRAMES if case.leaves else ()
        )
        cases.append({"name": case.name, **comparison})
        reference_cases.append({"name": case.name, "frames": _reference_frames(actual)})
        diffs = " ".join(f"{k}={v:.1e}" for k, v in comparison["max_abs_diff"].items())
        log(
            f"[{case.name}] {diffs} | lowest frame IoU={comparison['lowest_frame_iou']:.6f} "
            f"differing px={comparison['differing_pixels']} smallest mask="
            f"{comparison['fewest_lit_pixels']} absent={comparison['absent_frames']} "
            f"({time.time() - start:.0f}s)"
        )

    for graph, outputs in run.worst.items():
        for output, diff in outputs.items():
            gate = GRAPH_TOLERANCES[graph][output]
            log(f"  {graph} {output}: max|diff|={diff:.1e} (gate {gate:.0e})")
    failures = graph_gate_failures(run.worst) + failures
    return {
        "clip_sha256": fixture.CLIP_SHA256,
        "graphs": run.worst,
        "cases": cases,
        "reference_cases": reference_cases,
        "gate_failures": failures,
    }


def _update_report(model_dir: Path, parity: dict[str, Any]) -> None:
    report_path = model_dir / "build-report.json"
    report = json.loads(report_path.read_text())
    report["parity"] = parity
    report_path.write_text(json.dumps(report, indent=2) + "\n")


def withdraw_results(model_dir: Path) -> None:
    """Drop the last verdict first, so a run that raises does not leave an old pass standing."""
    (model_dir / "reference.json").unlink(missing_ok=True)
    _update_report(model_dir, {"status": "incomplete"})


def write_results(model_dir: Path, result: dict[str, Any]) -> str:
    """Record the verdict. Only a passing run leaves a `reference.json` behind."""
    status = "fail" if result["gate_failures"] else "pass"
    measured_at = datetime.now(UTC).isoformat()

    if status == "pass":
        reference = {
            "model_id": export_module.MODEL_ID,
            "generated_at": measured_at,
            "clip_sha256": result["clip_sha256"],
            "mask_threshold": 0,
            "cases": result["reference_cases"],
        }
        (model_dir / "reference.json").write_text(json.dumps(reference, indent=2) + "\n")

    parity = {
        "status": status,
        "measured_at": measured_at,
        "clip_sha256": result["clip_sha256"],
        "gates": {
            "graph_max_abs_diff": GRAPH_TOLERANCES,
            "sequence_max_abs_diff": SEQUENCE_TOLERANCES,
            "frame_iou_minimum": FRAME_IOU_MINIMUM,
            "mask_pixels_minimum": MASK_PIXELS_MINIMUM,
        },
        "gate_failures": result["gate_failures"],
        "graphs": result["graphs"],
        "cases": result["cases"],
    }
    _update_report(model_dir, parity)
    return status


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=export_module.DEFAULT_ARTIFACTS_DIR,
        help="the directory export.py wrote into",
    )
    artifacts_dir: Path = parser.parse_args().artifacts_dir.resolve()
    model_dir = artifacts_dir / export_module.MODEL_ID
    for name in [*(graph.filename for graph in export_module.GRAPHS), "build-report.json"]:
        if not (model_dir / name).exists():
            raise SystemExit(
                f"{model_dir / name} is missing -- run "
                "`uv run python scripts/browser_models/sam21/export.py` first"
            )
    report = json.loads((model_dir / "build-report.json").read_text())
    if report["artifacts"] != export_module.artifact_hashes(model_dir):
        raise SystemExit(f"{model_dir} holds graphs its build-report.json does not describe")
    export_module.hide_cuda()
    withdraw_results(model_dir)

    start = time.time()
    result = run_parity(artifacts_dir)
    status = write_results(model_dir, result)

    print(f"\nparity status: {status}  ({time.time() - start:.0f}s)")
    for failure in result["gate_failures"]:
        print(f"  GATE FAILURE: {failure}")
    if status == "fail":
        print("reference.json was not written, and any earlier one was removed.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
