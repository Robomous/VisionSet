# usage: from visionset.kernel.services.keyframe_service import KeyframeService
"""Keyframes: the judged annotations a sequence can start from.

A keyframe is read, never written: it names an existing annotation at a frame
occurrence and the revision of the content judged. The asset's progress in this
job must record that a person judged its labels (``KEYFRAME_WITHHOLDINGS``):
``annotated``, ``review_pending`` or ``accepted``; unlike a track's observation the asset need
not be writable. A finished job or a batch not open for annotation offers none.
Each call reads one snapshot of the store, so the job's progress and the
annotations it judges are of the same moment. Nothing is stored, and no progress
or ``touched_at`` moves.

Composition follows ``TrackService``: an open ``WorkspaceService`` and nothing
else.
"""

from __future__ import annotations

from uuid import UUID

from visionset.kernel.domain import (
    Annotation,
    AnnotationJob,
    FrameOccurrence,
    Keyframe,
    annotation_revision,
)
from visionset.kernel.errors import (
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    FrameOccurrenceNotFound,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    SourceNotFound,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services._occurrence_judgment import (
    require_keyframe_asset,
    require_keyframe_at_occurrence,
)
from visionset.kernel.services.annotation_service import AnnotationService
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.source_service import SourceService
from visionset.kernel.services.workspace_service import WorkspaceService


class KeyframeService:
    """Read the keyframes of one workspace's sequences."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._sources = SourceService(workspace)
        self._annotations = AnnotationService(workspace)

    def resolve(
        self,
        job_id: UUID,
        occurrence_id: UUID,
        annotation_id: UUID,
        *,
        source_id: UUID | None = None,
        label_class: str | None = None,
    ) -> Keyframe:
        """The keyframe the annotation is at the occurrence.

        ``source_id`` and ``label_class``, when given, are what the caller
        expects: a sequence of that source, a keyframe of that class.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            FrameOccurrenceNotFound: no such occurrence in the job's project.
            KeyframeSourceMismatch: ``source_id`` is given and the occurrence belongs to another.
            AnnotationNotFound: no such annotation in this workspace.
            AnnotationNotAtOccurrence: the annotation sits on another asset.
            AssetNotInJob: the job does not carry the occurrence's asset.
            AssetNotJudged: ``KEYFRAME_WITHHOLDINGS`` withholds the asset at its progress:
                ``unannotated`` or ``pre_labeled``, whose labels nobody has judged here.
            AssetNotWritable: the asset was skipped.
            KeyframeClassMismatch: ``label_class`` is given and the annotation is another class.
            WorkspaceCorrupt: the job's task group is gone.
        """
        with self._workspace.unit_of_work() as uow:
            job, project_id = self._open(uow, job_id)
            occurrence = uow.frame_occurrences.get(occurrence_id)
            source = None if occurrence is None else uow.sources.get(occurrence.source_id)
            if occurrence is None or source is None or source.project_id != project_id:
                raise FrameOccurrenceNotFound(
                    f"no frame occurrence {occurrence_id} in project {project_id}"
                )
            if source_id is not None and occurrence.source_id != source_id:
                raise KeyframeSourceMismatch(
                    f"occurrence {occurrence.id} belongs to source {occurrence.source_id}, "
                    f"not source {source_id}"
                )
            annotation = self._annotations.require_annotation(uow, annotation_id)
            require_keyframe_at_occurrence(job, occurrence, annotation)
            if label_class is not None and annotation.label_class != label_class:
                raise KeyframeClassMismatch(
                    f"annotation {annotation.id} is {annotation.label_class!r}, not {label_class!r}"
                )
            return _keyframe(occurrence, annotation)

    def list(
        self, job_id: UUID, source_id: UUID, *, label_class: str | None = None
    ) -> list[Keyframe]:
        """Every keyframe of the source this job can offer, in occurrence position order.

        An occurrence whose asset the job does not carry, whose labeling is
        over or whose labels are unjudged offers none; it is skipped, not
        refused. An asset shown at two occurrences yields a keyframe at each.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            SourceNotFound: no such source in the job's project.
            WorkspaceCorrupt: the job's task group is gone.
        """
        with self._workspace.unit_of_work() as uow:
            job, project_id = self._open(uow, job_id)
            source = self._sources.require_source(uow, source_id)
            if source.project_id != project_id:
                raise SourceNotFound(f"no source {source_id} in project {project_id}")
            keyframes: list[Keyframe] = []
            for occurrence in sorted(uow.frame_occurrences.list(source_id), key=_position):
                if not _judged(job, occurrence):
                    continue
                keyframes.extend(
                    _keyframe(occurrence, annotation)
                    for annotation in uow.annotations.list(occurrence.asset_id)
                    if label_class is None or annotation.label_class == label_class
                )
            return keyframes

    def _open(self, uow: UnitOfWork, job_id: UUID) -> tuple[AnnotationJob, UUID]:
        uow.read_snapshot()
        job = self._jobs.require_job(uow, job_id)
        batch = self._jobs.require_open_batch(uow, job)
        self._jobs.require_open_job(job)
        return job, batch.project_id


def _position(occurrence: FrameOccurrence) -> int:
    return occurrence.position


def _judged(job: AnnotationJob, occurrence: FrameOccurrence) -> bool:
    try:
        require_keyframe_asset(job, occurrence.asset_id)
    except (AssetNotInJob, AssetNotWritable, AssetNotJudged):
        return False
    return True


def _keyframe(occurrence: FrameOccurrence, annotation: Annotation) -> Keyframe:
    return Keyframe(
        source_id=occurrence.source_id,
        occurrence_id=occurrence.id,
        position=occurrence.position,
        asset_id=occurrence.asset_id,
        annotation_id=annotation.id,
        label_class=annotation.label_class,
        geometry_type=annotation.geometry.type,
        revision=annotation_revision(annotation),
    )
