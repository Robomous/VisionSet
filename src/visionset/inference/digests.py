# usage: from visionset.inference.digests import recorded_digests, record_digests
"""The per-file digests a pinned revision publishes, and the local record of them.

A download writes what the hub published for that commit into VisionSet's own
records directory beside the Hub cache (``hub_cache.digest_records_dir``), never into
a workspace and never inside a Hub-managed folder, and an integrity check compares
against that record. So a check needs no
network, and the reference it compares against is the one taken when the files
arrived rather than whatever the hub answers on the day of the check.

**Write once.** A commit's files never change, so neither do their digests; a record
that exists is never replaced by a later download. A later listing that disagrees is
logged and ignored rather than adopted.

**A missing or unreadable record degrades to the hub.** A snapshot downloaded before
records existed, a revision that is not a whole commit hash, or a record that does
not parse is checked against the hub's live listing, as every check was before.
Downloading the weights again writes the record for a snapshot that has none.

The record is local data and protects against a hub that changes after the
download, not against one that was already serving bad files and digests at the
time, nor against a local writer, who can edit the record as easily as the weights.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Final

from visionset.inference.checkpoints import fetched
from visionset.kernel.domain import COMMIT_PATTERN
from visionset.kernel.errors import LocalInferenceUnavailable

_logger: Final = logging.getLogger(__name__)

_MODEL_ID: Final = re.compile(r"^[A-Za-z0-9][\w.-]*(/[A-Za-z0-9][\w.-]*)?$")
_HEX: Final = {"sha256": re.compile(r"^[0-9a-f]{64}$"), "git_oid": re.compile(r"^[0-9a-f]{40}$")}


class Digest(StrEnum):
    """Which of the hub's two published digest kinds a file is checked against."""

    SHA256 = "sha256"
    """A plain SHA-256 over the file's contents. What LFS-tracked files carry."""

    GIT_OID = "git_oid"
    """SHA-1 over ``b"blob <len>\\0"`` and then the contents — a git object id."""


@dataclass(frozen=True, slots=True)
class PublishedDigest:
    """What the hub says one file of a pinned revision should hash to."""

    path: str
    """The file's name relative to the repository root, as the hub spells it."""

    digest: Digest
    """Which kind :attr:`value` is — see :class:`Digest`."""

    value: str
    """The digest itself, lowercase hexadecimal."""


@dataclass(frozen=True, slots=True)
class DigestRecord:
    """The digests recorded for one commit of one repository."""

    commit: str
    files: tuple[PublishedDigest, ...]


def listed_digests(info: Any, model_id: str, model_revision: str) -> tuple[PublishedDigest, ...]:
    """Every fetched file's digest out of a ``model_info(files_metadata=True)`` answer.

    Only files a download fetches (``checkpoints.fetched``). A file with neither
    digest kind is refused rather than skipped: passing over it would report
    "intact" about a snapshot nobody checked.

    Raises:
        LocalInferenceUnavailable: the listing is empty or did not digest every file.
    """
    files = tuple(
        one
        for one in getattr(info, "siblings", None) or ()
        if fetched(str(getattr(one, "rfilename", "")))
    )
    if not files:
        raise LocalInferenceUnavailable(
            f"the hub listed no files for {model_id} at {model_revision}, so there is "
            "nothing to check against; check the model id and the revision"
        )
    published: list[PublishedDigest] = []
    undigested: list[str] = []
    for one in files:
        name = str(getattr(one, "rfilename", "?"))
        sha256 = _lfs_sha256(getattr(one, "lfs", None))
        oid = getattr(one, "blob_id", None)
        if sha256:
            published.append(PublishedDigest(path=name, digest=Digest.SHA256, value=sha256))
        elif oid:
            published.append(PublishedDigest(path=name, digest=Digest.GIT_OID, value=str(oid)))
        else:
            undigested.append(name)
    if undigested:
        raise LocalInferenceUnavailable(
            f"the hub published no digest for {len(undigested)} of {len(files)} files in "
            f"{model_id} at {model_revision} (for example {undigested[0]!r}), so those "
            "files cannot be checked and the snapshot cannot be called intact"
        )
    return tuple(published)


def record_path(records_dir: Path, model_id: str, commit: str) -> Path | None:
    """Where that commit's record lives, or ``None`` for a name that is not safe as a path."""
    if not COMMIT_PATTERN.match(commit) or not _MODEL_ID.match(model_id) or ".." in model_id:
        return None
    folder = "models--" + model_id.replace("/", "--")
    return records_dir / folder / f"{commit}.json"


def record_digests(
    records_dir: Path, model_id: str, commit: str, digests: tuple[PublishedDigest, ...]
) -> Path | None:
    """Write that commit's record if there is none yet. Say where it is.

    ``None`` when the names cannot be used as a path. An existing record is kept,
    whatever ``digests`` says.
    """
    target = record_path(records_dir, model_id, commit)
    if target is None:
        return None
    existing = _read(target)
    if existing is not None:
        if set(existing.files) != set(digests):
            _logger.warning(
                "the hub now lists different digests for %s at %s than were recorded at "
                "download; keeping the recorded ones",
                model_id,
                commit,
            )
        return target
    payload = {
        "model_id": model_id,
        "commit": commit,
        "files": [as_entry(d) for d in digests],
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


def recorded_digests(records_dir: Path, model_id: str, model_revision: str) -> DigestRecord | None:
    """The record for that revision, or ``None`` when there is no usable one."""
    target = record_path(records_dir, model_id, model_revision)
    return None if target is None else _read(target)


def _read(target: Path) -> DigestRecord | None:
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        _logger.warning("ignoring the unreadable digest record %s: %s", target, exc)
        return None
    try:
        commit = raw["commit"]
        files = tuple(
            entry for entry in (from_entry(one) for one in raw["files"]) if fetched(entry.path)
        )
    except (KeyError, TypeError, ValueError) as exc:
        _logger.warning("ignoring the malformed digest record %s: %s", target, exc)
        return None
    if commit != target.stem or not files:
        _logger.warning("ignoring the digest record %s: it does not describe its commit", target)
        return None
    return DigestRecord(commit=commit, files=files)


def as_entry(digest: PublishedDigest) -> dict[str, str]:
    """One digest as a record stores it."""
    return {"path": digest.path, "digest": digest.digest.value, "value": digest.value}


def from_entry(raw: Any) -> PublishedDigest:
    """One stored digest, refused unless its path stays inside the repository.

    Raises:
        KeyError, TypeError, ValueError: the entry is malformed.
    """
    path, kind, value = raw["path"], Digest(raw["digest"]), raw["value"]
    if not isinstance(path, str) or not isinstance(value, str):
        raise ValueError("a path and a value must be strings")
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or "\\" in path or ".." in parts:
        raise ValueError(f"{path!r} is not a path inside the repository")
    if not _HEX[kind.value].match(value):
        raise ValueError(f"{value!r} is not a {kind.value} digest")
    return PublishedDigest(path=path, digest=kind, value=value)


def _lfs_sha256(lfs: Any) -> str | None:
    """The SHA-256 inside a sibling's LFS metadata, as an attribute or a key."""
    if lfs is None:
        return None
    found = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
    return str(found) if found else None
