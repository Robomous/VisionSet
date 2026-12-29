"""The answer-refresh handler through the queue: its result, a cancel, and a dataset that moves."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.jobs.test_vector_comparison_job import _drained
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_annotation_conformance import Fixture

from visionset.jobs import analytics_refresh
from visionset.jobs.context import close_workspaces
from visionset.kernel.domain import (
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
)
from visionset.kernel.services import AnalyticsRefreshService, analytics_refresh_service
from visionset.kernel.services._analytics_answers import KEPT_QUERIES

_TOTAL = len(KEPT_QUERIES)


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made, _ = _seeded(tmp_path)
    yield made
    close_workspaces()
    made.workspace.close()


def _run(fixture: Fixture) -> tuple[AnalyticsRefreshService, BackgroundJob]:
    service = AnalyticsRefreshService(fixture.workspace)
    return service, service.launch(fixture.dataset_id)


def _while_measuring(monkeypatch: pytest.MonkeyPatch, answer: int, act: Any) -> None:
    measured = analytics_refresh_service._measured
    seen = 0

    def watched(*args: Any) -> Any:
        nonlocal seen
        seen += 1
        if seen == answer:
            act()
        return measured(*args)

    monkeypatch.setattr(analytics_refresh_service, "_measured", watched)


def test_a_run_keeps_every_answer_and_says_what_it_did(fixture: Fixture) -> None:
    service, job = _run(fixture)
    fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[0])

    done = _drained(fixture, job)

    status = service.status(fixture.dataset_id)
    assert done.state is BackgroundJobState.SUCCEEDED
    assert (done.processed, done.total) == (_TOTAL, _TOTAL)
    assert done.result is not None
    assert len(str(done.result.pop("revision"))) == 64
    assert done.result == {
        "dataset_id": str(fixture.dataset_id),
        "answers": _TOTAL,
        "reused": 0,
        "computed": _TOTAL,
        "too_large": 0,
        "stopped_early": False,
    }
    assert (status.kept, status.current, status.job and status.job.id) == (_TOTAL, True, done.id)
    again = _drained(fixture, service.launch(fixture.dataset_id))
    assert again.id != done.id
    assert again.result is not None and again.result["reused"] == _TOTAL


@pytest.mark.parametrize("answer", [2, _TOTAL], ids=["between answers", "during the last"])
def test_a_cancel_settles_cancelled_and_keeps_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, answer: int
) -> None:
    service, job = _run(fixture)
    _while_measuring(
        monkeypatch, answer, lambda: fixture.workspace.job_queue.request_cancel(job.id)
    )

    stopped = _drained(fixture, job)

    assert stopped.state is BackgroundJobState.CANCELLED
    assert stopped.result is not None and stopped.result["stopped_early"] is True
    assert stopped.processed == answer
    assert service.status(fixture.dataset_id).kept == 0


def test_a_run_whose_dataset_changed_fails_by_name(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    _while_measuring(
        monkeypatch,
        2,
        lambda: fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[0]),
    )

    failed = _drained(fixture, job)

    assert failed.state is BackgroundJobState.FAILED
    assert failed.error_code == "ANALYTICS_REFRESH_SUPERSEDED"
    assert service.status(fixture.dataset_id).kept == 0


def test_a_run_whose_row_was_settled_under_it_keeps_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    abandoned = BackgroundJobOutcome(state=BackgroundJobState.FAILED, error="abandoned")
    _while_measuring(monkeypatch, 2, lambda: fixture.workspace.job_queue.finish(job.id, abandoned))

    assert _drained(fixture, job).error == "abandoned"
    assert service.status(fixture.dataset_id).kept == 0


def test_the_handler_is_idempotent_and_says_when_it_stopped() -> None:
    handler = analytics_refresh.HANDLER
    assert (handler.idempotent, handler.reports_stop) == (True, True)
