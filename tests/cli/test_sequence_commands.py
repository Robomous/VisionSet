"""`visionset sequence`: propose a run inline, read, cancel, review and accept it (#1766)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import ok, payload, run, usage_error, workspace
from tests.fixtures.tracks import TrackWorld, track_world
from tests.inference.test_propagation import Pool, Segmenter, Session

import visionset.inference.propagation as propagation_module
import visionset.inference.sequence_run as sequence_run_module
from visionset.inference import (
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    SequenceLabeling,
    keyframe_propose_request,
)
from visionset.kernel.adapters.sqlite_progress_reporter import SqliteProgressReporter
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_REFRESH_JOB_TYPE,
    Annotation,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    BboxGeometry,
    SequenceRequest,
)
from visionset.kernel.services import AnnotationService, WorkspaceService
from visionset.kernel.services.propagation_service import PropagationAcceptance
from visionset.server.sequence_models import SequenceRunOut, acceptance_of


class Cancelling(Segmenter):
    """Calls ``after`` when asked for the frame after the first ``answers``."""

    def __init__(self, pool: Pool, answers: int, after: Callable[[], None]) -> None:
        super().__init__(pool)
        self.answers, self.after = answers, after

    def open_session(self, request: SequenceRequest) -> Session:
        session = super().open_session(request)
        inner = session.propagate

        def propagate() -> Iterator[Any]:
            for n, answer in enumerate(inner(), start=1):
                yield answer
                if n == self.answers:
                    self.after()

        session.propagate = propagate  # type: ignore[method-assign]
        return session


@pytest.fixture()
def pool(monkeypatch: pytest.MonkeyPatch) -> Pool:
    made = Pool()
    monkeypatch.setattr(propagation_module, "resident", lambda: made)
    return made


@pytest.fixture()
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("VISIONSET_WORKSPACE", raising=False)
    return workspace(tmp_path)


@pytest.fixture()
def world(root: Path, tmp_path: Path, pool: Pool) -> TrackWorld:
    made = track_world(root, tmp_path)
    ok(
        root,
        *("inference", "create", "video", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "video")
    return made


def _job(world: TrackWorld) -> str:
    return world.jobs[1]


def _propose_argv(world: TrackWorld, *extra: str, direction: str = "forward") -> list[str]:
    argv = [
        *("sequence", "propose", _job(world), "--connection", "video"),
        *("--source", world.source, "--start", "3", "--end", "5"),
        *("--seed", f"{world.occurrences[3]}:{world.spare[3]}"),
        *extra,
    ]
    return argv if not direction else [*argv, "--direction", direction]


def _refusal(root: Path, *argv: str) -> dict[str, Any]:
    result = run(root, *argv, "--json")
    assert result.exit_code == 1, result.output
    error: dict[str, Any] = json.loads(result.stdout)["error"]
    return error


def _labels(root: Path, world: TrackWorld, *positions: int) -> list[Any]:
    with WorkspaceService.open(root) as service:
        return [
            label
            for position in positions
            for label in AnnotationService(service).for_asset(
                UUID(_job(world)), UUID(world.assets[position])
            )
        ]


def _runs(root: Path) -> list[BackgroundJob]:
    with WorkspaceService.open(root) as service:
        return [one for one in service.job_queue.list() if one.type == SEQUENCE_PROPOSAL_JOB_TYPE]


def _queued(root: Path, world: TrackWorld) -> str:
    with WorkspaceService.open(root) as service:
        request = keyframe_propose_request(
            service,
            job_id=UUID(_job(world)),
            connection_id=UUID(json.loads(ok(root, "inference", "show", "video", "--json"))["id"]),
            source_id=UUID(world.source),
            start=3,
            end=5,
            seeds=[(UUID(world.occurrences[3]), UUID(world.spare[3]))],
            direction="forward",
        )
        row = service.job_queue.enqueue(
            BackgroundJobSpec(
                type=SEQUENCE_PROPOSAL_JOB_TYPE,
                payload=request.model_dump(mode="json"),
                idempotent=True,
            )
        )
    return str(row.id)


def _document(tmp_path: Path, run_document: dict[str, Any]) -> str:
    target = tmp_path / "run.json"
    target.write_text(json.dumps(run_document), encoding="utf-8")
    return str(target)


def test_propose_records_a_run_that_show_reads_back_and_writes_nothing(
    root: Path, world: TrackWorld
) -> None:
    proposed = payload(root, *_propose_argv(world))

    assert (proposed["state"], proposed["outcome"]) == ("succeeded", "completed")
    assert (proposed["done"], proposed["total"], proposed["unanswered"]) == (3, 3, 0)
    assert [one["position"] for one in proposed["proposals"]["proposals"]] == [4, 5]
    assert proposed["proposals"]["origin"]["direction"] == "forward"
    assert payload(root, "sequence", "show", _job(world), proposed["id"]) == proposed
    assert _labels(root, world, 4, 5) == []


def test_the_run_document_is_the_rest_run_value_for_value(root: Path, world: TrackWorld) -> None:
    proposed = payload(root, *_propose_argv(world))

    with WorkspaceService.open(root) as service:
        found = SequenceLabeling(service).run(UUID(_job(world)), UUID(proposed["id"]))
    assert proposed == SequenceRunOut.of(found).model_dump(mode="json")


def test_propose_names_its_run_on_stderr_and_progress_counts_frames(
    root: Path, world: TrackWorld
) -> None:
    result = run(root, *_propose_argv(world))

    assert result.exit_code == 0, result.output
    run_id = str(_runs(root)[0].id)
    assert f"Sequence run {run_id}." in result.stderr
    assert "Propagating 3/3 frame(s)." in result.stderr
    assert run_id in result.stderr and "Nothing written." in result.stderr


def test_direction_is_required(root: Path, world: TrackWorld) -> None:
    result = run(root, *_propose_argv(world, direction=""))

    assert result.exit_code == 2
    assert "--direction" in usage_error(result)
    assert _runs(root) == []


def test_a_seed_that_is_not_two_ids_is_a_usage_error(root: Path, world: TrackWorld) -> None:
    result = run(
        root,
        *("sequence", "propose", _job(world), "--connection", "video", "--source", world.source),
        *("--start", "3", "--end", "5", "--seed", "frame-3", "--direction", "forward"),
    )

    assert result.exit_code == 2
    assert "OCCURRENCE_ID:ANNOTATION_ID" in usage_error(result)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (("--start", "5", "--end", "3"), "INVALID_SEQUENCE_RANGE"),
        (("--connection", "no-such-model"), "INFERENCE_CONNECTION_NOT_FOUND"),
        (("--runtime", "another-driver"), "PROPOSAL_STALE"),
    ],
    ids=["reversed-range", "unknown-connection", "another-runtime"],
)
def test_a_refused_request_exits_1_with_its_code_and_records_no_run(
    root: Path, world: TrackWorld, change: tuple[str, ...], code: str
) -> None:
    argv = _propose_argv(world)
    for flag, value in zip(change[::2], change[1::2], strict=True):
        if flag in argv:
            argv[argv.index(flag) + 1] = value
        else:
            argv += [flag, value]

    assert _refusal(root, *argv)["code"] == code
    assert _runs(root) == []


def test_a_cancel_from_elsewhere_keeps_the_answered_frames_and_exits_1(
    root: Path, world: TrackWorld, pool: Pool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        sequence_run_module,
        "SqliteProgressReporter",
        partial(SqliteProgressReporter, min_interval_s=0),
    )

    def cancel_elsewhere() -> None:
        with WorkspaceService.open(root) as service:
            (row,) = [
                one for one in service.job_queue.list() if one.type == SEQUENCE_PROPOSAL_JOB_TYPE
            ]
            SequenceLabeling(service).cancel(UUID(_job(world)), row.id)

    pool.runner = Cancelling(pool, 1, cancel_elsewhere)

    result = run(root, *_propose_argv(world), "--json")

    assert result.exit_code == 1, result.output
    cancelled = json.loads(result.stdout)
    assert (cancelled["state"], cancelled["outcome"]) == ("cancelled", "cancelled")
    assert (cancelled["done"], cancelled["total"], cancelled["unanswered"]) == (2, 3, 1)
    assert [one["position"] for one in cancelled["proposals"]["proposals"]] == [4]
    assert "the answered frames' proposals are kept" in result.stderr
    assert payload(root, "sequence", "show", _job(world), cancelled["id"]) == cancelled
    assert _labels(root, world, 4, 5) == []


def test_cancel_settles_a_queued_run_outright(root: Path, world: TrackWorld) -> None:
    queued = _queued(root, world)

    cancelled = payload(root, "sequence", "cancel", _job(world), queued)

    assert cancelled["id"] == queued
    assert (cancelled["state"], cancelled["proposals"]) == ("cancelled", None)


def test_cancel_tells_a_running_run_to_stop(root: Path, world: TrackWorld) -> None:
    queued = _queued(root, world)
    with WorkspaceService.open(root) as service:
        assert service.job_queue.claim("elsewhere") is not None

    told = payload(root, "sequence", "cancel", _job(world), queued)

    assert told["state"] == "running"
    with WorkspaceService.open(root) as service:
        row = service.job_queue.get(UUID(queued))
    assert row is not None and row.cancel_requested
    assert row.state is BackgroundJobState.RUNNING


@pytest.mark.parametrize("command", ["show", "cancel"])
def test_a_run_of_another_job_is_not_found(root: Path, world: TrackWorld, command: str) -> None:
    queued = _queued(root, world)

    for job, run_id in ((world.jobs[0], queued), (_job(world), str(uuid4()))):
        assert _refusal(root, "sequence", command, job, run_id)["code"] == (
            "BACKGROUND_JOB_NOT_FOUND"
        )


def test_review_reads_statuses_and_writes_nothing(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    first, second = (one["id"] for one in proposed["proposals"]["proposals"])
    document = _document(tmp_path, proposed)

    reviewed = payload(root, "sequence", "review", _job(world), document, "--rejected", second)

    assert [(one["proposal"]["id"], one["status"]) for one in reviewed["proposals"]] == [
        (first, "pending"),
        (second, "rejected"),
    ]
    assert _labels(root, world, 4, 5) == []


def test_accept_stores_the_selection_once_as_rest_answers(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    first = proposed["proposals"]["proposals"][0]["id"]
    document = _document(tmp_path, proposed)

    accepted = payload(root, "sequence", "accept", _job(world), document, "--only", first)

    assert [one["id"] for one in accepted["written"]] == [first]
    assert accepted["already_accepted"] == 0
    assert [str(one.id) for one in _labels(root, world, 4, 5)] == [first]
    again = payload(root, "sequence", "accept", _job(world), document)
    assert (len(again["written"]), again["already_accepted"]) == (1, 1)
    with WorkspaceService.open(root) as service:
        stored = AnnotationService(service).for_asset(UUID(_job(world)), UUID(world.assets[4]))
    assert accepted["written"][0] == _rest_written(stored[0])
    assert {"written", "already_accepted"} == set(again)


def _rest_written(stored: Any) -> dict[str, Any]:
    projected = acceptance_of(PropagationAcceptance(written=(stored,), already_accepted=0))
    written: dict[str, Any] = projected.model_dump(mode="json")["written"][0]
    return written


def test_an_edited_proposal_is_refused_and_nothing_is_stored(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    proposed["proposals"]["proposals"][0]["confidence"] = 0.99
    document = _document(tmp_path, proposed)

    assert _refusal(root, "sequence", "accept", _job(world), document)["code"] == (
        "PROPOSAL_MISMATCH"
    )
    assert _labels(root, world, 4, 5) == []


def test_accept_refuses_a_document_of_another_job_or_selection(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    document = _document(tmp_path, payload(root, *_propose_argv(world)))

    other_job = _refusal(root, "sequence", "accept", world.jobs[0], document)
    not_there = run(root, "sequence", "accept", _job(world), document, "--only", str(uuid4()))

    assert other_job["code"] == "PROPOSAL_MISMATCH"
    assert not_there.exit_code == 2 and "not in the document" in usage_error(not_there)
    assert _labels(root, world, 4, 5) == []


def test_an_unparseable_origin_is_a_mismatch_not_a_usage_error(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    proposed["proposals"]["origin"]["start"] = -1
    document = _document(tmp_path, proposed)

    assert _refusal(root, "sequence", "accept", _job(world), document)["code"] == (
        "PROPOSAL_MISMATCH"
    )


def test_accept_never_runs_implicitly(root: Path, world: TrackWorld) -> None:
    frames = (3, 4, 5)
    before = _labels(root, world, *frames)

    payload(root, *_propose_argv(world))

    assert _labels(root, world, *frames) == before
    assert run(root, "sequence", "accept", _job(world)).exit_code == 2
    assert _labels(root, world, *frames) == before


def _add_keyframe(root: Path, world: TrackWorld, position: int) -> str:
    with WorkspaceService.open(root) as service:
        (added,) = AnnotationService(service).add(
            UUID(_job(world)),
            [
                Annotation(
                    asset_id=UUID(world.assets[position]),
                    label_class="car",
                    schema_version=1,
                    geometry=BboxGeometry(x=1.0, y=1.0, width=5.0, height=5.0),
                    provenance="human",
                )
            ],
        )
    return f"{world.occurrences[position]}:{added.id}"


def test_refresh_records_a_run_that_carries_what_the_correction_left(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    four, five = proposed["proposals"]["proposals"]
    added = _add_keyframe(root, world, 5)

    refreshed = payload(
        root,
        *("sequence", "refresh", _job(world), _document(tmp_path, proposed)),
        *("--seed", f"{world.occurrences[3]}:{world.spare[3]}", "--seed", added),
    )

    (kept,) = refreshed["proposals"]["proposals"]
    assert refreshed["refresh"] == {
        "affected": [world.occurrences[5]],
        "carried": [{"old_id": four["id"], "new_id": kept["id"]}],
        "superseded": [five["id"]],
    }
    assert payload(root, "sequence", "show", _job(world), refreshed["id"]) == refreshed
    with WorkspaceService.open(root) as service:
        found = SequenceLabeling(service).run(UUID(_job(world)), UUID(refreshed["id"]))
    assert refreshed == SequenceRunOut.of(found).model_dump(mode="json")
    reviewed = payload(root, "sequence", "review", _job(world), _document(tmp_path, proposed))
    assert [(one["status"], one["reasons"]) for one in reviewed["proposals"]] == [
        ("pending", []),
        ("stale", ["overtaken"]),
    ]
    assert _labels(root, world, 4) == []


def test_refresh_refuses_with_its_code_and_records_no_run(
    root: Path, world: TrackWorld, tmp_path: Path
) -> None:
    proposed = payload(root, *_propose_argv(world))
    document = _document(tmp_path, proposed)

    refused = _refusal(root, "sequence", "refresh", _job(world), document)

    assert refused["code"] == "INVALID_SEQUENCE_REQUEST"
    with WorkspaceService.open(root) as service:
        assert service.job_queue.list(types={SEQUENCE_REFRESH_JOB_TYPE}) == []
