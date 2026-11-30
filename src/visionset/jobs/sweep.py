"""Remove the temporary files a killed process left in a workspace.

Run once when a server starts, beside the dispatcher's own orphan sweep, and
nowhere else: a read-only CLI command must not write. It removes only entries
whose names are exactly what this code's writers create, and only when nothing
has touched them for ``STALE_AFTER_S`` — so a writer that is alive right now,
in this process or another, never loses its file. Final blobs, upload staging
and published exports are never candidates.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

from visionset.jobs import export
from visionset.kernel.adapters.filesystem_blob_store import FilesystemBlobStore
from visionset.kernel.services.workspace_service import BLOBS_DIRNAME

_logger = logging.getLogger(__name__)

STALE_AFTER_S: Final = 24 * 60 * 60


def sweep_stale_temporaries(
    workspace_root: Path, *, older_than_s: float = STALE_AFTER_S, now: float | None = None
) -> int:
    """Remove stale blob and export temporaries; return how many entries went."""
    removed = FilesystemBlobStore(workspace_root / BLOBS_DIRNAME).sweep_stale_temporaries(
        older_than_s, now=now
    )
    removed += export.sweep_stale_temporaries(workspace_root, older_than_s, now=now)
    if removed:
        _logger.info("removed %d stale temporary file(s) left by an interrupted process", removed)
    return removed
