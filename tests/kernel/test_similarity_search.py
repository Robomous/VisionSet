"""Searching a project's dataset by an embedded asset or region (#1771).

The fixture's vectors are chosen by hand, so every expected score below is a cosine worked
out from the numbers in ``VECTORS`` rather than read back from the code under test.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping, Sequence
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from visionset.kernel import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    AnnotationNotFound,
    AssetNotFound,
    DatasetNotFound,
    EmbeddingInvalid,
    EmbeddingNotFound,
    ProjectNotFound,
    ReleaseNotFound,
)
from visionset.kernel.domain import (
    SIMILARITY_SCORE,
    AnalyticsFilters,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    Asset,
    AssetProgress,
    BboxGeometry,
    ClassificationGeometry,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    EmbeddingVector,
    FrameOccurrence,
    GeometryType,
    LabelClass,
    RegionExtraction,
    SimilarityQuery,
    SimilarityResult,
    SimilaritySubject,
    Source,
    SourceKind,
    SplitRecipe,
    Track,
    TrackObservation,
    decode_token,
    encode_token,
)
from visionset.kernel.domain.vector_index import VECTOR_INDEX_VERSION
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    EmbeddingService,
    JobService,
    ProjectService,
    ReleaseService,
    SchemaService,
    VectorIndexService,
    WorkspaceService,
    vector_index_service,
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 64, preprocessing_hash="p1")
CAT, DOG = "cat", "dog"
#: Six trunk images, cats first, and one image outside the trunk. The subject is image 0.
CLASSES = (CAT, CAT, CAT, DOG, DOG, DOG)
VECTORS: tuple[tuple[float, ...], ...] = (
    (1.0, 0.0, 0.0, 0.0),
    (0.6, 0.8, 0.0, 0.0),
    (0.8, 0.6, 0.0, 0.0),
    (0.99, 0.1, 0.0, 0.0),
    (0.0, 1.0, 0.0, 0.0),
    (-1.0, 0.0, 0.0, 0.0),
)
OUTSIDER = (1.0, 0.0, 0.0, 0.01)


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True)) / (math.hypot(*a) * math.hypot(*b))


class ById:
    """A vector per asset id for an asset key, per annotation id for a region key."""

    def __init__(self, vectors: Mapping[UUID, Sequence[float]]) -> None:
        self.vectors = vectors

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for target in request.assets:
            if target.asset_key is not None:
                vector = EmbeddingVector.of(self.vectors[target.asset_id])
                yield EmbeddingResult(target.asset_key, vector)
            for region in target.regions:
                vector = EmbeddingVector.of(self.vectors[region.annotation_id])
                yield EmbeddingResult(region.key, vector)


class World:
    """Six trunk images with one label each, an image outside the trunk, and two frames.

    Image 0 sits at two frame occurrences of one sequence, and carries a cat region observed
    at each besides its own label. Every region vector is its image's vector, except the
    ``stray`` cat on the image outside the trunk, which holds image 0's vector so that it would
    rank first were it a candidate.
    """

    def __init__(self, root: Path) -> None:
        self.workspace = WorkspaceService.init(root / "ws")
        self.project = ProjectService(self.workspace).create("search")
        self.dataset_id = ProjectService(self.workspace).get_dataset(self.project.id).id
        SchemaService(self.workspace).create_version(
            self.project.id,
            [LabelClass(name=name, geometries=(GeometryType.BBOX,)) for name in (CAT, DOG)],
        )
        with self.workspace.unit_of_work() as uow:
            self.assets = [self._asset(uow, f"img-{i}".encode()) for i in range(len(CLASSES))]
            self.outsider = self._asset(uow, b"outsider")
            self.stray = uow.annotations.add(self._label(self.outsider.id, CAT, 1.0))
            self.labels = [
                uow.annotations.add(self._label(asset.id, name, 1.0))
                for asset, name in zip(self.assets, CLASSES, strict=True)
            ]
            source = uow.sources.add(
                Source(project_id=self.project.id, kind=SourceKind.IMAGE_SEQUENCE, locator="seq")
            )
            self.occurrences = [
                uow.frame_occurrences.add(
                    FrameOccurrence(
                        source_id=source.id,
                        position=position,
                        timestamp=None,
                        asset_id=self.assets[0].id,
                    )
                ).id
                for position in range(2)
            ]
            self.framed = [
                uow.annotations.add(self._label(self.assets[0].id, CAT, x)) for x in (5.0, 9.0)
            ]
            track = uow.tracks.add(Track(source_id=source.id, label_class=CAT))
            for box, occurrence_id in zip(self.framed, self.occurrences, strict=True):
                uow.track_observations.add(
                    TrackObservation(
                        track_id=track.id, occurrence_id=occurrence_id, annotation_id=box.id
                    )
                )
        self._promote([asset.id for asset in self.assets])
        self.confirm(self.project.id, [self.outsider.id])
        vectors: dict[UUID, Sequence[float]] = {
            self.outsider.id: OUTSIDER,
            self.stray.id: VECTORS[0],
        }
        for asset, label, values in zip(self.assets, self.labels, VECTORS, strict=True):
            vectors[asset.id] = vectors[label.id] = values
        for box in self.framed:
            vectors[box.id] = VECTORS[0]
        self.provider = ById(vectors)

    def _asset(self, uow, body: bytes) -> Asset:  # type: ignore[no-untyped-def]
        return uow.assets.add(
            Asset(
                project_id=self.project.id,
                content_hash=self.workspace.blob_store.put(BytesIO(body)),
                uri=f"/tmp/{body.decode()}.png",
                width=20,
                height=20,
            )
        )

    def _label(self, asset_id: UUID, name: str, x: float) -> Annotation:
        return Annotation(
            asset_id=asset_id,
            label_class=name,
            schema_version=1,
            geometry=BboxGeometry(x=x, y=1.0, width=2.0, height=2.0),
            provenance="human",
        )

    def _promote(self, asset_ids: list[UUID]) -> None:
        DatasetService(self.workspace).promote(self.confirm(self.project.id, asset_ids))

    def confirm(self, project_id: UUID, asset_ids: list[UUID]) -> UUID:
        """Finish a batch of ``asset_ids`` with each marked annotated; promote nothing."""
        batches = BatchService(self.workspace)
        batch = batches.create(project_id, "batch", asset_ids)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        JobService(self.workspace).start(job.id)
        for asset_id in asset_ids:
            JobService(self.workspace).mark(job.id, asset_id, AssetProgress.ANNOTATED)
        batches.finish(batch.id)
        return batch.id

    def embed_assets(self, *assets: Asset) -> None:
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [
                EmbeddingSubject.of_asset(asset.id)
                for asset in assets or (*self.assets, self.outsider)
            ],
            MODEL,
            self.provider,
        )

    def embed_regions(self) -> None:
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [
                EmbeddingSubject.of_region(label.id)
                for label in (*self.labels, *self.framed, self.stray)
            ],
            MODEL,
            self.provider,
            RegionExtraction(),
        )

    def search(self, **fields: object) -> SimilarityResult:
        subject = fields.pop("subject", SimilaritySubject(asset_id=self.assets[0].id))
        query = SimilarityQuery.model_validate({"subject": subject, **fields})
        return VectorIndexService(self.workspace).search(self.project.id, query, MODEL)

    def region(self, index: int = 0, **fields: object) -> SimilarityResult:
        return self.search(subject=SimilaritySubject(annotation_id=self.labels[index].id), **fields)

    def release(self, tag: str, split: SplitRecipe | None = None) -> AnalyticsScopeRef:
        release = ReleaseService(self.workspace).publish(self.dataset_id, tag, split=split)
        return AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=release.id)

    def rows(self) -> tuple[list[Annotation], list[object]]:
        with self.workspace.unit_of_work() as uow:
            assets = [*self.assets, self.outsider]
            labels = [one for asset in assets for one in uow.annotations.list(asset.id)]
            held = uow.embeddings.for_assets([asset.id for asset in assets])
        return labels, sorted((row for rows in held.values() for row in rows), key=str)


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    made.embed_assets()
    yield made
    made.workspace.close()


def _assets(result: SimilarityResult) -> list[UUID]:
    return [hit.asset_id for hit in result.hits]


def test_an_asset_search_ranks_the_trunk_by_cosine_with_the_index_it_names(world: World) -> None:
    result = world.search()

    expected = sorted(range(1, 6), key=lambda i: -_cosine(VECTORS[0], VECTORS[i]))
    assert _assets(result) == [world.assets[i].id for i in expected]
    assert [hit.score for hit in result.hits] == pytest.approx(
        [_cosine(VECTORS[0], VECTORS[i]) for i in expected], abs=1e-6
    )
    assert [hit.score for hit in result.hits][-1] == pytest.approx(-1.0)
    assert result.hits[0].annotation_id is None and result.hits[0].occurrence_id is None
    assert (result.version, result.metric, result.score) == (
        VECTOR_INDEX_VERSION,
        "cosine",
        SIMILARITY_SCORE,
    )
    assert (result.model, result.extraction, result.subject_kind) == (
        MODEL,
        None,
        EmbeddingSubjectKind.ASSET,
    )
    assert result.scope == AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=world.dataset_id)
    assert (result.size, result.considered, result.next_cursor) == (7, 5, None)
    index = VectorIndexService(world.workspace).build(world.project.id, MODEL)
    assert result.identity == index.identity


def test_an_image_outside_the_scope_is_never_a_candidate_however_near(world: World) -> None:
    result = world.search()

    assert world.outsider.id not in _assets(result)
    assert _cosine(VECTORS[0], OUTSIDER) > max(hit.score for hit in result.hits)


def test_a_subject_outside_the_scope_still_searches_it(world: World) -> None:
    result = world.search(subject=SimilaritySubject(asset_id=world.outsider.id))

    assert _assets(result)[0] == world.assets[0].id and len(result.hits) == 6


def test_exclude_self_drops_the_subject_asset_and_keeping_it_ranks_it_first(world: World) -> None:
    kept = world.search(exclude_self=False)

    assert kept.hits[0].asset_id == world.assets[0].id
    assert kept.hits[0].score == pytest.approx(1.0)
    assert kept.hits[1:] == world.search().hits
    assert kept.considered == world.search().considered + 1


def test_exclude_self_drops_the_subject_region_and_only_it(world: World) -> None:
    world.embed_regions()

    kept = world.region(exclude_self=False)
    dropped = world.region()

    subject = world.labels[0].id
    assert subject in [hit.annotation_id for hit in kept.hits]
    assert subject not in [hit.annotation_id for hit in dropped.hits]
    assert [hit for hit in kept.hits if hit.annotation_id != subject] == list(dropped.hits)
    assert sum(hit.asset_id == world.assets[0].id for hit in dropped.hits) == 2


def test_a_class_filter_applies_before_ranking_and_takes_no_page_slot(world: World) -> None:
    cats = AnalyticsFilters(classes=(CAT,))

    first = world.search(filters=cats, limit=1)
    every = world.search(filters=cats)

    assert _cosine(VECTORS[0], VECTORS[3]) > _cosine(VECTORS[0], VECTORS[2])
    assert _assets(first) == [world.assets[2].id]
    assert _assets(every) == [world.assets[2].id, world.assets[1].id]
    assert every.considered == 2 and first.considered == 2
    assert first.next_cursor is not None


def test_a_region_outside_the_trunk_is_never_a_candidate_however_near(world: World) -> None:
    world.embed_regions()

    result = world.region()

    assert world.stray.id in {row.annotation_id for row in world.rows()[1]}  # type: ignore[attr-defined]
    assert world.stray.id not in [hit.annotation_id for hit in result.hits]
    assert result.considered == len(world.labels) + len(world.framed) - 1


def test_a_region_class_filter_reads_the_region_s_own_label(world: World) -> None:
    world.embed_regions()

    dogs = world.region(filters=AnalyticsFilters(classes=(DOG,)))

    assert [hit.annotation_id for hit in dogs.hits] == [world.labels[i].id for i in (3, 4, 5)]
    assert dogs.extraction == RegionExtraction()
    assert dogs.subject_kind is EmbeddingSubjectKind.REGION


def test_a_geometry_filter_admits_by_label_kind(world: World) -> None:
    boxes = world.search(filters=AnalyticsFilters(geometry_kinds=(GeometryType.BBOX,)))
    polygons = world.search(filters=AnalyticsFilters(geometry_kinds=(GeometryType.POLYGON,)))

    assert len(boxes.hits) == 5 and polygons.hits == ()


def test_duplicate_occurrences_of_one_image_are_distinct_hits(world: World) -> None:
    world.embed_regions()

    result = world.region(index=2)

    framed = [hit for hit in result.hits if hit.annotation_id in {b.id for b in world.framed}]
    assert {hit.occurrence_id for hit in framed} == set(world.occurrences)
    assert {hit.asset_id for hit in framed} == {world.assets[0].id}
    assert len({hit.key for hit in framed}) == 2
    assert framed[0].score == framed[1].score


def test_equal_scores_tie_by_asset_id_then_annotation_id(world: World) -> None:
    world.embed_regions()

    tied = world.region(index=3, filters=AnalyticsFilters(classes=(CAT,)))
    ordered = sorted([world.labels[0], *world.framed], key=lambda label: label.id.int)

    assert [hit.annotation_id for hit in tied.hits[:3]] == [label.id for label in ordered]
    assert len({hit.score for hit in tied.hits[:3]}) == 1


def test_equal_asset_scores_tie_by_asset_id(tmp_path: Path) -> None:
    world = World(tmp_path)
    twins = {asset.id: (0.0, 0.0, 1.0, 0.0) for asset in world.assets[1:]}
    world.provider = ById({**world.provider.vectors, **twins})
    world.embed_assets()

    result = world.search()

    assert _assets(result) == sorted(twins, key=lambda one: one.int)
    world.workspace.close()


def test_a_split_filter_reads_the_release_s_folds(world: World) -> None:
    scope = world.release("v1", SplitRecipe(train=0.5, val=0.5, test=0.0))
    assignment = ReleaseService(world.workspace).assignment(scope.id)

    for fold in ("train", "val"):
        result = world.search(scope=scope, filters=AnalyticsFilters(splits=(fold,)))
        members = set(getattr(assignment, fold)) - {world.assets[0].id}
        assert set(_assets(result)) == members
        assert result.considered == len(members)
        assert _assets(result) == [
            hit.asset_id for hit in world.search(scope=scope).hits if hit.asset_id in members
        ]


def test_an_asset_search_over_a_release_is_served_and_a_region_one_refused(world: World) -> None:
    world.embed_regions()
    scope = world.release("v1")

    result = world.search(scope=scope)

    assert result.scope == scope and result.evidence_revision == str(scope.id)
    assert _assets(result) == _assets(world.search())
    with pytest.raises(EmbeddingInvalid, match="frozen labels"):
        world.region(scope=scope)


def test_a_split_filter_without_folds_is_refused(world: World) -> None:
    splits = AnalyticsFilters(splits=("train",))
    plain = world.release("plain")

    for scope in (None, plain):
        with pytest.raises(EmbeddingInvalid, match="split folds.*asset search"):
            world.search(scope=scope, filters=splits)


def test_pages_concatenate_to_one_big_page_and_the_last_has_no_cursor(world: World) -> None:
    world.embed_regions()
    for search in (world.search, world.region):
        whole = search(limit=200)
        pages = []
        cursor = None
        while True:
            page = search(limit=2, cursor=cursor)
            pages.extend(page.hits)
            cursor = page.next_cursor
            if cursor is None:
                break
        assert pages == list(whole.hits) and len(pages) > 2


def test_paging_stops_at_the_depth_cap(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vector_index_service, "SIMILARITY_MAX_DEPTH", 3)

    first = world.search(limit=2)
    second = world.search(limit=2, cursor=first.next_cursor)

    assert len(first.hits) == 2 and first.next_cursor is not None
    assert _assets(second) == _assets(world.search())[2:3]
    assert second.next_cursor is None


def test_a_cursor_goes_stale_when_a_vector_or_a_label_changes(world: World) -> None:
    cursor = world.search(limit=2).next_cursor
    world.embed_regions()
    assert world.search(limit=2, cursor=cursor).hits

    with world.workspace.unit_of_work() as uow:
        uow.annotations.update(world.labels[3].model_copy(update={"label_class": CAT}))
    with pytest.raises(AnalyticsSelectionStale):
        world.search(limit=2, cursor=cursor)

    cursor = world.search(limit=2).next_cursor
    EmbeddingService(world.workspace).embed(
        world.project.id,
        [EmbeddingSubject.of_asset(world.assets[1].id)],
        MODEL.model_copy(update={"preprocessing_hash": "p2"}),
        world.provider,
    )
    assert world.search(limit=2, cursor=cursor).hits
    with world.workspace.unit_of_work() as uow:
        late = world._asset(uow, b"late")
    world.provider.vectors[late.id] = (0.0, 0.0, 0.0, 1.0)
    world.embed_assets(late)
    with pytest.raises(AnalyticsSelectionStale):
        world.search(limit=2, cursor=cursor)


def test_a_cursor_of_another_query_or_altered_is_refused(world: World) -> None:
    cursor = world.search(limit=2).next_cursor
    assert cursor is not None

    for other in (
        {"limit": 3},
        {"exclude_self": False},
        {"filters": AnalyticsFilters(classes=(CAT,))},
        {"subject": SimilaritySubject(asset_id=world.assets[1].id)},
        {"scope": world.release("v1")},
    ):
        with pytest.raises(AnalyticsTokenInvalid):
            world.search(**{"limit": 2, "cursor": cursor, **other})
    for broken in ("garbage", cursor[:-1], cursor + "x"):
        with pytest.raises(AnalyticsTokenInvalid):
            world.search(limit=2, cursor=broken)


def test_a_forged_cursor_offset_is_refused(world: World) -> None:
    document = decode_token(world.search(limit=2).next_cursor or "")
    for after in ("0", "-2", "1000", "two"):
        forged = encode_token({**document, "after": after})
        with pytest.raises(AnalyticsTokenInvalid):
            world.search(limit=2, cursor=forged)


def test_a_subject_without_a_current_vector_is_not_found(world: World) -> None:
    with pytest.raises(EmbeddingNotFound):
        world.region()
    with pytest.raises(EmbeddingNotFound):
        world.search(
            extraction=RegionExtraction(mask_outside=True),
            subject=SimilaritySubject(annotation_id=world.labels[0].id),
        )
    other = MODEL.model_copy(update={"revision": "b" * 64})
    query = SimilarityQuery(subject=SimilaritySubject(asset_id=world.assets[0].id))
    with pytest.raises(EmbeddingNotFound):
        VectorIndexService(world.workspace).search(world.project.id, query, other)


def test_a_region_search_under_another_rule_needs_a_vector_under_that_rule(world: World) -> None:
    world.embed_regions()

    with pytest.raises(EmbeddingNotFound):
        world.region(extraction=RegionExtraction(mask_outside=True))


def test_unknown_or_foreign_references_are_refused(world: World) -> None:
    service = VectorIndexService(world.workspace)
    query = SimilarityQuery(subject=SimilaritySubject(asset_id=world.assets[0].id))

    with pytest.raises(ProjectNotFound):
        service.search(uuid4(), query, MODEL)
    with pytest.raises(AssetNotFound):
        world.search(subject=SimilaritySubject(asset_id=uuid4()))
    with pytest.raises(AnnotationNotFound):
        world.search(subject=SimilaritySubject(annotation_id=uuid4()))
    with pytest.raises(DatasetNotFound):
        world.search(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=uuid4()))
    with pytest.raises(ReleaseNotFound):
        world.search(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=uuid4()))
    with pytest.raises(ReleaseNotFound):
        world.region(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.RELEASE, id=uuid4()))
    with pytest.raises(AnalyticsScopeUnsupported):
        world.search(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.VIEW, id=uuid4()))
    second = ProjectService(world.workspace).create("second")
    trunk = ProjectService(world.workspace).get_dataset(second.id)
    with pytest.raises(DatasetNotFound):
        world.search(scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=trunk.id))


def test_a_subject_of_another_project_is_not_found_rather_than_unembedded(world: World) -> None:
    second = ProjectService(world.workspace).create("second")
    SchemaService(world.workspace).create_version(
        second.id, [LabelClass(name=CAT, geometries=(GeometryType.BBOX,))]
    )
    with world.workspace.unit_of_work() as uow:
        asset = uow.assets.add(
            world.assets[0].model_copy(update={"id": uuid4(), "project_id": second.id})
        )
        label = uow.annotations.add(world._label(asset.id, CAT, 1.0))
    world.confirm(second.id, [asset.id])
    report = EmbeddingService(world.workspace).embed(
        second.id,
        [EmbeddingSubject.of_asset(asset.id), EmbeddingSubject.of_region(label.id)],
        MODEL,
        ById({asset.id: VECTORS[0], label.id: VECTORS[0]}),
        RegionExtraction(),
    )
    assert report.computed == 2

    with pytest.raises(AssetNotFound):
        world.search(subject=SimilaritySubject(asset_id=asset.id))
    with pytest.raises(AnnotationNotFound):
        world.search(subject=SimilaritySubject(annotation_id=label.id))


def test_a_subject_names_one_asset_or_one_annotation(world: World) -> None:
    for fields in (
        {},
        {"asset_id": uuid4(), "annotation_id": uuid4()},
        {"asset_id": uuid4(), "occurrence_id": uuid4()},
    ):
        with pytest.raises(EmbeddingInvalid):
            SimilaritySubject.model_validate(fields)


def test_an_occurrence_is_checked_against_the_region_s_own(world: World) -> None:
    world.embed_regions()
    framed = world.framed[0].id

    found = world.search(
        subject=SimilaritySubject(annotation_id=framed, occurrence_id=world.occurrences[0])
    )
    assert found.hits
    with pytest.raises(EmbeddingInvalid, match="not observed"):
        world.search(
            subject=SimilaritySubject(annotation_id=framed, occurrence_id=world.occurrences[1])
        )


def test_a_label_with_no_region_of_pixels_is_refused(world: World) -> None:
    with world.workspace.unit_of_work() as uow:
        tag = uow.annotations.add(
            world.labels[1].model_copy(update={"id": uuid4(), "geometry": ClassificationGeometry()})
        )

    with pytest.raises(EmbeddingInvalid, match="no region"):
        world.search(subject=SimilaritySubject(annotation_id=tag.id))


def test_a_limit_out_of_range_is_a_validation_error(world: World) -> None:
    for limit in (0, 201):
        with pytest.raises(ValidationError):
            world.search(limit=limit)


def test_searching_changes_nothing_and_answers_the_same_twice(world: World) -> None:
    world.embed_regions()
    before = world.rows()

    first = (world.search(limit=2), world.region(limit=2))
    second = (world.search(limit=2), world.region(limit=2))

    assert world.rows() == before
    assert first == second
