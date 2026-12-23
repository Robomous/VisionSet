"""The deterministic association rule and the range and boundary rules around it."""

from __future__ import annotations

from uuid import uuid4

import pytest

from visionset.kernel import InvalidSequenceRange, TrackingModeUnsupported
from visionset.kernel.domain import (
    MAX_TRACKING_OCCURRENCES,
    AssetProgress,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    FrameOccurrence,
    SequenceRange,
    TrackingMode,
    associate,
    associate_seeded,
    box_iou,
    occurrences_in,
    open_run,
    require_supported_mode,
)

DEFAULT = AssociationParameters()


def at(x: float, label_class: str = "car", confidence: float = 0.9) -> Candidate:
    return Candidate(label_class, BboxGeometry(x=x, y=0.0, width=10.0, height=10.0), confidence)


def test_iou_of_boxes() -> None:
    assert box_iou(at(0).box, at(0).box) == 1.0
    assert box_iou(at(0).box, at(5).box) == pytest.approx(50 / 150)
    assert box_iou(at(0).box, at(10).box) == 0.0


def test_the_best_overlap_wins_a_contested_box() -> None:
    frames = [(0, [at(0), at(4)]), (1, [at(3)])]

    tracks = associate(frames, AssociationParameters(iou_threshold=0.1))

    assert tracks == (((0, 0),), ((0, 1), (1, 0)))


def test_an_equal_overlap_goes_to_the_older_track() -> None:
    frames = [(0, [at(0), at(4)]), (1, [at(2)])]

    tracks = associate(frames, AssociationParameters(iou_threshold=0.1))

    assert tracks == (((0, 0), (1, 0)), ((0, 1),))


def test_the_order_a_model_lists_its_answer_in_does_not_matter() -> None:
    forward = [(0, [at(0), at(20, "person")]), (1, [at(1), at(21, "person")])]
    reverse = [(0, [at(20, "person"), at(0)]), (1, [at(21, "person"), at(1)])]

    def by_box(frames: list[tuple[int, list[Candidate]]]) -> set[tuple[float, ...]]:
        linked = associate(frames, DEFAULT)
        return {tuple(frames[f][1][i].box.x for f, i in track) for track in linked}

    assert by_box(forward) == by_box(reverse) == {(0.0, 1.0), (20.0, 21.0)}


def test_classes_never_link() -> None:
    tracks = associate([(0, [at(0)]), (1, [at(0, "person")])], DEFAULT)

    assert len(tracks) == 2


def test_a_gap_counts_absent_positions() -> None:
    frames = [(0, [at(0)]), (4, [at(0)])]

    assert len(associate(frames, AssociationParameters(max_gap=3))) == 1
    assert len(associate(frames, AssociationParameters(max_gap=2))) == 2


def test_short_tracks_are_dropped_and_duplicates_linked_once() -> None:
    frames = [(0, [at(0), at(0), at(50)]), (1, [at(0)])]

    tracks = associate(frames, AssociationParameters(minimum_track_length=2))

    assert tracks == (((0, 0), (1, 0)),)


def test_a_seed_wins_the_box_it_overlaps_and_starts_no_track_of_its_own() -> None:
    frames = [(1, [at(1), at(40)]), (2, [at(2)])]

    continued, unseeded = associate_seeded([(0, at(0))], frames, DEFAULT)

    assert continued == (((0, 0), (1, 0)),)
    assert unseeded == (((0, 1),),)
    assert associate(frames, DEFAULT) == (((0, 0), (1, 0)), ((0, 1),))


def test_a_seed_wins_a_box_a_new_track_overlaps_equally() -> None:
    frames = [(1, [at(10)]), (2, [at(5)])]
    loose = AssociationParameters(iou_threshold=0.3)

    continued, unseeded = associate_seeded([(0, at(0))], frames, loose)

    assert box_iou(at(0).box, at(5).box) == box_iou(at(10).box, at(5).box)
    assert continued == (((1, 0),),)
    assert unseeded == (((0, 0),),)


def test_a_seed_continues_within_the_gap_and_counts_toward_the_minimum() -> None:
    frames = [(3, [at(0)])]

    assert associate_seeded([(0, at(0))], frames, AssociationParameters(max_gap=2))[0] == (
        ((0, 0),),
    )
    assert associate_seeded([(0, at(0))], frames, AssociationParameters(max_gap=1))[0] == ((),)
    longer = AssociationParameters(max_gap=2, minimum_track_length=3)
    assert associate_seeded([(0, at(0))], frames, longer) == (((),), ())


def occurrence(source: object, position: int) -> FrameOccurrence:
    return FrameOccurrence(source_id=source, position=position, timestamp=None, asset_id=uuid4())  # type: ignore[arg-type]


def test_a_range_is_its_held_positions_in_order() -> None:
    source = uuid4()
    held = [occurrence(source, p) for p in (5, 0, 2, 9)]

    inside = occurrences_in(held, SequenceRange(source_id=source, start=0, end=5))

    assert [o.position for o in inside] == [0, 2, 5]
    with pytest.raises(InvalidSequenceRange):
        occurrences_in(held, SequenceRange(source_id=source, start=1, end=5))


def test_a_range_is_bounded() -> None:
    source = uuid4()
    held = [occurrence(source, p) for p in range(MAX_TRACKING_OCCURRENCES + 1)]

    with pytest.raises(InvalidSequenceRange, match="at most"):
        occurrences_in(held, SequenceRange(source_id=source, start=0, end=MAX_TRACKING_OCCURRENCES))


def test_a_run_stops_at_the_first_touched_or_foreign_frame() -> None:
    source = uuid4()
    frames = [occurrence(source, p) for p in range(4)]
    progress = {o.asset_id: AssetProgress.UNANNOTATED for o in frames}

    assert open_run(frames, progress).frames == tuple(frames)
    progress[frames[2].asset_id] = AssetProgress.ACCEPTED
    stopped = open_run(frames, progress)
    assert (len(stopped.frames), stopped.stopped_at) == (2, 2)
    del progress[frames[1].asset_id]
    assert open_run(frames, progress).stopped_progress is None


def test_mask_propagation_is_named_and_refused() -> None:
    require_supported_mode(TrackingMode.DETECTION_ASSOCIATION)
    with pytest.raises(TrackingModeUnsupported) as refused:
        require_supported_mode(TrackingMode.MASK_PROPAGATION)
    assert "keyframe propagation (sequence proposals)" in str(refused.value)
    assert "detection_association" in str(refused.value)
