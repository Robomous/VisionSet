"""The annotation loop: ``get_job``, the lifecycle, iteration and per-asset progress."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import anyio
import pytest
from mcp.client import Client
from tests.mcp._flow import BBOX, call, error, ingested, open_batch, payload, tool_schemas
from tests.mcp.test_batch_tools import _connection, _FakePredictor, _predicting

from visionset.jobs import prelabel
from visionset.kernel.adapters.sqlite_progress_reporter import DEFAULT_MIN_INTERVAL_S
from visionset.kernel.domain import PRE_LABEL_JOB_TYPE, BackgroundJobSpec
from visionset.kernel.services import JobService, WorkspaceService
from visionset.mcp._progress import call_cancelled
from visionset.mcp.main import server


def _add(job_id: str, asset_id: str) -> dict[str, Any]:
    """Write one box and hand back the whole answer, `job_started` included."""
    return payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "model",
                    "model_ref": "probe@1",
                }
            ],
        )
    )


def _annotate(job_id: str, asset_id: str) -> None:
    _add(job_id, asset_id)


def _seeded_correction(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[str, str]:
    """A `pending` job whose one asset already carries a label. Returns `(job, asset)`.

    Annotate a batch, close it, and correct it: `initial_progress` starts an
    already-labeled asset at `annotated`, so the correction's job opens seeded
    and settled without anybody having written into it. It is the only shape in
    which a `pending` job holds annotations, which makes it the fixture for every
    write that addresses one.

    Human provenance, not `_annotate`'s: a model-only asset now seeds
    `pre_labeled` rather than `annotated`, and this fixture is for the settled
    case.
    """
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "human",
                }
            ],
        )
    )
    payload(call("complete_job", job_id=job_id))
    payload(call("complete_batch", batch_id=batch_id))

    correction = str(
        payload(call("create_correction_batch", batch_id=batch_id, name="fixes"))["id"]
    )
    approved = payload(call("approve_batch", batch_id=correction))
    payload(call("start_batch", batch_id=correction))
    return str(approved["jobs"][0]["id"]), asset_id


def test_a_job_names_the_batch_and_the_schema_its_work_is_judged_against(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # An `AnnotationJob` records only its task group, so `batch_id` is added here
    # — without it a caller holding a job id has no route to the pinned version.
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=2)
    job = payload(call("get_job", job_id=job_id))
    assert job["batch_id"] == batch_id
    assert job["batch_state"] == "in_annotation"
    assert job["schema_version"] == 1
    assert job["progress"]["unannotated"] == 2


def test_pre_labeling_a_job_blocks_and_returns_what_it_wrote(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _batch_id, job_id = open_batch(monkeypatch, tmp_path, count=3)
    connection_id = _connection()
    _predicting(monkeypatch, label="sign")

    out = payload(call("pre_label_job", job_id=job_id, connection=connection_id))

    assert out["job_id"] == job_id
    assert out["assets_labeled"] == 3
    assert "plan" in out


@pytest.mark.parametrize("floor", [True, "0.5"])
def test_a_class_floor_that_is_not_a_number_is_refused_before_any_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, floor: object
) -> None:
    _, _batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    connection_id = _connection()
    _predicting(monkeypatch, label="sign")

    refused = call(
        "pre_label_job",
        job_id=job_id,
        connection=connection_id,
        class_minimum_confidence={"sign": floor},
    )

    assert refused.is_error


def test_get_job_and_get_batch_report_the_run_pre_label_job_just_had(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """#960: the tool description promises this job's own most recent run."""
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=3)
    assert payload(call("get_job", job_id=job_id))["pre_label_run"] is None
    connection_id = _connection()
    _predicting(monkeypatch, label="sign")
    payload(call("pre_label_job", job_id=job_id, connection=connection_id))

    run = payload(call("get_job", job_id=job_id))["pre_label_run"]
    assert run is not None
    assert run["state"] == "succeeded"
    assert run["assets_labeled"] == 3
    batch = payload(call("get_batch", batch_id=batch_id))
    assert batch["pre_label_run"]["state"] == "succeeded"
    assert batch["jobs"][0]["pre_label_run"]["state"] == "succeeded"


def test_pre_labeling_a_completed_job_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("list_batch_assets", batch_id=batch_id))["items"][0]["id"]
    payload(call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped"))
    payload(call("complete_job", job_id=job_id))
    connection_id = _connection()
    _predicting(monkeypatch)

    refused = error(call("pre_label_job", job_id=job_id, connection=connection_id))

    assert "does not re-open" in refused["message"]


def _queued_pre_label(job_id: str, batch_id: str, connection_id: str) -> str:
    with WorkspaceService.open(Path(os.environ["VISIONSET_WORKSPACE"])) as service:
        row = service.job_queue.enqueue(
            BackgroundJobSpec(
                type=PRE_LABEL_JOB_TYPE,
                payload=prelabel.payload_for(
                    UUID(job_id), UUID(batch_id), UUID(connection_id), 0.35
                ),
                idempotent=True,
            )
        )
    return str(row.id)


def test_cancelling_a_queued_run_answers_get_jobs_shape_and_is_idempotent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=2)
    assert payload(call("cancel_pre_label", job_id=job_id)) == payload(
        call("get_job", job_id=job_id)
    )
    row = _queued_pre_label(job_id, batch_id, _connection())

    cancelled = payload(call("cancel_pre_label", job_id=job_id))

    assert cancelled == payload(call("get_job", job_id=job_id))
    assert cancelled["pre_label_run"]["job_id"] == row
    assert cancelled["pre_label_run"]["state"] == "cancelled"
    assert cancelled["progress"]["unannotated"] == 2
    assert payload(call("cancel_pre_label", job_id=job_id)) == cancelled
    assert error(call("cancel_pre_label", job_id=str(uuid4())))["code"] == "JOB_NOT_FOUND"


def _held_until_cancelled(monkeypatch: pytest.MonkeyPatch, *, on_pass: int) -> list[object]:
    """Forward passes are recorded; pass ``on_pass`` stays in flight until the call is cancelled."""
    _predicting(monkeypatch, label="sign")
    answer = _FakePredictor.predict
    passes: list[object] = []

    def held(self: _FakePredictor, request: object) -> object:
        passes.append(request)
        if len(passes) == on_pass:
            deadline = time.monotonic() + 10
            while not call_cancelled():
                assert time.monotonic() < deadline, "the cancel never reached the tool's thread"
                time.sleep(0.005)
        return answer(self, request)

    monkeypatch.setattr(_FakePredictor, "predict", held)
    return passes


def _cancelled_once(
    passes: list[object], on_pass: int, tool: str, arguments: dict[str, Any]
) -> None:
    """Call ``tool`` and cancel the request once pass ``on_pass`` is in flight."""

    async def go() -> None:
        async with Client(server) as client, anyio.create_task_group() as calls:

            async def running() -> None:
                await client.call_tool(tool, arguments)

            calls.start_soon(running)
            with anyio.fail_after(10):
                while len(passes) < on_pass:
                    await anyio.sleep(0.005)
            calls.cancel_scope.cancel()

    anyio.run(go)


def test_cancelling_the_call_stops_a_run_between_whole_frames_and_settles_it_cancelled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _batch_id, job_id = open_batch(monkeypatch, tmp_path, count=6)
    connection_id = _connection()
    passes = _held_until_cancelled(monkeypatch, on_pass=2)

    _cancelled_once(passes, 2, "pre_label_job", {"job_id": job_id, "connection": connection_id})

    job = payload(call("get_job", job_id=job_id))
    run = job["pre_label_run"]
    assert len(passes) == 2
    assert (run["state"], run["stopped_early"], run["assets_labeled"]) == ("cancelled", True, 2)
    assert (job["progress"]["pre_labeled"], job["progress"]["unannotated"]) == (2, 4)


@pytest.mark.parametrize("tool", ["pre_label_batch", "pre_label_project"])
def test_cancelling_a_batch_or_project_call_stops_its_job_and_starts_no_further_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tool: str
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=6)
    payload(call("approve_batch", batch_id=batch_id, jobs_of=3))
    first, second = (
        str(job["id"]) for job in payload(call("start_batch", batch_id=batch_id))["jobs"]
    )
    connection_id = _connection()
    passes = _held_until_cancelled(monkeypatch, on_pass=2)
    target = {"batch_id": batch_id} if tool == "pre_label_batch" else {"project": named}

    _cancelled_once(passes, 2, tool, {**target, "connection": connection_id})

    stopped = payload(call("get_job", job_id=first))
    untouched = payload(call("get_job", job_id=second))
    assert len(passes) == 2
    assert stopped["pre_label_run"]["state"] == "cancelled"
    assert (stopped["progress"]["pre_labeled"], stopped["progress"]["unannotated"]) == (2, 1)
    assert untouched["pre_label_run"] is None
    assert untouched["progress"]["unannotated"] == 3


def _cancelled_from_elsewhere(monkeypatch: pytest.MonkeyPatch, job_id: str) -> list[object]:
    """Pass 2 asks ``job_id``'s run to stop, as `cancel_pre_label` from another call does.

    It then outlasts the reporter's interval, so the next boundary re-reads the flag.
    """
    _predicting(monkeypatch, label="sign")
    answer = _FakePredictor.predict
    passes: list[object] = []

    def cancelling(self: _FakePredictor, request: object) -> object:
        passes.append(request)
        if len(passes) == 2:
            with WorkspaceService.open(Path(os.environ["VISIONSET_WORKSPACE"])) as service:
                JobService(service).cancel_pre_label(UUID(job_id))
            time.sleep(DEFAULT_MIN_INTERVAL_S + 0.1)
        return answer(self, request)

    monkeypatch.setattr(_FakePredictor, "predict", cancelling)
    return passes


def test_a_job_run_cancelled_from_elsewhere_reports_that_it_stopped_early(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _batch_id, job_id = open_batch(monkeypatch, tmp_path, count=4)
    connection_id = _connection()
    _cancelled_from_elsewhere(monkeypatch, job_id)

    result = payload(call("pre_label_job", job_id=job_id, connection=connection_id))

    assert (result["stopped_early"], result["assets_labeled"]) == (True, 2)


@pytest.mark.parametrize("tool", ["pre_label_batch", "pre_label_project"])
def test_a_fan_out_reports_which_job_was_cancelled_from_elsewhere(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tool: str
) -> None:
    named, batch_id = ingested(monkeypatch, tmp_path, count=6)
    payload(call("approve_batch", batch_id=batch_id, jobs_of=3))
    first, second = (
        str(job["id"]) for job in payload(call("start_batch", batch_id=batch_id))["jobs"]
    )
    connection_id = _connection()
    _cancelled_from_elsewhere(monkeypatch, first)
    target = {"batch_id": batch_id} if tool == "pre_label_batch" else {"project": named}

    result = payload(call(tool, **target, connection=connection_id))

    reported = [(i["job_id"], i["stopped_early"], i["assets_labeled"]) for i in result["items"]]
    assert reported == [(first, True, 2), (second, False, 3)]


def test_next_pending_returns_only_unannotated_assets_and_shrinks_as_you_work(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=3)
    first = payload(call("next_pending_assets", job_id=job_id, count=10))
    assert first["total"] == 3
    _annotate(job_id, first["items"][0]["id"])
    second = payload(call("next_pending_assets", job_id=job_id, count=10))
    assert second["total"] == 2
    assert first["items"][0]["id"] not in {a["id"] for a in second["items"]}


def test_the_loop_terminates_with_an_empty_page(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=2)
    for asset in payload(call("next_pending_assets", job_id=job_id, count=10))["items"]:
        _annotate(job_id, asset["id"])
    assert payload(call("next_pending_assets", job_id=job_id, count=10)) == {
        "items": [],
        "total": 0,
    }


def test_asking_for_no_assets_is_a_malformed_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # `next_pending` refuses a non-positive count with a bare ValueError, so `ge=1`
    # on the parameter has to stop it arriving.
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    assert call("next_pending_assets", job_id=job_id, count=0).is_error


def test_a_job_cannot_be_completed_while_an_asset_is_unsettled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=2)
    assert error(call("complete_job", job_id=job_id))["message"]


def test_a_refused_completion_leaves_a_pending_job_pending(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The refusal must not start the job as a side effect."""
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=2)
    assert payload(call("get_job", job_id=job_id))["state"] == "pending"

    refusal = error(call("complete_job", job_id=job_id))

    assert refusal["code"] == "JOB_NOT_COMPLETE"
    assert payload(call("get_job", job_id=job_id))["state"] == "pending"


def test_a_job_nobody_started_completes_anyway_because_the_first_write_started_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The friction real agent runs found, made unreachable rather than warned about.

    Two of twelve real agent runs wrote every label and then called
    `complete_job` on a job still `pending`, because writing is gated on the
    *batch* and nothing forced a start until the very end. Both recovered, but
    the call was wasted. There is no `start_job` now: the annotation that
    settles the last asset is what moves the job, so the refusal those runs hit
    has no way to happen.
    """
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    assert payload(call("get_job", job_id=job_id))["state"] == "pending"
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    _annotate(job_id, asset_id)

    assert payload(call("get_job", job_id=job_id))["state"] == "in_progress"
    assert payload(call("complete_job", job_id=job_id))["state"] == "completed"


def test_the_first_write_reports_the_start_and_a_later_one_does_not(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Both facts, never an invisible one: the agent is told the state moved.

    A start that happened silently would be a call doing something the caller
    did not ask for and cannot see, which is the standing objection to
    doing it in the kernel. Publishing it is what makes it adapter *policy*
    rather than a hidden side effect.
    """
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=2)
    first, second = payload(call("next_pending_assets", job_id=job_id, count=2))["items"]

    assert _add(job_id, first["id"])["job_started"] is True
    assert _add(job_id, second["id"])["job_started"] is False


def test_marking_an_asset_starts_a_pending_job_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Skipping is a write too: deciding there is nothing to label is doing the work."""
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    marked = payload(
        call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped")
    )
    assert marked["job_started"] is True
    assert payload(call("get_job", job_id=job_id))["state"] == "in_progress"


def test_editing_a_seeded_label_starts_the_pending_job_it_belongs_to(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`update_annotations` reaches a `pending` job only here, and that is the point.

    Every other route to an annotation goes through `add_annotations`, which
    starts the job on the way in — so the one job that can be `pending` *and*
    already carry labels is a seeded correction, which is exactly the case an
    edit tool has to handle.
    """
    job_id, asset_id = _seeded_correction(monkeypatch, tmp_path)
    annotation = payload(call("list_asset_annotations", job_id=job_id, asset_id=asset_id))["items"][
        0
    ]
    edited = payload(
        call(
            "update_annotations",
            job_id=job_id,
            annotations=[
                {
                    "id": annotation["id"],
                    "label_class": "sign",
                    "geometry": {"type": "bbox", "x": 3.0, "y": 4.0, "width": 5.0, "height": 5.0},
                    "provenance": "human",
                }
            ],
        )
    )
    assert edited["job_started"] is True
    assert payload(call("get_job", job_id=job_id))["state"] == "in_progress"


def test_deleting_a_seeded_label_starts_the_pending_job_it_belongs_to(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The third write, on the same job shape, for :func:`update_annotations`' reason."""
    job_id, asset_id = _seeded_correction(monkeypatch, tmp_path)
    annotation = payload(call("list_asset_annotations", job_id=job_id, asset_id=asset_id))["items"][
        0
    ]
    removed = payload(call("delete_annotations", job_id=job_id, annotation_ids=[annotation["id"]]))
    assert removed == {"deleted": 1, "job_started": True}
    assert payload(call("get_job", job_id=job_id))["state"] == "in_progress"


def test_a_fully_seeded_job_can_be_closed_with_no_edits_at_all(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The case that decided `complete_job` auto-starts too.

    A correction batch over labeled assets opens fully *settled* — every asset
    done, nothing to write, and `BatchService.approve`'s own docstring says it
    "can be completed with no edits at all". No write tool is ever reached, so
    nothing else could have started it, and without this the job would be
    unclosable over MCP now that `start_job` is gone.
    """
    job_id, _ = _seeded_correction(monkeypatch, tmp_path)
    job = payload(call("get_job", job_id=job_id))
    assert job["state"] == "pending"
    assert (job["progress"]["annotated"], job["progress"]["unannotated"]) == (1, 0)

    closed = payload(call("complete_job", job_id=job_id))
    assert closed["state"] == "completed"
    assert closed["job_started"] is True


def test_a_write_into_a_completed_job_is_refused_and_starts_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only `pending` moves, and a closed job stays closed — now by refusing.

    This is the state where a naive "start it if it is not `in_progress`" would
    drag a finished job backwards. `JOB_TRANSITIONS` has no such edge, and the
    auto-start guard never asks it to: it checks for `pending` rather than
    catching an `InvalidTransition` and carrying on.

    **The write itself no longer lands**. Until then the gate was the
    batch alone, and this batch is still `in_annotation` — so a label written
    here was accepted into a job whose own record already said every asset was
    dealt with. `JobFinished` is the refusal, and the two halves are asserted
    together on purpose: a refusal that had nevertheless started the job would
    be the same backwards move by another road.
    """
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    _annotate(job_id, asset_id)
    assert payload(call("complete_job", job_id=job_id))["state"] == "completed"

    refused = error(
        call(
            "add_annotations",
            job_id=job_id,
            annotations=[
                {
                    "asset_id": asset_id,
                    "label_class": "sign",
                    "geometry": BBOX,
                    "provenance": "model",
                    "model_ref": "probe@1",
                }
            ],
        )
    )
    assert "does not re-open" in refused["message"]
    assert payload(call("get_job", job_id=job_id))["state"] == "completed"


def test_the_retired_start_job_is_not_advertised() -> None:
    """The ceremony is absorbed, so the verb is gone rather than optional."""
    assert "start_job" not in tool_schemas()


def test_complete_job_no_longer_tells_an_agent_to_start_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """What the agent runs protected, held by the description that survives.

    That test asserted `start_job` and `complete_job` each named the other, so an
    agent reaching either first learned the loop had two ends. There is one end
    now, and the protection it owed — never leaving a reader to discover the
    start requirement from a refusal — is owed by `complete_job` alone: it has to
    say the start is not the caller's to make.
    """
    described = tool_schemas()["complete_job"].description or ""
    assert "start_job" not in described
    assert "job_started" in described
    assert "do not have to start" in described


def test_get_job_says_which_id_it_takes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """`ingest` also answers with an id, and it is not this one."""
    described = tool_schemas()["get_job"].description or ""
    assert "approve_batch" in described
    assert "ingest_job_id" in described


def test_skipping_an_asset_settles_it_without_writing_anything(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    marked = payload(
        call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped")
    )
    assert marked == {"asset_id": asset_id, "progress": "skipped", "job_started": True}
    assert payload(call("complete_job", job_id=job_id))["state"] == "completed"


def test_writing_an_annotation_moves_its_asset_on_its_own(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    _annotate(job_id, asset_id)
    assert payload(call("get_job", job_id=job_id))["progress"]["annotated"] == 1


def test_re_marking_the_state_an_asset_already_holds_is_not_a_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    payload(call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped"))
    payload(call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped"))


def test_an_illegal_progress_move_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # `accepted` is terminal, and `review_pending` is only reachable from
    # `annotated`. The transition table says so and nothing here restates it.
    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    asset_id = payload(call("next_pending_assets", job_id=job_id, count=1))["items"][0]["id"]
    refusal = error(
        call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="accepted")
    )
    assert "cannot become" in refusal["message"]


def test_nothing_may_be_written_into_a_batch_nobody_opened(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """And the auto-start does not get in front of that gate.

    A job in an `approved` batch is `pending`, which is the state the auto-start
    moves — so the batch gate is the one thing standing between a closed batch
    and a job silently marked as being worked on. The start rides inside the
    write's own transaction, behind `require_open_batch`, so the refusal is the
    same sentence and nothing moved.
    """
    _, batch_id = ingested(monkeypatch, tmp_path, count=1)
    approved = payload(call("approve_batch", batch_id=batch_id))
    job_id = approved["jobs"][0]["id"]
    asset_id = payload(call("list_batch_assets", batch_id=batch_id))["items"][0]["id"]

    for refusal in (
        error(call("set_asset_progress", job_id=job_id, asset_id=asset_id, progress="skipped")),
        error(call("complete_job", job_id=job_id)),
        error(
            call(
                "add_annotations",
                job_id=job_id,
                annotations=[
                    {
                        "asset_id": asset_id,
                        "label_class": "sign",
                        "geometry": BBOX,
                        "provenance": "human",
                    }
                ],
            )
        ),
    ):
        assert "work only happens in a batch that is in annotation" in refusal["message"]

    assert payload(call("get_job", job_id=job_id))["state"] == "pending"


def test_an_asset_that_is_not_in_the_job_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from uuid import uuid4

    _, _, job_id = open_batch(monkeypatch, tmp_path, count=1)
    refusal = error(
        call("set_asset_progress", job_id=job_id, asset_id=str(uuid4()), progress="skipped")
    )
    assert refusal["message"]


def test_a_pending_job_is_not_offered_a_start_this_surface_has_no_tool_for(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path)
    job = payload(call("get_job", job_id=job_id))
    assert job["state"] == "pending"
    assert job["allowed_actions"] == ["pre_label"]
    in_batch = payload(call("get_batch", batch_id=batch_id))["jobs"][0]
    assert "start" not in in_batch["allowed_actions"]


def test_confirm_pre_labeled_settles_every_model_labeled_asset_in_one_call(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """#1455: an agent had to call `set_asset_progress` once per pre-labeled asset."""
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, count=3)
    connection_id = _connection()
    _predicting(monkeypatch, label="sign")
    payload(call("pre_label_job", job_id=job_id, connection=connection_id))

    out = payload(call("confirm_pre_labeled", job_id=job_id))

    assert len(out["confirmed"]) == 3
    assert (out["below_threshold"], out["unscored"], out["job_started"]) == (0, 0, True)
    listed = payload(call("list_batch_assets", batch_id=batch_id))["items"]
    assert {(a["progress"], a["bulk_confirmed"]) for a in listed} == {("annotated", True)}
    payload(call("finish_batch", batch_id=batch_id))


def test_confirm_pre_labeled_refuses_a_threshold_outside_the_unit_interval(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, _batch_id, job_id = open_batch(monkeypatch, tmp_path, count=1)
    refused = call("confirm_pre_labeled", job_id=job_id, min_confidence=1.5)
    assert refused.is_error
    assert "min_confidence" in str(refused.content)
