# usage: from visionset.inference import fetch_weights, download_size
"""Fetching the weights a local connection names, into the Hub cache.

**VisionSet never downloads a model on its own**, and this module is the only
place in the distribution that downloads one at all.
It runs when somebody asks: a route, a command, or a background job started by
one of those. Nothing calls it at install time, at startup, or on the way to
anything else.

**The cache is the runtime user's Hugging Face Hub cache** (``hub_cache``), shared
by every workspace and every other application using the same cache. Nothing is
written inside a workspace.

**The state flip is the last statement.** :func:`fetch_weights` downloads, and
only then records the connection ready. A run that fails partway has changed
nothing, so there is no half-``ready`` row for a reader to find and no third
state meaning "some of it arrived". That is an ordering rather than a guard,
which is why nothing in the domain has to encode it.

**What arrives is also read, once.** A download ends by reading the model's own
config out of the cache it just filled and recording the family it declares, so
that a client can be told what this connection may be asked for. That is the
first moment the answer exists without a network call, which is why it happens
here rather than at connection creation — and :func:`with_families` is the same
read, late, for rows written before the column existed.

**Idempotent, and two callers need it to be.** A connection already ``ready`` is
re-checked — every file of the revision a download fetches (``checkpoints``) is
looked for, and anything missing is fetched — and then left alone. That is not
only a convenience for people typing twice: the download job is registered
idempotent, an orphan re-queued after a crash arrives at a connection a previous
attempt already finished, and so does somebody asking a set-up connection to
check itself.

**What that check is, precisely.** ``huggingface_hub`` addresses its cache by the
revision's commit hash and each file's etag, so a re-run at a pinned revision
finds the files it already has and returns them without reading their bytes.
What a re-run therefore proves is that the snapshot is **complete** — the common
failure, since a download interrupted by a network or a full disk leaves it
incomplete — and what it does not prove is that a file already on disk still
holds the bytes it was written with. Saying the difference out loud is the point:
a control labelled as a check must not imply an integrity guarantee the library
underneath it does not make.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Any, Final, Protocol, runtime_checkable
from uuid import UUID

from visionset.inference._extra import imported, require
from visionset.inference.availability import (
    local_listing,
    missing_files,
    offline,
    require_safetensors_snapshot,
    snapshot_inventory,
)
from visionset.inference.cache import BoundedCache
from visionset.inference.checkpoints import NOT_FETCHED, fetched, require_safetensors
from visionset.inference.digests import (
    lfs_sha256,
    listed_digests,
    record_digests,
    recorded_digests,
)
from visionset.inference.families import family_of
from visionset.inference.hub_cache import (
    digest_records_dir,
    hub_cache_dir,
    local_only,
    local_only_active,
)
from visionset.inference.integrity import recheck_standing_damage, repair_snapshot
from visionset.inference.manifests import manifest_for
from visionset.inference.pinned_artifacts import artifact_price, pinned_manifest
from visionset.inference.registry import recorded, registered, serving
from visionset.inference.snapshot_guard import snapshot_lock, standing_damage_message
from visionset.inference.stub_provider import STUB_MODEL_ID, StubProvider, stub_family_of
from visionset.kernel.domain import (
    COMMIT_PATTERN,
    ArtifactManifest,
    ConnectionSetupState,
    ConnectionType,
    CuratedModel,
    DownloadSize,
    InferenceConnection,
    IntegrityCheck,
    Precision,
    WeightDownload,
    WeightsAvailability,
    WeightsCache,
    default_origin,
)
from visionset.kernel.errors import (
    InferenceConnectionNotDownloadable,
    InferenceConnectionNotSetUp,
    InferenceSecurityRestricted,
    LocalInferenceUnavailable,
    ModelNotFound,
    RuntimeRefusal,
    VisionSetError,
    WeightsDamaged,
    WeightsIncomplete,
    WeightsUnverifiable,
)
from visionset.kernel.ports import Provider, WeightsSource
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

_logger: Final = logging.getLogger(__name__)

DEFAULT_SIZE_CAPACITY: Final = 32
"""How many ``model_id@revision`` sizes to remember.

Small because the working set is: the models offered in a form, plus whatever
somebody typed while deciding. Each entry is two integers and two short strings,
so the bound is about not growing without limit rather than about memory.
"""


SAMPLE_INTERVAL_S: Final = 1.0
"""How often a running transfer is measured, in seconds.

Bounded on both sides for different reasons. Below it, the measurement costs a
directory walk and a row write per sample, and the row write is a commit against
a store the work itself competes with — the constraint ``SqliteProgressReporter``
already documents, whose own throttle is half this. Above it, a person watching a
bar decides it has stopped: two seconds is the frontend's poll and a sampler
slower than the poll would show the same number twice in a row.
"""


def weights_source_for(connection: InferenceConnection) -> WeightsSource:
    """Where this connection's weights come from.

    **The circle, broken.** Choosing a driver by family cannot work here: the
    family is read from a config that arrives *with* the weights, so the fetch
    that would produce it is the thing waiting on a driver to be chosen. A
    recorded provider is knowable before any of that, which is the whole reason
    it is recorded.

    A connection that recorded none falls back to the hub, which is what the
    module-level functions have always been. That keeps every row written before
    the column existed downloading exactly as it did, and it is honest about the
    limit: with no provider named, a source other than the default one is not
    something this can work out. The exception is a revision a curated ONNX
    manifest pins: that file is not on the hub, and the manifest names the
    driver that fetches it.

    Raises:
        InferenceConnectionNotRunnable: the recorded provider is not installed.
        InferenceConnectionNotDownloadable: it is installed and declares no
            weights of its own.
    """
    if connection.provider_id is not None:
        driver = recorded(registered().providers, connection.provider_id)
    else:
        pinned = pinned_manifest(connection.model_id, connection.model_revision)
        found = None if pinned is None else serving(registered().providers, pinned.adapter.name)
        if found is None:
            return HuggingFaceWeights()
        driver = found
    if not isinstance(driver, WeightsSource):
        raise InferenceConnectionNotDownloadable(
            f"connection {connection.name!r} is served by provider {driver.provider_id!r}, which "
            "declares no weights of its own — it answers from somewhere this machine keeps no "
            "files for, so there is nothing here to fetch"
        )
    return driver


def _source_if_it_can_be_resolved(connection: InferenceConnection) -> WeightsSource | None:
    """The same question asked where a refusal must not propagate.

    :func:`with_families` runs over a whole listing, so a single row naming a
    driver nobody installed has to cost that row and nothing else. A connection
    whose provider is missing renders with coherent actions and does not break
    the page it is on — the same treatment a missing format gets — and a raise
    here would take every other connection down with it.

    The download path deliberately does *not* use this: there, being unable to
    name a source is the whole answer, and it must be said out loud rather than
    turned into a connection that quietly learns nothing.
    """
    try:
        return weights_source_for(connection)
    except VisionSetError as exc:
        _logger.info("no weights source for %s: %s", connection.name, exc)
        return None


def _provider_that_served(connection: InferenceConnection, family: str | None) -> str | None:
    """Which driver this download actually resolved to, for a row that named none.

    How a connection created before the column existed acquires one, and an
    observation rather than a guess: the download just used this driver. A row
    that already names one is left alone — that recorded answer is what chose
    the source these files came from.
    """
    if connection.provider_id is not None or not family:
        return None
    driver = serving(registered().providers, family)
    return None if driver is None else driver.provider_id


def fetch_weights(
    workspace: WorkspaceService,
    connection_id: UUID,
    *,
    repair: bool = False,
    offline_only: bool = False,
    on_progress: Callable[[str], None] | None = None,
    on_bytes: Callable[[int, int | None], None] | None = None,
) -> InferenceConnection:
    """Fetch the weights this connection names, then mark it ready.

    The whole operation, in the order that makes the failure safe, and the one
    body three surfaces share: the background job runs it, the CLI runs it
    inline, and a future UI reaches it through the job. Two implementations of
    this sequence is how the CLI and the API would come to disagree about what
    "set up" means.

    **A run against a connection that is already ``ready`` is a re-check, and it
    needs no flag to be one.** The snapshot download finds what the cache
    already holds and fetches only what is missing, and the write below is a
    no-op on a connection that is already ready — so the orphan the queue
    re-enqueues after a crash and the person asking a set-up connection to check
    itself take the identical path. What it establishes is completeness rather
    than integrity; see this module's docstring for why the distinction is worth
    a paragraph.

    ``on_progress`` is a plain callable rather than a ``ProgressReporter``,
    because what it reports is a *phase* and not a count. ``on_bytes`` is the
    count, and it is separate for the same reason they are separate on screen: a
    phase names what is happening now and a byte pair says how far it has got,
    and a caller that wants one rarely wants the other in the same sentence. The
    job handler turns bytes into reporter calls; the CLI prints phases.

    **The total is read before the first byte, and a total that cannot be read
    does not stop the transfer.** Sizing reaches the hub's file listing and the
    download reaches its files; the two fail independently, so a lookup that dies
    on a metadata call would otherwise cancel a download that could have run.
    ``None`` travels instead, which is what a bar renders as indeterminate.

    **A damage verdict standing against the snapshot is honoured.** The library
    returns a cache hit unread, so after the transfer the files an integrity
    check recorded as damaged are read again; unless every one now matches, the
    run refuses rather than recording damaged weights as ready.

    **``repair`` is the explicit, consented remedy for damage**, and the only path
    that replaces files already in the shared cache. After the transfer it reads
    every file against its published digest and re-fetches exactly the ones that
    fail (``integrity.repair_snapshot``), then reads those again. It reads the
    whole snapshot, so it costs what a check costs plus the re-fetched bytes.

    The whole sequence runs under the snapshot's VisionSet lock
    (``snapshot_guard``), so a download, a check and a repair from any workspace
    or process never overlap on one snapshot.

    **``offline_only`` runs the same sequence as ``HF_HUB_OFFLINE=1`` would**, for
    this call alone (``hub_cache.local_only``), and refuses rather than waits
    while another operation holds the snapshot's lock. It is how a new
    connection is set up from a snapshot the cache already holds complete.

    Raises:
        InferenceConnectionNotFound: no such connection in this workspace.
        InferenceConnectionNotDownloadable: it is a kind with no weights of its
            own.
        LocalInferenceUnavailable: the optional runtime is not installed, or a
            transfer failed.
        UnsupportedPlatform: no inference runtime is published for this platform.
        UnsupportedRuntimeVersion: the installed versions are not a supported pair.
        BrokenRuntimeDependency: a runtime package is missing or will not import.
        InferenceSecurityRestricted: the installed runtime carries a model-loading
            advisory, or the revision publishes no safetensors weights, so nothing
            is fetched.
        ModelNotFound: the hub has no such model at that revision.
        WeightsDamaged: damage stands against the snapshot and this run was not a
            repair, or a repair's re-fetched files still do not match. The
            connection is ``not_set_up``.
        WeightsUnverifiable: a repair had no digests to verify against, or
            offline, nothing here lists every file of the revision.
        WeightsIncomplete: offline, the cache holds only part of the revision.
    """
    with local_only() if offline_only else nullcontext():
        return _fetch_weights(
            workspace,
            connection_id,
            repair=repair,
            wait=not offline_only,
            on_progress=on_progress,
            on_bytes=on_bytes,
        )


def _fetch_weights(
    workspace: WorkspaceService,
    connection_id: UUID,
    *,
    repair: bool,
    wait: bool,
    on_progress: Callable[[str], None] | None,
    on_bytes: Callable[[int, int | None], None] | None,
) -> InferenceConnection:
    connections = InferenceConnectionService(workspace)
    connection = connections.require_downloadable(connection_id)
    say = on_progress or (lambda _: None)
    tell = on_bytes or (lambda _done, _total: None)

    if connection.model_id == STUB_MODEL_ID:
        # This build's own no-op segmenter, which has no weights to fetch and no
        # config to read. It still takes this path rather than a shortcut around
        # it, so the connection reaches ``ready`` through the action every other
        # one uses and a caller watching progress sees the same two phases —
        # what the browser suite exercises is then the real lifecycle rather than
        # a second one written for it. See ``stub_provider`` for why it exists.
        say("nothing to fetch: this connection runs a built-in stand-in")
        tell(0, 0)
        say("recording the connection as ready")
        return connections.record_weights_ready(
            connection.id, model_family=stub_family_of(connection)
        )

    require()
    source = weights_source_for(connection)
    with snapshot_lock(connection.model_id, connection.model_revision, on_wait=say, wait=wait):
        _refuse_offline_without_evidence(connection, source)
        size = _size_if_it_can_be_read(connection, source)
        # What this run transfers, not what the revision weighs: bytes the shared
        # cache already holds are not a download, and a cache hit is zero.
        total = None if size is None else size.needed_bytes
        if size is not None and size.cached_bytes:
            say(_held_phrase(connection, size))
        # Immediately, so a row shows "0 of 1.4 GB" from the first poll rather than
        # looking queued for as long as the first sample takes.
        tell(0, total)
        say(f"fetching {connection.model_id} at {connection.model_revision}")
        source.fetch(connection, on_bytes=lambda done: tell(_at_most(done, total), total))
        # The transfer is over, so the honest reading is the whole of it. A sample
        # cannot say this: the last one landed up to an interval before the end, and
        # a snapshot sharing one blob between two files sits permanently under its
        # published total. A bar left at 97% beside a finished job reads as a stall.
        if total is not None:
            tell(total, total)
        try:
            _settle_damage(connection, repair=repair, say=say)
        except WeightsDamaged:
            connections.record_weights_missing(connection.id)
            raise
        _require_complete(connection, source)
    # Only knowable now, and knowable without a network only now: the config
    # that says what kind of model this is arrived with the weights. Reading it
    # here is what lets a client be told what this connection can be asked for
    # instead of finding out one refusal at a time — see ``families``.
    say("reading what kind of model arrived")
    family = _family_if_it_can_be_read(connection, source)
    say("recording the connection as ready")
    return connections.record_weights_ready(
        connection.id,
        model_family=family,
        provider_id=_provider_that_served(connection, family),
    )


class CachedSnapshotSetUp:
    """``CachedSetUp`` over the shared cache: the explicit set-up, run offline.

    Answers only for a revision pinned to a whole commit, since a branch or tag
    the cache resolved earlier may have moved since, and only for a source this
    distribution ships, whose fetch is known to honour ``hub_cache.local_only``.
    Anything else is set up through the explicit action, as before.
    """

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def cached(self, connection: InferenceConnection) -> WeightsCache | None:
        if connection.model_id == STUB_MODEL_ID or not COMMIT_PATTERN.fullmatch(
            connection.model_revision
        ):
            return None
        source = _source_if_it_can_be_resolved(connection)
        # The stand-in has no snapshot to find, and keeps the lifecycle the browser suite walks.
        if (
            source is None
            or isinstance(source, StubProvider)
            or not type(source).__module__.startswith("visionset.")
        ):
            return None
        return _inventory_of(source, connection)

    def set_up_offline(self, connection: InferenceConnection) -> InferenceConnection:
        return fetch_weights(self._workspace, connection.id, offline_only=True)


def _settle_damage(
    connection: InferenceConnection, *, repair: bool, say: Callable[[str], None]
) -> None:
    """Repair the snapshot, or refuse while a damage verdict stands against it.

    Raises:
        WeightsDamaged: see :func:`fetch_weights`.
        WeightsUnverifiable: a repair had no digests to verify against.
        LocalInferenceUnavailable: a re-fetch failed.
    """
    if repair:
        repair_snapshot(connection, on_progress=say)
        return
    still = recheck_standing_damage(connection.model_id, connection.model_revision)
    if still:
        raise WeightsDamaged(
            standing_damage_message(
                connection.name, connection.model_id, connection.model_revision, still
            )
        )


@runtime_checkable
class _Inventoried(Protocol):
    """A weights source that can say what its cache holds of a connection's snapshot."""

    def inventory(self, connection: InferenceConnection) -> WeightsCache: ...


def weights_cache_of(connection: InferenceConnection) -> WeightsCache | None:
    """What the shared cache holds of this connection's pinned snapshot, read offline.

    The one answer every surface publishes beside ``setup_state``. ``None`` where
    there is nothing to ask or nobody here who can answer: an ``http`` connection,
    a driver whose weights source does not report its cache, or an installation
    without the optional runtime.
    """
    if connection.connection_type is not ConnectionType.LOCAL:
        return None
    return _inventory_of(_source_if_it_can_be_resolved(connection), connection)


def curated_cache_of(provider: Provider, entry: CuratedModel) -> WeightsCache | None:
    """What the shared cache holds of a curated entry's pinned revision, read offline.

    Asked of the driver that declares the entry, through the same ``inventory`` a
    connection on that pair would be read with, so a catalog row and the
    connection created from it never disagree. Bounded to that one revision's
    files: no network, and no scan of the rest of the cache.
    """
    # Never stored. Device and precision only satisfy the kernel's rules for a
    # local connection; an inventory reads the model id and revision alone.
    offered = InferenceConnection(
        name=f"{provider.provider_id}/{entry.model_id}",
        connection_type=ConnectionType.LOCAL,
        device="cpu",
        precision=Precision.FP32,
        model_id=entry.model_id,
        model_revision=entry.model_revision,
        provider_id=provider.provider_id,
        origin=default_origin(ConnectionType.LOCAL),
    )
    return _inventory_of(provider, offered)


def _inventory_of(source: object, connection: InferenceConnection) -> WeightsCache | None:
    if not isinstance(source, _Inventoried):
        return None
    try:
        return source.inventory(connection)
    except RuntimeRefusal:
        return None


def _held_phrase(connection: InferenceConnection, size: DownloadSize) -> str:
    pinned = pinned_manifest(connection.model_id, connection.model_revision) is not None
    cache = "VisionSet's per-user model directory" if pinned else "the shared Hugging Face cache"
    if size.needed_bytes == 0:
        return (
            f"every file of {connection.model_id} at {connection.model_revision} is already in "
            f"{cache}; nothing to transfer"
        )
    return (
        f"{size.cached_bytes} of {size.total_bytes} bytes are already in {cache}; "
        f"{size.needed_bytes} bytes to transfer"
    )


def _refuse_offline_without_evidence(
    connection: InferenceConnection, source: WeightsSource
) -> None:
    """Refuse an offline set-up the local evidence cannot complete, before anything runs.

    Offline, the library returns a snapshot folder it cannot list as it is, so a
    set-up there is only as good as the evidence on this disk. A standing damage
    verdict is left to the damage step, which says what a repair needs.

    Raises:
        WeightsIncomplete: files the revision lists are not in the cache.
        WeightsUnverifiable: files are present but nothing here lists the revision.
    """
    if connection.model_id == STUB_MODEL_ID or not _hub_offline():
        return
    found = weights_cache_of(connection) if isinstance(source, _Inventoried) else None
    usable = {WeightsAvailability.AVAILABLE, WeightsAvailability.DAMAGED}
    if found is None or found.status in usable:
        return
    raise _unavailable(connection, found, offline_now=True)


def _require_complete(connection: InferenceConnection, source: WeightsSource) -> None:
    """The post-condition of a set-up: no evidence here says the snapshot is partial.

    A library that could not reach the hub hands back whatever snapshot folder it
    has, so files present with nothing listing them (``unverified``) or a listing
    the folder falls short of (``incomplete``) are refused rather than recorded
    ready. A snapshot this cache does not hold at all is a source that keeps its
    weights elsewhere, which this cannot judge.

    Raises:
        WeightsIncomplete: listed files are still not in the cache.
        WeightsUnverifiable: nothing on this machine lists the revision's files.
    """
    if connection.model_id == STUB_MODEL_ID or not isinstance(source, _Inventoried):
        return
    found = weights_cache_of(connection)
    partial = {WeightsAvailability.INCOMPLETE, WeightsAvailability.UNVERIFIED}
    if found is None or found.status not in partial:
        return
    raise _unavailable(connection, found, offline_now=_hub_offline())


def _unavailable(
    connection: InferenceConnection, found: WeightsCache, *, offline_now: bool
) -> VisionSetError:
    ref = f"{connection.model_id} at {connection.model_revision}"
    where = (
        "This machine is offline (HF_HUB_OFFLINE is set), so nothing was fetched. "
        if offline_now
        else ""
    )
    fill = (
        f"Run its download_weights action where the hub can be reached, or fill the shared "
        f"cache with `hf download {connection.model_id} --revision {connection.model_revision}`"
    )
    if found.status is WeightsAvailability.UNVERIFIED:
        return WeightsUnverifiable(
            f"connection {connection.name!r} was not set up: files of {ref} are in the shared "
            "Hugging Face cache, but nothing on this machine lists every file of that "
            f"revision, so the snapshot cannot be shown to be complete. {where}{fill}"
        )
    try:
        names = missing_files(
            connection.model_id, connection.model_revision, hub=imported("huggingface_hub")
        )
    except RuntimeRefusal:
        names = ()
    shown = ", ".join(names[:3]) + ("" if len(names) <= 3 else f", and {len(names) - 3} more")
    what = (
        f"{len(names)} files of {ref} are missing from the shared Hugging Face cache ({shown})"
        if names
        else f"{ref} is not in the shared Hugging Face cache"
    )
    return WeightsIncomplete(
        f"connection {connection.name!r} was not set up: {what}. {where}{fill}"
    )


def _hub_offline() -> bool:
    try:
        return offline(imported("huggingface_hub"))
    except RuntimeRefusal:
        return False


def _size_if_it_can_be_read(
    connection: InferenceConnection, source: WeightsSource
) -> DownloadSize | None:
    """What this revision weighs, or ``None`` where nothing here could find out.

    ``_family_if_it_can_be_read``'s shape, one step earlier in the sequence and
    for the mirror of its reason: that one refuses to undo a download that
    worked, and this refuses to prevent one that would. Sizing is a metadata call
    against the hub and the transfer is a call against its files — a build with no
    runtime, a hub that is unreachable, or a listing that does not size every file
    all fail here without saying anything about whether the download can run.

    So the cost of not knowing is an indeterminate bar rather than a refusal, and
    the number that *is* known — how far the transfer has got — is reported either
    way. The one refusal that passes is a revision with no safetensors weights,
    which no transfer could make loadable.
    """
    try:
        return source.price(connection.model_id, connection.model_revision)
    except InferenceSecurityRestricted:
        raise
    except RuntimeRefusal:
        _logger.info("no published size for %s; the bar will be indeterminate", connection.name)
        return None


def _at_most(done: int, total: int | None) -> int:
    """That count, held under the total it is a fraction of.

    The clamp is here rather than only in the domain because this is where the
    two numbers first meet, and they come from different places: one is measured
    off the disk and the other was published by the hub. A snapshot whose files
    share a blob lands under, and a cache that already held an unrelated file of
    the same repository lands over — the second is the one a person sees, as a
    bar that fills past its own end.
    """
    return done if total is None else min(done, total)


def _family_if_it_can_be_read(connection: InferenceConnection, source: WeightsSource) -> str | None:
    """What the config declares, or ``None`` where nothing here could read it.

    **A download that worked must not be undone by a question about it.** The
    bytes are on the disk by the time this is asked; letting the read's refusal
    out would leave the connection ``not_set_up`` beside a full cache, and the
    remedy on offer would be the transfer that already happened. So a build that
    cannot read a config records that it does not know, which is recoverable —
    the next read of the connection asks again (:func:`with_families`).

    Only a :class:`RuntimeRefusal` is caught, and only that. Anything the read
    itself could not survive is already ``""`` by ``family_of``'s own contract,
    so what is left here is exactly one condition: nothing on this machine can
    parse a config at all, whichever tier says so.
    """
    try:
        return source.family_of(connection)
    except RuntimeRefusal:
        _logger.info("no runtime here to read %s's config", connection.name)
        return None


def with_families(
    workspace: WorkspaceService, connections: Sequence[InferenceConnection]
) -> list[InferenceConnection]:
    """Those connections, with any missing family filled in from the cache.

    The backfill for every row written before a connection recorded what kind of
    model it points at. It is deliberately *not* a migration: the answer lives in
    a model config inside the Hub cache, the kernel is forbidden from
    reaching that cache, and a migration runs inside the kernel — so the only
    place this can happen is out here, where the resolver already lives.

    **A read that writes, and the bound is what makes it honest.** It touches
    only a ``local`` connection that is ``ready`` and has never been asked, it
    reads a small JSON file already on this disk, and it reaches no network. Once
    a row has an answer — *any* answer, the empty string included — it is never
    considered again, so the whole cost is one config read per pre-existing row,
    once, ever. A row created after this shipped arrives with its family already
    recorded by the download and never enters the loop at all.

    **What it will not do is invent one.** A build without the optional runtime
    cannot read a config, and a build that cannot look has not looked: the
    connection is returned exactly as it was, still NULL, so a machine that later
    installs the runtime resolves it then. Writing the empty string there would
    record "this model declares nothing" on the strength of never having
    checked — and every client filtering on the declaration would believe it.
    That is :func:`_family_if_it_can_be_read`'s rule, shared with the download so
    there is one answer to "what does a build that cannot look record".
    """
    service = InferenceConnectionService(workspace)
    resolved: list[InferenceConnection] = []
    for connection in connections:
        if not _awaiting_a_family(connection):
            resolved.append(connection)
            continue
        source = _source_if_it_can_be_resolved(connection)
        if source is None:
            resolved.append(connection)
            continue
        family = _family_if_it_can_be_read(connection, source)
        if family is None:
            resolved.append(connection)
            continue
        _logger.info("resolved %s as model type %r", connection.name, family)
        # The same write the download makes, made late — one encoding of "the
        # weights are here and this is what they turned out to be", rather than a
        # second path that could disagree with it. The state half is already
        # true, so what this commits is the family.
        resolved.append(service.record_weights_ready(connection.id, model_family=family))
    return resolved


@dataclass(frozen=True)
class ConnectionReading:
    """A connection as every surface publishes it: the row plus what is read beside it.

    The four inputs of ``ConnectionOut.of`` and ``wire.connection``, gathered once
    so REST, the CLI and MCP cannot disagree about a connection's capabilities,
    its latest runs, or its cache. Not a wire shape; each surface projects it.
    """

    connection: InferenceConnection
    download: WeightDownload | None
    integrity_check: IntegrityCheck | None
    weights_cache: WeightsCache | None


def read_connections(
    workspace: WorkspaceService, connections: Sequence[InferenceConnection]
) -> list[ConnectionReading]:
    """Those connections with the family backfill, their latest runs and their cache.

    One queue read for the whole sequence, because a listing polls.
    """
    service = InferenceConnectionService(workspace)
    resolved = with_families(workspace, connections)
    jobs = service.connection_jobs()
    return [
        ConnectionReading(
            connection=one,
            download=jobs.downloads.get(one.id),
            integrity_check=jobs.checks.get(one.id),
            weights_cache=weights_cache_of(one),
        )
        for one in resolved
    ]


def read_connection(
    workspace: WorkspaceService, connection: InferenceConnection
) -> ConnectionReading:
    """:func:`read_connections` for one connection."""
    (reading,) = read_connections(workspace, [connection])
    return reading


def _awaiting_a_family(connection: InferenceConnection) -> bool:
    """Whether reading this connection's config is a question worth asking.

    Three conditions, each ruling out a different kind of nonsense: an ``http``
    connection keeps its model somewhere else, so there is no config here to
    read and the vocabulary for what a remote endpoint declares does not exist
    yet; a connection that is not ``ready`` has no files at all; and one that
    already carries an answer has been asked.
    """
    return (
        connection.connection_type is ConnectionType.LOCAL
        and connection.setup_state is ConnectionSetupState.READY
        and connection.model_family is None
    )


def _hub_errors(hub: Any) -> Any:
    # huggingface_hub 2.x does not attach ``errors`` to the package until the
    # submodule is imported, so ``hub.errors`` alone silently matches nothing.
    errors = getattr(hub, "errors", None)
    if errors is None and isinstance(hub, ModuleType):
        errors = import_module(f"{hub.__name__}.errors")
    return errors


def _needs_approved_access(hub: Any, exc: BaseException) -> bool:
    """Whether the hub declined because nobody has cleared that model's terms.

    **Told by the exception's class and never by its status code.** A gated
    repository answers **401** to an unauthenticated caller — not the 403 the word
    "gated" suggests — and so does a repository that is private, and so does one
    whose id was mistyped and does not exist. Branching on the number would report
    a typo as a licence somebody has to go and accept, sending a reader to a page
    that is not there. ``huggingface_hub`` separates the cases itself, and
    ``GatedRepoError`` is the one that means what this asks.

    The lookup is defensive because the class is being read off a runtime this
    build declares a floor for rather than a pin: an installation old enough not to
    publish the name answers ``False`` and takes the general message, which is the
    behaviour every release had before this one.

    Order matters at the call site and is the reason this is a function rather than
    an ``except`` clause. ``GatedRepoError`` **inherits from**
    ``RepositoryNotFoundError``, so a handler naming the parent first swallows the
    gated case and reports a missing model — the trap the media adapter records for
    ``UnidentifiedImageError`` under ``OSError``, and the persistence adapter for
    ``IntegrityError`` under ``DatabaseError``.
    """
    gated = getattr(_hub_errors(hub), "GatedRepoError", None)
    return gated is not None and isinstance(exc, gated)


def _model_missing(hub: Any, exc: BaseException) -> bool:
    """Whether the hub has no such model: a bad id, a bad revision, or a private repo.

    By class, like :func:`_needs_approved_access` and for its reason, and checked
    **after** it because ``GatedRepoError`` inherits from
    ``RepositoryNotFoundError``. A malformed id (``HFValidationError``) is the
    same answer from the reader's side: the reference does not name anything.
    """
    errors = _hub_errors(hub)
    names = ("RepositoryNotFoundError", "RevisionNotFoundError", "HFValidationError")
    missing = tuple(
        cls for cls in (getattr(errors, name, None) for name in names) if isinstance(cls, type)
    )
    return bool(missing) and isinstance(exc, missing)


def _incomplete_offline(hub: Any, exc: BaseException) -> bool:
    """Whether the library refused a snapshot its own cached listing shows incomplete."""
    incomplete = getattr(_hub_errors(hub), "IncompleteSnapshotError", None)
    return isinstance(incomplete, type) and isinstance(exc, incomplete)


def not_cached(
    connection_name: str, model_ref: str, cause: OSError | None = None
) -> InferenceConnectionNotSetUp:
    """What a load that reads only the cache says when the cache cannot serve it.

    The library's own text is dropped: offline by design, its advice to check the
    internet connection points at the wrong remedy. Only the operating system's
    ``strerror`` is kept, when there is one, since it names the file problem.
    """
    reason = f" ({cause.strerror})" if cause is not None and cause.strerror else ""
    return InferenceConnectionNotSetUp(
        f"connection {connection_name!r} cannot load {model_ref}: its files are missing or "
        f"unreadable in the Hugging Face cache{reason}; "
        "run its download_weights action again"
    )


def _missing_remedy(model_id: str, revision: str) -> str:
    """What the hub's "not found" means, in a sentence somebody can act on.

    The hub answers a mistyped id, an unknown revision and a private repository
    alike, so the sentence names all three. Its own text is dropped: it opens with
    a status line and a request id.
    """
    return (
        f"the hub has no model {model_id!r} at revision {revision!r}: check the id and the "
        "revision, and if the repository is private set HF_TOKEN to a token that can read it"
    )


def _access_remedy(model_id: str) -> str:
    """What happened and what to do about it, for a model behind an access gate.

    Two sentences, on the boundary's own error contract: one naming the state, one
    naming the action that changes it. The hub's own text is deliberately dropped
    rather than appended — it opens with a status line and a request id, and a
    reader who has not been granted access needs neither.
    """
    return (
        f"the weights for {model_id} are published under terms that have to be accepted before "
        f"they can be downloaded, and this machine has not been authorised for them; request "
        f"access at https://huggingface.co/{model_id}, then set HF_TOKEN to a token belonging to "
        "an account that has been granted it and run the download again"
    )


def download(
    connection: InferenceConnection,
    *,
    on_bytes: Callable[[int], None] | None = None,
) -> Path:
    """Put this connection's weights in the Hub cache, and say where the snapshot is.

    Original sources: the model id and the revision the connection pinned,
    resolved by ``huggingface_hub``
    against the hub the weights are published on. No mirror, no rewriting of
    what somebody typed.

    The revision is passed through as given and is **not** defaulted to a branch
    name. A connection carries a pinned revision because it is required to, and
    quietly fetching ``main`` when a pin does not resolve would produce weights
    whose identity the row now misdescribes — which is the provenance failure the
    pin exists to prevent.

    Idempotent by the library's own design, and idempotent in a specific way. A
    file already in the cache under this revision's commit hash is returned
    without being re-read, so a re-run costs a metadata call per file and fetches
    only what is absent; a file that arrives is checked against the size the hub
    published for it before it is moved into place, and a transfer interrupted
    part-way resumes from what it had. So a re-run repairs a snapshot that is
    incomplete and cannot detect one that is complete but damaged.

    A completed download also records the per-file digests the hub publishes for
    that commit, once, so ``check_integrity`` can compare against them offline.

    ``on_bytes`` is called with how many bytes of this repository are on the disk,
    about once a second, from a thread that lives exactly as long as the transfer
    — see :func:`_watching_bytes` for why the progress is measured rather than
    reported.

    **Safetensors weights only** (``checkpoints``): files in another weight format
    are never fetched, and a revision whose listing names no safetensors weights is
    refused before anything is.

    **A curated revision fetches exactly its manifest's files** (``manifests``),
    once the hub's listing has been checked against the manifest, and records no
    digests of its own: the manifest is the record.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed, the
            download failed for a reason a caller can act on, or the hub publishes
            a curated revision differently from its manifest.
        InferenceSecurityRestricted: the revision publishes no safetensors weights.
    """
    if connection.connection_type is not ConnectionType.LOCAL:
        # Not reachable through ``fetch_weights`` — ``require_downloadable``
        # refuses first — and kept because this is a public function and a
        # caller reaching it directly deserves the sentence rather than a
        # confusing download of nothing.
        raise LocalInferenceUnavailable(
            f"connection {connection.name!r} runs its model elsewhere; there is nothing to fetch"
        )
    hub = imported("huggingface_hub")
    cache = hub_cache_dir()
    manifest = manifest_for(connection.model_id, connection.model_revision)
    if manifest is not None:
        _require_published_as_declared(hub, manifest)
    published = _published_files(hub, connection.model_id, connection.model_revision)
    if published is not None:
        require_safetensors(published, connection.model_id, connection.model_revision)
    exactly = {} if manifest is None else {"allow_patterns": [one.path for one in manifest.files]}
    _logger.info("fetching %s at %s into %s", connection.model_id, connection.model_revision, cache)
    try:
        with _watching_bytes(connection.model_id, cache_dir=cache, on_bytes=on_bytes):
            snapshot = Path(
                hub.snapshot_download(
                    repo_id=connection.model_id,
                    revision=connection.model_revision,
                    cache_dir=str(cache),
                    ignore_patterns=list(NOT_FETCHED),
                    **exactly,
                    **({"local_files_only": True} if local_only_active() else {}),
                )
            )
    except Exception as exc:  # noqa: BLE001 — see below
        # Every way a download can fail is one exception tree away from another
        # — a repository that is not there, a revision that does not resolve, a
        # network that went, a disk that filled — and ``huggingface_hub`` spells
        # each in its own class. Catching the base and re-raising in the
        # kernel's vocabulary is the same translation ``_built`` does for
        # pydantic, and it is what keeps a failed job carrying a sentence
        # instead of a library traceback nobody can act on.
        #
        # One of those ways has a remedy a person can act on, so it gets its own
        # sentence rather than arriving inside the general one carrying an HTTP
        # status line and a request id.
        if _needs_approved_access(hub, exc):
            raise LocalInferenceUnavailable(_access_remedy(connection.model_id)) from exc
        if _model_missing(hub, exc):
            raise ModelNotFound(
                _missing_remedy(connection.model_id, connection.model_revision)
            ) from exc
        if _incomplete_offline(hub, exc):
            raise WeightsIncomplete(
                f"could not complete {connection.model_id} at {connection.model_revision}: the "
                "hub could not be reached and the shared Hugging Face cache holds only part of "
                "that snapshot. Nothing was set up; run the download again where the hub can be "
                "reached"
            ) from exc
        raise LocalInferenceUnavailable(
            f"could not fetch {connection.model_id} at {connection.model_revision}: {exc}"
        ) from exc
    require_safetensors_snapshot(connection.model_id, connection.model_revision, hub=hub)
    if manifest is None:
        _record_published_digests(hub, connection)
    return snapshot


def _require_published_as_declared(hub: Any, manifest: ArtifactManifest) -> None:
    """Refuse, before anything is fetched, a manifest the hub's listing contradicts.

    Every listed file must be published at the commit with the manifest's size, and
    an LFS file with its SHA-256; a small file's bytes are checked against the
    manifest by the integrity check. Offline, or when the listing cannot be read,
    the download goes ahead and the integrity check is the one answer.

    Raises:
        LocalInferenceUnavailable: the hub publishes the revision differently.
    """
    if offline(hub):
        return
    try:
        info = hub.model_info(manifest.model_id, revision=manifest.revision, files_metadata=True)
    except Exception as exc:  # noqa: BLE001 — the download that follows reports the failure
        _logger.debug("no file listing for %s at %s: %s", manifest.model_id, manifest.revision, exc)
        return
    listed = {
        str(getattr(one, "rfilename", "")): one for one in getattr(info, "siblings", ()) or ()
    }
    for declared in manifest.files:
        found = listed.get(declared.path)
        size = getattr(found, "size", None)
        sha256 = lfs_sha256(getattr(found, "lfs", None))
        if (
            found is None
            or (size is not None and size != declared.size)
            or (sha256 is not None and sha256 != declared.sha256)
        ):
            raise LocalInferenceUnavailable(
                f"the hub does not publish {declared.path} of {manifest.model_id} at "
                f"{manifest.revision} as its artifact manifest declares it; nothing was fetched. "
                "The manifest shipped with this VisionSet is wrong: report it"
            )


def _published_files(hub: Any, model_id: str, model_revision: str) -> tuple[str, ...] | None:
    """Every file name that revision publishes, or ``None`` where it cannot be read.

    Asked of the local listing, then of the hub's (names only, no file is
    fetched). ``None`` leaves the refusal to the check on the downloaded snapshot,
    which no excluded file reaches.
    """
    try:
        listing = local_listing(hub, model_id, model_revision)
    except RuntimeRefusal:
        listing = None
    if listing:
        return tuple(one.path for one in listing)
    if offline(hub):
        return None
    try:
        info = hub.model_info(model_id, revision=model_revision)
    except Exception as exc:  # noqa: BLE001 — the download that follows reports the failure
        _logger.debug("no file listing for %s at %s: %s", model_id, model_revision, exc)
        return None
    return _names(getattr(info, "siblings", None) or ()) or None


def _names(files: Sequence[Any]) -> tuple[str, ...]:
    return tuple(str(getattr(one, "rfilename", "")) for one in files)


def _record_published_digests(hub: Any, connection: InferenceConnection) -> None:
    """Keep what the hub publishes for this commit, for ``check_integrity`` to compare against.

    A failure here does not undo a download that worked; the check then falls back to
    the hub's live listing (see ``visionset.inference.digests``).
    """
    if offline(hub) or recorded_digests(
        digest_records_dir(), connection.model_id, connection.model_revision
    ):
        return
    try:
        info = hub.model_info(
            connection.model_id, revision=connection.model_revision, files_metadata=True
        )
        commit = str(getattr(info, "sha", None) or connection.model_revision)
        digests = listed_digests(info, connection.model_id, connection.model_revision)
        if record_digests(digest_records_dir(), connection.model_id, commit, digests) is None:
            _logger.info("no digest record for %s at %r", connection.model_id, commit)
    except Exception as exc:  # noqa: BLE001 — a courtesy record, never a reason to fail
        _logger.warning(
            "could not record the published digests of %s at %s: %s",
            connection.model_id,
            connection.model_revision,
            exc,
        )


@contextmanager
def _watching_bytes(
    model_id: str, *, cache_dir: Path, on_bytes: Callable[[int], None] | None
) -> Iterator[None]:
    """Report this repository's bytes on disk while the block runs.

    **Measured rather than reported, because the library reports nothing this can
    use.** ``snapshot_download``'s one injection point is ``tqdm_class``, and it
    is handed to the pool that walks *files* — so what a caller can observe
    through it is "7 of 11 files", over a repository that is typically one
    multi-gigabyte checkpoint beside ten small JSON files. A bar drawn from that
    sits at 91% for the whole transfer. The per-file byte bars come from
    ``http_get``, which builds its own and takes none from the caller.

    So the number comes off the disk, where a transfer in flight actually
    accumulates: every blob of this repository, ``.incomplete`` parts included.

    **A thread, because the transfer is one blocking call.** It is a daemon and
    it only ever reads the filesystem and calls ``on_bytes``; the block it wraps
    touches no store, so the write that ``on_bytes`` performs contends with
    nothing. It is stopped in a ``finally``, so a download that raises takes the
    sampler with it.

    Nothing here raises. A sample that cannot be taken is a bar that does not move
    for a second, and losing a download to a failed ``scandir`` would be trading
    the work for the commentary on it.
    """
    if on_bytes is None:
        yield
        return
    stop = threading.Event()
    highest = 0
    # What the repository already held is not this transfer's work, so the count
    # starts from it: a cache hit reads zero rather than a full bar.
    baseline = _bytes_on_disk(model_id, cache_dir=cache_dir)

    def sample() -> None:
        nonlocal highest
        # Monotonic: a transfer that retries re-reads bytes it already had, and a
        # bar that goes backwards reads as a defect rather than as a network.
        while not stop.wait(SAMPLE_INTERVAL_S):
            arrived = _bytes_on_disk(model_id, cache_dir=cache_dir) - baseline
            highest = max(highest, arrived)
            on_bytes(highest)

    watcher = threading.Thread(target=sample, name=f"weights-progress-{model_id}", daemon=True)
    watcher.start()
    try:
        yield
    finally:
        stop.set()
        watcher.join(timeout=SAMPLE_INTERVAL_S * 2)


def _bytes_on_disk(model_id: str, *, cache_dir: Path) -> int:
    """How much of that repository's content this cache is currently holding.

    The blobs directory and nothing else. That is where the content lives — the
    snapshot tree is symlinks into it — so counting both would double every byte,
    and a partly-fetched file is a ``<etag>.incomplete`` blob that only this side
    of the cache knows about.

    **The repository's path is asked of the library**, the rule ``cached_file``
    states: the cache layout belongs to ``huggingface_hub`` and a path assembled
    here is a mirror that breaks on the release that reorganises it.
    ``scan_cache_dir`` answers with ``repo_path``; its own ``size_on_disk`` is not
    the number wanted, because it counts only blobs a snapshot already points at
    and therefore reads zero for the whole of a first download.

    Zero for anything it cannot answer — a cache that does not exist yet, a
    repository not in it, a directory that vanished between the scan and the walk.
    """
    repository = _cached_repo(model_id, cache_dir=cache_dir)
    if repository is None:
        return 0
    held = 0
    try:
        with os.scandir(repository / "blobs") as entries:
            for entry in entries:
                if entry.is_file(follow_symlinks=False):
                    held += entry.stat(follow_symlinks=False).st_size
    except OSError:
        return held
    return held


def _cached_repo(model_id: str, *, cache_dir: Path) -> Path | None:
    """Where that repository lives in this cache, or ``None`` if it is not here."""
    hub = imported("huggingface_hub")
    try:
        scanned = hub.scan_cache_dir(cache_dir)
    except Exception:  # noqa: BLE001 — ``download``'s reason, for a courtesy read
        return None
    for repository in scanned.repos:
        if repository.repo_id == model_id and repository.repo_type == "model":
            return Path(repository.repo_path)
    return None


def measure(model_id: str, model_revision: str) -> DownloadSize:
    """How big that revision is, asked of the hub's metadata and nothing else.

    **Nothing is downloaded here, and that is the whole point of the function.**
    ``model_info`` reads the repository's file listing — names and byte counts —
    which is the one question that can be answered before somebody has agreed to
    pay for the answer. Reaching :func:`download` to find out how big a download
    would be is the shape this exists to avoid, and
    ``test_measuring_a_size_downloads_nothing`` is what holds it.

    Every file :func:`download` fetches is counted (``checkpoints.fetched``): the
    two numbers describe the same set on purpose, so a tokenizer or a processor
    config is counted and a second serialisation in a format no load reads is not.

    A file the listing does not size is refused rather than skipped. Silently
    dropping it would answer with a number smaller than the truth, which is worse
    than no number at all when the number's whole job is to inform a decision.

    Raises:
        LocalInferenceUnavailable: ``huggingface_hub`` is not installed, the
            revision could not be read, or the listing did not size every file.
        InferenceSecurityRestricted: the revision publishes no safetensors weights.
    """
    if model_id == STUB_MODEL_ID:
        # The one revision whose honest size is nought. ``DownloadSize`` admits
        # zero while its own docstring warns that a zero would invite somebody to
        # confirm a download nothing is known about — this is the case that is
        # not: there is genuinely nothing to fetch, and saying so is what lets
        # the setup form ask its question without reaching a hub at all. It is
        # answered before ``imported`` so a base install can read it too.
        return DownloadSize(
            model_id=model_id, model_revision=model_revision, total_bytes=0, file_count=0
        )
    hub = imported("huggingface_hub")
    local = _sized_locally(hub, model_id, model_revision)
    if local is not None:
        return local
    if offline(hub):
        raise LocalInferenceUnavailable(
            f"the size of {model_id} at {model_revision} is not listed on this machine, and it "
            "is offline"
        )
    _logger.debug("reading the size of %s at %s", model_id, model_revision)
    try:
        info = hub.model_info(model_id, revision=model_revision, files_metadata=True)
    except Exception as exc:  # noqa: BLE001 — ``download``'s reason, one call earlier
        # A gate is on the *files*, not on the listing: the hub sizes a gated
        # repository for anybody, which is what lets somebody see what a download
        # costs before deciding whether to go and ask for it. So this branch is
        # unreachable for a merely gated model and is kept for the private one,
        # where the same sentence is the same remedy.
        if _needs_approved_access(hub, exc):
            raise LocalInferenceUnavailable(_access_remedy(model_id)) from exc
        if _model_missing(hub, exc):
            raise ModelNotFound(_missing_remedy(model_id, model_revision)) from exc
        raise LocalInferenceUnavailable(
            f"could not read the size of {model_id} at {model_revision}: {exc}"
        ) from exc
    listed = tuple(getattr(info, "siblings", None) or ())
    if not listed:
        raise LocalInferenceUnavailable(
            f"the hub listed no files for {model_id} at {model_revision}, so there is no "
            "size to show; check the model id and the revision"
        )
    require_safetensors(_names(listed), model_id, model_revision)
    files = tuple(one for one in listed if fetched(str(getattr(one, "rfilename", ""))))
    total = 0
    unsized: list[str] = []
    for one in files:
        size = getattr(one, "size", None)
        if size is None:
            unsized.append(str(getattr(one, "rfilename", "?")))
            continue
        total += int(size)
    if unsized:
        raise LocalInferenceUnavailable(
            f"the hub did not report a size for {len(unsized)} of {len(files)} files in "
            f"{model_id} at {model_revision} (for example {unsized[0]!r}), so the download "
            "size cannot be stated"
        )
    return DownloadSize(
        model_id=model_id,
        model_revision=model_revision,
        total_bytes=total,
        file_count=len(files),
    )


def _sized_locally(hub: Any, model_id: str, model_revision: str) -> DownloadSize | None:
    """The size from the library's cached listing of that commit, when it sizes every file.

    A commit's listing never changes, so it answers exactly what the hub would,
    with no network — which is what lets an offline set-up show its size.
    """
    try:
        listing = local_listing(hub, model_id, model_revision)
    except RuntimeRefusal:
        return None
    if not listing or any(one.size is None for one in listing):
        return None
    require_safetensors((one.path for one in listing), model_id, model_revision)
    return DownloadSize(
        model_id=model_id,
        model_revision=model_revision,
        total_bytes=sum(one.size or 0 for one in listing),
        file_count=len(listing),
    )


class DownloadSizes:
    """Sizes already looked up, bounded and least-recently-used.

    Instantiable rather than only module-level for ``ProviderPool``'s reason: a
    test holds its own and asserts on it without reaching into process state.

    **A size is immutable per revision**, which is what makes caching it correct
    rather than merely fast: a pinned revision is a fixed set of files, so the
    answer cannot go stale. That is also why nothing invalidates this — there is
    no event that could change what it holds. A moving pointer like ``main`` is
    the one case where the pin is not a pin, and it is cached anyway: a
    connection is required to carry a real revision (`domain/inference.py`), so
    the only caller that can reach one is a form somebody is still typing into.
    """

    def __init__(self, capacity: int = DEFAULT_SIZE_CAPACITY) -> None:
        self._held: BoundedCache[str, DownloadSize] = BoundedCache(capacity)
        self._lookups = 0

    @property
    def lookups(self) -> int:
        """How many times this has actually reached the hub.

        The counter that separates a working cache from one that asks every time
        — both answer correctly, and only this tells them apart.
        """
        return self._lookups

    def get(self, model_id: str, model_revision: str) -> DownloadSize:
        """That revision's size, read once and kept."""
        key = f"{model_id}@{model_revision}"
        held = self._held.get(key)
        if held is not None:
            return held
        measured = measure(model_id, model_revision)
        self._lookups += 1
        return self._held.put(key, measured)

    def clear(self) -> None:
        """Forget everything. What a test does between cases."""
        self._held.clear()

    def __len__(self) -> int:
        return len(self._held)


_KNOWN: Final = DownloadSizes()


def known_sizes() -> DownloadSizes:
    """The process-wide size cache, on ``resident``'s terms."""
    return _KNOWN


def download_size(model_id: str, model_revision: str) -> DownloadSize:
    """What fetching that revision would cost, from the cache or from the hub.

    The one surfaces call: a route before a form confirms, and the CLI when
    somebody wants the number before typing ``download``.

    The published size is remembered per revision; what the shared cache already
    holds of it (``cached_bytes``) is read from the disk on every call, because
    other workspaces and applications fill and evict that cache.
    """
    pinned = pinned_manifest(model_id, model_revision)
    if pinned is not None:
        return artifact_price(pinned)
    published = known_sizes().get(model_id, model_revision)
    if model_id == STUB_MODEL_ID:
        return published
    try:
        held = snapshot_inventory(
            model_id, model_revision, hub=imported("huggingface_hub")
        ).bytes_cached
    except RuntimeRefusal:
        return published
    return published.model_copy(update={"cached_bytes": min(held, published.total_bytes)})


class HuggingFaceWeights:
    """The one weights source this build ships: a hub repository at a pinned revision.

    Satisfies ``WeightsSource`` structurally, and the three in-tree drivers hold
    one rather than each reimplementing a download. It is a shipped
    implementation, not a toolkit — a driver whose weights come from somewhere
    else writes its own and reuses none of this.

    Stateless, so a driver may build one in its constructor and keep it.
    """

    def price(self, model_id: str, model_revision: str) -> DownloadSize:
        return download_size(model_id, model_revision)

    def family_of(self, connection: InferenceConnection) -> str:
        return family_of(connection)

    def inventory(self, connection: InferenceConnection) -> WeightsCache:
        """What the shared cache holds of this connection's snapshot, read offline.

        Raises:
            LocalInferenceUnavailable: ``huggingface_hub`` is not installed.
        """
        if connection.model_id == STUB_MODEL_ID:
            return WeightsCache(
                status=WeightsAvailability.AVAILABLE, files_expected=0, bytes_total=0
            )
        return snapshot_inventory(
            connection.model_id, connection.model_revision, hub=imported("huggingface_hub")
        )

    def fetch(
        self,
        connection: InferenceConnection,
        *,
        on_bytes: Callable[[int], None] | None = None,
    ) -> Path:
        return download(connection, on_bytes=on_bytes)
