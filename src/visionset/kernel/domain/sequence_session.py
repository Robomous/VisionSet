# usage: from visionset.kernel.domain import SequenceRequest, SequenceSeed, OccurrencePrediction
"""A sequence session's request and its per-frame answers; validators raise coded errors."""

from __future__ import annotations

from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.geometry import BboxGeometry, MaskGeometry
from visionset.kernel.domain.occurrence import FrameOccurrence
from visionset.kernel.domain.prediction import PredictedRegion
from visionset.kernel.domain.tracking import MAX_TRACKING_OCCURRENCES
from visionset.kernel.errors import (
    InvalidSequenceRequest,
    PromptPointOutOfBounds,
    SequenceAnswerMisaligned,
    SequenceLimitExceeded,
)

MAX_SEQUENCE_FRAMES: Final = MAX_TRACKING_OCCURRENCES
"""The most frames one session may hold."""

MAX_SEQUENCE_SEEDS: Final = 32
"""The most seeds one session may be given."""


class SequenceLimits(BaseModel):
    """The bounds one session is held to."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_frames: int = Field(default=MAX_SEQUENCE_FRAMES, ge=1, le=MAX_SEQUENCE_FRAMES)
    max_seeds: int = Field(default=MAX_SEQUENCE_SEEDS, ge=1, le=MAX_SEQUENCE_SEEDS)


class SequenceFrame(BaseModel):
    """One frame: its occurrence and bytes, with the pixel size seeds and answers use."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence: FrameOccurrence
    content: bytes
    media_type: str
    width: int = Field(ge=1)
    height: int = Field(ge=1)


SeedGeometry = Annotated[BboxGeometry | MaskGeometry, Field(discriminator="type")]
"""A box, or a mask over the whole frame."""


class SequenceSeed(BaseModel):
    """One object placed on one frame; ``object_id`` is the caller's handle."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    object_id: UUID
    occurrence_id: UUID
    label: str = Field(min_length=1)
    geometry: SeedGeometry


class SequenceRequest(BaseModel):
    """Carry these seeds through these frames, within these bounds.

    Raises:
        InvalidSequenceRequest: no frame or no seed; frames from more than one
            source, or not in strictly increasing position; a seed on a frame the
            request does not hold, or an object seeded twice on one frame.
        SequenceLimitExceeded: more frames or seeds than ``limits`` allows.
        PromptPointOutOfBounds: a seed box reaches past its frame, or a seed mask
            is not the frame's size.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    frames: tuple[SequenceFrame, ...]
    seeds: tuple[SequenceSeed, ...]
    limits: SequenceLimits = SequenceLimits()

    @model_validator(mode="after")
    def _a_bounded_ordered_seeded_run(self) -> SequenceRequest:
        if not self.frames:
            raise InvalidSequenceRequest("a sequence request holds at least one frame")
        if not self.seeds:
            raise InvalidSequenceRequest("a sequence request holds at least one seed")
        if len(self.frames) > self.limits.max_frames:
            raise SequenceLimitExceeded(
                f"{len(self.frames)} frames is over the limit of {self.limits.max_frames}"
            )
        if len(self.seeds) > self.limits.max_seeds:
            raise SequenceLimitExceeded(
                f"{len(self.seeds)} seeds is over the limit of {self.limits.max_seeds}"
            )
        source_id = self.frames[0].occurrence.source_id
        by_id: dict[UUID, SequenceFrame] = {}
        previous: int | None = None
        for frame in self.frames:
            occurrence = frame.occurrence
            if occurrence.source_id != source_id:
                raise InvalidSequenceRequest(
                    f"frames come from one source; {occurrence.id} is from {occurrence.source_id}"
                )
            if previous is not None and occurrence.position <= previous:
                raise InvalidSequenceRequest(
                    f"frames are in strictly increasing position; {occurrence.position} follows "
                    f"{previous}"
                )
            if occurrence.id in by_id:
                raise InvalidSequenceRequest(f"occurrence {occurrence.id} is in the run twice")
            previous = occurrence.position
            by_id[occurrence.id] = frame
        placed: set[tuple[UUID, UUID]] = set()
        for seed in self.seeds:
            seeded_on = by_id.get(seed.occurrence_id)
            if seeded_on is None:
                raise InvalidSequenceRequest(
                    f"seed occurrence {seed.occurrence_id} is not a frame of this request"
                )
            if (seed.object_id, seed.occurrence_id) in placed:
                raise InvalidSequenceRequest(
                    f"object {seed.object_id} is seeded twice on {seed.occurrence_id}"
                )
            placed.add((seed.object_id, seed.occurrence_id))
            require_seed_on_frame(
                seed.occurrence_id, seed.geometry, width=seeded_on.width, height=seeded_on.height
            )
        return self

    @property
    def object_ids(self) -> frozenset[UUID]:
        """Every object some seed names."""
        return frozenset(seed.object_id for seed in self.seeds)


def require_seed_on_frame(
    occurrence_id: UUID, geometry: SeedGeometry, *, width: int, height: int
) -> None:
    """Refuse a box reaching past its frame, or a mask of another size.

    Raises:
        PromptPointOutOfBounds: the seed is not on its frame.
    """
    if isinstance(geometry, MaskGeometry):
        if geometry.size != (height, width):
            raise PromptPointOutOfBounds(
                f"seed mask on {occurrence_id} is {geometry.size[1]} by {geometry.size[0]}, "
                f"and its frame is {width} by {height}"
            )
        return
    right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
    if not (0.0 <= geometry.x <= right <= width and 0.0 <= geometry.y <= bottom <= height):
        raise PromptPointOutOfBounds(
            f"seed box ({geometry.x:g}, {geometry.y:g})-({right:g}, {bottom:g}) on {occurrence_id} "
            f"is not on its frame, which is {width} by {height}"
        )


class PropagatedRegion(BaseModel):
    """Where one seeded object is on one frame, as the model claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    object_id: UUID
    region: PredictedRegion


class OccurrencePrediction(BaseModel):
    """What a session found on one frame; empty ``regions`` is an ordinary answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    asset_id: UUID
    model_ref: str
    regions: tuple[PropagatedRegion, ...] = ()

    @model_validator(mode="after")
    def _one_region_per_object(self) -> OccurrencePrediction:
        seen = [one.object_id for one in self.regions]
        if len(seen) != len(set(seen)):
            raise SequenceAnswerMisaligned(
                f"occurrence {self.occurrence_id} answers an object twice"
            )
        return self
