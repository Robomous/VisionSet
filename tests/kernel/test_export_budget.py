"""A recipe export is held to a budget, refused before anything is written.

The budget applies to exports that run a recipe, because that is where one
asset becomes up to nine files. Every entry point the export shares is asked,
and the assessment reports the same refusal as data. Sizes come from the blob
store, so the tests know them: a fixture asset's blob is its seed text.
"""

from __future__ import annotations

import tracemalloc
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError
from tests.kernel.test_export_seam import AUGMENTED, ImageWriter, MarkingDriver, drivers_of
from tests.kernel.test_recipe_assessment import (
    SPLIT,
    _large_manifest,
    _NoSizes,
)
from tests.kernel.test_release_service import Fixture

from visionset.kernel import ExportBudgetExceeded
from visionset.kernel.domain import (
    DEFAULT_EXPORT_BUDGET,
    AugmentOp,
    AugmentStep,
    BalancePolicy,
    ClassBalance,
    ExportBudget,
    RecipeSpec,
    ReplayOutcome,
    ResizeStep,
    ResizeStrategy,
    assign_split,
    canonical_bytes,
    read_export_report,
    transform_manifest,
)
from visionset.kernel.error_codes import error_code
from visionset.kernel.services import EXPORT_REPORT_FILENAME, ReleaseService, WorkspaceService
from visionset.kernel.services.assessment_cache import AssessmentCache
from visionset.kernel.services.release_service import (
    ExportInterrupted,
    _assessed,
    _Budgeted,
    replay_report,
)

#: Each fixture asset's blob is its seed text, "ws-0" to "ws-4".
BLOB_BYTES = 4
VARIANTS = 2


def _released(tmp_path: Path, budget: ExportBudget = DEFAULT_EXPORT_BUDGET):
    fixture = Fixture(tmp_path)
    release = fixture.releases.publish(fixture.ready(), "v1", split=SPLIT)
    folds = fixture.releases.assignment(release.id)
    files = 5 + VARIANTS * len(folds.train)
    return fixture, ReleaseService(fixture.workspace, budget), release, files


def test_the_defaults_are_the_documented_literals() -> None:
    assert ExportBudget(max_files=100_000, max_bytes=68_719_476_736) == DEFAULT_EXPORT_BUDGET


@pytest.mark.parametrize("field", ["max_files", "max_bytes"])
def test_a_budget_must_allow_at_least_one(field: str) -> None:
    with pytest.raises(ValidationError):
        ExportBudget(**{field: 0})


def test_a_budget_is_frozen() -> None:
    with pytest.raises(ValidationError):
        DEFAULT_EXPORT_BUDGET.max_files = 1  # type: ignore[misc]


def test_a_recipe_export_at_the_file_limit_runs_and_one_over_is_refused(
    tmp_path: Path,
) -> None:
    fixture, _, release, files = _released(tmp_path)
    driver = drivers_of(MarkingDriver())
    at = ReleaseService(fixture.workspace, ExportBudget(max_files=files))
    over = ReleaseService(fixture.workspace, ExportBudget(max_files=files - 1))

    assert (
        at.export(
            release.id, ImageWriter(), tmp_path / "ok", recipe=AUGMENTED, drivers=driver
        ).source_file_count
        == 5
    )
    with pytest.raises(ExportBudgetExceeded) as caught:
        over.export(release.id, ImageWriter(), tmp_path / "no", recipe=AUGMENTED, drivers=driver)

    refused = caught.value
    assert (refused.files, refused.max_files) == (files, files - 1)
    assert str(files) in str(refused)
    assert "variants_per_asset" in str(refused)
    fixture.close()


def test_a_recipe_export_at_the_byte_limit_runs_and_one_over_is_refused(
    tmp_path: Path,
) -> None:
    fixture, _, release, files = _released(tmp_path)
    estimate = BLOB_BYTES * files
    driver = drivers_of(MarkingDriver())
    at = ReleaseService(fixture.workspace, ExportBudget(max_bytes=estimate))
    over = ReleaseService(fixture.workspace, ExportBudget(max_bytes=estimate - 1))

    at.check_export(release.id, ImageWriter(), recipe=AUGMENTED, drivers=driver)
    with pytest.raises(ExportBudgetExceeded) as caught:
        over.check_export(release.id, ImageWriter(), recipe=AUGMENTED, drivers=driver)

    assert caught.value.estimated_bytes == estimate
    assert caught.value.max_bytes == estimate - 1
    fixture.close()


def test_the_assessment_estimates_bytes_and_counts_files_exactly(tmp_path: Path) -> None:
    fixture, service, release, files = _released(tmp_path)

    assessment = service.assess_recipe(
        release.id, ImageWriter(), AUGMENTED, drivers=drivers_of(MarkingDriver())
    )

    assert assessment.counts is not None
    assert assessment.counts.source_files + assessment.counts.augmented_files == files
    assert assessment.counts.estimated_bytes == BLOB_BYTES * files
    fixture.close()


def test_the_estimate_is_unknown_when_a_source_blob_is_gone(tmp_path: Path) -> None:
    fixture, service, release, _ = _released(tmp_path)
    first = fixture.releases.manifest(release.id).assets[0]
    fixture.blob_path(first.content_hash).unlink()

    assessment = service.assess_recipe(
        release.id, ImageWriter(), AUGMENTED, drivers=drivers_of(MarkingDriver())
    )

    assert assessment.counts is not None
    assert assessment.counts.estimated_bytes is None
    fixture.close()


def test_the_assessment_refuses_with_what_check_export_and_consent_raise(
    tmp_path: Path,
) -> None:
    fixture, _, release, files = _released(tmp_path)
    tight = ReleaseService(fixture.workspace, ExportBudget(max_files=files - 1))
    driver = drivers_of(MarkingDriver())

    assessment = tight.assess_recipe(release.id, ImageWriter(), AUGMENTED, drivers=driver)
    with pytest.raises(ExportBudgetExceeded) as checked:
        tight.check_export(release.id, ImageWriter(), recipe=AUGMENTED, drivers=driver)
    with pytest.raises(ExportBudgetExceeded) as consent:
        tight.require_export_consent(
            release.id, ImageWriter(), allow_lossy=False, recipe=AUGMENTED, drivers=driver
        )

    assert assessment.counts is None
    assert assessment.refusal is not None
    assert assessment.refusal.code == error_code(checked.value) == "EXPORT_BUDGET_EXCEEDED"
    assert assessment.refusal.message == str(checked.value) == str(consent.value)
    fixture.close()


def test_a_refused_budget_creates_no_destination(tmp_path: Path) -> None:
    fixture, _, release, files = _released(tmp_path)
    tight = ReleaseService(fixture.workspace, ExportBudget(max_files=files - 1))
    dest = tmp_path / "never"

    with pytest.raises(ExportBudgetExceeded):
        tight.export(
            release.id,
            ImageWriter(),
            dest,
            recipe=AUGMENTED,
            drivers=drivers_of(MarkingDriver()),
        )

    assert not dest.exists()
    fixture.close()


def test_an_export_without_a_recipe_is_not_held_to_the_budget(tmp_path: Path) -> None:
    fixture, _, release, _ = _released(tmp_path)
    tiny = ReleaseService(fixture.workspace, ExportBudget(max_files=1, max_bytes=1))

    result = tiny.export(release.id, ImageWriter(), tmp_path / "plain")

    assert result.source_file_count == 5
    fixture.close()


def test_a_failing_exporter_leaves_nothing_in_a_destination_it_created(tmp_path: Path) -> None:
    class Failing(ImageWriter):
        def export(self, release, manifest, dest, *, content) -> None:  # type: ignore[no-untyped-def]
            (dest / "images").mkdir()
            (dest / "images" / "half.bin").write_bytes(b"half")
            raise RuntimeError("the plugin died")

    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"

    with pytest.raises(RuntimeError):
        service.export(
            release.id, Failing(), dest, recipe=AUGMENTED, drivers=drivers_of(MarkingDriver())
        )

    assert not dest.exists()
    fixture.close()


# --- a large manifest ----------------------------------------------------------

_BOUNDED_SECONDS = 20.0
_PEAK_BYTES_CEILING = 256 * 1024**2
EIGHT_VARIANTS = RecipeSpec(
    target=None,
    steps=(
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640),
        AugmentStep(op=AugmentOp.HFLIP),
    ),
    variants_per_asset=8,
)


def test_refusing_a_very_large_export_stays_cheap_and_names_the_numbers() -> None:
    import time

    release, manifest = _large_manifest()
    budgeted = _Budgeted(DEFAULT_EXPORT_BUDGET, _NoSizes())  # type: ignore[arg-type]
    tracemalloc.start()
    started = time.perf_counter()
    try:
        assessment = _assessed(
            release,
            manifest,
            ImageWriter(),
            EIGHT_VARIANTS,
            None,
            _drivers(),
            budgeted,
            AssessmentCache(),
        )
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert assessment.counts is None
    assert assessment.refusal is not None
    assert assessment.refusal.code == "EXPORT_BUDGET_EXCEEDED"
    assert "known sizes" in assessment.refusal.message
    assert elapsed < _BOUNDED_SECONDS
    assert peak < _PEAK_BYTES_CEILING


def test_variants_come_out_in_asset_order_then_ascending_and_the_same_every_run() -> None:
    _, large = _large_manifest()
    manifest = large.model_copy(update={"assets": large.assets[:2_000]})
    folds = assign_split(SPLIT, manifest.assets)
    train = set(folds.train)
    expected = [
        (asset.asset_id, variant)
        for asset in manifest.assets
        for variant in range(9 if asset.asset_id in train else 1)
    ]

    first = transform_manifest(manifest, EIGHT_VARIANTS, folds)
    second = transform_manifest(manifest, EIGHT_VARIANTS, folds)

    assert [(f.asset_id, f.variant) for f in first.files] == expected
    assert [(f.asset_id, f.variant) for f in second.files] == expected


def _drivers():
    from tests.kernel.test_recipe_assessment import _drivers as drivers

    return drivers()


# --- cleanup after a failure ----------------------------------------------------


class _WritesThenFails(ImageWriter):
    def export(self, release, manifest, dest, *, content) -> None:  # type: ignore[no-untyped-def]
        (dest / "new.bin").write_bytes(b"x")
        raise RuntimeError("the plugin died")


def _fail_export(service, release, dest, **flags) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(RuntimeError, match="the plugin died"):
        service.export(
            release.id,
            _WritesThenFails(),
            dest,
            recipe=AUGMENTED,
            drivers=drivers_of(MarkingDriver()),
            **flags,
        )


def test_a_failure_keeps_what_was_already_in_a_non_empty_destination(tmp_path: Path) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    (dest / "kept").mkdir(parents=True)
    (dest / "kept" / "mine.txt").write_text("keep")

    _fail_export(service, release, dest, allow_non_empty=True)

    assert (dest / "kept" / "mine.txt").read_text() == "keep"
    assert not (dest / "new.bin").exists()
    fixture.close()


def test_a_failure_keeps_a_prior_export_under_the_workspaces_exports_directory(
    tmp_path: Path,
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    exports = fixture.workspace.root / "exports"
    (exports / "older-release").mkdir(parents=True)
    (exports / "older-release" / "data.zip").write_text("prior export")

    _fail_export(service, release, exports, owned_by_workspace=True)

    assert (exports / "older-release" / "data.zip").read_text() == "prior export"
    assert not (exports / "new.bin").exists()
    fixture.close()


def test_a_cleanup_error_does_not_replace_the_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, service, release, _ = _released(tmp_path)
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "mine.txt").write_text("keep")

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("nope")

    monkeypatch.setattr(Path, "unlink", refuse)

    _fail_export(service, release, dest, allow_non_empty=True)
    fixture.close()


# --- how the budget counts -------------------------------------------------------


def test_assets_sharing_a_content_hash_are_one_file_per_variant_key() -> None:
    from visionset.kernel.domain import ManifestAsset, SplitAssignment
    from visionset.kernel.services.release_service import _require_within_budget

    first, second = (
        ManifestAsset(asset_id=uuid4(), content_hash="a" * 64, uri=f"/{n}.png", width=8, height=8)
        for n in range(2)
    )
    manifest = _large_manifest()[1].model_copy(update={"assets": (first, second)})
    folds = SplitAssignment(train=(first.asset_id, second.asset_id))
    recipe = RecipeSpec(target=None, steps=(AugmentStep(op=AugmentOp.HFLIP),), variants_per_asset=2)

    writer = ImageWriter()
    _require_within_budget(
        manifest,
        writer,
        recipe,
        folds,
        _Budgeted(ExportBudget(max_files=3), _Sized(5)),  # type: ignore[arg-type]
    )
    with pytest.raises(ExportBudgetExceeded) as caught:
        _require_within_budget(
            manifest,
            writer,
            recipe,
            folds,
            _Budgeted(ExportBudget(max_files=2), _Sized(5)),  # type: ignore[arg-type]
        )

    assert caught.value.files == 3
    assert caught.value.estimated_bytes == 15


class _Sized:
    def __init__(self, size: int) -> None:
        self._size = size

    def size(self, content_hash: str) -> int:
        return self._size


def test_known_sizes_alone_over_the_byte_limit_are_refused_even_with_one_unknown(
    tmp_path: Path,
) -> None:
    fixture, _, release, _ = _released(tmp_path)
    first = fixture.releases.manifest(release.id).assets[0]
    fixture.blob_path(first.content_hash).unlink()
    tight = ReleaseService(fixture.workspace, ExportBudget(max_bytes=3))

    with pytest.raises(ExportBudgetExceeded) as caught:
        tight.check_export(
            release.id, ImageWriter(), recipe=AUGMENTED, drivers=drivers_of(MarkingDriver())
        )

    assert caught.value.estimated_bytes is None
    assert "at least" in str(caught.value)
    fixture.close()


def test_a_blob_size_that_cannot_be_read_is_an_unreadable_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from visionset.kernel import ExportSourceUnreadable

    fixture, service, release, _ = _released(tmp_path)

    def denied(content_hash: str) -> int:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(fixture.workspace.blob_store, "size", denied)

    with pytest.raises(ExportSourceUnreadable, match="cannot be read"):
        service.check_export(
            release.id, ImageWriter(), recipe=AUGMENTED, drivers=drivers_of(MarkingDriver())
        )
    fixture.close()


# --- an accepted large export ---------------------------------------------------

_EXPORTED_ASSETS = 300
_SMALL_BLOB_BYTES = 1024
_LARGE_BLOB_BYTES = 256 * 1024
_PEAK_SLACK = 8 * 1024 * 1024


def _large_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blob_bytes: int):
    workspace = WorkspaceService.init(tmp_path / "ws")
    hashes = [
        workspace.blob_store.put(BytesIO(f"{index:08d}".encode() * (blob_bytes // 8)))
        for index in range(_EXPORTED_ASSETS)
    ]
    release, manifest = _large_manifest(hashes)
    release = release.model_copy(
        update={"manifest_hash": workspace.blob_store.put(BytesIO(canonical_bytes(manifest)))}
    )
    monkeypatch.setattr(ReleaseService, "get", lambda self, release_id: release)
    return workspace, release


def _export_peak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, blob_bytes: int
) -> tuple[int, int]:
    workspace, release = _large_workspace(tmp_path, monkeypatch, blob_bytes)
    try:
        releases = ReleaseService(workspace, ExportBudget(max_files=10**6, max_bytes=10**12))
        tracemalloc.start()
        try:
            releases.export(
                release.id,
                ImageWriter(),
                tmp_path / "out",
                recipe=AUGMENTED,
                drivers=drivers_of(MarkingDriver()),
            )
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    finally:
        workspace.close()
    written = sum(path.stat().st_size for path in (tmp_path / "out" / "images").iterdir())
    return peak, written


def test_an_accepted_export_holds_no_more_memory_for_larger_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small_peak, small_written = _export_peak(tmp_path / "small", monkeypatch, _SMALL_BLOB_BYTES)
    large_peak, large_written = _export_peak(tmp_path / "large", monkeypatch, _LARGE_BLOB_BYTES)

    assert large_written > 100 * small_written
    assert large_written > 4 * _PEAK_SLACK
    assert large_peak < small_peak + _PEAK_SLACK


def test_a_checkpoint_that_stops_an_export_midway_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace, release = _large_workspace(tmp_path, monkeypatch, _SMALL_BLOB_BYTES)
    seen: list[tuple[int, int]] = []

    def stop_after_a_hundred(done: int, total: int) -> None:
        seen.append((done, total))
        if done == 100:
            raise ExportInterrupted

    try:
        releases = ReleaseService(workspace, ExportBudget(max_files=10**6, max_bytes=10**12))
        with pytest.raises(ExportInterrupted):
            releases.export(
                release.id,
                ImageWriter(),
                tmp_path / "out",
                recipe=AUGMENTED,
                drivers=drivers_of(MarkingDriver()),
                checkpoint=stop_after_a_hundred,
            )
    finally:
        workspace.close()

    assert [done for done, _ in seen] == list(range(101))
    assert len({total for _, total in seen}) == 1
    assert seen[-1][1] > _EXPORTED_ASSETS
    assert not (tmp_path / "out").exists()


def test_a_balanced_export_writes_budgets_and_assesses_the_same_planned_variants(
    tmp_path: Path,
) -> None:
    fixture, _, release, _ = _released(tmp_path)
    folds = fixture.releases.assignment(release.id)
    before = len(folds.train)
    balanced = AUGMENTED.model_copy(
        update={
            "balance": ClassBalance(policy=BalancePolicy.CLASS_TARGET, targets={"sign": before + 4})
        }
    )
    planned = 4
    files = 5 + planned
    driver = drivers_of(MarkingDriver())
    at = ReleaseService(fixture.workspace, ExportBudget(max_files=files))
    over = ReleaseService(fixture.workspace, ExportBudget(max_files=files - 1))

    assessment = at.assess_recipe(release.id, ImageWriter(), balanced, drivers=driver)
    result = at.export(release.id, ImageWriter(), tmp_path / "ok", recipe=balanced, drivers=driver)
    with pytest.raises(ExportBudgetExceeded, match="max_variants"):
        over.check_export(release.id, ImageWriter(), recipe=balanced, drivers=driver)

    assert assessment.counts is not None and assessment.balance is not None
    assert assessment.counts.augmented_files == result.augmented_file_count == planned
    assert assessment.balance.variants == planned
    assert [(one.before, one.after) for one in assessment.balance.classes] == [
        (before, before + planned)
    ]
    report = read_export_report((result.directory / EXPORT_REPORT_FILENAME).read_bytes())
    preprocessing = report.preprocessing
    assert preprocessing is not None
    assert (report.report_version, preprocessing.balance) == (3, assessment.balance)
    held_out = set(folds.val) | set(folds.test)
    variant_sources = {row.source_content_hash for row in preprocessing.mapping if row.variant}
    assert (
        not {
            one.content_hash
            for one in fixture.releases.manifest(release.id).assets
            if one.asset_id in held_out
        }
        & variant_sources
    )
    assert sum(source.variants or 0 for source in preprocessing.sources) == planned
    assert (
        replay_report((result.directory / EXPORT_REPORT_FILENAME).read_bytes(), driver).outcome
        is ReplayOutcome.MATCH
    )
    fixture.close()
