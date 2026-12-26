# usage: from visionset.server.routes import inference
"""Inference connections: configuring where a model may be asked to predict.

Every handler is one call to ``InferenceConnectionService`` and one shaping step.
A route never translates an error — it raises the kernel's and stops, and the
handlers ``create_app()`` installed turn it into an ``ErrorBody`` with a stable
code.

**Nothing in this file runs a model.** The two operations over a snapshot — the
weight download and the integrity check — are both queued rather than
performed, answering 202 and pointing at a background job, the contract the
export route already uses.

Two routes make a network call of their own rather than queuing one:
``download-size``, which reads a file listing rather than files — the number
has to be on screen *before* somebody agrees to a download, so it cannot be a
by-product of one — and ``test-endpoint``, which asks a connection's own
endpoint what it answers and answers `200` with the connection: one small
request, small enough to make and wait for.

Handlers are ``def`` rather than ``async def``, on ``projects``' terms: every
kernel call underneath is a blocking SQLite call, and a coroutine would run it on
the event loop.
"""

from typing import Annotated
from uuid import UUID

from fastapi import Query, Response, status

from visionset.inference import (
    STUB_MODEL_ID,
    CachedSnapshotSetUp,
    ask_endpoint,
    detect,
    download_size,
    named_prompt,
    read_connection,
    read_connections,
    suggest,
    validate_pipeline,
    weights_cache_of,
)
from visionset.inference import require as require_local_inference
from visionset.jobs.integrity import JOB_TYPE as integrity_job_type
from visionset.jobs.integrity import payload_for as integrity_payload_for
from visionset.jobs.weights import JOB_TYPE as download_job_type
from visionset.jobs.weights import is_repair
from visionset.jobs.weights import payload_for as download_payload_for
from visionset.kernel.domain import BackgroundJobSpec, PipelineSpec, PointPrompt
from visionset.kernel.services import InferenceConnectionService
from visionset.server.dependencies import RunnerDep, WorkspaceDep, protected_router
from visionset.server.errors import documented
from visionset.server.inference_models import (
    AppliedParameters,
    ConnectionCreate,
    ConnectionOut,
    ConnectionPage,
    ConnectionUpdate,
    DetectionOut,
    DetectRequest,
    DownloadSizeOut,
    PipelineValidateRequest,
    PipelineValidationOut,
    SuggestedRegion,
    SuggestionOut,
    SuggestRequest,
)
from visionset.server.models import BackgroundJobOut
from visionset.server.routes._prelabel import text_detect_connection

router = protected_router(prefix="/inference/connections", tags=["inference"])

#: A second router for the paths that are siblings of ``connections`` rather than
#: children of one. A suggestion is made *through* a connection, not *on* it, and
#: nesting it under ``/inference/connections/{id}/suggest`` would put the asset —
#: the thing the call is actually about — in the body under a URL claiming the
#: connection owns it. A download size is not about a connection at all: it is
#: asked while a form is being filled in, before there is a row to hang it on.
beside_connections = protected_router(prefix="/inference", tags=["inference"])


@router.get("")
def list_inference_connections(workspace: WorkspaceDep) -> ConnectionPage:
    """Every configured connection in this workspace, in the order they were made.

    Each row carries its most recent weight download **and its most recent
    integrity check**, so a client sees a run it did not start — after a reload,
    in a second tab, on another machine, or from a terminal. This is therefore the
    read a screen polls while either is live, and the reason it can stop polling
    the moment neither is.

    A set-up connection that has never been asked what kind of model it holds is
    asked here, once, from files already on this disk — see
    ``visionset.inference.weights.with_families``. It is the backfill for rows
    written before a connection recorded that, and it is on the read path because
    the kernel cannot reach a model cache and a migration runs in the kernel.
    """
    service = InferenceConnectionService(workspace)
    items = [ConnectionOut.read(one) for one in read_connections(workspace, service.list())]
    return ConnectionPage(items=items, total=len(items))


@router.post("", status_code=status.HTTP_201_CREATED, responses=documented(409))
def create_inference_connection(workspace: WorkspaceDep, body: ConnectionCreate) -> ConnectionOut:
    """Configure a connection. Nothing is downloaded and nothing is contacted."""
    created = InferenceConnectionService(workspace).create(
        body.name,
        connection_type=body.connection_type,
        model_id=body.model_id,
        model_revision=body.model_revision,
        device=body.device,
        precision=body.precision,
        endpoint_url=body.endpoint_url,
        provider_id=body.provider_id,
        credential_env=body.credential_env,
        origin=body.origin,
        set_up=CachedSnapshotSetUp(workspace),
    )
    return ConnectionOut.of(created, weights_cache=weights_cache_of(created))


@router.get("/{connection_id}", responses=documented(404))
def get_inference_connection(workspace: WorkspaceDep, connection_id: UUID) -> ConnectionOut:
    """The connection with that id.

    Carries the same backfill the listing does, and the same runs, so that reading
    one connection and reading the list never disagree about what it can be asked
    for or about what is happening to it.
    """
    connection = InferenceConnectionService(workspace).get(connection_id)
    return ConnectionOut.read(read_connection(workspace, connection))


@router.patch("/{connection_id}", responses=documented(404, 409))
def update_inference_connection(
    workspace: WorkspaceDep, connection_id: UUID, body: ConnectionUpdate
) -> ConnectionOut:
    """Edit a connection. Omitted fields are left alone; the kind cannot change."""
    service = InferenceConnectionService(workspace)
    edited = service.update(
        connection_id,
        name=body.name,
        model_id=body.model_id,
        model_revision=body.model_revision,
        device=body.device,
        precision=body.precision,
        endpoint_url=body.endpoint_url,
        provider_id=body.provider_id,
        credential_env=body.credential_env,
    )
    # An edit can land while a run is in flight, so the response says the same
    # thing the listing would. A shape that carried the fields only on some routes
    # would be a client having to know which reads it can believe.
    return ConnectionOut.read(read_connection(workspace, edited))


@router.post(
    "/{connection_id}/download",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def download_connection_weights(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    connection_id: UUID,
    repair: Annotated[
        bool,
        Query(
            description=(
                "Re-fetch the files an integrity check finds damaged. Off by default: "
                "only an explicit `true` replaces files already in the shared cache."
            )
        ),
    ] = False,
) -> BackgroundJobOut:
    """Fetch this connection's weights, and answer at once with the job to poll.

    The `download_weights` action, and the only thing in this product that
    downloads a model at all. It runs because somebody asked: nothing fetches
    weights at install time, at startup, or on the way to anything else.

    **202, not 200.** Poll `GET /background-jobs/{id}` (the `Location` header)
    until `state` is `succeeded`, then re-read the connection.

    A connection whose model runs elsewhere is 409
    `INFERENCE_CONNECTION_NOT_DOWNLOADABLE`, the answer `allowed_actions` gave; a
    deployment without the local runtime is refused with the install command.
    Neither refusal creates a job.

    Re-running is safe, and a snapshot already complete in the shared Hugging
    Face cache sets the connection up with no transfer (offline too); the job's
    `total` is what it has to transfer, `0` on a cache hit. A set-up that cannot
    reach the hub over a partial snapshot fails with `WEIGHTS_INCOMPLETE` or
    `WEIGHTS_UNVERIFIABLE`, leaving the connection as it was.

    **Damage is never handed back as ready.** Weights live in the user's shared
    Hugging Face cache, and the library returns a cached file unread. Where an
    integrity check recorded damaged files for this snapshot, the job reads them
    again and fails with `WEIGHTS_DAMAGED`, standing the connection down, unless
    they now match.

    **`repair=true` is the remedy, and it is explicit.** The job then reads every
    file against its published digest, re-fetches exactly the ones that fail for
    this repository and revision through the Hub library, and reads those again
    before recording the connection ready. Nothing else in the shared cache is
    touched. It reads the whole snapshot, so it costs a check plus the re-fetch.

    **Asking twice joins the download already running** and answers with that
    run's id, except that a repair never joins a plain download. Every answer is
    202 with a `Location`.
    """
    service = InferenceConnectionService(workspace)
    connection = service.require_downloadable(connection_id)
    # Declared even where the runtime is missing: whether this machine has the
    # extra is not a fact about the connection, and hiding the control would
    # leave the install command with nowhere to be shown.
    #
    # Before the job exists, for the reason the export route gives: a refusal a
    # request can make is a refusal the request makes. Discovering a missing
    # install inside a worker would put an install command on a failed row
    # somebody has to go and find.
    #
    # **Except for the one connection that has nothing to fetch and no model to
    # run.** The built-in stand-in needs neither the runtime nor the network, so
    # gating it here would refuse a set-up that would have succeeded — and would
    # take the browser suite's only route to the suggest path with it. The gate
    # is about what the *job* will need, so the exemption belongs beside it
    # rather than inside ``fetch_weights``, which this refusal never reaches.
    if connection.model_id != STUB_MODEL_ID:
        require_local_inference()
    running = service.live_job(connection_id, job_type=download_job_type)
    if running is not None and repair and not is_repair(running.payload):
        running = None
    job = running or workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=download_job_type,
            payload=download_payload_for(connection_id, repair=repair),
            idempotent=True,
        )
    )
    # Woken even when the answer is a run that already existed: what came back
    # may be `queued` rather than `running`, and the dispatcher it is waiting for
    # sleeps on its own interval.
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


@router.post(
    "/{connection_id}/check-integrity",
    status_code=status.HTTP_202_ACCEPTED,
    responses=documented(404, 409),
)
def check_connection_integrity(
    workspace: WorkspaceDep,
    runner: RunnerDep,
    response: Response,
    connection_id: UUID,
) -> BackgroundJobOut:
    """Re-read every cached file and compare it against what the hub published.

    The `check_integrity` action. Distinct from `download_weights`
    over the same files, and the distinction is what each can prove: a download
    against a set-up connection establishes that nothing is **missing**, reading
    an index rather than the files; this establishes that nothing is
    **damaged**, and can only do so by reading every byte.

    **202, not 200.** A snapshot is gigabytes and this reads all of it, so it
    follows the launch-and-poll contract the download route uses. The run is then
    on the connection itself as `integrity_check`, which is what lets a client
    that never made this request — after a reload, in another tab, or beside a
    terminal that started it — see one in flight and how it ended. `GET
    /background-jobs/{id}` answers the same run, and the `Location` header names
    it; a successful job's result carries how many files were read and how many
    bytes that came to.

    **Only for a local connection that is already set up.** An HTTP connection
    has no files here and one whose weights never arrived has none to read;
    both are 409 `INFERENCE_CONNECTION_NOT_CHECKABLE`, the same answer
    `allowed_actions` gave, from the same table. A deployment without the local
    runtime is refused here too, with the install command.

    **A check is read-only over the shared cache.** The weights live in the
    user's Hugging Face cache, shared with other workspaces and applications, so
    nothing is removed. A failed check has three distinct codes:
    `WEIGHTS_DAMAGED` — present files do not match; the verdict is recorded beside
    the cache, no workspace loads the snapshot while it stands, the connection is
    back to `not_set_up`, and the remedy is `download_weights` with
    `repair=true`; `WEIGHTS_INCOMPLETE` — files are missing and none is damaged;
    the connection is back to `not_set_up` and a plain `download_weights` fetches
    them; `WEIGHTS_UNVERIFIABLE` — no digests were recorded and the hub could not
    be read; nothing changed, because an absence of evidence is not a verdict.

    **Asking twice joins the check already running** and answers with that
    run's id.

    A download running against the same connection does not refuse this; the
    two serialise on the snapshot's lock instead.
    """
    # Deliberately no refusal while a download runs: what a connection declares
    # stays a function of its setup state and kind (`connection_actions`), and a
    # refusal that could only see jobs would bind one caller in three — the CLI
    # and MCP run inline with no row — and strand the connection behind a worker
    # that died mid-job.
    service = InferenceConnectionService(workspace)
    service.require_checkable(connection_id)
    # Before the job exists, for the download route's reason: a refusal a
    # request can make is a refusal the request makes.
    require_local_inference()
    running = service.live_job(connection_id, job_type=integrity_job_type)
    job = running or workspace.job_queue.enqueue(
        BackgroundJobSpec(
            type=integrity_job_type,
            payload=integrity_payload_for(connection_id),
            idempotent=True,
        )
    )
    # Woken even when the answer is a run that already existed — see the download
    # route.
    runner.wake()
    response.headers["Location"] = f"/background-jobs/{job.id}"
    return BackgroundJobOut.of(job)


@router.post("/{connection_id}/test-endpoint", responses=documented(404, 409, 502))
def test_connection_endpoint(workspace: WorkspaceDep, connection_id: UUID) -> ConnectionOut:
    """Ask an `http` connection's endpoint what it answers, and record the answer.

    The `test_endpoint` action. One `GET` to the connection's `endpoint_url`,
    which answers `{"model_ref": …, "capability": …}` — this project's endpoint
    contract. The declared capability becomes the connection's `capabilities`,
    which is what lets the suggest tool and pre-labeling offer it. Asking again
    re-asks and overwrites, so an endpoint that now serves a different model
    declares that on its next test.

    **Only for an `http` connection.** A local one has no endpoint to ask: 409
    `INFERENCE_CONNECTION_NOT_TESTABLE`, the same answer `allowed_actions` gave.
    An endpoint that cannot be reached, does not answer in time, answers outside
    the contract, or declares a capability this build does not know is 502
    `INFERENCE_ENDPOINT_UNAVAILABLE`; the message names the endpoint and what
    happened, and nothing is recorded.

    `200` with the connection rather than `202` with a job: one small request,
    answered while you wait.
    """
    answered = ask_endpoint(workspace, connection_id)
    return ConnectionOut.read(read_connection(workspace, answered))


@beside_connections.get("/download-size")
def inference_download_size(model_id: str, model_revision: str) -> DownloadSizeOut:
    """How big fetching that model's weights would be, before anybody fetches them.

    What the local-connection form shows beside its confirm control, so that
    "VisionSet downloads nothing on its own" is a decision somebody can actually
    make.

    **This downloads nothing.** It reads the publishing hub's file listing, which
    is the one question answerable before the download it describes. The number
    covers every file in the revision, because that is what the download fetches.

    Query parameters rather than a path, because a model id contains a slash
    (`facebook/sam2-hiera-base-plus`) and a segment that has to be escaped to be
    written is a URL people get wrong by hand.

    **Not a connection route**, and it takes no connection id: the moment the
    number is needed is the moment before the connection exists. Asking about a
    connection that already exists is the same pair of values, asked the same way.

    Refused with the install command when the local runtime is absent — the size
    is read with the same client that would do the fetching — and refused rather
    than guessed when the hub cannot size every file in the revision.
    """
    return DownloadSizeOut.of(download_size(model_id, model_revision))


@beside_connections.post("/pipelines/validate", responses=documented(404, 409))
def validate_inference_pipeline(
    workspace: WorkspaceDep, body: PipelineValidateRequest
) -> PipelineValidationOut:
    """Check a pipeline specification against this workspace's connections. Runs no model.

    The graph first, then each stage's connection, pinned revision and offers, as a
    proposal checks them. `pipeline_id` is the SHA-256 of the canonical specification.
    """
    return PipelineValidationOut.of(
        validate_pipeline(
            workspace, PipelineSpec.read(body.pipeline), prompt=named_prompt(body.prompt)
        )
    )


@beside_connections.post("/suggest", responses=documented(404, 409, 502))
def suggest_region(workspace: WorkspaceDep, body: SuggestRequest) -> SuggestionOut:
    """Propose a shape for the thing under those points.

    The server side of the editor's suggest gesture. One asset, one prompt set,
    one answer — batch prediction is a separate path and is not this one.

    **Nothing is written and nothing is remembered.** A suggestion is a proposal:
    accepting it is a later, ordinary annotation write carrying `provenance:
    model`, this response's `model_ref`, and its `confidence`. Discarding it
    costs a request that already finished. The only thing that outlives the call
    is a cached image embedding, which is an optimisation rather than a record —
    so the same points sent twice answer the same way, and a restart changes
    nothing but the latency of the first click.

    **The first click on an asset is the slow one.** A segmenter reads the whole
    image once and then answers any number of clicks from that reading almost for
    free, which is what makes refining by adding points practical. Sending the
    accumulated points — rather than a diff — is what keeps this stateless.

    **`allowed_geometries` is bounded by the caller's schema, and chosen within
    it.** The answer is produced in one of the kinds named or not at all: naming
    polygon gets the outline of the piece under the click, naming only box gets
    one box over every piece the mask kept, and naming neither gets no regions.
    Answering in a kind the schema would refuse would produce a suggestion that
    cannot be accepted, so every kind sent must be one a class of the schema admits. The server
    checks that against the project's schema — the active version and the version pinned by any
    batch holding the asset — rather than trusting the request: a kind no class admits is 422
    `GEOMETRY_NOT_PRODUCED`, and a project with no schema is 404 `SCHEMA_NOT_FOUND`.

    Which of them to send is the caller's decision, and it matters because **this
    route prefers the polygon whenever both are named**. A client whose user is
    holding a box tool over a class that also accepts polygons sends `["bbox"]`
    alone; sending both would answer past the tool they are holding, and nothing
    on their screen would have said so.

    **`tolerance` is the one setting, and it does not reach the model.** It is a
    distance in the asset's pixels: every point of the traced outline lies within
    it of the polygon returned. Optional, defaulting to `1.0`; refused outside
    `[0.25, 16]` rather than clamped. Closing the small gaps in a mask and
    dropping its noise specks still happen, at fixed defaults nobody asks for.

    **`parameters` says which settings apply here**, for the kind of shape this
    request will come back in. It is empty for a box class — the tolerance shapes an
    outline and a box has none — which is how a client is told to render no
    adjustments at all. It is present even when there is nothing to propose, so
    somebody who adjusted their way into an empty answer can adjust their way
    back out. A client renders what this names and works none of it out itself.

    **`contour` on each region is the outline the shape was reduced from.** It is
    what lets a client re-run the tolerance locally rather than asking again, and it
    is the *same* points this route reduced — simplification is not nested, so a
    client starting from anything else could not be held to the same answer. A
    box carries none, because there is nothing it was reduced from.

    **`label_class` asks whether the answer is already labeled.** Optional: the class an
    accepted shape would be stored as. Each region's `already_labeled` then says whether it
    restates a label of that class stored on the asset, by the rule `POST
    /jobs/{job_id}/assets/{asset_id}/proposals` applies; without it nothing is compared and the
    field is `null`. A match is a statement, never a refusal. A class the schema does not
    declare, or one that does not admit every kind in `allowed_geometries`, is 422
    `GEOMETRY_NOT_PRODUCED`. It is not sent to the model.

    **Every point must be on the asset**, positive and negative alike — `x` in
    `[0, width]` and `y` in `[0, height]`, both ends included, in the asset's own
    pixel frame. One point off the picture refuses the whole request with 422
    `PROMPT_POINT_OUT_OF_BOUNDS` rather than being dropped, because a gesture
    with a point removed is a different gesture. Nothing is clamped: a
    coordinate outside the frame is not a place on the image, and answering
    about the nearest edge instead would return a mask, and a confidence, for a
    question nobody asked. A point-cloud asset has no pixel frame to click in,
    and is refused with 422 `UNSUPPORTED_MEDIA`.

    An empty `regions` is a successful answer with nothing to propose. These
    refusals are about the request, and the caller can act on each: an unknown
    project, asset or connection is 404 — `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND`
    or `INFERENCE_CONNECTION_NOT_FOUND`; a connection whose weights are not here
    yet is 409 `INFERENCE_CONNECTION_NOT_SET_UP` and names what to do; a
    connection whose model answers words rather than places is 422
    `UNSUPPORTED_PROMPT`, as is a prompt point off the asset; an `http`
    connection whose endpoint does not answer the contract is 502
    `INFERENCE_ENDPOINT_UNAVAILABLE`.

    These failures are about this installation rather than about the request, and answer 500
    carrying the message that says which: a connection of a kind this build ships no adapter for
    is `INFERENCE_CONNECTION_NOT_RUNNABLE`, a machine without the optional local runtime is
    `LOCAL_INFERENCE_UNAVAILABLE` and carries the command that installs it, and a model that
    will not fit the device it was asked to run on is `INFERENCE_OUT_OF_MEMORY`. A machine whose
    local runtime cannot run a model answers 500 with the code naming why —
    `UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
    `INFERENCE_SECURITY_RESTRICTED`
    (an advisory, or no safetensors) — and a connection naming a device
    this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE` rather than running on the
    CPU. Each carries the platform and runtime in `detail`. None is worth resending unchanged:
    there is no state here to change, so the remedy is the one the message names — an install, a
    different device, a smaller model, or a build that ships the adapter.
    """
    prompt = PointPrompt(
        positive=tuple((point.x, point.y) for point in body.positive),
        negative=tuple((point.x, point.y) for point in body.negative),
    )
    answer = suggest(
        workspace,
        project_id=body.project_id,
        asset_id=body.asset_id,
        connection_id=body.connection_id,
        prompt=prompt,
        allowed=tuple(body.allowed_geometries),
        label_class=body.label_class,
        tolerance=body.tolerance,
    )
    labeled = answer.already_labeled
    return SuggestionOut(
        model_ref=answer.model_ref,
        confidence=answer.confidence,
        regions=[
            SuggestedRegion(
                geometry=shape.geometry,
                contour=list(shape.contour),
                already_labeled=None if labeled is None else position in labeled,
            )
            for position, shape in enumerate(answer.shapes)
        ],
        applied=AppliedParameters(tolerance=body.tolerance),
        parameters=list(answer.parameters),
    )


@beside_connections.post("/detect", responses=documented(404, 409, 502))
def detect_instances(workspace: WorkspaceDep, body: DetectRequest) -> DetectionOut:
    """Propose every instance of one class on one image, through a text-detection connection.

    The deliberate plural beside `/inference/suggest`: a point prompt is about
    one object, and this asks a `text_detect` model, in words, for all of them.
    One asset, one class, one phrase — the class's own name unless `phrase` is
    sent.

    **Nothing is written and nothing is remembered.** Accepting a candidate is a
    later, ordinary annotation write carrying `provenance: model`, this
    response's `model_ref`, and that candidate's own `confidence`.

    **A candidate is a region the class can hold.** Its label must name the
    phrase asked for, its shape must be one of `allowed_geometries` that the model
    declares, it must overlap the asset, and it must score at least
    `minimum_confidence`. Every other region is dropped and counted in
    `discarded` by reason, never relabeled or redrawn in another shape. A model
    that answers in boxes answers boxes, whatever else the class admits.

    **Order and limit.** Confidence descending, then top, then left. At most
    `limit` candidates (100); the least confident past it are counted as
    `over_limit`. Each candidate's `id` is its position, `c0` first, and means
    nothing outside this answer. Overlapping candidates are not merged: overlap
    alone does not make two answers one object.

    **`already_labeled`** lists the candidates that restate a label of the class already
    stored on the asset, by the rule `POST /jobs/{job_id}/assets/{asset_id}/proposals`
    applies. They stay in `candidates`: leave them out unless a second label is wanted.

    An empty `candidates` is a successful answer. Refusals: an unknown project, asset or
    connection is 404 — `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND` or
    `INFERENCE_CONNECTION_NOT_FOUND`; a connection whose weights or endpoint are not set up is
    409 `INFERENCE_CONNECTION_NOT_SET_UP`; a connection whose model answers places rather than
    words is 422 `UNSUPPORTED_PROMPT`; one whose model only tags whole images (`classify`) is
    422 `UNSUPPORTED_TASK`; a model that answers in no shape `allowed_geometries`
    names, a `label_class` the schema does not declare, or a shape that class does not admit
    is 422 `GEOMETRY_NOT_PRODUCED`; a project with no schema is 404
    `SCHEMA_NOT_FOUND`; a point-cloud asset is 422 `UNSUPPORTED_MEDIA`; an
    `http` endpoint that does not answer the contract is 502 `INFERENCE_ENDPOINT_UNAVAILABLE`.
    Failures about this installation answer 500 with the message that names the remedy:
    `INFERENCE_CONNECTION_NOT_RUNNABLE`, `LOCAL_INFERENCE_UNAVAILABLE` and
    `INFERENCE_OUT_OF_MEMORY`. A machine whose local runtime cannot run a model answers 500 with
    the code naming why — `UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`,
    `BROKEN_RUNTIME_DEPENDENCY` or `INFERENCE_SECURITY_RESTRICTED`
    (an advisory, or no safetensors) — and
    a connection naming a device this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE`
    rather than running on the CPU. Each carries the platform and runtime in `detail`.
    """
    text_detect_connection(workspace, body.connection_id)
    answer = detect(
        workspace,
        project_id=body.project_id,
        asset_id=body.asset_id,
        connection_id=body.connection_id,
        label_class=body.label_class,
        allowed=tuple(body.allowed_geometries),
        phrase=body.phrase,
        minimum_confidence=body.minimum_confidence,
    )
    return DetectionOut.of(answer)


@router.delete(
    "/{connection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=documented(404),
)
def delete_inference_connection(workspace: WorkspaceDep, connection_id: UUID) -> None:
    """Remove a connection. Annotations keep the model provenance they recorded.

    No ``confirm`` gate, unlike deleting a project: nothing holds a key to this
    row, because an annotation copies its model's identity at write time rather
    than pointing here. What is destroyed is a configuration.
    """
    InferenceConnectionService(workspace).delete(connection_id)
