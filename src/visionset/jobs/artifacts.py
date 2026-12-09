# usage: from visionset.jobs.artifacts import job_artifact
"""The one place a background job's artifact path is checked before a file leaves.

``GET /background-jobs/{id}/artifact`` and ``visionset background-job artifact``
both read the path from the job's own ``result``, which has been through a JSON
column; this is the single check between that value and an open file, so the two
surfaces cannot disagree about what a job may hand out.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from visionset.kernel.domain import BackgroundJob, BackgroundJobState


class ArtifactRefusal(StrEnum):
    NOT_SUCCEEDED = "not_succeeded"
    NONE_PRODUCED = "none_produced"
    GONE = "gone"


class ArtifactUnavailable(Exception):
    """A job has no artifact to give, and which of three reasons it is."""

    def __init__(self, reason: ArtifactRefusal, message: str) -> None:
        super().__init__(message)
        self.reason = reason


def job_artifact(root: Path, job: BackgroundJob) -> Path:
    """The file a succeeded job produced, inside ``root``.

    ``archive`` in the job's result is relative to the workspace root and is
    rejoined here; a stored path that resolves outside the root is refused as gone
    rather than followed.

    Raises:
        ArtifactUnavailable: the job has not succeeded, produced no file, or the
            file is no longer inside the workspace on disk.
    """
    if job.state is not BackgroundJobState.SUCCEEDED:
        raise ArtifactUnavailable(
            ArtifactRefusal.NOT_SUCCEEDED,
            f"job {job.id} is {job.state} and has produced no artifact",
        )
    relative = job.result.get("archive")
    if not isinstance(relative, str):
        raise ArtifactUnavailable(
            ArtifactRefusal.NONE_PRODUCED, f"job {job.id} produced no downloadable artifact"
        )
    path = (root / relative).resolve()
    # `is_relative_to` before `is_file`: containment must not be skipped by a missing file.
    if not path.is_relative_to(root) or not path.is_file():
        raise ArtifactUnavailable(
            ArtifactRefusal.GONE, f"the artifact for job {job.id} is no longer on disk"
        )
    return path
