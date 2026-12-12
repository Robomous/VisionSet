"""Re-identification after reappearance: offered with evidence, never merged, ambiguity reviewed."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel import InvalidSequenceRange, ProposalMismatch
from visionset.kernel.domain import (
    MAX_REIDENTIFICATION_GAP,
    MAX_REIDENTIFICATION_TRACKS,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    GeometryType,
    Keyframe,
    ModelCapability,
    Reidentification,
    ReidentificationEvidence,
    ReidentificationGates,
    ReidentificationMeasure,
    ReidentificationStatus,
    SequenceRange,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalOrigin,
    TrackProposalSet,
    TrackSeed,
    associate_with_gaps,
    association_algorithm,
    measure_reidentification,
    reidentify,
    track_frame_annotation_id,
    track_proposal_id,
)

SOURCE = UUID(int=2)
LINKING = AssociationParameters(iou_threshold=0.2)
GATES = ReidentificationGates()
Frames = list[tuple[int, list[Candidate]]]

A = (1.0, 0.0, 0.0)
B = (0.0, 1.0, 0.0)


def car(x: float, y: float = 0.0, look: tuple[float, ...] | None = None) -> Candidate:
    return Candidate("car", BboxGeometry(x=x, y=y, width=10.0, height=10.0), 0.9, look)


def seed(position: int, x: float) -> TrackSeed:
    return TrackSeed(
        keyframe=Keyframe(
            annotation_id=UUID(int=500 + position),
            occurrence_id=UUID(int=600 + position),
            source_id=SOURCE,
            position=position,
            asset_id=UUID(int=700 + position),
            label_class="car",
            geometry_type=GeometryType.BBOX,
            revision="r",
        ),
        geometry=car(x).box,
    )


def run(frames: Frames, seeds: Sequence[TrackSeed] = ()) -> TrackProposalSet:
    """What a run over ``frames`` proposes, ids derived as acceptance derives them."""
    origin = TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(source_id=SOURCE, start=0, end=frames[-1][0]),
        schema_version=1,
        connection_id=UUID(int=3),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.CLASS_LIST,
        parameters=LINKING,
        algorithm=association_algorithm(LINKING),
        minimum_confidence=0.3,
        seeds=tuple(seeds),
    )
    opened = [(one.keyframe.position, Candidate("car", one.geometry, 1.0)) for one in seeds]
    seeded, unseeded = associate_with_gaps(opened, frames, LINKING)
    named = [(one.links, s.keyframe.annotation_id) for s, one in zip(seeds, seeded, strict=True)]
    tracks = []
    for links, seed_id in [*named, *((one.links, None) for one in unseeded)]:
        if not links:
            continue
        made = []
        frame_index, index = links[0]
        label_class = frames[frame_index][1][index].label_class
        for frame_index, index in links:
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
                    annotation_id=track_frame_annotation_id(
                        origin, label_class=label_class, **where
                    ),
                    **where,
                )
            )
        tracks.append(
            TrackProposal(
                id=track_proposal_id(
                    origin,
                    label_class=label_class,
                    annotation_ids=[one.annotation_id for one in made],
                    seed=seed_id,
                ),
                label_class=label_class,
                frames=tuple(made),
                seed=seed_id,
            )
        )
    return TrackProposalSet(origin=origin, tracks=tuple(tracks), frames_run=len(frames))


def looks(frames: Frames, proposals: TrackProposalSet) -> dict[UUID, tuple[float, ...]]:
    """Each proposed frame's embedding, as an appearance model would answer it."""
    by_box = {
        (position, one.box): one.embedding
        for position, candidates in frames
        for one in candidates
        if one.embedding is not None
    }
    return {
        frame.annotation_id: by_box[(frame.position, frame.geometry)]
        for track in proposals.tracks
        for frame in track.frames
        if (frame.position, frame.geometry) in by_box
    }


def hidden(boxes: Mapping[int, list[Candidate]], length: int) -> Frames:
    return [(k, boxes.get(k, [])) for k in range(length)]


# --- reappearance fixtures ----------------------------------------------------------


def behind_a_wall(look: tuple[float, ...] | None = None) -> tuple[Frames, dict]:
    """One car drives right at five pixels a frame and is hidden for ten frames."""
    frames = hidden({k: [car(5.0 * k, look=look)] for k in (*range(5), *range(15, 20))}, 20)
    return frames, {(0, 0.0): "car", (15, 75.0): "car"}


def two_lanes() -> tuple[Frames, dict]:
    """Two cars in lanes 100 pixels apart, hidden together; each reappears in its own lane."""
    visible = (*range(4), *range(12, 16))
    frames = hidden({k: [car(4.0 * k), car(4.0 * k, 100.0)] for k in visible}, 16)
    return frames, {
        (0, 0.0, 0.0): "near",
        (12, 48.0, 0.0): "near",
        (0, 0.0, 100.0): "far",
        (12, 48.0, 100.0): "far",
    }


def between_two_parked(look: tuple[float, ...] | None = None) -> tuple[Frames, dict]:
    """Two parked look-alikes twelve pixels apart; after a long occlusion one car is halfway."""
    parked = [car(0.0, look=A), car(12.0, look=B)]
    frames = hidden({0: parked, 1: parked, 9: [car(6.0, look=look)]}, 10)
    return frames, {(0, 0.0): "left", (0, 12.0): "right", (9, 6.0): "left"}


def an_impostor(look: tuple[float, ...] | None) -> tuple[Frames, dict]:
    """A car is hidden, and a different car of the same class drives out where it would be."""
    frames = hidden({0: [car(0.0, look=A)], 1: [car(5.0, look=A)], 8: [car(40.0, look=look)]}, 9)
    return frames, {(0, 0.0): "first", (8, 40.0): "second"}


def scored(frames: Frames, objects: Mapping, *, appearance: bool = True) -> ReidentificationMeasure:
    proposals = run(frames)
    found = reidentify(
        proposals, GATES, appearance=looks(frames, proposals) if appearance else None
    )
    truth = {}
    for one in proposals.tracks:
        first = one.frames[0]
        key = (first.position, first.geometry.x)
        truth[one.id] = objects.get((*key, first.geometry.y), objects.get(key))
    return measure_reidentification(proposals, found, truth)


def test_a_car_hidden_longer_than_association_bridges_is_offered_its_earlier_track() -> None:
    frames, _ = behind_a_wall()
    proposals = run(frames)
    before, after = proposals.tracks

    (answer,) = reidentify(proposals, GATES)

    assert answer.status is ReidentificationStatus.UNAMBIGUOUS
    assert not answer.needs_review
    assert (answer.track, answer.position, answer.reappeared_at) == (after.id, 15, UUID(int=1015))
    (evidence,) = answer.candidates
    assert (evidence.track, evidence.lost_position, evidence.gap) == (before.id, 4, 10)
    assert evidence.lost_at == UUID(int=1004)
    assert evidence.motion == pytest.approx(1.0)
    assert evidence.appearance is None
    assert evidence.score == pytest.approx(1.0)


def test_the_reappearance_fixtures_are_measured() -> None:
    assert scored(*behind_a_wall(A)) == ReidentificationMeasure(1, 1, 0, 0)
    assert scored(*two_lanes()) == ReidentificationMeasure(2, 2, 0, 0)
    assert scored(*between_two_parked(A)) == ReidentificationMeasure(1, 1, 0, 0)
    assert scored(*between_two_parked(A), appearance=False) == ReidentificationMeasure(1, 0, 0, 1)
    assert scored(*an_impostor(B)) == ReidentificationMeasure(0, 0, 0, 0)


def test_the_measure_counts_a_false_merge_motion_alone_makes() -> None:
    measure = scored(*an_impostor(None), appearance=False)

    assert measure == ReidentificationMeasure(0, 0, 1, 0)
    assert measure.identity_recovery is None


def test_identity_recovery_is_recovered_over_reappearances() -> None:
    assert ReidentificationMeasure(4, 3, 0, 1).identity_recovery == 0.75


def test_ambiguous_candidates_are_listed_for_review_and_never_resolved() -> None:
    frames, _ = between_two_parked()
    proposals = run(frames)
    left, right, middle = proposals.tracks

    (answer,) = reidentify(proposals, GATES)

    assert answer.track == middle.id
    assert answer.status is ReidentificationStatus.AMBIGUOUS
    assert answer.needs_review
    assert [one.track for one in answer.candidates] == [left.id, right.id]
    assert [one.score for one in answer.candidates] == pytest.approx([0.7, 0.7])


def test_appearance_breaks_a_tie_motion_cannot() -> None:
    frames, _ = between_two_parked(look=B)
    proposals = run(frames)
    _, right, _ = proposals.tracks

    (answer,) = reidentify(proposals, GATES, appearance=looks(frames, proposals))

    assert answer.status is ReidentificationStatus.UNAMBIGUOUS
    assert answer.candidates[0].track == right.id
    assert answer.candidates[0].appearance == pytest.approx(1.0)
    assert answer.candidates[0].score == pytest.approx(0.85)


def test_a_dissimilar_look_is_refused_whatever_the_motion() -> None:
    frames, _ = an_impostor(B)
    proposals = run(frames)

    assert reidentify(proposals, GATES, appearance=looks(frames, proposals)) == ()


def test_a_track_lost_twice_is_offered_link_by_link() -> None:
    frames = hidden({k: [car(5.0 * k)] for k in (0, 1, 6, 7, 12, 13)}, 14)
    proposals = run(frames)
    first, second, third = proposals.tracks

    answers = reidentify(proposals, GATES)

    assert [(one.candidates[0].track, one.track) for one in answers] == [
        (first.id, second.id),
        (second.id, third.id),
    ]


@pytest.mark.parametrize(
    "gates",
    [
        ReidentificationGates(max_gap=9),
        ReidentificationGates(max_centre_distance=0.1),
        ReidentificationGates(min_score=0.9),
    ],
)
def test_a_reappearance_outside_a_gate_is_not_offered(gates: ReidentificationGates) -> None:
    frames = hidden({0: [car(0.0)], 1: [car(5.0)], 12: [car(64.0)]}, 13)

    assert reidentify(run(frames), gates) == ()
    assert len(reidentify(run(frames), ReidentificationGates(max_gap=10))) == 1


def test_another_class_or_an_overlapping_track_is_no_candidate() -> None:
    truck = Candidate("truck", car(50.0).box, 0.9)
    frames = hidden({0: [car(0.0)], 1: [car(5.0)], 10: [truck]}, 11)
    assert reidentify(run(frames), GATES) == ()

    overlapping = hidden({k: [car(5.0 * k)] for k in range(4)} | {3: [car(15.0), car(60.0)]}, 4)
    assert reidentify(run(overlapping), GATES) == ()


def test_a_lost_track_continuing_a_reviewed_box_is_offered_for_review_only() -> None:
    frames = hidden({k: [car(5.0 * k)] for k in (1, 2, 3, 12, 13)}, 14)
    proposals = run(frames, seeds=[seed(0, 0.0)])
    continuation, reappearing = proposals.tracks
    assert continuation.seed is not None

    (answer,) = reidentify(proposals, GATES)

    assert answer.status is ReidentificationStatus.EXTENDS_REVIEWED
    assert answer.needs_review
    assert answer.candidates[0].track == continuation.id
    assert reappearing.id == answer.track


def test_accepted_tracks_are_reviewed_and_two_reviewed_tracks_are_never_offered() -> None:
    frames, _ = behind_a_wall()
    proposals = run(frames)
    before, after = proposals.tracks

    (answer,) = reidentify(proposals, GATES, reviewed={after.id})
    assert answer.status is ReidentificationStatus.EXTENDS_REVIEWED
    assert reidentify(proposals, GATES, reviewed={before.id, after.id}) == ()


def test_re_identification_changes_no_proposal() -> None:
    frames, _ = behind_a_wall(A)
    proposals = run(frames)
    dumped = proposals.model_dump(mode="json")

    reidentify(proposals, GATES, appearance=looks(frames, proposals))

    assert proposals.model_dump(mode="json") == dumped
    assert len(proposals.tracks) == 2


# --- invalid inputs ---------------------------------------------------------------


def test_a_proposal_not_made_against_the_origin_is_refused() -> None:
    frames, _ = behind_a_wall()
    proposals = run(frames)
    edited = proposals.tracks[1].model_copy(update={"label_class": "truck"})

    with pytest.raises(ProposalMismatch):
        reidentify(proposals.model_copy(update={"tracks": (proposals.tracks[0], edited)}), GATES)


@pytest.mark.parametrize(
    ("embedding", "message"),
    [
        ((0.0, 0.0, 0.0), "zero length"),
        ((1.0, 0.0), "dimension"),
        ((), "at least one"),
        ((math.nan, 1.0, 0.0), "finite"),
        ((math.inf, 1.0, 0.0), "finite"),
    ],
)
def test_an_invalid_embedding_is_refused(embedding: tuple[float, ...], message: str) -> None:
    frames, _ = behind_a_wall(A)
    proposals = run(frames)
    appearance = looks(frames, proposals)
    appearance[proposals.tracks[1].frames[-1].annotation_id] = embedding

    with pytest.raises(ValueError, match=message):
        reidentify(proposals, GATES, appearance=appearance)


def test_an_embedding_of_no_proposed_frame_is_refused() -> None:
    frames, _ = behind_a_wall()

    with pytest.raises(ValueError, match="names no proposed frame"):
        reidentify(run(frames), GATES, appearance={UUID(int=9): A})


@pytest.mark.parametrize(
    "bad",
    [
        {"max_gap": MAX_REIDENTIFICATION_GAP + 1},
        {"max_gap": -1},
        {"margin": 1.5},
        {"max_centre_distance": 0.0},
        {"min_appearance_similarity": -2.0},
        {"unknown": 1},
    ],
)
def test_gates_out_of_bounds_are_refused(bad: dict) -> None:
    with pytest.raises(ValidationError):
        ReidentificationGates(**bad)


def test_the_measure_needs_every_proposal_s_object() -> None:
    frames, _ = behind_a_wall()
    proposals = run(frames)

    with pytest.raises(ValueError, match="truth names no object"):
        measure_reidentification(proposals, (), {proposals.tracks[0].id: "car"})


def test_an_answer_names_at_least_one_candidate() -> None:
    with pytest.raises(ValidationError):
        Reidentification(
            track=UUID(int=1),
            reappeared_at=UUID(int=2),
            position=0,
            status=ReidentificationStatus.AMBIGUOUS,
            candidates=(),
        )


def test_an_offer_lists_its_runner_up_after_it_as_evidence() -> None:
    parked = [car(0.0), car(12.0)]
    proposals = run(hidden({0: parked, 1: parked, 9: [car(2.0)]}, 10))
    left, right, _ = proposals.tracks

    (answer,) = reidentify(proposals, GATES)

    assert answer.status is ReidentificationStatus.UNAMBIGUOUS
    assert [one.track for one in answer.candidates] == [left.id, right.id]
    assert [one.score for one in answer.candidates] == pytest.approx([0.9, 0.5])


def test_two_reappearances_one_lost_track_could_be_are_both_held_for_review() -> None:
    proposals = run(hidden({0: [car(6.0)], 1: [car(6.0)], 9: [car(0.0), car(12.0)]}, 10))
    lost, first, second = proposals.tracks

    answers = reidentify(proposals, GATES)

    assert [(one.track, one.status) for one in answers] == [
        (first.id, ReidentificationStatus.AMBIGUOUS),
        (second.id, ReidentificationStatus.AMBIGUOUS),
    ]
    assert all([one.track for one in answer.candidates] == [lost.id] for answer in answers)


# --- review findings: ambiguity is held, never resolved around ---------------------


def ids(proposals: TrackProposalSet, answers: Sequence[Reidentification]) -> list:
    index = {one.id: number for number, one in enumerate(proposals.tracks)}
    return [
        (index[one.track], one.status.value, [index[e.track] for e in one.candidates])
        for one in answers
    ]


def test_a_lost_track_held_between_rivals_is_offered_to_no_later_track() -> None:
    together = [car(41.0), car(39.0, 1.0)]
    frames = hidden({0: [car(0.0)], 1: [car(5.0)], 8: together, 9: together, 14: [car(75.0)]}, 15)
    proposals = run(frames)

    assert ids(proposals, reidentify(proposals, GATES)) == [
        (1, "ambiguous", [0]),
        (2, "ambiguous", [0]),
        (3, "ambiguous", [0]),
    ]


def test_a_rival_that_never_coexists_still_contests_unless_it_continues_the_offer() -> None:
    frames = hidden({0: [car(0.0)], 1: [car(5.0)], 8: [car(42.0)], 9: [car(42.0)]}, 14)
    frames[12], frames[13] = (12, [car(63.0)]), (13, [car(68.0)])
    proposals = run(frames)

    assert ids(proposals, reidentify(proposals, GATES)) == [
        (1, "ambiguous", [0]),
        (2, "ambiguous", [0]),
    ]


def test_a_candidate_without_an_embedding_is_not_compared_with_one_that_has_one() -> None:
    similar = (0.75, math.sqrt(1 - 0.75**2), 0.0)
    pair = [car(41.0, look=similar), car(40.0, 8.0)]
    frames = hidden({0: [car(0.0, look=A)], 1: [car(5.0, look=A)], 8: pair, 9: pair}, 10)
    proposals = run(frames)

    answers = reidentify(proposals, GATES, appearance=looks(frames, proposals))

    assert ids(proposals, answers) == [(1, "ambiguous", [0]), (2, "ambiguous", [0])]
    assert [one.candidates[0].appearance is None for one in answers] == [True, False]


def test_a_lone_candidate_without_an_embedding_against_an_embedded_track_is_held() -> None:
    frames, _ = an_impostor(None)
    proposals = run(frames)

    (answer,) = reidentify(proposals, GATES, appearance=looks(frames, proposals))
    assert answer.status is ReidentificationStatus.AMBIGUOUS


def test_no_chain_of_offers_joins_two_reviewed_tracks() -> None:
    frames = hidden({k: [car(5.0 * k)] for k in (1, 2, 10, 11, 20, 21)}, 22)
    proposals = run(frames, seeds=[seed(0, 0.0)])
    reviewed = {proposals.tracks[2].id}

    assert ids(proposals, reidentify(proposals, GATES, reviewed=reviewed)) == [
        (1, "extends_reviewed", [0]),
        (2, "ambiguous", [1]),
    ]
    assert ids(proposals, reidentify(proposals, GATES)) == [
        (1, "extends_reviewed", [0]),
        (2, "unambiguous", [1, 0]),
    ]


def test_an_exact_tie_is_held_even_without_a_margin() -> None:
    frames, _ = between_two_parked()

    (answer,) = reidentify(run(frames), ReidentificationGates(margin=0.0))
    assert answer.status is ReidentificationStatus.AMBIGUOUS


def test_a_lead_of_exactly_the_margin_is_within_it_whatever_the_rounding() -> None:
    parked = [car(0.0), car(12.0)]
    proposals = run(hidden({0: parked, 1: parked, 9: [car(8.0)]}, 10))

    (held,) = reidentify(proposals, ReidentificationGates(margin=0.2))
    (offered,) = reidentify(proposals, ReidentificationGates(margin=0.19))
    assert (held.status, offered.status) == (
        ReidentificationStatus.AMBIGUOUS,
        ReidentificationStatus.UNAMBIGUOUS,
    )


def test_an_ambiguous_answer_lists_its_candidates_best_first() -> None:
    parked = [car(0.0), car(12.0)]
    proposals = run(hidden({0: parked, 1: parked, 9: [car(7.0)]}, 10))

    (answer,) = reidentify(proposals, GATES)
    assert ids(proposals, (answer,)) == [(2, "ambiguous", [1, 0])]
    assert [one.score for one in answer.candidates] == pytest.approx([0.75, 0.65])


def test_motion_is_estimated_over_the_motion_window() -> None:
    frames = hidden({0: [car(0.0)], 1: [car(0.0)], 2: [car(4.0)], 10: [car(20.0)]}, 11)
    proposals = run(frames)

    assert reidentify(proposals, GATES) == ()
    (answer,) = reidentify(proposals, ReidentificationGates(motion_window=3))
    assert answer.candidates[0].motion == pytest.approx(1.0)


def test_a_lost_track_s_velocity_counts_its_reviewed_seed() -> None:
    frames = hidden({1: [car(5.0)], 10: [car(50.0)]}, 11)
    proposals = run(frames, seeds=[seed(0, 0.0)])

    (answer,) = reidentify(proposals, GATES)
    assert answer.status is ReidentificationStatus.EXTENDS_REVIEWED
    assert answer.candidates[0].motion == pytest.approx(1.0)


def test_a_track_continuing_a_seed_starts_at_the_seed_and_is_never_a_reappearance() -> None:
    frames = hidden({1: [car(9.0)], 2: [car(9.0)], 3: [car(0.0)], 4: [car(0.0)]}, 5)
    unseeded = run(frames)
    seeded = run(frames, seeds=[seed(0, 0.0)])
    assert seeded.tracks[0].seed is not None

    assert len(reidentify(unseeded, GATES)) == 1
    assert reidentify(seeded, GATES) == ()


def test_unknown_reviewed_ids_are_refused() -> None:
    frames, _ = behind_a_wall()

    with pytest.raises(ValueError, match="does not propose"):
        reidentify(run(frames), GATES, reviewed={UUID(int=9)})


def test_too_many_tracks_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    import visionset.kernel.domain.reidentification as module

    assert MAX_REIDENTIFICATION_TRACKS == 1000
    frames, _ = behind_a_wall()
    monkeypatch.setattr(module, "MAX_REIDENTIFICATION_TRACKS", 1)

    with pytest.raises(InvalidSequenceRange, match="at most 1"):
        reidentify(run(frames), GATES)


# --- the measure ----------------------------------------------------------------


def offer(lost: TrackProposal, found: TrackProposal) -> Reidentification:
    return Reidentification(
        track=found.id,
        reappeared_at=found.frames[0].occurrence_id,
        position=found.frames[0].position,
        status=ReidentificationStatus.UNAMBIGUOUS,
        candidates=(
            ReidentificationEvidence(
                track=lost.id,
                lost_at=lost.frames[-1].occurrence_id,
                lost_position=lost.frames[-1].position,
                gap=0,
                motion=1.0,
                score=1.0,
            ),
        ),
    )


def test_an_offer_skipping_a_track_of_the_same_object_is_no_false_merge() -> None:
    proposals = run(hidden({k: [car(5.0 * k)] for k in (0, 1, 6, 7, 12, 13)}, 14))
    first, _, third = proposals.tracks
    truth = {one.id: "car" for one in proposals.tracks}

    measure = measure_reidentification(proposals, [offer(first, third)], truth)
    assert measure == ReidentificationMeasure(2, 1, 0, 0)


def test_coexisting_tracks_of_one_object_are_no_reappearance() -> None:
    proposals = run(hidden({0: [car(0.0), car(30.0)], 1: [car(0.0), car(30.0)]}, 2))

    measure = measure_reidentification(proposals, (), {one.id: "car" for one in proposals.tracks})
    assert measure.reappearances == 0


def test_an_answer_naming_an_unproposed_track_is_refused_by_the_measure() -> None:
    frames, _ = behind_a_wall()
    proposals = run(frames)
    other = run(hidden({0: [car(0.0, 50.0)]}, 1)).tracks[0]
    truth = {one.id: "car" for one in proposals.tracks}

    with pytest.raises(ValueError, match="does not propose"):
        measure_reidentification(proposals, [offer(proposals.tracks[0], other)], truth)


def test_a_lost_track_offered_to_a_later_track_decides_a_weaker_coexisting_one() -> None:
    frames = hidden({0: [car(0.0)], 1: [car(5.0)], 8: [car(40.0), car(40.0, 9.0)]}, 9)
    proposals = run(frames)

    assert ids(proposals, reidentify(proposals, GATES)) == [(1, "unambiguous", [0])]


def test_an_offer_skipping_a_track_offered_between_is_dropped_for_the_chain() -> None:
    frames = hidden(
        {0: [car(0.0)], 1: [car(5.0)], 6: [car(36.0)], 7: [car(41.0)], 12: [car(60.0)]}, 13
    )
    proposals = run(frames)

    assert ids(proposals, reidentify(proposals, GATES)) == [
        (1, "unambiguous", [0]),
        (2, "unambiguous", [1, 0]),
    ]


def test_random_scenes_offer_each_track_at_most_once_each_way() -> None:
    import random

    chance = random.Random(1740)
    for _ in range(40):
        boxes = {
            k: [car(chance.choice((0.0, 4.0, 8.0, 12.0)) + 3.0 * k) for _ in range(2)]
            for k in range(16)
            if chance.random() < 0.4
        }
        proposals = run(hidden(boxes, 16) if boxes else hidden({0: [car(0.0)]}, 1))
        answers = reidentify(proposals, ReidentificationGates(max_centre_distance=4.0))
        offers = [
            (one.candidates[0].track, one.track)
            for one in answers
            if one.status is not ReidentificationStatus.AMBIGUOUS
        ]
        assert len({lost for lost, _ in offers}) == len(offers)
        assert len({found for _, found in offers}) == len(offers)
