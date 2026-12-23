"""Bulk confirmation of a job's pre-labeled frames (#1455)."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from tests.kernel.test_batch_asset_page import Fixture

from visionset.kernel.domain import Annotation, AssetProgress, BboxGeometry, BySize
from visionset.kernel.errors import (
    AssetNotWritable,
    BatchNotComplete,
    BatchNotInAnnotation,
    JobFinished,
)
from visionset.kernel.services import DatasetService


@pytest.fixture()
def fx(tmp_path: Path):  # noqa: ANN201
    fixture = Fixture(tmp_path)
    try:
        yield fixture
    finally:
        fixture.close()


def _progress(fx: Fixture, job: UUID) -> dict[UUID, AssetProgress]:
    return dict(fx.jobs.get(job).progress)


def _bulk(fx: Fixture, batch: UUID) -> dict[UUID, bool]:
    placed, _ = fx.batches.asset_page(batch)
    return {one.asset.id: one.bulk_confirmed for one in placed}


def test_a_pre_labeled_batch_finishes_once_its_frames_are_confirmed_in_bulk(fx: Fixture) -> None:
    assets = fx.assets(3)
    batch, job = fx.open_batch(assets)
    for asset in assets:
        fx.pre_label(job, asset, 0.9, 0.8)
    with pytest.raises(BatchNotComplete):
        fx.batches.finish(batch)

    found = fx.jobs.confirm_pre_labeled(job)

    assert found.confirmed == tuple(assets)
    assert (found.below_threshold, found.unscored, found.min_confidence) == (0, 0, None)
    assert set(_progress(fx, job).values()) == {AssetProgress.ANNOTATED}
    fx.batches.finish(batch)
    promoted = DatasetService(fx.workspace).promote(batch)
    assert {asset.id for asset in promoted} == set(assets)


def test_the_labels_are_untouched_and_stay_the_models(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    _, job = fx.open_batch([asset])
    fx.pre_label(job, asset, 0.7)
    before = fx.annotations.for_asset(job, asset)

    fx.jobs.confirm_pre_labeled(job)

    after = fx.annotations.for_asset(job, asset)
    assert after == before
    assert {(a.provenance, a.model_ref, a.confidence) for a in after} == {("model", "stub@1", 0.7)}


def test_it_rides_only_the_confirm_edge_and_never_lands_accepted(fx: Fixture) -> None:
    labeled, skipped, bare, judged = fx.assets(4)
    batch, job = fx.open_batch([labeled, skipped, bare, judged])
    fx.pre_label(job, labeled, 0.9)
    fx.pre_label(job, skipped, 0.9)
    fx.jobs.mark(job, skipped, AssetProgress.SKIPPED)
    fx.pre_label(job, judged, 0.9)
    fx.jobs.mark(job, judged, AssetProgress.ANNOTATED)

    found = fx.jobs.confirm_pre_labeled(job)

    assert found.confirmed == (labeled,)
    assert _progress(fx, job) == {
        labeled: AssetProgress.ANNOTATED,
        skipped: AssetProgress.SKIPPED,
        bare: AssetProgress.UNANNOTATED,
        judged: AssetProgress.ANNOTATED,
    }
    assert AssetProgress.ACCEPTED not in _progress(fx, job).values()
    assert _bulk(fx, batch) == {labeled: True, skipped: False, bare: False, judged: False}


def test_a_threshold_passes_over_low_and_unscored_frames(fx: Fixture) -> None:
    strong, weak, unscored, edge = fx.assets(4)
    batch, job = fx.open_batch([strong, weak, unscored, edge])
    fx.pre_label(job, strong, 0.9, 0.8)
    fx.pre_label(job, weak, 0.9, 0.3)
    fx.annotations.enter_unreviewed(
        job, [_model_label(unscored, 0.95), _model_label(unscored, None)]
    )
    fx.pre_label(job, edge, 0.5)

    found = fx.jobs.confirm_pre_labeled(job, min_confidence=0.5)

    assert found.confirmed == (strong, edge)
    assert (found.below_threshold, found.unscored, found.min_confidence) == (1, 1, 0.5)
    progress = _progress(fx, job)
    assert progress[weak] is AssetProgress.PRE_LABELED
    assert progress[unscored] is AssetProgress.PRE_LABELED
    assert _bulk(fx, batch) == {strong: True, weak: False, unscored: False, edge: True}


def _model_label(asset: UUID, score: float | None) -> Annotation:
    return Annotation(
        asset_id=asset,
        label_class="sign",
        schema_version=1,
        geometry=BboxGeometry(x=0, y=0, width=4, height=4),
        provenance="model",
        model_ref="stub@1",
        confidence=score,
    )


def test_the_next_move_on_a_bulk_confirmed_frame_clears_the_mark(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    batch, job = fx.open_batch([asset])
    fx.pre_label(job, asset, 0.9)
    fx.jobs.confirm_pre_labeled(job)
    assert _bulk(fx, batch) == {asset: True}

    fx.jobs.mark(job, asset, AssetProgress.REVIEW_PENDING)

    assert _bulk(fx, batch) == {asset: False}


def test_nothing_pre_labeled_confirms_nothing(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    batch, job = fx.open_batch([asset])

    found = fx.jobs.confirm_pre_labeled(job)

    assert found.confirmed == ()
    assert _progress(fx, job) == {asset: AssetProgress.UNANNOTATED}
    assert _bulk(fx, batch) == {asset: False}


def test_a_finished_job_is_refused(fx: Fixture) -> None:
    done, other = fx.assets(2)
    batch = fx.batches.create(fx.project, "two", [done, other])
    fx.batches.approve(batch.id, BySize(size=1))
    fx.batches.start(batch.id)
    first, _ = fx.batches.jobs(batch.id)
    fx.jobs.start(first.id)
    fx.pre_label(first.id, done, 0.9)
    fx.jobs.mark(first.id, done, AssetProgress.SKIPPED)
    fx.jobs.complete(first.id)

    with pytest.raises(JobFinished):
        fx.jobs.confirm_pre_labeled(first.id)


def test_a_batch_not_in_annotation_is_refused(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    batch = fx.batches.create(fx.project, "approved", [asset])
    fx.batches.approve(batch.id)
    (job,) = fx.batches.jobs(batch.id)

    with pytest.raises(BatchNotInAnnotation):
        fx.jobs.confirm_pre_labeled(job.id)


def test_a_threshold_outside_the_unit_interval_is_refused(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    _, job = fx.open_batch([asset])
    for threshold in (
        -0.1,
        1.5,
    ):
        with pytest.raises(ValueError, match="min_confidence"):
            fx.jobs.confirm_pre_labeled(job, min_confidence=threshold)
            pytest.fail(f"{threshold!r} was accepted")


def _open(fx: Fixture, name: str, assets: list[UUID]) -> tuple[UUID, UUID]:
    batch = fx.batches.create(fx.project, name, assets)
    fx.batches.approve(batch.id)
    fx.batches.start(batch.id)
    (job,) = fx.batches.jobs(batch.id)
    fx.jobs.start(job.id)
    return batch.id, job.id


def test_a_frame_another_batch_emptied_is_not_confirmed_as_a_negative(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    _, first = _open(fx, "first", [asset])
    _, second = _open(fx, "second", [asset])
    fx.pre_label(first, asset, 0.9)
    fx.annotations.delete(second, [label.id for label in fx.annotations.for_asset(second, asset)])
    assert _progress(fx, first) == {asset: AssetProgress.PRE_LABELED}

    found = fx.jobs.confirm_pre_labeled(first)

    assert (found.confirmed, found.not_model_labeled) == ((), 1)
    assert _progress(fx, first) == {asset: AssetProgress.PRE_LABELED}


def test_a_frame_carrying_a_persons_label_is_not_confirmed(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    _, first = _open(fx, "first", [asset])
    _, second = _open(fx, "second", [asset])
    fx.pre_label(first, asset, 0.9)
    fx.annotations.add(
        second,
        [
            _model_label(asset, None).model_copy(
                update={"provenance": "human", "model_ref": None, "confidence": None}
            )
        ],
    )

    found = fx.jobs.confirm_pre_labeled(first, min_confidence=0.5)

    assert (found.confirmed, found.not_model_labeled) == ((), 1)


@pytest.mark.parametrize("confirmed", [True, False], ids=["bulk-confirmed", "unjudged"])
def test_a_bulk_confirmation_protects_the_labels_from_another_batchs_replacing_run(
    fx: Fixture, confirmed: bool
) -> None:
    (asset,) = fx.assets(1)
    _, first = _open(fx, "first", [asset])
    fx.pre_label(first, asset, 0.9)
    _, second = _open(fx, "second", [asset])
    assert _progress(fx, second) == {asset: AssetProgress.PRE_LABELED}
    if confirmed:
        fx.jobs.confirm_pre_labeled(first)

    def replace() -> object:
        return fx.annotations.enter_unreviewed(
            second, [_model_label(asset, 0.5)], replacing=[asset]
        )

    if confirmed:
        with pytest.raises(AssetNotWritable):
            replace()
    else:
        replace()


def test_deleting_the_last_label_of_a_bulk_confirmed_frame_clears_the_mark(fx: Fixture) -> None:
    (asset,) = fx.assets(1)
    batch, job = fx.open_batch([asset])
    fx.pre_label(job, asset, 0.9)
    fx.jobs.confirm_pre_labeled(job)

    fx.annotations.delete(job, [label.id for label in fx.annotations.for_asset(job, asset)])

    assert _progress(fx, job) == {asset: AssetProgress.UNANNOTATED}
    assert _bulk(fx, batch) == {asset: False}
