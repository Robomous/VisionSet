# usage: from visionset.kernel.domain import BackupManifest, WorkspaceVerification
"""A workspace backup: a directory whose manifest names every file and its digest.

The format is decided in
``docs/content/architecture/decisions/a-workspace-backup-is-a-verified-directory.md``.
A backup holds ``visionset.db`` (a consistent snapshot), ``blobs/``, ``exports/``
and ``backup-manifest.json``; the manifest is written last, so a directory without
one was never a finished backup.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from visionset.kernel.domain.layout import BACKUP_MANIFEST_FILENAME as BACKUP_MANIFEST_FILENAME
from visionset.kernel.domain.layout import (
    BLOBS_DIRNAME,
    DB_FILENAME,
    EXPORTS_DIRNAME,
    blob_digest_at,
)

BACKUP_MANIFEST_VERSION: Final = 1

#: What ``PRAGMA integrity_check`` answers for a sound database.
DATABASE_OK: Final = "ok"


class BackupEntry(BaseModel):
    """One file of a backup, by its path relative to the backup directory."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    size: int
    sha256: str

    @field_validator("path")
    @classmethod
    def _is_workspace_content(cls, value: str) -> str:
        # A manifest is read from a directory somebody handed us, and restore
        # writes every path it names: only the three places a backup holds are
        # accepted, spelled one way, so it can write nothing else.
        if not _allowed(value):
            raise ValueError(
                f"{value!r} is not {DB_FILENAME}, a blob at its sharded path, or a file "
                f"under {EXPORTS_DIRNAME}/"
            )
        return value


def _allowed(path: str) -> bool:
    if path == DB_FILENAME:
        return True
    if "\\" in path or path != PurePosixPath(path).as_posix():
        return False
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return False
    if parts[0] == BLOBS_DIRNAME:
        return blob_digest_at("/".join(parts[1:])) is not None
    return parts[0] == EXPORTS_DIRNAME and len(parts) > 1


class BackupManifest(BaseModel):
    """What a backup holds, and what wrote it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_version: int
    visionset_version: str
    format_version: int
    created_at: datetime
    files: tuple[BackupEntry, ...]

    @model_validator(mode="after")
    def _each_path_once(self) -> BackupManifest:
        seen: set[str] = set()
        for entry in self.files:
            if entry.path in seen:
                raise ValueError(f"{entry.path!r} is listed twice")
            seen.add(entry.path)
        return self


class BackupSummary(BaseModel):
    """What one backup wrote."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    format_version: int
    visionset_version: str
    created_at: datetime
    files: int
    bytes: int
    #: Blobs the database names that the workspace did not hold, by path, previews apart.
    missing: tuple[str, ...] = ()
    #: The same for blobs only a preview names, which can be rendered again.
    missing_previews: tuple[str, ...] = ()


class RestoreSummary(BaseModel):
    """What one restore wrote, and whether opening it will migrate it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    format_version: int
    files: int
    bytes: int
    migrates_on_open: bool
    #: What a partial restore went without: blobs and exports, previews apart.
    missing: tuple[str, ...] = ()
    #: What it left out because its bytes had changed: blobs and exports, previews apart.
    mismatched: tuple[str, ...] = ()
    #: Previews left out, missing or changed, which can be rendered again.
    missing_previews: tuple[str, ...] = ()


class VerificationSubject(StrEnum):
    BACKUP = "backup"
    WORKSPACE = "workspace"


class WorkspaceVerification(BaseModel):
    """What a verification found. A report, never a refusal: damage is listed, not raised.

    For a backup, every file is re-hashed against the manifest. For a live
    workspace there is no manifest, so a blob is checked against the digest its
    name is, and ``missing`` lists blobs the database refers to that are gone.
    ``unexpected`` is a file the backup's manifest does not list, or a file in a
    workspace's blob store that is neither a blob nor a temporary.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    subject: VerificationSubject
    format_version: int | None
    files_checked: int
    missing: tuple[str, ...] = ()
    mismatched: tuple[str, ...] = ()
    unexpected: tuple[str, ...] = ()
    database: str

    @property
    def ok(self) -> bool:
        return (
            not self.missing
            and not self.mismatched
            and not self.unexpected
            and self.database == DATABASE_OK
        )
