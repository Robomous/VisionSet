# usage: from visionset.kernel.ports import VideoDecoder, FrameRequest, DecodedFrame
"""Drawing a clip's frames on this machine, for a server-side video ingest.

The browser materializer and this port answer the same question — which JPEG sits
at each grid point of a selection — so an implementation is held to the browser's
contract rather than to a second one. Ordinal ``k`` is the grid point
``k / extraction_fps`` seconds after the clip's first frame, the frame drawn for it
is the last one presented at or before that point, and ``source_timestamp`` is that
frame's own presentation time, measured from the same first frame.

An exact-count selection (``VideoProvenance.counted``) replaces the grid with an
explicit list: ``VideoProvenance.sample_times`` pairs each position with the exact
time it requests, and the frame drawn for it follows the same rule. Two requests
resolving to one frame are refused rather than drawn twice.

Determinism is promised per :class:`DecoderIdentity`, never across them: the same
identity, file and selection yield the same bytes, and the identity is recorded on
the source as ``VideoProvenance.materializer``. See the decision
``docs/content/architecture/decisions/a-server-decoder-is-an-optional-system-program.md``.
"""

import os
import re
from collections.abc import Callable, Generator
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Protocol, runtime_checkable

from visionset.kernel.domain import VideoMetadata, VideoProvenance

ShouldStop = Callable[[], bool]
"""Asked between frames; ``True`` ends the extraction early.

The shape a job handler already holds as ``ProgressReporter.is_cancelled``.
"""


_SCHEME: Final = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
_DRIVE: Final = re.compile(r"^[A-Za-z]:[\\/]")


def names_a_protocol(text: str) -> bool:
    """Whether ``text`` names a URL, a protocol or a network share rather than a local path.

    A protocol is any ``scheme:`` spelling (``http:``, ``pipe:``, ``concat:``); a
    network share is a Windows UNC path. A Windows drive letter is a path. Every
    surface that takes a clip as text asks this before resolving it, because a
    relative path resolved first would turn ``pipe:0`` into a file name nobody meant.
    """
    if os.name == "nt":
        if text.startswith(("\\\\", "//")):
            return True
        if _DRIVE.match(text):
            return False
    return bool(_SCHEME.match(text))


@dataclass(frozen=True)
class DecoderIdentity:
    """Which decoder, at which version, under which fixed settings."""

    name: str
    version: str
    config: str

    @property
    def materializer(self) -> str:
        """The provenance string, in the browser's ``name/version`` form plus the settings."""
        suffix = f";{self.config}" if self.config else ""
        return f"{self.name}/{self.version}{suffix}"


@dataclass(frozen=True)
class FrameRequest:
    """One clip on disk, the selection to draw from it, and the most one frame may weigh.

    ``selection`` is the provenance ``VideoImportService.start`` stored, so the
    grid, the ranges and the stored geometry are the ones the session validates.
    ``max_frame_bytes`` is that session's per-frame ceiling; a frame growing past
    it ends the extraction rather than being buffered.
    """

    path: Path
    selection: VideoProvenance
    max_frame_bytes: int


@dataclass(frozen=True)
class DecodedFrame:
    """One grid point's frame: its ordinal, when it was presented, and its JPEG bytes."""

    ordinal: int
    source_timestamp: float
    content: bytes


@runtime_checkable
class VideoDecoder(Protocol):
    """A decoder that reads a clip this process can open."""

    def identity(self) -> DecoderIdentity:
        """Who would draw the frames.

        Raises:
            VideoDecoderUnavailable: the decoder is not usable on this machine.
        """
        ...

    def probe(self, path: Path) -> VideoMetadata:
        """What the clip is, in the shape the browser records.

        Display dimensions (rotation applied), the source rate or ``None`` when
        there is no single one, the duration from the first frame to the end of
        the last, and the codec name.

        Raises:
            VideoDecoderUnavailable: the decoder is not usable on this machine.
            VideoNotDecodable: the path is not a clip this decoder reads.
        """
        ...

    def extract(
        self, request: FrameRequest, should_stop: ShouldStop
    ) -> Generator[DecodedFrame, None, None]:
        """Yield every selected position's frame, in ordinal order, lazily.

        A generator, so the caller can close it: closing it, an exception, or
        ``should_stop`` returning ``True`` releases everything the extraction
        started. Holds at most a bounded number of frames at once.

        Raises:
            VideoDecoderUnavailable: the decoder is not usable on this machine.
            VideoNotDecodable: the path is not a clip this decoder reads.
            VideoDecodeFailed: decoding failed or ended before the selection did,
                or an exact count asks for more distinct frames than the clip
                presents in a range.
        """
        ...
