"""Sequence auto-labeling end to end on the CLI and MCP, over the shared track world.

The per-command and per-tool contracts are pinned in ``tests/cli/test_sequence_commands.py`` and
``tests/mcp/test_sequence_tools.py``. This file walks the workflow ``test_sequence_workflow.py``
walks over REST - propose, read the run, review, accept, accept again - on both surfaces, and
checks the whole workspace database and stored files after each step, together with what those
files leave out: a moved schema pin, a deleted seed, a run cancelled from another process whose
answered frames are then accepted, and a connection that is not set up.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.cli._flow import ok, run
from tests.cli.test_sequence_commands import Cancelling
from tests.examples.test_curation_reports_read_only import changed, snapshot
from tests.fixtures.tracks import TrackWorld, track_world
from tests.inference.test_propagation import Pool
from tests.mcp._flow import call

import visionset.inference.propagation as propagation_module
import visionset.inference.sequence_run as sequence_run_module
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_REVISION
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import GeometryType, LabelClass
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    SchemaService,
    WorkspaceService,
)

WIDER = [LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in ("car", "van", "bus")]
RUNS = "job"
"""The table holding background-job rows: a propose run writes its own row there, never a label."""


@dataclass
class Surface:
    """One surface's spelling of the five sequence operations, answering JSON documents."""

    name: str
    root: Path
    world: TrackWorld
    folder: Path
    pool: Pool

    @property
    def job(self) -> str:
        return self.world.jobs[1]

    def propose(self, connection: str = "video") -> dict[str, Any]:
        if self.name == "cli":
            result = run(
                self.root,
                *("sequence", "propose", self.job, "--connection", connection),
                *("--source", self.world.source, "--start", "3", "--end", "5"),
                *("--seed", f"{self.world.occurrences[3]}:{self.world.spare[3]}"),
                *("--direction", "forward", "--json"),
            )
            return _answer(result, proposed=True)
        return _structured(
            call(
                "propose_sequence",
                job_id=self.job,
                connection=connection,
                source_id=self.world.source,
                start=3,
                end=5,
                seeds=[
                    {
                        "occurrence_id": self.world.occurrences[3],
                        "annotation_id": self.world.spare[3],
                    }
                ],
                direction="forward",
            )
        )

    def show(self, run_id: str) -> dict[str, Any]:
        if self.name == "cli":
            return _answer(run(self.root, "sequence", "show", self.job, run_id, "--json"))
        return _structured(call("get_sequence_run", job_id=self.job, run_id=run_id))

    def review(self, document: dict[str, Any]) -> dict[str, Any]:
        return self._selection("review", "review_sequence_proposals", document)

    def accept(self, document: dict[str, Any]) -> dict[str, Any]:
        return self._selection("accept", "accept_sequence_proposals", document)

    def _selection(self, command: str, tool: str, document: dict[str, Any]) -> dict[str, Any]:
        if self.name == "cli":
            held = self.folder / "run.json"
            held.write_text(json.dumps(document), encoding="utf-8")
            return _answer(run(self.root, "sequence", command, self.job, str(held), "--json"))
        proposals = document["proposals"]
        return _structured(
            call(
                tool,
                job_id=self.job,
                origin=proposals["origin"],
                proposals=proposals["proposals"],
            )
        )


def _answer(result: Any, *, proposed: bool = False) -> dict[str, Any]:
    answered: dict[str, Any] = json.loads(result.stdout)
    refused = "error" in answered or (proposed and answered["state"] == "cancelled")
    assert result.exit_code == (1 if refused else 0), result.output
    return answered


def _structured(result: Any) -> dict[str, Any]:
    assert not result.is_error, result.content
    answered: dict[str, Any] = result.structured_content
    return answered


@pytest.fixture(params=["cli", "mcp"])
def surface(
    request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Surface:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(root))
    world = track_world(root, tmp_path)
    pool = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: pool)
    ok(
        root,
        *("inference", "create", "video", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "video")
    return Surface(request.param, root, world, tmp_path, pool)


def labels(surface: Surface) -> list[list[str]]:
    """The ids of every label at every position of the clip, read through the kernel."""
    with WorkspaceService.open(surface.root) as workspace:
        service = AnnotationService(workspace)
        return [
            sorted(
                str(one.id)
                for one in service.for_asset(
                    UUID(surface.world.jobs[0 if position < 3 else 1]), UUID(asset)
                )
            )
            for position, asset in enumerate(surface.world.assets)
        ]


def test_propose_show_review_accept_and_accept_again_change_only_the_accepted_frames(
    surface: Surface,
) -> None:
    before, held = snapshot(surface.root), labels(surface)

    proposed = surface.propose()
    assert (proposed["state"], proposed["outcome"]) == ("succeeded", "completed")
    assert changed(before, snapshot(surface.root)) == {RUNS}
    assert surface.show(proposed["id"]) == proposed

    settled = snapshot(surface.root)
    reviewed = surface.review(proposed)
    assert [one["status"] for one in reviewed["proposals"]] == ["pending", "pending"]
    assert changed(settled, snapshot(surface.root)) == set()

    accepted = surface.accept(proposed)
    ids = [one["id"] for one in proposed["proposals"]["proposals"]]
    assert [one["id"] for one in accepted["written"]] == ids
    after = labels(surface)
    assert after[:4] == held[:4]
    assert after[4:] == [sorted([*held[4], ids[0]]), sorted([*held[5], ids[1]])]

    stored = snapshot(surface.root)
    again = surface.accept(proposed)
    assert (again["written"], again["already_accepted"]) == ([], 2)
    assert changed(stored, snapshot(surface.root)) == set()
    reread = surface.review(proposed)
    assert [one["status"] for one in reread["proposals"]] == ["accepted", "accepted"]


def _move_the_pin(surface: Surface) -> None:
    with WorkspaceService.open(surface.root) as workspace:
        SchemaService(workspace).create_version(UUID(surface.world.project_id), WIDER)
        BatchService(workspace).repin(UUID(surface.world.batch))


def _delete_the_seed(surface: Surface) -> None:
    with WorkspaceService.open(surface.root) as workspace:
        deleted = AnnotationService(workspace).delete(
            UUID(surface.job), [UUID(surface.world.spare[3])]
        )
    assert deleted == 1


@pytest.mark.parametrize(
    ("change", "code"),
    [(_move_the_pin, "PROPOSAL_STALE"), (_delete_the_seed, "ANNOTATION_NOT_FOUND")],
    ids=["pin-moved", "seed-deleted"],
)
def test_a_change_between_propose_and_accept_is_refused_writing_nothing(
    surface: Surface, change: Callable[[Surface], None], code: str
) -> None:
    proposed = surface.propose()
    change(surface)
    before = snapshot(surface.root)

    reviewed = surface.review(proposed)
    accepted = surface.accept(proposed)

    assert [one["status"] for one in reviewed["proposals"]] == ["stale", "stale"]
    assert accepted["error"]["code"] == code
    assert changed(before, snapshot(surface.root)) == set()


def test_a_run_cancelled_from_the_terminal_keeps_its_answered_frames_until_accepted(
    surface: Surface, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        sequence_run_module,
        "SqliteProgressReporter",
        partial(SqliteProgressReporter, min_interval_s=0),
    )
    held = labels(surface)

    def cancel_from_the_terminal() -> None:
        with WorkspaceService.open(surface.root) as workspace:
            (row,) = workspace.job_queue.list(types={"annotation.sequence_proposal"})
        ok(surface.root, "sequence", "cancel", surface.job, str(row.id))

    surface.pool.runner = Cancelling(surface.pool, 1, cancel_from_the_terminal)

    cancelled = surface.propose()

    assert (cancelled["state"], cancelled["outcome"]) == ("cancelled", "cancelled")
    assert (cancelled["done"], cancelled["total"], cancelled["unanswered"]) == (2, 3, 1)
    kept = [one["id"] for one in cancelled["proposals"]["proposals"]]
    assert len(kept) == 1
    assert surface.show(cancelled["id"]) == cancelled
    assert labels(surface) == held
    assert [one["status"] for one in surface.review(cancelled)["proposals"]] == ["pending"]

    accepted = surface.accept(cancelled)

    assert [one["id"] for one in accepted["written"]] == kept
    after = labels(surface)
    assert after[4] == sorted([*held[4], *kept])
    assert after[:4] + after[5:] == held[:4] + held[5:]


def test_a_connection_that_is_not_set_up_is_refused_before_a_run_is_recorded(
    surface: Surface,
) -> None:
    ok(
        surface.root,
        *("inference", "create", "bare", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    before = snapshot(surface.root)

    refused = surface.propose(connection="bare")

    assert refused["error"]["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert changed(before, snapshot(surface.root)) == set()
