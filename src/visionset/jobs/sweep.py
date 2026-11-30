"""Remove the temporary files a killed process left in a workspace.

Run once when a server starts, beside the dispatcher's own orphan sweep, and
nowhere else: a read-only CLI command must not write. It removes only entries
whose names are exactly what this code's writers create, and only when nothing
has touched them for ``STALE_AFTER_S`` — so a writer that is alive right now,
in this process or another, never loses its file. Final blobs, ``uploads/`` (whose
leftovers ``visionset.server.uploads.sweep_uploads`` removes) and published
exports are never candidates.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Final

from visionset.jobs import export
from visionset.kernel.adapters.filesystem_blob_store import (
    sweep_stale_temporaries as blob_sweep,
)
from visionset.kernel.domain.layout import BLOBS_DIRNAME

_logger = logging.getLogger(__name__)

STALE_AFTER_S: Final = 24 * 60 * 60


def sweep_stale_temporaries(
    workspace_root: Path, *, older_than_s: float = STALE_AFTER_S, now: float | None = None
) -> int:
    """Remove stale blob and export temporaries; return how many entries went.

    The two sweeps are independent: one that cannot run is logged and the other still does.
    """
    removed = 0
    for name, sweep in (
        ("blob", lambda: blob_sweep(workspace_root / BLOBS_DIRNAME, older_than_s, now=now)),
        ("export", lambda: export.sweep_stale_temporaries(workspace_root, older_than_s, now=now)),
    ):
        try:
            removed += sweep()
        except OSError:
            _logger.warning("could not sweep stale %s temporaries", name, exc_info=True)
    if removed:
        _logger.info("removed %d stale temporary file(s) left by an interrupted process", removed)
    return removed
