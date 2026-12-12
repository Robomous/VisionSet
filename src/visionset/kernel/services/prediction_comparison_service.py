# usage: from visionset.kernel.services import prediction_comparison_service
"""Comparing a model's predictions with the labels a person judged in one job.

``compare`` reads the job, its progress, the occurrences and the annotations
from one snapshot and writes nothing: no annotation, progress or ``touched_at``
moves. It runs no model, so no runtime admission is consulted; the predictions
are values the caller already holds.

Ground truth is the stored labels of a unit whose asset the job records a
person judging, by the keyframe rules (``KEYFRAME_WITHHOLDINGS``): ``annotated``,
``review_pending`` or ``accepted``. Provenance does not decide it: a model's
label a person confirmed is ground truth, and a ``pre_labeled`` asset's labels
never are. A unit nobody judged is reported as skipped with its progress.

Unlike a keyframe, a comparison is not refused on a finished job or a closed
batch: it is a read, and a label outlives the work that produced it.

Composition follows ``KeyframeService``: an open ``WorkspaceService`` and nothing
else.
"""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from visionset.kernel.domain import KEYFRAME_WITHHOLDINGS, Annotation, AnnotationJob
from visionset.kernel.domain.prediction_comparison import (
    ComparedPrediction,
    MatchCriteria,
    PredictionComparison,
    PredictionSet,
    SkippedUnit,
    UnitComparison,
    compare_unit,
    comparison_report,
)
from visionset.kernel.errors import AssetNotInJob, FrameOccurrenceNotFound, SourceNotFound
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.source_service import SourceService
from visionset.kernel.services.workspace_service import WorkspaceService

_Unit = tuple[UUID, UUID, int | None]


class PredictionComparisonService:
    """Read-only comparisons of predictions with one job's judged labels."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._sources = SourceService(workspace)

    def compare(
        self,
        job_id: UUID,
        predictions: PredictionSet,
        criteria: MatchCriteria,
        *,
        source_id: UUID | None = None,
    ) -> PredictionComparison:
        """Match ``predictions`` against the job's judged labels under ``criteria``.

        Without ``source_id`` a unit is an asset the job carries, in asset id
        order, and a prediction's ``unit_id`` is an asset id. With it, a unit is
        an occurrence of that source, in position order, and ``unit_id`` is an
        occurrence id; an occurrence whose asset the job does not carry is
        skipped. Equal workspace state and inputs give an equal report,
        whatever order the predictions came in.

        Raises:
            JobNotFound: no such job in this workspace.
            WorkspaceCorrupt: the job's task group is gone.
            BatchNotFound: the job's batch is gone.
            SourceNotFound: ``source_id`` is given and names no source in the job's project.
            FrameOccurrenceNotFound: with ``source_id``, a prediction names an
                occurrence the source does not have.
            AssetNotInJob: without ``source_id``, a prediction names an asset the
                job does not carry.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._jobs.require_job(uow, job_id)
            project_id = self._jobs.batch_of(uow, job).project_id
            if source_id is None:
                units: list[_Unit] = [
                    (asset_id, asset_id, None) for asset_id in sorted(job.progress)
                ]
            else:
                units = self._occurrence_units(uow, source_id, project_id)
            grouped = _grouped(predictions, units, job, source_id)
            return self._report(uow, job, source_id, criteria, units, grouped)

    def _occurrence_units(self, uow: UnitOfWork, source_id: UUID, project_id: UUID) -> list[_Unit]:
        source = self._sources.require_source(uow, source_id)
        if source.project_id != project_id:
            raise SourceNotFound(f"no source {source_id} in project {project_id}")
        occurrences = sorted(
            uow.frame_occurrences.list(source_id), key=lambda one: (one.position, one.id)
        )
        return [(one.id, one.asset_id, one.position) for one in occurrences]

    def _report(
        self,
        uow: UnitOfWork,
        job: AnnotationJob,
        source_id: UUID | None,
        criteria: MatchCriteria,
        units: list[_Unit],
        grouped: dict[UUID, list[ComparedPrediction]],
    ) -> PredictionComparison:
        labels: dict[UUID, list[Annotation]] = {}
        compared: list[UnitComparison] = []
        skipped: list[SkippedUnit] = []
        for unit_id, asset_id, position in units:
            if asset_id not in labels:
                labels[asset_id] = uow.annotations.list(asset_id)
            progress = job.progress.get(asset_id)
            if progress is None or progress in KEYFRAME_WITHHOLDINGS:
                skipped.append(
                    SkippedUnit(
                        unit_id=unit_id,
                        asset_id=asset_id,
                        position=position,
                        progress=progress,
                        annotations=len(labels[asset_id]),
                        predictions=len(grouped[unit_id]),
                    )
                )
                continue
            compared.append(
                compare_unit(
                    unit_id=unit_id,
                    asset_id=asset_id,
                    position=position,
                    progress=progress,
                    ground_truth=labels[asset_id],
                    predictions=grouped[unit_id],
                    criteria=criteria,
                )
            )
        return comparison_report(
            job_id=job.id,
            source_id=source_id,
            criteria=criteria,
            units=compared,
            skipped=skipped,
        )


def _grouped(
    predictions: PredictionSet, units: list[_Unit], job: AnnotationJob, source_id: UUID | None
) -> dict[UUID, list[ComparedPrediction]]:
    grouped: dict[UUID, list[ComparedPrediction]] = defaultdict(list)
    known = {unit_id for unit_id, _, _ in units}
    for prediction in predictions.predictions:
        if prediction.unit_id not in known:
            if source_id is None:
                raise AssetNotInJob(f"job {job.id} does not carry asset {prediction.unit_id}")
            raise FrameOccurrenceNotFound(
                f"no frame occurrence {prediction.unit_id} in source {source_id}"
            )
        grouped[prediction.unit_id].append(prediction)
    return grouped
