"""Occluded and missing positions inside a proposed track: listed as metadata, never as labels."""

from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    ASSOCIATION_KEY,
    AssociationGating,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    GeometryType,
    Keyframe,
    ModelCapability,
    ObservationState,
    SequenceRange,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalGap,
    TrackProposalOrigin,
    TrackSeed,
    associate_seeded,
    associate_with_gaps,
    association_algorithm,
    observation_states,
    represents_gaps,
    track_frame_annotation_id,
    track_proposal_id,
    track_proposal_job_payload,
    track_proposal_matches,
)

GAPS = AssociationParameters(iou_threshold=0.2, gating=AssociationGating(occlusion_coverage=0.5))


def car(x: float, y: float = 0.0) -> Candidate:
    return Candidate("car", BboxGeometry(x=x, y=y, width=10.0, height=10.0), 0.9)


def truck(x: float) -> Candidate:
    return Candidate("truck", BboxGeometry(x=x, y=0.0, width=10.0, height=10.0), 0.8)


def behind_the_truck(hidden: tuple[int, ...] = (2, 3), frames: int = 5) -> list:
    """A car drives right at five pixels a frame and passes behind a parked truck."""
    return [
        (k, [truck(12.0)] if k in hidden else [car(5.0 * k), truck(12.0)]) for k in range(frames)
    ]


def predicted(x: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=0.0, width=10.0, height=10.0)


def test_a_car_behind_a_truck_keeps_its_track_through_the_occlusion() -> None:
    _, (passing, parked) = associate_with_gaps((), behind_the_truck(), GAPS)

    assert passing.links == ((0, 0), (1, 0), (4, 0))
    assert passing.gaps == ((2, predicted(10.0)), (3, predicted(15.0)))
    assert [frame for frame, _ in parked.links] == [0, 1, 2, 3, 4]
    assert parked.gaps == ()


def test_a_gap_nothing_covers_is_missing() -> None:
    frames = [(k, [car(5.0 * k)]) for k in (0, 1, 4)] + [(2, []), (3, [])]
    _, (passing,) = associate_with_gaps((), sorted(frames, key=lambda one: one[0]), GAPS)

    assert passing.gaps == ((2, None), (3, None))


def test_a_gap_without_motion_evidence_is_missing_even_when_covered() -> None:
    covered = [(1, [truck(0.0)]), (2, [truck(0.0)]), (3, [car(0.0), truck(0.0)])]
    (seeded,), _ = associate_with_gaps([(0, car(0.0))], covered, GAPS)

    assert seeded.links == ((2, 0),)
    assert seeded.gaps == ((0, None), (1, None))


@pytest.mark.parametrize(
    ("x", "width", "hidden"),
    [(15.0, 5.0, predicted(10.0)), (16.0, 4.0, None)],
    ids=["exactly-the-share", "under-the-share"],
)
def test_an_occluder_must_cover_the_share_of_the_predicted_box(
    x: float, width: float, hidden: BboxGeometry | None
) -> None:
    occluder = Candidate("truck", BboxGeometry(x=x, y=0.0, width=width, height=10.0), 0.8)
    frames = [(0, [car(0.0)]), (1, [car(5.0)]), (2, [occluder]), (3, [car(15.0)])]
    _, (passing, _) = associate_with_gaps((), frames, GAPS)

    assert passing.gaps == ((2, hidden),)


def test_a_box_held_back_as_ambiguous_occludes_nothing() -> None:
    both = [car(0.0), car(4.0)]
    frames = [(0, both), (1, both), (2, [car(2.0)]), (3, both)]
    _, tracks = associate_with_gaps((), frames, GAPS)

    assert [one.links for one in tracks] == [
        ((0, 0), (1, 0), (3, 0)),
        ((0, 1), (1, 1), (3, 1)),
    ], "the ambiguous box links nothing and starts no track"
    assert [one.gaps for one in tracks] == [((2, None),), ((2, None),)]


def test_a_seed_continued_across_an_occlusion_lists_the_gap() -> None:
    frames = [(k, frame) for k, frame in behind_the_truck() if k > 0]
    (seeded,), _ = associate_with_gaps([(0, car(0.0))], frames, GAPS)

    assert seeded.links == ((0, 0), (3, 0))
    assert seeded.gaps == ((1, predicted(10.0)), (2, predicted(15.0)))


def test_a_gap_longer_than_max_gap_closes_the_track_and_lists_nothing() -> None:
    narrow = GAPS.model_copy(update={"max_gap": 1})
    _, (before, parked, after) = associate_with_gaps((), behind_the_truck(), narrow)

    assert before.links == ((0, 0), (1, 0))
    assert after.links == ((4, 0),), "the car re-appearing after the gap starts another track"
    assert (before.gaps, parked.gaps, after.gaps) == ((), (), ())


def test_a_trailing_coast_is_never_listed() -> None:
    _, (passing, _) = associate_with_gaps((), behind_the_truck(hidden=(3, 4)), GAPS)

    assert passing.links == ((0, 0), (1, 0), (2, 0))
    assert passing.gaps == ()


def test_listing_gaps_changes_no_link() -> None:
    frames = behind_the_truck()
    off = AssociationParameters(iou_threshold=0.2, gating=AssociationGating())

    assert associate_seeded((), frames, GAPS) == associate_seeded((), frames, off)
    assert all(one.gaps == () for one in associate_with_gaps((), frames, off)[1])


def test_the_option_off_dumps_and_derives_ids_as_before_it_existed() -> None:
    gated = AssociationParameters(gating=AssociationGating())

    assert not represents_gaps(gated)
    assert "occlusion_coverage" not in gated.model_dump(mode="json")["gating"]
    sequence = SequenceRange(source_id=UUID(int=2), start=0, end=3)
    payload = track_proposal_job_payload(UUID(int=1), UUID(int=3), sequence, parameters=gated)
    assert payload[ASSOCIATION_KEY] == {
        "iou_threshold": 0.5,
        "max_gap": 2,
        "minimum_track_length": 1,
        "gating": {
            "motion_window": 2,
            "max_centre_distance": 1.0,
            "appearance_weight": 0.5,
            "min_appearance_similarity": 0.5,
            "ambiguity_margin": 0.1,
        },
    }
    # The golden id of a gated track, fixed before gaps were listed.
    assert track_proposal_id(
        _origin(gated, end=3), label_class="car", annotation_ids=[UUID(int=7), UUID(int=8)]
    ) == UUID("a36e0a0d-9b46-513c-9b35-de4725bc4dc9")
    listed = AssociationParameters(gating=AssociationGating(occlusion_coverage=0.5))
    assert AssociationParameters.model_validate(listed.model_dump(mode="json")) == listed


@pytest.mark.parametrize(
    ("state", "box"),
    [
        (ObservationState.VISIBLE, predicted(0.0)),
        (ObservationState.OCCLUDED, None),
        (ObservationState.MISSING, predicted(0.0)),
    ],
)
def test_a_gap_s_state_and_predicted_box_must_agree(
    state: ObservationState, box: BboxGeometry | None
) -> None:
    with pytest.raises(ValidationError):
        TrackProposalGap(occurrence_id=UUID(int=9), position=1, state=state, predicted=box)


@pytest.mark.parametrize(
    "positions",
    [(2,), (5,), (1,), (3, 3)],
    ids=["on-a-frame", "after-the-last", "before-the-first-unseeded", "repeated"],
)
def test_misplaced_gaps_are_refused(positions: tuple[int, ...]) -> None:
    with pytest.raises(ValidationError):
        _proposal([_frame(_origin(GAPS), 2), _frame(_origin(GAPS), 4)], positions)


def test_a_proposal_lists_its_states_by_position() -> None:
    origin = _origin(GAPS)
    proposal = _proposal([_frame(origin, 1), _frame(origin, 4)], (2, 3))

    assert observation_states(proposal) == (
        (1, ObservationState.VISIBLE),
        (2, ObservationState.MISSING),
        (3, ObservationState.MISSING),
        (4, ObservationState.VISIBLE),
    )
    assert "gaps" not in _proposal([_frame(origin, 1)], ()).model_dump()


def test_a_proposal_s_gaps_are_checked_against_its_origin() -> None:
    origin = _origin(GAPS)
    frames = [_frame(origin, 0), _frame(origin, 3)]
    assert track_proposal_matches(origin, _proposal(frames, (1, 2)))

    off = _origin(AssociationParameters(iou_threshold=0.2, gating=AssociationGating()))
    assert not track_proposal_matches(off, _proposal(frames, (1, 2), origin=off))
    narrow = _origin(GAPS.model_copy(update={"max_gap": 1}))
    assert not track_proposal_matches(narrow, _proposal(frames, (1, 2), origin=narrow))
    edited = _proposal(frames, (1, 2)).model_copy(
        update={"gaps": (_gap(1), _gap(2, ObservationState.OCCLUDED))}
    )
    assert not track_proposal_matches(origin, edited)
    assert not track_proposal_matches(
        origin, _proposal(frames, (1, 2)).model_copy(update={"gaps": ()})
    )


def test_a_seeded_gap_lies_after_its_seed_and_within_max_gap_of_it() -> None:
    seed = _seed(0)
    origin = _origin(GAPS, seeds=(seed,), end=5)
    frames = [_frame(origin, 3)]
    assert track_proposal_matches(origin, _proposal(frames, (1, 2), seed=seed, origin=origin))

    tight = _origin(GAPS.model_copy(update={"max_gap": 1}), seeds=(seed,), end=5)
    assert not track_proposal_matches(
        tight, _proposal([_frame(tight, 3)], (1, 2), seed=seed, origin=tight)
    )


def _origin(
    parameters: AssociationParameters, seeds: tuple[TrackSeed, ...] = (), end: int = 5
) -> TrackProposalOrigin:
    return TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(source_id=UUID(int=2), start=0, end=end),
        schema_version=1,
        connection_id=UUID(int=3),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.CLASS_LIST,
        parameters=parameters,
        algorithm=association_algorithm(parameters),
        minimum_confidence=0.3,
        seeds=seeds,
    )


def _seed(position: int) -> TrackSeed:
    return TrackSeed(
        keyframe=Keyframe(
            annotation_id=UUID(int=500 + position),
            occurrence_id=UUID(int=600 + position),
            source_id=UUID(int=2),
            position=position,
            asset_id=UUID(int=700 + position),
            label_class="car",
            geometry_type=GeometryType.BBOX,
            revision="r",
        ),
        geometry=predicted(0.0),
    )


def _frame(origin: TrackProposalOrigin, position: int) -> TrackProposalFrame:
    geometry = predicted(5.0 * position)
    fields = {
        "occurrence_id": UUID(int=100 + position),
        "position": position,
        "asset_id": UUID(int=200 + position),
        "content_hash": "ab" * 32,
        "geometry": geometry,
        "confidence": 0.9,
    }
    return TrackProposalFrame(
        annotation_id=track_frame_annotation_id(origin, label_class="car", **fields),  # type: ignore[arg-type]
        **fields,  # type: ignore[arg-type]
    )


def _gap(position: int, state: ObservationState = ObservationState.MISSING) -> TrackProposalGap:
    return TrackProposalGap(
        occurrence_id=UUID(int=100 + position),
        position=position,
        state=state,
        predicted=None if state is ObservationState.MISSING else predicted(5.0 * position),
    )


def _proposal(
    frames: list[TrackProposalFrame],
    positions: tuple[int, ...],
    *,
    seed: TrackSeed | UUID | None = None,
    origin: TrackProposalOrigin | None = None,
) -> TrackProposal:
    seed_id = seed.keyframe.annotation_id if isinstance(seed, TrackSeed) else seed
    gaps = tuple(_gap(position) for position in positions)
    return TrackProposal(
        id=track_proposal_id(
            origin or _origin(GAPS),
            label_class="car",
            annotation_ids=[frame.annotation_id for frame in frames],
            seed=seed_id,
            gaps=gaps,
        ),
        label_class="car",
        frames=tuple(frames),
        seed=seed_id,
        gaps=gaps,
    )
