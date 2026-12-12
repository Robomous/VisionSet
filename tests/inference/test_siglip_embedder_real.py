"""The real SigLIP 2 checkpoint on real photographs: repeat, batch and device drift.

Opt-in: every test has an empty Hub cache of its own, and nothing here downloads. Set
``VISIONSET_REAL_WEIGHTS_CACHE`` to a Hub cache holding the curated checkpoint and
``VISIONSET_EMBEDDING_FRAMES`` to a directory of photographs; see
``scripts/verify_real_embedding.py``.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Final

import pytest
from tests.fixtures.local_inference import require_local_inference

from visionset.inference.siglip_embedder import DEFAULT_MODEL_ID, DEFAULT_REVISION

REAL_WEIGHTS_CACHE: Final = "VISIONSET_REAL_WEIGHTS_CACHE"
SCRIPT: Final = Path(__file__).resolve().parents[2] / "scripts" / "verify_real_embedding.py"
IMAGES: Final = 4


def test_the_pinned_checkpoint_drifts_within_the_documented_bounds_on_every_device(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    require_local_inference()
    cache = os.environ.get(REAL_WEIGHTS_CACHE)
    if not cache:
        pytest.skip(
            f"set {REAL_WEIGHTS_CACHE} to a Hub cache holding {DEFAULT_MODEL_ID}@{DEFAULT_REVISION}"
        )
    spec = importlib.util.spec_from_file_location("verify_real_embedding", SCRIPT)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, script)
    spec.loader.exec_module(script)
    frames_dir = os.environ.get(script.FRAMES_ENV)
    frames = script.frames_in(Path(frames_dir)) if frames_dir else []
    if not frames:
        pytest.skip(f"set {script.FRAMES_ENV} to a directory of photographs")
    import huggingface_hub.constants

    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", cache)

    record = script.measure(frames[:IMAGES], script.available_devices(), repeats=2)

    assert record["subjects"] == IMAGES * script.SUBJECTS_PER_IMAGE
    assert {c["kind"] for c in record["comparisons"]} >= {"repeat", "batch"}
    for comparison in record["comparisons"]:
        assert comparison["passed"], comparison
