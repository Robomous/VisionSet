"""Depth maps supplied as image files: a 32-bit float image or an integer one of counts.

A floating-point image (Pillow mode ``F``, a float TIFF for one) holds metres. An
integer image (a 16-bit PNG, Pillow ``I;16`` or ``I``) holds counts, which
``depth_from_image`` reads only with a stated scale. Anything else, an 8-bit or
a colour image among them, is not a depth map and is refused.
"""

from __future__ import annotations

from array import array
from typing import BinaryIO, Final

from PIL import Image, UnidentifiedImageError

from visionset.kernel.domain import DepthImage
from visionset.kernel.errors import DepthMapInvalid, DepthResolutionMismatch

_FLOAT_MODES: Final = frozenset({"F"})
_INTEGER_MODES: Final = frozenset({"I", "I;16", "I;16L", "I;16B", "I;16N"})


def read_depth_image(stream: BinaryIO, *, size: tuple[int, int]) -> DepthImage:
    """The samples of an image file, as metres or as counts, refused unless it is ``size``.

    The size and mode are checked from the header before any pixel is decoded,
    so an image claiming more pixels than its picture holds is never expanded.

    Raises:
        DepthMapInvalid: the bytes are not an image Pillow reads, or the image
            is neither single-channel floating-point nor single-channel integer.
        DepthResolutionMismatch: the image is not ``(width, height)`` ``size``.
    """
    try:
        with Image.open(stream) as image:
            width, height = image.size
            if (width, height) != size:
                raise DepthResolutionMismatch(
                    f"the picture is {size[0]}x{size[1]}; the depth map is {width}x{height}"
                )
            _require_depth_mode(image.mode)
            image.load()
            if image.size != size:
                raise DepthMapInvalid("the depth image decoded to another size than it declares")
            mode = _require_depth_mode(image.mode)
            integer = mode in _INTEGER_MODES
            plane = image.convert("I") if integer else image
            samples = array("i" if integer else "f")
            samples.frombytes(plane.tobytes("raw", plane.mode))
    except (UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise DepthMapInvalid(
            f"the depth map is neither VSDEPTH1 bytes nor an image: {exc}"
        ) from exc
    except (OSError, ValueError) as exc:
        raise DepthMapInvalid(f"the depth image cannot be read: {exc}") from exc
    return DepthImage(width=width, height=height, samples=samples, integer=integer)


def _require_depth_mode(mode: str) -> str:
    if mode not in _FLOAT_MODES | _INTEGER_MODES:
        raise DepthMapInvalid(
            f"a depth image is single-channel 32-bit float (metres) or 16-bit "
            f"integer (counts); this one is Pillow mode {mode!r}"
        )
    return mode
