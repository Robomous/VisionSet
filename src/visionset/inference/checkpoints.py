# usage: from visionset.inference.checkpoints import fetched, require_safetensors
"""Which files of a model repository VisionSet fetches, expects and loads.

**Safetensors weights only.** A checkpoint in a pickle-based format
(``pytorch_model.bin``, ``*.pt``, ``*.ckpt`` …) reaches ``torch.load``, whose
``weights_only`` unpickler has carried code-execution and file-read advisories
(CVE-2025-32434, CVE-2026-24747, GHSA-v32g-mr63-3j83). So a download never
fetches one, every model load passes ``use_safetensors=True``, and a revision
that publishes no safetensors weights is refused before anything is fetched.

:data:`NOT_FETCHED` is the one filter: the download's ``ignore_patterns``, the
file set that decides whether a cached snapshot is complete, the digests an
integrity check reads, and the size a download is quoted at all derive from it,
so a snapshot that also holds files of an excluded format is still complete.
A curated revision's artifact manifest (``inference.manifests``) narrows that set
to the files it lists, and lists nothing this filter excludes.
"""

from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Final

from visionset.kernel.errors import InferenceSecurityRestricted

SAFETENSORS_WEIGHTS: Final[tuple[str, ...]] = ("model.safetensors", "model.safetensors.index.json")
"""What ``from_pretrained(use_safetensors=True)`` loads weights from, at the repository root."""

NOT_FETCHED: Final[tuple[str, ...]] = (
    "*.bin",
    "*.pt",
    "*.pth",
    "*.pkl",
    "*.pickle",
    "*.ckpt",
    "*.tar",
    "*.joblib",
    "*.npy",
    "*.npz",
    "*.msgpack",
    "*.h5",
    "*.hdf5",
    "*.keras",
    "*.pb",
    "*.tflite",
    "*.onnx",
    "*.onnx_data",
    "*.onnx.data",
    "*.ot",
    "*.gguf",
    "*.mlmodel",
)
"""Weight formats other than safetensors, as ``snapshot_download`` ``ignore_patterns``."""


def fetched(path: str) -> bool:
    """Whether a download fetches that repository file, and a snapshot is expected to hold it.

    Matched case-insensitively, so it never expects a file the library's
    case-sensitive filter skipped.
    """
    name = path.replace("\\", "/").lower()
    return not any(fnmatchcase(name, pattern) for pattern in NOT_FETCHED)


def publishes_safetensors(paths: Iterable[str]) -> bool:
    return any(path in SAFETENSORS_WEIGHTS for path in paths)


def refusal(model_id: str, revision: str) -> InferenceSecurityRestricted:
    return InferenceSecurityRestricted(
        f"{model_id} at {revision} publishes no safetensors weights (model.safetensors), and "
        "VisionSet loads no other checkpoint format: pickle-based checkpoints such as "
        "pytorch_model.bin are read by torch.load, which can be made to run code or read files "
        "from a crafted file. Choose a revision or a model that publishes model.safetensors, or "
        "use an http connection to a remote inference endpoint, the in-browser model, or manual "
        "labeling.",
        details={
            "reason": "safetensors_required",
            "model": model_id,
            "revision": revision,
            "accepted": list(SAFETENSORS_WEIGHTS),
        },
    )


def require_safetensors(paths: Iterable[str], model_id: str, revision: str) -> None:
    """Refuse a revision whose listing names no safetensors weights.

    Raises:
        InferenceSecurityRestricted: none of :data:`SAFETENSORS_WEIGHTS` is listed.
    """
    if not publishes_safetensors(paths):
        raise refusal(model_id, revision)
