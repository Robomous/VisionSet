"""`diversity` and near-duplicate `split_leakage` over stored asset vectors, through the SDK.

Vectors are written through the real EmbeddingService with a provider that answers a chosen
vector per asset, as the embedding tests do.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from uuid import UUID

import pytest
from tests.kernel.test_analytics_curation import _ask, _drilled, _row, _rows, _split, _with_twin
from tests.kernel.test_analytics_service import _seeded
from tests.kernel.test_annotation_conformance import Fixture
from tests.kernel.test_embedding import MODEL, REV2
from tests.kernel.test_image_signals import Trunk

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid
from visionset.kernel.domain import (
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsScopeKind,
    AnalyticsStatus,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingVector,
    SplitAssignment,
    asset_embedding_key,
    decode_token,
    encode_token,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_COMPARED_VECTORS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.services import (
    AnalyticsService,
    EmbeddingService,
    ReleaseService,
    _analytics_similarity,
)

DIVERSITY = AnalyticsMetric.DIVERSITY
LEAKAGE = AnalyticsMetric.SPLIT_LEAKAGE
OTHER = MODEL.model_copy(update={"revision": REV2})
NEAR = [1.0, 0.0, 0.0, 0.0]
NEAR_TOO = [0.99, 0.05, 0.0, 0.0]
APART = [0.0, 1.0, 0.0, 0.0]
ELSEWHERE = [0.0, 0.0, 1.0, 0.0]


class Chosen:
    """A provider answering each asset's chosen vector, under any key it is asked for."""

    def __init__(self, by_key: Mapping[str, list[float]]) -> None:
        self.by_key = by_key

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for key in request.expected_keys():
            yield EmbeddingResult(key, EmbeddingVector.of(self.by_key[key]))


def _hash(fixture: Fixture, asset_id: UUID) -> str:
    with fixture.workspace.unit_of_work() as uow:
        asset = uow.assets.get(asset_id)
    assert asset is not None
    return asset.content_hash


def _embed(
    fixture: Fixture, vectors: Mapping[UUID, list[float]], model: EmbeddingModel = MODEL
) -> None:
    by_key = {
        asset_embedding_key(_hash(fixture, asset_id), model): values
        for asset_id, values in vectors.items()
    }
    EmbeddingService(fixture.workspace).embed(
        fixture.project.id,
        [EmbeddingSubject.of_asset(asset_id) for asset_id in vectors],
        model,
        Chosen(by_key),
    )


def _diversity(scope_id: UUID, model: EmbeddingModel | None = MODEL, **knobs: object):  # type: ignore[no-untyped-def]
    extra = {} if model is None else {"embedding_model": model.model_dump()}
    return _ask(AnalyticsScopeKind.DATASET, scope_id, DIVERSITY, **extra, **knobs)


def _four(tmp_path: Path) -> tuple[Fixture, list[UUID]]:
    fixture, assets = _seeded(tmp_path)
    first, second, third, empty = assets
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART, empty: ELSEWHERE})
    return fixture, assets


def test_near_duplicates_and_singletons_are_counted_and_drill_down(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_diversity(fixture.dataset_id))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.group_by is AnalyticsGroupBy.SIMILARITY and result.unit == "groups"
    assert _rows(result) == [("near_duplicate", 1, 2), ("singleton", 2, 2)]
    assert _drilled(service, result, "near_duplicate") == {first, second}
    assert _drilled(service, result, "singleton") == {third, empty}
    assert result.denominator is not None and result.denominator.value == 4
    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured) == (4, 4)
    assert (result.coverage.missing, result.coverage.stale) == (0, 0)
    assert result.provenance is not None
    assert result.provenance.thresholds == {"min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE}
    assert result.provenance.embedding_model == MODEL
    assert ANALYTICS_NEAR_DUPLICATE_COSINE == 0.95 and ANALYTICS_MAX_COMPARED_VECTORS == 500


def test_without_a_model_diversity_says_to_name_one(tmp_path: Path) -> None:
    fixture, _ = _four(tmp_path)

    result = AnalyticsService(fixture.workspace).query(_diversity(fixture.dataset_id, None))

    assert result.status is AnalyticsStatus.UNAVAILABLE
    assert result.reason is not None and "name the embedding model" in result.reason


def test_missing_vectors_are_reported_and_not_compared(tmp_path: Path) -> None:
    fixture, (first, second, third, _) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})

    result = AnalyticsService(fixture.workspace).query(_diversity(fixture.dataset_id))

    assert _rows(result) == [("near_duplicate", 1, 2), ("singleton", 1, 1)]
    assert result.coverage is not None
    assert (result.coverage.measured, result.coverage.missing, result.coverage.stale) == (3, 1, 0)


def test_vectors_of_another_model_are_stale_reported_and_excluded(tmp_path: Path) -> None:
    fixture, (first, *_) = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)

    before = service.query(_diversity(fixture.dataset_id, OTHER))
    assert before.status is AnalyticsStatus.AVAILABLE and before.buckets == ()
    assert before.coverage is not None
    assert (before.coverage.measured, before.coverage.stale, before.coverage.missing) == (0, 4, 0)

    _embed(fixture, {first: APART}, OTHER)
    after = service.query(_diversity(fixture.dataset_id, OTHER))
    assert _rows(after) == [("singleton", 1, 1)]
    assert _drilled(service, after, "singleton") == {first}
    assert after.coverage is not None
    assert (after.coverage.measured, after.coverage.stale) == (1, 3)


def test_an_empty_scope_compares_nothing(tmp_path: Path) -> None:
    trunk = Trunk(tmp_path)
    result = AnalyticsService(trunk.workspace).query(_diversity(trunk.dataset_id))

    assert result.status is AnalyticsStatus.AVAILABLE and result.buckets == ()
    assert result.coverage is not None and result.coverage.total == 0
    trunk.workspace.close()


def test_filters_narrow_the_vectors_compared(tmp_path: Path) -> None:
    fixture, (first, second, *_) = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)

    signs = service.query(_diversity(fixture.dataset_id, filters={"classes": ["sign"]}))
    tags = service.query(_diversity(fixture.dataset_id, filters={"classes": ["tag"]}))

    assert _rows(signs) == [("near_duplicate", 1, 2)]
    assert _drilled(service, signs, "near_duplicate") == {first, second}
    assert _rows(tags) == [("singleton", 1, 1)]
    assert signs.coverage is not None and signs.coverage.total == 4


def _no_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(EmbeddingService, "read", refuse)


def test_a_scope_over_the_vector_bound_is_refused_before_any_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 4)
    at = service.query(_diversity(fixture.dataset_id))
    token = at.buckets[0].selection.token
    assert at.status is AnalyticsStatus.AVAILABLE

    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)
    _no_reads(monkeypatch)
    over = service.query(_diversity(fixture.dataset_id))
    assert over.status is AnalyticsStatus.UNAVAILABLE
    assert over.reason == (
        "scope too large: 4 vectors exceed the 3 an analytics query compares; "
        "narrow it with class, geometry or split filters"
    )
    with pytest.raises(AnalyticsTokenInvalid, match="4 vectors exceed the 3"):
        service.resolve_selection(token)


def test_a_narrowed_scope_under_the_bound_is_compared(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, *_) = _four(tmp_path)
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)

    signs = AnalyticsService(fixture.workspace).query(
        _diversity(fixture.dataset_id, filters={"classes": ["sign"]})
    )

    assert _rows(signs) == [("near_duplicate", 1, 2)]


def test_answers_are_deterministic_and_class_counts_tokens_carry_no_model(tmp_path: Path) -> None:
    fixture, _ = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)

    first = service.query(_diversity(fixture.dataset_id))
    again = service.query(_diversity(fixture.dataset_id))
    assert [(b.key, b.value, b.selection.token) for b in first.buckets] == [
        (b.key, b.value, b.selection.token) for b in again.buckets
    ]
    counted = service.query(_ask(AnalyticsScopeKind.DATASET, fixture.dataset_id, "class_counts"))
    document = decode_token(counted.buckets[0].selection.token)
    assert isinstance(document, dict)
    assert {"embedding_model", "vectors", "algorithm"}.isdisjoint(document)


def test_cursors_and_tokens_are_bound_to_the_model_and_the_vectors(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    service = AnalyticsService(fixture.workspace)
    page = service.query(_diversity(fixture.dataset_id, limit=1))
    token, cursor = page.buckets[0].selection.token, page.next_cursor
    assert cursor is not None

    with pytest.raises(AnalyticsTokenInvalid):
        service.query(_diversity(fixture.dataset_id, OTHER, limit=1, cursor=cursor))
    document = decode_token(token)
    assert isinstance(document, dict)
    swapped = encode_token({**document, "embedding_model": OTHER.model_dump(mode="json")})
    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(swapped)
    unnamed = {key: value for key, value in document.items() if key != "embedding_model"}
    with pytest.raises(AnalyticsTokenInvalid):
        service.resolve_selection(encode_token(unnamed))

    _embed(fixture, {empty: APART}, OTHER)
    assert service.resolve_selection(token).total == 2
    _embed(fixture, {empty: NEAR})
    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(token)
    with pytest.raises(AnalyticsSelectionStale):
        service.query(_diversity(fixture.dataset_id, limit=1, cursor=cursor))


# --- split_leakage with a model -------------------------------------------------------------


def _leak(release_id: UUID, model: EmbeddingModel | None = MODEL, **knobs: object):  # type: ignore[no-untyped-def]
    extra = {} if model is None else {"embedding_model": model.model_dump()}
    return _ask(AnalyticsScopeKind.RELEASE, release_id, LEAKAGE, **extra, **knobs)


def test_near_duplicates_across_folds_are_their_own_buckets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, third, empty) = _four(tmp_path)
    release = _split(fixture)
    cut = SplitAssignment(train=(first, third), val=(empty,), test=(second,))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    service = AnalyticsService(fixture.workspace)

    named = service.query(_leak(release.id))
    plain = service.query(_leak(release.id, None))

    assert _rows(named) == [("similar:train:test", 1, 2)]
    assert _drilled(service, named, "similar:train:test") == {first, second}
    assert plain.buckets == ()
    assert named.provenance is not None and named.provenance.embedding_model == MODEL
    assert plain.provenance is not None and plain.provenance.embedding_model is None
    assert named.provenance.params_hash != plain.provenance.params_hash


def test_near_duplicates_inside_one_fold_do_not_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, third, empty) = _four(tmp_path)
    release = _split(fixture)
    cut = SplitAssignment(train=(first, second), val=(third,), test=(empty,))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)

    result = AnalyticsService(fixture.workspace).query(_leak(release.id))

    assert result.status is AnalyticsStatus.AVAILABLE and result.buckets == ()
    assert result.coverage is not None and result.coverage.measured == 4


def test_leakage_on_a_dataset_stays_unavailable_with_a_model(tmp_path: Path) -> None:
    fixture, _ = _four(tmp_path)

    result = AnalyticsService(fixture.workspace).query(
        _ask(
            AnalyticsScopeKind.DATASET,
            fixture.dataset_id,
            LEAKAGE,
            embedding_model=MODEL.model_dump(),
        )
    )

    assert result.status is AnalyticsStatus.UNAVAILABLE


def test_an_exact_hash_leakage_drill_down_reads_no_vector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _four(tmp_path)
    release, twin = _with_twin(fixture, _split(fixture))
    assets = fixture.releases.manifest(release.id).assets
    (shared,) = {a.content_hash for a in assets if a.asset_id == twin}
    (original,) = {a.asset_id for a in assets if a.content_hash == shared} - {twin}
    rest = [a.asset_id for a in assets if a.content_hash != shared]
    cut = SplitAssignment(train=(original, *rest), test=(twin,))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    service = AnalyticsService(fixture.workspace)
    result = service.query(_leak(release.id))
    assert _row(result, "train:test") == (1, 2)

    _no_reads(monkeypatch)
    (exact,) = [b for b in result.buckets if b.key == "train:test"]
    assert service.resolve_selection(exact.selection.token).total == 2


# --- review: revision, refusals, unusable vectors, coverage partition ------------------------


class Every:
    """A provider answering every key it is asked for, region keys included, with one vector."""

    def __init__(self, values: list[float]) -> None:
        self.values = values

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for key in request.expected_keys():
            yield EmbeddingResult(key, EmbeddingVector.of(self.values))


def _of_release(metric: AnalyticsMetric, release_id: UUID, model: EmbeddingModel | None = MODEL):  # type: ignore[no-untyped-def]
    extra = {} if model is None else {"embedding_model": model.model_dump()}
    return _ask(AnalyticsScopeKind.RELEASE, release_id, metric, **extra)


def test_a_new_vector_moves_the_evidence_revision_and_nothing_else(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    release = _split(fixture)
    service = AnalyticsService(fixture.workspace)
    counted = service.query(_of_release(AnalyticsMetric.CLASS_COUNTS, release.id, None))
    before = service.query(_of_release(DIVERSITY, release.id))

    _embed(fixture, {empty: ELSEWHERE})
    after = service.query(_of_release(DIVERSITY, release.id))

    assert _rows(before) == [("near_duplicate", 1, 2), ("singleton", 1, 1)]
    assert _rows(after) == [("near_duplicate", 1, 2), ("singleton", 2, 2)]
    assert before.provenance is not None and after.provenance is not None
    assert before.provenance.params_hash == after.provenance.params_hash
    assert before.scope.evidence_revision != after.scope.evidence_revision
    assert after.scope.evidence_revision.startswith(f"{release.id}+")
    assert counted.scope.evidence_revision == str(release.id)
    plain = service.query(_of_release(LEAKAGE, release.id, None))
    assert plain.scope.evidence_revision == str(release.id)


def test_a_model_is_ignored_by_metrics_that_compare_no_vectors(tmp_path: Path) -> None:
    fixture, _ = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)
    for metric, knobs in (
        (AnalyticsMetric.CLASS_COUNTS, {}),
        (AnalyticsMetric.QUALITY_ISSUE_COUNTS, {"mode": "compute"}),
    ):
        plain = service.query(_ask(AnalyticsScopeKind.DATASET, fixture.dataset_id, metric, **knobs))
        named = service.query(
            _ask(
                AnalyticsScopeKind.DATASET,
                fixture.dataset_id,
                metric,
                embedding_model=MODEL.model_dump(),
                **knobs,
            )
        )
        assert named.model_dump(exclude={"scope"}) == plain.model_dump(exclude={"scope"})
        assert named.scope.evidence_revision == plain.scope.evidence_revision


def test_leakage_over_the_bound_with_a_model_says_how_to_get_the_exact_buckets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _four(tmp_path)
    release = _split(fixture)
    service = AnalyticsService(fixture.workspace)
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)

    named = service.query(_leak(release.id))
    plain = service.query(_leak(release.id, None))

    assert named.status is AnalyticsStatus.UNAVAILABLE
    assert named.reason is not None and "drop embedding_model" in named.reason
    assert plain.status is AnalyticsStatus.AVAILABLE


@pytest.mark.parametrize("case", ["zero", "dimension"])
def test_a_vector_that_cannot_be_compared_counts_as_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    _embed(fixture, {empty: [0.0, 0.0, 0.0, 0.0] if case == "zero" else [1.0, 0.0, 0.0]})
    service = AnalyticsService(fixture.workspace)

    result = service.query(_diversity(fixture.dataset_id))

    assert _rows(result) == [("near_duplicate", 1, 2), ("singleton", 1, 1)]
    assert _drilled(service, result, "singleton") == {third}
    assert result.coverage is not None
    assert (result.coverage.measured, result.coverage.missing, result.coverage.stale) == (3, 1, 0)
    cut = SplitAssignment(train=(first, empty), test=(second, third))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    leak = service.query(_leak(_split(fixture).id))
    assert _rows(leak) == [("similar:train:test", 1, 2)]
    assert leak.coverage is not None and leak.coverage.missing == 1


def test_a_stale_selection_is_stale_even_over_the_vector_bound(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    service = AnalyticsService(fixture.workspace)
    token = service.query(_diversity(fixture.dataset_id)).buckets[0].selection.token
    _embed(fixture, {empty: ELSEWHERE})
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)

    with pytest.raises(AnalyticsSelectionStale, match="stored embedding vectors changed"):
        service.resolve_selection(token)


@pytest.mark.parametrize("cursor", ["garbage", "foreign"])
def test_a_bad_cursor_is_refused_on_an_unavailable_model_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cursor: str
) -> None:
    fixture, _ = _four(tmp_path)
    service = AnalyticsService(fixture.workspace)
    if cursor == "foreign":
        page = service.query(
            _ask(AnalyticsScopeKind.DATASET, fixture.dataset_id, "class_counts", limit=1)
        )
        assert page.next_cursor is not None
        cursor = page.next_cursor
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", 3)

    with pytest.raises(AnalyticsTokenInvalid):
        service.query(_diversity(fixture.dataset_id, cursor=cursor))
    with pytest.raises(AnalyticsTokenInvalid):
        service.query(
            _ask(
                AnalyticsScopeKind.DATASET,
                fixture.dataset_id,
                LEAKAGE,
                embedding_model=MODEL.model_dump(),
                cursor=cursor,
            )
        )


def _region_of(fixture: Fixture, asset_id: UUID) -> UUID:
    with fixture.workspace.unit_of_work() as uow:
        return next(one.id for one in uow.annotations.list(asset_id) if one.label_class == "sign")


def test_coverage_is_per_whole_asset_vector_and_ignores_region_vectors(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR}, OTHER)
    service = EmbeddingService(fixture.workspace)
    service.embed(
        fixture.project.id,
        [
            EmbeddingSubject.of_region(_region_of(fixture, first)),
            EmbeddingSubject.of_region(_region_of(fixture, second)),
        ],
        MODEL,
        Every(NEAR),
    )
    _embed(fixture, {third: APART, empty: ELSEWHERE})

    result = AnalyticsService(fixture.workspace).query(_diversity(fixture.dataset_id))

    assert _rows(result) == [("singleton", 2, 2)]
    assert result.coverage is not None
    assert (result.coverage.measured, result.coverage.missing, result.coverage.stale) == (2, 1, 1)


def test_a_group_across_three_folds_counts_once_per_pair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: NEAR, empty: ELSEWHERE})
    release = _split(fixture)
    cut = SplitAssignment(train=(first, empty), val=(second,), test=(third,))
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_leak(release.id))

    assert _rows(result) == [
        ("similar:train:test", 1, 2),
        ("similar:train:val", 1, 2),
        ("similar:val:test", 1, 2),
    ]
    assert _drilled(service, result, "similar:val:test") == {second, third}


def test_diversity_answers_over_a_release(tmp_path: Path) -> None:
    fixture, (first, second, *_) = _four(tmp_path)
    release = _split(fixture)
    service = AnalyticsService(fixture.workspace)

    result = service.query(_of_release(DIVERSITY, release.id))

    assert _rows(result) == [("near_duplicate", 1, 2), ("singleton", 2, 2)]
    assert _drilled(service, result, "near_duplicate") == {first, second}
