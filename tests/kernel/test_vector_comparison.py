"""A kept vector comparison: what it answers, what it is reused for, and what keeps nothing."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.kernel.test_analytics_curation import _ask, _drilled, _row, _rows, _split, _with_twin
from tests.kernel.test_analytics_service import _other_dataset, _seeded
from tests.kernel.test_analytics_similarity import (
    APART,
    DIVERSITY,
    ELSEWHERE,
    LEAKAGE,
    NEAR,
    NEAR_TOO,
    OTHER,
    _embed,
    _no_reads,
)
from tests.kernel.test_annotation_conformance import Fixture
from tests.kernel.test_embedding import MODEL

from visionset.kernel import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    CurationViewSpecInvalid,
    EmbeddingInvalid,
    VectorComparisonSuperseded,
    WorkspaceBusy,
)
from visionset.kernel.domain import (
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    CurationViewSpec,
    EmbeddingModel,
    PublishOutcome,
    Release,
    SplitAssignment,
    canonical_bytes,
)
from visionset.kernel.domain.near_pairs import NearPairs
from visionset.kernel.services import (
    AnalyticsService,
    CurationViewService,
    ReleaseService,
    VectorComparisonService,
    _analytics_similarity,
    vector_comparison_service,
)

DATASET = AnalyticsScopeKind.DATASET
RELEASE = AnalyticsScopeKind.RELEASE
FOUR = (NEAR, NEAR_TOO, APART, ELSEWHERE)


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made, assets = _seeded(tmp_path)
    _embed(made, dict(zip(assets, FOUR, strict=True)))
    yield made
    made.workspace.close()


def _trunk(fixture: Fixture) -> AnalyticsScopeRef:
    return AnalyticsScopeRef(kind=DATASET, id=fixture.dataset_id)


def _release(release_id: UUID) -> AnalyticsScopeRef:
    return AnalyticsScopeRef(kind=RELEASE, id=release_id)


def _limit(monkeypatch: pytest.MonkeyPatch, vectors: int) -> None:
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_MAX_COMPARED_VECTORS", vectors)


def _compare(fixture: Fixture, scope: AnalyticsScopeRef | None = None, **knobs: Any) -> Any:
    service = VectorComparisonService(fixture.workspace)
    return service.compare(scope or _trunk(fixture), MODEL, **knobs)


def _status(
    fixture: Fixture, scope: AnalyticsScopeRef | None = None, model: EmbeddingModel = MODEL
) -> Any:
    return VectorComparisonService(fixture.workspace).status(scope or _trunk(fixture), model)


def _asked(scope: AnalyticsScopeRef, metric: str = DIVERSITY, **knobs: object) -> Any:
    return _ask(scope.kind, scope.id, metric, embedding_model=MODEL.model_dump(), **knobs)


def _said(result: AnalyticsResult) -> dict[str, Any]:
    return result.model_dump(exclude={"scope": {"computed_at"}})


def _payload(fixture: Fixture) -> bytes | None:
    service = VectorComparisonService(fixture.workspace)
    found = service._vectors(_trunk(fixture), MODEL)
    return fixture.workspace.derived_results.get(
        service._key(found.project_id, found.judged, MODEL)
    )


def _cut(monkeypatch: pytest.MonkeyPatch, **folds: tuple[UUID, ...]) -> None:
    cut = SplitAssignment(**folds)  # type: ignore[arg-type]
    monkeypatch.setattr(ReleaseService, "assignment", lambda self, release_id: cut)


# --- what a kept comparison answers -----------------------------------------------------------


def test_kept_pairs_answer_what_comparing_now_answers_token_for_token(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second, third, empty = fixture.assets
    trunk, release = _trunk(fixture), _release(_split(fixture).id)
    _cut(monkeypatch, train=(first, third), val=(empty,), test=(second,))
    service = AnalyticsService(fixture.workspace)
    within = service.query(_ask(DATASET, fixture.dataset_id, "class_counts")).buckets
    signs = next(one.selection.token for one in within if one.key == "sign")
    compared = AnalyticsComparisonQuery.model_validate(
        {
            "baseline": {"selection": signs},
            "proposed": {"scope": trunk.model_dump()},
            "metric": DIVERSITY,
            "embedding_model": MODEL.model_dump(),
        }
    )
    queries = [
        _asked(trunk),
        _asked(trunk, limit=1),
        _asked(trunk, filters={"classes": ["sign"]}),
        _asked(trunk, filters={"classes": ["tag"]}),
        _asked(release),
        _asked(release, filters={"splits": ["train"]}),
        _asked(release, LEAKAGE),
        _asked(release, LEAKAGE, filters={"splits": ["train", "test"]}),
    ]

    def answers() -> list[Any]:
        results = [service.query(one) for one in queries]
        sides = service.compare(compared)
        results += [sides.baseline, sides.proposed]
        tokens = [one.selection.token for result in results for one in result.buckets]
        return [
            *map(_said, results),
            sides.deltas,
            [service.occurrences(one) for one in tokens],
            [service.query(queries[1].model_copy(update={"cursor": results[1].next_cursor}))],
        ]

    direct = answers()
    assert direct[0]["buckets"] and direct[6]["buckets"] and direct[8]["buckets"]
    _compare(fixture)
    _limit(monkeypatch, 0)
    _no_reads(monkeypatch)
    kept = answers()

    assert [_said(one) for one in kept.pop()] == [_said(one) for one in direct.pop()]
    assert kept == direct


def test_a_subset_is_judged_by_its_own_most_common_dimension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, assets = _seeded(tmp_path)
    vectors = ([1.0, 0.0], [1.0, 0.1], NEAR, NEAR)
    for chosen in (slice(2), slice(2, 4)):
        _embed(fixture, dict(zip(assets[chosen], vectors[chosen], strict=True)))
    signs = _asked(_trunk(fixture), filters={"classes": ["sign"]})
    everything = _asked(_trunk(fixture))
    service = AnalyticsService(fixture.workspace)
    direct = [_said(service.query(one)) for one in (signs, everything)]

    _compare(fixture)
    _limit(monkeypatch, 0)

    assert [_said(service.query(one)) for one in (signs, everything)] == direct
    assert _rows(service.query(signs)) == [("near_duplicate", 1, 2)]
    fixture.workspace.close()


def test_a_trunk_and_a_release_of_the_same_vectors_share_one_comparison(fixture: Fixture) -> None:
    release = _release(_split(fixture).id)

    made = _compare(fixture)
    reused = _compare(fixture, release)

    assert (made.reused, made.pairs, made.vectors) == (False, 6, 4)
    assert (reused.reused, reused.pairs, reused.scope) == (True, 6, release)
    assert made.revision == reused.revision
    assert fixture.workspace.derived_results.usage().entries == 1


def test_another_model_project_or_vector_content_is_never_reused(
    fixture: Fixture, tmp_path: Path
) -> None:
    _compare(fixture)
    _embed(fixture, dict(zip(fixture.assets, FOUR, strict=True)), OTHER)
    service = VectorComparisonService(fixture.workspace)
    found = service._vectors(_trunk(fixture), MODEL)
    assert service.kept(found.project_id, found.judged, MODEL) is not None

    assert not _status(fixture, model=OTHER).compared
    assert service.kept(found.project_id, found.judged, OTHER) is None
    other = fixture.workspace
    _other_dataset(fixture, tmp_path)
    with other.unit_of_work() as uow:
        (elsewhere,) = [one.id for one in uow.projects.list() if one.id != found.project_id]
    assert service.kept(elsewhere, found.judged, MODEL) is None
    first, *_ = fixture.assets
    row = found.judged.current[first].model_copy(update={"content_hash": "0" * 64})
    moved = type(found.judged)(
        {**found.judged.current, first: row}, found.judged.outdated, found.judged.absent
    )
    assert moved.digest == found.judged.digest and moved.revision != found.judged.revision
    assert service.kept(found.project_id, moved, MODEL) is None
    subset = found.judged.among(fixture.assets[:2])
    assert service.kept(found.project_id, subset, MODEL) is None


def test_a_scope_that_gained_a_vector_needs_another_comparison(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    before = _compare(fixture)
    assert (before.vectors, before.missing, before.stale) == (3, 1, 0)

    _embed(fixture, {empty: ELSEWHERE})

    status = _status(fixture)
    assert not status.compared and status.revision != before.revision
    assert _compare(fixture).pairs == 6
    assert _status(fixture).compared
    fixture.workspace.close()


# --- reading writes nothing -------------------------------------------------------------------


def _files(root: Path) -> dict[str, bytes]:
    return {
        str(one.relative_to(root)): one.read_bytes()
        for one in root.rglob("*")
        if one.is_file() and not one.name.startswith("visionset.db")
    }


@pytest.mark.parametrize("compared", [False, True])
def test_reads_write_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, compared: bool
) -> None:
    release = _release(_split(fixture).id)
    if compared:
        _compare(fixture)
    _limit(monkeypatch, 4 if compared else 3)
    service = AnalyticsService(fixture.workspace)
    store = fixture.workspace.metadata_store
    files, marker = _files(fixture.workspace.root), store.change_marker()

    for scope in (_trunk(fixture), release):
        assert _status(fixture, scope).compared is compared
        for metric in (DIVERSITY, LEAKAGE):
            result = service.query(_asked(scope, metric))
            if result.selection is not None:
                service.resolve_selection(result.selection.token)

    assert _files(fixture.workspace.root) == files
    assert store.change_marker() == marker
    assert (fixture.workspace.root / "derived").exists() is compared


# --- what keeps nothing -----------------------------------------------------------------------


def _stop_after(asks: int) -> Callable[[], bool]:
    seen = 0

    def ask() -> bool:
        nonlocal seen
        seen += 1
        return seen > asks

    return ask


def test_a_stopped_or_failed_run_keeps_nothing_and_the_next_gives_the_same_bytes(
    fixture: Fixture,
) -> None:
    _compare(fixture)
    whole = _payload(fixture)
    assert whole is not None

    # Four vectors and one block meet five times; the sixth ask is the one before keeping, and
    # the last two are around listing the vectors again.
    for asks in range(8):
        fixture.workspace.derived_results.clear()
        run = _compare(fixture, should_stop=_stop_after(asks))
        assert run.stopped_early and not run.reused
        assert run.pairs == (6 if asks >= 5 else 0)
        assert _payload(fixture) is None and not _status(fixture).compared

    def fail(done: int, total: int) -> None:
        raise RuntimeError("killed")

    with pytest.raises(RuntimeError, match="killed"):
        _compare(fixture, on_progress=fail)
    assert _payload(fixture) is None

    assert not _compare(fixture).stopped_early
    assert _payload(fixture) == whole


def test_vectors_that_move_during_the_run_supersede_it(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    asked = _status(fixture).revision

    def move(done: int, total: int) -> None:
        if done == total:
            _embed(fixture, {empty: ELSEWHERE})

    with pytest.raises(VectorComparisonSuperseded, match="no longer holds the vectors"):
        _compare(fixture, revision=asked, on_progress=move)
    assert not _status(fixture).compared
    assert fixture.workspace.derived_results.usage().entries == 0
    with pytest.raises(VectorComparisonSuperseded):
        _compare(fixture, revision=asked)
    with pytest.raises(VectorComparisonSuperseded):
        _compare(fixture, still_held=lambda: False)
    assert fixture.workspace.derived_results.usage().entries == 0
    fixture.workspace.close()


@pytest.mark.parametrize("damage", ["truncated", "garbage", "of other vectors"])
def test_kept_bytes_that_do_not_read_back_are_a_miss(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, damage: str
) -> None:
    service = VectorComparisonService(fixture.workspace)
    direct = AnalyticsService(fixture.workspace).query(_asked(_trunk(fixture)))
    _compare(fixture)
    whole = _payload(fixture)
    assert whole is not None
    strange = NearPairs(tuple(UUID(int=one) for one in range(1, 5)), (4,) * 4, (0,) * 4)
    bad = {
        "truncated": whole[:-3],
        "garbage": b"\0" * 40,
        "of other vectors": strange.to_bytes(),
    }[damage]
    found = service._vectors(_trunk(fixture), MODEL)
    fixture.workspace.derived_results.publish(
        service._key(found.project_id, found.judged, MODEL), bad, still_current=lambda: True
    )

    assert not _status(fixture).compared
    assert _said(AnalyticsService(fixture.workspace).query(_asked(_trunk(fixture)))) == _said(
        direct
    )
    _limit(monkeypatch, 3)
    over = AnalyticsService(fixture.workspace).query(_asked(_trunk(fixture)))
    assert over.status is AnalyticsStatus.UNAVAILABLE
    assert not _compare(fixture).reused
    assert _payload(fixture) == whole


def test_more_vectors_than_a_comparison_takes_are_refused_unread(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> object:
        raise AssertionError("a vector was read")

    monkeypatch.setattr(vector_comparison_service, "read_stored", refuse)
    for module in (vector_comparison_service, _analytics_similarity):
        monkeypatch.setattr(module, "ANALYTICS_MAX_BACKGROUND_VECTORS", 3)
    _limit(monkeypatch, 3)
    service = VectorComparisonService(fixture.workspace)

    with pytest.raises(EmbeddingInvalid, match="4 current vectors exceed the 3"):
        service.compare(_trunk(fixture), MODEL)
    with pytest.raises(EmbeddingInvalid, match="4 current vectors exceed the 3"):
        service.launch(_trunk(fixture), MODEL)
    status = service.status(_trunk(fixture), MODEL)
    assert (status.vectors, status.max_vectors, status.compared) == (4, 3, False)
    over = AnalyticsService(fixture.workspace).query(_asked(_trunk(fixture)))
    assert over.reason is not None and "compare the scope's vectors" not in over.reason


@pytest.mark.parametrize("failures", [1, 2])
def test_a_store_that_is_busy_twice_fails_the_run(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, failures: int
) -> None:
    store = type(fixture.workspace.derived_results)
    publish, left = store.publish, failures

    def busy(self: Any, *args: Any, **kwargs: Any) -> PublishOutcome:
        nonlocal left
        if left:
            left -= 1
            return PublishOutcome.UNAVAILABLE
        return publish(self, *args, **kwargs)

    monkeypatch.setattr(store, "publish", busy)
    if failures == 1:
        assert not _compare(fixture).stopped_early
    else:
        with pytest.raises(WorkspaceBusy, match="could not be stored"):
            _compare(fixture)
    assert _status(fixture).compared is (failures == 1)


def test_a_reserved_scope_is_refused(fixture: Fixture) -> None:
    view = AnalyticsScopeRef(kind=AnalyticsScopeKind.VIEW, id=fixture.dataset_id)
    service = VectorComparisonService(fixture.workspace)
    for ask in (service.status, service.launch, service.compare):
        with pytest.raises(AnalyticsScopeUnsupported):
            ask(view, MODEL)


def test_one_live_job_per_scope_model_and_vectors(tmp_path: Path) -> None:
    fixture, (first, second, third, empty) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR, second: NEAR_TOO, third: APART})
    service = VectorComparisonService(fixture.workspace)
    trunk, release = _trunk(fixture), _release(_split(fixture).id)

    job = service.launch(trunk, MODEL)

    assert service.launch(trunk, MODEL) == job
    assert service.launch(release, MODEL).id != job.id
    assert service.launch(trunk, OTHER).id != job.id
    assert _status(fixture).job == job
    fixture.workspace.job_queue.request_cancel(job.id)
    again = service.launch(trunk, MODEL)
    assert again.id != job.id
    _embed(fixture, {empty: ELSEWHERE})
    assert service.launch(trunk, MODEL).id != again.id
    fixture.workspace.close()


# --- split_leakage over the bound with nothing kept -------------------------------------------


@pytest.fixture
def leaking(fixture: Fixture, monkeypatch: pytest.MonkeyPatch) -> tuple[AnalyticsScopeRef, UUID]:
    """A release with one image in two folds, and a near-duplicate pair across two others."""
    first, second, third, empty = fixture.assets
    release, twin = _with_twin(fixture, _split(fixture), of=third)
    _cut(monkeypatch, train=(first, third), val=(twin, empty), test=(second,))
    return _release(release.id), twin


def test_leakage_over_the_bound_answers_the_identical_content_and_says_what_it_left_out(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, leaking: tuple[AnalyticsScopeRef, UUID]
) -> None:
    scope, twin = leaking
    first, second, third, _ = fixture.assets
    service = AnalyticsService(fixture.workspace)
    full = service.query(_asked(scope, LEAKAGE))
    exact = service.query(_ask(scope.kind, scope.id, LEAKAGE))
    _limit(monkeypatch, 3)
    _no_reads(monkeypatch)

    partial = service.query(_asked(scope, LEAKAGE))

    assert partial.status is AnalyticsStatus.AVAILABLE
    assert _rows(partial) == _rows(exact) == [("train:val", 1, 2)]
    assert ("similar:train:test", 1, 2) in _rows(full)
    assert _drilled(service, partial, "train:val") == {third, twin}
    assert partial.coverage is not None
    assert (partial.coverage.total, partial.coverage.measured) == (5, 0)
    assert (partial.coverage.missing, partial.coverage.stale) == (5, 0)
    assert partial.reason is not None
    assert "not near-duplicate vectors" in partial.reason
    assert "is not kept or could not be read just now" in partial.reason
    assert "compare the scope's vectors first" in partial.reason
    assert partial.scope.evidence_revision == str(scope.id)
    tokens = [
        next(one.selection.token for one in result.buckets if one.key == "train:val")
        for result in (full, partial)
    ]
    assert tokens[0] == tokens[1]

    diversity = service.query(_asked(scope))
    assert diversity.status is AnalyticsStatus.UNAVAILABLE


def test_a_partial_selection_is_stale_once_the_vectors_are_compared(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, leaking: tuple[AnalyticsScopeRef, UUID]
) -> None:
    scope, twin = leaking
    _limit(monkeypatch, 3)
    service = AnalyticsService(fixture.workspace)
    partial = service.query(_asked(scope, LEAKAGE))
    assert partial.selection is not None
    whole, (exact,) = partial.selection.token, partial.buckets
    # Resolved before and after without a commit between, so a page kept in memory would show.
    page = service.resolve_selection(whole)
    assert {one.asset_id for one in page.items} == {fixture.assets[2], twin}

    _compare(fixture, scope)

    with pytest.raises(AnalyticsSelectionStale, match="comparison can be read now"):
        service.resolve_selection(whole)
    with pytest.raises(AnalyticsSelectionStale):
        service.selected_assets(whole)
    assert service.resolve_selection(exact.selection.token).total == 2
    full = service.query(_asked(scope, LEAKAGE))
    assert full.coverage is not None and full.coverage.measured == 4
    assert _row(full, "similar:train:test") == (1, 2)


def test_a_full_selection_never_resolves_to_less_once_its_comparison_is_gone(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, leaking: tuple[AnalyticsScopeRef, UUID]
) -> None:
    scope, _ = leaking
    _compare(fixture, scope)
    _limit(monkeypatch, 3)
    service = AnalyticsService(fixture.workspace)
    full = service.query(_asked(scope, LEAKAGE))
    assert full.selection is not None
    similar = [one for one in full.buckets if one.key.startswith("similar:")]
    assert similar

    fixture.workspace.derived_results.clear()

    for token in (full.selection.token, *(one.selection.token for one in similar)):
        with pytest.raises(AnalyticsTokenInvalid, match="not kept or could not be read"):
            service.resolve_selection(token)
    paged = _asked(scope, LEAKAGE, limit=1)
    cursor = service.query(paged).next_cursor
    _compare(fixture, scope)
    after = service.query(paged)
    assert cursor is None and after.next_cursor is not None
    fixture.workspace.derived_results.clear()
    with pytest.raises(AnalyticsSelectionStale):
        service.query(paged.model_copy(update={"cursor": after.next_cursor}))
    _compare(fixture, scope)
    assert service.resolve_selection(full.selection.token).total == full.selection.assets


def test_a_partial_side_is_never_compared_as_zero_leakage(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second, third, empty = fixture.assets
    whole = _split(fixture)
    fewer = _release(_without(fixture, whole, empty))
    scope = _release(whole.id)
    _cut(monkeypatch, train=(first, third), val=(empty,), test=(second,))
    _limit(monkeypatch, 2)
    service = AnalyticsService(fixture.workspace)

    def sides(baseline: AnalyticsScopeRef, proposed: AnalyticsScopeRef) -> AnalyticsComparison:
        return service.compare(
            AnalyticsComparisonQuery.model_validate(
                {
                    "baseline": {"scope": baseline.model_dump()},
                    "proposed": {"scope": proposed.model_dump()},
                    "metric": LEAKAGE,
                    "embedding_model": MODEL.model_dump(),
                }
            )
        )

    neither = sides(scope, fewer)
    _compare(fixture, scope)
    one = sides(scope, fewer)
    other = sides(fewer, scope)
    _compare(fixture, fewer)
    both = sides(scope, fewer)

    for answer in (neither, one, other):
        assert not answer.compatible
        assert [row.field for row in answer.incompatibilities] == ["coverage"]
        assert all(row.delta is None for row in answer.deltas)
    assert [(row.key, row.baseline, row.proposed) for row in one.deltas] == [
        ("similar:train:test", 1, None)
    ]
    assert both.compatible
    assert [(row.key, row.delta) for row in both.deltas] == [("similar:train:test", 0)]


def _without(fixture: Fixture, original: Release, dropped: UUID) -> UUID:
    """Another release of the same dataset whose manifest leaves one asset out."""
    manifest = fixture.releases.manifest(original.id)
    kept = tuple(one for one in manifest.assets if one.asset_id != dropped)
    fewer = manifest.model_copy(update={"assets": kept})
    stored = fixture.workspace.blob_store.put(BytesIO(canonical_bytes(fewer)))
    changes = {"id": uuid4(), "tag": "fewer", "manifest_hash": stored, "asset_count": len(kept)}
    with fixture.workspace.unit_of_work() as uow:
        return uow.releases.add(original.model_copy(update=changes)).id


def test_a_partial_answer_is_not_saved_as_a_view(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, leaking: tuple[AnalyticsScopeRef, UUID]
) -> None:
    scope, _ = leaking
    _limit(monkeypatch, 3)
    spec = CurationViewSpec.model_validate(
        {
            "kind": "analytics_selection",
            "scope": scope.model_dump(),
            "embedding_model": MODEL.model_dump(),
            "parameters": {"metric": LEAKAGE},
        }
    )
    views = CurationViewService(fixture.workspace)
    views.create(fixture.project.id, "leaks", spec)
    with pytest.raises(CurationViewSpecInvalid, match="partial.*not near-duplicate vectors"):
        views.run(fixture.project.id, "leaks")
