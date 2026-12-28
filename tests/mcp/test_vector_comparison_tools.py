"""The vector-comparison tools as an agent calls them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.mcp._flow import call, payload
from tests.surfaces import _world
from tests.surfaces.families.analytics import seeded_with_vectors

from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.services import WORKSPACE_ENV_VAR
from visionset.mcp import analytics as tools


def test_compare_vectors_uses_the_comparer_this_install_picks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world.build(tmp_path / "ws", "promoted")
    seeded_with_vectors(world)
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(world.root))
    judged: list[int] = []

    class Picked(ExactBlockComparer):
        def within(self, block: Any, threshold: float) -> list[int]:
            judged.append(len(block))
            return super().within(block, threshold)

    monkeypatch.setattr(tools, "vector_block_comparer", Picked)

    outcome = payload(call("compare_vectors", project=_world.PROJECT))

    assert judged == [3]
    assert (outcome["vectors"], outcome["pairs"], outcome["reused"]) == (3, 3, False)
    assert payload(call("get_vector_comparison", project=_world.PROJECT))["compared"] is True
