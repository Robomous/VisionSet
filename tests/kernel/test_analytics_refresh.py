"""Kept analytics answers: the same as measuring, never of another dataset or an earlier one.

`_truth` measures in a second handle on the same workspace whose derived results are always
empty, so nothing kept can reach it.
"""

from __future__ import annotations

import multiprocessing
import os
import shutil
import signal
import threading
import time
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, Final
from uuid import UUID

import pytest
from sqlalchemy import Engine, event
from tests.fixtures.media import write_image
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_analytics_review import _model
from tests.kernel.test_analytics_service import _other_dataset, _seeded
from tests.kernel.test_annotation_conformance import _CLASSES, ANNOTATED, SKIPPED, Fixture, _valid
from tests.kernel.test_embedding import MODEL
from tests.kernel.test_import_service import FakeImporter
from tests.kernel.test_track_service import World

from visionset.kernel.adapters import SqliteDerivedResultStore
from visionset.kernel.domain import (
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    AnnotationJob,
    BboxGeometry,
    DerivedResultKey,
    GeometryType,
    ImportedClass,
    ImportedDataset,
    ImportedImage,
    ImportedLabel,
    LabelClass,
    PublishOutcome,
)
from visionset.kernel.errors import (
    AnalyticsRefreshSuperseded,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    DatasetNotFound,
    WorkspaceBusy,
    WorkspaceCorrupt,
)
from visionset.kernel.services import (
    AnalyticsRefreshService,
    AnalyticsService,
    DatasetService,
    ImportService,
    IngestService,
    ProjectService,
    ReleaseService,
    SourceService,
    WorkspaceService,
    _analytics_answers,
    analytics_refresh_service,
)
from visionset.kernel.services._analytics_answers import KEPT_QUERIES, Kept, kept_query

_IDS: Final = [f"{metric}-{group_by}" for metric, group_by in KEPT_QUERIES]
_TOTAL: Final = len(KEPT_QUERIES)


def _without_time(result: AnalyticsResult) -> dict[str, Any]:
    document = result.model_dump(mode="json")
    del document["scope"]["computed_at"]
    return document


def _pages(service: AnalyticsService, query: AnalyticsQuery) -> list[AnalyticsResult]:
    pages = [service.query(query)]
    while pages[-1].next_cursor is not None:
        pages.append(service.query(query.model_copy(update={"cursor": pages[-1].next_cursor})))
    return pages


def _measuring(workspace: WorkspaceService) -> WorkspaceService:
    """Another handle on the workspace, whose derived results are always empty."""
    nowhere = workspace.root / "nowhere"
    return WorkspaceService.open(
        workspace.root, derived_result_store_factory=lambda _: SqliteDerivedResultStore(nowhere)
    )


def _answers(workspace: WorkspaceService, dataset_id: UUID) -> list[dict[str, Any]]:
    service = AnalyticsService(workspace)
    return [
        _without_time(service.query_unpaged(kept_query(dataset_id, kept))) for kept in KEPT_QUERIES
    ]


def _truth(workspace: WorkspaceService, dataset_id: UUID) -> list[dict[str, Any]]:
    with _measuring(workspace) as measuring:
        return _answers(measuring, dataset_id)


def _datasets(workspace: WorkspaceService) -> list[UUID]:
    projects = ProjectService(workspace)
    return [projects.get_dataset(one.id).id for one in projects.list()]


def _refresh(workspace: WorkspaceService, dataset_id: UUID, **knobs: Any) -> Any:
    return AnalyticsRefreshService(workspace).refresh(dataset_id, **knobs)


def _kept(workspace: WorkspaceService, dataset_id: UUID) -> tuple[int, bool]:
    status = AnalyticsRefreshService(workspace).status(dataset_id)
    return status.kept, status.current


@pytest.fixture
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made, _ = _seeded(tmp_path)
    yield made
    made.close()


# --- a stored answer is the fresh one -----------------------------------------------------------


@pytest.fixture(scope="module")
def trunk(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Fixture, UUID]]:
    """Every shape, model labels with and without a score, a negative, an unsized asset, a
    release, and a second project with an empty dataset; every answer of both datasets kept."""
    made = Fixture(tmp_path_factory.mktemp("trunk"), images=5)
    first, second, third, empty, unsized = made.assets
    job = made.working()
    made.annotations.add(job.id, [_valid(first, one.name) for one in _CLASSES])
    made.annotations.add(job.id, [_valid(second, "sign"), _valid(third, "tag")])
    made.annotations.add(job.id, [_valid(unsized, "sign")])
    made.jobs.mark(job.id, empty, ANNOTATED)
    made.close_out(job)
    with made.workspace.unit_of_work() as uow:
        uow.annotations.add_many(
            [_model(second, "sign", 0.3), _model(third, "lane", 0.75), _model(third, "sign", None)]
        )
        asset = uow.assets.get(unsized)
        assert asset is not None
        uow.assets.update(asset.model_copy(update={"width": None, "height": None}))
    made.releases.publish(made.dataset_id, "v1")
    nothing = made.projects.get_dataset(made.projects.create("empty").id).id
    for dataset_id in (made.dataset_id, nothing):
        assert _refresh(made.workspace, dataset_id).computed == _TOTAL
    yield made, nothing
    made.close()


@pytest.mark.parametrize("kept", KEPT_QUERIES, ids=_IDS)
def test_a_stored_answer_is_the_fresh_one_on_every_page(
    trunk: tuple[Fixture, UUID], kept: Kept
) -> None:
    fixture, nothing = trunk
    stored = AnalyticsService(fixture.workspace)
    with _measuring(fixture.workspace) as measuring:
        fresh = AnalyticsService(measuring)
        for dataset_id in (fixture.dataset_id, nothing):
            computed_at = AnalyticsRefreshService(fixture.workspace).status(dataset_id).computed_at
            query = kept_query(dataset_id, kept)
            for limit in (1, 3, 200):
                asked = query.model_copy(update={"limit": limit})
                pages = _pages(stored, asked)
                assert {page.scope.computed_at for page in pages} == {computed_at}
                assert [_without_time(one) for one in pages] == [
                    _without_time(one) for one in _pages(fresh, asked)
                ]
            whole = stored.query_unpaged(query)
            assert whole.scope.computed_at == computed_at
            assert _without_time(whole) == _without_time(fresh.query_unpaged(query))
            assert whole.selection is not None
            for ref in (whole.selection, *(bucket.selection for bucket in whole.buckets)):
                page = stored.resolve_selection(ref.token, limit=200)
                assert page.assets == ref.assets
                assert page == fresh.resolve_selection(ref.token, limit=200)


def _computed_at(fixture: Fixture, metric: str, **knobs: Any) -> datetime:
    return (
        AnalyticsService(fixture.workspace)
        .query(
            AnalyticsQuery.model_validate(
                {
                    "scope": {"kind": "dataset", "id": fixture.dataset_id},
                    "metric": metric,
                    **knobs,
                }
            )
        )
        .scope.computed_at
    )


def test_an_answer_is_kept_by_what_the_query_comes_to_not_how_it_is_spelled(
    trunk: tuple[Fixture, UUID],
) -> None:
    fixture, _ = trunk
    at = AnalyticsRefreshService(fixture.workspace).status(fixture.dataset_id).computed_at
    strict = {"min_relative_area": 0.5}
    for metric, knobs in (
        ("class_counts", {}),
        ("class_counts", {"group_by": "class", "bins": 20, "filters": {}, "mode": "compute"}),
        ("class_counts", {"limit": 7, "embedding_model": MODEL.model_dump()}),
        ("geometry_distribution", {"group_by": "width", "geometry_thresholds": strict}),
        ("geometry_distribution", {"group_by": "geometry_anomaly", "geometry_thresholds": {}}),
    ):
        assert _computed_at(fixture, metric, **knobs) == at, (metric, knobs)
    for metric, knobs in (
        ("class_counts", {"bins": 7}),
        ("class_counts", {"filters": {"classes": ["sign"]}}),
        ("geometry_distribution", {"group_by": "geometry_anomaly", "geometry_thresholds": strict}),
        ("object_count_histogram", {"group_by": "class"}),
        ("review_queue", {}),
    ):
        assert _computed_at(fixture, metric, **knobs) != at, (metric, knobs)
    (release,) = ReleaseService(fixture.workspace).list(fixture.dataset_id)
    frozen = AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)
    result = AnalyticsService(fixture.workspace).query(
        AnalyticsQuery(scope=frozen, metric=AnalyticsMetric.CLASS_COUNTS)
    )
    assert result.scope.computed_at != at


def test_a_kept_metric_asked_for_a_grouping_it_lacks_is_still_unavailable(
    trunk: tuple[Fixture, UUID],
) -> None:
    fixture, _ = trunk
    query = kept_query(fixture.dataset_id, (AnalyticsMetric.OBJECT_COUNT_HISTOGRAM, None))
    asked = query.model_copy(update={"group_by": AnalyticsGroupBy.CLASS})
    result = AnalyticsService(fixture.workspace).query(asked)
    assert result.status is AnalyticsStatus.UNAVAILABLE


def test_a_kept_answer_refuses_what_measuring_refuses(fixture: Fixture) -> None:
    service = AnalyticsService(fixture.workspace)
    query = kept_query(fixture.dataset_id, KEPT_QUERIES[0]).model_copy(update={"limit": 1})
    first = service.query(query)
    _refresh(fixture.workspace, fixture.dataset_id)

    second = query.model_copy(update={"cursor": first.next_cursor})
    assert service.query(second).buckets[0].key == "sign", "a fresh cursor pages a stored answer"
    with pytest.raises(AnalyticsTokenInvalid):
        service.query(query.model_copy(update={"cursor": "garbage"}))
    missing = kept_query(UUID(int=0), KEPT_QUERIES[0]).model_copy(update={"cursor": "garbage"})
    with pytest.raises(DatasetNotFound):
        service.query(missing)

    fixture.datasets.remove_asset(fixture.dataset_id, fixture.assets[0])
    _refresh(fixture.workspace, fixture.dataset_id)
    assert _kept(fixture.workspace, fixture.dataset_id) == (_TOTAL, True)
    with pytest.raises(AnalyticsSelectionStale):
        service.query(second)


# --- what a hit costs ---------------------------------------------------------------------------


def test_a_hit_reads_no_member_or_label_however_large_the_dataset(tmp_path: Path) -> None:
    counts = set()
    for images in (2, 9):
        (tmp_path / str(images)).mkdir()
        fixture = Fixture(tmp_path / str(images), images=images)
        job = fixture.working()
        fixture.annotations.add(job.id, [_valid(one, "sign") for one in fixture.assets])
        fixture.close_out(job)
        _refresh(fixture.workspace, fixture.dataset_id)
        service = AnalyticsService(fixture.workspace)
        for kept in KEPT_QUERIES:
            for act in (service.query, service.query_unpaged):
                query = kept_query(fixture.dataset_id, kept)
                with executed_statements() as statements:
                    act(query)
                assert not [
                    one
                    for one in statements
                    if any(table in one for table in ("annotation", "asset", "dataset_member"))
                ]
                counts.add(len(statements))
        with executed_statements() as statements:
            status = AnalyticsRefreshService(fixture.workspace).status(fixture.dataset_id)
        assert status.kept == _TOTAL
        assert not [one for one in statements if "annotation" in one or "dataset_member" in one]
        fixture.close()
    assert counts == {3}


def _files(root: Path) -> dict[str, tuple[int, bytes]]:
    # The shared-memory file holds SQLite's read locks and no data.
    return {
        str(path): (path.stat().st_mtime_ns, path.read_bytes())
        for path in sorted(root.rglob("*"))
        if path.is_file() and not path.name.endswith("-shm")
    }


def test_neither_a_hit_nor_a_miss_writes_anything(fixture: Fixture) -> None:
    for refreshed in (False, True):
        if refreshed:
            _refresh(fixture.workspace, fixture.dataset_id)
        before = _files(fixture.root)
        assert (str(fixture.root / "derived" / "results.sqlite") in before) is refreshed
        _answers(fixture.workspace, fixture.dataset_id)
        assert _kept(fixture.workspace, fixture.dataset_id) == (_TOTAL * refreshed, refreshed)
        assert _files(fixture.root) == before


# --- nothing is answered from before a change ---------------------------------------------------


def _correcting(fixture: Fixture) -> AnnotationJob:
    return fixture.working(fixture.batches.create_correction(fixture.batch_id, "fix").id)


def _label_add(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    job = _correcting(fixture)
    yield fixture.workspace
    fixture.annotations.add(job.id, [_valid(assets[1], "lane")])


def _label_edit(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    job = _correcting(fixture)
    (label,) = fixture.annotations.add(job.id, [_valid(assets[1], "sign")])
    yield fixture.workspace
    wider = BboxGeometry(x=1.0, y=1.0, width=20.0, height=4.0)
    fixture.annotations.update(job.id, [label.model_copy(update={"geometry": wider})])


def _label_delete(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    job = _correcting(fixture)
    (label,) = fixture.annotations.add(job.id, [_valid(assets[1], "sign")])
    yield fixture.workspace
    fixture.annotations.delete(job.id, [label.id])


def _review_move(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    job = _correcting(fixture)
    fixture.annotations.add(job.id, [_valid(assets[1], "sign")])
    yield fixture.workspace
    fixture.jobs.mark(job.id, assets[1], SKIPPED)


def _correction_finished(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix")
    job = fixture.working(correction.id)
    yield fixture.workspace
    fixture.annotations.add(job.id, [_valid(one, "plate") for one in assets])
    fixture.close_out(job, correction.id)


def _more(fixture: Fixture, tmp_path: Path) -> tuple[UUID, AnnotationJob]:
    incoming = tmp_path / "more"
    incoming.mkdir()
    write_image(incoming / "more.png", seed=77)
    source = SourceService(fixture.workspace).register_images(fixture.project.id, incoming)
    batch_id = IngestService(fixture.workspace).ingest(source.id, batch_name="more").batch_id
    assert batch_id is not None
    job = fixture.working(batch_id)
    (asset,) = fixture.batches.assets(batch_id)
    fixture.annotations.add(job.id, [_valid(asset.id, "lane")])
    fixture.jobs.complete(job.id)
    fixture.batches.complete(batch_id)
    return batch_id, job


def _promotion(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, _ = _seeded(tmp_path)
    batch_id, _ = _more(fixture, tmp_path)
    yield fixture.workspace
    fixture.datasets.promote(batch_id)


def _removal(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    yield fixture.workspace
    fixture.datasets.remove_asset(fixture.dataset_id, assets[0])


def _import(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, _ = _seeded(tmp_path)
    write_image(tmp_path / "src" / "new.png", seed=88)
    label = ImportedLabel(
        class_name="sign",
        geometry=BboxGeometry(x=2, y=2, width=10, height=8),
        attributes={"tier": "a"},
    )
    source = ImportedDataset(
        classes=(ImportedClass(name="sign", geometries=(GeometryType.BBOX,)),),
        images=(ImportedImage(path="new.png", labels=(label,)),),
    )
    yield fixture.workspace
    run = ImportService(fixture.workspace).commit(
        fixture.project.id, FakeImporter(source), tmp_path / "src"
    )
    assert run.batch_id is not None
    fixture.batches.start(run.batch_id)
    (job,) = fixture.batches.jobs(run.batch_id)
    fixture.jobs.start(job.id)
    fixture.close_out(job, run.batch_id)


def _clip_sharing_a_frame(tmp_path: Path) -> Iterator[WorkspaceService]:
    world = World(tmp_path)
    clip = world.clip((0, 1))
    (job,) = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.jobs.mark(job.id, clip.at(1).asset_id, ANNOTATED)
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    DatasetService(world.workspace).promote(clip.batch_id)
    yield world.workspace
    world.clip((0, 5))


def _batch_deletion(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, assets = _seeded(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix")
    job = fixture.working(correction.id)
    fixture.annotations.add(job.id, [_valid(assets[1], "sign")])
    yield fixture.workspace
    fixture.batches.delete(correction.id, confirm=True)


def _completion_confirms_a_deletion(tmp_path: Path) -> Iterator[WorkspaceService]:
    """Only the batch's state moves: no label and no job row is written after the read."""
    fixture, assets = _seeded(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [assets[1]])
    job = fixture.working(correction.id)
    (label,) = fixture.annotations.for_asset(job.id, assets[1])
    fixture.annotations.delete(job.id, [label.id])
    fixture.jobs.mark(job.id, assets[1], ANNOTATED)
    fixture.jobs.complete(job.id)
    yield fixture.workspace
    fixture.batches.complete(correction.id)


def _deletion_takes_the_judgment(tmp_path: Path) -> Iterator[WorkspaceService]:
    """An image emptied and skipped, settled as empty by a batch that is then deleted."""
    fixture, assets = _seeded(tmp_path)
    correction = fixture.batches.create_correction(fixture.batch_id, "fix", [assets[1]])
    job = fixture.working(correction.id)
    (label,) = fixture.annotations.for_asset(job.id, assets[1])
    fixture.annotations.delete(job.id, [label.id])
    fixture.jobs.mark(job.id, assets[1], SKIPPED)
    fixture.close_out(job, correction.id)
    again = fixture.batches.create_correction(fixture.batch_id, "again", [assets[1]])
    fixture.jobs.mark(fixture.working(again.id).id, assets[1], ANNOTATED)
    yield fixture.workspace
    fixture.batches.delete(again.id, confirm=True)


def _schema_change(tmp_path: Path) -> Iterator[WorkspaceService]:
    """A class renamed: publishing rewrites no label, so the rewrite is a bulk write beside it."""
    fixture, _ = _seeded(tmp_path)
    yield fixture.workspace
    renamed = [
        one.model_copy(update={"name": "board"}) if one.name == "plate" else one for one in _CLASSES
    ]
    fixture.schemas.create_version(
        fixture.project.id,
        [*renamed, LabelClass(name="post", geometries=(GeometryType.BBOX,))],
        allow_destructive=True,
    )
    with fixture.workspace.unit_of_work() as uow:
        for asset_id in fixture.assets:
            for label in uow.annotations.list(asset_id):
                if label.label_class == "sign":
                    moved = {"label_class": "post", "schema_version": 2}
                    uow.annotations.update(label.model_copy(update=moved))


def _another_project(tmp_path: Path) -> Iterator[WorkspaceService]:
    fixture, _ = _seeded(tmp_path)
    other = _other_dataset(fixture, tmp_path)
    yield fixture.workspace
    (asset,) = fixture.datasets.assets(other)
    fixture.datasets.remove_asset(other, asset.id)


_CHANGES: Final = (
    _label_add,
    _label_edit,
    _label_delete,
    _review_move,
    _correction_finished,
    _promotion,
    _removal,
    _import,
    _clip_sharing_a_frame,
    _batch_deletion,
    _completion_confirms_a_deletion,
    _deletion_takes_the_judgment,
    _schema_change,
    _another_project,
)


@pytest.mark.parametrize("change", _CHANGES, ids=lambda one: one.__name__.strip("_"))
def test_no_answer_outlives_a_change(
    change: Callable[[Path], Iterator[WorkspaceService]], tmp_path: Path
) -> None:
    steps = change(tmp_path)
    workspace = next(steps)
    datasets = _datasets(workspace)
    before = {}
    for dataset_id in datasets:
        _refresh(workspace, dataset_id)
        assert _kept(workspace, dataset_id) == (_TOTAL, True)
        before[dataset_id] = _answers(workspace, dataset_id)
        assert before[dataset_id] == _truth(workspace, dataset_id)

    assert next(steps, None) is None

    moved = 0
    for dataset_id in datasets:
        truth = _truth(workspace, dataset_id)
        assert _answers(workspace, dataset_id) == truth
        moved += truth != before[dataset_id]
        assert _kept(workspace, dataset_id)[1] is (truth == before[dataset_id])
        _refresh(workspace, dataset_id)
        assert _kept(workspace, dataset_id) == (_TOTAL, True)
        assert _answers(workspace, dataset_id) == truth
    assert moved == 1, "the change has to be one an answer shows"
    workspace.close()


def test_a_restored_backup_is_never_answered_from_a_derived_folder_left_beside_it(
    fixture: Fixture, tmp_path: Path
) -> None:
    dataset_id, assets = fixture.dataset_id, fixture.assets
    WorkspaceService.backups().backup(fixture.root, tmp_path / "backup")
    fixture.datasets.remove_asset(dataset_id, assets[0])
    _refresh(fixture.workspace, dataset_id)
    left_behind = _answers(fixture.workspace, dataset_id)
    fixture.workspace.close()

    restored = tmp_path / "restored"
    WorkspaceService.backups().restore(tmp_path / "backup", restored)
    shutil.copytree(fixture.root / "derived", restored / "derived", dirs_exist_ok=True)
    with WorkspaceService.open(restored) as workspace:
        assert _kept(workspace, dataset_id) == (0, False)
        assert _answers(workspace, dataset_id) == _truth(workspace, dataset_id)
        DatasetService(workspace).remove_asset(dataset_id, assets[1])
        found = _answers(workspace, dataset_id)
        assert found == _truth(workspace, dataset_id) != left_behind


def test_two_datasets_never_answer_for_each_other(fixture: Fixture, tmp_path: Path) -> None:
    other = _other_dataset(fixture, tmp_path)
    _refresh(fixture.workspace, fixture.dataset_id)
    assert _kept(fixture.workspace, other) == (0, False)
    _refresh(fixture.workspace, other)
    mine, theirs = (_answers(fixture.workspace, one) for one in (fixture.dataset_id, other))
    assert mine == _truth(fixture.workspace, fixture.dataset_id)
    assert theirs == _truth(fixture.workspace, other)
    assert all(one != another for one, another in zip(mine, theirs, strict=True))


# --- refreshing ---------------------------------------------------------------------------------


def _at(step: int, act: Callable[[], object]) -> Callable[[int, int], None]:
    return lambda done, total: act() if done == step else None  # type: ignore[func-returns-value]


def test_a_refresh_computes_only_what_is_missing_and_reads_nothing_when_nothing_is(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    with monkeypatch.context() as patched:
        patched.setattr(
            "visionset.kernel.services.analytics_refresh_service.KEPT_QUERIES", KEPT_QUERIES[:3]
        )
        assert _refresh(ws, dataset_id).computed == 3
    assert _kept(ws, dataset_id) == (3, True)
    seen: list[tuple[int, int]] = []
    run = _refresh(ws, dataset_id, on_progress=lambda *step: seen.append(step))
    assert (run.reused, run.computed, run.stopped_early) == (3, _TOTAL - 3, False)
    assert seen == [(done, _TOTAL) for done in range(3, _TOTAL + 1)]

    with executed_statements() as statements:
        again = _refresh(ws, dataset_id)
    assert (again.revision, again.reused, again.computed) == (run.revision, _TOTAL, 0)
    assert not [one for one in statements if "annotation" in one or "dataset_member" in one]


def test_labels_changed_back_find_their_earlier_answers(fixture: Fixture) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    job = _correcting(fixture)
    _refresh(ws, dataset_id)
    (label,) = fixture.annotations.add(job.id, [_valid(fixture.assets[1], "lane")])
    fixture.annotations.delete(job.id, [label.id])
    assert _kept(ws, dataset_id) == (0, False)

    run = _refresh(ws, dataset_id)

    assert (run.reused, run.computed) == (_TOTAL, 0)
    assert _kept(ws, dataset_id) == (_TOTAL, True)


def test_an_edit_or_a_lost_row_during_a_refresh_publishes_nothing(fixture: Fixture) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id

    def edit() -> None:
        fixture.datasets.remove_asset(dataset_id, fixture.assets[0])

    for knobs in ({"still_held": lambda: False}, {"on_progress": _at(_TOTAL, edit)}):
        with pytest.raises(AnalyticsRefreshSuperseded):
            _refresh(ws, dataset_id, **knobs)
        assert ws.derived_results.usage().entries == 0
    assert _answers(ws, dataset_id) == _truth(ws, dataset_id)


def test_an_edit_while_the_evidence_is_read_never_files_it_under_the_new_mark(
    fixture: Fixture,
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    before, assets = _answers(ws, dataset_id), fixture.assets
    edited = False

    def edit(*args: Any) -> None:
        nonlocal edited
        if not edited and "FROM annotation " in args[2]:
            edited = True
            with WorkspaceService.open(ws.root) as other:
                DatasetService(other).remove_asset(dataset_id, assets[0])

    event.listen(Engine, "before_cursor_execute", edit)
    try:
        with pytest.raises(AnalyticsRefreshSuperseded):
            _refresh(ws, dataset_id)
    finally:
        event.remove(Engine, "before_cursor_execute", edit)
    assert _kept(ws, dataset_id) == (0, False)
    assert before != _answers(ws, dataset_id) == _truth(ws, dataset_id)


def test_an_edit_after_the_first_look_reuses_no_answer_of_the_earlier_evidence(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    with monkeypatch.context() as patched:
        patched.setattr(analytics_refresh_service, "KEPT_QUERIES", KEPT_QUERIES[:3])
        _refresh(ws, dataset_id)

    seen: list[int] = []

    def edit(done: int, total: int) -> None:
        if not seen:
            fixture.datasets.remove_asset(dataset_id, fixture.assets[0])
        seen.append(done)

    run = _refresh(ws, dataset_id, on_progress=edit)

    assert seen[:2] == [3, 1]
    assert (run.reused, run.computed) == (0, _TOTAL)
    assert _kept(ws, dataset_id) == (_TOTAL, True)
    assert _answers(ws, dataset_id) == _truth(ws, dataset_id)


@pytest.mark.parametrize("asked", [0, 5, _TOTAL])
def test_a_stopped_refresh_keeps_nothing_and_says_so(fixture: Fixture, asked: int) -> None:
    """``asked`` times it goes on; the last question comes just before the answers are stored."""
    questions = iter(range(asked + 1))
    run = _refresh(
        fixture.workspace, fixture.dataset_id, should_stop=lambda: next(questions) == asked
    )
    assert (run.stopped_early, run.computed) == (True, asked)
    assert fixture.workspace.derived_results.usage().entries == 0


def _refresh_and_hang(root: Path, dataset_id: UUID, reached: Any) -> None:
    def hang() -> bool:
        reached.set()
        time.sleep(600)
        return True

    with WorkspaceService.open(root) as workspace:
        AnalyticsRefreshService(workspace).refresh(dataset_id, still_held=hang)


def test_a_refresh_killed_before_it_publishes_leaves_correct_answers(fixture: Fixture) -> None:
    context = multiprocessing.get_context("spawn")
    reached = context.Event()
    child = context.Process(
        target=_refresh_and_hang, args=(fixture.root, fixture.dataset_id, reached)
    )
    child.start()
    assert reached.wait(60) and child.pid is not None
    os.kill(child.pid, signal.SIGKILL)
    child.join()

    assert _kept(fixture.workspace, fixture.dataset_id) == (0, False)
    assert _answers(fixture.workspace, fixture.dataset_id) == _truth(
        fixture.workspace, fixture.dataset_id
    )
    assert _refresh(fixture.workspace, fixture.dataset_id).computed == _TOTAL


def test_two_refreshes_at_once_both_succeed(fixture: Fixture) -> None:
    raced: list[Any] = []

    def race() -> None:
        if not raced:
            raced.append(None)
            raced[0] = _refresh(fixture.workspace, fixture.dataset_id)

    run = _refresh(fixture.workspace, fixture.dataset_id, on_progress=_at(4, race))

    assert raced[0].computed == run.computed == _TOTAL
    assert _kept(fixture.workspace, fixture.dataset_id) == (_TOTAL, True)
    assert _answers(fixture.workspace, fixture.dataset_id) == _truth(
        fixture.workspace, fixture.dataset_id
    )


# --- a derived folder in any state --------------------------------------------------------------


def _republished(workspace: WorkspaceService, body: Callable[[DerivedResultKey], bytes]) -> None:
    """Every entry again under its own key, with a sound checksum and ``body`` as its payload."""
    kept = _analytics_answers.KeptAnswers(workspace)
    (dataset_id,) = _datasets(workspace)
    with workspace.unit_of_work() as uow:
        dataset = uow.datasets.get(dataset_id)
        mark = uow.evidence_mark(dataset_id)
    assert dataset is not None and mark is not None
    revision = kept.revision(dataset, mark)
    assert revision is not None
    keys = [kept.answer_key(dataset, revision, one) for one in KEPT_QUERIES]
    entries = [(key, body(key)) for key in keys]
    outcome = workspace.derived_results.publish_many(entries, still_current=lambda: True)
    assert outcome is PublishOutcome.STORED


@pytest.mark.parametrize(
    "break_it",
    [
        lambda ws: shutil.rmtree(ws.root / "derived"),
        lambda ws: (ws.root / "derived" / "results.sqlite").write_bytes(b"garbage" * 1000),
        lambda ws: _republished(ws, lambda _: b"{}"),
        lambda ws: _republished(ws, lambda _: b'{"computed_at": 3'),
        lambda ws: _republished(
            ws,
            lambda key: (ws.derived_results.get(key) or b"").replace(b'"keys":[', b'"keys":["x",'),
        ),
    ],
    ids=["deleted", "damaged", "empty", "cut short", "a key too many"],
)
def test_whatever_is_wrong_with_the_folder_the_answers_are_right_and_a_refresh_mends_it(
    fixture: Fixture, break_it: Callable[[WorkspaceService], object]
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    _refresh(ws, dataset_id)

    break_it(ws)

    assert _kept(ws, dataset_id)[0] == 0
    assert _answers(ws, dataset_id) == _truth(ws, dataset_id)
    assert _refresh(ws, dataset_id).computed == _TOTAL
    assert _kept(ws, dataset_id) == (_TOTAL, True)


def test_a_store_that_is_busy_or_full_fails_the_refresh_and_no_query(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    offered: list[int] = []

    def refuse(_: object, entries: Any, **__: object) -> PublishOutcome:
        offered.append(len(entries))
        return PublishOutcome.UNAVAILABLE

    monkeypatch.setattr(SqliteDerivedResultStore, "publish_many", refuse)
    with pytest.raises(WorkspaceBusy, match="could not be stored"):
        _refresh(ws, dataset_id)
    assert offered == [_TOTAL + 1] * 2
    assert _answers(ws, dataset_id) == _truth(ws, dataset_id)


def test_an_answer_too_large_to_keep_costs_only_itself(fixture: Fixture) -> None:
    _refresh(fixture.workspace, fixture.dataset_id)
    sizes = []
    _republished(
        fixture.workspace,
        lambda key: sizes.append(len(b := fixture.workspace.derived_results.get(key) or b"")) or b,  # type: ignore[func-returns-value]
    )
    limit = sorted(sizes)[-2]
    root = fixture.root
    fixture.workspace.close()
    with WorkspaceService.open(
        root,
        derived_result_store_factory=lambda _: SqliteDerivedResultStore(
            root / "small", max_entry_bytes=limit
        ),
    ) as workspace:
        run = _refresh(workspace, fixture.dataset_id)
        assert (run.computed, run.too_large) == (_TOTAL, 1)
        assert _kept(workspace, fixture.dataset_id) == (_TOTAL - 1, True)
        assert _answers(workspace, fixture.dataset_id) == _truth(workspace, fixture.dataset_id)


def test_another_build_or_payload_shape_starts_from_nothing(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    _refresh(ws, dataset_id)
    for name, value, expected in (
        ("__version__", "0.0.0", (0, False)),
        ("EVIDENCE_VERSION", 99, (0, False)),
        ("PAYLOAD_VERSION", 99, (0, True)),
        (
            "_ALGORITHM_VERSION",
            99,
            (len([one for one in KEPT_QUERIES if "geometry_d" in one[0]]), True),
        ),
    ):
        with monkeypatch.context() as patched:
            patched.setattr(_analytics_answers, name, value)
            assert _kept(ws, dataset_id) == expected, name
    monkeypatch.setattr(_analytics_answers, "__version__", "0.0.0")
    run = _refresh(ws, dataset_id)
    assert (run.reused, run.computed) == (0, _TOTAL), "the same digest, computed by another build"


def test_a_dataset_with_no_mark_is_measured_and_never_kept(fixture: Fixture) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    _refresh(ws, dataset_id)
    with ws.unit_of_work() as uow:
        uow._session.connection().exec_driver_sql("DELETE FROM dataset_evidence_mark")  # type: ignore[attr-defined]

    assert _kept(ws, dataset_id) == (0, False)
    assert _answers(ws, dataset_id) == _truth(ws, dataset_id)
    with pytest.raises(WorkspaceCorrupt, match="no evidence mark"):
        _refresh(ws, dataset_id)


# --- launching ----------------------------------------------------------------------------------


def test_requests_merge_into_a_run_that_will_see_the_dataset_as_it_is(fixture: Fixture) -> None:
    ws, dataset_id = fixture.workspace, fixture.dataset_id
    service, queue = AnalyticsRefreshService(ws), ws.job_queue

    with executed_statements() as statements:
        first = service.launch(dataset_id)
    assert not [one for one in statements if "annotation" in one or "dataset_member" in one]
    assert first.idempotent
    fixture.datasets.remove_asset(dataset_id, fixture.assets[0])
    assert service.launch(dataset_id).id == first.id, "a queued run reads the dataset later"
    assert service.status(dataset_id).job == first

    queue.claim("w", job_id=first.id)
    second = service.launch(dataset_id)
    assert second.id != first.id, "it may have read the dataset before it changed"
    assert service.status(dataset_id).job == second
    queue.claim("w", job_id=second.id)
    assert service.launch(dataset_id).id == second.id, "running, over the dataset as it is"

    queue.request_cancel(second.id)
    third = service.launch(dataset_id)
    assert third.id not in (first.id, second.id)
    with pytest.raises(DatasetNotFound):
        service.launch(UUID(int=0))


def test_launches_at_once_queue_one_run_per_dataset(fixture: Fixture, tmp_path: Path) -> None:
    other = _other_dataset(fixture, tmp_path)
    ready = threading.Barrier(8)
    found: list[tuple[UUID, UUID]] = []

    def launch(dataset_id: UUID) -> None:
        with WorkspaceService.open(fixture.root) as workspace:
            ready.wait()
            found.append((dataset_id, AnalyticsRefreshService(workspace).launch(dataset_id).id))

    threads = [
        threading.Thread(target=launch, args=(one,))
        for one in (fixture.dataset_id, other)
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(found) == 8
    assert len(set(found)) == len(fixture.workspace.job_queue.list()) == 2
