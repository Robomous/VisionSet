# usage: from visionset.kernel.domain import PipelineSpec, require_runnable_pipeline
"""A composite inference pipeline as a specification: ordered, typed stages, never a stored row.

A pipeline is a value a caller sends with a request, read and checked before any
connection is looked up or any model is loaded. Its id is derived from its
content, so the same stages, connections, pins and parameters are the same
pipeline wherever they are written down, and nothing has to be registered first.

Each stage reads one port and writes one: a detector reads the image and writes
boxes, a segmenter reads boxes and writes masks, a pose estimator reads boxes and
writes keypoints. The stages are listed in the order they run, each reading the
port of the one before it, and the last is the model whose output is the label.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from visionset.kernel.domain.annotation import (
    ComponentRole,
    ParameterValue,
    _require_replayable,
    _whole_floats_as_ints,
)
from visionset.kernel.errors import (
    InvalidPipeline,
    PipelineConnectionReused,
    PipelineStageUnsupported,
)

IMAGE_INPUT: Final = "image"
"""What the first stage reads: the asset's own pixels."""

MAX_PIPELINE_STAGES: Final = 8


class StagePort(StrEnum):
    """The type of what one stage hands the next."""

    IMAGE = "image"
    BOXES = "boxes"
    MASKS = "masks"
    KEYPOINTS = "keypoints"


ROLE_PORTS: Final[Mapping[ComponentRole, tuple[StagePort, StagePort]]] = {
    ComponentRole.DETECTOR: (StagePort.IMAGE, StagePort.BOXES),
    ComponentRole.SEGMENTER: (StagePort.BOXES, StagePort.MASKS),
    ComponentRole.POSE_ESTIMATOR: (StagePort.BOXES, StagePort.KEYPOINTS),
}
"""What each role reads and writes."""

STAGE_PARAMETERS: Final[Mapping[ComponentRole, frozenset[str]]] = {
    ComponentRole.DETECTOR: frozenset({"minimum_confidence"}),
    ComponentRole.SEGMENTER: frozenset({"minimum_confidence"}),
    ComponentRole.POSE_ESTIMATOR: frozenset(),
}
"""The parameters each role's runner reads; any other is refused."""

RUNNABLE_PIPELINES: Final = frozenset(
    {
        (ComponentRole.DETECTOR, ComponentRole.SEGMENTER),
        (ComponentRole.DETECTOR, ComponentRole.POSE_ESTIMATOR),
    }
)
"""The compositions this build runs, as roles in run order."""

_STAGE_ID = r"^[a-z][a-z0-9_-]{0,31}$"


class PipelineStage(BaseModel):
    """One stage: which role it plays, on which connection, reading which port."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=_STAGE_ID)
    role: ComponentRole
    connection_id: UUID
    #: ``image`` for the first stage, else the id of the stage whose output it reads.
    input: str = Field(default=IMAGE_INPUT, pattern=_STAGE_ID)
    #: The revision the connection must still run; ``None`` takes whatever it runs.
    model_revision: str | None = Field(default=None, min_length=1, max_length=128)
    parameters: dict[str, ParameterValue] = Field(default_factory=dict)

    @field_validator("parameters", mode="after")
    @classmethod
    def _whole_floats_are_ints(cls, value: dict[str, ParameterValue]) -> dict[str, ParameterValue]:
        return _whole_floats_as_ints(value)


class PipelineSpec(BaseModel):
    """Ordered typed stages, the last being the model whose output is the label."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stages: tuple[PipelineStage, ...] = Field(min_length=1, max_length=MAX_PIPELINE_STAGES)

    @classmethod
    def read(cls, raw: Any) -> PipelineSpec:
        """A specification as a caller sent it, parsed.

        Raises:
            InvalidPipeline: it is not a specification: not an object, an unknown
                field or role, a malformed stage id, or more than eight stages.
        """
        if isinstance(raw, PipelineSpec):
            return raw
        try:
            return cls.model_validate(raw)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(str(part) for part in error['loc']) or 'pipeline'}: {error['msg']}"
                for error in exc.errors()[:5]
            )
            raise InvalidPipeline(f"the pipeline does not parse: {problems}") from None

    @classmethod
    def detector_and_segmenter(cls, detector: UUID, segmenter: UUID) -> PipelineSpec:
        """The built-in pipeline whose detector's boxes prompt a segmenter."""
        return cls(
            stages=(
                PipelineStage(id="detector", role=ComponentRole.DETECTOR, connection_id=detector),
                PipelineStage(
                    id="segmenter",
                    role=ComponentRole.SEGMENTER,
                    connection_id=segmenter,
                    input="detector",
                ),
            )
        )

    @classmethod
    def detector_and_pose(cls, detector: UUID, pose: UUID) -> PipelineSpec:
        """The built-in pipeline whose detector's boxes prompt a pose estimator."""
        return cls(
            stages=(
                PipelineStage(id="detector", role=ComponentRole.DETECTOR, connection_id=detector),
                PipelineStage(
                    id="pose",
                    role=ComponentRole.POSE_ESTIMATOR,
                    connection_id=pose,
                    input="detector",
                ),
            )
        )

    @property
    def pipeline_id(self) -> str:
        """The SHA-256 of the canonical specification: equal content, equal id."""
        canonical = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @property
    def roles(self) -> tuple[ComponentRole, ...]:
        return tuple(stage.role for stage in self.stages)

    def stage(self, role: ComponentRole) -> PipelineStage | None:
        return next((stage for stage in self.stages if stage.role is role), None)


def require_runnable_pipeline(spec: PipelineSpec) -> None:
    """Refuse a specification this build cannot run, before anything is looked up.

    The graph is judged first, then each stage's parameters, then the
    connections, then the composition.

    Raises:
        InvalidPipeline: two stages share an id; a stage reads from itself, from
            a stage that is not there, or from ``image`` when another already
            does; the stages are not one chain from the image in the order listed
            (a cycle, a fork, or a stage nothing reaches); a role appears twice; a
            stage reads a port of the wrong type; or a parameter is not a
            replayable value or is out of its range.
        PipelineStageUnsupported: a stage takes a parameter its runner does not
            read, or the roles are not a composition this build runs.
        PipelineConnectionReused: one connection runs two stages.
    """
    stages = spec.stages
    ids = [stage.id for stage in stages]
    if len(set(ids)) != len(ids):
        raise InvalidPipeline("two stages share an id; give each stage its own")
    if IMAGE_INPUT in ids:
        raise InvalidPipeline(f"{IMAGE_INPUT!r} names the asset's pixels and cannot be a stage id")
    by_id = {stage.id: stage for stage in stages}
    for stage in stages:
        if stage.input == stage.id:
            raise InvalidPipeline(f"stage {stage.id!r} reads its own output; that is a cycle")
        if stage.input != IMAGE_INPUT and stage.input not in by_id:
            raise InvalidPipeline(
                f"stage {stage.id!r} reads {stage.input!r}, which is no stage of this pipeline"
            )
    _require_one_chain(stages)
    roles = spec.roles
    if len(set(roles)) != len(roles):
        raise InvalidPipeline("a role appears twice; each role runs once in a pipeline")
    for stage in stages:
        reads, _ = ROLE_PORTS[stage.role]
        given = (
            StagePort.IMAGE
            if stage.input == IMAGE_INPUT
            else ROLE_PORTS[by_id[stage.input].role][1]
        )
        if given is not reads:
            raise InvalidPipeline(
                f"stage {stage.id!r} is a {stage.role.value}, which reads {reads.value}, but "
                f"{stage.input!r} gives {given.value}"
            )
    for stage in stages:
        _require_parameters(stage)
    seen: dict[UUID, str] = {}
    for stage in stages:
        if stage.connection_id in seen:
            raise PipelineConnectionReused(
                f"connection {stage.connection_id} runs both stage {seen[stage.connection_id]!r} "
                f"and stage {stage.id!r}; a pipeline runs one model per stage, so name a "
                "different connection for one of them"
            )
        seen[stage.connection_id] = stage.id
    if roles not in RUNNABLE_PIPELINES:
        raise PipelineStageUnsupported(
            f"a pipeline of {' then '.join(role.value for role in roles)} is not one this "
            "build runs; a pipeline is a detector followed by one segmenter or one pose "
            "estimator. Ask a single model without a pipeline"
        )


def _require_one_chain(stages: tuple[PipelineStage, ...]) -> None:
    readers: dict[str, list[str]] = {}
    for stage in stages:
        readers.setdefault(stage.input, []).append(stage.id)
    for source, names in readers.items():
        if len(names) > 1:
            raise InvalidPipeline(
                f"{', '.join(repr(name) for name in names)} all read {source!r}; a pipeline is "
                "one chain, so each output is read by one stage"
            )
    order: list[str] = []
    current = IMAGE_INPUT
    while current in readers:
        current = readers[current][0]
        order.append(current)
    if len(order) != len(stages):
        raise InvalidPipeline(
            "the stages are not one chain from the image: "
            f"{', '.join(repr(stage.id) for stage in stages if stage.id not in order)} "
            "cannot be reached from it, which is a cycle or a stage reading nothing that runs"
        )
    if order != [stage.id for stage in stages]:
        raise InvalidPipeline(
            f"the stages run in the order {', '.join(order)}; list them in that order, so "
            "the last listed is the model whose output is the label"
        )


def _require_parameters(stage: PipelineStage) -> None:
    try:
        _require_replayable(stage.parameters)
    except ValueError as exc:
        raise InvalidPipeline(f"stage {stage.id!r}: {exc}") from None
    unknown = sorted(set(stage.parameters) - STAGE_PARAMETERS[stage.role])
    if unknown:
        accepted = sorted(STAGE_PARAMETERS[stage.role])
        raise PipelineStageUnsupported(
            f"stage {stage.id!r} is a {stage.role.value}, which takes "
            f"{', '.join(accepted) if accepted else 'no parameters'}, not {', '.join(unknown)}"
        )
    floor = stage.parameters.get("minimum_confidence")
    # The range is compared before anything converts the value: an integer past float's
    # range compares fine but overflows a conversion, and NaN fails the comparison.
    if floor is not None and (
        isinstance(floor, bool) or not isinstance(floor, int | float) or not 0.0 <= floor <= 1.0
    ):
        raise InvalidPipeline(f"stage {stage.id!r}: minimum_confidence is a number from 0 to 1")
