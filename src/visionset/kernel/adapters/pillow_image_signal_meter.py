"""Image signals measured with Pillow alone: no numpy in the kernel."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import BinaryIO, Final

from PIL import Image, ImageFilter, features
from PIL import __version__ as pillow_version

from visionset.kernel.adapters.pillow_image_processor import PillowImageProcessor
from visionset.kernel.domain import SIGNAL_EDGE, ImageMeasurement, UnmeasuredReason

_LAPLACIAN: Final = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)
_CLIP_LOW: Final = 3
_CLIP_HIGH: Final = 253
#: Pillow clips these to 8 bits instead of scaling them, so nearly every pixel turns white.
_DEEP_MODES: Final = ("I", "F")


class PillowImageSignalMeter:
    """Decodes as ``PillowImageProcessor.probe`` does, then measures a small grayscale copy."""

    def __init__(self) -> None:
        self._decoder = PillowImageProcessor()

    @property
    def settings(self) -> Mapping[str, str | int]:
        return {
            "meter": "pillow",
            "pillow": pillow_version,
            "jpeg": features.version("jpg") or "",
            "max_pixels": Image.MAX_IMAGE_PIXELS or 0,
        }

    def measure(
        self, content: BinaryIO, *, name: str | None = None
    ) -> ImageMeasurement | UnmeasuredReason:
        with self._decoder.oriented(content, name=name) as image:
            if image.mode.startswith(_DEEP_MODES):
                return UnmeasuredReason.UNSUPPORTED_BIT_DEPTH
            width, height = image.size
            gray = image.convert("L")
        gray.thumbnail((SIGNAL_EDGE, SIGNAL_EDGE), Image.Resampling.BOX)
        edges = gray.filter(_LAPLACIAN)
        if edges.width > 2 and edges.height > 2:
            # Pillow copies the border through the kernel unfiltered.
            edges = edges.crop((1, 1, edges.width - 1, edges.height - 1))
        histogram = gray.histogram()
        brightness, variance = _moments(histogram)
        clipped = sum(histogram[:_CLIP_LOW]) + sum(histogram[_CLIP_HIGH:])
        return ImageMeasurement(
            width=width,
            height=height,
            sharpness=round(_moments(edges.histogram())[1], 4),
            brightness=round(brightness, 4),
            contrast=round(math.sqrt(variance), 4),
            clipped_fraction=round(clipped / sum(histogram), 4),
        )


def _moments(histogram: list[int]) -> tuple[float, float]:
    """Mean and variance from exact integer sums, so a flat image cannot go negative."""
    count = sum(histogram)
    total = sum(value * seen for value, seen in enumerate(histogram))
    squares = sum(value * value * seen for value, seen in enumerate(histogram))
    return total / count, (squares * count - total * total) / (count * count)
