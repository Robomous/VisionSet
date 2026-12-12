"""Discovery: new objects named distinctly, duplicates gated, lost tracks never fabricated."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import permutations
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel import InvalidSequenceRange, ProposalMismatch
from visionset.kernel.domain import (
    MAX_DISCOVERY_EXISTING,
    MAX_DISCOVERY_POSITIONS,
    MAX_DISCOVERY_TRACKS,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    DiscoveryParameters,
    DuplicateOf,
    ExistingObservation,
    GeometryType,
    Keyframe,
    LostTrack,
    ModelCapability,
    ReidentificationGates,
    ReidentificationStatus,
    SequenceRange,
    TerminationReason,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalOrigin,
    TrackProposalSet,
    TrackSeed,
    associate_with_gaps,
    association_algorithm,
    discover,
    new_object_identity,
    reidentify,
    track_frame_annotation_id,
    track_proposal_id,
)

SOURCE = UUID(int=2)
LINKING = AssociationParameters(iou_threshold=0.2)
DEFAULTS = DiscoveryParameters()
Frames = list[tuple[int, list[Candidate]]]


def box(
    label: str, x: float, y: float = 0.0, confidence: float = 0.9, size: float = 10.0
) -> Candidate:
    return Candidate(label, BboxGeometry(x=x, y=y, width=size, height=size), confidence)


def car(x: float, y: float = 0.0, confidence: float = 0.9) -> Candidate:
    return box("car", x, y, confidence)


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


def run(
    frames: Frames,
    seeds: Sequence[TrackSeed] = (),
    *,
    end: int | None = None,
    parameters: AssociationParameters = LINKING,
) -> TrackProposalSet:
    """What a run over ``frames`` proposes, ids derived as acceptance derives them."""
    origin = TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(
            source_id=SOURCE, start=0, end=frames[-1][0] if end is None else end
        ),
        schema_version=1,
        connection_id=UUID(int=3),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.CLASS_LIST,
        parameters=parameters,
        algorithm=association_algorithm(parameters),
        minimum_confidence=0.3,
        seeds=tuple(seeds),
    )
    opened = [(one.keyframe.position, Candidate("car", one.geometry, 1.0)) for one in seeds]
    seeded, unseeded = associate_with_gaps(opened, frames, parameters)
    named = [(one.links, s.keyframe.annotation_id) for s, one in zip(seeds, seeded, strict=True)]
    tracks = []
    for links, seed_id in [*named, *((one.links, None) for one in unseeded)]:
        if not links:
            continue
        made = []
        label_class = frames[links[0][0]][1][links[0][1]].label_class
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


def scene(boxes: Mapping[int, list[Candidate]], length: int) -> Frames:
    return [(k, boxes.get(k, [])) for k in range(length)]


def starting_at(proposals: TrackProposalSet, position: int, x: float) -> TrackProposal:
    return next(
        one
        for one in proposals.tracks
        if one.frames[0].position == position and one.frames[0].geometry.x == x
    )


# --- fixtures -------------------------------------------------------------------


def two_cars_arrive() -> Frames:
    """A car is there from the start; two more arrive together at frame 3 in other lanes."""
    return scene(
        {
            k: [car(2.0 * k), *([car(2.0 * k, 40.0), car(2.0 * k, 80.0)] if k >= 3 else [])]
            for k in range(8)
        },
        8,
    )


def behind_a_wall() -> Frames:
    """One car drives right at five pixels a frame and is hidden for ten frames."""
    return scene({k: [car(5.0 * k)] for k in (*range(5), *range(15, 20))}, 20)


def double_detection() -> Frames:
    """A car tracked from frame 0 is detected twice, almost the same box, from frame 2."""
    return scene(
        {k: [car(0.0), *([car(1.0, confidence=0.8)] if k >= 2 else [])] for k in range(5)}, 5
    )


def drives_out(start: float = 0.0, step: float = 5.0, last: int = 18) -> Frames:
    """A car drives across mid-height at ``step`` pixels a frame until ``last``; to 24."""
    return scene({k: [car(start + step * k, 20.0)] for k in range(last + 1)}, 25)


def behind_a_truck(parked: str = "truck") -> Frames:
    """A car drives right into a parked vehicle and is never seen again."""
    truck = box(parked, 25.0, size=30.0)
    return scene({k: [truck, *([car(5.0 * k)] if k < 5 else [])] for k in range(10)}, 10)


def drives(x: float, y: float, dx: float, dy: float, last: int = 18) -> Frames:
    """A car moves ``(dx, dy)`` a frame from ``(x, y)`` until ``last``, in a 100x100 frame."""
    return scene({k: [car(x + dx * k, y + dy * k)] for k in range(last + 1)}, 25)


# --- new objects ----------------------------------------------------------------


def test_two_objects_arriving_together_are_two_candidates_with_distinct_identities() -> None:
    proposals = run(two_cars_arrive())

    found = discover(proposals, DEFAULTS, eligible=range(1, 8))

    assert [one.position for one in found.candidates] == [3, 3]
    assert {(one.geometry.x, one.geometry.y) for one in found.candidates} == {
        (6.0, 40.0),
        (6.0, 80.0),
    }
    assert len({one.identity for one in found.candidates}) == 2
    assert not found.duplicates
    for one in found.candidates:
        track = next(t for t in proposals.tracks if t.id == one.track)
        first = track.frames[0]
        assert (one.first_seen, one.geometry, one.label_class) == (
            first.occurrence_id,
            first.geometry,
            "car",
        )
        assert one.identity == new_object_identity(SOURCE, "car", first.annotation_id)


def test_every_position_is_eligible_by_default() -> None:
    found = discover(run(two_cars_arrive()), DEFAULTS)

    assert sorted(one.position for one in found.candidates) == [0, 3, 3]


def test_a_track_starting_off_the_eligible_positions_is_no_candidate() -> None:
    found = discover(run(two_cars_arrive()), DEFAULTS, eligible=[0, 1, 2, 4, 5])

    assert [one.position for one in found.candidates] == [0]


def test_an_identity_survives_another_range_and_other_association_parameters() -> None:
    frames = two_cars_arrive()
    short = discover(run(frames[:6]), DEFAULTS)
    other = run(frames, parameters=AssociationParameters(iou_threshold=0.3))
    assert {one.id for one in other.tracks}.isdisjoint(t.id for t in run(frames[:6]).tracks)

    long = discover(other, DEFAULTS)

    assert {one.identity for one in short.candidates} == {one.identity for one in long.candidates}


def test_a_seeded_an_accepted_or_a_reidentified_track_is_no_new_object() -> None:
    seeded = run(scene({0: [], **{k: [car(2.0 * k)] for k in range(1, 6)}}, 6), [seed(0, 0.0)])
    assert discover(seeded, DEFAULTS).candidates == ()

    proposals = run(two_cars_arrive())
    accepted = {one.track for one in discover(proposals, DEFAULTS).candidates if one.position == 3}
    assert [
        one.position for one in discover(proposals, DEFAULTS, reviewed=accepted).candidates
    ] == [0]

    wall = run(behind_a_wall())
    before, after = wall.tracks
    assert [one.track for one in discover(wall, DEFAULTS).candidates] == [before.id, after.id]
    answers = reidentify(wall, ReidentificationGates())
    assert [
        one.track for one in discover(wall, DEFAULTS, reidentifications=answers).candidates
    ] == [before.id]


# --- duplicates -----------------------------------------------------------------


def test_a_candidate_repeating_a_tracked_box_is_gated_with_the_track_it_repeats() -> None:
    proposals = run(double_detection())
    tracked = starting_at(proposals, 0, 0.0)
    double = starting_at(proposals, 2, 1.0)

    found = discover(proposals, DEFAULTS, eligible=range(1, 5))

    assert found.candidates == ()
    (gated,) = found.duplicates
    assert (gated.candidate.track, gated.duplicate_of, gated.of) == (
        double.id,
        DuplicateOf.TRACK,
        tracked.id,
    )
    assert gated.iou == pytest.approx(9.0 / 11.0)
    assert gated.iou >= DEFAULTS.duplicate_iou


def test_a_candidate_repeating_a_later_frame_of_a_kept_candidate_is_gated_with_it() -> None:
    proposals = run(double_detection())
    tracked = starting_at(proposals, 0, 0.0)
    double = starting_at(proposals, 2, 1.0)

    found = discover(proposals, DEFAULTS)

    assert [one.track for one in found.candidates] == [tracked.id]
    assert [(one.candidate.track, one.duplicate_of, one.of) for one in found.duplicates] == [
        (double.id, DuplicateOf.CANDIDATE, tracked.id)
    ]


def test_two_candidates_of_one_box_keep_the_longer_track() -> None:
    frames = scene(
        {
            **{k: [car(0.0, confidence=0.5)] for k in range(2, 6)},
            2: [car(0.0, confidence=0.5), car(1.0)],
        },
        6,
    )
    proposals = run(frames)
    longer = starting_at(proposals, 2, 0.0)
    shorter = starting_at(proposals, 2, 1.0)
    assert len(longer.frames) > len(shorter.frames)

    found = discover(proposals, DEFAULTS)

    assert [one.track for one in found.candidates] == [longer.id]
    (gated,) = found.duplicates
    assert (gated.candidate.track, gated.duplicate_of, gated.of) == (
        shorter.id,
        DuplicateOf.CANDIDATE,
        longer.id,
    )


def test_two_candidates_as_long_keep_the_more_confident() -> None:
    frames = scene(
        {k: [car(0.0, confidence=0.6), car(1.0, confidence=0.9)] for k in range(2, 5)}, 5
    )
    proposals = run(frames)
    confident = starting_at(proposals, 2, 1.0)

    found = discover(proposals, DEFAULTS)

    assert [one.track for one in found.candidates] == [confident.id]
    assert [one.of for one in found.duplicates] == [confident.id]


def test_a_candidate_repeating_a_stored_box_is_gated_with_the_stored_track() -> None:
    proposals = run(two_cars_arrive())
    stored = ExistingObservation(
        track_id=UUID(int=77), position=3, label_class="car", geometry=car(6.5, 40.0).box
    )

    found = discover(proposals, DEFAULTS, eligible=range(1, 8), existing=[stored])

    assert [(one.candidate.geometry.y, one.duplicate_of, one.of) for one in found.duplicates] == [
        (40.0, DuplicateOf.EXISTING, UUID(int=77))
    ]
    assert [one.geometry.y for one in found.candidates] == [80.0]


@pytest.mark.parametrize(
    "stored",
    [
        ExistingObservation(
            track_id=UUID(int=77), position=3, label_class="car", geometry=car(9.0, 40.0).box
        ),
        ExistingObservation(
            track_id=UUID(int=77), position=3, label_class="van", geometry=car(6.0, 40.0).box
        ),
        ExistingObservation(
            track_id=UUID(int=77), position=4, label_class="car", geometry=car(6.0, 40.0).box
        ),
        ExistingObservation(
            track_id=UUID(int=77), position=99, label_class="car", geometry=car(6.0, 40.0).box
        ),
    ],
    ids=["less-overlap", "other-class", "other-position", "outside-the-range"],
)
def test_a_box_of_less_overlap_another_class_or_position_gates_nothing(
    stored: ExistingObservation,
) -> None:
    found = discover(run(two_cars_arrive()), DEFAULTS, eligible=range(1, 8), existing=[stored])

    assert len(found.candidates) == 2
    assert found.duplicates == ()


def test_the_duplicate_threshold_is_inclusive_and_configurable() -> None:
    proposals = run(double_detection())
    iou = 9.0 / 11.0

    assert discover(proposals, DiscoveryParameters(duplicate_iou=iou), eligible=[2]).duplicates
    loose = discover(proposals, DiscoveryParameters(duplicate_iou=0.9), eligible=[2])
    assert loose.duplicates == ()
    assert len(loose.candidates) == 1


def stored(track: int, x: float) -> ExistingObservation:
    return ExistingObservation(
        track_id=UUID(int=track), position=3, label_class="car", geometry=car(x, 40.0).box
    )


@pytest.mark.parametrize(
    ("boxes", "expected"),
    [([stored(1, 7.0), stored(99, 6.0)], 99), ([stored(78, 6.0), stored(77, 6.0)], 77)],
    ids=["overlaps-most", "lower-id-on-a-tie"],
)
def test_a_duplicate_names_the_box_it_overlaps_most_and_the_lower_id_on_a_tie(
    boxes: list[ExistingObservation], expected: int
) -> None:
    proposals = run(two_cars_arrive())

    for order in (boxes, boxes[::-1]):
        found = discover(proposals, DEFAULTS, eligible=range(1, 8), existing=order)
        (gated,) = found.duplicates
        assert (gated.candidate.geometry.y, gated.of) == (40.0, UUID(int=expected))


# --- lost tracks ----------------------------------------------------------------


def test_a_lost_track_carries_no_box_and_nothing_after_its_last_frame() -> None:
    assert not {"geometry", "annotation_id", "predicted", "frames"} & set(LostTrack.model_fields)
    proposals = run(behind_a_wall())
    before = proposals.tracks[0]
    dumped = proposals.model_dump()

    found = discover(proposals, DEFAULTS)

    assert proposals.model_dump() == dumped
    (lost,) = found.lost
    assert (lost.track, lost.last_position, lost.lost_position) == (before.id, 4, 5)
    assert lost.last_seen == before.frames[-1].occurrence_id
    assert lost.reason is TerminationReason.UNEXPLAINED
    assert lost.explained_by is None


@pytest.mark.parametrize("frames", [behind_a_wall, behind_a_truck, double_detection])
def test_every_box_discovery_names_is_one_the_detector_found(frames: Any) -> None:
    proposals = run(frames())
    observed = {
        (frame.occurrence_id, frame.position, frame.geometry)
        for one in proposals.tracks
        for frame in one.frames
    }

    found = discover(proposals, DEFAULTS)

    named = [*found.candidates, *(one.candidate for one in found.duplicates)]
    assert named
    assert all((one.first_seen, one.position, one.geometry) in observed for one in named)
    for lost in found.lost:
        track = next(one for one in proposals.tracks if one.id == lost.track)
        assert lost.last_position == track.frames[-1].position < lost.lost_position
        assert "geometry" not in lost.model_dump()


def test_a_track_offered_a_continuation_is_lost_as_reidentified() -> None:
    proposals = run(behind_a_wall())
    before, after = proposals.tracks
    answers = reidentify(proposals, ReidentificationGates())

    (lost,) = discover(proposals, DEFAULTS, reidentifications=answers).lost

    assert (lost.track, lost.reason, lost.explained_by) == (
        before.id,
        TerminationReason.REIDENTIFIED,
        after.id,
    )


def test_an_offer_extending_a_reviewed_track_is_lost_as_reidentified() -> None:
    proposals = run(behind_a_wall())
    before, after = proposals.tracks
    (answer,) = reidentify(proposals, ReidentificationGates())
    extends = answer.model_copy(update={"status": ReidentificationStatus.EXTENDS_REVIEWED})

    (lost,) = discover(proposals, DEFAULTS, reidentifications=[extends]).lost

    assert (lost.track, lost.reason, lost.explained_by) == (
        before.id,
        TerminationReason.REIDENTIFIED,
        after.id,
    )


def test_an_ambiguous_reidentification_explains_no_loss() -> None:
    proposals = run(behind_a_wall())
    (answer,) = reidentify(proposals, ReidentificationGates())
    held = answer.model_copy(update={"status": ReidentificationStatus.AMBIGUOUS})

    found = discover(proposals, DEFAULTS, reidentifications=[held])

    assert [one.reason for one in found.lost] == [TerminationReason.UNEXPLAINED]
    assert [one.track for one in found.candidates] == [proposals.tracks[0].id]


def test_a_track_driving_off_the_frame_left_its_edge() -> None:
    proposals = run(drives_out())

    (lost,) = discover(proposals, DEFAULTS, frame_size=(100, 50)).lost

    assert (lost.last_position, lost.lost_position) == (18, 19)
    assert lost.reason is TerminationReason.LEFT_FRAME_EDGE
    assert lost.explained_by is None


def test_without_a_frame_size_or_moving_away_no_edge_is_read() -> None:
    assert [one.reason for one in discover(run(drives_out()), DEFAULTS).lost] == [
        TerminationReason.UNEXPLAINED
    ]
    away = run(drives_out(start=0.0, step=1.0, last=1))
    assert [one.reason for one in discover(away, DEFAULTS, frame_size=(100, 50)).lost] == [
        TerminationReason.UNEXPLAINED
    ]


@pytest.mark.parametrize(
    "motion",
    [
        (90.0, 45.0, -5.0, 0.0),
        (0.0, 45.0, 5.0, 0.0),
        (45.0, 90.0, 0.0, -5.0),
        (45.0, 0.0, 0.0, 5.0),
    ],
    ids=["left", "right", "top", "bottom"],
)
def test_a_track_moving_out_through_any_edge_left_it(
    motion: tuple[float, float, float, float],
) -> None:
    (lost,) = discover(run(drives(*motion)), DEFAULTS, frame_size=(100, 100)).lost

    assert lost.reason is TerminationReason.LEFT_FRAME_EDGE


@pytest.mark.parametrize(
    "motion",
    [
        (0.0, 45.0, 0.0, 0.0),
        (90.0, 45.0, 0.0, 0.0),
        (45.0, 0.0, 0.0, 0.0),
        (45.0, 90.0, 0.0, 0.0),
        (0.0, 0.0, 0.0, 2.0),
        (90.0, 0.0, 0.0, 2.0),
        (20.0, 0.0, 2.0, 0.0),
        (20.0, 90.0, 2.0, 0.0),
    ],
    ids=[
        "still-left",
        "still-right",
        "still-top",
        "still-bottom",
        "along-left",
        "along-right",
        "along-top",
        "along-bottom",
    ],
)
def test_a_track_still_or_moving_along_an_edge_did_not_leave_it(
    motion: tuple[float, float, float, float],
) -> None:
    (lost,) = discover(run(drives(*motion)), DEFAULTS, frame_size=(100, 100)).lost

    assert lost.reason is TerminationReason.UNEXPLAINED


def test_a_seed_is_part_of_the_motion_a_loss_is_read_from() -> None:
    proposals = run(scene({0: [], 1: [car(90.0)]}, 3), [seed(0, 85.0)])
    (track,) = proposals.tracks
    assert [one.position for one in track.frames] == [1]

    (lost,) = discover(proposals, DEFAULTS, frame_size=(100, 50)).lost

    assert (lost.lost_position, lost.reason) == (2, TerminationReason.LEFT_FRAME_EDGE)
    still = DiscoveryParameters(motion_window=1)
    assert discover(proposals, still, frame_size=(100, 50)).lost[0].reason is (
        TerminationReason.UNEXPLAINED
    )


def test_the_edge_margin_is_a_share_of_the_frame() -> None:
    proposals = run(drives_out(last=17))

    assert discover(proposals, DEFAULTS, frame_size=(100, 50)).lost[0].reason is (
        TerminationReason.UNEXPLAINED
    )
    wide = DiscoveryParameters(edge_margin=0.05)
    assert discover(proposals, wide, frame_size=(100, 50)).lost[0].reason is (
        TerminationReason.LEFT_FRAME_EDGE
    )


def test_a_track_covered_where_its_motion_places_it_is_occluded() -> None:
    proposals = run(behind_a_truck())
    truck = next(one for one in proposals.tracks if one.label_class == "truck")
    vehicle = next(one for one in proposals.tracks if one.label_class == "car")

    (lost,) = discover(proposals, DEFAULTS).lost

    assert (lost.track, lost.lost_position, lost.reason, lost.explained_by) == (
        vehicle.id,
        5,
        TerminationReason.OCCLUDED,
        truck.id,
    )
    strict = DiscoveryParameters(occlusion_coverage=1.0, motion_window=1)
    assert discover(proposals, strict).lost[0].reason is TerminationReason.UNEXPLAINED


def test_a_box_of_its_own_class_where_a_track_was_lost_does_not_occlude_it() -> None:
    parked = run(behind_a_truck(parked="car"))
    assert [one.reason for one in discover(parked, DEFAULTS).lost] == [
        TerminationReason.UNEXPLAINED
    ]

    switched = run(
        scene(
            {k: [car(5.0 * k)] if k < 5 else [box("car", 20.0, size=30.0)] for k in range(10)}, 10
        )
    )
    assert len(switched.tracks) == 2
    assert [one.reason for one in discover(switched, DEFAULTS).lost] == [
        TerminationReason.UNEXPLAINED
    ]


def occluders(bus_x: float) -> TrackProposalSet:
    """A car drives into a parked truck, and a parked bus covers part or all of it too."""
    truck, bus = box("truck", 25.0, size=30.0), box("bus", bus_x, size=30.0)
    return run(scene({k: [bus, truck, *([car(5.0 * k)] if k < 5 else [])] for k in range(10)}, 10))


@pytest.mark.parametrize("bus_x", [30.0, 20.0], ids=["truck-covers-most", "both-cover-all"])
def test_the_occluder_named_covers_most_the_lower_id_on_a_tie_whatever_the_order(
    bus_x: float,
) -> None:
    proposals = occluders(bus_x)
    truck, bus = (next(t for t in proposals.tracks if t.label_class == c) for c in ("truck", "bus"))
    expected = truck.id if bus_x == 30.0 else min(truck.id, bus.id)
    turned = proposals.model_copy(update={"tracks": tuple(reversed(proposals.tracks))})

    for one in (proposals, turned):
        (lost,) = discover(one, DEFAULTS).lost
        assert (lost.reason, lost.explained_by) == (TerminationReason.OCCLUDED, expected)


def test_a_track_seen_until_the_run_stopped_or_no_eligible_position_after_is_not_lost() -> None:
    proposals = run(behind_a_wall())

    assert discover(proposals.model_copy(update={"stopped_at": 5}), DEFAULTS).lost == ()
    assert discover(proposals, DEFAULTS, eligible=[0, 1, 2, 3, 4, 15]).lost[0].lost_position == 15
    assert discover(proposals, DEFAULTS, eligible=[0, 15, 19]).lost[0].lost_position == 15
    assert discover(proposals, DEFAULTS, eligible=[0, 1, 2, 3, 4]).lost == ()


def test_nothing_past_where_the_run_stopped_is_read() -> None:
    arrivals = run(two_cars_arrive())
    nothing = discover(arrivals.model_copy(update={"stopped_at": 0}), DEFAULTS)
    assert (nothing.candidates, nothing.duplicates, nothing.lost) == ((), (), ())
    early = discover(arrivals.model_copy(update={"stopped_at": 3}), DEFAULTS)
    assert [one.position for one in early.candidates] == [0]

    wall = run(behind_a_wall())
    _, after = wall.tracks
    named = [0, 1, 2, 3, 4, 15]
    at_15 = wall.model_copy(update={"stopped_at": 15})
    assert discover(at_15, DEFAULTS, eligible=named).lost == ()
    assert after.id not in {
        one.track for one in discover(at_15, DEFAULTS, eligible=named).candidates
    }
    at_16 = wall.model_copy(update={"stopped_at": 16})
    assert [one.lost_position for one in discover(at_16, DEFAULTS, eligible=named).lost] == [15]
    assert after.id in {one.track for one in discover(at_16, DEFAULTS, eligible=named).candidates}


# --- determinism ----------------------------------------------------------------


def test_the_ranking_is_the_same_whatever_the_order_of_the_tracks() -> None:
    frames = scene(
        {
            2: [car(0.0, confidence=0.5), car(1.0), car(0.5, confidence=0.95)],
            3: [car(0.0, confidence=0.5), car(1.0), car(0.0, 40.0)],
            4: [car(0.0, confidence=0.5), car(0.0, 40.0)],
            5: [car(0.0, confidence=0.5)],
        },
        6,
    )
    proposals = run(frames)
    longest, short, single, other = (
        starting_at(proposals, 2, 0.0),
        starting_at(proposals, 2, 1.0),
        starting_at(proposals, 2, 0.5),
        starting_at(proposals, 3, 0.0),
    )
    assert len(proposals.tracks) == 4
    kept = {longest.id, other.id}
    gated = {short.id: longest.id, single.id: longest.id}

    for order in permutations(proposals.tracks):
        permuted = proposals.model_copy(update={"tracks": order})
        found = discover(permuted, DEFAULTS)
        assert [one.track for one in found.candidates] == [t.id for t in order if t.id in kept]
        assert [(one.candidate.track, one.of) for one in found.duplicates] == [
            (t.id, gated[t.id]) for t in order if t.id in gated
        ]
        assert found == discover(permuted, DEFAULTS)


def test_of_two_candidates_alike_in_every_rank_the_lower_id_is_kept() -> None:
    proposals = run(scene({k: [car(0.0), car(0.5)] for k in range(2, 4)}, 4))
    assert len(proposals.tracks) == 2
    low, high = sorted((one.id for one in proposals.tracks), key=str)

    for order in (proposals.tracks, proposals.tracks[::-1]):
        found = discover(proposals.model_copy(update={"tracks": order}), DEFAULTS)
        assert [one.track for one in found.candidates] == [low]
        assert [(one.candidate.track, one.of) for one in found.duplicates] == [(high, low)]


def test_an_identity_names_the_source_the_class_and_the_first_box() -> None:
    first = UUID(int=40)
    named = new_object_identity(SOURCE, "car", first)

    assert named == new_object_identity(SOURCE, "car", first)
    assert named != new_object_identity(UUID(int=3), "car", first)
    assert named != new_object_identity(SOURCE, "truck", first)
    assert named != new_object_identity(SOURCE, "car", UUID(int=41))


# --- refusals -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("eligible", "message"),
    [([], "at least one"), ([0, 20], r"\[20\] lie outside"), ([-1], "outside")],
)
def test_invalid_eligible_positions_are_refused(eligible: list[int], message: str) -> None:
    with pytest.raises(InvalidSequenceRange, match=message):
        discover(run(behind_a_wall()), DEFAULTS, eligible=eligible)


@pytest.mark.parametrize(
    "eligible",
    [[0, True], [0, 1.0], ["1"], (one for one in [0, 1]), "01", 3],
    ids=["bool", "float", "str", "generator", "string", "int"],
)
def test_eligible_positions_that_are_not_a_collection_of_integers_are_refused(
    eligible: Any,
) -> None:
    with pytest.raises(InvalidSequenceRange, match="integer"):
        discover(run(behind_a_wall()), DEFAULTS, eligible=eligible)


def test_eligible_positions_are_counted_once_and_may_be_any_collection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import visionset.kernel.domain.discovery as module

    proposals = run(behind_a_wall())
    monkeypatch.setattr(module, "MAX_DISCOVERY_POSITIONS", 2)

    for eligible in ([0, 0, 5, 5, 5], (5, 0, 5), {0, 5}, range(4, 6)):
        assert [
            one.lost_position for one in discover(proposals, DEFAULTS, eligible=eligible).lost
        ] == [5]
    with pytest.raises(InvalidSequenceRange, match="more than 2 eligible positions"):
        discover(proposals, DEFAULTS, eligible=[0, 1, 5])


def test_a_track_proposed_twice_is_refused() -> None:
    proposals = run(behind_a_wall())
    twice = proposals.model_copy(update={"tracks": (*proposals.tracks, proposals.tracks[0])})

    with pytest.raises(InvalidSequenceRange, match="more than once"):
        discover(twice, DEFAULTS)


@pytest.mark.parametrize("reviewed", [[], (), {}], ids=["list", "tuple", "dict"])
def test_reviewed_that_is_not_a_set_is_refused(reviewed: Any) -> None:
    with pytest.raises(InvalidSequenceRange, match="reviewed is a set"):
        discover(run(behind_a_wall()), DEFAULTS, reviewed=reviewed)


def test_a_reidentification_naming_its_track_as_its_own_lost_candidate_is_refused() -> None:
    proposals = run(behind_a_wall())
    (answer,) = reidentify(proposals, ReidentificationGates())
    evidence = answer.candidates[0].model_copy(update={"track": answer.track})
    itself = answer.model_copy(update={"candidates": (evidence,)})

    with pytest.raises(ValueError, match="its own lost candidate"):
        discover(proposals, DEFAULTS, reidentifications=[itself])


def test_too_many_eligible_positions_tracks_or_stored_boxes_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import visionset.kernel.domain.discovery as module

    assert (MAX_DISCOVERY_TRACKS, MAX_DISCOVERY_POSITIONS, MAX_DISCOVERY_EXISTING) == (
        1000,
        300,
        10_000,
    )
    proposals = run(behind_a_wall())
    stored = ExistingObservation(
        track_id=UUID(int=7), position=0, label_class="car", geometry=car(0).box
    )
    monkeypatch.setattr(module, "MAX_DISCOVERY_POSITIONS", 2)
    monkeypatch.setattr(module, "MAX_DISCOVERY_TRACKS", 1)
    monkeypatch.setattr(module, "MAX_DISCOVERY_EXISTING", 1)

    with pytest.raises(InvalidSequenceRange, match="reads at most 1;"):
        discover(proposals, DEFAULTS)
    single = proposals.model_copy(update={"tracks": proposals.tracks[:1]})
    with pytest.raises(InvalidSequenceRange, match="eligible positions were named"):
        discover(single, DEFAULTS, eligible=[0, 1, 2])
    with pytest.raises(InvalidSequenceRange, match="gates against at most 1"):
        discover(single, DEFAULTS, existing=[stored, stored])
    assert discover(single, DEFAULTS, eligible=[0, 5], existing=[stored]).lost


def test_a_proposal_not_made_against_the_origin_is_refused() -> None:
    proposals = run(behind_a_wall())
    edited = proposals.tracks[0].model_copy(update={"label_class": "truck"})

    with pytest.raises(ProposalMismatch, match="not proposed against this origin"):
        discover(proposals.model_copy(update={"tracks": (edited,)}), DEFAULTS)


def test_tracks_the_set_does_not_propose_are_refused() -> None:
    proposals = run(behind_a_wall())
    answers = reidentify(proposals, ReidentificationGates())
    other = run(two_cars_arrive())

    with pytest.raises(ValueError, match="reviewed names tracks"):
        discover(proposals, DEFAULTS, reviewed={UUID(int=9)})
    with pytest.raises(ValueError, match="re-identifications name tracks"):
        discover(other, DEFAULTS, reidentifications=answers)


@pytest.mark.parametrize(
    "size",
    [
        (0, 50),
        (100, -1),
        (100,),
        (True, 50),
        (100, float("inf")),
        (float("nan"), 50),
        ("100", 50),
        [100, 50],
    ],
)
def test_an_invalid_frame_size_is_refused(size: Any) -> None:
    with pytest.raises(ValueError, match="positive width and height"):
        discover(run(behind_a_wall()), DEFAULTS, frame_size=size)


def test_a_fractional_frame_size_is_read() -> None:
    (lost,) = discover(run(drives_out()), DEFAULTS, frame_size=(100.0, 50.5)).lost

    assert lost.reason is TerminationReason.LEFT_FRAME_EDGE


@pytest.mark.parametrize(
    "bad",
    [
        {"duplicate_iou": 0.0},
        {"duplicate_iou": 1.1},
        {"edge_margin": -0.1},
        {"edge_margin": 0.6},
        {"occlusion_coverage": 0.0},
        {"motion_window": 0},
        {"motion_window": 9},
        {"unknown": 1},
    ],
)
def test_parameters_out_of_bounds_are_refused(bad: dict) -> None:
    with pytest.raises(ValidationError):
        DiscoveryParameters(**bad)
