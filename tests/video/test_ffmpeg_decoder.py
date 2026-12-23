"""The system-decoder adapter, against the real program on tiny synthetic clips.

Skipped where the programs are not installed, unless
``VISIONSET_VIDEO_DECODER_REQUIRED=1`` says they were supposed to be. The path
and availability refusals need no decoder and always run.
"""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PIL import Image

from visionset.kernel.domain import (
    CountedRange,
    TimeRange,
    VideoMetadata,
    VideoProvenance,
    canonical_ranges,
)
from visionset.kernel.errors import VideoDecodeFailed, VideoDecoderUnavailable, VideoNotDecodable
from visionset.kernel.ports import DecodedFrame, FrameRequest, VideoDecoder
from visionset.kernel.services.video_import_service import video_cut
from visionset.video import default_decoder
from visionset.video import ffmpeg_decoder as adapter
from visionset.video.ffmpeg_decoder import FfmpegDecoder, clip_path, locate_programs

REQUIRED_ENV = "VISIONSET_VIDEO_DECODER_REQUIRED"
DECODER, PROBER = adapter.PROGRAMS


def _programs() -> tuple[str, str]:
    try:
        return locate_programs()
    except VideoDecoderUnavailable:
        if os.environ.get(REQUIRED_ENV) == "1":
            raise
        pytest.skip(f"no system video decoder installed ({REQUIRED_ENV}=1 makes this an error)")


@pytest.fixture(scope="module")
def clips(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Synthetic clips made by the same program the adapter runs."""
    program, _ = _programs()
    root = tmp_path_factory.mktemp("clips")

    def make(name: str, *arguments: str) -> Path:
        target = root / name
        subprocess.run(
            [program, "-v", "error", "-nostdin", "-y", *arguments, str(target)],
            check=True,
            capture_output=True,
        )
        return target

    source = "testsrc2=size=160x120:rate=25"
    made = {
        "clip": make("clip.mp4", "-f", "lavfi", "-i", f"{source}:duration=4", "-c:v", "mpeg4"),
        "long": make("long.mp4", "-f", "lavfi", "-i", f"{source}:duration=120", "-c:v", "mpeg4"),
        "audio": make("audio.m4a", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac", "-vn"),
    }
    made["vfr"] = make(
        "vfr.mkv",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=160x120:rate=30:duration=4",
        "-vf",
        "select='lt(n\\,30)+not(mod(n\\,4))'",
        "-fps_mode",
        "vfr",
        "-c:v",
        "mpeg4",
    )
    made["rotated"] = make(
        "rotated.mp4", "-display_rotation", "90", "-i", str(made["clip"]), "-c", "copy"
    )
    made["playlist"] = root / "list.m3u8"
    made["playlist"].write_text(f"#EXTM3U\n#EXTINF:4,\n{made['clip']}\n#EXT-X-ENDLIST\n")
    made["text"] = root / "notes.mp4"
    made["text"].write_text("not a video at all\n")
    return made


def _selection(
    metadata: VideoMetadata,
    fps: float,
    ranges: tuple[TimeRange, ...] = (),
    scale_percent: int = 100,
) -> VideoProvenance:
    return VideoProvenance(
        metadata=metadata,
        extraction_fps=fps,
        ranges=canonical_ranges(ranges, duration_seconds=metadata.duration_seconds),
        scale_percent=scale_percent,
    )


def _counted(metadata: VideoMetadata, *counts: CountedRange) -> VideoProvenance:
    return video_cut(metadata, counts=counts)


def _frame_times(clip: Path) -> list[float]:
    """Every frame's presentation time from the first, read by the probe program directly."""
    _, prober = _programs()
    listed = subprocess.run(
        [
            prober,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "frame=pts_time",
            "-of",
            "csv=p=0",
            str(clip),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    times = sorted(float(value) for value in listed)
    return [time - times[0] for time in times]


def _assert_last_at_or_before(
    frames: list[DecodedFrame], selection: VideoProvenance, clip: Path
) -> None:
    presented = _frame_times(clip)
    for frame in frames:
        requested = selection.requested_timestamp(frame.ordinal)
        at_or_before = [time for time in presented if time <= requested + 1e-6]
        assert frame.source_timestamp == pytest.approx(at_or_before[-1], abs=1e-6)


def _extract(
    decoder: FfmpegDecoder,
    clip: Path,
    selection: VideoProvenance,
    *,
    limit: int = 10_000_000,
    stop: Callable[[], bool] = lambda: False,
) -> list[DecodedFrame]:
    return list(decoder.extract(FrameRequest(clip, selection, limit), stop))


class RecordingDecoder(FfmpegDecoder):
    """Keeps every process it started, so a test can ask whether it was reaped."""

    def __init__(self, **options: float) -> None:
        super().__init__(**options)  # type: ignore[arg-type]
        self.started: list[adapter._Process] = []

    def _spawn(self, argv: list[str], deadline: float) -> adapter._Process:
        process = super()._spawn(argv, deadline)
        self.started.append(process)
        return process


@pytest.fixture
def scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The temporary directory root, so a test can see what was left in it."""
    root = tmp_path / "tmp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    yield root


# --- availability --------------------------------------------------------------


def test_the_default_decoder_satisfies_the_port() -> None:
    assert isinstance(default_decoder(), VideoDecoder)


def test_a_missing_program_names_itself_the_remedy_and_the_override(tmp_path: Path) -> None:
    decoder = FfmpegDecoder(environ={"PATH": str(tmp_path)})
    with pytest.raises(VideoDecoderUnavailable) as refused:
        decoder.identity()
    message = str(refused.value)
    assert DECODER in message
    assert "PATH" in message
    for remedy in ("apt install", "brew install", "winget install", adapter.FFMPEG_ENV):
        assert remedy in message


def test_an_override_that_is_not_a_program_is_named(tmp_path: Path) -> None:
    decoder = FfmpegDecoder(environ={adapter.FFMPEG_ENV: str(tmp_path / "nothing")})
    with pytest.raises(VideoDecoderUnavailable, match=adapter.FFMPEG_ENV):
        decoder.identity()


@pytest.mark.skipif(sys.platform == "win32", reason="a shell script stands in for the program")
def test_a_program_older_than_the_minimum_is_refused(tmp_path: Path) -> None:
    fake = tmp_path / "old"
    fake.write_text(f"#!/bin/sh\necho '{DECODER} version 5.1.2 Copyright'\n")
    fake.chmod(0o755)
    decoder = FfmpegDecoder(environ={adapter.FFMPEG_ENV: str(fake), adapter.FFPROBE_ENV: str(fake)})
    with pytest.raises(VideoDecoderUnavailable, match="too old"):
        decoder.identity()


# --- hostile paths ---------------------------------------------------------------


def test_a_url_or_protocol_is_refused_before_any_program_sees_it() -> None:
    for spelling in [
        "pipe:0",
        "pipe:",
        "concat:a.mp4|b.mp4",
        "http://example.com/clip.mp4",
        "file:/etc/hosts",
    ]:
        with pytest.raises(VideoNotDecodable, match="URL or protocol"):
            clip_path(Path(spelling))


def test_an_option_looking_name_is_only_ever_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(VideoNotDecodable, match="no file"):
        clip_path(Path("-i"))
    (tmp_path / "-i").write_bytes(b"x")
    assert clip_path(Path("-i")) == tmp_path / "-i"
    assert adapter._target(clip_path(Path("-i"))) == f"file:{tmp_path / '-i'}"


def test_a_directory_is_not_a_clip(tmp_path: Path) -> None:
    with pytest.raises(VideoNotDecodable, match="not a regular file"):
        clip_path(tmp_path)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFOs here")
def test_a_fifo_is_not_a_clip(tmp_path: Path) -> None:
    fifo = tmp_path / "clip.mp4"
    os.mkfifo(fifo)
    with pytest.raises(VideoNotDecodable, match="not a regular file"):
        clip_path(fifo)


def test_a_playlist_that_opens_other_files_is_refused(clips: dict[str, Path]) -> None:
    with pytest.raises(VideoNotDecodable):
        FfmpegDecoder().probe(clips["playlist"])


def test_a_file_that_is_not_video_is_refused(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    with pytest.raises(VideoNotDecodable) as refused:
        decoder.probe(clips["text"])
    assert str(clips["text"].parent) not in str(refused.value)
    with pytest.raises(VideoNotDecodable, match="no video stream"):
        decoder.probe(clips["audio"])


# --- probing and extracting ------------------------------------------------------


def test_probe_answers_in_the_browsers_shape(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    assert decoder.probe(clips["clip"]) == VideoMetadata(
        width=160, height=120, fps=25.0, duration_seconds=4.0, codec="mpeg4"
    )
    rotated = decoder.probe(clips["rotated"])
    assert (rotated.width, rotated.height) == (120, 160)


def test_every_grid_point_is_the_last_frame_at_or_before_it(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    metadata = decoder.probe(clips["clip"])
    frames = _extract(decoder, clips["clip"], _selection(metadata, 3.0))

    assert [frame.ordinal for frame in frames] == list(range(12))
    for frame in frames:
        grid = frame.ordinal / 3.0
        assert grid - 1 / 25 < frame.source_timestamp <= grid + 1e-9
        assert round(frame.source_timestamp * 25, 6).is_integer()
        assert Image.open(io.BytesIO(frame.content)).size == (160, 120)
    assert [frame.source_timestamp for frame in frames[:4]] == pytest.approx([0, 0.32, 0.64, 1.0])


def test_the_same_identity_draws_the_same_bytes(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    selection = _selection(decoder.probe(clips["clip"]), 5.0)

    def digests() -> list[str]:
        return [
            hashlib.sha256(f.content).hexdigest()
            for f in _extract(decoder, clips["clip"], selection)
        ]

    assert digests() == digests()
    assert FfmpegDecoder().identity() == decoder.identity()


def test_ranges_and_scale_select_exactly_the_sessions_grid(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    selection = _selection(
        decoder.probe(clips["clip"]),
        3.0,
        ranges=(TimeRange(start_seconds=1.0, end_seconds=2.6),),
        scale_percent=50,
    )
    frames = _extract(decoder, clips["clip"], selection)

    assert [frame.ordinal for frame in frames] == [3, 4, 5, 6, 7]
    assert frames[0].source_timestamp == pytest.approx(1.0)
    assert Image.open(io.BytesIO(frames[0].content)).size == (80, 60)


def test_a_rotated_clip_is_drawn_as_displayed(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    selection = _selection(decoder.probe(clips["rotated"]), 1.0)
    frames = _extract(decoder, clips["rotated"], selection)
    assert {Image.open(io.BytesIO(frame.content)).size for frame in frames} == {(120, 160)}


def test_a_frame_over_the_ceiling_fails_the_extraction(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    selection = _selection(decoder.probe(clips["clip"]), 1.0)
    with pytest.raises(VideoDecodeFailed, match="ceiling"):
        _extract(decoder, clips["clip"], selection, limit=500)


def test_rate_ranges_with_a_gap_draw_only_their_grid_points(clips: dict[str, Path]) -> None:
    decoder = FfmpegDecoder()
    selection = _selection(
        decoder.probe(clips["clip"]),
        5.0,
        ranges=(
            TimeRange(start_seconds=2.0, end_seconds=3.0),
            TimeRange(start_seconds=0.0, end_seconds=0.6),
            TimeRange(start_seconds=0.4, end_seconds=1.0),
        ),
    )
    frames = _extract(decoder, clips["clip"], selection)

    assert [frame.ordinal for frame in frames] == [0, 1, 2, 3, 4, 10, 11, 12, 13, 14]
    _assert_last_at_or_before(frames, selection, clips["clip"])


# --- exact counts -----------------------------------------------------------------


def test_counts_draw_the_last_frame_at_or_before_each_requested_time(
    clips: dict[str, Path],
) -> None:
    decoder = FfmpegDecoder()
    selection = _counted(
        decoder.probe(clips["clip"]),
        CountedRange(start_seconds=0.0, end_seconds=1.0, count=5),
        CountedRange(start_seconds=2.02, end_seconds=3.5, count=3),
    )
    frames = _extract(decoder, clips["clip"], selection)

    assert len(frames) == 8
    assert [frame.ordinal for frame in frames] == [
        ordinal for ordinal, _ in selection.sample_times()
    ]
    assert [selection.requested_timestamp(frame.ordinal) for frame in frames][5:] == (
        pytest.approx([2.02, 2.513333, 3.006667], abs=1e-6)
    )
    _assert_last_at_or_before(frames, selection, clips["clip"])
    assert frames[5].source_timestamp == pytest.approx(2.0)


def test_counts_on_a_variable_rate_clip_follow_its_real_timestamps(
    clips: dict[str, Path],
) -> None:
    decoder = FfmpegDecoder()
    selection = _counted(
        decoder.probe(clips["vfr"]),
        CountedRange(start_seconds=0.0, end_seconds=0.5, count=10),
        CountedRange(start_seconds=1.5, end_seconds=3.5, count=7),
    )
    frames = _extract(decoder, clips["vfr"], selection)

    assert len(frames) == 17
    _assert_last_at_or_before(frames, selection, clips["vfr"])
    later = [frame.source_timestamp for frame in frames[10:]]
    assert later == sorted(later) and len(set(later)) == 7


def test_a_count_denser_than_the_clip_is_refused_before_any_frame_is_decoded(
    clips: dict[str, Path],
) -> None:
    decoder = RecordingDecoder()
    selection = _counted(
        decoder.probe(clips["clip"]),
        CountedRange(start_seconds=0.0, end_seconds=1.0, count=30),
    )

    with pytest.raises(VideoDecodeFailed, match="fewer distinct frames"):
        _extract(decoder, clips["clip"], selection)
    assert [p for p in decoder.started if "-stats_enc_pre" in p.process.args] == []


def test_counts_and_the_grid_draw_the_same_frame_as_the_same_bytes(
    clips: dict[str, Path],
) -> None:
    decoder = FfmpegDecoder()
    metadata = decoder.probe(clips["clip"])
    counted = _counted(metadata, CountedRange(count=8))

    def digests(selection: VideoProvenance) -> list[str]:
        return [
            hashlib.sha256(frame.content).hexdigest()
            for frame in _extract(decoder, clips["clip"], selection)
        ]

    assert digests(counted) == digests(counted)
    assert digests(counted) == digests(_selection(metadata, 2.0))


def test_a_large_count_is_drawn_through_a_graph_file(clips: dict[str, Path], scratch: Path) -> None:
    decoder = RecordingDecoder()
    selection = _counted(decoder.probe(clips["long"]), CountedRange(count=1000))
    frames = _extract(decoder, clips["long"], selection)

    assert len(frames) == 1000
    [process] = [p for p in decoder.started if "-stats_enc_pre" in p.process.args]
    assert sum(len(argument) for argument in process.process.args) < 4096
    assert list(scratch.iterdir()) == []


def test_cancelling_a_counted_extraction_kills_and_reaps_the_process(
    clips: dict[str, Path], scratch: Path
) -> None:
    decoder = RecordingDecoder()
    selection = _counted(decoder.probe(clips["long"]), CountedRange(count=200))
    seen: list[int] = []
    for frame in decoder.extract(
        FrameRequest(clips["long"], selection, 10_000_000), lambda: len(seen) >= 3
    ):
        seen.append(frame.ordinal)

    assert seen == [0, 1, 2]
    [process] = [p for p in decoder.started if "-stats_enc_pre" in p.process.args]
    assert process.process.returncode is not None
    assert list(scratch.iterdir()) == []


# --- releasing what was started --------------------------------------------------


def test_cancelling_kills_and_reaps_the_process_and_removes_its_files(
    clips: dict[str, Path], scratch: Path
) -> None:
    decoder = RecordingDecoder()
    selection = _selection(decoder.probe(clips["long"]), 25.0)
    seen: list[int] = []
    frames = decoder.extract(
        FrameRequest(clips["long"], selection, 10_000_000), lambda: len(seen) >= 3
    )
    for frame in frames:
        seen.append(frame.ordinal)

    assert seen == [0, 1, 2]
    [process] = [p for p in decoder.started if "-stats_enc_pre" in p.process.args]
    assert process.process.returncode is not None
    assert list(scratch.iterdir()) == []


def test_closing_the_iterator_early_kills_and_reaps_the_process(
    clips: dict[str, Path], scratch: Path
) -> None:
    decoder = RecordingDecoder()
    selection = _selection(decoder.probe(clips["long"]), 25.0)
    frames = decoder.extract(FrameRequest(clips["long"], selection, 10_000_000), lambda: False)
    next(frames)
    frames.close()

    [process] = [p for p in decoder.started if "-stats_enc_pre" in p.process.args]
    assert process.process.returncode is not None
    assert list(scratch.iterdir()) == []


def test_an_extraction_past_its_time_bound_fails_and_cleans_up(
    clips: dict[str, Path], scratch: Path
) -> None:
    decoder = RecordingDecoder(timeout_floor_seconds=0.0, timeout_per_clip_second=0.0)
    selection = _selection(decoder.probe(clips["long"]), 25.0)
    with pytest.raises(VideoDecodeFailed, match="time bound"):
        _extract(decoder, clips["long"], selection)

    [process] = [p for p in decoder.started if "-stats_enc_pre" in p.process.args]
    assert process.process.returncode is not None
    assert list(scratch.iterdir()) == []


def test_the_frame_stream_is_cut_by_markers_not_by_byte_search() -> None:
    def jpeg(seed: int) -> bytes:
        buffer = io.BytesIO()
        Image.new("RGB", (16, 16), (seed, 40, 200)).save(
            buffer, format="JPEG", comment=b"ends early? \xff\xd9 no"
        )
        return buffer.getvalue()

    first, second = jpeg(10), jpeg(220)
    assert b"\xff\xd9" in first[:-2]
    splitter = adapter._JpegSplitter(limit=1_000_000)
    stream = first + second
    images = [
        image for at in range(0, len(stream), 7) for image in splitter.feed(stream[at : at + 7])
    ]
    assert images == [first, second]
    assert not splitter.pending
