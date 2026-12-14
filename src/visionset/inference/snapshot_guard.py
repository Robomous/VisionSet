# usage: from visionset.inference.snapshot_guard import snapshot_lock, recorded_damage
"""Coordinating VisionSet's work over one snapshot of the shared Hub cache.

The Hub cache belongs to the runtime user and is shared by every workspace and by
other applications, so nothing here writes inside it. Both records below live in
VisionSet's metadata area beside the cache (``hub_cache.metadata_dir``), keyed by the
effective cache, the repository and the pinned revision.

**A lock per snapshot.** A download, an integrity check and a repair take it, from
any VisionSet process — a server, a worker, a terminal, another workspace — so the
three serialise over one snapshot and a check never reads a file a repair is
replacing. ``huggingface_hub`` still takes its own per-file locks for every transfer.
Other applications sharing the cache take only the library's locks: VisionSet does
not control them, and a check racing one of their transfers can report damage that
was a write in flight. Checking again settles it.

**The damage verdict.** A check that finds files which do not match their published
digests removes nothing; it records those files here. The record is what keeps a
plain download from handing the same damaged bytes back as ``ready`` (a cache hit is
returned unread), and what stops any workspace loading that snapshot until a repair,
a passing check or a download that re-reads those files clears it. Like the digest
records, it is local data: it guards against damage, not against a local writer.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import sys
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, Final

from visionset.inference.checkpoints import fetched
from visionset.inference.digests import PublishedDigest, as_entry, from_entry
from visionset.inference.hub_cache import metadata_dir
from visionset.inference.pinned_artifacts import pinned_manifest
from visionset.kernel.errors import LocalInferenceUnavailable, RuntimeRefusal

_logger: Final = logging.getLogger(__name__)

DAMAGED: Final = "damaged"
CLEARED: Final = "cleared"

_UNLOCKABLE: Final = frozenset(
    {errno.ENOLCK, errno.EBADF, errno.EINVAL, errno.EOPNOTSUPP, errno.ENOTSUP, errno.ENOSYS}
)


def _slot(kind: str, model_id: str, revision: str, suffix: str) -> Path:
    key = hashlib.sha256(f"{model_id}\0{revision}".encode()).hexdigest()[:32]
    return metadata_dir() / kind / f"{key}{suffix}"


def lock_path(model_id: str, revision: str) -> Path:
    """Where the lock for that snapshot of the current cache lives."""
    return _slot("locks", model_id, revision, ".lock")


def verdict_path(model_id: str, revision: str) -> Path:
    """Where the damage verdict for that snapshot of the current cache lives."""
    return _slot("integrity", model_id, revision, ".json")


@contextmanager
def snapshot_lock(
    model_id: str,
    revision: str,
    *,
    on_wait: Callable[[str], None] | None = None,
    wait: bool = True,
) -> Iterator[None]:
    """Hold the VisionSet lock for that snapshot while the block runs.

    Not re-entrant: a holder that asks again in the same process waits for itself.
    Where the lock file cannot be created or the file system cannot lock, the block
    runs unlocked and a warning is logged, as a cache without the lock always did.

    Raises:
        LocalInferenceUnavailable: ``wait`` is false and another operation holds it.
    """
    try:
        target = lock_path(model_id, revision)
    except RuntimeRefusal:
        # No Hub library, so no Hub cache for this run to share.
        yield
        return
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(target, os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0), 0o644)
    except OSError as exc:
        _logger.warning("running without the snapshot lock %s: %s", target, exc)
        yield
        return
    try:
        _acquire(fd, target, on_wait if wait else _refuse_to_wait(model_id, revision))
        yield
    finally:
        _release(fd)
        os.close(fd)


def _refuse_to_wait(model_id: str, revision: str) -> Callable[[str], None]:
    def refuse(_: str) -> None:
        raise LocalInferenceUnavailable(
            f"another VisionSet operation holds {model_id} at {revision}; nothing was waited for"
        )

    return refuse


if sys.platform == "win32":  # pragma: no cover - CI runs Linux only
    import msvcrt

    def _acquire(fd: int, target: Path, on_wait: Callable[[str], None] | None) -> None:
        told = False
        while True:
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                if not told and on_wait is not None:
                    on_wait("waiting for another VisionSet operation on this model to finish")
                    told = True
                try:
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                    return
                except OSError:
                    continue

    def _release(fd: int) -> None:
        with suppress(OSError):
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _acquire(fd: int, target: Path, on_wait: Callable[[str], None] | None) -> None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if on_wait is not None:
                on_wait("waiting for another VisionSet operation on this model to finish")
        except OSError as exc:
            if exc.errno not in _UNLOCKABLE:
                raise
            _logger.warning("running without the snapshot lock %s: %s", target, exc)
            return
        fcntl.flock(fd, fcntl.LOCK_EX)

    def _release(fd: int) -> None:
        with suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)


def record_damage(model_id: str, revision: str, files: Iterable[PublishedDigest]) -> Path:
    """Record that those files of that snapshot did not match. Say where."""
    return _write(model_id, revision, DAMAGED, tuple(files))


def clear_damage(model_id: str, revision: str, *, always: bool = False) -> Path | None:
    """Record that the snapshot is no longer known to be damaged.

    Written only over a damage verdict unless ``always``: a repair passes it, because
    rewriting the record is also what tells every process holding the model loaded
    that the bytes behind it changed (see :func:`verdict_stamp`).
    """
    target = verdict_path(model_id, revision)
    if not always and _status(target) != DAMAGED:
        return None
    return _write(model_id, revision, CLEARED, ())


def recorded_damage(model_id: str, revision: str) -> tuple[PublishedDigest, ...]:
    """The files the last verdict found damaged, or ``()`` when none stands.

    An unreadable record is logged and read as no verdict, the stance the digest
    records take: advisory local data never decides on its own that weights are bad.
    A file no load reads (``checkpoints.fetched``) is not damage that stands.
    """
    try:
        target = verdict_path(model_id, revision)
    except RuntimeRefusal:
        return ()
    raw = _read(target)
    if raw is None or raw.get("status") != DAMAGED:
        return ()
    try:
        files = tuple(from_entry(one) for one in raw["files"])
    except (KeyError, TypeError, ValueError) as exc:
        _logger.warning("ignoring the malformed damage verdict for %s: %s", model_id, exc)
        return ()
    if pinned_manifest(model_id, revision) is not None:
        return files
    return tuple(one for one in files if fetched(one.path))


def standing_damage_message(
    name: str, model_id: str, revision: str, files: tuple[PublishedDigest, ...]
) -> str:
    """The refusal for a connection whose snapshot a damage verdict stands against."""
    names = sorted(one.path for one in files)
    shown = ", ".join(names[:3]) + ("" if len(names) <= 3 else f", and {len(names) - 3} more")
    return (
        f"connection {name!r} cannot use {model_id} at {revision}: an integrity check found "
        f"{len(files)} damaged files in the shared Hugging Face cache ({shown}). Run its "
        "download_weights action with repair to re-fetch exactly those files; if they were "
        "repaired elsewhere, checking its integrity or downloading again clears the verdict"
    )


def verdict_stamp(model_id: str, revision: str) -> tuple[int, int] | None:
    """Identifies the current verdict record, or ``None`` when there is none.

    Every write replaces the file, so the pair changes with each verdict. A process
    keeping a model loaded keys it on this, and a verdict written by any other
    process makes the next request rebuild rather than reuse.
    """
    try:
        found = verdict_path(model_id, revision).stat()
    except OSError:
        return None
    return (found.st_ino, found.st_mtime_ns)


def _status(target: Path) -> str | None:
    raw = _read(target)
    status = None if raw is None else raw.get("status")
    return status if isinstance(status, str) else None


def _read(target: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        _logger.warning("ignoring the unreadable damage verdict %s: %s", target, exc)
        return None
    return raw if isinstance(raw, dict) else None


def _write(model_id: str, revision: str, status: str, files: tuple[PublishedDigest, ...]) -> Path:
    target = verdict_path(model_id, revision)
    payload = {
        "model_id": model_id,
        "revision": revision,
        "status": status,
        "files": [as_entry(one) for one in files],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{target.name}.{uuid.uuid4().hex}.partial")
    try:
        partial.write_text(json.dumps(payload, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(partial, target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return target
