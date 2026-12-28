"""``visionset dataset compare-vectors`` and ``vector-comparison`` at a terminal."""

from __future__ import annotations

import json
import os
import signal
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import ok, run
from tests.surfaces import _world
from tests.surfaces.families.analytics import seeded_with_vectors

from visionset.cli import datasets
from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.services import WORKSPACE_ENV_VAR

COMPARE = ("dataset", "compare-vectors", "-p", _world.PROJECT)
STATUS = ("dataset", "vector-comparison", "-p", _world.PROJECT)


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    world = _world.build(tmp_path / "ws", "promoted")
    seeded_with_vectors(world)
    return world.root


def test_a_person_reads_what_was_compared_and_progress_stays_off_stdout(root: Path) -> None:
    assert "3 current vector(s), not compared" in ok(root, *STATUS)

    first = run(root, *COMPARE)
    assert first.exit_code == 0, first.output
    assert "3 vector(s), 3 pair(s): compared and kept." in first.stdout
    assert "Compared 3 of 3 pair(s) (100%)." in first.stderr

    assert "already compared, nothing to do" in ok(root, *COMPARE)
    assert "3 current vector(s), compared" in ok(root, *STATUS, "--release", _world.TAG)


def test_ctrl_c_exits_one_and_keeps_nothing(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Interrupted(ExactBlockComparer):
        def within(self, block: Any, threshold: float) -> list[int]:
            os.kill(os.getpid(), signal.SIGINT)
            return super().within(block, threshold)

    monkeypatch.setattr(datasets, "vector_block_comparer", lambda: Interrupted(1))
    before = signal.getsignal(signal.SIGINT)

    stopped = run(root, *COMPARE, "--json")

    assert stopped.exit_code == 1, stopped.output
    assert "no comparison was kept" in stopped.stderr
    assert json.loads(stopped.stdout)["stopped_early"] is True
    assert json.loads(ok(root, *STATUS, "--json"))["compared"] is False
    assert signal.getsignal(signal.SIGINT) is before
