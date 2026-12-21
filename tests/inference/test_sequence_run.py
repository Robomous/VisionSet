"""A propose run executed inline is recorded as the row REST queues, and cancelled alike."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.inference.test_propagation import ImageOnly, World
from tests.inference.test_sequence_labeling import asked, contract, ready, stop_after

from visionset.inference import (
    SequenceLabeling,
    keyframe_propose_request,
    keyframe_refresh_request,
    record_refresh_run,
    record_sequence_run,
)
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_REFRESH_JOB_TYPE,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    ConnectionType,
    PropagationDirection,
    SequenceOutcome,
)
from visionset.kernel.errors import (
    AnnotationNotFound,
    BackgroundJobNotFound,
    InferenceConnectionNotSetUp,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    ProposalMismatch,
    ProposalStale,
    SequenceSessionUnsupported,
)
from visionset.kernel.services import InferenceConnectionService


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = ready(World(tmp_path))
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

    run = _record(world, asked(world), on_recorded=told.append)

    (row,) = _rows(world)
    assert told == [run.id] == [row.id]
    assert row.state is BackgroundJobState.SUCCEEDED and not row.idempotent
    assert row.worker is not None and row.worker.startswith("inline:")
    assert contract(world).run(world.job.id, run.id) == run
    assert run.result is not None and run.result.outcome is SequenceOutcome.COMPLETED
    assert run.progress is not None and run.progress.done == run.progress.total > 0
    assert world.everything()[1:] == [[]] * 5


def test_a_stopped_run_is_cancelled_and_keeps_what_it_answered(world: World) -> None:
    run = _record(world, asked(world), should_stop=stop_after(2))
    result = run.result

    (row,) = _rows(world)
    assert row.state is run.state is BackgroundJobState.CANCELLED
    assert result is not None
    assert result.outcome is SequenceOutcome.CANCELLED and result.unanswered > 0
    assert result.proposals.proposals
    assert contract(world).run(world.job.id, run.id) == run


def test_a_settling_write_the_store_refuses_does_not_lose_the_answer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue = world.workspace.job_queue

    def refused(self: object, job_id: UUID, outcome: object) -> None:
        raise BackgroundJobNotFound(f"{job_id} was settled underneath")

    monkeypatch.setattr(type(queue), "finish", refused)

    run = _record(world, asked(world))

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.RUNNING
    assert run.state is BackgroundJobState.SUCCEEDED
    assert run.result is not None and run.result.proposals.proposals


def test_a_failing_recorded_callback_settles_the_row_failed(world: World) -> None:
    def broken(run_id: UUID) -> None:
        raise OSError("stderr closed")

    with pytest.raises(OSError, match="stderr closed"):
        _record(world, asked(world), on_recorded=broken)

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.FAILED and world.pool.built == 0


def test_an_interrupt_mid_run_settles_the_row_failed_and_keeps_nothing(world: World) -> None:
    def interrupted() -> bool:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        _record(world, asked(world), should_stop=interrupted)

    (row,) = _rows(world)
    assert row.state is BackgroundJobState.FAILED and not row.result
    assert row.error == "KeyboardInterrupt"


def test_a_connection_not_set_up_is_refused_before_any_row(world: World) -> None:
    other = InferenceConnectionService(world.workspace).create(
        "unasked",
        connection_type=ConnectionType.HTTP,
        model_id="acme/video",
        model_revision="r1",
        endpoint_url="http://localhost:9",
    )
    seed = world.seed(0)

    with pytest.raises(InferenceConnectionNotSetUp):
        _record(world, asked(world, connection_id=str(other.id)))
    with pytest.raises(InferenceConnectionNotSetUp):
        keyframe_propose_request(
            world.workspace,
            job_id=world.job.id,
            connection_id=other.id,
            source_id=world.source_id,
            start=0,
            end=5,
            seeds=[(seed.occurrence_id, seed.annotation_id)],
            direction=PropagationDirection.FORWARD,
        )
    assert _rows(world) == [] and world.pool.built == 0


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


def _refresh_rows(world: World) -> list[BackgroundJob]:
    return world.workspace.job_queue.list(types={SEQUENCE_REFRESH_JOB_TYPE})


def _corrected_request(world: World) -> tuple[Any, Any]:
    """A recorded propose run from position 0, then a keyframe added at position 3."""
    first = _record(world, asked(world))
    assert first.result is not None
    proposed = first.result.proposals
    added = world.seed(3)
    seeds = [(s.occurrence_id, s.annotation_id) for s in (*proposed.origin.seeds, added)]
    request = keyframe_refresh_request(
        world.workspace,
        job_id=world.job.id,
        origin=proposed.origin,
        proposals=proposed.proposals,
        seeds=seeds,
    )
    return proposed, request


def test_a_refresh_run_is_recorded_and_read_back_with_what_it_changed(world: World) -> None:
    proposed, request = _corrected_request(world)
    before = world.everything()
    told: list[Any] = []

    run = record_refresh_run(
        world.workspace,
        request,
        pool=world.pool,  # type: ignore[arg-type]
        on_recorded=told.append,
    )

    (row,) = _refresh_rows(world)
    assert told == [row.id] == [run.id] and row.state is BackgroundJobState.SUCCEEDED
    assert run.result is not None and run.refresh is not None
    old = {p.position: p.id for p in proposed.proposals}
    new = {p.position: p.id for p in run.result.proposals.proposals}
    assert sorted(new) == [1, 2, 4, 5]
    assert run.refresh.carried == {old[1]: new[1], old[2]: new[2]}
    assert set(run.refresh.superseded) == {old[p] for p in (3, 4, 5)}
    assert contract(world).run(world.job.id, run.id) == run
    assert world.everything() == before


def test_a_refused_refresh_records_no_run(world: World) -> None:
    proposed, request = _corrected_request(world)
    forged = request.model_copy(
        update={"proposals": (proposed.proposals[0].model_copy(update={"confidence": 0.1}),)}
    )

    with pytest.raises(ProposalMismatch):
        record_refresh_run(world.workspace, forged, pool=world.pool)  # type: ignore[arg-type]
    with pytest.raises(InvalidSequenceRequest):
        record_refresh_run(
            world.workspace,
            request.model_copy(update={"seeds": ()}),
            pool=world.pool,  # type: ignore[arg-type]
        )
    assert _refresh_rows(world) == []


def test_a_refresh_request_reads_its_seeds_in_the_origins_source(world: World) -> None:
    proposed, request = _corrected_request(world)

    assert contract(world).check_refresh(request) == request
    with pytest.raises(AnnotationNotFound):
        keyframe_refresh_request(
            world.workspace,
            job_id=world.job.id,
            origin=proposed.origin,
            proposals=proposed.proposals,
            seeds=[(proposed.origin.seeds[0].occurrence_id, uuid4())],
        )


def test_a_queued_refresh_is_read_and_cancelled_as_a_propose_run_is(world: World) -> None:
    _, request = _corrected_request(world)
    labeling = SequenceLabeling(world.workspace)
    row = world.workspace.job_queue.enqueue(
        BackgroundJobSpec(type=SEQUENCE_REFRESH_JOB_TYPE, payload=request.model_dump(mode="json"))
    )

    queued = labeling.run(world.job.id, row.id)
    assert (queued.state, queued.result, queued.refresh) == (BackgroundJobState.QUEUED, None, None)
    assert labeling.cancel(world.job.id, row.id).state is BackgroundJobState.CANCELLED
    with pytest.raises(BackgroundJobNotFound):
        labeling.run(uuid4(), row.id)
