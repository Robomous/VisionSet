"""The class-by-fold matrix of one cut, against numbers worked by hand."""

from __future__ import annotations

from itertools import permutations
from uuid import UUID

import pytest
from pydantic import ValidationError

from visionset.kernel.domain import (
    SplitBalance,
    SplitClassBalance,
    SplitImbalance,
    SplitMember,
    split_balance,
)


def _asset(number: int, *classes: str) -> SplitMember:
    return SplitMember(UUID(int=number), classes)


# train: 1 cat cat dog | 2 cat | 3 dog | 4 reviewed and empty | 5 unknown review
TRAIN = [_asset(1, "cat", "cat", "dog"), _asset(2, "cat"), _asset(3, "dog"), _asset(4), _asset(5)]
VAL = [_asset(6, "cat", "tag"), _asset(7)]


def _mixed() -> SplitBalance:
    return split_balance(
        TRAIN, VAL, [], declared=["dog", "cat", "bird"], unreviewed=[UUID(int=5), UUID(int=1)]
    )


def _row(balance: SplitBalance, name: str) -> SplitClassBalance:
    (found,) = [one for one in balance.classes if one.name == name]
    return found


def _cells(row: SplitClassBalance) -> list[tuple[int, int, float | None]]:
    return [(one.annotations, one.assets, one.prevalence) for one in (row.train, row.val, row.test)]


def test_the_matrix_counts_labels_distinct_assets_and_prevalence_per_fold() -> None:
    balance = _mixed()

    assert [(one.name, one.declared) for one in balance.classes] == [
        ("bird", True),
        ("cat", True),
        ("dog", True),
        ("tag", False),
    ]
    assert _cells(_row(balance, "cat")) == [(3, 2, 2 / 4), (1, 1, 1 / 2), (0, 0, None)]
    assert _cells(_row(balance, "dog")) == [(2, 2, 2 / 4), (0, 0, 0.0), (0, 0, None)]
    assert _cells(_row(balance, "bird")) == [(0, 0, 0.0), (0, 0, 0.0), (0, 0, None)]
    assert _cells(_row(balance, "tag")) == [(0, 0, 0.0), (1, 1, 1 / 2), (0, 0, None)]


def test_an_unknown_review_leaves_the_denominator_and_a_label_is_support_whoever_judged_it() -> (
    None
):
    """Asset 1 is labelled and named as unreviewed, so it still counts as labelled."""
    train = _mixed().train

    assert (train.assets, train.labeled, train.negatives, train.unreviewed, train.eligible) == (
        5,
        3,
        1,
        1,
        4,
    )
    assert train.reason is None


def test_the_ratios_name_the_absent_declared_classes_and_leave_undeclared_ones_out() -> None:
    balance = _mixed()

    by_label = balance.train.annotation_imbalance
    assert (by_label.ratio, by_label.present_ratio, by_label.absent) == (None, 3 / 2, ("bird",))
    assert by_label.reason == "a declared class has no label in the fold"
    by_asset = balance.train.asset_imbalance
    assert (by_asset.ratio, by_asset.present_ratio, by_asset.absent) == (None, 1.0, ("bird",))
    val = balance.val.annotation_imbalance
    assert (val.ratio, val.present_ratio, val.absent) == (None, 1.0, ("bird", "dog"))


def test_labels_and_assets_give_different_ratios_when_every_class_is_there() -> None:
    fold = [_asset(1, "cat", "cat", "cat", "cat", "dog"), _asset(2, "cat", "cat"), _asset(3, "cat")]

    train = split_balance(fold, [], [], declared=["cat", "dog"]).train

    assert train.annotation_imbalance == SplitImbalance(ratio=7.0, present_ratio=7.0)
    assert train.asset_imbalance == SplitImbalance(ratio=3.0, present_ratio=3.0)


def test_an_empty_fold_is_unmeasured_and_claims_no_absent_class() -> None:
    test = _mixed().test

    assert (test.assets, test.labeled, test.negatives, test.unreviewed, test.eligible) == (0,) * 5
    assert test.reason == "the fold holds no asset"
    unmeasured = SplitImbalance(reason="the fold holds no asset")
    assert test.annotation_imbalance == test.asset_imbalance == unmeasured
    assert unmeasured.absent == ()


def test_reviewed_negatives_alone_make_every_declared_class_absent() -> None:
    balance = split_balance([_asset(1), _asset(2)], [], [], declared=["cat"])

    assert _cells(_row(balance, "cat"))[0] == (0, 0, 0.0)
    assert (balance.train.negatives, balance.train.eligible, balance.train.reason) == (2, 2, None)
    assert balance.train.asset_imbalance == SplitImbalance(
        absent=("cat",), reason="no declared class has a label in the fold"
    )


def test_a_fold_whose_every_review_is_unknown_is_neither_empty_nor_lacking_a_class() -> None:
    balance = split_balance(
        [_asset(1), _asset(2)], [], [], declared=["cat"], unreviewed=[UUID(int=1), UUID(int=2)]
    )

    reason = "no asset in the fold has a label or a known review"
    assert (balance.train.assets, balance.train.unreviewed, balance.train.eligible) == (2, 2, 0)
    assert balance.train.reason == reason
    assert _cells(_row(balance, "cat"))[0] == (0, 0, None)
    assert balance.train.asset_imbalance == SplitImbalance(reason=reason)


def test_without_a_declared_class_there_is_no_ratio_and_labels_are_still_listed() -> None:
    balance = split_balance([_asset(1, "cat")], [], [], declared=[])

    assert _cells(_row(balance, "cat"))[0] == (1, 1, 1.0)
    assert balance.train.asset_imbalance == SplitImbalance(reason="the schema declares no class")


def test_the_order_of_assets_labels_and_classes_changes_nothing() -> None:
    expected = split_balance(TRAIN[:4], VAL, [], declared=["bird", "cat", "dog"])
    for order in permutations(TRAIN[:4]):
        flipped = [SplitMember(one.asset_id, one.label_classes[::-1]) for one in order]
        assert split_balance(flipped, VAL[::-1], [], declared=["dog", "bird", "cat"]) == expected


def test_a_ratio_cannot_be_unavailable_without_a_reason() -> None:
    with pytest.raises(ValidationError, match="needs a reason"):
        SplitImbalance(present_ratio=1.0, absent=("cat",))
