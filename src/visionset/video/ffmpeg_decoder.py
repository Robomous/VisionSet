# usage: from visionset.video.ffmpeg_decoder import FfmpegDecoder
"""The system FFmpeg, driven as a subprocess, behind ``kernel.ports.VideoDecoder``.

The only module allowed to name the ffmpeg and ffprobe programs (the two
decoder guards in ``tests/`` exempt this file by path). Nothing here runs at
import or construction: a program starts only when a caller asks to probe or
extract a clip.

Frame selection is FFmpeg's ``fps`` filter with ``round=up`` over timestamps
rebased to the first frame: output ``k`` is the last frame whose presentation
time is at or before ``k / extraction_fps``, compared in exact rationals. That is
the browser materializer's rule. The frame's own presentation time is read back
through ``-stats_enc_pre`` (FFmpeg 6.1+), never inferred.

An exact-count cut applies the same rule to an explicit list of requested times.
The stream's packet timestamps are read first, each requested time is resolved
here, in exact rationals, to the last frame presented at or before it, and the
``select`` filter passes exactly those frame numbers. Every drawn frame's
presentation time is checked against the one resolved for it. Two requests that
resolve to one frame are refused before any frame is decoded: the clip holds
fewer distinct frames there than were asked for.

Determinism: one thread for decoding, filtering and encoding, a fixed scaler, a
fixed JPEG quantizer and bit-exact output, so a given FFmpeg build draws the
same bytes for the same file and selection. The build and those settings are
the :class:`DecoderIdentity` recorded on the source.
"""

from __future__ import annotations

import bisect
import json
import math
import os
import queue
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from collections.abc import Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import IO, Any, Final

from visionset.kernel.domain import VideoMetadata, VideoProvenance
from visionset.kernel.errors import VideoDecodeFailed, VideoDecoderUnavailable, VideoNotDecodable
from visionset.kernel.ports import (
    DecodedFrame,
    DecoderIdentity,
    FrameRequest,
    ShouldStop,
    names_a_protocol,
)

FFMPEG: Final = "ffmpeg"
FFPROBE: Final = "ffprobe"
PROGRAMS: Final = (FFMPEG, FFPROBE)
FFMPEG_ENV: Final = "VISIONSET_FFMPEG"
FFPROBE_ENV: Final = "VISIONSET_FFPROBE"
MINIMUM_VERSION: Final = (6, 1)
FILE_OPTION_VERSION: Final = (7, 0)
"""From here an option's value can be read from a file as ``-/filter:v``; before
it, only the since-deprecated ``-filter_script:v`` can."""

INSTALL_HINT: Final = (
    "Install FFmpeg 6.1 or newer with `sudo apt install ffmpeg` (Debian, Ubuntu),"
    " `brew install ffmpeg` (macOS) or `winget install ffmpeg` (Windows), or set"
    f" {FFMPEG_ENV} and {FFPROBE_ENV} to the full paths of the two programs."
    " Video can also be imported in the browser, which needs none of this."
)

DEMUXERS: Final = "mov,mp4,matroska,webm,avi,mpegts,mpeg,flv,asf,ogg,ivf"
"""Containers a clip may arrive in. Playlists, concat lists and image sequences,
which open further files, are not among them."""

THREADS: Final = 1
JPEG_QSCALE: Final = 2
SCALE_FLAGS: Final = "bicubic"
PIXEL_FORMAT: Final = "yuvj420p"
CONFIG: Final = (
    f"select=fps-up;scale={SCALE_FLAGS};qscale={JPEG_QSCALE};threads={THREADS};"
    f"pix={PIXEL_FORMAT};bitexact"
)

TIMEOUT_FLOOR_SECONDS: Final = 120.0
TIMEOUT_PER_CLIP_SECOND: Final = 10.0
PROBE_TIMEOUT_SECONDS: Final = 300.0
STDERR_LIMIT: Final = 16 * 1024
READ_CHUNK: Final = 64 * 1024
QUEUE_DEPTH: Final = 32
POLL_SECONDS: Final = 0.1
STATS_WAIT_SECONDS: Final = 10.0
PROBE_OUTPUT_LIMIT: Final = 1024 * 1024

_VERSION = re.compile(r"^n?(\d+)\.(\d+)")
_CODEC_NAMES: Final[Mapping[str, str]] = {"h264": "avc"}
"""FFmpeg's codec names where the browser's differ, so provenance reads the same."""


def locate_programs(environ: Mapping[str, str] | None = None) -> tuple[str, str]:
    """The two programs' paths, from the environment override or ``PATH``.

    Raises:
        VideoDecoderUnavailable: either program is missing or not executable.
    """
    env = os.environ if environ is None else environ
    return _locate(FFMPEG, FFMPEG_ENV, env), _locate(FFPROBE, FFPROBE_ENV, env)


def _locate(program: str, variable: str, environ: Mapping[str, str]) -> str:
    configured = environ.get(variable)
    if configured:
        candidate = Path(configured)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        raise VideoDecoderUnavailable(
            f"server-side video ingest uses {program}, and {variable} does not name an"
            f" executable file. {INSTALL_HINT}"
        )
    found = shutil.which(program, path=environ.get("PATH"))
    if found is None:
        raise VideoDecoderUnavailable(
            f"server-side video ingest needs the {program} program, and it is not on PATH."
            f" {INSTALL_HINT}"
        )
    return found


def clip_path(path: Path) -> Path:
    """The absolute regular file a decoder may be pointed at.

    A URL, a protocol spelling (``pipe:``, ``concat:``) and anything that is not a
    regular file (a directory, a FIFO, a device) are refused before any program
    sees them; the result is later passed as ``file:<absolute path>``, which no
    program option parser or protocol prefix can claim.

    Raises:
        VideoNotDecodable: the path is not an existing regular file.
    """
    text = str(path)
    name = path.name or text
    if names_a_protocol(text):
        raise VideoNotDecodable("a URL or protocol is not a file on this machine", name=name)
    try:
        resolved = path.resolve(strict=True)
        mode = resolved.stat().st_mode
    except (OSError, RuntimeError) as exc:
        raise VideoNotDecodable("there is no file at this path", name=name) from exc
    if not stat.S_ISREG(mode):
        raise VideoNotDecodable("not a regular file", name=name)
    return resolved


def _target(path: Path) -> str:
    return f"file:{path}"


def _ratio(text: object) -> Fraction | None:
    if not isinstance(text, str) or "/" not in text:
        return None
    numerator, _, denominator = text.partition("/")
    try:
        value = Fraction(int(numerator), int(denominator))
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def _rate(fps: float) -> Fraction:
    """The extraction rate as the decimal a person typed, not its binary expansion."""
    return Fraction(repr(fps))


class _Process:
    """One program run: stdout as bounded chunks, stderr kept to a bounded tail.

    Started in its own process group so a kill reaches anything it started, and
    always reaped by :meth:`close`.
    """

    def __init__(self, argv: list[str], *, deadline: float) -> None:
        self.deadline = deadline
        self.stopped = False
        self._closing = threading.Event()
        self._chunks: queue.Queue[bytes | None] = queue.Queue(maxsize=QUEUE_DEPTH)
        self._stderr: deque[bytes] = deque()
        self._stderr_size = 0
        options: dict[str, Any] = {}
        if os.name == "posix":
            options["start_new_session"] = True
        elif sys.platform == "win32":
            options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        try:
            self.process = subprocess.Popen(  # noqa: S603 - argv list, never a shell
                argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                **options,  # type: ignore[call-overload]
            )
        except OSError as exc:
            raise VideoDecoderUnavailable(
                f"the program at {argv[0]!r} could not be started ({exc.strerror}). {INSTALL_HINT}"
            ) from exc
        assert self.process.stdout is not None and self.process.stderr is not None
        self._threads = [
            threading.Thread(target=self._pump, args=(self.process.stdout,), daemon=True),
            threading.Thread(target=self._drain, args=(self.process.stderr,), daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def _pump(self, stream: IO[bytes]) -> None:
        while True:
            data = stream.read1(READ_CHUNK) if hasattr(stream, "read1") else stream.read(READ_CHUNK)
            item = data or None
            while not self._closing.is_set():
                try:
                    self._chunks.put(item, timeout=POLL_SECONDS)
                    break
                except queue.Full:
                    continue
            if item is None or self._closing.is_set():
                return

    def _drain(self, stream: IO[bytes]) -> None:
        for line in iter(lambda: stream.read(4096), b""):
            self._stderr.append(line)
            self._stderr_size += len(line)
            while self._stderr_size > STDERR_LIMIT and len(self._stderr) > 1:
                self._stderr_size -= len(self._stderr.popleft())

    def chunks(self, should_stop: ShouldStop | None = None) -> Iterator[bytes]:
        """Stdout until it ends; stops early (``stopped``) when asked, refuses past the deadline."""
        while True:
            if should_stop is not None and should_stop():
                self.stopped = True
                return
            if time.monotonic() > self.deadline:
                raise _TimedOut
            try:
                item = self._chunks.get(timeout=POLL_SECONDS)
            except queue.Empty:
                continue
            if item is None:
                return
            yield item

    def alive(self) -> bool:
        return self.process.poll() is None

    def wait(self) -> int:
        remaining = max(0.0, self.deadline - time.monotonic())
        try:
            return self.process.wait(timeout=remaining)
        except subprocess.TimeoutExpired as exc:
            raise _TimedOut from exc

    def stderr(self, *, redact: str | None = None, replacement: str = "") -> str:
        text = b"".join(self._stderr).decode("utf-8", "replace").strip()
        if redact:
            text = text.replace(redact, replacement)
        return text[-2000:]

    def close(self) -> None:
        self._closing.set()
        if self.process.poll() is None:
            try:
                if os.name == "posix":
                    os.killpg(self.process.pid, signal.SIGKILL)
                else:
                    self.process.kill()
            except (ProcessLookupError, PermissionError):
                pass
        self.process.wait()
        for thread in self._threads:
            thread.join(timeout=5)
        for stream in (self.process.stdout, self.process.stderr):
            if stream is not None:
                stream.close()


class _TimedOut(Exception):
    pass


class _JpegSplitter:
    """Cuts a concatenated JPEG stream into whole images by walking its markers.

    Header segments are skipped by their length and entropy-coded data is
    scanned for the next real marker, so a ``0xFFD9`` inside a segment is never
    mistaken for the end of an image. One image may grow to ``limit`` bytes.
    """

    def __init__(self, limit: int) -> None:
        self._buffer = bytearray()
        self._limit = limit
        self._reset()

    def _reset(self) -> None:
        self._position = 0
        self._entropy = False

    @property
    def pending(self) -> bool:
        return bool(self._buffer)

    def feed(self, data: bytes) -> list[bytes]:
        self._buffer += data
        images: list[bytes] = []
        while (end := self._end()) is not None:
            if end > self._limit:
                raise _Malformed(
                    f"a frame of {end} bytes is past {self._limit}, this import's ceiling"
                )
            images.append(bytes(self._buffer[:end]))
            del self._buffer[:end]
            self._reset()
        if len(self._buffer) > self._limit:
            raise _Malformed(f"a frame grew past {self._limit} bytes, this import's ceiling")
        return images

    def _end(self) -> int | None:
        buffer = self._buffer
        if self._position == 0:
            if len(buffer) < 2:
                return None
            if buffer[0] != 0xFF or buffer[1] != 0xD8:
                raise _Malformed("the frame stream is not JPEG")
            self._position = 2
        while True:
            if self._entropy:
                found = buffer.find(b"\xff", self._position)
                if found < 0 or found + 1 >= len(buffer):
                    self._position = len(buffer) if found < 0 else found
                    return None
                following = buffer[found + 1]
                if following == 0x00 or 0xD0 <= following <= 0xD7:
                    self._position = found + 2
                    continue
                if following == 0xFF:
                    self._position = found + 1
                    continue
                self._position = found
                self._entropy = False
            at = self._position
            if at + 2 > len(buffer):
                return None
            if buffer[at] != 0xFF:
                raise _Malformed("a JPEG segment does not start with a marker")
            marker = buffer[at + 1]
            if marker == 0xFF:
                self._position = at + 1
                continue
            if marker == 0xD9:
                return at + 2
            if 0xD0 <= marker <= 0xD7 or marker == 0x01:
                self._position = at + 2
                continue
            if at + 4 > len(buffer):
                return None
            length = (buffer[at + 2] << 8) | buffer[at + 3]
            if length < 2:
                raise _Malformed("a JPEG segment declares an impossible length")
            if at + 2 + length > len(buffer):
                return None
            self._position = at + 2 + length
            if marker == 0xDA:
                self._entropy = True


class _Malformed(Exception):
    pass


class _StatsLines:
    """The per-frame lines FFmpeg writes beside the frames, read as they appear."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._handle: IO[str] | None = None
        self._partial = ""
        self._ready: deque[str] = deque()

    def next(self, process: _Process) -> str:
        waited_until = time.monotonic() + STATS_WAIT_SECONDS
        while not self._ready:
            running = process.alive()
            self._pull()
            if self._ready:
                break
            if not running or time.monotonic() > waited_until:
                raise _Malformed("the decoder produced a frame without its timestamp")
            time.sleep(0.005)
        return self._ready.popleft()

    def _pull(self) -> None:
        if self._handle is None:
            try:
                self._handle = self._path.open(encoding="utf-8")
            except FileNotFoundError:
                return
        text = self._partial + self._handle.read()
        *complete, self._partial = text.split("\n")
        self._ready.extend(line for line in complete if line.strip())

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()


class _Plan:
    """The grid ordinals a selection holds, and the filter that draws exactly them."""

    script = False

    def __init__(self, selection: VideoProvenance) -> None:
        assert selection.extraction_fps is not None
        self.rate = _rate(selection.extraction_fps)
        self.bounds = tuple(
            (start, end) for start, end in selection.position_bounds() if end > start
        )
        self.count = sum(end - start for start, end in self.bounds)
        self.last = max(end for _, end in self.bounds) - 1
        self.width = selection.stored_width
        self.height = selection.stored_height
        self._wanted = self.ordinals()
        self._expected = next(self._wanted, None)
        self._origin: Fraction | None = None

    def ordinals(self) -> Iterator[int]:
        for start, end in self.bounds:
            yield from range(start, end)

    def graph(self) -> str:
        # Ordinal 0 always passes: its presentation time is the origin every
        # other frame's source timestamp is measured from.
        terms = ["eq(n,0)", *(f"between(n,{start},{end - 1})" for start, end in self.bounds)]
        return ",".join(
            (
                "setpts=PTS-STARTPTS",
                f"fps=fps={self.rate.numerator}/{self.rate.denominator}:round=up",
                f"trim=end_frame={self.last + 1}",
                f"select='{'+'.join(terms)}'",
                f"scale={self.width}:{self.height}:flags={SCALE_FLAGS}",
                f"format={PIXEL_FORMAT}",
            )
        )

    def span_seconds(self) -> float:
        return (self.last + 1) / float(self.rate)

    @property
    def done(self) -> bool:
        return self._expected is None

    def match(self, line: str, image: bytes) -> DecodedFrame | None:
        """The frame this image is, or ``None`` for the origin drawn only to measure from."""
        ordinal, presented = self._stamp(line)
        if self._origin is None:
            if ordinal != 0:
                raise _Malformed("the first frame drawn is not the clip's first")
            self._origin = presented
        if ordinal != self._expected:
            if ordinal == 0:
                return None
            raise _Malformed(f"drew grid point {ordinal} where {self._expected} was due")
        self._expected = next(self._wanted, None)
        return DecodedFrame(
            ordinal=ordinal, source_timestamp=float(presented - self._origin), content=image
        )

    def _stamp(self, line: str) -> tuple[int, Fraction]:
        try:
            _, tb, pts, tbi, ptsi = line.split()
            output_time = Fraction(int(pts)) * Fraction(tb)
            presented = Fraction(int(ptsi)) * Fraction(tbi)
        except (ValueError, ZeroDivisionError) as exc:
            raise _Malformed(f"the decoder reported an unreadable timestamp: {line!r}") from exc
        position = output_time * self.rate
        if position.denominator != 1:
            raise _Malformed(f"the decoder drew a frame off the grid: {line!r}")
        return int(position), presented


@dataclass(frozen=True)
class _Sample:
    ordinal: int
    frame: int
    presented: Fraction


class _CountPlan:
    """An exact-count cut's samples resolved to frame numbers, and the filter that draws them.

    ``presented`` is every frame's presentation time in stream time-base units,
    sorted and measured from the first frame.

    Raises:
        VideoDecodeFailed: two requested times resolve to the same frame.
    """

    script = True

    def __init__(
        self,
        selection: VideoProvenance,
        presented: Sequence[int],
        time_base: Fraction,
        clip: Path,
    ) -> None:
        self.width = selection.stored_width
        self.height = selection.stored_height
        samples: list[_Sample] = []
        requested: list[Fraction] = []
        for ordinal, at in selection.sample_times():
            frame = bisect.bisect_right(presented, math.floor(at / time_base)) - 1
            if samples and frame == samples[-1].frame:
                raise VideoDecodeFailed(
                    f"the samples requested at {float(requested[-1])}s and {float(at)}s both"
                    f" fall on the frame presented at {float(presented[frame] * time_base)}s;"
                    " the clip holds fewer distinct frames there than the count asks for",
                    name=clip.name,
                )
            samples.append(_Sample(ordinal, frame, presented[frame] * time_base))
            requested.append(at)
        self.samples = tuple(samples)
        self.count = len(samples)
        self._last_request = requested[-1]
        self._wanted = iter(self.samples)
        self._expected = next(self._wanted, None)
        self._origin: Fraction | None = None

    def graph(self) -> str:
        # Frame 0 always passes, as on the grid: it is the origin presentation
        # times are measured from. The membership test is a balanced tree of
        # comparisons, so each frame costs a logarithm of the sample count.
        runs: list[list[int]] = []
        for sample in self.samples:
            if runs and sample.frame == runs[-1][1] + 1:
                runs[-1][1] = sample.frame
            else:
                runs.append([sample.frame, sample.frame])
        return ",".join(
            (
                "setpts=PTS-STARTPTS",
                f"select='eq(n,0)+{_membership(runs)}'",
                f"scale={self.width}:{self.height}:flags={SCALE_FLAGS}",
                f"format={PIXEL_FORMAT}",
            )
        )

    def span_seconds(self) -> float:
        return float(self._last_request)

    @property
    def done(self) -> bool:
        return self._expected is None

    def match(self, line: str, image: bytes) -> DecodedFrame | None:
        try:
            _, _, _, tbi, ptsi = line.split()
            presented = Fraction(int(ptsi)) * Fraction(tbi)
        except (ValueError, ZeroDivisionError) as exc:
            raise _Malformed(f"the decoder reported an unreadable timestamp: {line!r}") from exc
        origin = self._origin
        if origin is None:
            self._origin = origin = presented
        expected = self._expected
        if expected is not None and presented - origin == expected.presented:
            self._expected = next(self._wanted, None)
            return DecodedFrame(
                ordinal=expected.ordinal,
                source_timestamp=float(expected.presented),
                content=image,
            )
        if presented == origin:
            return None
        due = "no frame" if expected is None else f"the frame at {float(expected.presented)}s"
        raise _Malformed(f"drew the frame at {float(presented - origin)}s where {due} was due")


def _membership(runs: Sequence[Sequence[int]]) -> str:
    if len(runs) == 1:
        first, last = runs[0]
        return f"between(n,{first},{last})"
    middle = len(runs) // 2
    return f"if(lt(n,{runs[middle][0]}),{_membership(runs[:middle])},{_membership(runs[middle:])})"


class FfmpegDecoder:
    """``VideoDecoder`` over the system's ffmpeg and ffprobe programs."""

    def __init__(
        self,
        *,
        environ: Mapping[str, str] | None = None,
        timeout_floor_seconds: float = TIMEOUT_FLOOR_SECONDS,
        timeout_per_clip_second: float = TIMEOUT_PER_CLIP_SECOND,
    ) -> None:
        self._environ = environ
        self._timeout_floor = timeout_floor_seconds
        self._timeout_per_second = timeout_per_clip_second
        self._programs: tuple[str, str] | None = None
        self._identity: DecoderIdentity | None = None

    def identity(self) -> DecoderIdentity:
        self._require()
        assert self._identity is not None
        return self._identity

    def _require(self) -> tuple[str, str]:
        if self._programs is not None:
            return self._programs
        programs = locate_programs(self._environ)
        version = self._version(programs[0])
        self._identity = DecoderIdentity(name=FFMPEG, version=version, config=CONFIG)
        self._programs = programs
        return programs

    def _version(self, program: str) -> str:
        try:
            result = subprocess.run(  # noqa: S603 - argv list, never a shell
                [program, "-hide_banner", "-version"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VideoDecoderUnavailable(
                f"the {FFMPEG} program found did not answer `-version`. {INSTALL_HINT}"
            ) from exc
        words = result.stdout.decode("utf-8", "replace").split()
        if result.returncode != 0 or len(words) < 3 or words[1] != "version":
            raise VideoDecoderUnavailable(
                f"the program found does not identify itself as {FFMPEG}. {INSTALL_HINT}"
            )
        version = words[2]
        match = _VERSION.match(version)
        if match is not None and (int(match[1]), int(match[2])) < MINIMUM_VERSION:
            raise VideoDecoderUnavailable(
                f"{FFMPEG} {version} is too old: server-side video ingest needs"
                f" {MINIMUM_VERSION[0]}.{MINIMUM_VERSION[1]} or newer. {INSTALL_HINT}"
            )
        return version

    # --- probing ----------------------------------------------------------

    def probe(self, path: Path) -> VideoMetadata:
        _, ffprobe = self._require()
        clip = clip_path(path)
        stream = self._stream(ffprobe, clip)
        duration = self._duration(ffprobe, clip, stream)
        width, height = int(stream["width"]), int(stream["height"])
        rotation = stream.get("rotation", 0)
        if abs(int(rotation)) % 180 == 90:
            width, height = height, width
        fps = _ratio(stream.get("avg_frame_rate")) or _ratio(stream.get("r_frame_rate"))
        codec = str(stream.get("codec_name") or "unknown")
        try:
            return VideoMetadata(
                width=width,
                height=height,
                fps=None if fps is None else float(fps),
                duration_seconds=duration,
                codec=_CODEC_NAMES.get(codec, codec),
            )
        except ValueError as exc:
            raise VideoNotDecodable(
                "the video stream reports no usable size or duration", name=clip.name
            ) from exc

    def _probe_argv(self, ffprobe: str, clip: Path, *rest: str) -> list[str]:
        return [
            ffprobe,
            "-v",
            "error",
            "-hide_banner",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            DEMUXERS,
            *rest,
            _target(clip),
        ]

    def _stream(self, ffprobe: str, clip: Path) -> dict[str, Any]:
        argv = self._probe_argv(
            ffprobe,
            clip,
            "-show_entries",
            "stream=index,codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,"
            "time_base:stream_disposition=attached_pic:stream_side_data=rotation",
            "-of",
            "json",
        )
        output = self._run_to_end(argv, clip)
        try:
            streams = json.loads(output).get("streams", [])
        except (ValueError, AttributeError) as exc:
            raise VideoNotDecodable(
                "the decoder could not describe this file", name=clip.name
            ) from exc
        for stream in streams:
            if stream.get("codec_type") != "video":
                continue
            if (stream.get("disposition") or {}).get("attached_pic") == 1:
                continue
            if not stream.get("width") or not stream.get("height"):
                continue
            rotation = 0
            for item in stream.get("side_data_list") or ():
                if isinstance(item, dict) and "rotation" in item:
                    rotation = int(item["rotation"])
            return {**stream, "rotation": rotation}
        raise VideoNotDecodable("the file holds no video stream", name=clip.name)

    def _duration(self, ffprobe: str, clip: Path, stream: Mapping[str, Any]) -> float:
        """First presented frame to the end of the last one, from the packets.

        The browser's ``computeDuration() - getFirstTimestamp()``: read from the
        stream's own packets, so the grid never reaches past its last frame.
        """
        time_base, first, end, _ = self._packets(ffprobe, clip, stream, keep=False)
        return float((end - first) * time_base)

    def _presentations(
        self, ffprobe: str, clip: Path, stream: Mapping[str, Any]
    ) -> tuple[Fraction, list[int]]:
        """The stream's time base, and every frame's presentation time from the first, sorted."""
        time_base, first, _, presented = self._packets(ffprobe, clip, stream, keep=True)
        return time_base, sorted(pts - first for pts in presented)

    def _packets(
        self, ffprobe: str, clip: Path, stream: Mapping[str, Any], *, keep: bool
    ) -> tuple[Fraction, int, int, list[int]]:
        time_base = _ratio(stream.get("time_base"))
        if time_base is None:
            raise VideoNotDecodable("the video stream has no time base", name=clip.name)
        argv = self._probe_argv(
            ffprobe,
            clip,
            "-select_streams",
            str(stream["index"]),
            "-show_entries",
            "packet=pts,duration,flags",
            "-of",
            "csv=p=0",
        )
        process = _Process(argv, deadline=time.monotonic() + PROBE_TIMEOUT_SECONDS)
        first: int | None = None
        end: int | None = None
        presented: list[int] = []
        partial = b""
        try:
            for chunk in process.chunks():
                *lines, partial = (partial + chunk).split(b"\n")
                for line in lines:
                    fields = line.decode("ascii", "replace").strip().split(",")
                    if len(fields) < 3 or "D" in fields[2]:
                        continue
                    try:
                        pts = int(fields[0])
                    except ValueError:
                        continue
                    try:
                        length = int(fields[1])
                    except ValueError:
                        length = 0
                    first = pts if first is None else min(first, pts)
                    end = pts + length if end is None else max(end, pts + length)
                    if keep:
                        presented.append(pts)
            status = process.wait()
        except _TimedOut as exc:
            raise VideoNotDecodable("describing this file took too long", name=clip.name) from exc
        finally:
            process.close()
        if status != 0 or first is None or end is None or end <= first:
            raise VideoNotDecodable("the video stream holds no timed frames", name=clip.name)
        return time_base, first, end, presented

    def _run_to_end(self, argv: list[str], clip: Path) -> bytes:
        process = _Process(argv, deadline=time.monotonic() + PROBE_TIMEOUT_SECONDS)
        output = bytearray()
        try:
            for chunk in process.chunks():
                output += chunk
                if len(output) > PROBE_OUTPUT_LIMIT:
                    raise VideoNotDecodable("the file describes too many streams", name=clip.name)
            status = process.wait()
        except _TimedOut as exc:
            raise VideoNotDecodable("describing this file took too long", name=clip.name) from exc
        finally:
            process.close()
        if status != 0:
            reason = process.stderr(redact=_target(clip), replacement=clip.name)
            raise VideoNotDecodable(
                f"the decoder cannot read this file: {reason or f'exit status {status}'}",
                name=clip.name,
            )
        return bytes(output)

    # --- extraction -------------------------------------------------------

    def extract(
        self, request: FrameRequest, should_stop: ShouldStop
    ) -> Generator[DecodedFrame, None, None]:
        ffmpeg, ffprobe = self._require()
        clip = clip_path(request.path)
        stream = self._stream(ffprobe, clip)
        plan: _Plan | _CountPlan
        if request.selection.counted:
            time_base, presented = self._presentations(ffprobe, clip, stream)
            plan = _CountPlan(request.selection, presented, time_base, clip)
        else:
            plan = _Plan(request.selection)
        deadline = (
            time.monotonic() + self._timeout_floor + self._timeout_per_second * plan.span_seconds()
        )
        with tempfile.TemporaryDirectory(prefix="visionset-video-") as scratch:
            stats_path = Path(scratch) / "frames.txt"
            argv = self._extract_argv(ffmpeg, clip, stream, plan, stats_path)
            process = self._spawn(argv, deadline)
            stats = _StatsLines(stats_path)
            try:
                yield from self._frames(process, stats, plan, request, clip, should_stop)
            finally:
                stats.close()
                process.close()

    def _spawn(self, argv: list[str], deadline: float) -> _Process:
        return _Process(argv, deadline=deadline)

    def _extract_argv(
        self,
        ffmpeg: str,
        clip: Path,
        stream: Mapping[str, Any],
        plan: _Plan | _CountPlan,
        stats_path: Path,
    ) -> list[str]:
        if plan.script:
            script = stats_path.with_name("graph.txt")
            script.write_text(plan.graph(), encoding="utf-8")
            graph = [self._file_option(), _target(script)]
        else:
            graph = ["-vf", plan.graph()]
        return [
            ffmpeg,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-filter_threads",
            str(THREADS),
            "-threads",
            str(THREADS),
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            DEMUXERS,
            "-i",
            _target(clip),
            "-map",
            f"0:{stream['index']}",
            "-an",
            "-sn",
            "-dn",
            *graph,
            "-fps_mode",
            "passthrough",
            "-threads",
            str(THREADS),
            "-c:v",
            "mjpeg",
            "-q:v",
            str(JPEG_QSCALE),
            "-flags:v",
            "+bitexact",
            "-fflags",
            "+bitexact",
            "-stats_enc_pre",
            _target(stats_path),
            "-stats_enc_pre_fmt",
            "{n} {tb} {pts} {tbi} {ptsi}",
            "-f",
            "image2pipe",
            "pipe:1",
        ]

    def _file_option(self) -> str:
        assert self._identity is not None
        match = _VERSION.match(self._identity.version)
        if match is not None and (int(match[1]), int(match[2])) < FILE_OPTION_VERSION:
            return "-filter_script:v"
        return "-/filter:v"

    def _frames(
        self,
        process: _Process,
        stats: _StatsLines,
        plan: _Plan | _CountPlan,
        request: FrameRequest,
        clip: Path,
        should_stop: ShouldStop,
    ) -> Generator[DecodedFrame, None, None]:
        splitter = _JpegSplitter(request.max_frame_bytes)
        delivered = 0
        try:
            for chunk in process.chunks(should_stop):
                for image in splitter.feed(chunk):
                    if should_stop():
                        process.stopped = True
                        return
                    frame = plan.match(stats.next(process), image)
                    if frame is None:
                        continue
                    yield frame
                    delivered += 1
            if process.stopped:
                return
            status = process.wait()
        except _TimedOut as exc:
            raise VideoDecodeFailed(
                f"decoding did not finish within its time bound ({delivered} of"
                f" {plan.count} frames drawn)",
                name=clip.name,
            ) from exc
        except _Malformed as exc:
            raise VideoDecodeFailed(str(exc), name=clip.name) from exc
        reason = process.stderr(redact=_target(clip), replacement=clip.name)
        if "stats_enc_pre" in reason:
            raise VideoDecoderUnavailable(
                f"this {FFMPEG} cannot report frame timestamps. {INSTALL_HINT}"
            )
        if status != 0:
            raise VideoDecodeFailed(
                f"the decoder failed after {delivered} of {plan.count} frames:"
                f" {reason or f'exit status {status}'}",
                name=clip.name,
            )
        if splitter.pending or not plan.done:
            raise VideoDecodeFailed(
                f"the stream ended after {delivered} of {plan.count} frames", name=clip.name
            )
