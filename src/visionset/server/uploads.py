# usage: from visionset.server.uploads import stage
"""Where an uploaded file lands before a source is registered over it.

The kernel registers a source by **path**: `SourceService.register_images` takes
a directory that has to exist on this machine. An HTTP client has bytes. This
module is the one place that bridges the two, and it is deliberately a *server*
concern — the CLI and MCP surfaces already hold real paths and never come
through here.

**Uploads are staged content-addressed**, under ``<workspace>/uploads/<digest>/``,
where the digest names the whole part set: sha-256 over the sorted
``name:sha256`` lines. The property that buys is worth the arithmetic — the same
bytes under the same filenames land on the same path, so `SourceService`'s own
origin idempotency answers a repeated upload with the *same* `Source` instead of
a second one over a second copy.

**Nothing is held in memory whole.** Starlette spools an `UploadFile` to disk past
1 MiB and hands over a plain synchronous file object, so a ``def`` handler reads
it here in chunks straight into the staging file. ``upload.read()`` would undo
that in one line and must not appear in this module.

**What the size caps bound.** `CappedUploadRoute` bounds the body itself: a
declared ``Content-Length`` over `MAX_REQUEST_BYTES` is refused before any of it
is read, and a body that declares none (chunked) is counted as it arrives and
refused the moment it passes the cap, so Starlette never spools more than that.
The count is of the whole body, multipart framing included. `MAX_PART_BYTES`
and the request budget in `stage` then bound the staged copy part by part. Every
one of these refusals is `UploadTooLarge`, HTTP 413.

Video-import frames do **not** come through here. They are never a source's
origin — a staged directory would be a second home for bytes the blob store
already content-addresses — so ``routes/video_imports.py`` hands them straight to
the kernel.

A clip uploaded for a server-side video ingest is the one exception to "never
deleted": `stage_clip` puts it in a private ``.video-<uuid>`` directory, under the
same caps, and the job that decodes it removes that directory however the job
ends. One whose job never ran its handler is removed by `sweep_clips`. Its frames
land in the blob store; the clip itself is never kept.

**Staged uploads are never deleted**, which is the posture blobs already have
(`BlobStore` has no ``delete``). A workspace's disk grows with what was offered
to it, not only with what was kept; ``docs/content/api.md`` says so out loud rather than
implying a cleanup nothing performs. What `sweep_uploads` removes when a server
starts is only the private ``.staging-``/``.parts-`` directories a killed request
left, which no source is ever registered over.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import time
from collections.abc import Callable, Coroutine, Sequence
from collections.abc import Set as AbstractSet
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Final
from uuid import uuid4

from fastapi import HTTPException, Request, Response, UploadFile, params
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Message, Receive

from visionset.jobs.video_ingest import JOB_TYPE as VIDEO_INGEST_JOB_TYPE
from visionset.jobs.video_ingest import STAGING_PREFIX as CLIP_STAGING_PREFIX
from visionset.jobs.video_ingest import staging_in_use
from visionset.kernel.adapters.storage_faults import storage_faults
from visionset.kernel.domain import BackgroundJobState
from visionset.kernel.errors import UploadTooLarge
from visionset.kernel.services import WorkspaceService

_logger: Final = logging.getLogger(__name__)

#: Staging root, relative to the workspace directory. Server-owned: the kernel
#: neither writes nor reads it, and `WorkspaceService.open` simply tolerates it
#: the way it tolerates anything else beside the database and ``blobs/``.
UPLOADS_DIRNAME: Final = "uploads"

#: What a part is called when the client sent no usable filename.
FALLBACK_NAME: Final = "upload"

#: The most bytes one uploaded part may hold; more is refused while it is staged.
MAX_PART_BYTES: Final = 4 * 1024**3
#: The most bytes one request's parts may hold together.
MAX_REQUEST_BYTES: Final = 16 * 1024**3

_CHUNK: Final = 1024 * 1024

#: How long a staging leftover must sit untouched before `sweep_uploads` removes it.
STALE_AFTER_S: Final = 24 * 60 * 60

_PRIVATE: Final = re.compile(r"\.(?:staging|parts)-[0-9a-f]{32}")
_CLIP_DIRECTORY: Final = re.compile(rf"{re.escape(CLIP_STAGING_PREFIX)}[0-9a-f]{{32}}")

#: How long an unreferenced clip directory is left alone: past the longest a
#: request spends between staging its clip and queueing the job that names it.
CLIP_GRACE_S: Final = 10 * 60


class CappedUploadRoute(APIRoute):
    """A route whose body is refused past `MAX_REQUEST_BYTES`, declared or not.

    The body is read here, through a counting ``receive``, before FastAPI's own
    handler runs. The handler then finds the parsed form (or body) cached on the
    request. Reading it first is what keeps the refusal a 413: raised from inside
    FastAPI's parse, it would be rewritten into a bare 400.
    """

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()
        is_form = isinstance(getattr(self.body_field, "field_info", None), params.Form)

        async def capped(request: Request) -> Response:
            declared = request.headers.get("content-length", "")
            if declared.isascii() and declared.isdigit() and int(declared) > MAX_REQUEST_BYTES:
                raise _request_too_large()
            bounded = Request(request.scope, _counted(request.receive))
            try:
                if is_form:
                    await bounded.form()
                elif self.body_field is not None:
                    await bounded.body()
            except (UploadTooLarge, StarletteHTTPException):
                raise
            except Exception as exc:
                # FastAPI's own answer to a body it cannot parse (fastapi/routing.py):
                # malformed multipart and a client that disconnected mid-body are
                # the client's 400, never a 500 with an incident.
                raise HTTPException(400, "There was an error parsing the body") from exc
            return await handle(bounded)

        return capped


def _counted(receive: Receive) -> Receive:
    """``receive``, refusing the message that takes the body past `MAX_REQUEST_BYTES`."""
    seen = 0

    async def counting() -> Message:
        nonlocal seen
        message = await receive()
        if message["type"] == "http.request":
            seen += len(message.get("body", b""))
            if seen > MAX_REQUEST_BYTES:
                raise _request_too_large()
        return message

    return counting


def _request_too_large() -> UploadTooLarge:
    return UploadTooLarge(f"the upload is over the {MAX_REQUEST_BYTES} bytes a request may hold")


@dataclass(frozen=True, slots=True)
class StagedUpload:
    """A staged part set: the directory it landed in, and what is in it."""

    directory: Path
    names: tuple[str, ...]


def safe_name(filename: str | None) -> str:
    """The last component of a client-supplied filename, and nothing else.

    The path-traversal guard, and the only one needed: everything a client sends
    is reduced to a bare name before it is joined to anything. Backslashes are
    folded first because a Windows browser sends ``C:\\Users\\me\\clip.mp4`` in
    that field. A name that survives as empty, as ``.`` or ``..``, or that
    carries a NUL, is replaced rather than refused — a badly named part is not a
    reason to reject an otherwise good upload.
    """
    candidate = PurePosixPath((filename or "").replace("\\", "/")).name.strip()
    if not candidate or candidate in {".", ".."} or "\x00" in candidate:
        return FALLBACK_NAME
    return candidate


def stage(root: Path, uploads: Sequence[UploadFile]) -> StagedUpload:
    """Write every part under ``root`` and return where they landed.

    The parts go into a private ``.staging-<uuid>`` directory first, because the
    name of the final one is not known until every byte has been hashed. The
    rename is what publishes them, so a half-written upload is never a directory
    a source could be registered over.
    """
    uploads_root = root / UPLOADS_DIRNAME
    private = uuid4().hex
    staging = Path(uploads_root / f".staging-{private}")
    parts = Path(uploads_root / f".parts-{private}")
    with _faults():
        uploads_root.mkdir(parents=True, exist_ok=True)
        staging.mkdir()
        parts.mkdir()

    try:
        budget = [MAX_REQUEST_BYTES]
        written = [
            (
                safe_name(upload.filename),
                _write(parts / str(index), upload, budget),
                parts / str(index),
            )
            for index, upload in enumerate(uploads)
        ]
        # Named in (name, content) order rather than arrival order, so which of
        # two parts under one filename gets the ``-2`` cannot fork the set.
        staged: list[tuple[str, str]] = []
        taken: set[str] = set()
        for wanted, content, path in sorted(written, key=lambda part: part[:2]):
            name = _unused(wanted, taken)
            with _faults():
                path.rename(staging / name)
            staged.append((name, content))
        with _faults():
            parts.rmdir()

        target = uploads_root / _set_digest(staged)
        if target.exists():
            # Already staged by an earlier upload of the same bytes — identical
            # content, so the winner is as good as ours.
            shutil.rmtree(staging)
        else:
            try:
                os.replace(staging, target)
            except OSError:
                # A concurrent upload of the same set won the rename between the
                # check above and here. Same argument, same answer.
                shutil.rmtree(staging, ignore_errors=True)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(parts, ignore_errors=True)
        raise

    return StagedUpload(directory=target, names=tuple(name for name, _ in staged))


def stage_clip(root: Path, upload: UploadFile) -> Path:
    """Write one clip to a private directory of its own and return its path.

    Not content-addressed: the clip is never a source's origin, and the job that
    decodes it deletes the directory, so two uploads of one file must not share
    one. A part over the caps is refused while it streams, and nothing is left.
    """
    directory = root / UPLOADS_DIRNAME / f"{CLIP_STAGING_PREFIX}{uuid4().hex}"
    with _faults():
        directory.mkdir(parents=True)
    target = directory / safe_name(upload.filename)
    try:
        _write(target, upload, [MAX_REQUEST_BYTES])
    except BaseException:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    return target


def sweep_uploads(
    workspace_root: Path, *, older_than_s: float = STALE_AFTER_S, now: float | None = None
) -> int:
    """Remove the staging directories a killed request left; return how many went.

    Only direct children of ``uploads/`` named exactly as `stage` names its
    private directories, and only once nothing inside has changed for
    ``older_than_s``, so a request staging right now never loses its parts. A
    staged set, which a source may be registered over, is never a candidate.
    """
    uploads_root = workspace_root / UPLOADS_DIRNAME
    if not uploads_root.is_dir():
        return 0
    cutoff = (time.time() if now is None else now) - older_than_s
    removed = 0
    for entry in uploads_root.iterdir():
        if not _PRIVATE.fullmatch(entry.name) or entry.is_symlink() or not entry.is_dir():
            continue
        try:
            if _newest_change(entry) >= cutoff:
                continue
            shutil.rmtree(entry)
            removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            _logger.warning("could not remove the upload leftover %s", entry.name, exc_info=True)
    if removed:
        _logger.info("removed %d upload staging leftover(s) of an interrupted request", removed)
    return removed


def sweep_clips(
    workspace_root: Path,
    in_use: AbstractSet[str],
    *,
    older_than_s: float = CLIP_GRACE_S,
    now: float | None = None,
) -> int:
    """Remove the staged clips no video-ingest job will read; return how many went.

    ``in_use`` names the directories of queued and running jobs. Any other clip
    directory is one whose job was cancelled before it ran, failed without its
    handler, or never got queued, and goes once it has been idle for
    ``older_than_s`` — so a request still between staging and queueing keeps it.
    """
    uploads_root = workspace_root / UPLOADS_DIRNAME
    if not uploads_root.is_dir():
        return 0
    cutoff = (time.time() if now is None else now) - older_than_s
    removed = 0
    for entry in uploads_root.iterdir():
        if not _CLIP_DIRECTORY.fullmatch(entry.name) or entry.name in in_use:
            continue
        if entry.is_symlink() or not entry.is_dir():
            continue
        try:
            if _newest_change(entry) >= cutoff:
                continue
            shutil.rmtree(entry)
            removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            _logger.warning("could not remove the staged clip %s", entry.name, exc_info=True)
    return removed


def sweep_unused_clips(workspace: WorkspaceService, *, now: float | None = None) -> int:
    """`sweep_clips` with the queue's own answer to which clips are still needed."""
    pending = workspace.job_queue.list(
        states=(BackgroundJobState.QUEUED, BackgroundJobState.RUNNING),
        types=(VIDEO_INGEST_JOB_TYPE,),
    )
    return sweep_clips(workspace.root, staging_in_use(pending), now=now)


def _newest_change(entry: Path) -> float:
    """The latest modification or change time of ``entry`` or anything inside it."""
    newest = 0.0
    for path in (entry, *entry.rglob("*")):
        info = path.lstat()
        newest = max(newest, info.st_mtime, info.st_ctime)
    return newest


def _faults() -> AbstractContextManager[None]:
    """Report a full or refused uploads directory; the client's own bytes are not its business."""
    return storage_faults("staging an upload", "uploads directory")


def _unused(name: str, taken: set[str]) -> str:
    """``name``, or the next ``name-2``/``name-3`` that is not spoken for.

    Two parts may legitimately arrive under one filename, and a directory source
    reads its files by name — collapsing them would silently drop one. The
    suffix goes before the extension so the file still looks like what it is.
    """
    candidate = name
    stem, dot, suffix = name.partition(".")
    attempt = 1
    while candidate in taken:
        attempt += 1
        candidate = f"{stem}-{attempt}{dot}{suffix}"
    taken.add(candidate)
    return candidate


def _write(path: Path, upload: UploadFile, budget: list[int]) -> str:
    """Stream one part to ``path``, returning the sha-256 of what was written.

    ``budget`` is what the request has left; it is spent as bytes are written, so
    a part that crosses either cap is refused before the rest of it is read.
    """
    digest = hashlib.sha256()
    # Seek first for the reason `ImageProcessor`'s port docstring gives: a handle
    # is read from wherever it sits, and this one has been looked at before.
    upload.file.seek(0)
    written = 0
    with _faults():
        out = path.open("wb")
    try:
        while chunk := upload.file.read(_CHUNK):
            written += len(chunk)
            budget[0] -= len(chunk)
            if written > MAX_PART_BYTES:
                raise UploadTooLarge(f"an upload part is over the {MAX_PART_BYTES} bytes allowed")
            if budget[0] < 0:
                raise _request_too_large()
            digest.update(chunk)
            with _faults():
                out.write(chunk)
        with _faults():
            out.close()
    finally:
        out.close()
    return digest.hexdigest()


def _set_digest(staged: Sequence[tuple[str, str]]) -> str:
    """One digest naming a whole part set — the staging directory's name.

    Sorted, so the order parts arrived in cannot fork one upload into two
    directories. The name is inside the digest as well as the content: a file
    renamed is a different thing to offer a project, and a directory source
    reads its members by name.
    """
    lines = "".join(f"{name}:{content}\n" for name, content in sorted(staged))
    return hashlib.sha256(lines.encode()).hexdigest()
