# usage: from visionset.kernel.domain import ReidentificationGates, reidentify
"""Re-identification: which lost track a proposed track that starts later may be.

Association closes a track once it has been missing for more than ``max_gap``
positions, so an object that reappears after a long occlusion starts a second
proposed track. :func:`reidentify` is an explicit, opt-in step over one
:class:`TrackProposalSet` that names, for such a reappearing track, the earlier
track it may continue, with the motion and appearance evidence and the gates it
cleared.

**It proposes, and never merges.** The answer is a value: no proposal, track,
annotation or id changes, and nothing is linked until a person acts on it.
Ambiguous candidates are listed for review, never resolved; a link that would
extend a track holding reviewed boxes is marked for review; and two tracks that
both hold reviewed boxes are never offered as one.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.geometry import BboxGeometry
from visionset.kernel.domain.tracking import (
    MAX_MOTION_WINDOW,
    MAX_TRACKING_OCCURRENCES,
    TrackProposal,
    TrackProposalSet,
    _predict_box,
    _unit,
    seed_of,
    track_proposal_matches,
)
from visionset.kernel.errors import InvalidSequenceRange, ProposalMismatch

MAX_REIDENTIFICATION_GAP: Final = MAX_TRACKING_OCCURRENCES
"""The longest run of positions a lost track may be re-identified across."""

MAX_REIDENTIFICATION_TRACKS: Final = 1000
"""The most proposed tracks one re-identification compares."""


class ReidentificationGates(BaseModel):
    """The bounds and confidence gates a reappearing track must clear. All explicit.

    The lost track's box is predicted where the reappearing track starts,
    at the constant velocity of its latest ``motion_window`` observations. The
    motion score is ``1 - distance / (max_centre_distance * size)``, ``size``
    being the square root of the predicted box's area, and a candidate farther
    than that is refused. When both the lost track's last box and the
    reappearing track's first carry an embedding, the score is ``(1 -
    appearance_weight) * motion + appearance_weight * cosine similarity``;
    otherwise it is the motion score.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The most positions between a lost track's last frame and the reappearing one's first.
    max_gap: int = Field(default=30, ge=0, le=MAX_REIDENTIFICATION_GAP)
    #: The latest observations the lost track's velocity is estimated from.
    motion_window: int = Field(default=2, ge=1, le=MAX_MOTION_WINDOW)
    #: How far from the predicted centre a reappearance may lie, in predicted box sizes.
    max_centre_distance: float = Field(default=2.0, gt=0.0, le=20.0)
    #: The share of the score appearance holds when both sides carry an embedding.
    appearance_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    #: The least cosine similarity of two embeddings that may be the same object.
    min_appearance_similarity: float = Field(default=0.7, ge=-1.0, le=1.0)
    #: The least score a candidate is offered at.
    min_score: float = Field(default=0.5, ge=0.0, le=1.0)
    #: How far the best candidate must exceed every rival to be offered unambiguously.
    margin: float = Field(default=0.1, ge=0.0, le=1.0)


class ReidentificationStatus(StrEnum):
    """What a person is asked about one reappearing track."""

    #: One candidate cleared every gate and the margin over its rivals.
    UNAMBIGUOUS = "unambiguous"
    #: Candidates lie within the margin of each other: a person chooses, or none.
    AMBIGUOUS = "ambiguous"
    #: The best candidate cleared the margin, but linking it would extend a track
    #: holding reviewed boxes, which only a person does.
    EXTENDS_REVIEWED = "extends_reviewed"


class ReidentificationEvidence(BaseModel):
    """Why one lost track may be the reappearing one: where it was lost, and its scores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The lost track's proposal id.
    track: UUID
    #: The occurrence of the lost track's last visible frame.
    lost_at: UUID
    lost_position: int = Field(ge=0)
    #: Positions between the lost track's last frame and where the reappearing track starts.
    gap: int = Field(ge=0)
    motion: float
    #: Cosine similarity, or ``None`` when either side carries no embedding.
    appearance: float | None = None
    score: float


class Reidentification(BaseModel):
    """A reappearing track and the lost tracks it may be, best first. Nothing is merged.

    Unless ``status`` is ``ambiguous``, the first candidate is the one offered.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The reappearing track's proposal id.
    track: UUID
    #: Where the reappearing track starts: its seed's occurrence when it continues one,
    #: else its first visible frame's.
    reappeared_at: UUID
    position: int = Field(ge=0)
    status: ReidentificationStatus
    candidates: tuple[ReidentificationEvidence, ...] = Field(min_length=1)

    @property
    def needs_review(self) -> bool:
        """Whether a person must choose before anything is linked: always, beyond a proposal."""
        return self.status is not ReidentificationStatus.UNAMBIGUOUS


_TIE: Final = 1e-9
"""Score differences this close to ``margin`` count as within it, whatever the rounding."""


@dataclass(frozen=True, slots=True)
class _Observation:
    position: int
    occurrence_id: UUID
    annotation_id: UUID
    box: BboxGeometry


@dataclass(frozen=True, slots=True)
class _Span:
    proposal: TrackProposal
    reviewed: bool
    #: The track's first observation: its seed's reviewed box when it continues one.
    first: _Observation
    last: _Observation
    history: tuple[tuple[int, BboxGeometry], ...]

    @property
    def start(self) -> int:
        return self.first.position

    @property
    def end(self) -> int:
        return self.last.position


def _spans(proposals: TrackProposalSet, reviewed: AbstractSet[UUID], window: int) -> list[_Span]:
    if len(proposals.tracks) > MAX_REIDENTIFICATION_TRACKS:
        raise InvalidSequenceRange(
            f"{len(proposals.tracks)} proposed tracks were sent and one re-identification "
            f"compares at most {MAX_REIDENTIFICATION_TRACKS}; re-identify a shorter range"
        )
    unknown = sorted(str(one) for one in reviewed - {one.id for one in proposals.tracks})
    if unknown:
        raise ValueError(f"reviewed names tracks the set does not propose: {unknown}")
    spans = []
    for proposal in proposals.tracks:
        if not track_proposal_matches(proposals.origin, proposal):
            raise ProposalMismatch(
                f"track proposal {proposal.id} was not proposed against this origin; "
                "re-identify the set a run answered, unchanged"
            )
        observed = [
            _Observation(frame.position, frame.occurrence_id, frame.annotation_id, frame.geometry)
            for frame in proposal.frames
        ]
        seed = seed_of(proposals.origin, proposal)
        if seed is not None:
            keyframe = seed.keyframe
            observed.insert(
                0,
                _Observation(
                    keyframe.position, keyframe.occurrence_id, keyframe.annotation_id, seed.geometry
                ),
            )
        spans.append(
            _Span(
                proposal=proposal,
                reviewed=seed is not None or proposal.id in reviewed,
                first=observed[0],
                last=observed[-1],
                history=tuple((one.position, one.box) for one in observed[-window:]),
            )
        )
    return spans


def _embeddings(
    proposals: TrackProposalSet, appearance: Mapping[UUID, Sequence[float]]
) -> dict[UUID, tuple[float, ...]]:
    known = {frame.annotation_id for one in proposals.tracks for frame in one.frames}
    made: dict[UUID, tuple[float, ...]] = {}
    dimension: int | None = None
    for annotation_id in sorted(appearance, key=str):
        if annotation_id not in known:
            raise ValueError(
                f"an embedding is keyed by {annotation_id}, which names no proposed frame"
            )
        made[annotation_id] = _unit(tuple(appearance[annotation_id]), dimension)
        dimension = len(made[annotation_id])
    return made


@dataclass(frozen=True, slots=True)
class _Pair:
    lost: int
    found: int
    evidence: ReidentificationEvidence
    #: Whether both sides carry an embedding or neither does, so its score is comparable.
    comparable: bool


def _evidence(
    gates: ReidentificationGates,
    lost: _Span,
    found: _Span,
    looks: Mapping[UUID, tuple[float, ...]],
) -> tuple[ReidentificationEvidence, bool] | None:
    last, first = lost.last, found.first
    gap = first.position - last.position - 1
    px, py, pw, ph = _predict_box(lost.history, first.position)
    box = first.box
    distance = math.hypot(
        box.x + box.width / 2 - (px + pw / 2), box.y + box.height / 2 - (py + ph / 2)
    )
    bound = gates.max_centre_distance * math.sqrt(pw * ph)
    if distance > bound:
        return None
    motion = 1.0 - distance / bound
    reference, embedding = looks.get(last.annotation_id), looks.get(first.annotation_id)
    similarity: float | None = None
    score = motion
    if reference is not None and embedding is not None:
        similarity = math.fsum(a * b for a, b in zip(reference, embedding, strict=True))
        if similarity < gates.min_appearance_similarity:
            return None
        score = (1.0 - gates.appearance_weight) * motion + gates.appearance_weight * similarity
    if score < gates.min_score:
        return None
    evidence = ReidentificationEvidence(
        track=lost.proposal.id,
        lost_at=last.occurrence_id,
        lost_position=last.position,
        gap=gap,
        motion=motion,
        appearance=similarity,
        score=score,
    )
    return evidence, (reference is None) == (embedding is None)


def _pairs(
    gates: ReidentificationGates, spans: Sequence[_Span], looks: Mapping[UUID, tuple[float, ...]]
) -> list[_Pair]:
    by_class: dict[str, list[tuple[int, int]]] = {}
    for index, span in enumerate(spans):
        by_class.setdefault(span.proposal.label_class, []).append((span.start, index))
    for starts in by_class.values():
        starts.sort()
    pairs = []
    for lost_index, lost in enumerate(spans):
        starts = by_class[lost.proposal.label_class]
        low = bisect_right(starts, (lost.end, len(spans)))
        high = bisect_right(starts, (lost.end + gates.max_gap + 1, len(spans)))
        for _, index in starts[low:high]:
            if lost.reviewed and spans[index].reviewed:
                continue
            made = _evidence(gates, lost, spans[index], looks)
            if made is not None:
                pairs.append(_Pair(lost_index, index, *made))
    pairs.sort(key=lambda one: (-one.evidence.score, one.lost, one.found))
    return pairs


def _clear(
    pair: _Pair,
    rivals: Sequence[_Pair],
    offered: AbstractSet[tuple[int, int]],
    margin: float,
) -> bool:
    """Whether ``pair`` beats every rival by more than ``margin``, or the rival continues it.

    A rival sharing the lost track is excused when its reappearing track is offered
    as this pair's continuation, and one sharing the reappearing track when its
    lost track is offered as this pair's lost track's predecessor: either is the
    same object seen again, not a competitor.
    """
    for rival in rivals:
        if rival is pair:
            continue
        if rival.lost == pair.lost and (pair.found, rival.found) in offered:
            continue
        if rival.found == pair.found and (rival.lost, pair.lost) in offered:
            continue
        if not rival.comparable:
            return False
        if pair.evidence.score - rival.evidence.score <= margin + _TIE:
            return False
    return True


def _offer(pairs: Sequence[_Pair], spans: Sequence[_Span], margin: float) -> set[tuple[int, int]]:
    """The ``(lost, found)`` pairs offered: the greatest set in which each one is clear.

    A pair is dropped, and stays a rival, when it skips a track offered between
    its two or joins two reviewed tracks through a chain of offers. A rival is
    excused only by an offer that makes the pair or the rival such a skip, so
    no track is offered twice either way.
    """
    by_lost: dict[int, list[_Pair]] = {}
    by_found: dict[int, list[_Pair]] = {}
    for pair in pairs:
        by_lost.setdefault(pair.lost, []).append(pair)
        by_found.setdefault(pair.found, []).append(pair)
    blocked: set[tuple[int, int]] = set()
    while True:
        offered = {(one.lost, one.found) for one in pairs if one.comparable} - blocked
        while True:
            kept = {
                (one.lost, one.found)
                for one in pairs
                if (one.lost, one.found) in offered
                and _clear(one, [*by_lost[one.lost], *by_found[one.found]], offered, margin)
            }
            if kept == offered:
                break
            offered = kept
        following: dict[int, set[int]] = {}
        for lost, found in offered:
            following.setdefault(lost, set()).add(found)
        refused = {
            (lost, found)
            for lost, found in offered
            if any((middle, found) in offered for middle in following[lost])
        }
        refused |= _joining_reviewed(offered - refused, pairs, spans)
        if not refused:
            return offered
        blocked |= refused


def _joining_reviewed(
    offered: AbstractSet[tuple[int, int]], pairs: Sequence[_Pair], spans: Sequence[_Span]
) -> set[tuple[int, int]]:
    """The offers that would join two reviewed tracks into one, taken best first."""
    parent = list(range(len(spans)))

    def root(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    reviewed = {index for index, span in enumerate(spans) if span.reviewed}
    joining = set()
    for pair in pairs:
        key = (pair.lost, pair.found)
        if key not in offered:
            continue
        lost, found = root(pair.lost), root(pair.found)
        if lost in reviewed and found in reviewed:
            joining.add(key)
            continue
        parent[found] = lost
        if found in reviewed:
            reviewed.add(lost)
    return joining


def reidentify(
    proposals: TrackProposalSet,
    gates: ReidentificationGates,
    *,
    appearance: Mapping[UUID, Sequence[float]] | None = None,
    reviewed: AbstractSet[UUID] = frozenset(),
) -> tuple[Reidentification, ...]:
    """For each proposed track that may be an earlier one reappearing, the candidates.

    A track starts at its seed when it continues one, else at its first frame,
    and is lost at its last frame. A candidate is an earlier track of the same
    class lost before the reappearing track starts, by at most ``max_gap``
    positions, which clears the motion, appearance and ``min_score`` gates. A
    seed lies before every frame of its run, so a track continuing one is never
    a reappearing track.

    A pair is offered only when it beats every rival - another pair sharing its
    lost or its reappearing track - by more than ``margin``, the rival's score
    and its own both measured with appearance or both without. A rival is
    excused only when it is offered as this pair's continuation or predecessor:
    the same object lost twice. Each track is offered at most once each way, and
    no chain of offers joins two reviewed tracks. A reappearing track with a
    candidate that no offer sharing a side with it decided is ``ambiguous`` and
    lists every candidate, best first.

    A track is reviewed when it continues a seed or its id is in ``reviewed``,
    the proposals a person already accepted. Two reviewed tracks are never
    candidates of each other; an offer touching one is ``extends_reviewed``.

    ``appearance`` maps a proposed frame's ``annotation_id`` to its
    embedding; a lost track's last observation is compared with the reappearing
    track's first. Answers are in the order of the reappearing tracks in the set.

    Raises:
        ProposalMismatch: a proposal was not proposed against the set's origin.
        InvalidSequenceRange: the set holds more than
            :data:`MAX_REIDENTIFICATION_TRACKS` tracks.
        ValueError: ``reviewed`` names a track the set does not propose, or an
            embedding is keyed by no proposed frame, or is empty, not
            finite, of zero length, or of another dimension than the others'.
    """
    spans = _spans(proposals, reviewed, gates.motion_window)
    looks = _embeddings(proposals, appearance or {})
    pairs = _pairs(gates, spans, looks)
    offered = _offer(pairs, spans, gates.margin)
    lost_of: dict[int, int] = {}
    for pair in pairs:
        if (pair.lost, pair.found) in offered:
            lost_of.setdefault(pair.found, pair.lost)
    decided = {lost for lost, _ in offered}
    by_found: dict[int, list[_Pair]] = {}
    for pair in pairs:
        by_found.setdefault(pair.found, []).append(pair)
    answers = []
    for index, reappearing in enumerate(spans):
        candidates = by_found.get(index, [])
        chosen = lost_of.get(index)
        if chosen is None:
            if all(one.lost in decided for one in candidates):
                continue
            status = ReidentificationStatus.AMBIGUOUS
        elif spans[chosen].reviewed or reappearing.reviewed:
            status = ReidentificationStatus.EXTENDS_REVIEWED
        else:
            status = ReidentificationStatus.UNAMBIGUOUS
        ordered = sorted(
            candidates, key=lambda one: (one.lost != chosen, -one.evidence.score, one.lost)
        )
        answers.append(
            Reidentification(
                track=reappearing.proposal.id,
                reappeared_at=reappearing.first.occurrence_id,
                position=reappearing.start,
                status=status,
                candidates=tuple(one.evidence for one in ordered),
            )
        )
    return tuple(answers)


@dataclass(frozen=True, slots=True)
class ReidentificationMeasure:
    """How :func:`reidentify` did against known identities."""

    #: Consecutive tracks of one true object, the later starting after the earlier ends.
    reappearances: int
    #: Offers (unambiguous or extending a reviewed track) joining two tracks of one object.
    recovered: int
    #: Offers joining tracks of two objects.
    false_merges: int
    #: Reappearing tracks left ambiguous for review.
    held_for_review: int

    @property
    def identity_recovery(self) -> float | None:
        """``recovered`` over ``reappearances``, or ``None`` when there are none."""
        return None if not self.reappearances else self.recovered / self.reappearances


def measure_reidentification(
    proposals: TrackProposalSet,
    answers: Sequence[Reidentification],
    truth: Mapping[UUID, str],
) -> ReidentificationMeasure:
    """Score ``answers`` against ``truth``, the true object of every proposal by id.

    Tracks start at their seed, as :func:`reidentify` reads them.

    Raises:
        ValueError: ``truth`` does not name the object of every proposal, or an
            answer names a track the set does not propose.
    """
    missing = [one.id for one in proposals.tracks if one.id not in truth]
    if missing:
        raise ValueError(f"truth names no object for proposals {missing}")
    spans = {span.proposal.id: span for span in _spans(proposals, frozenset(), 1)}
    named = {answer.track for answer in answers} | {
        one.track for answer in answers for one in answer.candidates
    }
    if named - spans.keys():
        raise ValueError(f"answers name tracks the set does not propose: {named - spans.keys()}")
    reappearances = 0
    for identity in set(truth[one] for one in spans):
        held = sorted(
            (span for key, span in spans.items() if truth[key] == identity),
            key=lambda span: (span.start, span.end, str(span.proposal.id)),
        )
        reappearances += sum(
            1 for before, after in zip(held, held[1:], strict=False) if before.end < after.start
        )
    offers = [
        (answer.candidates[0].track, answer.track)
        for answer in answers
        if answer.status is not ReidentificationStatus.AMBIGUOUS
    ]
    return ReidentificationMeasure(
        reappearances=reappearances,
        recovered=sum(1 for lost, found in offers if truth[lost] == truth[found]),
        false_merges=sum(1 for lost, found in offers if truth[lost] != truth[found]),
        held_for_review=sum(
            1 for answer in answers if answer.status is ReidentificationStatus.AMBIGUOUS
        ),
    )
