# usage: registered as job type "export.release"
"""The export handler: write a release through a format plugin, then archive it.

**This is the code that moved.** Every line below was in
``routes/releases.py::export_release``, running inside the request that asked for
it: clear the destination, call ``ReleaseService.export``, zip the result. The
route now enqueues and answers ``202``; the work is the same work.

**It is also why this package is not in the kernel.** Turning a format *name*
into an ``Exporter`` means ``visionset.formats.registry``, and import-linter
forbids ``visionset.kernel`` from importing it — the same wall that makes
``ReleaseService.export`` take an instance rather than a name. A handler that
needs a plugin therefore cannot be a kernel module, and that single fact places
``visionset.jobs`` where it is.

**Idempotent, and atomic where it matters.** The release is immutable, so a re-run
writes the same files. It never writes at the advertised paths: the output directory
and the zip are built under unique ``.tmp-`` names beside them. The directory is
swapped in first, keeping the old one aside until the new one is in place, and the
zip is renamed into place **last**, as the commit point. A failed run leaves the
earlier zips and the directory.

**The zip is named by what it holds**: ``<format>-<digest>.zip``, the digest taken over
the staged files (:func:`content_digest`). The job result names it and the download
serves it, so a later export with another target, recipe or class selection never
changes what an earlier job hands out, while repeating an export replaces its zip with
an equal one. Nothing deletes a zip, and a job whose zip was deleted answers that it is
no longer on disk. The ``<format>/`` directory is shared by every export of the format:
the last run wins and nothing serves it. Concurrent exports need no lock, since their
temp names differ. Builds before this named the zip ``<format>.zip``; those jobs still
serve it, and no run writes that name any more.

A process killed between the directory's two renames leaves no directory at the final
path, the old one surviving as ``.tmp-<format>-<token>.old``; a kill anywhere leaves
``.tmp-`` leftovers that nothing lists or serves. A server removes those a day
after their last write when it starts (:func:`sweep_stale_temporaries`).

**The destination is built here, from the workspace root, and that is what makes
clearing it safe.** ``ReleaseService.export`` will not delete under a path a
caller named — the port's contract, because the caller may have named something
it cares about. This handler owns the path: workspace root, a fixed directory
name, a release id and a format name, and nothing else is ever written there.
"""

from __future__ import annotations

import contextlib
import errno
import hashlib
import logging
import os
import re
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import JsonValue

from visionset.formats import registry
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.jobs.settings import export_budget
from visionset.kernel.adapters.storage_faults import storage_faults
from visionset.kernel.domain import (
    EXPORT_ALLOW_LOSSY_KEY,
    EXPORT_FORMAT_KEY,
    EXPORT_JOB_TYPE,
    EXPORT_RECIPE_KEY,
    EXPORT_RECIPE_NAME_KEY,
    EXPORT_RECIPE_SPEC_KEY,
    EXPORT_RELEASE_KEY,
    EXPORT_TARGET_KEY,
    ClassSelection,
    ExportResult,
    RecipeSpec,
    export_class_selection,
    export_job_payload,
)
from visionset.kernel.ports import ProgressReporter, resolve_target
from visionset.kernel.services import EXPORTS_DIRNAME, ReleaseService
from visionset.kernel.services.release_service import ExportInterrupted
from visionset.preprocessing import registry as preprocessing_registry

JOB_TYPE = EXPORT_JOB_TYPE
"""This handler's type, taken from the domain: a recipe reads its usage off these jobs."""

HANDLER = register(HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True))


def payload_for(
    release_id: UUID,
    format_name: str,
    *,
    target: str | None,
    allow_lossy: bool,
    recipe: tuple[str | None, RecipeSpec] | None = None,
    class_selection: ClassSelection | None = None,
) -> dict[str, JsonValue]:
    """The payload this handler expects. See ``export_job_payload``, which builds it."""
    return export_job_payload(
        release_id,
        format_name,
        target=target,
        allow_lossy=allow_lossy,
        recipe=recipe,
        class_selection=class_selection,
    )


_DIGEST_CHARS = 32


def archive_path(workspace_root: Path, release_id: UUID, format_name: str, digest: str) -> Path:
    """Where the archive of an export whose :func:`content_digest` is ``digest`` ends up.

    A **sibling** of the output directory rather than a file inside it, so that a
    re-export cannot sweep the previous archive into the new one.
    """
    name = f"{format_name}-{digest[:_DIGEST_CHARS]}.zip"
    return workspace_root / EXPORTS_DIRNAME / str(release_id) / name


def content_digest(root: Path, before_each: Callable[[], None]) -> str:
    """The SHA-256 of every path under ``root`` and every file's bytes, times left out.

    Covers what ``shutil.make_archive`` puts in a zip, empty directories included.
    ``before_each`` runs before each file is read, and may raise to stop.
    """
    entries: list[tuple[bytes, Path, bool]] = []
    for base, dirs, files in os.walk(root):
        for names, is_file in ((dirs, False), (files, True)):
            for name in names:
                path = Path(base, name)
                if is_file and not path.is_file():
                    continue
                entries.append((os.fsencode(path.relative_to(root).as_posix()), path, is_file))
    digest = hashlib.sha256()
    for relative, path, is_file in sorted(entries):
        digest.update(b"f" if is_file else b"d")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        if is_file:
            before_each()
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


TEMP_PREFIX = ".tmp-"
"""Marks a half-built export. A leading dot keeps it out of any listing of formats."""

_SWAP_ATTEMPTS = 5

_TEMP_NAME = re.compile(rf"^{re.escape(TEMP_PREFIX)}.+-[0-9a-f]{{32}}(?:\.zip|\.old)?$")
_RETIRED_NAME = re.compile(rf"^{re.escape(TEMP_PREFIX)}(?P<format>.+)-[0-9a-f]{{32}}\.old$")

_logger = logging.getLogger(__name__)


def _changed_at(status: os.stat_result) -> float:
    """The later of the two times; renaming an entry moves ``st_ctime`` and not ``st_mtime``."""
    return max(status.st_mtime, status.st_ctime)


def _newest_change(path: Path) -> float:
    """The latest change time at or below ``path``.

    A directory's own times move only when its direct entries do, so the walk matters.
    """
    newest = _changed_at(path.lstat())
    for base, dirs, files in os.walk(path):
        for name in (*dirs, *files):
            with contextlib.suppress(FileNotFoundError):
                newest = max(newest, _changed_at(os.lstat(os.path.join(base, name))))
    return newest


def _restore_retired(release: Path) -> None:
    """Put a retired directory back when a kill left no directory at its final path.

    A kill between the swap's two renames leaves the previous export only as
    ``.tmp-<format>-<token>.old``. That is the sole copy, so it is renamed back rather
    than swept; the newest one wins when several exist.
    """
    retired: dict[str, list[Path]] = {}
    for entry in release.iterdir():
        match = _RETIRED_NAME.match(entry.name)
        if match and entry.is_dir() and not entry.is_symlink():
            retired.setdefault(match["format"], []).append(entry)
    for format_name, candidates in retired.items():
        destination = release / format_name
        if destination.exists():
            continue
        newest = max(candidates, key=lambda path: path.lstat().st_ctime)
        try:
            os.replace(newest, destination)
        except OSError:
            _logger.warning("could not restore a retired export directory", exc_info=True)


def sweep_stale_temporaries(
    workspace_root: Path, older_than_s: float, *, now: float | None = None
) -> int:
    """Remove ``.tmp-`` staging directories, archives and retired directories nobody has touched.

    Looks only at the direct children of each ``exports/<release>/`` directory, so a
    published ``<format>/`` and its zips are never examined. Before anything is
    removed, a retired ``.old`` directory whose ``<format>/`` is missing is renamed back:
    it is the only copy of that export. Age is the latest change time of the entry or
    anything inside it. An entry that cannot be removed is logged and skipped. Returns
    how many entries were removed.
    """
    exports = workspace_root / EXPORTS_DIRNAME
    if not exports.is_dir():
        return 0
    cutoff = (time.time() if now is None else now) - older_than_s
    removed = 0
    for release in exports.iterdir():
        if release.is_symlink() or not release.is_dir():
            continue
        _restore_retired(release)
        for entry in release.iterdir():
            if not _TEMP_NAME.match(entry.name) or entry.is_symlink():
                continue
            try:
                if _newest_change(entry) >= cutoff:
                    continue
                if entry.is_dir():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
                removed += 1
            except FileNotFoundError:
                continue
            except OSError:
                _logger.warning("could not remove a stale export temporary", exc_info=True)
    return removed


def _swap_directory(staging: Path, destination: Path, retired: Path) -> None:
    """Put ``staging`` at ``destination``, keeping what was there until the new one is in.

    A rename cannot replace a non-empty directory, so the old one is renamed aside
    first. It is deleted only once ``staging`` is in place. If anything stops the move
    in, including an interrupt, the old directory is moved back. A concurrent export
    may recreate ``destination`` between the two renames (``ENOTEMPTY``/``EEXIST``);
    that is retried, since the rival's directory is itself complete, and the last swap
    wins. Only a failed restore leaves ``retired`` behind.
    """
    for attempt in range(_SWAP_ATTEMPTS):
        moved = False
        try:
            try:
                os.replace(destination, retired)
                moved = True
            except FileNotFoundError:
                pass
            os.replace(staging, destination)
        except BaseException as exc:
            raced = isinstance(exc, OSError) and exc.errno in (errno.ENOTEMPTY, errno.EEXIST)
            if raced:
                shutil.rmtree(retired, ignore_errors=True)
                if attempt < _SWAP_ATTEMPTS - 1:
                    continue
            elif moved:
                _restore(retired, destination)
            raise
        shutil.rmtree(retired, ignore_errors=True)
        return


def _restore(retired: Path, destination: Path) -> None:
    with contextlib.suppress(OSError):
        if destination.is_dir() and not any(destination.iterdir()):
            destination.rmdir()
        if not destination.exists():
            os.replace(retired, destination)


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Export the release named in ``payload`` and return where the archive is.

    ``reporter`` is asked whether to stop before starting, before every file the
    format reads and before every file written is hashed, and is told how many files
    the format has read. The ``Exporter`` port
    has no progress channel, so the kernel's own content reader is the checkpoint:
    a plugin is not asked to change. A cancelled export returns ``{}`` with
    nothing left behind, because only the staging directory was ever written.
    Progress counts distinct images read of the images handed over, which a
    format may leave out; the closing report counts every file written. The
    last chance to cancel is before the swap that publishes the directory.

    The path in ``result`` is **relative to the workspace root**, because an
    absolute one is a server-side path on the wire — the rule that keeps
    ``Source.locator`` and ``Asset.uri`` unpublished. The route that serves the
    archive rejoins it to the root it already has.
    """
    if reporter.is_cancelled():
        return {}

    release_id = UUID(str(payload[EXPORT_RELEASE_KEY]))
    format_name = str(payload[EXPORT_FORMAT_KEY])
    target_value = payload.get(EXPORT_TARGET_KEY)
    target_name = None if target_value is None else str(target_value)
    allow_lossy = bool(payload[EXPORT_ALLOW_LOSSY_KEY])
    snapshot = payload.get(EXPORT_RECIPE_KEY)
    recipe_name: str | None = None
    spec: RecipeSpec | None = None
    if isinstance(snapshot, dict):
        named = snapshot.get(EXPORT_RECIPE_NAME_KEY)
        recipe_name = None if named is None else str(named)
        spec = RecipeSpec.model_validate(snapshot[EXPORT_RECIPE_SPEC_KEY])
    class_selection = export_class_selection(payload)

    workspace = workspace_for(workspace_root)
    # Through the *module*, never ``from ... import exporters``: a module global
    # is what a test can replace, and the alternative would leave this the one
    # place an injected exporter cannot reach. It is the seam
    # ``registry.exporter()`` already uses, for the same reason.
    #
    # ``pick``, never ``exporters()[name]``: a ``KeyError`` is outside the
    # ``VisionSetError`` tree, and here it would fail a job with a traceback
    # instead of a sentence naming what is installed.
    installed = registry.exporters()
    exporter = registry.pick(installed, format_name)
    target = None if target_name is None else resolve_target(installed, target_name)[1]

    destination = workspace_root / EXPORTS_DIRNAME / str(release_id) / format_name
    token = uuid4().hex
    staging = destination.with_name(f"{TEMP_PREFIX}{format_name}-{token}")
    staged_archive = destination.with_name(f"{TEMP_PREFIX}{format_name}-{token}.zip")
    retired = destination.with_name(f"{TEMP_PREFIX}{format_name}-{token}.old")

    def stop_if_cancelled() -> None:
        if reporter.is_cancelled():
            raise ExportInterrupted

    def checkpoint(done: int, total: int) -> None:
        stop_if_cancelled()
        reporter.report(processed=done, total=total)

    try:
        result = ReleaseService(workspace, export_budget()).export(
            release_id,
            exporter,
            staging,
            allow_lossy=allow_lossy,
            owned_by_workspace=True,
            target=target,
            recipe=spec,
            recipe_name=recipe_name,
            drivers=None if spec is None else preprocessing_registry.drivers(),
            checkpoint=checkpoint,
            class_selection=class_selection,
        )
        stop_if_cancelled()
        with storage_faults("archiving the export", "exports directory"):
            digest = content_digest(staging, stop_if_cancelled)
            archive = archive_path(workspace_root, release_id, format_name, digest)
            # ``make_archive`` wants the name without the suffix and appends one.
            shutil.make_archive(str(staged_archive.with_suffix("")), "zip", root_dir=staging)
            stop_if_cancelled()
            _swap_directory(staging, destination, retired)
            os.replace(staged_archive, archive)
    except ExportInterrupted:
        return {}
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        with contextlib.suppress(FileNotFoundError):
            staged_archive.unlink()

    reporter.report(processed=result.file_count, total=result.file_count)
    return {**outcome_of(result), "archive": str(archive.relative_to(workspace_root))}


def outcome_of(result: ExportResult) -> dict[str, JsonValue]:
    """What an export came to, as this handler's ``result`` records it, less the archive."""
    return {
        "release_id": str(result.release_id),
        "format": result.format_name,
        "target": result.target,
        "file_count": result.file_count,
        "total_bytes": result.total_bytes,
        "source_file_count": result.source_file_count,
        "augmented_file_count": result.augmented_file_count,
        "recipe_hash": None if result.preprocessing is None else result.preprocessing.recipe_hash,
    }
