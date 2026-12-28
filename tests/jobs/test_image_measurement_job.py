"""The image-measurement handler through the queue: cancel, resume, and a row taken away."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import Executor, Future
from pathlib import Path
from typing import Any

import pytest
from tests.kernel.test_image_measurements import _filled
from tests.kernel.test_image_signals import Trunk

from visionset.jobs import JobRunner, image_measurement
from visionset.jobs.context import close_workspaces
from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobState,
    ItemFailure,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.services import ImageMeasurementService, image_measurement_service


class InlineExecutor(Executor):
    """Runs now, on this thread, so a test can act in the middle of a decode."""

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
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    close_workspaces()
    made.workspace.close()


def _drain(trunk: Trunk) -> None:
    JobRunner(
        trunk.workspace.job_queue,
        trunk.workspace.root,
        executor_factory=lambda _: InlineExecutor(),
        progress_min_interval_s=0,
        error_code=error_code,
    ).drain()


def _during(monkeypatch: pytest.MonkeyPatch, nth: int, act: object) -> None:
    """Call ``act`` while the ``nth`` image is being decoded."""
    seen = 0
    measure = PillowImageSignalMeter.measure

    def watched(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal seen
        seen += 1
        if seen == nth:
            act()  # type: ignore[operator]
        return measure(self, *args, **kwargs)

    monkeypatch.setattr(PillowImageSignalMeter, "measure", watched)


def _row(trunk: Trunk, job: BackgroundJob) -> BackgroundJob:
    found = trunk.workspace.job_queue.get(job.id)
    assert found is not None
    return found


def test_a_cancel_during_a_decode_keeps_what_was_measured_and_the_next_run_continues(
    trunk: Trunk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _filled(trunk, 10)
    trunk.add("gone", None)
    service = ImageMeasurementService(trunk.workspace)
    first = service.launch(trunk.dataset_id)
    _during(monkeypatch, 4, lambda: trunk.workspace.job_queue.request_cancel(first.id))

    _drain(trunk)

    stopped = _row(trunk, first)
    assert stopped.state is BackgroundJobState.CANCELLED
    assert (stopped.processed, stopped.total) == (5, 11)
    assert (stopped.result["measured"], stopped.result["remaining"]) == (4, 6)
    assert stopped.failures == (ItemFailure(name="missing_media", reason="1 image(s)"),)

    second = service.launch(trunk.dataset_id)
    assert second.id != first.id
    _drain(trunk)

    done = _row(trunk, second)
    assert done.state is BackgroundJobState.SUCCEEDED
    assert (done.result["reused"], done.result["measured"], done.result["remaining"]) == (4, 6, 0)
    assert service.status(trunk.dataset_id).job == done


def test_a_run_whose_row_was_settled_under_it_publishes_nothing(
    trunk: Trunk, monkeypatch: pytest.MonkeyPatch
) -> None:
    _filled(trunk, 4)
    service = ImageMeasurementService(trunk.workspace)
    job = service.launch(trunk.dataset_id)
    abandoned = BackgroundJobOutcome(state=BackgroundJobState.FAILED, error="abandoned")
    _during(monkeypatch, 2, lambda: trunk.workspace.job_queue.finish(job.id, abandoned))

    _drain(trunk)

    assert _row(trunk, job).error == "abandoned"
    assert service.status(trunk.dataset_id).measured == 0


def test_a_run_whose_images_moved_fails_by_name_and_keeps_its_checkpoints(
    trunk: Trunk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image_measurement_service, "CHECKPOINT_IMAGES", 2)
    _filled(trunk, 6)
    service = ImageMeasurementService(trunk.workspace)
    job = service.launch(trunk.dataset_id)
    _during(monkeypatch, 3, lambda: _filled(trunk, 1, start=50))

    _drain(trunk)

    failed = _row(trunk, job)
    assert (failed.state, failed.error_code) == (
        BackgroundJobState.FAILED,
        "IMAGE_MEASUREMENT_SUPERSEDED",
    )
    assert service.status(trunk.dataset_id).measured == 2


def test_the_handler_is_idempotent_and_says_when_it_stopped() -> None:
    assert (image_measurement.HANDLER.idempotent, image_measurement.HANDLER.reports_stop) == (
        True,
        True,
    )
