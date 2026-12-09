"""A ``VideoDecoder`` double that draws real JPEGs at a selection's grid points.

Every check ``VideoImportService`` makes on a browser's frames runs on these too,
so a test of a surface can drive the whole video-import session without the system decoder.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Generator
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from visionset.kernel.domain import VideoMetadata, VideoProvenance
from visionset.kernel.errors import VideoDecodeFailed, VideoDecoderUnavailable, VideoNotDecodable
from visionset.kernel.ports import DecodedFrame, DecoderIdentity, FrameRequest, ShouldStop
from visionset.video.ffmpeg_decoder import locate_programs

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
        same_content: bool = False,
        by_time: bool = False,
    ) -> None:
        self.unavailable = unavailable
        self.undecodable = undecodable
        self.fail_after = fail_after
        self.late_by = late_by
        self.on_frame = on_frame
        self.same_content = same_content
        self.by_time = by_time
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
                grid = selection.requested_timestamp(ordinal)
                seed = round(grid * 10) if self.by_time else ordinal
                yield DecodedFrame(
                    ordinal=ordinal,
                    source_timestamp=max(0.0, grid - 0.013) + self.late_by,
                    content=jpeg(0 if self.same_content else seed, size),
                )
        finally:
            self.closed = True


def ordinals(selection: VideoProvenance) -> list[int]:
    return [ordinal for start, end in selection.position_bounds() for ordinal in range(start, end)]


REQUIRED_ENV = "VISIONSET_VIDEO_DECODER_REQUIRED"
MISSING_PROGRAM = "/nonexistent/visionset-test/decoder"
"""What ``VISIONSET_FFMPEG`` points at to simulate a machine without the system decoder."""


def real_clip(directory: Path, *, seconds: int = 4, name: str = "drive.mp4") -> Path:
    """A synthetic clip made by the system decoder program; skips where it is not installed.

    The marker the adapter's own tests use: ``VISIONSET_VIDEO_DECODER_REQUIRED=1``
    turns the skip into a failure.
    """
    try:
        program, _ = locate_programs()
    except VideoDecoderUnavailable:
        if os.environ.get(REQUIRED_ENV) == "1":
            raise
        pytest.skip(f"no system video decoder installed ({REQUIRED_ENV}=1 makes this an error)")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    subprocess.run(
        [
            program,
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=160x120:rate=25:duration={seconds}",
            "-c:v",
            "mpeg4",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target
