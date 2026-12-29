# usage: from visionset.inference._picture import upright_rgb, upright_size
"""A stored picture in its asset's own frame: turned by its EXIF orientation, as at ingest."""

from __future__ import annotations

from io import BytesIO
from typing import Final

from PIL import ExifTags, Image, ImageOps

from visionset.kernel.adapters.pillow_image_processor import eight_bit

_QUARTER_TURNS: Final = frozenset({5, 6, 7, 8})


def upright_rgb(content: bytes) -> Image.Image:
    """The pixels a local model is given, as 8-bit RGB."""
    return eight_bit(ImageOps.exif_transpose(Image.open(BytesIO(content)))).convert("RGB")


def upright_size(content: bytes) -> tuple[int, int]:
    """The width and height :func:`upright_rgb` answers, without decoding the pixels."""
    with Image.open(BytesIO(content)) as image:
        width, height = image.size
        orientation = image.getexif().get(ExifTags.Base.Orientation)
    return (height, width) if orientation in _QUARTER_TURNS else (width, height)
