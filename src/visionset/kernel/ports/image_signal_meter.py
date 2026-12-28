from collections.abc import Mapping
from typing import BinaryIO, Protocol, runtime_checkable

from visionset.kernel.domain import ImageMeasurement, UnmeasuredReason


@runtime_checkable
class ImageSignalMeter(Protocol):
    """Measures one stored still for image signals. Reads from the beginning, never closes."""

    @property
    def settings(self) -> Mapping[str, str | int]:
        """What a measurement depends on besides the bytes, such as the decoder's version.

        A kept measurement is reused only under the settings it was made with.
        """
        ...

    def measure(
        self, content: BinaryIO, *, name: str | None = None
    ) -> ImageMeasurement | UnmeasuredReason:
        """The measurement, or ``UNSUPPORTED_BIT_DEPTH`` for pixels it cannot judge.

        Raises:
            UnsupportedMedia: not an image the decoder accepts, or too large.
            CorruptMedia: the image does not decode.
        """
        ...
