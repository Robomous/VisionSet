# usage: from visionset.inference import propose_with_pipeline
"""Proposing through a pipeline specification, on the same stage runners the built-ins use.

``segmenter`` and ``pose`` beside a single connection are shorthand for the two
built-in specifications; a caller that writes the stages out runs the same
runner, under the same checks, and gets the same proposals for the same stages.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from uuid import UUID

from visionset.inference.pipeline import run_segmentation_pipeline
from visionset.inference.pose_pipeline import run_pose_pipeline
from visionset.inference.proposals import ProposalSet
from visionset.inference.providers import ProviderPool
from visionset.kernel.domain import (
    ComponentRole,
    GeometryType,
    LabelPolicy,
    ModelCapability,
    PipelineSpec,
    Task,
    require_runnable_pipeline,
)
from visionset.kernel.errors import InvalidPipeline
from visionset.kernel.services import WorkspaceService


def require_one_composition(pipeline: object | None, *second_stages: object | None) -> None:
    """Refuse a request naming a pipeline and also a second stage beside it.

    Raises:
        InvalidPipeline: both are named; the pipeline's stages say what runs.
    """
    if pipeline is not None and any(stage is not None for stage in second_stages):
        raise InvalidPipeline(
            "this request names a pipeline and also a segmenter or pose model beside it; name "
            "every stage in the pipeline, or use the second connection without one"
        )


def propose_with_pipeline(
    workspace: WorkspaceService,
    *,
    job_id: UUID,
    asset_id: UUID,
    pipeline: PipelineSpec,
    connection_id: UUID | None = None,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    geometries: frozenset[GeometryType] | None = None,
    classes: Collection[str] | None = None,
    class_geometries: Mapping[str, frozenset[GeometryType]] | None = None,
    minimum_confidence: float | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    class_minimum_confidence: Mapping[str, float] | None = None,
    pool: ProviderPool | None = None,
) -> ProposalSet:
    """What ``pipeline`` proposes for one asset of a job, written nowhere.

    The stages' ``minimum_confidence`` parameters are the detector's floor and the
    segmenter's; ``minimum_confidence`` here is the detector's when its stage sets
    none. ``class_minimum_confidence`` replaces the detector's floor, wherever it was
    set, for the classes named. ``connection_id``, when given, must be the detector's:
    the connection a single-model request would name. Everything else is
    :func:`~visionset.inference.propose_pipeline`'s or
    :func:`~visionset.inference.propose_pose_pipeline`'s, which are this function
    over :meth:`~visionset.kernel.domain.PipelineSpec.detector_and_segmenter` and
    :meth:`~visionset.kernel.domain.PipelineSpec.detector_and_pose`, so the same
    stages propose the same proposals, ids included.

    Raises:
        InvalidPipeline: the graph is not one chain of typed stages, a parameter
            is not replayable, ``connection_id`` is not the detector's, or
            ``minimum_confidence`` disagrees with the detector stage's.
        PipelineStageUnsupported: a composition or parameter this build does not run.
        PipelineConnectionReused: one connection runs two stages.
        PipelineRevisionMismatch: a stage's connection no longer runs its pin.
        Every other error :func:`~visionset.inference.propose_pipeline` or
        :func:`~visionset.inference.propose_pose_pipeline` raises.
    """
    require_runnable_pipeline(pipeline)
    detector = pipeline.stages[0]
    if connection_id is not None and connection_id != detector.connection_id:
        raise InvalidPipeline(
            f"the request names connection {connection_id}, but the pipeline's first stage, "
            f"{detector.id!r}, runs on {detector.connection_id}; name that one"
        )
    floor = detector.parameters.get("minimum_confidence")
    if floor is not None and minimum_confidence is not None and floor != minimum_confidence:
        raise InvalidPipeline(
            f"the request's minimum_confidence {minimum_confidence} disagrees with stage "
            f"{detector.id!r}'s {floor}; set the detector's floor in one place"
        )
    detector_floor = minimum_confidence if floor is None else float(floor)
    second = pipeline.stages[-1]
    if second.role is ComponentRole.SEGMENTER:
        return run_segmentation_pipeline(
            workspace,
            pipeline,
            job_id=job_id,
            asset_id=asset_id,
            task=task,
            prompt=prompt,
            geometries=geometries,
            classes=classes,
            class_geometries=class_geometries,
            minimum_confidence=detector_floor,
            segmenter_minimum_confidence=float(second.parameters.get("minimum_confidence", 0.0)),
            label_policy=label_policy,
            pool=pool,
            class_minimum_confidence=class_minimum_confidence,
        )
    return run_pose_pipeline(
        workspace,
        pipeline,
        job_id=job_id,
        asset_id=asset_id,
        task=task,
        prompt=prompt,
        geometries=geometries,
        classes=classes,
        class_geometries=class_geometries,
        minimum_confidence=detector_floor,
        label_policy=label_policy,
        pool=pool,
        class_minimum_confidence=class_minimum_confidence,
    )
