# usage: from visionset.mcp import jobs
"""Job tools: the annotation loop an agent actually drives.

A job is one segment of an approved batch. ``next_pending_assets`` → look at the
pixels → ``add_annotations`` → ``set_asset_progress`` where nothing is there to
label → ``complete_job``.

**There is no ``start_job``.** A job is taken to ``in_progress`` by the first
write that touches it, and the result says so; see ``_autostart``. The lifecycle
verb was retired rather than folded, because the only thing an agent could do
with it was remember to call it, and measured runs did not.

``get_job_progress`` folds into ``get_job``: the counts *are* what a caller wants
a job for, and a second tool to fetch them is a round trip for a field.

``next_pending_assets`` is the iteration primitive and the reason this loop
terminates. It returns only ``unannotated`` assets in stored order, so calling it
after each write walks the job exactly once with no bookkeeping on the agent's
side.

``pre_label_job`` asks a model to do the first pass instead: ``pre_label_batch``
narrowed to one job, for the caller that already holds a job id rather than a
batch's whole list of them.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from mcp.server.mcpserver import Context
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, with_config

from visionset import wire
from visionset.inference import (
    PreLabelParameters,
    geometry_selection,
    named_prompt,
    named_task,
    prepare_job_launch,
    propose,
    propose_pipeline,
    propose_pose_pipeline,
    propose_with_pipeline,
    require_one_composition,
    require_one_second_stage,
    require_phrases_alone,
    run_launch,
)
from visionset.inference import validate_pipeline as checked_pipeline
from visionset.jobs.inline import Surface, pre_label_observer
from visionset.kernel.domain import (
    MAX_PRE_LABEL_RANGE,
    AcceptIntent,
    AssetProgress,
    Geometry,
    GeometryType,
    LabelPolicy,
    PipelineSpec,
    PreLabelRange,
    Proposal,
    ProposalOrigin,
)
from visionset.kernel.services import (
    InferenceConnectionService,
    JobService,
    ProposalService,
)
from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT
from visionset.mcp._autostart import autostarting
from visionset.mcp._errors import from_arguments
from visionset.mcp._progress import PreLabelProgress, call_cancelled, reporting
from visionset.mcp._resolve import ConnectionRef, identifier
from visionset.mcp._surface import mcp_job
from visionset.mcp._workspace import opened_workspace
from visionset.mcp.batches import (
    ClassMinimumConfidenceChoice,
    Geometries,
    JobPreLabelOutcome,
    LabelPolicyChoice,
    MinimumConfidenceChoice,
    PromptChoice,
    TaskChoice,
    _pre_label_item,
)
from visionset.wire import shapes
from visionset.wire.inputs import OriginComponentInput

JobRef = Annotated[str, Field(description="The annotation job, by id.")]
"""The job a tool acts on. Module-level for the ``inspect.signature`` reason."""


closed = with_config(ConfigDict(extra="forbid"))


class AssetRangeInput(BaseModel):
    """A window over one job's assets, in the job's stored membership order."""

    model_config = ConfigDict(extra="forbid")

    start: StrictInt = Field(description="The first position it covers, from 0.")
    count: StrictInt = Field(
        description=f"How many positions it covers, 1 to {MAX_PRE_LABEL_RANGE}."
    )


AssetRangeChoice = Annotated[
    AssetRangeInput | None,
    Field(
        description=(
            "Only the job's assets at these positions are candidates, counted in the job's "
            "stored membership order (not `list_batch_assets` order); the untouched ones "
            "among them are labeled. "
            "Absent: the whole job. A window starting past the job's last asset, or wider "
            f"than {MAX_PRE_LABEL_RANGE}, is refused (INVALID_PRE_LABEL_RANGE)."
        )
    ),
]


@closed
class JobDetail(shapes.Job):
    batch_state: str
    schema_version: int | None
    progress: shapes.ProgressCounts


@closed
class JobDetailStarted(JobDetail):
    job_started: bool


@closed
class AssetProgressSet(shapes.AssetProgress):
    job_started: bool


@closed
class PreLabelConfirmed(shapes.PreLabelConfirmation):
    job_started: bool


@closed
class ProposalsAccepted(shapes.ProposalAcceptance):
    job_started: bool


def _job_payload(service: JobService, job_id: Any) -> JobDetail:
    """The job, the batch it belongs to, and its counts — the shape two tools return."""
    job = service.get(job_id)
    batch = service.batch(job.id)
    return {
        **mcp_job(
            wire.job(
                job,
                batch_id=batch.id,
                batch_state=batch.state,
                pre_labeled=service.latest_pre_label_run(job.id),
            )
        ),
        "batch_state": batch.state.value,
        "schema_version": batch.schema_version,
        "progress": wire.progress_counts(service.job_progress(job.id)),
    }


def get_job(job_id: JobRef) -> JobDetail:
    """Read a job: its state, its counts, and the batch and schema it answers to.

    `schema_version` is the contract annotations written here are judged against;
    it comes from the batch's pin, not from the project's current schema.
    `batch_state` matters because nothing may be written unless it is
    `in_annotation` — if it is `approved`, call `start_batch` first.

    `progress.unannotated` is how much is left; the job can be completed once
    it, `progress.pre_labeled` and `progress.review_pending` are all zero.
    `pre_label_run` is this job's own most recent `pre_label_job` run, or null
    if nothing has pre-labeled it yet. A run that succeeded with nothing to do is
    passed over for the newest one that processed a frame, if there is one.

    `job_id` comes from `approve_batch`, `get_batch` or `list_batch_assets`. It
    is not the `ingest_job_id` an `ingest` run returns — that names the run that
    read the files in, and nothing here reads it.
    """
    with opened_workspace() as workspace:
        return _job_payload(JobService(workspace), identifier(job_id, what="job_id"))


def pre_label_job(
    job_id: JobRef,
    connection: ConnectionRef,
    minimum_confidence: MinimumConfidenceChoice = None,
    class_minimum_confidence: ClassMinimumConfidenceChoice = None,
    replace_model_labels: Annotated[
        StrictBool,
        Field(
            description=(
                "Also rewrite the model labels on frames still `pre_labeled` — labels a "
                "model wrote and nobody has edited, confirmed or skipped — superseding them "
                "with this run's answer. Frames anyone touched in this job, and frames "
                "another batch confirmed or already in the dataset, are never affected "
                "(`assets_protected` counts them). This cannot be undone; read "
                "`get_job`'s `progress.pre_labeled` first."
            )
        ),
    ] = False,
    geometries: Geometries = None,
    task: TaskChoice = None,
    prompt: PromptChoice = None,
    label_policy: LabelPolicyChoice = LabelPolicy.MULTI_LABEL,
    asset_range: AssetRangeChoice = None,
    ctx: Context[Any, Any] | None = None,
) -> JobPreLabelOutcome:
    """Ask a model to label every untouched asset in one job. This blocks until it is done.

    `pre_label_batch`'s run narrowed to one job you already hold; the batch's pinned
    schema is still the prompt. Unlike `pre_label_batch`, a job already `completed` is
    refused rather than passed over.

    One forward pass per untouched asset, so expect minutes (send a `progressToken`
    to receive progress, or set a request timeout for the whole run). Only assets
    nothing has touched are labeled, at `pre_labeled`. Cancelling the request, or
    `cancel_pre_label`, stops it between frames: `cancelled` with `stopped_early`
    true, or with no outcome fields if it was waiting on another call's run, which
    goes on. Calling again resumes; a call asked differently from a run that stopped
    part-way (another floor, range, model revision, schema or selection) is refused
    (`PRE_LABEL_INPUTS_STALE`) unless it sets `replace_model_labels`. `asset_range`
    bounds the run to a window. Read `plan` when `assets_labeled` is low.

    Another call running this job the same way is waited for: `joined` true with its
    `run_id`, and a progress message names who holds it (a server's run is waited on
    until that server finishes it or restarts). One running it differently is
    refused (`PRE_LABEL_RUN_CONFLICT`). A run that fails is an error, not a result.

    Also refused: a batch that is not `in_annotation`, a `task` or `prompt` the
    model does not offer, and a deployment without the local runtime.

    Details: visionset://pre-labeling
    """
    with opened_workspace() as workspace, reporting(ctx) as report:
        resolved_connection = InferenceConnectionService(workspace).resolve(connection)
        launch = prepare_job_launch(
            workspace,
            identifier(job_id, what="job_id"),
            PreLabelParameters(
                connection_id=resolved_connection.id,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_minimum_confidence,
                replace_model_labels=replace_model_labels,
                geometries=geometry_selection(geometries),
                task=named_task(task),
                prompt=named_prompt(prompt),
                label_policy=label_policy,
                asset_range=(
                    None
                    if asset_range is None
                    else PreLabelRange(start=asset_range.start, count=asset_range.count)
                ),
            ),
        )
        counted = PreLabelProgress(report, 1)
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
    fan_out.raise_for_failure()
    return _pre_label_item(fan_out.items[0])


def cancel_pre_label(job_id: JobRef) -> JobDetail:
    """Stop the pre-labeling run under way on a job, wherever it was started.

    Reaches a run `pre_label_job`, `pre_label_batch` or `pre_label_project` started in
    another call, and one the browser, the REST API or a terminal started. A queued run
    is cancelled outright; a running one stops at an asset boundary within about half a
    second, so the frame in flight commits or rolls back whole and every earlier frame
    keeps its `pre_labeled` labels. Nothing is undone: remove or correct those labels as usual.

    Answers `get_job`'s shape. `pre_label_run.state` reads `cancelled` once the run has
    stopped (a running one may still read `running` for a moment). A run whose process
    is gone is only asked, and stays `running` until it is recovered: one provably gone
    on this machine, by the next launch or server start; one whose owner cannot be shown
    alive (`pre_label_run.owner_liveness` reads `unknown`), only when the operator abandons
    it, which this server does not offer - ask them. A job with no live run is answered
    unchanged, so cancelling twice is not an error.

    Proposals are not runs: `propose_annotations` writes nothing and
    `accept_proposals` lands whole or not at all, so neither is cancelled here.
    """
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        service = JobService(workspace)
        service.cancel_pre_label(resolved)
        return _job_payload(service, resolved)


def complete_job(job_id: JobRef) -> JobDetailStarted:
    """Close a job, once every one of its assets has been settled.

    Settled means `annotated`, `skipped` or `accepted`. An asset still
    `unannotated`, `pre_labeled` or `review_pending` blocks this, and the
    remedy is either to annotate it — which also takes over a `pre_labeled`
    frame — or to `set_asset_progress` it to `skipped`.

    You do not have to start the job first. A job nobody has written to yet is
    started and closed here in one step, and `job_started` in the answer says
    whether that happened — which is the ordinary case for a correction batch
    whose assets all arrived already labeled and needed no edits. A refusal
    leaves the job `pending`.

    Completing a job does not complete its batch: `complete_batch` derives that
    from all the jobs, and is a separate call.
    """
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        service = JobService(workspace)
        with autostarting(workspace, resolved) as start:
            completed = service.complete(resolved)
        return {**_job_payload(service, completed.id), "job_started": start.started}


def next_pending_assets(
    job_id: JobRef,
    count: Annotated[
        int, Field(ge=1, description="How many assets to return. Must be at least 1.")
    ] = NEXT_PENDING_DEFAULT,
) -> shapes.Page[shapes.Asset]:
    """Get the next assets in a job that nobody has annotated yet.

    The loop primitive: call it, annotate what comes back, call it again. It
    returns only `unannotated` assets, in the job's own stored order, so an asset
    stops appearing once it has been annotated or skipped and the walk terminates
    without you tracking position.

    An empty `items` means nothing is bare-unlabeled — not that the job can be
    completed: a `pre_labeled` asset carries a model's guess rather than
    nothing, so it never appears here, but it still blocks `complete_job` until
    somebody edits or skips it. `list_batch_assets` is how to find those; `id`
    from either is what `get_asset_image` and `add_annotations` take.
    """
    with opened_workspace() as workspace:
        assets = JobService(workspace).next_pending(identifier(job_id, what="job_id"), count)
    return wire.page([wire.asset(a) for a in assets])


def set_asset_progress(
    job_id: JobRef,
    asset_id: Annotated[str, Field(description="The asset within that job, by id.")],
    progress: Annotated[
        AssetProgress,
        Field(
            description=(
                "The state to move the asset to. Use 'skipped' for an asset with nothing to label."
            )
        ),
    ],
) -> AssetProgressSet:
    """Record where one asset of a job has got to, without writing annotations.

    Chiefly how you say "there is nothing in this image to label": mark it
    `skipped` and it stops blocking `complete_job` and never enters the dataset.
    Writing annotations moves an asset to `annotated` on its own, so you do not
    need this for the ordinary case.

    Not every move is legal — `accepted` is terminal, and `review_pending` can
    only be reached from `annotated`, and `pre_labeled` is never reachable here:
    only an unjudged write (a pre-label run) or a batch cut over
    all-model-labeled assets lands an asset there. Marking an asset with the state it already
    holds does nothing and is not an error. Refuses if the job's batch is not
    `in_annotation`.

    Marking an asset starts the job if nobody had, and `job_started` says whether
    that happened. A refused mark, or one that changes nothing, starts nothing.
    """
    with opened_workspace() as workspace:
        resolved_job = identifier(job_id, what="job_id")
        resolved_asset = identifier(asset_id, what="asset_id")
        with autostarting(workspace, resolved_job) as start:
            JobService(workspace).mark(resolved_job, resolved_asset, progress)
    return {**wire.asset_progress(resolved_asset, progress), "job_started": start.started}


def confirm_pre_labeled(
    job_id: JobRef,
    min_confidence: Annotated[
        float | None,
        Field(
            ge=0.0,
            le=1.0,
            description=(
                "Confirm only frames whose every model label scores at least this, in [0, 1]. "
                "Omit to confirm every pre-labeled frame."
            ),
        ),
    ] = None,
) -> PreLabelConfirmed:
    """Keep a model's labels on every pre-labeled frame of a job, in one call, unseen.

    Each `pre_labeled` frame moves to `annotated` by the `confirm` edge, so it
    stops blocking `complete_job` and `finish_batch` and can enter the dataset
    when the batch completes. This skips human review: nobody looks at the
    frames. The labels keep `provenance: "model"`, nothing lands `accepted`,
    and each moved frame reads `bulk_confirmed: true` in `list_batch_assets`
    until its next move. Only do this when the user has asked to accept the
    model's labels without reviewing them.

    `min_confidence` passes over frames with a model score below it or with an
    unscored model label; `below_threshold` and `unscored` count them, and they
    stay `pre_labeled`, as do frames with no label or a non-model one
    (`not_model_labeled`). Refuses if the job is completed or its batch is not
    `in_annotation`. Starts the job if nobody had, and `job_started` says so.
    """
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            found = JobService(workspace).confirm_pre_labeled(
                resolved, min_confidence=min_confidence
            )
    return {**wire.pre_label_confirmation(found), "job_started": start.started}


class ProposalOriginInput(BaseModel):
    """`propose_annotations`' `origin`, sent back exactly as it came."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    asset_id: UUID
    content_hash: str
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    prompt: str
    task: str | None = None
    runtime: str | None = None
    components: list[OriginComponentInput] = Field(default_factory=list)
    minimum_confidence: float | None = None
    class_minimum_confidence: dict[str, float] | None = None
    phrases: dict[str, str] | None = None

    def to_domain(self) -> ProposalOrigin:
        return ProposalOrigin.read(self.model_dump())


class ProposalInput(BaseModel):
    """One proposal to store, exactly as `propose_annotations` returned it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    label_class: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry
    task: str | None = Field(default=None, description="Echoed back as proposed; checked.")
    label: str | None = Field(
        default=None, description="Echoed back as proposed; not part of what is checked."
    )
    mask_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Echoed back as proposed; not part of what is checked.",
    )

    def to_domain(self) -> Proposal:
        return Proposal.model_validate(
            {
                "id": self.id,
                "label_class": self.label_class,
                "confidence": self.confidence,
                "geometry": self.geometry,
                "task": self.task,
            }
        )


def propose_annotations(
    job_id: JobRef,
    asset_id: Annotated[str, Field(description="The asset to ask about. Must be in the job.")],
    connection: ConnectionRef,
    task: TaskChoice = None,
    prompt: PromptChoice = None,
    geometries: Geometries = None,
    classes: Annotated[
        list[str] | None,
        Field(
            min_length=1,
            description=(
                "Ask only for these schema classes. Omit to ask every class the run can write."
            ),
        ),
    ] = None,
    class_geometries: Annotated[
        dict[str, list[GeometryType]] | None,
        Field(
            description=(
                'Narrow named classes to some of their shapes, e.g. {"car": ["bbox"]}. '
                "Classes not named keep every shape the run would write."
            )
        ),
    ] = None,
    minimum_confidence: MinimumConfidenceChoice = None,
    class_minimum_confidence: ClassMinimumConfidenceChoice = None,
    label_policy: LabelPolicyChoice = LabelPolicy.MULTI_LABEL,
    phrases: Annotated[
        dict[str, str] | None,
        Field(
            description=(
                'Open-vocabulary phrase to the schema class it asks for, e.g. {"automobile": '
                '"car"}; classes with no phrase are asked under their own name. Only for one '
                "text_detect model, not with `segmenter`, `pose` or `pipeline`."
            )
        ),
    ] = None,
    segmenter: Annotated[
        str | None,
        Field(
            description=(
                "A second connection, by name or id, that outlines each box `connection` "
                "finds: `connection` is then a text-prompted detector and this a segmenter "
                "taking box prompts. Omit to ask `connection` alone."
            )
        ),
    ] = None,
    pose: Annotated[
        str | None,
        Field(
            description=(
                "A second connection, by name or id, that estimates the joints of each person "
                "`connection` finds: `connection` is then a detector asked for the schema's "
                "keypoints classes and this a pose model taking box prompts. Not with "
                "`segmenter`."
            )
        ),
    ] = None,
    pipeline: Annotated[
        Any,
        Field(
            description=(
                'A pipeline specification, {"stages": [...]}, whose stages say what runs; '
                "`connection` must be its first stage's. Not with `segmenter` or `pose`. "
                "Check one first with `validate_pipeline`."
            )
        ),
    ] = None,
) -> shapes.ProposalSet:
    """Ask a model what it would label on one asset of a job. Writes nothing.

    Proposals are ephemeral and move no progress. Each carries its class, the model's
    own `label`, a `confidence` and a geometry in the asset's native pixels. `plan` is
    what `pre_label_job` with the same `task`, `prompt` and `geometries` would run
    under, for `classes`; `regions_discarded` counts answers of no asked class or shape;
    `regions_already_tagged` whole-image tags the asset already carries (under
    `single_label`, every tag on an asset that carries any).

    The batch's pinned schema is the prompt: `text_detect` sends class names as
    words, `class_list` picks from the model's closed list, `unprompted` asks
    nothing. A task or prompt the model does not offer is refused before any model
    loads.

    With `segmenter`, each detection becomes one outline: `confidence` is the
    detector's, `mask_confidence` the segmenter's, `origin.components` names both
    stages, and `instances_unsegmented` counts detections left without an outline.

    With `pose`, each detection becomes one `keypoints` proposal in the class's joint
    order, which must match the pose model's (else KEYPOINT_SKELETON_MISMATCH):
    `confidence` is the detector's, off-frame joints get visibility 0,
    `instances_unsegmented` counts people given no pose.

    To store some, pass `origin` and the chosen proposals unchanged to
    `accept_proposals`. Leave out ids in `already_labeled`, which restate a stored
    label, unless the person wants them.

    Details: visionset://pre-labeling
    """
    narrowed = (
        None
        if class_geometries is None
        else {name: frozenset(shapes) for name, shapes in class_geometries.items()}
    )
    with opened_workspace() as workspace:
        connections = InferenceConnectionService(workspace)
        resolved = connections.resolve(connection)
        require_one_composition(pipeline, segmenter, pose)
        require_one_second_stage(segmenter, pose)
        require_phrases_alone(
            phrases, composed=pipeline is not None or segmenter is not None or pose is not None
        )
        if pipeline is not None:
            proposed = propose_with_pipeline(
                workspace,
                job_id=identifier(job_id, what="job_id"),
                asset_id=identifier(asset_id, what="asset_id"),
                pipeline=PipelineSpec.read(pipeline),
                connection_id=resolved.id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometries),
                classes=classes,
                class_geometries=narrowed,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_minimum_confidence,
                label_policy=label_policy,
            )
        elif pose is not None:
            proposed = propose_pose_pipeline(
                workspace,
                job_id=identifier(job_id, what="job_id"),
                asset_id=identifier(asset_id, what="asset_id"),
                detector_connection_id=resolved.id,
                pose_connection_id=connections.resolve(pose).id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometries),
                classes=classes,
                class_geometries=narrowed,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_minimum_confidence,
                label_policy=label_policy,
            )
        elif segmenter is not None:
            proposed = propose_pipeline(
                workspace,
                job_id=identifier(job_id, what="job_id"),
                asset_id=identifier(asset_id, what="asset_id"),
                detector_connection_id=resolved.id,
                segmenter_connection_id=connections.resolve(segmenter).id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometries),
                classes=classes,
                class_geometries=narrowed,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_minimum_confidence,
                label_policy=label_policy,
            )
        else:
            proposed = propose(
                workspace,
                job_id=identifier(job_id, what="job_id"),
                asset_id=identifier(asset_id, what="asset_id"),
                connection_id=resolved.id,
                task=named_task(task),
                prompt=named_prompt(prompt),
                geometries=geometry_selection(geometries),
                classes=classes,
                class_geometries=narrowed,
                minimum_confidence=minimum_confidence,
                class_minimum_confidence=class_minimum_confidence,
                label_policy=label_policy,
                phrases=phrases,
            )
    return wire.proposal_set(proposed)


def validate_pipeline(
    pipeline: Annotated[
        Any,
        Field(
            description=(
                'The specification: {"stages": [{"id", "role", "connection_id", "input", '
                '"model_revision", "parameters"}, ...]}, in run order.'
            )
        ),
    ],
    prompt: PromptChoice = None,
) -> shapes.PipelineValidation:
    """Check a pipeline specification against this workspace's connections. Runs no model.

    A pipeline is a detector (`input` `image`, writing boxes) followed by one
    segmenter or one pose estimator (`input` the detector's `id`). The graph is
    checked first (INVALID_PIPELINE, PIPELINE_STAGE_UNSUPPORTED,
    PIPELINE_CONNECTION_REUSED), then each stage's connection, its pinned
    `model_revision` (PIPELINE_REVISION_MISMATCH) and its model's offers.
    `pipeline_id` is derived from the specification's content: the same stages
    give the same id. Pass the same object to `propose_annotations` as `pipeline`.

    Details: visionset://pre-labeling
    """
    with opened_workspace() as workspace:
        validated = checked_pipeline(
            workspace, PipelineSpec.read(pipeline), prompt=named_prompt(prompt)
        )
    return wire.pipeline_validation(validated)


def accept_proposals(
    job_id: JobRef,
    origin: Annotated[
        ProposalOriginInput,
        Field(description="`propose_annotations`' `origin`, unchanged."),
    ],
    proposals: Annotated[
        list[ProposalInput],
        Field(
            description="The proposals to store, each exactly as proposed. All or none.",
            min_length=1,
        ),
    ],
    intent: Annotated[
        AcceptIntent,
        Field(
            description=(
                "`unreviewed` (default): nobody judged them; they land on an untouched "
                "asset at `pre_labeled`, as a pre-label run would write them. `reviewed`: "
                "the asset lands `annotated`. Only a person may authorize `reviewed` - set "
                "it only when the person explicitly accepted these proposals, never on your "
                "own judgment. It writes nothing `add_annotations` could not."
            )
        ),
    ] = AcceptIntent.UNREVIEWED,
) -> ProposalsAccepted:
    """Store proposals `propose_annotations` returned. All are stored, or none are.

    Each is checked against its origin: an edited proposal is refused with
    PROPOSAL_MISMATCH, and one made against pixels, a schema pin or a model
    revision that has since changed with PROPOSAL_STALE - propose again. A stored
    label is never replaced, and a proposal `already_labeled` names is stored beside the
    label it restates. Stored with model provenance, `model_ref` and
    `confidence`. Starts a pending job, and `job_started` says so.

    A proposal still stored is not written again (`already_accepted`); one a person
    deleted is written again. `unreviewed` needs an untouched asset, so a second
    unreviewed acceptance adding new proposals to an asset is ASSET_NOT_WRITABLE. An
    already-stored proposal accepted again as `reviewed` stays `pre_labeled`; once
    a person has judged it, confirm it with `set_asset_progress` (`annotated`).

    To change a proposal before keeping it, write it with `add_annotations`.

    Details: visionset://pre-labeling
    """
    domain_origin = origin.to_domain()
    with from_arguments():
        selected = [one.to_domain() for one in proposals]
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            accepted = ProposalService(workspace).accept(
                resolved, domain_origin, selected, intent=intent
            )
    return {**wire.proposal_acceptance(accepted), "job_started": start.started}
