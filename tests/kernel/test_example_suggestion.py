"""ExampleSuggestionService: candidates re-ranked by a class's reviewed examples (#1749)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from io import BytesIO
from pathlib import Path

import pytest
from tests.kernel.test_example_bank import MODEL, Rig, _box

from visionset.kernel import (
    ExampleBankNotEmbedded,
    ExampleBankStale,
    ExampleModelMismatch,
    ProposalMismatch,
    SuggestionCandidatesExceeded,
)
from visionset.kernel.domain import (
    MAXIMUM_SUGGESTION_CANDIDATES,
    SUGGESTION_AGGREGATION,
    Asset,
    AssetProgress,
    BboxGeometry,
    ConnectionType,
    EmbeddingModel,
    EmbeddingRequest,
    EmbeddingResult,
    EmbeddingSubject,
    EmbeddingVector,
    ModelCapability,
    PolygonGeometry,
    ProposalOrigin,
    RegionExtraction,
    example_bank_revision,
    proposal_id,
    region_crop,
)
from visionset.kernel.errors import EmbeddingInvalid, EmbeddingNotFound, WorkspaceCorrupt
from visionset.kernel.services import (
    BatchService,
    EmbeddingService,
    ExampleSuggestionService,
    InferenceConnectionService,
    JobService,
    ProposalService,
)

EXTRACTION = RegionExtraction(context_margin=0.0, min_side=1, square=False)

AXIS_X = (1.0, 0.0, 0.0)
AXIS_Y = (0.0, 1.0, 0.0)
AXIS_Z = (0.0, 0.0, 1.0)
DIAGONAL = (1.0, 1.0, 0.0)


class Scripted:
    """An embedder whose vector is a function of the region's left edge, every request recorded."""

    def __init__(self, table: dict[int, tuple[float, ...]]) -> None:
        self.table = table
        self.requests: list[EmbeddingRequest] = []

    def embed(self, request: EmbeddingRequest) -> Iterator[EmbeddingResult]:
        self.requests.append(request)
        regions = {region.key: region for target in request.assets for region in target.regions}
        for key in request.expected_keys():
            yield EmbeddingResult(
                key,
                EmbeddingVector.of(self.table[round(regions[key].geometry.x)]),  # type: ignore[union-attr]
            )


class Suggest(Rig):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        self.suggestions = ExampleSuggestionService(self.workspace)
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        with self.workspace.unit_of_work() as uow:
            self.target = uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=self.workspace.blob_store.put(BytesIO(b"target")),
                    uri="/tmp/target.png",
                    width=40,
                    height=40,
                )
            )
        batch = batches.create(self.project.id, "target", [self.target.id])
        batches.approve(batch.id)
        batches.start(batch.id)
        self.job_id = batches.jobs(batch.id)[0].id
        jobs.start(self.job_id)
        connection = InferenceConnectionService(self.workspace).create(
            "detector",
            connection_type=ConnectionType.HTTP,
            model_id="acme/detector",
            model_revision="abc123",
            endpoint_url="http://localhost:9",
        )
        self.origin = ProposalOrigin(
            job_id=self.job_id,
            asset_id=self.target.id,
            content_hash=self.target.content_hash,
            schema_version=1,
            connection_id=connection.id,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            model_ref="acme/detector@abc123",
            prompt=ModelCapability.CLASS_LIST,
            runtime=connection.recorded_runtime,
        )

    def banked(self, embedder: Scripted, *, negatives: tuple = (), label_class: str = "sign"):
        first = self.label(0, label_class, _box(1.0))
        second = self.label(1, label_class, _box(3.0))
        EmbeddingService(self.workspace).embed(
            self.project.id,
            [EmbeddingSubject.of_region(one.id) for one in (first, second)],
            MODEL,
            embedder,
            EXTRACTION,
        )
        self.positives = (first, second)
        return self.service.add(
            self.project.id,
            1,
            label_class,
            positives=[self.ref(0, first), self.ref(1, second)],
            negatives=list(negatives),
            embedding_model=MODEL,
            extraction=EXTRACTION,
        )

    def suggest(self, bank, candidates, embedder, *, min_score=0.0, **kwargs):
        return self.suggestions.suggest(
            kwargs.pop("origin", self.origin),
            bank,
            candidates,
            min_score=min_score,
            model=kwargs.pop("model", MODEL),
            provider=embedder,
            extraction=kwargs.pop("extraction", EXTRACTION),
        )

    def counts(self) -> tuple:
        with closing(sqlite3.connect(self.root / "visionset.db")) as db:
            tables = [
                row[0] for row in db.execute("select name from sqlite_master where type='table'")
            ]
            rows = {
                name: db.execute(f'select count(*) from "{name}"').fetchone()[0] for name in tables
            }
            dump = {
                name: sorted(map(repr, db.execute(f'select * from "{name}"'))) for name in tables
            }
        blobs = sorted(
            str(path.relative_to(self.root)) for path in (self.root / "blobs").rglob("*")
        )
        return rows, dump, blobs

    def origin_on(self, asset: Asset) -> ProposalOrigin:
        return ProposalOrigin.model_validate(
            self.origin.model_dump() | {"asset_id": asset.id, "content_hash": asset.content_hash}
        )


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[Suggest]:
    made = Suggest(tmp_path)
    yield made
    made.workspace.close()


def _embedder(**extra: tuple[float, ...]) -> Scripted:
    table = {1: AXIS_X, 3: AXIS_Y, 5: AXIS_X, 6: DIAGONAL, 7: AXIS_Z, 8: AXIS_Y, 20: DIAGONAL}
    return Scripted(table | {int(name[1:]): value for name, value in extra.items()})


def test_candidates_are_ranked_by_similarity_to_the_nearest_positive(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)

    result = rig.suggest(
        bank, [_box(7.0), _box(6.0), _box(8.0), _box(5.0)], embedder, min_score=0.5
    )

    assert [one.geometry.x for one in result.proposals] == [5.0, 8.0, 6.0]
    scores = [one.confidence for one in result.proposals]
    assert scores == pytest.approx([1.0, 1.0, 0.707107], abs=1e-6)
    first, second, third = result.suggestions
    first_positive, second_positive = rig.positives
    assert first.evidence.positive_annotation_id == first_positive.id
    assert second.evidence.positive_annotation_id == second_positive.id
    assert third.evidence.positive_annotation_id == first_positive.id
    assert third.evidence.positive_similarity == pytest.approx(0.707107, abs=1e-6)
    assert third.evidence.negative_similarity is None
    assert first.evidence.proposal_id == first.proposal.id
    assert {one.proposal.label_class for one in result.suggestions} == {"sign"}


def test_the_record_names_how_the_score_was_made(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)

    result = rig.suggest(bank, [_box(5.0), _box(7.0)], embedder, min_score=0.5)

    assert result.aggregation == SUGGESTION_AGGREGATION
    assert result.min_score == 0.5
    assert result.bank_revision == bank.revision
    assert result.model == MODEL
    assert result.extraction_hash == EXTRACTION.canonical_hash()
    counts = result.counts
    assert (counts.candidates, counts.embedded, counts.below_min_score, counts.kept) == (2, 2, 1, 1)
    assert counts.positives_compared == 2


def test_equal_scores_rank_by_where_the_region_sits_whatever_the_input_order(
    rig: Suggest,
) -> None:
    embedder = _embedder(x9=AXIS_X, x4=AXIS_X)
    bank = rig.banked(embedder)

    forward = rig.suggest(bank, [_box(9.0), _box(5.0), _box(4.0)], embedder)
    backward = rig.suggest(bank, [_box(4.0), _box(5.0), _box(9.0)], embedder)

    assert [one.geometry.x for one in forward.proposals] == [4.0, 5.0, 9.0]
    assert forward.proposals == backward.proposals


def test_a_candidate_below_min_score_is_dropped_and_counted(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    candidates = [_box(5.0), _box(6.0), _box(7.0)]

    everything = rig.suggest(bank, candidates, embedder, min_score=0.0)
    strict = rig.suggest(bank, candidates, embedder, min_score=1.0)
    exact = rig.suggest(bank, candidates, embedder, min_score=0.707107)

    assert (everything.counts.kept, everything.counts.below_min_score) == (3, 0)
    assert [one.geometry.x for one in strict.proposals] == [5.0]
    assert strict.counts.below_min_score == 2
    assert [one.geometry.x for one in exact.proposals] == [5.0, 6.0]
    assert exact.counts.below_min_score == 1


@pytest.mark.parametrize("bad", [-0.1, 1.1, float("nan")])
def test_min_score_must_be_a_number_from_zero_to_one(rig: Suggest, bad: float) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)

    with pytest.raises(EmbeddingInvalid):
        rig.suggest(bank, [_box(5.0)], embedder, min_score=bad)


def test_a_negative_nearer_than_every_positive_lowers_the_score(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(
        embedder,
        negatives=(rig.negative(2, _box(20.0)), rig.negative(2)),
    )

    result = rig.suggest(bank, [_box(6.0), _box(5.0)], embedder)

    by_x = {one.proposal.geometry.x: one for one in result.suggestions}
    assert by_x[6.0].proposal.confidence == pytest.approx(0.414214, abs=1e-6)
    assert by_x[6.0].evidence.negative_similarity == pytest.approx(1.0, abs=1e-6)
    assert by_x[5.0].proposal.confidence == pytest.approx(1.0, abs=1e-6)
    assert by_x[5.0].evidence.negative_similarity == pytest.approx(0.707107, abs=1e-6)
    assert [one.proposal.geometry.x for one in result.suggestions] == [5.0, 6.0]
    assert (result.counts.negatives_compared, result.counts.negatives_without_region) == (1, 1)


def test_candidates_the_class_cannot_take_are_discarded_and_counted(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    polygon = PolygonGeometry(points=[(1.0, 1.0), (5.0, 1.0), (3.0, 4.0)])

    result = rig.suggest(bank, [_box(5.0), _box(5.0), polygon, _box(100.0), _box(6.0)], embedder)

    counts = result.counts
    assert (counts.candidates, counts.duplicate, counts.shape_not_admitted) == (5, 1, 1)
    assert (counts.out_of_bounds, counts.embedded) == (1, 2)
    assert sorted(one.geometry.x for one in result.proposals) == [5.0, 6.0]
    asked = {
        region.geometry.x
        for request in embedder.requests[1:]
        for target in request.assets
        for region in target.regions
    }
    assert asked == {5.0, 6.0}


def test_more_candidates_than_the_limit_are_refused_before_anything_is_embedded(
    rig: Suggest,
) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    asked = len(embedder.requests)

    with pytest.raises(SuggestionCandidatesExceeded):
        rig.suggest(
            bank,
            [_box(float(at % 30), 1.0) for at in range(MAXIMUM_SUGGESTION_CANDIDATES + 1)],
            embedder,
        )

    assert len(embedder.requests) == asked


def test_exactly_the_limit_is_scored(rig: Suggest) -> None:
    embedder = _embedder()
    embedder.table.update(dict.fromkeys(range(40), AXIS_X))
    bank = rig.banked(embedder)
    candidates = [
        BboxGeometry(x=float(at % 30), y=float(at // 30), width=1.0, height=1.0)
        for at in range(100)
    ]

    result = rig.suggest(bank, candidates, embedder)

    assert (result.counts.candidates, result.counts.kept) == (100, 100)


def test_no_candidates_is_an_empty_answer_and_asks_the_model_nothing(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    asked = len(embedder.requests)

    result = rig.suggest(bank, [], embedder)

    assert result.suggestions == ()
    assert (result.counts.candidates, result.counts.kept) == (0, 0)
    assert len(embedder.requests) == asked


def test_another_class_bank_scores_only_against_its_own_positives(rig: Suggest) -> None:
    embedder = _embedder()
    sign = rig.banked(embedder)
    tree_example = rig.label(2, "tree", _box(3.0))
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(tree_example.id)], MODEL, embedder, EXTRACTION
    )
    tree = rig.service.add(
        rig.project.id,
        1,
        "tree",
        positives=[rig.ref(2, tree_example)],
        embedding_model=MODEL,
        extraction=EXTRACTION,
    )

    as_sign = rig.suggest(sign, [_box(5.0)], embedder)
    as_tree = rig.suggest(tree, [_box(5.0)], embedder)

    assert as_sign.proposals[0].confidence == pytest.approx(1.0)
    assert as_tree.proposals[0].confidence == pytest.approx(0.0, abs=1e-6)
    assert as_tree.proposals[0].label_class == "tree"
    assert as_tree.suggestions[0].evidence.positive_annotation_id == tree_example.id
    assert as_tree.bank_revision == tree.revision != sign.revision


def test_an_origin_of_another_schema_version_is_refused(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    other = ProposalOrigin.model_validate(rig.origin.model_dump() | {"schema_version": 2})

    with pytest.raises(ProposalMismatch):
        rig.suggest(bank, [_box(5.0)], embedder, origin=other)


@pytest.mark.parametrize(
    "model",
    [
        EmbeddingModel(model_id="vit-b", revision="b" * 40, preprocessing_hash="p1"),
        EmbeddingModel(model_id="vit-b", revision="a" * 40, preprocessing_hash="p2"),
        EmbeddingModel(model_id="vit-l", revision="a" * 40, preprocessing_hash="p1"),
    ],
)
def test_a_model_that_did_not_make_the_banks_vectors_is_refused_and_nothing_is_embedded(
    rig: Suggest, model: EmbeddingModel
) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    before, asked = rig.counts(), len(embedder.requests)

    with pytest.raises(ExampleModelMismatch):
        rig.suggest(bank, [_box(5.0)], embedder, model=model)

    assert len(embedder.requests) == asked
    assert rig.counts() == before


def test_another_region_rule_than_the_banks_is_refused(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    asked = len(embedder.requests)

    with pytest.raises(ExampleModelMismatch):
        rig.suggest(bank, [_box(5.0)], embedder, extraction=RegionExtraction())

    assert len(embedder.requests) == asked


def test_a_bank_with_no_embedded_positive_has_nothing_to_compare(rig: Suggest) -> None:
    embedder = _embedder()
    plain = rig.label(0)
    bank = rig.service.add(rig.project.id, 1, "sign", positives=[rig.ref(0, plain)])
    empty = rig.service.bank(rig.project.id, 1, "tree")

    with pytest.raises(ExampleBankNotEmbedded):
        rig.suggest(bank, [_box(5.0)], embedder)
    with pytest.raises(ExampleBankNotEmbedded):
        rig.suggest(empty, [_box(5.0)], embedder)

    assert embedder.requests == []


def test_a_stale_bank_is_refused(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    with rig.workspace.unit_of_work() as uow:
        label = uow.annotations.get(rig.positives[0].id)
        uow.annotations.update(label.model_copy(update={"geometry": _box(9.0)}))

    with pytest.raises(ExampleBankStale):
        rig.suggest(bank, [_box(5.0)], embedder)


def test_a_snapshot_that_is_no_longer_the_bank_is_refused(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    extra = rig.label(2, "sign", _box(5.0))
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(extra.id)], MODEL, embedder, EXTRACTION
    )
    rig.service.add(
        rig.project.id,
        1,
        "sign",
        positives=[rig.ref(2, extra)],
        embedding_model=MODEL,
        extraction=EXTRACTION,
    )

    with pytest.raises(ExampleBankStale):
        rig.suggest(bank, [_box(5.0)], embedder)


def test_a_suggestion_writes_nothing(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder, negatives=(rig.negative(2, _box(20.0)),))
    before = rig.counts()

    result = rig.suggest(bank, [_box(5.0), _box(6.0)], embedder)

    assert len(result.suggestions) == 2
    assert rig.counts() == before
    assert rig.service.snapshot(rig.project.id, 1, "sign") == bank


def test_each_candidate_is_embedded_with_the_banks_rule_and_model(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder, negatives=(rig.negative(2, _box(20.0)),))
    asked = len(embedder.requests)
    candidates = [_box(5.0), _box(6.0)]

    rig.suggest(bank, candidates, embedder)

    (request,) = embedder.requests[asked:]
    assert request.model == MODEL
    regions = {
        asset.asset_id: [(region.geometry, region.crop) for region in asset.regions]
        for asset in request.assets
    }
    assert regions[rig.target.id] == [
        (one, region_crop(one, width=40, height=40, extraction=EXTRACTION)) for one in candidates
    ]
    negative = _box(20.0)
    assert regions[rig.assets[2].id] == [
        (negative, region_crop(negative, width=40, height=40, extraction=EXTRACTION))
    ]
    assert all(asset.asset_key is None for asset in request.assets)


def test_a_suggested_proposal_is_accepted_through_the_existing_acceptance(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    result = rig.suggest(bank, [_box(5.0), _box(7.0)], embedder, min_score=0.5)
    proposals = result.proposals
    service = ProposalService(rig.workspace)

    first = service.accept(rig.job_id, rig.origin, proposals)
    again = service.accept(rig.job_id, rig.origin, proposals)

    (stored,) = first.written
    assert (stored.id, stored.label_class, stored.provenance) == (proposals[0].id, "sign", "model")
    assert stored.confidence == pytest.approx(1.0)
    assert (again.written, again.already_accepted) == ((), 1)
    assert JobService(rig.workspace).get(rig.job_id).progress[rig.target.id] is (
        AssetProgress.PRE_LABELED
    )


@pytest.mark.parametrize(
    "floors",
    [
        {"minimum_confidence": 0.8},
        {"minimum_confidence": 0.35},
        {"minimum_confidence": 0.1, "class_minimum_confidence": {"sign": 0.8}},
    ],
)
def test_a_suggestion_is_held_to_its_own_floor_and_not_the_detectors(
    rig: Suggest, floors: dict
) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    origin = ProposalOrigin.model_validate(rig.origin.model_dump() | floors)
    result = rig.suggest(bank, [_box(6.0)], embedder, min_score=0.5, origin=origin)

    (stored,) = ProposalService(rig.workspace).accept(rig.job_id, origin, result.proposals).written

    (read,) = _labels(rig)
    assert read == stored
    assert read.confidence == pytest.approx(0.707107, abs=1e-6)
    assert read.inference.minimum_confidence == 0.5
    assert read.derivation.algorithm == SUGGESTION_AGGREGATION
    assert read.derivation.parameters == {"min_score": 0.5}


def test_a_suggestion_cannot_pass_as_the_detectors_score_or_move_its_floor(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    (proposal,) = rig.suggest(bank, [_box(6.0)], embedder, min_score=0.5).proposals
    moved = proposal.scoring.model_copy(update={"min_score": 0.1})
    below = proposal.scoring.model_copy(update={"min_score": 0.9})
    content = {name: getattr(proposal, name) for name in ("label_class", "confidence", "geometry")}
    edited = [
        proposal.model_copy(update={"scoring": None}),
        proposal.model_copy(update={"scoring": moved}),
        proposal.model_copy(
            update={"scoring": below, "id": proposal_id(rig.origin, **content, scoring=below)}
        ),
    ]

    for one in edited:
        with pytest.raises(ProposalMismatch):
            ProposalService(rig.workspace).accept(rig.job_id, rig.origin, [one])
    assert _labels(rig) == []


def test_a_forged_bank_carrying_the_real_revision_is_refused(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    dropped = bank.model_copy(update={"positives": bank.positives[:1]})
    swapped = bank.model_copy(
        update={
            "positives": (
                bank.positives[0].model_copy(update={"asset_content_hash": "0" * 64}),
                bank.positives[1],
            )
        }
    )
    reissued = dropped.model_copy(
        update={
            "revision": example_bank_revision(
                bank.project_id, 1, "sign", dropped.positives, dropped.negatives
            )
        }
    )
    asked = len(embedder.requests)

    for forged in (dropped, swapped, reissued):
        with pytest.raises(ExampleBankStale):
            rig.suggest(forged, [_box(5.0)], embedder)

    assert len(embedder.requests) == asked


def test_an_asset_is_never_scored_against_its_own_examples(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder, negatives=(rig.negative(0, _box(20.0)),))

    result = rig.suggest(bank, [_box(1.0)], embedder, origin=rig.origin_on(rig.assets[0]))

    (only,) = result.suggestions
    assert only.proposal.confidence == pytest.approx(0.0, abs=1e-6)
    assert only.evidence.positive_annotation_id == rig.positives[1].id
    assert result.counts.entries_excluded_same_asset == 2
    assert result.counts.positives_compared == 1
    assert (result.counts.negatives_compared, result.counts.negatives_without_region) == (0, 0)


def test_a_bank_whose_every_positive_is_on_the_asset_has_nothing_to_compare(rig: Suggest) -> None:
    embedder = _embedder()
    only = rig.label(0, "sign", _box(1.0))
    EmbeddingService(rig.workspace).embed(
        rig.project.id, [EmbeddingSubject.of_region(only.id)], MODEL, embedder, EXTRACTION
    )
    bank = rig.service.add(
        rig.project.id,
        1,
        "sign",
        positives=[rig.ref(0, only)],
        embedding_model=MODEL,
        extraction=EXTRACTION,
    )
    asked = len(embedder.requests)

    with pytest.raises(ExampleBankNotEmbedded):
        rig.suggest(bank, [_box(1.0)], embedder, origin=rig.origin_on(rig.assets[0]))

    assert len(embedder.requests) == asked


def test_positives_without_an_embedding_are_skipped_and_counted(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    plain = rig.label(2, "sign", _box(9.0))
    bank = rig.service.add(rig.project.id, 1, "sign", positives=[rig.ref(2, plain)])

    result = rig.suggest(bank, [_box(5.0)], embedder)

    assert (result.counts.positives_compared, result.counts.positives_without_embedding) == (2, 1)


def test_a_region_with_no_pixels_is_discarded_and_counted(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    with rig.workspace.unit_of_work() as uow:
        unsized = uow.assets.add(
            Asset(
                project_id=rig.project.id,
                content_hash=rig.workspace.blob_store.put(BytesIO(b"unsized")),
                uri="/tmp/unsized.png",
            )
        )
    asked = len(embedder.requests)

    result = rig.suggest(bank, [_box(5.0)], embedder, origin=rig.origin_on(unsized))

    assert (result.counts.no_pixels, result.counts.embedded, result.suggestions) == (1, 0, ())
    assert len(embedder.requests) == asked


def test_a_vector_of_another_dimension_than_the_banks_is_a_model_mismatch(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    embedder.table[9] = (1.0, 0.0)

    with pytest.raises(ExampleModelMismatch):
        rig.suggest(bank, [_box(9.0)], embedder)


def test_a_positive_whose_vector_is_gone_is_refused_by_name(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    with closing(sqlite3.connect(rig.root / "visionset.db")) as db, db:
        db.execute("delete from asset_embedding where key = ?", (bank.positives[0].embedding.key,))

    with pytest.raises(EmbeddingNotFound):
        rig.suggest(bank, [_box(5.0)], embedder)


def test_a_positive_whose_blob_is_gone_is_corrupt(rig: Suggest) -> None:
    embedder = _embedder()
    bank = rig.banked(embedder)
    (descriptor,) = (
        one for one in _stored(rig, rig.assets[0]) if one.key == bank.positives[0].embedding.key
    )
    next((rig.root / "blobs").rglob(descriptor.content_hash)).unlink()

    with pytest.raises(WorkspaceCorrupt):
        rig.suggest(bank, [_box(5.0)], embedder)


def _labels(rig: Suggest):
    with rig.workspace.unit_of_work() as uow:
        return uow.annotations.list(rig.target.id)


def _stored(rig: Suggest, asset: Asset):
    with rig.workspace.unit_of_work() as uow:
        return uow.embeddings.for_asset(asset.id)
