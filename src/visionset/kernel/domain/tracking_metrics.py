# usage: from visionset.kernel.domain import EvaluatedTrack, TrackedBox, score_tracking
"""Tracking evaluation: predicted tracks scored against ground-truth tracks over one sequence.

:func:`score_tracking` reports the identity and temporal-consistency measures of
the TrackEval reference implementation for one sequence and one class of
axis-aligned boxes: CLEAR identity switches and fragmentations, the identity
measures (IDF1, IDP, IDR) from the optimal one-to-one matching of whole tracks,
and HOTA with its detection, association and localization components at every
alpha from 0.05 to 0.95, plus the mean IoU of the CLEAR matches overall and per
position.

**It measures, and never changes anything.** Inputs and the answer are values;
nothing is read from or written to a workspace. Answers depend only on the
tracks' ids and boxes: neither the order tracks are given in nor the order of
their boxes changes them. Where several matchings of a frame or of the whole
sequence score exactly the same, a fixed rule over the tracks' id order picks
one; TrackEval leaves such ties to its solver, so on exactly tied inputs the
two may pick different, equally scored matches.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping, Sequence
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.kernel.domain.tracking import MAX_TRACKING_OCCURRENCES, TrackProposalSet
from visionset.kernel.errors import InvalidSequenceRange

MATCH_IOU_THRESHOLD: Final = 0.5
"""The IoU at or above which CLEAR and the identity measures count a box as matched."""

_THRESHOLDS: Final = tuple(0.05 + step * 0.05 for step in range(19))

HOTA_ALPHAS: Final[tuple[float, ...]] = tuple(round(threshold, 2) for threshold in _THRESHOLDS)
"""The localization thresholds HOTA is swept over, 0.05 to 0.95."""

MAX_EVALUATED_TRACKS: Final = 50
"""The most tracks one side of an evaluation holds, and so the most boxes it holds at one position.

Matching is pure Python and cubic in the boxes of a position; at this cap a
dense worst case scores in a few seconds.
"""

MAX_BOX_COORDINATE: Final = 1e7
"""The largest magnitude a tracked box's corner coordinate takes, in pixels."""

MIN_BOX_SIDE: Final = 1e-6
"""The shortest side a tracked box takes, in pixels, as measured between its corners."""

MAX_TRACK_ID_LENGTH: Final = 200
"""The longest track id an evaluation takes."""

_EPS: Final = sys.float_info.epsilon
_CONTINUITY_BONUS: Final = 1000.0

_Corners = tuple[float, float, float, float]


class TrackedBox(BaseModel):
    """Where a track's object is at one position: an axis-aligned box in pixels.

    Values are taken as given: a ``bool`` is no number and an ``int`` position
    no float, so nothing is coerced.

    Raises:
        ValueError: a value is not finite or a side is not positive.
        InvalidSequenceRange: a corner coordinate's magnitude exceeds
            :data:`MAX_BOX_COORDINATE`, or a side measured between the corners
            is shorter than :data:`MIN_BOX_SIDE`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    position: int = Field(ge=0, strict=True)
    x: float = Field(strict=True)
    y: float = Field(strict=True)
    width: float = Field(gt=0.0, strict=True)
    height: float = Field(gt=0.0, strict=True)

    @model_validator(mode="after")
    def _measurable(self) -> TrackedBox:
        x0, y0, x1, y1 = self.corners
        if max(abs(x0), abs(y0), abs(x1), abs(y1)) > MAX_BOX_COORDINATE:
            raise InvalidSequenceRange(
                f"a tracked box's corners lie within {MAX_BOX_COORDINATE:g} pixels of the origin"
            )
        if min(x1 - x0, y1 - y0) < MIN_BOX_SIDE:
            raise InvalidSequenceRange(
                f"a tracked box's sides are at least {MIN_BOX_SIDE:g} pixels"
            )
        return self

    @property
    def corners(self) -> _Corners:
        return (self.x, self.y, self.x + self.width, self.y + self.height)


class EvaluatedTrack(BaseModel):
    """One track, true or predicted: an id and its boxes in ascending position, one per position.

    Raises:
        ValueError: ``boxes`` is empty, or does not ascend by position, each once.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1, max_length=MAX_TRACK_ID_LENGTH, strict=True)
    boxes: tuple[TrackedBox, ...] = Field(min_length=1, max_length=MAX_TRACKING_OCCURRENCES)

    @model_validator(mode="after")
    def _ascending(self) -> EvaluatedTrack:
        positions = [box.position for box in self.boxes]
        if any(after <= before for before, after in zip(positions, positions[1:], strict=False)):
            raise ValueError("a track's boxes ascend by position, each once")
        return self


class HotaAtAlpha(BaseModel):
    """HOTA and its parts at one localization threshold."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    alpha: float
    hota: float
    detection_accuracy: float
    association_accuracy: float
    localization_accuracy: float
    true_positives: int
    false_negatives: int
    false_positives: int


class FrameTrackingScore(BaseModel):
    """What CLEAR matched at one position held by either side."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    position: int
    ground_truth: int
    predicted: int
    matched: int
    id_switches: int
    #: Mean IoU of the position's matches, or ``None`` when nothing matched there.
    mean_iou: float | None


class TrackingScore(BaseModel):
    """How predicted tracks follow the true ones over one sequence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ground_truth_tracks: int
    predicted_tracks: int
    ground_truth_boxes: int
    predicted_boxes: int
    #: CLEAR: a true track matched to another predicted id than its last match.
    id_switches: int
    #: CLEAR: each time a true track is matched again after an unmatched position, after the first.
    fragmentations: int
    #: Mean IoU of the CLEAR matches, or ``None`` when nothing matched.
    mean_matched_iou: float | None
    idtp: int
    idfp: int
    idfn: int
    idp: float
    idr: float
    idf1: float
    #: The means over :data:`HOTA_ALPHAS`.
    hota: float
    detection_accuracy: float
    association_accuracy: float
    localization_accuracy: float
    by_alpha: tuple[HotaAtAlpha, ...]
    frames: tuple[FrameTrackingScore, ...]


def _assign(weights: Sequence[Sequence[float]]) -> list[tuple[int, int]]:
    rows = len(weights)
    columns = len(weights[0])
    flipped = rows > columns
    cost = [[-value for value in row] for row in weights]
    if flipped:
        cost = [list(column) for column in zip(*cost, strict=True)]
        rows, columns = columns, rows
    u = [0.0] * (rows + 1)
    v = [0.0] * (columns + 1)
    owner = [0] * (columns + 1)
    way = [0] * (columns + 1)
    for row in range(1, rows + 1):
        owner[0] = row
        current = 0
        least = [math.inf] * (columns + 1)
        used = [False] * (columns + 1)
        for _ in range(columns + 1):
            used[current] = True
            held = owner[current]
            line = cost[held - 1]
            delta = math.inf
            nearest = 0
            for column in range(1, columns + 1):
                if not used[column]:
                    reduced = line[column - 1] - u[held] - v[column]
                    if reduced < least[column]:
                        least[column] = reduced
                        way[column] = current
                    if least[column] < delta:
                        delta = least[column]
                        nearest = column
            for column in range(columns + 1):
                if used[column]:
                    u[owner[column]] += delta
                    v[column] -= delta
                else:
                    least[column] -= delta
            current = nearest
            if owner[current] == 0:
                break
        while current:
            previous = way[current]
            owner[current] = owner[previous]
            current = previous
    pairs = [(owner[column] - 1, column - 1) for column in range(1, columns + 1) if owner[column]]
    if flipped:
        pairs = [(column, row) for row, column in pairs]
    return sorted(pairs)


def _maximize(weights: Mapping[tuple[int, int], float]) -> list[tuple[int, int]]:
    """A one-to-one matching of greatest total weight, among pairs of positive weight only.

    Pairs that share no row or column with each other are matched apart, so a
    sparse problem stays small; a pair outside ``weights`` weighs nothing.
    """
    parent: dict[tuple[str, int], tuple[str, int]] = {}

    def root(node: tuple[str, int]) -> tuple[str, int]:
        while parent.setdefault(node, node) != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for row, column in weights:
        parent[root(("r", row))] = root(("c", column))
    groups: dict[tuple[str, int], tuple[set[int], set[int]]] = {}
    for row, column in weights:
        held_rows, held_columns = groups.setdefault(root(("r", row)), (set(), set()))
        held_rows.add(row)
        held_columns.add(column)
    matched: list[tuple[int, int]] = []
    for held_rows, held_columns in groups.values():
        ordered_rows = sorted(held_rows)
        ordered_columns = sorted(held_columns)
        local = [
            [weights.get((row, column), 0.0) for column in ordered_columns] for row in ordered_rows
        ]
        for row, column in _assign(local):
            pair = (ordered_rows[row], ordered_columns[column])
            if pair in weights:
                matched.append(pair)
    return sorted(matched)


def _iou(first: _Corners, second: _Corners) -> float:
    """TrackEval's box IoU: areas between the corners, so identical boxes score exactly 1."""
    fx0, fy0, fx1, fy1 = first
    sx0, sy0, sx1, sy1 = second
    width = min(fx1, sx1) - max(fx0, sx0)
    height = min(fy1, sy1) - max(fy0, sy0)
    if width <= 0.0 or height <= 0.0:
        return 0.0
    overlap = width * height
    union = (fx1 - fx0) * (fy1 - fy0) + (sx1 - sx0) * (sy1 - sy0) - overlap
    if union <= _EPS:
        return 0.0
    return overlap / union


def _require_side(name: str, tracks: Sequence[EvaluatedTrack]) -> None:
    if len(tracks) > MAX_EVALUATED_TRACKS:
        raise InvalidSequenceRange(
            f"an evaluation holds at most {MAX_EVALUATED_TRACKS} {name} tracks, not {len(tracks)}"
        )
    ids = [track.id for track in tracks]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{name} track ids are unique")


def score_tracking(
    truth: Sequence[EvaluatedTrack], predicted: Sequence[EvaluatedTrack]
) -> TrackingScore:
    """Score ``predicted`` tracks against ``truth`` over one sequence, TrackEval's way.

    Similarity is box IoU. Only positions some track holds are scored; a
    position neither side holds changes nothing, as in TrackEval.

    CLEAR matches each position by the Hungarian method over pairs with IoU at
    least :data:`MATCH_IOU_THRESHOLD`, preferring the pair that continues the
    previous position's match; a match to another id than the true track's last
    one is an identity switch. The identity measures match whole tracks one to
    one to maximize IDTP, the boxes of matched tracks overlapping by at least
    the threshold. HOTA matches each position once to maximize alignment times
    IoU and counts a match at each alpha where its IoU reaches alpha.

    With no boxes on a side, TrackEval's conventions hold: IDF1, IDP, IDR,
    HOTA, DetA and AssA are 0 and LocA is 1; the mean IoUs are ``None``.

    Raises:
        InvalidSequenceRange: a side holds more than :data:`MAX_EVALUATED_TRACKS`
            tracks, or the two sides together hold more than
            :data:`~visionset.kernel.domain.MAX_TRACKING_OCCURRENCES` positions.
        ValueError: two tracks of one side share an id.
    """
    _require_side("ground-truth", truth)
    _require_side("predicted", predicted)
    gts = sorted(truth, key=lambda track: track.id)
    prs = sorted(predicted, key=lambda track: track.id)
    held: dict[int, tuple[list[tuple[int, _Corners]], list[tuple[int, _Corners]]]] = {}
    for side, tracks in ((0, gts), (1, prs)):
        for index, track in enumerate(tracks):
            for box in track.boxes:
                at = held.setdefault(box.position, ([], []))
                at[side].append((index, box.corners))
    if len(held) > MAX_TRACKING_OCCURRENCES:
        raise InvalidSequenceRange(
            f"an evaluation covers at most {MAX_TRACKING_OCCURRENCES} positions, not {len(held)}"
        )
    positions = sorted(held)
    gt_count = [len(track.boxes) for track in gts]
    pr_count = [len(track.boxes) for track in prs]
    total_gt = sum(gt_count)
    total_pr = sum(pr_count)
    similarities: dict[int, dict[tuple[int, int], float]] = {}
    for position in positions:
        gt_here, pr_here = held[position]
        similarities[position] = {
            (row, column): overlap
            for row, (_, first) in enumerate(gt_here)
            for column, (_, second) in enumerate(pr_here)
            if (overlap := _iou(first, second)) > 0.0
        }

    last_match: list[int | None] = [None] * len(gts)
    step_match: list[int | None] = [None] * len(gts)
    restarts = [0] * len(gts)
    switches = 0
    matched_iou_sum = 0.0
    matched_total = 0
    identity_overlap: dict[tuple[int, int], int] = {}
    frames = []
    for position in positions:
        gt_here, pr_here = held[position]
        similarity = similarities[position]
        frame_switches = 0
        frame_iou: list[float] = []
        if gt_here and pr_here:
            weights = {}
            for (row, column), overlap in similarity.items():
                gt_index, pr_index = gt_here[row][0], pr_here[column][0]
                if overlap >= MATCH_IOU_THRESHOLD:
                    key = (gt_index, pr_index)
                    identity_overlap[key] = identity_overlap.get(key, 0) + 1
                if overlap >= MATCH_IOU_THRESHOLD - _EPS:
                    bonus = _CONTINUITY_BONUS if step_match[gt_index] == pr_index else 0.0
                    weights[(row, column)] = bonus + overlap
            matches = _maximize(weights)
            for row, column in matches:
                gt_index, pr_index = gt_here[row][0], pr_here[column][0]
                if last_match[gt_index] is not None and last_match[gt_index] != pr_index:
                    frame_switches += 1
                if step_match[gt_index] is None:
                    restarts[gt_index] += 1
                frame_iou.append(similarity[(row, column)])
            step_match = [None] * len(gts)
            for row, column in matches:
                gt_index, pr_index = gt_here[row][0], pr_here[column][0]
                last_match[gt_index] = pr_index
                step_match[gt_index] = pr_index
        switches += frame_switches
        matched_iou_sum += sum(frame_iou)
        matched_total += len(frame_iou)
        frames.append(
            FrameTrackingScore(
                position=position,
                ground_truth=len(gt_here),
                predicted=len(pr_here),
                matched=len(frame_iou),
                id_switches=frame_switches,
                mean_iou=sum(frame_iou) / len(frame_iou) if frame_iou else None,
            )
        )

    idtp = sum(identity_overlap[pair] for pair in _maximize(identity_overlap))
    idfn = total_gt - idtp
    idfp = total_pr - idtp

    potential: dict[tuple[int, int], float] = {}
    for position in positions:
        gt_here, pr_here = held[position]
        similarity = similarities[position]
        row_sum = [0.0] * len(gt_here)
        column_sum = [0.0] * len(pr_here)
        for (row, column), overlap in similarity.items():
            row_sum[row] += overlap
            column_sum[column] += overlap
        for (row, column), overlap in similarity.items():
            denominator = row_sum[row] + column_sum[column] - overlap
            if denominator > _EPS:
                key = (gt_here[row][0], pr_here[column][0])
                potential[key] = potential.get(key, 0.0) + overlap / denominator
    alignment = {
        (g, p): value / (gt_count[g] + pr_count[p] - value) for (g, p), value in potential.items()
    }
    true_positives = [0] * len(_THRESHOLDS)
    localization = [0.0] * len(_THRESHOLDS)
    pair_matches: list[dict[tuple[int, int], int]] = [{} for _ in _THRESHOLDS]
    for position in positions:
        gt_here, pr_here = held[position]
        similarity = similarities[position]
        weights = {}
        for (row, column), overlap in similarity.items():
            score = alignment.get((gt_here[row][0], pr_here[column][0]), 0.0) * overlap
            if score > 0.0:
                weights[(row, column)] = score
        matches = _maximize(weights)
        for level, threshold in enumerate(_THRESHOLDS):
            for row, column in matches:
                overlap = similarity[(row, column)]
                if overlap >= threshold - _EPS:
                    true_positives[level] += 1
                    localization[level] += overlap
                    key = (gt_here[row][0], pr_here[column][0])
                    pair_matches[level][key] = pair_matches[level].get(key, 0) + 1

    by_alpha = []
    for level, alpha in enumerate(HOTA_ALPHAS):
        tp = true_positives[level]
        fn = total_gt - tp
        fp = total_pr - tp
        association = sum(
            count * count / max(1, gt_count[g] + pr_count[p] - count)
            for (g, p), count in pair_matches[level].items()
        ) / max(1, tp)
        detection = tp / max(1, tp + fn + fp)
        by_alpha.append(
            HotaAtAlpha(
                alpha=alpha,
                hota=math.sqrt(detection * association),
                detection_accuracy=detection,
                association_accuracy=association,
                localization_accuracy=max(1e-10, localization[level]) / max(1e-10, tp),
                true_positives=tp,
                false_negatives=fn,
                false_positives=fp,
            )
        )

    def mean(values: Sequence[float]) -> float:
        return sum(values) / len(values)

    return TrackingScore(
        ground_truth_tracks=len(gts),
        predicted_tracks=len(prs),
        ground_truth_boxes=total_gt,
        predicted_boxes=total_pr,
        id_switches=switches,
        fragmentations=sum(count - 1 for count in restarts if count),
        mean_matched_iou=matched_iou_sum / matched_total if matched_total else None,
        idtp=idtp,
        idfp=idfp,
        idfn=idfn,
        idp=idtp / max(1, idtp + idfp),
        idr=idtp / max(1, idtp + idfn),
        idf1=idtp / max(1.0, idtp + 0.5 * idfp + 0.5 * idfn),
        hota=mean([one.hota for one in by_alpha]),
        detection_accuracy=mean([one.detection_accuracy for one in by_alpha]),
        association_accuracy=mean([one.association_accuracy for one in by_alpha]),
        localization_accuracy=mean([one.localization_accuracy for one in by_alpha]),
        by_alpha=tuple(by_alpha),
        frames=tuple(frames),
    )


def evaluated_tracks(
    proposals: TrackProposalSet, *, label_class: str | None = None
) -> tuple[EvaluatedTrack, ...]:
    """Each proposed track of one class as an :class:`EvaluatedTrack`: its id and its visible boxes.

    Gaps are not boxes: an occluded gap's predicted box is never scored. With
    ``label_class`` only that class's tracks are taken; it may be left out only
    when the set holds at most one class.

    Raises:
        InvalidSequenceRange: ``label_class`` is left out of a set holding
            several classes, two tracks share an id, or a box is no
            :class:`TrackedBox`.
    """
    ids = [proposal.id for proposal in proposals.tracks]
    if len(set(ids)) != len(ids):
        raise InvalidSequenceRange("proposed track ids are unique")
    classes = sorted({proposal.label_class for proposal in proposals.tracks})
    if label_class is None and len(classes) > 1:
        raise InvalidSequenceRange(
            f"proposals hold the classes {classes}; name the label_class to evaluate"
        )
    taken = [
        proposal
        for proposal in proposals.tracks
        if label_class is None or proposal.label_class == label_class
    ]
    try:
        return tuple(
            EvaluatedTrack(
                id=str(proposal.id),
                boxes=tuple(
                    TrackedBox(
                        position=frame.position,
                        x=frame.geometry.x,
                        y=frame.geometry.y,
                        width=frame.geometry.width,
                        height=frame.geometry.height,
                    )
                    for frame in proposal.frames
                ),
            )
            for proposal in taken
        )
    except ValidationError as error:
        raise InvalidSequenceRange(f"a proposed track is no evaluated track: {error}") from error
