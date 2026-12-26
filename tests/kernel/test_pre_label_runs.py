"""A batch's view of the pre-labeling run most recently asked against it.

The half of "a reopened dialog can tell what happened" that has no HTTP in it: a
job row is where a run's progress and outcome live, and `PreLabelRun` is that
row read as the thing it is about. `tests/kernel/test_connection_jobs.py` is the
same projection over a connection instead of a batch; this file is its sibling.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from visionset.kernel.domain import (
    ANNOTATION_JOB_KEY,
    BATCH_JOB_KEY,
    CONNECTION_JOB_KEY,
    PRE_LABEL_JOB_TYPE,
    WEIGHT_DOWNLOAD_JOB_TYPE,
    BackgroundJob,
    BackgroundJobOutcome,
    BackgroundJobSpec,
    BackgroundJobState,
    PreLabelFingerprint,
    PreLabelRange,
    PreLabelRun,
    assets_in_range,
    connection_job_payload,
    pre_label_job_payload,
    window_digest,
)
from visionset.kernel.services import BatchService, JobService, WorkspaceService


@pytest.fixture()
def workspace(tmp_path: Path) -> Iterator[WorkspaceService]:
    made = WorkspaceService.init(tmp_path / "ws", name="prelabel-runs")
    try:
        yield made
    finally:
        made.close()


@pytest.fixture()
def batches(workspace: WorkspaceService) -> BatchService:
    return BatchService(workspace)


def enqueue_run(
    workspace: WorkspaceService, batch_id: UUID, job_id: UUID | None = None
) -> BackgroundJob:
    return workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=PRE_LABEL_JOB_TYPE,
            payload=pre_label_job_payload(job_id or uuid4(), batch_id, uuid4(), 0.35),
            idempotent=True,
        )
    )


# --- the mapping ----------------------------------------------------------------


def test_a_job_row_reads_as_assets() -> None:
    """`processed` and `total` are the run's assets, named once, here."""
    batch_id = uuid4()
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), batch_id, uuid4(), 0.35),
        state=BackgroundJobState.RUNNING,
        processed=12,
        total=48,
    )

    run = PreLabelRun.of(job)

    assert run.batch_id == batch_id
    assert run.job_id == job.id
    assert run.state is BackgroundJobState.RUNNING
    assert (run.assets_processed, run.assets_total) == (12, 48)


def test_progress_is_clamped_to_its_total() -> None:
    """The two counts can disagree by a cosmetic amount; a listing must not 500."""
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        processed=50,
        total=48,
    )

    assert PreLabelRun.of(job).assets_processed == 48


def test_the_type_refuses_progress_above_its_total() -> None:
    with pytest.raises(ValueError, match="cannot have processed"):
        PreLabelRun(
            batch_id=uuid4(),
            annotation_job_id=uuid4(),
            job_id=uuid4(),
            state=BackgroundJobState.RUNNING,
            assets_processed=50,
            assets_total=48,
        )


def test_another_kind_of_job_is_not_a_pre_label_run() -> None:
    job = BackgroundJob(
        type=WEIGHT_DOWNLOAD_JOB_TYPE, payload=connection_job_payload(uuid4()), processed=3
    )

    with pytest.raises(ValueError, match="not a 'annotation.pre_label'"):
        PreLabelRun.of(job)


def test_a_job_naming_no_batch_is_refused() -> None:
    job = BackgroundJob(type=PRE_LABEL_JOB_TYPE, payload={}, processed=3)

    with pytest.raises(ValueError, match="names no batch"):
        PreLabelRun.of(job)


def test_a_run_names_the_annotation_job_it_is_over() -> None:
    job_id, batch_id = uuid4(), uuid4()
    payload = pre_label_job_payload(job_id, batch_id, uuid4(), 0.35)
    assert payload[ANNOTATION_JOB_KEY] == str(job_id)
    assert payload[BATCH_JOB_KEY] == str(batch_id)
    row = BackgroundJob(
        id=uuid4(), type=PRE_LABEL_JOB_TYPE, state=BackgroundJobState.QUEUED, payload=payload
    )
    assert PreLabelRun.of(row).annotation_job_id == job_id


def test_a_row_naming_no_annotation_job_is_refused_and_skipped(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    """A row enqueued before the key existed is not a run this build can attribute."""
    batch_id = uuid4()
    legacy = workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=PRE_LABEL_JOB_TYPE,
            payload={
                BATCH_JOB_KEY: str(batch_id),
                CONNECTION_JOB_KEY: str(uuid4()),
                "minimum_confidence": 0.35,
            },
            idempotent=True,
        )
    )
    with pytest.raises(ValueError, match="annotation job"):
        PreLabelRun.of(legacy)
    assert batches.pre_label_runs() == {}


# --- the handler's own outcome ---------------------------------------------------


def test_the_outcome_is_null_before_the_job_settles() -> None:
    """A queued or running job has no result yet — nothing to read it out of."""
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        state=BackgroundJobState.RUNNING,
        processed=3,
        total=8,
    )

    run = PreLabelRun.of(job)

    assert run.stopped_early is None
    assert run.assets_labeled is None
    assert run.regions_discarded is None
    assert run.regions_out_of_bounds is None
    assert run.annotations_replaced is None
    assert run.assets_protected is None


def test_a_succeeded_run_carries_the_handlers_outcome() -> None:
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        state=BackgroundJobState.SUCCEEDED,
        processed=8,
        total=8,
        result={
            "assets_considered": 8,
            "assets_labeled": 6,
            "annotations_written": 9,
            "model_ref": "some/model@abc123",
            "stopped_early": False,
            "assets_skipped": 1,
            "regions_discarded": 2,
            "regions_out_of_bounds": 1,
            "annotations_replaced": 4,
            "assets_protected": 3,
        },
    )

    run = PreLabelRun.of(job)

    assert run.stopped_early is False
    assert run.assets_labeled == 6
    assert run.regions_discarded == 2
    assert run.regions_out_of_bounds == 1
    assert run.annotations_replaced == 4
    assert run.assets_protected == 3


def test_a_pre_label_result_ignores_boolean_and_malformed_counts() -> None:
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        state=BackgroundJobState.SUCCEEDED,
        result={
            "assets_labeled": True,
            "regions_discarded": "two",
            "regions_out_of_bounds": 1.0,
            "annotations_replaced": True,
            "assets_protected": False,
        },
    )

    run = PreLabelRun.of(job)

    assert run.assets_labeled is None
    assert run.regions_discarded is None
    assert run.regions_out_of_bounds is None
    assert run.annotations_replaced is None
    assert run.assets_protected is None


def test_a_failed_run_keeps_the_sentence_and_has_no_outcome() -> None:
    """A failure never reaches the point of building a result dict."""
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        state=BackgroundJobState.FAILED,
        error="the model server is unreachable",
        processed=3,
        total=8,
    )

    run = PreLabelRun.of(job)

    assert run.error == "the model server is unreachable"
    assert run.stopped_early is None
    assert run.assets_labeled is None


def test_a_cancelled_run_still_carries_its_outcome() -> None:
    """Stopping partway is a coherent outcome, not the absence of one."""
    job = BackgroundJob(
        type=PRE_LABEL_JOB_TYPE,
        payload=pre_label_job_payload(uuid4(), uuid4(), uuid4(), 0.35),
        state=BackgroundJobState.CANCELLED,
        processed=12,
        total=48,
        result={
            "stopped_early": True,
            "assets_labeled": 4,
            "regions_discarded": 0,
            "regions_out_of_bounds": 0,
        },
    )

    run = PreLabelRun.of(job)

    assert run.state is BackgroundJobState.CANCELLED
    assert (run.assets_processed, run.assets_total) == (12, 48)
    assert run.stopped_early is True
    assert run.assets_labeled == 4


# --- what a batch reports, through the service ------------------------------------


def test_a_batch_with_no_pre_label_run_reports_none(batches: BatchService) -> None:
    assert batches.latest_pre_label_job(uuid4()) is None
    assert batches.pre_label_runs() == {}


def test_a_queued_run_is_already_visible(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    batch_id = uuid4()
    job = enqueue_run(workspace, batch_id)

    run = batches.latest_pre_label_job(batch_id)

    assert run is not None
    assert run.job_id == job.id
    assert run.state is BackgroundJobState.QUEUED


def test_a_settled_run_stays_readable(workspace: WorkspaceService, batches: BatchService) -> None:
    """`live_job`'s counterpart is state-restricted; this one is not, on purpose:
    a dialog reopened after a run finished needs *that* run, not only a live one.
    """
    batch_id = uuid4()
    job = enqueue_run(workspace, batch_id)
    workspace.job_queue.claim("worker-1")
    workspace.job_queue.finish(
        job.id,
        BackgroundJobOutcome(
            state=BackgroundJobState.SUCCEEDED,
            result={
                "stopped_early": False,
                "assets_labeled": 3,
                "regions_discarded": 1,
                "regions_out_of_bounds": 2,
            },
            processed=5,
            total=5,
        ),
    )

    run = batches.latest_pre_label_job(batch_id)

    assert run is not None
    assert run.state is BackgroundJobState.SUCCEEDED
    assert run.assets_labeled == 3
    assert run.regions_discarded == 1
    assert run.regions_out_of_bounds == 2


def test_a_cancelled_run_reports_how_far_it_got(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    batch_id = uuid4()
    job = enqueue_run(workspace, batch_id)
    workspace.job_queue.claim("worker-1")
    workspace.job_queue.finish(
        job.id,
        BackgroundJobOutcome(
            state=BackgroundJobState.CANCELLED,
            result={
                "stopped_early": True,
                "assets_labeled": 4,
                "regions_discarded": 0,
                "regions_out_of_bounds": 0,
            },
            processed=12,
            total=48,
        ),
    )

    run = batches.latest_pre_label_job(batch_id)

    assert run is not None
    assert run.state is BackgroundJobState.CANCELLED
    assert (run.assets_processed, run.assets_total) == (12, 48)
    assert run.stopped_early is True


def test_a_failed_run_keeps_the_sentence_that_says_why(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    batch_id = uuid4()
    job = enqueue_run(workspace, batch_id)
    workspace.job_queue.claim("worker-1")
    workspace.job_queue.finish(
        job.id,
        BackgroundJobOutcome(
            state=BackgroundJobState.FAILED, error="the model server is unreachable"
        ),
    )

    run = batches.latest_pre_label_job(batch_id)

    assert run is not None
    assert run.state is BackgroundJobState.FAILED
    assert run.error == "the model server is unreachable"


def test_the_newest_run_is_the_one_reported(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    """A batch pre-labeled twice reports the second attempt, not the first."""
    batch_id = uuid4()
    enqueue_run(workspace, batch_id)
    second = enqueue_run(workspace, batch_id)

    run = batches.latest_pre_label_job(batch_id)

    assert run is not None
    assert run.job_id == second.id


def settle_run(
    workspace: WorkspaceService,
    batch_id: UUID,
    job_id: UUID,
    state: BackgroundJobState,
    processed: int,
) -> BackgroundJob:
    """One run of that job, claimed and settled, whose result carries no counts."""
    row = enqueue_run(workspace, batch_id, job_id)
    workspace.job_queue.claim("worker-1")
    workspace.job_queue.finish(
        row.id,
        BackgroundJobOutcome(
            state=state,
            processed=processed,
            total=processed,
            error="the model stopped" if state is BackgroundJobState.FAILED else None,
        ),
    )
    return row


@pytest.mark.parametrize(
    "worked",
    [BackgroundJobState.SUCCEEDED, BackgroundJobState.CANCELLED, BackgroundJobState.FAILED],
)
def test_runs_with_nothing_to_do_do_not_hide_the_run_that_did_the_work(
    workspace: WorkspaceService, batches: BatchService, worked: BackgroundJobState
) -> None:
    batch_id, job_id, sibling = uuid4(), uuid4(), uuid4()
    settle_run(workspace, batch_id, job_id, BackgroundJobState.SUCCEEDED, 9)
    mine = settle_run(workspace, batch_id, job_id, worked, 5)
    settle_run(workspace, batch_id, job_id, BackgroundJobState.SUCCEEDED, 0)
    settle_run(workspace, batch_id, job_id, BackgroundJobState.SUCCEEDED, 0)
    empty = settle_run(workspace, batch_id, sibling, BackgroundJobState.SUCCEEDED, 0)

    of_jobs = JobService(workspace).pre_label_runs()

    assert of_jobs[job_id].job_id == mine.id
    assert of_jobs[sibling].job_id == empty.id
    assert batches.pre_label_runs()[batch_id].job_id == mine.id


@pytest.mark.parametrize(
    "state",
    [
        BackgroundJobState.QUEUED,
        BackgroundJobState.RUNNING,
        BackgroundJobState.CANCELLED,
        BackgroundJobState.FAILED,
    ],
)
def test_a_newest_run_that_did_not_succeed_is_shown_even_with_no_frame_processed(
    workspace: WorkspaceService, batches: BatchService, state: BackgroundJobState
) -> None:
    batch_id, job_id = uuid4(), uuid4()
    settle_run(workspace, batch_id, job_id, BackgroundJobState.SUCCEEDED, 5)
    if state in (BackgroundJobState.QUEUED, BackgroundJobState.RUNNING):
        newest = enqueue_run(workspace, batch_id, job_id)
        if state is BackgroundJobState.RUNNING:
            workspace.job_queue.claim("worker-1")
    else:
        newest = settle_run(workspace, batch_id, job_id, state, 0)

    for run in (
        batches.latest_pre_label_job(batch_id),
        JobService(workspace).latest_pre_label_run(job_id),
    ):
        assert run is not None
        assert (run.job_id, run.state) == (newest.id, state)


def test_another_batchs_run_is_not_returned(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    mine, theirs = uuid4(), uuid4()
    enqueue_run(workspace, theirs)

    assert batches.latest_pre_label_job(mine) is None


def test_pre_label_runs_reads_the_queue_once_for_every_batch(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    """One query answers every row of a listing rather than one per batch."""
    one, two = uuid4(), uuid4()
    job_one = enqueue_run(workspace, one)
    job_two = enqueue_run(workspace, two)

    runs = batches.pre_label_runs()

    assert runs[one].job_id == job_one.id
    assert runs[two].job_id == job_two.id


def test_a_run_naming_no_batch_is_skipped(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    """A batch listing is the wrong place to discover a malformed row."""
    made = uuid4()
    workspace.job_queue.enqueue(
        BackgroundJobSpec(type=PRE_LABEL_JOB_TYPE, payload={}, idempotent=True)
    )
    enqueue_run(workspace, made)

    assert set(batches.pre_label_runs()) == {made}


def test_other_job_types_are_not_read_as_pre_label_runs(
    workspace: WorkspaceService, batches: BatchService
) -> None:
    workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=WEIGHT_DOWNLOAD_JOB_TYPE, payload=connection_job_payload(uuid4()), idempotent=True
        )
    )

    assert batches.pre_label_runs() == {}


# --- what a job reports, through the service --------------------------------------


def test_a_job_remembers_its_own_run_and_not_its_siblings(tmp_path: Path) -> None:
    from tests.inference.test_prelabel import Fixture

    fixture = Fixture(tmp_path)
    try:
        jobs = JobService(fixture.workspace)
        sibling = uuid4()
        mine = enqueue_run(fixture.workspace, fixture.batch.id, fixture.job_id)
        enqueue_run(fixture.workspace, fixture.batch.id, sibling)

        latest = jobs.latest_pre_label_run(fixture.job_id)
        assert latest is not None
        assert latest.job_id == mine.id
        live = jobs.live_job(fixture.job_id, job_type=PRE_LABEL_JOB_TYPE)
        assert live is not None
        assert live.id == mine.id
        assert set(jobs.pre_label_runs()) == {fixture.job_id, sibling}
    finally:
        fixture.close()


def test_a_jobs_newest_run_is_the_one_reported(workspace: WorkspaceService) -> None:
    """A job pre-labeled twice reports the second attempt, not the first."""
    job_id = uuid4()
    first = enqueue_run(workspace, uuid4(), job_id)
    workspace.job_queue.request_cancel(first.id)
    second = enqueue_run(workspace, uuid4(), job_id)

    latest = JobService(workspace).latest_pre_label_run(job_id)

    assert latest is not None
    assert latest.job_id == second.id


# --- resuming -------------------------------------------------------------------


def _fingerprint(**overrides: object) -> PreLabelFingerprint:
    fields: dict[str, object] = {
        "schema_version": 1,
        "connection_id": UUID(int=1),
        "model_id": "acme/detector",
        "model_revision": "abc123",
        "minimum_confidence": 0.35,
        "tasks": ["detect"],
        "prompt": "text_detect",
        "geometries": ["bbox"],
        "label_policy": "multi_label",
        "replace_model_labels": False,
        "assets": window_digest([(UUID(int=2), "hash-a"), (UUID(int=3), "hash-b")]),
    }
    return PreLabelFingerprint.model_validate({**fields, **overrides})


def _settled_run(
    workspace: WorkspaceService,
    job_id: UUID,
    state: BackgroundJobState,
    fingerprint: PreLabelFingerprint | None,
    **result: object,
) -> BackgroundJob:
    row = enqueue_run(workspace, uuid4(), job_id)
    workspace.job_queue.claim("w", job_id=row.id)
    stored = {} if fingerprint is None else {"fingerprint": fingerprint.to_json()}
    workspace.job_queue.finish(
        row.id,
        BackgroundJobOutcome(
            state=state,
            result={**stored, **result},  # type: ignore[arg-type]
            error=None if state is BackgroundJobState.SUCCEEDED else "stopped",
        ),
        worker="w",
    )
    return row


def test_the_interrupted_run_is_the_latest_that_recorded_its_inputs_unless_it_succeeded(
    workspace: WorkspaceService,
) -> None:
    jobs, job_id = JobService(workspace), uuid4()
    assert jobs.interrupted_pre_label_run(job_id) is None

    stopped = _settled_run(workspace, job_id, BackgroundJobState.CANCELLED, _fingerprint())
    _settled_run(workspace, job_id, BackgroundJobState.FAILED, None)
    enqueue_run(workspace, uuid4(), job_id)
    assert jobs.interrupted_pre_label_run(job_id) == (stopped.id, _fingerprint())
    assert jobs.interrupted_pre_label_run(uuid4()) is None

    workspace.job_queue.request_cancel(jobs.live_job(job_id, job_type=PRE_LABEL_JOB_TYPE).id)  # type: ignore[union-attr]
    _settled_run(workspace, job_id, BackgroundJobState.SUCCEEDED, _fingerprint())
    assert jobs.interrupted_pre_label_run(job_id) is None


def test_a_fingerprint_names_each_input_that_differs() -> None:
    recorded = _fingerprint()

    assert recorded.differences(_fingerprint()) == ()
    assert recorded.differences(
        _fingerprint(model_revision="def456", asset_range={"start": 0, "count": 2})
    ) == ("model_revision", "asset_range")
    assert recorded.differences(
        _fingerprint(
            tasks=["classify"],
            prompt="class_list",
            geometries=["bbox", "polygon"],
            label_policy="single_label",
            replace_model_labels=True,
        )
    ) == ("tasks", "prompt", "geometries", "label_policy", "replace_model_labels")
    swapped = window_digest([(UUID(int=3), "hash-b"), (UUID(int=2), "hash-a")])
    rewritten = window_digest([(UUID(int=2), "hash-a"), (UUID(int=3), "hash-c")])
    assert recorded.differences(_fingerprint(assets=swapped)) == ("assets",)
    assert recorded.differences(_fingerprint(assets=rewritten)) == ("assets",)
    assert PreLabelFingerprint.read({"fingerprint": {"model_id": "x"}}) is None
    assert PreLabelFingerprint.read({"fingerprint": recorded.to_json()}) == recorded


def test_a_range_is_a_window_over_the_jobs_order_ending_at_its_last_asset() -> None:
    order = [UUID(int=n) for n in range(5)]

    assert assets_in_range(order, None) == tuple(order)
    assert assets_in_range(order, PreLabelRange(start=3, count=4)) == tuple(order[3:])
    assert assets_in_range(order, PreLabelRange(start=1, count=2)) == tuple(order[1:3])


def test_a_windowed_success_only_resolves_an_interrupted_run_with_equal_inputs(
    workspace: WorkspaceService,
) -> None:
    jobs, job_id = JobService(workspace), uuid4()
    first = _fingerprint(asset_range={"start": 0, "count": 2})
    different = _fingerprint(asset_range={"start": 2, "count": 2})
    stopped = _settled_run(workspace, job_id, BackgroundJobState.CANCELLED, first)
    _settled_run(workspace, job_id, BackgroundJobState.SUCCEEDED, different)
    assert jobs.interrupted_pre_label_run(job_id) == (stopped.id, first)
    _settled_run(workspace, job_id, BackgroundJobState.SUCCEEDED, first)
    assert jobs.interrupted_pre_label_run(job_id) is None


def test_a_run_without_a_receipt_that_only_removed_labels_is_not_passed_over(
    workspace: WorkspaceService,
) -> None:
    """Rows settled before the receipt existed: written 0 alone does not mean nothing
    changed, a replacing run may have removed labels."""
    jobs, job_id = JobService(workspace), uuid4()
    fingerprint = _fingerprint(replace_model_labels=True)
    stopped = _settled_run(
        workspace,
        job_id,
        BackgroundJobState.CANCELLED,
        fingerprint,
        annotations_written=0,
        annotations_replaced=2,
    )

    assert jobs.interrupted_pre_label_run(job_id) == (stopped.id, fingerprint)


def test_a_windowed_success_never_hides_a_whole_job_run(
    workspace: WorkspaceService,
) -> None:
    jobs, job_id = JobService(workspace), uuid4()
    window = {"start": 0, "count": 10}
    whole = _settled_run(workspace, job_id, BackgroundJobState.CANCELLED, _fingerprint())
    _settled_run(
        workspace,
        job_id,
        BackgroundJobState.SUCCEEDED,
        _fingerprint(model_revision="rev2", replace_model_labels=True, asset_range=window),
    )
    _settled_run(workspace, job_id, BackgroundJobState.FAILED, _fingerprint(asset_range=window))

    assert jobs.interrupted_pre_label_run(job_id) == (whole.id, _fingerprint())

    _settled_run(workspace, job_id, BackgroundJobState.SUCCEEDED, _fingerprint())
    windowed = _settled_run(
        workspace, job_id, BackgroundJobState.CANCELLED, _fingerprint(asset_range=window)
    )
    assert jobs.interrupted_pre_label_run(job_id) == (
        windowed.id,
        _fingerprint(asset_range=window),
    )
