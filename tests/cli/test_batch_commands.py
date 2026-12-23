"""``visionset batch`` — the one-way lifecycle, and the gate into the trunk."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from tests.cli._flow import (
    completed_batch,
    ingested_batch,
    jobs_of,
    ok,
    payload,
    project,
    run,
    started_batch,
    stills,
    workspace,
)
from tests.fixtures.media import write_images

from visionset.cli import _progress as progress_module
from visionset.cli import batches as batch_commands
from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    PreLabelExclusionReason,
    PreLabelFanOutReport,
    PreLabelJobReport,
    PreLabelJobStatus,
    PreLabelOutcome,
    PreLabelParameters,
    prepare_connection,
)
from visionset.inference import prelabel as prelabel_module
from visionset.kernel import InferenceConnectionNotSetUp
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetPrediction,
    AssetProgress,
    BackgroundJob,
    BboxGeometry,
    GeometryType,
    ModelCapability,
    PolygonGeometry,
    PredictedRegion,
    ServedFamily,
    pre_label_job_payload,
)
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    BatchService,
    DatasetService,
    JobService,
    ProjectService,
    WorkspaceService,
)


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    """A developer with ``VISIONSET_WORKSPACE`` exported gets CI's results."""
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _trunk_size(root: Path, name: str) -> int:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(name)
        dataset = ProjectService(service).get_dataset(project.id)
        return len(DatasetService(service).assets(dataset.id))


def _change_actors(root: Path, name: str) -> list[str | None]:
    with WorkspaceService.open(root) as service:
        project = ProjectService(service).get_by_name(name)
        dataset = ProjectService(service).get_dataset(project.id)
        return [change.actor for change in DatasetService(service).changes(dataset.id)]


class _FakePredictor:
    """A detector that returns one confident sign box for every requested asset —
    and, asked to, a sign polygon beside it."""

    def __init__(self, *, both_shapes: bool = False) -> None:
        self.minimum_confidences: list[float] = []
        self._both_shapes = both_shapes

    def predict(self, request: object) -> object:
        self.minimum_confidences.append(request.minimum_confidence)  # type: ignore[attr-defined]
        regions = (
            PredictedRegion(
                label="sign",
                confidence=0.9,
                geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
            ),
        )
        if self._both_shapes:
            regions += (
                PredictedRegion(
                    label="sign",
                    confidence=0.8,
                    geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
                ),
            )
        return (
            AssetPrediction(
                asset_id=target.asset_id, model_ref="acme/detector@abc123", regions=regions
            )
            for target in request.targets  # type: ignore[attr-defined]
        )


class _FakePool:
    def __init__(self, predictor: _FakePredictor, *, produces: frozenset[GeometryType]) -> None:
        self._predictor = predictor
        self._produces = produces

    def get(self, connection: object, *, workspace_root: Path) -> object:
        return self._predictor

    def served(self, connection: object, *, workspace_root: Path) -> ServedFamily:
        return ServedFamily(capability=ModelCapability.TEXT_DETECT, produces=self._produces)


@pytest.fixture()
def predicting(monkeypatch: pytest.MonkeyPatch) -> _FakePredictor:
    """Replace the process-wide pool at the seam the shared operation resolves."""
    predictor = _FakePredictor()
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(predictor, produces=frozenset({GeometryType.BBOX})),
    )
    return predictor


@pytest.fixture()
def predicting_both_shapes(monkeypatch: pytest.MonkeyPatch) -> _FakePredictor:
    """The same seam, serving a model that declares a box and a polygon and
    answers one of each per asset — what `--geometry` chooses between."""
    predictor = _FakePredictor(both_shapes=True)
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(predictor, produces=frozenset({GeometryType.BBOX, GeometryType.POLYGON})),
    )
    return predictor


def _connection(root: Path) -> str:
    """Create the local connection through the public CLI command."""
    return str(
        payload(
            root,
            "inference",
            "create",
            "detector",
            "--type",
            "local",
            "--model",
            "acme/detector",
            "--revision",
            "abc123",
            "--device",
            "cpu",
            "--precision",
            "fp32",
        )["id"]
    )


# --- list --------------------------------------------------------------------


def test_list_approve_and_assets_print_their_tables(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)
    rows = ok(root, "batch", "list", "-p", name).splitlines()
    assert rows[0].split() == [
        "ID",
        "NAME",
        "STATE",
        "SCHEMA",
        "ASSETS",
        "PRE_LABELED",
        "ANNOTATED",
        "SETTLED",
    ]
    assert rows[1].split()[:5] == [batch, "stills", "draft", "-", "6"]

    # ``BySize.size`` is ``gt=0`` and a pydantic error would print a traceback,
    # so Click's ``min=1`` has to catch it first.
    refused = run(root, "batch", "approve", batch, "--jobs-of", "0")
    assert refused.exit_code == 2, refused.output
    result = run(root, "batch", "approve", batch)
    assert result.exit_code == 0, result.output
    assert "in 1 job(s)" in result.stderr
    (job,) = jobs_of(root, batch)

    rows = ok(root, "batch", "assets", batch).splitlines()
    assert rows[0].split() == ["ID", "PROGRESS", "JOB", "ANNOTATIONS", "BULK_CONFIRMED"]
    assert len(rows) == 7
    assert all(row.split()[1:] == ["unannotated", job, "0", "-"] for row in rows[1:])


def test_settled_counts_the_settled_states_and_not_everything_touched(
    root: Path, tmp_path: Path
) -> None:
    """SETTLED is the kernel's ``SETTLED_PROGRESS``, not "anything but unannotated".

    The column was ``sum(counts) - unannotated``, which promoted every state
    somebody had merely reached. An asset awaiting review has outstanding work by
    the kernel's own definition — it is what stops a job completing — and it was
    reported as done.
    """
    name, batch = started_batch(root, tmp_path)
    job = jobs_of(root, batch)[0]
    ok(root, "job", "start", job)
    listing = ok(root, "job", "next", job, "-n", "100").splitlines()[1:]
    assets = [line.split()[0] for line in listing]
    ok(root, "job", "mark", job, assets[0], "--progress", "annotated")
    ok(root, "job", "mark", job, assets[1], "--progress", "annotated")
    ok(root, "job", "mark", job, assets[1], "--progress", "review_pending")
    ok(root, "job", "mark", job, assets[2], "--progress", "skipped")

    row = ok(root, "batch", "list", "-p", name).splitlines()[1].split()
    # One annotated and one skipped. The frame awaiting review is not settled,
    # and neither are the three nobody has opened.
    assert row[-1] == "2", row


def test_an_empty_listing_still_prints_its_header(root: Path, tmp_path: Path) -> None:
    ok(root, "project", "create", "empty")
    result = run(root, "batch", "list", "-p", "empty")
    assert len(result.stdout.splitlines()) == 1
    assert "no batches yet" in result.stderr


# --- approve -----------------------------------------------------------------


def test_a_malformed_batch_id_exits_two(root: Path) -> None:
    # Click's ``UUID`` type, and the same call the API makes: a malformed id is
    # 422 rather than 404, because the request could not have named anything.
    assert run(root, "batch", "approve", "not-a-uuid").exit_code == 2


def test_an_unknown_batch_id_exits_one(root: Path) -> None:
    assert run(root, "batch", "approve", str(uuid4())).exit_code == 1


# --- approve --start ---------------------------------------------------------


def _state(root: Path, name: str, batch: str) -> str:
    listed = {row["id"]: row for row in payload(root, "batch", "list", "-p", name)["items"]}
    return str(listed[batch]["state"])


def test_approve_start_opens_the_batch_and_reports_both_steps(root: Path, tmp_path: Path) -> None:
    name, batch = ingested_batch(root, tmp_path)

    result = run(root, "batch", "approve", batch, "--start")

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{batch}\n"
    assert "Approved batch 'stills' against schema version 1, in 1 job(s)." in result.stderr
    assert f"Batch {batch} is now in_annotation." in result.stderr
    assert _state(root, name, batch) == "in_annotation"


def test_approve_start_without_a_schema_refuses_and_leaves_a_draft(
    root: Path, tmp_path: Path
) -> None:
    """The refusal is approve's own: nothing has moved, and the output says so."""
    project(root, "bare")
    batch = ok(root, "ingest", str(stills(tmp_path)), "--project", "bare")

    result = run(root, "batch", "approve", batch, "--start")

    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "Error:" in result.stderr
    assert "in_annotation" not in result.stderr
    assert _state(root, "bare", batch) == "draft"


# --- complete --promote ------------------------------------------------------


def _finish_jobs(root: Path, batch: str) -> None:
    """Every asset of every job marked ``annotated`` and every job closed."""
    for job in jobs_of(root, batch):
        ok(root, "job", "start", job)
        for line in ok(root, "job", "next", job, "-n", "100").splitlines()[1:]:
            ok(root, "job", "mark", job, line.split()[0], "--progress", "annotated")
        ok(root, "job", "complete", job)


def test_complete_promote_refuses_an_outstanding_job_then_closes_and_fills_the_trunk(
    root: Path, tmp_path: Path
) -> None:
    name, batch = started_batch(root, tmp_path)

    refused = run(root, "batch", "complete", batch, "--promote")
    assert refused.exit_code == 1, refused.output
    assert refused.stdout == ""
    assert "Error:" in refused.stderr
    assert _trunk_size(root, name) == 0

    _finish_jobs(root, batch)
    result = run(root, "batch", "complete", batch, "--promote")

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{batch}\n"
    assert f"Batch {batch} is now completed." in result.stderr
    assert "Promoted 6 asset(s) into the dataset." in result.stderr
    assert _trunk_size(root, name) == 6


def test_complete_promote_over_assets_already_in_the_trunk_promotes_nothing(
    root: Path, tmp_path: Path
) -> None:
    """Promotion has no refusal of its own once `complete` has succeeded — `start`
    needs only `approved` and `promote` only `completed` — so the outcome left to
    pin is the idempotent one: a second batch over assets the trunk already
    holds closes, and the promote step reports zero rather than failing."""
    name, first = completed_batch(root, tmp_path)
    ok(root, "batch", "promote", first)
    second = ok(
        root, "ingest", str(tmp_path / "incoming"), "--project", name, "--batch-name", "again"
    )
    ok(root, "batch", "approve", second, "--start")
    _finish_jobs(root, second)

    result = run(root, "batch", "complete", second, "--promote")

    assert result.exit_code == 0, result.output
    assert f"Batch {second} is now completed." in result.stderr
    assert "Promoted 0 asset(s) into the dataset." in result.stderr
    assert payload(root, "batch", "promote", second) == {"items": [], "total": 0}
    assert _trunk_size(root, name) == 6


# --- finish -------------------------------------------------------------------


def _settle_assets(root: Path, batch: str) -> None:
    """Every asset of every job marked ``annotated``, and no job moved by hand."""
    with WorkspaceService.open(root) as service:
        jobs = JobService(service)
        for job in BatchService(service).jobs(UUID(batch)):
            for asset_id in job.progress:
                jobs.mark(job.id, asset_id, AssetProgress.ANNOTATED)


def _job_states(root: Path, batch: str) -> list[str]:
    with WorkspaceService.open(root) as service:
        return [job.state.value for job in BatchService(service).jobs(UUID(batch))]


def test_finish_prints_the_batch_id_and_reports_the_state(root: Path, tmp_path: Path) -> None:
    _, batch = started_batch(root, tmp_path)
    _settle_assets(root, batch)

    result = run(root, "batch", "finish", batch)

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{batch}\n"
    assert f"Batch {batch} is now completed, closing 1 job(s) with it." in result.stderr


def test_finish_promote_refuses_an_unsettled_asset_then_closes_every_job_and_fills_the_trunk(
    root: Path, tmp_path: Path
) -> None:
    name, batch = started_batch(root, tmp_path, jobs_of=2)

    refused = run(root, "batch", "finish", batch, "--promote", "--json")
    assert refused.exit_code == 1, refused.output
    assert json.loads(refused.stdout)["error"]["code"] == "BATCH_NOT_COMPLETE"
    assert _job_states(root, batch) == ["pending"] * 3
    assert _trunk_size(root, name) == 0

    _settle_assets(root, batch)
    document = payload(root, "batch", "finish", batch, "--promote")

    assert document["batch"]["state"] == "completed"
    assert document["jobs_completed"] == 3
    assert document["promoted"]["total"] == 6
    assert _job_states(root, batch) == ["completed"] * 3
    assert _trunk_size(root, name) == 6


# --- pre-label ---------------------------------------------------------------


def test_pre_label_by_connection_id_writes_every_untouched_asset_and_can_replace_them(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, batch = started_batch(root, tmp_path)
    connection = _connection(root)

    result = run(root, "batch", "pre-label", batch, connection)

    assert result.exit_code == 0, result.output
    assert result.stdout == "6\n"
    assert "Asking for 1 class(es): sign; what it finds lands as a box." in result.stderr
    assert "Not asking for" not in result.stderr
    assert "Pre-labeling 6/6 asset(s) (100%)\n" in result.stderr
    assert "\x1b" not in result.stderr and "\r" not in result.stderr
    assert result.stderr.count("Pre-labeling ") <= 2
    assert "Pre-labeled 6 asset(s), wrote 6 annotation(s)." in result.stderr
    assert predicting.minimum_confidences == [DEFAULT_MINIMUM_CONFIDENCE] * 6

    # #1455: with every asset pre-labeled, ANNOTATED and SETTLED both read 0.
    row = ok(root, "batch", "list", "-p", name).splitlines()[1].split()
    assert row[-3:] == ["6", "0", "0"]
    assert "6 asset(s): 6 pre_labeled." in run(root, "batch", "assets", batch).stderr

    replaced = run(root, "batch", "pre-label", batch, connection, "--replace-model-labels")
    assert replaced.exit_code == 0, replaced.output
    assert replaced.stdout == "6\n"
    assert "replaced 6 earlier model label(s)" in replaced.stderr
    body = payload(root, "batch", "pre-label", batch, connection, "--replace-model-labels")
    assert body["items"][0]["outcome"]["annotations_replaced"] == 6


def _mixed_schema_batch(root: Path, tmp_path: Path) -> str:
    """A started batch whose pinned schema a run can only partly ask for.

    Two classes a box can be written as, one that admits no box, and one failing
    both tests at once — the ordinary partial case, which the default
    ``SCHEMA_DOCUMENT`` (wholly askable) cannot show.
    """
    document = {
        "classes": [
            {"name": "sign", "geometries": ["bbox"]},
            {"name": "lane", "geometries": ["polygon"]},
            {
                "name": "crossing",
                "geometries": ["polygon"],
                "attributes": [{"name": "painted", "kind": "boolean", "required": True}],
            },
            {"name": "post", "geometries": ["bbox"]},
        ]
    }
    path = tmp_path / "mixed-schema.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    project(root, "crossings")
    ok(root, "schema", "apply", str(path), "--project", "crossings")
    batch = ok(
        root, "ingest", str(stills(tmp_path)), "--project", "crossings", "--batch-name", "stills"
    )
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    return batch


def test_every_reason_a_class_is_left_out_has_a_sentence() -> None:
    """A reason with no wording would print an empty pair of parentheses.

    The terminal has no build-time exhaustiveness check the way the browser's
    `Record` does, so the vocabulary and its prose are compared here instead.
    """
    assert set(batch_commands._EXCLUSION_PROSE) == set(PreLabelExclusionReason)


def test_pre_label_names_every_class_it_leaves_out_and_why(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    """A class absent from the prompt is visibly absent, with the reason beside it.

    `crossing` carries both reasons: told only that it admits no shape this
    model produces, somebody adds one and watches it stay absent from the next
    run.
    """
    batch = _mixed_schema_batch(root, tmp_path)

    result = run(root, "batch", "pre-label", batch, _connection(root))

    assert result.exit_code == 0, result.output
    assert "Asking for 2 class(es): sign, post; what it finds lands as a box." in result.stderr
    assert (
        "Not asking for 2 class(es): lane (no shape this model produces); "
        "crossing (no shape this model produces, requires an attribute a prediction "
        "cannot supply)." in result.stderr
    )


def test_pre_label_refuses_bad_options_then_runs_by_name_and_emits_the_complete_outcome(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)

    _connection(root)
    pre_label = ("batch", "pre-label", batch, "detector")

    unserved = run(root, *pre_label, "--geometry", "polygon")
    assert unserved.exit_code == 1, unserved.output
    assert "does not answer in a polygon, only a box" in unserved.stderr
    assert unserved.stdout == ""
    for flags in (
        ("--geometry", "circle"),
        ("--minimum-confidence", "-0.01"),
        ("--minimum-confidence", "1.01"),
    ):
        assert run(root, *pre_label, *flags).exit_code == 2, flags
    assert predicting.minimum_confidences == []

    body = payload(root, *pre_label, "--minimum-confidence", "0.5")

    assert predicting.minimum_confidences == [0.5] * 6

    item = body["items"][0]
    assert item["job_id"] == jobs_of(root, batch)[0]
    assert item["status"] == "completed"
    assert item["joined"] is False
    assert item["error"] is None
    assert item["outcome"] == {
        "assets_considered": 6,
        "assets_labeled": 6,
        "annotations_written": 6,
        "annotations_replaced": 0,
        "assets_protected": 0,
        "model_ref": "acme/detector@abc123",
        "stopped_early": False,
        "assets_skipped": 0,
        "regions_discarded": 0,
        "regions_out_of_bounds": 0,
        "statistics": {
            "classes": [
                {
                    "label_class": "sign",
                    "annotations": 6,
                    "geometries": {"bbox": 6},
                    "confidence": {
                        "known": 6,
                        "unknown": 0,
                        "minimum": 0.9,
                        "maximum": 0.9,
                        "mean": 0.9,
                        "total": pytest.approx(5.4),
                    },
                }
            ]
        },
    }


def test_batch_pre_label_runs_a_job_at_a_time_across_two_jobs(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=3)
    jobs = jobs_of(root, batch)

    body = payload(root, "batch", "pre-label", batch, _connection(root))

    assert [item["job_id"] for item in body["items"]] == jobs
    assert [item["outcome"]["annotations_written"] for item in body["items"]] == [3, 3]
    assert body["annotations_written"] == 6


class _FailsAfter(_FakePredictor):
    """A detector that serves ``served`` assets and then refuses every request."""

    def __init__(self, served: int) -> None:
        super().__init__()
        self._left = served

    def predict(self, request: object) -> object:
        if self._left <= 0:
            raise InferenceConnectionNotSetUp("the detector went away")
        self._left -= len(request.targets)  # type: ignore[attr-defined]
        return super().predict(request)


@pytest.fixture()
def failing_after_one_job(monkeypatch: pytest.MonkeyPatch) -> _FakePredictor:
    predictor = _FailsAfter(2)
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(predictor, produces=frozenset({GeometryType.BBOX})),
    )
    return predictor


def _queue_pre_label_run(
    root: Path, batch: str, connection: str, *, minimum_confidence: float | None = None
) -> UUID:
    job = UUID(jobs_of(root, batch)[0])
    with WorkspaceService.open(root) as service:
        prepared = prepare_connection(
            service, PreLabelParameters(UUID(connection), minimum_confidence=minimum_confidence)
        )
        row = service.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=pre_label_job_payload(
                    job, UUID(batch), UUID(connection), prepared.minimum_confidence
                ),
            )
        )
        assert row is not None
        return row.id


def test_batch_pre_label_partial_failure_reports_every_job_and_exits_1(
    root: Path, tmp_path: Path, failing_after_one_job: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=2)
    jobs = jobs_of(root, batch)
    assert len(jobs) == 3

    result = run(root, "batch", "pre-label", batch, _connection(root), "--json")

    assert result.exit_code == 1, result.output
    body = json.loads(result.stdout)
    assert [item["job_id"] for item in body["items"]] == jobs
    assert [item["status"] for item in body["items"]] == ["completed", "failed", "skipped"]
    assert body["items"][0]["outcome"]["annotations_written"] == 2
    assert body["items"][1]["error"]["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert "went away" in body["items"][1]["error"]["message"]
    assert body["items"][2]["outcome"] is None
    assert body["counts"]["completed"] == body["counts"]["failed"] == body["counts"]["skipped"] == 1
    assert body["annotations_written"] == 2
    assert body["items"][0]["outcome"]["statistics"]["classes"][0]["annotations"] == 2
    assert body["items"][1]["outcome"] is None
    assert body["statistics"][0]["classes"][0]["annotations"] == 2


def test_batch_pre_label_partial_failure_prints_the_report_and_the_error(
    root: Path, tmp_path: Path, failing_after_one_job: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path, jobs_of=2)
    first, second, third = jobs_of(root, batch)

    result = run(root, "batch", "pre-label", batch, _connection(root))

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Pre-labeled 2 asset(s), wrote 2 annotation(s)." in result.stderr
    lines = result.stderr.splitlines()
    assert f"Job {second}: failed (INFERENCE_CONNECTION_NOT_SET_UP)." in lines
    assert f"Job {third}: skipped." in result.stderr
    (error,) = (line for line in lines if "Error:" in line)
    reason = error.split("Error:", 1)[1].strip()
    assert reason and result.stderr.count(reason) == 1


def test_batch_pre_label_joins_a_queued_run_and_reports_it_joined(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    connection = _connection(root)
    queued = _queue_pre_label_run(root, batch, connection)

    body = payload(root, "batch", "pre-label", batch, connection)

    (item,) = body["items"]
    assert (item["status"], item["joined"], item["run_id"]) == ("completed", True, str(queued))
    assert body["counts"]["joined"] == 0
    assert body["annotations_written"] == 6


def test_batch_pre_label_refuses_a_live_run_asked_differently_and_claims_a_matching_one(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = started_batch(root, tmp_path)
    connection = _connection(root)
    _queue_pre_label_run(root, batch, connection, minimum_confidence=0.9)

    refused = run(root, "batch", "pre-label", batch, connection, "--json")
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["error"]["code"] == "PRE_LABEL_RUN_CONFLICT"
    assert predicting.minimum_confidences == []

    result = run(root, "batch", "pre-label", batch, connection, "--minimum-confidence", "0.9")

    assert result.exit_code == 0, result.output
    assert "(ran a queued run another caller launched)" in result.stderr
    assert "joined a run already under way" not in result.stderr
    assert "waiting for pre-label run" not in result.stderr
    assert "conf-mean" in result.stderr


def test_batch_pre_label_with_no_open_job_notes_it_and_echoes_zero(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    # Every job closed but the batch itself still ``in_annotation`` — reachable
    # because ``batch complete`` is a separate, deliberate step.
    _, batch = started_batch(root, tmp_path)
    for job in jobs_of(root, batch):
        ok(root, "job", "start", job)
        for line in ok(root, "job", "next", job, "-n", "100").splitlines()[1:]:
            ok(root, "job", "mark", job, line.split()[0], "--progress", "annotated")
        ok(root, "job", "complete", job)
    connection = _connection(root)

    result = run(root, "batch", "pre-label", batch, connection)

    assert result.exit_code == 0, result.output
    assert result.stdout == "0\n"
    assert "No open job to pre-label." in result.stderr


def _both_shapes_batch(root: Path, tmp_path: Path, project_name: str = "crossings") -> str:
    """A started batch whose `sign` admits a box and a polygon, beside a
    polygon-only `lane` — the schema a two-shape model's selection shows on."""
    document = {
        "classes": [
            {"name": "sign", "geometries": ["bbox", "polygon"]},
            {"name": "lane", "geometries": ["polygon"]},
        ]
    }
    path = tmp_path / "both-shapes-schema.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    project(root, project_name)
    ok(root, "schema", "apply", str(path), "--project", project_name)
    batch = ok(
        root, "ingest", str(stills(tmp_path)), "--project", project_name, "--batch-name", "stills"
    )
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    return batch


def test_pre_label_geometry_narrows_what_a_two_shape_model_writes(
    root: Path, tmp_path: Path, predicting_both_shapes: _FakePredictor
) -> None:
    """`--geometry bbox` reaches the run: the boxes land, the polygons are
    counted as discarded, and the plan announced is the narrowed one."""
    batch = _both_shapes_batch(root, tmp_path)
    connection = _connection(root)

    result = run(root, "batch", "pre-label", batch, connection, "--geometry", "bbox")

    assert result.exit_code == 0, result.output
    assert result.stdout == "6\n"
    assert "Asking for 1 class(es): sign; what it finds lands as a box." in result.stderr
    assert "Not asking for 1 class(es): lane (no shape this model produces)." in result.stderr


def test_pre_label_geometry_repeats(
    root: Path, tmp_path: Path, predicting_both_shapes: _FakePredictor
) -> None:
    batch = _both_shapes_batch(root, tmp_path)

    body = payload(
        root,
        "batch",
        "pre-label",
        batch,
        _connection(root),
        "--geometry",
        "bbox",
        "--geometry",
        "polygon",
    )

    assert body["items"][0]["outcome"]["annotations_written"] == 12
    assert body["items"][0]["outcome"]["regions_discarded"] == 0


def test_pre_label_refuses_a_draft_batch_without_writing_stdout(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    _, batch = ingested_batch(root, tmp_path)

    result = run(root, "batch", "pre-label", batch, _connection(root))

    assert result.exit_code == 1, result.output
    assert "Error: batch 'stills' is 'draft', not 'in_annotation'" in result.stderr
    assert result.stdout == ""


# --- promote -----------------------------------------------------------------


def test_promote_moves_the_finished_assets_into_the_trunk_as_the_cli(
    root: Path, tmp_path: Path
) -> None:
    name, batch = completed_batch(root, tmp_path)
    ids = ok(root, "batch", "promote", batch).splitlines()
    assert len(ids) == 6
    assert _trunk_size(root, name) == 6
    assert _change_actors(root, name) == ["cli"]


# --- project pre-label ---------------------------------------------------------


def _second_started_batch(root: Path, tmp_path: Path, project_name: str) -> str:
    """Another started batch in the same project over images no other batch holds."""
    incoming = tmp_path / "more"
    write_images(incoming, count=2, first_seed=100)
    batch = ok(root, "ingest", str(incoming), "--project", project_name, "--batch-name", "more")
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    return batch


def test_project_pre_label_runs_every_open_batch(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, first = started_batch(root, tmp_path)
    second = _second_started_batch(root, tmp_path, name)
    connection = _connection(root)

    result = run(root, "project", "pre-label", name, connection)

    assert result.exit_code == 0, result.output
    assert result.stdout == "8\n"
    assert "Pre-labeling 'stills': 6/6 asset(s) (100%)\n" in result.stderr
    assert "Pre-labeling 'more': 2/2 asset(s) (100%)\n" in result.stderr
    assert (
        f"Batch 'stills' job {jobs_of(root, first)[0]}: "
        "pre-labeled 6 asset(s), wrote 6 annotation(s)." in result.stderr
    )
    assert (
        f"Batch 'more' job {jobs_of(root, second)[0]}: "
        "pre-labeled 2 asset(s), wrote 2 annotation(s)." in result.stderr
    )
    assert "Pre-labeled 2 batch(es), wrote 8 annotation(s)." in result.stderr
    assert "All batches:" in result.stderr
    assert ["sign", "8", "100%", "bbox", "8", "0.90", "0.90", "0.90"] in [
        line.split() for line in result.stderr.splitlines()
    ]
    listed = {row["id"]: row for row in payload(root, "batch", "list", "-p", name)["items"]}
    assert listed[first]["progress"]["pre_labeled"] == 6
    assert listed[second]["progress"]["pre_labeled"] == 2


def test_project_pre_label_announces_the_plan_once_per_batch_and_names_each_batch(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, _first = started_batch(root, tmp_path, jobs_of=3)
    _second_started_batch(root, tmp_path, name)

    result = run(root, "project", "pre-label", name, _connection(root))

    assert result.exit_code == 0, result.output
    assert result.stderr.count("Asking for 1 class(es)") == 2
    assert result.stderr.count("Batch 'stills':") == 1
    assert result.stderr.count("Batch 'more':") == 1
    assert result.stderr.index("Batch 'stills':") < result.stderr.index("Batch 'more':")
    assert result.stdout == "8\n"


def test_project_pre_label_partial_failure_reports_every_batch_and_exits_1(
    root: Path, tmp_path: Path, failing_after_one_job: _FakePredictor
) -> None:
    name, first = started_batch(root, tmp_path, jobs_of=2)
    second = _second_started_batch(root, tmp_path, name)

    result = run(root, "project", "pre-label", name, _connection(root), "--json")

    assert result.exit_code == 1, result.output
    body = json.loads(result.stdout)
    assert [item["batch_id"] for item in body["items"]] == [first, first, first, second]
    assert [item["status"] for item in body["items"]] == [
        "completed",
        "failed",
        "skipped",
        "skipped",
    ]
    assert body["items"][1]["error"]["code"] == "INFERENCE_CONNECTION_NOT_SET_UP"
    assert body["annotations_written"] == 2


def test_project_pre_label_refuses_a_live_run_asked_differently(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, first = started_batch(root, tmp_path)
    _second_started_batch(root, tmp_path, name)
    connection = _connection(root)
    _queue_pre_label_run(root, first, connection, minimum_confidence=0.9)

    result = run(root, "project", "pre-label", name, connection)

    assert result.exit_code == 1
    assert "minimum_confidence" in result.stderr
    assert predicting.minimum_confidences == []


def test_project_pre_label_with_no_open_batch_exits_1_naming_the_project(
    root: Path, tmp_path: Path, predicting: _FakePredictor
) -> None:
    name, _batch = ingested_batch(root, tmp_path)

    result = run(root, "project", "pre-label", name, _connection(root))

    assert result.exit_code == 1
    assert "has no batch open for annotation" in result.stderr


def test_project_pre_label_geometry_reaches_every_batch(
    root: Path, tmp_path: Path, predicting_both_shapes: _FakePredictor
) -> None:
    first = _both_shapes_batch(root, tmp_path)
    second = _second_started_batch(root, tmp_path, "crossings")

    outcome = payload(
        root, "project", "pre-label", "crossings", _connection(root), "--geometry", "bbox"
    )

    assert [item["batch_id"] for item in outcome["items"]] == [first, second]
    assert [item["outcome"]["annotations_written"] for item in outcome["items"]] == [6, 2]
    assert [item["outcome"]["regions_discarded"] for item in outcome["items"]] == [6, 2]


# --- pre-label statistics and progress ------------------------------------------


class _MultiClassPredictor(_FakePredictor):
    """Two signs (0.9, 0.5) and a lane polygon per asset, or nothing at all."""

    def __init__(self, *, nothing: bool = False) -> None:
        super().__init__()
        self._nothing = nothing

    def predict(self, request: object) -> object:
        def regions() -> tuple[PredictedRegion, ...]:
            if self._nothing:
                return ()
            return (
                PredictedRegion(
                    label="sign", confidence=0.9, geometry=BboxGeometry(x=1, y=2, width=3, height=4)
                ),
                PredictedRegion(
                    label="sign", confidence=0.5, geometry=BboxGeometry(x=5, y=6, width=3, height=4)
                ),
                PredictedRegion(
                    label="lane",
                    confidence=0.7,
                    geometry=PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (5.0, 5.0)]),
                ),
            )

        return (
            AssetPrediction(
                asset_id=target.asset_id, model_ref="acme/detector@abc123", regions=regions()
            )
            for target in request.targets  # type: ignore[attr-defined]
        )


def _serve(monkeypatch: pytest.MonkeyPatch, predictor: _FakePredictor) -> None:
    monkeypatch.setattr(
        prelabel_module,
        "resident",
        lambda: _FakePool(predictor, produces=frozenset({GeometryType.BBOX, GeometryType.POLYGON})),
    )


def _two_class_batch(root: Path, tmp_path: Path) -> str:
    path = tmp_path / "two-class-schema.json"
    path.write_text(
        json.dumps(
            {
                "classes": [
                    {"name": "sign", "geometries": ["bbox"]},
                    {"name": "lane", "geometries": ["polygon"]},
                ]
            }
        ),
        encoding="utf-8",
    )
    project(root, "crossings")
    ok(root, "schema", "apply", str(path), "--project", "crossings")
    batch = ok(
        root, "ingest", str(stills(tmp_path)), "--project", "crossings", "--batch-name", "stills"
    )
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    return batch


def test_pre_label_prints_a_class_table_and_the_confidence_caveat(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, _MultiClassPredictor())
    batch = _two_class_batch(root, tmp_path)

    result = run(root, "batch", "pre-label", batch, _connection(root))

    assert result.exit_code == 0, result.output
    assert result.stdout == "18\n"
    lines = [line.split() for line in result.stderr.splitlines()]
    assert [
        "class",
        "annotations",
        "share",
        "geometry",
        "conf-min",
        "conf-mean",
        "conf-max",
    ] in lines
    assert ["lane", "6", "33%", "polygon", "6", "0.70", "0.70", "0.70"] in lines
    assert ["sign", "12", "67%", "bbox", "12", "0.50", "0.70", "0.90"] in lines
    assert "model's own score, not a calibrated probability" in result.stderr


def test_pre_label_json_stays_clean_and_carries_statistics(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, _MultiClassPredictor())
    batch = _two_class_batch(root, tmp_path)

    result = run(root, "batch", "pre-label", batch, _connection(root), "--json")

    assert result.exit_code == 0, result.output
    assert "\x1b" not in result.stdout
    body = json.loads(result.stdout)
    classes = {c["label_class"]: c for c in body["items"][0]["outcome"]["statistics"]["classes"]}
    assert classes["sign"]["annotations"] == 12
    assert classes["sign"]["confidence"]["mean"] == pytest.approx(0.7)
    assert classes["lane"]["geometries"] == {"polygon": 6}
    (project_statistics,) = body["statistics"]
    assert project_statistics["confidence"]["known"] == 18
    assert {c["label_class"] for c in project_statistics["classes"]} == {"sign", "lane"}
    assert body["statistics_unavailable"] == 0


def test_pre_label_with_no_predictions_says_nothing_was_written_without_a_table(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _serve(monkeypatch, _MultiClassPredictor(nothing=True))
    batch = _two_class_batch(root, tmp_path)

    connection = _connection(root)

    text = run(root, "batch", "pre-label", batch, connection)
    body = json.loads(run(root, "batch", "pre-label", batch, connection, "--json").stdout)

    assert text.exit_code == 0, text.output
    assert "No annotations written." in text.stderr
    assert "conf-min" not in text.stderr
    assert body["items"][0]["outcome"]["statistics"] == {"classes": []}
    assert body["statistics"] == [
        {
            "project_id": body["statistics"][0]["project_id"],
            "classes": [],
            "confidence": body["statistics"][0]["confidence"],
        }
    ]


def test_pre_label_progress_redraws_one_line_on_a_terminal(
    root: Path, tmp_path: Path, predicting: _FakePredictor, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(progress_module.Progress, "_is_interactive", lambda self: True)
    _, batch = started_batch(root, tmp_path)

    result = run(root, "batch", "pre-label", batch, _connection(root))

    assert result.exit_code == 0, result.output
    assert result.stdout == "6\n"
    assert result.stderr.count(progress_module.CLEAR_LINE) == 6
    assert "Pre-labeling 6/6 asset(s) (100%)\nPre-labeled 6 asset(s)" in result.stderr


def _report(*items: PreLabelJobReport) -> PreLabelFanOutReport:
    return PreLabelFanOutReport(items)


def _stub_item(status: PreLabelJobStatus, outcome: PreLabelOutcome | None) -> PreLabelJobReport:
    batch = SimpleNamespace(id=uuid4(), name="stills", project_id=uuid4())
    return PreLabelJobReport(batch, uuid4(), status, outcome=outcome)  # type: ignore[arg-type]


def test_a_historical_outcome_says_statistics_were_not_recorded(
    capsys: pytest.CaptureFixture[str],
) -> None:
    legacy = PreLabelOutcome(1, 1, 2, "m@1")
    report = _report(_stub_item(PreLabelJobStatus.COMPLETED, legacy))

    batch_commands.finish_pre_label(report, json_out=False)
    out = capsys.readouterr()

    assert "Statistics not recorded" in out.err
    assert out.out == "2\n"

    batch_commands.finish_pre_label(report, json_out=True)
    body = json.loads(capsys.readouterr().out)
    assert body["items"][0]["outcome"]["statistics"] is None
    assert body["statistics"] == []
    assert body["statistics_unavailable"] == 1


def test_a_cancelled_job_prints_no_statistics(capsys: pytest.CaptureFixture[str]) -> None:
    report = _report(_stub_item(PreLabelJobStatus.CANCELLED, None))

    batch_commands.finish_pre_label(report, json_out=False)
    out = capsys.readouterr()

    assert ": cancelled." in out.err
    assert "Statistics" not in out.err and "conf-min" not in out.err
