"""The limits `docs/content/performance.md` states, held against the code that enforces them.

The table is read from the page, so a number edited on one side and not the other fails here.
The boundaries and the throttle are driven at the exact value the page names.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError
from tests.docs._fences import REPO

from visionset.formats._reading import MAX_TEXT_BYTES
from visionset.formats.coco import reader as coco_reader
from visionset.jobs.settings import DEFAULT_WORKERS
from visionset.kernel.adapters.sqlite_progress_reporter import (
    DEFAULT_MIN_INTERVAL_S,
    SqliteProgressReporter,
)
from visionset.kernel.domain import (
    DEFAULT_EXPORT_MAX_BYTES,
    DEFAULT_EXPORT_MAX_FILES,
    DEFAULT_POINT_BUDGET,
    MAX_POINT_BUDGET,
    MIN_POINT_BUDGET,
    AugmentOp,
    AugmentStep,
    BackgroundJobSpec,
    ExportBudget,
    RecipeSpec,
    VideoMetadata,
)
from visionset.kernel.errors import VideoImportTooLarge
from visionset.kernel.ports import MAX_POINT_CLOUD_BYTES, MAX_POINT_CLOUD_POINTS
from visionset.kernel.services import ProjectService, VideoImportService, WorkspaceService
from visionset.kernel.services.point_sample_cache import (
    DEFAULT_CONCURRENT_DECODES,
    DEFAULT_POINT_SAMPLE_CACHE_BYTES,
    PointSampleCache,
)
from visionset.kernel.services.video_import_service import (
    MAX_FRAME_PIXELS,
    MAX_IMPORT_FRAMES,
    MAX_OPEN_IMPORTS,
)
from visionset.server.uploads import MAX_FILES_PER_REQUEST, MAX_PART_BYTES, MAX_REQUEST_BYTES

PAGE = REPO / "docs" / "content" / "performance.md"


def _limits_table() -> dict[str, str]:
    text = PAGE.read_text(encoding="utf-8")
    section = text.split("## Limits the code enforces", 1)[1].split("\n## ", 1)[0]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) == 3 and not set(cells[0]) <= {"-", " "} and cells[0] != "Limit":
            rows[cells[0]] = cells[1]
    return rows


def _gib(value: int) -> str:
    return f"{value >> 30} GiB"


def _mib(value: int) -> str:
    return f"{value >> 20} MiB"


_VARIANT_BOUNDS = tuple(
    next(
        getattr(m, name)
        for m in RecipeSpec.model_fields["variants_per_asset"].metadata
        if hasattr(m, name)
    )
    for name in ("ge", "le")
)

EXPECTED: dict[str, list[str]] = {
    "Points in one scan": [f"{MAX_POINT_CLOUD_POINTS:,}", _mib(MAX_POINT_CLOUD_BYTES)],
    "Viewer point budget": [
        f"{MIN_POINT_BUDGET:,}",
        f"{MAX_POINT_BUDGET:,}",
        f"{DEFAULT_POINT_BUDGET:,}",
    ],
    "Decoded point-sample cache": [_mib(DEFAULT_POINT_SAMPLE_CACHE_BYTES)],
    "Annotation text files read by an importer": [
        _mib(MAX_TEXT_BYTES),
        _mib(coco_reader.MAX_DOCUMENT_BYTES),
    ],
    "Frames in one video import": [
        f"{MAX_IMPORT_FRAMES:,}",
        f"{MAX_FRAME_PIXELS:,}",
        str(MAX_OPEN_IMPORTS),
    ],
    "Variants per asset": [f"{_VARIANT_BOUNDS[0]} to {_VARIANT_BOUNDS[1]}"],
    "Upload request": [
        _gib(MAX_REQUEST_BYTES),
        f"{_gib(MAX_PART_BYTES)} per part",
        f"{MAX_FILES_PER_REQUEST:,} files",
    ],
    "Files in one recipe export": [
        f"{DEFAULT_EXPORT_MAX_FILES:,}",
        "VISIONSET_EXPORT_MAX_FILES",
    ],
    "Estimated size of one recipe export": [
        _gib(DEFAULT_EXPORT_MAX_BYTES),
        "VISIONSET_EXPORT_MAX_BYTES",
    ],
    "Job workers": [f"{DEFAULT_WORKERS} by default", "VISIONSET_JOB_WORKERS"],
}


def test_every_limit_the_page_lists_has_an_expectation_here() -> None:
    assert set(_limits_table()) == set(EXPECTED)


def test_the_page_states_the_value_the_code_enforces() -> None:
    for limit in sorted(EXPECTED):
        value = _limits_table()[limit]
        for fragment in EXPECTED[limit]:
            assert fragment in value, (limit, fragment, value)


def test_the_default_export_budget_is_the_pair_of_numbers_the_page_states() -> None:
    assert ExportBudget().max_files == 100_000
    assert ExportBudget().max_bytes == 68_719_476_736
    assert "100,000" in _limits_table()["Files in one recipe export"]
    assert "64 GiB" in _limits_table()["Estimated size of one recipe export"]


def test_the_page_states_the_progress_interval_and_the_decode_bound() -> None:
    text = PAGE.read_text(encoding="utf-8")
    assert f"({DEFAULT_MIN_INTERVAL_S} s by default)" in text
    word = {2: "two"}[DEFAULT_CONCURRENT_DECODES]
    assert re.search(rf"cache may\s+decode {word} scans at once", text)


class _Sample:
    def __init__(self, nbytes: int) -> None:
        self.nbytes = nbytes


def test_the_default_cache_keeps_a_sample_of_its_bound_and_not_one_byte_more() -> None:
    cache = PointSampleCache()
    fits = _Sample(128 << 20)
    over = _Sample((128 << 20) + 1)

    cache.get_or_load(("over", 1), lambda: cast(Any, over))
    assert ("over", 1) not in cache
    cache.get_or_load(("fits", 1), lambda: cast(Any, fits))
    assert ("fits", 1) in cache


def test_the_default_cache_allows_two_decodes_at_once_and_makes_a_third_wait() -> None:
    gate = PointSampleCache().decoding()

    assert gate.acquire(blocking=False)
    assert gate.acquire(blocking=False)
    assert not gate.acquire(blocking=False)
    gate.release()
    gate.release()


def test_variants_per_asset_runs_from_zero_to_eight() -> None:
    for variants, accepted in (
        (0, True),
        (8, True),
        (9, False),
        (-1, False),
    ):
        steps = (AugmentStep(op=AugmentOp.HFLIP),) if variants else ()
        if accepted:
            assert RecipeSpec(target=None, steps=steps, variants_per_asset=variants)
        else:
            with pytest.raises(ValidationError):
                RecipeSpec(target=None, steps=steps, variants_per_asset=variants)


@pytest.fixture()
def imports(tmp_path: Path) -> Iterator[tuple[VideoImportService, Any]]:
    workspace = WorkspaceService.init(tmp_path / "ws")
    project = ProjectService(workspace).create("limits")
    yield VideoImportService(workspace), project
    workspace.close()


def _start(
    fixture: tuple[VideoImportService, Any],
    *,
    width: int = 64,
    height: int = 48,
    seconds: float = 3.0,
    fps: float = 1.0,
) -> Any:
    service, project = fixture
    metadata = VideoMetadata(
        width=width, height=height, fps=30.0, duration_seconds=seconds, codec="vp9"
    )
    return service.start(
        project.id, display_name="clip.webm", metadata=metadata, extraction_fps=fps
    )


def test_a_cut_of_exactly_the_frame_ceiling_opens_and_one_more_is_refused(
    imports: tuple[VideoImportService, Any],
) -> None:
    assert _start(imports, seconds=100_000.0).expected_frame_count == 100_000
    with pytest.raises(VideoImportTooLarge):
        _start(imports, seconds=100_001.0)


def test_a_frame_of_exactly_the_pixel_ceiling_opens_and_one_more_pixel_is_refused(
    imports: tuple[VideoImportService, Any],
) -> None:
    assert _start(imports, width=8000, height=5000) is not None
    with pytest.raises(VideoImportTooLarge):
        _start(imports, width=8000, height=5001)


class _Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def reporting(tmp_path: Path) -> Iterator[tuple[WorkspaceService, Any, _Clock]]:
    workspace = WorkspaceService.init(tmp_path / "ws")
    job = workspace.job_queue.enqueue(BackgroundJobSpec(type="test.work", payload={}))
    workspace.job_queue.claim("a")
    yield workspace, job, _Clock()
    workspace.close()


def _row(workspace: WorkspaceService, job: Any) -> int:
    stored = workspace.job_queue.get(job.id)
    assert stored is not None
    return stored.processed


def test_progress_is_written_once_per_interval_and_the_first_report_always_lands(
    reporting: tuple[WorkspaceService, Any, _Clock],
) -> None:
    workspace, job, clock = reporting
    reporter = SqliteProgressReporter(
        workspace.metadata_store, job.id, min_interval_s=DEFAULT_MIN_INTERVAL_S, clock=clock
    )

    reporter.report(processed=1, total=10)
    clock.now += DEFAULT_MIN_INTERVAL_S / 2
    reporter.report(processed=2)
    assert _row(workspace, job) == 1
    assert reporter.reported_processed == 2

    clock.now += DEFAULT_MIN_INTERVAL_S / 2
    reporter.report(processed=3)
    assert _row(workspace, job) == 3


def test_a_cancel_request_is_read_once_per_interval_and_stays_set(
    reporting: tuple[WorkspaceService, Any, _Clock],
) -> None:
    workspace, job, clock = reporting
    reporter = SqliteProgressReporter(
        workspace.metadata_store, job.id, min_interval_s=DEFAULT_MIN_INTERVAL_S, clock=clock
    )
    assert not reporter.is_cancelled()

    workspace.job_queue.request_cancel(job.id)
    clock.now += DEFAULT_MIN_INTERVAL_S / 2
    assert not reporter.is_cancelled()

    clock.now += DEFAULT_MIN_INTERVAL_S / 2
    assert reporter.is_cancelled()
    assert reporter.is_cancelled()
