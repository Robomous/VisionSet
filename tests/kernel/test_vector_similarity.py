"""Pure cosine similarity and near-duplicate grouping over vectors."""

from __future__ import annotations

import math
import random

import pytest

from visionset.kernel import EmbeddingInvalid
from visionset.kernel.domain.vector_similarity import cosine, near_duplicate_groups, unit


def test_a_zero_vector_and_mismatched_dimensions_are_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="zero vector"):
        unit([0.0, 0.0])
    with pytest.raises(EmbeddingInvalid, match="zero vector"):
        cosine([1.0, 0.0], [0.0, 0.0])
    with pytest.raises(EmbeddingInvalid, match="dimension"):
        cosine([1.0, 0.0], [1.0, 0.0, 0.0])
    with pytest.raises(EmbeddingInvalid, match="one dimension"):
        near_duplicate_groups([("a", [1.0, 0.0]), ("b", [1.0, 0.0, 0.0])], 0.9, 10)
    with pytest.raises(EmbeddingInvalid, match="zero vector"):
        near_duplicate_groups([("a", [1.0, 0.0]), ("b", [0.0, 0.0])], 0.9, 10)


def test_cosine_is_symmetric_and_scale_free() -> None:
    left, right = [1.0, 2.0, 3.0], [-2.0, 0.5, 4.0]
    assert cosine(left, right) == cosine(right, left)
    assert math.isclose(cosine(left, [10.0, 20.0, 30.0]), 1.0)
    assert cosine([1.0, 0.0], [0.0, 3.0]) == 0.0


def test_identical_vectors_are_one_group_and_a_lone_vector_is_none() -> None:
    groups = near_duplicate_groups(
        [("b", [1.0, 1.0]), ("a", [1.0, 1.0]), ("c", [1.0, -1.0])], 0.95, 10
    )

    assert groups == (("a", "b"),)


def test_the_threshold_is_inclusive() -> None:
    left, right = [1.0, 0.0], [3.0, 4.0]
    at = cosine(left, right)

    assert near_duplicate_groups([("a", left), ("b", right)], at, 10) == (("a", "b"),)
    above = math.nextafter(at, 1.0)
    assert near_duplicate_groups([("a", left), ("b", right)], above, 10) == ()


@pytest.mark.parametrize("values", [[1.0, 1.0], [0.3, -0.7, 0.2], [1.0, 2.0, 3.0, 5.0]])
def test_identical_vectors_reach_a_threshold_of_one_and_a_nearby_one_does_not(
    values: list[float],
) -> None:
    nearby = [values[0] * 1.001, *values[1:]]

    groups = near_duplicate_groups([("a", values), ("b", list(values)), ("c", nearby)], 1.0, 10)

    assert cosine(values, list(values)) == 1.0 > cosine(values, nearby)
    assert groups == (("a", "b"),)


def test_membership_is_transitive_and_groups_are_ordered() -> None:
    chain = [("z", [1.0, 0.0]), ("y", [0.98, 0.2]), ("x", [0.92, 0.39])]
    apart = [("b", [0.0, 1.0]), ("a", [0.0, 2.0])]

    groups = near_duplicate_groups([*chain, *apart], 0.97, 10)

    assert cosine(chain[0][1], chain[2][1]) < 0.97
    assert groups == (("a", "b"), ("x", "y", "z"))


def test_the_answer_does_not_depend_on_the_input_order() -> None:
    rng = random.Random(7)

    def near(axis: int) -> list[float]:
        return [1.0 if at == axis else rng.random() / 100 for at in range(6)]

    vectors = [(f"v{at:02d}", near(at % 4)) for at in range(20)]
    vectors += [("w4", near(4)), ("w5", near(5))]
    expected = near_duplicate_groups(vectors, 0.99, 50)
    assert len(expected) == 4 and sum(len(group) for group in expected) == 20

    for _ in range(5):
        rng.shuffle(vectors)
        assert near_duplicate_groups(vectors, 0.99, 50) == expected


def test_more_vectors_than_the_limit_and_a_repeated_id_are_refused() -> None:
    with pytest.raises(EmbeddingInvalid, match="at most 2"):
        near_duplicate_groups([("a", [1.0]), ("b", [1.0]), ("c", [1.0])], 0.9, 2)
    assert near_duplicate_groups([("a", [1.0]), ("b", [1.0])], 0.9, 2) == (("a", "b"),)
    with pytest.raises(EmbeddingInvalid, match="named once"):
        near_duplicate_groups([("a", [1.0]), ("a", [1.0])], 0.9, 10)
