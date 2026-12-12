"""Tracking evaluation: CLEAR, identity and HOTA measures on toy, random and synthetic sequences."""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from itertools import permutations
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel import InvalidSequenceRange
from visionset.kernel.domain import (
    HOTA_ALPHAS,
    MATCH_IOU_THRESHOLD,
    MAX_BOX_COORDINATE,
    MAX_EVALUATED_TRACKS,
    MAX_TRACK_ID_LENGTH,
    MAX_TRACKING_OCCURRENCES,
    MIN_BOX_SIDE,
    AssociationGating,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    EvaluatedTrack,
    ModelCapability,
    ReidentificationGates,
    ReidentificationStatus,
    SequenceRange,
    TrackedBox,
    TrackingScore,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalOrigin,
    TrackProposalSet,
    associate_with_gaps,
    association_algorithm,
    evaluated_tracks,
    reidentify,
    score_tracking,
    track_frame_annotation_id,
    track_proposal_id,
)
from visionset.kernel.domain.tracking_metrics import _iou as metrics_iou

Frames = list[tuple[int, list[Candidate]]]


def at(position: int, x: float, y: float = 0.0, side: float = 10.0) -> TrackedBox:
    return TrackedBox(position=position, x=x, y=y, width=side, height=side)


def moving(
    name: str, positions: Sequence[int], *, x: float = 0.0, y: float = 0.0, speed: float = 5.0
) -> EvaluatedTrack:
    return EvaluatedTrack(id=name, boxes=tuple(at(k, x + speed * k, y) for k in positions))


def cut(track: EvaluatedTrack, name: str, positions: Sequence[int]) -> EvaluatedTrack:
    """``track``'s boxes at ``positions``, under another id."""
    return EvaluatedTrack(id=name, boxes=tuple(b for b in track.boxes if b.position in positions))


A = moving("A", range(6))
B = moving("B", range(6), y=100.0)


# --- an independent reference, written from TrackEval's code with brute-force matching ---


def _best(matrix: list[list[float]]) -> list[tuple[int, int]]:
    rows = len(matrix)
    columns = len(matrix[0]) if rows else 0
    if not rows or not columns:
        return []
    best: list[tuple[int, int]] = []
    top = -math.inf
    if rows <= columns:
        for chosen in permutations(range(columns), rows):
            pairs = list(enumerate(chosen))
            total = sum(matrix[r][c] for r, c in pairs)
            if total > top + 1e-12:
                top, best = total, pairs
    else:
        for chosen in permutations(range(rows), columns):
            pairs = [(r, c) for c, r in enumerate(chosen)]
            total = sum(matrix[r][c] for r, c in pairs)
            if total > top + 1e-12:
                top, best = total, pairs
    return best


def _iou(first: TrackedBox, second: TrackedBox) -> float:
    fx0, fy0, fx1, fy1 = first.x, first.y, first.x + first.width, first.y + first.height
    sx0, sy0, sx1, sy1 = second.x, second.y, second.x + second.width, second.y + second.height
    width = max(0.0, min(fx1, sx1) - max(fx0, sx0))
    height = max(0.0, min(fy1, sy1) - max(fy0, sy0))
    inter = width * height
    union = (fx1 - fx0) * (fy1 - fy0) + (sx1 - sx0) * (sy1 - sy0) - inter
    return 0.0 if union <= 2.220446049250313e-16 else inter / union


def reference(
    truth: Sequence[EvaluatedTrack], predicted: Sequence[EvaluatedTrack]
) -> dict[str, Any]:
    eps = 2.220446049250313e-16
    every = [b.position for t in [*truth, *predicted] for b in t.boxes]
    steps = range(min(every), max(every) + 1) if every else range(0)
    gt = [[(i, b) for i, t in enumerate(truth) for b in t.boxes if b.position == k] for k in steps]
    pr = [
        [(j, b) for j, t in enumerate(predicted) for b in t.boxes if b.position == k] for k in steps
    ]
    sim = [[[_iou(g, p) for _, p in pt] for _, g in gt_] for gt_, pt in zip(gt, pr, strict=True)]
    ng, nt = len(truth), len(predicted)
    gt_count = [len(t.boxes) for t in truth]
    pr_count = [len(t.boxes) for t in predicted]
    n_gt = sum(gt_count)

    idsw, frag_count = 0, [0] * ng
    prev: list[int | None] = [None] * ng
    prev_step: list[int | None] = [None] * ng
    tp_sum, tp = 0.0, 0
    for gt_, pt, s in zip(gt, pr, sim, strict=True):
        if not gt_ or not pt:
            continue
        score = [
            [
                0.0
                if s[r][c] < 0.5 - eps
                else 1000.0 * (prev_step[gt_[r][0]] == pt[c][0]) + s[r][c]
                for c in range(len(pt))
            ]
            for r in range(len(gt_))
        ]
        matched = [(r, c) for r, c in _best(score) if score[r][c] > 0 + eps]
        for r, c in matched:
            g, p = gt_[r][0], pt[c][0]
            idsw += prev[g] is not None and prev[g] != p
            frag_count[g] += prev_step[g] is None
            tp_sum += s[r][c]
            tp += 1
        prev_step = [None] * ng
        for r, c in matched:
            prev[gt_[r][0]] = pt[c][0]
            prev_step[gt_[r][0]] = pt[c][0]

    potential = [[0] * nt for _ in range(ng)]
    for gt_, pt, s in zip(gt, pr, sim, strict=True):
        for r, (g, _) in enumerate(gt_):
            for c, (p, _) in enumerate(pt):
                potential[g][p] += s[r][c] >= 0.5
    size = ng + nt
    fp = [[0.0] * size for _ in range(size)]
    fn = [[0.0] * size for _ in range(size)]
    for r in range(ng, size):
        for c in range(nt):
            fp[r][c] = 1e10
    for r in range(ng):
        for c in range(nt, size):
            fn[r][c] = 1e10
    for g in range(ng):
        for c in range(nt):
            fn[g][c] = gt_count[g]
        fn[g][nt + g] = gt_count[g]
    for p in range(nt):
        for r in range(ng):
            fp[r][p] = pr_count[p]
        fp[p + ng][p] = pr_count[p]
    for g in range(ng):
        for p in range(nt):
            fn[g][p] -= potential[g][p]
            fp[g][p] -= potential[g][p]
    if size <= 6:
        pairs = _best([[-(fn[r][c] + fp[r][c]) for c in range(size)] for r in range(size)])
        idfn = sum(fn[r][c] for r, c in pairs)
        idfp = sum(fp[r][c] for r, c in pairs)
        idtp = n_gt - idfn
    else:
        # The padded problem is the one-to-one matching of most potential matches.
        idtp = sum(potential[g][p] for g, p in _best([[float(x) for x in r] for r in potential]))
        idfn = n_gt - idtp
        idfp = sum(pr_count) - idtp

    pot = [[0.0] * nt for _ in range(ng)]
    for gt_, pt, s in zip(gt, pr, sim, strict=True):
        for r, (g, _) in enumerate(gt_):
            for c, (p, _) in enumerate(pt):
                denom = sum(s[r]) + sum(s[x][c] for x in range(len(gt_))) - s[r][c]
                if denom > 0 + eps:
                    pot[g][p] += s[r][c] / denom
    align = [
        [pot[g][p] / (gt_count[g] + pr_count[p] - pot[g][p]) for p in range(nt)] for g in range(ng)
    ]
    alphas = [0.05 + i * 0.05 for i in range(19)]
    h_tp, h_fn, h_fp, loc = [0] * 19, [0] * 19, [0] * 19, [0.0] * 19
    counts = [[[0] * nt for _ in range(ng)] for _ in alphas]
    for gt_, pt, s in zip(gt, pr, sim, strict=True):
        if not gt_:
            for a in range(19):
                h_fp[a] += len(pt)
            continue
        if not pt:
            for a in range(19):
                h_fn[a] += len(gt_)
            continue
        score = [
            [align[gt_[r][0]][pt[c][0]] * s[r][c] for c in range(len(pt))] for r in range(len(gt_))
        ]
        matches = _best(score)
        for a, alpha in enumerate(alphas):
            hit = [(r, c) for r, c in matches if s[r][c] >= alpha - eps]
            h_tp[a] += len(hit)
            h_fn[a] += len(gt_) - len(hit)
            h_fp[a] += len(pt) - len(hit)
            for r, c in hit:
                loc[a] += s[r][c]
                counts[a][gt_[r][0]][pt[c][0]] += 1
    hota, det, ass, loca = [], [], [], []
    for a in range(19):
        m = counts[a]
        ass_a = sum(
            m[g][p] * m[g][p] / max(1, gt_count[g] + pr_count[p] - m[g][p])
            for g in range(ng)
            for p in range(nt)
        ) / max(1, h_tp[a])
        det_a = h_tp[a] / max(1, h_tp[a] + h_fn[a] + h_fp[a])
        det.append(det_a)
        ass.append(ass_a)
        hota.append(math.sqrt(det_a * ass_a))
        loca.append(max(1e-10, loc[a]) / max(1e-10, h_tp[a]))
    return {
        "id_switches": idsw,
        "fragmentations": sum(c - 1 for c in frag_count if c > 0),
        "mean_matched_iou": tp_sum / tp if tp else None,
        "idtp": idtp,
        "idfp": idfp,
        "idfn": idfn,
        "idf1": idtp / max(1, idtp + 0.5 * idfp + 0.5 * idfn),
        "hota": sum(hota) / 19,
        "detection_accuracy": sum(det) / 19,
        "association_accuracy": sum(ass) / 19,
        "localization_accuracy": sum(loca) / 19,
        "by_alpha_hota": hota,
    }


def agrees(score: TrackingScore, expected: Mapping[str, Any]) -> None:
    for name, value in expected.items():
        if name == "by_alpha_hota":
            got = [one.hota for one in score.by_alpha]
            assert got == pytest.approx(value, abs=1e-12), name
        elif value is None:
            assert getattr(score, name) is None, name
        else:
            assert getattr(score, name) == pytest.approx(value, abs=1e-12), name


# --- toy tracks with hand-derived values -------------------------------------------------


def test_the_published_bounds_and_thresholds() -> None:
    assert tuple(k / 100 for k in range(5, 100, 5)) == HOTA_ALPHAS
    assert (MATCH_IOU_THRESHOLD, MAX_EVALUATED_TRACKS, MAX_TRACK_ID_LENGTH) == (0.5, 50, 200)
    assert (MAX_BOX_COORDINATE, MIN_BOX_SIDE) == (1e7, 1e-6)


def test_perfect_tracking_scores_one() -> None:
    score = score_tracking([A, B], [cut(A, "p", range(6)), cut(B, "q", range(6))])

    assert (score.idf1, score.hota, score.mean_matched_iou) == (1.0, 1.0, 1.0)
    assert (score.detection_accuracy, score.association_accuracy) == (1.0, 1.0)
    assert score.localization_accuracy == 1.0
    assert (score.id_switches, score.fragmentations) == (0, 0)
    assert (score.idtp, score.idfp, score.idfn) == (12, 0, 0)
    assert [one.alpha for one in score.by_alpha] == list(HOTA_ALPHAS)
    assert len(score.frames) == 6
    assert score.frames[0].model_dump() == {
        "position": 0,
        "ground_truth": 2,
        "predicted": 2,
        "matched": 2,
        "id_switches": 0,
        "mean_iou": 1.0,
    }


def test_a_single_identity_switch() -> None:
    score = score_tracking([A], [cut(A, "p", range(3)), cut(A, "q", range(3, 6))])

    # IDTP is one id's 3 boxes of 6; AssA = 2 * 3 * (3 / (6 + 3 - 3)) / 6 = 1/2.
    assert score.id_switches == 1
    assert [one.id_switches for one in score.frames] == [0, 0, 0, 1, 0, 0]
    assert score.fragmentations == 0
    assert (score.idtp, score.idfp, score.idfn, score.idf1) == (3, 3, 3, 0.5)
    assert score.detection_accuracy == 1.0
    assert score.association_accuracy == pytest.approx(0.5)
    assert score.hota == pytest.approx(math.sqrt(0.5))


def test_a_track_missed_at_one_position_fragments_only_when_the_position_has_predictions() -> None:
    gap = [0, 1, 2, 4, 5]
    alone = score_tracking([A], [cut(A, "p", gap)])
    beside = score_tracking([A, B], [cut(A, "p", gap), cut(B, "q", range(6))])

    # TrackEval keeps a match across a position the tracker holds no box at.
    assert (alone.fragmentations, alone.id_switches) == (0, 0)
    assert (beside.fragmentations, beside.id_switches) == (1, 0)
    assert alone.idf1 == pytest.approx(5 / 5.5)
    # TP 5, FN 1; AssA = 5 * (5 / (6 + 5 - 5)) / 5.
    assert alone.detection_accuracy == pytest.approx(5 / 6)
    assert alone.association_accuracy == pytest.approx(5 / 6)
    assert alone.hota == pytest.approx(5 / 6)


def test_a_missed_object() -> None:
    score = score_tracking([A, B], [cut(A, "p", range(6))])

    assert (score.idtp, score.idfp, score.idfn) == (6, 0, 6)
    assert (score.idp, score.idr) == (1.0, 0.5)
    assert score.idf1 == pytest.approx(6 / 9)
    assert score.detection_accuracy == pytest.approx(0.5)
    assert score.association_accuracy == 1.0
    assert score.hota == pytest.approx(math.sqrt(0.5))
    assert score.frames[0].matched == 1


def test_a_false_positive_track() -> None:
    ghost = moving("ghost", range(2, 6), y=300.0)
    score = score_tracking([A], [cut(A, "p", range(6)), ghost])

    assert (score.idtp, score.idfp, score.idfn) == (6, 4, 0)
    assert score.idf1 == pytest.approx(6 / 8)
    assert score.idp == pytest.approx(0.6)
    assert score.idr == 1.0
    assert score.detection_accuracy == pytest.approx(0.6)
    assert score.association_accuracy == 1.0


def test_identities_swapped_at_a_crossing() -> None:
    right = moving("right", range(6), speed=10.0)
    left = moving("left", range(6), x=50.0, speed=-10.0, y=4.0)
    first = EvaluatedTrack(id="p", boxes=right.boxes[:3] + left.boxes[3:])
    second = EvaluatedTrack(id="q", boxes=left.boxes[:3] + right.boxes[3:])

    score = score_tracking([right, left], [first, second])

    # Each matched pair shares 3 of 6 + 6 boxes: AssA = 3 / (6 + 6 - 3) = 1/3.
    assert score.id_switches == 2
    assert (score.idtp, score.idf1) == (6, 0.5)
    assert score.association_accuracy == pytest.approx(1 / 3)
    assert score.detection_accuracy == 1.0


def test_an_occlusion_gap_left_empty_on_both_sides_costs_nothing() -> None:
    seen = [0, 1, 2, 5, 6, 7]
    truth = moving("A", seen)

    score = score_tracking([truth], [cut(truth, "p", seen)])

    assert (score.idf1, score.hota, score.id_switches, score.fragmentations) == (1.0, 1.0, 0, 0)
    assert [one.position for one in score.frames] == seen


def test_a_box_coasted_through_an_occlusion_is_a_false_positive() -> None:
    truth = moving("A", [0, 1, 2, 5, 6, 7])
    coasting = moving("p", range(8))

    score = score_tracking([truth], [coasting])

    assert (score.idtp, score.idfp, score.idfn) == (6, 2, 0)
    assert score.detection_accuracy == pytest.approx(0.75)


def test_reappearance_under_a_new_id_is_a_switch_across_the_gap() -> None:
    truth = moving("A", [0, 1, 2, 5, 6, 7])

    score = score_tracking([truth], [cut(truth, "p", [0, 1, 2]), cut(truth, "q", [5, 6, 7])])

    assert score.id_switches == 1
    assert score.idf1 == 0.5
    assert score.hota == pytest.approx(math.sqrt(0.5))


def test_a_new_object_appearing_followed_from_its_first_frame_is_perfect() -> None:
    late = moving("late", range(3, 6), y=50.0)

    score = score_tracking([A, late], [cut(A, "p", range(6)), cut(late, "q", range(3, 6))])

    assert (score.idf1, score.hota, score.id_switches) == (1.0, 1.0, 0)
    assert [one.ground_truth for one in score.frames] == [1, 1, 1, 2, 2, 2]


def test_localization_is_swept_over_alpha() -> None:
    shifted = EvaluatedTrack(id="p", boxes=tuple(at(b.position, b.x + 2.0) for b in A.boxes))

    score = score_tracking([A], [shifted])

    # IoU 80/120 = 2/3 matches at the 13 alphas 0.05..0.65 and none above.
    assert [one.true_positives for one in score.by_alpha] == [6] * 13 + [0] * 6
    assert score.by_alpha[12].localization_accuracy == pytest.approx(2 / 3)
    assert score.by_alpha[13].localization_accuracy == 1.0
    assert score.by_alpha[13].false_negatives == score.by_alpha[13].false_positives == 6
    assert score.hota == pytest.approx(13 / 19)
    assert score.detection_accuracy == pytest.approx(13 / 19)
    assert score.localization_accuracy == pytest.approx((13 * 2 / 3 + 6) / 19)
    assert score.mean_matched_iou == pytest.approx(2 / 3)
    assert score.idf1 == 1.0


def test_an_iou_of_exactly_one_half_matches() -> None:
    truth = EvaluatedTrack(id="A", boxes=(TrackedBox(position=0, x=0, y=0, width=2, height=1),))
    half = EvaluatedTrack(id="p", boxes=(TrackedBox(position=0, x=0, y=0, width=1, height=1),))

    score = score_tracking([truth], [half])

    assert (score.idtp, score.frames[0].matched, score.mean_matched_iou) == (1, 1, 0.5)
    assert [one.true_positives for one in score.by_alpha] == [1] * 10 + [0] * 9


def test_an_iou_a_rounding_error_below_one_half_matches_for_clear_but_not_for_identity() -> None:
    truth = EvaluatedTrack(
        id="A", boxes=(TrackedBox(position=0, x=0, y=0, width=18 / 7, height=1),)
    )
    near = EvaluatedTrack(id="p", boxes=(TrackedBox(position=0, x=0, y=0, width=9 / 7, height=1),))

    score = score_tracking([truth], [near])

    # TrackEval's CLEAR allows one float epsilon below the threshold; its identity measure does not.
    assert score.mean_matched_iou is not None
    assert 0.5 - 1e-15 < score.mean_matched_iou < 0.5
    assert (score.frames[0].matched, score.idtp) == (1, 0)


def test_an_iou_equal_to_an_alpha_whose_float_overshoots_it_still_counts() -> None:
    truth = EvaluatedTrack(id="A", boxes=(TrackedBox(position=0, x=0, y=0, width=5, height=1),))
    inner = EvaluatedTrack(id="p", boxes=(TrackedBox(position=0, x=0, y=0, width=3, height=1),))

    score = score_tracking([truth], [inner])

    assert score.by_alpha[11].alpha == 0.6
    assert [one.true_positives for one in score.by_alpha] == [1] * 12 + [0] * 7


def test_a_single_box_tracked_perfectly_scores_one() -> None:
    one = moving("A", [0])

    score = score_tracking([one], [cut(one, "p", [0])])

    assert (score.hota, score.detection_accuracy, score.association_accuracy) == (1.0, 1.0, 1.0)
    assert (score.idf1, score.idp, score.idr) == (1.0, 1.0, 1.0)


def test_a_match_below_one_half_counts_for_hota_only() -> None:
    shifted = EvaluatedTrack(id="p", boxes=tuple(at(b.position, b.x + 4.0) for b in A.boxes))

    score = score_tracking([A], [shifted])

    assert (score.idtp, score.mean_matched_iou) == (0, None)
    assert score.frames[0].mean_iou is None
    assert score.by_alpha[0].true_positives == 6


def test_clear_keeps_the_previous_match_over_a_better_swap() -> None:
    near = EvaluatedTrack(id="A", boxes=(at(0, 0.0), at(1, 0.0)))
    beside = EvaluatedTrack(id="B", boxes=(at(0, 1.0), at(1, 1.0)))
    first = EvaluatedTrack(id="p", boxes=(at(0, 0.0), at(1, 1.0)))
    second = EvaluatedTrack(id="q", boxes=(at(0, 1.0), at(1, 0.0)))

    score = score_tracking([near, beside], [first, second])

    assert score.id_switches == 0
    assert score.frames[1].mean_iou == pytest.approx(9 / 11)


def test_a_switch_is_counted_against_the_last_match_even_after_an_unmatched_position() -> None:
    other = moving("o", [3], y=300.0)
    score = score_tracking([A], [cut(A, "p", [0, 1, 2]), other, cut(A, "q", [4, 5])])

    assert (score.id_switches, score.fragmentations) == (1, 1)
    assert [one.id_switches for one in score.frames] == [0, 0, 0, 0, 1, 0]


@pytest.mark.parametrize(
    ("truth", "predicted"),
    [([], []), ([A], []), ([], [A])],
    ids=["nothing", "truth-only", "predicted-only"],
)
def test_empty_sides_follow_trackeval(
    truth: list[EvaluatedTrack], predicted: list[EvaluatedTrack]
) -> None:
    score = score_tracking(truth, predicted)

    assert (score.idf1, score.idp, score.idr, score.hota) == (0.0, 0.0, 0.0, 0.0)
    assert (score.detection_accuracy, score.association_accuracy) == (0.0, 0.0)
    assert score.localization_accuracy == 1.0
    assert score.mean_matched_iou is None
    assert (score.idfn, score.idfp) == (len(truth) * 6, len(predicted) * 6)
    assert all(one.mean_iou is None and one.matched == 0 for one in score.frames)
    agrees(score, reference(truth, predicted))


def test_the_answer_ignores_the_order_tracks_are_given_in() -> None:
    def track(name: str, held: Sequence[tuple[int, float]]) -> EvaluatedTrack:
        return EvaluatedTrack(id=name, boxes=tuple(at(k, x) for k, x in held))

    x0, x3 = 0.0, 30.0
    truth = [
        track("g0", [(0, x0), (1, x0), (2, x0), (3, x3)]),
        track("g1", [(1, x0), (3, x0)]),
    ]
    predicted = [
        track("p0", [(0, x3), (1, x0), (3, x3)]),
        track("p1", [(0, x0), (2, x0), (3, x0)]),
        track("p2", [(1, x3), (3, x0)]),
    ]

    answers = {
        score_tracking(list(gts), list(prs)).model_dump_json()
        for gts in permutations(truth)
        for prs in permutations(predicted)
    }

    assert len(answers) == 1


# --- cross-checked against the reference on random scenes ----------------------------------


def random_scene(rng: random.Random) -> tuple[list[EvaluatedTrack], list[EvaluatedTrack]]:
    def side(prefix: str, count: int) -> list[EvaluatedTrack]:
        made = []
        for index in range(count):
            positions = sorted(rng.sample(range(7), rng.randint(1, 6)))
            made.append(
                EvaluatedTrack(
                    id=f"{prefix}{index}",
                    boxes=tuple(
                        TrackedBox(
                            position=k,
                            x=rng.uniform(0, 12),
                            y=rng.uniform(0, 12),
                            width=rng.uniform(6, 14),
                            height=rng.uniform(6, 14),
                        )
                        for k in positions
                    ),
                )
            )
        return made

    return side("g", rng.randint(0, 3)), side("t", rng.randint(0, 3))


@pytest.mark.parametrize("seed", range(40))
def test_random_scenes_agree_with_the_trackeval_reference(seed: int) -> None:
    truth, predicted = random_scene(random.Random(seed))

    agrees(score_tracking(truth, predicted), reference(truth, predicted))


@pytest.mark.parametrize("seed", range(6))
def test_crowded_frames_agree_with_the_reference(seed: int) -> None:
    rng = random.Random(seed)

    def crowd(prefix: str, count: int) -> list[EvaluatedTrack]:
        return [
            EvaluatedTrack(
                id=f"{prefix}{i}",
                boxes=tuple(
                    TrackedBox(
                        position=k,
                        x=rng.uniform(0, 4),
                        y=rng.uniform(0, 4),
                        width=rng.uniform(8, 12),
                        height=rng.uniform(8, 12),
                    )
                    for k in range(3)
                ),
            )
            for i in range(count)
        ]

    truth, predicted = crowd("g", rng.randint(4, 5)), crowd("t", rng.randint(4, 5))

    agrees(score_tracking(truth, predicted), reference(truth, predicted))


def test_a_tracker_that_copies_the_truth_with_noise_agrees_with_the_reference() -> None:
    rng = random.Random(7)
    truth = [moving(f"g{i}", range(i, 7), x=3.0 * i, y=4.0 * i, speed=2.0) for i in range(3)]
    predicted = [
        EvaluatedTrack(
            id=f"t{i}",
            boxes=tuple(
                at(b.position, b.x + rng.gauss(0, 1.5), b.y + rng.gauss(0, 1.5))
                for b in track.boxes
            ),
        )
        for i, track in enumerate(truth)
    ]

    agrees(score_tracking(truth, predicted), reference(truth, predicted))


# --- synthetic fixtures scored for the IoU association baseline ------------------------


def scene_frames(
    objects: Mapping[str, Mapping[int, tuple[float, float]]], length: int, seed: int
) -> tuple[Frames, list[EvaluatedTrack]]:
    """Detections of every visible object, jittered by a seeded detector, and the truth."""
    rng = random.Random(seed)
    frames: Frames = []
    for k in range(length):
        here = []
        for name in sorted(objects):
            if k in objects[name]:
                x, y = objects[name][k]
                box = BboxGeometry(
                    x=x + rng.gauss(0, 0.5), y=y + rng.gauss(0, 0.5), width=10.0, height=10.0
                )
                here.append(Candidate("car", box, 0.9))
        frames.append((k, here))
    truth = [
        EvaluatedTrack(
            id=name,
            boxes=tuple(at(k, x, y) for k, (x, y) in sorted(objects[name].items())),
        )
        for name in sorted(objects)
    ]
    return frames, truth


def linked(frames: Frames, parameters: AssociationParameters) -> list[EvaluatedTrack]:
    _, tracks = associate_with_gaps((), frames, parameters)
    return [
        EvaluatedTrack(
            id=f"track-{number:03d}",
            boxes=tuple(
                TrackedBox(
                    position=frames[f][0],
                    x=frames[f][1][c].box.x,
                    y=frames[f][1][c].box.y,
                    width=frames[f][1][c].box.width,
                    height=frames[f][1][c].box.height,
                )
                for f, c in one.links
            ),
        )
        for number, one in enumerate(tracks)
    ]


def drive(speed: float, positions: Sequence[int], *, x: float = 0.0, y: float = 0.0) -> dict:
    return {k: (x + speed * k, y) for k in positions}


OCCLUSION = {"car": drive(4.0, [*range(8), *range(10, 20)])}
CROSSING = {"east": drive(3.0, range(20), y=0.0), "west": drive(-3.0, range(20), x=57.0, y=2.0)}
REAPPEARANCE = {"car": drive(2.0, [*range(6), *range(14, 20)])}
NEW_OBJECT = {"first": drive(3.0, range(20)), "late": drive(3.0, range(10, 20), y=60.0)}

IOU = AssociationParameters(iou_threshold=0.3)
GATED = AssociationParameters(
    iou_threshold=0.3, gating=AssociationGating(motion_window=4, ambiguity_margin=0.0)
)


BASELINE = [
    ("occlusion-iou", OCCLUSION, IOU, (5, 4, 0.3889, 0.4325)),
    ("occlusion-gated", OCCLUSION, GATED, (1, 0, 1.0, 0.8303)),
    ("crossing-iou", CROSSING, IOU, (3, 1, 0.8, 0.7341)),
    ("crossing-gated", CROSSING, GATED, (2, 0, 1.0, 0.8361)),
    ("reappearance-iou", REAPPEARANCE, IOU, (2, 1, 0.5, 0.5846)),
    ("reappearance-gated", REAPPEARANCE, GATED, (2, 1, 0.5, 0.5846)),
    ("new-object-iou", NEW_OBJECT, IOU, (3, 1, 0.8667, 0.7373)),
    ("new-object-gated", NEW_OBJECT, GATED, (2, 0, 1.0, 0.8305)),
]


@pytest.mark.parametrize(
    ("objects", "parameters", "expected"),
    [one[1:] for one in BASELINE],
    ids=[one[0] for one in BASELINE],
)
def test_the_association_baseline_on_synthetic_fixtures(
    objects: Mapping[str, Mapping[int, tuple[float, float]]],
    parameters: AssociationParameters,
    expected: tuple[int, int, float, float],
) -> None:
    frames, truth = scene_frames(objects, 20, seed=1785)
    predicted = linked(frames, parameters)

    score = score_tracking(truth, predicted)

    tracks, switches, idf1, hota = expected
    assert (score.predicted_tracks, score.id_switches) == (tracks, switches)
    assert score.idf1 == pytest.approx(idf1, abs=1e-4)
    assert score.hota == pytest.approx(hota, abs=1e-4)
    again = score_tracking(truth, linked(scene_frames(objects, 20, seed=1785)[0], parameters))
    assert again == score


SOURCE = UUID(int=2)


def propose(frames: Frames, parameters: AssociationParameters) -> TrackProposalSet:
    origin = TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(source_id=SOURCE, start=0, end=frames[-1][0]),
        schema_version=1,
        connection_id=UUID(int=3),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.CLASS_LIST,
        parameters=parameters,
        algorithm=association_algorithm(parameters),
        minimum_confidence=0.3,
    )
    _, unseeded = associate_with_gaps((), frames, parameters)
    tracks = []
    for one in unseeded:
        made = []
        for frame_index, index in one.links:
            position, candidate = frames[frame_index][0], frames[frame_index][1][index]
            where: dict[str, Any] = {
                "occurrence_id": UUID(int=1000 + position),
                "position": position,
                "asset_id": UUID(int=2000 + position),
                "content_hash": f"sha256:{position}",
                "geometry": candidate.box,
                "confidence": candidate.confidence,
            }
            made.append(
                TrackProposalFrame(
                    annotation_id=track_frame_annotation_id(origin, label_class="car", **where),
                    **where,
                )
            )
        tracks.append(
            TrackProposal(
                id=track_proposal_id(
                    origin, label_class="car", annotation_ids=[f.annotation_id for f in made]
                ),
                label_class="car",
                frames=tuple(made),
            )
        )
    return TrackProposalSet(origin=origin, tracks=tuple(tracks), frames_run=len(frames))


def test_re_identification_recovers_the_identity_a_long_gap_switched() -> None:
    frames, truth = scene_frames(REAPPEARANCE, 20, seed=1785)
    proposals = propose(frames, IOU)
    before = score_tracking(truth, evaluated_tracks(proposals))

    answers = reidentify(proposals, ReidentificationGates(max_gap=20))
    offered = {
        str(one.track): str(one.candidates[0].track)
        for one in answers
        if one.status is ReidentificationStatus.UNAMBIGUOUS
    }
    joined: dict[str, list[TrackedBox]] = {}
    for track in evaluated_tracks(proposals):
        joined.setdefault(offered.get(track.id, track.id), []).extend(track.boxes)
    after = score_tracking(
        truth,
        [EvaluatedTrack(id=key, boxes=tuple(boxes)) for key, boxes in sorted(joined.items())],
    )

    assert len(offered) == 1
    assert (before.id_switches, before.idf1) == (1, 0.5)
    assert (after.id_switches, after.idf1) == (0, 1.0)
    assert after.hota > before.hota


def test_proposed_tracks_are_evaluated_by_their_visible_frames() -> None:
    frames, _ = scene_frames(OCCLUSION, 20, seed=1785)
    proposals = propose(frames, IOU)

    tracks = evaluated_tracks(proposals)

    assert [t.id for t in tracks] == [str(p.id) for p in proposals.tracks]
    assert [len(t.boxes) for t in tracks] == [len(p.frames) for p in proposals.tracks]
    first = proposals.tracks[0].frames[0]
    assert tracks[0].boxes[0] == TrackedBox(
        position=first.position,
        x=first.geometry.x,
        y=first.geometry.y,
        width=first.geometry.width,
        height=first.geometry.height,
    )


def two_class_proposals() -> TrackProposalSet:
    frames, _ = scene_frames(OCCLUSION, 20, seed=1785)
    proposals = propose(frames, IOU)
    other = proposals.tracks[0].model_copy(update={"id": UUID(int=99), "label_class": "truck"})
    return proposals.model_copy(update={"tracks": (*proposals.tracks, other)})


def test_proposals_of_several_classes_are_evaluated_one_class_at_a_time() -> None:
    proposals = two_class_proposals()
    first = proposals.tracks[0].label_class

    trucks = evaluated_tracks(proposals, label_class="truck")
    rest = evaluated_tracks(proposals, label_class=first)

    assert [t.id for t in trucks] == [str(UUID(int=99))]
    assert [t.id for t in rest] == [str(p.id) for p in proposals.tracks[:-1]]
    assert evaluated_tracks(proposals, label_class="bicycle") == ()
    with pytest.raises(InvalidSequenceRange, match="label_class"):
        evaluated_tracks(proposals)


def test_proposals_sharing_an_id_are_refused() -> None:
    proposals = two_class_proposals()
    twice = proposals.tracks[-1].model_copy(update={"id": proposals.tracks[0].id})
    shared = proposals.model_copy(update={"tracks": (*proposals.tracks[:-1], twice)})

    with pytest.raises(InvalidSequenceRange, match="unique"):
        evaluated_tracks(shared, label_class=proposals.tracks[0].label_class)


@pytest.mark.parametrize("width", [1e-9, 2 * MAX_BOX_COORDINATE])
def test_a_proposed_box_beyond_the_measurable_range_is_refused(width: float) -> None:
    proposals = two_class_proposals()
    track = proposals.tracks[0]
    frame = track.frames[0]
    bad = frame.model_copy(update={"geometry": frame.geometry.model_copy(update={"width": width})})
    broken = track.model_copy(update={"frames": (bad, *track.frames[1:])})
    changed = proposals.model_copy(update={"tracks": (broken, *proposals.tracks[1:])})

    with pytest.raises(InvalidSequenceRange):
        evaluated_tracks(changed, label_class=track.label_class)


def test_a_proposed_track_too_long_to_evaluate_is_refused() -> None:
    proposals = two_class_proposals()
    track = proposals.tracks[0]
    frame = track.frames[0]
    frames = tuple(
        frame.model_copy(update={"position": k}) for k in range(MAX_TRACKING_OCCURRENCES + 1)
    )
    long = track.model_copy(update={"frames": frames})
    changed = proposals.model_copy(update={"tracks": (long, *proposals.tracks[1:])})

    with pytest.raises(InvalidSequenceRange, match="no evaluated track"):
        evaluated_tracks(changed, label_class=track.label_class)


# --- refused inputs ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad",
    [
        {"x": True},
        {"position": True},
        {"position": 1.0},
        {"position": -1},
        {"x": "1"},
        {"x": math.nan},
        {"y": math.inf},
        {"width": 0.0},
        {"height": -1.0},
        {"width": math.inf},
        {"colour": "red"},
    ],
)
def test_a_box_that_is_no_finite_rectangle_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        TrackedBox(**{"position": 0, "x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0, **bad})


@pytest.mark.parametrize(
    "bad",
    [
        {"x": 1e16, "width": 3.0},
        {"y": -1e16, "height": 3.0},
        {"width": 1e154, "height": 1e154},
        {"x": 1e308, "width": 1e308},
        {"y": 1e308, "height": 1e308},
        {"x": MAX_BOX_COORDINATE, "width": 1.0},
        {"x": -MAX_BOX_COORDINATE - 1.0},
        {"width": 1e-200, "height": 1e-200},
        {"width": 1e-9},
        {"height": MIN_BOX_SIDE / 2},
        {"x": MAX_BOX_COORDINATE - 1.0, "width": 1e-7},
    ],
)
def test_a_box_beyond_the_measurable_range_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(InvalidSequenceRange):
        TrackedBox(**{"position": 0, "x": 0.0, "y": 0.0, "width": 1.0, "height": 1.0, **bad})


@pytest.mark.parametrize(
    ("x", "y", "width", "height"),
    [
        (0.1, 0.1, 0.2, 0.2),
        (0.7, 0.3, 0.1, 0.6),
        (-MAX_BOX_COORDINATE, -MAX_BOX_COORDINATE, 2 * MAX_BOX_COORDINATE, 2 * MAX_BOX_COORDINATE),
        (MAX_BOX_COORDINATE - 1.0, 0.0, 1e-6, 1e-6),
        (0.0, 0.0, MIN_BOX_SIDE, MIN_BOX_SIDE),
    ],
)
def test_an_accepted_box_matched_with_itself_scores_an_iou_of_exactly_one(
    x: float, y: float, width: float, height: float
) -> None:
    box = TrackedBox(position=0, x=x, y=y, width=width, height=height)

    score = score_tracking(
        [EvaluatedTrack(id="a", boxes=(box,))], [EvaluatedTrack(id="b", boxes=(box,))]
    )

    assert score.mean_matched_iou == 1.0
    assert all(one.localization_accuracy == 1.0 for one in score.by_alpha)


def test_accepted_boxes_overlap_by_an_iou_within_zero_and_one() -> None:
    rng = random.Random(1785)
    for _ in range(2000):
        scale = 10.0 ** rng.uniform(-5, 6)
        corner = rng.uniform(-MAX_BOX_COORDINATE / 4, MAX_BOX_COORDINATE / 4)
        boxes = []
        for _ in range(2):
            boxes.append(
                TrackedBox(
                    position=0,
                    x=corner + scale * rng.uniform(-1, 1),
                    y=corner + scale * rng.uniform(-1, 1),
                    width=scale * rng.uniform(1, 2),
                    height=scale * rng.uniform(1, 2),
                )
            )
        first, second = (box.corners for box in boxes)
        assert 0.0 <= metrics_iou(first, second) <= 1.0
        assert metrics_iou(first, first) == metrics_iou(second, second) == 1.0


def test_integer_coordinates_are_numbers() -> None:
    assert TrackedBox(position=0, x=1, y=2, width=3, height=4).x == 1.0


@pytest.mark.parametrize(
    "bad",
    [
        {"id": ""},
        {"id": 7},
        {"id": "x" * (MAX_TRACK_ID_LENGTH + 1)},
        {"boxes": ()},
        {"boxes": (at(1, 0.0), at(0, 0.0))},
        {"boxes": (at(1, 0.0), at(1, 5.0))},
        {"boxes": tuple(at(k, 0.0) for k in range(MAX_TRACKING_OCCURRENCES + 1))},
    ],
)
def test_a_malformed_track_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        EvaluatedTrack(**{"id": "a", "boxes": (at(0, 0.0),), **bad})


def test_a_track_id_of_the_longest_length_is_taken() -> None:
    assert EvaluatedTrack(id="x" * MAX_TRACK_ID_LENGTH, boxes=(at(0, 0.0),))


@pytest.mark.parametrize("side", ["truth", "predicted"])
def test_two_tracks_of_one_side_sharing_an_id_are_refused(side: str) -> None:
    twice = [A, moving("A", [9])]
    with pytest.raises(ValueError, match="unique"):
        score_tracking(*((twice, [A]) if side == "truth" else ([A], twice)))


@pytest.mark.parametrize("side", ["truth", "predicted"])
def test_too_many_tracks_are_refused(side: str) -> None:
    many = [moving(f"t{i}", [0], y=20.0 * i) for i in range(MAX_EVALUATED_TRACKS + 1)]
    with pytest.raises(InvalidSequenceRange, match=str(MAX_EVALUATED_TRACKS)):
        score_tracking(*((many, []) if side == "truth" else ([], many)))


def test_the_most_tracks_are_taken() -> None:
    many = [moving(f"t{i}", [i % 50], y=20.0 * i) for i in range(MAX_EVALUATED_TRACKS)]
    assert score_tracking(many, []).ground_truth_tracks == MAX_EVALUATED_TRACKS


def test_too_many_positions_across_both_sides_are_refused() -> None:
    half = MAX_TRACKING_OCCURRENCES // 2
    truth = moving("A", range(half))
    late = moving("p", range(half, MAX_TRACKING_OCCURRENCES + 1))

    assert score_tracking([truth], [moving("p", range(half, MAX_TRACKING_OCCURRENCES))])
    with pytest.raises(InvalidSequenceRange, match=str(MAX_TRACKING_OCCURRENCES)):
        score_tracking([truth], [late])


def test_the_most_tracks_crowding_one_position_are_taken() -> None:
    crowd = [moving(f"t{i}", [0], x=0.01 * i) for i in range(MAX_EVALUATED_TRACKS)]
    assert score_tracking(crowd, crowd).idf1 == 1.0
