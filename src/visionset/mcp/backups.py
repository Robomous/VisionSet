# usage: from visionset.mcp import backups
"""Workspace backup tools: back up, verify, restore.

None opens the workspace, because opening migrates; each hands the configured
workspace's directory to ``BackupService`` as a path. ``restore_workspace`` is a
``WRITES`` rather than a ``DESTROYS``: it writes only into a fresh directory, so
there is nothing it can overwrite.

Every path is absolute. A relative one would resolve against wherever the MCP
client happened to start this server, which the agent cannot see.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import Field

from visionset import wire
from visionset.kernel.services import WorkspaceService, resolve_workspace_root
from visionset.mcp._errors import Refusal, refused
from visionset.wire import shapes


def _relative(*paths: str | None) -> Refusal | None:
    for path in paths:
        if path is not None and not Path(path).expanduser().is_absolute():
            return refused(f"{path!r} is not an absolute path", hint="Give an absolute path.")
    return None


def backup_workspace(
    destination: Annotated[
        str,
        Field(
            description=(
                "An absolute directory path on this machine, outside the workspace, "
                "that does not exist or is empty."
            )
        ),
    ],
) -> shapes.BackupSummary | Refusal:
    """Write a verifiable backup of this workspace to a local directory.

    Safe while a server runs on the workspace: the database is copied as one
    consistent snapshot, then every blob and the exports, and a manifest naming
    each file's size and SHA-256 is written last. Uploads in progress, model
    weights and earlier backups are left out, and nothing is migrated. A
    destination that holds anything, or lies inside the workspace, is refused
    with `BACKUP_DESTINATION_REFUSED`. A blob the workspace lacks does not stop
    the backup: `missing` lists it, and a backup with any needs `partial` to be
    restored. `missing_previews` can be rendered again and never blocks a restore.
    """
    if (refusal := _relative(destination)) is not None:
        return refusal
    summary = WorkspaceService.backups().backup(resolve_workspace_root(), Path(destination))
    return wire.backup_summary(summary)


def verify_workspace(
    path: Annotated[
        str | None,
        Field(
            description=(
                "An absolute path to a backup directory, or to a workspace. "
                "Omitted, this server's own workspace."
            )
        ),
    ] = None,
) -> shapes.WorkspaceVerification | Refusal:
    """Check a backup, or a workspace, for missing, changed and unexpected files.

    Reads only. A backup is re-hashed against its manifest; a workspace's blobs
    are checked against the digests they are named for, and against the blobs
    its database refers to, and the database runs its integrity check. A
    workspace from an older VisionSet is checked as it is, not migrated. `ok` is
    false when any list is non-empty or `database` is not `ok`.
    """
    if (refusal := _relative(path)) is not None:
        return refusal
    target = Path(path) if path is not None else resolve_workspace_root()
    return wire.workspace_verification(WorkspaceService.backups().verify(target))


def restore_workspace(
    backup: Annotated[str, Field(description="The absolute path of a backup directory.")],
    destination: Annotated[
        str,
        Field(
            description=(
                "An absolute directory path for the restored workspace, which does "
                "not exist or is empty."
            )
        ),
    ],
    partial: Annotated[
        bool,
        Field(
            description=(
                "Leave out images and exports that are missing or damaged in the backup, "
                "and list them in `missing` and `mismatched`."
            )
        ),
    ] = False,
) -> shapes.RestoreSummary | Refusal:
    """Restore a backup into a fresh directory, as a workspace of its own.

    The backup is verified first and nothing is written unless every file
    matches its manifest (`BACKUP_VERIFICATION_FAILED`), except that a missing
    or damaged preview is left out and listed in `missing_previews`. `partial` also
    leaves out missing and damaged images and exports, so ask the person first. Never overwrites
    anything: a destination that holds anything is refused with
    `RESTORE_DESTINATION_REFUSED`, so restoring over the live workspace is
    impossible here — restore beside it and let a person swap the directories.
    A backup from a later VisionSet is refused with `WORKSPACE_FORMAT_TOO_NEW`;
    an older one is restored as it is and migrates when it is first opened.
    """
    if (refusal := _relative(backup, destination)) is not None:
        return refusal
    summary = WorkspaceService.backups().restore(Path(backup), Path(destination), partial=partial)
    return wire.restore_summary(summary)
