"""Default ImageProcessor adapter: Pillow decoding, orientation and thumbnails."""

from __future__ import annotations

import io
from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO, Final

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from visionset.kernel.domain import DecodedStill, ImageFormat, ImageMetadata
from visionset.kernel.errors import CorruptMedia, MediaError, UnsupportedMedia
from visionset.kernel.ports.image_processor import DEFAULT_THUMBNAIL_MAX_EDGE

register_heif_opener()

#: Pillow's spelling of every format that passes through untouched. Pillow's
#: vocabulary stops here, the way SQLAlchemy's stops at ``_tables.py``: a second
#: image adapter would bring its own table rather than teach the domain a third
#: set of names.
#:
#: This is the pass-through table, not the accepted list — ``stills`` reads
#: anything Pillow decodes and transcodes what is not in here. It covers exactly
#: ``ImageFormat``, which ``test_image_processor.py`` asserts, because the bytes
#: that skip the transcode are precisely the bytes a dataset may hold.
#:
#: ``MPO`` is not a fourth format: it is a multi-picture JPEG container — what
#: phones write in portrait and burst modes — and VisionSet reads its primary
#: frame, which is the one every viewer shows. An alias in the decoder's table.
_FORMAT_BY_PILLOW_NAME: Final[dict[str, ImageFormat]] = {
    "JPEG": ImageFormat.JPEG,
    "MPO": ImageFormat.JPEG,
    "PNG": ImageFormat.PNG,
}

#: Pillow's name for :data:`~visionset.kernel.ports.THUMBNAIL_FORMAT`. Spelled out
#: rather than derived from the enum member, because the two vocabularies agreeing
#: today is a coincidence and not a rule; a test pins them together.
_THUMBNAIL_PILLOW_NAME: Final = "JPEG"

#: Every knob the JPEG encoder has that could move between builds, pinned.
#:
#: A thumbnail is meant to be content-addressed, so its bytes are a cache key and
#: a drifting encoder moves every key at once. ``subsampling=0`` (4:4:4) removes
#: the chroma decision, whose default has moved between libjpeg builds;
#: ``optimize`` searches for Huffman tables, which is the most build-dependent
#: step in the encoder and saves a few hundred bytes at this size; a progressive
#: scan structure would be a second set of bytes for one picture.
#:
#: ``format`` is deliberately *not* a key here — ``Image.save`` declares it as a
#: named parameter, so mypy binds it out of a ``**dict[str, object]`` and rejects
#: the call. Pass it explicitly; see :meth:`PillowImageProcessor.thumbnail`.
_THUMBNAIL_ENCODER: Final[dict[str, object]] = {
    "quality": 85,
    "subsampling": 0,
    "optimize": False,
    "progressive": False,
}

#: The dataset-still encoder, pinned for the reason ``_THUMBNAIL_ENCODER`` is.
#: ``quality=95`` because these bytes are training input, not a preview.
_STILL_ENCODER: Final[dict[str, object]] = {
    "quality": 95,
    "subsampling": 0,
    "optimize": False,
    "progressive": False,
}

#: Pinned by name rather than by its integer value, which says nothing.
_RESAMPLING: Final = Image.Resampling.LANCZOS

#: What a transparent pixel becomes. JPEG has no alpha channel, and a thumbnail
#: grid is a light surface, so a logo on transparent should read as a logo rather
#: than as a black tile.
_BACKGROUND: Final = (255, 255, 255)

#: Modes whose pixels can be transparent. ``P`` only qualifies when the palette
#: actually declares a transparent index, which lives in ``image.info``.
_ALPHA_MODES: Final = frozenset({"RGBA", "LA", "PA"})

#: How the name of every single-channel mode deeper than 8 bits starts. Pillow's own
#: conversion clips these at 255 instead of scaling them, so a picture turns white.
DEEP_MODES: Final = ("I", "F")

_DAMAGED_DATA: Final = "the image data is damaged or truncated"

_TURNS: Final = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}

#: Where Pillow keeps an orientation, which must go once the pixels are turned.
_ORIENTED_METADATA: Final = ("exif", "Raw profile type exif", "XML:com.adobe.xmp", "xmp")


@contextmanager
def _decoding(source: str | None, failed: str) -> Iterator[None]:
    """Turn whatever a decoder raises over one file's bytes into that file's refusal.

    Every ``Exception`` rather than a list: Pillow's plugins let ``TypeError``,
    ``struct.error`` and others through, and one missing from a list fails a whole
    ingest. ``MemoryError`` passes, because it is about the machine and not the file.
    """
    try:
        yield
    except (MediaError, MemoryError):
        raise
    except Image.DecompressionBombError as exc:
        raise UnsupportedMedia(str(exc), name=source) from exc
    except Exception as exc:
        raise CorruptMedia(f"{failed} ({exc or type(exc).__name__})", name=source) from exc


def exif_orientation(image: Image.Image) -> int:
    """The EXIF orientation, 1 to 8; 1 when there is none or the EXIF cannot be read."""
    try:
        found = image.getexif().get(ExifTags.Base.Orientation, 1)
    except MemoryError:
        raise
    except Exception:
        return 1
    return found if isinstance(found, int) and 1 <= found <= 8 else 1


def upright(image: Image.Image) -> Image.Image:
    """``image`` turned by its EXIF orientation, or itself when nothing turns it.

    Unlike Pillow's ``exif_transpose``, EXIF that cannot be written back does not
    refuse the picture: the turn is applied and that metadata is dropped.
    """
    image.load()
    orientation = exif_orientation(image)
    if orientation == 1:
        return image
    try:
        return ImageOps.exif_transpose(image)
    except MemoryError:
        raise
    except Exception:
        turned = image.transpose(_TURNS[orientation])
        for key in _ORIENTED_METADATA:
            turned.info.pop(key, None)
        return turned


def _stream_name(content: BinaryIO, name: str | None) -> str | None:
    """What to call this stream in an error: the caller's word, then the file's own.

    The explicit ``name`` wins because the component that knows the provenance is
    the one that should decide: an ingest run naming a source path, or a video
    decomposition naming a frame. The stream's own attribute is the convenience
    fallback, so ``probe(path.open("rb"))`` still names the file.

    The ``isinstance`` guard is load-bearing twice over. ``getattr`` returns
    ``Any``, which mypy-strict refuses to hand back from a typed function; and the
    attribute really is a non-string sometimes — an ``int`` for an fd-backed
    handle, absent on the ``BytesIO`` a decoded frame arrives in, and a *blob
    path* for a handle from the blob store, which is a true filename and a useless
    one. ``None`` stays an honest answer rather than a fabricated one.
    """
    if name is not None:
        return name
    candidate = getattr(content, "name", None)
    return candidate if isinstance(candidate, str) else None


def _read_all(content: BinaryIO) -> bytes:
    """Every byte, from the start when the stream can go there.

    The rewind is explicit rather than left to Pillow, which does its own: an
    adapter whose behaviour depends on whether the caller happened to pass a file
    handle or a ``BytesIO`` is one nobody can reason about. It is also what makes
    the ordinary ingest shape work — the same open handle goes to
    ``BlobStore.put``, which reads it to EOF, and then here — with no position
    bookkeeping at the call site.

    Read whole rather than decoded lazily off the caller's stream: that is what
    makes a non-seekable stream behave identically to a seekable one, and the
    compressed bytes are a fraction of the pixel buffer the decode allocates
    anyway. The stream is not closed; whoever opened it owns it.
    """
    if content.seekable():
        content.seek(0)
    return content.read()


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in _ALPHA_MODES or "transparency" in image.info


def eight_bit(image: Image.Image) -> Image.Image:
    """A 16-bit greyscale PNG at 8 bits, 65535 as white; any other image as it is.

    The full range, never the image's own: a stretch would make two different
    pictures look alike. PNG is the only accepted format that decodes this deep.
    """
    if not image.mode.startswith("I"):
        return image
    scaled = image.convert("I").point(lambda value: value * (1 / 257) + 0.5).convert("L")
    transparent = image.info.get("transparency")
    if isinstance(transparent, int):
        scaled.info["transparency"] = (transparent + 128) // 257
    return scaled


def _refuse_deep(image: Image.Image, source: str | None) -> None:
    """Refuse a still whose 8-bit form nothing in the file defines.

    Raises:
        UnsupportedMedia: the image is one channel of more than 8 bits.
    """
    if not image.mode.startswith(DEEP_MODES):
        return
    if image.mode == "F":
        found = "floating-point"
    elif image.mode == "I":
        found = "integer"
    else:
        found = "16-bit"
    raise UnsupportedMedia(
        f"it is {found} greyscale deeper than 8 bits, and nothing in the file says which "
        "values are black and white; convert it to 8 bits first",
        name=source,
    )


def _fit(image: Image.Image, max_edge: int) -> Image.Image:
    """RGB pixels on a fresh opaque canvas, at most ``max_edge`` on the longest side.

    Converted *before* the resize on purpose: Pillow silently falls back to
    nearest-neighbour when asked to resample a palette image, so a palette PNG
    would quietly get the worse of two thumbnails.

    Composited rather than flattened, also on purpose. ``convert("RGB")`` on an
    image with alpha keeps whatever colour sits *under* a fully transparent
    pixel, so a transparent red pixel comes out red — arbitrary, and usually
    wrong. Pasting through the alpha mask onto a known background is the only
    version of this with a defined answer.

    The result is always a freshly allocated canvas rather than a converted
    source, which is what guarantees the encoder sees no ``info``: an ICC profile
    or a JFIF density riding along from the original would be a second input to
    bytes that are supposed to depend on nothing but the pixels.

    ``reducing_gap=None`` is load-bearing. The default lets Pillow pre-reduce
    before resampling, which is a second pixel pipeline and therefore a second
    set of output bytes for one picture. ``thumbnail`` never enlarges, so an
    image already inside the box comes back untouched.
    """
    image = eight_bit(image)
    working = image.convert("RGBA") if _has_alpha(image) else image.convert("RGB")
    working.thumbnail((max_edge, max_edge), _RESAMPLING, reducing_gap=None)
    return _opaque_rgb(working)


def _opaque_rgb(image: Image.Image) -> Image.Image:
    """The compositing tail of :func:`_fit`, alone: full-size, no resampling.

    What a convertible still goes through before the dataset encoder sees it —
    the same fresh-canvas and known-background guarantees, at the image's own
    size.
    """
    working = image.convert("RGBA") if _has_alpha(image) else image.convert("RGB")
    canvas = Image.new("RGB", working.size, _BACKGROUND)
    canvas.paste(working, mask=working.getchannel("A") if working.mode == "RGBA" else None)
    return canvas


class PillowImageProcessor:
    """Decodes what Pillow reads, passes JPEG and PNG through, transcodes the rest.

    Holds no state at all — no cache, no handle, no configuration — which is why
    ``WorkspaceService`` builds one per workspace from a zero-argument factory and
    never closes it. Two instances are interchangeable, and a test says so.

    **Validation is the decode.** Nothing here trusts a header: a file is accepted
    only once its pixels have actually come out, because a dataset that admits an
    asset on a convincing header is a dataset that discovers the truth during a
    training run. ``Image.verify()`` is deliberately never called — it walks
    checksums without producing pixels, and it leaves the image in a state where a
    later ``load()`` raises ``AssertionError``, which is neither a media error nor
    catchable as one.

    **Orientation is applied, not reported.** Whatever EXIF turn a file carries is
    baked in before dimensions are read and before a thumbnail is encoded, so the
    numbers, the preview and an annotator's pixel coordinates all describe the
    same picture. This is format-independent: PNG carries EXIF in an ``eXIf``
    chunk and is oriented on exactly the same terms as JPEG.

    **Pillow's process-wide globals are left alone.** ``Image.MAX_IMAGE_PIXELS``
    stays at Pillow's default, so a header claiming forty thousand pixels a side
    is refused for free, before a decoder runs; raising that limit is the
    embedding program's call, not a library's. ``ImageFile.LOAD_TRUNCATED_IMAGES``
    stays ``False`` — setting it turns "this file is corrupt" into "here is half
    an image and no error", which is the silent failure this adapter exists to
    prevent. The warning Pillow emits in the band below the hard limit is left as
    a warning: a hundred-megapixel orthomosaic is a plausible input rather than an
    attack, and escalating it would mean mutating a global warning filter.
    """

    def probe(self, content: BinaryIO, *, name: str | None = None) -> ImageMetadata:
        """What this image is, at the dimensions a viewer would show.

        Raises:
            UnsupportedMedia: empty, not an image, not an accepted format, or too large.
            CorruptMedia: an accepted format whose pixels will not decode.
        """
        image, image_format = self._decode(content, _stream_name(content, name))
        with image:
            width, height = image.size
        return ImageMetadata(width=width, height=height, format=image_format)

    def thumbnail(
        self,
        content: BinaryIO,
        *,
        max_edge: int = DEFAULT_THUMBNAIL_MAX_EDGE,
        name: str | None = None,
    ) -> bytes:
        """A small opaque JPEG of this image, at most ``max_edge`` on its longest side.

        Never enlarges: an image already inside the box comes back at its own
        size, because inventing pixels to fill a thumbnail is a lie the gallery
        would then have to display.

        Raises:
            ValueError: ``max_edge`` is below 1. A programming error rather than a
                media one, so it is not translated into the ``MediaError`` family.
            UnsupportedMedia: empty, not an image, not an accepted format, or too large.
            CorruptMedia: an accepted format whose pixels will not decode.
        """
        if max_edge < 1:
            raise ValueError(f"max_edge must be at least 1 pixel, got {max_edge}")

        source = _stream_name(content, name)
        image, _ = self._decode(content, source)
        with image, _decoding(source, _DAMAGED_DATA):
            canvas = _fit(image, max_edge)

        buffer = io.BytesIO()
        canvas.save(buffer, format=_THUMBNAIL_PILLOW_NAME, **_THUMBNAIL_ENCODER)
        return buffer.getvalue()

    def oriented(self, content: BinaryIO, *, name: str | None = None) -> Image.Image:
        """The decoded image as ``probe`` sees it, orientation applied. The caller closes it."""
        image, _ = self._decode(content, _stream_name(content, name))
        return image

    def stills(self, content: BinaryIO, *, name: str | None = None) -> Iterator[DecodedStill]:
        """Every dataset-ready still in this file. See the port docstring.

        The native gate runs before the frame count on purpose: MPO decodes
        with ``n_frames > 1``, and checking frames first would decompose every
        burst photo instead of passing its primary frame through.
        """
        source = _stream_name(content, name)
        image = self._open(_read_all(content), source)

        native = _FORMAT_BY_PILLOW_NAME.get(image.format or "")
        if native is not None:
            image = self._load(image, source)
            with image:
                width, height = image.size
            return iter(
                [DecodedStill(metadata=ImageMetadata(width=width, height=height, format=native))]
            )

        with _decoding(source, _DAMAGED_DATA):
            frames = int(getattr(image, "n_frames", 1))
        if frames > 1:
            with image:
                return iter(self._decomposed(image, source, frames))

        image = self._load(image, source)
        with image, _decoding(source, _DAMAGED_DATA):
            _refuse_deep(image, source)
            flat = _opaque_rgb(image)
        buffer = io.BytesIO()
        flat.save(buffer, format="JPEG", **_STILL_ENCODER)
        return iter(
            [
                DecodedStill(
                    metadata=ImageMetadata(
                        width=flat.width, height=flat.height, format=ImageFormat.JPEG
                    ),
                    payload=buffer.getvalue(),
                )
            ]
        )

    def _decomposed(
        self, image: Image.Image, source: str | None, frames: int
    ) -> list[DecodedStill]:
        """One PNG still per frame — a list, not a generator, on purpose.

        Every frame is decoded and encoded before the caller sees the first
        one, so damage at frame four of six raises with nothing yielded and a
        caller that stores as it consumes leaves no partial file behind. The
        cost is the whole animation's encoded frames in memory at once.
        """
        stills: list[DecodedStill] = []
        elapsed_ms = 0.0
        for index in range(frames):
            with _decoding(source, f"the animation is damaged or truncated at frame {index}"):
                image.seek(index)
                _refuse_deep(image, source)
                frame = _opaque_rgb(image)
                duration_ms = float(image.info.get("duration", 0) or 0)
            buffer = io.BytesIO()
            frame.save(buffer, format="PNG")
            stills.append(
                DecodedStill(
                    metadata=ImageMetadata(
                        width=frame.width, height=frame.height, format=ImageFormat.PNG
                    ),
                    payload=buffer.getvalue(),
                    frame_index=index,
                    frame_timestamp=elapsed_ms / 1000.0,
                )
            )
            elapsed_ms += duration_ms
        return stills

    def _decode(self, content: BinaryIO, source: str | None) -> tuple[Image.Image, ImageFormat]:
        """Open, identify, refuse, decode, orient — in that order.

        The order is the whole method. Identification comes before the decode, so
        no decoder for a format we do not accept is ever pointed at untrusted
        bytes; the decode comes before the dimensions, so a truncated file is
        refused rather than measured.
        """
        image = self._open(_read_all(content), source)

        # Read off the ImageFile before anything transforms it: convert() and the
        # copying form of exif_transpose() both hand back a format of None.
        image_format = _FORMAT_BY_PILLOW_NAME.get(image.format or "")
        if image_format is None:
            found = image.format or "an unrecognized encoding"
            accepted = ", ".join(sorted(member.value for member in ImageFormat))
            image.close()
            raise UnsupportedMedia(
                f"{found} is not accepted; VisionSet reads {accepted}", name=source
            )

        return self._load(image, source), image_format

    def _open(self, data: bytes, source: str | None) -> Image.Image:
        if not data:
            # Otherwise "not a recognizable image", which reads as a format
            # problem. Unsupported, not corrupt: no header claims a format, and
            # the point-cloud reader refuses an empty scan the same way.
            raise UnsupportedMedia("the file is empty (0 bytes)", name=source)
        # A JPEG truncated before its start-of-scan marker fails here rather than at
        # load(): where the cut lands decides which call notices.
        with _decoding(source, "the image header is damaged or truncated"):
            try:
                return Image.open(io.BytesIO(data))
            except UnidentifiedImageError as exc:
                raise UnsupportedMedia("not a recognizable image", name=source) from exc

    def _load(self, image: Image.Image, source: str | None) -> Image.Image:
        """The decoded pixels, upright. ``image`` is closed unless it is what comes back."""
        turned: Image.Image | None = None
        try:
            with _decoding(source, _DAMAGED_DATA):
                turned = upright(image)
        finally:
            if turned is not image:
                image.close()
        return turned
