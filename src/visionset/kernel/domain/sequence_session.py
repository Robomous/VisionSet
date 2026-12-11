# usage: from visionset.kernel.domain import SequenceRequest, SequenceSeed, OccurrencePrediction
"""What a sequence session is asked, and what it answers, one frame occurrence at a time.

A single-image prompt cannot say *this object, here, now carry it forward*: that
needs an ordered run of frames and a place to start. A :class:`SequenceRequest`
is that run — one source's :class:`FrameOccurrence` values in strictly increasing
position, each with its bytes — and its :class:`SequenceSeed` values are the
starting places, a box or a mask a person reviewed on one of those frames.

**Occurrences, never assets.** Two positions holding identical bytes are two
frames here, as they are for a track, so a seed and an answer name an occurrence.

**Bounded before anything loads.** A session holds every frame's features at
once, so the request carries its limits and refuses to exceed them rather than
letting a device discover the size.

**Proposals, not labels.** An :class:`OccurrencePrediction` is stamped with the
``model_ref`` that produced it on :class:`AssetPrediction`'s terms, and nothing
here writes or edits an annotation: a seed is read, never changed.

The request's validators raise coded errors rather than ``ValueError``, so no
pydantic wrapper turns a refusal into a generic validation error.
"""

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
"""The most frames one session may hold; a tracking run's bound, so one range fits one session."""

MAX_SEQUENCE_SEEDS: Final = 32
"""The most seeds one session may be given."""


class SequenceLimits(BaseModel):
    """The resource bounds one session is held to, at most the build's own."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_frames: int = Field(default=MAX_SEQUENCE_FRAMES, ge=1, le=MAX_SEQUENCE_FRAMES)
    max_seeds: int = Field(default=MAX_SEQUENCE_SEEDS, ge=1, le=MAX_SEQUENCE_SEEDS)


class SequenceFrame(BaseModel):
    """One frame of the run: the occurrence it is, and the bytes it decoded to.

    Bytes rather than a path for ``PredictionTarget``'s reason: a session behind a
    network shares no filesystem with this machine. ``width`` and ``height`` are
    the asset's pixels, which every seed and answer on this frame is in.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence: FrameOccurrence
    content: bytes
    media_type: str
    width: int = Field(ge=1)
    height: int = Field(ge=1)


SeedGeometry = Annotated[BboxGeometry | MaskGeometry, Field(discriminator="type")]
"""Where a seed puts its object: a box, or a mask over the whole frame."""


class SequenceSeed(BaseModel):
    """One object placed on one frame of the run, from a reviewed label.

    ``object_id`` is the caller's handle for the object — a track or an
    annotation id — and every answer about it carries the same one. An object may
    be seeded on several frames, which is how a later keyframe corrects drift,
    but only once on each.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    object_id: UUID
    occurrence_id: UUID
    #: The class the object is labeled as, carried onto every answer about it.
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
            raise InvalidSequenceRequest(
                "a sequence request holds at least one seed; with none there is nothing to carry"
            )
        if len(self.frames) > self.limits.max_frames:
            raise SequenceLimitExceeded(
                f"{len(self.frames)} frames is over this session's limit of "
                f"{self.limits.max_frames}; send a shorter range"
            )
        if len(self.seeds) > self.limits.max_seeds:
            raise SequenceLimitExceeded(
                f"{len(self.seeds)} seeds is over this session's limit of "
                f"{self.limits.max_seeds}; send fewer"
            )
        source_id = self.frames[0].occurrence.source_id
        by_id: dict[UUID, SequenceFrame] = {}
        previous: int | None = None
        for frame in self.frames:
            occurrence = frame.occurrence
            if occurrence.source_id != source_id:
                raise InvalidSequenceRequest(
                    f"frames come from one source; {occurrence.id} is from {occurrence.source_id}, "
                    f"not {source_id}"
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
                    f"seed for object {seed.object_id} names occurrence {seed.occurrence_id}, "
                    "which is not a frame of this request"
                )
            if (seed.object_id, seed.occurrence_id) in placed:
                raise InvalidSequenceRequest(
                    f"object {seed.object_id} is seeded twice on occurrence {seed.occurrence_id}"
                )
            placed.add((seed.object_id, seed.occurrence_id))
            _require_seed_on_frame(seed, seeded_on)
        return self

    @property
    def object_ids(self) -> frozenset[UUID]:
        """Every object some seed names."""
        return frozenset(seed.object_id for seed in self.seeds)


def _require_seed_on_frame(seed: SequenceSeed, frame: SequenceFrame) -> None:
    geometry = seed.geometry
    width, height = frame.width, frame.height
    if isinstance(geometry, MaskGeometry):
        if geometry.size != (height, width):
            raise PromptPointOutOfBounds(
                f"the seed mask for object {seed.object_id} is {geometry.size[1]} by "
                f"{geometry.size[0]} pixels, and its frame is {width} by {height}"
            )
        return
    right, bottom = geometry.x + geometry.width, geometry.y + geometry.height
    if not (0.0 <= geometry.x <= right <= width and 0.0 <= geometry.y <= bottom <= height):
        raise PromptPointOutOfBounds(
            f"the seed box for object {seed.object_id} from ({geometry.x:g}, {geometry.y:g}) to "
            f"({right:g}, {bottom:g}) is not on its frame, which is {width} by {height} pixels"
        )


class PropagatedRegion(BaseModel):
    """Where one seeded object is on one frame, as the model claims."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    object_id: UUID
    region: PredictedRegion


class OccurrencePrediction(BaseModel):
    """Everything a session found on one frame of the run, and which model found it.

    Empty ``regions`` is an ordinary answer — every object left the frame — and
    stays distinct from a frame that was never answered.
    """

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
                f"occurrence {self.occurrence_id} answers some object more than once"
            )
        return self
