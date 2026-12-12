"""Gated association: motion, appearance and ambiguity, evaluated against the IoU baseline."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel import ProposalMismatch
from visionset.kernel.domain import (
    ASSOCIATION_ALGORITHM,
    ASSOCIATION_KEY,
    GATED_ASSOCIATION_ALGORITHM,
    MAX_MOTION_WINDOW,
    AssociationGating,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    ModelCapability,
    SequenceRange,
    TrackProposalOrigin,
    associate,
    associate_seeded,
    association_algorithm,
    track_frame_annotation_id,
    track_proposal_id,
    track_proposal_job_payload,
)

Frames = list[tuple[int, list[Candidate]]]
Truth = Mapping[tuple[int, int], str]

BASELINE = AssociationParameters(iou_threshold=0.2)
GATED = AssociationParameters(iou_threshold=0.2, gating=AssociationGating())


def at(x: float, y: float = 0.0, embedding: tuple[float, ...] | None = None) -> Candidate:
    return Candidate("car", BboxGeometry(x=x, y=y, width=10.0, height=10.0), 0.9, embedding)


def identity_switches(tracks: Sequence[Sequence[tuple[int, int]]], truth: Truth) -> int:
    """How often a true object's track changes between its consecutive linked frames."""
    track_of = {link: number for number, track in enumerate(tracks) for link in track}
    switches = 0
    for identity in sorted(set(truth.values())):
        held = [track_of[link] for link in sorted(truth) if truth[link] == identity]
        switches += sum(1 for before, after in zip(held, held[1:], strict=False) if before != after)
    return switches


def crossing() -> tuple[Frames, Truth]:
    """Two cars pass each other at six pixels a frame; each box nears the other's last one."""
    frames = [(k, [at(6.0 * k), at(34.0 - 6.0 * k)]) for k in range(6)]
    return frames, _truth(frames, ("left", "right"))


def parallel() -> tuple[Frames, Truth]:
    frames = [(k, [at(6.0 * k), at(6.0 * k, y=30.0)]) for k in range(6)]
    return frames, _truth(frames, ("near", "far"))


def look_alike() -> tuple[Frames, Truth]:
    """Two overlapping cars swap places; only what they look like tells them apart."""
    red, blue = (1.0, 0.0), (0.0, 1.0)
    frames = [
        (0, [at(0.0, embedding=red), at(4.0, embedding=blue)]),
        (1, [at(4.0, embedding=red), at(0.0, embedding=blue)]),
        (2, [at(4.0, embedding=red), at(0.0, embedding=blue)]),
    ]
    return frames, _truth(frames, ("red", "blue"))


def _truth(frames: Frames, names: tuple[str, str]) -> Truth:
    return {(f, i): names[i] for f in range(len(frames)) for i in range(2)}


def without_embeddings(frames: Frames) -> Frames:
    return [(p, [Candidate(c.label_class, c.box, c.confidence) for c in cs]) for p, cs in frames]


def test_the_thresholds_are_pinned() -> None:
    assert AssociationGating().model_dump() == {
        "motion_window": 2,
        "max_centre_distance": 1.0,
        "appearance_weight": 0.5,
        "min_appearance_similarity": 0.5,
        "ambiguity_margin": 0.1,
    }
    assert MAX_MOTION_WINDOW == 8
    assert (ASSOCIATION_ALGORITHM, GATED_ASSOCIATION_ALGORITHM) == (
        "greedy_iou_v1",
        "greedy_gated_v1",
    )
    assert association_algorithm(AssociationParameters()) == ASSOCIATION_ALGORITHM
    assert association_algorithm(GATED) == GATED_ASSOCIATION_ALGORITHM


def test_motion_keeps_crossing_cars_apart_where_iou_swaps_them() -> None:
    frames, truth = crossing()

    baseline = associate(frames, BASELINE)
    gated = associate(frames, GATED)

    assert identity_switches(baseline, truth) == 2
    assert identity_switches(gated, truth) == 0
    assert gated == (tuple((k, 0) for k in range(6)), tuple((k, 1) for k in range(6)))


def test_cars_that_never_cross_are_linked_alike() -> None:
    frames, truth = parallel()

    assert associate(frames, GATED) == associate(frames, BASELINE)
    assert identity_switches(associate(frames, GATED), truth) == 0


def test_motion_carries_a_track_across_a_gap() -> None:
    frames = [(0, [at(0.0)]), (1, [at(6.0)]), (3, [at(18.0)])]

    assert len(associate(frames, BASELINE)) == 2
    assert associate(frames, GATED) == (((0, 0), (1, 0), (2, 0)),)


def test_a_window_of_one_predicts_no_motion() -> None:
    frames, truth = crossing()
    still = GATED.model_copy(update={"gating": AssociationGating(motion_window=1)})

    assert identity_switches(associate(frames, still), truth) > 0


def test_appearance_tells_look_alikes_apart() -> None:
    frames, truth = look_alike()

    assert identity_switches(associate(frames, BASELINE), truth) == 2
    assert identity_switches(associate(frames, GATED), truth) == 0


def test_absent_appearance_is_the_motion_and_overlap_rule() -> None:
    frames, truth = look_alike()
    blind = GATED.model_copy(
        update={"gating": AssociationGating(appearance_weight=0.0, min_appearance_similarity=-1.0)}
    )

    unembedded = associate(without_embeddings(frames), GATED)

    assert unembedded == associate(frames, blind)
    assert identity_switches(unembedded, truth) == 2


def test_the_appearance_gate_refuses_a_pair_that_looks_different() -> None:
    frames = [(0, [at(0.0, embedding=(1.0, 0.0))]), (1, [at(1.0, embedding=(0.0, 1.0))])]
    open_gate = GATED.model_copy(
        update={"gating": AssociationGating(min_appearance_similarity=-1.0)}
    )

    assert associate(frames, GATED) == (((0, 0),), ((1, 0),))
    assert associate(frames, open_gate) == (((0, 0), (1, 0)),)


def test_a_track_between_two_equal_candidates_links_neither() -> None:
    frames = [(0, [at(5.0)]), (1, [at(0.0), at(10.0)])]

    assert associate(frames, BASELINE) == (((0, 0), (1, 0)), ((1, 1),))
    assert associate(frames, GATED) == (((0, 0),),), "neither box starts a track"


def test_a_candidate_between_two_equal_tracks_joins_neither() -> None:
    frames = [(0, [at(0.0), at(10.0)]), (1, [at(5.0)])]

    assert associate(frames, BASELINE) == (((0, 0), (1, 0)), ((0, 1),))
    assert associate(frames, GATED) == (((0, 0),), ((0, 1),)), "the box starts no track"


def test_the_margin_decides_how_close_is_ambiguous() -> None:
    frames = [(0, [at(5.0)]), (1, [at(0.0), at(9.0)])]
    narrow = GATED.model_copy(update={"gating": AssociationGating(ambiguity_margin=0.05)})
    greedy = GATED.model_copy(update={"gating": AssociationGating(ambiguity_margin=0.0)})

    assert associate(frames, GATED) == (((0, 0),),)
    assert associate(frames, narrow) == (((0, 0), (1, 1)), ((1, 0),))
    assert associate(frames, greedy) == associate(frames, narrow)


def test_a_rival_already_linked_does_not_make_a_pair_ambiguous() -> None:
    # The middle car is as close to both tracks, but the right track takes the right
    # car first, by a wide margin, so it is no longer the left track's rival.
    frames = [(0, [at(0.0), at(4.0)]), (1, [at(2.0), at(4.0)])]

    assert associate(frames, GATED) == (((0, 0), (1, 0)), ((0, 1), (1, 1)))
    # Mirrored: the left track is as close to both cars, and the right one is taken.
    mirrored = [(0, [at(2.0), at(4.0)]), (1, [at(0.0), at(4.0)])]
    assert associate(mirrored, GATED) == (((0, 0), (1, 0)), ((0, 1), (1, 1)))


def test_the_centre_gate_refuses_a_far_box() -> None:
    frames = [(0, [Candidate("car", BboxGeometry(x=0, y=0, width=40, height=2), 0.9)])]
    frames.append((1, [Candidate("car", BboxGeometry(x=8, y=0, width=40, height=2), 0.9)]))
    tight = GATED.model_copy(update={"gating": AssociationGating(max_centre_distance=0.5)})

    assert len(associate(frames, GATED)) == 1
    assert len(associate(frames, tight)) == 2


def test_a_seed_continues_under_gating() -> None:
    frames = [(1, [at(6.0)]), (2, [at(12.0)])]

    continued, unseeded = associate_seeded([(0, at(0.0))], frames, GATED)

    assert continued == (((0, 0), (1, 0)),)
    assert unseeded == ()


def test_neutral_gating_links_as_the_baseline_does() -> None:
    neutral = BASELINE.model_copy(
        update={
            "gating": AssociationGating(
                motion_window=1, max_centre_distance=10.0, ambiguity_margin=0.0
            )
        }
    )
    for frames, _ in (crossing(), parallel(), look_alike()):
        assert associate(without_embeddings(frames), neutral) == associate(frames, BASELINE)


def test_ungated_association_ignores_embeddings_even_invalid_ones() -> None:
    frames, _ = look_alike()
    broken = [
        (p, [Candidate(c.label_class, c.box, c.confidence, ()) for c in cs]) for p, cs in frames
    ]

    assert associate(broken, BASELINE) == associate(without_embeddings(frames), BASELINE)


@pytest.mark.parametrize(
    "embeddings",
    [((),), ((0.0, 0.0),), ((math.nan, 1.0),), ((math.inf, 1.0),), ((1.0, 0.0), (1.0, 0.0, 0.0))],
    ids=["empty", "zero", "nan", "infinite", "two-dimensions"],
)
def test_an_embedding_gated_association_cannot_compare_is_refused(
    embeddings: tuple[tuple[float, ...], ...],
) -> None:
    frames: Frames = [(k, [at(float(k), embedding=one)]) for k, one in enumerate(embeddings)]

    with pytest.raises(ValueError, match="embedding"):
        associate(frames, GATED)


@pytest.mark.parametrize(
    "field",
    [
        {"motion_window": 0},
        {"motion_window": MAX_MOTION_WINDOW + 1},
        {"max_centre_distance": 0.0},
        {"max_centre_distance": 10.5},
        {"appearance_weight": -0.1},
        {"appearance_weight": 1.1},
        {"min_appearance_similarity": -1.1},
        {"min_appearance_similarity": 1.1},
        {"ambiguity_margin": -0.01},
        {"ambiguity_margin": 1.01},
        {"velocity": 1.0},
    ],
)
def test_out_of_range_gating_is_refused(field: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        AssociationGating.model_validate(field)


def test_a_parked_car_detected_twice_once_keeps_one_track() -> None:
    frames = [(k, [at(100.0)]) for k in range(12)]
    frames[3] = (3, [at(100.0), at(100.5)])
    longer = GATED.model_copy(update={"minimum_track_length": 3})

    assert associate(frames, longer) == (tuple((k, 0) for k in range(12) if k != 3),)
    assert len(associate(frames, BASELINE)) == 2


def test_motion_is_measured_over_the_positions_between_observations() -> None:
    frames = [(0, [at(0.0)]), (1, [at(5.0)]), (4, [at(20.0)]), (5, [at(25.0)])]
    loose = GATED.model_copy(update={"iou_threshold": 0.3})

    assert associate(frames, loose) == (((0, 0), (1, 0), (2, 0), (3, 0)),)
    assert len(associate(frames, BASELINE)) == 2


def test_a_track_is_compared_with_its_latest_look() -> None:
    frames = [
        (0, [at(0.0, embedding=(1.0, 0.0))]),
        (1, [at(0.0, embedding=(1.0, 1.0))]),
        (2, [at(0.0, embedding=(0.0, 1.0))]),
    ]

    assert associate(frames, GATED) == (((0, 0), (1, 0), (2, 0)),)


def test_a_seed_s_box_sets_its_track_s_velocity() -> None:
    frames = [(1, [at(6.0)]), (2, [at(12.0)])]
    loose = GATED.model_copy(update={"iou_threshold": 0.3})

    continued, unseeded = associate_seeded([(0, at(1.0))], frames, loose)

    assert continued == (((0, 0), (1, 0)),)
    assert unseeded == ()


def _flat(x: float, width: float) -> Candidate:
    return Candidate("car", BboxGeometry(x=x, y=0.0, width=width, height=1.0), 0.9)


def test_a_rival_exactly_the_margin_behind_is_not_ambiguous() -> None:
    frames = [(0, [_flat(0.0, 4.0)]), (1, [_flat(0.0, 4.0), _flat(0.0, 2.0)])]
    half = GATED.model_copy(update={"gating": AssociationGating(ambiguity_margin=0.5)})

    assert associate(frames, half) == (((0, 0), (1, 0)), ((1, 1),))


def test_a_similarity_exactly_at_the_floor_links() -> None:
    frames = [(0, [at(0.0, embedding=(1.0, 0.0))]), (1, [at(1.0, embedding=(0.0, 1.0))])]
    floor = GATED.model_copy(update={"gating": AssociationGating(min_appearance_similarity=0.0)})

    assert associate(frames, floor) == (((0, 0), (1, 0)),)


def test_a_centre_exactly_at_the_distance_links() -> None:
    def square(x: float) -> Candidate:
        return Candidate("car", BboxGeometry(x=x, y=0.0, width=4.0, height=4.0), 0.9)

    frames = [(0, [square(0.0)]), (1, [square(2.0)])]
    edge = GATED.model_copy(update={"gating": AssociationGating(max_centre_distance=0.5)})

    assert associate(frames, edge) == (((0, 0), (1, 0)),)


def test_a_dropped_duplicate_s_embedding_is_checked_too() -> None:
    frames: Frames = [(0, [at(0.0, embedding=(1.0, 0.0)), at(0.0, embedding=(0.0, 0.0))])]

    with pytest.raises(ValueError, match="zero length"):
        associate(frames, GATED)


# --- the default is the baseline ---------------------------------------------------


def _origin(parameters: AssociationParameters) -> TrackProposalOrigin:
    return TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(source_id=UUID(int=2), start=0, end=3),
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


def test_ungated_parameters_dump_as_before_gating_existed() -> None:
    assert AssociationParameters().model_dump(mode="json") == {
        "iou_threshold": 0.5,
        "max_gap": 2,
        "minimum_track_length": 1,
    }
    assert "gating" not in _origin(AssociationParameters()).model_dump(mode="json")["parameters"]
    # The golden id of an ungated track, fixed before gating existed.
    assert track_proposal_id(
        _origin(AssociationParameters()),
        label_class="car",
        annotation_ids=[UUID(int=7), UUID(int=8)],
    ) == UUID("85c3a916-afab-5d16-9d47-7540e0cdb407")


def test_gating_is_recorded_in_track_ids_and_not_in_box_ids() -> None:
    plain, gated = (
        _origin(AssociationParameters()),
        _origin(AssociationParameters(gating=AssociationGating())),
    )
    arguments = {
        "label_class": "car",
        "occurrence_id": UUID(int=4),
        "position": 2,
        "asset_id": UUID(int=5),
        "content_hash": "ab" * 32,
        "geometry": BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        "confidence": 0.75,
    }

    assert gated.algorithm == GATED_ASSOCIATION_ALGORITHM
    assert track_frame_annotation_id(gated, **arguments) == track_frame_annotation_id(  # type: ignore[arg-type]
        plain,
        **arguments,  # type: ignore[arg-type]
    )
    frames = [UUID(int=7)]
    assert track_proposal_id(gated, label_class="car", annotation_ids=frames) != track_proposal_id(
        plain, label_class="car", annotation_ids=frames
    )
    margin = _origin(AssociationParameters(gating=AssociationGating(ambiguity_margin=0.2)))
    assert track_proposal_id(margin, label_class="car", annotation_ids=frames) != track_proposal_id(
        gated, label_class="car", annotation_ids=frames
    )


def test_the_job_payload_carries_gating_only_when_set() -> None:
    sequence = SequenceRange(source_id=UUID(int=2), start=0, end=3)
    plain = track_proposal_job_payload(
        UUID(int=1), UUID(int=3), sequence, parameters=AssociationParameters()
    )
    parameters = AssociationParameters(gating=AssociationGating(motion_window=4))
    gated = track_proposal_job_payload(UUID(int=1), UUID(int=3), sequence, parameters=parameters)

    assert plain[ASSOCIATION_KEY] == {"iou_threshold": 0.5, "max_gap": 2, "minimum_track_length": 1}
    assert AssociationParameters.model_validate(gated[ASSOCIATION_KEY]) == parameters


def test_an_origin_s_rule_must_be_the_one_its_parameters_select() -> None:
    gated = AssociationParameters(gating=AssociationGating())
    with pytest.raises(ProposalMismatch):
        TrackProposalOrigin.model_validate(
            {
                **_origin(AssociationParameters()).model_dump(),
                "algorithm": GATED_ASSOCIATION_ALGORITHM,
            }
        )
    with pytest.raises(ProposalMismatch):
        TrackProposalOrigin.model_validate(
            {**_origin(gated).model_dump(), "algorithm": ASSOCIATION_ALGORITHM}
        )
    custom = {**_origin(gated).model_dump(), "algorithm": "someone_elses_v1"}
    assert TrackProposalOrigin.model_validate(custom).algorithm == "someone_elses_v1"
