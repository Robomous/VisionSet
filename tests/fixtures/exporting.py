"""Exporting through the service when the format may write none of the release's labels."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from visionset.kernel.domain import ClassExportStatus, ExportCompatibility
from visionset.kernel.errors import ExportSourceUnreadable
from visionset.kernel.ports import Exporter
from visionset.kernel.services import ReleaseService

#: What the refusal of an export writing no label says.
WRITES_NO_LABEL = "would write none of the"


def writes_no_label(report: ExportCompatibility) -> bool:
    """Whether the report drops every label the release holds."""
    return bool(report.excluded_annotations) and not any(
        row.annotations and row.status is not ClassExportStatus.DROPPED for row in report.classes
    )


def export_or_refused(
    releases: ReleaseService, release_id: UUID, exporter: Exporter, dest: Path, **options: Any
) -> ExportCompatibility:
    """The consented export's report, or, for one writing no label, its refusal's report.

    A refused export writes nothing, not even the destination; the report it
    returns is ``check_export``'s, which a refusal does not change.
    """
    report = releases.check_export(release_id, exporter, target=options.get("target"))
    if not writes_no_label(report):
        return releases.export(
            release_id, exporter, dest, allow_lossy=True, **options
        ).compatibility
    with pytest.raises(ExportSourceUnreadable, match=WRITES_NO_LABEL):
        releases.export(release_id, exporter, dest, allow_lossy=True, **options)
    assert not dest.exists()
    return report
