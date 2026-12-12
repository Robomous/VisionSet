"""A propose run executed inline is recorded as the row REST queues, and cancelled alike."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.inference.test_propagation import ImageOnly, World
from tests.inference.test_sequence_labeling import asked, contract, stop_after

from visionset.inference import SequenceLabeling, keyframe_propose_request, record_sequence_run
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    PropagationDirection,
    SequenceOutcome,
)
from visionset.kernel.errors import (
    AnnotationNotFound,
    BackgroundJobNotFound,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    ProposalStale,
    SequenceSessionUnsupported,
)


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.workspace.close()


def _rows(world: World) -> list[BackgroundJob]:
    return world.workspace.job_queue.list(types={SEQUENCE_PROPOSAL_JOB_TYPE})


def _record(world: World, request: Any, **options: Any) -> Any:
    return record_sequence_run(
        world.workspace,
        request,
        pool=world.pool,  # type: ignore[arg-type]
        **options,
    )


def test_a_run_is_recorded_settled_and_read_back_as_it_answered(world: World) -> None:
    told: list[Any] = []

    run_id, result = _record(world, asked(world), on_recorded=told.append)

    (row,) = _rows(world)
    assert told == [run_id] == [row.id]
    assert row.state is BackgroundJobState.SUCCEEDED and not row.idempotent
    assert row.worker is not None and row.worker.startswith("inline:")
    read = contract(world).run(world.job.id, run_id)
    assert read.result == result and result.outcome is SequenceOutcome.COMPLETED
    assert read.progress is not None and read.progress.done == read.progress.total > 0
    assert world.everything()[1:] == [[]] * 5


def test_a_stopped_run_is_cancelled_and_keeps_what_it_answered(world: World) -> None:
    run_id, result = _record(world, asked(world), should_stop=stop_after(2))

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.CANCELLED
    assert result.outcome is SequenceOutcome.CANCELLED and result.unanswered > 0
    assert result.proposals.proposals
    assert contract(world).run(world.job.id, run_id).result == result


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        ({"sequence": "reversed"}, InvalidSequenceRange),
        ({"direction": "sideways"}, InvalidSequenceRequest),
        ({"runtime": "transformers"}, ProposalStale),
    ],
    ids=["reversed-range", "unknown-direction", "another-runtime"],
)
def test_a_request_refused_before_running_records_no_run(
    world: World, change: dict[str, Any], refusal: type[Exception]
) -> None:
    if change.get("sequence") == "reversed":
        change = {"sequence": {"source_id": str(world.source_id), "start": 4, "end": 1}}

    with pytest.raises(refusal):
        _record(world, asked(world, **change))
    assert _rows(world) == [] and world.pool.built == 0


def test_a_failed_run_is_settled_failed_with_its_code(world: World) -> None:
    world.pool.runner = ImageOnly()

    with pytest.raises(SequenceSessionUnsupported):
        _record(world, asked(world))

    (row,) = _rows(world)
    assert (row.state, row.error_code) == (
        BackgroundJobState.FAILED,
        "SEQUENCE_SESSION_UNSUPPORTED",
    )


def test_the_request_reads_its_seeds_as_rest_does(world: World) -> None:
    seed = world.seed(0)

    request = keyframe_propose_request(
        world.workspace,
        job_id=world.job.id,
        connection_id=world.connection.id,
        source_id=world.source_id,
        start=0,
        end=5,
        seeds=[(seed.occurrence_id, seed.annotation_id)],
        direction=PropagationDirection.FORWARD,
    )

    assert request == contract(world).check(asked(world, seeds=[seed.model_dump(mode="json")]))
    with pytest.raises(AnnotationNotFound):
        keyframe_propose_request(
            world.workspace,
            job_id=world.job.id,
            connection_id=world.connection.id,
            source_id=world.source_id,
            start=0,
            end=5,
            seeds=[(seed.occurrence_id, uuid4())],
            direction="forward",
        )


def test_cancel_settles_a_queued_run_and_tells_a_running_one(world: World) -> None:
    labeling = SequenceLabeling(world.workspace)
    request = labeling.check(asked(world))
    queue = world.workspace.job_queue
    spec = BackgroundJobSpec(
        type=SEQUENCE_PROPOSAL_JOB_TYPE, payload=request.model_dump(mode="json")
    )
    queued, running = queue.enqueue(spec), queue.enqueue(spec)
    assert queue.claim("elsewhere", job_id=running.id) is not None

    assert labeling.cancel(world.job.id, queued.id).state is BackgroundJobState.CANCELLED
    told = labeling.cancel(world.job.id, running.id)
    assert told.state is BackgroundJobState.RUNNING
    found = queue.get(running.id)
    assert found is not None and found.cancel_requested


def test_cancel_refuses_a_run_that_is_not_a_propose_run_of_the_job(world: World) -> None:
    labeling = SequenceLabeling(world.workspace)
    other = world.workspace.job_queue.enqueue(BackgroundJobSpec(type="export.release", payload={}))

    for job_id, run_id in ((world.job.id, other.id), (uuid4(), other.id), (world.job.id, uuid4())):
        with pytest.raises(BackgroundJobNotFound):
            labeling.cancel(job_id, run_id)
    found = world.workspace.job_queue.get(other.id)
    assert found is not None and not found.cancel_requested
