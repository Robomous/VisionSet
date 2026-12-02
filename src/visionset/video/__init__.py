"""Server-side video decoders, the adapters behind ``kernel.ports.VideoDecoder``.

Optional by construction: nothing here is a Python dependency, and nothing runs
until a caller asks to probe or extract a clip. A surface takes its decoder from
:func:`default_decoder`.
"""

from visionset.kernel.ports import VideoDecoder
from visionset.video.ffmpeg_decoder import FfmpegDecoder


def default_decoder() -> VideoDecoder:
    """The decoder this distribution uses: the system program, located when first asked."""
    return FfmpegDecoder()


__all__ = ["FfmpegDecoder", "default_decoder"]
