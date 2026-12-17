"""Behavioral parity scenarios for the `jobs` operation family (#1627)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4

from tests.fixtures.media import write_image
from tests.mcp._flow import call as mcp_call
from tests.surfaces import _world as world_
from tests.surfaces._scenario import ALL, NO_MCP, Scenario
from tests.surfaces._surfaces import Outcome, ok, plain, scrub

import visionset.inference.readiness as readiness_module
from visionset import wire
from visionset.inference import PreLabelParameters, prepare_connection
from visionset.inference import prelabel as prelabel_module
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetPrediction,
    AssetProgress,
    BackgroundJob,
    BboxGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    PredictedRegion,
    ServedFamily,
    pre_label_job_payload,
)
from visionset.kernel.services import (
    BatchService,
    IngestService,
    JobService,
    SchemaService,
    SourceService,
    WorkspaceService,
)
from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT

SUMMARY = ("id", "batch_id", "state", "assignee", "asset_count", "allowed_actions", "pre_label_run")
DETAIL = (*SUMMARY, "batch_state", "schema_version", "progress")


def _fields(surface: Any, document: dict[str, Any], keys: tuple[str, ...]) -> Outcome:
    """The job as a client branches on it, ids named.

    MCP has no start tool and withholds ``start`` from ``allowed_actions`` (``NO_JOB_TOOL``);
    every other surface reports it.
    """
    kept = {key: document[key] for key in keys}
    if surface.name == "mcp":
        kept["allowed_actions"] = [a for a in kept["allowed_actions"] if a != "start"]
    return scrub(plain(kept), surface.names)


def _which(surface: Any, job: str) -> UUID:
    return uuid4() if job == "unknown" else surface.world.job_id


def _sdk_document(ws: WorkspaceService, job_id: UUID) -> dict[str, Any]:
    jobs = JobService(ws)
    found = jobs.get(job_id)
    batch = jobs.batch(job_id)
    return {
        **wire.job(
            found,
            batch_id=batch.id,
            batch_state=batch.state,
            pre_labeled=jobs.latest_pre_label_run(job_id),
        ),
        "batch_state": batch.state.value,
        "schema_version": batch.schema_version,
        "progress": wire.progress_counts(jobs.job_progress(job_id)),
    }


def _assets(page: dict[str, Any], names: dict[str, str]) -> Outcome:
    # ``ingested_at`` is a clock reading and each surface's workspace was ingested at its own time.
    items = [{k: v for k, v in item.items() if k != "ingested_at"} for item in page["items"]]
    return ok(**scrub(plain({"items": items, "total": page["total"]}), names))


def _approved(world: world_.World, *, batch_open: bool) -> None:
    """A job nobody has started: its batch approved, and opened for annotation or not."""
    assert world.project_id is not None
    incoming = world.root.parent / "incoming"
    incoming.mkdir(exist_ok=True)
    for index in range(world_.IMAGES):
        write_image(incoming / f"still-{index}.png", seed=index)
    with WorkspaceService.open(world.root) as workspace:
        source = SourceService(workspace).register_images(world.project_id, incoming)
        run = IngestService(workspace).ingest(source.id, batch_name="first")
        assert run.batch_id is not None
        batches = BatchService(workspace)
        world.batch_id = run.batch_id
        world.assets = [asset.id for asset in batches.assets(run.batch_id)]
        batches.approve(run.batch_id)
        (job,) = batches.jobs(run.batch_id)
        world.job_id = job.id
        if batch_open:
            batches.start(run.batch_id)


def _pending(world: world_.World) -> None:
    _approved(world, batch_open=True)


def _unopened(world: world_.World) -> None:
    _approved(world, batch_open=False)


def _mark(world: world_.World, *moves: tuple[int, AssetProgress]) -> None:
    with WorkspaceService.open(world.root) as workspace:
        for index, progress in moves:
            JobService(workspace).mark(world.job_id, world.assets[index], progress)


def _settled(world: world_.World) -> None:
    _mark(world, *[(i, AssetProgress.SKIPPED) for i in range(world_.IMAGES)])


def _completed(world: world_.World) -> None:
    _settled(world)
    with WorkspaceService.open(world.root) as workspace:
        JobService(workspace).complete(world.job_id)


def _one_skipped(world: world_.World) -> None:
    _mark(world, (1, AssetProgress.SKIPPED))


def _mixed(world: world_.World) -> None:
    _mark(world, (0, AssetProgress.ANNOTATED), (2, AssetProgress.SKIPPED))


def _assigned(world: world_.World) -> None:
    with WorkspaceService.open(world.root) as workspace:
        JobService(workspace).assign(world.job_id, "ada")


def _with_run(world: world_.World) -> None:
    world_.queue_pre_label(world)
    assert world.queued_job is not None
    world.named["run"] = world.queued_job


def _counts(**found: int) -> dict[str, int]:
    counts = dict.fromkeys(
        ("unannotated", "pre_labeled", "annotated", "skipped", "review_pending", "accepted"), 0
    )
    counts.update(found)
    return {**counts, "total": sum(counts.values())}


def _asset(surface: Any, index: int | None) -> UUID:
    return uuid4() if index is None else surface.world.assets[index]


def _counts_of(progress: dict[str, int], names: dict[str, str]) -> Outcome:
    return scrub(plain(progress), names)


def _started(surface: Any, response: dict[str, Any], after: dict[str, Any]) -> Outcome:
    return ok(job=_fields(surface, response, SUMMARY), after=_fields(surface, after, DETAIL))


def _marked(surface: Any, asset: UUID, progress: str, after: dict[str, Any]) -> Outcome:
    return ok(
        asset=surface._scrub(str(asset)),
        progress=progress,
        after=_counts_of(after["progress"], surface.names),
    )


JOB = {"job": "job"}
UNKNOWN = {"job": "unknown"}


def _mark_args(asset: int | None, progress: str, job: str = "job") -> dict[str, Any]:
    return {"job": job, "asset": asset, "progress": progress}


NO_SDK = ("rest", "cli", "mcp")


class _Pool:
    """A model that answers one box on every asset, so a run has something to write."""

    def get(self, connection: object, *, workspace_root: Any) -> _Pool:
        return self

    def served(self, connection: object, *, workspace_root: Any) -> ServedFamily:
        return ServedFamily(
            capability=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
        )

    def predict(self, request: Any) -> Any:
        region = PredictedRegion(
            label="sign",
            confidence=0.9,
            geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        )
        return (
            AssetPrediction(
                asset_id=target.asset_id, model_ref="acme/detector@abc123", regions=(region,)
            )
            for target in request.targets
        )


@contextmanager
def _runtime() -> Iterator[None]:
    with ExitStack() as stack:
        stack.enter_context(patch.object(prelabel_module, "resident", lambda: _Pool()))
        stack.enter_context(patch.object(readiness_module, "require_local_inference", lambda: None))
        yield


def _detectable(world: world_.World) -> None:
    """The open rung over a schema whose one class a box-drawing model can be asked for."""
    assert world.project_id is not None
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with WorkspaceService.open(world.root) as workspace:
        SchemaService(workspace).create_version(
            world.project_id, [LabelClass(name="sign", geometries=["bbox"])]
        )
        world_._open(workspace, world)
        with workspace.unit_of_work() as uow:
            connection = uow.inference_connections.add(
                InferenceConnection(
                    name="detector",
                    connection_type=ConnectionType.LOCAL,
                    model_id="acme/detector",
                    model_revision="abc123",
                    device="cpu",
                    precision="fp32",
                    created_at=now,
                    updated_at=now,
                )
            )
    world.named["connection"] = connection.id


def _more_batches(world: world_.World) -> None:
    """A draft and an approved batch beside the one in annotation, over the same images."""
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        batches = BatchService(workspace)
        world.draft_id = batches.create(world.project_id, "draft", world.assets[:1]).id
        approved = batches.create(world.project_id, "approved", world.assets[1:]).id
        batches.approve(approved)
        world.named["approved"] = approved


def _second_open_batch(world: world_.World) -> None:
    """A second batch in annotation, so a project launch has a selection to get right."""
    assert world.project_id is not None
    with WorkspaceService.open(world.root) as workspace:
        batches = BatchService(workspace)
        second = batches.create(world.project_id, "second", world.assets[:1]).id
        batches.approve(second)
        (job,) = batches.jobs(second)
        batches.start(second)
    world.named["second"] = second
    world.named["second-job"] = job.id


def _live_run(floor: float) -> Callable[[world_.World], None]:
    def prepare(world: world_.World) -> None:
        assert world.job_id is not None and world.batch_id is not None
        connection = world.named["connection"]
        with _runtime(), WorkspaceService.open(world.root) as workspace:
            prepared = prepare_connection(workspace, PreLabelParameters(connection))
            row = workspace.job_queue.add_live(
                BackgroundJob(
                    type=PRE_LABEL_JOB_TYPE,
                    payload=pre_label_job_payload(
                        world.job_id,
                        world.batch_id,
                        connection,
                        prepared.minimum_confidence if floor < 0 else floor,
                    ),
                )
            )
        assert row is not None
        world.named["run"] = row.id

    return prepare


def _chain(*steps: Callable[[world_.World], None]) -> Callable[[world_.World], None]:
    def prepare(world: world_.World) -> None:
        for step in steps:
            step(world)

    return prepare


def _connection(surface: Any, which: str) -> UUID:
    return uuid4() if which == "unknown" else surface.world.named["connection"]


def _batch_target(surface: Any, which: str) -> UUID:
    if which == "unknown":
        return uuid4()
    if which in surface.world.named:
        return surface.world.named[which]
    return surface._batch("draft" if which == "draft" else "open")


def _project_target(surface: Any, which: str) -> UUID:
    return uuid4() if which == "unknown" else surface.world.project_id


def _batch_ids(surface: Any, names: list[str] | None) -> list[str] | None:
    return None if names is None else [str(_batch_target(surface, name)) for name in names]


def _observed(surface: Any) -> list[UUID]:
    """The jobs a launch might touch: the world's own, and a second batch's when there is one."""
    named = surface.world.named
    return [surface.world.job_id, *([named["second-job"]] if "second-job" in named else [])]


def _launched(
    surface: Any, items: list[dict[str, Any]], jobs: list[dict[str, Any]], *, observed: bool
) -> Outcome:
    """What was launched, on which jobs and runs, and the jobs as they read afterwards.

    A REST launch only queues and the dispatcher runs the row; the CLI and MCP run it before they
    answer. Every surface is therefore read back through its own job read once it has settled.
    """
    return ok(
        launched=surface._scrub(plain(items)),
        jobs=[_fields(surface, job, DETAIL) for job in jobs] if observed else None,
    )


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("job-show-open", "open", "job_show", JOB, ALL, expected={"state": "in_progress"}),
    Scenario(
        "job-show-pre-labeled",
        world_.PRE_LABELED,
        "job_show",
        JOB,
        ALL,
        expected={"progress": _counts(pre_labeled=2, unannotated=1)},
    ),
    Scenario(
        "job-show-completed", "promoted", "job_show", JOB, ALL, expected={"state": "completed"}
    ),
    Scenario(
        "job-show-pending-in-an-open-batch",
        "schema",
        "job_show",
        JOB,
        ALL,
        prepare=_pending,
        expected={"state": "pending", "batch_state": "in_annotation"},
    ),
    Scenario(
        "job-show-pending-in-an-approved-batch",
        "schema",
        "job_show",
        JOB,
        ALL,
        prepare=_unopened,
        expected={"state": "pending", "batch_state": "approved"},
    ),
    Scenario(
        "job-show-assigned",
        "open",
        "job_show",
        JOB,
        ALL,
        prepare=_assigned,
        expected={"assignee": "ada"},
    ),
    Scenario("job-show-with-a-pre-label-run", "open", "job_show", JOB, ALL, prepare=_with_run),
    Scenario("job-show-unknown", "open", "job_show", UNKNOWN, ALL, refusal="JOB_NOT_FOUND"),
    Scenario(
        "job-progress-untouched",
        "open",
        "job_progress",
        JOB,
        NO_MCP,
        expected=_counts(unannotated=3),
    ),
    Scenario(
        "job-progress-pre-labeled",
        world_.PRE_LABELED,
        "job_progress",
        JOB,
        NO_MCP,
        expected=_counts(pre_labeled=2, unannotated=1),
    ),
    Scenario(
        "job-progress-after-marks",
        "open",
        "job_progress",
        JOB,
        NO_MCP,
        prepare=_mixed,
        expected=_counts(annotated=1, skipped=1, unannotated=1),
    ),
    Scenario(
        "job-progress-of-a-completed-job",
        "promoted",
        "job_progress",
        JOB,
        NO_MCP,
        expected=_counts(annotated=3),
    ),
    Scenario(
        "job-progress-unknown", "open", "job_progress", UNKNOWN, NO_MCP, refusal="JOB_NOT_FOUND"
    ),
    Scenario("job-start-in-an-open-batch", "schema", "job_start", JOB, NO_MCP, prepare=_pending),
    Scenario(
        "job-start-in-an-approved-batch",
        "schema",
        "job_start",
        JOB,
        NO_MCP,
        prepare=_unopened,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "job-start-already-started", "open", "job_start", JOB, NO_MCP, refusal="INVALID_TRANSITION"
    ),
    Scenario(
        "job-start-completed",
        "open",
        "job_start",
        JOB,
        NO_MCP,
        prepare=_completed,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "job-start-in-a-promoted-batch",
        "promoted",
        "job_start",
        JOB,
        NO_MCP,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario("job-start-unknown", "open", "job_start", UNKNOWN, NO_MCP, refusal="JOB_NOT_FOUND"),
    Scenario("job-complete-settled", "open", "job_complete", JOB, ALL, prepare=_settled),
    Scenario(
        "job-complete-with-unannotated-assets",
        "open",
        "job_complete",
        JOB,
        ALL,
        prepare=_one_skipped,
        refusal="JOB_NOT_COMPLETE",
    ),
    Scenario(
        "job-complete-with-pre-labeled-assets",
        world_.PRE_LABELED,
        "job_complete",
        JOB,
        ALL,
        refusal="JOB_NOT_COMPLETE",
    ),
    Scenario(
        "job-complete-twice",
        "open",
        "job_complete",
        JOB,
        ALL,
        prepare=_completed,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "job-complete-in-a-promoted-batch",
        "promoted",
        "job_complete",
        JOB,
        ALL,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario("job-complete-unknown", "open", "job_complete", UNKNOWN, ALL, refusal="JOB_NOT_FOUND"),
    Scenario("job-next-all", "open", "job_next", {"job": "job", "count": None}, ALL),
    Scenario("job-next-two", "open", "job_next", {"job": "job", "count": 2}, ALL),
    Scenario(
        "job-next-skips-settled-assets",
        "open",
        "job_next",
        {"job": "job", "count": None},
        ALL,
        prepare=_one_skipped,
    ),
    Scenario(
        "job-next-leaves-out-pre-labeled-assets",
        world_.PRE_LABELED,
        "job_next",
        {"job": "job", "count": None},
        ALL,
    ),
    Scenario(
        "job-next-nothing-left",
        "open",
        "job_next",
        {"job": "job", "count": 5},
        ALL,
        prepare=_settled,
    ),
    Scenario(
        "job-next-unknown",
        "open",
        "job_next",
        {"job": "unknown", "count": None},
        ALL,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario("job-mark-skipped", "open", "job_mark", _mark_args(1, "skipped"), ALL),
    Scenario("job-mark-annotated", "open", "job_mark", _mark_args(0, "annotated"), ALL),
    Scenario(
        "job-mark-unchanged",
        "open",
        "job_mark",
        _mark_args(0, "unannotated"),
        ALL,
    ),
    Scenario(
        "job-mark-for-review",
        "open",
        "job_mark",
        _mark_args(0, "review_pending"),
        ALL,
        prepare=_mixed,
    ),
    Scenario(
        "job-mark-pre-labeled-skipped",
        world_.PRE_LABELED,
        "job_mark",
        _mark_args(0, "skipped"),
        ALL,
    ),
    Scenario(
        "job-mark-straight-to-accepted",
        "open",
        "job_mark",
        _mark_args(0, "accepted"),
        ALL,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "job-mark-a-skipped-asset-annotated",
        "open",
        "job_mark",
        _mark_args(2, "annotated"),
        ALL,
        prepare=_mixed,
        refusal="INVALID_TRANSITION",
    ),
    Scenario(
        "job-mark-in-a-completed-job",
        "promoted",
        "job_mark",
        _mark_args(0, "skipped"),
        ALL,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "job-mark-in-an-approved-batch",
        "schema",
        "job_mark",
        _mark_args(0, "skipped"),
        ALL,
        prepare=_unopened,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "job-mark-an-asset-of-another-job",
        "open",
        "job_mark",
        _mark_args(None, "skipped"),
        ALL,
        refusal="ASSET_NOT_IN_JOB",
    ),
    Scenario(
        "job-mark-unknown",
        "open",
        "job_mark",
        _mark_args(0, "skipped", "unknown"),
        ALL,
        refusal="JOB_NOT_FOUND",
    ),
)


def _completed_batch(world: world_.World) -> None:
    _completed(world)
    with WorkspaceService.open(world.root) as workspace:
        BatchService(workspace).complete(world.batch_id)


READY = _detectable
WITH_BATCHES = _chain(_detectable, _more_batches)
WITH_SECOND = _chain(_detectable, _second_open_batch)
FINISHED_JOB = _chain(_detectable, _completed)
FINISHED_BATCH = _chain(_detectable, _completed_batch)
JOINABLE = _chain(_detectable, _live_run(-1.0))
CONFLICTING = _chain(_detectable, _live_run(0.9))


def _plan(batch: str, connection: str = "known") -> dict[str, Any]:
    return {"batch": batch, "connection": connection}


def _batch_launch(batch: str, connection: str = "known", observe: bool = True) -> dict[str, Any]:
    return {"batch": batch, "connection": connection, "observe": observe}


def _job_launch(job: str, connection: str = "known", observe: bool = True) -> dict[str, Any]:
    return {"job": job, "connection": connection, "observe": observe}


def _floor_launch(floors: dict[str, float]) -> dict[str, Any]:
    return {"job": "job", "connection": "known", "floors": floors}


def _project_launch(
    project: str = "known",
    connection: str = "known",
    batches: list[str] | None = None,
) -> dict[str, Any]:
    return {"project": project, "connection": connection, "batches": batches}


PRE_LABEL_SCENARIOS: tuple[Scenario, ...] = (
    Scenario("plan-open-batch", "project", "prelabel_plan", _plan("open"), NO_SDK, prepare=READY),
    Scenario(
        "plan-draft-batch",
        "project",
        "prelabel_plan",
        _plan("draft"),
        NO_SDK,
        prepare=WITH_BATCHES,
        expected={"schema_pinned": False},
    ),
    Scenario(
        "plan-approved-batch",
        "project",
        "prelabel_plan",
        _plan("approved"),
        NO_SDK,
        prepare=WITH_BATCHES,
        expected={"schema_pinned": True},
    ),
    Scenario(
        "plan-completed-batch",
        "project",
        "prelabel_plan",
        _plan("open"),
        NO_SDK,
        prepare=FINISHED_BATCH,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "plan-unknown-batch",
        "project",
        "prelabel_plan",
        _plan("unknown"),
        NO_SDK,
        prepare=READY,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "plan-unknown-connection",
        "project",
        "prelabel_plan",
        _plan("open", "unknown"),
        NO_SDK,
        prepare=READY,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    Scenario(
        "prelabel-batch-open",
        "project",
        "prelabel_batch",
        _batch_launch("open"),
        NO_SDK,
        prepare=READY,
    ),
    Scenario(
        "prelabel-batch-draft",
        "project",
        "prelabel_batch",
        _batch_launch("draft"),
        NO_SDK,
        prepare=WITH_BATCHES,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "prelabel-batch-approved",
        "project",
        "prelabel_batch",
        _batch_launch("approved"),
        NO_SDK,
        prepare=WITH_BATCHES,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "prelabel-batch-unknown",
        "project",
        "prelabel_batch",
        _batch_launch("unknown"),
        NO_SDK,
        prepare=READY,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "prelabel-batch-unknown-connection",
        "project",
        "prelabel_batch",
        _batch_launch("open", "unknown"),
        NO_SDK,
        prepare=READY,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    Scenario(
        "prelabel-batch-every-job-finished",
        "project",
        "prelabel_batch",
        _batch_launch("open"),
        NO_SDK,
        prepare=FINISHED_JOB,
    ),
    Scenario(
        "prelabel-batch-joins-a-live-run",
        "project",
        "prelabel_batch",
        _batch_launch("open", observe=False),
        NO_SDK,
        prepare=JOINABLE,
    ),
    Scenario(
        "prelabel-batch-conflicts-with-a-live-run",
        "project",
        "prelabel_batch",
        _batch_launch("open"),
        NO_SDK,
        prepare=CONFLICTING,
        refusal="PRE_LABEL_RUN_CONFLICT",
    ),
    Scenario(
        "prelabel-job-open", "project", "prelabel_job", _job_launch("job"), NO_SDK, prepare=READY
    ),
    Scenario(
        "prelabel-job-finished",
        "project",
        "prelabel_job",
        _job_launch("job"),
        NO_SDK,
        prepare=FINISHED_JOB,
        refusal="JOB_FINISHED",
    ),
    Scenario(
        "prelabel-job-in-a-completed-batch",
        "project",
        "prelabel_job",
        _job_launch("job"),
        NO_SDK,
        prepare=FINISHED_BATCH,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "prelabel-job-unknown",
        "project",
        "prelabel_job",
        _job_launch("unknown"),
        NO_SDK,
        prepare=READY,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "prelabel-job-unknown-connection",
        "project",
        "prelabel_job",
        _job_launch("job", "unknown"),
        NO_SDK,
        prepare=READY,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    Scenario(
        "prelabel-job-joins-a-live-run",
        "project",
        "prelabel_job",
        _job_launch("job", observe=False),
        NO_SDK,
        prepare=JOINABLE,
    ),
    Scenario(
        "prelabel-job-conflicts-with-a-live-run",
        "project",
        "prelabel_job",
        _job_launch("job"),
        NO_SDK,
        prepare=CONFLICTING,
        refusal="PRE_LABEL_RUN_CONFLICT",
    ),
    Scenario(
        "prelabel-project-every-open-batch",
        "project",
        "prelabel_project",
        _project_launch(),
        NO_SDK,
        prepare=WITH_SECOND,
    ),
    Scenario(
        "prelabel-project-one-named-batch",
        "project",
        "prelabel_project",
        _project_launch(batches=["second"]),
        NO_SDK,
        prepare=WITH_SECOND,
    ),
    Scenario(
        "prelabel-project-no-open-batch",
        "project",
        "prelabel_project",
        _project_launch(),
        NO_SDK,
        prepare=FINISHED_BATCH,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "prelabel-project-named-batch-not-open",
        "project",
        "prelabel_project",
        _project_launch(batches=["draft"]),
        NO_SDK,
        prepare=_chain(_detectable, _more_batches),
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "prelabel-project-named-batch-elsewhere",
        "project",
        "prelabel_project",
        _project_launch(batches=["unknown"]),
        NO_SDK,
        prepare=READY,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "prelabel-project-unknown",
        "project",
        "prelabel_project",
        _project_launch("unknown"),
        NO_SDK,
        prepare=READY,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "prelabel-project-unknown-connection",
        "project",
        "prelabel_project",
        _project_launch(connection="unknown"),
        NO_SDK,
        prepare=READY,
        refusal="INFERENCE_CONNECTION_NOT_FOUND",
    ),
    Scenario(
        "prelabel-class-floor-at-the-score-keeps-the-label",
        "project",
        "prelabel_class_floors",
        _floor_launch({"sign": 0.9}),
        NO_SDK,
        prepare=READY,
    ),
    Scenario(
        "prelabel-class-floor-above-the-score-writes-nothing",
        "project",
        "prelabel_class_floors",
        _floor_launch({"sign": 0.91}),
        NO_SDK,
        prepare=READY,
    ),
    Scenario(
        "prelabel-class-floor-unknown-class",
        "project",
        "prelabel_class_floors",
        _floor_launch({"plane": 0.5}),
        NO_SDK,
        prepare=READY,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    Scenario(
        "prelabel-class-floor-conflicts-with-a-live-run-without-floors",
        "project",
        "prelabel_class_floors",
        _floor_launch({"sign": 0.5}),
        NO_SDK,
        prepare=JOINABLE,
        refusal="PRE_LABEL_RUN_CONFLICT",
    ),
)


SCENARIOS = SCENARIOS + PRE_LABEL_SCENARIOS


class SdkVerbs:
    def job_show(self, job: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            return ok(**_fields(self, _sdk_document(ws, _which(self, job)), DETAIL))

        return self._try(act)

    def job_progress(self, job: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            counts = JobService(ws).job_progress(_which(self, job))
            return ok(**plain(wire.progress_counts(counts)))

        return self._try(act)

    def job_start(self, job: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            job_id = _which(self, job)
            jobs = JobService(ws)
            started = jobs.start(job_id)
            batch = jobs.batch(job_id)
            response = wire.job(
                started,
                batch_id=batch.id,
                batch_state=batch.state,
                pre_labeled=jobs.latest_pre_label_run(job_id),
            )
            return _started(self, response, _sdk_document(ws, job_id))

        return self._try(act)

    def job_complete(self, job: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            job_id = _which(self, job)
            jobs = JobService(ws)
            completed = jobs.complete(job_id)
            batch = jobs.batch(job_id)
            response = wire.job(
                completed,
                batch_id=batch.id,
                batch_state=batch.state,
                pre_labeled=jobs.latest_pre_label_run(job_id),
            )
            return _started(self, response, _sdk_document(ws, job_id))

        return self._try(act)

    def job_next(self, job: str, count: int | None) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            found = JobService(ws).next_pending(
                _which(self, job), NEXT_PENDING_DEFAULT if count is None else count
            )
            return _assets(wire.page([wire.asset(a) for a in found]), self.names)

        return self._try(act)

    def job_mark(self, job: str, asset: int | None, progress: str) -> Outcome:
        def act(ws: WorkspaceService) -> Outcome:
            job_id = _which(self, job)
            target = _asset(self, asset)
            JobService(ws).mark(job_id, target, AssetProgress(progress))
            return _marked(self, target, progress, _sdk_document(ws, job_id))

        return self._try(act)


class RestVerbs:
    def _jobs_document(self, job_id: UUID) -> dict[str, Any]:
        found = self._answer(self.client.get(f"/jobs/{job_id}"), 200)
        if "refused" in found:
            return found
        batch = self._answer(self.client.get(f"/batches/{found['batch_id']}"), 200)
        progress = self._answer(self.client.get(f"/jobs/{job_id}/progress"), 200)
        return {
            **found,
            "batch_state": batch["state"],
            "schema_version": batch["schema_version"],
            "progress": progress,
        }

    def job_show(self, job: str) -> Outcome:
        document = self._jobs_document(_which(self, job))
        if "refused" in document:
            return document
        return ok(**_fields(self, document, DETAIL))

    def job_progress(self, job: str) -> Outcome:
        response = self.client.get(f"/jobs/{_which(self, job)}/progress")
        return self._fold(self._answer(response, 200), lambda body: ok(**body))

    def _jobs_transition(self, job: str, action: str) -> Outcome:
        job_id = _which(self, job)
        answer = self._answer(self.client.post(f"/jobs/{job_id}/{action}"), 200)
        if "refused" in answer:
            return answer
        return _started(self, answer, self._jobs_document(job_id))

    def job_start(self, job: str) -> Outcome:
        return self._jobs_transition(job, "start")

    def job_complete(self, job: str) -> Outcome:
        return self._jobs_transition(job, "complete")

    def job_next(self, job: str, count: int | None) -> Outcome:
        params = {} if count is None else {"n": count}
        response = self.client.get(f"/jobs/{_which(self, job)}/next", params=params)
        return self._fold(self._answer(response, 200), lambda body: _assets(body, self.names))

    def job_mark(self, job: str, asset: int | None, progress: str) -> Outcome:
        job_id = _which(self, job)
        target = _asset(self, asset)
        response = self.client.put(
            f"/jobs/{job_id}/assets/{target}/progress", json={"progress": progress}
        )
        answer = self._answer(response, 200)
        if "refused" in answer:
            return answer
        return _marked(
            self, UUID(answer["asset_id"]), answer["progress"], self._jobs_document(job_id)
        )

    def _prelabel_read(self) -> list[dict[str, Any]]:
        return [self._jobs_document(job_id) for job_id in _observed(self)]

    def prelabel_plan(self, batch: str, connection: str) -> Outcome:
        with _runtime():
            response = self.client.get(
                f"/batches/{_batch_target(self, batch)}/pre-label",
                params={"connection_id": str(_connection(self, connection))},
            )
            return self._fold(
                self._answer(response, 200), lambda body: ok(**self._scrub(plain(body)))
            )

    def _prelabel_answer(self, answer: Any, *, batch: bool, observe: bool) -> Outcome:
        if "refused" in answer:
            return answer
        items = [
            {
                **({"batch": item["batch_id"]} if batch else {}),
                "job": item["annotation_job_id"],
                "run": item["job"]["id"],
                "joined": item["joined"],
            }
            for item in answer["items"]
        ]
        return _launched(self, items, self._prelabel_read() if observe else [], observed=observe)

    def prelabel_batch(self, batch: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            response = self.client.post(
                f"/batches/{_batch_target(self, batch)}/pre-label",
                json={"connection_id": str(_connection(self, connection))},
            )
            answer = self._answer(response, 202)
        return self._prelabel_answer(answer, batch=False, observe=observe)

    def prelabel_job(self, job: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            response = self.client.post(
                f"/jobs/{_which(self, job)}/pre-label",
                json={"connection_id": str(_connection(self, connection))},
            )
            answer = self._answer(response, 202)
        if "refused" in answer:
            return answer
        return _launched(
            self,
            [{"run": answer["id"]}],
            self._prelabel_read() if observe else [],
            observed=observe,
        )

    def prelabel_class_floors(self, job: str, connection: str, floors: dict[str, float]) -> Outcome:
        with _runtime():
            response = self.client.post(
                f"/jobs/{_which(self, job)}/pre-label",
                json={
                    "connection_id": str(_connection(self, connection)),
                    "class_minimum_confidence": floors,
                },
            )
            answer = self._answer(response, 202)
            if "refused" in answer:
                return answer
            run = self._answer(self.client.get(f"/background-jobs/{answer['id']}"), 200)
        return self._fold(
            run, lambda found: ok(annotations_written=found["result"]["annotations_written"])
        )

    def prelabel_project(self, project: str, connection: str, batches: list[str] | None) -> Outcome:
        with _runtime():
            response = self.client.post(
                f"/projects/{_project_target(self, project)}/batches/pre-label",
                json={
                    "connection_id": str(_connection(self, connection)),
                    "batch_ids": _batch_ids(self, batches),
                },
            )
            answer = self._answer(response, 202)
        return self._prelabel_answer(answer, batch=True, observe=True)


class CliVerbs:
    def job_show(self, job: str) -> Outcome:
        code, body = self._run("job", "show", str(_which(self, job)))
        return self._fold(code, body, lambda found: ok(**_fields(self, found, DETAIL)))

    def job_progress(self, job: str) -> Outcome:
        code, body = self._run("job", "progress", str(_which(self, job)))
        return self._fold(code, body, lambda found: ok(**found))

    def _jobs_transition(self, job: str, command: str) -> Outcome:
        job_id = _which(self, job)
        code, body = self._run("job", command, str(job_id))
        if code != 0:
            return self._fold(code, body, lambda _: {})
        _, after = self._run("job", "show", str(job_id))
        return _started(self, body, after)

    def job_start(self, job: str) -> Outcome:
        return self._jobs_transition(job, "start")

    def job_complete(self, job: str) -> Outcome:
        return self._jobs_transition(job, "complete")

    def job_next(self, job: str, count: int | None) -> Outcome:
        flags = [] if count is None else ["--count", str(count)]
        code, body = self._run("job", "next", str(_which(self, job)), *flags)
        return self._fold(code, body, lambda found: _assets(found, self.names))

    def job_mark(self, job: str, asset: int | None, progress: str) -> Outcome:
        job_id = _which(self, job)
        target = _asset(self, asset)
        code, body = self._run("job", "mark", str(job_id), str(target), "--progress", progress)
        if code != 0:
            return self._fold(code, body, lambda _: {})
        _, after = self._run("job", "show", str(job_id))
        return _marked(self, UUID(body["asset_id"]), body["progress"], after)

    def prelabel_plan(self, batch: str, connection: str) -> Outcome:
        with _runtime():
            code, body = self._run(
                "inference",
                "plan",
                str(_batch_target(self, batch)),
                str(_connection(self, connection)),
            )
        return self._fold(code, body, lambda found: ok(**self._scrub(plain(found))))

    def _prelabel_after(self) -> list[dict[str, Any]]:
        return [self._run("job", "show", str(job_id))[1] for job_id in _observed(self)]

    def _prelabel_items(self, body: dict[str, Any], *, batch: bool, observe: bool) -> Outcome:
        items = [
            {
                **({"batch": item["batch_id"]} if batch else {}),
                "job": item["job_id"],
                "run": item["run_id"],
                "joined": item["joined"],
            }
            for item in body["items"]
        ]
        return _launched(self, items, self._prelabel_after() if observe else [], observed=observe)

    def prelabel_batch(self, batch: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            code, body = self._run(
                "batch",
                "pre-label",
                str(_batch_target(self, batch)),
                str(_connection(self, connection)),
            )
        return self._fold(
            code, body, lambda found: self._prelabel_items(found, batch=False, observe=observe)
        )

    def prelabel_job(self, job: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            code, body = self._run(
                "job", "pre-label", str(_which(self, job)), str(_connection(self, connection))
            )
        return self._fold(
            code,
            body,
            lambda found: _launched(
                self,
                [{"run": item["run_id"]} for item in found["items"]],
                self._prelabel_after() if observe else [],
                observed=observe,
            ),
        )

    def prelabel_class_floors(self, job: str, connection: str, floors: dict[str, float]) -> Outcome:
        flags = [f"--class-minimum-confidence={name}={floor}" for name, floor in floors.items()]
        with _runtime():
            code, body = self._run(
                "job",
                "pre-label",
                str(_which(self, job)),
                str(_connection(self, connection)),
                *flags,
            )
        return self._fold(
            code, body, lambda found: ok(annotations_written=found["annotations_written"])
        )

    def prelabel_project(self, project: str, connection: str, batches: list[str] | None) -> Outcome:
        flags = [f"--batch={batch}" for batch in _batch_ids(self, batches) or []]
        with _runtime():
            code, body = self._run(
                "project",
                "pre-label",
                str(_project_target(self, project)),
                str(_connection(self, connection)),
                *flags,
            )
        return self._fold(
            code, body, lambda found: self._prelabel_items(found, batch=True, observe=True)
        )


class McpVerbs:
    def job_show(self, job: str) -> Outcome:
        return self._fold(
            "get_job",
            lambda found: ok(**_fields(self, found, DETAIL)),
            job_id=str(_which(self, job)),
        )

    def _jobs_after(self, job_id: UUID) -> dict[str, Any]:
        result = mcp_call("get_job", job_id=str(job_id))
        assert result.structured_content is not None
        return result.structured_content

    def job_complete(self, job: str) -> Outcome:
        job_id = _which(self, job)
        return self._fold(
            "complete_job",
            # ``job_started`` is MCP's alone (autostart on write), and ``_fields`` leaves it out.
            lambda found: _started(self, found, self._jobs_after(job_id)),
            job_id=str(job_id),
        )

    def job_next(self, job: str, count: int | None) -> Outcome:
        kept = {} if count is None else {"count": count}
        return self._fold(
            "next_pending_assets",
            lambda found: _assets(found, self.names),
            job_id=str(_which(self, job)),
            **kept,
        )

    def job_mark(self, job: str, asset: int | None, progress: str) -> Outcome:
        job_id = _which(self, job)
        target = _asset(self, asset)
        return self._fold(
            "set_asset_progress",
            lambda found: _marked(
                self, UUID(found["asset_id"]), found["progress"], self._jobs_after(job_id)
            ),
            job_id=str(job_id),
            asset_id=str(target),
            progress=progress,
        )

    def prelabel_plan(self, batch: str, connection: str) -> Outcome:
        with _runtime():
            return self._fold(
                "get_pre_label_plan",
                lambda found: ok(**self._scrub(plain(found))),
                batch_id=str(_batch_target(self, batch)),
                connection=str(_connection(self, connection)),
            )

    def _prelabel_after(self) -> list[dict[str, Any]]:
        return [self._jobs_after(job_id) for job_id in _observed(self)]

    def _prelabel_items(self, found: dict[str, Any], *, batch: bool, observe: bool) -> Outcome:
        items = [
            {
                **({"batch": item["batch_id"]} if batch else {}),
                "job": item["job_id"],
                "run": item["run_id"],
                "joined": item["joined"],
            }
            for item in found["items"]
        ]
        return _launched(self, items, self._prelabel_after() if observe else [], observed=observe)

    def prelabel_batch(self, batch: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            return self._fold(
                "pre_label_batch",
                lambda found: self._prelabel_items(found, batch=False, observe=observe),
                batch_id=str(_batch_target(self, batch)),
                connection=str(_connection(self, connection)),
            )

    def prelabel_job(self, job: str, connection: str, observe: bool) -> Outcome:
        with _runtime():
            return self._fold(
                "pre_label_job",
                lambda found: _launched(
                    self,
                    [{"run": found["run_id"]}],
                    self._prelabel_after() if observe else [],
                    observed=observe,
                ),
                job_id=str(_which(self, job)),
                connection=str(_connection(self, connection)),
            )

    def prelabel_class_floors(self, job: str, connection: str, floors: dict[str, float]) -> Outcome:
        with _runtime():
            return self._fold(
                "pre_label_job",
                lambda found: ok(annotations_written=found["annotations_written"]),
                job_id=str(_which(self, job)),
                connection=str(_connection(self, connection)),
                class_minimum_confidence=floors,
            )

    def prelabel_project(self, project: str, connection: str, batches: list[str] | None) -> Outcome:
        with _runtime():
            return self._fold(
                "pre_label_project",
                lambda found: self._prelabel_items(found, batch=True, observe=True),
                project=str(_project_target(self, project)),
                connection=str(_connection(self, connection)),
                batch_ids=_batch_ids(self, batches),
            )
