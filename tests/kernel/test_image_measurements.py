"""Kept image measurements: what is reused, what is measured again, and what stops a pass."""

from __future__ import annotations

import io
import multiprocessing
import os
import random
import signal
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, BinaryIO
from uuid import UUID

import pytest
from PIL import Image
from tests.fixtures.media import write_corrupt_image, write_image
from tests.kernel.test_image_signals import Trunk

from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    Asset,
    DatasetMember,
    ImageMeasurement,
    ImageSignalThresholds,
    PublishOutcome,
    UnmeasuredCounts,
    UnmeasuredReason,
)
from visionset.kernel.errors import (
    DatasetNotFound,
    ImageMeasurementSuperseded,
    WorkspaceBusy,
)
from visionset.kernel.services import (
    AnalyticsService,
    ImageMeasurementService,
    QualityService,
    WorkspaceService,
    image_measurement_service,
)


class Counting(PillowImageSignalMeter):
    def __init__(self, settings: dict[str, str | int] | None = None) -> None:
        super().__init__()
        self.decoded = 0
        self._settings = settings

    @property
    def settings(self) -> dict[str, str | int]:
        return self._settings or dict(super().settings)

    def measure(
        self, content: BinaryIO, *, name: str | None = None
    ) -> ImageMeasurement | UnmeasuredReason:
        self.decoded += 1
        return super().measure(content, name=name)


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    made.workspace.close()


def _filled(trunk: Trunk, count: int, start: int = 0) -> None:
    """Distinct images in one transaction: a thousand commits would cost more than the test."""
    with trunk.workspace.unit_of_work() as uow:
        for index in range(start, start + count):
            data = io.BytesIO()
            noise = random.Random(index).randbytes(48 * 40)
            Image.frombytes("L", (48, 40), noise).save(data, "PNG")
            data.seek(0)
            asset = uow.assets.add(
                Asset(
                    project_id=trunk.project.id,
                    content_hash=trunk.workspace.blob_store.put(data),
                    uri=f"/incoming/{index}",
                )
            )
            uow.dataset_members.add(DatasetMember(dataset_id=trunk.dataset_id, asset_id=asset.id))
            trunk.ids[f"{index}"] = asset.id


def _blob(trunk: Trunk, name: str) -> Path:
    with trunk.workspace.unit_of_work() as uow:
        asset = uow.assets.get(trunk.ids[name])
    assert asset is not None
    digest = asset.content_hash
    return trunk.workspace.root / "blobs" / digest[:2] / digest[2:4] / digest


def _replace(trunk: Trunk, name: str, path: Path) -> None:
    with path.open("rb") as stream:
        digest = trunk.workspace.blob_store.put(stream)
    with trunk.workspace.unit_of_work() as uow:
        asset = uow.assets.get(trunk.ids[name])
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"content_hash": digest}))


def _ask(trunk: Trunk, metric: str, mode: str = "read") -> AnalyticsQuery:
    return AnalyticsQuery(
        scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=trunk.dataset_id),
        metric=metric,  # type: ignore[arg-type]
        mode=mode,  # type: ignore[arg-type]
    )


def _after(calls: int) -> Callable[[], bool]:
    asked = iter(range(calls + 1))
    return lambda: next(asked, calls) >= calls


def test_over_a_thousand_images_are_cancelled_resumed_and_only_a_changed_one_is_measured_again(
    trunk: Trunk, tmp_path: Path
) -> None:
    _filled(trunk, 1_005)
    service = AnalyticsService(trunk.workspace)
    refused = service.query(_ask(trunk, "quality_issue_counts", "compute"))
    assert refused.status is AnalyticsStatus.UNAVAILABLE
    assert refused.reason is not None and "1005 images exceed the 1000" in refused.reason

    first = Counting()
    stopped = ImageMeasurementService(trunk.workspace, meter=first).measure(
        trunk.dataset_id, should_stop=_after(700)
    )
    assert (stopped.stopped_early, stopped.measured, stopped.remaining) == (True, 700, 305)
    assert first.decoded == 700

    second = Counting()
    rest = ImageMeasurementService(trunk.workspace, meter=second).measure(trunk.dataset_id)
    assert (rest.stopped_early, rest.reused, rest.measured, rest.remaining) == (False, 700, 305, 0)
    assert second.decoded == 305

    _replace(trunk, "3", write_image(tmp_path / "other.png", size=(40, 40), seed=9_999))
    third = Counting()
    changed = ImageMeasurementService(trunk.workspace, meter=third).measure(trunk.dataset_id)
    assert (changed.reused, changed.measured, third.decoded) == (1_004, 1, 1)
    assert changed.revision != rest.revision

    answered = service.query(_ask(trunk, "quality_issue_counts"))
    assert answered.status is AnalyticsStatus.AVAILABLE
    assert answered.coverage is not None and answered.coverage.measured == 1_005


def test_kept_measurements_give_the_answers_decoding_gives_at_any_threshold(
    trunk: Trunk, tmp_path: Path
) -> None:
    _filled(trunk, 6)
    trunk.add("gone", None)
    trunk.add("corrupt", write_corrupt_image(tmp_path / "corrupt.png"))
    strict = ImageSignalThresholds(min_short_edge=200, min_sharpness=9_000)
    meter = Counting()
    quality = QualityService(trunk.workspace, meter=meter)
    decoded = [quality.assess_image_signals(trunk.dataset_id, one) for one in (None, strict)]
    histogram = AnalyticsService(trunk.workspace).query(
        _ask(trunk, "image_quality_distribution", "compute")
    )
    ImageMeasurementService(trunk.workspace).measure(trunk.dataset_id)

    meter.decoded = 0
    kept = [quality.assess_image_signals(trunk.dataset_id, one) for one in (None, strict)]

    assert kept == decoded
    assert kept[0].unmeasured == UnmeasuredCounts(missing_media=1, undecodable=1)
    assert meter.decoded == 2, "only the corrupt image is tried again, once per report"
    again = AnalyticsService(trunk.workspace).query(
        _ask(trunk, "image_quality_distribution", "compute")
    )
    assert (again.histogram, again.selection) == (histogram.histogram, histogram.selection)


def test_what_cannot_be_measured_is_counted_by_reason_and_tried_again(
    trunk: Trunk, tmp_path: Path
) -> None:
    _filled(trunk, 1)
    trunk.add("gone", None)
    trunk.add("corrupt", write_corrupt_image(tmp_path / "corrupt.png"))
    deep = tmp_path / "deep.png"
    Image.new("I;16", (64, 64), 30_000).save(deep)
    trunk.add("deep", deep)
    service = ImageMeasurementService(trunk.workspace)

    first, second = service.measure(trunk.dataset_id), service.measure(trunk.dataset_id)

    reasons = UnmeasuredCounts(missing_media=1, unsupported_bit_depth=1, undecodable=1)
    assert (first.measured, first.unmeasured, first.remaining) == (1, reasons, 0)
    assert (second.reused, second.measured, second.unmeasured) == (1, 0, reasons)
    status = service.status(trunk.dataset_id)
    assert (status.images, status.measured, status.missing_media) == (4, 1, 1)
    assert (status.unsupported_bit_depth, status.unmeasured) == (1, 1)
    answer = AnalyticsService(trunk.workspace).query(
        _ask(trunk, "image_quality_distribution", "compute")
    )
    assert answer.reason == (
        "1 image(s) whose media is missing; 1 image(s) with an unsupported bit depth; "
        "1 image(s) that do not decode"
    )


def test_a_replaced_or_restored_file_is_judged_by_its_content(trunk: Trunk, tmp_path: Path) -> None:
    _filled(trunk, 2)
    service = ImageMeasurementService(trunk.workspace)
    blob = _blob(trunk, "0")
    original = blob.read_bytes()
    blob.write_bytes(write_image(tmp_path / "wrong.png", size=(50, 50), seed=77).read_bytes())

    assert service.measure(trunk.dataset_id).unmeasured == UnmeasuredCounts(undecodable=1)
    blob.write_bytes(original)
    assert service.measure(trunk.dataset_id).measured == 1

    blob.unlink()
    status = service.status(trunk.dataset_id)
    assert (status.measured, status.missing_media) == (1, 1), "a kept answer never hides a loss"


def test_another_decoder_measures_again(trunk: Trunk, tmp_path: Path) -> None:
    _filled(trunk, 2)
    before = ImageMeasurementService(trunk.workspace).measure(trunk.dataset_id)
    other = ImageMeasurementService(trunk.workspace, meter=Counting({"meter": "other"}))

    assert other.status(trunk.dataset_id).measured == 0
    with pytest.raises(ImageMeasurementSuperseded):
        other.measure(trunk.dataset_id, revision=before.revision)
    assert other.measure(trunk.dataset_id).measured == 2


def test_a_pass_whose_images_change_or_whose_row_is_taken_keeps_nothing_more(
    trunk: Trunk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image_measurement_service, "CHECKPOINT_IMAGES", 2)
    _filled(trunk, 6)
    service = ImageMeasurementService(trunk.workspace)

    def grow(done: int, total: int, unmeasured: UnmeasuredCounts) -> None:
        if done == 3:
            _filled(trunk, 1, start=50)

    with pytest.raises(ImageMeasurementSuperseded):
        service.measure(trunk.dataset_id, on_progress=grow)
    assert service.status(trunk.dataset_id).measured == 2

    with pytest.raises(ImageMeasurementSuperseded):
        service.measure(trunk.dataset_id, still_held=lambda: False)
    assert service.status(trunk.dataset_id).measured == 2
    assert service.measure(trunk.dataset_id).reused == 2


def test_two_passes_at_once_share_what_the_other_kept(
    trunk: Trunk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(image_measurement_service, "CHECKPOINT_IMAGES", 2)
    _filled(trunk, 8)
    meter = Counting()
    raced = False

    def race(done: int, total: int, unmeasured: UnmeasuredCounts) -> None:
        nonlocal raced
        if done == 2 and not raced:
            raced = True
            ImageMeasurementService(trunk.workspace).measure(trunk.dataset_id)

    outcome = ImageMeasurementService(trunk.workspace, meter=meter).measure(
        trunk.dataset_id, on_progress=race
    )

    assert (outcome.measured, outcome.reused, meter.decoded) == (4, 4, 4)


def test_a_limit_bounds_what_one_pass_decodes(trunk: Trunk, tmp_path: Path) -> None:
    _filled(trunk, 3)
    service = ImageMeasurementService(trunk.workspace)

    first = service.measure(trunk.dataset_id, limit=2)
    assert (first.measured, first.remaining, first.stopped_early) == (2, 1, False)
    assert service.measure(trunk.dataset_id, limit=2).remaining == 0


def test_repeated_limited_calls_finish_whatever_cannot_be_measured(
    trunk: Trunk, tmp_path: Path
) -> None:
    _filled(trunk, 6)
    for index in range(5):
        trunk.add(f"bad-{index}", _damaged(tmp_path, index))
        deep = tmp_path / f"deep-{index}.png"
        Image.new("I;16", (64, 64), 30_000 + index).save(deep)
        trunk.add(f"deep-{index}", deep)
    service = ImageMeasurementService(trunk.workspace)

    runs = [service.measure(trunk.dataset_id, limit=2) for _ in range(6)]

    assert runs[-1].remaining == 0
    assert runs[-1].unmeasured == UnmeasuredCounts(unsupported_bit_depth=5, undecodable=5)
    assert service.status(trunk.dataset_id).measured == 6


def _measure_beside(root: Path, dataset_id: UUID, start: float, answers: Any) -> None:
    image_measurement_service.CHECKPOINT_IMAGES = 10
    with WorkspaceService.open(root) as workspace:
        service = ImageMeasurementService(workspace)
        time.sleep(max(0.0, start - time.time()))
        run = service.measure(dataset_id, on_progress=lambda *_: time.sleep(0.005))
    answers.put((run.measured, run.reused))


def test_two_processes_started_together_share_the_work(trunk: Trunk) -> None:
    _filled(trunk, 200)
    context = multiprocessing.get_context("spawn")
    answers = context.Queue()
    start = time.time() + 5
    children = [
        context.Process(
            target=_measure_beside, args=(trunk.workspace.root, trunk.dataset_id, start, answers)
        )
        for _ in range(2)
    ]
    for child in children:
        child.start()
    runs = [answers.get(timeout=60) for _ in children]
    for child in children:
        child.join()

    assert all(measured + reused == 200 for measured, reused in runs)
    assert sum(measured for measured, _ in runs) < 350, "alone, each would decode all 200"


def _damaged(root: Path, index: int) -> Path:
    path = root / f"damaged-{index}.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes([index]) * 40)
    return path


def test_a_store_that_cannot_keep_anything_fails_the_pass(
    trunk: Trunk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _filled(trunk, 1)
    monkeypatch.setattr(
        type(trunk.workspace.derived_results),
        "publish_many",
        lambda *_, **__: PublishOutcome.UNAVAILABLE,
    )
    with pytest.raises(WorkspaceBusy, match="could not be stored"):
        ImageMeasurementService(trunk.workspace).measure(trunk.dataset_id)


def test_reading_writes_nothing(trunk: Trunk, tmp_path: Path) -> None:
    _filled(trunk, 2)
    ImageMeasurementService(trunk.workspace).status(trunk.dataset_id)
    for mode in ("read", "compute"):
        AnalyticsService(trunk.workspace).query(_ask(trunk, "quality_issue_counts", mode))
    trunk.report()
    assert not (trunk.workspace.root / "derived").exists()
    assert trunk.workspace.job_queue.list() == []


def test_launch_answers_the_live_pass_and_a_new_one_once_images_or_a_cancel_moved(
    trunk: Trunk, tmp_path: Path
) -> None:
    _filled(trunk, 1)
    service = ImageMeasurementService(trunk.workspace)
    queue = trunk.workspace.job_queue

    first = service.launch(trunk.dataset_id)
    assert service.launch(trunk.dataset_id).id == first.id
    assert service.status(trunk.dataset_id).job == first

    _filled(trunk, 1, start=1)
    moved = service.launch(trunk.dataset_id)
    assert moved.id != first.id

    queue.claim("w", job_id=moved.id)
    queue.request_cancel(moved.id)
    assert service.launch(trunk.dataset_id).id not in (first.id, moved.id)
    with pytest.raises(DatasetNotFound):
        service.launch(UUID(int=0))


def _measure_slowly(root: Path, dataset_id: UUID) -> None:
    image_measurement_service.CHECKPOINT_IMAGES = 2
    with WorkspaceService.open(root) as workspace:
        ImageMeasurementService(workspace).measure(
            dataset_id, on_progress=lambda *_: time.sleep(0.05)
        )


def test_a_killed_process_leaves_what_it_kept(trunk: Trunk, tmp_path: Path) -> None:
    _filled(trunk, 60)
    service = ImageMeasurementService(trunk.workspace)
    child = multiprocessing.get_context("spawn").Process(
        target=_measure_slowly, args=(trunk.workspace.root, trunk.dataset_id)
    )
    child.start()
    deadline = time.monotonic() + 60
    while service.status(trunk.dataset_id).measured < 4 and time.monotonic() < deadline:
        time.sleep(0.02)
    assert child.pid is not None
    os.kill(child.pid, signal.SIGKILL)
    child.join()

    kept = service.status(trunk.dataset_id).measured
    assert 4 <= kept < 60
    rest = service.measure(trunk.dataset_id)
    assert rest.reused >= kept and rest.reused + rest.measured == 60
