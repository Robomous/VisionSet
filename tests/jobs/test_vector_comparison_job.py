"""The vector-comparison handler through the queue: its result, a cancel, and vectors that move."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Executor, Future
from pathlib import Path
from typing import Any

import pytest
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_analytics_similarity import APART, ELSEWHERE, NEAR, NEAR_TOO, _embed
from tests.kernel.test_annotation_conformance import Fixture
from tests.kernel.test_embedding import MODEL

from visionset.jobs import JobRunner, vector_comparison
from visionset.jobs.context import close_workspaces
from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.domain import (
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.services import VectorComparisonService
from visionset.kernel.services.vector_comparison_service import HeldVectors


class InlineExecutor(Executor):
    """Runs now, on this thread, so a test can act in the middle of a comparison."""

    def submit(  # type: ignore[override]
        self, fn: Any, /, *args: Any, **kwargs: Any
    ) -> Future[Any]:
        future: Future[Any] = Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except BaseException as exc:  # noqa: BLE001
            future.set_exception(exc)
        return future


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made, (first, second, third, _) = _seeded(tmp_path)
    _embed(made, {first: NEAR, second: NEAR_TOO, third: APART})
    yield made
    close_workspaces()
    made.workspace.close()


def _scope(fixture: Fixture) -> AnalyticsScopeRef:
    return AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=fixture.dataset_id)


def _run(fixture: Fixture) -> tuple[VectorComparisonService, BackgroundJob]:
    service = VectorComparisonService(fixture.workspace)
    return service, service.launch(_scope(fixture), MODEL)


def _drained(fixture: Fixture, job: BackgroundJob) -> BackgroundJob:
    JobRunner(
        fixture.workspace.job_queue,
        fixture.workspace.root,
        executor_factory=lambda _: InlineExecutor(),
        progress_min_interval_s=0,
        error_code=error_code,
    ).drain()
    found = fixture.workspace.job_queue.get(job.id)
    assert found is not None
    return found


def _during(monkeypatch: pytest.MonkeyPatch, act: Any) -> None:
    """One vector a block, and ``act`` while the second block is compared."""

    class Watched(ExactBlockComparer):
        seen = 0

        def within(self, block: Any, threshold: float) -> list[int]:
            self.seen += 1
            if self.seen == 2:
                act()
            return super().within(block, threshold)

    monkeypatch.setattr(vector_comparison, "vector_block_comparer", lambda: Watched(1))


def test_a_run_keeps_the_comparison_and_says_what_it_did(fixture: Fixture) -> None:
    service, job = _run(fixture)

    done = _drained(fixture, job)

    status = service.status(_scope(fixture), MODEL)
    assert done.state is BackgroundJobState.SUCCEEDED
    assert (done.processed, done.total) == (3, 3)
    assert done.result == {
        "scope": {"kind": "dataset", "id": str(fixture.dataset_id)},
        "revision": status.revision,
        "vectors": 3,
        "stale": 0,
        "missing": 1,
        "pairs": 3,
        "reused": False,
        "stopped_early": False,
    }
    assert status.compared and status.job == done
    again = _drained(fixture, service.launch(_scope(fixture), MODEL))
    assert again.id != done.id and again.result["reused"] is True


def test_a_cancel_between_blocks_settles_cancelled_and_keeps_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    _during(monkeypatch, lambda: fixture.workspace.job_queue.request_cancel(job.id))

    stopped = _drained(fixture, job)

    assert stopped.state is BackgroundJobState.CANCELLED
    assert stopped.result["stopped_early"] is True
    assert (stopped.processed, stopped.result["pairs"]) == (2, 2)
    assert not service.status(_scope(fixture), MODEL).compared


def test_a_cancel_during_the_last_check_settles_cancelled_and_keeps_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    _during(monkeypatch, lambda: None)
    listed = HeldVectors.held
    lists = 0

    def held(self: HeldVectors, asset_ids: Any) -> Any:
        nonlocal lists
        lists += 1
        found = listed(self, asset_ids)
        if lists == 2:
            fixture.workspace.job_queue.request_cancel(job.id)
        return found

    monkeypatch.setattr(HeldVectors, "held", held)

    stopped = _drained(fixture, job)

    assert lists == 2
    assert stopped.state is BackgroundJobState.CANCELLED
    assert stopped.result["stopped_early"] is True
    assert (stopped.processed, stopped.result["pairs"]) == (3, 3)
    assert not service.status(_scope(fixture), MODEL).compared


def test_a_run_whose_vectors_moved_fails_by_name(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    _during(monkeypatch, lambda: _embed(fixture, {fixture.assets[3]: ELSEWHERE}))

    failed = _drained(fixture, job)

    assert failed.state is BackgroundJobState.FAILED
    assert failed.error_code == "VECTOR_COMPARISON_SUPERSEDED"
    assert not service.status(_scope(fixture), MODEL).compared


def test_a_run_whose_row_was_settled_under_it_keeps_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    service, job = _run(fixture)
    abandoned = BackgroundJobOutcome(state=BackgroundJobState.FAILED, error="abandoned")
    _during(monkeypatch, lambda: fixture.workspace.job_queue.finish(job.id, abandoned))

    assert _drained(fixture, job).error == "abandoned"
    assert not service.status(_scope(fixture), MODEL).compared


def test_the_handler_is_idempotent_and_says_when_it_stopped() -> None:
    assert (vector_comparison.HANDLER.idempotent, vector_comparison.HANDLER.reports_stop) == (
        True,
        True,
    )
