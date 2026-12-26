# usage: from visionset.server.inference_models import ConnectionOut, ProviderPage
"""The inference wire: providers, connections, suggestions, detections and the runtime.

Beside ``models.py`` rather than in it, so the inference contract can grow on
its own. Same rules as there: one short sentence per class docstring, because it
ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    MAXIMUM_CANDIDATES,
    ConnectionReading,
    Detection,
    ValidatedPipeline,
    curated_cache_of,
    legacy_capability,
    offers_for,
)
from visionset.inference.runtime import RuntimeDecision, RuntimeProfile, catalog_decision
from visionset.kernel.domain import (
    DEFAULT_TOLERANCE,
    MAXIMUM_TOLERANCE,
    MINIMUM_TOLERANCE,
    BackgroundJobState,
    ComponentRole,
    ConnectionAction,
    ConnectionSetupState,
    ConnectionType,
    CuratedModel,
    DownloadSize,
    Geometry,
    GeometryType,
    InferenceConnection,
    IntegrityCheck,
    ModelCapability,
    ModelOrigin,
    Precision,
    ServedCapability,
    SuggestParameter,
    WeightDownload,
    WeightsAvailability,
    WeightsCache,
    connection_actions,
    shapes_of,
)
from visionset.kernel.ports import Provider
from visionset.server.page import Page


class RuntimeDecisionOut(BaseModel):
    """Whether a model may run on this machine's local runtime, and if not why."""

    supported: bool
    #: The code a local run would be refused with, or `null` when supported.
    #: Branch on this, never on `reason`.
    code: str | None
    #: The refusal's own sentence, naming the platform and the alternatives.
    reason: str | None

    @classmethod
    def of(cls, decision: RuntimeDecision) -> Self:
        return cls(supported=decision.supported, code=decision.code, reason=decision.reason)


class RuntimeReasonOut(BaseModel):
    """Why the runtime is in its tier: a refusal code and its sentence."""

    code: str
    message: str


class DeviceOut(BaseModel):
    """A device the runtime reported."""

    id: str
    kind: str
    #: CUDA's logical index.
    index: int | None
    name: str | None
    memory_bytes: int | None
    #: The GPU's UUID, as `nvidia-smi -L` prints it.
    uuid: str | None


class DeviceProbeOut(BaseModel):
    """`status`: `not_probed`, `probed`, `no_accelerator`, `runtime_not_installed`,
    `unsupported_platform` or `probe_failed`. A listing never probes."""

    status: str
    cuda_visible_devices: str | None
    devices: list[DeviceOut]


class RuntimeProfileOut(BaseModel):
    """This machine's local inference runtime.

    `tier` is `modern`, `legacy`, `unsupported` or `absent`, read from installed
    package metadata without loading the runtime; only `modern` runs a model, and
    `reasons` says why any other tier does not. `devices` is what a local
    connection may name here, or `null` until a local run in this process has
    probed them: a listing never loads the runtime to find out.
    """

    tier: str
    #: The operating system, lower case: `linux`, `darwin` or `windows`.
    platform: str
    #: The interpreter's architecture, e.g. `x86_64` or `arm64`.
    architecture: str
    #: The platform as a person names it, e.g. `macOS Intel (x86_64)`.
    platform_label: str
    python: str
    implementation: str
    #: Installed version of each runtime package, `null` when absent.
    versions: dict[str, str | None]
    devices: list[str] | None
    device_probe: DeviceProbeOut
    reasons: list[RuntimeReasonOut]

    @classmethod
    def of(cls, profile: RuntimeProfile) -> Self:
        return cls(
            tier=profile.tier,
            platform=profile.system,
            architecture=profile.machine,
            platform_label=profile.label,
            python=profile.python_version,
            implementation=profile.implementation,
            versions=dict(profile.versions),
            devices=None if profile.enumerated is None else list(profile.enumerated),
            device_probe=DeviceProbeOut(
                status=profile.probe,
                cuda_visible_devices=profile.cuda_visible_devices,
                devices=[
                    DeviceOut(
                        id=one.id,
                        kind=one.kind,
                        index=one.index,
                        name=one.name,
                        memory_bytes=one.memory_bytes,
                        uuid=one.uuid,
                    )
                    for one in profile.device_details
                ],
            ),
            reasons=[
                RuntimeReasonOut(code=one.code, message=one.message) for one in profile.reasons
            ],
        )


def decided(
    provider_id: str,
    family: str,
    profile: RuntimeProfile,
    capability: str,
    model_id: str | None = None,
    revision: str | None = None,
) -> RuntimeDecisionOut:
    """The listing's decision for one family or curated checkpoint."""
    return RuntimeDecisionOut.of(
        catalog_decision(
            provider_id,
            family,
            profile=profile,
            capability=capability,
            model_id=model_id,
            revision=revision,
        )
    )


# --- inference providers ------------------------------------------------------


class OfferOut(BaseModel):
    """One question a model answers: a task, the prompt it is asked with, its shapes.

    Indivisible: a model offering boxes for words and masks for a point does not
    answer boxes for a point, so a client filters on offers whole and never pairs
    a task from one with a prompt or a shape from another.
    """

    #: A `Task` member, and a `ModelCapability` member below. Strings rather than
    #: the enums, on `CuratedModelOut.capability`'s reasoning: both vocabularies are
    #: published open where they appear as lists, and a scalar a client switches
    #: on cannot carry that promise.
    task: str
    prompt: str
    #: Sorted by value.
    produces: list[GeometryType]
    #: The input it reads. `image` is the only one today.
    modality: str

    @classmethod
    def of(cls, offer: ServedCapability) -> Self:
        return cls(
            task=offer.task.value,
            prompt=offer.prompt.value,
            produces=sorted(offer.produces, key=lambda shape: shape.value),
            modality=offer.modality,
        )

    @classmethod
    def all_of(cls, offers: tuple[ServedCapability, ...]) -> list[Self]:
        return [cls.of(offer) for offer in offers]


# Discoverable rather than documented, for the reason ``FormatOut`` carries: what
# is installed is a property of this deployment, and a distribution registering
# into the ``visionset.providers`` entry-point group adds a row here and no line
# to any contract.
class AdmissionOut(BaseModel):
    """What the project has decided about one checkpoint revision, and why."""

    #: `admitted`, `pending`, `denied` or `unreviewed`. A string, so a state a
    #: newer server adds does not cost an older client the whole listing.
    state: str
    reason: str | None


class WeightsCacheOut(BaseModel):
    """What the shared Hugging Face cache holds of one pinned snapshot, read offline."""

    status: WeightsAvailability
    files_expected: int | None
    files_missing: int
    files_damaged: int
    bytes_cached: int
    bytes_total: int | None

    @classmethod
    def of(cls, cache: WeightsCache) -> Self:
        return cls(
            status=cache.status,
            files_expected=cache.files_expected,
            files_missing=cache.files_missing,
            files_damaged=cache.files_damaged,
            bytes_cached=cache.bytes_cached,
            bytes_total=cache.bytes_total,
        )


class CuratedModelOut(BaseModel):
    """A checkpoint a driver offers by name, and what it can be asked for."""

    #: Which driver offers this entry — the same string as the enclosing
    #: `ProviderOut.provider_id`, repeated on the entry itself.
    #:
    #: Repeated rather than left to be read from the parent because the entries
    #: are what a form works in: a catalog is flattened across drivers into one
    #: list of offers, and an entry that could not say who offered it would have
    #: to be traced back to its provider by every caller that needs to record the
    #: answer.
    provider_id: str
    model_id: str
    #: A commit, never a branch. A moving pointer is not a provenance, and the
    #: hint beside it would describe whatever the branch pointed at last week.
    model_revision: str
    #: The ``model_type`` this checkpoint's config declares.
    family: str
    #: What :attr:`family` can be asked for, resolved through the declaring
    #: driver. A string rather than the enum: the vocabulary is published open
    #: exactly where it appears as a list — ``ConnectionOut.capabilities`` — where
    #: a member an older client never compiled against is safe to filter out.
    #: This is a scalar field, where the same client would switch on it instead,
    #: and an open marker on a switched-on field would be a promise the shape
    #: does not support.
    capability: str
    #: One line on what this entry is. Neither the size nor the access
    #: requirement: both are rendered beside it, and the size is read live.
    hint: str
    #: What must be cleared before this can be fetched, and where. Both or
    #: neither — either half alone is a requirement a form cannot finish stating
    #: before it offers the download. Required and nullable, like every other
    #: field here: absent and null would be two spellings of one answer, and a
    #: client would have to handle both.
    access_note: str | None
    access_url: str | None
    #: Whether this checkpoint can run on this machine's local runtime. A refused
    #: entry stays offered: an http connection or manual labeling still works.
    runtime: RuntimeDecisionOut
    #: Whether this revision may be offered: a verdict beside the runtime decision,
    #: never folded into whether the model answers a question.
    admission: AdmissionOut
    #: What the shared cache on this machine holds of this pinned revision, read
    #: offline on every listing, the same reading `ConnectionOut.weights_cache`
    #: carries. Null where the server cannot look: no local runtime, or a driver
    #: whose weights source does not report its cache.
    weights_cache: WeightsCacheOut | None
    #: Bytes a set-up would still fetch: 0 when `available`, null where local
    #: evidence cannot say (`unverified`, `damaged`, or no reading at all).
    bytes_needed: int | None

    @classmethod
    def of(
        cls,
        entry: CuratedModel,
        capability: str,
        provider_id: str,
        profile: RuntimeProfile,
        cache: WeightsCache | None = None,
    ) -> Self:
        return cls(
            weights_cache=None if cache is None else WeightsCacheOut.of(cache),
            bytes_needed=None if cache is None else cache.bytes_needed,
            provider_id=provider_id,
            model_id=entry.model_id,
            model_revision=entry.model_revision,
            family=entry.family,
            capability=capability,
            hint=entry.hint,
            access_note=entry.access_note,
            access_url=entry.access_url,
            runtime=decided(
                provider_id, entry.family, profile, capability, entry.model_id, entry.model_revision
            ),
            admission=AdmissionOut(
                state=entry.admission.state.value, reason=entry.admission.reason
            ),
        )


class ProviderOut(BaseModel):
    """An installed inference driver: what it serves, and what it offers by name."""

    #: What the driver calls itself, distinct from its entry-point name.
    provider_id: str
    #: What each family can be asked for, as the string it is: this is a scalar
    #: position, and the vocabulary itself is published where it appears as a
    #: list, on ``ConnectionOut.capabilities``. Sorted, because a mapping has no
    #: order and a wire shape must: two calls to one build have to agree.
    families: dict[str, str]
    #: Per family, whether a model of that family can run on this machine's
    #: local runtime. Always supported for a remote driver.
    runtime: dict[str, RuntimeDecisionOut]
    #: Per family, every question it answers. `families` names one prompt per
    #: family, which is the whole answer for a family with one; this is the whole
    #: answer for every family, and the one to filter on.
    offers: dict[str, list[OfferOut]] = Field(default_factory=dict)
    #: The checkpoints offered by name, in the order the driver declared them.
    #: Not sorted, and that is the point — a ladder's rungs run from the one that
    #: fits a laptop to the one that wants a GPU, and alphabetising them would be
    #: a second opinion about which to read first.
    curated: list[CuratedModelOut]

    @classmethod
    def of(cls, provider: Provider, profile: RuntimeProfile) -> Self:
        return cls(
            provider_id=provider.provider_id,
            families={
                family: legacy_capability(declared).value
                for family, declared in sorted(provider.families.items())
            },
            runtime={
                family: decided(
                    provider.provider_id, family, profile, legacy_capability(declared).value
                )
                for family, declared in sorted(provider.families.items())
            },
            offers={
                family: OfferOut.all_of(declared.offers)
                for family, declared in sorted(provider.families.items())
            },
            # An entry naming a family its own driver does not serve has no
            # capability to publish, and one such entry must not cost a reader
            # the whole listing. The conformance suite is what refuses it at the
            # source; this is what keeps a third party's mistake local to itself.
            curated=[
                CuratedModelOut.of(
                    entry,
                    legacy_capability(provider.families[entry.family]).value,
                    provider.provider_id,
                    profile,
                    curated_cache_of(provider, entry),
                )
                for entry in provider.curated
                if entry.family in provider.families
            ],
        )


class ProviderPage(Page[ProviderOut]):
    """A page of installed inference drivers, and this machine's local runtime."""

    runtime: RuntimeProfileOut


# --- inference connections ----------------------------------------------------


class WeightDownloadOut(BaseModel):
    """A connection's weight transfer: which job, how far it has got, how it ended.

    Present whenever a download has ever been asked for on this connection, and
    describing the most recent one. It is how a client shows a transfer it did not
    itself start: a download outlives the request that launched it and the page
    that asked, so a reload, a second tab or another machine all read the same
    progress from here rather than from a job id somebody happened to keep.

    Polling this — through the connection or through
    `GET /background-jobs/{job_id}` — never affects the run. The job is dispatched
    to a worker process the server owns; no client disconnect cancels or pauses
    it, and closing the browser during a download is not a way to stop one.

    **It is not a setup state.** `setup_state` says whether the weights are
    *here*; this says whether something is currently fetching them. The two are
    separate on purpose: a connection is `ready` only once a snapshot is complete,
    so there is no moment at which one is half set up.
    """

    job_id: UUID
    state: BackgroundJobState
    #: Bytes this run has transferred. Monotonic, and never above `bytes_total`.
    bytes_done: int
    #: The bytes this run has to transfer, `0` on a cache hit, or `null` where
    #: the size could not be read. Null is a real answer and not a failure: the
    #: size is read from the publishing hub's file listing, which can fail while
    #: the transfer itself runs perfectly — so it means *render this bar as
    #: indeterminate*, never *something is wrong*.
    bytes_total: int | None
    #: Why it failed, in the handler's own sentence. `null` unless `state` is
    #: `failed`.
    error: str | None
    #: The stable code of `error`, or `null` where the failure was not a
    #: declared error. Branch on this, never on the sentence.
    error_code: str | None

    @classmethod
    def of(cls, download: WeightDownload) -> Self:
        return cls(
            job_id=download.job_id,
            state=download.state,
            bytes_done=download.bytes_done,
            bytes_total=download.bytes_total,
            error=download.error,
            error_code=download.error_code,
        )


class IntegrityCheckOut(BaseModel):
    """A connection's snapshot re-read: which job, how far, and how it ended.

    `WeightDownloadOut`'s sibling over the same files, and present on the same
    terms: whenever a check has ever been asked for on this connection, describing
    the most recent one. It is how a client shows a run it did not itself start —
    a reload, a second tab, another machine, or `visionset inference
    check-integrity` in a terminal — rather than a job id somebody happened to
    keep.

    Polling it never affects the run. The job is dispatched to a worker process
    the server owns; no client disconnect cancels or pauses it.

    **Files, where a download counts bytes.** A check owns its loop and knows how
    many files the revision names before it opens the first one, so it reports
    what it actually counts. Neither borrows the other's name.

    **The verdict is not here.** A pass leaves `setup_state` at `ready`; a failure
    has already recorded its verdict and stood the connection down by the time
    `state` says `failed`. So what a reader acts on is the connection's own state
    and the actions it now declares, and what this adds is the sentence saying
    why.
    """

    job_id: UUID
    state: BackgroundJobState
    #: Files re-read and compared so far.
    files_read: int
    #: How many the revision names, or `null` before the run has read the hub's
    #: listing. A check learns its total almost immediately, so the null window is
    #: the moment between the job being claimed and the first digest arriving.
    files_total: int | None
    #: Why it failed, in the handler's own sentence. `null` unless `state` is
    #: `failed`. A check never removes anything from the shared cache; one with no
    #: digests to compare against fails here and changes nothing at all.
    error: str | None
    #: The stable code of `error`, or `null` where the failure was not a
    #: declared error. Branch on this, never on the sentence.
    error_code: str | None

    @classmethod
    def of(cls, check: IntegrityCheck) -> Self:
        return cls(
            job_id=check.job_id,
            state=check.state,
            files_read=check.files_read,
            files_total=check.files_total,
            error=check.error,
            error_code=check.error_code,
        )


class ConnectionOut(BaseModel):
    """One configured place a model can be asked to predict."""

    id: UUID
    name: str
    connection_type: ConnectionType
    model_id: str
    model_revision: str
    #: Two closed vocabularies published two ways, because one of them has a
    #: member that is not a fixed word: ``cuda:N`` addresses the second GPU on a
    #: machine that has one, so ``device`` travels as a string the kernel refuses
    #: when it is outside ``DEVICE_PATTERN``, while ``precision`` is an enum a
    #: client can enumerate. Which precisions a device honours is the kernel's
    #: cross-field rule, not a shape either type can carry.
    device: str | None
    precision: Precision | None
    endpoint_url: str | None
    setup_state: ConnectionSetupState
    #: Which installed driver serves this connection, or null where none was
    #: recorded — a connection created against a model no catalog offered, or a
    #: row written before connections named one. Null is not a failure: such a
    #: connection resolves by the model type its config declares, which is how
    #: every connection resolved before this field existed.
    #:
    #: The `provider_id` a driver calls itself by, matching `ProviderOut`.
    #: Whether that driver is installed *here* is a fact about this
    #: installation, so a client is told what the row says rather than whether
    #: it will run — the refusal, if there is one, arrives when something asks
    #: it to predict.
    provider_id: str | None
    #: `http` only. The **name** of the environment variable holding the
    #: credential this connection's endpoint wants, or null where the endpoint
    #: wants none. The secret itself is never stored and never published: the
    #: server reads the variable from its own environment each time it speaks to
    #: the endpoint, and sends the value as `Authorization: Bearer <value>`.
    credential_env: str | None
    #: Where this connection's weights come from — who published them, not who
    #: runs them: `huggingface` for a hub checkpoint, curated or typed by hand;
    #: `custom` for the user's own, an endpoint they stood up included;
    #: `robomous` for a model from the Robomous registry. Closed: a caller
    #: states it on creation, and the set grows only with a release.
    origin: ModelOrigin
    allowed_actions: list[ConnectionAction]
    #: What this connection's model can be asked for, and empty where nothing is
    #: known yet: a connection whose weights have never been fetched, one whose
    #: config declared no model type, one of a type this build cannot run, and an
    #: ``http`` connection — which declares nothing until the remote contract
    #: says how an endpoint states what it can do.
    #:
    #: **Not the same question as ``allowed_actions``, and both are needed.** An
    #: action is something to do *to* this connection and is decided by its state;
    #: a capability is what its model answers and is decided by the weights. A
    #: client offering a tool wants a connection that is ``ready`` **and**
    #: declares the capability the tool needs — being ready says the files are
    #: here, not that they are the right kind of model.
    #:
    #: Empty is not a refusal to act on. It says only that this connection cannot
    #: be relied on for a particular tool; the server still judges every request
    #: on its own.
    capabilities: list[ModelCapability]
    #: The shapes this connection's model answers in — the geometries a
    #: pre-label run against it can write, sorted by value. Empty exactly when
    #: `capabilities` is: a connection nobody has read declares no shape, and
    #: neither does one of a family this build cannot run.
    #:
    #: Per connection and without a batch in hand, which is what a catalogue
    #: card or a driver selector needs; the batch-scoped pre-label plan reports
    #: the same set narrowed to what one schema can take.
    produces: list[GeometryType]
    #: Every question this connection's model answers, each whole. `capabilities`
    #: and `produces` are this list read one axis at a time; a client deciding
    #: whether a model fits a task filters these and never pairs the two lists.
    #: Empty exactly when they are.
    offers: list[OfferOut] = Field(default_factory=list)
    #: The most recent weight download asked for on this connection, or `null`
    #: where none ever was.
    #:
    #: **This is what makes a transfer observable from anywhere**, and it is why
    #: it hangs off the connection rather than being something a client keeps: a
    #: download runs in a worker the server owns and outlives the request that
    #: started it, so the only way a fresh page can show one is for the resource
    #: it lists to say so. A client that remembered a job id would lose the
    #: download to the first navigation.
    #:
    #: The *latest* rather than only a live one, because both questions get asked:
    #: *is something running now* and *what happened last time*. Dropping it the
    #: moment it settles would leave a connection that failed while nobody was
    #: watching sitting at `not_set_up` with nothing saying why.
    download: WeightDownloadOut | None
    #: The most recent integrity check asked for on this connection, or `null`
    #: where none ever was. Carried for `download`'s reason and read the same way:
    #: a run outlives the request that started it, so a client that remembered a
    #: job id would lose it to the first navigation.
    integrity_check: IntegrityCheckOut | None
    #: Whether the weights are usable from the shared cache now; a `ready` row
    #: that is not `available` is set up again. Null where nobody here can look.
    weights_cache: WeightsCacheOut | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(
        cls,
        connection: InferenceConnection,
        *,
        download: WeightDownload | None = None,
        integrity_check: IntegrityCheck | None = None,
        weights_cache: WeightsCache | None = None,
    ) -> Self:
        offered = offers_for(connection)
        return cls(
            id=connection.id,
            name=connection.name,
            connection_type=connection.connection_type,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            device=connection.device,
            precision=connection.precision,
            endpoint_url=connection.endpoint_url,
            setup_state=connection.setup_state,
            provider_id=connection.provider_id,
            credential_env=connection.credential_env,
            origin=connection.origin,
            allowed_actions=connection_actions(
                connection.setup_state, connection_type=connection.connection_type
            ),
            capabilities=list(dict.fromkeys(offer.prompt for offer in offered)),
            produces=sorted(shapes_of(offered), key=lambda shape: shape.value),
            offers=OfferOut.all_of(offered),
            download=None if download is None else WeightDownloadOut.of(download),
            integrity_check=(
                None if integrity_check is None else IntegrityCheckOut.of(integrity_check)
            ),
            weights_cache=None if weights_cache is None else WeightsCacheOut.of(weights_cache),
            created_at=connection.created_at,
            updated_at=connection.updated_at,
        )

    @classmethod
    def read(cls, reading: ConnectionReading) -> Self:
        return cls.of(
            reading.connection,
            download=reading.download,
            integrity_check=reading.integrity_check,
            weights_cache=reading.weights_cache,
        )


class ConnectionPage(Page[ConnectionOut]):
    """A page of inference connections."""


class ConnectionCreate(BaseModel):
    """What a caller supplies to configure a connection.

    ``setup_state`` is absent on purpose: it is derived from the kind by the
    service, because it says what the kind still needs rather than what the
    caller wants. Accepting it would let a client declare weights present that
    were never fetched, so supplying it is refused along with any other field
    this shape does not declare.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    connection_type: ConnectionType
    model_id: str
    model_revision: str
    device: str | None = None
    precision: Precision | None = None
    endpoint_url: str | None = None
    #: Which installed driver should serve this connection. Optional, and
    #: normally the `provider_id` of the `ProviderOut` whose catalog offered the
    #: model being named — a form that picked an entry already knows it.
    #:
    #: Omitting it is legitimate and means nothing is recorded: the connection
    #: resolves by the model type its downloaded config declares. Naming one is
    #: what lets a driver whose weights come from somewhere other than the
    #: default hub be asked to fetch them, and what lets a connection with no
    #: weights on this machine say who answers for it at all.
    #:
    #: Not checked against what is installed. A name nothing here provides is
    #: recorded as given and refused when something tries to run it, which is the
    #: same treatment a model id pointing at nothing gets.
    provider_id: str | None = None
    #: `http` only. The name of an environment variable — letters, digits and
    #: underscores, not starting with a digit — whose value is the credential the
    #: endpoint wants. **The secret itself is not sent here and is never
    #: stored**: set the variable where VisionSet runs, and the server reads it
    #: from its own environment each time it speaks to the endpoint, sending it
    #: as `Authorization: Bearer <value>`. A variable the server cannot find when
    #: it is needed is refused then, naming the variable.
    credential_env: str | None = None
    #: Where the weights come from. Omitted means what the kind implies —
    #: `huggingface` for `local`, `custom` for `http` — and a caller that knows
    #: better states it. Not editable afterwards: it is a fact about the
    #: weights, and the weights are what a connection is. A label the caller
    #: states, not verified provenance: no admission, compatibility or runtime
    #: decision reads it.
    origin: ModelOrigin | None = None


class ConnectionUpdate(BaseModel):
    """A partial edit. Every field omitted or null means *leave this alone*.

    ``connection_type`` is absent because the kind is not editable — see
    ``InferenceConnectionService.update``. A field cannot be *cleared* through
    this shape, which is the honest consequence of null meaning "unchanged": the
    parameters that could be cleared are exactly the ones the kind requires, so
    clearing one would produce a row the domain refuses anyway. The one
    exception is ``credential_env``, the one optional parameter a person removes
    as readily as sets: the empty string clears it.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    model_id: str | None = None
    model_revision: str | None = None
    device: str | None = None
    precision: Precision | None = None
    endpoint_url: str | None = None
    #: Which installed driver should serve this connection from now on.
    #:
    #: **Moving the model reference clears this on its own**, because the driver
    #: recorded was recorded for the model the row used to name. Supplying one in
    #: the same edit is how a re-pin from one offered checkpoint to another
    #: carries the new owner across — that answer is newer than the rule that
    #: clears it.
    provider_id: str | None = None
    #: `http` only. The name of the environment variable holding the endpoint's
    #: credential — see `ConnectionCreate.credential_env`. Null leaves it alone;
    #: **the empty string clears it**, so an endpoint that stops wanting a
    #: credential can be told so.
    credential_env: str | None = None


class DownloadSizeOut(BaseModel):
    """What fetching a model's weights would cost, before anybody fetches them.

    Answered from the publishing hub's file listing, so asking costs a metadata
    request and never a download. The pair is echoed back for ``SuggestionOut``'s
    reason: a form that had to remember which model it asked about would be
    keeping a second copy of something the response can simply state.
    """

    model_id: str
    model_revision: str
    #: Every file in the revision, because the download fetches every file in the
    #: revision. Bytes rather than a formatted string: how to say "2.3 GB" is a
    #: question about a locale and a screen width, and neither is the server's.
    total_bytes: int
    file_count: int
    #: Already in the shared cache.
    cached_bytes: int
    #: What a download would transfer.
    needed_bytes: int

    @classmethod
    def of(cls, size: DownloadSize) -> Self:
        return cls(
            model_id=size.model_id,
            model_revision=size.model_revision,
            total_bytes=size.total_bytes,
            file_count=size.file_count,
            cached_bytes=size.cached_bytes,
            needed_bytes=size.needed_bytes,
        )


class SuggestPoint(BaseModel):
    """One click, in the asset's own pixel coordinates.

    An object rather than a two-element array because a JSON ``[x, y]`` is a
    shape a generated client types as ``number[]`` and a reader has to guess the
    order of. The domain's own tuples are fine — Python has positional meaning —
    but the wire is read by people.

    Must be on the asset: `x` in `[0, width]` and `y` in `[0, height]`, both
    ends included. The bounds cannot be stated as field constraints, because
    they belong to the asset the request names rather than to the point, so a
    coordinate off the picture is refused by the route with
    `PROMPT_POINT_OUT_OF_BOUNDS` rather than by this schema.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: float
    y: float


class SuggestRequest(BaseModel):
    """Where somebody clicked, on what, through which connection.

    Everything travels in the body rather than in the path: the call names an
    asset *and* a connection, and neither owns the other. Putting one in the path
    would make it look like the parent of the request, which is how a URL is
    read.
    """

    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    asset_id: UUID
    connection_id: UUID
    #: At least one point that says *this*. A gesture with only negative points
    #: is not a refinement of anything.
    positive: list[SuggestPoint] = Field(min_length=1)
    #: Points that say *not that* — how somebody carves a hole out of an
    #: over-eager first answer without starting the gesture over.
    negative: list[SuggestPoint] = Field(default_factory=list)
    #: The geometry kinds this request will accept. The server produces one of
    #: these or nothing at all; it never answers in a kind the schema would go on
    #: to refuse. Sent by the caller because the class is the caller's state —
    #: the server would otherwise be guessing which class a click was meant for.
    #:
    #: Every kind here must be one the active class admits, but the caller need
    #: not name all of them: where a class accepts both a box and a polygon, the
    #: server prefers the polygon, so a caller holding a box tool narrows this to
    #: `["bbox"]` rather than letting the preference decide against it.
    allowed_geometries: list[GeometryType] = Field(min_length=1)
    #: How closely the outline follows the mask, in the asset's own pixels: every
    #: point of the traced outline lies within this distance of the polygon.
    #: Omitted means `1.0`. Refused outside `[0.25, 16]`, never clamped.
    tolerance: float = Field(default=DEFAULT_TOLERANCE, ge=MINIMUM_TOLERANCE, le=MAXIMUM_TOLERANCE)
    #: The schema class an accepted shape would be written as. Never sent to the model:
    #: it is what each region is compared with the asset's stored labels as. Omitted
    #: compares nothing. `allowed_geometries` must then be kinds this class admits.
    label_class: str | None = Field(default=None, min_length=1)


class SuggestedRegion(BaseModel):
    """One proposed shape, and the contour it was reduced from."""

    geometry: Geometry
    #: The outline the shape was reduced from, in the asset's own pixels — what
    #: lets a client re-run the tolerance locally instead of asking again. Already
    #: reduced once at the quarter-pixel floor, which is what makes the client's
    #: answer and the server's provably the same: simplification is not nested,
    #: so both have to start from identical points.
    #: Empty for a box, which is an extent rather than something reduced from
    #: anything.
    #:
    #: Required rather than defaulted: it is on every answer, and a field a
    #: client has to check for is one it will eventually forget to check for.
    contour: list[tuple[float, float]]
    #: Whether this shape restates a label of `label_class` already stored on the
    #: asset, by the rule a proposal set's `already_labeled` follows. A statement and
    #: not a refusal: it can still be stored. `null` when no `label_class` was sent.
    already_labeled: bool | None = None


class AppliedParameters(BaseModel):
    """The parameter values this answer was actually produced with."""

    tolerance: float


class SuggestionOut(BaseModel):
    """What the model proposes, or an honest nothing.

    `regions` is empty when there is no suggestion, and that is an ordinary
    answer rather than an error: a click can land on sky, the model can be less
    sure than the caller asked for, the shape found can be one this class cannot
    hold, and the tolerance as set can leave nothing. A 404 or a 409 for any of
    those would be telling the caller they did something wrong when they did not.

    `model_ref` is echoed on every answer, including the empty one, because it
    is what an accepted suggestion has to carry into its annotation — and a
    caller that had to remember which connection it asked would be keeping a
    second copy of something the response can simply state. `confidence` is the
    same: one number for the answer, because the model scored one mask and the
    pieces cut out of it are that same claim seen in parts.

    `parameters` names which settings have any effect on the kind of shape this
    request will come back in, so a client renders exactly those and works none
    of it out for itself. It is empty for a box class, which is how a client is
    told to render no adjustments at all. It is present on an empty answer too,
    which is what lets somebody who adjusted their way into nothing adjust their
    way back out.
    """

    model_ref: str
    confidence: float = Field(ge=0.0, le=1.0)
    regions: list[SuggestedRegion]
    applied: AppliedParameters
    parameters: list[SuggestParameter]


class DetectRequest(BaseModel):
    """Find every instance of one class on one image, through which connection.

    Shaped like `SuggestRequest`, and for its reason everything is in the body.
    """

    model_config = ConfigDict(extra="forbid")

    project_id: UUID
    asset_id: UUID
    connection_id: UUID
    #: The schema class every candidate is proposed as. One class per request.
    label_class: str = Field(min_length=1)
    #: The geometry kinds that class admits, as the caller holds them. Candidates
    #: come back only in those of them the model declares.
    allowed_geometries: list[GeometryType] = Field(min_length=1)
    #: What the model is asked for. Omitted means the class's own name, the
    #: phrase a pre-label run asks that class under.
    phrase: str | None = Field(default=None, min_length=1, max_length=200)
    #: Regions scored below this are not proposed. Omitted means the pre-label
    #: default, because both read the same detector score.
    minimum_confidence: float = Field(default=DEFAULT_MINIMUM_CONFIDENCE, ge=0.0, le=1.0)


class DetectedCandidate(BaseModel):
    """One instance the model found, as the class it would be written as.

    Carries no `contour`: a detection is not reduced from an outline, so there
    is nothing to re-simplify.
    """

    #: Positional in this answer's order, `c0` first. Means nothing outside it.
    id: str
    #: The class it would be written as — the one the request named.
    label_class: str
    #: What the model answered with, as it said it.
    label: str
    geometry: Geometry
    #: The model's own score for this candidate, never shared with another.
    confidence: float = Field(ge=0.0, le=1.0)


class DetectionDiscardsOut(BaseModel):
    """Regions the model answered with that are not among the candidates, by why."""

    #: The label named no phrase that was asked for.
    unmapped_label: int
    #: The shape is not one the class admits and the model declares.
    incompatible_geometry: int
    #: The geometry has no overlap with the asset.
    out_of_bounds: int
    #: Scored below `minimum_confidence`.
    below_minimum_confidence: int
    #: Past the `limit`; the least confident are the ones cut.
    over_limit: int


class DetectionOut(BaseModel):
    """What the model found, or an honest nothing. Nothing is written.

    `candidates` is ordered by confidence, highest first, then by the top and
    the left of each geometry. Empty is an ordinary answer. Overlapping
    candidates are not merged.
    """

    model_ref: str
    #: The phrase the model was actually asked.
    phrase: str
    candidates: list[DetectedCandidate]
    discarded: DetectionDiscardsOut
    #: The most candidates one answer carries.
    limit: int
    #: The ids of the candidates that restate a label of the class already stored on
    #: the asset. They stay in `candidates`, and storing one adds a second label.
    already_labeled: list[str]

    @classmethod
    def of(cls, detection: Detection) -> DetectionOut:
        discarded = detection.discarded
        return cls(
            model_ref=detection.model_ref,
            phrase=detection.phrase,
            candidates=[
                DetectedCandidate(
                    id=candidate.id,
                    label_class=candidate.label_class,
                    label=candidate.label,
                    geometry=candidate.geometry,
                    confidence=candidate.confidence,
                )
                for candidate in detection.candidates
            ],
            discarded=DetectionDiscardsOut(
                unmapped_label=discarded.unmapped_label,
                incompatible_geometry=discarded.incompatible_geometry,
                out_of_bounds=discarded.out_of_bounds,
                below_minimum_confidence=discarded.below_minimum_confidence,
                over_limit=discarded.over_limit,
            ),
            limit=MAXIMUM_CANDIDATES,
            already_labeled=list(detection.already_labeled),
        )


class PipelineValidateRequest(BaseModel):
    """A pipeline specification to check, and the prompt kind its detector would be asked with."""

    model_config = ConfigDict(extra="forbid")

    #: Anything that is not a specification is 422 `INVALID_PIPELINE`, as on propose.
    pipeline: Any
    #: `ProposalRequest.prompt`.
    prompt: str | None = None


class PipelineStageOut(BaseModel):
    """One stage, and what its connection runs now."""

    id: str
    role: ComponentRole
    connection_id: UUID
    model_id: str
    model_revision: str


class PipelineValidationOut(BaseModel):
    """A pipeline every check passed. Its id is the SHA-256 of the canonical specification."""

    pipeline_id: str
    #: The prompt kind the detector is asked with, a `ModelCapability` member.
    prompt: str
    #: The shapes the pipeline writes.
    produces: list[GeometryType]
    stages: list[PipelineStageOut]

    @classmethod
    def of(cls, value: ValidatedPipeline) -> Self:
        return cls(
            pipeline_id=value.pipeline_id,
            prompt=value.composite.prompt.value,
            produces=sorted(value.composite.produces, key=lambda shape: shape.value),
            stages=[
                PipelineStageOut(
                    id=stage.id,
                    role=stage.role,
                    connection_id=connection.id,
                    model_id=connection.model_id,
                    model_revision=connection.model_revision,
                )
                for stage, connection in zip(value.spec.stages, value.connections, strict=True)
            ],
        )
