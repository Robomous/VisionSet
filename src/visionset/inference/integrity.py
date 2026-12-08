# usage: from visionset.inference import check_integrity, repair_snapshot
"""Re-reading a cached snapshot to find out whether it is still what arrived.

**The gap this closes.** ``download_weights`` at ``ready`` establishes that a
snapshot is *complete* — every file the revision names is present — and it
establishes that by consulting an index rather than by opening anything. The
cache is addressed by commit hash and etag, so a re-run finds what it already
has and hands back the path. What it therefore cannot see is a file that is
present and **damaged**: truncated by a filesystem error, rotted on a failing
disk, edited in place. That one surfaces much later, inside an adapter, in a
sentence about tensors, on a connection the row still calls ``Ready``.

**So this reads every byte.** There is no cheaper mechanism that answers the
question: a size check would pass a file whose length is right and whose middle
is wrong, and a modification-time check would pass anything that was damaged
without being rewritten. Reading gigabytes is the cost of the answer, which is
why this is a background job and never something inline.

## Two digest kinds, and choosing wrongly fails forever on intact files

The hub does not publish one digest per file. It publishes the digest **its own
storage keeps**, and that differs by how the file is stored:

- **LFS-tracked files** — the weights, and anything else large — carry
  ``lfs.sha256``: a plain SHA-256 over the file's contents.
- **Everything else** — ``config.json``, tokenizer JSON, ``.gitattributes`` —
  carries only ``blob_id``, which is a **git object id**: SHA-1 over
  ``b"blob <len>\\0"`` followed by the contents. It is not a hash of the file's
  bytes alone, and nothing on disk equals it.

Hashing a config with plain SHA-256 and comparing it against a git OID would
therefore fail on a perfectly intact file, every time. :func:`published_digests`
reads which kind the hub gave for each file and :func:`digest_of` computes that
kind; the selection is per file and never per repository, because the two kinds
appear side by side inside one revision. A file the hub gives neither for is
**refused**, not passed.

## A check is read-only over the shared cache

The cache belongs to the runtime user and is shared with every workspace and with
other applications, so a check never deletes, moves or rewrites anything in it.
Its verdict is one of three, and each is distinct:

- **intact** — every file matched. A standing damage verdict is cleared.
- **damaged** — at least one present file did not match. The files are recorded in
  VisionSet's metadata beside the cache (``snapshot_guard``), any loaded copy is
  dropped, and the connection is stood down. The remedy is ``download_weights``
  with ``repair``: :func:`repair_snapshot` re-fetches exactly those files through
  ``huggingface_hub`` and verifies them again.
- **incomplete** — files are missing and nothing present is damaged. The connection
  is stood down and a plain download fetches what is absent.

**Why the damage verdict has to be recorded.** A cache hit is returned unread, so a
plain download over damaged bytes would hand them straight back and call the
connection ready. The record is what that download consults; with it standing, the
download re-reads the recorded files and refuses unless they now match.

**The record comes before the state write**, and that is the order that fails safe:
a crash between them leaves a ``ready`` row over a snapshot every load refuses.

## Where the expected digests come from

A curated revision's from its artifact manifest (``visionset.inference.manifests``),
which pins every file it is loaded from by SHA-256. Any other revision's from the
record the download wrote (``visionset.inference.digests``), so a check
reads no network and compares against what was published when the files arrived.
A snapshot with no usable record falls back to the hub's live listing.

## What is not a verdict

Without a record, a check needs the hub, and a hub that cannot be reached is not
evidence about the files. That raises ``WeightsUnverifiable`` before anything is
read: no record, no state change, and a sentence naming what happened.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Final
from uuid import UUID

from visionset.inference._extra import imported
from visionset.inference.digests import (
    Digest,
    PublishedDigest,
    listed_digests,
    record_path,
    recorded_digests,
)
from visionset.inference.hub_cache import digest_records_dir, hub_cache_dir
from visionset.inference.manifests import manifest_digests, manifest_for
from visionset.inference.pinned_artifacts import artifact_path, fetch_artifact, pinned_manifest
from visionset.inference.providers import resident
from visionset.inference.snapshot_guard import (
    clear_damage,
    record_damage,
    recorded_damage,
    snapshot_lock,
)
from visionset.kernel.domain import CONNECTION_JOB_KEY, InferenceConnection
from visionset.kernel.errors import (
    LocalInferenceUnavailable,
    WeightsDamaged,
    WeightsIncomplete,
    WeightsUnverifiable,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

_logger: Final = logging.getLogger(__name__)

READ_CHUNK: Final = 1 << 20
"""How much of a file to hash at a time, in bytes.

A megabyte, because the files at the large end of this are measured in
gigabytes and reading one into memory to hash it would make the check's cost a
function of the model rather than of the disk.
"""


class IntegrityOutcome(StrEnum):
    """What one pass over a snapshot found."""

    INTACT = "intact"
    DAMAGED = "damaged"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class Verification:
    """A read-only pass over one snapshot: what was read, and what did not match."""

    commit: str
    files_checked: int
    bytes_read: int
    damaged: tuple[PublishedDigest, ...]
    """Present files whose digest differs, or that would not read."""
    missing: tuple[PublishedDigest, ...]
    """Files the revision names that the cache does not hold."""

    @property
    def outcome(self) -> IntegrityOutcome:
        if self.damaged:
            return IntegrityOutcome.DAMAGED
        if self.missing:
            return IntegrityOutcome.INCOMPLETE
        return IntegrityOutcome.INTACT


@dataclass(frozen=True, slots=True)
class IntegrityReport:
    """What a check or a repair read, for a snapshot that ended intact.

    A pass that found damage raises instead, so there is no report a caller could
    mistake for a clean bill of health while it carries a list of broken files.
    """

    files_checked: int
    """How many files were read in full and compared."""

    bytes_read: int
    """How many bytes that came to — the honest measure of what this cost."""

    files_repaired: int = 0
    """How many files a repair re-fetched. Always 0 for a check."""

    def result(self, connection_id: UUID) -> dict[str, str | int]:
        """The report as the job result, the MCP tool and the command's ``--json`` publish it."""
        return {
            CONNECTION_JOB_KEY: str(connection_id),
            "files_checked": self.files_checked,
            "bytes_read": self.bytes_read,
        }


def check_integrity(
    workspace: WorkspaceService,
    connection_id: UUID,
    *,
    on_progress: Callable[[str], None] | None = None,
    on_file: Callable[[int, int], None] | None = None,
) -> IntegrityReport:
    """Re-read this connection's snapshot, and stand it down if it is not intact.

    The one body every surface shares: the background job runs it, the CLI and
    the MCP tool run it inline. It removes nothing from the shared cache; see the
    module docstring for the three verdicts.

    Raises:
        InferenceConnectionNotFound: no such connection in this workspace.
        InferenceConnectionNotCheckable: it has no weights of its own, or they
            are not here yet.
        LocalInferenceUnavailable: the optional runtime is not installed.
        WeightsUnverifiable: no usable record and the hub's digests could not be
            read. Nothing changed.
        WeightsDamaged: a present file did not match. The verdict is recorded and
            the connection is ``not_set_up``; nothing was removed.
        WeightsIncomplete: files are missing and none present is damaged. The
            connection is ``not_set_up``.
    """
    connections = InferenceConnectionService(workspace)
    connection = connections.require_checkable(connection_id)
    say = on_progress or (lambda _: None)
    model_id, revision = connection.model_id, connection.model_revision

    with snapshot_lock(model_id, revision, on_wait=say):
        found = verify_snapshot(model_id, revision, on_progress=say, on_file=on_file)
        if found.outcome is IntegrityOutcome.INTACT:
            say("every file matched its published digest")
            if clear_damage(model_id, revision) is not None:
                resident().evict(model_id, revision)
            return IntegrityReport(files_checked=found.files_checked, bytes_read=found.bytes_read)
        if found.damaged:
            record_damage(model_id, revision, found.damaged)

    resident().evict(model_id, revision)
    connections.record_weights_missing(connection.id)
    if found.damaged:
        raise WeightsDamaged(_why_damaged(connection, found))
    raise WeightsIncomplete(_why_incomplete(connection, found))


def verify_snapshot(
    model_id: str,
    revision: str,
    *,
    on_progress: Callable[[str], None] | None = None,
    on_file: Callable[[int, int], None] | None = None,
) -> Verification:
    """Read every file of that snapshot against its published digest. Change nothing.

    The caller holds the snapshot lock.

    Raises:
        LocalInferenceUnavailable: the optional runtime is not installed.
        WeightsUnverifiable: no usable record and the hub's digests could not be read.
    """
    say = on_progress or (lambda _: None)
    manifest = manifest_for(model_id, revision)
    published: tuple[PublishedDigest, ...]
    if manifest is not None:
        say("reading the digests the artifact manifest pins")
        published = manifest_digests(manifest)
        say(f"re-reading {len(published)} files")
        return read_files(model_id, revision, published, on_file=on_file)
    records = digest_records_dir()
    record = recorded_digests(records, model_id, revision)
    if record is not None:
        say("reading the digests recorded when the weights were downloaded")
        published, commit = record.files, record.commit
    else:
        stored = record_path(records, model_id, revision)
        why = (
            "the recorded digests could not be used"
            if stored is not None and stored.exists()
            else f"no digests were recorded for {model_id} at download"
        )
        say(f"{why}; reading what the hub publishes")
        info = _repository(model_id, revision)
        published = _listed(info, model_id, revision)
        commit = getattr(info, "sha", None) or revision

    say(f"re-reading {len(published)} files")
    return read_files(model_id, commit, published, on_file=on_file)


def read_files(
    model_id: str,
    commit: str,
    expected: tuple[PublishedDigest, ...],
    *,
    on_file: Callable[[int, int], None] | None = None,
) -> Verification:
    """Hash exactly those files of that commit's snapshot against those digests."""
    damaged: list[PublishedDigest] = []
    missing: list[PublishedDigest] = []
    bytes_read = 0
    for done, one in enumerate(expected, start=1):
        found = cached_file(model_id, one.path, commit=commit)
        if found is None:
            missing.append(one)
        else:
            try:
                actual, read = digest_of(found, one.digest)
            except OSError as exc:
                # A file that will not read is the failure this looks for — the
                # classic shape of a dying disk — so it is damage, not an error.
                _logger.warning("could not read %s: %s", found, exc)
                damaged.append(one)
            else:
                bytes_read += read
                if actual != one.value:
                    damaged.append(one)
        if on_file is not None:
            on_file(done, len(expected))
    return Verification(
        commit=commit,
        files_checked=len(expected),
        bytes_read=bytes_read,
        damaged=tuple(damaged),
        missing=tuple(missing),
    )


def repair_snapshot(
    connection: InferenceConnection,
    *,
    on_progress: Callable[[str], None] | None = None,
    on_file: Callable[[int, int], None] | None = None,
) -> IntegrityReport:
    """Verify this connection's snapshot and re-fetch exactly the files that fail.

    The explicit, consented repair behind ``download_weights`` with ``repair``. The
    re-fetch goes through ``huggingface_hub.hf_hub_download(force_download=True)``
    for each damaged or missing file of this repository at this commit and nothing
    else: the library downloads to a temporary file under its own lock and moves it
    over the blob, so no blob is deleted by hand and no other repository, revision
    or valid file is touched. The re-fetched files are read again before the damage
    verdict is cleared.

    The caller holds the snapshot lock. Reaches the network for each re-fetch and,
    without a digest record, for the hub's listing.

    Raises:
        LocalInferenceUnavailable: the runtime is absent, or a re-fetch failed.
        WeightsUnverifiable: there is no evidence to verify against.
        WeightsDamaged: a re-fetched file still does not match. The verdict is
            recorded.
    """
    say = on_progress or (lambda _: None)
    model_id, revision = connection.model_id, connection.model_revision
    found = verify_snapshot(model_id, revision, on_progress=say, on_file=on_file)
    broken = found.damaged + found.missing
    if not broken:
        say("every file matched its published digest; nothing to repair")
        if clear_damage(model_id, revision) is not None:
            resident().evict(model_id, revision)
        return IntegrityReport(files_checked=found.files_checked, bytes_read=found.bytes_read)

    say(f"re-fetching {len(broken)} files that did not match")
    hub = imported("huggingface_hub")
    for one in broken:
        _refetch(hub, model_id, one.path, commit=found.commit)
    say(f"re-reading the {len(broken)} re-fetched files")
    again = read_files(model_id, found.commit, broken)
    resident().evict(model_id, revision)
    still = again.damaged + again.missing
    if still:
        record_damage(model_id, revision, still)
        raise WeightsDamaged(
            f"{len(still)} files of {model_id} at {revision} still do not match what the hub "
            f"published after they were fetched again ({_named(still)}). The verdict stands "
            "and the weights will not load; check the disk and the network, then repair again"
        )
    clear_damage(model_id, revision, always=True)
    say("every re-fetched file matched its published digest")
    return IntegrityReport(
        files_checked=found.files_checked,
        bytes_read=found.bytes_read + again.bytes_read,
        files_repaired=len(broken),
    )


def recheck_standing_damage(model_id: str, revision: str) -> tuple[PublishedDigest, ...]:
    """Re-read the files a standing damage verdict names. Say which still fail.

    What a plain download asks after the library hands back a cache hit: those
    files are read again against the digests the verdict recorded, and the verdict
    is cleared only when every one now matches — repaired by another process or
    another application. The caller holds the snapshot lock.
    """
    standing = recorded_damage(model_id, revision)
    if not standing:
        return ()
    commit = _commit_for(model_id, revision)
    again = read_files(model_id, commit, standing)
    still = again.damaged + again.missing
    if still:
        return still
    clear_damage(model_id, revision)
    resident().evict(model_id, revision)
    return ()


def resolved_commit(model_id: str, model_revision: str) -> str:
    """The commit that revision points at, which is how the cache is addressed.

    Raises:
        LocalInferenceUnavailable: the runtime is absent.
        WeightsUnverifiable: the hub could not be read.
    """
    return _repository(model_id, model_revision).sha or model_revision


def published_digests(model_id: str, model_revision: str) -> tuple[PublishedDigest, ...]:
    """What the hub says every file of that revision should hash to.

    Every file, and **a file it will not digest is refused rather than
    skipped**: silently passing over a file would report "intact" about a
    snapshot nobody checked.

    Raises:
        LocalInferenceUnavailable: the runtime is absent.
        WeightsUnverifiable: the revision could not be read, or the listing did
            not digest every file.
    """
    return _listed(_repository(model_id, model_revision), model_id, model_revision)


def digest_of(path: Path, digest: Digest) -> tuple[str, int]:
    """That file's digest of that kind, and how many bytes it took to read it.

    Streamed in :data:`READ_CHUNK` pieces, so the cost is the disk's and not the
    machine's memory. The git-object-id case hashes ``b"blob <len>\\0"`` first,
    which is what makes the value comparable to ``blob_id``.
    """
    size = path.stat().st_size
    running = hashlib.sha256() if digest is Digest.SHA256 else hashlib.sha1()
    if digest is Digest.GIT_OID:
        running.update(b"blob %d\0" % size)
    read = 0
    with path.open("rb") as handle:
        while chunk := handle.read(READ_CHUNK):
            running.update(chunk)
            read += len(chunk)
    return running.hexdigest(), read


def cached_file(model_id: str, filename: str, *, commit: str) -> Path | None:
    """Where that file of the pinned snapshot is on disk, or ``None`` if it is not.

    Asked of ``huggingface_hub`` rather than by assembling the path here: the
    cache layout is that library's. A curated ONNX conversion is not in that
    cache; it is read where :mod:`visionset.inference.pinned_artifacts` keeps it.
    """
    pinned = pinned_manifest(model_id, commit)
    if pinned is not None:
        return artifact_path(pinned, filename)
    hub = imported("huggingface_hub")
    found = hub.try_to_load_from_cache(
        repo_id=model_id,
        filename=filename,
        cache_dir=str(hub_cache_dir()),
        revision=commit,
    )
    # A sentinel object means "known to be absent" and ``None`` "never looked
    # for"; neither is a path.
    return Path(found) if isinstance(found, str) else None


def _commit_for(model_id: str, revision: str) -> str:
    if manifest_for(model_id, revision) is not None:
        return revision
    record = recorded_digests(digest_records_dir(), model_id, revision)
    return record.commit if record is not None else revision


def _refetch(hub: Any, model_id: str, filename: str, *, commit: str) -> None:
    pinned = pinned_manifest(model_id, commit)
    if pinned is not None:
        fetch_artifact(pinned, only=(filename,))
        return
    try:
        hub.hf_hub_download(
            repo_id=model_id,
            filename=filename,
            revision=commit,
            cache_dir=str(hub_cache_dir()),
            force_download=True,
        )
    except Exception as exc:  # noqa: BLE001 — the library spells each failure in its own class
        raise LocalInferenceUnavailable(
            f"could not re-fetch {filename} of {model_id} at {commit}: {exc}. The damage "
            "verdict stands and the weights will not load until a repair succeeds"
        ) from exc


def _listed(info: Any, model_id: str, revision: str) -> tuple[PublishedDigest, ...]:
    try:
        return listed_digests(info, model_id, revision)
    except LocalInferenceUnavailable as exc:
        raise WeightsUnverifiable(f"{exc}. Nothing was changed and nothing was removed") from exc


def _repository(model_id: str, model_revision: str) -> Any:
    """The hub's record of that revision, with per-file metadata attached.

    One network call, and its failure is deliberately **not** a verdict: see the
    module docstring.

    Raises:
        LocalInferenceUnavailable: the runtime is absent.
        WeightsUnverifiable: the hub could not be read.
    """
    hub = imported("huggingface_hub")
    _logger.debug("reading the digests of %s at %s", model_id, model_revision)
    try:
        return hub.model_info(model_id, revision=model_revision, files_metadata=True)
    except Exception as exc:  # noqa: BLE001 — ``download``'s reason, one call over
        raise WeightsUnverifiable(
            f"could not read what the hub publishes for {model_id} at {model_revision}, and "
            f"no digests were recorded when the weights were downloaded: {exc}. Nothing was "
            "changed and nothing was removed — this is not an answer about the files on this "
            "machine. Check again where the hub can be reached"
        ) from exc


def _named(files: tuple[PublishedDigest, ...]) -> str:
    """Names rather than a count, capped because a failing disk can damage every file."""
    names = sorted(one.path for one in files)
    shown = ", ".join(names[:3])
    return shown if len(names) <= 3 else f"{shown}, and {len(names) - 3} more"


def _why_damaged(connection: InferenceConnection, found: Verification) -> str:
    files = found.damaged + found.missing
    plural = "file does" if len(files) == 1 else "files do"
    return (
        f"{len(files)} {plural} not match what the hub published for "
        f"{connection.model_id} at {connection.model_revision} ({_named(files)}). "
        f"Nothing was removed from the shared cache; {connection.name!r} is back to not set "
        "up. Run its download_weights action with repair to re-fetch exactly those files"
    )


def _why_incomplete(connection: InferenceConnection, found: Verification) -> str:
    plural = "file is" if len(found.missing) == 1 else "files are"
    return (
        f"{len(found.missing)} {plural} missing from the cached snapshot of "
        f"{connection.model_id} at {connection.model_revision} ({_named(found.missing)}); "
        f"nothing present is damaged. {connection.name!r} is back to not set up; run its "
        "download_weights action to fetch what is missing"
    )
