"""An inline tracking run is the row REST would have queued, settled by whoever ran it."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.inference.test_track_proposals import Clip, car

from visionset.inference import record_tracking_run
from visionset.kernel import BackgroundJobNotFound, TrackProposalsNotReady
from visionset.kernel.domain import (
    TRACK_PROPOSAL_JOB_TYPE,
    BackgroundJob,
    BackgroundJobState,
    SequenceRange,
    TrackingMode,
)
from visionset.kernel.errors import LocalInferenceUnavailable, TrackingModeUnsupported
from visionset.kernel.services import TrackService


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def _run(clip: Clip, **overrides: Any) -> tuple[UUID, Any]:
    arguments: dict[str, Any] = {
        "job_id": clip.job_id,
        "connection_id": clip.connection.id,
        "sequence": SequenceRange(source_id=clip.source_id, start=0, end=5),
        "pool": clip.pool,
        **overrides,
    }
    return record_tracking_run(clip.workspace, **arguments)


def _row(clip: Clip, run_id: UUID) -> BackgroundJob:
    row = clip.workspace.job_queue.get(run_id)
    assert row is not None
    return row


def test_a_run_settles_succeeded_and_reads_back_as_proposed(clip: Clip) -> None:
    recorded: list[UUID] = []
    run_id, proposed = _run(clip, on_recorded=recorded.append)

    assert recorded == [run_id]
    row = _row(clip, run_id)
    assert row.type == TRACK_PROPOSAL_JOB_TYPE
    assert row.state is BackgroundJobState.SUCCEEDED
    assert (row.processed, row.total) == (6, 6)
    read = TrackService(clip.workspace).proposals(clip.job_id, run_id)
    assert (read.run_id, read.proposals) == (run_id, proposed)
    assert TrackService(clip.workspace).proposals(clip.job_id).proposals == proposed
    assert TrackService(clip.workspace).list(clip.source_id) == []


def test_a_cancel_request_on_the_row_stops_the_run_and_reads_as_not_ready(clip: Clip) -> None:
    run_id, proposed = _run(clip, on_recorded=clip.workspace.job_queue.request_cancel)

    assert proposed is None
    assert _row(clip, run_id).state is BackgroundJobState.CANCELLED
    with pytest.raises(TrackProposalsNotReady, match="cancelled"):
        TrackService(clip.workspace).proposals(clip.job_id, run_id)


def test_the_caller_stopping_settles_the_row_cancelled(clip: Clip) -> None:
    run_id, proposed = _run(clip, should_stop=lambda: True)

    assert proposed is None
    assert _row(clip, run_id).state is BackgroundJobState.CANCELLED


def test_a_failed_run_is_settled_failed_with_its_code_and_raised(
    clip: Clip, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorded: list[UUID] = []

    def broken(*_: object, **__: object) -> None:
        raise LocalInferenceUnavailable("the detector went away")

    monkeypatch.setattr("visionset.inference.tracking_run.propose_tracks", broken)
    with pytest.raises(LocalInferenceUnavailable):
        _run(clip, on_recorded=recorded.append)

    row = _row(clip, recorded[0])
    assert row.state is BackgroundJobState.FAILED
    assert row.error_code == "LOCAL_INFERENCE_UNAVAILABLE"
    with pytest.raises(TrackProposalsNotReady, match="failed"):
        TrackService(clip.workspace).proposals(clip.job_id, row.id)


def test_a_refused_run_writes_no_row(clip: Clip) -> None:
    with pytest.raises(TrackingModeUnsupported):
        _run(clip, mode=TrackingMode.MASK_PROPAGATION)

    assert clip.workspace.job_queue.list(types={TRACK_PROPOSAL_JOB_TYPE}) == []
    with pytest.raises(BackgroundJobNotFound):
        TrackService(clip.workspace).proposals(clip.job_id)
