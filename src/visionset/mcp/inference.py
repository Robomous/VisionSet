# usage: from visionset.mcp import inference
"""Model-connection tools: making a workspace auto-label-ready without a browser.

The third surface over ``InferenceConnectionService``, closing the SDK-first
parity the Inference section promised (#421): REST and the CLI already configure
connections, and an agent could not. Every tool is the CLI command's body without
the terminal — same service calls, same shared ``visionset.inference`` helpers,
same wire projection — so the three surfaces cannot disagree about what a
connection is or what "set up" means.

**``get`` folds into ``list_inference_connections``.** A workspace holds a
handful of connections, the page carries every field ``get`` would, and an agent
that just wrote one is holding the whole document already — ``get_source``'s
argument, one aggregate over.

**``download_connection_weights`` and ``check_connection_integrity`` are
synchronous, and that is ``ingest``'s pattern rather than a shortcut.** A stdio
server has no background worker; the API queues the same work because it has a
dispatcher to run it, and a tool that enqueued here would answer with a job id
nothing was ever going to claim. So the call blocks — minutes, for a large
model — and the finished connection (or the read report) comes back in the
answer. Interrupting either is safe: a connection is only marked ready once
every file is here, and a check writes nothing until every byte has been read.
Re-running a cut-off download resumes the cache rather than starting over.

**``test_inference_connection`` is one request, not a background run.** It asks
the connection's endpoint what it answers and records the declared capability,
which is what lets ``suggest`` and pre-labeling use the connection. Refused for
a local connection, which has no endpoint to ask.

**``delete_inference_connection`` is destructive posture, not cycle.** The
kernel's delete takes no ``confirm`` — what is destroyed is a configuration
rather than work, and annotations keep their model provenance because identity
is denormalized at write time — but this surface's destructive rule is about the
listing, not the blast radius: a verb that removes something irrecoverable is
absent unless the server was started with ``--allow-destructive``, and gated by
``confirm`` when it is offered, the CLI's own courtesy prompt in this surface's
idiom.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, cast

from mcp.server.mcpserver import Context
from pydantic import ConfigDict, Field, StrictBool, with_config
from typing_extensions import TypedDict

from visionset import wire
from visionset.inference import (
    CachedSnapshotSetUp,
    ask_endpoint,
    check_integrity,
    download_size,
    fetch_weights,
    read_connection,
    read_connections,
    registered,
    runtime,
    weights_cache_of,
)
from visionset.jobs import weights as weights_job
from visionset.jobs.inline import Surface, tracked_run
from visionset.kernel import ConfirmationRequired
from visionset.kernel.domain import ConnectionType, ModelOrigin, Precision
from visionset.kernel.services import (
    InferenceConnectionService,
)
from visionset.mcp._progress import Progress, reporting
from visionset.mcp._resolve import ConnectionRef
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes


@with_config(ConfigDict(extra="forbid"))
class IntegrityCounts(TypedDict):
    connection_id: str
    files_checked: int
    bytes_read: int


@with_config(ConfigDict(extra="forbid"))
class ConnectionDeleted(TypedDict):
    deleted: shapes.Connection


def create_inference_connection(
    name: Annotated[str, Field(description="Unique in this workspace, ignoring case.")],
    connection_type: Annotated[
        ConnectionType,
        Field(description="Where the model runs: `local` on this machine, `http` elsewhere."),
    ],
    model_id: Annotated[str, Field(description="Which model, at its source.")],
    model_revision: Annotated[
        str, Field(description="Pinned. A moving pointer is not a provenance.")
    ],
    device: Annotated[
        str | None,
        Field(description="Required for local. cpu, mps, cuda, or cuda:N for a second GPU."),
    ] = None,
    precision: Annotated[
        Precision | None,
        Field(description="Required for local. fp16 needs a cuda device; cpu and mps run in fp32."),
    ] = None,
    endpoint_url: Annotated[
        str | None,
        Field(
            description="Required for http. An http(s) URL, no credential in it (credential_env)."
        ),
    ] = None,
    provider_id: Annotated[
        str | None,
        Field(
            description=(
                "Which installed driver serves it, as `list_providers` names them. "
                "Omitted, the connection resolves by the model type its downloaded "
                "config declares."
            )
        ),
    ] = None,
    credential_env: Annotated[
        str | None,
        Field(
            description=(
                "HTTP only. The NAME of an environment variable holding the endpoint's "
                "credential. The value is read from the server's environment when the "
                "endpoint is spoken to and sent as a bearer token; it is never stored."
            )
        ),
    ] = None,
    origin: Annotated[
        ModelOrigin | None,
        Field(
            description=(
                "Who published the weights: huggingface, custom or robomous. Omitted, "
                "huggingface for local and custom for http. A label the caller states, "
                "not verified provenance: it admits nothing. Not editable afterwards."
            )
        ),
    ] = None,
) -> shapes.Connection:
    """Configure a connection. Nothing is downloaded and nothing is contacted.

    A `local` connection lands at `ready` when its pinned snapshot is already
    complete in the shared cache, set up offline. Otherwise it lands at
    `not_set_up` with `download_weights` among its `allowed_actions`; call
    `model_download_size` first so fetching is an informed decision, then
    `download_connection_weights` to make it `ready`.
    Refuses parameters that do not match the kind — an endpoint on a local
    connection, a device on an HTTP one — and a name already taken.
    """
    with opened_workspace() as workspace:
        created = InferenceConnectionService(workspace).create(
            name,
            connection_type=connection_type,
            model_id=model_id,
            model_revision=model_revision,
            device=device,
            precision=precision,
            endpoint_url=endpoint_url,
            provider_id=provider_id,
            credential_env=credential_env,
            origin=origin,
            set_up=CachedSnapshotSetUp(workspace),
        )
    return wire.connection(created, cache=weights_cache_of(created))


def update_inference_connection(
    connection: ConnectionRef,
    name: Annotated[str | None, Field(description="Rename it.")] = None,
    model_id: Annotated[
        str | None,
        Field(
            description="Point at another model. Only while the connection declares update_model."
        ),
    ] = None,
    model_revision: Annotated[
        str | None,
        Field(description="Move the pin. Only while the connection declares update_model."),
    ] = None,
    device: Annotated[
        str | None,
        Field(description="Local only. cpu, mps, cuda, or cuda:N for a second GPU."),
    ] = None,
    precision: Annotated[
        Precision | None,
        Field(description="Local only. fp16 needs a cuda device; cpu and mps run in fp32."),
    ] = None,
    endpoint_url: Annotated[str | None, Field(description="HTTP only.")] = None,
    provider_id: Annotated[
        str | None,
        Field(
            description=(
                "Which installed driver serves it, as `list_providers` names them. "
                "Moving the model without naming one forgets the recorded driver."
            )
        ),
    ] = None,
    credential_env: Annotated[
        str | None,
        Field(
            description=(
                "HTTP only. The NAME of the environment variable holding the endpoint's "
                "credential; the empty string clears it."
            )
        ),
    ] = None,
) -> shapes.Connection:
    """Edit a connection. Parameters you omit are left alone; the type cannot change.

    Which model it names is fixed once it is set up: a local connection may move
    its model or revision only while it is still `not_set_up` (it declares
    `update_model` then), and an http connection never can — refused with
    `INFERENCE_CONNECTION_MODEL_FIXED`. For a different model, create a new
    connection. The name, device and precision — and an endpoint's URL and
    credential variable — can always be edited.
    """
    with opened_workspace() as workspace:
        connections = InferenceConnectionService(workspace)
        edited = connections.update(
            InferenceConnectionService(workspace).resolve(connection).id,
            name=name,
            model_id=model_id,
            model_revision=model_revision,
            device=device,
            precision=precision,
            endpoint_url=endpoint_url,
            provider_id=provider_id,
            credential_env=credential_env,
        )
        reading = read_connection(workspace, edited)
    return wire.connection_reading(reading)


def list_providers() -> shapes.ProviderListing:
    """List the inference drivers installed here, and the models each offers by name.

    Call this before `create_inference_connection`: a `provider_id` here is the
    string that tool's `provider_id` takes, and a `curated` entry's `model_id` and
    `model_revision` are a pinned pair it accepts as given. `families` maps a model
    type onto what it can be asked for; `capability` on a curated entry is that
    family's. Curation guides and never restricts — any model id stays typeable.

    Each entry's `weights_cache` is what the shared Hugging Face cache already
    holds of its pinned revision, read offline (`available` only when every file
    is present; `unverified`, `incomplete`, `missing` or `damaged` otherwise),
    and `bytes_needed` is what a set-up would still fetch: 0 when available, null
    where unknown. Both are null where this server cannot look. Call
    `model_download_size` for the published size of any pair. An `access_note`
    and `access_url`, when present, say what must be cleared before the weights
    can be fetched. Installing a driver downloads nothing.

    `runtime` describes this machine's local inference runtime: platform, Python,
    package versions, `tier` (modern, legacy, unsupported or absent; only modern
    runs a model), devices and reasons. Each family and curated entry carries its own
    `runtime` decision — `supported`, and when false the refusal `code` and
    `reason` a local run would get. A refused model can still be used through an
    http connection, and labeling manually is always available.
    """
    return wire.provider_listing(registered().providers, runtime.listed())


def model_download_size(
    model_id: Annotated[str, Field(description="Which model, at its source.")],
    model_revision: Annotated[
        str, Field(description="Pinned. A size is a fact about one revision.")
    ],
) -> shapes.DownloadSize:
    """How big fetching that model's weights would be. Nothing is downloaded.

    The number to look at *before* calling `download_connection_weights`, read
    from the publishing hub's file listing rather than from the files. It covers
    every file in the revision, because that is what the download fetches.

    Takes a model and a revision rather than a connection, and reads no
    workspace: the moment the number is wanted is usually the moment before a
    connection exists.
    """
    return wire.download_size(download_size(model_id, model_revision))


def download_connection_weights(
    connection: ConnectionRef,
    repair: Annotated[
        StrictBool,
        Field(
            description=(
                "Re-fetch the files an integrity check finds damaged. Only an explicit true "
                "replaces files already in the shared cache."
            )
        ),
    ] = False,
    ctx: Context[Any, Any] | None = None,
) -> shapes.Connection:
    """Fetch a local connection's weights. This is the only tool that downloads a model.

    Nothing arrives on an agent's behalf: no install, no first run, and no other
    tool fetches anything. This one does, because you asked it to. It **blocks**
    until the transfer finishes — minutes for a large model, with nothing to
    poll from here — and answers with the connection, now `ready`. A client
    that sends a `progressToken` gets progress notifications in bytes, with the
    total when the hub publishes one, at most about one a second.

    Safe to re-run: a connection is only marked ready once every file is here,
    so a cut-off call changed nothing and the retry resumes the cache rather
    than starting over. On a connection that is already `ready` it re-checks the
    snapshot is complete and fetches only what is missing.

    Weights live in the user's shared Hugging Face cache. If an integrity check
    found damaged files there, a plain call is refused with `WEIGHTS_DAMAGED`
    until they match again; `repair: true` re-reads every file, re-fetches
    exactly the ones that fail, and verifies them, touching nothing else.

    Refused when there is nothing to do: an `http` connection has no weights of
    its own. Refused with the install command when the local runtime extra is
    not installed.
    """
    with opened_workspace() as workspace, reporting(ctx) as report:
        found = InferenceConnectionService(workspace).resolve(connection)
        with tracked_run(
            Surface.MCP, weights_job.JOB_TYPE, weights_job.payload_for(found.id, repair=repair)
        ) as run:
            ready = fetch_weights(
                workspace, found.id, repair=repair, on_bytes=run.on_bytes(_bytes_to(report))
            )
            run.downloaded(ready, workspace)
    return wire.connection(ready, cache=weights_cache_of(ready))


def _bytes_to(report: Progress) -> Callable[[int, int | None], None]:
    def told(done: int, total: int | None) -> None:
        so_far = f"downloaded {done / 1e6:,.0f}"
        report(done, total, f"{so_far} of {total / 1e6:,.0f} MB" if total else f"{so_far} MB")

    return told


def check_connection_integrity(connection: ConnectionRef) -> IntegrityCounts:
    """Re-read a local connection's weights and prove they are undamaged.

    Not the same check as re-running the download. That one establishes the
    snapshot is **complete** — every file the revision names is present — and
    answers from an index without opening a file. This reads **every byte** and
    compares it against the digests the publishing hub holds, which is the only
    way to catch a file that is present and wrong. It **blocks**, in proportion
    to the model's size.

    It **removes nothing** from the shared cache. Damaged files fail with
    `WEIGHTS_DAMAGED`, record the verdict, and stand the connection down to
    `not_set_up`; the remedy is `download_connection_weights` with `repair: true`.
    Missing files fail with `WEIGHTS_INCOMPLETE`; a plain download fetches them.
    No digests to compare against fails with `WEIGHTS_UNVERIFIABLE` and changes
    nothing.

    Refused when there is nothing to read: an `http` connection has no weights
    of its own, and a local one whose weights never arrived has none yet.

    Answers the `connection_id`, `files_checked` and `bytes_read` the API's
    background job records as its result.
    """
    with opened_workspace() as workspace:
        found = InferenceConnectionService(workspace).resolve(connection)
        report = check_integrity(workspace, found.id)
    return cast(IntegrityCounts, report.result(found.id))


def test_inference_connection(connection: ConnectionRef) -> shapes.Connection:
    """Ask an http connection's endpoint what it answers, and record the answer.

    One request to the endpoint, which answers this project's contract —
    `{"model_ref": …, "capability": …}`. The declared capability becomes the
    connection's `capabilities`, which is what lets `suggest` and pre-labeling
    use it. Asking again re-asks and overwrites.

    Refused for a local connection, which has no endpoint. An endpoint that
    cannot be reached or answers outside the contract is a refusal naming it,
    and nothing is recorded.
    """
    with opened_workspace() as workspace:
        found = InferenceConnectionService(workspace).resolve(connection)
        answered = ask_endpoint(workspace, found.id)
        reading = read_connection(workspace, answered)
    return wire.connection_reading(reading)


def delete_inference_connection(
    connection: ConnectionRef,
    confirm: Annotated[
        StrictBool,
        Field(
            description=(
                "Must be true to actually delete. False returns a refusal and changes nothing."
            )
        ),
    ] = False,
) -> ConnectionDeleted:
    """Remove a connection. Annotations keep the model provenance they recorded.

    Provenance stores model identity denormalized — id and revision copied at
    write time, no reference to the connection — so nothing breaks and no label
    changes; only this configuration is removed. Cached weights stay on disk,
    shared with any other connection naming the same model.

    Called without `confirm=true` it changes nothing and tells you so. An
    unknown connection is reported as missing whether or not `confirm` was
    passed.
    """
    with opened_workspace() as workspace:
        connections = InferenceConnectionService(workspace)
        found = InferenceConnectionService(workspace).resolve(connection)
        # The kernel's delete takes no ``confirm`` — a configuration is not
        # work — so the gate is this surface's, the CLI's own prompt in the
        # idiom of a tool call. Raised rather than returned so the envelope
        # carries ``retry_with: "confirm"``.
        if not confirm:
            raise ConfirmationRequired(
                f"deleting connection {found.name!r} removes this configuration; "
                f"annotations keep their model provenance; confirm to proceed"
            )
        connections.delete(found.id)
    return {"deleted": wire.connection(found)}


# ``list``-named tools stay last, the CLI's rule for the class-body reason —
# and here simply because the listing is the fold target the docstring argues.
def get_inference_connection(connection: ConnectionRef) -> shapes.Connection:
    """Read one model connection, by name or id, as `list_inference_connections` shows it.

    Carries the same setup state, allowed actions, weights cache, latest
    download and integrity runs, and capability backfill as the listing, so
    reading one connection and reading the list never disagree.
    """
    with opened_workspace() as workspace:
        found = InferenceConnectionService(workspace).resolve(connection)
        reading = read_connection(workspace, found)
    return wire.connection_reading(reading)


def list_inference_connections() -> shapes.Page[shapes.Connection]:
    """List this workspace's model connections, oldest first.

    A connection is one configured place a model can be asked to predict; the
    interactive `suggest` capability and batch pre-labeling both run against
    one. `setup_state` says whether it is usable — `ready`, or `not_set_up`
    while a local connection's weights are not downloaded — and
    `allowed_actions` is what may be done to it next. `download` and
    `integrity_check` carry the most recent background run the server's worker
    did for it, when there is one; null otherwise.

    `weights_cache` is what the shared Hugging Face cache holds of a local
    connection's pinned snapshot now, read without a network: `available`,
    `unverified`, `incomplete`, `missing` or `damaged`. A `ready` connection
    whose cache is not `available` is set up again with
    `download_connection_weights` (with `repair` where it is `damaged`).

    A `ready` local connection that never recorded what kind of model it holds
    is asked once, from its config already on disk, so its `capabilities` match
    what the API lists.

    Takes no project: connections are workspace infrastructure, shared by every
    project.
    """
    with opened_workspace() as workspace:
        readings = read_connections(workspace, InferenceConnectionService(workspace).list())
    return wire.page([wire.connection_reading(one) for one in readings])
