"""`image_quality_distribution` and `embedding_score_distribution`, through AnalyticsService.

Each histogram is held against the quality report that scores the same thing, so a bin reaches
exactly the assets whose report value falls between its edges.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.media import write_image
from tests.kernel.test_analytics_curation import _ask, _capped, _drilled
from tests.kernel.test_analytics_service import _valid
from tests.kernel.test_analytics_similarity import _embed
from tests.kernel.test_annotation_conformance import ANNOTATED, Fixture
from tests.kernel.test_embedding import MODEL, REV2
from tests.kernel.test_image_signals import Trunk, _degraded

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    IMAGE_SIGNALS_VERSION,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsStatus,
    EmbeddingModel,
    ImageSignalCode,
    ImageSignalThresholds,
)
from visionset.kernel.domain.embedding_outliers import (
    EMBEDDING_OUTLIERS_VERSION,
    cosine_distances,
    unit_of,
)
from visionset.kernel.domain.embedding_representativeness import (
    EMBEDDING_REPRESENTATIVENESS_VERSION,
    uniqueness_scores,
)
from visionset.kernel.services import (
    AnalyticsService,
    EmbeddingService,
    QualityService,
    _analytics_similarity,
)

IMAGES = AnalyticsMetric.IMAGE_QUALITY_DISTRIBUTION
SCORES = AnalyticsMetric.EMBEDDING_SCORE_DISTRIBUTION
C = ImageSignalCode
OTHER = MODEL.model_copy(update={"revision": REV2})
#: Seven vectors close together and one far from them.
CLUSTER = [[1.0, 0.02 * index, 0.01 * (index % 3), 0.0] for index in range(7)]
FAR = [0.0, 0.1, 1.0, 0.3]


def _images(scope_id: UUID, **knobs: object) -> AnalyticsQuery:
    return _ask(AnalyticsScopeKind.DATASET, scope_id, IMAGES, mode="compute", **knobs)


def _scores(
    scope_id: UUID, group_by: str, model: EmbeddingModel | None = MODEL, **knobs: object
) -> AnalyticsQuery:
    extra = {} if model is None else {"embedding_model": model.model_dump()}
    return _ask(AnalyticsScopeKind.DATASET, scope_id, SCORES, group_by=group_by, **extra, **knobs)


def _bin_of(result: AnalyticsResult, value: float) -> str:
    assert result.histogram is not None
    edges = result.histogram.edges
    return str(min(bisect_right(edges, value) - 1, len(edges) - 2))


def _binned(service: AnalyticsService, result: AnalyticsResult) -> dict[UUID, str]:
    return {
        asset_id: bucket.key
        for bucket in result.buckets
        for asset_id in _drilled(service, result, bucket.key)
    }


@pytest.fixture
def trunk(tmp_path: Path) -> Iterator[Trunk]:
    made = Trunk(tmp_path)
    yield made
    made.workspace.close()


# --- image_quality_distribution -------------------------------------------------------------


def test_each_measurement_bins_every_image_where_the_signal_report_measured_it(
    trunk: Trunk, tmp_path: Path
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    for group_by, code in (
        ("sharpness", C.IMAGE_BLURRY),
        ("brightness", C.IMAGE_UNDEREXPOSED),
        ("contrast", C.IMAGE_LOW_CONTRAST),
        ("clipped_fraction", C.IMAGE_CLIPPED),
        ("short_edge", C.IMAGE_TOO_SMALL),
    ):
        (signal,) = [one for one in trunk.report().signals if one.code == code]

        result = service.query(_images(trunk.dataset_id, group_by=group_by, bins=8))

        assert result.status is AnalyticsStatus.AVAILABLE and result.reason is None, group_by
        assert result.group_by == group_by and result.unit == "images", (group_by, code)
        assert result.histogram is not None and len(result.histogram.counts) == 8, (group_by, code)
        assert [b.key for b in result.buckets] == [str(index) for index in range(8)], group_by
        assert sum(result.histogram.counts) == 9, (group_by, code)
        assert result.coverage is not None, (group_by, code)
        assert (result.coverage.total, result.coverage.measured, result.coverage.missing) == (
            9,
            9,
            0,
        ), (group_by, code)
        assert result.denominator is not None and result.denominator.value == 9, (group_by, code)
        assert result.provenance is not None, (group_by, code)
        assert result.provenance.algorithm == "image_quality_distribution", (group_by, code)
        assert result.provenance.version == IMAGE_SIGNALS_VERSION, (group_by, code)
        assert result.provenance.thresholds == ImageSignalThresholds().model_dump(), group_by
        placed = _binned(service, result)
        assert len(placed) == 9, (group_by, code)
        for row in signal.evidence:
            assert row.measured is not None
            assert placed[UUID(row.asset_id)] == _bin_of(result, row.measured)


def test_the_default_measurement_is_sharpness(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)

    result = AnalyticsService(trunk.workspace).query(_images(trunk.dataset_id))

    assert result.group_by is AnalyticsGroupBy.SHARPNESS
    assert result.histogram is not None and len(result.histogram.counts) == 20


def test_read_mode_names_why_image_measurements_need_compute(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)

    result = AnalyticsService(trunk.workspace).query(
        _ask(AnalyticsScopeKind.DATASET, trunk.dataset_id, IMAGES)
    )

    assert result.status is AnalyticsStatus.UNAVAILABLE
    assert result.reason == (
        "9 of 9 images have no kept measurement; query with mode=compute to decode them now, or "
        "measure the dataset's images first. An image that does not decode, or has left the "
        "dataset, never gets one"
    )


def test_missing_media_and_other_modalities_are_counted_and_never_binned(
    trunk: Trunk, tmp_path: Path
) -> None:
    kept = trunk.add("ok", write_image(tmp_path / "ok.png", size=(256, 192)))
    trunk.add("gone", None)
    trunk.add("scan", None, modality="point_cloud")
    service = AnalyticsService(trunk.workspace)

    result = service.query(_images(trunk.dataset_id, group_by="short_edge", bins=2))

    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured, result.coverage.missing) == (3, 1, 1)
    assert result.reason == ("1 image(s) whose media is missing; 1 asset(s) that are not images")
    assert result.histogram is not None and result.histogram.edges == (192.0, 192.5, 193.0)
    assert _binned(service, result) == {kept: "0"}


def test_an_empty_scope_is_available_with_no_histogram(trunk: Trunk) -> None:
    result = AnalyticsService(trunk.workspace).query(_images(trunk.dataset_id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.buckets == () and result.histogram is None
    assert result.selection is not None and result.selection.assets == 0


def test_bins_page_in_numeric_order(trunk: Trunk, tmp_path: Path) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    keys: list[str] = []
    cursor = None
    while True:
        page = service.query(_images(trunk.dataset_id, bins=12, limit=5, cursor=cursor))
        keys.extend(b.key for b in page.buckets)
        cursor = page.next_cursor
        if cursor is None:
            break

    assert keys == [str(index) for index in range(12)]


def test_a_bin_token_goes_stale_when_an_image_it_measured_vanishes(
    trunk: Trunk, tmp_path: Path
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    result = service.query(_images(trunk.dataset_id, bins=2))
    tokens = [result.selection, *(b.selection for b in result.buckets)]
    with trunk.workspace.unit_of_work() as uow:
        gone = uow.assets.get(trunk.ids["normal"])
    assert gone is not None
    next((tmp_path / "ws").rglob(gone.content_hash)).unlink()

    for one in tokens:
        assert one is not None
        with pytest.raises(AnalyticsSelectionStale, match="images measured"):
            service.resolve_selection(one.token)
    again = service.query(_images(trunk.dataset_id, bins=2))
    assert again.coverage is not None and again.coverage.missing == 1
    assert sum(b.assets for b in again.buckets) == 8


def test_an_image_scope_over_the_bound_is_refused_undecoded(
    trunk: Trunk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _degraded(trunk, tmp_path)
    service = AnalyticsService(trunk.workspace)
    token = service.query(_images(trunk.dataset_id)).buckets[0].selection.token

    def refuse(*_: object) -> object:
        raise AssertionError("an image was decoded")

    _capped(monkeypatch, 8)
    monkeypatch.setattr(QualityService, "measurements", refuse)
    over = service.query(_images(trunk.dataset_id))
    assert over.status is AnalyticsStatus.UNAVAILABLE
    assert over.reason is not None and over.reason.startswith(
        "scope too large: 9 images exceed the 8"
    )
    with pytest.raises(AnalyticsTokenInvalid, match="9 images exceed the 8"):
        service.resolve_selection(token)


# --- embedding_score_distribution -----------------------------------------------------------


def _eight(tmp_path: Path, *, far_too: bool = True, signs: int = 0) -> tuple[Fixture, list[UUID]]:
    fixture = Fixture(tmp_path, images=8)
    job = fixture.working()
    if signs:
        fixture.annotations.add(job.id, [_valid(one, "sign") for one in fixture.assets[:signs]])
    for asset_id in fixture.assets[signs:]:
        fixture.jobs.mark(job.id, asset_id, ANNOTATED)
    fixture.close_out(job)
    *close, far = fixture.assets
    _embed(fixture, dict(zip(close, CLUSTER, strict=True)))
    if far_too:
        _embed(fixture, {far: FAR})
    return fixture, fixture.assets


def test_uniqueness_and_representativeness_are_the_reports_scores_per_asset(
    tmp_path: Path,
) -> None:
    fixture, assets = _eight(tmp_path)
    service = AnalyticsService(fixture.workspace)
    report = QualityService(fixture.workspace).assess_embedding_representativeness(
        fixture.dataset_id, MODEL
    )
    (group,) = report.groups
    assert len(group.most_unique) == 8

    for grouping, score in (
        ("uniqueness", lambda row: row.uniqueness),
        ("representativeness", lambda row: row.representativeness),
    ):
        result = service.query(_scores(fixture.dataset_id, grouping, bins=4))
        assert result.status is AnalyticsStatus.AVAILABLE and result.reason is None
        assert result.unit == "assets"
        assert result.coverage is not None
        assert (result.coverage.total, result.coverage.measured) == (8, 8)
        assert (result.coverage.missing, result.coverage.stale) == (0, 0)
        assert result.provenance is not None
        assert result.provenance.version == EMBEDDING_REPRESENTATIVENESS_VERSION
        assert result.provenance.embedding_model == MODEL
        assert result.provenance.thresholds == {
            "k": 5.0,
            "min_group_size": 5.0,
            "coverage_radius": 0.3,
            "seed": 0.0,
        }
        assert "+" in result.scope.evidence_revision
        placed = _binned(service, result)
        assert placed == {row.asset_id: _bin_of(result, score(row)) for row in group.most_unique}
    assert group.most_unique[0].asset_id == assets[-1]


def test_outlier_scores_are_the_reports_local_outlier_factor(tmp_path: Path) -> None:
    fixture, assets = _eight(tmp_path)
    service = AnalyticsService(fixture.workspace)
    report = QualityService(fixture.workspace).assess_embedding_outliers(fixture.dataset_id, MODEL)
    assert [one.asset_id for one in report.outliers] == [assets[-1]]

    result = service.query(_scores(fixture.dataset_id, "outlier_score", bins=3))

    assert result.provenance is not None
    assert result.provenance.version == EMBEDDING_OUTLIERS_VERSION
    assert result.provenance.thresholds == {"k": 5.0, "max_lof": 1.5, "max_knn_distance": 0.5}
    assert result.histogram is not None and result.histogram.edges[-1] == report.outliers[0].lof
    assert _drilled(service, result, "2") == {assets[-1]}
    assert sum(result.histogram.counts) == 8


def test_a_filtered_scope_is_scored_among_its_own_vectors_not_the_trunks(
    tmp_path: Path,
) -> None:
    fixture, assets = _eight(tmp_path, signs=6)
    service = AnalyticsService(fixture.workspace)
    report = QualityService(fixture.workspace).assess_embedding_representativeness(
        fixture.dataset_id, MODEL
    )
    trunk = {row.asset_id: row.uniqueness for row in report.groups[0].most_unique}
    among = [
        round(one, 4)
        for one in uniqueness_scores(cosine_distances([unit_of(one) for one in CLUSTER[:6]]), 5)
    ]
    filtered = dict(zip(assets[:6], among, strict=True))

    result = service.query(
        _scores(fixture.dataset_id, "uniqueness", bins=4, filters={"classes": ["sign"]})
    )

    assert result.coverage is not None and result.coverage.measured == 6
    assert result.histogram is not None
    assert (result.histogram.edges[0], result.histogram.edges[-1]) == (min(among), max(among))
    assert _binned(service, result) == {
        asset_id: _bin_of(result, value) for asset_id, value in filtered.items()
    }
    assert any(trunk[asset_id] != value for asset_id, value in filtered.items())


def test_without_a_model_embedding_scores_say_to_name_one(tmp_path: Path) -> None:
    fixture, _ = _eight(tmp_path)

    result = AnalyticsService(fixture.workspace).query(
        _scores(fixture.dataset_id, "uniqueness", None)
    )

    assert result.status is AnalyticsStatus.UNAVAILABLE
    assert result.reason is not None and result.reason.startswith(
        "embedding_score_distribution compares stored embedding vectors"
    )


def test_missing_and_stale_vectors_are_reported_and_too_few_score_nothing(tmp_path: Path) -> None:
    fixture, assets = _eight(tmp_path)
    _embed(fixture, {assets[0]: FAR}, OTHER)

    result = AnalyticsService(fixture.workspace).query(
        _scores(fixture.dataset_id, "uniqueness", OTHER)
    )

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.coverage is not None
    assert (result.coverage.measured, result.coverage.missing, result.coverage.stale) == (0, 0, 7)
    assert result.reason is not None and "at least 6 are needed" in result.reason
    assert result.buckets == () and result.histogram is None


def test_a_scope_over_the_vector_bound_is_refused_before_any_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _eight(tmp_path)
    service = AnalyticsService(fixture.workspace)
    token = service.query(_scores(fixture.dataset_id, "outlier_score")).buckets[0].selection.token

    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 7)
    monkeypatch.setattr(EmbeddingService, "read", refuse)
    over = service.query(_scores(fixture.dataset_id, "outlier_score"))
    assert over.status is AnalyticsStatus.UNAVAILABLE
    assert over.reason is not None and over.reason.startswith(
        "scope too large: 8 vectors exceed the 7"
    )
    with pytest.raises(AnalyticsTokenInvalid, match="8 vectors exceed the 7"):
        service.resolve_selection(token)


def test_a_bin_token_goes_stale_when_the_vectors_move(tmp_path: Path) -> None:
    fixture, assets = _eight(tmp_path, far_too=False)
    service = AnalyticsService(fixture.workspace)
    result = service.query(_scores(fixture.dataset_id, "uniqueness", limit=1))
    token, cursor = result.buckets[0].selection.token, result.next_cursor
    assert cursor is not None
    assert result.coverage is not None and result.coverage.missing == 1

    _embed(fixture, {assets[-1]: FAR})

    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(token)
    with pytest.raises(AnalyticsSelectionStale):
        service.query(_scores(fixture.dataset_id, "uniqueness", limit=1, cursor=cursor))


def test_embedding_scores_answer_over_a_release(tmp_path: Path) -> None:
    fixture, _ = _eight(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "v1")

    result = AnalyticsService(fixture.workspace).query(
        _ask(
            AnalyticsScopeKind.RELEASE,
            release.id,
            SCORES,
            group_by="representativeness",
            embedding_model=MODEL.model_dump(),
        )
    )

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.coverage is not None and result.coverage.measured == 8
