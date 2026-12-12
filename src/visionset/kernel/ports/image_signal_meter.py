from typing import BinaryIO, Protocol, runtime_checkable

from visionset.kernel.domain import ImageMeasurement


@runtime_checkable
class ImageSignalMeter(Protocol):
    """Measures one stored still for image signals. Reads from the beginning, never closes.

    Raises:
        UnsupportedMedia: not an image the decoder accepts, or too large.
        CorruptMedia: the image does not decode.
    """

    def measure(self, content: BinaryIO, *, name: str | None = None) -> ImageMeasurement: ...
