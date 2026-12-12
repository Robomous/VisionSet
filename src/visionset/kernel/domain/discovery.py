# usage: from visionset.kernel.domain import DiscoveryParameters, discover
"""Discovery: which proposed tracks are new objects, and which tracks were lost, and why.

:func:`discover` is an explicit, opt-in step over one :class:`TrackProposalSet`
that reads it on the positions a caller names eligible. A track that starts
there, explained by no seed, accepted proposal or re-identification, is a
new-object candidate under an identity derived from its first observation; one
whose box repeats a box already there is gated out as a duplicate, with the box
it repeats. A track not seen at an eligible position after its last frame is
lost, with a termination reason read from the evidence.

**It reports, and never labels.** The answer is a value: no proposal, track,
annotation or id changes. A lost track carries no box and no annotation for any
position after its last observation, so nothing past a loss can be accepted.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Collection, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.geometry import BboxGeometry
from visionset.kernel.domain.reidentification import Reidentification, ReidentificationStatus
from visionset.kernel.domain.tracking import (
    MAX_MOTION_WINDOW,
    MAX_TRACKING_OCCURRENCES,
    TrackProposal,
    TrackProposalSet,
    _predict_box,
    box_iou,
    seed_of,
    track_proposal_matches,
)
from visionset.kernel.errors import InvalidSequenceRange, ProposalMismatch

DISCOVERY_NAMESPACE: Final = UUID("6d2b9a41-3f7e-5c08-b1d4-8e5a0c97f213")
"""The UUIDv5 namespace new-object identities are derived in. Changing it renames every one."""

MAX_DISCOVERY_TRACKS: Final = 1000
"""The most proposed tracks one discovery reads."""

MAX_DISCOVERY_POSITIONS: Final = MAX_TRACKING_OCCURRENCES
"""The most eligible positions one discovery reads."""

MAX_DISCOVERY_EXISTING: Final = 10_000
"""The most stored observations one discovery gates candidates against."""


class DiscoveryParameters(BaseModel):
    """The gates new-object candidates and lost tracks are read with. All explicit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The least overlap with a box of the same class at the same position that is a duplicate.
    duplicate_iou: float = Field(default=0.7, gt=0.0, le=1.0)
    #: How near a frame edge a lost track's last box lies to have left, as a share of the frame.
    edge_margin: float = Field(default=0.02, ge=0.0, le=0.5)
    #: The least share of a lost track's predicted box another track's box covers to occlude it.
    occlusion_coverage: float = Field(default=0.5, gt=0.0, le=1.0)
    #: The latest observations a lost track's motion is estimated from.
    motion_window: int = Field(default=2, ge=1, le=MAX_MOTION_WINDOW)


class ExistingObservation(BaseModel):
    """A stored track's box at one position, which a candidate repeating it duplicates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    track_id: UUID
    position: int = Field(ge=0)
    label_class: str = Field(min_length=1)
    geometry: BboxGeometry


class DuplicateOf(StrEnum):
    """What a gated candidate's first box repeats."""

    #: A new-object candidate kept before it: one starting earlier, a longer track, or as
    #: long and more confident.
    CANDIDATE = "candidate"
    #: Another proposed track that is no candidate, visible at that position.
    TRACK = "track"
    #: A stored track's box the caller named.
    EXISTING = "existing"


class TerminationReason(StrEnum):
    """Why a track was not seen at an eligible position after its last frame."""

    #: A re-identification offers a later track as its continuation.
    REIDENTIFIED = "reidentified"
    #: Its last box lies at a frame edge, and it was moving out through that edge.
    LEFT_FRAME_EDGE = "left_frame_edge"
    #: A track of another class covers where its motion places it at the position it was lost.
    OCCLUDED = "occluded"
    #: Nothing in the set explains the loss.
    UNEXPLAINED = "unexplained"


class NewObjectCandidate(BaseModel):
    """A proposed track starting at an eligible position that nothing already known explains."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Derived from the track's first observation: runs of one job and model name it alike.
    identity: UUID
    track: UUID
    label_class: str
    #: The occurrence of the track's first visible frame.
    first_seen: UUID
    position: int = Field(ge=0)
    #: The box the detector found there: an observation, never a prediction.
    geometry: BboxGeometry


class DuplicateCandidate(BaseModel):
    """A new-object candidate gated out because its first box repeats one already there."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate: NewObjectCandidate
    duplicate_of: DuplicateOf
    #: The kept candidate's or the track's proposal id, or the stored track's id.
    of: UUID
    iou: float


class LostTrack(BaseModel):
    """A track not seen at an eligible position after its last frame. It carries no box."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    track: UUID
    label_class: str
    #: The occurrence of the track's last visible frame.
    last_seen: UUID
    last_position: int = Field(ge=0)
    #: The first eligible position the run reached after it where the track was not seen.
    lost_position: int = Field(ge=0)
    reason: TerminationReason
    #: The reappearing track when ``reidentified``, the covering one when ``occluded``.
    explained_by: UUID | None = None


class TrackDiscovery(BaseModel):
    """What :func:`discover` read in one set. Nothing is labeled, linked or changed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: tuple[NewObjectCandidate, ...] = ()
    duplicates: tuple[DuplicateCandidate, ...] = ()
    lost: tuple[LostTrack, ...] = ()


def new_object_identity(source_id: UUID, label_class: str, first_annotation: UUID) -> UUID:
    """The identity of a new object first observed as ``first_annotation``.

    A proposed box's annotation id does not depend on the range or the
    association parameters, so two runs of one job and model that first see the
    object in the same box name it alike, and two objects, never seen as one
    box, never alike. Another job or model names the same object anew.
    """
    canonical = json.dumps(
        {
            "source_id": str(source_id),
            "label_class": label_class,
            "first": str(first_annotation),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return uuid5(DISCOVERY_NAMESPACE, canonical)


@dataclass(frozen=True, slots=True)
class _Box:
    position: int
    label_class: str
    geometry: BboxGeometry
    kind: DuplicateOf
    of: UUID


@dataclass(frozen=True, slots=True)
class _Eligible:
    start: int
    end: int
    #: The positions named, ascending; ``None`` when every position of the range is.
    named: tuple[int, ...] | None

    def includes(self, position: int) -> bool:
        if self.named is None:
            return self.start <= position <= self.end
        index = bisect_left(self.named, position)
        return index < len(self.named) and self.named[index] == position

    def after(self, position: int, limit: int) -> int | None:
        """The first eligible position after ``position`` and at most ``limit``."""
        if self.named is None:
            found = max(position + 1, self.start)
            return found if found <= min(limit, self.end) else None
        index = bisect_right(self.named, position)
        if index < len(self.named) and self.named[index] <= limit:
            return self.named[index]
        return None


def _eligible(proposals: TrackProposalSet, eligible: Collection[int] | None) -> _Eligible:
    sequence = proposals.origin.sequence
    if eligible is None:
        return _Eligible(sequence.start, sequence.end, None)
    if not isinstance(eligible, Collection) or isinstance(eligible, str | bytes):
        raise InvalidSequenceRange(
            f"eligible positions are a collection of integers, not {type(eligible).__name__}"
        )
    named: set[int] = set()
    for one in eligible:
        if not isinstance(one, int) or isinstance(one, bool):
            raise InvalidSequenceRange(f"an eligible position is an integer, not {one!r}")
        named.add(one)
        if len(named) > MAX_DISCOVERY_POSITIONS:
            raise InvalidSequenceRange(
                f"more than {MAX_DISCOVERY_POSITIONS} eligible positions were named and one "
                f"discovery reads at most {MAX_DISCOVERY_POSITIONS}"
            )
    if not named:
        raise InvalidSequenceRange("discovery reads at least one eligible position")
    outside = sorted(one for one in named if not sequence.start <= one <= sequence.end)
    if outside:
        raise InvalidSequenceRange(
            f"eligible positions {outside} lie outside the range {sequence.start}..{sequence.end}"
        )
    return _Eligible(sequence.start, sequence.end, tuple(sorted(named)))


def _require(
    proposals: TrackProposalSet,
    reviewed: AbstractSet[UUID],
    reidentifications: Sequence[Reidentification],
    existing: Sequence[ExistingObservation],
    frame_size: tuple[float, float] | None,
) -> None:
    if len(proposals.tracks) > MAX_DISCOVERY_TRACKS:
        raise InvalidSequenceRange(
            f"{len(proposals.tracks)} proposed tracks were sent and one discovery reads at most "
            f"{MAX_DISCOVERY_TRACKS}; discover over a shorter range"
        )
    if len(existing) > MAX_DISCOVERY_EXISTING:
        raise InvalidSequenceRange(
            f"{len(existing)} stored observations were sent and one discovery gates against at "
            f"most {MAX_DISCOVERY_EXISTING}"
        )
    for proposal in proposals.tracks:
        if not track_proposal_matches(proposals.origin, proposal):
            raise ProposalMismatch(
                f"track proposal {proposal.id} was not proposed against this origin; "
                "discover over the set a run answered, unchanged"
            )
    counted = Counter(one.id for one in proposals.tracks)
    known = set(counted)
    repeated = sorted(str(one) for one, count in counted.items() if count > 1)
    if repeated:
        raise InvalidSequenceRange(
            f"tracks {repeated} are proposed more than once; discover over the set a run answered"
        )
    if not isinstance(reviewed, set | frozenset):
        raise InvalidSequenceRange(
            f"reviewed is a set of proposal ids, not {type(reviewed).__name__}"
        )
    unknown = sorted(str(one) for one in reviewed - known)
    if unknown:
        raise ValueError(f"reviewed names tracks the set does not propose: {unknown}")
    named = {answer.track for answer in reidentifications} | {
        one.track for answer in reidentifications for one in answer.candidates
    }
    if named - known:
        raise ValueError(
            "re-identifications name tracks the set does not propose: "
            f"{sorted(str(one) for one in named - known)}"
        )
    for answer in reidentifications:
        if any(one.track == answer.track for one in answer.candidates):
            raise ValueError(
                f"re-identification of track {answer.track} names it as its own lost candidate"
            )
    if frame_size is not None and not (
        isinstance(frame_size, tuple)
        and len(frame_size) == 2
        and all(
            isinstance(one, int | float)
            and not isinstance(one, bool)
            and math.isfinite(one)
            and one > 0
            for one in frame_size
        )
    ):
        raise ValueError(f"a frame size is a positive width and height, not {frame_size!r}")


def _history(
    proposals: TrackProposalSet, proposal: TrackProposal, window: int
) -> tuple[tuple[int, BboxGeometry], ...]:
    observed = [(frame.position, frame.geometry) for frame in proposal.frames]
    seed = seed_of(proposals.origin, proposal)
    if seed is not None:
        observed.insert(0, (seed.keyframe.position, seed.geometry))
    return tuple(observed[-window:])


def _left_frame_edge(
    history: Sequence[tuple[int, BboxGeometry]], frame_size: tuple[float, float], margin: float
) -> bool:
    width, height = frame_size
    box = history[-1][1]
    first = history[0][1]
    dx = box.x + box.width / 2 - (first.x + first.width / 2)
    dy = box.y + box.height / 2 - (first.y + first.height / 2)
    near_x, near_y = margin * width, margin * height
    return (
        (box.x <= near_x and dx < 0.0)
        or (box.x + box.width >= width - near_x and dx > 0.0)
        or (box.y <= near_y and dy < 0.0)
        or (box.y + box.height >= height - near_y and dy > 0.0)
    )


def _coverage(predicted: tuple[float, float, float, float], box: BboxGeometry) -> float:
    px, py, pw, ph = predicted
    width = min(px + pw, box.x + box.width) - max(px, box.x)
    height = min(py + ph, box.y + box.height) - max(py, box.y)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    return width * height / (pw * ph)


def _run_last(proposals: TrackProposalSet) -> int:
    if proposals.stopped_at is not None:
        return proposals.stopped_at - 1
    return proposals.origin.sequence.end


def _candidates(
    proposals: TrackProposalSet,
    eligible: _Eligible,
    explained: AbstractSet[UUID],
) -> list[tuple[TrackProposal, NewObjectCandidate]]:
    last_run = _run_last(proposals)
    found = []
    for proposal in proposals.tracks:
        first = proposal.frames[0]
        if proposal.seed is not None or proposal.id in explained:
            continue
        if first.position > last_run or not eligible.includes(first.position):
            continue
        found.append(
            (
                proposal,
                NewObjectCandidate(
                    identity=new_object_identity(
                        proposals.origin.sequence.source_id,
                        proposal.label_class,
                        first.annotation_id,
                    ),
                    track=proposal.id,
                    label_class=proposal.label_class,
                    first_seen=first.occurrence_id,
                    position=first.position,
                    geometry=first.geometry,
                ),
            )
        )
    return found


def _gate(
    proposals: TrackProposalSet,
    found: Sequence[tuple[TrackProposal, NewObjectCandidate]],
    existing: Sequence[ExistingObservation],
    threshold: float,
) -> tuple[list[NewObjectCandidate], list[DuplicateCandidate]]:
    """Candidates kept and gated, longest and most confident first, in the set's order."""
    starting = {proposal.id for proposal, _ in found}
    held: dict[tuple[int, str], list[_Box]] = {}

    def hold(box: _Box) -> None:
        held.setdefault((box.position, box.label_class), []).append(box)

    for one in existing:
        hold(_Box(one.position, one.label_class, one.geometry, DuplicateOf.EXISTING, one.track_id))
    for proposal in proposals.tracks:
        if proposal.id in starting:
            continue
        for frame in proposal.frames:
            hold(
                _Box(
                    frame.position,
                    proposal.label_class,
                    frame.geometry,
                    DuplicateOf.TRACK,
                    proposal.id,
                )
            )
    ranked = sorted(
        found,
        key=lambda pair: (
            pair[1].position,
            -len(pair[0].frames),
            -pair[0].frames[0].confidence,
            str(pair[0].id),
        ),
    )
    gated: dict[UUID, DuplicateCandidate] = {}
    for proposal, candidate in ranked:
        boxes = held.get((candidate.position, candidate.label_class), [])
        overlaps = [(box_iou(candidate.geometry, box.geometry), box) for box in boxes]
        best = min(
            (one for one in overlaps if one[0] >= threshold),
            key=lambda one: (-one[0], str(one[1].of)),
            default=None,
        )
        if best is None:
            for frame in proposal.frames:
                hold(
                    _Box(
                        frame.position,
                        proposal.label_class,
                        frame.geometry,
                        DuplicateOf.CANDIDATE,
                        proposal.id,
                    )
                )
            continue
        gated[proposal.id] = DuplicateCandidate(
            candidate=candidate, duplicate_of=best[1].kind, of=best[1].of, iou=best[0]
        )
    kept = [candidate for proposal, candidate in found if proposal.id not in gated]
    duplicates = [gated[proposal.id] for proposal, _ in found if proposal.id in gated]
    return kept, duplicates


def _lost(
    proposals: TrackProposalSet,
    parameters: DiscoveryParameters,
    eligible: _Eligible,
    continued: dict[UUID, UUID],
    frame_size: tuple[float, float] | None,
) -> list[LostTrack]:
    last_run = _run_last(proposals)
    visible: dict[int, list[tuple[UUID, str, BboxGeometry]]] = {}
    for proposal in proposals.tracks:
        for frame in proposal.frames:
            visible.setdefault(frame.position, []).append(
                (proposal.id, proposal.label_class, frame.geometry)
            )
    lost = []
    for proposal in proposals.tracks:
        last = proposal.frames[-1]
        after = eligible.after(last.position, last_run)
        if after is None:
            continue
        history = _history(proposals, proposal, parameters.motion_window)
        explained_by: UUID | None = None
        if proposal.id in continued:
            reason = TerminationReason.REIDENTIFIED
            explained_by = continued[proposal.id]
        elif frame_size is not None and _left_frame_edge(
            history, frame_size, parameters.edge_margin
        ):
            reason = TerminationReason.LEFT_FRAME_EDGE
        else:
            predicted = _predict_box(history, after)
            covering = [
                (_coverage(predicted, box), track)
                for track, label_class, box in visible.get(after, [])
                if label_class != proposal.label_class
            ]
            best = min(
                (one for one in covering if one[0] >= parameters.occlusion_coverage),
                key=lambda one: (-one[0], one[1]),
                default=None,
            )
            explained_by = None if best is None else best[1]
            reason = (
                TerminationReason.UNEXPLAINED
                if explained_by is None
                else TerminationReason.OCCLUDED
            )
        lost.append(
            LostTrack(
                track=proposal.id,
                label_class=proposal.label_class,
                last_seen=last.occurrence_id,
                last_position=last.position,
                lost_position=after,
                reason=reason,
                explained_by=explained_by,
            )
        )
    return lost


def discover(
    proposals: TrackProposalSet,
    parameters: DiscoveryParameters,
    *,
    eligible: Collection[int] | None = None,
    reviewed: AbstractSet[UUID] = frozenset(),
    reidentifications: Sequence[Reidentification] = (),
    existing: Sequence[ExistingObservation] = (),
    frame_size: tuple[float, float] | None = None,
) -> TrackDiscovery:
    """The new-object candidates and lost tracks of ``proposals`` on ``eligible`` positions.

    ``eligible`` is a collection of integer positions discovery reads, each in
    the origin's range, repeats counted once; ``None`` names every position of
    it, so an object visible at the range's start is a candidate unless
    ``existing`` or a seed accounts for it. Only positions the run reached -
    before ``stopped_at``, or to the range's end - are read.

    A track is a new-object candidate when its first visible frame is at an
    eligible position and nothing known explains it: it continues no seed, its
    id is not in ``reviewed`` (the proposals a person already accepted), and no
    re-identification answer, of any status, names it as reappearing. Its
    ``identity`` is :func:`new_object_identity` of its first frame, stable
    across runs of one job and model. A candidate whose first box overlaps, by
    at least ``duplicate_iou``, a box of its class at its position - one of
    ``existing`` (a stored box at a position no candidate starts at gates
    nothing), another proposed track's visible frame, or a visible frame of a
    candidate kept before it - is gated into ``duplicates`` with the box it
    overlaps most, the lower id on a tie. Candidates are ranked by position,
    then the longest track, the most confident first frame, and the proposal id.

    A track is lost when an eligible position after its last frame lies
    within the run; ``lost_position`` is the first. Its reason is, in this
    order: ``reidentified`` when an offered (not ambiguous) answer of
    ``reidentifications`` names it as the lost candidate; ``left_frame_edge``
    when ``frame_size`` is given and its last box lies within ``edge_margin``
    of an edge its motion was carrying it out through; ``occluded`` when a
    track of another class has a visible box at ``lost_position`` covering
    ``occlusion_coverage`` of where its motion places it (``explained_by`` the
    one covering most, the lower id on a tie); else ``unexplained``. A box of
    its own class there is no occluder: it is the object still in view under
    another track. A lost track carries no box and no annotation id, and
    nothing for any position after its last frame.

    Answers are in the order of the tracks in the set.

    Raises:
        ProposalMismatch: a proposal was not proposed against the set's origin.
        InvalidSequenceRange: the set holds more than
            :data:`MAX_DISCOVERY_TRACKS` tracks or one track id twice,
            ``existing`` more than :data:`MAX_DISCOVERY_EXISTING` observations,
            ``reviewed`` is not a set, or ``eligible`` is not a collection of
            integers, is empty, names more than
            :data:`MAX_DISCOVERY_POSITIONS` positions, or one outside the
            origin's range.
        ValueError: ``reviewed`` or a re-identification names a track the set
            does not propose, a re-identification names its track as its own
            lost candidate, or ``frame_size`` is not a finite positive width
            and height.
    """
    _require(proposals, reviewed, reidentifications, existing, frame_size)
    positions = _eligible(proposals, eligible)
    explained = set(reviewed) | {answer.track for answer in reidentifications}
    continued: dict[UUID, UUID] = {}
    for answer in reidentifications:
        if answer.status is not ReidentificationStatus.AMBIGUOUS:
            continued.setdefault(answer.candidates[0].track, answer.track)
    found = _candidates(proposals, positions, explained)
    kept, duplicates = _gate(proposals, found, existing, parameters.duplicate_iou)
    return TrackDiscovery(
        candidates=tuple(kept),
        duplicates=tuple(duplicates),
        lost=tuple(_lost(proposals, parameters, positions, continued, frame_size)),
    )
