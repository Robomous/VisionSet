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

from pydantic import BaseModel, ConfigDict, field_validator

BACKUP_MANIFEST_FILENAME: Final = "backup-manifest.json"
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
    def _stays_inside(cls, value: str) -> str:
        # A manifest is read from a directory somebody handed us; a path that
        # escapes it would make restore read, or verify hash, a file outside.
        pure = PurePosixPath(value)
        if pure.is_absolute() or not pure.parts or ".." in pure.parts or "\\" in value:
            raise ValueError(f"{value!r} is not a relative path inside the backup")
        return value


class BackupManifest(BaseModel):
    """What a backup holds, and what wrote it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    manifest_version: int
    visionset_version: str
    format_version: int
    created_at: datetime
    files: tuple[BackupEntry, ...]


class BackupSummary(BaseModel):
    """What one backup wrote."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    format_version: int
    visionset_version: str
    created_at: datetime
    files: int
    bytes: int


class RestoreSummary(BaseModel):
    """What one restore wrote, and whether opening it will migrate it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    format_version: int
    files: int
    bytes: int
    migrates_on_open: bool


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
