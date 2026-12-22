# usage: from visionset.kernel.domain import TrackingMode, SequenceRange, associate
"""Sequence-aware tracking: a model's per-frame answers linked into proposed tracks.

**An offer answers one image; a tracking mode is a workflow over a sequence.**
Nothing here is an offer, and no family's offers change: detection-based
association asks an ordinary ``(detect, *, bbox)`` offer once per frame and links
the boxes afterwards, deterministically and without a model. Prompted mask
propagation is not a mode this workflow runs, so it is named and refused; carrying
a reviewed box or mask forward with a model's own memory is keyframe propagation.

**A run proposes; only a person's acceptance writes.** A track proposal is a
value, like a single-image ``Proposal``: its frames' annotation ids and its own
id are derived from what it says and from :class:`TrackProposalOrigin`, so an
acceptance sends it back unchanged and the ids are derived again. ``pre_labeled``
model output carries no track, so a proposed track only lands through a reviewed
acceptance.

**A run may continue reviewed boxes.** A :class:`TrackSeed` is a keyframe a
person judged, its box and the track observing it, if any. Association opens
each seed as a track before the first frame, so the proposal that continues it
names the seed and observes only the frames after it: the seed's label is
never proposed, edited or written again, and accepting the continuation
appends to the seed's track, or starts one from the seed, under the id it
already has.

**Occurrences, never assets.** A frame is a :class:`FrameOccurrence`, so two
positions holding identical bytes are two frames with two annotation ids, even
though the detector is asked about those bytes once.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final
from uuid import UUID, uuid5

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from visionset.kernel.domain.geometry import BboxGeometry
from visionset.kernel.domain.keyframe import Keyframe
from visionset.kernel.domain.occurrence import FrameOccurrence
from visionset.kernel.domain.offers import ModelCapability
from visionset.kernel.domain.task import AssetProgress
from visionset.kernel.errors import (
    AnnotationAlreadyObserved,
    InvalidSequenceRange,
    KeyframeSourceMismatch,
    ProposalMismatch,
    TrackingModeUnsupported,
)

TRACK_PROPOSAL_NAMESPACE: Final = UUID("0b8f5d3e-4c1a-5e27-9f60-2a7d1c84e9b3")
"""The UUIDv5 namespace track proposal ids are derived in. Changing it orphans every proposal."""

ASSOCIATION_ALGORITHM: Final = "greedy_iou_v1"
"""The association rule a proposal was linked by, recorded in its origin."""

GATED_ASSOCIATION_ALGORITHM: Final = "greedy_gated_v1"
"""The rule a run with :class:`AssociationGating` was linked by, recorded in its origin."""

MAX_MOTION_WINDOW: Final = 8
"""The most of a track's latest observations its velocity is estimated from."""

MAX_TRACKING_OCCURRENCES: Final = 300
"""The most occurrences one run may cover, so its answer stays a bounded job result."""

MAX_DETECTIONS_PER_FRAME: Final = 100
"""The most boxes of one frame association links; the rest, least confident, are dropped."""

MAX_ASSOCIATION_GAP: Final = 30
"""The longest run of positions a track may be missing from and still continue."""

MAX_TRACK_SEEDS: Final = 32
"""The most reviewed boxes one run continues."""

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
        "tracking links a detector's boxes and opens no sequence session; to carry a reviewed "
        "box or mask through frames, use keyframe propagation (sequence proposals) with an "
        "admitted SAM 2.1 checkpoint, or track with detection_association"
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


class AssociationGating(BaseModel):
    """Motion, appearance and ambiguity rules association adds to overlap. All recorded.

    A track's next box is predicted at constant velocity from its latest
    ``motion_window`` observations, and a candidate is scored against that
    prediction: its overlap, or, when both the candidate and the track's latest
    box carry an embedding, ``(1 - appearance_weight) * overlap +
    appearance_weight * cosine similarity``. A pair is linked only when that score
    beats every rival of its track and of its candidate by ``ambiguity_margin``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The latest observations a track's velocity is estimated from; 1 predicts no motion.
    motion_window: int = Field(default=2, ge=1, le=MAX_MOTION_WINDOW)
    #: The farthest a candidate's centre may lie from the predicted centre, in units of
    #: the predicted box's size, the square root of its area.
    max_centre_distance: float = Field(default=1.0, gt=0.0, le=10.0)
    #: The share of a pair's score appearance holds when both sides carry an embedding.
    appearance_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    #: The least cosine similarity of two embeddings that may link.
    min_appearance_similarity: float = Field(default=0.5, ge=-1.0, le=1.0)
    #: How far a pair's score must exceed its best rival's for it to be linked.
    ambiguity_margin: float = Field(default=0.1, ge=0.0, le=1.0)
    #: When set, a proposed track lists the occurrences inside its gaps: ``occluded``
    #: where a box detected there covers at least this share of the track's predicted
    #: box, else ``missing``. ``None`` lists none, and is dumped as before it existed.
    occlusion_coverage: float | None = Field(default=None, gt=0.0, le=1.0)

    @model_serializer(mode="wrap")
    def _gapless_as_before(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        dumped: dict[str, Any] = handler(self)
        if self.occlusion_coverage is None:
            dumped.pop("occlusion_coverage", None)
        return dumped


def represents_gaps(parameters: AssociationParameters) -> bool:
    """Whether a run linked by ``parameters`` lists the occurrences inside its tracks' gaps."""
    return parameters.gating is not None and parameters.gating.occlusion_coverage is not None


class AssociationParameters(BaseModel):
    """What links one frame's boxes to the next: every value replayable, all recorded.

    ``gating`` absent is the overlap-only rule, and is dumped as it was before
    gating existed, so an ungated run's payload, origin and ids are unchanged.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: The least overlap with a track's last box, or with its predicted box when
    #: gated, that continues it.
    iou_threshold: float = Field(default=0.5, gt=0.0, le=1.0)
    #: How many positions a track may be missing from and still continue.
    max_gap: int = Field(default=2, ge=0, le=MAX_ASSOCIATION_GAP)
    #: Tracks observing fewer frames than this are not proposed.
    minimum_track_length: int = Field(default=1, ge=1, le=MAX_TRACKING_OCCURRENCES)
    gating: AssociationGating | None = None

    @model_serializer(mode="wrap")
    def _ungated_as_before(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        dumped: dict[str, Any] = handler(self)
        if self.gating is None:
            dumped.pop("gating", None)
        return dumped


def association_algorithm(parameters: AssociationParameters) -> str:
    """The rule ``parameters`` link by, as an origin records it."""
    return ASSOCIATION_ALGORITHM if parameters.gating is None else GATED_ASSOCIATION_ALGORITHM


@dataclass(frozen=True, slots=True)
class Candidate:
    """One mapped detection on one frame, as association sees it."""

    label_class: str
    box: BboxGeometry
    confidence: float
    #: What the candidate looks like, from an embedding model the caller ran. Read
    #: only by gated association; ``None`` leaves the pair to motion and overlap.
    embedding: tuple[float, ...] | None = None


_Box = tuple[float, float, float, float]


def _tuple(box: BboxGeometry) -> _Box:
    return (box.x, box.y, box.width, box.height)


def _iou(first: _Box, second: _Box) -> float:
    fx, fy, fw, fh = first
    sx, sy, sw, sh = second
    width = min(fx + fw, sx + sw) - max(fx, sx)
    height = min(fy + fh, sy + sh) - max(fy, sy)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    overlap = width * height
    return overlap / (fw * fh + sw * sh - overlap)


def box_iou(first: BboxGeometry, second: BboxGeometry) -> float:
    """Intersection over union of two axis-aligned boxes."""
    return _iou(_tuple(first), _tuple(second))


def _predict_box(history: Sequence[tuple[int, BboxGeometry]], position: int) -> _Box:
    """A track's box at ``position``, moved at the constant velocity of its ``history``.

    ``history`` is the track's observations in ascending position; the velocity is
    the centre's displacement from the first to the last over their positions, and
    the predicted box keeps the last box's size. One observation predicts no motion.
    """
    last_position, last = history[-1]
    first_position, first = history[0]
    if last_position == first_position:
        return _tuple(last)
    span = last_position - first_position
    ahead = position - last_position
    dx = (last.x + last.width / 2 - (first.x + first.width / 2)) / span
    dy = (last.y + last.height / 2 - (first.y + first.height / 2)) / span
    return (last.x + dx * ahead, last.y + dy * ahead, last.width, last.height)


def _occluded(predicted: _Box, boxes: Sequence[BboxGeometry], share: float) -> bool:
    """Whether one of ``boxes`` covers at least ``share`` of the ``predicted`` box's area."""
    px, py, pw, ph = predicted
    for box in boxes:
        width = min(px + pw, box.x + box.width) - max(px, box.x)
        height = min(py + ph, box.y + box.height) - max(py, box.y)
        if width > 0.0 and height > 0.0 and width * height >= share * pw * ph:
            return True
    return False


def _unit(embedding: tuple[float, ...], dimension: int | None) -> tuple[float, ...]:
    if not embedding:
        raise ValueError("an embedding holds at least one value")
    if dimension is not None and len(embedding) != dimension:
        raise ValueError(
            f"embeddings of one run share one dimension: {len(embedding)} is not {dimension}"
        )
    if not all(math.isfinite(value) for value in embedding):
        raise ValueError("an embedding's values are finite")
    norm = math.sqrt(math.fsum(value * value for value in embedding))
    if norm == 0.0:
        raise ValueError("an embedding of zero length has no direction to compare")
    return tuple(value / norm for value in embedding)


def _gated_score(
    gating: AssociationGating,
    threshold: float,
    predicted: _Box,
    reference: tuple[float, ...] | None,
    candidate: _Box,
    embedding: tuple[float, ...] | None,
) -> float | None:
    overlap = _iou(predicted, candidate)
    if overlap < threshold:
        return None
    px, py, pw, ph = predicted
    cx, cy, cw, ch = candidate
    distance = math.hypot(cx + cw / 2 - (px + pw / 2), cy + ch / 2 - (py + ph / 2))
    if distance > gating.max_centre_distance * math.sqrt(pw * ph):
        return None
    if reference is None or embedding is None:
        return overlap
    similarity = math.fsum(a * b for a, b in zip(reference, embedding, strict=True))
    if similarity < gating.min_appearance_similarity:
        return None
    weight = gating.appearance_weight
    return (1.0 - weight) * overlap + weight * similarity


def _canonical(candidate: Candidate) -> tuple[str, float, float, float, float, float]:
    box = candidate.box
    return (candidate.label_class, -candidate.confidence, box.x, box.y, box.width, box.height)


def _greedy(
    pairs: Sequence[tuple[float, int, int, int]], margin: float
) -> tuple[list[tuple[int, int]], set[int]]:
    """The ``(track, candidate)`` pairs linked from ``pairs``, and the candidates held back.

    ``pairs`` are sorted ``(-score, track, rank, candidate)``. A pair is skipped
    when its track or candidate is already linked, or when a rival pair sharing
    either, whose other side is not yet linked, scores within ``margin`` of it.
    A candidate skipped that way and never linked is held back: it starts no track.
    """
    by_track: dict[int, list[tuple[float, int]]] = {}
    by_candidate: dict[int, list[tuple[float, int]]] = {}
    for negative, track_index, _, index in pairs:
        by_track.setdefault(track_index, []).append((-negative, index))
        by_candidate.setdefault(index, []).append((-negative, track_index))
    taken_tracks: set[int] = set()
    taken: set[int] = set()
    linked: list[tuple[int, int]] = []
    contested: set[int] = set()
    for negative, track_index, _, index in pairs:
        if track_index in taken_tracks or index in taken:
            continue
        score = -negative
        if margin > 0.0 and (
            any(
                score - rival < margin
                for rival, other in by_track[track_index]
                if other != index and other not in taken
            )
            or any(
                score - rival < margin
                for rival, other in by_candidate[index]
                if other != track_index and other not in taken_tracks
            )
        ):
            contested.add(index)
            continue
        taken_tracks.add(track_index)
        taken.add(index)
        linked.append((track_index, index))
    return linked, contested - taken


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

    With ``parameters.gating``, a pair's overlap is measured against the track's
    predicted box, the pair must also pass the centre-distance and appearance gates,
    the greedy order is by descending :class:`AssociationGating` score, and a pair
    whose score is within ``ambiguity_margin`` of a rival - another candidate its
    track could take, or another track its candidate could join, neither already
    linked in this frame - is not linked: the track coasts, and the candidate,
    unless another pair links it, is held back and starts no track. A track with
    no embedding of its own, such as a seed before its first link, is scored on
    motion and overlap alone even against a rival scored with appearance.

    Raises:
        ValueError: gated, and any candidate's embedding, linked or not, is empty,
            not finite, of zero length, or of another dimension than the others'.
    """
    return associate_seeded((), frames, parameters)[1]


def associate_seeded(
    seeds: Sequence[tuple[int, Candidate]],
    frames: Sequence[tuple[int, Sequence[Candidate]]],
    parameters: AssociationParameters,
) -> tuple[tuple[tuple[tuple[int, int], ...], ...], tuple[tuple[tuple[int, int], ...], ...]]:
    """:func:`associate`, with ``seeds`` open as tracks before the first frame.

    ``seeds`` are ``(position, box)`` at positions before every frame's. Each is
    created before any candidate's track, so it wins a tie, and it continues
    exactly as a track whose last box it is. Answers each seed's continuation in
    the order given, without the seed itself (empty when nothing continued it,
    or when it and its continuation are shorter than ``minimum_track_length``),
    then the unseeded tracks as :func:`associate` answers them.

    Raises:
        ValueError: as :func:`associate`.
    """
    seeded, unseeded = associate_with_gaps(seeds, frames, parameters)
    return tuple(one.links for one in seeded), tuple(one.links for one in unseeded)


@dataclass(frozen=True, slots=True)
class AssociatedTrack:
    """One track association linked: its ``(frame index, candidate index)`` links, and its gaps."""

    links: tuple[tuple[int, int], ...]
    #: ``(frame index, predicted box)`` of each frame between two of its links, or
    #: between its seed and its first, where it was linked to nothing: the box is the
    #: track's predicted box when the frame is occluded, ``None`` when it is missing.
    #: Empty unless :func:`represents_gaps`.
    gaps: tuple[tuple[int, BboxGeometry | None], ...] = ()


def associate_with_gaps(
    seeds: Sequence[tuple[int, Candidate]],
    frames: Sequence[tuple[int, Sequence[Candidate]]],
    parameters: AssociationParameters,
) -> tuple[tuple[AssociatedTrack, ...], tuple[AssociatedTrack, ...]]:
    """:func:`associate_seeded`, each track with the frames inside its gaps.

    When :func:`represents_gaps`, a frame an open track is linked to nothing at
    is held as a gap, and kept only once the track is linked again within
    ``max_gap``: a gap the track never leaves, because it closed or the run
    ended, is dropped, so no gap lies after a track's last link. A gap frame is
    occluded when the track carries a velocity - at least two observations in its
    ``motion_window``, a seed counting as one - and a candidate kept there, of any
    class and not held back as ambiguous, covers at least ``occlusion_coverage`` of
    the box predicted there; otherwise it is missing. Links are exactly :func:`associate_seeded`'s.

    Raises:
        ValueError: as :func:`associate`.
    """
    gating = parameters.gating
    coverage = None if gating is None else gating.occlusion_coverage
    dimension: int | None = None

    def unit(candidate: Candidate) -> tuple[float, ...] | None:
        nonlocal dimension
        if gating is None or candidate.embedding is None:
            return None
        made = _unit(candidate.embedding, dimension)
        dimension = len(made)
        return made

    tracks: list[list[tuple[int, int]]] = [[] for _ in seeds]
    gaps: list[list[tuple[int, BboxGeometry | None]]] = [[] for _ in seeds]
    coasting: dict[int, list[tuple[int, BboxGeometry | None]]] = {}
    last: list[tuple[int, Candidate]] = list(seeds)
    history: list[list[tuple[int, BboxGeometry]]] = [[(p, c.box)] for p, c in seeds]
    looks: list[tuple[float, ...] | None] = [unit(c) for _, c in seeds]
    still_open: list[int] = list(range(len(seeds)))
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
        every = [unit(candidate) for candidate in candidates]
        embedded = {index: every[index] for index in unique}
        still_open = [
            one for one in still_open if position - last[one][0] - 1 <= parameters.max_gap
        ]
        pairs: list[tuple[float, int, int, int]] = []
        for track_index in still_open:
            previous = last[track_index][1]
            predicted = None if gating is None else _predict_box(history[track_index], position)
            for rank, index in enumerate(unique):
                candidate = candidates[index]
                if candidate.label_class != previous.label_class:
                    continue
                if gating is None or predicted is None:
                    overlap = box_iou(previous.box, candidate.box)
                    score = overlap if overlap >= parameters.iou_threshold else None
                else:
                    score = _gated_score(
                        gating,
                        parameters.iou_threshold,
                        predicted,
                        looks[track_index],
                        _tuple(candidate.box),
                        embedded[index],
                    )
                if score is not None:
                    pairs.append((-score, track_index, rank, index))
        pairs.sort()
        taken: set[int] = set()
        linked, held = _greedy(pairs, 0.0 if gating is None else gating.ambiguity_margin)
        for track_index, index in linked:
            taken.add(index)
            gaps[track_index].extend(coasting.pop(track_index, ()))
            tracks[track_index].append((frame_index, index))
            last[track_index] = (position, candidates[index])
            if gating is not None:
                history[track_index] = [
                    *history[track_index],
                    (position, candidates[index].box),
                ][-gating.motion_window :]
                looks[track_index] = embedded[index]
        if coverage is not None:
            continuing = {track_index for track_index, _ in linked}
            boxes = [candidates[index].box for index in unique if index not in held]
            for track_index in still_open:
                if track_index in continuing:
                    continue
                hidden: BboxGeometry | None = None
                if len(history[track_index]) >= 2:
                    x, y, width, height = _predict_box(history[track_index], position)
                    if _occluded((x, y, width, height), boxes, coverage):
                        hidden = BboxGeometry(x=x, y=y, width=width, height=height)
                coasting.setdefault(track_index, []).append((frame_index, hidden))
        for index in unique:
            if index not in taken and index not in held:
                still_open.append(len(tracks))
                gaps.append([])
                tracks.append([(frame_index, index)])
                last.append((position, candidates[index]))
                history.append([(position, candidates[index].box)])
                looks.append(embedded[index])
    minimum = parameters.minimum_track_length
    made = [
        AssociatedTrack(tuple(track), tuple(gap)) for track, gap in zip(tracks, gaps, strict=True)
    ]
    seeded = tuple(
        one if one.links and len(one.links) + 1 >= minimum else AssociatedTrack(())
        for one in made[: len(seeds)]
    )
    return seeded, tuple(one for one in made[len(seeds) :] if len(one.links) >= minimum)


class TrackSeed(BaseModel):
    """A reviewed box a run continues from: a keyframe, its box, and the track observing it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    keyframe: Keyframe
    geometry: BboxGeometry
    #: The track observing the keyframe's annotation when the run read it, which an
    #: accepted continuation is appended to; ``None``, and acceptance starts one from the seed.
    track_id: UUID | None = None


def require_seed_count(count: int) -> None:
    """Refuse more seeds than one run continues.

    Raises:
        InvalidSequenceRange: ``count`` is over :data:`MAX_TRACK_SEEDS`.
    """
    if count > MAX_TRACK_SEEDS:
        raise InvalidSequenceRange(
            f"{count} seeds were named and one run continues at most {MAX_TRACK_SEEDS}"
        )


def require_seeds(sequence: SequenceRange, seeds: Sequence[TrackSeed]) -> None:
    """Refuse seeds a run over ``sequence`` cannot continue, each once.

    Raises:
        KeyframeSourceMismatch: a seed is an occurrence of another source.
        InvalidSequenceRange: a seed is outside the range, or there are more
            than :data:`MAX_TRACK_SEEDS`.
        AnnotationAlreadyObserved: two seeds name one annotation, or one track.
    """
    require_seed_count(len(seeds))
    annotations: set[UUID] = set()
    tracks: set[UUID] = set()
    for seed in seeds:
        keyframe = seed.keyframe
        if keyframe.source_id != sequence.source_id:
            raise KeyframeSourceMismatch(
                f"seed {keyframe.annotation_id} is an occurrence of source {keyframe.source_id}, "
                f"and the run tracks source {sequence.source_id}"
            )
        if not sequence.start <= keyframe.position <= sequence.end:
            raise InvalidSequenceRange(
                f"seed {keyframe.annotation_id} is at position {keyframe.position}, outside the "
                f"range {sequence.start}..{sequence.end}"
            )
        if keyframe.annotation_id in annotations:
            raise AnnotationAlreadyObserved(
                f"annotation {keyframe.annotation_id} is named by two seeds; a box seeds one track"
            )
        annotations.add(keyframe.annotation_id)
        if seed.track_id is not None:
            if seed.track_id in tracks:
                raise AnnotationAlreadyObserved(
                    f"annotation {keyframe.annotation_id} is observed by track {seed.track_id}, "
                    "which another seed already continues; seed a track once"
                )
            tracks.add(seed.track_id)


def seeded_after(seeds: Sequence[TrackSeed]) -> int | None:
    """The position a seeded run proposes after: its last seed's. ``None`` when unseeded."""
    return max((seed.keyframe.position for seed in seeds), default=None)


def require_seeds_reach(
    seeds: Sequence[TrackSeed], first: int | None, parameters: AssociationParameters
) -> None:
    """Refuse a seed association would close before ``first``, the run's first frame.

    A seed more than ``max_gap`` positions short of it could continue nothing, so
    it is refused rather than dropped unseen. ``None``: the run has no frame.

    Raises:
        InvalidSequenceRange: a seed is that far before ``first``.
    """
    if first is None:
        return
    for seed in seeds:
        position = seed.keyframe.position
        if first - position - 1 > parameters.max_gap:
            raise InvalidSequenceRange(
                f"seed {seed.keyframe.annotation_id} is at position {position}, more than "
                f"max_gap {parameters.max_gap} positions before the run's first frame at "
                f"{first}; a run starts after its last seed, so seed nearby positions or "
                "track them in separate runs"
            )


class TrackProposalOrigin(BaseModel):
    """Everything a track proposal was made against. A change to any of it makes it stale.

    Raises:
        ProposalMismatch: ``algorithm`` names a rule this build links by, and not
            the one ``parameters`` select. Coded, so no pydantic wrapper hides it.
        Every refusal of :func:`require_seeds`.
    """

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
    #: Reviewed boxes the run continued from; empty for an unseeded run.
    seeds: tuple[TrackSeed, ...] = ()

    @model_validator(mode="after")
    def _seeds_fit(self) -> TrackProposalOrigin:
        require_seeds(self.sequence, self.seeds)
        return self

    @model_validator(mode="after")
    def _algorithm_fits(self) -> TrackProposalOrigin:
        known = (ASSOCIATION_ALGORITHM, GATED_ASSOCIATION_ALGORITHM)
        if self.algorithm in known and self.algorithm != association_algorithm(self.parameters):
            raise ProposalMismatch(
                f"an origin linked by {self.algorithm!r} cannot carry parameters linked by "
                f"{association_algorithm(self.parameters)!r}; send the origin back unchanged"
            )
        return self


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


class ObservationState(StrEnum):
    """What a run saw of a proposed track at one occurrence."""

    #: The detector found it: a :class:`TrackProposalFrame`, which acceptance stores.
    VISIBLE = "visible"
    #: Found nowhere, while a detected box covers where its motion predicts it.
    OCCLUDED = "occluded"
    #: Found nowhere, and nothing explains why.
    MISSING = "missing"


class TrackProposalGap(BaseModel):
    """An occurrence inside a proposed track's gap: metadata a person reads, never a label.

    It has no annotation id and no ``geometry``: acceptance writes nothing for it.
    An occluded gap carries the box the track's motion ``predicted`` there; a
    missing one carries none.

    Raises:
        ValueError: the state is ``visible``, or ``predicted`` does not fit the state.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    occurrence_id: UUID
    position: int = Field(ge=0)
    state: ObservationState
    #: Where the track's motion places it, never where it was found.
    predicted: BboxGeometry | None = None

    @model_validator(mode="after")
    def _state_fits(self) -> TrackProposalGap:
        if self.state is ObservationState.VISIBLE:
            raise ValueError("a visible occurrence is a proposed frame, not a gap")
        if (self.state is ObservationState.OCCLUDED) != (self.predicted is not None):
            raise ValueError("an occluded gap carries its predicted box and a missing one none")
        return self


class TrackProposal(BaseModel):
    """One object a run followed through the range, as a class and its frames in order.

    ``frames`` are the visible occurrences, the only ones acceptance writes;
    ``gaps`` the occluded and missing ones between them, listed only when the
    run :func:`represents_gaps`, and dumped only when there are some.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    label_class: str = Field(min_length=1)
    frames: tuple[TrackProposalFrame, ...] = Field(min_length=1)
    #: The annotation id of the origin's seed this track continues, or ``None``.
    seed: UUID | None = None
    gaps: tuple[TrackProposalGap, ...] = ()

    @model_validator(mode="after")
    def _frames_ascend(self) -> TrackProposal:
        positions = [frame.position for frame in self.frames]
        if any(after <= before for before, after in zip(positions, positions[1:], strict=False)):
            raise ValueError("a proposed track's frames ascend by position, each once")
        held = [gap.position for gap in self.gaps]
        if any(after <= before for before, after in zip(held, held[1:], strict=False)):
            raise ValueError("a proposed track's gaps ascend by position, each once")
        if set(held) & set(positions):
            raise ValueError("an occurrence of a proposed track is visible or in a gap, not both")
        if held and held[-1] > positions[-1]:
            raise ValueError("a proposed track's gaps lie before its last visible frame")
        if held and held[0] < positions[0] and self.seed is None:
            raise ValueError("a gap before a track's first frame lies after the seed it continues")
        return self

    @model_serializer(mode="wrap")
    def _gapless_as_before(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        dumped: dict[str, Any] = handler(self)
        if not self.gaps:
            dumped.pop("gaps", None)
        return dumped


def observation_states(proposal: TrackProposal) -> tuple[tuple[int, ObservationState], ...]:
    """Each position ``proposal`` lists, visible or in a gap, with its state, by position."""
    return tuple(
        sorted(
            [(frame.position, ObservationState.VISIBLE) for frame in proposal.frames]
            + [(gap.position, gap.state) for gap in proposal.gaps]
        )
    )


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
    origin: TrackProposalOrigin,
    *,
    label_class: str,
    annotation_ids: Sequence[UUID],
    seed: UUID | None = None,
    gaps: Sequence[TrackProposalGap] = (),
) -> UUID:
    """The id a proposed track of these frames, made against this origin, is stored under.

    An unseeded run's ids are those it had before seeds existed, and a track
    without gaps has the id it had before gaps were listed.
    """
    payload: dict[str, JsonValue] = {
        "origin": origin.model_dump(mode="json", exclude=None if origin.seeds else {"seeds"}),
        "label_class": label_class,
        "frames": [str(one) for one in annotation_ids],
    }
    if seed is not None:
        payload["seed"] = str(seed)
    if gaps:
        payload["gaps"] = [gap.model_dump(mode="json") for gap in gaps]
    return _digest(payload)


def seed_of(origin: TrackProposalOrigin, proposal: TrackProposal) -> TrackSeed | None:
    """The origin's seed ``proposal`` continues, or ``None`` when it continues none."""
    return next((one for one in origin.seeds if one.keyframe.annotation_id == proposal.seed), None)


def track_proposal_matches(origin: TrackProposalOrigin, proposal: TrackProposal) -> bool:
    """Whether ``proposal`` is, unchanged, one that was proposed against ``origin``."""
    if proposal.seed is not None:
        seed = seed_of(origin, proposal)
        if seed is None or seed.keyframe.label_class != proposal.label_class:
            return False
    after = seeded_after(origin.seeds)
    if after is not None and proposal.frames[0].position <= after:
        return False
    if proposal.gaps and not _gaps_fit(origin, proposal):
        return False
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
        seed=proposal.seed,
        gaps=proposal.gaps,
    )


def _gaps_fit(origin: TrackProposalOrigin, proposal: TrackProposal) -> bool:
    """Whether the origin lists gaps, and each lies after the seed within ``max_gap``."""
    if not represents_gaps(origin.parameters):
        return False
    seed = seed_of(origin, proposal)
    anchors = [frame.position for frame in proposal.frames]
    if seed is not None:
        anchors.insert(0, seed.keyframe.position)
    for gap in proposal.gaps:
        before = max((one for one in anchors if one < gap.position), default=None)
        after = min(one for one in anchors if one > gap.position)
        if before is None or after - before - 1 > origin.parameters.max_gap:
            return False
    return True


SOURCE_JOB_KEY: Final = "source_id"
RANGE_START_KEY: Final = "start"
RANGE_END_KEY: Final = "end"
TRACKING_MODE_KEY: Final = "mode"
TRACKING_PROMPT_KEY: Final = "prompt"
ASSOCIATION_KEY: Final = "association"
TRACKING_CONFIDENCE_KEY: Final = "minimum_confidence"
TRACKING_SEEDS_KEY: Final = "seeds"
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
    seeds: Sequence[Keyframe] = (),
) -> dict[str, JsonValue]:
    """The payload the track-proposal handler expects: plain JSON, every value replayable.

    ``seeds`` are carried only when there are some, so an unseeded run's payload is unchanged.
    """
    payload: dict[str, JsonValue] = {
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
    if seeds:
        payload[TRACKING_SEEDS_KEY] = [seed.model_dump(mode="json") for seed in seeds]
    return payload
