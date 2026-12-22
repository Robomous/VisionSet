"""A sequence request is a bounded, ordered run of one source's frames, seeded on its own frames."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from visionset.kernel import (
    InvalidSequenceRequest,
    PromptPointOutOfBounds,
    SequenceAnswerMisaligned,
    SequenceLimitExceeded,
)
from visionset.kernel.domain import (
    BboxGeometry,
    FrameOccurrence,
    MaskGeometry,
    OccurrencePrediction,
    PredictedRegion,
    PropagatedRegion,
    SequenceFrame,
    SequenceLimits,
    SequenceRequest,
    SequenceSeed,
)
from visionset.kernel.domain.rle import encode_counts

SOURCE = uuid4()
WIDTH, HEIGHT = 8, 4


def frame(position: int, *, source_id: UUID = SOURCE) -> SequenceFrame:
    return SequenceFrame(
        occurrence=FrameOccurrence(
            source_id=source_id, position=position, timestamp=None, asset_id=uuid4()
        ),
        content=b"\x89PNG",
        media_type="image/png",
        width=WIDTH,
        height=HEIGHT,
    )


def seed(on: SequenceFrame, *, object_id: UUID | None = None, geometry=None) -> SequenceSeed:
    return SequenceSeed(
        object_id=object_id or uuid4(),
        occurrence_id=on.occurrence.id,
        label="car",
        geometry=geometry or BboxGeometry(x=1, y=1, width=2, height=2),
    )


def test_an_ordered_seeded_run_is_accepted() -> None:
    frames = (frame(0), frame(3), frame(4))
    mask = MaskGeometry(size=(HEIGHT, WIDTH), counts=encode_counts([WIDTH * HEIGHT]))
    first, second = seed(frames[0]), seed(frames[2], geometry=mask)
    request = SequenceRequest(frames=frames, seeds=(first, second))
    assert request.object_ids == {first.object_id, second.object_id}


def test_one_object_may_be_seeded_on_several_frames() -> None:
    frames = (frame(0), frame(1))
    object_id = uuid4()
    SequenceRequest(
        frames=frames,
        seeds=(seed(frames[0], object_id=object_id), seed(frames[1], object_id=object_id)),
    )


@pytest.mark.parametrize("which", ["frames", "seeds"])
def test_an_empty_request_is_refused(which: str) -> None:
    frames = (frame(0),)
    seeds = (seed(frames[0]),)
    with pytest.raises(InvalidSequenceRequest, match="at least one"):
        SequenceRequest(
            frames=() if which == "frames" else frames, seeds=() if which == "seeds" else seeds
        )


@pytest.mark.parametrize("positions", [(2, 1), (1, 1), (0, 2, 2)])
def test_frames_out_of_order_or_repeated_are_refused(positions: tuple[int, ...]) -> None:
    frames = tuple(frame(p) for p in positions)
    with pytest.raises(InvalidSequenceRequest, match="strictly increasing"):
        SequenceRequest(frames=frames, seeds=(seed(frames[0]),))


def test_frames_from_two_sources_are_refused() -> None:
    frames = (frame(0), frame(1, source_id=uuid4()))
    with pytest.raises(InvalidSequenceRequest, match="one source"):
        SequenceRequest(frames=frames, seeds=(seed(frames[0]),))


def test_a_seed_off_the_sequence_is_refused() -> None:
    frames = (frame(0), frame(1))
    with pytest.raises(InvalidSequenceRequest, match="not a frame of this request"):
        SequenceRequest(frames=frames, seeds=(seed(frame(2)),))


def test_an_object_seeded_twice_on_one_frame_is_refused() -> None:
    frames = (frame(0),)
    object_id = uuid4()
    with pytest.raises(InvalidSequenceRequest, match="seeded twice"):
        SequenceRequest(
            frames=frames,
            seeds=(seed(frames[0], object_id=object_id), seed(frames[0], object_id=object_id)),
        )


def test_a_seed_box_past_its_frame_is_refused() -> None:
    frames = (frame(0),)
    box = BboxGeometry(x=WIDTH - 1, y=0, width=2, height=1)
    with pytest.raises(PromptPointOutOfBounds, match="is not on its frame"):
        SequenceRequest(frames=frames, seeds=(seed(frames[0], geometry=box),))


def test_a_seed_box_touching_the_far_edge_is_on_the_frame() -> None:
    frames = (frame(0),)
    box = BboxGeometry(x=0, y=0, width=WIDTH, height=HEIGHT)
    SequenceRequest(frames=frames, seeds=(seed(frames[0], geometry=box),))


def test_a_seed_mask_of_another_size_is_refused() -> None:
    frames = (frame(0),)
    mask = MaskGeometry(size=(WIDTH, HEIGHT), counts=encode_counts([WIDTH * HEIGHT]))
    with pytest.raises(PromptPointOutOfBounds, match="its frame is"):
        SequenceRequest(frames=frames, seeds=(seed(frames[0], geometry=mask),))


def test_more_frames_than_the_limit_is_refused() -> None:
    frames = tuple(frame(p) for p in range(3))
    with pytest.raises(SequenceLimitExceeded, match="3 frames"):
        SequenceRequest(
            frames=frames, seeds=(seed(frames[0]),), limits=SequenceLimits(max_frames=2)
        )


def test_more_seeds_than_the_limit_is_refused() -> None:
    frames = (frame(0),)
    with pytest.raises(SequenceLimitExceeded, match="2 seeds"):
        SequenceRequest(
            frames=frames,
            seeds=(seed(frames[0]), seed(frames[0])),
            limits=SequenceLimits(max_seeds=1),
        )


def test_limits_cannot_be_raised_past_the_builds_own() -> None:
    with pytest.raises(ValueError):
        SequenceLimits(max_frames=10_000)


def test_an_answer_names_each_object_at_most_once() -> None:
    object_id = uuid4()
    region = PropagatedRegion(
        object_id=object_id,
        region=PredictedRegion(
            label="car", confidence=0.9, geometry=BboxGeometry(x=0, y=0, width=1, height=1)
        ),
    )
    with pytest.raises(SequenceAnswerMisaligned):
        OccurrencePrediction(
            occurrence_id=uuid4(), asset_id=uuid4(), model_ref="m", regions=(region, region)
        )


def test_one_occurrence_id_at_two_positions_is_refused() -> None:
    first = frame(0)
    second = first.model_copy(
        update={"occurrence": first.occurrence.model_copy(update={"position": 1})}
    )
    with pytest.raises(InvalidSequenceRequest, match="twice"):
        SequenceRequest(frames=(first, second), seeds=(seed(first),))
