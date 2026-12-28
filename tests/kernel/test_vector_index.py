"""The exact vector index: scores, tie order, identity and refusals (#1770)."""

from __future__ import annotations

import math
import random
from dataclasses import replace
from datetime import UTC, datetime
from fractions import Fraction
from itertools import permutations
from uuid import UUID

import pytest

from visionset.kernel import EmbeddingInvalid
from visionset.kernel.domain import (
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    RegionExtraction,
    StoredEmbedding,
)
from visionset.kernel.domain.vector_index import (
    VECTOR_INDEX_VERSION,
    IndexedVector,
    VectorIndexSpec,
    checked_entries,
    exact_top_k,
    index_entry,
    index_identity,
    pair_score,
)

MODEL = EmbeddingModel(model_id="vit-b", revision="a" * 40, preprocessing_hash="p1")
OTHER = MODEL.model_copy(update={"revision": "b" * 64})
ASSET = EmbeddingSubjectKind.ASSET
REGION = EmbeddingSubjectKind.REGION
SPEC = VectorIndexSpec.of(MODEL, ASSET)
REGION_SPEC = VectorIndexSpec.of(MODEL, REGION)
NOW = datetime(2026, 12, 14, tzinfo=UTC)


def _id(n: int) -> UUID:
    return UUID(int=n)


def _stored(
    key: str,
    asset: int,
    dimension: int,
    *,
    annotation: int | None = None,
    occurrence: int | None = None,
    model: EmbeddingModel = MODEL,
) -> StoredEmbedding:
    return StoredEmbedding(
        key=key,
        kind=ASSET if annotation is None else REGION,
        asset_id=_id(asset),
        annotation_id=None if annotation is None else _id(annotation),
        occurrence_id=None if occurrence is None else _id(occurrence),
        **model.model_dump(),
        dimension=dimension,
        content_hash=f"blob-{key}",
        created_at=NOW,
    )


def _entry(
    key: str,
    asset: int,
    values: list[float],
    *,
    spec: VectorIndexSpec = SPEC,
    annotation: int | None = None,
    occurrence: int | None = None,
) -> IndexedVector:
    stored = _stored(key, asset, len(values), annotation=annotation, occurrence=occurrence)
    return index_entry(spec, stored, EmbeddingVector.of(values))


def _query(
    entries: list[IndexedVector],
    values: list[float],
    k: int,
    *,
    spec: VectorIndexSpec = SPEC,
    accept=None,  # type: ignore[no-untyped-def]
) -> list[tuple[str, float]]:
    ordered, dimension = checked_entries(entries)
    hits, _ = exact_top_k(spec, ordered, dimension, EmbeddingVector.of(values), MODEL, k, accept)
    return [(hit.key, hit.score) for hit in hits]


def test_scores_match_a_hand_computed_cosine() -> None:
    entries = [
        _entry("same", 1, [2.0, 0.0]),
        _entry("diagonal", 2, [1.0, 1.0]),
        _entry("three-four", 3, [3.0, 4.0]),
        _entry("orthogonal", 4, [0.0, 5.0]),
        _entry("back-left", 5, [-3.0, 4.0]),
        _entry("opposite", 6, [-1.0, 0.0]),
    ]

    # cos to (1, 0): 1, 1/sqrt(2), 3/5, 0, -3/5, -1
    assert _query(entries, [1.0, 0.0], 6) == [
        ("same", 1.0),
        ("diagonal", 0.7071067811865475),
        ("three-four", 0.6),
        ("orthogonal", 0.0),
        ("back-left", -0.6),
        ("opposite", -1.0),
    ]


def test_k_keeps_the_best_and_a_k_past_the_size_returns_every_entry() -> None:
    entries = [_entry("a", 1, [1.0, 0.0]), _entry("b", 2, [0.0, 1.0]), _entry("c", 3, [1.0, 1.0])]

    assert [key for key, _ in _query(entries, [1.0, 0.1], 2)] == ["a", "c"]
    assert [key for key, _ in _query(entries, [1.0, 0.1], 50)] == ["a", "c", "b"]


def test_equal_scores_are_ordered_by_asset_annotation_and_occurrence_never_by_arrival() -> None:
    same = [0.5, 0.5, 0.0]
    entries = [
        _entry("k1", 2, same, spec=REGION_SPEC, annotation=1),
        _entry("k2", 1, same, spec=REGION_SPEC, annotation=2),
        _entry("k3", 1, same, spec=REGION_SPEC, annotation=1, occurrence=9),
        _entry("k4", 1, same, spec=REGION_SPEC, annotation=1, occurrence=3),
        _entry("k5", 1, same, spec=REGION_SPEC, annotation=1),
    ]
    expected = ["k5", "k4", "k3", "k2", "k1"]

    for seed in range(5):
        shuffled = list(entries)
        random.Random(seed).shuffle(shuffled)
        found = _query(shuffled, [1.0, 1.0, 0.0], 5, spec=REGION_SPEC)
        assert [key for key, _ in found] == expected
        assert len({score for _, score in found}) == 1


def test_identical_vectors_of_different_assets_tie_in_asset_order() -> None:
    entries = [_entry("z", 3, [1.0, 2.0]), _entry("y", 1, [1.0, 2.0]), _entry("x", 2, [1.0, 2.0])]

    assert [key for key, _ in _query(entries, [1.0, 2.0], 2)] == ["y", "x"]


@pytest.mark.parametrize("values", [[1.0, 1.0], [0.3, -0.7, 0.2], [1.0, 2.0, 3.0, 5.0]])
def test_identical_vectors_score_exactly_one_and_a_nearby_one_less(values: list[float]) -> None:
    nearby = [values[0] * 1.001, *values[1:]]
    same, other = _entry("same", 1, values), _entry("other", 2, values)

    (first, second) = _query([same, _entry("nearby", 3, nearby)], values, 2)

    assert first == ("same", 1.0) and second[0] == "nearby" and second[1] < 1.0
    assert pair_score(same, other) == 1.0


def test_a_tie_cut_by_k_keeps_the_first_in_tie_order() -> None:
    entries = [_entry("late", 9, [1.0, 0.0]), _entry("early", 4, [1.0, 0.0])]

    assert [key for key, _ in _query(entries, [1.0, 0.0], 1)] == ["early"]


def test_the_filter_sees_every_entry_and_only_accepted_ones_are_scored() -> None:
    entries = [_entry("a", 1, [1.0, 0.0]), _entry("b", 2, [0.9, 0.1]), _entry("c", 3, [0.0, 1.0])]
    ordered, dimension = checked_entries(entries)

    hits, considered = exact_top_k(
        SPEC,
        ordered,
        dimension,
        EmbeddingVector.of([1.0, 0.0]),
        MODEL,
        3,
        lambda entry: entry.asset_id != _id(1),
    )

    assert [hit.key for hit in hits] == ["b", "c"] and considered == 2


def test_an_empty_index_answers_no_hits() -> None:
    ordered, dimension = checked_entries([])

    hits, considered = exact_top_k(
        SPEC, ordered, dimension, EmbeddingVector.of([1.0, 2.0, 3.0]), MODEL, 5
    )

    assert (hits, considered, dimension) == ((), 0, None)


def test_the_identity_is_the_spec_and_every_held_entry_whatever_their_order() -> None:
    entries = [_entry("a", 1, [1.0, 0.0]), _entry("b", 2, [0.0, 1.0])]
    other_blob = replace(entries[0], content_hash="another-blob")
    re_added = replace(entries[0], asset_id=_id(9))
    regions = [_entry("r", 1, [1.0, 0.0], spec=REGION_SPEC, annotation=4, occurrence=5)]

    identity = index_identity(SPEC, entries)

    assert identity == index_identity(SPEC, list(reversed(entries)))
    assert len(identity) == 64
    assert identity != index_identity(SPEC, entries[:1])
    assert identity != index_identity(SPEC, [other_blob, entries[1]])
    assert identity != index_identity(SPEC, [re_added, entries[1]])
    region_identity = index_identity(REGION_SPEC, regions)
    assert region_identity != index_identity(
        REGION_SPEC, [replace(regions[0], annotation_id=_id(6))]
    )
    assert region_identity != index_identity(REGION_SPEC, [replace(regions[0], occurrence_id=None)])
    assert identity != index_identity(VectorIndexSpec.of(OTHER, ASSET), entries)
    assert identity != index_identity(SPEC.model_copy(update={"seed": 1}), entries)
    assert identity != index_identity(SPEC.model_copy(update={"parameters": {"m": "8"}}), entries)
    assert index_identity(REGION_SPEC, []) != index_identity(
        VectorIndexSpec.of(MODEL, REGION, RegionExtraction(context_margin=0.4)), []
    )


def test_an_entry_of_another_model_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="one model"):
        index_entry(SPEC, _stored("a", 1, 2, model=OTHER), EmbeddingVector.of([1.0, 0.0]))


def test_an_entry_of_another_subject_kind_is_refused() -> None:
    region = _stored("a", 1, 2, annotation=5)
    with pytest.raises(EmbeddingInvalid, match="asset vectors"):
        index_entry(SPEC, region, EmbeddingVector.of([1.0, 0.0]))


def test_entries_of_two_dimensions_are_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="one dimension; got 2, 3"):
        checked_entries([_entry("a", 1, [1.0, 0.0]), _entry("b", 2, [1.0, 0.0, 0.0])])


def test_a_vector_of_another_dimension_than_its_descriptor_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="records dimension 3"):
        index_entry(SPEC, _stored("a", 1, 3), EmbeddingVector.of([1.0, 0.0]))


def test_a_key_given_twice_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="twice"):
        checked_entries([_entry("a", 1, [1.0, 0.0]), _entry("a", 2, [0.0, 1.0])])


def test_a_zero_vector_is_refused_from_an_index() -> None:
    with pytest.raises(EmbeddingInvalid, match="all zero"):
        _entry("a", 1, [0.0, 0.0, 0.0])


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_k_below_one_or_not_an_integer_is_refused(k: object) -> None:
    with pytest.raises(EmbeddingInvalid, match="at least one neighbour"):
        _query([_entry("a", 1, [1.0, 0.0])], [1.0, 0.0], k)  # type: ignore[arg-type]


def test_a_zero_query_is_refused_even_on_an_empty_index() -> None:
    with pytest.raises(EmbeddingInvalid, match="zero query"):
        _query([], [0.0, 0.0], 1)


def test_a_query_of_another_dimension_is_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="dimension 3"):
        _query([_entry("a", 1, [1.0, 0.0])], [1.0, 0.0, 0.0], 1)


def test_a_query_of_another_model_is_refused() -> None:
    ordered, dimension = checked_entries([_entry("a", 1, [1.0, 0.0])])
    with pytest.raises(EmbeddingInvalid, match="holds model"):
        exact_top_k(SPEC, ordered, dimension, EmbeddingVector.of([1.0, 0.0]), OTHER, 1)


def test_a_spec_names_an_extraction_exactly_when_it_indexes_regions() -> None:
    assert SPEC.extraction is None and REGION_SPEC.extraction == RegionExtraction()
    assert SPEC.model == MODEL and SPEC.version == VECTOR_INDEX_VERSION
    with pytest.raises(EmbeddingInvalid, match="extraction rule"):
        VectorIndexSpec(**MODEL.model_dump(), subject_kind=ASSET, extraction=RegionExtraction())
    with pytest.raises(EmbeddingInvalid, match="extraction rule"):
        VectorIndexSpec(**MODEL.model_dump(), subject_kind=REGION, extraction=None)
    with pytest.raises(EmbeddingInvalid, match="version"):
        VectorIndexSpec(**MODEL.model_dump(), subject_kind=ASSET, extraction=None, version=2)


def test_a_score_is_the_exact_sum_whatever_order_the_products_cancel_in() -> None:
    big = float(2**60)
    values = [big, 1.0, -big, 1.0]
    ones = [1.0, 1.0, 1.0, 1.0]
    dot = sum(Fraction(v) * Fraction(q) for v, q in zip(values, ones, strict=True))
    squares = sum(Fraction(v) ** 2 for v in values) * sum(Fraction(q) ** 2 for q in ones)
    oracle = float(dot) / math.sqrt(float(squares))
    assert dot == 2 and oracle == pytest.approx(2**-60.5, rel=1e-12, abs=0)

    for order in permutations(range(4)):
        permuted = [values[at] for at in order]
        ((_, score),) = _query([_entry("a", 1, permuted)], ones, 1)
        assert score == pytest.approx(oracle, rel=1e-12, abs=0), order
