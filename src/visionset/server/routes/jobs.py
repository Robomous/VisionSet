# usage: from visionset.server.routes import jobs
"""Jobs: what an annotator is handed, and how far they have got.

A job is addressed on its own — the batch listing gave a client the id, and
nothing else about the segment is needed to work it. Listing a batch's jobs stays
with the batch, in ``routes/batches.py``.

This is the half of the annotator contract that tracks *whether* an asset was
dealt with; ``routes/annotations.py`` is the half that stores *what was drawn*.
They are separate on purpose, and the kernel keeps them apart for the same
reason: an asset can be skipped with no labels, or labeled and sent back for
rework, and neither of those is expressible in a pile of annotations.

Handlers are ``def``, not ``async def``, for the reason ``projects.py`` gives.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Query, Response, status

from visionset.inference import (
    SequenceLabeling,
    enqueue_or_join,
    keyframe_refresh_request,
    named_prompt,
    named_task,
    plan_tracks,
    prepare_job_launch,
    propose,
    propose_pipeline,
    propose_pose_pipeline,
    propose_with_pipeline,
    ready_connection,
    require_one_composition,
    require_one_second_stage,
    require_phrases_alone,
)
from visionset.jobs.track_proposal import JOB_TYPE as track_proposal_job_type
from visionset.jobs.track_proposal import payload_for as track_proposal_payload_for
from visionset.kernel.domain import (
    SEQUENCE_PROPOSAL_JOB_TYPE,
    SEQUENCE_REFRESH_JOB_TYPE,
    AssociationParameters,
    BackgroundJobSpec,
    LabelPolicy,
    PipelineSpec,
    PreLabelRange,
)
from visionset.kernel.errors import (
    InvalidSequenceRange,
    ProposalMismatch,
)
from visionset.kernel.services import (
    InferenceConnectionService,
    JobService,
    ProposalService,
    TrackService,
)
from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT
from visionset.kernel.services.keyframe_service import KeyframeService
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.models import (
    AssetOut,
    AssetPage,
    AssetProgressOut,
    AssetProgressSet,
    BackgroundJobOut,
    ConfirmQuery,
    JobAssign,
    JobOut,
    PreLabelAbandonRequest,
    PreLabelConfirmationOut,
    PreLabelConfirmationSet,
    ProgressCounts,
    ProposalAcceptanceOut,
    TrackProposalAcceptanceOut,
    TrackProposalAcceptRequest,
    TrackProposalRequest,
    TrackProposalSetOut,
)
from visionset.server.prelabel_models import JobPreLabelRequest
from visionset.server.proposal_models import ProposalAcceptRequest, ProposalRequest, ProposalSetOut
from visionset.server.routes._prelabel import pre_label_parameters
from visionset.server.sequence_models import (
    SequenceAcceptRequest,
    SequenceProposalRequest,
    SequenceRefreshRequest,
    SequenceReviewOut,
    SequenceReviewRequest,
    SequenceRunOut,
    acceptance_of,
    selection,
)

router = protected_router(prefix="/jobs", tags=["jobs"])

#: How many waiting assets to hand out at once. ``ge=1`` is load-bearing rather
#: than tidy: ``JobService.next_pending`` refuses a non-positive count with a
#: bare ``ValueError``, which is outside the ``VisionSetError`` tree and would
#: reach the catch-all handler as a 500. The bound is what makes that
#: unreachable — the same job ``gt=0`` does for ``extraction_fps`` on a source.
PendingCountQuery = Annotated[
    int,
    Query(ge=1, description="How many waiting assets to hand out. Fewer if fewer remain."),
]


@router.get("/{job_id}", responses=documented(404))
def get_job(workspace: WorkspaceDep, job_id: UUID) -> JobOut:
    """The job, and the batch it is a segment of.

    `batch_id` is the handle worth having: it leads to the schema version this
    job's work is judged against, which a job id alone does not.
    """
    jobs = JobService(workspace)
    return JobOut.of(
        jobs.get(job_id),
        batch=jobs.batch(job_id),
        pre_label_run=jobs.latest_pre_label_run(job_id),
    )


@router.get("/{job_id}/progress", responses=documented(404))
def get_job_progress(workspace: WorkspaceDep, job_id: UUID) -> ProgressCounts:
    """How many of this job's assets sit in each state.

    Every state is a field, including the ones nobody is in, so a client charting
    progress never has to guard a lookup.
    """
    return ProgressCounts.of(JobService(workspace).job_progress(job_id))


@router.post("/{job_id}/start", responses=documented(404, 409))
def start_job(workspace: WorkspaceDep, job_id: UUID) -> JobOut:
    """Take the job from `pending` to `in_progress`.

    The batch has to be open first: a job in a batch nobody started is 409
    `BATCH_NOT_IN_ANNOTATION`. A job that is not `pending` has no such move to
    make and is 409 `INVALID_TRANSITION` — the table runs one way, so a job that
    is already in progress or finished never starts again.
    """
    jobs = JobService(workspace)
    return JobOut.of(
        jobs.start(job_id),
        batch=jobs.batch(job_id),
        pre_label_run=jobs.latest_pre_label_run(job_id),
    )


@router.post(
    "/{job_id}/pre-label",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def pre_label_job(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    job_id: UUID,
    body: JobPreLabelRequest,
) -> BackgroundJobOut:
    """Ask a model to label every untouched asset in this job, and answer at once.

    The `pre_label` action. Labels land at `pre_labeled`, never at `annotated`:
    nobody judged them, so they arrive editable and correctable rather than
    claiming to be somebody's work — and, being unjudged, they never reach the
    Dataset until a person has taken them over.

    **Only assets nothing has touched — which is stronger than reading
    `unannotated`.** An asset already `pre_labeled`, annotated, skipped,
    awaiting review or accepted is passed over, and so is an `unannotated` one
    that still carries annotations from an earlier round that was skipped and
    then restored: that sequence deletes no labels, so progress alone does not
    prove an asset untouched. A run never writes over what a person did in this
    job, and never writes twice over what a model did — a plain second run
    extends an earlier one onto whatever is still untouched.
    `replace_model_labels` widens it to every frame still `pre_labeled` and
    supersedes those labels with this run's answer, one frame per transaction;
    a frame anyone edited, confirmed or skipped in this job is never touched,
    nor is one in the dataset or confirmed in another batch, open or completed
    (`assets_protected` counts them), and a frame the model now finds nothing on
    returns to `unannotated`. On any run, `assets_protected` also counts the
    frames with no labels that were left alone because another batch confirmed
    them and is still open, or is completed with the frame not yet in the
    dataset. An equivalent request arriving while a run is in flight joins that run; one
    asked differently is 409 `PRE_LABEL_RUN_CONFLICT`.

    **The batch's pinned schema is the prompt, narrowed to what this run
    writes.** The model is asked for each class the schema declares that admits
    one of the shapes the run writes and demands no attribute a prediction
    cannot supply; an answer naming one of those classes, matched
    case-insensitively, is written under the schema's own spelling, and an
    answer naming none of them is discarded. A schema with no such class has
    nowhere for a prediction to land and is refused — so the same schema is
    askable of a model that answers polygons and refused for one that answers
    boxes. `GET /batches/{batch_id}/pre-label` with the same `connection_id`
    (and the same `geometries`) reads the narrowing before launching.

    **What the run writes is every shape the model produces, unless
    `geometries` says which.** A model declaring both a box and a polygon
    writes both for every region it answers with — the kernel writes one
    annotation per emitted region and pairs nothing — and `geometries` filters
    that to the shapes named: a region in any other shape is discarded and
    counted in `regions_discarded`. The selection is per run, not per class,
    and it is kept on the queued row, so a run claimed later executes what was
    asked.

    **202, not 200.** A job is hundreds of forward passes, so this follows the
    launch-and-poll contract the export and weight-download routes use: poll `GET
    /background-jobs/{id}` — the `Location` header names it — until `state` is
    `succeeded`, then re-read the job's assets. Progress on the row is counted
    in assets, and `JobOut.pre_label_run` remembers the same row afterwards.

    **Everything a caller can be told now is told now**, and no refusal creates a
    job — so a caller holding a job id holds one that will run. These refusals
    are about the request, and the caller can act on each. They are checked in
    this order, and it is the order `pre_label` itself checks in, so a request
    wrong about the connection and the job both always names the connection:
    an unknown connection is 404 `INFERENCE_CONNECTION_NOT_FOUND`; a
    connection not set up yet is 409 `INFERENCE_CONNECTION_NOT_SET_UP` — its
    weights not here, or its endpoint not yet asked what it answers; a
    connection whose model answers places rather than words is 422
    `UNSUPPORTED_PROMPT`; a `task` it has no offer for is 422 `UNSUPPORTED_TASK`,
    as is a `label_policy` of `single_label` for a run that does not only classify;
    a `geometries` naming a shape the model does not
    produce is 422 `GEOMETRY_NOT_PRODUCED`. A `class_minimum_confidence` value outside [0, 1] is
    422 `INVALID_CONFIDENCE_FLOOR` before any of those is checked, the connection included.
    An unknown job is 404
    `JOB_NOT_FOUND`; a job whose batch is not `in_annotation` is 409
    `BATCH_NOT_IN_ANNOTATION`; a job already `completed` is 409 `JOB_FINISHED`,
    and there is no remedy on this route — settled work is corrected through a
    new batch rather than reopened. A pinned schema with no class the selected
    shapes can be written as is 409 `SCHEMA_HAS_NO_DETECTABLE_CLASS`; then a
    class named in `class_minimum_confidence` is checked: one the pinned schema lacks is 422
    `LABEL_CLASS_NOT_IN_SCHEMA`, and a declared class the run does not write is 422
    `INVALID_CONFIDENCE_FLOOR`; a live run asked
    differently is 409 `PRE_LABEL_RUN_CONFLICT`.

    **`asset_range` bounds the run to a window of the job's assets**, in the job's stored
    membership order: positions `start` to `start + count - 1`, at most 1000 of them, and only
    the untouched ones among them are collected. A window starting at a position the job does
    not hold, or covering more than 1000, is 422 `INVALID_PRE_LABEL_RANGE`.

    **Resuming is asking again.** A run stopped part-way — cancelled, failed, or its process
    gone — leaves what it entered, and the next run collects only what is still untouched. Each
    run records what it is made against on its row before its first forward pass: the pinned
    schema version, the connection's model and revision, the floors, the resolved task, prompt
    and shapes, the label policy, whether it replaces, the range, and the content of the assets
    in the range. A request that would resume an interrupted run under
    anything else is 409 `PRE_LABEL_INPUTS_STALE`, checked after the schema and before a live
    run is joined, so an interrupted run is never resumed with mixed inputs. Asking as that run was
    asked resumes it; asking with `replace_model_labels` supersedes its unreviewed labels and
    is never refused for this. Nothing a person judged is touched either way.

    These failures are about this installation rather than about the request, and answer 500
    carrying the message that says which: a machine without the optional local runtime is
    `LOCAL_INFERENCE_UNAVAILABLE` and carries the exact command that installs it, and a
    workspace whose records no longer hold together — a batch pinned to a schema version that is
    not stored — is `WORKSPACE_CORRUPT`. A machine whose local runtime cannot run a model
    answers 500 with the code naming why — `UNSUPPORTED_PLATFORM`,
    `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
    `INFERENCE_SECURITY_RESTRICTED`
    (an advisory, or no safetensors) — and a connection naming a device
    this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE` rather than running on the
    CPU. Each carries the platform and runtime in `detail`. None is worth resending unchanged:
    there is no state here a caller can change, so the remedy is the one the message names.

    **Asking twice joins the run already in flight rather than starting a second
    one.** An equivalent request — the same connection, floor, per-class floors, shapes, task,
    prompt, label policy and `replace_model_labels` — arriving while this job has
    a pre-labeling run queued or running is answered with that run's id, so a
    double-click and a second tab watch one run instead of paying for the same
    inference twice — and so does `POST /batches/{batch_id}/pre-label`, whose
    fan-out reaches this same job. A request asked differently is 409
    `PRE_LABEL_RUN_CONFLICT`, checked before any row is written and leaving the
    live run untouched.
    """
    asked = pre_label_parameters(
        body.connection_id,
        minimum_confidence=body.minimum_confidence,
        class_minimum_confidence=body.class_minimum_confidence,
        replace_model_labels=body.replace_model_labels,
        geometries=body.geometries,
        task=body.task,
        prompt=body.prompt,
        label_policy=body.label_policy,
        asset_range=(
            None
            if body.asset_range is None
            else PreLabelRange(start=body.asset_range.start, count=body.asset_range.count)
        ),
    )
    launch = prepare_job_launch(workspace, job_id, asked)
    row, _ = enqueue_or_join(workspace, launch, launch.targets[0])
    # Woken even when the answer is a run that already existed: what came back
    # may be `queued`, and the dispatcher it waits for sleeps on its own interval.
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{row.id}"
    return BackgroundJobOut.of(row)


@router.post("/{job_id}/pre-label/abandon", responses=documented(404, 409))
def abandon_pre_label_run(
    workspace: WorkspaceDep,
    job_id: UUID,
    body: PreLabelAbandonRequest,
    confirm: ConfirmQuery = False,
) -> JobOut:
    """Settle this job's running pre-labeling run `failed`, for a run nobody can show is alive.

    For a run whose owner is gone, on another machine, or a process this
    platform will not be asked about: `pre_label_run.owner_liveness` reads
    `gone` or `unknown`. Scoped to the run `body` names and the owner it was
    seen with. Kills nothing and re-queues nothing: what the run entered stays
    `pre_labeled`, the row ends `failed` with `error_code`
    `PRE_LABEL_RUN_ABANDONED`, and the next `POST /jobs/{job_id}/pre-label`
    starts a new run over what is still unlabeled. Should the owner still be
    running, it writes nothing more: each of its writes first checks that its
    row still runs under it.

    409 `PRE_LABEL_RUN_STALE` when the run named is not this job's running run
    under that owner (settled, still queued, a newer run, or another owner);
    409 `PRE_LABEL_RUN_OWNER_ALIVE` when its owner is provably running on this
    machine, which a cancel stops; and, both passed, 409
    `CONFIRMATION_REQUIRED` without `confirm=true`. Supported for one
    workspace on one machine.
    """
    jobs = JobService(workspace)
    run = jobs.abandon_pre_label_run(job_id, run_id=body.run_id, owner=body.owner, confirm=confirm)
    return JobOut.of(jobs.get(job_id), batch=jobs.batch(job_id), pre_label_run=run)


@router.post("/{job_id}/complete", responses=documented(404, 409))
def complete_job(workspace: WorkspaceDep, job_id: UUID) -> JobOut:
    """Close the job, if every asset in it has been dealt with.

    Dealt with means `annotated`, `skipped` or `accepted`. An `unannotated` asset
    means the labeling has not happened, a `pre_labeled` one means a model's
    guess is still unjudged, and a `review_pending` one means the review has
    not; any of the three answers 409 `JOB_NOT_COMPLETE` and says how many are
    outstanding.

    A job that is not `in_progress` is 409 `INVALID_TRANSITION`, and a batch that
    is not open for annotation is 409 `BATCH_NOT_IN_ANNOTATION`. Neither has a
    remedy on this route: `completed` is where the table ends, so settled work is
    corrected through a new batch rather than reopened. A job another call moved
    while this one was deciding is 409 `STALE_WRITE`: read it again.

    Completing a job does not complete its batch — `POST /batches/{id}/complete`
    derives that from all of them.
    """
    jobs = JobService(workspace)
    return JobOut.of(
        jobs.complete(job_id),
        batch=jobs.batch(job_id),
        pre_label_run=jobs.latest_pre_label_run(job_id),
    )


@router.put("/{job_id}/assignee", responses=documented(404))
def assign_job(workspace: WorkspaceDep, job_id: UUID, body: JobAssign) -> JobOut:
    """Name who is working this job, or clear it with `null`.

    Informational only — a name, not an account. Legal in any job or batch
    state: naming who did a finished job is attribution, not a reopening.
    """
    service = JobService(workspace)
    job = service.assign(job_id, body.assignee)
    return JobOut.of(
        job, batch=service.batch(job_id), pre_label_run=service.latest_pre_label_run(job_id)
    )


@router.get("/{job_id}/next", responses=documented(404))
def next_pending_assets(
    workspace: WorkspaceDep, job_id: UUID, n: PendingCountQuery = NEXT_PENDING_DEFAULT
) -> AssetPage:
    """The next assets waiting to be labeled, in the batch's own order.

    Only `unannotated` ones: this answers the annotator's question, and an asset
    in `review_pending` is waiting on a reviewer rather than on labeling. The
    order is stored, so the same call twice returns the same assets — and marking
    an unrelated one does not reshuffle what is left.

    Fewer than `n` come back when fewer remain, and nothing at all once the job
    is done. `total` is the size of this answer, not of the job; the job's own
    tally is at `GET /jobs/{job_id}/progress`.
    """
    found = JobService(workspace).next_pending(job_id, n)
    return AssetPage(items=[AssetOut.of(asset) for asset in found], total=len(found))


@router.put("/{job_id}/assets/{asset_id}/progress", responses=documented(404, 409))
def set_asset_progress(
    workspace: WorkspaceDep, job_id: UUID, asset_id: UUID, body: AssetProgressSet
) -> AssetProgressOut:
    """Record where one asset of this job has got to.

    One route rather than five verbs, because the legal moves are a table in the
    kernel and a second spelling of it would drift: `unannotated` to `annotated`
    or `skipped`; `pre_labeled` to `annotated`, `unannotated` or `skipped`;
    `annotated` to `review_pending` or back; `review_pending` to `accepted` or
    back to `annotated`; and `accepted` nowhere at all. Nothing here lands
    `pre_labeled`: only an unjudged write (a pre-label run) or a batch cut over
    all-model-labeled assets does. Anything else is 409 `INVALID_TRANSITION`.

    Setting the state an asset is already in is a no-op rather than a refusal —
    but the batch gate fires first, so writing into a closed batch is refused
    whether or not the value would have changed: 409 `BATCH_NOT_IN_ANNOTATION`.

    409 `STALE_WRITE` is the other one, and it is not the same complaint: the
    move was legal from the state the caller read, and somebody else moved the
    asset in between. Re-read the progress and decide again — resending this
    request unchanged would land a decision made about a state nobody is in any
    more.

    Labels move `unannotated`, `pre_labeled` and `annotated` on their own as
    annotations are written, edited or deleted. This route is for the decisions
    that are nobody's consequence: skipping, submitting for review, accepting.
    """
    JobService(workspace).mark(job_id, asset_id, body.progress)
    return AssetProgressOut(asset_id=asset_id, progress=body.progress)


@router.post("/{job_id}/confirm-pre-labeled", responses=documented(404, 409))
def confirm_pre_labeled(
    workspace: WorkspaceDep, job_id: UUID, body: PreLabelConfirmationSet | None = None
) -> PreLabelConfirmationOut:
    """Keep a model's labels on every `pre_labeled` frame of this job, unseen, in one transaction.

    Each moves to `annotated` by the `confirm` edge, never `accepted`: this is not a review. Labels
    keep `provenance: "model"`, and each frame this call moves reads `bulk_confirmed: true` until
    its next move.
    `min_confidence` passes over frames with a lower or missing model score, and a frame with no
    label or a label a model did not write is always passed over. The body may be omitted. 409
    `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, or `STALE_WRITE` (nothing confirmed).
    """
    threshold = None if body is None else body.min_confidence
    found = JobService(workspace).confirm_pre_labeled(job_id, min_confidence=threshold)
    return PreLabelConfirmationOut.of(found)


@router.post("/{job_id}/assets/{asset_id}/proposals", responses=documented(404, 409))
def propose_annotations(
    workspace: WorkspaceDep, job_id: UUID, asset_id: UUID, body: ProposalRequest
) -> ProposalSetOut:
    """Ask a model what it would label on one asset of this job. Nothing is written.

    The prompt is the job's pinned schema, asked under the plan `GET
    /batches/{batch_id}/pre-label` returns for the same connection and selection,
    narrowed to `classes` when given; geometry is in the asset's native pixels.
    Proposals are ephemeral: keep the response and send selected ones, unchanged,
    with `origin` to `.../accept`.

    A whole-image tag the asset already carries, from anyone, is not proposed again;
    under `label_policy` `single_label` an asset already carrying any tag gets none.
    Both are counted in `regions_already_tagged`.

    A proposal restating a label already on the asset is still returned, and its id
    listed in `already_labeled`. Accepting is the caller's choice: a listed one that is
    sent is stored beside the label it restates.

    With `segmenter_connection_id`, `connection_id` is a detector whose boxes
    prompt that segmenter: one outline per detection, its `confidence` the
    detector's and `mask_confidence` the segmenter's, and `origin.components`
    naming both stages. A detection with no usable outline counts in
    `instances_unsegmented`.

    With `pose_connection_id`, `connection_id` is a detector asked for the schema's
    keypoints classes whose spec names the pose model's joints, and each box it
    finds prompts that pose model: one `keypoints` proposal per person, its
    `confidence` the detector's, `origin.components` naming both stages. A joint
    placed past the frame is moved onto its edge with `visibility` `0` and the rest
    `2`; with none past it, `visibility` is unset. Boxes past the frame are
    clipped; the least confident past the cap, and any pose with no usable answer,
    count in `instances_unsegmented`. A schema with no such class is refused before
    either model runs.

    With `pipeline`, its stages say what runs, as `POST /inference/pipelines/validate`
    checks them; the two pairs above are its built-in forms and propose the same.

    `class_minimum_confidence` replaces the run's floor (a pipeline's detector's)
    for the classes named; `origin` records both. A value outside [0, 1], a class
    the schema lacks or one the plan does not write is refused before any model loads.

    `phrases` maps an open-vocabulary phrase to the pinned schema class it asks for,
    e.g. `{"automobile": "car"}`, for a single `text_detect` model; a class with no
    phrase is asked under its own name, and each proposal's `label` is the phrase it
    was found under. A phrase naming a class the schema lacks or the plan does not
    ask, a blank phrase, one reading as two classes, or phrases beside another prompt
    or a second stage are refused before any model loads.
    """
    geometries = None if body.geometries is None else frozenset(body.geometries)
    class_geometries = (
        None
        if body.class_geometries is None
        else {name: frozenset(shapes) for name, shapes in body.class_geometries.items()}
    )
    label_policy = body.label_policy or LabelPolicy.MULTI_LABEL
    if body.pipeline is not None:
        InferenceConnectionService(workspace).get(body.connection_id)
    require_one_composition(body.pipeline, body.segmenter_connection_id, body.pose_connection_id)
    require_one_second_stage(body.segmenter_connection_id, body.pose_connection_id)
    require_phrases_alone(
        body.phrases,
        composed=body.pipeline is not None
        or body.segmenter_connection_id is not None
        or body.pose_connection_id is not None,
    )
    if body.pipeline is not None:
        return ProposalSetOut.of(
            propose_with_pipeline(
                workspace,
                job_id=job_id,
                asset_id=asset_id,
                pipeline=PipelineSpec.read(body.pipeline),
                connection_id=body.connection_id,
                task=named_task(body.task),
                prompt=named_prompt(body.prompt),
                geometries=geometries,
                classes=body.classes,
                class_geometries=class_geometries,
                minimum_confidence=body.minimum_confidence,
                class_minimum_confidence=body.class_minimum_confidence,
                label_policy=label_policy,
            )
        )
    if body.pose_connection_id is not None:
        return ProposalSetOut.of(
            propose_pose_pipeline(
                workspace,
                job_id=job_id,
                asset_id=asset_id,
                detector_connection_id=body.connection_id,
                pose_connection_id=body.pose_connection_id,
                task=named_task(body.task),
                prompt=named_prompt(body.prompt),
                geometries=geometries,
                classes=body.classes,
                class_geometries=class_geometries,
                minimum_confidence=body.minimum_confidence,
                class_minimum_confidence=body.class_minimum_confidence,
                label_policy=label_policy,
            )
        )
    if body.segmenter_connection_id is not None:
        return ProposalSetOut.of(
            propose_pipeline(
                workspace,
                job_id=job_id,
                asset_id=asset_id,
                detector_connection_id=body.connection_id,
                segmenter_connection_id=body.segmenter_connection_id,
                task=named_task(body.task),
                prompt=named_prompt(body.prompt),
                geometries=geometries,
                classes=body.classes,
                class_geometries=class_geometries,
                minimum_confidence=body.minimum_confidence,
                class_minimum_confidence=body.class_minimum_confidence,
                label_policy=label_policy,
            )
        )
    proposed = propose(
        workspace,
        job_id=job_id,
        asset_id=asset_id,
        connection_id=body.connection_id,
        task=named_task(body.task),
        prompt=named_prompt(body.prompt),
        geometries=geometries,
        classes=body.classes,
        class_geometries=class_geometries,
        minimum_confidence=body.minimum_confidence,
        class_minimum_confidence=body.class_minimum_confidence,
        label_policy=label_policy,
        phrases=body.phrases,
    )
    return ProposalSetOut.of(proposed)


@router.post("/{job_id}/assets/{asset_id}/proposals/accept", responses=documented(404, 409))
def accept_proposals(
    workspace: WorkspaceDep, job_id: UUID, asset_id: UUID, body: ProposalAcceptRequest
) -> ProposalAcceptanceOut:
    """Store selected proposals as model labels on this asset, all or none.

    Each must be unchanged from what was proposed against `origin`, or 422
    `PROPOSAL_MISMATCH`; a proposal the pinned schema refuses is 422
    `INVALID_ANNOTATION` (also `CALIBRATION_RESOLUTION_MISMATCH` for 3D). If the
    asset's content, the batch's pin or the connection's model revision or driver
    has moved since, 409 `PROPOSAL_STALE`: propose again. Other 409s are the write gate's:
    `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_WRITABLE` (an
    `unreviewed` acceptance needs an untouched asset), `STALE_WRITE`,
    `CALIBRATION_MISSING`. `intent` says who stands behind it: `reviewed` only on a
    person's explicit acceptance. A proposal still stored counts in
    `already_accepted` and is not written twice; one deleted since is written again.
    A stored label is never replaced, so adding proposals as `unreviewed` to an asset
    already accepted into is `ASSET_NOT_WRITABLE`, and re-accepting stored ones as
    `reviewed` leaves the asset `pre_labeled`.
    """
    try:
        origin = body.origin.to_domain()
    except ValueError as exc:
        raise ProposalMismatch(f"the origin is not one that was proposed: {exc}") from None
    if origin.asset_id != asset_id:
        raise ProposalMismatch(
            f"these proposals were made for asset {origin.asset_id}, not asset {asset_id}"
        )
    accepted = ProposalService(workspace).accept(
        job_id, origin, [one.to_domain() for one in body.proposals], intent=body.intent
    )
    return ProposalAcceptanceOut.of(accepted)


@router.post(
    "/{job_id}/track-proposals",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def propose_tracks_job(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    job_id: UUID,
    body: TrackProposalRequest,
) -> BackgroundJobOut:
    """Run a detector over positions `start` to `end` of a sequence and link its boxes into tracks.

    Nothing is written to the dataset: the run's answer is a set of proposed
    tracks, read from `GET /jobs/{job_id}/track-proposals/{run_id}` once the run
    has succeeded, and stored only through `.../track-proposals/accept`.

    `mode` `detection_association` asks the connection's `detect` offer that answers
    in boxes, once per distinct asset, and links boxes of one class frame to frame by
    overlap, deterministically. Repeated bytes at two positions are two occurrences
    and two proposed boxes. A position the detector found nothing at is a gap, never
    filled in. The run stops before the first occurrence whose asset the job does not
    carry at `unannotated` (`stopped_at`, `stopped_progress`), so it never proposes
    over work somebody did or a model's unjudged labels.

    **202.** Poll `GET /background-jobs/{id}` (the `Location` header) for
    `processed` / `total` in occurrences; `POST /background-jobs/{id}/cancel`
    stops it between occurrences, and a cancelled run proposes nothing.

    Refused before anything runs: 422 `TRACKING_MODE_UNSUPPORTED` (`mask_propagation`),
    `INVALID_SEQUENCE_RANGE`, `SOURCE_NOT_SEQUENCE`, `UNSUPPORTED_MEDIA` (a point-cloud
    sequence), `UNSUPPORTED_TASK` (the model does not detect), `UNSUPPORTED_PROMPT`,
    `GEOMETRY_NOT_PRODUCED`; 404 `JOB_NOT_FOUND`, `SOURCE_NOT_FOUND`,
    `INFERENCE_CONNECTION_NOT_FOUND`; 409 `INFERENCE_CONNECTION_NOT_SET_UP`,
    `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `SCHEMA_HAS_NO_DETECTABLE_CLASS`.
    """
    ready_connection(workspace, body.connection_id)
    sequence = body.sequence()
    plan_tracks(
        workspace,
        job_id=job_id,
        connection_id=body.connection_id,
        sequence=sequence,
        mode=body.mode,
        prompt=named_prompt(body.prompt),
    )
    parameters = (
        AssociationParameters() if body.association is None else body.association.to_domain()
    )
    row = workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=track_proposal_job_type,
            payload=track_proposal_payload_for(
                job_id,
                body.connection_id,
                sequence,
                parameters=parameters,
                mode=body.mode,
                prompt=named_prompt(body.prompt),
                minimum_confidence=body.minimum_confidence,
            ),
            idempotent=True,
        )
    )
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{row.id}"
    return BackgroundJobOut.of(row)


@router.get("/{job_id}/track-proposals/{run_id}", responses=documented(404, 409))
def get_track_proposals(workspace: WorkspaceDep, job_id: UUID, run_id: UUID) -> TrackProposalSetOut:
    """The tracks a succeeded tracking run of this job proposed. Nothing here is stored.

    404 `BACKGROUND_JOB_NOT_FOUND` for a run that is not this job's tracking run;
    409 `TRACK_PROPOSALS_NOT_READY` while it is queued or running, once it failed or
    was cancelled, which proposes nothing, or when the MCP server that ran it inline
    ended without settling it.
    """
    return TrackProposalSetOut.of(TrackService(workspace).proposals(job_id, run_id).proposals)


@router.post("/{job_id}/track-proposals/accept", responses=documented(404, 409))
def accept_track_proposals(
    workspace: WorkspaceDep, job_id: UUID, body: TrackProposalAcceptRequest
) -> TrackProposalAcceptanceOut:
    """Store selected proposed tracks as a person's acceptance: boxes, tracks and observations.

    All or none. Each box is written as a reviewed model label naming the detector's
    exact revision, and the frame lands `annotated`; the track and one observation per
    occurrence are written in the same transaction. A track already stored counts in
    `already_accepted`. 422 `PROPOSAL_MISMATCH` for a track that is not, unchanged, one
    proposed against `origin`; 409 `PROPOSAL_STALE` when the pin, the connection's
    revision, an occurrence or an asset moved since; 409 `ASSET_NOT_WRITABLE` when a
    frame was settled since, `ASSET_NOT_JUDGED` when it is `pre_labeled`,
    `ANNOTATION_ALREADY_OBSERVED`, `TRACK_CLASS_MISMATCH`, and the write gate's
    `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `STALE_WRITE`; 422 `INVALID_ANNOTATION`,
    `LABEL_CLASS_NOT_IN_SCHEMA`, `SOURCE_NOT_SEQUENCE`.
    """
    try:
        origin = body.origin.to_domain()
        tracks = [one.to_domain() for one in body.tracks]
    except (ValueError, InvalidSequenceRange) as exc:
        raise ProposalMismatch(f"the proposed tracks do not parse as proposed: {exc}") from None
    return TrackProposalAcceptanceOut.of(
        TrackService(workspace).accept_proposals(job_id, origin, tracks)
    )


@router.post(
    "/{job_id}/sequence-proposals",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def propose_sequence_job(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    job_id: UUID,
    body: SequenceProposalRequest,
) -> BackgroundJobOut:
    """Carry one object from its confirmed keyframes through a sequence range in `direction`.

    Nothing is written to the dataset: read the proposals from
    `GET /jobs/{job_id}/sequence-proposals/{run_id}` and store some through
    `.../sequence-proposals/accept`. `direction` is required.

    **202.** Poll the run for `done` / `total` in frames; `POST /background-jobs/{id}/cancel`
    stops it between answers, and a cancelled run keeps the answered frames' proposals.
    A run fails with `SEQUENCE_SESSION_UNSUPPORTED` when the model opens no sequence
    session, and `PROPOSAL_STALE` when a seed changes while it runs.

    Refused before anything runs: 422 `INVALID_SEQUENCE_REQUEST` (no seed, a seed twice,
    a seed neither box nor mask), `PROMPT_POINT_OUT_OF_BOUNDS` (a seed box with no area on
    its frame), `INVALID_SEQUENCE_RANGE`, `SEQUENCE_LIMIT_EXCEEDED`, `SOURCE_NOT_SEQUENCE`,
    `UNSUPPORTED_MEDIA`, `KEYFRAME_SOURCE_MISMATCH`, `ANNOTATION_NOT_AT_OCCURRENCE`; 404
    `JOB_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`,
    `ASSET_NOT_IN_JOB`, `INFERENCE_CONNECTION_NOT_FOUND`; 409 `PROPOSAL_STALE` (the
    connection records another driver than `runtime`), `KEYFRAME_CLASS_MISMATCH`,
    `ASSET_NOT_JUDGED`, `ASSET_NOT_WRITABLE`,
    `INFERENCE_CONNECTION_NOT_SET_UP`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`.
    """
    ready_connection(workspace, body.connection_id)
    keyframes = KeyframeService(workspace)
    seeds = [
        keyframes.resolve(job_id, one.occurrence_id, one.annotation_id, source_id=body.source_id)
        for one in body.seeds
    ]
    asked = SequenceLabeling(workspace).check(
        {
            "job_id": job_id,
            "connection_id": body.connection_id,
            "seeds": seeds,
            "sequence": {"source_id": body.source_id, "start": body.start, "end": body.end},
            "direction": body.direction,
            "runtime": body.runtime,
        }
    )
    row = workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=SEQUENCE_PROPOSAL_JOB_TYPE, payload=asked.model_dump(mode="json"), idempotent=True
        )
    )
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{row.id}"
    return BackgroundJobOut.of(row)


@router.post(
    "/{job_id}/sequence-proposals/refresh",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def refresh_sequence_proposals(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    job_id: UUID,
    body: SequenceRefreshRequest,
) -> BackgroundJobOut:
    """Recompute a run after a keyframe correction, only where it changed. Writes nothing.

    Send the run's `origin` and `proposals` unchanged, and every keyframe of the object now
    in `seeds`. The run read back holds the new proposals and `refresh`. Progress,
    cancellation and `PROPOSAL_STALE` are as for propose.

    Refused before anything queues: 422 `PROPOSAL_MISMATCH`, `INVALID_SEQUENCE_REQUEST`,
    `PROMPT_POINT_OUT_OF_BOUNDS` (a seed box with no area on its frame),
    `INVALID_SEQUENCE_RANGE`, `SEQUENCE_LIMIT_EXCEEDED`, `SOURCE_NOT_SEQUENCE`,
    `UNSUPPORTED_MEDIA`, `KEYFRAME_SOURCE_MISMATCH`, `ANNOTATION_NOT_AT_OCCURRENCE`; 404
    `JOB_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`,
    `ASSET_NOT_IN_JOB`, `INFERENCE_CONNECTION_NOT_FOUND`, `SOURCE_NOT_FOUND`; 409
    `PROPOSAL_STALE`, `KEYFRAME_CLASS_MISMATCH`, `ASSET_NOT_JUDGED`, `ASSET_NOT_WRITABLE`,
    `INFERENCE_CONNECTION_NOT_SET_UP`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`.
    """
    origin, proposals = selection(body.origin, body.proposals)
    request = keyframe_refresh_request(
        workspace,
        job_id=job_id,
        origin=origin,
        proposals=proposals,
        seeds=[(one.occurrence_id, one.annotation_id) for one in body.seeds],
    )
    asked = SequenceLabeling(workspace).check_refresh(request)
    row = workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=SEQUENCE_REFRESH_JOB_TYPE, payload=asked.model_dump(mode="json"), idempotent=True
        )
    )
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{row.id}"
    return BackgroundJobOut.of(row)


@router.get("/{job_id}/sequence-proposals/{run_id}", responses=documented(404))
def get_sequence_run(workspace: WorkspaceDep, job_id: UUID, run_id: UUID) -> SequenceRunOut:
    """A propose or refresh run's state and progress, and its proposals once it ended.

    404 `BACKGROUND_JOB_NOT_FOUND` for a run that is not this job's.
    """
    return SequenceRunOut.of(SequenceLabeling(workspace).run(job_id, run_id))


@router.post("/{job_id}/sequence-proposals/review", responses=documented(404, 409))
def review_sequence_proposals(
    workspace: WorkspaceDep, job_id: UUID, body: SequenceReviewRequest
) -> SequenceReviewOut:
    """Each proposal's status: `accepted`, `stale`, `rejected` or `pending`. Nothing is written.

    422 `INVALID_SEQUENCE_REQUEST`, `PROPOSAL_MISMATCH` for an origin or proposal that is
    not, unchanged, one made against `origin`; 404 `JOB_NOT_FOUND`; 409
    `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`.
    """
    origin, proposals = selection(body.origin, body.proposals)
    states = SequenceLabeling(workspace).review(
        {"job_id": job_id, "origin": origin, "proposals": proposals, "rejected": body.rejected}
    )
    return SequenceReviewOut.of(states)


@router.post("/{job_id}/sequence-proposals/accept", responses=documented(404, 409))
def accept_sequence_proposals(
    workspace: WorkspaceDep, job_id: UUID, body: SequenceAcceptRequest
) -> ProposalAcceptanceOut:
    """Store the selected proposals as reviewed model labels, all or none.

    One already stored counts in `already_accepted`, so a repeat is harmless.
    422 `INVALID_SEQUENCE_REQUEST`, `PROPOSAL_MISMATCH` (an origin or proposal that does
    not parse, none selected, not as proposed against `origin`, out of reach, two on one
    asset),
    `ANNOTATION_NOT_AT_OCCURRENCE`, `INVALID_ANNOTATION`; 404 `JOB_NOT_FOUND`,
    `BATCH_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`,
    `ASSET_NOT_IN_JOB`; 409 `PROPOSAL_STALE` when a seed, the pinned version, the
    connection, an occurrence, an asset or a frame's progress moved, `ASSET_NOT_JUDGED`,
    `ASSET_NOT_WRITABLE`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `STALE_WRITE`.
    """
    origin, proposals = selection(body.origin, body.proposals)
    accepted = SequenceLabeling(workspace).accept(
        {"job_id": job_id, "origin": origin, "proposals": proposals}
    )
    return acceptance_of(accepted)
