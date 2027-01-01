"""The export budget's variables, and what the export job writes when it is refused or cancelled."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from tests.kernel.test_release_service import Fixture
from tests.server._exports import WritingExporter

from visionset.formats import registry
from visionset.jobs import export as export_job
from visionset.jobs.settings import export_budget
from visionset.kernel import ExportBudgetExceeded, ExportBudgetInvalid
from visionset.kernel.domain import (
    AugmentOp,
    AugmentStep,
    ExportBudget,
    ItemFailure,
    Manifest,
    RecipeSpec,
    Release,
    SplitRecipe,
)
from visionset.kernel.ports import ContentReader

_VARIABLES = ("VISIONSET_EXPORT_MAX_FILES", "VISIONSET_EXPORT_MAX_BYTES")
SPLIT = SplitRecipe(train=0.6, val=0.2, test=0.2, seed=7)
FLIPS = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.HFLIP),), variants_per_asset=2)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in _VARIABLES:
        monkeypatch.delenv(name, raising=False)
    export_budget.cache_clear()
    yield
    export_budget.cache_clear()


class Reporter:
    def __init__(self, *, cancelled: bool = False, cancel_after: int | None = None) -> None:
        self._cancelled = cancelled
        self._cancel_after = cancel_after
        self._asked = 0
        self.reports: list[tuple[int, int | None]] = []

    def report(
        self, *, processed: int, total: int | None = None, failures: Sequence[ItemFailure] = ()
    ) -> None:
        self.reports.append((processed, total))

    def is_cancelled(self) -> bool:
        self._asked += 1
        if self._cancel_after is not None and self._asked > self._cancel_after:
            return True
        return self._cancelled


def test_the_budget_defaults_to_the_documented_pair() -> None:
    assert export_budget() == ExportBudget(max_files=100_000, max_bytes=68_719_476_736)


def test_the_variables_set_each_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "7")
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_BYTES", "9")

    assert export_budget() == ExportBudget(max_files=7, max_bytes=9)


@pytest.mark.parametrize("name", _VARIABLES)
@pytest.mark.parametrize("value", ["0", "-1", "many", "1.5"])
def test_a_value_that_is_not_a_positive_integer_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ExportBudgetInvalid, match=f"{name} must be a positive integer"):
        export_budget()


@pytest.mark.parametrize("name", _VARIABLES)
def test_an_empty_value_is_the_same_as_unset(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "")

    assert export_budget() == ExportBudget()


def _payload(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    fixture.close()
    payload = export_job.payload_for(
        release.id, "ultralytics", target=None, allow_lossy=True, recipe=("flips", FLIPS)
    )
    return tmp_path / "ws", payload


def test_a_refused_budget_in_the_worker_raises_the_refusal_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, payload = _payload(tmp_path)
    monkeypatch.setenv("VISIONSET_EXPORT_MAX_FILES", "2")

    with pytest.raises(ExportBudgetExceeded):
        export_job.run(root, payload, Reporter())

    assert not (root / "exports").exists() or not any((root / "exports").rglob("*"))


def test_a_job_cancelled_before_it_starts_writes_nothing(tmp_path: Path) -> None:
    root, payload = _payload(tmp_path)

    result = export_job.run(root, payload, Reporter(cancelled=True))

    assert result == {}
    assert not (root / "exports").exists()


class ReadingExporter(WritingExporter):
    format_name = "reading"

    def export(
        self, release: Release, manifest: Manifest, dest: Path, *, content: ContentReader
    ) -> None:
        (dest / "images").mkdir()
        for asset in manifest.assets:
            with content(asset.content_hash) as stream:
                (dest / "images" / asset.content_hash).write_bytes(stream.read())


def _reading_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Path, dict[str, object]]:
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    fixture.close()
    monkeypatch.setattr(registry, "exporters", lambda: {"reading": ReadingExporter()})
    payload = export_job.payload_for(release.id, "reading", target=None, allow_lossy=True)
    return tmp_path / "ws", payload


def _no_files_or_staging(root: Path) -> bool:
    return not any(path.is_file() or ".tmp-" in path.name for path in (root / "exports").rglob("*"))


def test_a_job_cancelled_while_writing_leaves_no_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, payload = _reading_payload(tmp_path, monkeypatch)
    reporter = Reporter(cancel_after=3)

    result = export_job.run(root, payload, reporter)

    assert result == {}
    assert _no_files_or_staging(root)
    assert reporter.reports == [(0, 5), (1, 5)]


def test_a_job_reports_each_image_before_it_is_read_then_the_files_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, payload = _reading_payload(tmp_path, monkeypatch)
    reporter = Reporter()

    result = export_job.run(root, payload, reporter)

    assert reporter.reports[:-1] == [(index, 5) for index in range(5)]
    assert reporter.reports[-1] == (result["file_count"], result["file_count"])


@pytest.mark.parametrize("extra_checks", [0, 1, 4, 7])
def test_a_cancel_after_the_last_image_still_publishes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, extra_checks: int
) -> None:
    root, payload = _reading_payload(tmp_path, monkeypatch)
    export_job.run(root, payload, Reporter())
    archive = next((root / "exports").rglob("*.zip"))
    before = archive.stat().st_mtime_ns
    # After the reads: one check, one before each of the 6 files is hashed, one after the zip.
    reads = 5
    reporter = Reporter(cancel_after=1 + reads + extra_checks)

    result = export_job.run(root, payload, reporter)

    assert result == {}
    assert archive.stat().st_mtime_ns == before
    assert not any(".tmp-" in path.name for path in (root / "exports").rglob("*"))
