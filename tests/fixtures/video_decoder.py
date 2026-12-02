"""A ``VideoDecoder`` double that draws real JPEGs at a selection's grid points.

Every check ``VideoImportService`` makes on a browser's frames runs on these too,
so a test of a surface can drive the whole video-import session without FFmpeg.
"""

from __future__ import annotations

from collections.abc import Callable, Generator
from io import BytesIO
from pathlib import Path

from PIL import Image

from visionset.kernel.domain import VideoMetadata, VideoProvenance, grid_bounds
from visionset.kernel.errors import VideoDecodeFailed, VideoDecoderUnavailable, VideoNotDecodable
from visionset.kernel.ports import DecodedFrame, DecoderIdentity, FrameRequest, ShouldStop

IDENTITY = DecoderIdentity(name="fake", version="1.0", config="q=1")
METADATA = VideoMetadata(width=32, height=24, fps=25.0, duration_seconds=6.0, codec="avc")


def jpeg(seed: int, size: tuple[int, int]) -> bytes:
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
        on_frame: Callable[[int], None] | None = None,
    ) -> None:
        self.unavailable = unavailable
        self.undecodable = undecodable
        self.fail_after = fail_after
        self.late_by = late_by
        self.on_frame = on_frame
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
            for ordinal in ordinals(selection):
                if should_stop():
                    return
                if self.fail_after is not None and self.extracted >= self.fail_after:
                    raise VideoDecodeFailed("the decoder died", name=request.path.name)
                self.extracted += 1
                if self.on_frame is not None:
                    self.on_frame(self.extracted)
                grid = ordinal / selection.extraction_fps
                yield DecodedFrame(
                    ordinal=ordinal,
                    source_timestamp=max(0.0, grid - 0.013) + self.late_by,
                    content=jpeg(ordinal, size),
                )
        finally:
            self.closed = True


def ordinals(selection: VideoProvenance) -> list[int]:
    bounds = grid_bounds(selection.ranges, fps=selection.extraction_fps) or (
        (0, round(selection.metadata.duration_seconds * selection.extraction_fps)),
    )
    return [ordinal for start, end in bounds for ordinal in range(start, end)]
