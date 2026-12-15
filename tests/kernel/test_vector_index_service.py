"""Building, rebuilding and querying the vector index of a project's embeddings (#1770)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from tests.kernel.test_embedding import EXTRACTION, MODEL, REV2, FakeProvider, Rig, _box

from visionset.kernel import EmbeddingInvalid, ProjectNotFound
from visionset.kernel.adapters import InMemoryVectorIndex
from visionset.kernel.domain import (
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    EmbeddingVector,
    asset_embedding_key,
)
from visionset.kernel.domain.vector_index import VectorIndexSpec, index_entry
from visionset.kernel.ports import VectorIndex
from visionset.kernel.services import embedding_service, vector_index_service
from visionset.kernel.services.vector_index_service import VectorIndexService

OTHER = MODEL.model_copy(update={"revision": REV2})
REGION = EmbeddingSubjectKind.REGION


class Fixed:
    """Answers ``by_key[key]`` when it names the key, ``default`` otherwise."""

    def __init__(self, default: Sequence[float], by_key: Mapping[str, Sequence[float]] = {}):
        self.default = default
        self.by_key = by_key

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        for key in request.expected_keys():
            yield EmbeddingResult(key, EmbeddingVector.of(self.by_key.get(key, self.default)))


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    made.close()


def _service(rig: Rig) -> VectorIndexService:
    return VectorIndexService(rig.workspace)


def _embed_assets(rig: Rig, *asset_ids: UUID, provider=None, model: EmbeddingModel = MODEL) -> None:  # type: ignore[no-untyped-def]
    rig.service.embed(
        rig.project.id,
        [EmbeddingSubject.of_asset(asset_id) for asset_id in asset_ids],
        model,
        provider or rig.provider,
    )


def _embed_regions(rig: Rig, provider=None) -> None:  # type: ignore[no-untyped-def]
    rig.service.embed(
        rig.project.id,
        [EmbeddingSubject.of_region(box.id) for box in (*rig.boxes, rig.loose)],
        MODEL,
        provider or rig.provider,
        EXTRACTION,
    )


def _key(rig: Rig, asset_id: UUID, model: EmbeddingModel = MODEL) -> str:
    with rig.workspace.unit_of_work() as uow:
        asset = uow.assets.get(asset_id)
    assert asset is not None
    return asset_embedding_key(asset.content_hash, model)


def _answers(service: VectorIndexService, rig: Rig, index: VectorIndex, values, k=10):  # type: ignore[no-untyped-def]
    found = service.query(rig.project.id, index, EmbeddingVector.of(values), MODEL, k)
    return found.identity, [(hit.key, hit.score) for hit in found.hits]


def test_an_index_of_the_current_asset_vectors_answers_their_nearest(rig: Rig) -> None:
    near, far = [1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]
    first, second = _key(rig, rig.first.id), _key(rig, rig.second.id)
    _embed_assets(rig, rig.first.id, rig.second.id, provider=Fixed(far, {first: near}))
    service = _service(rig)

    index = service.build(rig.project.id, MODEL)
    result = service.query(rig.project.id, index, EmbeddingVector.of([0.9, 0.1, 0, 0]), MODEL, 1)

    assert (len(index), index.dimension) == (2, 4)
    assert [entry.key for entry in index.entries()] == sorted([first, second])
    assert result.identity == index.identity
    assert (result.size, result.considered, result.stale) == (2, 2, 0)
    (hit,) = result.hits
    assert (hit.key, hit.asset_id, hit.annotation_id, hit.occurrence_id) == (
        first,
        rig.first.id,
        None,
        None,
    )
    assert hit.score == pytest.approx(0.9 / (0.82**0.5), abs=1e-7)


def test_a_rebuild_from_the_same_store_is_the_same_index_with_the_same_answers(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    _embed_regions(rig)

    for kind in EmbeddingSubjectKind:
        one = _service(rig).build(rig.project.id, MODEL, kind)
        two = VectorIndexService(rig.workspace).build(rig.project.id, MODEL, kind)

        assert one.identity == two.identity and len(one) == len(two) > 0
        assert [(e.key, e.values) for e in one.entries()] == [
            (e.key, e.values) for e in two.entries()
        ]
        query = [0.3, 0.1, 0.7, 0.2]
        assert _answers(_service(rig), rig, one, query) == _answers(_service(rig), rig, two, query)


def test_vectors_of_another_model_are_stale_here_and_stay_stored(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    _embed_assets(rig, rig.first.id, model=OTHER)

    index = _service(rig).build(rig.project.id, MODEL)
    other = _service(rig).build(rig.project.id, OTHER)

    assert {e.key for e in index.entries()} == {_key(rig, rig.first.id), _key(rig, rig.second.id)}
    assert {e.key for e in other.entries()} == {_key(rig, rig.first.id, OTHER)}
    assert len(rig.service.list(rig.project.id, rig.first.id)) == 2


def test_a_region_that_moved_is_left_out_of_a_build_and_out_of_an_older_index(rig: Rig) -> None:
    _embed_regions(rig)
    service = _service(rig)
    before = service.build(rig.project.id, MODEL, REGION, EXTRACTION)
    moved = rig.boxes[0]
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(moved.model_copy(update={"geometry": _box(9.0)}))

    after = service.build(rig.project.id, MODEL, REGION, EXTRACTION)
    found = service.query(
        rig.project.id, before, EmbeddingVector.of([1.0, 1.0, 1.0, 1.0]), MODEL, 10
    )

    assert len(before) == 3 and len(after) == 2
    assert moved.id not in {e.annotation_id for e in after.entries()}
    assert moved.id not in {hit.annotation_id for hit in found.hits}
    assert (found.size, found.considered, found.stale, len(found.hits)) == (3, 2, 1, 2)
    assert len(rig.service.list(rig.project.id, rig.first.id)) == 3


def test_a_region_index_under_another_extraction_rule_holds_nothing(rig: Rig) -> None:
    _embed_regions(rig)

    index = _service(rig).build(
        rig.project.id, MODEL, REGION, EXTRACTION.model_copy(update={"context_margin": 0.4})
    )

    assert len(index) == 0


def test_a_deleted_asset_is_never_returned_and_a_rebuild_drops_it(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL)
    with rig.workspace.unit_of_work() as uow:
        assert uow.assets.delete(rig.second.id)

    found = service.query(rig.project.id, index, EmbeddingVector.of([1.0, 1.0, 1.0, 1.0]), MODEL, 5)
    rebuilt = service.rebuild(rig.project.id, index)

    assert [hit.asset_id for hit in found.hits] == [rig.first.id] and found.stale == 1
    assert rebuilt.identity == service.build(rig.project.id, MODEL).identity
    assert [e.asset_id for e in rebuilt.entries()] == [rig.first.id]


def test_an_asset_deleted_and_its_bytes_ingested_again_is_held_under_the_new_asset(
    rig: Rig,
) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    service = _service(rig)
    old = service.build(rig.project.id, MODEL)
    gone, key = rig.second.id, _key(rig, rig.second.id)
    with rig.workspace.unit_of_work() as uow:
        assert uow.assets.delete(gone)
        again = rig._asset(uow, b"second")
    _embed_assets(rig, again.id)
    assert again.id != gone and _key(rig, again.id) == key
    query = EmbeddingVector.of([1.0, 1.0, 1.0, 1.0])

    before = service.query(rig.project.id, old, query, MODEL, 5)
    rebuilt = service.rebuild(rig.project.id, old)
    full = service.build(rig.project.id, MODEL)
    found = service.query(rig.project.id, rebuilt, query, MODEL, 5)
    only = service.query(rig.project.id, rebuilt, query, MODEL, 5, members={again.id})

    assert gone not in {hit.asset_id for hit in before.hits} and before.stale == 1
    assert rebuilt.identity == full.identity != old.identity
    assert [(e.key, e.asset_id) for e in rebuilt.entries()] == [
        (e.key, e.asset_id) for e in full.entries()
    ]
    assert found == service.query(rig.project.id, full, query, MODEL, 5)
    assert gone not in {hit.asset_id for hit in found.hits} and found.stale == 0
    assert {hit.asset_id for hit in found.hits} == {rig.first.id, again.id}
    assert [hit.asset_id for hit in only.hits] == [again.id]


def test_current_vectors_of_two_dimensions_are_refused(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id)
    _embed_assets(rig, rig.second.id, provider=FakeProvider(dimension=6))

    with pytest.raises(EmbeddingInvalid, match="one dimension; got 4, 6"):
        _service(rig).build(rig.project.id, MODEL)


def test_a_rebuild_adding_a_vector_of_another_dimension_is_refused(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL)
    _embed_assets(rig, rig.second.id, provider=FakeProvider(dimension=6))

    with pytest.raises(EmbeddingInvalid, match="one dimension"):
        service.rebuild(rig.project.id, index)


def test_a_current_zero_vector_is_refused_rather_than_left_out(rig: Rig) -> None:
    zero = _key(rig, rig.second.id)
    _embed_assets(rig, rig.first.id, rig.second.id, provider=Fixed([1, 0, 0, 0], {zero: [0] * 4}))

    with pytest.raises(EmbeddingInvalid, match=f"{zero} of asset {rig.second.id} is all zero"):
        _service(rig).build(rig.project.id, MODEL)


def test_an_entry_of_another_model_is_refused_by_the_index(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id)
    _embed_assets(rig, rig.second.id, model=OTHER)
    index = _service(rig).build(rig.project.id, MODEL)
    (row,) = rig.service.list(rig.project.id, rig.second.id)

    with pytest.raises(EmbeddingInvalid, match="one model"):
        index.updated([index_entry(index.spec, row, EmbeddingVector.of([1, 0, 0, 0]))], ())
    with pytest.raises(EmbeddingInvalid, match="holds model"):
        _service(rig).query(rig.project.id, index, EmbeddingVector.of([1, 0, 0, 0]), OTHER, 1)


def test_a_query_of_another_dimension_or_a_zero_query_is_refused(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL)

    with pytest.raises(EmbeddingInvalid, match="dimension 3"):
        service.query(rig.project.id, index, EmbeddingVector.of([1, 0, 0]), MODEL, 1)
    with pytest.raises(EmbeddingInvalid, match="zero query"):
        service.query(rig.project.id, index, EmbeddingVector.of([0, 0, 0, 0]), MODEL, 1)
    with pytest.raises(EmbeddingInvalid, match="at least one neighbour"):
        service.query(rig.project.id, index, EmbeddingVector.of([1, 0, 0, 0]), MODEL, 0)


def test_a_project_with_no_vectors_is_an_empty_index_that_answers_nothing(rig: Rig) -> None:
    service = _service(rig)

    index = service.build(rig.project.id, MODEL)
    found = service.query(rig.project.id, index, EmbeddingVector.of([1.0, 2.0]), MODEL, 3)

    assert (len(index), index.dimension, found.hits, found.considered) == (0, None, (), 0)
    assert index.identity == service.build(rig.project.id, MODEL).identity


def test_identical_vectors_tie_by_asset_then_annotation_then_occurrence(rig: Rig) -> None:
    same = Fixed([0.25, 0.5, 0.75, 1.0])
    _embed_assets(rig, rig.first.id, rig.second.id, provider=same)
    _embed_regions(rig, provider=same)
    service = _service(rig)
    assets = service.build(rig.project.id, MODEL)
    regions = service.build(rig.project.id, MODEL, REGION, EXTRACTION)

    by_asset = service.query(rig.project.id, assets, EmbeddingVector.of([1, 2, 3, 4]), MODEL, 2)
    by_region = service.query(rig.project.id, regions, EmbeddingVector.of([1, 2, 3, 4]), MODEL, 3)

    first_asset = min((rig.first.id, rig.second.id), key=lambda one: one.int)
    assert [hit.asset_id for hit in by_asset.hits][0] == first_asset
    assert len({hit.score for hit in by_asset.hits}) == 1
    expected = sorted(
        (rig.boxes[0], rig.boxes[1], rig.loose), key=lambda box: str(box.id)
    )  # one asset: annotation ids alone decide
    assert [hit.annotation_id for hit in by_region.hits] == [box.id for box in expected]
    assert {hit.occurrence_id for hit in by_region.hits} == {*rig.occurrences, None}
    assert len({hit.score for hit in by_region.hits}) == 1


def test_an_incremental_rebuild_equals_a_full_build_and_reads_only_new_blobs(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    _embed_regions(rig)
    service = _service(rig)
    old = service.build(rig.project.id, MODEL, REGION, EXTRACTION)
    with rig.workspace.unit_of_work() as uow:
        uow.annotations.update(rig.boxes[0].model_copy(update={"geometry": _box(7.0)}))
        uow.annotations.delete(rig.loose.id)
        added = uow.annotations.add(Rig._annotation(rig.second.id, 3.0))
    rig.confirm(rig.second.id)
    rig.service.embed(
        rig.project.id,
        [EmbeddingSubject.of_region(rig.boxes[0].id), EmbeddingSubject.of_region(added.id)],
        MODEL,
        rig.provider,
        EXTRACTION,
    )
    reads: list[str] = []
    real = embedding_service.read_stored

    def counted(blobs, descriptor):  # type: ignore[no-untyped-def]
        reads.append(descriptor.key)
        return real(blobs, descriptor)

    monkeypatch.setattr(vector_index_service, "read_stored", counted)
    rebuilt = service.rebuild(rig.project.id, old)
    rebuild_reads = list(reads)
    full = service.build(rig.project.id, MODEL, REGION, EXTRACTION)

    assert rebuilt.identity == full.identity != old.identity
    assert [(e.key, e.content_hash, e.values, e.norm) for e in rebuilt.entries()] == [
        (e.key, e.content_hash, e.values, e.norm) for e in full.entries()
    ]
    held_before = {e.key for e in old.entries()}
    assert sorted(rebuild_reads) == sorted(
        e.key for e in full.entries() if e.key not in held_before
    )
    assert len(rebuild_reads) == 2 and len(full) == 3
    for query in ([1.0, 0.0, 0.0, 0.0], [0.2, 0.9, 0.4, 0.1]):
        assert _answers(service, rig, rebuilt, query) == _answers(service, rig, full, query)


def test_a_rebuild_with_nothing_changed_reads_no_blob_and_keeps_the_identity(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL)
    monkeypatch.setattr(vector_index_service, "read_stored", None)

    assert service.rebuild(rig.project.id, index).identity == index.identity


def test_members_keep_only_the_named_assets(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL)
    query = EmbeddingVector.of([1.0, 1.0, 1.0, 1.0])

    only = service.query(rig.project.id, index, query, MODEL, 5, members={rig.second.id})
    none = service.query(rig.project.id, index, query, MODEL, 5, members=())

    assert [hit.asset_id for hit in only.hits] == [rig.second.id] and only.considered == 1
    assert none.hits == () and none.considered == 0


def test_a_k_past_the_size_returns_every_current_entry(rig: Rig) -> None:
    _embed_regions(rig)
    service = _service(rig)
    index = service.build(rig.project.id, MODEL, REGION, EXTRACTION)

    found = service.query(rig.project.id, index, EmbeddingVector.of([1, 1, 1, 1]), MODEL, 1000)

    assert len(found.hits) == 3
    assert [hit.score for hit in found.hits] == sorted((h.score for h in found.hits), reverse=True)


def test_building_and_querying_change_nothing_stored(rig: Rig) -> None:
    _embed_assets(rig, rig.first.id, rig.second.id)
    _embed_regions(rig)
    before = rig.labels(), rig.service.list(rig.project.id, rig.first.id)
    service = _service(rig)

    index = service.build(rig.project.id, MODEL, REGION, EXTRACTION)
    service.query(rig.project.id, index, EmbeddingVector.of([1, 0, 0, 0]), MODEL, 2)
    service.rebuild(rig.project.id, index)

    assert (rig.labels(), rig.service.list(rig.project.id, rig.first.id)) == before


def test_an_unknown_project_is_refused(rig: Rig) -> None:
    with pytest.raises(ProjectNotFound):
        _service(rig).build(uuid4(), MODEL)


def test_the_in_memory_index_is_the_port_and_builds_from_its_spec() -> None:
    index = InMemoryVectorIndex.build(VectorIndexSpec.of(MODEL, EmbeddingSubjectKind.ASSET), [])

    assert isinstance(index, VectorIndex)
    assert index.updated([], {"absent"}).identity == index.identity
