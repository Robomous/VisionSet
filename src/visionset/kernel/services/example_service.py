# usage: from visionset.kernel.services.example_service import ExampleService
"""Positive and negative examples of one class in one sequence source.

``select`` reads the job, its progress, the source's occurrences, the
annotations and the pinned schema from one snapshot and writes nothing. A
positive is a judged annotation of the class at an occurrence, under the
keyframe rules (``KEYFRAME_WITHHOLDINGS``). A negative is never derived from an
absent label: only a ``NegativeExample`` the caller names is one, and it is
admitted on a judged frame, for a geometry the class declares, where it does
not coincide with a label of the class.

``verify`` reads a held set's evidence again and reports each example that was
edited, deleted, withdrawn or contradicted, and for an exhaustive set each
judged annotation it did not hold. No progress, annotation or ``touched_at``
moves in either.

Composition follows ``KeyframeService``: an open ``WorkspaceService`` and nothing
else.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from uuid import UUID

from visionset.kernel.domain import (
    Annotation,
    AnnotationExample,
    AnnotationJob,
    AnnotationSchema,
    Batch,
    ExampleChange,
    ExampleChangeKind,
    ExampleCheck,
    ExamplePolarity,
    ExampleSet,
    FrameOccurrence,
    GeometryType,
    LabelClass,
    NegativeExample,
    PositiveExampleRef,
    annotation_revision,
    example_order,
    example_set_revision,
    negative_revision,
)
from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.errors import (
    AssetNotInJob,
    AssetNotJudged,
    AssetNotWritable,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    DisallowedGeometry,
    FrameOccurrenceNotFound,
    InvalidAnnotation,
    KeyframeClassMismatch,
    KeyframeSourceMismatch,
    LabelClassNotInSchema,
    NegativeExampleContradicted,
    SourceNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services._occurrence_judgment import (
    require_keyframe_asset,
    require_keyframe_at_occurrence,
)
from visionset.kernel.services.annotation_service import (
    AnnotationService,
    require_geometry_on_asset,
)
from visionset.kernel.services.job_service import JobService
from visionset.kernel.services.source_service import SourceService
from visionset.kernel.services.workspace_service import WorkspaceService


class ExampleService:
    """Select and verify the positive and negative examples of a class in a sequence."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._jobs = JobService(workspace)
        self._sources = SourceService(workspace)
        self._annotations = AnnotationService(workspace)

    def select(
        self,
        job_id: UUID,
        source_id: UUID,
        label_class: str,
        *,
        positives: Sequence[PositiveExampleRef] | None = None,
        negatives: Sequence[NegativeExample] = (),
    ) -> ExampleSet:
        """The examples of ``label_class`` in the source, each list in position order.

        With ``positives`` ``None`` the set is exhaustive: every judged annotation
        of the class at an occurrence of the source, skipping frames the job
        cannot offer. Named positives are each refused rather than skipped. A
        repeated positive or negative counts once, and the order they were named
        in does not change the set.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            SourceNotFound: no such source in the job's project.
            LabelClassNotInSchema: the pinned version does not declare the class.
            FrameOccurrenceNotFound: a named occurrence is not in the job's project.
            KeyframeSourceMismatch: a named occurrence belongs to another source.
            AnnotationNotFound: a named annotation is not in this workspace.
            AnnotationNotAtOccurrence: a named annotation sits on another asset.
            AssetNotInJob: the job does not carry a named frame's asset.
            AssetNotJudged: a named frame is ``unannotated`` or ``pre_labeled``.
            AssetNotWritable: a named frame was skipped.
            KeyframeClassMismatch: a named annotation is of another class.
            DisallowedGeometry: a negative's geometry is not one the class declares.
            InvalidAnnotation: a negative carries a classification tag, or a geometry
                its asset's modality cannot hold.
            AnnotationGeometryOutOfBounds: a negative lies wholly outside its asset.
            CalibrationMissing: a 3D negative has no calibration or scan frame to read it in.
            CalibrationResolutionMismatch: that calibration was measured at another size.
            NegativeExampleContradicted: a negative coincides with a label of the class.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has no
                pinned schema version.
        """
        with self._workspace.unit_of_work() as uow:
            job, batch = self._open(uow, job_id)
            source = self._sources.require_source(uow, source_id)
            if source.project_id != batch.project_id:
                raise SourceNotFound(f"no source {source_id} in project {batch.project_id}")
            schema = _pinned(uow, batch)
            declared = _require_declared(schema, label_class)

            if positives is None:
                found = _every_positive(uow, job, source_id, label_class)
            else:
                found = []
                for ref in dict.fromkeys(positives):
                    occurrence = _require_occurrence(
                        uow, batch.project_id, source_id, ref.occurrence_id
                    )
                    annotation = self._annotations.require_annotation(uow, ref.annotation_id)
                    require_keyframe_at_occurrence(job, occurrence, annotation)
                    if annotation.label_class != label_class:
                        raise KeyframeClassMismatch(
                            f"annotation {annotation.id} is {annotation.label_class!r}, "
                            f"not {label_class!r}"
                        )
                    found.append(_positive(occurrence, annotation))

            stated: dict[tuple[UUID, str], AnnotationExample] = {}
            for negative in negatives:
                occurrence = _require_occurrence(
                    uow, batch.project_id, source_id, negative.occurrence_id
                )
                require_keyframe_asset(job, occurrence.asset_id)
                _require_negative_geometry(uow, declared, occurrence, negative.geometry)
                if _contradicted(uow, occurrence, label_class, negative.geometry):
                    raise NegativeExampleContradicted(
                        f"asset {occurrence.asset_id} carries a {label_class!r} label "
                        + (
                            "with this geometry"
                            if negative.geometry is not None
                            else "so the whole frame is not background"
                        )
                        + "; delete or edit the label, or state another region"
                    )
                example = _negative(occurrence, label_class, schema.version, negative.geometry)
                stated[example.key] = example

            return _set(
                job.id,
                source_id,
                label_class,
                schema.version,
                exhaustive=positives is None,
                positives=found,
                negatives=stated.values(),
            )

    def verify(self, examples: ExampleSet) -> ExampleCheck:
        """How the store now differs from what ``examples`` held, read from one snapshot.

        Raises:
            JobNotFound: no such job in this workspace.
            BatchNotInAnnotation: the job's batch is not open for annotation.
            JobFinished: the job is already completed.
            WorkspaceCorrupt: the job's task group is gone, or the open batch has no
                pinned schema version.
        """
        with self._workspace.unit_of_work() as uow:
            job, batch = self._open(uow, examples.job_id)
            schema = _pinned(uow, batch)
            declared = next(
                (one for one in schema.classes if one.name == examples.label_class), None
            )
            changes: list[ExampleChange] = []

            for held in examples.positives:
                occurrence = uow.frame_occurrences.get(held.occurrence_id)
                annotation = (
                    None if held.annotation_id is None else uow.annotations.get(held.annotation_id)
                )
                if (
                    occurrence is None
                    or occurrence.source_id != held.source_id
                    or annotation is None
                ):
                    changes.append(_change(ExampleChangeKind.DELETED, held))
                elif annotation.asset_id != occurrence.asset_id or not _offers(job, occurrence):
                    changes.append(_change(ExampleChangeKind.WITHDRAWN, held))
                elif (now := annotation_revision(annotation)) != held.revision:
                    changes.append(_change(ExampleChangeKind.EDITED, held, now))

            if examples.exhaustive and declared is not None and uow.sources.get(examples.source_id):
                held_keys = {one.key for one in examples.positives}
                changes.extend(
                    ExampleChange(
                        kind=ExampleChangeKind.ADDED,
                        polarity=ExamplePolarity.POSITIVE,
                        occurrence_id=one.occurrence_id,
                        position=one.position,
                        annotation_id=one.annotation_id,
                        held=None,
                        current=one.revision,
                    )
                    for one in _every_positive(uow, job, examples.source_id, examples.label_class)
                    if one.key not in held_keys
                )

            for held in examples.negatives:
                occurrence = uow.frame_occurrences.get(held.occurrence_id)
                if occurrence is None or occurrence.source_id != held.source_id:
                    changes.append(_change(ExampleChangeKind.DELETED, held))
                    continue
                if declared is None or not _offers(job, occurrence):
                    changes.append(_change(ExampleChangeKind.WITHDRAWN, held))
                    continue
                try:
                    _require_negative_geometry(uow, declared, occurrence, held.geometry)
                except (InvalidAnnotation, CalibrationMissing, CalibrationResolutionMismatch):
                    changes.append(_change(ExampleChangeKind.WITHDRAWN, held))
                    continue
                if _contradicted(uow, occurrence, examples.label_class, held.geometry):
                    changes.append(_change(ExampleChangeKind.CONTRADICTED, held))
                    continue
                now = negative_revision(examples.label_class, schema.version, held.geometry)
                if now != held.revision:
                    changes.append(_change(ExampleChangeKind.EDITED, held, now))

            changes.sort(key=_change_order)
            return ExampleCheck(changes=tuple(changes))

    def _open(self, uow: UnitOfWork, job_id: UUID) -> tuple[AnnotationJob, Batch]:
        uow.read_snapshot()
        job = self._jobs.require_job(uow, job_id)
        batch = self._jobs.require_open_batch(uow, job)
        self._jobs.require_open_job(job)
        return job, batch


def _pinned(uow: UnitOfWork, batch: Batch) -> AnnotationSchema:
    schema = next(
        (one for one in uow.schemas.list(batch.project_id) if one.version == batch.schema_version),
        None,
    )
    if schema is None:
        raise WorkspaceCorrupt(
            f"open batch {batch.id} pins schema version {batch.schema_version}, which is not stored"
        )
    return schema


def _require_declared(schema: AnnotationSchema, label_class: str) -> LabelClass:
    declared = next((one for one in schema.classes if one.name == label_class), None)
    if declared is None:
        known = ", ".join(repr(one.name) for one in schema.classes) or "no classes at all"
        raise LabelClassNotInSchema(
            f"class {label_class!r} is not in schema version {schema.version}, "
            f"which declares {known}"
        )
    return declared


def _require_occurrence(
    uow: UnitOfWork, project_id: UUID, source_id: UUID, occurrence_id: UUID
) -> FrameOccurrence:
    occurrence = uow.frame_occurrences.get(occurrence_id)
    source = None if occurrence is None else uow.sources.get(occurrence.source_id)
    if occurrence is None or source is None or source.project_id != project_id:
        raise FrameOccurrenceNotFound(
            f"no frame occurrence {occurrence_id} in project {project_id}"
        )
    if occurrence.source_id != source_id:
        raise KeyframeSourceMismatch(
            f"occurrence {occurrence.id} belongs to source {occurrence.source_id}, "
            f"not source {source_id}"
        )
    return occurrence


def _require_negative_geometry(
    uow: UnitOfWork, declared: LabelClass, occurrence: FrameOccurrence, geometry: Geometry | None
) -> None:
    if geometry is None:
        return
    if geometry.type is GeometryType.CLASSIFICATION_TAG:
        raise InvalidAnnotation(
            "a classification tag cannot be a negative region; state the whole frame "
            "as background by giving no geometry"
        )
    if geometry.type not in declared.geometries:
        allowed = ", ".join(one.value for one in declared.geometries)
        raise DisallowedGeometry(
            f"class {declared.name!r} accepts {allowed}, but this negative carries a "
            f"{geometry.type.value}"
        )
    require_geometry_on_asset(
        uow,
        Annotation(
            asset_id=occurrence.asset_id,
            label_class=declared.name,
            schema_version=1,
            geometry=geometry,
            provenance="human",
        ),
    )


def _contradicted(
    uow: UnitOfWork, occurrence: FrameOccurrence, label_class: str, geometry: Geometry | None
) -> bool:
    return any(
        annotation.label_class == label_class
        and (geometry is None or annotation.geometry == geometry)
        for annotation in uow.annotations.list(occurrence.asset_id)
    )


def _offers(job: AnnotationJob, occurrence: FrameOccurrence) -> bool:
    try:
        require_keyframe_asset(job, occurrence.asset_id)
    except (AssetNotInJob, AssetNotWritable, AssetNotJudged):
        return False
    return True


def _every_positive(
    uow: UnitOfWork, job: AnnotationJob, source_id: UUID, label_class: str
) -> list[AnnotationExample]:
    return [
        _positive(occurrence, annotation)
        for occurrence in uow.frame_occurrences.list(source_id)
        if _offers(job, occurrence)
        for annotation in uow.annotations.list(occurrence.asset_id)
        if annotation.label_class == label_class
    ]


def _positive(occurrence: FrameOccurrence, annotation: Annotation) -> AnnotationExample:
    return AnnotationExample(
        polarity=ExamplePolarity.POSITIVE,
        source_id=occurrence.source_id,
        occurrence_id=occurrence.id,
        position=occurrence.position,
        asset_id=occurrence.asset_id,
        annotation_id=annotation.id,
        label_class=annotation.label_class,
        schema_version=annotation.schema_version,
        geometry=annotation.geometry,
        revision=annotation_revision(annotation),
    )


def _negative(
    occurrence: FrameOccurrence, label_class: str, schema_version: int, geometry: Geometry | None
) -> AnnotationExample:
    return AnnotationExample(
        polarity=ExamplePolarity.NEGATIVE,
        source_id=occurrence.source_id,
        occurrence_id=occurrence.id,
        position=occurrence.position,
        asset_id=occurrence.asset_id,
        annotation_id=None,
        label_class=label_class,
        schema_version=schema_version,
        geometry=geometry,
        revision=negative_revision(label_class, schema_version, geometry),
    )


def _set(
    job_id: UUID,
    source_id: UUID,
    label_class: str,
    schema_version: int,
    *,
    exhaustive: bool,
    positives: Iterable[AnnotationExample],
    negatives: Iterable[AnnotationExample],
) -> ExampleSet:
    ordered_positives = tuple(sorted(positives, key=example_order))
    ordered_negatives = tuple(sorted(negatives, key=example_order))
    return ExampleSet(
        job_id=job_id,
        source_id=source_id,
        label_class=label_class,
        schema_version=schema_version,
        exhaustive=exhaustive,
        positives=ordered_positives,
        negatives=ordered_negatives,
        revision=example_set_revision(
            source_id=source_id,
            label_class=label_class,
            schema_version=schema_version,
            exhaustive=exhaustive,
            positives=ordered_positives,
            negatives=ordered_negatives,
        ),
    )


def _change(
    kind: ExampleChangeKind, held: AnnotationExample, current: str | None = None
) -> ExampleChange:
    return ExampleChange(
        kind=kind,
        polarity=held.polarity,
        occurrence_id=held.occurrence_id,
        position=held.position,
        annotation_id=held.annotation_id,
        held=held.revision,
        current=current,
    )


def _change_order(change: ExampleChange) -> tuple[int, str, str, str, str]:
    return (
        change.position,
        str(change.occurrence_id),
        change.polarity.value,
        str(change.annotation_id or ""),
        change.held or change.current or "",
    )
