"""Server-side video ingest over a fake ``VideoDecoder``: the session lifecycle it drives.

The decoder here draws real JPEGs at the grid points a selection holds, so every
check ``VideoImportService`` makes on a browser's frames runs on these too. What
is under test is the use case's own promise: refuse before writing anything when
the decoder or the file is unusable, commit a complete batch otherwise, and abort
the session on any failure or cancellation so nothing staged reaches the project.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.video_decoder import IDENTITY, METADATA, FakeDecoder

from visionset.kernel.domain import (
    MAX_SAMPLE_RANGES,
    CountedRange,
    SampleRange,
    TimeRange,
    VideoImportState,
    video_sampling,
)
from visionset.kernel.errors import (
    FrameTimestampOffGrid,
    InvalidName,
    VideoDecodeFailed,
    VideoDecoderUnavailable,
    VideoImportTooLarge,
    VideoNotDecodable,
)
from visionset.kernel.ports import (
    VideoDecoder,
    names_a_protocol,
    video_decoder,
)
from visionset.kernel.services import (
    BatchService,
    ProjectService,
    VideoIngestService,
    WorkspaceService,
)
from visionset.kernel.services.video_import_service import MAX_IMPORT_FRAMES


class Fixture:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        self.project = ProjectService(self.workspace).create("clips")
        self.clip = tmp_path / "drive.mp4"
        self.clip.write_bytes(b"not read by the fake")

    def service(self, decoder: VideoDecoder) -> VideoIngestService:
        return VideoIngestService(self.workspace, decoder)

    def sessions(self) -> list[UUID]:
        with self.workspace.unit_of_work() as uow:
            return [session.id for session in uow.video_imports.list(self.project.id)]

    def sources(self) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.sources.list(self.project.id))

    def batches(self) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.batches.list(self.project.id))

    def assets(self) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.assets.list(self.project.id))

    def staged(self, import_id: UUID) -> int:
        with self.workspace.unit_of_work() as uow:
            return len(uow.video_import_frames.list(import_id))

    def state(self, import_id: UUID) -> VideoImportState:
        with self.workspace.unit_of_work() as uow:
            session = uow.video_imports.get(import_id)
            assert session is not None
            return session.state


@pytest.fixture
def fixture(tmp_path: Path) -> Generator[Fixture, None, None]:
    made = Fixture(tmp_path)
    yield made
    made.workspace.close()


def test_a_clip_becomes_one_committed_batch_with_browser_shaped_provenance(
    fixture: Fixture,
) -> None:
    decoder = FakeDecoder()
    result = fixture.service(decoder).ingest(
        fixture.project.id, fixture.clip, extraction_fps=2.0, batch_name="Drive"
    )

    assert not result.cancelled
    assert result.frame_count == 12
    assert result.materializer == "fake/1.0;q=1"
    assert fixture.state(result.import_id) is VideoImportState.COMMITTED
    assert fixture.staged(result.import_id) == 0
    assert decoder.closed
    batch = BatchService(fixture.workspace).get(result.batch_id)  # type: ignore[arg-type]
    assert batch.name == "Drive"
    assert len(batch.asset_ids) == 12
    with fixture.workspace.unit_of_work() as uow:
        source = uow.sources.get(result.source_id)
        assets = [uow.assets.get(asset_id) for asset_id in batch.asset_ids]
    assert source is not None and source.video is not None
    assert source.display_name == "drive.mp4"
    assert source.video.metadata == METADATA
    assert source.video.materializer == IDENTITY.materializer
    assert source.video.policy_version == 1
    stamped = sorted((a.frame_index, a.frame_timestamp) for a in assets if a is not None)
    assert stamped[0] == (0, 0.0)
    assert stamped[3] == (3, pytest.approx(1.5 - 0.013))


def test_a_selection_off_zero_at_a_fractional_rate_lands_on_the_sessions_grid(
    fixture: Fixture,
) -> None:
    decoder = FakeDecoder()
    result = fixture.service(decoder).ingest(
        fixture.project.id,
        fixture.clip,
        extraction_fps=2.5,
        ranges=[TimeRange(start_seconds=2.0, end_seconds=4.5)],
        scale_percent=50,
    )

    request = decoder.requests[0]
    assert request.selection.ranges == (TimeRange(start_seconds=2.0, end_seconds=4.5),)
    assert (request.selection.stored_width, request.selection.stored_height) == (16, 12)
    assert result.frame_count == 7
    with fixture.workspace.unit_of_work() as uow:
        indices = sorted(a.frame_index for a in uow.assets.list(fixture.project.id))
    assert indices == [5, 6, 7, 8, 9, 10, 11]


def test_a_missing_decoder_refuses_before_anything_is_written(fixture: Fixture) -> None:
    with pytest.raises(VideoDecoderUnavailable):
        fixture.service(FakeDecoder(unavailable=True)).ingest(fixture.project.id, fixture.clip)

    assert (fixture.sessions(), fixture.sources(), fixture.batches()) == ([], 0, 0)


def test_an_undecodable_file_refuses_before_anything_is_written(fixture: Fixture) -> None:
    with pytest.raises(VideoNotDecodable):
        fixture.service(FakeDecoder(undecodable=True)).ingest(fixture.project.id, fixture.clip)

    assert (fixture.sessions(), fixture.sources(), fixture.batches()) == ([], 0, 0)


def test_a_refused_declaration_never_starts_the_decoder(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    with pytest.raises(InvalidName):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, batch_name="  ")

    assert decoder.requests == []
    assert fixture.sessions() == []


def test_a_decoder_failing_midway_aborts_the_session(fixture: Fixture) -> None:
    decoder = FakeDecoder(fail_after=20)
    with pytest.raises(VideoDecodeFailed):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, extraction_fps=5.0)

    [import_id] = fixture.sessions()
    assert fixture.state(import_id) is VideoImportState.ABORTED
    assert fixture.staged(import_id) == 0
    assert (fixture.batches(), fixture.assets()) == (0, 0)
    assert decoder.closed


def test_a_frame_the_session_refuses_aborts_the_session(fixture: Fixture) -> None:
    decoder = FakeDecoder(late_by=0.2)
    with pytest.raises(FrameTimestampOffGrid):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, extraction_fps=2.0)

    [import_id] = fixture.sessions()
    assert fixture.state(import_id) is VideoImportState.ABORTED
    assert (fixture.batches(), fixture.assets()) == (0, 0)
    assert decoder.closed


def test_cancelling_aborts_the_session_and_releases_the_decoder(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    progress: list[int] = []

    def stop() -> bool:
        return decoder.extracted >= 40

    result = fixture.service(decoder).ingest(
        fixture.project.id,
        fixture.clip,
        extraction_fps=10.0,
        should_stop=stop,
        on_progress=lambda session: progress.append(session.received_frame_count),
    )

    assert result.cancelled
    assert result.batch_id is None
    assert decoder.extracted == 40
    assert decoder.closed
    assert progress == [16, 32]
    assert fixture.state(result.import_id) is VideoImportState.ABORTED
    assert fixture.staged(result.import_id) == 0
    assert (fixture.batches(), fixture.assets()) == (0, 0)


def test_a_start_and_end_window_selects_one_range_of_the_clip(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    result = fixture.service(decoder).ingest(
        fixture.project.id, fixture.clip, extraction_fps=2.0, start_seconds=1.0, end_seconds=3.0
    )

    assert decoder.requests[0].selection.ranges == (TimeRange(start_seconds=1.0, end_seconds=3.0),)
    assert result.frame_count == 4


def test_a_start_alone_runs_to_the_end_of_the_clip(fixture: Fixture) -> None:
    result = fixture.service(FakeDecoder()).ingest(
        fixture.project.id, fixture.clip, extraction_fps=2.0, start_seconds=4.0
    )

    assert result.frame_count == 4


@pytest.mark.parametrize(
    ("start", "end"),
    [(6.0, None), (3.0, 2.0), (0.5, 1.0)],
    ids=["start-past-the-end", "end-before-start", "narrower-than-one-interval"],
)
def test_an_unusable_window_is_refused_before_anything_is_written(
    fixture: Fixture, start: float | None, end: float | None
) -> None:
    decoder = FakeDecoder()
    service = fixture.service(decoder)

    with pytest.raises(ValueError):
        service.check(fixture.clip, start_seconds=start, end_seconds=end)
    with pytest.raises(ValueError):
        service.ingest(fixture.project.id, fixture.clip, start_seconds=start, end_seconds=end)

    assert decoder.requests == []
    assert fixture.sessions() == []


def test_a_window_and_ranges_together_are_refused(fixture: Fixture) -> None:
    with pytest.raises(ValueError, match="cannot be combined"):
        fixture.service(FakeDecoder()).ingest(
            fixture.project.id,
            fixture.clip,
            ranges=[TimeRange(start_seconds=0.0, end_seconds=1.0)],
            start_seconds=2.0,
        )

    assert fixture.sessions() == []


def test_check_refuses_what_ingest_would_without_writing(fixture: Fixture) -> None:
    with pytest.raises(VideoDecoderUnavailable):
        fixture.service(FakeDecoder(unavailable=True)).check(fixture.clip)
    with pytest.raises(VideoNotDecodable):
        fixture.service(FakeDecoder(undecodable=True)).check(fixture.clip)

    assert fixture.service(FakeDecoder()).check(fixture.clip) == METADATA
    assert (fixture.sessions(), fixture.sources()) == ([], 0)


@pytest.mark.parametrize(
    "text",
    [
        "http://example.com/a.mp4",
        "https://x/y",
        "pipe:0",
        "concat:a|b",
        "file:/etc/passwd",
        "rtsp:x",
    ],
)
def test_a_url_or_protocol_spelling_is_not_a_path(text: str) -> None:
    assert names_a_protocol(text)


@pytest.mark.parametrize("text", ["clip.mp4", "./pipe:0", "/abs/clip.mp4", "dir/a:b.mp4", ""])
def test_a_path_is_not_a_protocol(text: str) -> None:
    assert not names_a_protocol(text)


def test_check_holds_the_cut_to_the_sessions_limits(fixture: Fixture) -> None:
    with pytest.raises(VideoImportTooLarge):
        fixture.service(FakeDecoder()).check(fixture.clip, extraction_fps=1_000_000.0)

    assert fixture.sessions() == []


@pytest.mark.parametrize("text", ["\\\\host\\share\\clip.mp4", "//host/share/clip.mp4"])
def test_a_network_share_is_not_a_local_path_on_windows(
    monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    monkeypatch.setattr(video_decoder.os, "name", "nt")

    assert names_a_protocol(text)
    assert not names_a_protocol("C:\\clips\\drive.mp4")


# --- selective sampling (#1471) ----------------------------------------------------


def _occurrences(fixture: Fixture, source_id: UUID) -> list[tuple[int, float | None, UUID]]:
    with fixture.workspace.unit_of_work() as uow:
        return sorted(
            (one.position, one.timestamp, one.asset_id)
            for one in uow.frame_occurrences.list(source_id)
        )


def test_rate_ranges_with_a_gap_draw_only_their_grid_points(fixture: Fixture) -> None:
    result = fixture.service(FakeDecoder()).ingest(
        fixture.project.id,
        fixture.clip,
        extraction_fps=2.0,
        ranges=[
            TimeRange(start_seconds=4.0, end_seconds=5.0),
            TimeRange(start_seconds=0.0, end_seconds=1.0),
            TimeRange(start_seconds=0.5, end_seconds=1.5),
            TimeRange(start_seconds=1.5, end_seconds=2.0),
        ],
    )

    positions = [position for position, _, _ in _occurrences(fixture, result.source_id)]
    assert positions == [0, 1, 2, 3, 8, 9]
    assert result.frame_count == 6


def test_exact_counts_in_two_ranges_are_exactly_their_sum_in_time_order(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    result = fixture.service(decoder).ingest(
        fixture.project.id,
        fixture.clip,
        counts=[
            CountedRange(start_seconds=3.0, end_seconds=5.0, count=2),
            CountedRange(start_seconds=0.0, end_seconds=2.0, count=4),
        ],
    )

    assert result.frame_count == 6
    with fixture.workspace.unit_of_work() as uow:
        source = uow.sources.get(result.source_id)
    assert source is not None and source.video is not None
    cut = source.video
    assert cut.counted and cut.extraction_fps is None
    assert cut.sample_counts == (4, 2)
    assert cut.policy_version == 1
    occurrences = _occurrences(fixture, result.source_id)
    assert [position for position, _, _ in occurrences] == [0, 1, 2, 3, 6, 7]
    requested = [cut.requested_timestamp(position) for position, _, _ in occurrences]
    assert requested == [0.0, 0.5, 1.0, 1.5, 3.0, 4.0]
    drawn = [timestamp for _, timestamp, _ in occurrences]
    assert drawn == pytest.approx([0.0, 0.487, 0.987, 1.487, 2.987, 3.987])
    assert drawn == sorted(drawn)


def test_a_whole_clip_count_spans_the_clip(fixture: Fixture) -> None:
    result = fixture.service(FakeDecoder()).ingest(
        fixture.project.id, fixture.clip, counts=[CountedRange(count=4)]
    )

    with fixture.workspace.unit_of_work() as uow:
        source = uow.sources.get(result.source_id)
    assert source is not None and source.video is not None
    assert source.video.ranges == ()
    assert [at for _, at in source.video.sample_times()] == [0, 1.5, 3, 4.5]


def test_identical_frames_collapse_to_one_asset_and_keep_every_occurrence(
    fixture: Fixture,
) -> None:
    result = fixture.service(FakeDecoder(same_content=True)).ingest(
        fixture.project.id, fixture.clip, counts=[CountedRange(count=5)]
    )

    occurrences = _occurrences(fixture, result.source_id)
    assert len(occurrences) == 5
    assert len({asset for _, _, asset in occurrences}) == 1
    assert fixture.assets() == 1


@pytest.mark.parametrize(
    "options",
    [
        {"extraction_fps": 2.0},
        {"ranges": [TimeRange(start_seconds=0.0, end_seconds=1.0)]},
        {"start_seconds": 1.0},
    ],
    ids=["rate", "ranges", "window"],
)
def test_counts_combined_with_a_rate_ranges_or_a_window_are_refused(
    fixture: Fixture, options: dict[str, object]
) -> None:
    decoder = FakeDecoder()
    counts = [CountedRange(start_seconds=0.0, end_seconds=2.0, count=2)]
    service = fixture.service(decoder)

    with pytest.raises(ValueError, match="cannot be combined"):
        service.ingest(fixture.project.id, fixture.clip, counts=counts, **options)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="cannot be combined"):
        service.check(fixture.clip, counts=counts, **options)  # type: ignore[arg-type]

    assert decoder.requests == []
    assert (fixture.sessions(), fixture.sources()) == ([], 0)


@pytest.mark.parametrize(
    "counts",
    [
        [
            CountedRange(start_seconds=0.0, end_seconds=2.0, count=2),
            CountedRange(start_seconds=1.0, end_seconds=3.0, count=2),
        ],
        [CountedRange(start_seconds=5.0, end_seconds=7.0, count=2)],
        [CountedRange(start_seconds=6.0, count=2)],
    ],
    ids=["overlapping", "past-the-end", "starting-at-the-end"],
)
def test_an_unusable_count_request_is_refused_before_anything_is_written(
    fixture: Fixture, counts: list[CountedRange]
) -> None:
    decoder = FakeDecoder()

    with pytest.raises(ValueError):
        fixture.service(decoder).check(fixture.clip, counts=counts)
    with pytest.raises(ValueError):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, counts=counts)

    assert decoder.requests == []
    assert (fixture.sessions(), fixture.sources()) == ([], 0)


def test_counts_past_the_import_bound_never_reach_the_decoder(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    counts = [CountedRange(count=MAX_IMPORT_FRAMES + 1)]

    with pytest.raises(VideoImportTooLarge):
        fixture.service(decoder).check(fixture.clip, counts=counts)
    with pytest.raises(VideoImportTooLarge):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, counts=counts)

    assert decoder.requests == []
    assert fixture.sessions() == []


def test_a_counted_frame_off_its_requested_time_aborts_the_session(fixture: Fixture) -> None:
    decoder = FakeDecoder(late_by=0.2)
    with pytest.raises(FrameTimestampOffGrid):
        fixture.service(decoder).ingest(
            fixture.project.id, fixture.clip, counts=[CountedRange(count=3)]
        )

    [import_id] = fixture.sessions()
    assert fixture.state(import_id) is VideoImportState.ABORTED
    assert (fixture.batches(), fixture.assets()) == (0, 0)


def test_a_sampling_closes_open_ends_against_the_clip(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    sampling = video_sampling(
        [SampleRange(start_seconds=4.0), SampleRange(end_seconds=1.0)], extraction_fps=2.0
    )

    result = fixture.service(decoder).ingest(fixture.project.id, fixture.clip, sampling=sampling)

    assert result.frame_count == 2 + 4
    assert decoder.requests[0].selection.ranges == (
        TimeRange(start_seconds=0.0, end_seconds=1.0),
        TimeRange(start_seconds=4.0, end_seconds=METADATA.duration_seconds),
    )


def test_an_open_range_starting_past_the_clip_is_refused(fixture: Fixture) -> None:
    decoder = FakeDecoder()
    sampling = video_sampling([SampleRange(start_seconds=METADATA.duration_seconds)])

    with pytest.raises(ValueError, match="at or past the clip's end"):
        fixture.service(decoder).check(fixture.clip, sampling=sampling)
    assert decoder.requests == []


def test_a_sampling_replaces_the_other_selection_arguments(fixture: Fixture) -> None:
    decoder = FakeDecoder()

    with pytest.raises(ValueError, match="sampling cannot be combined"):
        fixture.service(decoder).check(
            fixture.clip, sampling=video_sampling(sample_count=3), extraction_fps=2.0
        )
    assert decoder.requests == []


@pytest.mark.parametrize(
    ("ranges", "options", "message"),
    [
        ([SampleRange(count=2), SampleRange(start_seconds=3.0)], {}, "every range needs"),
        ([SampleRange(end_seconds=2.0)], {"sample_count": 2}, "cannot be combined with ranges"),
        ([], {"sample_count": 2, "extraction_fps": 1.0}, "rate cannot be combined"),
        ([SampleRange(count=2)], {"end_seconds": 2.0}, "cannot be combined with sample counts"),
        ([SampleRange(end_seconds=2.0)], {"start_seconds": 1.0}, "cannot be combined with ranges"),
    ],
)
def test_contradictory_samplings_are_refused(
    ranges: list[SampleRange], options: dict[str, float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        video_sampling(ranges, **options)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "ranges",
    [
        [SampleRange(start_seconds=10.0, end_seconds=20.0)],
        [
            SampleRange(start_seconds=2.0, end_seconds=4.0),
            SampleRange(start_seconds=10.0, end_seconds=20.0),
        ],
        [SampleRange(start_seconds=6.0, end_seconds=7.0)],
        [SampleRange(start_seconds=10.0, end_seconds=20.0, count=3)],
    ],
    ids=["only-range-past-the-end", "one-of-two-past-the-end", "starting-at-the-end", "counted"],
)
def test_a_range_entirely_outside_the_clip_is_refused_never_dropped(
    fixture: Fixture, ranges: list[SampleRange]
) -> None:
    decoder = FakeDecoder()
    sampling = video_sampling(ranges, extraction_fps=None if ranges[0].count else 1.0)
    service = fixture.service(decoder)

    with pytest.raises(ValueError, match="clip's end"):
        service.check(fixture.clip, sampling=sampling)
    with pytest.raises(ValueError, match="clip's end"):
        service.ingest(fixture.project.id, fixture.clip, sampling=sampling)
    if ranges[0].count is None:
        sdk_ranges = [
            TimeRange(start_seconds=r.start_seconds, end_seconds=r.end_seconds or 99)
            for r in ranges
        ]
        with pytest.raises(ValueError, match="clip's end"):
            service.ingest(fixture.project.id, fixture.clip, extraction_fps=1.0, ranges=sdk_ranges)

    assert decoder.requests == []
    assert (fixture.sessions(), fixture.sources()) == ([], 0)


def test_a_rate_range_ending_past_the_clip_is_still_clamped(fixture: Fixture) -> None:
    result = fixture.service(FakeDecoder()).ingest(
        fixture.project.id,
        fixture.clip,
        sampling=video_sampling(
            [SampleRange(start_seconds=4.0, end_seconds=20.0)], extraction_fps=2.0
        ),
    )

    assert result.frame_count == 4


def test_more_ranges_than_one_ingest_may_name_are_refused_before_anything_starts(
    fixture: Fixture,
) -> None:
    decoder = FakeDecoder()
    too_many = [
        CountedRange(start_seconds=i * 0.005, end_seconds=i * 0.005 + 0.004, count=1)
        for i in range(MAX_SAMPLE_RANGES + 1)
    ]

    with pytest.raises(ValueError, match=f"{MAX_SAMPLE_RANGES}"):
        video_sampling(
            [
                SampleRange(start_seconds=r.start_seconds, end_seconds=r.end_seconds)
                for r in too_many
            ]
        )
    with pytest.raises(ValueError, match=f"{MAX_SAMPLE_RANGES}"):
        fixture.service(decoder).ingest(fixture.project.id, fixture.clip, counts=too_many)

    assert decoder.requests == []
    assert fixture.sessions() == []


def test_the_most_counted_ranges_one_ingest_may_name_stage_in_one_pass(fixture: Fixture) -> None:
    counts = [
        CountedRange(start_seconds=i * 0.005, end_seconds=i * 0.005 + 0.004, count=1)
        for i in range(MAX_SAMPLE_RANGES)
    ]

    result = fixture.service(FakeDecoder()).ingest(fixture.project.id, fixture.clip, counts=counts)

    assert result.frame_count == MAX_SAMPLE_RANGES
    positions = [position for position, _, _ in _occurrences(fixture, result.source_id)]
    assert positions == sorted(positions) and len(set(positions)) == MAX_SAMPLE_RANGES
