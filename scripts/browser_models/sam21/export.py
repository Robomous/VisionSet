"""Export SAM 2.1 Hiera-Tiny to the five ONNX graphs a browser tracking loop would run.

Reproduces `frontend/browser-inference/model-artifacts/sam2.1-hiera-tiny/*.onnx` from the
upstream checkpoint, `facebookresearch/sam2` at the revision pinned below. Every step fails the
build rather than warning:

  1. fetch (or reuse) the pinned upstream source and verify the checked-out revision
  2. fetch (or reuse) the checkpoint, and verify its size and SHA-256 before `torch.load`. The
     URL names no revision, so the hash is the pin
  3. build the model on the CPU, through upstream's own strict, `weights_only` loader
  4. export each module in `wrapper.py` with the TorchScript tracer at opset 17
  5. assert every graph's names, dtypes, shapes, opset and size ceiling, then run each one under
     ONNX Runtime, at two or more sizes where it has dynamic axes
  6. write LICENSE, PROVENANCE.md and build-report.json beside the graphs

The output directory is replaced as a whole and only once every assertion has passed.

    uv sync --locked --group browser-models
    uv run python scripts/browser_models/sam21/export.py
    uv run python scripts/browser_models/sam21/parity.py

`README.md` in this directory is the contract: what each graph takes and what the host must do.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Package-qualified, never `import wrapper`: EfficientSAM's exporter has modules of the same names.
from scripts.browser_models.efficientsam import export as shared  # noqa: E402

DEFAULT_ARTIFACTS_DIR = shared.DEFAULT_ARTIFACTS_DIR
MODEL_ID = "sam2.1-hiera-tiny"

UPSTREAM_REPOSITORY = "https://github.com/facebookresearch/sam2.git"
UPSTREAM_REVISION = "2b90b9f5ceec907a1c18123530e92e794ad901a4"
UPSTREAM_REVISION_DATE = "2024-12-16"
UPSTREAM_CONFIG = "configs/sam2.1/sam2.1_hiera_t.yaml"
CHECKPOINT_URL = "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_tiny.pt"
CHECKPOINT_SIZE_BYTES = 156_008_466
CHECKPOINT_SHA256 = "7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69"
LICENSE_EVIDENCE = (
    "Apache-2.0 for code and checkpoints: LICENSE at the upstream tree root, and the README's "
    "License section names the SAM 2 model checkpoints under it. LICENSE_cctorch covers an "
    "optional CUDA extension that is neither built nor used here."
)

OPSET_VERSION = shared.OPSET_VERSION
SOURCE_FILES = ("export.py", "wrapper.py", "host_loop.py", "fixture.py", "parity.py")

FLOAT32 = 1  # onnx.TensorProto.FLOAT
INT64 = 7  # onnx.TensorProto.INT64


@dataclass(frozen=True)
class Tensor:
    """One graph input or output. A string in `dims` names a dynamic axis."""

    name: str
    dims: tuple[int | str, ...]
    dtype: int = FLOAT32

    def spec(self) -> shared.TensorSpec:
        dims = tuple(shared.DYNAMIC if isinstance(d, str) else d for d in self.dims)
        return shared.TensorSpec(self.name, self.dtype, dims)


@dataclass(frozen=True)
class Graph:
    name: str
    module: str  # the class in wrapper.py
    max_bytes: int
    inputs: tuple[Tensor, ...]
    outputs: tuple[Tensor, ...]
    # The sizes the runtime check binds the dynamic axes to; the first is also the traced one.
    sizes: tuple[dict[str, int], ...] = field(default=({},))

    @property
    def filename(self) -> str:
        return f"{self.name}.onnx"


IMAGE_EMBEDDINGS = Tensor("image_embeddings", (1, 256, 64, 64))
HIGH_RES_0 = Tensor("high_res_features_0", (1, 32, 256, 256))
HIGH_RES_1 = Tensor("high_res_features_1", (1, 64, 128, 128))
LOW_RES_MASK = Tensor("low_res_mask", (1, 1, 256, 256))
OBJECT_SCORE = Tensor("object_score_logits", (1, 1))

GRAPHS: tuple[Graph, ...] = (
    Graph(
        name="vision_encoder",
        module="VisionEncoder",
        max_bytes=140_000_000,
        inputs=(Tensor("pixel_values", (1, 3, 1024, 1024)),),
        outputs=(
            IMAGE_EMBEDDINGS,
            Tensor("image_embeddings_no_memory", (1, 256, 64, 64)),
            HIGH_RES_0,
            HIGH_RES_1,
        ),
    ),
    Graph(
        name="mask_prompt",
        module="MaskPrompt",
        max_bytes=10_000,
        inputs=(Tensor("mask", (1, 1, 1024, 1024)),),
        outputs=(Tensor("mask_prompt", (1, 1, 256, 256)), LOW_RES_MASK),
    ),
    Graph(
        name="mask_decoder",
        module="MaskDecoder",
        max_bytes=19_000_000,
        inputs=(
            IMAGE_EMBEDDINGS,
            HIGH_RES_0,
            HIGH_RES_1,
            Tensor("point_coords", (1, "num_points", 2)),
            Tensor("point_labels", (1, "num_points")),
            Tensor("mask_prompt", (1, 1, 256, 256)),
            Tensor("has_mask_prompt", (1,)),
            Tensor("multimask_output", (1,)),
        ),
        outputs=(
            LOW_RES_MASK,
            Tensor("iou_prediction", (1, 1)),
            Tensor("object_pointer", (1, 256)),
            OBJECT_SCORE,
        ),
        sizes=({"num_points": 2}, {"num_points": 1}),
    ),
    Graph(
        name="memory_encoder",
        module="MemoryEncoder",
        max_bytes=6_000_000,
        inputs=(
            IMAGE_EMBEDDINGS,
            LOW_RES_MASK,
            OBJECT_SCORE,
            Tensor("is_prompted_frame", (1,)),
        ),
        outputs=(Tensor("memory_features", (1, 64, 64, 64)),),
    ),
    Graph(
        name="memory_attention",
        module="MemoryAttention",
        max_bytes=35_000_000,
        inputs=(
            IMAGE_EMBEDDINGS,
            Tensor("memory_features", ("num_memories", 64, 64, 64)),
            Tensor("memory_slots", ("num_memories",), INT64),
            Tensor("object_pointers", ("num_pointers", 256)),
            Tensor("object_pointer_offsets", ("num_pointers",)),
        ),
        outputs=(Tensor("conditioned_embeddings", (1, 256, 64, 64)),),
        sizes=(
            {"num_memories": 3, "num_pointers": 4},
            {"num_memories": 1, "num_pointers": 1},
            {"num_memories": 7, "num_pointers": 16},
        ),
    ),
)


def hide_cuda() -> None:
    """Keep upstream on the CPU. Call before `torch` is imported.

    `RoPEAttention` moves its table to CUDA whenever one is visible, whatever device the model
    was asked for.
    """
    os.environ["CUDA_VISIBLE_DEVICES"] = ""


# --- upstream checkout and checkpoint ------------------------------------------------------


def _git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.PIPE, text=True)
    return result.stdout.strip()


def _is_pinned_and_clean(upstream_dir: Path) -> bool:
    if not (upstream_dir / ".git").is_dir():
        return False
    try:
        return _git("rev-parse", "HEAD", cwd=upstream_dir) == UPSTREAM_REVISION and not _git(
            "status", "--porcelain", cwd=upstream_dir
        )
    except subprocess.CalledProcessError:
        return False


def ensure_upstream_checkout(cache_dir: Path) -> Path:
    """The `sam2/` package at the pinned revision, cloned again unless it is exactly that."""
    upstream_dir = cache_dir / "upstream"
    if _is_pinned_and_clean(upstream_dir):
        return upstream_dir

    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=".upstream.tmp-", dir=cache_dir))
    try:
        _git("clone", "--filter=blob:none", "--no-checkout", UPSTREAM_REPOSITORY, str(tmp_dir))
        _git("sparse-checkout", "set", "--cone", "sam2", cwd=tmp_dir)
        _git(
            "-c", "advice.detachedHead=false", "checkout", "--force", UPSTREAM_REVISION, cwd=tmp_dir
        )
        if not _is_pinned_and_clean(tmp_dir):
            raise RuntimeError(f"upstream checkout is not a clean {UPSTREAM_REVISION}")
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    shutil.rmtree(upstream_dir, ignore_errors=True)
    os.replace(tmp_dir, upstream_dir)
    return upstream_dir


def verify_checkpoint(checkpoint_path: Path) -> None:
    size = checkpoint_path.stat().st_size
    if size != CHECKPOINT_SIZE_BYTES:
        raise RuntimeError(
            f"checkpoint size mismatch: got {size}, expected {CHECKPOINT_SIZE_BYTES}"
        )
    with open(checkpoint_path, "rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != CHECKPOINT_SHA256:
        raise RuntimeError(
            f"checkpoint sha256 mismatch: got {digest}, expected {CHECKPOINT_SHA256}"
        )


def ensure_checkpoint(cache_dir: Path) -> Path:
    checkpoint_path = cache_dir / "checkpoints" / CHECKPOINT_URL.rsplit("/", 1)[1]
    if checkpoint_path.exists():
        try:
            verify_checkpoint(checkpoint_path)
            return checkpoint_path
        except RuntimeError:
            checkpoint_path.unlink()

    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    partial_path = checkpoint_path.with_name(checkpoint_path.name + ".part")
    try:
        shared._download(CHECKPOINT_URL, partial_path)
        verify_checkpoint(partial_path)
        os.replace(partial_path, checkpoint_path)
    except Exception:
        partial_path.unlink(missing_ok=True)
        raise
    return checkpoint_path


def ensure_sources(artifacts_dir: Path) -> tuple[Path, Path]:
    """The verified upstream checkout, put on `sys.path`, and the verified checkpoint."""
    cache_dir = artifacts_dir / ".cache" / MODEL_ID
    upstream_dir = ensure_upstream_checkout(cache_dir)
    checkpoint_path = ensure_checkpoint(cache_dir)
    if str(upstream_dir) not in sys.path:
        sys.path.insert(0, str(upstream_dir))
    return upstream_dir, checkpoint_path


def build_model(checkpoint_path: Path) -> Any:
    """Upstream's `SAM2Base`, configured as `build_sam2_video_predictor` configures it.

    That function also asks for hole filling, which is post-processing in the CUDA extension.
    """
    from sam2.build_sam import build_sam2

    return build_sam2(
        UPSTREAM_CONFIG,
        str(checkpoint_path),
        device="cpu",
        hydra_overrides_extra=["++model.binarize_mask_from_pts_for_mem_enc=true"],
    ).requires_grad_(False)


def build_modules(model: Any) -> dict[str, Any]:
    """`wrapper.py`'s modules by graph name. `model` is altered; do not reuse it as a reference."""
    from scripts.browser_models.sam21 import wrapper

    return {graph.name: getattr(wrapper, graph.module)(model).eval() for graph in GRAPHS}


# --- export and contract -------------------------------------------------------------------


def example_inputs(graph: Graph, sizes: dict[str, int]) -> dict[str, Any]:
    """Seeded random inputs of the declared shapes, in the ranges the graph is defined for."""
    import numpy as np

    rng = np.random.default_rng(1977)
    values: dict[str, Any] = {}
    for tensor in graph.inputs:
        shape = tuple(sizes[d] if isinstance(d, str) else d for d in tensor.dims)
        if tensor.name == "memory_slots":
            values[tensor.name] = np.arange(shape[0], dtype=np.int64)
        elif tensor.name == "object_pointer_offsets":
            values[tensor.name] = np.arange(shape[0], dtype=np.float32) / 15
        elif tensor.name == "point_coords":
            values[tensor.name] = rng.uniform(0, 1024, shape).astype(np.float32)
        elif tensor.name in ("mask", "point_labels", "multimask_output"):
            values[tensor.name] = (rng.standard_normal(shape) > 0).astype(np.float32)
        else:
            values[tensor.name] = rng.standard_normal(shape).astype(np.float32)
    return values


def export_graph(graph: Graph, module: Any, output_dir: Path) -> float:
    import torch

    args = tuple(torch.from_numpy(v) for v in example_inputs(graph, graph.sizes[0]).values())
    dynamic_axes = {
        tensor.name: {axis: d for axis, d in enumerate(tensor.dims) if isinstance(d, str)}
        for tensor in graph.inputs
    }
    start = time.time()
    with warnings.catch_warnings(), torch.no_grad():
        warnings.simplefilter("ignore")  # upstream's shape checks raise TracerWarnings
        torch.onnx.export(
            module,
            args,
            str(output_dir / graph.filename),
            opset_version=OPSET_VERSION,
            do_constant_folding=True,
            dynamo=False,
            input_names=[t.name for t in graph.inputs],
            output_names=[t.name for t in graph.outputs],
            dynamic_axes={name: axes for name, axes in dynamic_axes.items() if axes},
        )
    return time.time() - start


def assert_size(graph: Graph, size: int) -> None:
    if size > graph.max_bytes:
        raise AssertionError(
            f"{graph.name} is {size:,} bytes, over its {graph.max_bytes:,} ceiling -- "
            "a shared table has probably been copied into the graph at each use"
        )


def assert_contract(graph: Graph, output_dir: Path) -> None:
    import numpy as np
    import onnx
    import onnxruntime

    path = output_dir / graph.filename
    assert_size(graph, path.stat().st_size)
    shared.assert_graph_contract(
        onnx, path, graph.name, [t.spec() for t in graph.inputs], [t.spec() for t in graph.outputs]
    )
    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    for sizes in graph.sizes:
        outputs = session.run(None, example_inputs(graph, sizes))
        for tensor, value in zip(graph.outputs, outputs, strict=True):
            if value.shape != tensor.dims or not np.isfinite(value).all():
                raise AssertionError(
                    f"{graph.name} {tensor.name!r} at {sizes}: got shape {value.shape}, "
                    f"finite={bool(np.isfinite(value).all())}, expected finite {tensor.dims}"
                )


# --- reports -------------------------------------------------------------------------------


def source_sha256() -> dict[str, str]:
    return {
        name: hashlib.sha256((SCRIPT_DIR / name).read_bytes()).hexdigest() for name in SOURCE_FILES
    }


def graph_contract() -> dict[str, Any]:
    def serialize(tensor: Tensor) -> dict[str, Any]:
        dtype = {FLOAT32: "float32", INT64: "int64"}[tensor.dtype]
        return {"name": tensor.name, "dtype": dtype, "dims": list(tensor.dims)}

    return {
        graph.name: {
            "inputs": [serialize(t) for t in graph.inputs],
            "outputs": [serialize(t) for t in graph.outputs],
        }
        for graph in GRAPHS
    }


def artifact_hashes(output_dir: Path) -> dict[str, dict[str, Any]]:
    hashes = {}
    for graph in GRAPHS:
        sha256, size = shared._sha256_and_size(output_dir / graph.filename)
        hashes[graph.filename] = {"size_bytes": size, "sha256": sha256}
    return hashes


def write_provenance(output_dir: Path) -> None:
    sources = "\n".join(f"- {name}: sha256 {sha}" for name, sha in source_sha256().items())
    (output_dir / "PROVENANCE.md").write_text(f"""# Provenance

- Repository: {UPSTREAM_REPOSITORY}
- Revision: {UPSTREAM_REVISION} ({UPSTREAM_REVISION_DATE})
- Config: {UPSTREAM_CONFIG}
- Checkpoint: {CHECKPOINT_URL}
- Checkpoint SHA-256: {CHECKPOINT_SHA256}
- Checkpoint size: {CHECKPOINT_SIZE_BYTES} bytes
- License: {LICENSE_EVIDENCE}

Exported by scripts/browser_models/sam21/export.py at VisionSet commit
{shared._git_head(REPO_ROOT)}, from these sources:

{sources}
""")


def write_build_report(
    output_dir: Path, versions: dict[str, str], timings: dict[str, float]
) -> None:
    report = {
        "model_id": MODEL_ID,
        "generated_at": datetime.now(UTC).isoformat(),
        "upstream": {
            "repository": UPSTREAM_REPOSITORY,
            "revision": UPSTREAM_REVISION,
            "revision_date": UPSTREAM_REVISION_DATE,
            "config": UPSTREAM_CONFIG,
        },
        "checkpoint": {
            "url": CHECKPOINT_URL,
            "sha256": CHECKPOINT_SHA256,
            "size_bytes": CHECKPOINT_SIZE_BYTES,
        },
        "license": LICENSE_EVIDENCE,
        "exporter": {
            "visionset_commit": shared._git_head(REPO_ROOT),
            "source_sha256": source_sha256(),
            "opset": OPSET_VERSION,
        },
        "environment": versions,
        "artifacts": artifact_hashes(output_dir),
        "graph_contract": graph_contract(),
        "timing_seconds": timings,
        "parity": {"status": "not_run"},
    }
    (output_dir / "build-report.json").write_text(json.dumps(report, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=DEFAULT_ARTIFACTS_DIR,
        help="where to write; refused unless .gitignore covers it",
    )
    artifacts_dir: Path = parser.parse_args().artifacts_dir.resolve()
    shared.require_gitignored(artifacts_dir)
    hide_cuda()

    print("Fetching and verifying the pinned source and checkpoint...")
    upstream_dir, checkpoint_path = ensure_sources(artifacts_dir)

    import onnx
    import onnxruntime
    import torch

    onnxruntime_web_version = shared.onnxruntime_web_pin()
    shared.assert_runtime_alignment(onnxruntime.__version__, onnxruntime_web_version)

    modules = build_modules(build_model(checkpoint_path))

    tmp_dir = Path(tempfile.mkdtemp(prefix=f".{MODEL_ID}.tmp-", dir=artifacts_dir))
    tmp_dir.chmod(0o755)
    try:
        timings = {}
        for graph in GRAPHS:
            timings[graph.name] = export_graph(graph, modules[graph.name], tmp_dir)
            assert_contract(graph, tmp_dir)
            print(f"  {graph.filename}: exported in {timings[graph.name]:.1f}s, contract holds")

        shutil.copyfile(upstream_dir / "LICENSE", tmp_dir / "LICENSE")
        write_provenance(tmp_dir)
        write_build_report(
            tmp_dir,
            {
                "python": platform.python_version(),
                "torch": torch.__version__,
                "onnx": onnx.__version__,
                "onnxruntime": onnxruntime.__version__,
                "onnxruntime_web": onnxruntime_web_version,
            },
            timings,
        )
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    output_dir = artifacts_dir / MODEL_ID
    shared._atomic_replace_dir(output_dir, tmp_dir)

    for name, artifact in artifact_hashes(output_dir).items():
        print(f"  {name:22} {artifact['size_bytes']:>12,} bytes  sha256={artifact['sha256']}")
    print("Not vouched for yet: run scripts/browser_models/sam21/parity.py next.")


if __name__ == "__main__":
    main()
