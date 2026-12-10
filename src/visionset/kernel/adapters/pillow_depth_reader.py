"""Depth maps supplied as image files: a 32-bit float image or an integer one of counts.

A floating-point image (Pillow mode ``F``, a float TIFF for one) holds metres. An
integer image (a 16-bit PNG, Pillow ``I;16`` or ``I``) holds counts, which
``depth_from_image`` reads only with a stated scale. Anything else, an 8-bit or
a colour image among them, is not a depth map and is refused.
"""

from __future__ import annotations

import warnings
from array import array
from typing import BinaryIO, Final

from PIL import Image, UnidentifiedImageError

from visionset.kernel.domain import DepthImage
from visionset.kernel.errors import DepthMapInvalid

_FLOAT_MODES: Final = frozenset({"F"})
_INTEGER_MODES: Final = frozenset({"I", "I;16", "I;16L", "I;16B", "I;16N"})


def read_depth_image(stream: BinaryIO) -> DepthImage:
    """The samples of an image file, as metres or as counts.

    Raises:
        DepthMapInvalid: the bytes are not an image Pillow reads, or the image
            is neither single-channel floating-point nor single-channel integer.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(stream) as image:
                image.load()
                mode = image.mode
                if mode not in _FLOAT_MODES | _INTEGER_MODES:
                    raise DepthMapInvalid(
                        f"a depth image is single-channel 32-bit float (metres) or 16-bit "
                        f"integer (counts); this one is Pillow mode {mode!r}"
                    )
                width, height = image.size
                integer = mode in _INTEGER_MODES
                plane = image.convert("I") if integer else image
                samples = array("i" if integer else "f")
                samples.frombytes(plane.tobytes("raw", plane.mode))
    except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise DepthMapInvalid(
            f"the depth map is neither VSDEPTH1 bytes nor an image: {exc}"
        ) from exc
    except (Image.DecompressionBombWarning, OSError, ValueError) as exc:
        raise DepthMapInvalid(f"the depth image cannot be read: {exc}") from exc
    return DepthImage(width=width, height=height, samples=samples, integer=integer)
