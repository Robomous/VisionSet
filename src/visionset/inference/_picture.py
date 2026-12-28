# usage: from visionset.inference._picture import upright_rgb
"""The pixels a local model is given for one stored picture."""

from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageOps

from visionset.kernel.adapters.pillow_image_processor import eight_bit


def upright_rgb(content: bytes) -> Image.Image:
    """The picture turned by its EXIF orientation, as 8-bit RGB: the asset's own frame."""
    return eight_bit(ImageOps.exif_transpose(Image.open(BytesIO(content)))).convert("RGB")
