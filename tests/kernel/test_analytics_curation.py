"""The curation metrics: `quality_issue_counts` and `split_leakage`, through AnalyticsService."""

from __future__ import annotations

from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.fixtures.media import write_image
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_annotation_conformance import Fixture
from tests.kernel.test_image_signals import Trunk, _degraded
from tests.kernel.test_track_service import World

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    IMAGE_SIGNALS_VERSION,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsStatus,
    ImageSignalCode,
    ImageSignalThresholds,
    Release,
    SplitAssignment,
    SplitRecipe,
    canonical_bytes,
)
from visionset.kernel.domain.analytics import ANALYTICS_MAX_DECODED_IMAGES
from visionset.kernel.services import (
    AnalyticsService,
    DatasetService,
    ImageMeasurementService,
    ProjectService,
    QualityService,
    ReleaseService,
    _analytics_curation,
)

C = ImageSignalCode
QUALITY = AnalyticsMetric.QUALITY_ISSUE_COUNTS
LEAKAGE = AnalyticsMetric.SPLIT_LEAKAGE
DUPLICATE = "DUPLICATE_CONTENT"


def _ask(kind: AnalyticsScopeKind, scope_id: UUID, metric: str, **knobs: object) -> AnalyticsQuery:
    return AnalyticsQuery.model_validate(
        {"scope": {"kind": kind, "id": scope_id}, "metric": metric, **knobs}
    )


def _issues(scope_id: UUID, **knobs: object) -> AnalyticsQuery:
    return _ask(AnalyticsScopeKind.DATASET, scope_id, QUALITY, mode="compute", **knobs)


def _leak(release_id: UUID, **knobs: object) -> AnalyticsQuery:
    return _ask(AnalyticsScopeKind.RELEASE, release_id, LEAKAGE, **knobs)


def _rows(result: AnalyticsResult) -> list[tuple[str, int | float, int]]:
    return [(b.key, b.value, b.assets) for b in result.buckets]


def _row(result: AnalyticsResult, key: str) -> tuple[int | float, int]:
    (bucket,) = [b for b in result.buckets if b.key == key]
    return bucket.value, bucket.assets


def _drilled(service: AnalyticsService, result: AnalyticsResult, key: str) -> set[UUID]:
    (bucket,) = [b for b in result.buckets if b.key == key]
    page = service.resolve_selection(bucket.selection.token, limit=200)
    assert page.total == bucket.assets
    return {ref.asset_id for ref in page.items}


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    made.workspace.close()


# --- quality_issue_counts -------------------------------------------------------------------


def test_issue_counts_are_the_image_signal_report_uncapped_with_thresholds_and_coverage(
    trunk: Trunk, tmp_path: Path
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    report = trunk.report()

    result = service.query(_issues(trunk.dataset_id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.group_by is AnalyticsGroupBy.ISSUE and result.unit == "issues"
    assert _rows(result) == sorted((s.code, s.count, s.count) for s in report.signals)
    assert result.denominator is not None
    assert (result.denominator.name, result.denominator.value) == ("assets", 9)
    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured) == (9, 9)
    assert (result.coverage.missing, result.coverage.stale) == (0, 0)
    assert result.provenance is not None
    assert result.provenance.algorithm == "quality_issue_counts"
    assert result.provenance.version == IMAGE_SIGNALS_VERSION
    assert result.provenance.thresholds == ImageSignalThresholds().model_dump()
    for signal in report.signals:
        assert _drilled(service, result, signal.code) == {
            UUID(row.asset_id) for row in signal.evidence
        }


def test_read_mode_names_why_image_signals_need_compute(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)

    result = AnalyticsService(trunk.workspace).query(
        _ask(AnalyticsScopeKind.DATASET, trunk.dataset_id, QUALITY)
    )

    assert result.status is AnalyticsStatus.UNAVAILABLE
    assert result.reason is not None and "mode=compute" in result.reason
    assert result.buckets == () and result.selection is None


def test_one_flagged_asset_among_clean_ones_is_its_own_bucket(trunk: Trunk, tmp_path: Path) -> None:
    for index in range(3):
        trunk.add(
            f"ok-{index}", write_image(tmp_path / f"ok-{index}.png", size=(256, 192), seed=index)
        )
    tiny = trunk.add("tiny", write_image(tmp_path / "tiny.png", seed=7))
    service = AnalyticsService(trunk.workspace)

    result = service.query(_issues(trunk.dataset_id))

    assert _rows(result) == [(C.IMAGE_TOO_SMALL, 1, 1)]
    assert _drilled(service, result, C.IMAGE_TOO_SMALL) == {tiny}
    assert result.selection is not None and result.selection.assets == 1


def test_missing_media_is_reported_as_missing_and_never_hidden(
    trunk: Trunk, tmp_path: Path
) -> None:
    trunk.add("ok", write_image(tmp_path / "ok.png", size=(256, 192)))
    gone = trunk.add("gone", None)
    trunk.add("scan", None, modality="point_cloud")
    service = AnalyticsService(trunk.workspace)

    result = service.query(_issues(trunk.dataset_id))

    assert _rows(result) == [(C.IMAGE_UNMEASURABLE, 1, 1)]
    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured, result.coverage.missing) == (3, 1, 1)
    assert _drilled(service, result, C.IMAGE_UNMEASURABLE) == {gone}


def test_an_empty_dataset_is_available_and_counts_nothing(trunk: Trunk) -> None:
    result = AnalyticsService(trunk.workspace).query(_issues(trunk.dataset_id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.buckets == () and result.next_cursor is None
    assert result.coverage is not None and result.coverage.total == 0
    assert result.denominator is not None and result.denominator.value == 0
    assert result.selection is not None and result.selection.assets == 0


def test_identical_bytes_in_a_release_are_one_duplicate_group(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    assets = fixture.releases.manifest(release.id).assets
    (shared,) = {a.content_hash for a in assets if a.asset_id == twin}
    copies = {a.asset_id for a in assets if a.content_hash == shared}
    service = AnalyticsService(fixture.workspace)

    result = service.query(_ask(AnalyticsScopeKind.RELEASE, release.id, QUALITY, mode="compute"))

    assert _row(result, DUPLICATE) == (1, 2)
    assert _row(result, C.IMAGE_TOO_SMALL) == (5, 5)
    assert len(copies) == 2 and twin in copies
    assert _drilled(service, result, DUPLICATE) == copies


def test_issue_buckets_page_by_cursor_and_go_stale_with_the_trunk(
    trunk: Trunk, tmp_path: Path
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    whole = [b.key for b in service.query(_issues(trunk.dataset_id)).buckets]

    seen: list[str] = []
    cursor = None
    while True:
        page = service.query(_issues(trunk.dataset_id, limit=2, cursor=cursor))
        assert len(page.buckets) <= 2
        seen.extend(b.key for b in page.buckets)
        cursor = page.next_cursor
        if cursor is None:
            break
    assert seen == whole and len(whole) > 2

    first = service.query(_issues(trunk.dataset_id, limit=1))
    token = first.buckets[0].selection.token
    trunk.add("late", write_image(tmp_path / "late.png", seed=11))
    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(token)
    with pytest.raises(AnalyticsSelectionStale):
        service.query(_issues(trunk.dataset_id, limit=1, cursor=first.next_cursor))


def test_filters_narrow_the_assets_judged(tmp_path: Path) -> None:
    fixture, (first, second, third, _) = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)

    everything = service.query(_issues(fixture.dataset_id))
    signs = service.query(_issues(fixture.dataset_id, filters={"classes": ["sign"]}))
    polygons = service.query(_issues(fixture.dataset_id, filters={"geometry_kinds": ["polygon"]}))

    assert _row(everything, C.IMAGE_TOO_SMALL) == (4, 4)
    assert _row(signs, C.IMAGE_TOO_SMALL) == (2, 2)
    assert _drilled(service, signs, C.IMAGE_TOO_SMALL) == {first, second}
    assert _drilled(service, polygons, C.IMAGE_TOO_SMALL) == {first}
    # total is the scope's assets whatever the filters, as for class_counts; measured is
    # what the filters kept and the meter decoded.
    assert signs.coverage is not None
    assert (signs.coverage.total, signs.coverage.measured) == (4, 2)
    assert third not in _drilled(service, signs, C.IMAGE_TOO_SMALL)


def test_a_release_is_judged_from_its_frozen_assets_and_never_changed(tmp_path: Path) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    release = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=0.5, val=0.0, test=0.5)
    )
    frozen = fixture.workspace.blob_store.get(release.manifest_hash).read()
    service = AnalyticsService(fixture.workspace)
    scope = AnalyticsScopeKind.RELEASE
    folds = fixture.releases.assignment(release.id)

    with executed_statements() as statements:
        result = service.query(_ask(scope, release.id, QUALITY, mode="compute"))
        test_only = service.query(
            _ask(scope, release.id, QUALITY, mode="compute", filters={"splits": ["test"]})
        )
        service.resolve_selection(result.buckets[0].selection.token)
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]
    assert writes == []

    assert _row(result, C.IMAGE_TOO_SMALL) == (4, 4)
    assert _rows(result) == _rows(service.query(_issues(fixture.dataset_id)))
    assert _drilled(service, test_only, C.IMAGE_TOO_SMALL) == set(folds.test)
    fixture.datasets.remove_asset(fixture.dataset_id, first)
    assert _rows(service.query(_ask(scope, release.id, QUALITY, mode="compute"))) == _rows(result)
    assert fixture.workspace.blob_store.get(release.manifest_hash).read() == frozen


def test_a_bucket_drills_down_to_each_frame_occurrence(tmp_path: Path) -> None:
    world = World(tmp_path)
    clip = world.clip((0, 0, 1))
    (job,) = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.box(job, clip.at(2).asset_id)
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    DatasetService(world.workspace).promote(clip.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    service = AnalyticsService(world.workspace)
    report = QualityService(world.workspace).assess_image_signals(dataset_id)

    result = service.query(_issues(dataset_id))

    assert _rows(result) == sorted((s.code, s.count, s.count) for s in report.signals)
    assert result.selection is not None
    page = service.resolve_selection(result.selection.token)
    flagged = {UUID(row.asset_id) for s in report.signals for row in s.evidence}
    assert clip.at(0).asset_id in flagged
    expected = [(o.asset_id, o.id) for o in clip.occurrences if o.asset_id in flagged]
    assert [(ref.asset_id, ref.occurrence_id) for ref in page.items] == expected
    world.workspace.close()


# --- split_leakage --------------------------------------------------------------------------


def _with_twin(
    fixture: Fixture, original: Release, tag: str = "twin", of: UUID | None = None
) -> tuple[Release, UUID]:
    """A release whose manifest repeats one asset's bytes (its first by default) under a new id."""
    manifest = fixture.releases.manifest(original.id)
    copied = next(a for a in manifest.assets if of is None or a.asset_id == of)
    twin = copied.model_copy(update={"asset_id": uuid4()})
    forged = manifest.model_copy(update={"assets": (*manifest.assets, twin)})
    stored = fixture.workspace.blob_store.put(BytesIO(canonical_bytes(forged)))
    with fixture.workspace.unit_of_work() as uow:
        release = uow.releases.add(
            original.model_copy(
                update={
                    "id": uuid4(),
                    "tag": tag,
                    "manifest_hash": stored,
                    "asset_count": len(forged.assets),
                }
            )
        )
    return release, twin.asset_id


def _split(fixture: Fixture) -> Release:
    return fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=0.5, val=0.25, test=0.25)
    )


def test_leakage_needs_a_release_with_split_folds(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    plain = fixture.releases.publish(fixture.dataset_id, "plain")
    service = AnalyticsService(fixture.workspace)

    for query in (
        _ask(AnalyticsScopeKind.DATASET, fixture.dataset_id, LEAKAGE),
        _ask(AnalyticsScopeKind.DATASET, fixture.dataset_id, LEAKAGE, mode="compute"),
        _leak(plain.id),
    ):
        result = service.query(query)
        assert result.status is AnalyticsStatus.UNAVAILABLE
        assert result.reason and "split" in result.reason
        assert result.buckets == () and result.selection is None


def test_a_release_without_shared_bytes_has_no_leakage(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    release = _split(fixture)

    result = AnalyticsService(fixture.workspace).query(_leak(release.id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.group_by is AnalyticsGroupBy.SPLIT_PAIR and result.unit == "groups"
    assert result.buckets == ()
    assert result.denominator is not None
    assert (result.denominator.name, result.denominator.value) == ("groups", 4)
    assert result.coverage is not None and result.coverage.total == 4


def test_duplicates_inside_one_fold_are_not_leakage(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    assets = fixture.releases.manifest(release.id).assets
    (shared,) = {a.content_hash for a in assets if a.asset_id == twin}
    copies = {a.asset_id for a in assets if a.content_hash == shared}
    folds = fixture.releases.assignment(release.id)
    assert len(copies) == 2
    assert [n for n in ("train", "val", "test") if copies <= set(getattr(folds, n))]

    result = AnalyticsService(fixture.workspace).query(_leak(release.id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.buckets == ()
    assert result.denominator is not None and result.denominator.value == 4


def test_bytes_shared_across_folds_are_counted_per_split_pair_and_drill_down(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    manifest = fixture.releases.manifest(release.id)
    (shared,) = {a.content_hash for a in manifest.assets if a.asset_id == twin}
    (original,) = {a.asset_id for a in manifest.assets if a.content_hash == shared} - {twin}
    others = [a.asset_id for a in manifest.assets if a.asset_id not in {original, twin}]
    cut = SplitAssignment(train=(original, others[0]), val=(others[1], others[2]), test=(twin,))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_leak(release.id))
    train_test = service.query(_leak(release.id, filters={"splits": ["train", "test"]}))
    train_val = service.query(_leak(release.id, filters={"splits": ["train", "val"]}))

    assert _rows(result) == [("train:test", 1, 2)]
    assert _drilled(service, result, "train:test") == {original, twin}
    assert _rows(train_test) == [("train:test", 1, 2)]
    assert train_val.buckets == ()


def test_a_group_spanning_three_folds_counts_once_per_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    second, _ = _with_twin(fixture, release, "triplet", of=twin)
    manifest = fixture.releases.manifest(second.id)
    (shared,) = {a.content_hash for a in manifest.assets if a.asset_id == twin}
    copies = [a.asset_id for a in manifest.assets if a.content_hash == shared]
    rest = [a.asset_id for a in manifest.assets if a.content_hash != shared]
    assert len(copies) == 3
    cut = SplitAssignment(train=(copies[0], *rest), val=(copies[1],), test=(copies[2],))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_leak(second.id, limit=2))

    assert _rows(result) == [("train:test", 1, 2), ("train:val", 1, 2)]
    assert result.next_cursor is not None
    rest_page = service.query(_leak(second.id, limit=2, cursor=result.next_cursor))
    assert _rows(rest_page) == [("val:test", 1, 2)]
    assert _drilled(service, rest_page, "val:test") == {copies[1], copies[2]}
    assert twin in copies


def test_a_duplicate_bucket_and_its_drill_down_decode_no_image(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    release, _ = _with_twin(fixture, _split(fixture))
    service = AnalyticsService(fixture.workspace)
    result = service.query(_ask(AnalyticsScopeKind.RELEASE, release.id, QUALITY, mode="compute"))
    (duplicate,) = [b for b in result.buckets if b.key == DUPLICATE]

    def refuse(*_: object, **__: object) -> object:
        raise AssertionError("the duplicate path decoded an image")

    monkeypatch.setattr(ImageMeasurementService, "decode", refuse)
    assert service.resolve_selection(duplicate.selection.token).total == 2
    with pytest.raises(AssertionError, match="decoded"):
        service.resolve_selection(
            next(b for b in result.buckets if b.key != DUPLICATE).selection.token
        )


def test_three_copies_of_one_image_are_one_duplicate_group(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    triplet, _ = _with_twin(fixture, release, "triplet", of=twin)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_ask(AnalyticsScopeKind.RELEASE, triplet.id, QUALITY, mode="compute"))

    assert _row(result, DUPLICATE) == (1, 3)


@pytest.mark.parametrize("change", ["version", "thresholds"])
def test_a_new_signal_algorithm_or_threshold_retires_old_cursors_and_tokens(
    trunk: Trunk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    first = service.query(_issues(trunk.dataset_id, limit=1))
    token, cursor = first.buckets[0].selection.token, first.next_cursor
    assert cursor is not None

    if change == "version":
        monkeypatch.setattr(_analytics_curation, "IMAGE_SIGNALS_VERSION", IMAGE_SIGNALS_VERSION + 1)
    else:
        moved = ImageSignalThresholds(min_short_edge=8)
        monkeypatch.setattr(_analytics_curation, "ImageSignalThresholds", lambda: moved)

    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(token)
    with pytest.raises(AnalyticsTokenInvalid):
        service.query(_issues(trunk.dataset_id, limit=1, cursor=cursor))
    again = service.query(_issues(trunk.dataset_id, limit=1))
    assert again.provenance is not None and first.provenance is not None
    assert again.provenance.params_hash != first.provenance.params_hash
    if change == "version":
        assert again.provenance.version == IMAGE_SIGNALS_VERSION + 1
    else:
        assert again.provenance.thresholds is not None
        assert again.provenance.thresholds["min_short_edge"] == 8


def test_a_member_outside_every_fold_is_not_leakage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    rest = [a.asset_id for a in fixture.releases.manifest(release.id).assets if a.asset_id != twin]
    cut = SplitAssignment(train=tuple(rest))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)

    result = AnalyticsService(fixture.workspace).query(_leak(release.id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.buckets == ()
    assert result.denominator is not None and result.denominator.value == 4


# --- the decode bound -----------------------------------------------------------------------


def _capped(monkeypatch: pytest.MonkeyPatch, cap: int) -> None:
    monkeypatch.setattr(_analytics_curation, "ANALYTICS_MAX_DECODED_IMAGES", cap)


def _decodes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object, **__: object) -> object:
        raise AssertionError("an image was decoded")

    monkeypatch.setattr(ImageMeasurementService, "decode", refuse)


def test_the_bound_is_a_thousand_images() -> None:
    assert ANALYTICS_MAX_DECODED_IMAGES == 1000


def test_a_scope_at_the_bound_is_measured_and_one_over_is_refused_undecoded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)

    _capped(monkeypatch, 4)
    at = service.query(_issues(fixture.dataset_id))
    assert at.status is AnalyticsStatus.AVAILABLE
    assert _row(at, C.IMAGE_TOO_SMALL) == (4, 4)

    _capped(monkeypatch, 3)
    _decodes_nothing(monkeypatch)
    over = service.query(_issues(fixture.dataset_id))
    assert over.status is AnalyticsStatus.UNAVAILABLE
    assert over.reason == (
        "scope too large: 4 images exceed the 3 an analytics query decodes; "
        "narrow it with class, geometry or split filters, or measure the dataset's images first"
    )
    assert over.buckets == () and over.selection is None and over.denominator is None


def test_filters_that_bring_a_scope_under_the_bound_are_measured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, *_) = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    _capped(monkeypatch, 3)

    signs = service.query(_issues(fixture.dataset_id, filters={"classes": ["sign"]}))

    assert signs.status is AnalyticsStatus.AVAILABLE
    assert _row(signs, C.IMAGE_TOO_SMALL) == (2, 2)
    assert _drilled(service, signs, C.IMAGE_TOO_SMALL) == {first, second}


def test_a_signal_drill_down_over_the_bound_is_refused_undecoded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    token = next(
        b for b in service.query(_issues(fixture.dataset_id)).buckets if b.key == C.IMAGE_TOO_SMALL
    ).selection.token

    _capped(monkeypatch, 3)
    _decodes_nothing(monkeypatch)
    with pytest.raises(AnalyticsTokenInvalid, match="scope too large: 4 images exceed the 3"):
        service.resolve_selection(token)


def test_duplicates_and_leakage_read_hashes_and_ignore_the_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    release, _ = _with_twin(fixture, _split(fixture))
    service = AnalyticsService(fixture.workspace)
    result = service.query(_ask(AnalyticsScopeKind.RELEASE, release.id, QUALITY, mode="compute"))
    (duplicate,) = [b for b in result.buckets if b.key == DUPLICATE]

    _capped(monkeypatch, 1)
    _decodes_nothing(monkeypatch)
    assert service.resolve_selection(duplicate.selection.token).total == 2
    leakage = service.query(_leak(release.id))
    assert leakage.status is AnalyticsStatus.AVAILABLE
