"""The sequence refresh handler, driven directly against a workspace root."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from visionset.jobs.sequence_refresh import run
from visionset.kernel.domain import ItemFailure
from visionset.kernel.services import WorkspaceService


class Cancelled:
    def report(
        self, *, processed: int, total: int | None = None, failures: Sequence[ItemFailure] = ()
    ) -> None:
        raise AssertionError("a run cancelled before it starts reports nothing")

    def is_cancelled(self) -> bool:
        return True


def test_a_run_cancelled_before_it_starts_answers_nothing(tmp_path: Path) -> None:
    WorkspaceService.init(tmp_path / "ws").close()

    assert run(tmp_path / "ws", {"job_id": "not even read"}, Cancelled()) == {}
