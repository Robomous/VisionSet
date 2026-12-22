"""Do the exported SAM 2.1 Hiera-Tiny graphs still pass the parity gates they shipped with?

Skips without the `browser-models` group and the artifacts `export.py` and `parity.py` write;
`VISIONSET_REQUIRE_BROWSER_MODELS=1` turns the skip into an error. Build them first:

    uv sync --locked --group browser-models
    uv run python scripts/browser_models/sam21/export.py
    uv run python scripts/browser_models/sam21/parity.py
"""

from __future__ import annotations

import importlib.util
import json
import os
from typing import Any

import pytest
from scripts.browser_models.sam21 import export as export_module

REQUIRED_ENV = "VISIONSET_REQUIRE_BROWSER_MODELS"
MODEL_DIR = export_module.DEFAULT_ARTIFACTS_DIR / export_module.MODEL_ID
MODULES = ("hydra", "iopath", "numpy", "onnx", "onnxruntime", "torch")
FILES = (
    *(graph.filename for graph in export_module.GRAPHS),
    "build-report.json",
    "reference.json",
)

MISSING = [name for name in MODULES if importlib.util.find_spec(name) is None] + [
    name for name in FILES if not (MODEL_DIR / name).exists()
]
if MISSING:
    hint = (
        f"missing for SAM 2.1: {', '.join(MISSING)}. Run "
        "`uv sync --locked --group browser-models`, then scripts/browser_models/sam21/export.py "
        "and parity.py."
    )
    if os.environ.get(REQUIRED_ENV) == "1":
        raise RuntimeError(f"{hint} ({REQUIRED_ENV}=1 makes this an error, not a skip.)")
    pytest.skip(hint, allow_module_level=True)

from scripts.browser_models.sam21 import parity  # noqa: E402


def _load(name: str) -> dict[str, Any]:
    return json.loads((MODEL_DIR / name).read_text())


def test_the_build_report_describes_these_graphs() -> None:
    report = _load("build-report.json")
    assert report["parity"]["status"] == "pass"
    assert report["artifacts"] == export_module.artifact_hashes(MODEL_DIR)
    assert report["graph_contract"] == export_module.graph_contract()


@pytest.mark.parametrize("graph", export_module.GRAPHS, ids=lambda graph: graph.name)
def test_the_graph_holds_its_contract(graph: export_module.Graph) -> None:
    export_module.assert_contract(graph, MODEL_DIR)


def test_parity_gates_pass_and_reference_json_is_current(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "")
    result = parity.run_parity(export_module.DEFAULT_ARTIFACTS_DIR)
    assert result["gate_failures"] == []

    # Asserted again here, so a bug in the gate bookkeeping cannot agree with itself.
    for case in result["cases"]:
        assert case["frames"] == 12, case["name"]
        assert case["max_abs_diff"]["low_res_mask"] <= 0.05, case["name"]
        assert case["lowest_frame_iou"] >= 0.99, case["name"]

    stored = _load("reference.json")["cases"]
    assert [case["name"] for case in stored] == [c["name"] for c in result["reference_cases"]]
    for old, new in zip(stored, result["reference_cases"], strict=True):
        for before, after in zip(old["frames"], new["frames"], strict=True):
            assert before["frame"] == after["frame"]
            assert before["mask_sha256"] == after["mask_sha256"], (old["name"], before["frame"])
            assert before["object_score"] == pytest.approx(after["object_score"], abs=1e-3)
