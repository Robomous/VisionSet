"""Server-side video ingest over a fake ``VideoDecoder``: the session lifecycle it drives.

The decoder here draws real JPEGs at the grid points a selection holds, so every
check ``VideoImportService`` makes on a browser's frames runs on these too. What
is under test is the use case's own promise: refuse before writing anything when
the decoder or the file is unusable, commit a complete batch otherwise, and abort
the session on any failure or cancellation so nothing staged reaches the project.
"""

from __future__ import annotations

from collections.abc import Generator
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image

from visionset.kernel.domain import (
    TimeRange,
    VideoImportState,
    VideoMetadata,
    VideoProvenance,
    grid_bounds,
)
from visionset.kernel.errors import (
    FrameTimestampOffGrid,
    InvalidName,
    VideoDecodeFailed,
    VideoDecoderUnavailable,
    VideoNotDecodable,
)
from visionset.kernel.ports import (
    DecodedFrame,
    DecoderIdentity,
    FrameRequest,
    ShouldStop,
    VideoDecoder,
)
from visionset.kernel.services import (
    BatchService,
    ProjectService,
    VideoIngestService,
    WorkspaceService,
)

IDENTITY = DecoderIdentity(name="fake", version="1.0", config="q=1")
METADATA = VideoMetadata(width=32, height=24, fps=25.0, duration_seconds=6.0, codec="avc")


def _jpeg(seed: int, size: tuple[int, int]) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", size, ((seed * 37) % 256, (seed * 11) % 256, 90)).save(
        buffer, format="JPEG", quality=95
    )
    return buffer.getvalue()


class FakeDecoder:
    def __init__(
        self,
        *,
        unavailable: bool = False,
        undecodable: bool = False,
        fail_after: int | None = None,
        late_by: float = 0.0,
    ) -> None:
        self.unavailable = unavailable
        self.undecodable = undecodable
        self.fail_after = fail_after
        self.late_by = late_by
        self.extracted = 0
        self.closed = False
        self.requests: list[FrameRequest] = []

    def identity(self) -> DecoderIdentity:
        if self.unavailable:
            raise VideoDecoderUnavailable("no decoder here; install one")
        return IDENTITY

    def probe(self, path: Path) -> VideoMetadata:
        if self.undecodable:
            raise VideoNotDecodable("no video stream", name=path.name)
        return METADATA

    def extract(
        self, request: FrameRequest, should_stop: ShouldStop
    ) -> Generator[DecodedFrame, None, None]:
        self.requests.append(request)
        selection = request.selection
        size = (selection.stored_width, selection.stored_height)
        try:
            for ordinal in _ordinals(selection):
                if should_stop():
                    return
                if self.fail_after is not None and self.extracted >= self.fail_after:
                    raise VideoDecodeFailed("the decoder died", name=request.path.name)
                self.extracted += 1
                grid = ordinal / selection.extraction_fps
                yield DecodedFrame(
                    ordinal=ordinal,
                    source_timestamp=max(0.0, grid - 0.013) + self.late_by,
                    content=_jpeg(ordinal, size),
                )
        finally:
            self.closed = True


def _ordinals(selection: VideoProvenance) -> list[int]:
    bounds = grid_bounds(selection.ranges, fps=selection.extraction_fps) or (
        (0, round(selection.metadata.duration_seconds * selection.extraction_fps)),
    )
    return [ordinal for start, end in bounds for ordinal in range(start, end)]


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
