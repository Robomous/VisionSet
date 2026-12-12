"""The typed contract every sequence auto-labeling operation is asked and answered in (#1764)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel, ValidationError
from tests.inference.test_propagation import ImageOnly, World

import visionset.inference.propagation as propagation_module
from visionset.inference import SequenceLabeling, propose_propagation
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    AcceptSequenceRequest,
    BackgroundJobSpec,
    BboxGeometry,
    ConnectionType,
    PropagationDirection,
    ProposalStatus,
    ProposeSequenceRequest,
    RefreshSequenceRequest,
    ReviewSequenceRequest,
    SequenceOutcome,
    SequenceProgress,
    SequenceRange,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.errors import (
    BackgroundJobNotFound,
    InferenceConnectionNotSetUp,
    InvalidSequenceRange,
    InvalidSequenceRequest,
    JobNotFound,
    ProposalStale,
    SequenceSessionUnsupported,
)
from visionset.kernel.services import InferenceConnectionService

FORWARD = PropagationDirection.FORWARD


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = ready(World(tmp_path))
    yield made
    made.workspace.close()


def ready(world: World) -> World:
    """``check`` asks the connection to be set up, as an ``http`` one is once it answered."""
    world.connection = InferenceConnectionService(world.workspace).record_endpoint_answer(
        world.connection.id,
        model_family="sam2_video",
        provider_id=world.connection.recorded_runtime or "http",
    )
    return world


def contract(world: World) -> SequenceLabeling:
    return SequenceLabeling(world.workspace, pool=world.pool)  # type: ignore[arg-type]


def asked(world: World, **change: Any) -> dict[str, Any]:
    request: dict[str, Any] = {
        "job_id": str(world.job.id),
        "connection_id": str(world.connection.id),
        "seeds": [world.seed(0).model_dump(mode="json")],
        "sequence": {"source_id": str(world.source_id), "start": 0, "end": 5},
        "direction": "forward",
    }
    request.update(change)
    return {key: value for key, value in request.items() if value is not ...}


def stop_after(answers: int) -> Callable[[], bool]:
    seen = 0

    def stop() -> bool:
        nonlocal seen
        seen += 1
        return seen >= answers

    return stop


@pytest.mark.parametrize(
    "change",
    [
        {"job_id": "not-a-uuid"},
        {"connection_id": 7},
        {"seeds": "frame 0"},
        {"seeds": [{"occurrence_id": "x"}]},
        {"sequence": {"source_id": str(uuid4()), "start": "first", "end": 5}},
        {"sequence": {"source_id": str(uuid4()), "start": -1, "end": 5}},
        {"direction": "sideways"},
        {"runtime": 3},
        {"window": 4},
    ],
    ids=lambda change: next(iter(change)),
)
def test_each_field_is_typed_and_refused_before_anything_runs(
    world: World, change: dict[str, Any]
) -> None:
    with pytest.raises(InvalidSequenceRequest) as refused:
        contract(world).propose(asked(world, **change))

    assert next(iter(change)) in str(refused.value)
    assert error_code(refused.value) == "INVALID_SEQUENCE_REQUEST"
    assert world.pool.built == 0 and world.pool.requests == []


def test_direction_is_required_and_has_no_default(world: World) -> None:
    assert ProposeSequenceRequest.model_fields["direction"].is_required()

    with pytest.raises(InvalidSequenceRequest, match="direction"):
        contract(world).propose(asked(world, direction=...))
    assert world.pool.built == 0


def test_a_reversed_range_keeps_its_own_code(world: World) -> None:
    reversed_range = {"source_id": str(world.source_id), "start": 4, "end": 1}

    with pytest.raises(InvalidSequenceRange):
        contract(world).propose(asked(world, sequence=reversed_range))


def test_every_operation_passes_the_same_validation(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    labeling = contract(world)
    first = asked(world)
    proposed = labeling.propose(first).proposals
    held = {"job_id": world.job.id, "origin": proposed.origin, "proposals": proposed.proposals}
    requests: dict[type[BaseModel], dict[str, Any]] = {
        ProposeSequenceRequest: first,
        RefreshSequenceRequest: {**held, "seeds": proposed.origin.seeds},
        ReviewSequenceRequest: held,
        AcceptSequenceRequest: held,
    }
    operations: dict[type[BaseModel], Callable[[Any], object]] = {
        ProposeSequenceRequest: labeling.propose,
        RefreshSequenceRequest: labeling.refresh,
        ReviewSequenceRequest: labeling.review,
        AcceptSequenceRequest: labeling.accept,
    }
    seen: list[type] = []
    real = propagation_module.sequence_request

    def spy(model: Any, request: Any) -> Any:
        seen.append(model)
        return real(model, request)

    monkeypatch.setattr(propagation_module, "sequence_request", spy)
    for model, operation in operations.items():
        with pytest.raises(InvalidSequenceRequest):
            operation({})
        with pytest.raises(InvalidSequenceRequest):
            operation({**requests[model], "extra": 1})
        other = next(m for m in operations if m is not model)
        with pytest.raises(InvalidSequenceRequest, match=model.__name__):
            operation(other.model_construct())

    assert seen == [model for model in operations for _ in range(3)]


def test_a_model_without_a_sequence_session_is_a_typed_refusal(world: World) -> None:
    world.pool.runner = ImageOnly()

    with pytest.raises(SequenceSessionUnsupported) as refused:
        contract(world).propose(asked(world))
    assert error_code(refused.value) == "SEQUENCE_SESSION_UNSUPPORTED"


def test_a_seed_edited_since_it_was_read_is_stale(world: World) -> None:
    request = asked(world)
    (stored,) = world.stored(0)
    world.annotations.update(
        world.job.id,
        [stored.model_copy(update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)})],
    )

    with pytest.raises(ProposalStale) as refused:
        contract(world).propose(request)
    assert error_code(refused.value) == "PROPOSAL_STALE" and world.pool.built == 0


def test_a_runtime_the_connection_no_longer_records_is_stale(world: World) -> None:
    request = asked(world)
    with pytest.raises(ProposalStale, match="driver"):
        contract(world).propose({**request, "runtime": "transformers"})
    assert world.pool.built == 0

    result = contract(world).propose({**request, "runtime": "http"})
    assert result.outcome is SequenceOutcome.COMPLETED


def test_a_completed_run_is_what_propose_propagation_proposes(world: World) -> None:
    request = ProposeSequenceRequest.model_validate(asked(world))
    result = contract(world).propose(request)
    direct = propose_propagation(
        world.workspace,
        job_id=request.job_id,
        connection_id=request.connection_id,
        seeds=request.seeds,
        sequence=request.sequence,
        direction=request.direction,
        pool=world.pool,  # type: ignore[arg-type]
    )

    assert result.outcome is SequenceOutcome.COMPLETED and result.unanswered == 0
    assert direct is not None and result.proposals == direct
    assert world.everything()[1:] == [[]] * 5


def test_progress_is_monotonic_and_ends_at_the_frames_answered(world: World) -> None:
    reports: list[SequenceProgress] = []
    result = contract(world).propose(asked(world), on_progress=reports.append)

    done = [one.done for one in reports]
    assert done == sorted(done) and done[0] == 0
    assert {one.total for one in reports} == {result.proposals.frames_run}
    assert done[-1] == result.proposals.frames_run > 0


def test_progress_never_reports_more_done_than_total() -> None:
    with pytest.raises(ValidationError):
        SequenceProgress(done=3, total=2)


def test_a_cancelled_run_keeps_its_answered_proposals_reviewable_and_discards_the_rest(
    world: World,
) -> None:
    labeling = contract(world)
    reports: list[SequenceProgress] = []
    result = labeling.propose(asked(world), on_progress=reports.append, should_stop=stop_after(3))

    proposed = result.proposals
    assert result.outcome is SequenceOutcome.CANCELLED
    assert proposed.frames_run == 3 and result.unanswered == reports[-1].total - 3 > 0
    assert [p.position for p in proposed.proposals] == [1, 2]
    assert world.pool.open == 0 and world.everything()[1:] == [[]] * 5

    held = {"job_id": world.job.id, "origin": proposed.origin, "proposals": proposed.proposals}
    states = labeling.review(held)
    assert [s.status for s in states] == [ProposalStatus.PENDING] * 2
    assert [s.proposal for s in states] == list(proposed.proposals)

    accepted = labeling.accept(held)
    assert len(accepted.written) == 2
    assert [len(world.stored(p)) for p in range(1, 6)] == [1, 1, 0, 0, 0]


def test_a_cancelled_refresh_keeps_what_it_answered(world: World) -> None:
    labeling = contract(world)
    first = labeling.propose(asked(world)).proposals
    corrected = (*first.origin.seeds, world.seed(3))
    refresh = {
        "job_id": world.job.id,
        "origin": first.origin,
        "proposals": first.proposals,
        "seeds": corrected,
    }

    complete = labeling.refresh(refresh)
    cancelled = labeling.refresh(refresh, should_stop=stop_after(1))

    assert complete.outcome is SequenceOutcome.COMPLETED and complete.unanswered == 0
    assert cancelled.outcome is SequenceOutcome.CANCELLED and cancelled.unanswered > 0
    kept = {p.id for p in cancelled.refresh.proposals.proposals}
    assert kept < {p.id for p in complete.refresh.proposals.proposals}
    assert set(cancelled.refresh.carried.values()) <= kept


def test_a_request_model_is_frozen_and_a_range_is_typed(world: World) -> None:
    request = ProposeSequenceRequest.model_validate(asked(world))

    assert isinstance(request.sequence, SequenceRange)
    with pytest.raises(ValidationError):
        request.direction = PropagationDirection.BACKWARD  # type: ignore[misc]


@pytest.mark.parametrize(
    "change",
    [{"direction": "sideways"}, {"seeds": "x"}, {"job_id": "not-a-uuid"}],
    ids=lambda change: next(iter(change)),
)
def test_an_unvalidated_request_instance_is_validated_again(
    world: World, change: dict[str, Any]
) -> None:
    valid = ProposeSequenceRequest.model_validate(asked(world))
    forged = [
        valid.model_copy(update=change),
        ProposeSequenceRequest.model_construct(**{**dict(valid), **change}),
    ]

    for request in forged:
        with pytest.raises(InvalidSequenceRequest, match=next(iter(change))):
            contract(world).propose(request)
    with pytest.raises(InvalidSequenceRequest, match="direction"):
        fields = {key: value for key, value in dict(valid).items() if key != "direction"}
        contract(world).propose(ProposeSequenceRequest.model_construct(**fields))
    assert world.pool.built == 0


def test_a_reversed_range_built_without_validation_keeps_its_own_code(world: World) -> None:
    valid = ProposeSequenceRequest.model_validate(asked(world))
    reversed_range = SequenceRange.model_construct(source_id=world.source_id, start=4, end=1)

    with pytest.raises(InvalidSequenceRange):
        contract(world).propose(valid.model_copy(update={"sequence": reversed_range}))


def edit_seed_then(world: World, stop_at: int) -> Callable[[], bool]:
    seen = 0

    def stop() -> bool:
        nonlocal seen
        seen += 1
        if seen == stop_at:
            (stored,) = world.stored(0)
            moved = stored.model_copy(
                update={"geometry": BboxGeometry(x=1, y=1, width=2, height=2)}
            )
            world.annotations.update(world.job.id, [moved])
            return True
        return False

    return stop


@pytest.mark.parametrize("stop_at", [2, 6], ids=["mid-run", "after-the-last-answer"])
def test_a_seed_changed_while_cancelling_is_stale_not_cancelled(world: World, stop_at: int) -> None:
    with pytest.raises(ProposalStale):
        contract(world).propose(asked(world), should_stop=edit_seed_then(world, stop_at))
    assert world.pool.open == 0


def test_propose_propagation_reports_a_seed_changed_while_stopping_as_stale(world: World) -> None:
    seed = world.seed(0)

    with pytest.raises(ProposalStale):
        propose_propagation(
            world.workspace,
            job_id=world.job.id,
            connection_id=world.connection.id,
            seeds=[seed],
            sequence=SequenceRange(source_id=world.source_id, start=0, end=5),
            direction=FORWARD,
            pool=world.pool,  # type: ignore[arg-type]
            should_stop=edit_seed_then(world, 2),
        )


def test_a_runtime_mismatch_does_not_hide_a_refusal_of_the_plan(world: World) -> None:
    with pytest.raises(JobNotFound):
        contract(world).propose(asked(world, job_id=str(uuid4()), runtime="transformers"))
    assert world.pool.built == 0


def test_check_plans_without_running_and_refuses_what_propose_refuses(world: World) -> None:
    labeling = contract(world)

    checked = labeling.check(asked(world))
    with pytest.raises(ProposalStale):
        labeling.check(asked(world, runtime="another-driver"))
    with pytest.raises(InvalidSequenceRequest):
        labeling.check(asked(world, direction=...))
    unasked = InferenceConnectionService(world.workspace).create(
        "unasked",
        connection_type=ConnectionType.HTTP,
        model_id="acme/video",
        model_revision="r1",
        endpoint_url="http://localhost:9",
    )
    with pytest.raises(InferenceConnectionNotSetUp):
        labeling.check(asked(world, connection_id=str(unasked.id)))

    assert checked.direction is FORWARD
    assert world.pool.built == 0


def test_run_reads_only_a_propose_run_of_the_job(world: World) -> None:
    request = contract(world).check(asked(world))
    row = world.workspace.job_queue.enqueue(
        BackgroundJobSpec(type=SEQUENCE_PROPOSAL_JOB_TYPE, payload=request.model_dump(mode="json"))
    )

    queued = contract(world).run(world.job.id, row.id)
    with pytest.raises(BackgroundJobNotFound):
        contract(world).run(uuid4(), row.id)

    assert (queued.state.value, queued.progress, queued.result) == ("queued", None, None)
