# usage: from visionset.inference.pinned_artifacts import pinned_manifest, fetch_artifact
"""Curated ONNX conversions, fetched from the project's model host by their pinned digests.

The Hugging Face Hub serves checkpoints; it does not serve an ONNX graph this
project converted from someone else's checkpoint. Such a conversion is described
by an ``onnx`` artifact manifest under ``checkpoint_manifests/``, whose revision
is derived from its files' SHA-256 (``content_revision``), and is published at
``<host>/models/<name>/<revision>/<file>``, the layout the browser models use.
``<host>`` is ``https://models.robomous.ai`` unless ``VISIONSET_MODEL_HOST`` names
a mirror of the same layout.

**The same tenancy as the Hub cache.** The files live beside it, under
``visionset-meta/<cache key>/artifacts/<model>/<revision>/``, so they share the
cache's owner, volume and lifetime and never enter a workspace. A download runs
only when somebody asks. A file already in place is kept only when its size and
SHA-256 are the pinned ones, and fetched again otherwise; a fetched file streams to
a partial file and is moved into place only when its size and SHA-256 match. So
a download that returns has hashed every file it returns. Whether a file still
matches later is the integrity check's question, which reads it through
:func:`artifact_path` like any other cached file.

Only https is spoken: the host must be an https URL, and a redirect to anything
else is refused rather than followed.
"""

from __future__ import annotations

import hashlib
import http.client
import os
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import IO, Final
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from visionset.inference.hub_cache import local_only_active, metadata_dir
from visionset.inference.manifests import manifest_for
from visionset.kernel.domain import (
    ArtifactFile,
    ArtifactKind,
    ArtifactManifest,
    DownloadSize,
    WeightsAvailability,
    WeightsCache,
)
from visionset.kernel.errors import LocalInferenceUnavailable, WeightsDamaged, WeightsIncomplete

MODEL_HOST_VARIABLE: Final = "VISIONSET_MODEL_HOST"
DEFAULT_MODEL_HOST: Final = "https://models.robomous.ai"
OFFLINE_VARIABLE: Final = "HF_HUB_OFFLINE"
READ_CHUNK: Final = 1 << 20
TIMEOUT_S: Final = 60.0


def pinned_manifest(model_id: str, revision: str) -> ArtifactManifest | None:
    """That revision's ONNX manifest, when a curated entry pins one; ``None`` otherwise."""
    manifest = manifest_for(model_id, revision)
    if manifest is None or manifest.kind is not ArtifactKind.ONNX:
        return None
    return manifest


def model_host() -> str:
    """The host curated conversions are fetched from, without a trailing slash.

    Raises:
        LocalInferenceUnavailable: the configured host is not an https URL.
    """
    host = os.environ.get(MODEL_HOST_VARIABLE, "").strip() or DEFAULT_MODEL_HOST
    if urlsplit(host).scheme != "https":
        raise LocalInferenceUnavailable(
            f"{MODEL_HOST_VARIABLE} is {host!r}; model files are fetched over https only, so "
            "name an https mirror of the model host's layout or unset the variable"
        )
    return host.rstrip("/")


def artifact_dir(manifest: ArtifactManifest) -> Path:
    """Where this artifact's files live, beside the Hub cache."""
    return metadata_dir() / "artifacts" / manifest.model_id.replace("/", "--") / manifest.revision


def artifact_path(manifest: ArtifactManifest, path: str) -> Path | None:
    """Where one listed file is on disk, or ``None`` when it is not there."""
    found = artifact_dir(manifest) / path
    return found if found.is_file() else None


def artifact_url(manifest: ArtifactManifest, file: ArtifactFile) -> str:
    name = manifest.model_id.rsplit("/", 1)[-1]
    return f"{model_host()}/models/{name}/{manifest.revision}/{file.path}"


def artifact_inventory(manifest: ArtifactManifest, *, damaged: int = 0) -> WeightsCache:
    """What is on disk of the artifact, read without hashing or a network.

    A file counts as present when its size is the pinned one; whether its bytes
    still match is the integrity check's question, whose verdict ``damaged`` is.
    """
    present = 0
    held = 0
    for file in manifest.files:
        found = artifact_path(manifest, file.path)
        if found is not None and found.stat().st_size == file.size:
            present += 1
            held += file.size
    expected = len(manifest.files)
    total = sum(file.size for file in manifest.files)
    if damaged:
        status = WeightsAvailability.DAMAGED
    elif present == expected:
        status = WeightsAvailability.AVAILABLE
    elif present == 0:
        status = WeightsAvailability.MISSING
    else:
        status = WeightsAvailability.INCOMPLETE
    return WeightsCache(
        status=status,
        files_expected=expected,
        files_missing=expected - present,
        files_damaged=damaged,
        bytes_cached=held,
        bytes_total=total,
    )


def artifact_price(manifest: ArtifactManifest) -> DownloadSize:
    """What fetching the artifact costs: the pinned sizes, less what is already here."""
    found = artifact_inventory(manifest)
    return DownloadSize(
        model_id=manifest.model_id,
        model_revision=manifest.revision,
        total_bytes=found.bytes_total or 0,
        file_count=len(manifest.files),
        cached_bytes=found.bytes_cached,
    )


def fetch_artifact(
    manifest: ArtifactManifest,
    *,
    on_bytes: Callable[[int], None] | None = None,
    only: tuple[str, ...] | None = None,
) -> Path:
    """Fetch every listed file not already in place with its pinned size and SHA-256.

    A file on disk is hashed before it is kept, so one placed by hand or left
    damaged is fetched again. ``only`` re-fetches exactly those files whatever is
    on disk: a repair.

    Raises:
        WeightsIncomplete: a file is missing or does not match, and this machine is
            offline.
        LocalInferenceUnavailable: the host could not be reached, redirected to a
            URL that is not https, or the transfer failed or ended early.
        WeightsDamaged: the host served a whole response whose size or SHA-256 is
            not the pinned one. Nothing was kept.
    """
    tell = on_bytes or (lambda _: None)
    target = artifact_dir(manifest)
    done = 0
    for file in manifest.files:
        if only is not None and file.path not in only:
            continue
        found = artifact_path(manifest, file.path)
        if only is None and found is not None and _matches(found, file):
            done += file.size
            tell(done)
            continue
        if _offline():
            state = "is not on this machine" if found is None else "on this machine does not match"
            raise WeightsIncomplete(
                f"{file.path} of {manifest.model_id} at {manifest.revision} {state} its pinned "
                f"size and SHA-256, and {OFFLINE_VARIABLE} is set, so nothing was fetched; run "
                "the download where the model host can be reached"
            )
        done = _transfer(manifest, file, target, done=done, tell=tell)
    return target


def _transfer(
    manifest: ArtifactManifest,
    file: ArtifactFile,
    target: Path,
    *,
    done: int,
    tell: Callable[[int], None],
) -> int:
    url = artifact_url(manifest, file)
    destination = target / file.path
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_name(f"{destination.name}.{uuid.uuid4().hex}.partial")
    running = hashlib.sha256()
    size = 0
    try:
        with _open(url) as response, partial.open("wb") as sink:
            declared = _declared_length(response)
            while chunk := response.read(READ_CHUNK):
                running.update(chunk)
                sink.write(chunk)
                size += len(chunk)
                tell(done + size)
        if declared is not None and size < declared:
            raise LocalInferenceUnavailable(
                f"the transfer of {file.path} of {manifest.model_id} at {manifest.revision} "
                f"from {url} ended after {size} of the {declared} bytes the host announced; "
                "nothing was kept. Try again"
            )
        if size != file.size or running.hexdigest() != file.sha256:
            raise WeightsDamaged(
                f"the model host served {file.path} of {manifest.model_id} at "
                f"{manifest.revision} as {size} bytes with SHA-256 {running.hexdigest()}, and "
                f"the curated manifest pins {file.size} bytes with SHA-256 {file.sha256}; "
                "nothing was kept. Try again, and if it repeats, the host or a proxy is "
                "serving other bytes"
            )
        os.replace(partial, destination)
    except (OSError, http.client.HTTPException) as exc:
        raise LocalInferenceUnavailable(
            f"could not fetch {file.path} of {manifest.model_id} at {manifest.revision} from "
            f"{url}: {exc}"
        ) from exc
    finally:
        partial.unlink(missing_ok=True)
    return done + size


def _matches(path: Path, file: ArtifactFile) -> bool:
    if path.stat().st_size != file.size:
        return False
    running = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(READ_CHUNK):
            running.update(chunk)
    return running.hexdigest() == file.sha256


def _declared_length(response: IO[bytes]) -> int | None:
    headers = getattr(response, "headers", None)
    value = None if headers is None else headers.get("Content-Length")
    try:
        return None if value is None else int(value)
    except ValueError:
        return None


class _InsecureRedirect(OSError):
    """The model host redirected to a URL that is not https."""


class _HttpsOnlyRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> Request | None:
        if urlsplit(newurl).scheme != "https":
            raise _InsecureRedirect(
                f"the host redirected to {newurl!r}, which is not https, and model files are "
                "fetched over https only"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER: Final = build_opener(_HttpsOnlyRedirects)


def _open(url: str) -> IO[bytes]:
    request = Request(url, headers={"User-Agent": "visionset"})
    response: IO[bytes] = _OPENER.open(request, timeout=TIMEOUT_S)
    return response


def _offline() -> bool:
    if local_only_active():
        return True
    return os.environ.get(OFFLINE_VARIABLE, "").strip().lower() in {"1", "true", "yes", "on"}
