"""The GPU development image's base tag stays on the torch and CUDA versions uv.lock resolves."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GPU_DOCKERFILE = ROOT / "docker" / "api-gpu.Dockerfile"
LOCK = ROOT / "uv.lock"

_TORCH_IMAGE = re.compile(r"^ARG TORCH_IMAGE=pytorch/pytorch:(\S+)\s*$", re.MULTILINE)
_TAG = re.compile(r"^(?P<torch>\d+\.\d+\.\d+)-cuda(?P<cuda>\d+\.\d+)-cudnn\d+-runtime$")


def _locked_version(packages: list[dict], name: str) -> str:
    versions = [package["version"] for package in packages if package["name"] == name]
    assert len(versions) == 1, f"expected one {name} package in {LOCK}"
    return versions[0]


def test_the_gpu_base_image_matches_the_locked_torch_and_cuda() -> None:
    images = _TORCH_IMAGE.findall(GPU_DOCKERFILE.read_text(encoding="utf-8"))
    assert len(images) == 1, f"expected one ARG TORCH_IMAGE=pytorch/pytorch:<tag> in {GPU_DOCKERFILE}"
    tag = _TAG.match(images[0])
    assert tag is not None, (
        f"{GPU_DOCKERFILE} pins pytorch/pytorch:{images[0]}, which is not of the form "
        "<torch>-cuda<cuda>-cudnn<N>-runtime"
    )

    packages = tomllib.loads(LOCK.read_text(encoding="utf-8"))["package"]
    locked_torch = _locked_version(packages, "torch")
    locked_cuda = ".".join(_locked_version(packages, "cuda-toolkit").split(".")[:2])

    assert tag["torch"] == locked_torch and tag["cuda"] == locked_cuda, (
        f"docker/api-gpu.Dockerfile pins the base image to torch {tag['torch']} / CUDA "
        f"{tag['cuda']}, but uv.lock resolves torch {locked_torch} / cuda-toolkit "
        f"{locked_cuda}. Set TORCH_IMAGE to pytorch/pytorch:{locked_torch}-cuda{locked_cuda}"
        "-cudnn9-runtime (or move the lock through scripts/cooldown.sh) so the GPU image "
        "builds against the same torch the lock installs."
    )
