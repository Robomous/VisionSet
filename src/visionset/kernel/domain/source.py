# usage: from visionset.kernel.domain import Source, SourceKind, VideoProvenance
"""Where a project's raw data came from, and what we know about it.

A :class:`Source` is the record that some bytes were *offered* to a project. It
is not annotatable and holds no pixels: it names an origin, says when it was
registered, and — for a clip — carries what a client's decoder read off the
container plus the rate the decomposition ran at. Assets are what an ingest or a
video import *materializes*; this is the receipt.

**Decomposition parameters live here, not on the ingest job.** A source can be
ingested more than once, and the promise is that the same source yields the same
assets. That promise only means something if the parameters are part of what
"the same source" *is* — put them on the job and two runs of one source could
legitimately disagree, leaving idempotency with nothing to be measured against.
The consequence is deliberate: one clip registered at 1 fps and again at 5 fps —
or over different clip ranges, or at another scale — is two sources over one
file, not one source with a history.

**Paths are canonicalized once**, by :func:`canonical_path`, so ``./data`` and
``/abs/data`` are one source rather than two. See that function for what
canonicalization does and does not promise.
"""

from __future__ import annotations

import bisect
import itertools
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from fractions import Fraction
from functools import cached_property
from pathlib import Path, PurePath
from typing import Annotated, Any, Final, Self
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from visionset.kernel.domain.calibration import Calibration, ScanFrame
from visionset.kernel.domain.media import VideoMetadata
from visionset.kernel.errors import WorkspaceCorrupt


class SourceKind(StrEnum):
    """The shapes of raw input VisionSet accepts.

    An enum, where ``DatasetChange.operation`` and ``VideoMetadata.codec`` are
    plain ``str``. That doctrine turns on one question — *can something outside
    this build write the value?* A change-log entry outlives the release that
    wrote it and a codec name is whatever the decoder that read it decides to
    call it, so both have to stay readable when they name something this build
    never heard of.

    Neither applies here. ``SourceService`` and ``VideoImportService`` are the
    only two doors to a ``Source``, so no foreign writer exists;
    the kernel **branches** on this value, in the invariant tying
    :attr:`Source.video` to
    :attr:`SourceKind.VIDEO`, and a branch on a magic string is the shape this
    codebase replaces with a table; and the set grows by a deliberate kernel
    change with a service method behind it. That is ``ImageFormat`` /
    ``BatchState`` / ``IngestState`` territory, and it costs persistence nothing
    — a ``StrEnum`` member *is* a ``str``.
    """

    IMAGE_DIRECTORY = "image_directory"
    VIDEO = "video"
    #: A directory of PCD and PLY scans, each one a ``point_cloud`` asset.
    POINT_CLOUD_DIRECTORY = "point_cloud_directory"
    #: Stills an imported dataset orders itself, such as one OpenLane segment.
    IMAGE_SEQUENCE = "image_sequence"
    #: Scans an imported dataset orders itself, such as one nuScenes scene.
    POINT_CLOUD_SEQUENCE = "point_cloud_sequence"


#: The kinds whose locator is a directory this process opens and reads.
DIRECTORY_KINDS: frozenset[SourceKind] = frozenset(
    {SourceKind.IMAGE_DIRECTORY, SourceKind.POINT_CLOUD_DIRECTORY}
)

#: The kinds whose assets are point-cloud scans, which carry no camera calibration.
SCAN_KINDS: frozenset[SourceKind] = frozenset(
    {SourceKind.POINT_CLOUD_DIRECTORY, SourceKind.POINT_CLOUD_SEQUENCE}
)

#: The kinds whose frame occurrences are ordered, so a track may observe them.
SEQUENCE_KINDS: frozenset[SourceKind] = frozenset(
    {SourceKind.VIDEO, SourceKind.IMAGE_SEQUENCE, SourceKind.POINT_CLOUD_SEQUENCE}
)

#: The sequence kinds only an import writes, together with their occurrences.
IMPORTED_SEQUENCE_KINDS: frozenset[SourceKind] = frozenset(
    {SourceKind.IMAGE_SEQUENCE, SourceKind.POINT_CLOUD_SEQUENCE}
)


def canonical_path(path: Path) -> str:
    """The one spelling of an origin, so two names for it are one source.

    ``resolve()`` makes the path absolute and follows symlinks, which is what
    makes ``./data``, ``../project/data`` and ``/abs/data`` agree. Two things it
    deliberately does not do:

    - **It does not normalize case.** On a case-insensitive filesystem — macOS by
      default, Windows always — ``/Data`` and ``/data`` are one directory and
      would register as two sources. Lower-casing here would be wrong on Linux,
      where they are genuinely two.
    - **It does not look at the content.** Two hard links to one inode read as two
      origins. What the bytes *are* is asked at ingest, where the answer is a
      content hash.

    Raises:
        FileNotFoundError: nothing exists at that path. An origin that is not
            there is a provenance nobody can ever check.
    """
    return str(path.resolve(strict=True))


class TimeRange(BaseModel):
    """One half-open stretch of a clip: ``start_seconds <= t < end_seconds``.

    Half-open on the extraction grid: the grid point at ``start_seconds`` is
    inside, the one at ``end_seconds`` is not, so two ranges meeting at a
    boundary share no frame and ``ceil(end*fps) - ceil(start*fps)`` counts
    exactly what extraction emits.

    ``allow_inf_nan=False`` for ``VideoMetadata``'s reason: an infinite bound
    satisfies every comparison this model makes and blows up in the arithmetic
    downstream of it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    start_seconds: float = Field(ge=0)
    end_seconds: float

    @model_validator(mode="after")
    def _end_is_after_start(self) -> TimeRange:
        if self.end_seconds <= self.start_seconds:
            raise ValueError(
                f"a range must end after it starts, got [{self.start_seconds}, {self.end_seconds})"
            )
        return self


def canonical_ranges(
    ranges: Iterable[TimeRange], *, duration_seconds: float
) -> tuple[TimeRange, ...]:
    """The one spelling of a range selection, so identity can compare it.

    Clamps to ``[0, duration_seconds]``, drops what the clamp emptied, sorts by
    start, and merges overlapping and adjacent ranges — "0-3 plus 2-5" and
    "0-5" are the same selection. A selection covering the whole clip
    canonicalizes to the **empty** tuple, so "whole clip" has exactly one
    identity spelling: the one a caller who selected nothing already has.
    """
    clamped = sorted(
        (range_.start_seconds, min(range_.end_seconds, duration_seconds))
        for range_ in ranges
        if range_.start_seconds < duration_seconds
    )
    merged: list[tuple[float, float]] = []
    for start, end in clamped:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    if merged == [(0.0, duration_seconds)]:
        return ()
    return tuple(TimeRange(start_seconds=start, end_seconds=end) for start, end in merged)


def grid_bounds(ranges: Iterable[TimeRange], *, fps: float) -> tuple[tuple[int, int], ...]:
    """Each range as ``[a, b)`` in grid indices: ``ceil(start*fps), ceil(end*fps)``.

    The same numbers build the extraction filter and the expected count, which
    is what keeps the estimate and the emitted frames from disagreeing.
    """
    return tuple(
        (math.ceil(range_.start_seconds * fps), math.ceil(range_.end_seconds * fps))
        for range_ in ranges
    )


def expected_frames(ranges: Iterable[TimeRange], *, duration_seconds: float, fps: float) -> int:
    """How many grid points the selection holds — exactly what extraction emits.

    Per range ``ceil(end*fps) - ceil(start*fps)``; an empty selection is the
    whole clip, ``ceil(duration*fps)``. The grid includes t = 0, which is what
    the earlier ``floor`` spelling missed by one on every fractional product.
    The ingest screen mirrors this function; the two must stay one formula.
    """
    bounds = grid_bounds(ranges, fps=fps)
    if not bounds:
        return math.ceil(duration_seconds * fps)
    return sum(b - a for a, b in bounds)


MAX_SAMPLE_RANGES: Final = 1000
"""The most ranges one clip ingest may name, refused before any session or decode."""

MAX_SAMPLE_POSITION: Final = 2**53 - 1
"""The largest position an exact-count selection may number a sample at.

Positions travel as JSON numbers, and every client reads them as doubles."""


def exact_seconds(seconds: float) -> Fraction:
    """A time as the decimal its float prints as, so sample arithmetic is exact and repeatable."""
    return Fraction(repr(seconds))


class CountedRange(BaseModel):
    """``count`` samples drawn uniformly from ``[start_seconds, end_seconds)``.

    ``end_seconds`` left out means the clip's own end, so a whole clip is
    ``CountedRange(count=n)``. Sample ``i`` is requested at
    ``start + i * (end - start) / count``, computed in exact rationals from the
    decimal each bound prints as; the end itself is never requested.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    start_seconds: float = Field(default=0.0, ge=0)
    end_seconds: float | None = None
    count: StrictInt = Field(ge=1)

    @model_validator(mode="after")
    def _end_is_after_start(self) -> CountedRange:
        if self.end_seconds is not None and self.end_seconds <= self.start_seconds:
            raise ValueError(
                f"a range must end after it starts, got [{self.start_seconds}, {self.end_seconds})"
            )
        return self


@dataclass(frozen=True)
class CountSpan:
    """One counted range laid out: its first position, sample count, first time and spacing."""

    first_position: int
    count: int
    start: Fraction
    step: Fraction

    def time(self, index: int) -> Fraction:
        return self.start + index * self.step


def counted_selection(
    counts: Iterable[CountedRange], *, duration_seconds: float
) -> tuple[tuple[TimeRange, ...], tuple[int, ...]]:
    """The stored spelling of an exact-count request: its ranges and their counts, in time order.

    Nothing is clamped or merged, because either would change the samples asked
    for. A range starting at or past the clip's end, ending past it, or overlapping
    another is refused; adjacent ranges are disjoint and allowed. One range over
    the whole clip is stored as no range at all, the whole-clip spelling
    ``canonical_ranges`` uses.

    Raises:
        ValueError: no range, more than ``MAX_SAMPLE_RANGES``, or a range outside
            the clip or overlapping another.
    """
    resolved = sorted(
        (
            counted.start_seconds,
            duration_seconds if counted.end_seconds is None else counted.end_seconds,
            counted.count,
        )
        for counted in counts
    )
    if not resolved:
        raise ValueError("an exact-count selection needs at least one count")
    _refuse_too_many(len(resolved))
    for start, end, _ in resolved:
        if start >= duration_seconds:
            raise ValueError(
                f"the range [{start}, {end}) starts at or past the clip's end ({duration_seconds}s)"
            )
        if end > duration_seconds:
            raise ValueError(
                f"the range [{start}, {end}) ends past the clip's end ({duration_seconds}s)"
            )
    for (start, end, _), (next_start, next_end, _) in itertools.pairwise(resolved):
        if next_start < end:
            raise ValueError(
                f"the counted ranges [{start}, {end}) and [{next_start}, {next_end}) overlap;"
                " each count needs a range of its own"
            )
    if len(resolved) == 1 and resolved[0][:2] == (0.0, duration_seconds):
        return (), (resolved[0][2],)
    return (
        tuple(TimeRange(start_seconds=start, end_seconds=end) for start, end, _ in resolved),
        tuple(count for _, _, count in resolved),
    )


def _refuse_bounds(
    extraction_fps: float | None,
    sample_count: int | None,
    start_seconds: float | None,
    end_seconds: float | None,
) -> None:
    if extraction_fps is not None and not (math.isfinite(extraction_fps) and extraction_fps > 0):
        raise ValueError(f"the extraction rate must be a positive number, got {extraction_fps}")
    if sample_count is not None and sample_count < 1:
        raise ValueError(f"a sample count must be at least 1, got {sample_count}")
    if start_seconds is not None and not (math.isfinite(start_seconds) and start_seconds >= 0):
        raise ValueError(f"the start time must be 0 or more seconds, got {start_seconds}")
    if end_seconds is not None and not (math.isfinite(end_seconds) and end_seconds > 0):
        raise ValueError(f"the end time must be a positive number of seconds, got {end_seconds}")


def _refuse_too_many(ranges: int) -> None:
    if ranges > MAX_SAMPLE_RANGES:
        raise ValueError(
            f"{ranges} ranges is more than the {MAX_SAMPLE_RANGES} one clip ingest may name;"
            " merge them or split the clip into separate ingests"
        )


def count_spans(
    ranges: Sequence[TimeRange], counts: Sequence[int], *, duration_seconds: float
) -> tuple[CountSpan, ...]:
    """Each counted range's samples, numbered on a lattice that keeps the gaps between ranges.

    A range's positions advance by one per sample. The first range starts at
    ``ceil(start / step)``, and each later range starts where the one before it
    would have reached by continuing at its own step: so adjacent ranges number
    contiguously, a gap leaves positions unused, and position order is time order.
    """
    bounds = (
        [(exact_seconds(r.start_seconds), exact_seconds(r.end_seconds)) for r in ranges]
        if ranges
        else [(Fraction(0), exact_seconds(duration_seconds))]
    )
    spans: list[CountSpan] = []
    for (start, end), count in zip(bounds, counts, strict=True):
        step = (end - start) / count
        if not spans:
            first = math.ceil(start / step)
        else:
            before = spans[-1]
            first = before.first_position + math.ceil((start - before.start) / before.step)
        spans.append(CountSpan(first_position=first, count=count, start=start, step=step))
    return tuple(spans)


class SampleRange(BaseModel):
    """One stretch of a clip as an ingest request names it, with or without a sample count.

    Without ``count`` the stretch is cut on the extraction-rate grid; with one it
    is a :class:`CountedRange`. A left-out bound is the clip's own start or end.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    start_seconds: float = Field(default=0.0, ge=0)
    end_seconds: float | None = None
    count: StrictInt | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _end_is_after_start(self) -> SampleRange:
        if self.end_seconds is not None and self.end_seconds <= self.start_seconds:
            raise ValueError(
                f"a range must end after it starts, got [{self.start_seconds}, {self.end_seconds})"
            )
        return self


@dataclass(frozen=True)
class VideoSampling:
    """How a clip ingest is cut — a rate over ranges or a window, or exact counts.

    Built by :func:`video_sampling`, which refuses the combinations every
    surface refuses alike; the open ends are closed against the clip once its
    duration is known.
    """

    extraction_fps: float | None = None
    ranges: tuple[SampleRange, ...] = ()
    start_seconds: float | None = None
    end_seconds: float | None = None

    @property
    def counted(self) -> bool:
        return any(r.count is not None for r in self.ranges)

    def time_ranges(self, *, duration_seconds: float) -> tuple[TimeRange, ...]:
        """The rate-mode ranges with open ends closed at the clip's end; empty in count mode.

        An end past the clip is clamped to it later by :func:`canonical_ranges`.

        Raises:
            ValueError: a range starts at or past the clip's end.
        """
        if self.counted:
            return ()
        closed = []
        for r in self.ranges:
            if r.start_seconds >= duration_seconds:
                shown = "end" if r.end_seconds is None else str(r.end_seconds)
                raise ValueError(
                    f"the range [{r.start_seconds}, {shown}) starts at or past the clip's end"
                    f" ({duration_seconds}s); a range entirely outside the clip is refused"
                )
            end = duration_seconds if r.end_seconds is None else r.end_seconds
            closed.append(TimeRange(start_seconds=r.start_seconds, end_seconds=end))
        return tuple(closed)

    def counts(self) -> tuple[CountedRange, ...]:
        return tuple(
            CountedRange(start_seconds=r.start_seconds, end_seconds=r.end_seconds, count=r.count)
            for r in self.ranges
            if r.count is not None
        )


def video_sampling(
    ranges: Sequence[SampleRange] = (),
    *,
    extraction_fps: float | None = None,
    sample_count: int | None = None,
    start_seconds: float | None = None,
    end_seconds: float | None = None,
) -> VideoSampling:
    """A clip ingest's sampling, refused when its parts contradict each other.

    ``sample_count`` is an exact count over the whole clip. Rate mode is
    ``extraction_fps`` with uncounted ranges or a start/end window; count mode
    is ``sample_count`` alone or ranges that each carry a count.

    Raises:
        ValueError: a rate that is not a positive finite number, a whole-clip
            count below one, a window start below zero or a window end that is
            not positive; counted and uncounted ranges mixed; counts combined
            with a rate or a window; a whole-clip count combined with ranges;
            ranges combined with a window; or more than ``MAX_SAMPLE_RANGES``
            ranges.
    """
    _refuse_bounds(extraction_fps, sample_count, start_seconds, end_seconds)
    _refuse_too_many(len(ranges))
    window = start_seconds is not None or end_seconds is not None
    counted = [r.count is not None for r in ranges]
    if any(counted) and not all(counted):
        raise ValueError(
            "every range needs a sample count or none does; mixing counted and"
            " rate-sampled ranges is ambiguous"
        )
    if sample_count is not None:
        if ranges:
            raise ValueError(
                "a whole-clip sample count cannot be combined with ranges; give each range a count"
            )
        ranges = (SampleRange(count=sample_count),)
    if ranges and ranges[0].count is not None:
        if extraction_fps is not None:
            raise ValueError("an extraction rate cannot be combined with sample counts")
        if window:
            raise ValueError(
                "a start or end time cannot be combined with sample counts; give the count a range"
            )
    elif ranges and window:
        raise ValueError("a start or end time cannot be combined with ranges")
    return VideoSampling(
        extraction_fps=extraction_fps,
        ranges=tuple(ranges),
        start_seconds=start_seconds,
        end_seconds=end_seconds,
    )


def scaled_dimension(native: int, percent: int) -> int:
    """One axis after a percent downscale — integer half-up, floored at one.

    Integer arithmetic on purpose: Python ``round`` is half-even and JS
    ``Math.round`` is half-up, and the ingest screen mirrors this formula, so
    the one spelling both sides can share is ``(native * percent + 50) // 100``.
    """
    return max(1, (native * percent + 50) // 100)


class VideoProvenance(BaseModel):
    """What a clip was, and how we chose to cut it.

    :attr:`metadata` is what the client's decoder read off the container, kept
    whole rather than re-spelled field by field: ``fps`` there is the *original*
    rate the file was shot at — ``None`` for a variable-rate clip, which has no
    single one — and re-declaring it beside :attr:`extraction_fps` is how the two
    come to be confused. These numbers
    describe the file; they are not a promise about what a second import of the
    same clip would produce — see :attr:`policy_version` below.

    :attr:`ranges` is the other half of the cut beside :attr:`extraction_fps`:
    which stretches of the clip extraction reads, empty meaning the whole clip.
    Always stored canonical — see :func:`canonical_ranges` — and the validator
    refuses anything else rather than quietly rewriting a frozen value.

    :attr:`scale_percent` is the third cut parameter: the percent of the native
    size frames are stored at, 100 meaning unscaled. Extraction emits every
    frame at :attr:`stored_width` × :attr:`stored_height`; :attr:`metadata`
    keeps the declared native numbers, because what the clip *was* is provenance.

    :attr:`policy_version` and :attr:`materializer` are the other half of the
    record, and they are about the *decomposition* rather than the clip. Frame
    bytes are not reproducible across decoders — two browsers can disagree over
    the same container, let alone two decoders — so rather than promise a
    nobody can keep, a source states which sampling policy was in force and what
    drew the frames. Both default to ``None``, and that is the honest reading of
    a source registered before either field existed: its stored blob carries
    neither key, and defaulting the version to today's ``SAMPLING_POLICY_VERSION``
    would make a legacy row indistinguishable from one this build produced —
    which is the single thing the field exists to tell apart. Whoever stamps a
    decomposition passes the version; nothing infers one.

    :attr:`sample_counts` switches the cut to **exact-count** sampling, and then
    :attr:`extraction_fps` is ``None``: one count per range (one for the whole
    clip when :attr:`ranges` is empty), the ranges stored sorted and disjoint but
    never merged or clamped — see :func:`counted_selection` and
    :class:`CountedRange` for the sampling rule, and :func:`count_spans` for how
    positions are numbered. Empty means the extraction-rate grid, the only cut a
    source stored before exact counts existed.

    Frozen, like every other value in the domain that is a pure function of some
    bytes and a choice.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    metadata: VideoMetadata
    extraction_fps: float | None = Field(gt=0)
    ranges: tuple[TimeRange, ...] = ()
    sample_counts: tuple[Annotated[StrictInt, Field(ge=1)], ...] = ()
    scale_percent: int = Field(default=100, ge=1, le=100)
    policy_version: int | None = Field(default=None, ge=1)
    materializer: str | None = None

    @property
    def counted(self) -> bool:
        """Whether this cut draws exact counts rather than an extraction-rate grid."""
        return bool(self.sample_counts)

    @cached_property
    def _layout(self) -> tuple[tuple[CountSpan, ...], tuple[tuple[int, int], ...], tuple[int, ...]]:
        # Computed once per value: staging asks for it on every frame.
        if self.counted:
            spans = count_spans(
                self.ranges, self.sample_counts, duration_seconds=self.metadata.duration_seconds
            )
            bounds = tuple(
                (span.first_position, span.first_position + span.count) for span in spans
            )
        else:
            fps = self._grid_rate()
            spans = ()
            bounds = grid_bounds(self.ranges, fps=fps) or (
                (0, expected_frames((), duration_seconds=self.metadata.duration_seconds, fps=fps)),
            )
        return spans, bounds, tuple(start for start, _ in bounds)

    def model_copy(self, *, update: Mapping[str, Any] | None = None, deep: bool = False) -> Self:
        copied = super().model_copy(update=update, deep=deep)
        copied.__dict__.pop("_layout", None)
        return copied

    def count_spans(self) -> tuple[CountSpan, ...]:
        """The counted ranges laid out on their positions; empty for a rate cut."""
        return self._layout[0]

    def position_bounds(self) -> tuple[tuple[int, int], ...]:
        """Every position this cut holds, as half-open ``[first, end)`` runs in time order."""
        return self._layout[1]

    @property
    def frame_count(self) -> int:
        """How many frame occurrences the cut holds: the grid points, or the counts' sum."""
        if self.counted:
            return sum(self.sample_counts)
        return expected_frames(
            self.ranges, duration_seconds=self.metadata.duration_seconds, fps=self._grid_rate()
        )

    def sample_times(self) -> tuple[tuple[int, Fraction], ...]:
        """Each position of an exact-count cut and the exact time it requests; empty otherwise."""
        return tuple(
            (span.first_position + index, span.time(index))
            for span in self.count_spans()
            for index in range(span.count)
        )

    def requested_timestamp(self, position: int) -> float:
        """The time a position asks for: ``position / extraction_fps`` on a grid, else its sample.

        A frame's position and this cut fully determine it, so it is never
        stored beside the time of the frame actually drawn.
        """
        if not self.counted:
            return position / self._grid_rate()
        span = self._span_of(position)
        return float(span.time(position - span.first_position))

    def position_rate(self, position: int) -> float:
        """Positions per second around ``position``: the grid rate, or its range's sample rate."""
        if not self.counted:
            return self._grid_rate()
        return float(1 / self._span_of(position).step)

    def selects(self, grid_index: int) -> bool:
        """Whether that position is one this selection holds.

        On a rate cut the convention is the one :func:`grid_bounds` defines and the
        one a client materializes against: ``grid_index / extraction_fps``
        seconds into the clip, whatever the selection starts at. It is **not** a
        position within the selection, so a session cut from 5 s at 1 fps holds
        5, 6, 7 and not 0, 1, 2 — and bounding it by the frame *count* instead,
        which is what :func:`expected_frames` answers, refuses every frame of any
        selection that does not begin at zero. An exact-count cut numbers its
        samples by :func:`count_spans`, which keeps the same property.
        """
        _, bounds, firsts = self._layout
        at = bisect.bisect_right(firsts, grid_index) - 1
        return at >= 0 and grid_index < bounds[at][1]

    def _span_of(self, position: int) -> CountSpan:
        spans, bounds, firsts = self._layout
        at = bisect.bisect_right(firsts, position) - 1
        if at < 0 or position >= bounds[at][1]:
            raise ValueError(f"position {position} is not a sample this cut holds")
        return spans[at]

    def _grid_rate(self) -> float:
        if self.extraction_fps is None:
            raise ValueError("an exact-count cut has no extraction rate")
        return self.extraction_fps

    @property
    def stored_width(self) -> int:
        return scaled_dimension(self.metadata.width, self.scale_percent)

    @property
    def stored_height(self) -> int:
        return scaled_dimension(self.metadata.height, self.scale_percent)

    @model_validator(mode="after")
    def _ranges_are_canonical(self) -> VideoProvenance:
        if self.counted:
            if self.extraction_fps is not None:
                raise ValueError("an exact-count cut has no extraction rate")
            if len(self.sample_counts) != max(1, len(self.ranges)):
                raise ValueError("an exact-count cut holds one count per range")
            requested = (
                [
                    CountedRange(start_seconds=r.start_seconds, end_seconds=r.end_seconds, count=n)
                    for r, n in zip(self.ranges, self.sample_counts, strict=True)
                ]
                if self.ranges
                else [CountedRange(count=self.sample_counts[0])]
            )
            if (self.ranges, self.sample_counts) != counted_selection(
                requested, duration_seconds=self.metadata.duration_seconds
            ):
                raise ValueError("counted ranges must be stored as counted_selection spells them")
            return self
        if self.extraction_fps is None:
            raise ValueError("a cut needs an extraction rate or sample counts")
        if self.ranges != canonical_ranges(
            self.ranges, duration_seconds=self.metadata.duration_seconds
        ):
            raise ValueError("ranges must be canonical; pass them through canonical_ranges")
        return self


class Source(BaseModel):
    """One registered origin of raw data for a project.

    ``validate_assignment`` is on, and this is the only model in the domain that
    turns it on. The reason is the cross-field rule below: a
    ``model_validator(mode="after")`` runs at construction and **not** on
    attribute assignment, so without it ``source.kind = IMAGE_DIRECTORY`` would
    leave a populated :attr:`video` behind and the mapper would write a video
    provenance blob onto an image-directory row. Every other mutable model here
    validates field by field, where assignment is already covered.

    :attr:`locator` identifies an origin; only :attr:`SourceKind.IMAGE_DIRECTORY`
    promises it is a filesystem path this process can open, canonicalized by
    :func:`canonical_path`. Nothing else in the kernel is entitled to assume
    that — a future origin kind can hand back whatever names it, opaque to
    everyone but the code that registered it.

    :attr:`registered_at` is timezone-aware UTC, the convention for every
    timestamp in the domain, and it records the **first** registration:
    re-registering a known origin refreshes what is stored about it, never this.

    :attr:`capture_params` is opaque operator-supplied provenance — lens, rig,
    site, whatever the person running the ingest wants on the record. Nothing in
    the kernel branches on it and nothing validates it, which is exactly why the
    values are ``str``: a typed value would imply someone was checking.

    :attr:`display_name` is what a caller asked this source to be *called*, and
    ``None`` means nobody said. It exists because not every path has a readable
    last segment: an HTTP upload of stills is staged under a
    content-addressed directory, so its basename is a 64-character digest, while
    a CLI directory or a clip carries a name a person chose. Like
    ``capture_params`` it is **not** part of the source's identity — renaming
    must not fork one origin into two — and unlike ``registered_at`` a provided
    value *does* refresh the stored one, because a label is curation, not
    provenance.

    :attr:`calibration` is the camera behind every frame of this origin, or
    ``None`` when nobody stated one. Curation, like ``display_name``, and also
    outside the identity: registering the same directory again neither carries
    nor changes it. ``CalibrationService`` is the one writer.

    :attr:`frame` is the axis convention a point-cloud directory's scans are
    written in, present exactly on a :attr:`SourceKind.POINT_CLOUD_DIRECTORY`.
    A scan has no intrinsics, so such a source never carries a calibration, and
    neither does a :attr:`SourceKind.POINT_CLOUD_SEQUENCE`, which orders scans
    whose frame their directory source declares.
    """

    model_config = ConfigDict(validate_assignment=True)

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    kind: SourceKind
    locator: str
    display_name: str | None = None
    registered_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    capture_params: dict[str, str] = Field(default_factory=dict)
    video: VideoProvenance | None = None
    calibration: Calibration | None = None
    frame: ScanFrame | None = None

    @property
    def name(self) -> str:
        """What to call this source: the stated name, else the locator's last segment.

        The one spelling of the resolution. Both wire projections
        (``server.models.SourceOut`` and ``visionset.wire.source``) publish this
        rather than re-deriving from ``locator`` — two derivations is how the API
        and the CLI would eventually answer differently.
        """
        return self.display_name if self.display_name is not None else PurePath(self.locator).name

    @field_validator("registered_at")
    @classmethod
    def _registered_at_is_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("registered_at must be timezone-aware (UTC)")
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _video_provenance_matches_the_kind(self) -> Source:
        if (self.video is not None) != (self.kind is SourceKind.VIDEO):
            carry = "carry" if self.kind is SourceKind.VIDEO else "not carry"
            raise ValueError(f"a {self.kind.value} source must {carry} video provenance")
        return self

    @model_validator(mode="after")
    def _frame_matches_the_kind(self) -> Source:
        scans = self.kind is SourceKind.POINT_CLOUD_DIRECTORY
        if (self.frame is not None) != scans:
            carry = "declare" if scans else "not declare"
            raise ValueError(f"a {self.kind.value} source must {carry} a scan frame")
        if self.calibration is not None and self.kind in SCAN_KINDS:
            raise ValueError(f"a {self.kind.value} source carries no camera calibration")
        return self

    def require_video(self) -> VideoProvenance:
        """The clip's provenance, or refuse because this is not a clip.

        mypy cannot see the validator above, so ``if source.kind is VIDEO`` never
        narrows ``VideoProvenance | None`` and every caller would grow its own
        ``assert``. One spelling of the rule instead — the reason
        ``ProjectService.require_dataset`` exists in the same shape.

        Raises:
            WorkspaceCorrupt: this source carries no video provenance. For a
                clip that means the invariant failed on disk; for anything else
                it means the caller asked the wrong question of the wrong row.
        """
        if self.video is None:
            raise WorkspaceCorrupt(
                f"source {self.id} is a {self.kind.value} and has no video provenance"
            )
        return self.video

    def require_frame(self) -> ScanFrame:
        """The declared scan frame, or refuse because this is not a point-cloud directory.

        Raises:
            WorkspaceCorrupt: this source declares no frame.
        """
        if self.frame is None:
            raise WorkspaceCorrupt(f"source {self.id} is a {self.kind.value} and declares no frame")
        return self.frame
