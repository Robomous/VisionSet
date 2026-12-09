# usage: from visionset.kernel.domain import TrackingMode, SequenceRange, associate
"""Sequence-aware tracking: a model's per-frame answers linked into proposed tracks.

**An offer answers one image; a tracking mode is a workflow over a sequence.**
Nothing here is an offer, and no family's offers change: detection-based
association asks an ordinary ``(detect, *, bbox)`` offer once per frame and links
the boxes afterwards, deterministically and without a model. Prompted mask
propagation would need a model that carries its own memory from frame to frame,
which no admitted driver serves, so it is named and refused rather than implied.

**A run proposes; only a person's acceptance writes.** A track proposal is a
value, like a single-image ``Proposal``: its frames' annotation ids and its own
id are derived from what it says and from :class:`TrackProposalOrigin`, so an
acceptance sends it back unchanged and the ids are derived again. ``pre_labeled``
model output carries no track, so a proposed track only lands through a reviewed
acceptance.

**Occurrences, never assets.** A frame is a :class:`FrameOccurrence`, so two
positions holding identical bytes are two frames with two annotation ids, even
though the detector is asked about those bytes once.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from visionset.kernel.domain.geometry import BboxGeometry
from visionset.kernel.domain.occurrence import FrameOccurrence
from visionset.kernel.domain.offers import ModelCapability
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.errors import InvalidSequenceRange, TrackingModeUnsupported

TRACK_PROPOSAL_NAMESPACE: Final = UUID("0b8f5d3e-4c1a-5e27-9f60-2a7d1c84e9b3")
"""The UUIDv5 namespace track proposal ids are derived in. Changing it orphans every proposal."""

ASSOCIATION_ALGORITHM: Final = "greedy_iou_v1"
"""The association rule a proposal was linked by, recorded in its origin."""

MAX_TRACKING_OCCURRENCES: Final = 300
"""The most occurrences one run may cover, so its answer stays a bounded job result."""

MAX_DETECTIONS_PER_FRAME: Final = 100
"""The most boxes of one frame association links; the rest, least confident, are dropped."""

MAX_ASSOCIATION_GAP: Final = 30
"""The longest run of positions a track may be missing from and still continue."""

TRACK_PROPOSAL_JOB_TYPE: Final = "annotation.track_proposal"
"""The background job that runs a tracking workflow over one sequence range of one job."""


class TrackingMode(StrEnum):
    """How a sequence is tracked: linking per-frame detections, or carrying a mask forward."""

    #: Detect on every frame independently, then link boxes from frame to frame.
    DETECTION_ASSOCIATION = "detection_association"
    #: Carry a prompted mask through the frames with the model's own memory. Not served.
    MASK_PROPAGATION = "mask_propagation"


SUPPORTED_TRACKING_MODES: Final[frozenset[TrackingMode]] = frozenset(
    {TrackingMode.DETECTION_ASSOCIATION}
)

_UNSUPPORTED_WHY: Final[Mapping[TrackingMode, str]] = {
    TrackingMode.MASK_PROPAGATION: (
        "no admitted driver propagates a prompted mask through a sequence: the SAM 2.1 "
        "checkpoints are served through the single-image point-prompt path only, and the "
        "model provider contract has no sequence prompt; use detection_association"
    ),
}


def require_supported_mode(mode: TrackingMode) -> None:
    """Refuse a tracking mode this build does not run.

    Raises:
        TrackingModeUnsupported: the mode is named but not served.
    """
    if mode not in SUPPORTED_TRACKING_MODES:
        raise TrackingModeUnsupported(
            f"tracking mode {mode.value!r} is not supported: "
            f"{_UNSUPPORTED_WHY.get(mode, 'it is not served')}"
        )


class SequenceRange(BaseModel):
    """Positions ``start`` to ``end`` of one sequence source, both inclusive, in position order.

    Raises:
        InvalidSequenceRange: ``start`` is after ``end``. Coded rather than a
            ``ValueError``, so no pydantic wrapper turns it into a validation error.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)

    @model_validator(mode="after")
    def _ordered(self) -> SequenceRange:
        if self.start > self.end:
            raise InvalidSequenceRange(
                f"a range starts at or before its end, not {self.start}..{self.end}"
            )
        return self


def occurrences_in(
    occurrences: Sequence[FrameOccurrence], sequence: SequenceRange
) -> tuple[FrameOccurrence, ...]:
    """The source's occurrences from ``start`` to ``end``, ascending by position.

    Both ends must be held positions; positions between them that the source does
    not hold are absent, which a track treats as a gap.

    Raises:
        InvalidSequenceRange: an end is not a held position, or the range covers
            more than :data:`MAX_TRACKING_OCCURRENCES` occurrences.
    """
    held = {one.position for one in occurrences if one.source_id == sequence.source_id}
    for name, position in (("start", sequence.start), ("end", sequence.end)):
        if position not in held:
            raise InvalidSequenceRange(
                f"source {sequence.source_id} holds no occurrence at position {position}, so it "
                f"cannot be the range's {name}; a range starts and ends at held positions"
            )
    inside = sorted(
        (
            one
            for one in occurrences
            if one.source_id == sequence.source_id
            and sequence.start <= one.position <= sequence.end
        ),
        key=lambda one: one.position,
    )
    if len(inside) > MAX_TRACKING_OCCURRENCES:
        raise InvalidSequenceRange(
            f"positions {sequence.start}..{sequence.end} hold {len(inside)} occurrences and one "
            f"run covers at most {MAX_TRACKING_OCCURRENCES}; track a shorter range"
        )
    return tuple(inside)


@dataclass(frozen=True, slots=True)
class RunFrames:
    """The occurrences a run asks about, and where it stopped short of the range's end."""

    frames: tuple[FrameOccurrence, ...]
    #: The position of the first occurrence the run would not cross, or ``None``.
    stopped_at: int | None = None
    #: That occurrence's progress in the job, or ``None`` when the job does not carry it.
    stopped_progress: AssetProgress | None = None


def open_run(
    occurrences: Sequence[FrameOccurrence],
    progress: Mapping[UUID, AssetProgress],
    labeled: AbstractSet[UUID] = frozenset(),
) -> RunFrames:
    """The leading occurrences whose asset nothing has touched, stopping at the first other one.

    A frame that is not ``unannotated`` in the job, that the job does not carry, or
    whose asset carries any label (``labeled``; a frame skipped and restored reads
    ``unannotated`` with a person's labels still on it) holds somebody's work or a
    model's unjudged labels, so association stops before it rather than proposing
    over it.
    """
    for index, occurrence in enumerate(occurrences):
        state = progress.get(occurrence.asset_id)
        if state is not AssetProgress.UNANNOTATED or occurrence.asset_id in labeled:
            return RunFrames(
                frames=tuple(occurrences[:index]),
                stopped_at=occurrence.position,
                stopped_progress=state,
            )
    return RunFrames(frames=tuple(occurrences))


class AssociationParameters(BaseModel):
    """What links one frame's boxes to the next: every value replayable, all recorded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The least overlap with a track's last box that continues it.
    iou_threshold: float = Field(default=0.5, gt=0.0, le=1.0)
    #: How many positions a track may be missing from and still continue.
    max_gap: int = Field(default=2, ge=0, le=MAX_ASSOCIATION_GAP)
    #: Tracks observing fewer frames than this are not proposed.
    minimum_track_length: int = Field(default=1, ge=1, le=MAX_TRACKING_OCCURRENCES)


@dataclass(frozen=True, slots=True)
class Candidate:
    """One mapped detection on one frame, as association sees it."""

    label_class: str
    box: BboxGeometry
    confidence: float


def box_iou(first: BboxGeometry, second: BboxGeometry) -> float:
    """Intersection over union of two axis-aligned boxes."""
    width = min(first.x + first.width, second.x + second.width) - max(first.x, second.x)
    height = min(first.y + first.height, second.y + second.height) - max(first.y, second.y)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    overlap = width * height
    return overlap / (first.width * first.height + second.width * second.height - overlap)


def _canonical(candidate: Candidate) -> tuple[str, float, float, float, float, float]:
    box = candidate.box
    return (candidate.label_class, -candidate.confidence, box.x, box.y, box.width, box.height)


def associate(
    frames: Sequence[tuple[int, Sequence[Candidate]]], parameters: AssociationParameters
) -> tuple[tuple[tuple[int, int], ...], ...]:
    """Link each frame's candidates into tracks; each track is ``(frame index, candidate index)``.

    ``frames`` are ``(position, candidates)`` in ascending position. Within a frame,
    candidates are taken in a canonical order (class, then descending confidence,
    then the box), so the answer does not depend on the order a model listed them
    in; exact duplicates are linked once. Pairs of an open track and a candidate of
    its class, whose positions are at most ``max_gap`` apart beyond adjacent and
    whose boxes overlap by at least ``iou_threshold``, are taken greedily by
    descending IoU, then the track's creation order, then the candidate's canonical
    order. A candidate left over starts a track. Only the
    :data:`MAX_DETECTIONS_PER_FRAME` most confident candidates of a frame are linked.
    Nothing is interpolated: a track observes only frames where a candidate was found.
    Tracks are returned in
    creation order, those shorter than ``minimum_track_length`` dropped.
    """
    tracks: list[list[tuple[int, int]]] = []
    last: list[tuple[int, Candidate]] = []
    still_open: list[int] = []
    for frame_index, (position, candidates) in enumerate(frames):
        confident = sorted(
            range(len(candidates)),
            key=lambda i: (-candidates[i].confidence, _canonical(candidates[i]), i),
        )[:MAX_DETECTIONS_PER_FRAME]
        order = sorted(confident, key=lambda i: (_canonical(candidates[i]), i))
        seen: set[tuple[str, float, float, float, float, float]] = set()
        unique = []
        for index in order:
            key = _canonical(candidates[index])
            if key not in seen:
                seen.add(key)
                unique.append(index)
        still_open = [
            one for one in still_open if position - last[one][0] - 1 <= parameters.max_gap
        ]
        pairs = []
        for track_index in still_open:
            previous = last[track_index][1]
            for rank, index in enumerate(unique):
                candidate = candidates[index]
                if candidate.label_class != previous.label_class:
                    continue
                overlap = box_iou(previous.box, candidate.box)
                if overlap >= parameters.iou_threshold:
                    pairs.append((-overlap, track_index, rank, index))
        pairs.sort()
        taken_tracks: set[int] = set()
        taken: set[int] = set()
        for _, track_index, _, index in pairs:
            if track_index in taken_tracks or index in taken:
                continue
            taken_tracks.add(track_index)
            taken.add(index)
            tracks[track_index].append((frame_index, index))
            last[track_index] = (position, candidates[index])
        for index in unique:
            if index not in taken:
                still_open.append(len(tracks))
                tracks.append([(frame_index, index)])
                last.append((position, candidates[index]))
    return tuple(tuple(track) for track in tracks if len(track) >= parameters.minimum_track_length)


class TrackProposalOrigin(BaseModel):
    """Everything a track proposal was made against. A change to any of it makes it stale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    sequence: SequenceRange
    #: The schema version the job's batch was pinned to.
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    prompt: ModelCapability
    runtime: str | None = None
    mode: TrackingMode = TrackingMode.DETECTION_ASSOCIATION
    algorithm: str = ASSOCIATION_ALGORITHM
    parameters: AssociationParameters = AssociationParameters()
    #: The confidence floor the detector's answers were held to.
    minimum_confidence: float = Field(ge=0.0, le=1.0)


class TrackProposalFrame(BaseModel):
    """One occurrence a proposed track observes, and the box proposed there."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    #: The asset's stored content hash, so a frame names the pixels the model saw.
    content_hash: str
    #: The id the box is stored under when accepted.
    annotation_id: UUID
    geometry: BboxGeometry
    confidence: float = Field(ge=0.0, le=1.0)
    #: What the model answered with, before mapping. Informational, outside the id.
    label: str | None = None


class TrackProposal(BaseModel):
    """One object a run followed through the range, as a class and its frames in order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str = Field(min_length=1)
    frames: tuple[TrackProposalFrame, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _frames_ascend(self) -> TrackProposal:
        positions = [frame.position for frame in self.frames]
        if any(after <= before for before, after in zip(positions, positions[1:], strict=False)):
            raise ValueError("a proposed track's frames ascend by position, each once")
        return self


class TrackProposalSet(BaseModel):
    """What a run proposed over a range, what it was made against, and where it stopped."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: TrackProposalOrigin
    tracks: tuple[TrackProposal, ...]
    #: Occurrences the detector was asked about, counting a repeated asset once per occurrence.
    frames_run: int = Field(ge=0)
    #: The first position the run would not cross, or ``None`` when it reached ``end``.
    stopped_at: int | None = None
    #: That position's progress in the job, or ``None`` when the job does not carry it.
    stopped_progress: AssetProgress | None = None
    #: Detections whose label names no asked class or whose shape the class does not take.
    detections_discarded: int = Field(default=0, ge=0)
    #: Detections with no overlap with their asset.
    detections_out_of_bounds: int = Field(default=0, ge=0)
    #: Detections linked into no proposed track because it was shorter than the minimum.
    detections_unlinked: int = Field(default=0, ge=0)


def _digest(payload: dict[str, JsonValue]) -> UUID:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return uuid5(TRACK_PROPOSAL_NAMESPACE, canonical)


def track_frame_annotation_id(
    origin: TrackProposalOrigin,
    *,
    label_class: str,
    occurrence_id: UUID,
    position: int,
    asset_id: UUID,
    content_hash: str,
    geometry: BboxGeometry,
    confidence: float,
) -> UUID:
    """The id a proposed box at this occurrence, made against this origin, is stored under.

    Derived from what answered and what it answered, never from the range, the mode
    or the association parameters: the same detection at the same occurrence is one
    box whichever run proposed it, so accepting two overlapping runs cannot store it
    twice.
    """
    return _digest(
        {
            "origin": origin.model_dump(
                mode="json",
                include={
                    "job_id",
                    "schema_version",
                    "connection_id",
                    "model_id",
                    "model_revision",
                    "model_ref",
                    "prompt",
                    "runtime",
                },
            ),
            "label_class": label_class,
            "occurrence_id": str(occurrence_id),
            "position": position,
            "asset_id": str(asset_id),
            "content_hash": content_hash,
            "geometry": geometry.model_dump(mode="json"),
            "confidence": confidence,
        }
    )


def track_proposal_id(
    origin: TrackProposalOrigin, *, label_class: str, annotation_ids: Sequence[UUID]
) -> UUID:
    """The id a proposed track of these frames, made against this origin, is stored under."""
    return _digest(
        {
            "origin": origin.model_dump(mode="json"),
            "label_class": label_class,
            "frames": [str(one) for one in annotation_ids],
        }
    )


def track_proposal_matches(origin: TrackProposalOrigin, proposal: TrackProposal) -> bool:
    """Whether ``proposal`` is, unchanged, one that was proposed against ``origin``."""
    for frame in proposal.frames:
        if frame.annotation_id != track_frame_annotation_id(
            origin,
            label_class=proposal.label_class,
            occurrence_id=frame.occurrence_id,
            position=frame.position,
            asset_id=frame.asset_id,
            content_hash=frame.content_hash,
            geometry=frame.geometry,
            confidence=frame.confidence,
        ):
            return False
    return proposal.id == track_proposal_id(
        origin,
        label_class=proposal.label_class,
        annotation_ids=[frame.annotation_id for frame in proposal.frames],
    )


SOURCE_JOB_KEY: Final = "source_id"
RANGE_START_KEY: Final = "start"
RANGE_END_KEY: Final = "end"
TRACKING_MODE_KEY: Final = "mode"
TRACKING_PROMPT_KEY: Final = "prompt"
ASSOCIATION_KEY: Final = "association"
TRACKING_CONFIDENCE_KEY: Final = "minimum_confidence"
TRACK_PROPOSALS_RESULT_KEY: Final = "track_proposals"


def track_proposal_job_payload(
    job_id: UUID,
    connection_id: UUID,
    sequence: SequenceRange,
    *,
    parameters: AssociationParameters,
    mode: TrackingMode = TrackingMode.DETECTION_ASSOCIATION,
    prompt: ModelCapability | None = None,
    minimum_confidence: float | None = None,
) -> dict[str, JsonValue]:
    """The payload the track-proposal handler expects: plain JSON, every value replayable."""
    return {
        "job_id": str(job_id),
        "connection_id": str(connection_id),
        SOURCE_JOB_KEY: str(sequence.source_id),
        RANGE_START_KEY: sequence.start,
        RANGE_END_KEY: sequence.end,
        TRACKING_MODE_KEY: mode.value,
        TRACKING_PROMPT_KEY: None if prompt is None else prompt.value,
        ASSOCIATION_KEY: parameters.model_dump(mode="json"),
        TRACKING_CONFIDENCE_KEY: minimum_confidence,
    }
