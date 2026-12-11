"""What an annotation must be before a sequence may read it at an occurrence.

One answer shared by every service that reads a judged label at a frame
occurrence, so a track's observation and a keyframe cannot disagree about it.
"""

from __future__ import annotations

from uuid import UUID

from visionset.kernel.domain import (
    ASSET_WITHHOLDINGS,
    KEYFRAME_WITHHOLDINGS,
    Annotation,
    AnnotationJob,
    AssetAction,
    FrameOccurrence,
)
from visionset.kernel.errors import AnnotationNotAtOccurrence
from visionset.kernel.services.annotation_service import (
    require_asset_in_job,
    require_writable,
)


def require_judged_asset(job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse an asset the job does not carry, whose labeling is over, or whose labels are unjudged.

    Raises:
        AssetNotInJob: the job does not carry the asset.
        AssetNotWritable: the asset's progress says its labeling is over.
        AssetNotJudged: ``ASSET_WITHHOLDINGS`` withholds ``observe`` at the asset's progress.
    """
    require_writable(job, asset_id)
    progress = job.progress[asset_id]
    withheld = ASSET_WITHHOLDINGS[AssetAction.OBSERVE].get(progress)
    if withheld is not None:
        raise withheld.refusal(
            f"asset {asset_id} in job {job.id} is {progress.value!r}: {withheld.why}"
        )


def require_annotation_at(occurrence: FrameOccurrence, annotation: Annotation) -> None:
    """Refuse an annotation that sits on another asset than the occurrence decoded to.

    Raises:
        AnnotationNotAtOccurrence: the annotation sits on another asset.
    """
    if annotation.asset_id != occurrence.asset_id:
        raise AnnotationNotAtOccurrence(
            f"annotation {annotation.id} is on asset {annotation.asset_id}, and "
            f"occurrence {occurrence.id} decoded to asset {occurrence.asset_id}"
        )


def require_judged_at_occurrence(
    job: AnnotationJob, occurrence: FrameOccurrence, annotation: Annotation
) -> None:
    """Refuse an annotation a track may not observe at the occurrence.

    Raises:
        AnnotationNotAtOccurrence: the annotation sits on another asset.
        AssetNotInJob: the job does not carry the occurrence's asset.
        AssetNotWritable: that asset's progress says its labeling is over.
        AssetNotJudged: ``ASSET_WITHHOLDINGS`` withholds ``observe`` at that progress.
    """
    require_annotation_at(occurrence, annotation)
    require_judged_asset(job, occurrence.asset_id)


def require_keyframe_asset(job: AnnotationJob, asset_id: UUID) -> None:
    """Refuse an asset whose progress in this job does not record a person judging its labels.

    A read, so the asset need not be writable: ``review_pending`` and
    ``accepted`` assets qualify.

    Raises:
        AssetNotInJob: the job does not carry the asset.
        AssetNotJudged: ``KEYFRAME_WITHHOLDINGS`` withholds it at the asset's progress.
        AssetNotWritable: the asset was skipped.
    """
    require_asset_in_job(job, asset_id)
    progress = job.progress[asset_id]
    withheld = KEYFRAME_WITHHOLDINGS.get(progress)
    if withheld is not None:
        raise withheld.refusal(
            f"asset {asset_id} in job {job.id} is {progress.value!r}: {withheld.why}"
        )


def require_keyframe_at_occurrence(
    job: AnnotationJob, occurrence: FrameOccurrence, annotation: Annotation
) -> None:
    """Refuse an annotation that is not a judged label of the occurrence's asset.

    Raises:
        AnnotationNotAtOccurrence: the annotation sits on another asset.
        AssetNotInJob: the job does not carry the occurrence's asset.
        AssetNotJudged: ``KEYFRAME_WITHHOLDINGS`` withholds it at that progress.
        AssetNotWritable: the asset was skipped.
    """
    require_annotation_at(occurrence, annotation)
    require_keyframe_asset(job, occurrence.asset_id)
