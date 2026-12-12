"""Embedding evidence: coverage and staleness of a dataset's stored vectors (#1844)."""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from tests.kernel.test_embedding import MODEL, REV2, Rig, _box

from visionset.kernel import DatasetNotFound
from visionset.kernel.domain import (
    EVIDENCE_CAP,
    Annotation,
    AssetNow,
    AssetProgress,
    ClassificationGeometry,
    EmbeddingEvidence,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    RegionExtraction,
    RegionNow,
    StaleReason,
    StoredEmbedding,
    TrackObservation,
    assess_embedding_evidence,
    mask_from_bitmap,
)
from visionset.kernel.services import (
    BatchService,
    DatasetService,
    EmbeddingService,
    JobService,
    ProjectService,
    QualityService,
    quality_service,
)

RULE = RegionExtraction()
OTHER = MODEL.model_copy(update={"revision": REV2})


def _held(
    key: str,
    asset_id: UUID,
    *,
    annotation_id: UUID | None = None,
    occurrence_id: UUID | None = None,
    model=MODEL,
) -> StoredEmbedding:
    return StoredEmbedding(
        key=key,
        kind=EmbeddingSubjectKind.ASSET if annotation_id is None else EmbeddingSubjectKind.REGION,
        asset_id=asset_id,
        annotation_id=annotation_id,
        occurrence_id=occurrence_id,
        model_id=model.model_id,
        revision=model.revision,
        preprocessing_hash=model.preprocessing_hash,
        dimension=4,
        content_hash="0" * 64,
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
    )


def _assess(members: list[AssetNow]) -> EmbeddingEvidence:
    return assess_embedding_evidence(subject_id="d", model=MODEL, extraction=RULE, members=members)


def _member(
    asset_id: UUID,
    held: tuple[StoredEmbedding, ...] = (),
    regions: tuple[RegionNow, ...] = (),
    asset_key: str = "asset-now",
) -> AssetNow:
    return AssetNow(asset_id=asset_id, asset_key=asset_key, regions=regions, held=held)


def test_each_stale_reason_is_derived_from_the_descriptor_alone() -> None:
    asset, kept, moved, gone = uuid4(), uuid4(), uuid4(), uuid4()
    occurrence = uuid4()
    regions = (
        RegionNow(kept, occurrence, "kept-now", eligible=True),
        RegionNow(moved, None, "moved-now", eligible=True),
    )
    held = (
        _held("other-model", asset, annotation_id=kept, model=OTHER),
        _held("reassigned", asset, annotation_id=kept, occurrence_id=uuid4()),
        _held("moved-before", asset, annotation_id=moved),
        _held("deleted", asset, annotation_id=gone),
        _held("old-content", asset),
        _held("kept-now", asset, annotation_id=kept, occurrence_id=occurrence),
    )

    evidence = _assess([_member(asset, held, regions)])

    assert {row.key: row.reason for row in evidence.stale} == {
        "other-model": StaleReason.MODEL_CHANGED,
        "reassigned": StaleReason.OCCURRENCE_CHANGED,
        "moved-before": StaleReason.REGION_CHANGED,
        "deleted": StaleReason.ANNOTATION_GONE,
        "old-content": StaleReason.CONTENT_CHANGED,
    }
    assert (evidence.vectors_stored, evidence.vectors_stale) == (6, 5)
    assert (evidence.regions_eligible, evidence.regions_current) == (2, 1)
    assert evidence.assets_current == 1


def test_a_vector_of_another_model_is_model_changed_even_with_its_subject_unchanged() -> None:
    asset = uuid4()
    evidence = _assess([_member(asset, (_held("asset-old-model", asset, model=OTHER),))])

    (row,) = evidence.stale
    assert row.reason is StaleReason.MODEL_CHANGED
    assert row.kind is EmbeddingSubjectKind.ASSET


def test_provenance_counts_every_stored_vector_by_model_sorted() -> None:
    asset = uuid4()
    later = MODEL.model_copy(update={"model_id": "a-first"})
    held = (
        _held("asset-now", asset),
        _held("x", asset, model=OTHER),
        _held("y", asset, model=OTHER),
        _held("z", asset, model=later),
    )

    evidence = _assess([_member(asset, held)])

    assert [(p.model_id, p.revision, p.vectors) for p in evidence.provenance] == [
        ("a-first", MODEL.revision, 1),
        (MODEL.model_id, MODEL.revision, 1),
        (MODEL.model_id, REV2, 2),
    ]


def test_assets_are_partitioned_into_current_stale_only_and_without() -> None:
    members = [
        _member(uuid4(), (_held("asset-now", UUID(int=1)), _held("old", UUID(int=1)))),
        _member(uuid4(), (_held("old", UUID(int=2)),)),
        _member(uuid4()),
        _member(uuid4()),
    ]

    evidence = _assess(members)

    assert (
        evidence.assets,
        evidence.assets_current,
        evidence.assets_stale_only,
        evidence.assets_without,
    ) == (4, 1, 1, 2)


def test_an_ineligible_region_with_its_current_key_stored_is_not_counted_eligible() -> None:
    asset, annotation = uuid4(), uuid4()
    evidence = _assess(
        [
            _member(
                asset,
                (_held("now", asset, annotation_id=annotation),),
                (RegionNow(annotation, None, "now", eligible=False),),
            )
        ]
    )

    assert (evidence.regions_eligible, evidence.regions_current) == (0, 0)
    assert evidence.vectors_stale == 0 and evidence.assets_current == 1


@pytest.mark.parametrize(("count", "truncated"), [(EVIDENCE_CAP, False), (EVIDENCE_CAP + 1, True)])
def test_the_stale_list_is_capped_and_says_so(count: int, truncated: bool) -> None:
    asset = uuid4()
    held = tuple(_held(f"k{n:03}", asset) for n in range(count))

    evidence = _assess([_member(asset, held)])

    assert len(evidence.stale) == EVIDENCE_CAP
    assert evidence.stale_total == evidence.vectors_stale == count
    assert evidence.truncated is truncated


def test_the_capped_list_is_the_first_by_asset_then_key_whatever_the_walk_order() -> None:
    assets = sorted(uuid4() for _ in range(9))
    members = [
        _member(asset, tuple(_held(f"k{n}", asset) for n in random.Random(i).sample(range(9), 9)))
        for i, asset in enumerate(assets)
    ]
    expected = [(asset, f"k{n}") for asset in assets for n in range(9)][:EVIDENCE_CAP]

    shuffled = members[:]
    random.Random(7).shuffle(shuffled)
    forward, backward = _assess(members), _assess(shuffled)

    assert [(row.asset_id, row.key) for row in forward.stale] == expected
    assert backward == forward
    assert forward.stale_total == 81


def test_members_without_embeddings_and_an_empty_dataset() -> None:
    asset = uuid4()
    regions = (RegionNow(uuid4(), None, "r", eligible=True),)

    bare = _assess([_member(asset, regions=regions)])
    empty = _assess([])

    assert (bare.assets, bare.assets_without, bare.vectors_stored) == (1, 1, 0)
    assert (bare.regions_eligible, bare.regions_current) == (1, 0)
    assert bare.provenance == () and bare.stale == () and not bare.truncated
    assert empty.model_dump(exclude={"subject_id", "model", "extraction", "version"}) == {
        "assets": 0,
        "assets_current": 0,
        "assets_stale_only": 0,
        "assets_without": 0,
        "regions_eligible": 0,
        "regions_current": 0,
        "vectors_stored": 0,
        "vectors_stale": 0,
        "provenance": (),
        "stale": (),
        "stale_total": 0,
        "truncated": False,
    }


class Promoted(Rig):
    """The rig's two images promoted into the dataset; the second then held ``pre_labeled``.

    The first carries a tag beside its three boxes, so it has three regions; the second one
    model-written box, on an asset nobody stands confirmed for once a new batch holds it.
    """

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        with self.workspace.unit_of_work() as uow:
            uow.annotations.add(
                Annotation(
                    asset_id=self.first.id,
                    label_class="sign",
                    schema_version=1,
                    geometry=ClassificationGeometry(),
                    provenance="human",
                )
            )
        self.model_box = self.annotate(self.second.id, "model")
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        batch = batches.create(self.project.id, "promote", [self.first.id, self.second.id])
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        jobs.start(job.id)
        for asset in (self.first.id, self.second.id):
            jobs.mark(job.id, asset, AssetProgress.ANNOTATED)
        batches.finish(batch.id)
        DatasetService(self.workspace).promote(batch.id)
        again = batches.create(self.project.id, "again", [self.second.id])
        batches.approve(again.id)
        batches.start(again.id)
        self.dataset_id = ProjectService(self.workspace).get_dataset(self.project.id).id
        self.quality = QualityService(self.workspace)

    def evidence(self, model=MODEL, extraction=RULE) -> EmbeddingEvidence:
        return self.quality.assess_embeddings(self.dataset_id, model, extraction)

    def embed_all(self) -> None:
        self.embed(
            [
                EmbeddingSubject.of_asset(self.first.id),
                EmbeddingSubject.of_asset(self.second.id),
                *(EmbeddingSubject.of_region(box.id) for box in [*self.boxes, self.loose]),
            ]
        )


@pytest.fixture()
def promoted(tmp_path: Path) -> Iterator[Promoted]:
    made = Promoted(tmp_path)
    yield made
    made.close()


def _reasons(evidence: EmbeddingEvidence) -> dict[str, StaleReason]:
    return {row.key: row.reason for row in evidence.stale}


def test_a_fresh_dataset_reports_coverage_with_nothing_stale(promoted: Promoted) -> None:
    before = promoted.evidence()
    promoted.embed_all()

    after = promoted.evidence()

    assert (before.assets, before.assets_without, before.regions_eligible) == (2, 2, 3)
    assert before.regions_current == 0 and before.vectors_stored == 0
    assert (after.assets_current, after.regions_current) == (2, 3)
    assert (after.vectors_stored, after.vectors_stale, after.stale) == (5, 0, ())
    assert [(p.model_id, p.vectors) for p in after.provenance] == [(MODEL.model_id, 5)]
    assert after.subject_id == str(promoted.dataset_id)
    assert (after.model, after.extraction) == (MODEL, RULE)


def test_a_moved_box_leaves_its_vector_stale_as_region_changed(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.boxes[0].model_copy(update={"geometry": _box(11.0)}))

    evidence = promoted.evidence()

    (row,) = evidence.stale
    assert (row.annotation_id, row.reason) == (promoted.boxes[0].id, StaleReason.REGION_CHANGED)
    assert row.occurrence_id == promoted.occurrences[0]
    assert (evidence.regions_current, evidence.assets_current) == (2, 2)


def test_a_deleted_annotation_leaves_its_vector_stale_as_annotation_gone(
    promoted: Promoted,
) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.delete(promoted.loose.id)

    evidence = promoted.evidence()

    (row,) = evidence.stale
    assert (row.annotation_id, row.reason) == (promoted.loose.id, StaleReason.ANNOTATION_GONE)
    assert (evidence.regions_eligible, evidence.regions_current) == (2, 2)


def test_an_observation_moved_to_another_occurrence_is_occurrence_changed(
    promoted: Promoted,
) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        first, second = (uow.observation_of(box.id) for box in promoted.boxes)
        assert first is not None and second is not None
        uow.track_observations.delete(first.id)
        uow.track_observations.delete(second.id)
        uow.track_observations.add(
            TrackObservation(
                track_id=first.track_id,
                occurrence_id=promoted.occurrences[1],
                annotation_id=promoted.boxes[0].id,
            )
        )

    evidence = promoted.evidence()

    assert {row.annotation_id: row.reason for row in evidence.stale} == {
        promoted.boxes[0].id: StaleReason.OCCURRENCE_CHANGED,
        promoted.boxes[1].id: StaleReason.OCCURRENCE_CHANGED,
    }


def test_another_model_makes_every_vector_model_changed(promoted: Promoted) -> None:
    promoted.embed_all()

    evidence = promoted.evidence(OTHER)

    assert set(_reasons(evidence).values()) == {StaleReason.MODEL_CHANGED}
    assert (evidence.vectors_stale, evidence.assets_stale_only, evidence.regions_current) == (
        5,
        2,
        0,
    )
    assert [p.revision for p in evidence.provenance] == [MODEL.revision]


def test_another_region_rule_makes_only_region_vectors_stale(promoted: Promoted) -> None:
    promoted.embed_all()

    evidence = promoted.evidence(extraction=RegionExtraction(context_margin=0.4))

    assert set(_reasons(evidence).values()) == {StaleReason.REGION_CHANGED}
    assert all(row.kind is EmbeddingSubjectKind.REGION for row in evidence.stale)
    assert (evidence.vectors_stale, evidence.assets_current) == (3, 2)
    assert evidence.extraction.context_margin == 0.4


def test_an_unknown_dataset_is_refused(promoted: Promoted) -> None:
    with pytest.raises(DatasetNotFound):
        promoted.quality.assess_embeddings(uuid4(), MODEL)


def test_the_read_changes_no_stored_vector_and_runs_no_model(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.boxes[1].model_copy(update={"geometry": _box(13.0)}))
    asked = len(promoted.provider.requests)

    def dump() -> tuple[dict[str, list], list[bytes]]:
        with promoted.workspace.unit_of_work() as uow:
            connection = uow._session.connection()
            tables = {
                table: connection.execute(text(f"select * from {table} order by 1")).all()
                for table in ("asset_embedding", "asset", "annotation", "track_observation")
            }
            hashes = sorted(row.content_hash for row in tables["asset_embedding"])
        blobs = []
        for content_hash in hashes:
            with promoted.workspace.blob_store.get(content_hash) as stream:
                blobs.append(stream.read())
        return tables, blobs

    before = dump()
    promoted.evidence()
    promoted.evidence(OTHER, RegionExtraction(mask_outside=True))

    assert dump() == before
    assert len(before[0]["asset_embedding"]) == 5
    assert len(promoted.provider.requests) == asked


def test_staleness_agrees_with_the_per_asset_listing(promoted: Promoted) -> None:
    promoted.embed_all()
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.update(promoted.boxes[0].model_copy(update={"geometry": _box(12.0)}))
        uow.annotations.delete(promoted.loose.id)
    rule = RegionExtraction(min_side=48)
    promoted.embed([EmbeddingSubject.of_region(promoted.boxes[1].id)], extraction=rule)
    listings = EmbeddingService(promoted.workspace)

    for model in (MODEL, OTHER):
        evidence = promoted.evidence(model, rule)
        listed = [
            item
            for asset in (promoted.first.id, promoted.second.id)
            for item in listings.listing(promoted.project.id, asset, model, rule)
        ]
        assert not evidence.truncated
        assert {row.key for row in evidence.stale} == {
            item.embedding.key for item in listed if not item.current
        }
        assert evidence.vectors_stored == len(listed)


def test_a_new_batch_holding_a_member_unconfirmed_takes_its_regions_out_of_eligibility(
    promoted: Promoted,
) -> None:
    with promoted.workspace.unit_of_work() as uow:
        held = {
            each.asset_id: each.progress
            for each in uow.progress_held(
                [promoted.second.id], progress=tuple(AssetProgress), outside_batch=UUID(int=0)
            )
        }
    assert held[promoted.second.id] is AssetProgress.PRE_LABELED

    evidence = promoted.evidence()

    assert evidence.regions_eligible == 3


def test_a_region_with_no_pixels_to_crop_is_not_eligible(promoted: Promoted) -> None:
    with promoted.workspace.unit_of_work() as uow:
        uow.annotations.add(
            Annotation(
                asset_id=promoted.first.id,
                label_class="sign",
                schema_version=1,
                geometry=mask_from_bitmap(bytes(400), height=20, width=20),
                provenance="human",
            )
        )

    assert promoted.evidence().regions_eligible == 3


def test_walking_the_members_in_chunks_gives_the_same_evidence(
    promoted: Promoted, monkeypatch: pytest.MonkeyPatch
) -> None:
    regions = [EmbeddingSubject.of_region(box.id) for box in [*promoted.boxes, promoted.loose]]
    for margin in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        promoted.embed(regions, extraction=RegionExtraction(context_margin=margin))
    promoted.embed([EmbeddingSubject.of_asset(promoted.second.id)], model=OTHER)
    whole = promoted.evidence()

    monkeypatch.setattr(quality_service, "_CHUNK", 1)
    chunked = promoted.evidence()

    assert chunked == whole
    assert (whole.stale_total, whole.truncated, len(whole.stale)) == (25, True, EVIDENCE_CAP)
    assert [(row.asset_id, row.key) for row in whole.stale] == sorted(
        (row.asset_id, row.key) for row in whole.stale
    )
    assert (whole.assets_stale_only, whole.regions_eligible) == (2, 3)
