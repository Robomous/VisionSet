from __future__ import annotations

import pytest
from tests.surfaces.families.depth import serve_depth_estimator


@pytest.fixture(autouse=True)
def _depth_estimator(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    scenario = getattr(getattr(request.node, "callspec", None), "params", {}).get("scenario")
    if scenario is not None and scenario.verb == "depth_estimate":
        serve_depth_estimator(monkeypatch)
