"""``visionset job`` — the commands that make the lifecycle drivable."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import (
    ingested_batch,
    jobs_of,
    ok,
    payload,
    plain,
    run,
    runner,
    started_batch,
    usage_error,
    workspace,
)
from tests.cli.test_batch_commands import (
    _connection,
    _FailsAfter,
    _FakePool,
    _FakePredictor,
    _queue_pre_label_run,
)
from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import error as mcp_error
from tests.mcp._flow import payload as mcp_payload

from visionset.cli.main import app
from visionset.inference import prelabel as prelabel_module
from visionset.jobs import prelabel
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetProgress,
    BackgroundJob,
    BackgroundJobSpec,
    BackgroundJobState,
    GeometryType,
)
from visionset.kernel.services import WORKSPACE_ENV_VAR, WorkspaceService


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


@pytest.fixture()
def predicting(monkeypatch: pytest.MonkeyPatch) -> _FakePredictor:
    """``test_batch_commands``'s fixture, redefined here: an imported fixture
    shadowed by a same-named parameter reads as an unused import to ruff."""
    predictor = _FakePredictor()
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(predictor, produces=frozenset({GeometryType.BBOX})),
    )
    return predictor


def _assets(root: Path, job: str) -> list[str]:
    return [line.split()[0] for line in ok(root, "job", "next", job, "-n", "100").splitlines()[1:]]


# --- list --------------------------------------------------------------------


def test_a_draft_batch_has_no_jobs(root: Path, tmp_path: Path) -> None:
    _, batch = ingested_batch(root, tmp_path)
    result = run(root, "job", "list", "--batch", batch)
    assert result.stdout.splitlines() == ["ID  STATE  ASSETS  ASSIGNEE"]
    assert "approve it first" in result.stderr


def test_list_leads_with_the_id(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)
    rows = ok(root, "job", "list", "--batch", batch).splitlines()
    assert rows[0].split() == ["ID", "STATE", "ASSETS", "ASSIGNEE"]
    assert [line.split()[1:] for line in rows[1:]] == [
        ["pending", "3", "-"],
        ["pending", "3", "-"],
    ]


def test_list_json_names_the_batch_each_job_belongs_to(root: Path, tmp_path: Path) -> None:
    # ``task_group_id`` is absent and ``batch_id`` is here instead, because the
    # batch is what leads to the pinned schema the work is judged against.
    _, batch = started_batch(root, tmp_path)
    item = payload(root, "job", "list", "--batch", batch)["items"][0]
    assert item["batch_id"] == batch
    assert "task_group_id" not in item


# --- next --------------------------------------------------------------------


def test_next_hands_back_the_assets_awaiting_annotation(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)
    job = jobs_of(root, batch)[0]
    assert len(_assets(root, job)) == 3


def test_next_bounds_what_it_returns(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    assert payload(root, "job", "next", job, "-n", "2")["total"] == 2


def test_next_is_stable_across_two_calls(root: Path, tmp_path: Path) -> None:
    # Order is the stored position, not insertion luck.
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    assert _assets(root, job) == _assets(root, job)


def test_a_count_of_zero_exits_two(root: Path, tmp_path: Path) -> None:
    # ``next_pending`` refuses a non-positive count with a bare ``ValueError``.
    _, batch = started_batch(root, tmp_path)
    assert run(root, "job", "next", jobs_of(root, batch)[0], "-n", "0").exit_code == 2


def test_next_says_so_when_nothing_is_left(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    for asset in _assets(root, job):
        ok(root, "job", "mark", job, asset, "--progress", "annotated")
    result = run(root, "job", "next", job)
    assert result.exit_code == 0, result.output
    assert "nothing left" in result.stderr


# --- progress ----------------------------------------------------------------


def test_progress_names_every_state_the_enum_has(root: Path, tmp_path: Path) -> None:
    # The columns are read off ``AssetProgress``, so a sixth state cannot be
    # silently missing from the table.
    _, batch = started_batch(root, tmp_path)
    header = ok(root, "job", "progress", jobs_of(root, batch)[0]).splitlines()[0].split()
    assert header == [state.value.upper() for state in AssetProgress] + ["TOTAL"]


def test_progress_json_agrees_with_the_wire_shape(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)
    counts = payload(root, "job", "progress", jobs_of(root, batch)[0])
    assert counts["unannotated"] == 3
    assert counts["total"] == 3


# --- start, mark, complete ---------------------------------------------------


def test_start_takes_a_pending_job(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    assert payload(root, "job", "start", jobs_of(root, batch)[0])["state"] == "in_progress"


def test_mark_records_the_state(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    asset = _assets(root, job)[0]
    assert payload(root, "job", "mark", job, asset, "--progress", "skipped") == {
        "asset_id": asset,
        "progress": "skipped",
    }


def test_an_unknown_progress_state_exits_two_listing_the_real_ones(
    root: Path, tmp_path: Path
) -> None:
    # The choices are read off the kernel's ``MARK_TRANSITIONS``, so the refusal
    # names every legal value without this module restating them.
    _, batch = started_batch(root, tmp_path)
    result = run(root, "job", "mark", jobs_of(root, batch)[0], str(uuid4()), "--progress", "bogus")
    assert result.exit_code == 2, result.output
    assert "annotated" in usage_error(result)


def test_pre_labeled_is_not_a_progress_choice(root: Path, tmp_path: Path) -> None:
    # Only a model's labels land an asset there, never a marker move (#953).
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    result = run(root, "job", "mark", job, str(uuid4()), "--progress", "pre_labeled")
    assert result.exit_code == 2, result.output
    assert "'pre_labeled' is not one of" in usage_error(result)
    assert "pre_labeled" not in run(root, "job", "mark", "--help").output


def test_mark_help_names_the_legal_moves_from_each_state() -> None:
    # #1455: `accepted` was offered with nothing saying it is reachable only from
    # `review_pending`, so a bulk accept of pre-labeled assets failed on every one.
    shown = runner.invoke(app, ["job", "mark", "--help"]).stdout
    text = " ".join(re.sub("[│╭╮╰╯─]", " ", plain(shown)).split())
    assert "pre_labeled -> annotated, skipped, unannotated" in text
    assert "review_pending -> accepted, annotated" in text
    assert "confirm-pre-labeled" in text


def test_marking_an_asset_that_is_not_in_the_job_exits_one(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    result = run(root, "job", "mark", job, str(uuid4()), "--progress", "annotated")
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_marking_into_a_batch_nobody_opened_exits_one(root: Path, tmp_path: Path) -> None:
    # The batch gate fires before the value is even looked at.
    _, batch = ingested_batch(root, tmp_path)
    ok(root, "batch", "approve", batch)
    job = jobs_of(root, batch)[0]
    result = run(root, "job", "mark", job, str(uuid4()), "--progress", "annotated")
    assert result.exit_code == 1, result.output


def test_completing_with_an_unsettled_asset_exits_one(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    result = run(root, "job", "complete", job)
    assert result.exit_code == 1, result.output
    assert "Error:" in result.stderr


def test_completing_a_job_does_not_complete_its_batch(root: Path, tmp_path: Path) -> None:
    # One machine in two places is one too many: ``batch complete`` derives that
    # itself, and refuses while any job is outstanding.
    name, batch = started_batch(root, tmp_path, jobs_of=3)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    for asset in _assets(root, job):
        ok(root, "job", "mark", job, asset, "--progress", "annotated")
    ok(root, "job", "complete", job)
    assert payload(root, "batch", "list", "-p", name)["items"][0]["state"] == "in_annotation"


# --- pre-label ---------------------------------------------------------------


def test_job_pre_label_writes_the_named_jobs_untouched_assets(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)
    job, other = jobs_of(root, batch)
    connection = _connection(root)

    result = run(root, "job", "pre-label", job, connection)

    assert result.exit_code == 0, result.output
    assert result.stdout == "3\n"
    assert "Pre-labeling 3/3 asset(s) (100%)\n" in result.stderr
    assert "Pre-labeled 3 asset(s), wrote 3 annotation(s)." in result.stderr
    assert payload(root, "job", "progress", job)["pre_labeled"] == 3
    assert payload(root, "job", "progress", other)["pre_labeled"] == 0


def test_job_pre_label_json_emits_the_report(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    outcome = payload(root, "job", "pre-label", job, _connection(root))

    assert [item["job_id"] for item in outcome["items"]] == [job]
    assert outcome["items"][0]["outcome"]["annotations_written"] == 6
    assert outcome["annotations_written"] == 6


def test_job_pre_label_failure_prints_the_report_and_exits_1(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(_FailsAfter(0), produces=frozenset({GeometryType.BBOX})),
    )
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    result = run(root, "job", "pre-label", job, _connection(root), "--json")

    assert result.exit_code == 1, result.output
    (item,) = json.loads(result.stdout)["items"]
    assert item["status"] == "failed"
    assert item["error"]["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"


def test_job_pre_label_refuses_a_live_run_asked_differently(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    connection = _connection(root)
    _queue_pre_label_run(root, batch, connection, minimum_confidence=0.9)

    result = run(root, "job", "pre-label", job, connection, "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "PRE_LABEL_RUN_CONFLICT"


@pytest.mark.parametrize(
    ("option", "message"),
    [
        ("sign", "is not CLASS=FLOOR"),
        ("=0.5", "is not CLASS=FLOOR"),
        ("sign=high", "not a number"),
    ],
)
def test_a_malformed_class_floor_is_a_usage_error_before_anything_runs(
    root: Path, tmp_path: Path, predicting: _FakePredictor, option: str, message: str
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    result = run(
        root, "job", "pre-label", job, _connection(root), "--class-minimum-confidence", option
    )

    assert result.exit_code == 2
    assert message in usage_error(result)
    assert predicting.minimum_confidences == []


def test_a_class_given_two_floors_is_a_usage_error(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    result = run(
        root,
        "job",
        "pre-label",
        job,
        _connection(root),
        "--class-minimum-confidence",
        "sign=0.1",
        "--class-minimum-confidence",
        "sign=0.2",
    )

    assert result.exit_code == 2
    assert "two floors" in usage_error(result)


def test_job_pre_label_applies_a_class_floor_and_asks_the_model_at_the_lowest(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    connection = _connection(root)

    kept = payload(
        root,
        "job",
        "pre-label",
        job,
        connection,
        "--minimum-confidence",
        "0.95",
        "--class-minimum-confidence",
        "sign=0.9",
    )

    assert kept["annotations_written"] == 6
    assert set(predicting.minimum_confidences) == {0.9}


def test_job_pre_label_class_floor_above_the_score_writes_nothing(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    dropped = payload(
        root,
        "job",
        "pre-label",
        job,
        _connection(root),
        "--minimum-confidence",
        "0.1",
        "--class-minimum-confidence",
        "sign=0.91",
    )

    assert dropped["annotations_written"] == 0


def test_job_pre_label_refuses_an_unknown_class_before_the_model_is_asked(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]

    result = run(
        root,
        "job",
        "pre-label",
        job,
        _connection(root),
        "--class-minimum-confidence",
        "plane=0.5",
        "--json",
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"
    assert predicting.minimum_confidences == []


def test_batch_and_project_pre_label_take_the_class_floor_too(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, batch = started_batch(root, tmp_path)
    connection = _connection(root)

    refused = run(
        root,
        "batch",
        "pre-label",
        batch,
        connection,
        "--class-minimum-confidence",
        "plane=0.5",
        "--json",
    )
    assert json.loads(refused.stdout)["error"]["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"

    refused = run(
        root,
        "project",
        "pre-label",
        name,
        connection,
        "--class-minimum-confidence",
        "plane=0.5",
        "--json",
    )
    assert json.loads(refused.stdout)["error"]["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"
    assert predicting.minimum_confidences == []


def test_job_pre_label_refuses_a_completed_job(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    for asset in _assets(root, job):
        ok(root, "job", "mark", job, asset, "--progress", "annotated")
    ok(root, "job", "complete", job)

    result = run(root, "job", "pre-label", job, _connection(root))

    assert result.exit_code == 1, result.output
    assert result.stdout == ""


def test_job_help_lists_pre_label() -> None:
    assert "pre-label" in runner.invoke(app, ["job", "--help"]).stdout


# --- confirm-pre-labeled -----------------------------------------------------


def test_confirm_pre_labeled_settles_a_pre_labeled_batch_in_one_call(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    """#1455: a pre-labeled batch could only finish after one `job mark` per asset."""
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "pre-label", job, _connection(root))
    assert run(root, "batch", "finish", batch).exit_code == 1

    result = run(root, "job", "confirm-pre-labeled", job)

    assert result.exit_code == 0, result.output
    assert result.stdout == "6\n"
    assert "Confirmed 6 pre-labeled asset(s) unseen." in result.stderr
    assert payload(root, "job", "progress", job)["annotated"] == 6
    listed = payload(root, "batch", "assets", batch)["items"]
    assert {(a["progress"], a["bulk_confirmed"]) for a in listed} == {("annotated", True)}
    ok(root, "batch", "finish", batch)


def test_confirm_pre_labeled_json_names_what_a_threshold_left(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "pre-label", job, _connection(root))

    outcome = payload(root, "job", "confirm-pre-labeled", job, "--min-confidence", "0.95")

    assert outcome == {
        "job_id": job,
        "min_confidence": 0.95,
        "confirmed": [],
        "below_threshold": 6,
        "unscored": 0,
        "not_model_labeled": 0,
    }
    assert payload(root, "job", "progress", job)["pre_labeled"] == 6


def test_confirm_pre_labeled_bounds_the_threshold(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    result = run(root, "job", "confirm-pre-labeled", job, "--min-confidence", "1.5")
    assert result.exit_code == 2, result.output


# --- cancel-pre-label ----------------------------------------------------------


def test_cancel_pre_label_settles_a_queued_run_and_answers_the_job(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    assert "has no pre-labeling run" in run(root, "job", "cancel-pre-label", job).output
    with WorkspaceService.open(root) as service:
        queued = service.job_queue.enqueue(
            BackgroundJobSpec(
                type=PRE_LABEL_JOB_TYPE,
                payload=prelabel.payload_for(UUID(job), UUID(batch), UUID(_connection(root)), 0.35),
                idempotent=True,
            )
        )

    cancelled = payload(root, "job", "cancel-pre-label", job)

    assert cancelled["id"] == job
    assert cancelled["pre_label_run"]["job_id"] == str(queued.id)
    assert cancelled["pre_label_run"]["state"] == "cancelled"
    assert payload(root, "job", "cancel-pre-label", job) == cancelled
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(root))
    via_mcp = mcp_payload(mcp_call("cancel_pre_label", job_id=job))
    assert via_mcp["pre_label_run"] == cancelled["pre_label_run"]


def test_cancel_pre_label_refuses_an_unknown_job_with_mcps_code(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unknown = str(uuid4())
    result = run(root, "job", "cancel-pre-label", unknown, "--json")
    assert result.exit_code == 1
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(root))
    mcp_code = mcp_error(mcp_call("cancel_pre_label", job_id=unknown))["code"]
    assert json.loads(result.stdout)["error"]["code"] == mcp_code == "JOB_NOT_FOUND"


# --- abandon-pre-label ---------------------------------------------------------

ELSEWHERE = "inline:elsewhere:4242:1:another-machine"


def _running_elsewhere(root: Path, tmp_path: Path) -> tuple[str, str, str]:
    _, batch = started_batch(root, tmp_path)
    (job,) = jobs_of(root, batch)
    with WorkspaceService.open(root) as service:
        row = service.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=prelabel.payload_for(UUID(job), UUID(batch), UUID(_connection(root)), 0.35),
                state=BackgroundJobState.RUNNING,
                attempt=1,
                worker=ELSEWHERE,
                started_at=datetime.now(UTC),
            )
        )
    assert row is not None
    return batch, job, str(row.id)


def _run_state(root: Path, run_id: str) -> BackgroundJobState:
    with WorkspaceService.open(root) as service:
        row = service.job_queue.get(UUID(run_id))
    assert row is not None
    return row.state


def test_job_list_shows_the_owner_a_recovery_is_scoped_to(root: Path, tmp_path: Path) -> None:
    batch, _job, run_id = _running_elsewhere(root, tmp_path)
    seen = payload(root, "job", "list", "--batch", batch)["items"][0]["pre_label_run"]
    assert (seen["job_id"], seen["owner"], seen["owner_liveness"]) == (
        run_id,
        ELSEWHERE,
        "unknown",
    )


@pytest.mark.parametrize("answer", ["n\n", "\n", None], ids=["no", "default", "no-stdin"])
def test_abandon_pre_label_declined_at_the_prompt_refuses_and_changes_nothing(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None
) -> None:
    monkeypatch.setattr("visionset.cli.jobs._stdin_is_terminal", lambda: True)
    _batch, job, run_id = _running_elsewhere(root, tmp_path)

    result = run(
        root,
        "job",
        "abandon-pre-label",
        job,
        "--run",
        run_id,
        "--owner",
        ELSEWHERE,
        "--json",
        input=answer,
    )

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "CONFIRMATION_REQUIRED"
    said = " ".join(plain(result.stderr).split())
    assert run_id in said and ELSEWHERE in said
    assert _run_state(root, run_id) is BackgroundJobState.RUNNING


def test_abandon_pre_label_answered_yes_settles_the_run(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("visionset.cli.jobs._stdin_is_terminal", lambda: True)
    _batch, job, run_id = _running_elsewhere(root, tmp_path)

    result = run(
        root, "job", "abandon-pre-label", job, "--run", run_id, "--owner", ELSEWHERE, input="y\n"
    )

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{run_id}\n"
    assert _run_state(root, run_id) is BackgroundJobState.FAILED


def test_abandon_pre_label_with_yes_answers_the_job_and_its_settled_run(
    root: Path, tmp_path: Path
) -> None:
    _batch, job, run_id = _running_elsewhere(root, tmp_path)

    found = payload(
        root, "job", "abandon-pre-label", job, "--run", run_id, "--owner", ELSEWHERE, "--yes"
    )

    assert found["id"] == job
    run_seen = found["pre_label_run"]
    assert (run_seen["job_id"], run_seen["state"], run_seen["error_code"]) == (
        run_id,
        "failed",
        "PRE_LABEL_RUN_ABANDONED",
    )
    assert (run_seen["owner"], run_seen["owner_liveness"]) == (None, None)


def test_abandon_pre_label_under_a_stale_reading_is_refused(root: Path, tmp_path: Path) -> None:
    _batch, job, run_id = _running_elsewhere(root, tmp_path)

    for argv in (
        ("--run", str(uuid4()), "--owner", ELSEWHERE),
        ("--run", run_id, "--owner", "inline:elsewhere:1:1:another-machine"),
    ):
        result = run(root, "job", "abandon-pre-label", job, *argv, "--yes", "--json")
        assert result.exit_code == 1, result.output
        assert json.loads(result.stdout)["error"]["code"] == "PRE_LABEL_RUN_STALE"
    assert _run_state(root, run_id) is BackgroundJobState.RUNNING
