"""The shared arithmetic of `docs/content/statistical-definitions.md`, against three witnesses:
cases worked by hand, references that share no code with the module, and reordered input."""

from __future__ import annotations

import json
import math
import random
import statistics
from collections import Counter
from fractions import Fraction
from itertools import combinations, permutations
from pathlib import Path
from typing import Any

import pytest

from visionset.kernel.domain import ImageMeasurement, ImageSignalCode, ImageSignalThresholds
from visionset.kernel.domain.image_signals import judge
from visionset.kernel.domain.statistical_definitions import (
    ABSOLUTE_TOLERANCE,
    QUANTILE_PERCENTS,
    bin_index,
    histogram,
    histogram_edges,
    imbalance_ratio,
    jensen_shannon,
    quantile,
    sequence_weights,
    share,
)
from visionset.kernel.domain.vector_similarity import near_duplicate_groups

CASES: dict[str, Any] = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "statistical_definitions.json").read_text("utf-8")
)


def _cases(name: str) -> Any:
    return pytest.mark.parametrize("case", CASES[name], ids=lambda case: case["name"])


def _same(found: float | None, expected: str | None) -> None:
    if expected is None:
        assert found is None
    else:
        assert found is not None
        assert abs(Fraction(found) - Fraction(expected)) <= Fraction(ABSOLUTE_TOLERANCE)


@_cases("quantile")
def test_quantiles_match_the_worked_cases(case: dict[str, Any]) -> None:
    assert [int(one) for one in case["expected"]] == list(QUANTILE_PERCENTS)
    for percent, expected in case["expected"].items():
        _same(quantile(case["values"], int(percent)), expected)


@_cases("share")
def test_a_share_of_nothing_is_unavailable_and_an_observed_zero_is_zero(
    case: dict[str, Any],
) -> None:
    _same(share(case["part"], case["whole"]), case["expected"])


def test_a_multi_label_population_counts_negatives_and_leaves_the_unknown_out() -> None:
    case = CASES["population"]
    eligible = {name: held for name, held in case["assets"].items() if held is not None}
    total = len(case["assets"])
    assert case["coverage"] == {
        "total": total,
        "measured": len(eligible),
        "missing": total - len(eligible),
    }
    annotations = Counter(label for held in eligible.values() for label in held)
    assets = Counter(label for held in eligible.values() for label in set(held))
    pairs = Counter(
        " ".join(pair) for held in eligible.values() for pair in combinations(sorted(set(held)), 2)
    )
    for name in case["classes"]:
        _same(share(annotations[name], annotations.total()), case["annotation_share"][name])
        _same(share(assets[name], len(eligible)), case["prevalence"][name])
    for left, right in combinations(case["classes"], 2):
        pair = f"{left} {right}"
        _same(share(pairs[pair], len(eligible)), case["co_occurrence"][pair])


@_cases("histogram")
def test_both_sides_are_counted_over_edges_fixed_from_their_union(case: dict[str, Any]) -> None:
    edges = histogram_edges([*case["left"], *case["right"]], case["bins"])

    assert edges == tuple(float(Fraction(one)) for one in case["edges"])
    assert histogram(edges, case["left"]) == tuple(case["left_counts"])
    assert histogram(edges, case["right"]) == tuple(case["right_counts"])


@_cases("jensen_shannon")
def test_the_divergence_matches_the_worked_cases(case: dict[str, Any]) -> None:
    _same(jensen_shannon(case["left"], case["right"]), case["expected"])
    _same(jensen_shannon(case["right"], case["left"]), case["expected"])


@_cases("imbalance_ratio")
def test_an_absent_class_makes_the_imbalance_unavailable_and_is_named(
    case: dict[str, Any],
) -> None:
    found = imbalance_ratio(case["support"])

    _same(found.ratio, case["ratio"])
    _same(found.present_ratio, case["present_ratio"])
    assert found.absent == tuple(case["absent"])


def test_a_sequence_weighs_as_much_as_a_still() -> None:
    case = CASES["sequence_weights"]
    weights = sequence_weights(case["sequences"])

    for found, expected in zip(weights, case["weights"], strict=True):
        _same(found, expected)
    carried = [one for one, has in zip(weights, case["carries_class"], strict=True) if has]
    _same(share(math.fsum(carried), math.fsum(weights)), case["weighted_share"])
    _same(share(len(carried), len(weights)), case["unweighted_share"])


@pytest.mark.parametrize("unmeasured", [math.nan, math.inf, -math.inf, True, None])
def test_an_unmeasured_value_is_refused_rather_than_skipped(unmeasured: Any) -> None:
    for call in (
        lambda: quantile([1.0, unmeasured], 50),
        lambda: share(unmeasured, 2),
        lambda: share(1, unmeasured),
        lambda: histogram_edges([1.0, unmeasured], 2),
        lambda: histogram((0.0, 1.0), [unmeasured]),
        lambda: jensen_shannon({"a": 1}, {"a": unmeasured}),
        lambda: imbalance_ratio({"a": 1, "b": unmeasured}),
    ):
        with pytest.raises(ValueError, match="not a finite number"):
            call()


def test_arguments_with_no_meaning_are_refused() -> None:
    for call in (
        lambda: bin_index((0.0, 1.0, 2.0), -0.001),
        lambda: bin_index((0.0, 1.0, 2.0), 2.001),
        lambda: quantile([1.0], 101),
        lambda: share(3, 2),
        lambda: share(-1, 2),
        lambda: jensen_shannon({"a": -1, "b": 2}, {"a": 1}),
        lambda: imbalance_ratio({"a": -1}),
        lambda: histogram_edges([1.0], 0),
    ):
        with pytest.raises(ValueError):
            call()


def test_the_order_of_the_input_changes_no_bit_of_an_answer() -> None:
    values = [0.1, 0.7, 1e-9, 0.1, 0.3]
    left = dict(zip("abcde", values, strict=True))
    right = dict(zip("cdefg", values, strict=True))

    def answers(order: tuple[int, ...]) -> tuple[Any, ...]:
        shuffled = [values[at] for at in order]
        edges = histogram_edges(shuffled, 7)
        mine, theirs = (dict([list(side.items())[at] for at in order]) for side in (left, right))
        return (
            [quantile(shuffled, percent) for percent in QUANTILE_PERCENTS],
            edges,
            histogram(edges, shuffled),
            jensen_shannon(mine, theirs),
            imbalance_ratio(mine),
        )

    first, *others = map(answers, permutations(range(5)))
    assert all(one == first for one in others)

    sequences = ["s1", None, "s2", "s1", "s1"]
    held = dict(zip(range(5), sequence_weights(sequences), strict=True))
    for order in permutations(range(5)):
        moved = sequence_weights([sequences[at] for at in order])
        assert moved == tuple(held[at] for at in order)


def _entropy(shares: list[float]) -> float:
    return -math.fsum(one * math.log(one) for one in shares if one) / math.log(2)


def test_independent_references_agree_within_the_tolerance() -> None:
    draw = random.Random(2082)
    for size in (2, 3, 20, 21, 101):
        values = [draw.choice((draw.random(), 0.5)) for _ in range(size)]
        cuts = statistics.quantiles(values, n=100, method="inclusive")
        for percent in QUANTILE_PERCENTS:
            assert quantile(values, percent) == pytest.approx(
                cuts[percent - 1], rel=0, abs=ABSOLUTE_TOLERANCE
            )

        left = [draw.choice((0, draw.randint(1, 999))) for _ in range(size)] + [1]
        right = [draw.choice((0, draw.randint(1, 9))) for _ in range(size)] + [1]
        p = [one / sum(left) for one in left]
        q = [one / sum(right) for one in right]
        middle = [(one + other) / 2 for one, other in zip(p, q, strict=True)]
        assert jensen_shannon(dict(enumerate(left)), dict(enumerate(right))) == pytest.approx(
            _entropy(middle) - (_entropy(p) + _entropy(q)) / 2, rel=0, abs=ABSOLUTE_TOLERANCE
        )


def test_a_value_at_its_threshold_is_judged_by_the_documented_operator() -> None:
    limits = ImageSignalThresholds(min_short_edge=64, max_aspect_ratio=4.0)
    shared = {
        "sharpness": limits.min_sharpness,
        "contrast": limits.min_contrast,
        "clipped_fraction": limits.max_clipped_fraction,
    }
    for brightness in (limits.min_brightness, limits.max_brightness):
        at = ImageMeasurement(width=256, height=64, brightness=brightness, **shared)
        assert judge("a", at, limits) == []
    beyond = ImageMeasurement(width=253, height=63, brightness=40.0, **shared)
    assert [code for _, code, _, _ in judge("a", beyond, limits)] == [
        ImageSignalCode.IMAGE_TOO_SMALL,
        ImageSignalCode.IMAGE_ASPECT_EXTREME,
    ]

    twins = [("a", (1.0, 0.0)), ("b", (2.0, 0.0))]
    assert near_duplicate_groups(twins, 1.0, 2) == (("a", "b"),)
