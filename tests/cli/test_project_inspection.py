"""``visionset project show | dataset | stats | progress`` - reading a project at a terminal."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.cli._flow import run
from tests.surfaces import _world

from visionset.kernel.services import WORKSPACE_ENV_VAR

PROJECT = _world.PROJECT


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def promoted(tmp_path: Path) -> _world.World:
    return _world.build(tmp_path / "ws", "promoted")


@pytest.mark.parametrize("command", ["show", "dataset", "stats", "progress"])
def test_a_person_reads_a_table(promoted: _world.World, command: str) -> None:
    result = run(promoted.root, "project", command, PROJECT)
    assert result.exit_code == 0, result.output
    assert result.stdout.strip()
