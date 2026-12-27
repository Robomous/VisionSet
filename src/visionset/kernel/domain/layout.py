# usage: from visionset.kernel.domain.layout import DB_FILENAME, BLOBS_DIRNAME
"""Where things live inside a workspace directory, and inside a backup of one.

Names only, so the composition root, ``BackupService`` and the adapters can all
read them without importing each other. ``WorkspaceService``'s module re-exports
them, which is where callers have always found them.
"""

from __future__ import annotations

import re
from typing import Final

#: The metadata store. Its presence is what makes a directory a workspace.
DB_FILENAME: Final = "visionset.db"

#: SQLite's WAL sidecars, named after the database file. A clean ``close()``
#: checkpoints and removes them, so they are only ever found beside a workspace
#: that is open right now or was killed while open — but they are part of the
#: workspace either way, which is why everything that enumerates its contents
#: has to know about them.
DB_SIDECAR_FILENAMES: Final = (f"{DB_FILENAME}-wal", f"{DB_FILENAME}-shm")

#: Root of the content-addressed blob store, relative to the workspace directory.
BLOBS_DIRNAME: Final = "blobs"

#: Where the server's export jobs write, relative to the workspace directory.
#: ``ReleaseService.export`` writes here only for ``owned_by_workspace``; every
#: other caller is refused anywhere under the root.
EXPORTS_DIRNAME: Final = "exports"

#: Where ``open`` puts the backup it takes before migrating an older workspace.
#: Nothing deletes these; a backup, a verify and every sweep leave the directory alone.
BACKUPS_DIRNAME: Final = "backups"

#: Answers kept only to give them sooner. Safe to delete at any time, even while the
#: workspace is open, and never part of a backup.
DERIVED_DIRNAME: Final = "derived"

#: The one file in ``DERIVED_DIRNAME``; its rollback journal sits beside it during a write.
DERIVED_RESULTS_FILENAME: Final = "results.sqlite"

#: What marks a directory as a backup. Its presence means "restore me first":
#: a backup is never opened as a workspace, or its manifest stops matching.
BACKUP_MANIFEST_FILENAME: Final = "backup-manifest.json"

#: What a blob's temp file is called while it is being written.
BLOB_TEMP_PREFIX: Final = ".put-"

_BLOB_TEMP_NAME: Final = re.compile(r"^(?:\.put-|tmp)[a-z0-9_]{8}$")
"""``BLOB_TEMP_PREFIX`` plus ``tempfile``'s eight characters, or the bare ``tmp`` form earlier
builds left. Final blobs live two directories down, so nothing else in the root matches."""

#: An export job's staging entries under ``exports/<release_id>/``; ``visionset.jobs.export``
#: builds them.
EXPORT_TEMP_PREFIX: Final = ".tmp-"

RETIRED_EXPORT_NAME: Final = re.compile(
    rf"^{re.escape(EXPORT_TEMP_PREFIX)}(?P<format>.+)-[0-9a-f]{{32}}\.old$"
)
"""The previous export directory, kept aside while a new one is swapped in."""

_BLOB_NAME: Final = re.compile(r"^[0-9a-f]{64}$")


def is_blob_temporary_name(name: str) -> bool:
    """Whether a file directly in the blob root is a ``put`` in progress, or one a kill left."""
    return _BLOB_TEMP_NAME.match(name) is not None


def blob_digest_at(relative: str) -> str | None:
    """The digest a path under ``blobs/`` is named for, when it sits where that blob belongs."""
    parts = relative.split("/")
    if len(parts) != 3 or not _BLOB_NAME.match(parts[2]):
        return None
    name = parts[2]
    return name if parts[0] == name[:2] and parts[1] == name[2:4] else None


def blob_path(digest: str) -> str:
    """Where a blob lives, relative to the workspace or backup root."""
    return f"{BLOBS_DIRNAME}/{digest[:2]}/{digest[2:4]}/{digest}"
