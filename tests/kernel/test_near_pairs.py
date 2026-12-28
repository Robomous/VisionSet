"""Pairs found block by block group any subset exactly as comparing that subset alone does."""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from itertools import combinations
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest

from visionset.inference import vector_blocks
from visionset.inference.vector_blocks import (
    NumpyBlockComparer,
    score_margin,
    vector_block_comparer,
)
from visionset.kernel.adapters.exact_block_comparer import ExactBlockComparer
from visionset.kernel.domain.near_pairs import Compared, NearPairs
from visionset.kernel.domain.vector_similarity import dot, unit
from visionset.kernel.errors import EmbeddingInvalid
from visionset.kernel.ports import VectorBlockComparer
from visionset.kernel.services import _analytics_similarity
from visionset.kernel.services._analytics_similarity import Judged, groups_of
from visionset.kernel.services._near_pairs import find_near_pairs

Vectors = dict[UUID, tuple[float, ...]]
NEAR = 0.95
BLOCK = 4


@pytest.fixture(params=[ExactBlockComparer, NumpyBlockComparer])
def comparer(request: pytest.FixtureRequest) -> VectorBlockComparer:
    if request.param is NumpyBlockComparer:
        pytest.importorskip("numpy")
    made: VectorBlockComparer = request.param(BLOCK)
    return made


def _named(vectors: Iterable[Sequence[float]], seed: int = 0) -> Vectors:
    """The vectors under random ids, so neighbours in the list are in different blocks."""
    rng = random.Random(seed)
    return {UUID(int=rng.getrandbits(128)): tuple(one) for one in vectors}


def _found(vectors: Vectors, comparer: VectorBlockComparer, threshold: float = NEAR) -> NearPairs:
    found = find_near_pairs(sorted(vectors.items()), threshold, comparer)
    assert found is not None
    return found


def _direct(monkeypatch: pytest.MonkeyPatch, vectors: Vectors, threshold: float = NEAR) -> Compared:
    """What an analytics query that compares these vectors itself answers."""
    monkeypatch.setattr(_analytics_similarity, "ANALYTICS_NEAR_DUPLICATE_COSINE", threshold)
    source: Any = SimpleNamespace(read=lambda one, key: SimpleNamespace(values=vectors[one]))
    current: Any = {one: SimpleNamespace(key="") for one in vectors}
    return groups_of(source, Judged(current, frozenset(), frozenset()))


def _at_angles(angles: Iterable[float]) -> list[tuple[float, float]]:
    return [(math.cos(one), math.sin(one)) for one in angles]


def _normal(rng: random.Random, dimension: int) -> list[float]:
    return [rng.gauss(0, 1) for _ in range(dimension)]


def _clustered(rng: random.Random, count: int, dimension: int, spread: float) -> list[list[float]]:
    centres = [_normal(rng, dimension) for _ in range(3)]
    return [
        [value + rng.gauss(0, spread) for value in centres[index % 3]] for index in range(count)
    ]


STEP = 0.9 * math.acos(NEAR)


def _case(name: str) -> Vectors:
    rng = random.Random(name)
    if name == "random":
        return _named([_normal(rng, 3) for _ in range(23)])
    if name == "clusters":
        return _named(_clustered(rng, 22, 6, 0.25))
    if name == "chain":
        return _named(_at_angles(STEP * index for index in range(14)), seed=3)
    if name == "zeros":
        return _named([*_clustered(rng, 9, 4, 0.2), *[[0.0] * 4] * 5])
    if name == "dimensions":
        return _named(
            [*_clustered(rng, 11, 5, 0.3), *_clustered(rng, 9, 3, 0.3), *[[0.0] * 3] * 2], seed=5
        )
    if name == "tied dimensions":
        return _named([*_clustered(rng, 6, 5, 0.2), *_clustered(rng, 6, 4, 0.2)], seed=6)
    raise AssertionError(name)


CASES = ("random", "clusters", "chain", "zeros", "dimensions", "tied dimensions")


@pytest.mark.parametrize("case", CASES)
def test_any_subset_groups_as_if_compared_alone(
    monkeypatch: pytest.MonkeyPatch, comparer: VectorBlockComparer, case: str
) -> None:
    vectors = _case(case)
    pairs = _found(vectors, comparer)
    rng = random.Random(1)
    kept_dimensions = set()

    subsets = [list(vectors), [], *(rng.sample(list(vectors), k) for k in range(1, len(vectors)))]
    subsets += [[one for one in vectors if len(vectors[one]) == size] for size in range(2, 7)]
    for subset in subsets:
        answer = pairs.groups(subset)
        assert answer == _direct(monkeypatch, {one: vectors[one] for one in subset})
        kept_dimensions |= {len(vectors[one]) for one in answer.usable}

    whole = pairs.groups(vectors)
    assert whole.groups
    if case == "chain":
        assert [len(group) for group in whole.groups] == [len(vectors)]
        order = list(vectors)
        assert pairs.groups([one for one in order if one != order[7]]).groups != whole.groups
        assert len(pairs.groups([one for one in order if one != order[7]]).groups) == 2
    if "dimensions" in case:
        assert len(kept_dimensions) == 2


def test_both_comparers_find_the_same_bytes() -> None:
    pytest.importorskip("numpy")
    for case in CASES:
        vectors = _case(case)
        found = {
            _found(vectors, make(size)).to_bytes()
            for make in (ExactBlockComparer, NumpyBlockComparer)
            for size in (1, 3, 64)
        }
        assert len(found) == 1, case


def test_a_cosine_at_the_threshold_is_near_and_one_step_below_it_is_not(
    monkeypatch: pytest.MonkeyPatch, comparer: VectorBlockComparer
) -> None:
    rng = random.Random(2)
    for _ in range(20):
        centre = _normal(rng, 8)
        vectors = _named([centre, [one + rng.gauss(0, 0.3) for one in centre]])
        exact = dot(*(unit(one) for one in vectors.values()))
        for threshold, near in (
            (exact, True),
            (math.nextafter(exact, -1), True),
            (math.nextafter(exact, 2), False),
        ):
            answer = _found(vectors, comparer, threshold).groups(vectors)
            assert bool(answer.groups) is near
            assert answer == _direct(monkeypatch, vectors, threshold)


def test_identical_vectors_are_near_at_a_threshold_of_one(
    monkeypatch: pytest.MonkeyPatch, comparer: VectorBlockComparer
) -> None:
    rng = random.Random(3)
    for _ in range(20):
        one = _normal(rng, 8)
        vectors = _named([one, one, [one[0] * 1.01, *one[1:]]])
        answer = _found(vectors, comparer, 1.0).groups(vectors)
        assert [len(group) for group in answer.groups] == [2]
        assert answer == _direct(monkeypatch, vectors, 1.0)


class Counting(ExactBlockComparer):
    def __init__(self, block_size: int) -> None:
        super().__init__(block_size)
        self.met: Counter[frozenset[tuple[float, ...]]] = Counter()

    def within(self, block: Any, threshold: float) -> list[int]:
        assert len(block) <= self.block_size
        self.met.update(frozenset(pair) for pair in combinations(block, 2))
        return super().within(block, threshold)

    def between(self, left: Any, right: Any, threshold: float) -> tuple[list[int], list[int]]:
        self.met.update(frozenset((one, other)) for one in left for other in right)
        return super().between(left, right, threshold)


@pytest.mark.parametrize("count", [0, 1, 2, 3, 4, 5, 7, 8, 9, 13])
def test_every_pair_of_one_dimension_is_compared_exactly_once(count: int) -> None:
    rng = random.Random(count)
    wide, narrow = ([_normal(rng, size) for _ in range(count)] for size in (3, 2))
    comparer = Counting(BLOCK)
    told: list[tuple[int, int]] = []

    pairs = find_near_pairs(
        sorted(_named([*wide, *narrow, [0.0, 0.0]]).items()),
        NEAR,
        comparer,
        on_progress=lambda done, total: told.append((done, total)),
    )

    assert pairs is not None
    expected = {
        frozenset((unit(one), unit(other)))
        for group in (wide, narrow)
        for one, other in combinations(group, 2)
    }
    assert comparer.met == Counter(expected)
    total = count * (count - 1)
    assert pairs.compared == len(expected) == total
    assert told[0] == (0, total) and told[-1] == (total, total)
    assert told == sorted(told)


def _straddling(comparer: NumpyBlockComparer) -> tuple[Vectors, float]:
    """Two vectors whose matrix product and ``dot`` fall on either side of the threshold given."""
    rng = random.Random(4)
    for _ in range(1000):
        centre = _normal(rng, 64)
        pair = [centre, [one + rng.gauss(0, 0.3) for one in centre]]
        block = comparer.load([unit(one) for one in pair])
        product = float(comparer._products(block, block)[0, 1])
        exact = dot(*(unit(one) for one in pair))
        if product < exact:
            return _named(pair), exact
    raise AssertionError("no product differed from dot")


@pytest.mark.parametrize("block_size", [1, 2])
def test_a_product_that_disagrees_with_the_kernel_arithmetic_is_judged_again(
    monkeypatch: pytest.MonkeyPatch, block_size: int
) -> None:
    pytest.importorskip("numpy")
    comparer = NumpyBlockComparer(block_size)
    vectors, threshold = _straddling(NumpyBlockComparer(2))

    assert _found(vectors, comparer, threshold).groups(vectors).groups
    monkeypatch.setattr(vector_blocks, "score_margin", lambda dimension: -1.0)
    if block_size == 2:
        assert not _found(vectors, comparer, threshold).groups(vectors).groups


def test_an_error_up_to_the_margin_changes_no_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    np = pytest.importorskip("numpy")
    rng = random.Random(8)
    base = _normal(rng, 6)
    vectors = _named([base, *([one + rng.gauss(0, 0.3) for one in base] for _ in range(11))])
    units = [unit(one) for _, one in sorted(vectors.items())]
    noise = np.random.default_rng(3)
    products = NumpyBlockComparer._products

    def wrong(self: NumpyBlockComparer, left: Any, right: Any) -> Any:
        true = products(self, left, right)
        return true + noise.choice([-0.8, 0.8], size=true.shape) * score_margin(left.shape[1])

    monkeypatch.setattr(NumpyBlockComparer, "_products", wrong)
    changed = 0
    for one, other in combinations(units, 2):
        threshold = dot(one, other)
        exact = _found(vectors, ExactBlockComparer(BLOCK), threshold)
        assert _found(vectors, NumpyBlockComparer(BLOCK), threshold) == exact
        with monkeypatch.context() as patched:
            patched.setattr(vector_blocks, "score_margin", lambda dimension: -1.0)
            patched.setattr(
                NumpyBlockComparer,
                "_products",
                lambda self, left, right: products(self, left, right) - 1e-15,
            )
            changed += _found(vectors, NumpyBlockComparer(BLOCK), threshold) != exact
    assert changed


def test_the_margin_covers_the_difference_between_the_two_products() -> None:
    np = pytest.importorskip("numpy")
    rng = random.Random(5)
    for dimension in (1, 2, 3, 768):
        units = [unit(_normal(rng, dimension)) for _ in range(12)]
        block = np.array(units)
        products = block @ block.T
        for i, j in combinations(range(12), 2):
            difference = abs(float(products[i, j]) - dot(units[i], units[j]))
            assert difference <= score_margin(dimension) / 4


def test_without_numpy_the_pure_comparer_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("numpy")
    assert isinstance(vector_block_comparer(), NumpyBlockComparer)
    monkeypatch.setitem(__import__("sys").modules, "numpy", None)
    assert isinstance(vector_block_comparer(), ExactBlockComparer)


def test_a_stop_is_asked_before_every_vector_and_every_meeting_of_blocks() -> None:
    vectors = sorted(_case("clusters").items())
    asked = 0

    def stopping(at: int) -> Callable[[], bool]:
        def ask() -> bool:
            nonlocal asked
            asked += 1
            return asked == at

        return ask

    comparer = ExactBlockComparer(BLOCK)
    assert find_near_pairs(vectors, NEAR, comparer, should_stop=stopping(0)) is not None
    blocks = math.ceil(len(vectors) / BLOCK)
    assert asked == len(vectors) + blocks * (blocks + 1) // 2
    for at in range(1, asked + 1):
        asked = 0
        assert find_near_pairs(vectors, NEAR, comparer, should_stop=stopping(at)) is None
        assert asked == at


@pytest.mark.parametrize("order", [(1, 1), (2, 1)])
def test_ids_must_be_distinct_and_in_order(order: tuple[int, int]) -> None:
    with pytest.raises(EmbeddingInvalid, match="named once"):
        find_near_pairs(
            [(UUID(int=one), (1.0, 0.0)) for one in order], NEAR, ExactBlockComparer(BLOCK)
        )


# --- the kept bytes ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_the_bytes_read_back_as_the_same_pairs(case: str) -> None:
    pairs = _found(_case(case), ExactBlockComparer(BLOCK))

    assert NearPairs.from_bytes(pairs.to_bytes()) == pairs


def test_no_vectors_read_back_as_none_compared() -> None:
    pairs = _found({}, ExactBlockComparer(BLOCK))

    assert NearPairs.from_bytes(pairs.to_bytes()) == pairs == NearPairs((), (), ())
    assert pairs.groups([]) == Compared((), frozenset(), 0)


def test_truncated_or_padded_bytes_are_refused() -> None:
    whole = _found(_case("dimensions"), ExactBlockComparer(BLOCK)).to_bytes()

    assert all(NearPairs.from_bytes(whole[:end]) is None for end in range(len(whole)))
    assert NearPairs.from_bytes(whole + b"\0") is None
    assert NearPairs.from_bytes(b"\0" + whole) is None
    assert NearPairs.from_bytes(b"not pairs at all, but long enough for a header") is None


def test_well_packed_bytes_that_say_something_impossible_are_refused() -> None:
    one, other, zero = (UUID(int=value) for value in (1, 2, 3))
    sound = NearPairs((zero, one, other), (0, 2, 2), (0, 0b100, 0b010))
    assert NearPairs.from_bytes(sound.to_bytes()) == sound

    for broken in (
        NearPairs((zero, other, one), (0, 2, 2), sound.rows),
        NearPairs((zero, one, one), (0, 2, 2), sound.rows),
        NearPairs((zero, one, other), (2, 2, 0), sound.rows),
        NearPairs((zero, one, other), (0, 2, 3), sound.rows),
        NearPairs(sound.asset_ids, sound.dimensions, (0b010, 0b100, 0b010)),
        NearPairs(sound.asset_ids, sound.dimensions, (0, 0b110, 0b010)),
        NearPairs(sound.asset_ids, sound.dimensions, (0, 0b1100, 0b010)),
    ):
        assert NearPairs.from_bytes(broken.to_bytes()) is None


def test_more_vectors_than_a_comparison_takes_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    pairs = _found(_case("random"), ExactBlockComparer(BLOCK))
    monkeypatch.setattr(
        "visionset.kernel.domain.near_pairs.ANALYTICS_MAX_BACKGROUND_VECTORS",
        len(pairs.asset_ids) - 1,
    )
    assert NearPairs.from_bytes(pairs.to_bytes()) is None
