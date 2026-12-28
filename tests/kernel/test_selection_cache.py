"""Pages of one selection share its members, and never outlive the evidence behind them.

Every refusal here is asked of a token that already answered a page, so the members were kept
when the evidence moved.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_curation import _ask
from tests.kernel.test_analytics_service import _dataset, _query, _seeded
from tests.kernel.test_analytics_similarity import APART, NEAR, _diversity, _embed
from tests.kernel.test_annotation_conformance import Fixture
from tests.kernel.test_track_service import World

from visionset.kernel import AnalyticsSelectionStale, AnalyticsTokenInvalid, DatasetNotFound
from visionset.kernel.domain import (
    AnalyticsComparisonQuery,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsScopeKind,
    Asset,
    AssetProgress,
    Dataset,
    EmbeddingModel,
    GeometryThresholds,
    OccurrencePage,
    OccurrenceRef,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services import (
    AnalyticsService,
    DatasetService,
    ProjectService,
    WorkspaceService,
    _scope_evidence,
    analytics_service,
)
from visionset.kernel.services.selection_cache import SelectionCache, SelectionMembers

DATASET = AnalyticsScopeKind.DATASET


def _page(workspace: WorkspaceService, token: str, offset: int = 0) -> OccurrencePage:
    """One page through a new service, as each request builds one."""
    return AnalyticsService(workspace).resolve_selection(token, limit=1, offset=offset)


def _token(fixture: Fixture, **knobs: object) -> str:
    result = AnalyticsService(fixture.workspace).query(_dataset(fixture, **knobs))
    assert result.selection is not None
    return result.selection.token


def _statements(act: Callable[[], object]) -> int:
    with executed_statements() as statements:
        act()
    return len(statements)


def test_a_later_page_reads_nothing_and_agrees_with_a_fresh_read(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    token = _token(fixture)
    assert _statements(lambda: _page(fixture.workspace, token)) > 0

    kept: list[OccurrencePage] = []
    assert _statements(lambda: kept.extend(_page(fixture.workspace, token, n) for n in (1, 2))) == 0

    with WorkspaceService.open(fixture.workspace.root) as fresh:
        assert kept == [_page(fresh, token, 1), _page(fresh, token, 2)]


def _relabel(fixture: Fixture) -> None:
    with fixture.workspace.unit_of_work() as uow:
        label = uow.annotations.list(fixture.assets[0])[0]
        uow.annotations.update(label.model_copy(update={"label_class": "tag"}))


def _withdraw(fixture: Fixture) -> None:
    with fixture.workspace.unit_of_work() as uow:
        job_id = uow.annotations.list(fixture.assets[0])[0].job_id
        assert job_id is not None
        uow.set_asset_progress(
            job_id,
            fixture.assets[0],
            expected=AssetProgress.ANNOTATED,
            progress=AssetProgress.PRE_LABELED,
            touched_at=datetime.now(UTC),
        )


def _remove(fixture: Fixture) -> None:
    fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[0])


@pytest.mark.parametrize("edit", [_relabel, _withdraw, _remove])
def test_a_kept_selection_is_refused_once_the_evidence_moves(
    tmp_path: Path, edit: Callable[[Fixture], None]
) -> None:
    fixture, _ = _seeded(tmp_path)
    token = _token(fixture)
    _page(fixture.workspace, token)

    edit(fixture)

    with pytest.raises(AnalyticsSelectionStale):
        _page(fixture.workspace, token, 1)


def test_an_edit_made_by_another_opener_of_the_workspace_is_seen(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    token = _token(fixture)
    _page(fixture.workspace, token)

    with WorkspaceService.open(fixture.workspace.root) as other, other.unit_of_work() as uow:
        label = uow.annotations.list(fixture.assets[0])[0]
        uow.annotations.delete(label.id)

    with pytest.raises(AnalyticsSelectionStale):
        _page(fixture.workspace, token, 1)


def test_an_unrelated_commit_reads_again_and_answers_the_same(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    token = _token(fixture)
    _page(fixture.workspace, token)
    before = _page(fixture.workspace, token, 1)

    fixture.projects.create("unrelated")

    answers: list[OccurrencePage] = []
    assert _statements(lambda: answers.append(_page(fixture.workspace, token, 1))) > 0
    assert answers == [before]
    assert _statements(lambda: _page(fixture.workspace, token, 2)) == 0


def test_a_commit_during_the_read_leaves_nothing_a_later_page_uses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture, _ = _seeded(tmp_path)
    token = _token(fixture)
    resolved = AnalyticsService._resolved

    def then_edit(self: AnalyticsService, asked: str) -> list[OccurrenceRef]:
        found = resolved(self, asked)
        _relabel(fixture)
        return found

    with monkeypatch.context() as patched:
        patched.setattr(AnalyticsService, "_resolved", then_edit)
        assert _page(fixture.workspace, token).total == 3

    with pytest.raises(AnalyticsSelectionStale):
        _page(fixture.workspace, token, 1)


def test_a_replaced_vector_refuses_the_kept_selection(tmp_path: Path) -> None:
    fixture, (first, second, *_) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR})
    result = AnalyticsService(fixture.workspace).query(_diversity(fixture.dataset_id))
    assert result.selection is not None
    token = result.selection.token
    _page(fixture.workspace, token)
    assert _statements(lambda: _page(fixture.workspace, token)) == 0

    _embed(fixture, {second: APART})

    with pytest.raises(AnalyticsSelectionStale, match="stored embedding vectors changed"):
        _page(fixture.workspace, token)


def _narrowed(fixture: Fixture, query: AnalyticsQuery) -> str:
    """A `class_counts` token narrowed to the whole selection of ``query``."""
    service = AnalyticsService(fixture.workspace)
    outer = service.query(query).selection
    assert outer is not None
    compared = service.compare(
        AnalyticsComparisonQuery.model_validate(
            {
                "baseline": {"selection": outer.token},
                "proposed": {"scope": {"kind": DATASET, "id": fixture.dataset_id}},
                "metric": AnalyticsMetric.CLASS_COUNTS,
            }
        )
    )
    assert compared.baseline.selection is not None
    return compared.baseline.selection.token


@pytest.mark.parametrize("nested", [False, True])
def test_a_changed_algorithm_refuses_the_kept_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nested: bool
) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    _embed(fixture, {first: NEAR})
    query = _diversity(fixture.dataset_id)
    if nested:
        token = _narrowed(fixture, query)
    else:
        found = AnalyticsService(fixture.workspace).query(query).selection
        assert found is not None
        token = found.token
    _page(fixture.workspace, token)
    assert _statements(lambda: _page(fixture.workspace, token)) == 0
    digest = analytics_service.curation_digest

    def moved(
        group_by: AnalyticsGroupBy | None,
        model: EmbeddingModel | None = None,
        geometry: GeometryThresholds | None = None,
    ) -> str | None:
        return digest(group_by, model, geometry) if model is None else "0" * 64

    monkeypatch.setattr(analytics_service, "curation_digest", moved)

    with pytest.raises(AnalyticsSelectionStale, match="algorithm changed"):
        _page(fixture.workspace, token)


@pytest.mark.parametrize("nested", [False, True])
def test_a_selection_that_decodes_images_is_never_kept(tmp_path: Path, nested: bool) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    query = _ask(
        DATASET,
        fixture.dataset_id,
        AnalyticsMetric.IMAGE_QUALITY_DISTRIBUTION,
        mode=AnalyticsMode.COMPUTE,
    )
    if nested:
        token = _narrowed(fixture, query)
    else:
        found = AnalyticsService(fixture.workspace).query(query).selection
        assert found is not None
        token = found.token
    _page(fixture.workspace, token)
    assert len(fixture.workspace.selections) == 0
    with fixture.workspace.unit_of_work() as uow:
        measured = uow.assets.get(first)
    assert measured is not None
    next((fixture.workspace.root / "blobs").rglob(measured.content_hash)).unlink()

    with pytest.raises(AnalyticsSelectionStale, match="images measured"):
        _page(fixture.workspace, token)


def test_bucket_filters_bins_and_nesting_keep_selections_apart(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    everything = service.query(_dataset(fixture))
    sign = next(one for one in everything.buckets if one.key == "sign").selection.token
    scope = {"kind": DATASET, "id": fixture.dataset_id}

    def binned(bins: int) -> str:
        asked = _query(
            DATASET, fixture.dataset_id, metric=AnalyticsMetric.OBJECT_COUNT_HISTOGRAM, bins=bins
        )
        return service.query(asked).buckets[0].selection.token

    compared = service.compare(
        AnalyticsComparisonQuery.model_validate(
            {
                "baseline": {"selection": sign},
                "proposed": {"scope": scope},
                "metric": AnalyticsMetric.CLASS_COUNTS,
            }
        )
    )
    nested = next(one for one in compared.baseline.buckets if one.key == "lane")
    tokens = [
        _token(fixture),
        *(one.selection.token for one in everything.buckets),
        _token(fixture, filters={"classes": ["lane"]}),
        binned(2),
        binned(3),
        nested.selection.token,
        compared.overlap.shared.token,
        compared.overlap.only_proposed.token,
    ]
    assert len(set(tokens)) == len(tokens)

    def members(workspace: WorkspaceService, token: str) -> list[UUID]:
        page = AnalyticsService(workspace).resolve_selection(token)
        return [ref.asset_id for ref in page.items]

    first = [members(fixture.workspace, one) for one in tokens]
    kept: list[list[UUID]] = []
    assert _statements(lambda: kept.extend(members(fixture.workspace, t) for t in tokens)) == 0
    assert kept == first
    with WorkspaceService.open(fixture.workspace.root) as fresh:
        assert first == [members(fresh, one) for one in tokens]


def test_a_token_kept_in_one_workspace_never_answers_in_another(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    mine, _ = _seeded(tmp_path / "a")
    theirs, _ = _seeded(tmp_path / "b")
    token = _token(mine)
    cursor = AnalyticsService(mine.workspace).query(_dataset(mine, limit=1)).next_cursor
    _page(mine.workspace, token)

    with pytest.raises(DatasetNotFound):
        _page(theirs.workspace, token)
    with pytest.raises(AnalyticsTokenInvalid):
        AnalyticsService(theirs.workspace).query(_dataset(theirs, limit=1, cursor=cursor))


def test_evidence_costs_the_same_reads_for_four_assets_as_for_two(tmp_path: Path) -> None:
    fixture, assets = _seeded(tmp_path)

    def cost() -> int:
        return _statements(lambda: AnalyticsService(fixture.workspace).query(_dataset(fixture)))

    four = cost()
    # One labeled and the unlabeled one, so every kind of read the four needed still happens.
    for one in assets[1:3]:
        fixture.datasets.remove_asset(fixture.dataset_id, one)
    assert cost() == four


def test_evidence_is_read_at_one_moment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    before = service.query(_dataset(fixture))
    read = _scope_evidence.assets_of

    def then_edit(uow: UnitOfWork, dataset: Dataset) -> list[Asset]:
        found = read(uow, dataset)
        with WorkspaceService.open(fixture.workspace.root) as other, other.unit_of_work() as theirs:
            theirs.annotations.delete(theirs.annotations.list(fixture.assets[0])[0].id)
        return found

    with monkeypatch.context() as patched:
        patched.setattr(_scope_evidence, "assets_of", then_edit)
        during = service.query(_dataset(fixture))

    assert during.scope.evidence_revision == before.scope.evidence_revision
    after = service.query(_dataset(fixture))
    assert after.scope.evidence_revision != before.scope.evidence_revision


def test_pages_run_through_one_clip_before_the_next(tmp_path: Path) -> None:
    world = World(tmp_path)
    first, second = world.clip((0, 1)), world.clip((1,))
    (job,) = world.working(first.batch_id)
    for at in (0, 1):
        world.box(job, first.at(at).asset_id)
    world.jobs.complete(job.id)
    world.batches.complete(first.batch_id)
    DatasetService(world.workspace).promote(first.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    service = AnalyticsService(world.workspace)
    result = service.query(_query(DATASET, dataset_id))
    assert result.selection is not None

    page = service.resolve_selection(result.selection.token)

    assert [ref.occurrence_id for ref in page.items] == [
        first.at(0).id,
        first.at(1).id,
        second.at(0).id,
    ]
    world.workspace.close()


def _members(count: int) -> SelectionMembers:
    refs = tuple(OccurrenceRef(asset_id=uuid4()) for _ in range(count))
    return SelectionMembers(refs, count)


def test_the_cache_drops_the_least_recently_used_past_either_bound() -> None:
    cache = SelectionCache(max_entries=2)
    a, b, c = _members(1), _members(1), _members(1)
    cache.keep(("a",), 1, a)
    cache.keep(("b",), 1, b)
    assert cache.get(("a",), 1) is a
    cache.keep(("c",), 1, c)
    assert (cache.get(("a",), 1), cache.get(("b",), 1), cache.get(("c",), 1)) == (a, None, c)

    bounded = SelectionCache(max_bytes=_members(3).nbytes)
    bounded.keep(("big",), 1, _members(4))
    assert (len(bounded), bounded.nbytes) == (0, 0)
    bounded.keep(("one",), 1, _members(2))
    bounded.keep(("two",), 1, _members(3))
    assert (len(bounded), bounded.nbytes) == (1, _members(3).nbytes)


def test_the_cache_answers_at_one_marker_and_forgets_the_rest() -> None:
    cache = SelectionCache()
    cache.keep(("a",), 1, _members(1))
    assert cache.get(("a",), 2) is None
    assert (len(cache), cache.nbytes) == (0, 0)


def test_closing_the_workspace_forgets_its_selections(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    _page(fixture.workspace, _token(fixture))
    assert len(fixture.workspace.selections) == 1

    fixture.workspace.close()

    assert len(fixture.workspace.selections) == 0
