"""Server-side video ingest: decode a clip on this machine into a video import.

A second client of ``VideoImportService``'s session, not a second lifecycle. The
browser posts frames it decoded; this use case asks a ``VideoDecoder`` port for
them and stages them through the same ``start``, ``append_frames`` and
``commit``, so every grid, timestamp, geometry and completeness check applies
unchanged and the provenance has the browser's shape. Any failure or
cancellation after ``start`` aborts the session, so nothing staged reaches the
project.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import closing
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, Final
from uuid import UUID

from visionset.kernel.domain import (
    CountedRange,
    IncomingFrame,
    TimeRange,
    VideoImport,
    VideoIngestResult,
    VideoMetadata,
    VideoProvenance,
    VideoSampling,
)
from visionset.kernel.errors import WorkspaceCorrupt
from visionset.kernel.ports import DecodedFrame, FrameRequest, ShouldStop, VideoDecoder
from visionset.kernel.services.source_service import SourceService
from visionset.kernel.services.video_import_service import (
    VideoImportService,
    frame_byte_ceiling,
    selection_frames,
    video_cut,
)

if TYPE_CHECKING:
    from visionset.kernel.services.workspace_service import WorkspaceService

APPEND_CHUNK: Final = 16
"""Frames staged per ``append_frames`` call; at most this many are held at once."""


class VideoIngestService:
    """Decode a clip with a ``VideoDecoder`` and land its frames as a draft batch."""

    def __init__(self, workspace: WorkspaceService, decoder: VideoDecoder) -> None:
        self._workspace = workspace
        self._decoder = decoder
        self._imports = VideoImportService(workspace)

    def ingest(
        self,
        project_id: UUID,
        path: Path,
        *,
        display_name: str | None = None,
        extraction_fps: float | None = None,
        ranges: Sequence[TimeRange] = (),
        start_seconds: float | None = None,
        end_seconds: float | None = None,
        counts: Sequence[CountedRange] = (),
        sampling: VideoSampling | None = None,
        scale_percent: int = 100,
        batch_id: UUID | None = None,
        batch_name: str | None = None,
        group_label: str | None = None,
        should_stop: ShouldStop | None = None,
        on_progress: Callable[[VideoImport], None] | None = None,
    ) -> VideoIngestResult:
        """Probe ``path``, open a session, stage every selected frame, and commit.

        ``path`` is a regular file the caller has already decided may be read —
        a CLI argument or an upload a route has staged; ``display_name`` names
        the source when the path's own name is not the one a person chose.
        ``start_seconds`` and ``end_seconds`` select one window of the clip, the
        end defaulting to the clip's own; they are the surfaces' spelling of
        ``ranges`` and cannot be combined with it. ``extraction_fps`` defaults
        to ``DEFAULT_EXTRACTION_FPS``.

        ``counts`` asks for exact counts instead of a rate: each
        :class:`CountedRange` is that many samples spread uniformly over its
        stretch, and the ranges may not overlap. It excludes ``extraction_fps``,
        ``ranges`` and the window. A sample is the last frame presented at or
        before its requested time, and a count the clip cannot supply with
        distinct frames is refused while decoding rather than padded.

        ``sampling`` is the surfaces' spelling of all of the above, built by
        ``video_sampling``, and replaces them: it cannot be combined with any.

        ``should_stop`` is asked between frames, and ``on_progress`` hears the
        session after each staged chunk.

        The result carries the committed source's :class:`SourceOverlap`: which
        other sequence sources of the project share frames with it. It is read
        from the occurrences the commit just wrote, so the clip is decoded once,
        and it only reports — nothing is merged or moved.

        Nothing is written before the decoder has identified itself and read the
        clip, so a missing decoder or an unreadable file refuses with no session.

        Raises:
            VideoDecoderUnavailable: no usable decoder on this machine.
            VideoNotDecodable: the path is not a clip the decoder reads.
            VideoDecodeFailed: decoding failed partway; the session was aborted.
            ValueError: the window is empty, starts past the clip's end, or is
                combined with ``ranges``; or ``counts`` are combined with a rate,
                ranges or a window, overlap, or reach outside the clip; or
                ``sampling`` is combined with any of them.
            plus everything ``VideoImportService.start``, ``append_frames`` and
            ``commit`` raise, after which the session is aborted.
        """
        stop = should_stop or _never
        materializer = self._decoder.identity().materializer
        metadata = self._decoder.probe(path)
        extraction_fps, ranges, counts = _selection(
            metadata, sampling, extraction_fps, ranges, start_seconds, end_seconds, counts
        )
        session = self._imports.start(
            project_id,
            display_name=display_name or path.name,
            metadata=metadata,
            extraction_fps=extraction_fps,
            ranges=ranges,
            counts=counts,
            scale_percent=scale_percent,
            batch_id=batch_id,
            batch_name=batch_name,
            materializer=materializer,
            group_label=group_label,
        )
        try:
            cancelled = self._stage(session, path, stop, on_progress)
            if cancelled:
                self._imports.abort(session.id)
                return VideoIngestResult(
                    import_id=session.id,
                    source_id=session.source_id,
                    batch_id=None,
                    frame_count=0,
                    materializer=materializer,
                    cancelled=True,
                )
            batch = self._imports.commit(session.id)
        except BaseException:
            self._abandon(session.id)
            raise
        overlap = SourceService(self._workspace).overlap(session.source_id)
        return VideoIngestResult(
            import_id=session.id,
            source_id=session.source_id,
            batch_id=batch.id,
            frame_count=session.expected_frame_count,
            materializer=materializer,
            overlap=overlap,
        )

    def check(
        self,
        path: Path,
        *,
        extraction_fps: float | None = None,
        ranges: Sequence[TimeRange] = (),
        start_seconds: float | None = None,
        end_seconds: float | None = None,
        counts: Sequence[CountedRange] = (),
        sampling: VideoSampling | None = None,
        scale_percent: int = 100,
    ) -> VideoMetadata:
        """What ``ingest`` would refuse about the decoder, the file and the cut, writing nothing.

        For a surface that answers before it hands the work on, so a missing
        decoder or an unreadable clip is refused on the request that offered it.
        The cut is held to the session's own limits. The project, the batch
        target and the open-import limit are not checked; ``ingest`` checks them.

        Raises:
            VideoDecoderUnavailable: no usable decoder on this machine.
            VideoNotDecodable: the path is not a clip the decoder reads.
            VideoImportTooLarge: the cut holds more frames, or larger ones, than
                one import may stage.
            ValueError: the rate, scale, window, ranges or counts are unusable,
                incompatible, or hold no frame.
        """
        self._decoder.identity()
        metadata = self._decoder.probe(path)
        extraction_fps, ranges, counts = _selection(
            metadata, sampling, extraction_fps, ranges, start_seconds, end_seconds, counts
        )
        selection_frames(
            video_cut(
                metadata,
                extraction_fps=extraction_fps,
                ranges=ranges,
                counts=counts,
                scale_percent=scale_percent,
            )
        )
        return metadata

    def _stage(
        self,
        session: VideoImport,
        path: Path,
        stop: ShouldStop,
        on_progress: Callable[[VideoImport], None] | None,
    ) -> bool:
        """Stage every frame; ``True`` when ``stop`` ended the extraction first."""
        with self._workspace.unit_of_work() as uow:
            source = uow.sources.get(session.source_id)
        if source is None:
            raise WorkspaceCorrupt(f"video import {session.id} lost its source {session.source_id}")
        selection = source.require_video()
        request = FrameRequest(
            path=path, selection=selection, max_frame_bytes=frame_byte_ceiling(selection)
        )
        chunk: list[DecodedFrame] = []
        with closing(self._decoder.extract(request, stop)) as frames:
            for frame in frames:
                chunk.append(frame)
                if len(chunk) == APPEND_CHUNK:
                    self._append(session, selection, chunk, on_progress)
                    chunk = []
                if stop():
                    return True
        if stop():
            return True
        if chunk:
            self._append(session, selection, chunk, on_progress)
        return False

    def _append(
        self,
        session: VideoImport,
        selection: VideoProvenance,
        frames: Sequence[DecodedFrame],
        on_progress: Callable[[VideoImport], None] | None,
    ) -> None:
        progress = self._imports.append_frames(
            session.id,
            [
                IncomingFrame(
                    ordinal=frame.ordinal,
                    requested_timestamp=selection.requested_timestamp(frame.ordinal),
                    source_timestamp=frame.source_timestamp,
                    width=selection.stored_width,
                    height=selection.stored_height,
                    content=BytesIO(frame.content),
                )
                for frame in frames
            ],
        )
        if on_progress is not None:
            on_progress(progress)

    def _abandon(self, import_id: UUID) -> None:
        try:
            self._imports.abort(import_id)
        except Exception:  # noqa: BLE001 - the original failure is the one to report
            return


def _never() -> bool:
    return False


def _selection(
    metadata: VideoMetadata,
    sampling: VideoSampling | None,
    extraction_fps: float | None,
    ranges: Sequence[TimeRange],
    start_seconds: float | None,
    end_seconds: float | None,
    counts: Sequence[CountedRange],
) -> tuple[float | None, Sequence[TimeRange], Sequence[CountedRange]]:
    if sampling is not None:
        if (
            extraction_fps is not None
            or ranges
            or counts
            or (start_seconds, end_seconds)
            != (
                None,
                None,
            )
        ):
            raise ValueError("a sampling cannot be combined with a rate, ranges, counts or window")
        extraction_fps = sampling.extraction_fps
        ranges = sampling.time_ranges(duration_seconds=metadata.duration_seconds)
        counts = sampling.counts()
        start_seconds, end_seconds = sampling.start_seconds, sampling.end_seconds
    return (
        extraction_fps,
        _ranges(metadata, ranges, start_seconds, end_seconds, counts),
        counts,
    )


def _ranges(
    metadata: VideoMetadata,
    ranges: Sequence[TimeRange],
    start_seconds: float | None,
    end_seconds: float | None,
    counts: Sequence[CountedRange],
) -> Sequence[TimeRange]:
    if start_seconds is None and end_seconds is None:
        for range_ in ranges:
            _refuse_past_the_end(range_.start_seconds, range_.end_seconds, metadata)
        return ranges
    if counts:
        raise ValueError(
            "a start or end time cannot be combined with sample counts; give the count a range"
        )
    if ranges:
        raise ValueError("a start or end time cannot be combined with ranges")
    return _window(metadata, start_seconds, end_seconds)


def _refuse_past_the_end(start: float, end: float | None, metadata: VideoMetadata) -> None:
    if start >= metadata.duration_seconds:
        shown = "end" if end is None else str(end)
        raise ValueError(
            f"the range [{start}, {shown}) starts at or past the clip's end"
            f" ({metadata.duration_seconds}s); a range entirely outside the clip is refused"
        )


def _window(
    metadata: VideoMetadata, start_seconds: float | None, end_seconds: float | None
) -> tuple[TimeRange, ...]:
    start = 0.0 if start_seconds is None else start_seconds
    end = metadata.duration_seconds if end_seconds is None else end_seconds
    if start >= metadata.duration_seconds:
        raise ValueError(
            f"the start time {start}s is at or past the clip's end"
            f" ({metadata.duration_seconds:.3f}s)"
        )
    return (TimeRange(start_seconds=start, end_seconds=end),)
