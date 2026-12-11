"""Interpolation between keyframes: the pure rule, its timing policy and its refusals."""

from __future__ import annotations

from uuid import uuid4

import pytest

from visionset.kernel import KeyframesNotInterpolable
from visionset.kernel.domain import (
    BboxGeometry,
    FrameOccurrence,
    GeometryType,
    InterpolationOrigin,
    InterpolationProposal,
    InterpolationTiming,
    Keyframe,
    KeypointsGeometry,
    MaskGeometry,
    ObbGeometry,
    PolygonGeometry,
    VertexVisibility,
    interpolate_geometry,
    interpolation_fraction,
    interpolation_proposal_id,
    interpolation_proposal_matches,
    interpolation_timing,
    require_interpolable,
)

SOURCE = uuid4()
BOX_A = BboxGeometry(x=0.0, y=0.0, width=4.0, height=2.0)
BOX_B = BboxGeometry(x=8.0, y=4.0, width=8.0, height=6.0)


def _at(position: int, timestamp: float | None) -> FrameOccurrence:
    return FrameOccurrence(
        source_id=SOURCE, position=position, timestamp=timestamp, asset_id=uuid4()
    )


def test_a_box_moves_linearly_in_every_coordinate() -> None:
    assert interpolate_geometry(BOX_A, BOX_B, 0.25) == BboxGeometry(
        x=2.0, y=1.0, width=5.0, height=3.0
    )


def test_keypoints_move_point_by_point_and_keep_their_visibility() -> None:
    visibility = (VertexVisibility.VISIBLE, VertexVisibility.OCCLUDED)
    start = KeypointsGeometry(points=[(0.0, 0.0), (10.0, 10.0)], visibility=visibility)
    end = KeypointsGeometry(points=[(4.0, 8.0), (10.0, 0.0)], visibility=visibility)
    assert interpolate_geometry(start, end, 0.5) == KeypointsGeometry(
        points=[(2.0, 4.0), (10.0, 5.0)], visibility=visibility
    )


def test_the_same_inputs_give_the_same_geometry() -> None:
    assert interpolate_geometry(BOX_A, BOX_B, 1 / 3) == interpolate_geometry(BOX_A, BOX_B, 1 / 3)


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (BOX_A, KeypointsGeometry(points=[(1.0, 1.0)])),
        (BOX_A, ObbGeometry(cx=4.0, cy=4.0, width=2.0, height=2.0, angle=0.0)),
        (
            PolygonGeometry(points=[(0.0, 0.0), (4.0, 0.0), (4.0, 4.0)]),
            PolygonGeometry(points=[(1.0, 0.0), (5.0, 0.0), (5.0, 4.0)]),
        ),
        (MaskGeometry(size=(2, 2), counts="04"), MaskGeometry(size=(2, 2), counts="04")),
        (
            KeypointsGeometry(points=[(1.0, 1.0)]),
            KeypointsGeometry(points=[(1.0, 1.0), (2.0, 2.0)]),
        ),
        (
            KeypointsGeometry(points=[(1.0, 1.0)], visibility=(VertexVisibility.VISIBLE,)),
            KeypointsGeometry(points=[(2.0, 2.0)], visibility=(VertexVisibility.UNLABELED,)),
        ),
        (
            KeypointsGeometry(points=[(1.0, 1.0)]),
            KeypointsGeometry(points=[(2.0, 2.0)], visibility=(VertexVisibility.VISIBLE,)),
        ),
    ],
    ids=[
        "box-to-keypoints",
        "box-to-rotated-box",
        "polygon",
        "mask",
        "keypoint-count",
        "keypoint-visibility",
        "keypoint-visibility-unknown",
    ],
)
def test_geometry_with_no_linear_correspondence_is_refused(start: object, end: object) -> None:
    with pytest.raises(KeyframesNotInterpolable):
        require_interpolable(start, end)  # type: ignore[arg-type]
    with pytest.raises(KeyframesNotInterpolable):
        interpolate_geometry(start, end, 0.5)  # type: ignore[arg-type]


def test_rising_timestamps_are_read_as_time_even_when_the_steps_vary() -> None:
    span = [_at(0, 0.0), _at(1, 0.1), _at(2, 0.3), _at(3, 2.0)]
    timing = interpolation_timing(span)
    assert timing is InterpolationTiming.TIMESTAMP
    assert interpolation_fraction(span[0], span[-1], span[2], timing) == pytest.approx(0.15)


@pytest.mark.parametrize(
    "stamps",
    [(0.0, None, 2.0), (0.0, 1.5, 1.0), (0.0, 0.0, 1.0), (None, None, None)],
    ids=["one-missing", "falling", "repeated", "none"],
)
def test_without_rising_timestamps_the_position_is_read(
    stamps: tuple[float | None, ...],
) -> None:
    span = [_at(position * 2, stamp) for position, stamp in enumerate(stamps)]
    timing = interpolation_timing(span)
    assert timing is InterpolationTiming.POSITION
    assert interpolation_fraction(span[0], span[-1], span[1], timing) == 0.5


def test_a_gap_widens_the_distance_without_adding_a_frame() -> None:
    span = [_at(0, None), _at(1, None), _at(9, None), _at(10, None)]
    timing = interpolation_timing(span)
    assert [interpolation_fraction(span[0], span[-1], one, timing) for one in span[1:-1]] == [
        0.1,
        0.9,
    ]


def _keyframe(position: int) -> Keyframe:
    return Keyframe(
        source_id=SOURCE,
        occurrence_id=uuid4(),
        position=position,
        asset_id=uuid4(),
        annotation_id=uuid4(),
        label_class="car",
        geometry_type=GeometryType.BBOX,
        revision="0" * 64,
    )


def test_a_proposal_matches_only_unchanged_and_against_its_origin() -> None:
    origin = InterpolationOrigin(
        job_id=uuid4(),
        source_id=SOURCE,
        schema_version=1,
        label_class="car",
        start=_keyframe(0),
        end=_keyframe(4),
        timing=InterpolationTiming.POSITION,
    )
    content = {
        "occurrence_id": uuid4(),
        "position": 2,
        "asset_id": uuid4(),
        "content_hash": "ab" * 32,
        "fraction": 0.5,
        "geometry": interpolate_geometry(BOX_A, BOX_B, 0.5),
        "attributes": {"occluded": False},
    }
    proposal = InterpolationProposal(
        id=interpolation_proposal_id(origin, **content),  # type: ignore[arg-type]
        **content,  # type: ignore[arg-type]
    )
    assert interpolation_proposal_matches(origin, proposal)
    moved = proposal.model_copy(update={"geometry": BOX_A})
    assert not interpolation_proposal_matches(origin, moved)
    other = origin.model_copy(update={"timing": InterpolationTiming.TIMESTAMP})
    assert not interpolation_proposal_matches(other, proposal)
