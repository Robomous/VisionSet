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
    TimeRange,
    VideoImportState,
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
