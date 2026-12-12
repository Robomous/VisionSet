"""Image signals measured with Pillow alone: no numpy in the kernel."""

from __future__ import annotations

import math
from typing import BinaryIO, Final

from PIL import Image, ImageFilter

from visionset.kernel.adapters.pillow_image_processor import PillowImageProcessor
from visionset.kernel.domain import SIGNAL_EDGE, ImageMeasurement

_LAPLACIAN: Final = ImageFilter.Kernel((3, 3), (0, 1, 0, 1, -4, 1, 0, 1, 0), scale=1, offset=128)
_CLIP_LOW: Final = 3
_CLIP_HIGH: Final = 253


class PillowImageSignalMeter:
    """Decodes as ``PillowImageProcessor.probe`` does, then measures a small grayscale copy."""

    def __init__(self) -> None:
        self._decoder = PillowImageProcessor()

    def measure(self, content: BinaryIO, *, name: str | None = None) -> ImageMeasurement:
        with self._decoder.oriented(content, name=name) as image:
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
