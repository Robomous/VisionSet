from __future__ import annotations

import pytest
from tests.surfaces.families.depth import serve_depth_estimator
from tests.surfaces.families.embeddings import (
    FOREIGN_TEXT_ENCODER,
    MISSING_WEIGHTS,
    TEXT_WEIGHTS_MISSING,
    serve_embedder,
)


@pytest.fixture(autouse=True)
def _served_models(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = getattr(getattr(request.node, "callspec", None), "params", {}).get("scenario")
    if scenario is None:
        return
    if scenario.verb == "depth_estimate":
        serve_depth_estimator(monkeypatch)
    if scenario.verb.startswith("embed_") or scenario.verb == "release_split_leakage":
        serve_embedder(
            monkeypatch,
            missing_weights=scenario.name in {MISSING_WEIGHTS, TEXT_WEIGHTS_MISSING},
            foreign_encoder=scenario.name == FOREIGN_TEXT_ENCODER,
        )
