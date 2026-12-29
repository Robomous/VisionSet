# usage: from visionset.mcp import batches
"""Batch tools: the one-way lifecycle, and the two listings that drive iteration.

``draft`` → ``approve`` → ``start`` → ``complete``, and there is no way back.
Approval freezes membership, pins the project's active schema version, and cuts
the batch into jobs; nothing after that can return it to a draft, because the
jobs are already partitioned against the pin.

**Membership editing is ``draft``-only.** ``add_batch_assets`` and
``remove_batch_assets`` are the twins of the REST routes, and an agent assembling
a batch out of assets it has already listed is the shape they serve. After
approval there is no
membership edit at all: the way to exclude an asset is ``set_asset_progress`` with
``skipped``, which keeps the decision on the record, and the tools say so where a
model will read it.

**Removing membership is not deleting an asset**, and both the tool name and its
description say so — the asset stays in its project and in every other batch. An
agent that reads "delete" and reaches for it to clean up a project would be doing
something only deleting the whole batch does.

``delete_batch`` is the module's one destructive tool and is registered **only**
under ``--allow-destructive``, with ``delete_project``, for the reason
``DESTRUCTIVE_TOOLS`` gives: when the caller is a model, ``confirm`` is a
parameter it reads in the same listing it chooses from, so the gate has to sit
somewhere the agent cannot reach. It deletes the batch's assets and their labels
with it, except those used elsewhere, which its description leads with.

``list_batch_jobs`` folds into ``get_batch``: a batch's jobs are how it is worked,
so an agent asking about a batch is about to ask about its jobs.

``jobs_of`` is the ``BySize`` partition and there is no way to spell
``BySegments``. That variant's own docstring says the caller has already decided
the split, and the only caller holding an exact partition is a program with the
SDK. It is also the one partition that can be *wrong*, with four distinct
refusals, and handing a model the chance to meet all four buys nothing.
"""

from __future__ import annotations

from typing import Annotated, Any, NotRequired
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import ConfigDict, Field, StrictBool, StrictFloat, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.inference import (
    PreLabelFanOutReport,
    PreLabelJobReport,
    PreLabelParameters,
    geometry_selection,
    named_prompt,
    named_task,
    planned,
    prepare_batch_launch,
    prepare_project_launch,
    run_launch,
    workspace_embedder,
)
from visionset.jobs.inline import Surface, pre_label_observer
from visionset.kernel.domain import (
    PROFILE_DEFAULT_SAMPLES,
    AnalyticsEmbeddingModel,
    AssetProgress,
    AssetSort,
    BySize,
    DatasetActor,
    GeometryType,
    LabelPolicy,
    Partition,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    InferenceConnectionService,
    IngestProfileService,
    JobService,
    ProjectService,
    WorkspaceService,
)
from visionset.mcp._errors import Refusal, from_arguments
from visionset.mcp._progress import PreLabelProgress, call_cancelled, reporting
from visionset.mcp._resolve import ConnectionRef, ProjectRef, identifier
from visionset.mcp._surface import mcp_batch, mcp_job
from visionset.mcp._workspace import opened_workspace
from visionset.wire import ingest_profile as wire_profile
from visionset.wire import shapes

BatchRef = Annotated[str, Field(description="The batch, by id. Batch names are not unique.")]
"""The batch a tool acts on. Module-level for the ``inspect.signature`` reason."""


closed = with_config(ConfigDict(extra="forbid"))


@closed
class BatchWithJobs(shapes.Batch):
    jobs: list[shapes.Job]


@closed
class BatchMembershipChanged(BatchWithJobs):
    changed: list[str]


@closed
class BatchApproved(BatchWithJobs):
    started: bool


@closed
class BatchCompleted(BatchWithJobs):
    promoted: int


@closed
class BatchFinished(BatchCompleted):
    jobs_completed: int


@closed
class BatchDeleted(TypedDict):
    deleted: BatchWithJobs
    assets_deleted: int
    assets_kept: int
    annotations_deleted: int


@closed
class PreLabelErrorReport(TypedDict):
    code: str | None
    message: str


@closed
class PreLabelOutcomeReport(TypedDict):
    job_id: str
    status: str
    joined: bool
    run_id: str | None
    error: NotRequired[PreLabelErrorReport]
    assets_considered: NotRequired[int]
    assets_labeled: NotRequired[int]
    annotations_written: NotRequired[int]
    annotations_replaced: NotRequired[int]
    assets_protected: NotRequired[int]
    model_ref: NotRequired[str | None]
    stopped_early: NotRequired[bool]
    assets_skipped: NotRequired[int]
    regions_discarded: NotRequired[int]
    regions_out_of_bounds: NotRequired[int]
    plan: NotRequired[shapes.PreLabelPlan]
    statistics: NotRequired[shapes.PreLabelStatistics]


@closed
class JobPreLabelOutcome(PreLabelOutcomeReport):
    pass


@closed
class PreLabelFailure(PreLabelErrorReport):
    job_id: str
    batch_id: str


@closed
class BatchPreLabeled(TypedDict):
    items: list[JobPreLabelOutcome]
    annotations_written: int
    counts: dict[str, int]
    stopped: bool
    failed: PreLabelFailure | None
    statistics: list[shapes.PreLabelProjectStatistics]
    statistics_unavailable: int


@closed
class ProjectBatchPreLabelOutcome(JobPreLabelOutcome):
    batch_id: str
    batch_name: str


@closed
class ProjectPreLabeled(TypedDict):
    items: list[ProjectBatchPreLabelOutcome]
    annotations_written: int
    counts: dict[str, int]
    stopped: bool
    failed: PreLabelFailure | None
    statistics: list[shapes.PreLabelProjectStatistics]
    statistics_unavailable: int


def _batch_payload(workspace: WorkspaceService, batch_id: UUID) -> BatchWithJobs:
    """The batch, its progress and its jobs — the shape most tools return."""
    batches = BatchService(workspace)
    batch = batches.get(batch_id)
    job_service = JobService(workspace)
    counts = job_service.batch_progress(batch.id)
    jobs = batches.jobs(batch.id)
    runs = job_service.pre_label_runs()
    return {
        **mcp_batch(
            wire.batch(
                batch,
                counts,
                promoted=DatasetService(workspace).promoted_asset_ids(batch.project_id),
                pre_labeled=batches.latest_pre_label_job(batch.id),
                modalities=batches.modalities(batch.project_id).get(batch.id, ()),
            )
        ),
        "jobs": [
            mcp_job(
                wire.job(j, batch_id=batch.id, batch_state=batch.state, pre_labeled=runs.get(j.id))
            )
            for j in jobs
        ],
    }


def create_batch(
    project: ProjectRef,
    name: Annotated[str, Field(description="What to call the batch.")],
    asset_ids: Annotated[
        list[str] | None,
        Field(description="Which of the project's assets to put in it. Omit to start empty."),
    ] = None,
) -> BatchWithJobs:
    """Start a draft batch over a chosen set of a project's assets.

    Most batches are born from an ingest run, which puts what it gathered into
    one — this is for the other case: curating a batch out of assets that are
    already in the project.

    A draft, so membership stays editable until `approve_batch` freezes it and
    pins the schema. To correct a batch that is already finished, use
    `create_correction_batch` instead: that one records the lineage.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        created = BatchService(workspace).create(
            resolved.id,
            name,
            [identifier(one, what="asset_id") for one in asset_ids or []],
        )
        return _batch_payload(workspace, created.id)


def add_batch_assets(
    batch_id: BatchRef,
    asset_ids: Annotated[
        list[str],
        Field(description="Which of the project's assets to put in the batch.", min_length=1),
    ],
) -> BatchMembershipChanged:
    """Put assets into a draft batch.

    Only while the batch is a draft: approval cuts it into jobs against a pinned
    schema, so an asset added afterwards would belong to no job. A batch past
    `draft` refuses this, and there is no flag that lifts it — check
    `allowed_actions` for `edit_membership` before offering it.

    Adding an asset the batch already holds is not an error and writes nothing.
    `changed` lists the ids this call actually added, so three ids of which two
    were already members reports one.
    """
    with opened_workspace() as workspace:
        change = BatchService(workspace).add_assets(
            identifier(batch_id, what="batch_id"),
            [identifier(one, what="asset_id") for one in asset_ids],
        )
        return {
            **_batch_payload(workspace, change.batch.id),
            "changed": [str(one) for one in change.changed],
        }


def remove_batch_assets(
    batch_id: BatchRef,
    asset_ids: Annotated[
        list[str],
        Field(description="Which assets to take out of the batch.", min_length=1),
    ],
) -> BatchMembershipChanged:
    """Take assets out of a draft batch. This does not delete anything.

    The asset stays in its project, keeps its annotations, and stays in every
    other batch that carries it; only this batch stops listing it. There is no
    tool that deletes an asset.

    Only while the batch is a draft, and after approval the refusal is the point:
    a job already describes work over that asset. From then on the way to exclude
    one is `set_asset_progress` with `skipped`, which records the decision instead
    of erasing it.

    An id the batch does not hold is ignored rather than refused; `changed`
    reports what actually went.
    """
    with opened_workspace() as workspace:
        change = BatchService(workspace).remove_assets(
            identifier(batch_id, what="batch_id"),
            [identifier(one, what="asset_id") for one in asset_ids],
        )
        return {
            **_batch_payload(workspace, change.batch.id),
            "changed": [str(one) for one in change.changed],
        }


def list_batches(project: ProjectRef) -> shapes.Page[shapes.Batch]:
    """List a project's batches with where each one's assets have got to.

    The overview of outstanding work: `state` says whether a batch is open, and
    `progress.unannotated` says how much is left in it. A batch in
    `in_annotation` with unannotated assets is what `next_pending_assets` is for.
    """
    with opened_workspace() as workspace:
        resolved = ProjectService(workspace).resolve(project)
        batches = BatchService(workspace)
        found = batches.list(resolved.id)
        jobs = JobService(workspace)
        counts = [jobs.batch_progress(b.id) for b in found]
        promoted = DatasetService(workspace).promoted_asset_ids(resolved.id)
        # One queue read for the whole listing rather than one per batch.
        pre_label_runs = batches.pre_label_runs()
        modalities = batches.modalities(resolved.id)
    return wire.page(
        [
            mcp_batch(
                wire.batch(
                    b,
                    c,
                    promoted=promoted,
                    pre_labeled=pre_label_runs.get(b.id),
                    modalities=modalities.get(b.id, ()),
                )
            )
            for b, c in zip(found, counts, strict=True)
        ],
    )


def get_batch(batch_id: BatchRef) -> BatchWithJobs:
    """Read one batch: its state, its schema pin, its progress and its jobs.

    `schema_version` is the contract every annotation in this batch is judged
    against, and it is null exactly while the batch is a draft. `jobs` is empty
    until the batch is approved — approval is what creates them.
    """
    with opened_workspace() as workspace:
        return _batch_payload(workspace, identifier(batch_id, what="batch_id"))


def get_batch_profile(
    batch_id: BatchRef,
    max_samples: Annotated[int, Field(description="Most ids any one list shows, 1 to 20.")] = (
        PROFILE_DEFAULT_SAMPLES
    ),
    embedding_model: Annotated[
        AnalyticsEmbeddingModel | None,
        Field(description="Whose stored vectors: `curated`. Omitted, no vector is read."),
    ] = None,
) -> wire_profile.IngestBatchProfile | Refusal:
    """What is known of a batch before it is annotated or promoted. Reads only.

    Contents, arrival, gaps, sources, labels and the evidence already stored; nothing is
    decoded or embedded. Unreviewed assets are not negatives. `diversity` needs
    `embedding_model`.
    """
    batch = identifier(batch_id, what="batch_id")
    with opened_workspace() as workspace, from_arguments():
        model = None if embedding_model is None else workspace_embedder(workspace).model
        found = IngestProfileService(workspace).batch(batch, model=model, max_samples=max_samples)
    return wire_profile.batch_profile(found)


def approve_batch(
    batch_id: BatchRef,
    jobs_of: Annotated[
        int | None,
        Field(
            ge=1,
            description=(
                "Cut the batch into jobs of this many assets. Omit for one job "
                "covering the whole batch."
            ),
        ),
    ] = None,
    start: Annotated[
        StrictBool,
        Field(
            description=(
                "Also open the batch for annotation once it is approved — `start_batch` in "
                "the same call. Omit to leave it `approved` and start it later."
            )
        ),
    ] = False,
) -> BatchApproved:
    """Freeze a batch, pin the project's active schema, and cut it into jobs.

    One-way: there is no route back to `draft`. Approval reads the project's
    *current* active schema version and records it on the batch, and a later
    `create_schema_version` does not move that pin — so approve after the schema
    is the one you want annotations judged against.

    Refuses if the batch has no assets, if it is not a draft, or if the project
    has no schema at all — and a refusal leaves the batch a draft. Pass `start`
    to open it for work in the same call; without it, call `start_batch` next.
    `started` in the answer says whether that happened. Approval is committed
    before the start is attempted, so a refused start leaves an `approved`
    batch that `start_batch` can still open.
    """
    # `ge=1` on the parameter rather than a check in the body: `BySize.size` is
    # `gt=0`, and refusing at argument parsing names the parameter the caller
    # actually sent, which a `BySize` ValidationError in the body would not.
    partition: Partition | None = None if jobs_of is None else BySize(size=jobs_of)
    with opened_workspace() as workspace:
        batches = BatchService(workspace)
        approved = batches.approve(identifier(batch_id, what="batch_id"), partition)
        if start:
            batches.start(approved.id)
        return {**_batch_payload(workspace, approved.id), "started": start}


def start_batch(batch_id: BatchRef) -> BatchWithJobs:
    """Open an approved batch for annotation.

    Nothing may be written into a batch until this has been called: every
    annotation tool and `set_asset_progress` refuse while the batch is not
    `in_annotation`. Refuses if the batch has not been approved.
    """
    with opened_workspace() as workspace:
        started = BatchService(workspace).start(identifier(batch_id, what="batch_id"))
        return _batch_payload(workspace, started.id)


Geometries = Annotated[
    list[GeometryType] | None,
    Field(
        description=(
            "Which of the model's shapes the run writes. Omit for every shape the model "
            "produces (`list_inference_connections`' `produces`), which is what a call "
            "without it has always done. Name some to write only those: a region the model "
            "answers in any other shape is discarded and counted, and a class is asked "
            "about only when it admits one of them. A shape the model does not produce is "
            "refused; the selection is per run, not per class."
        )
    ),
]


TaskChoice = Annotated[
    str | None,
    Field(
        description=(
            "Which of the model's tasks to run (`detect`, `segment`, `classify`, …; "
            "`list_inference_connections` and `list_providers` list them as `offers`). "
            "Omit for the offers a schema-prompted run has always used. A task the "
            "model does not offer is refused with UNSUPPORTED_TASK before any model loads."
        )
    ),
]

PromptChoice = Annotated[
    str | None,
    Field(
        description=(
            "How the model is asked: `text_detect` sends the schema's class names as "
            "words, `class_list` names classes from the model's own closed list, "
            "`unprompted` asks nothing and the model answers about the whole image. "
            "Omit to let the offers decide; `point_suggest` cannot be run over a schema."
        )
    ),
]

MinimumConfidenceChoice = Annotated[
    float | None,
    Field(
        ge=0.0,
        le=1.0,
        description=(
            "The floor a prediction must clear, in [0, 1]. Omit for 0.35, tuned for a "
            "text-prompt model's prompt-affinity score, or 0.001 for a run that only "
            "classifies: whole-image tag scores are raw image-text similarities, not "
            "probabilities. A point-prompt model's mask quality is another scale again."
        ),
    ),
]

ClassMinimumConfidenceChoice = Annotated[
    dict[str, Annotated[StrictFloat, Field(ge=0.0, le=1.0)]] | None,
    Field(
        description=(
            'A floor of its own per class, e.g. {"car": 0.6}, replacing `minimum_confidence` '
            "for that class only; a class not named keeps the run's floor. Each is in "
            "[0, 1] and is a cut on an uncalibrated model score, not a probability: a score "
            "equal to it is kept. Nothing is accepted by it: a pre-label run leaves what "
            "clears it `pre_labeled` for review, a proposal is stored only when accepted, "
            "and each label's `inference.minimum_confidence` records the floor it cleared. "
            "A class the schema lacks or the run does not "
            "write is refused (LABEL_CLASS_NOT_IN_SCHEMA, INVALID_CONFIDENCE_FLOOR) before "
            "any model loads."
        )
    ),
]

LabelPolicyChoice = Annotated[
    LabelPolicy,
    Field(
        description=(
            "How many whole-image tags an image gets: `multi_label` every class at or above "
            "the floor, `single_label` at most the top-scoring one. `single_label` is refused "
            "with UNSUPPORTED_TASK unless the run only classifies."
        )
    ),
]


def get_pre_label_plan(
    batch_id: BatchRef,
    connection: ConnectionRef,
    geometries: Geometries = None,
    task: TaskChoice = None,
    prompt: PromptChoice = None,
) -> shapes.PreLabelPlan:
    """Which classes a pre-labeling run of that connection over this batch would ask about, \
which it would leave out, and what shapes it would write.

    Call this before `pre_label_batch`: that call blocks for minutes, this one is a
    single read that writes nothing and loads no model. `asked_classes` is the prompt;
    `excluded_classes` names every other class of the schema with each reason;
    `produces` is the shapes the run would write; `prompt`, `tasks` and
    `class_geometries` say how each class is asked and in which shapes. Pass the same
    `geometries`, `task` and `prompt` as to the run. A `draft`, `approved` or
    `in_annotation` batch can be planned, so a draft can be checked before
    `approve_batch`; its plan has `schema_pinned` false and uses the project's active
    schema version, so it is provisional. Refused for a `completed` batch, a task or
    prompt the model does not offer, a connection not set up, and a schema with
    nothing askable.

    Details: visionset://pre-labeling
"""
    with opened_workspace() as workspace:
        resolved = InferenceConnectionService(workspace).resolve(connection)
        return wire.pre_label_plan(
            planned(
                workspace,
                batch_id=identifier(batch_id, what="batch_id"),
                connection_id=resolved.id,
                geometries=geometry_selection(geometries),
                task=named_task(task),
                prompt=named_prompt(prompt),
            )
        )


def _pre_label_item(report: PreLabelJobReport) -> JobPreLabelOutcome:
    """One job of a pre-label launch, in the item shape the three pre-label tools share."""
    item: JobPreLabelOutcome = {
        "job_id": str(report.job_id),
        "status": report.status.value,
        "joined": report.joined,
        "run_id": None if report.run_id is None else str(report.run_id),
    }
    if report.error is not None:
        item["error"] = {"code": report.error.code, "message": report.error.message}
    outcome = report.outcome
    if outcome is not None:
        item["assets_considered"] = outcome.assets_considered
        item["assets_labeled"] = outcome.assets_labeled
        item["annotations_written"] = outcome.annotations_written
        item["annotations_replaced"] = outcome.annotations_replaced
        item["assets_protected"] = outcome.assets_protected
        item["model_ref"] = outcome.model_ref
        item["stopped_early"] = outcome.stopped_early
        item["assets_skipped"] = outcome.assets_skipped
        item["regions_discarded"] = outcome.regions_discarded
        item["regions_out_of_bounds"] = outcome.regions_out_of_bounds
        if outcome.statistics is not None:
            item["statistics"] = wire.pre_label_statistics(outcome.statistics)
    if report.plan is not None:
        item["plan"] = wire.pre_label_plan(report.plan)
    return item


def _pre_label_failure(fan_out: PreLabelFanOutReport) -> PreLabelFailure | None:
    failed = fan_out.failure
    if failed is None:
        return None
    error = failed.error
    return {
        "job_id": str(failed.job_id),
        "batch_id": str(failed.batch_id),
        "code": None if error is None else error.code,
        "message": "the pre-label run failed" if error is None else error.message,
    }


def _pre_label_statistics(
    fan_out: PreLabelFanOutReport,
) -> list[shapes.PreLabelProjectStatistics]:
    return [
        {"project_id": str(project_id), **wire.pre_label_statistics(statistics)}
        for project_id, statistics in fan_out.statistics_by_project.items()
    ]


def _pre_label_counts(fan_out: PreLabelFanOutReport) -> dict[str, int]:
    return {status.value: count for status, count in fan_out.counts.items()}


def _pre_label_parameters(
    connection_id: UUID,
    minimum_confidence: float | None,
    replace_model_labels: bool,
    geometries: list[GeometryType] | None,
    task: str | None,
    prompt: str | None,
    label_policy: LabelPolicy,
    class_minimum_confidence: dict[str, float] | None,
) -> PreLabelParameters:
    return PreLabelParameters(
        connection_id=connection_id,
        minimum_confidence=minimum_confidence,
        replace_model_labels=replace_model_labels,
        geometries=geometry_selection(geometries),
        task=named_task(task),
        prompt=named_prompt(prompt),
        label_policy=label_policy,
        class_minimum_confidence=class_minimum_confidence,
    )


def pre_label_batch(
    batch_id: BatchRef,
    connection: ConnectionRef,
    minimum_confidence: MinimumConfidenceChoice = None,
    class_minimum_confidence: ClassMinimumConfidenceChoice = None,
    replace_model_labels: Annotated[
        StrictBool,
        Field(
            description=(
                "Also rewrite the model labels on frames still `pre_labeled` — labels a "
                "model wrote and nobody has edited, confirmed or skipped — superseding them "
                "with this run's answer. Frames anyone touched in this batch, and frames "
                "another batch confirmed or already in the dataset, are never affected "
                "(`assets_protected` counts them). This cannot be undone; read "
                "`get_batch`'s `progress.pre_labeled` first."
            )
        ),
    ] = False,
    geometries: Geometries = None,
    task: TaskChoice = None,
    prompt: PromptChoice = None,
    label_policy: LabelPolicyChoice = LabelPolicy.MULTI_LABEL,
    ctx: Context[Any, Any] | None = None,
) -> BatchPreLabeled:
    """Ask a model to label every untouched asset in a batch, one run per open job.

    Blocks until every job is done (expect minutes; send a `progressToken` for
    progress, or set a request timeout for the whole run). One item per open job in
    `items`; a `completed` job is passed over. `pre_label_job` is the same run for
    one job; `get_pre_label_plan` shows which classes will be asked.

    Always a report: every item has a `status` (`completed`, `joined`, `failed`,
    `cancelled`, `skipped`), `joined` and `run_id`; `counts` tallies them. A failed
    job stops the run, later jobs read `skipped`, earlier ones keep what they wrote,
    and `failed` names the first failure, so check it. `failed`, `skipped` and a
    `cancelled` wait on another call's run carry no outcome fields. A job another call
    runs the same way is waited for (`joined`); one run differently refuses the call
    (`PRE_LABEL_RUN_CONFLICT`), or is a `failed` item if it started after the check.

    Only assets nothing has touched are labeled, at `pre_labeled`. Cancelling the
    request, or `cancel_pre_label`, stops a job between frames (`stopped_early`);
    calling again resumes. `replace_model_labels` also rewrites unjudged model labels
    and cannot be undone. Read an item's `plan` when `assets_labeled` is low.

    Refused before anything runs: a batch not `in_annotation`, a model that answers
    places rather than words, a schema with nothing askable, and a deployment without
    the local runtime.

    Details: visionset://pre-labeling
    """
    with opened_workspace() as workspace, reporting(ctx) as report:
        resolved_connection = InferenceConnectionService(workspace).resolve(connection)
        launch = prepare_batch_launch(
            workspace,
            identifier(batch_id, what="batch_id"),
            _pre_label_parameters(
                resolved_connection.id,
                minimum_confidence,
                replace_model_labels,
                geometries,
                task,
                prompt,
                label_policy,
                class_minimum_confidence,
            ),
        )
        counted = PreLabelProgress(report, len(launch.targets))
        fan_out = run_launch(
            workspace,
            launch,
            on_plan=lambda _batch, _index, plan: counted.planned(plan),
            on_progress=lambda _batch, done, total: counted.asset_done(done, total),
            on_join=lambda _batch, _job, run_id, owner: counted.joined(run_id, owner),
            should_stop=call_cancelled,
            observer=pre_label_observer(Surface.MCP),
        )
        counted.finish()
    return {
        "items": [_pre_label_item(item) for item in fan_out.items],
        "annotations_written": fan_out.annotations_written,
        "counts": _pre_label_counts(fan_out),
        "stopped": fan_out.stopped,
        "failed": _pre_label_failure(fan_out),
        "statistics": _pre_label_statistics(fan_out),
        "statistics_unavailable": fan_out.statistics_unavailable,
    }


def pre_label_project(
    project: ProjectRef,
    connection: ConnectionRef,
    minimum_confidence: MinimumConfidenceChoice = None,
    class_minimum_confidence: ClassMinimumConfidenceChoice = None,
    batch_ids: Annotated[
        list[str] | None,
        Field(
            description="Only these batches, in this order. Omit for every batch open for "
            "annotation."
        ),
    ] = None,
    geometries: Geometries = None,
    task: TaskChoice = None,
    prompt: PromptChoice = None,
    label_policy: LabelPolicyChoice = LabelPolicy.MULTI_LABEL,
    ctx: Context[Any, Any] | None = None,
) -> ProjectPreLabeled:
    """Ask a model to label untouched assets across a project's open batches. Blocks until done.

    The job is still the unit — `pre_label_batch` fanned out over every open
    batch of the project, or exactly `batch_ids`, each in turn: `geometries` is
    the same selection for every one, and `items` holds one outcome per open
    job across the whole selection, each with its `batch_id`, `job_id` and
    `plan`; `annotations_written` is the total.

    The connection is checked first: an unknown connection, one not set up
    yet, a `task` or `prompt` it does not offer, or a `geometries` naming a
    shape it does not produce is refused before the selection is even read.

    Refused whole before anything runs, so a call that started has a selection
    every batch of which can run: a named batch outside the project, a named
    batch that is not open, an empty `batch_ids`, a project with no open
    batch, or any selected batch whose pinned schema has no class a shape the
    model produces can be written as — the message names that batch so it can
    be left out by name.
    Assets in no batch are not reached; cut a batch first (`create_batch`,
    `approve_batch`, `start_batch`).

    Cancelling, progress and the report (`items`, `counts`, `stopped`, `failed`) work
    as for `pre_label_batch`; each item also has its `batch_id` and `batch_name`.

    Details: visionset://pre-labeling
    """
    with opened_workspace() as workspace, reporting(ctx) as report:
        resolved = ProjectService(workspace).resolve(project)
        resolved_connection = InferenceConnectionService(workspace).resolve(connection)
        launch = prepare_project_launch(
            workspace,
            resolved.id,
            _pre_label_parameters(
                resolved_connection.id,
                minimum_confidence,
                False,
                geometries,
                task,
                prompt,
                label_policy,
                class_minimum_confidence,
            ),
            batch_ids=(
                None
                if batch_ids is None
                else [identifier(one, what="batch_id") for one in batch_ids]
            ),
        )
        counted = PreLabelProgress(report, len(launch.targets))
        fan_out = run_launch(
            workspace,
            launch,
            on_plan=lambda _batch, _index, plan: counted.planned(plan),
            on_progress=lambda _batch, done, total: counted.asset_done(done, total),
            on_join=lambda _batch, _job, run_id, owner: counted.joined(run_id, owner),
            should_stop=call_cancelled,
            observer=pre_label_observer(Surface.MCP),
        )
        counted.finish()
    items: list[ProjectBatchPreLabelOutcome] = [
        {
            **_pre_label_item(item),
            "batch_id": str(item.batch_id),
            "batch_name": item.batch.name,
        }
        for item in fan_out.items
    ]
    return {
        "items": items,
        "annotations_written": fan_out.annotations_written,
        "counts": _pre_label_counts(fan_out),
        "stopped": fan_out.stopped,
        "failed": _pre_label_failure(fan_out),
        "statistics": _pre_label_statistics(fan_out),
        "statistics_unavailable": fan_out.statistics_unavailable,
    }


def rename_batch(
    batch_id: BatchRef,
    name: Annotated[str, Field(description="What to call the batch from now on.")],
) -> BatchWithJobs:
    """Give a batch a new name, in any state, `completed` included.

    Only the name changes: the id, state, schema pin, membership, jobs and
    progress stay as they are, and so does every published release. Batch names
    are not unique, so keep using the id. A name that is blank, over 255
    characters or holds a control character is refused.
    """
    with opened_workspace() as workspace:
        renamed = BatchService(workspace).rename(identifier(batch_id, what="batch_id"), name)
        return _batch_payload(workspace, renamed.id)


def repin_batch(
    batch_id: BatchRef,
    allow_destructive: Annotated[
        StrictBool,
        Field(
            description=(
                "Proceed even though the active version narrows what the pinned "
                "one allowed. Only set this after reading the refusal."
            )
        ),
    ] = False,
) -> BatchWithJobs:
    """Move a batch's schema pin onto the project's *current* active version.

    The pin does not follow the schema on its own, so a class you add with
    `create_schema_version` is invisible inside a batch that was approved before
    it — every annotation there is judged against the pinned version. This is how
    you make the new class usable without abandoning the batch, and it is the
    second half of "add a label class while annotating".

    Adding a class is additive and needs no flag. If the new version *narrows*
    what the pin allowed — a class removed, a geometry changed, an attribute made
    required — this refuses and tells you to retry with `allow_destructive`. If
    the batch already holds annotations under a class the change would break, it
    refuses with **no** `retry_with`: nothing overrides that, and the remedy is a
    wider schema version, not a louder yes.

    Legal only while the batch is `approved` or `in_annotation`. Re-pinning onto
    the version already pinned changes nothing. Annotations already written keep
    the version they were stamped with.
    """
    with opened_workspace() as workspace:
        repinned = BatchService(workspace).repin(
            identifier(batch_id, what="batch_id"), allow_destructive=allow_destructive
        )
        return _batch_payload(workspace, repinned.id)


def complete_batch(
    batch_id: BatchRef,
    promote: Annotated[
        StrictBool,
        Field(
            description=(
                "Also move the finished assets into the dataset once the batch is closed — "
                "`promote_batch` in the same call. Omit to promote later."
            )
        ),
    ] = False,
) -> BatchCompleted:
    """Close a batch, once every one of its jobs is complete.

    Derived means recomputed, not automatic: this reads the jobs and refuses
    while any is outstanding, so complete the jobs first. A completed batch is
    what `promote_batch` requires; pass `promote` to make that call here, and
    `promoted` in the answer counts the assets that entered the dataset — zero
    when nothing was asked to move, and zero again when the trunk already held
    them all, since promotion is a union. Completion is committed before the
    promotion is attempted.
    """
    with opened_workspace() as workspace:
        completed = BatchService(workspace).complete(identifier(batch_id, what="batch_id"))
        entered = (
            DatasetService(workspace).promote(completed.id, actor=DatasetActor.MCP)
            if promote
            else []
        )
        return {**_batch_payload(workspace, completed.id), "promoted": len(entered)}


def finish_batch(
    batch_id: BatchRef,
    promote: Annotated[
        StrictBool,
        Field(
            description=(
                "Also move the finished assets into the dataset once the batch is closed — "
                "`promote_batch` in the same call. Omit to promote later."
            )
        ),
    ] = False,
) -> BatchFinished:
    """Finish a batch: complete every one of its jobs and then the batch, in one step.

    Accepted exactly when `get_batch` lists `complete` in `allowed_actions`: the
    batch is in annotation and every asset is settled (annotated, skipped or
    accepted). Pending jobs are started and completed, open ones completed, and
    finished ones left alone. Either everything closes or nothing does — an asset
    reopened while this runs refuses the whole call and leaves every job as it was.

    `jobs_completed` counts the jobs this call closed. Pass `promote` to call
    `promote_batch` here; `promoted` counts the assets that
    entered the dataset, and is zero when nothing was asked to move or the trunk
    already held them all. Finishing is committed before the promotion is attempted.
    """
    with opened_workspace() as workspace:
        finished = BatchService(workspace).finish(identifier(batch_id, what="batch_id"))
        batch = finished.batch
        entered = (
            DatasetService(workspace).promote(batch.id, actor=DatasetActor.MCP) if promote else []
        )
        return {
            **_batch_payload(workspace, batch.id),
            "promoted": len(entered),
            "jobs_completed": finished.jobs_completed,
        }


def create_correction_batch(
    batch_id: BatchRef,
    name: Annotated[str, Field(description="What to call the correction batch.")],
    asset_ids: Annotated[
        list[str] | None,
        Field(
            description=(
                "Which of the parent's assets to correct. Omit for all of them. "
                "Every id must be one the parent batch carried."
            )
        ),
    ] = None,
) -> BatchWithJobs:
    """Start a draft batch that corrects a completed one.

    A completed batch cannot be reopened — there is no transition back — so this
    is how settled work gets changed: a new batch over the same assets, recording
    `parent_batch_id` back to the one it corrects.

    Only from a completed batch. The `allowed_actions` on `get_batch` says
    `create_correction` exactly when this will be accepted.

    The correction is an ordinary draft: fill or trim its membership, then
    `approve_batch` it, which pins the project's **active** schema — not the
    parent's — which is the point of correcting under a contract that has moved
    on.
    """
    with opened_workspace() as workspace:
        created = BatchService(workspace).create_correction(
            identifier(batch_id, what="batch_id"),
            name,
            [identifier(one, what="asset_id") for one in asset_ids or []],
        )
        return _batch_payload(workspace, created.id)


def list_batch_assets(
    batch_id: BatchRef,
    limit: Annotated[
        int | None,
        Field(ge=1, description="How many assets to return. Omit for all of them."),
    ] = None,
    offset: Annotated[int, Field(ge=0, description="How many assets to skip.")] = 0,
    progress: Annotated[
        list[AssetProgress] | None,
        Field(description="Keep only assets in these states. An empty list means no filter."),
    ] = None,
    sort: Annotated[
        AssetSort,
        Field(
            description=(
                "'membership' (stored order) or 'confidence' (lowest model "
                "confidence first, unscored last)."
            )
        ),
    ] = AssetSort.MEMBERSHIP,
    job: Annotated[str | None, Field(description="Keep only the assets this job carries.")] = None,
) -> shapes.Page[shapes.BatchAsset]:
    """List a batch's assets, with the job, progress and label summary each carries.

    The paged view of what is in a batch — a batch of fifty thousand frames is an
    ordinary thing, so page it. `total` is the size of what matched and does not
    change as you page; an offset past the end is an empty page, not an error.
    `annotation_count` is every label on the asset; `min_confidence` is the lowest
    score among the labels a model wrote, on that model's own scale, or null.
    `model_count` counts the labels a model wrote and `unscored_model_count` those with no
    score, which `min_confidence` cannot show; `classes` and `model_classes` list the
    distinct classes on the asset and among the model's labels.

    `job_id` and `progress` on each item are both null exactly while the batch is
    a draft. `job` narrows to that job's assets; a job this batch does not
    have is refused, and over a draft — which has no jobs — it matches nothing,
    same as a `progress` filter. Use `get_asset_image` on any `id` here to see
    the pixels.
    """
    with opened_workspace() as workspace:
        resolved = identifier(batch_id, what="batch_id")
        service = BatchService(workspace)
        batch = service.get(resolved)
        placed, total = service.asset_page(
            resolved,
            job=None if job is None else identifier(job, what="job"),
            progress=frozenset(progress) if progress else None,
            sort=sort,
            limit=limit,
            offset=offset,
        )
        items = [
            wire.batch_asset(
                one.asset,
                job_id=one.job_id,
                job_state=one.job_state,
                progress=one.progress,
                batch_state=batch.state,
                summary=one.summary,
                observed=one.observed,
                bulk_confirmed=one.bulk_confirmed,
            )
            for one in placed
        ]
    return {"items": items, "total": total}


def promote_batch(batch_id: BatchRef) -> shapes.Page[shapes.Asset]:
    """Move a completed batch's finished assets into the project's dataset.

    The dataset is the trunk every release is cut from, so this is the step
    between annotating and publishing. Only `annotated` and `accepted` assets
    travel — a `skipped` one was a decision and it is honoured. Annotations come
    along with their assets.

    A union against what is already there: promoting the same batch twice adds
    nothing the second time and records nothing. Refuses if the batch is not
    complete.
    """
    with opened_workspace() as workspace:
        promoted = DatasetService(workspace).promote(
            identifier(batch_id, what="batch_id"), actor=DatasetActor.MCP
        )
    return wire.page([wire.asset(a) for a in promoted])


def delete_batch(
    batch_id: BatchRef,
    confirm: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to actually delete. False returns a refusal and changes nothing."
            )
        ),
    ] = False,
) -> BatchDeleted:
    """Delete a batch and the assets nothing else uses. Destructive; requires `confirm=true`.

    **The assets go with the batch, permanently, and their annotations with them.**
    An asset is kept, with its annotations, when another batch holds it in any
    state, the dataset holds it, or a published release names it. The batch's jobs
    and the per-asset progress on them always go. Stored image content is not touched.

    A `completed` batch cannot be deleted at all, and `confirm=true` does not
    change that. It is the record of what was labeled, against which pinned
    schema version, and what was deliberately skipped, which is what promotion
    and any later correction are read against. To revisit finished work, create a
    correction batch instead.

    Called without `confirm=true` it changes nothing, and the refusal says how many
    assets and annotations would be deleted and how many assets kept. Show a person
    those numbers before calling again. The answer is the batch as it was, with what
    was actually deleted and kept.
    """
    # The receipt is read **before** the delete, and it is the ordinary batch
    # payload rather than a fourth hand-written spelling of one: the jobs it
    # names are exactly what went. Read after, there would be nothing to read;
    # invented, it would be a shape nothing else in this surface produces. It
    # describes the batch as it was at the moment it was destroyed, including
    # `allowed_actions`, which is what a record of a past state is.
    with opened_workspace() as workspace:
        resolved = identifier(batch_id, what="batch_id")
        doomed = _batch_payload(workspace, resolved)
        deletion = BatchService(workspace).delete(resolved, confirm=confirm)
    return {
        "deleted": doomed,
        "assets_deleted": deletion.assets_deleted,
        "assets_kept": deletion.assets_kept,
        "annotations_deleted": deletion.annotations_deleted,
    }
