"""Exact-count sampling: the request, its stored spelling, its times and its positions.

Sample ``i`` of ``n`` in ``[a, b)`` is requested at ``a + i * (b - a) / n``, in exact
rationals from the decimal each bound prints as. Positions advance one per sample
and keep the gaps between ranges, so position order is time order.
"""

from __future__ import annotations

from fractions import Fraction

import pytest
from pydantic import ValidationError

from visionset.kernel.adapters._mappers import _video_to_json
from visionset.kernel.domain import (
    MAX_SAMPLE_POSITION,
    MAX_SAMPLE_RANGES,
    CountedRange,
    SampleRange,
    TimeRange,
    VideoMetadata,
    VideoProvenance,
    counted_selection,
    video_sampling,
)
from visionset.kernel.errors import VideoImportTooLarge
from visionset.kernel.services.video_import_service import (
    MAX_IMPORT_FRAMES,
    selection_frames,
    video_cut,
)

METADATA = VideoMetadata(width=64, height=48, fps=25.0, duration_seconds=47.68, codec="avc")


def _c(start: float, end: float | None, count: int) -> CountedRange:
    return CountedRange(start_seconds=start, end_seconds=end, count=count)


def _cut(*counts: CountedRange, metadata: VideoMetadata = METADATA) -> VideoProvenance:
    return video_cut(metadata, counts=counts)


# --- the request ----------------------------------------------------------------


@pytest.mark.parametrize("count", [0, -1, 2.5, 2.0, True, "3"])
def test_a_count_is_a_positive_integer(count: object) -> None:
    with pytest.raises(ValidationError):
        CountedRange(count=count)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("start", "end"),
    [(2.0, 1.0), (1.0, 1.0), (-1.0, 2.0), (float("nan"), 2.0), (0.0, float("inf"))],
    ids=["reversed", "empty", "negative", "nan", "infinite"],
)
def test_a_counted_range_has_finite_ordered_bounds(start: float, end: float) -> None:
    with pytest.raises(ValidationError):
        _c(start, end, 3)


def test_ranges_are_stored_in_time_order_with_their_own_counts() -> None:
    assert counted_selection([_c(30, 40, 5), _c(0, 20, 20)], duration_seconds=47.68) == (
        (TimeRange(start_seconds=0, end_seconds=20), TimeRange(start_seconds=30, end_seconds=40)),
        (20, 5),
    )


def test_adjacent_ranges_are_disjoint_and_kept_apart() -> None:
    ranges, counts = counted_selection([_c(0, 20, 4), _c(20, 30, 2)], duration_seconds=47.68)
    assert len(ranges) == 2
    assert counts == (4, 2)


def test_overlapping_counted_ranges_are_refused_never_merged() -> None:
    with pytest.raises(ValueError, match="overlap"):
        counted_selection([_c(0, 20, 4), _c(19.5, 30, 2)], duration_seconds=47.68)


@pytest.mark.parametrize(
    ("start", "end"),
    [(47.68, None), (50.0, 60.0), (40.0, 48.0)],
    ids=["starts-at-the-end", "starts-past-the-end", "ends-past-the-end"],
)
def test_a_range_outside_the_clip_is_refused_never_clamped(start: float, end: float | None) -> None:
    with pytest.raises(ValueError, match="clip's end"):
        counted_selection([_c(start, end, 2)], duration_seconds=47.68)


def test_the_whole_clip_has_one_spelling() -> None:
    assert counted_selection([_c(0, None, 9)], duration_seconds=47.68) == ((), (9,))
    assert counted_selection([_c(0, 47.68, 9)], duration_seconds=47.68) == ((), (9,))
    assert _cut(_c(0, None, 9)).position_bounds() == ((0, 9),)


def test_an_empty_request_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one"):
        counted_selection([], duration_seconds=47.68)


# --- times and positions ----------------------------------------------------------


def test_twenty_and_five_are_exactly_twenty_five_samples_with_a_gap_in_their_positions() -> None:
    cut = _cut(_c(0, 20, 20), _c(30, 40, 5))

    assert cut.frame_count == 25
    assert cut.position_bounds() == ((0, 20), (30, 35))
    assert cut.sample_times()[18:] == (
        (18, Fraction(18)),
        (19, Fraction(19)),
        (30, Fraction(30)),
        (31, Fraction(32)),
        (32, Fraction(34)),
        (33, Fraction(36)),
        (34, Fraction(38)),
    )
    assert [cut.requested_timestamp(p) for p in (19, 30, 34)] == [19.0, 30.0, 38.0]
    assert not cut.selects(20) and not cut.selects(35) and cut.selects(34)


def test_fractional_bounds_are_sampled_in_exact_rationals_with_the_end_excluded() -> None:
    cut = _cut(_c(0.1, 7.3, 7))
    times = [at for _, at in cut.sample_times()]

    step = (Fraction("7.3") - Fraction("0.1")) / 7
    assert times == [Fraction("0.1") + i * step for i in range(7)]
    assert times[-1] < Fraction("7.3")
    assert cut.requested_timestamp(cut.position_bounds()[0][0] + 6) == float(times[6])


def test_positions_follow_time_and_adjacent_ranges_number_contiguously() -> None:
    cut = _cut(_c(1.0, 2.0, 3), _c(2.0, 2.5, 4), _c(10.0, 13.0, 2))
    samples = cut.sample_times()
    positions = [position for position, _ in samples]

    assert positions == sorted(positions)
    assert [at for _, at in samples] == sorted(at for _, at in samples)
    (_, first_end), (second_start, _), _ = cut.position_bounds()
    assert second_start == first_end


def test_a_request_too_sparse_to_number_is_refused() -> None:
    cut = _cut(_c(0, 1e-12, 1000), _c(40, 41, 1))
    assert cut.position_bounds()[-1][0] > MAX_SAMPLE_POSITION
    with pytest.raises(ValueError, match="too far apart"):
        selection_frames(cut)


def test_counts_past_the_import_bound_are_refused_before_anything_is_decoded() -> None:
    with pytest.raises(VideoImportTooLarge, match="lower the counts"):
        selection_frames(_cut(_c(0, 20, MAX_IMPORT_FRAMES), _c(30, 40, 1)))


# --- the stored cut ---------------------------------------------------------------


def test_a_rate_and_counts_are_mutually_exclusive() -> None:
    with pytest.raises(ValueError, match="extraction rate"):
        video_cut(METADATA, extraction_fps=2.0, counts=[_c(0, 1, 2)])
    with pytest.raises(ValueError, match="ranges"):
        video_cut(
            METADATA, ranges=[TimeRange(start_seconds=0, end_seconds=1)], counts=[_c(0, 1, 2)]
        )
    with pytest.raises(ValidationError):
        VideoProvenance(metadata=METADATA, extraction_fps=1.0, sample_counts=(3,))
    with pytest.raises(ValidationError):
        VideoProvenance(metadata=METADATA, extraction_fps=None)


@pytest.mark.parametrize(
    ("ranges", "counts"),
    [
        (
            (
                TimeRange(start_seconds=30, end_seconds=40),
                TimeRange(start_seconds=0, end_seconds=20),
            ),
            (5, 20),
        ),
        ((TimeRange(start_seconds=0, end_seconds=47.68),), (5,)),
        ((TimeRange(start_seconds=0, end_seconds=20),), (5, 6)),
    ],
    ids=["unsorted", "whole-clip-as-a-range", "count-per-range-mismatch"],
)
def test_a_counted_cut_is_only_stored_in_its_one_spelling(
    ranges: tuple[TimeRange, ...], counts: tuple[int, ...]
) -> None:
    with pytest.raises(ValidationError):
        VideoProvenance(metadata=METADATA, extraction_fps=None, ranges=ranges, sample_counts=counts)


def test_a_counted_cut_round_trips_through_its_stored_blob() -> None:
    cut = video_cut(
        METADATA,
        counts=[_c(0, 20, 20), _c(30, 40, 5)],
        policy_version=1,
        materializer="decoder/1;q=1",
    )
    blob = _video_to_json(cut)

    assert blob is not None
    assert blob["sample_counts"] == [20, 5]
    assert blob["extraction_fps"] is None
    assert VideoProvenance.model_validate(blob) == cut


def test_a_rate_cut_stores_the_blob_it_always_did() -> None:
    cut = video_cut(METADATA, extraction_fps=2.0, policy_version=1)
    blob = _video_to_json(cut)

    assert blob is not None
    assert "sample_counts" not in blob
    legacy = {"metadata": METADATA.model_dump(mode="json"), "extraction_fps": 2.0}
    loaded = VideoProvenance.model_validate(legacy)
    assert not loaded.counted
    assert loaded.requested_timestamp(3) == 3 / 2.0
    assert loaded.position_bounds() == ((0, 96),)


@pytest.mark.parametrize("end", [None, 60.0], ids=["open-ended", "explicit-end"])
def test_a_rate_range_starting_past_the_clip_is_refused_with_or_without_an_end(
    end: float | None,
) -> None:
    sampling = video_sampling(
        [
            SampleRange(start_seconds=2.0, end_seconds=4.0),
            SampleRange(start_seconds=50.0, end_seconds=end),
        ],
        extraction_fps=1.0,
    )
    with pytest.raises(ValueError, match="entirely outside the clip"):
        sampling.time_ranges(duration_seconds=47.68)


def test_a_rate_range_ending_past_the_clip_is_closed_and_left_to_clamp() -> None:
    sampling = video_sampling([SampleRange(start_seconds=40.0, end_seconds=60.0)])
    assert sampling.time_ranges(duration_seconds=47.68) == (
        TimeRange(start_seconds=40.0, end_seconds=60.0),
    )


def test_more_ranges_than_the_bound_are_refused_in_either_mode() -> None:
    many = [SampleRange(start_seconds=i, end_seconds=i + 0.5) for i in range(MAX_SAMPLE_RANGES + 1)]
    with pytest.raises(ValueError, match="ranges is more than"):
        video_sampling(many)
    counted = [_c(i * 0.04, i * 0.04 + 0.02, 1) for i in range(MAX_SAMPLE_RANGES + 1)]
    with pytest.raises(ValueError, match="ranges is more than"):
        counted_selection(counted, duration_seconds=47.68)
    assert len(counted_selection(counted[:-1], duration_seconds=47.68)[1]) == MAX_SAMPLE_RANGES


@pytest.mark.parametrize(
    ("bounds", "message"),
    [
        ({"extraction_fps": 0}, "extraction rate"),
        ({"extraction_fps": -2.0}, "extraction rate"),
        ({"extraction_fps": float("nan")}, "extraction rate"),
        ({"extraction_fps": float("inf")}, "extraction rate"),
        ({"sample_count": 0}, "sample count"),
        ({"start_seconds": -0.5}, "start time"),
        ({"end_seconds": 0}, "end time"),
        ({"end_seconds": -1}, "end time"),
    ],
)
def test_a_bound_every_surface_refuses_is_refused_by_the_kernel(
    bounds: dict[str, float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        video_sampling(**bounds)  # type: ignore[arg-type]


def test_a_position_is_found_in_its_range_and_nowhere_else() -> None:
    cut = _cut(*(_c(i * 0.04, i * 0.04 + 0.02, 2) for i in range(MAX_SAMPLE_RANGES)))
    bounds = cut.position_bounds()
    held = {p for start, end in bounds for p in range(start, end)}

    assert len(held) == 2 * MAX_SAMPLE_RANGES
    for position in range(bounds[-1][1] + 2):
        assert cut.selects(position) == (position in held)
    last = bounds[-1][0] + 1
    assert cut.requested_timestamp(last) == pytest.approx((MAX_SAMPLE_RANGES - 1) * 0.04 + 0.01)
    with pytest.raises(ValueError, match="not a sample"):
        cut.requested_timestamp(bounds[0][1])


def test_a_copied_cut_never_keeps_the_layout_of_the_one_it_was_copied_from() -> None:
    cut = _cut(_c(0, 20, 20))
    assert cut.position_bounds() == ((0, 20),)
    changed = cut.model_copy(update={"sample_counts": (10,)})
    assert changed.position_bounds() == ((0, 10),)
    assert cut == _cut(_c(0, 20, 20))
