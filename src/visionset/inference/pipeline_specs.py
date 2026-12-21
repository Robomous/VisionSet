# usage: from visionset.inference import validate_pipeline
"""Checking a pipeline specification against the stored connections, before any model loads.

:func:`validate_pipeline` is the one gate every pipeline passes, the built-in
detector-and-segmenter and detector-and-pose pipelines included: the graph, then
the request against the composition, then each stage's connection, its pinned
revision and the offers its family declares. It reads connections and declared
offers and builds no runner, so every refusal here arrives before inference.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from visionset.inference.prelabel import (
    OutputSelection,
    ResolvedOffers,
    effective_produces,
    resolve_offers,
    shapes_prose,
)
from visionset.inference.providers import ProviderPool, resident
from visionset.kernel.domain import (
    CompatibilityQuestion,
    ComponentRole,
    GeometryType,
    InferenceConnection,
    LabelPolicy,
    ModelCapability,
    PipelineSpec,
    ServedCapability,
    ServedFamily,
    Task,
    compatible_offers,
    require_runnable_pipeline,
    shapes_of,
)
from visionset.kernel.errors import (
    GeometryNotProduced,
    PipelineRevisionMismatch,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

SEGMENTER_OFFER: Final = CompatibilityQuestion(
    task=Task.SEGMENT, prompt=ModelCapability.BOX_SUGGEST
)
"""What a pipeline's segmenter must answer: an outline, for a box."""

POSE_OFFER: Final = CompatibilityQuestion(
    task=Task.POSE,
    prompt=ModelCapability.BOX_SUGGEST,
    geometries=frozenset({GeometryType.KEYPOINTS}),
)
"""What a pose pipeline's estimator must answer: keypoints, for a box."""

KEYPOINTS_ONLY: Final = frozenset({GeometryType.KEYPOINTS})


@dataclass(frozen=True, slots=True)
class ValidatedPipeline:
    """A pipeline every check passed, with what each stage's connection runs and is asked."""

    spec: PipelineSpec
    #: One per stage, in run order.
    connections: tuple[InferenceConnection, ...]
    #: The detector's offers under the request.
    detecting: ResolvedOffers
    #: The one offer the pipeline answers as a whole: the second stage's task,
    #: asked with the detector's prompt, producing what the label is written in.
    composite: ResolvedOffers

    @property
    def pipeline_id(self) -> str:
        return self.spec.pipeline_id

    @property
    def author(self) -> ComponentRole:
        """The role of the stage whose output is the label."""
        return self.spec.stages[-1].role


def validate_pipeline(
    workspace: WorkspaceService,
    spec: PipelineSpec,
    *,
    task: Task | None = None,
    prompt: ModelCapability | None = None,
    geometries: frozenset[GeometryType] | None = None,
    label_policy: LabelPolicy = LabelPolicy.MULTI_LABEL,
    pool: ProviderPool | None = None,
) -> ValidatedPipeline:
    """Whether this workspace can run ``spec`` for that request, answered before any model loads.

    In order: the graph (:func:`~visionset.kernel.domain.require_runnable_pipeline`),
    the request against the composition, each stage's connection in run order,
    each pinned revision, then the detector's offers through
    :func:`~visionset.inference.prelabel.resolve_offers` and the second stage's
    against the offer its role needs. ``prompt`` is the kind the detector is asked
    with: ``text_detect`` before a segmenter, and before a pose model the first
    of ``text_detect``, ``class_list`` and ``unprompted`` it answers when ``None``.

    Raises:
        InvalidPipeline: the graph is not one chain of typed stages, or a
            parameter is not a replayable value.
        PipelineStageUnsupported: a composition or a parameter this build does
            not run.
        PipelineConnectionReused: one connection runs two stages.
        UnsupportedTask: ``task`` is not the one the pipeline answers, the
            detector has no detect offer, or ``label_policy`` is ``single_label``.
        UnsupportedPrompt: ``prompt`` is not one the detector can be asked with
            here, the detector does not find boxes for it, or the second stage
            does not answer a box.
        GeometryNotProduced: ``geometries`` names a shape the pipeline does not
            write.
        InferenceConnectionNotFound: a stage names no connection.
        PipelineRevisionMismatch: a stage's connection no longer runs the
            revision it pins.
        InferenceConnectionNotSetUp: a local connection whose weights are absent.
        InferenceConnectionNotRunnable: nothing here runs that kind.
        LocalInferenceUnavailable: the optional runtime is not installed.
        WeightsDamaged: an integrity verdict stands against a cached snapshot.
    """
    require_runnable_pipeline(spec)
    author = spec.stages[-1].role
    _require_request(author, task=task, prompt=prompt, geometries=geometries)
    service = InferenceConnectionService(workspace)
    connections = tuple(service.get(stage.connection_id) for stage in spec.stages)
    for stage, connection in zip(spec.stages, connections, strict=True):
        if stage.model_revision is not None and stage.model_revision != connection.model_revision:
            raise PipelineRevisionMismatch(
                f"stage {stage.id!r} pins revision {stage.model_revision!r}, but connection "
                f"{connection.name!r} runs {connection.model_revision!r}; update the pin, or "
                "point the connection back at the pinned revision"
            )
    resolved = resident() if pool is None else pool
    detector, second = connections
    segmenting = author is ComponentRole.SEGMENTER
    detecting = resolve_offers(
        resolved.served(detector, workspace_root=workspace.root),
        OutputSelection(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT if segmenting else prompt,
            geometries=frozenset({GeometryType.BBOX}),
            label_policy=label_policy,
        ),
        connection_name=detector.name,
    )
    declared = resolved.served(second, workspace_root=workspace.root)
    if segmenting:
        produces = _produced(shapes_of(segmenter_offers(declared, second.name)), geometries)
        composite = ResolvedOffers(
            prompt=ModelCapability.TEXT_DETECT,
            offers=(
                ServedCapability(
                    task=Task.SEGMENT, prompt=ModelCapability.TEXT_DETECT, produces=produces
                ),
            ),
            produces=produces,
        )
    else:
        pose_offers(declared, second.name)
        composite = ResolvedOffers(
            prompt=detecting.prompt,
            offers=(
                ServedCapability(task=Task.POSE, prompt=detecting.prompt, produces=KEYPOINTS_ONLY),
            ),
            produces=KEYPOINTS_ONLY,
        )
    return ValidatedPipeline(
        spec=spec, connections=connections, detecting=detecting, composite=composite
    )


def _require_request(
    author: ComponentRole,
    *,
    task: Task | None,
    prompt: ModelCapability | None,
    geometries: frozenset[GeometryType] | None,
) -> None:
    if author is ComponentRole.SEGMENTER:
        if task is not None and task is not Task.SEGMENT:
            raise UnsupportedTask(
                f"a detector-and-segmenter pipeline answers segment, not {task.value}; ask the "
                "detector alone for boxes"
            )
        if prompt is not None and prompt is not ModelCapability.TEXT_DETECT:
            raise UnsupportedPrompt(
                f"a detector-and-segmenter pipeline asks its detector with text_detect, not "
                f"{prompt.value}; omit the prompt or ask with text_detect"
            )
        return
    if task is not None and task is not Task.POSE:
        raise UnsupportedTask(
            f"a detector-and-pose pipeline answers pose, not {task.value}; ask the detector "
            "alone for boxes"
        )
    if geometries is not None and geometries != KEYPOINTS_ONLY:
        raise GeometryNotProduced(
            f"a detector-and-pose pipeline writes keypoints, not "
            f"{shapes_prose(frozenset(geometries - KEYPOINTS_ONLY)) or 'nothing'}; omit the "
            "selection or ask for keypoints"
        )


def segmenter_offers(declared: ServedFamily, connection_name: str) -> tuple[ServedCapability, ...]:
    """The offers that outline a box, or the refusal saying the model cannot be a segmenter."""
    offers = compatible_offers(declared, SEGMENTER_OFFER)
    if not offers:
        raise UnsupportedPrompt(
            f"connection {connection_name!r} runs a model that cannot outline what is inside a "
            "box, so it cannot be a pipeline's segmenter; use a connection whose model is "
            "asked for segment with box_suggest"
        )
    return offers


def pose_offers(declared: ServedFamily, connection_name: str) -> tuple[ServedCapability, ...]:
    """The offers that estimate joints in a box, or the refusal saying the model cannot."""
    offers = compatible_offers(declared, POSE_OFFER)
    if not offers:
        raise UnsupportedPrompt(
            f"connection {connection_name!r} runs a model that cannot estimate the joints of a "
            "person inside a box, so it cannot be a pipeline's pose model; use a connection "
            "whose model is asked for pose with box_suggest"
        )
    return offers


def _produced(
    declared: frozenset[GeometryType], selection: frozenset[GeometryType] | None
) -> frozenset[GeometryType]:
    if selection is not None and selection - declared:
        raise GeometryNotProduced(
            f"a detector-and-segmenter pipeline writes {shapes_prose(declared)}, not "
            f"{shapes_prose(frozenset(selection - declared))}; ask the detector alone for "
            "boxes, or omit the selection"
        )
    return effective_produces(declared, selection)
