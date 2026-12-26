"""AnalyticsService: the shared query and evidence contract, exercised by `class_counts`.

Everything runs through the real services over a real workspace with ingested images.
"""

from __future__ import annotations

import base64
import hashlib
import inspect
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from tests.fixtures.media import write_image
from tests.fixtures.store_reads import executed_statements
from tests.kernel.test_annotation_conformance import _CLASSES, ANNOTATED, Fixture, _valid
from tests.kernel.test_scan_tracks import World as ScanWorld
from tests.kernel.test_scan_tracks import _cuboid
from tests.kernel.test_track_service import World

from visionset.kernel import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
)
from visionset.kernel.domain import (
    ANALYTICS_MAX_BINS,
    ANALYTICS_MAX_FILTER_CLASSES,
    ANALYTICS_MAX_LIMIT,
    ANALYTICS_MAX_TOKEN_LENGTH,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    EmbeddingModel,
    GeometryType,
    SelectionPayload,
    SplitRecipe,
    analytics,
    canonical_bytes,
    decode_token,
    encode_token,
    selection_token,
)
from visionset.kernel.domain.embedding import MAX_EMBEDDING_FIELD_LENGTH
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.services import (
    AnalyticsService,
    BatchService,
    DatasetService,
    IngestService,
    JobService,
    ProjectService,
    ReleaseService,
    SourceService,
)

CLASS_COUNTS = AnalyticsMetric.CLASS_COUNTS


def _seeded(tmp_path: Path) -> tuple[Fixture, list[UUID]]:
    """Four promoted assets: 2 sign + 1 lane, 1 sign, 1 tag, and one reviewed empty."""
    fixture = Fixture(tmp_path, images=4)
    job = fixture.working()
    first, second, third, empty = fixture.assets
    fixture.annotations.add(
        job.id,
        [
            _valid(first, "sign"),
            _valid(first, "sign"),
            _valid(first, "lane"),
            _valid(second, "sign"),
            _valid(third, "tag"),
        ],
    )
    fixture.jobs.mark(job.id, empty, ANNOTATED)
    fixture.close_out(job)
    return fixture, fixture.assets


def _other_dataset(fixture: Fixture, tmp_path: Path) -> UUID:
    """A second project in the same workspace, with two promoted `sign` labels on one asset."""
    project = ProjectService(fixture.workspace).create("other")
    fixture.schemas.create_version(project.id, list(_CLASSES))
    incoming = tmp_path / "other-incoming"
    incoming.mkdir()
    write_image(incoming / "other.png", seed=99)
    source = SourceService(fixture.workspace).register_images(project.id, incoming)
    run = IngestService(fixture.workspace).ingest(source.id, batch_name="other")
    assert run.batch_id is not None
    (asset,) = [one.id for one in fixture.batches.assets(run.batch_id)]
    job = fixture.working(run.batch_id)
    fixture.annotations.add(job.id, [_valid(asset, "sign"), _valid(asset, "sign")])
    fixture.close_out(job, run.batch_id)
    return fixture.projects.get_dataset(project.id).id


def _query(kind: AnalyticsScopeKind, scope_id: UUID, **knobs: object) -> AnalyticsQuery:
    return AnalyticsQuery.model_validate(
        {"scope": {"kind": kind, "id": scope_id}, "metric": CLASS_COUNTS, **knobs}
    )


def _dataset(fixture: Fixture, **knobs: object) -> AnalyticsQuery:
    return _query(AnalyticsScopeKind.DATASET, fixture.dataset_id, **knobs)


def test_class_counts_are_exact_and_agree_with_the_dataset_stats(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    result = AnalyticsService(fixture.workspace).query(_dataset(fixture))

    assert result.status is AnalyticsStatus.AVAILABLE
    assert result.schema_version == 1
    assert [(b.key, b.value, b.assets) for b in result.buckets] == [
        ("lane", 1, 1),
        ("sign", 3, 2),
        ("tag", 1, 1),
    ]
    assert all(type(b.value) is int for b in result.buckets)
    assert result.denominator is not None and result.denominator.value == 5
    assert result.coverage is not None
    assert (result.coverage.total, result.coverage.measured) == (4, 4)
    assert (result.coverage.missing, result.coverage.stale) == (0, 0)
    assert result.unit == "annotations"
    assert result.provenance is not None and result.provenance.algorithm == "class_counts"
    assert result.histogram is None and result.next_cursor is None
    assert result.selection is not None and result.selection.assets == 3
    stats = fixture.datasets.stats(fixture.dataset_id)
    assert [(c.label_class, c.annotations, c.assets) for c in stats.per_class] == [
        (b.key, b.value, b.assets) for b in result.buckets
    ]


def test_filters_and_group_by_narrow_the_count(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)

    by_kind = service.query(_dataset(fixture, group_by="geometry_kind"))
    assert [(b.key, b.value) for b in by_kind.buckets] == [
        (GeometryType.BBOX, 3),
        (GeometryType.CLASSIFICATION_TAG, 1),
        (GeometryType.POLYGON, 1),
    ]
    narrowed = service.query(_dataset(fixture, filters={"classes": ["sign", "lane"]}))
    assert [(b.key, b.value) for b in narrowed.buckets] == [("lane", 1), ("sign", 3)]
    boxes = service.query(_dataset(fixture, filters={"geometry_kinds": ["bbox"]}))
    assert [(b.key, b.value) for b in boxes.buckets] == [("sign", 3)]


def test_buckets_page_by_cursor_in_key_order_deterministically(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)

    first = service.query(_dataset(fixture, limit=2))
    assert [b.key for b in first.buckets] == ["lane", "sign"]
    assert first.next_cursor is not None
    again = service.query(_dataset(fixture, limit=2))
    assert again.next_cursor == first.next_cursor
    assert [b.selection.token for b in again.buckets] == [b.selection.token for b in first.buckets]
    second = service.query(_dataset(fixture, limit=2, cursor=first.next_cursor))
    assert [b.key for b in second.buckets] == ["tag"]
    assert second.next_cursor is None


def test_a_cursor_from_another_query_is_refused(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    cursor = service.query(_dataset(fixture, limit=1)).next_cursor

    with pytest.raises(AnalyticsTokenInvalid):
        service.query(_dataset(fixture, limit=1, cursor=cursor, group_by="geometry_kind"))
    with pytest.raises(AnalyticsTokenInvalid):
        service.query(_dataset(fixture, cursor="not-a-cursor"))


def test_a_selection_resolves_to_the_bucket_s_assets(tmp_path: Path) -> None:
    fixture, (first, second, third, _) = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    result = service.query(_dataset(fixture))
    sign = next(b for b in result.buckets if b.key == "sign")

    page = service.resolve_selection(sign.selection.token)
    assert page.total == 2
    assert [ref.asset_id for ref in page.items] == sorted([first, second], key=str)
    assert all(ref.occurrence_id is None for ref in page.items)
    assert service.resolve_selection(sign.selection.token, limit=1, offset=1).items == (
        page.items[1],
    )
    assert result.selection is not None
    everything = service.resolve_selection(result.selection.token)
    assert {ref.asset_id for ref in everything.items} == {first, second, third}


def test_a_selection_is_refused_once_the_evidence_moved(tmp_path: Path) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    token = service.query(_dataset(fixture)).buckets[0].selection.token
    cursor = service.query(_dataset(fixture, limit=1)).next_cursor

    fixture.datasets.remove_asset(fixture.dataset_id, first)

    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(token)
    with pytest.raises(AnalyticsSelectionStale):
        service.query(_dataset(fixture, limit=1, cursor=cursor))


def test_a_tampered_selection_is_refused(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    token = service.query(_dataset(fixture)).buckets[0].selection.token
    body, _, digest = token.partition(".")

    with pytest.raises(AnalyticsTokenInvalid):
        service.resolve_selection(f"{body}.{'0' * len(digest)}")
    with pytest.raises(AnalyticsTokenInvalid):
        service.resolve_selection("garbage")


def test_datasets_are_isolated_in_counts_and_in_selections(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    other = _other_dataset(fixture, tmp_path)
    service = AnalyticsService(fixture.workspace)

    mine = service.query(_dataset(fixture))
    assert [(b.key, b.value) for b in mine.buckets] == [("lane", 1), ("sign", 3), ("tag", 1)]
    theirs = service.query(_query(AnalyticsScopeKind.DATASET, other))
    assert [(b.key, b.value, b.assets) for b in theirs.buckets] == [("sign", 2, 1)]
    assert theirs.scope.evidence_revision != mine.scope.evidence_revision

    document = decode_token(mine.buckets[1].selection.token)
    assert isinstance(document, dict)
    retargeted = encode_token({**document, "id": str(other)})
    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(retargeted)


def test_a_release_query_reads_the_frozen_document_and_never_changes_it(tmp_path: Path) -> None:
    fixture, (first, *_) = _seeded(tmp_path)
    release = fixture.releases.publish(
        fixture.dataset_id, "v1", split=SplitRecipe(train=1.0, val=0.0, test=0.0)
    )
    frozen = fixture.workspace.blob_store.get(release.manifest_hash).read()
    service = AnalyticsService(fixture.workspace)
    scope = AnalyticsScopeKind.RELEASE

    with executed_statements() as statements:
        result = service.query(_query(scope, release.id, mode="compute"))
        by_split = service.query(_query(scope, release.id, group_by="split"))
        token = result.buckets[0].selection.token
        service.resolve_selection(token)
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]
    assert writes == []

    assert [(b.key, b.value) for b in result.buckets] == [("lane", 1), ("sign", 3), ("tag", 1)]
    assert result.scope.evidence_revision == str(release.id)
    assert [(b.key, b.value) for b in by_split.buckets] == [("train", 5)]

    fixture.datasets.remove_asset(fixture.dataset_id, first)
    assert service.query(_query(scope, release.id)).buckets == result.buckets
    assert service.resolve_selection(token).total == 1
    reread = fixture.releases.get(release.id)
    assert reread.manifest_hash == release.manifest_hash
    assert fixture.workspace.blob_store.get(release.manifest_hash).read() == frozen
    assert canonical_bytes(fixture.releases.manifest(release.id)) == frozen
    assert fixture.releases.verify(release.id).ok


def test_a_split_query_without_folds_is_unavailable_not_an_error(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    release = fixture.releases.publish(fixture.dataset_id, "plain")
    service = AnalyticsService(fixture.workspace)

    for query in (
        _dataset(fixture, group_by="split"),
        _dataset(fixture, filters={"splits": ["train"]}),
        _query(AnalyticsScopeKind.RELEASE, release.id, group_by="split"),
    ):
        result = service.query(query)
        assert result.status is AnalyticsStatus.UNAVAILABLE
        assert result.reason and result.buckets == () and result.selection is None


def test_unserved_metrics_are_unavailable_with_a_reason(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    for metric in (
        AnalyticsMetric.GEOMETRY_DISTRIBUTION,
        AnalyticsMetric.DISAGREEMENT,
        AnalyticsMetric.COMPARISON,
        AnalyticsMetric.CLASS_CONFUSION,
        AnalyticsMetric.PRECISION_RECALL,
    ):
        query = AnalyticsQuery(
            scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=fixture.dataset_id),
            metric=metric,
            mode=AnalyticsMode.COMPUTE,
        )

        result = service.query(query)
        assert result.status is AnalyticsStatus.UNAVAILABLE, metric
        assert result.reason, metric
        assert result.buckets == () and result.denominator is None and result.selection is None, (
            metric
        )
        catalogue = {info.name: info for info in service.list_metrics(query.scope)}
        assert not catalogue[metric].available and catalogue[metric].reason, metric
        assert catalogue[CLASS_COUNTS].available, metric


def test_the_view_scope_is_reserved(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    view = AnalyticsScopeRef(kind=AnalyticsScopeKind.VIEW, id=uuid4())

    with pytest.raises(AnalyticsScopeUnsupported):
        service.query(AnalyticsQuery(scope=view, metric=CLASS_COUNTS))
    with pytest.raises(AnalyticsScopeUnsupported):
        service.list_metrics(view)
    document = decode_token(service.query(_dataset(fixture)).buckets[0].selection.token)
    assert isinstance(document, dict)
    with pytest.raises(AnalyticsScopeUnsupported):
        service.resolve_selection(encode_token({**document, "kind": "view"}))


def test_query_bounds_are_validated() -> None:
    for knobs in (
        {"bins": 1},
        {"bins": ANALYTICS_MAX_BINS + 1},
        {"limit": 0},
        {"limit": ANALYTICS_MAX_LIMIT + 1},
        {"group_by": ["class", "split"]},
        {"filters": {"colors": ["red"]}},
        {"filters": {"classes": [f"c{i}" for i in range(ANALYTICS_MAX_FILTER_CLASSES + 1)]}},
        {"filters": {"classes": [""]}},
        {"filters": {"classes": ["x" * (NAME_MAX_LENGTH + 1)]}},
    ):
        with pytest.raises(ValidationError):
            _query(AnalyticsScopeKind.DATASET, uuid4(), **knobs)
            pytest.fail(f"{knobs!r} was accepted")


def test_resolve_bounds_are_validated(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    token = service.query(_dataset(fixture)).buckets[0].selection.token

    for limit, offset in ((0, 0), (ANALYTICS_MAX_LIMIT + 1, 0), (1, -1)):
        with pytest.raises(ValidationError):
            service.resolve_selection(token, limit=limit, offset=offset)


def test_no_inference_port_is_reachable_and_compute_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert list(inspect.signature(AnalyticsService).parameters) == ["workspace"]
    fixture, _ = _seeded(tmp_path)
    workspace_type = type(fixture.workspace)
    for name in ("job_queue", "image_processor", "point_cloud_processor", "point_samples"):

        def refuse(_: object, name: str = name) -> object:
            raise AssertionError(f"analytics reached {name}")

        monkeypatch.setattr(workspace_type, name, property(refuse))

    with executed_statements() as statements:
        AnalyticsService(fixture.workspace).query(
            _dataset(fixture, mode=AnalyticsMode.COMPUTE, filters=AnalyticsFilters())
        )
    writes = [
        s for s in statements if s.split(None, 1)[0].upper() in {"INSERT", "UPDATE", "DELETE"}
    ]
    assert writes == []
    assert AnalyticsGroupBy.CLASS in next(
        info.group_by
        for info in AnalyticsService(fixture.workspace).list_metrics(
            AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=fixture.dataset_id)
        )
        if info.name is CLASS_COUNTS
    )


def test_a_selection_keeps_each_frame_occurrence_of_a_deduplicated_asset(tmp_path: Path) -> None:
    world = World(tmp_path)
    clip = world.clip((0, 0, 1))
    repeated, last = clip.at(0).asset_id, clip.at(2).asset_id
    assert clip.at(1).asset_id == repeated
    (job,) = world.working(clip.batch_id)
    world.box(job, repeated)
    world.box(job, last)
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    DatasetService(world.workspace).promote(clip.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    service = AnalyticsService(world.workspace)
    expected = [(clip.at(position).asset_id, clip.at(position).id) for position in range(3)]

    (car,) = service.query(_query(AnalyticsScopeKind.DATASET, dataset_id)).buckets
    assert (car.key, car.value, car.assets) == ("car", 2, 2)
    page = service.resolve_selection(car.selection.token)
    assert [(ref.asset_id, ref.occurrence_id) for ref in page.items] == expected
    assert [ref.position for ref in page.items] == [0, 1, 2]
    assert (page.total, page.assets) == (3, 2)

    release = ReleaseService(world.workspace).publish(dataset_id, "v1")
    (frozen,) = service.query(_query(AnalyticsScopeKind.RELEASE, release.id)).buckets
    page = service.resolve_selection(frozen.selection.token)
    assert [(ref.asset_id, ref.occurrence_id) for ref in page.items] == expected
    world.workspace.close()


def _rows(service: AnalyticsService, query: AnalyticsQuery) -> list[tuple[UUID, UUID | None]]:
    (car,) = service.query(query).buckets
    page = service.resolve_selection(car.selection.token)
    return [(ref.asset_id, ref.occurrence_id) for ref in page.items]


def _add_still(world: World, directory: Path) -> UUID:
    """Promote one labeled image that sits in no clip."""
    write_image(directory / "still.png", seed=99)
    source = SourceService(world.workspace).register_images(world.project.id, directory)
    run = IngestService(world.workspace).ingest(source.id, batch_name="stills")
    assert run.batch_id is not None
    (job,) = world.working(run.batch_id)
    (asset_id,) = (asset.id for asset in world.batches.assets(run.batch_id))
    world.box(job, asset_id)
    world.jobs.complete(job.id)
    world.batches.complete(run.batch_id)
    DatasetService(world.workspace).promote(run.batch_id)
    return asset_id


def test_a_frame_two_clips_share_keeps_every_occurrence_whatever_else_is_selected(
    tmp_path: Path,
) -> None:
    world = World(tmp_path)
    first, second = world.clip((0,)), world.clip((0, 1))
    shared, own = first.at(0).asset_id, second.at(1).asset_id
    (job,) = world.working(first.batch_id)
    world.box(job, shared)
    world.jobs.complete(job.id)
    world.batches.complete(first.batch_id)
    DatasetService(world.workspace).promote(first.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    service = AnalyticsService(world.workspace)
    query = _query(AnalyticsScopeKind.DATASET, dataset_id)
    both = {(shared, first.at(0).id), (shared, second.at(0).id)}

    alone = _rows(service, query)
    assert len(alone) == 2 and set(alone) == both

    (job,) = world.working(second.batch_id)
    world.box(job, own)
    world.jobs.complete(job.id)
    world.batches.complete(second.batch_id)
    DatasetService(world.workspace).promote(second.batch_id)
    still = _add_still(world, tmp_path / "stills")
    in_order = [
        (shared, first.at(0).id),
        (shared, second.at(0).id),
        (own, second.at(1).id),
        (still, None),
    ]
    assert _rows(service, query) == in_order
    (car,) = service.query(query).buckets
    pages = [service.resolve_selection(car.selection.token, limit=1, offset=at) for at in range(4)]
    assert [(p.items[0].asset_id, p.items[0].occurrence_id) for p in pages] == in_order
    assert [p.items[0].source_id for p in pages] == [
        first.at(0).source_id,
        second.at(0).source_id,
        second.at(0).source_id,
        None,
    ]
    assert {(p.total, p.assets) for p in pages} == {(4, 3)}
    kept = [(ref.asset_id, ref.occurrence_id) for ref in service.occurrences(car.selection.token)]
    assert kept == sorted(in_order, key=lambda pair: (str(pair[0]), str(pair[1] or "")))
    world.workspace.close()


def test_an_imported_scan_sequence_resolves_to_every_occurrence(tmp_path: Path) -> None:
    world = ScanWorld(tmp_path)
    run = world.scans([("s0", 0, [_cuboid(0.0)]), ("s1", 0, []), ("s2", 2, [_cuboid(2.0)])])
    assert run.batch_id is not None
    job = world.working(run.batch_id)
    JobService(world.workspace).complete(job.id)
    BatchService(world.workspace).complete(run.batch_id)
    DatasetService(world.workspace).promote(run.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    occurrences = world.sources.occurrences(world.sequence().id)

    rows = _rows(AnalyticsService(world.workspace), _query(AnalyticsScopeKind.DATASET, dataset_id))

    assert len(rows) == 3 and set(rows) == {(o.asset_id, o.id) for o in occurrences}
    world.workspace.close()


def test_a_clip_reusing_a_frame_makes_a_dataset_selection_token_stale(tmp_path: Path) -> None:
    world = World(tmp_path)
    clip = world.clip((0,))
    (job,) = world.working(clip.batch_id)
    world.box(job, clip.at(0).asset_id)
    world.jobs.complete(job.id)
    world.batches.complete(clip.batch_id)
    DatasetService(world.workspace).promote(clip.batch_id)
    dataset_id = ProjectService(world.workspace).get_dataset(world.project.id).id
    service = AnalyticsService(world.workspace)
    (car,) = service.query(_query(AnalyticsScopeKind.DATASET, dataset_id)).buckets

    world.clip((0, 1))

    with pytest.raises(AnalyticsSelectionStale):
        service.resolve_selection(car.selection.token)
    world.workspace.close()


def _forged(document: object) -> str:
    """A token with a correct digest over whatever bytes ``document`` serializes to."""
    body = document if isinstance(document, bytes) else str(document).encode()
    text = base64.urlsafe_b64encode(body).rstrip(b"=").decode()
    return f"{text}.{hashlib.sha256(body).hexdigest()[:32]}"


def test_a_deeply_nested_or_overlong_token_is_invalid_not_a_crash(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    nested = _forged(b"[" * 2000 + b"]" * 2000)
    assert len(nested) <= ANALYTICS_MAX_TOKEN_LENGTH
    document = decode_token(service.query(_dataset(fixture)).buckets[0].selection.token)
    assert isinstance(document, dict)
    overlong = encode_token({**document, "bucket": "x" * ANALYTICS_MAX_TOKEN_LENGTH})

    for token in (nested, overlong):
        with pytest.raises(AnalyticsTokenInvalid):
            service.resolve_selection(token)
        with pytest.raises(AnalyticsTokenInvalid):
            service.query(_dataset(fixture, cursor=token))


def test_the_largest_selection_a_query_can_mint_fits_the_token_limit() -> None:
    longest = "x" * NAME_MAX_LENGTH
    filters = AnalyticsFilters(
        classes=tuple(f"{i:02d}{longest}"[:NAME_MAX_LENGTH] for i in range(16)),
        geometry_kinds=tuple(GeometryType),
        splits=("train", "val", "test"),
    )
    payload = SelectionPayload(
        kind=AnalyticsScopeKind.RELEASE,
        id=uuid4(),
        revision="f" * 64,
        metric=CLASS_COUNTS,
        group_by=AnalyticsGroupBy.GEOMETRY_KIND,
        bucket=longest,
        filters=filters,
        algorithm="a" * 64,
        embedding_model=EmbeddingModel(
            model_id="m" * MAX_EMBEDDING_FIELD_LENGTH,
            revision="b" * 64,
            preprocessing_hash="p" * MAX_EMBEDDING_FIELD_LENGTH,
        ),
        vectors="c" * 64,
    )
    assert ANALYTICS_MAX_FILTER_CLASSES == 16
    assert len(selection_token(payload)) <= ANALYTICS_MAX_TOKEN_LENGTH


def test_a_selection_naming_what_its_scope_cannot_answer_is_invalid(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)
    document = decode_token(service.query(_dataset(fixture)).buckets[0].selection.token)
    assert isinstance(document, dict)
    for change in (
        {"metric": "disagreement"},
        {"group_by": None},
        {"group_by": "split"},
        {"filters": {"classes": [], "geometry_kinds": [], "splits": ["train"]}},
    ):
        with pytest.raises(AnalyticsTokenInvalid):
            service.resolve_selection(encode_token({**document, **change}))
            pytest.fail(f"{change!r} was accepted")


def test_the_default_grouping_is_the_one_hashed_and_reported(tmp_path: Path) -> None:
    fixture, _ = _seeded(tmp_path)
    service = AnalyticsService(fixture.workspace)

    implicit = service.query(_dataset(fixture, limit=1))
    explicit = service.query(_dataset(fixture, limit=1, group_by="class"))
    assert implicit.group_by is AnalyticsGroupBy.CLASS
    assert implicit.provenance == explicit.provenance
    assert implicit.next_cursor == explicit.next_cursor
    resumed = service.query(_dataset(fixture, group_by="class", cursor=implicit.next_cursor))
    assert [b.key for b in resumed.buckets] == ["sign", "tag"]

    ungrouped = service.query(
        _query(
            AnalyticsScopeKind.DATASET, fixture.dataset_id, metric="disagreement", group_by="class"
        )
    )
    assert ungrouped.status is AnalyticsStatus.UNAVAILABLE and ungrouped.group_by is None


def test_a_decoder_recursion_failure_is_an_invalid_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def deep(_: bytes) -> object:
        raise RecursionError

    monkeypatch.setattr(analytics.json, "loads", deep)
    assert decode_token(encode_token({"after": "x"})) is None
