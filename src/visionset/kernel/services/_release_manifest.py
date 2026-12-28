"""Reading a stored release manifest: the one spelling, for every service that needs one."""

from __future__ import annotations

import json

from pydantic import ValidationError

from visionset.kernel.domain import Manifest, Release
from visionset.kernel.errors import WorkspaceCorrupt
from visionset.kernel.ports import BlobStore


def read_blob(blobs: BlobStore, content_hash: str, subject: str) -> bytes:
    """The bytes under that hash, or say what is missing in domain words.

    ``BlobStore.get`` raises the stdlib ``FileNotFoundError``, which must not
    reach a caller of the kernel. The handle is closed here rather than by the
    caller: a release of ten thousand assets would be ten thousand open files
    otherwise.
    """
    try:
        with blobs.get(content_hash) as stream:
            return stream.read()
    except FileNotFoundError as exc:
        raise WorkspaceCorrupt(f"{subject} is not in the blob store") from exc


def parse_manifest(raw: bytes, subject: str) -> Manifest:
    """Read a manifest out of its own bytes, or report the workspace broken.

    Both failures are the same fault wearing different coats: the blob is not
    JSON, or it is JSON that is not a manifest — including a manifest written in
    a format this build does not read, which ``extra='forbid'`` refuses on
    purpose. Either way a release names something the workspace was supposed to
    keep intact and did not, which is corruption rather than a missing entity —
    the reading a broken parent link gets. Letting a
    ``JSONDecodeError`` or a pydantic ``ValidationError`` out would also break
    the rule that no exception from outside the kernel's vocabulary escapes it.
    """
    try:
        return Manifest.model_validate(json.loads(raw))
    except (ValidationError, ValueError) as exc:
        raise WorkspaceCorrupt(f"{subject} is not a readable manifest: {exc}") from exc


def manifest_subject(release: Release) -> str:
    return f"the manifest of release {release.tag!r} ({release.manifest_hash})"


def read_manifest(blobs: BlobStore, release: Release) -> Manifest:
    """The document this release names, parsed."""
    subject = manifest_subject(release)
    return parse_manifest(read_blob(blobs, release.manifest_hash, subject), subject)
