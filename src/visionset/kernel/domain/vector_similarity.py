# usage: from visionset.kernel.domain.vector_similarity import near_duplicate_groups
"""Cosine similarity and near-duplicate grouping over stored vectors, in pure Python.

numpy is not a dependency of the kernel. Inner products are ``math.fsum`` over the
products, correctly rounded, so a pair's cosine does not depend on summation order and a
value exactly at the threshold is judged the same everywhere. Identical vectors have cosine
exactly 1, which their rounded product can miss. Every pair is compared, so the
time grows with the square of the vectors; callers bound how many.

A near-duplicate group is a connected component of the graph whose edges join two
vectors with cosine at least the threshold, so membership is transitive: A near B and
B near C put A and C in one group however far apart they are. Groups are a finding for
a person to review, never a verdict.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from itertools import combinations
from operator import mul

from visionset.kernel.errors import EmbeddingInvalid


def unit(values: Sequence[float]) -> tuple[float, ...]:
    """``values`` scaled to length one.

    Raises:
        EmbeddingInvalid: there are no values, or every one is zero.
    """
    norm = math.sqrt(dot(values, values)) if values else 0.0
    if norm == 0.0:
        raise EmbeddingInvalid("a zero vector has no direction to compare")
    return tuple(value / norm for value in values)


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    """The cosine of the angle between two vectors of one dimension.

    Raises:
        EmbeddingInvalid: the dimensions differ, or either vector is zero.
    """
    if len(left) != len(right):
        raise EmbeddingInvalid(
            f"vectors of dimension {len(left)} and {len(right)} cannot be compared"
        )
    one, other = unit(left), unit(right)
    return 1.0 if one == other else dot(one, other)


def near_duplicate_groups(
    vectors: Iterable[tuple[str, Sequence[float]]], threshold: float, limit: int
) -> tuple[tuple[str, ...], ...]:
    """Every group of two or more ids joined by pairs with cosine at least ``threshold``.

    Ids are compared as given; each group is sorted, and the groups are sorted by their
    first id, so the answer does not depend on the input order.

    Raises:
        EmbeddingInvalid: more than ``limit`` vectors, an id given twice, a zero vector,
            or vectors of different dimensions.
    """
    given = sorted(vectors, key=lambda pair: pair[0])
    if len(given) > limit:
        raise EmbeddingInvalid(f"at most {limit} vectors are compared at once; got {len(given)}")
    ids = [name for name, _ in given]
    if len(set(ids)) != len(ids):
        raise EmbeddingInvalid("each vector compared is named once")
    if len({len(values) for _, values in given}) > 1:
        raise EmbeddingInvalid("vectors compared at once share one dimension")
    units = [unit(values) for _, values in given]
    parent = list(range(len(given)))

    def find(at: int) -> int:
        while parent[at] != at:
            parent[at] = parent[parent[at]]
            at = parent[at]
        return at

    for left, right in combinations(range(len(given)), 2):
        if is_near(units[left], units[right], threshold):
            low, high = sorted((find(left), find(right)))
            parent[high] = low
    members: dict[int, list[str]] = {}
    for at, name in enumerate(ids):
        members.setdefault(find(at), []).append(name)
    return tuple(sorted(tuple(group) for group in members.values() if len(group) > 1))


def is_near(left: Sequence[float], right: Sequence[float], threshold: float) -> bool:
    """Whether two unit vectors, sequences of one type, have cosine at least ``threshold``."""
    return dot(left, right) >= threshold or (threshold <= 1.0 and left == right)


def dot(left: Sequence[float], right: Sequence[float]) -> float:
    """The inner product: each term rounded once, their sum correctly rounded."""
    return math.fsum(map(mul, left, right))
