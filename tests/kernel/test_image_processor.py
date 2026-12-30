"""The image processor: what it accepts, what it refuses, and what it promises.

Three properties are pinned here and they are worth keeping apart.

The first is **refusal**. Every bad file this adapter can be handed comes back as a
`VisionSetError` that names the item, because an ingest run will do this over thousands of
files and a per-file failure has to be recorded against the one file it belongs to. "Bad" has
three shapes with three different decoder paths — a text file fails at `Image.open`, a
truncated image fails at `load()`, and a GIF fails neither but is declined anyway — so the
refusal tests walk all three rather than trusting one to stand for the others.

The second is **orientation**. The dimensions reported are as-displayed: what a viewer shows
and what an annotator's pixel coordinates will be in, never what the pixel array happens to be
stored as. All eight EXIF values are swept, because the four that swap the edges and the four
that do not are exactly what a hand-rolled tag reader gets wrong.

The third is **determinism**, and it is the one with a caveat. Two runs on one machine produce
byte-identical thumbnails; two machines with different Pillow or libjpeg builds need not. So
every assertion here is about *repeatability* and none is about a literal hash. What a
thumbnail cache gets out of this is a key, not an identity.

Two practical notes for anyone adding a case. `Image.thumbnail` never enlarges, and the fixture
default is 32x24, so every scaling test has to ask for a bigger source explicitly. And the
composition tests at the bottom live here rather than in `test_workspace_service.py`, following
the event bus: the port's own file is where "can this be injected?" is asked.
"""

from __future__ import annotations

import io
import struct
from collections.abc import Callable, Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image, ImageOps
from PIL.PngImagePlugin import PngImageFile
from tests.fixtures.media import (
    DEFAULT_IMAGE_SIZE,
    TRUNCATIONS,
    write_corrupt_image,
    write_empty_file,
    write_exif_rotated_image,
    write_image,
    write_image_in_unsupported_format,
    write_jpeg_with_a_mistyped_exif_tag,
    write_multi_picture_jpeg,
    write_png_with_a_short_ihdr,
    write_ppm_with_a_bad_header,
    write_truncated_image,
    write_unsupported_file,
)

from visionset.kernel.adapters import PillowImageProcessor
from visionset.kernel.adapters.pillow_image_processor import (
    _FORMAT_BY_PILLOW_NAME,
    _THUMBNAIL_ENCODER,
    _THUMBNAIL_PILLOW_NAME,
    exif_orientation,
    upright,
)
from visionset.kernel.domain import DecodedStill, ImageFormat, ImageMetadata
from visionset.kernel.errors import CorruptMedia, MediaError, UnsupportedMedia
from visionset.kernel.ports import DEFAULT_THUMBNAIL_MAX_EDGE, THUMBNAIL_FORMAT, ImageProcessor
from visionset.kernel.services import WorkspaceService

#: A source large enough that a 256px thumbnail is a genuine reduction.
_LARGE = (600, 400)


def _probe(path: Path, **kwargs: str) -> ImageMetadata:
    with path.open("rb") as handle:
        return PillowImageProcessor().probe(handle, **kwargs)


def _thumbnail(path: Path, **kwargs: int) -> bytes:
    with path.open("rb") as handle:
        return PillowImageProcessor().thumbnail(handle, **kwargs)


def _decoded(thumbnail: bytes) -> Image.Image:
    return Image.open(io.BytesIO(thumbnail))


class _OneShotStream(io.RawIOBase):
    """A readable, non-seekable stream — a pipe, in the shape a caller would hand over."""

    def __init__(self, payload: bytes) -> None:
        self._buffer = io.BytesIO(payload)

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return False

    def read(self, size: int | None = -1) -> bytes:
        return self._buffer.read(-1 if size is None else size)

    def readall(self) -> bytes:
        return self._buffer.read()


# --- what an image reports ----------------------------------------------------


def test_an_accepted_image_reports_its_dimensions_and_format(tmp_path: Path) -> None:
    for suffix, expected in ((".png", ImageFormat.PNG), (".jpg", ImageFormat.JPEG)):
        metadata = _probe(write_image(tmp_path / f"frame{suffix}", size=(48, 12)))
        assert (metadata.width, metadata.height, metadata.format) == (48, 12, expected)


def test_the_bytes_decide_the_format_not_the_file_extension(tmp_path: Path) -> None:
    """A suffix is a hint for choosing files; what a file *is* comes from decoding it."""
    jpeg = write_image(tmp_path / "real.jpg")
    liar = tmp_path / "liar.png"
    liar.write_bytes(jpeg.read_bytes())

    assert _probe(liar).format is ImageFormat.JPEG


def test_a_multi_picture_jpeg_reports_itself_as_a_jpeg(tmp_path: Path) -> None:
    """What phones write in burst and portrait modes. Refusing it would refuse real cameras."""
    metadata = _probe(write_multi_picture_jpeg(tmp_path / "burst.jpg"))

    assert (metadata.width, metadata.height) == DEFAULT_IMAGE_SIZE
    assert metadata.format is ImageFormat.JPEG


def test_one_open_handle_serves_every_call_and_is_left_open(tmp_path: Path) -> None:
    """The seek-to-0 rule: an ingest hashes, probes and thumbnails one open handle."""
    path = write_image(tmp_path / "frame.png", size=_LARGE)
    processor = PillowImageProcessor()

    with path.open("rb") as handle:
        handle.read()
        first = processor.probe(handle)
        second = processor.probe(handle)
        thumbnail = processor.thumbnail(handle)
        assert handle.closed is False

    assert first == second == ImageMetadata(width=600, height=400, format=ImageFormat.PNG)
    assert _decoded(thumbnail).size == (256, 171)


def test_a_stream_that_cannot_seek_serves_exactly_one_call(tmp_path: Path) -> None:
    """Written down rather than pretended away: rewinding a pipe is not a thing."""
    payload = write_image(tmp_path / "frame.png", size=(48, 12)).read_bytes()
    stream = _OneShotStream(payload)
    processor = PillowImageProcessor()

    metadata = processor.probe(stream, name="pipe")
    assert (metadata.width, metadata.height) == (48, 12)

    with pytest.raises(MediaError):
        processor.probe(stream, name="pipe")


# --- refusals -----------------------------------------------------------------


def test_a_file_that_is_not_an_image_is_refused(tmp_path: Path) -> None:
    path = write_unsupported_file(tmp_path / "notes.txt")

    for call in (_probe, _stills):
        with pytest.raises(UnsupportedMedia, match="not a recognizable image"):
            call(path)


def test_an_image_in_a_format_we_do_not_accept_is_refused(tmp_path: Path) -> None:
    """Decodable and still declined — the branch that is easiest to forget exists.

    The accepted formats are named, so widening ``ImageFormat`` widens the message.
    """
    for image_format in ("BMP", "GIF", "TIFF"):
        path = write_image_in_unsupported_format(tmp_path / "photo.bin", image_format=image_format)
        with pytest.raises(UnsupportedMedia, match=f"{image_format} is not accepted") as caught:
            _probe(path)
        assert all(member.value in str(caught.value) for member in ImageFormat)


def test_a_corrupt_image_is_refused_by_the_probe_and_the_thumbnail(tmp_path: Path) -> None:
    """Two decoder paths: where the cut lands decides which call notices.

    The refusal names the file — which of five thousand — and its reason does not
    repeat it: in an error report the name is a column, not a prefix.
    """
    for suffix in (".png", ".jpg"):
        path = write_corrupt_image(tmp_path / f"broken{suffix}", size=_LARGE)
        with pytest.raises(CorruptMedia, match="damaged or truncated") as caught:
            _probe(path)
        assert caught.value.name == str(path)
        assert path.name in str(caught.value) and path.name not in caught.value.reason
        with pytest.raises(CorruptMedia):
            _thumbnail(path)


def test_an_explicit_name_wins_over_the_streams_own(tmp_path: Path) -> None:
    """The component that knows the provenance decides — a frame reference, not a blob path."""
    path = write_corrupt_image(tmp_path / "blob-ab12cd.png")

    with pytest.raises(CorruptMedia) as caught:
        _probe(path, name="clip.mp4#frame=42")

    assert caught.value.name == "clip.mp4#frame=42"


def test_an_unnamed_stream_is_not_given_a_name_it_does_not_have(tmp_path: Path) -> None:
    with pytest.raises(UnsupportedMedia, match="<unnamed stream>") as caught:
        PillowImageProcessor().probe(io.BytesIO(b"not an image"))

    assert caught.value.name is None


def test_an_empty_file_is_refused_as_empty(tmp_path: Path) -> None:
    """Not "not a recognizable image": that sends the operator after a format problem."""
    path = write_empty_file(tmp_path / "frame.jpg")
    processor = PillowImageProcessor()

    calls: tuple[Callable[[io.BufferedReader], object], ...] = (
        processor.probe,
        processor.thumbnail,
        lambda handle: list(processor.stills(handle)),
    )
    for call in calls:
        with path.open("rb") as handle, pytest.raises(UnsupportedMedia) as caught:
            call(handle)
        assert caught.value.reason == "the file is empty (0 bytes)"
        assert caught.value.name == str(path)


@pytest.mark.parametrize("suffix", [".jpg", ".png"], ids=["jpg", "png"])
def test_every_truncation_shape_is_refused(tmp_path: Path, suffix: str) -> None:
    """Never half an image: ``stills`` is what ingest calls, and it decodes the whole file."""
    for at in TRUNCATIONS:
        path = write_truncated_image(tmp_path / f"cut{suffix}", at=at)

        with path.open("rb") as handle, pytest.raises(MediaError) as caught:
            list(PillowImageProcessor().stills(handle))
            pytest.fail(f"{at} was accepted")

        if at != "header":
            assert isinstance(caught.value, CorruptMedia), at


@pytest.mark.parametrize("write", [write_png_with_a_short_ihdr, write_ppm_with_a_bad_header])
def test_a_decoder_error_of_any_type_is_a_corrupt_file(
    tmp_path: Path, write: Callable[[Path], Path]
) -> None:
    path = write(tmp_path / "broken.img")

    for call in (_probe, _thumbnail, _stills):
        with pytest.raises(CorruptMedia, match="header is damaged") as caught:
            call(path)
        assert caught.value.name == str(path)


@pytest.mark.parametrize("error", [TypeError("t"), AttributeError("a"), struct.error("s")])
def test_an_undocumented_error_from_the_pixel_decoder_is_a_corrupt_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    path = write_image(tmp_path / "a.png")
    monkeypatch.setattr(PngImageFile, "load", Mock(side_effect=error))

    with pytest.raises(CorruptMedia, match="image data is damaged"):
        _stills(path)


def test_running_out_of_memory_is_not_blamed_on_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = write_image(tmp_path / "a.png")
    monkeypatch.setattr(PngImageFile, "load", Mock(side_effect=MemoryError))

    with pytest.raises(MemoryError):
        _stills(path)


# --- orientation --------------------------------------------------------------


def test_only_a_quarter_turn_swaps_the_reported_edges(tmp_path: Path) -> None:
    """All eight EXIF values. Identity, mirror and 180 degrees move the picture, not its shape."""
    for orientation in range(1, 9):
        path = write_image(tmp_path / "turned.jpg", orientation=orientation)
        metadata = _probe(path)
        expected = (24, 32) if orientation >= 5 else DEFAULT_IMAGE_SIZE
        assert (metadata.width, metadata.height) == expected, orientation
        assert metadata.format is ImageFormat.JPEG


def test_a_png_orientation_tag_is_honoured_too(tmp_path: Path) -> None:
    """PNG carries EXIF in an eXIf chunk; the policy is about pictures, not about JPEG."""
    metadata = _probe(write_image(tmp_path / "rotated.png", orientation=6))

    assert (metadata.width, metadata.height) == (24, 32)


def test_a_mistyped_exif_tag_does_not_lose_the_picture_or_its_turn(tmp_path: Path) -> None:
    broken = write_jpeg_with_a_mistyped_exif_tag(tmp_path / "broken.jpg")
    with Image.open(broken) as image, pytest.raises(struct.error):
        ImageOps.exif_transpose(image)

    metadata = _probe(broken)

    assert (metadata.width, metadata.height) == (24, 32)
    with Image.open(broken) as image:
        turned = upright(image)
        expected = image.transpose(Image.Transpose.ROTATE_270)
        assert turned.tobytes() == expected.tobytes()
        assert exif_orientation(turned) == 1


def test_exif_that_cannot_be_read_turns_nothing(tmp_path: Path) -> None:
    path = tmp_path / "garbage.jpg"
    Image.new("RGB", DEFAULT_IMAGE_SIZE).save(path, exif=b"Exif\0\0not a tiff header")

    metadata = _probe(path)

    assert (metadata.width, metadata.height) == DEFAULT_IMAGE_SIZE


# --- thumbnails ---------------------------------------------------------------


def test_a_thumbnail_is_an_opaque_jpeg_whatever_the_source_was(tmp_path: Path) -> None:
    """A palette is converted before the resize: Pillow silently drops to nearest-neighbour."""
    source = write_image(tmp_path / "frame.png", size=_LARGE)
    write_image(tmp_path / "frame.jpg", size=_LARGE)
    Image.open(source).convert("P").save(tmp_path / "palette.png")
    for name in ("frame.png", "frame.jpg", "palette.png"):
        thumbnail = _decoded(_thumbnail(tmp_path / name))
        assert (thumbnail.format, thumbnail.mode, thumbnail.size) == ("JPEG", "RGB", (256, 171))


def test_a_thumbnail_is_a_function_of_the_source_bytes(tmp_path: Path) -> None:
    """The property a content-addressed thumbnail cache dedups on.

    Repeatability, never a hardcoded hash — see the docstring. The third file guards
    the bug where a pinned encoder quietly becomes a constant output.
    """
    first = write_image(tmp_path / "a.png", size=_LARGE, seed=7)
    second = write_image(tmp_path / "b.png", size=_LARGE, seed=7)
    other = write_image(tmp_path / "c.png", size=_LARGE, seed=2)

    assert _thumbnail(first) == _thumbnail(first) == _thumbnail(second)
    assert _thumbnail(first) != _thumbnail(other)


def test_a_thumbnail_is_oriented_and_carries_none_of_the_source_metadata(tmp_path: Path) -> None:
    """A fresh canvas, so an ICC profile riding along cannot become an input to the hash."""
    thumbnail = _decoded(_thumbnail(write_exif_rotated_image(tmp_path / "rotated.jpg")))

    assert thumbnail.size == (24, 32)
    assert dict(thumbnail.getexif()) == {}
    assert "icc_profile" not in thumbnail.info


def test_the_longest_edge_is_the_one_asked_for_and_the_aspect_ratio_is_kept(
    tmp_path: Path,
) -> None:
    for size in ((1000, 400), (400, 1000)):
        path = write_image(tmp_path / "frame.png", size=size)
        for max_edge in (64, DEFAULT_THUMBNAIL_MAX_EDGE):
            width, height = _decoded(_thumbnail(path, max_edge=max_edge)).size
            assert max(width, height) == max_edge
            assert abs(width / height - size[0] / size[1]) < 0.05

    assert DEFAULT_THUMBNAIL_MAX_EDGE == 256
    assert _thumbnail(path) == _thumbnail(path, max_edge=DEFAULT_THUMBNAIL_MAX_EDGE)


def test_an_image_smaller_than_the_limit_is_not_enlarged(tmp_path: Path) -> None:
    """Inventing pixels to fill a preview is a lie the gallery would then have to display."""
    path = write_image(tmp_path / "tiny.png")

    assert _decoded(_thumbnail(path)).size == DEFAULT_IMAGE_SIZE


def test_a_transparent_image_is_composited_onto_an_opaque_background(tmp_path: Path) -> None:
    """Not ``convert("RGB")``, which keeps whatever colour hid under a transparent pixel."""
    path = tmp_path / "logo.png"
    source = Image.new("RGBA", _LARGE, (255, 0, 0, 0))
    source.save(path)

    thumbnail = _decoded(_thumbnail(path))

    assert thumbnail.mode == "RGB"
    assert thumbnail.getpixel((0, 0)) == (255, 255, 255)


@pytest.mark.parametrize("transparent", [None, 0], ids=["opaque", "transparent-black"])
def test_a_16_bit_greyscale_png_previews_at_its_full_range(
    tmp_path: Path, transparent: int | None
) -> None:
    path = tmp_path / "deep.png"
    shades = [0, 4095, 32768, 65535]
    row = struct.pack("<64H", *(shade for shade in shades for _ in range(16)))
    options = {} if transparent is None else {"transparency": transparent}
    Image.frombytes("I;16", (64, 16), row * 16).save(path, **options)

    preview = _decoded(_thumbnail(path)).convert("L")

    seen = [preview.getpixel((8 + 16 * index, 8)) for index in range(4)]
    assert seen == pytest.approx([0 if transparent is None else 255, 16, 128, 255], abs=2)


def test_a_max_edge_below_one_is_a_programming_error(tmp_path: Path) -> None:
    """A ``ValueError``, deliberately outside the ``MediaError`` family an ingest catches."""
    path = write_image(tmp_path / "frame.png")

    with pytest.raises(ValueError, match="max_edge must be at least 1"):
        _thumbnail(path, max_edge=0)


# --- the limits this adapter does not move ------------------------------------


def test_an_image_with_too_many_pixels_names_itself_in_the_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused off the header, before a decoder runs — and no bomb file is generated to prove it."""
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)
    path = write_image(tmp_path / "huge.png")

    with pytest.raises(UnsupportedMedia, match="huge.png"):
        _probe(path)


def test_the_adapter_leaves_pillows_process_wide_safety_settings_alone() -> None:
    """Raising the pixel limit is the embedding program's call, and truncated loading
    would turn every corruption test green while breaking the product."""
    from PIL import ImageFile

    assert Image.MAX_IMAGE_PIXELS is not None
    assert ImageFile.LOAD_TRUNCATED_IMAGES is False


# --- the port -----------------------------------------------------------------
def test_every_decoder_name_maps_to_an_accepted_format() -> None:
    """The mechanism behind "extend the list deliberately": two edits, tied by this line."""
    assert set(_FORMAT_BY_PILLOW_NAME.values()) == set(ImageFormat)
    assert _FORMAT_BY_PILLOW_NAME[_THUMBNAIL_PILLOW_NAME] is THUMBNAIL_FORMAT


def test_the_thumbnail_encoder_arguments_are_pinned() -> None:
    """A change detector on purpose: moving a value here moves every stored thumbnail key."""
    assert _THUMBNAIL_ENCODER == {
        "quality": 85,
        "subsampling": 0,
        "optimize": False,
        "progressive": False,
    }


# --- composition --------------------------------------------------------------


class _NullImageProcessor:
    """A stand-in that decodes nothing — enough to prove the seam, and nothing more."""

    def probe(self, content: io.IOBase, *, name: str | None = None) -> ImageMetadata:
        return ImageMetadata(width=1, height=1, format=ImageFormat.PNG)

    def thumbnail(
        self,
        content: io.IOBase,
        *,
        max_edge: int = DEFAULT_THUMBNAIL_MAX_EDGE,
        name: str | None = None,
    ) -> bytes:
        return b""

    def stills(self, content: io.IOBase, *, name: str | None = None) -> Iterator[DecodedStill]:
        return iter(())


def test_a_workspace_exposes_an_image_processor_by_default(tmp_path: Path) -> None:
    with WorkspaceService.init(tmp_path / "ws") as workspace:
        assert isinstance(workspace.image_processor, ImageProcessor)
        assert isinstance(workspace.image_processor, PillowImageProcessor)


def test_an_image_processor_can_be_injected_at_init_and_at_open(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    for enter in (WorkspaceService.init, WorkspaceService.open):
        with enter(root, image_processor_factory=_NullImageProcessor) as workspace:
            assert isinstance(workspace.image_processor, _NullImageProcessor)


# --- stills: accept what Pillow decodes, normalized to JPEG and PNG ------------


def _stills(path: Path) -> list[DecodedStill]:
    with path.open("rb") as handle:
        return list(PillowImageProcessor().stills(handle, name=str(path)))


def test_a_native_jpeg_or_png_passes_through_with_no_payload(tmp_path: Path) -> None:
    for image_format in (ImageFormat.JPEG, ImageFormat.PNG):
        path = tmp_path / "native"
        Image.new("RGB", (32, 24), (200, 10, 10)).save(path, format=image_format.name)

        (still,) = _stills(path)

        assert (still.payload, still.frame_index, still.frame_timestamp) == (None, None, None)
        assert still.metadata == ImageMetadata(width=32, height=24, format=image_format)


def test_a_webp_or_an_heic_arrives_as_a_repeatable_jpeg_payload(tmp_path: Path) -> None:
    for image_format in ("WEBP", "HEIF"):
        path = tmp_path / "photo"
        Image.new("RGB", (32, 24), (10, 10, 200)).save(path, format=image_format)

        (still,) = _stills(path)

        assert still.payload is not None
        assert still.metadata.format is ImageFormat.JPEG
        decoded = _decoded(still.payload)
        assert (decoded.format, decoded.size) == ("JPEG", (32, 24))
        assert _stills(path)[0].payload == still.payload


@pytest.mark.parametrize(
    ("mode", "image_format", "named"),
    [
        ("I;16", "TIFF", "16-bit"),
        ("I;16B", "TIFF", "16-bit"),
        ("I;16", "JPEG2000", "16-bit"),
        ("I", "TIFF", "integer"),
        ("I", "PPM", "integer"),
        ("F", "TIFF", "floating-point"),
    ],
)
def test_greyscale_deeper_than_8_bits_is_refused_rather_than_clipped(
    tmp_path: Path, mode: str, image_format: str, named: str
) -> None:
    path = tmp_path / "deep"
    Image.new(mode, (32, 24), 1).save(path, format=image_format)

    with pytest.raises(UnsupportedMedia, match=f"{named} greyscale deeper than 8 bits") as refusal:
        _stills(path)

    assert refusal.value.name == str(path)


def test_a_deep_page_refuses_the_whole_file(tmp_path: Path) -> None:
    path = tmp_path / "pages.tiff"
    pages = [Image.new("L", (8, 8), 90), Image.new("I;16", (8, 8), 40_000)]
    pages[0].save(path, save_all=True, append_images=pages[1:])

    with pytest.raises(UnsupportedMedia, match="16-bit greyscale"):
        _stills(path)


def test_an_oriented_webp_is_transposed_before_encoding(tmp_path: Path) -> None:
    path = tmp_path / "turned.webp"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (32, 24), (1, 2, 3)).save(path, format="WEBP", exif=exif)

    (still,) = _stills(path)

    assert (still.metadata.width, still.metadata.height) == (24, 32)


def test_transparency_composites_onto_white(tmp_path: Path) -> None:
    path = tmp_path / "logo.webp"
    Image.new("RGBA", (8, 8), (255, 0, 0, 0)).save(path, format="WEBP", lossless=True)

    (still,) = _stills(path)

    assert still.payload is not None
    assert _decoded(still.payload).getpixel((4, 4)) == (255, 255, 255)


def _animated_gif(path: Path, frames: int, *, duration_ms: int = 100) -> None:
    shades = [Image.new("L", (16, 12), 30 + i * 40) for i in range(frames)]
    shades[0].save(
        path, format="GIF", save_all=True, append_images=shades[1:], duration=duration_ms
    )


def test_an_animated_gif_decomposes_into_timed_png_frames_in_order(tmp_path: Path) -> None:
    path = tmp_path / "anim.gif"
    _animated_gif(path, frames=3, duration_ms=250)

    stills = _stills(path)

    assert [still.frame_index for still in stills] == [0, 1, 2]
    # Elapsed time before each frame.
    assert [still.frame_timestamp for still in stills] == [0.0, 0.25, 0.5]
    assert all(still.metadata.format is ImageFormat.PNG for still in stills)
    payloads = [still.payload for still in stills]
    assert all(payload is not None for payload in payloads)
    assert all(_decoded(payload).format == "PNG" for payload in payloads if payload is not None)


def test_a_single_frame_gif_is_one_converted_jpeg(tmp_path: Path) -> None:
    path = tmp_path / "static.gif"
    Image.new("P", (16, 12), 40).save(path, format="GIF")

    (still,) = _stills(path)

    assert still.frame_index is None
    assert still.metadata.format is ImageFormat.JPEG


def test_a_multi_picture_jpeg_still_passes_through_whole(tmp_path: Path) -> None:
    """MPO reports n_frames > 1; the native gate must win or every burst photo decomposes."""
    path = write_multi_picture_jpeg(tmp_path / "burst.jpg")

    (still,) = _stills(path)

    assert still.payload is None
    assert still.metadata.format is ImageFormat.JPEG


def test_a_truncated_animation_yields_nothing_and_says_corrupt(tmp_path: Path) -> None:
    path = tmp_path / "cut.gif"
    _animated_gif(path, frames=6)
    whole = path.read_bytes()
    path.write_bytes(whole[: len(whole) - len(whole) // 3])

    with pytest.raises(CorruptMedia):
        _stills(path)
