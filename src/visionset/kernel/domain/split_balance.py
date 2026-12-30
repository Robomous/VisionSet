# usage: from visionset.kernel.domain import SplitBalance, SplitMember, split_balance
"""Which classes each fold of one cut supports, and how evenly.

``docs/content/statistical-definitions.md`` defines prevalence, the imbalance ratio and what is
unavailable. An absent class, an empty fold and an unknown review stay three different answers:
the first is a measured zero, the other two are populations with nothing to measure.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from typing import Final, NamedTuple
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.statistical_definitions import imbalance_ratio, share

_EMPTY: Final = "the fold holds no asset"
_UNKNOWN: Final = "no asset in the fold has a label or a known review"
_NO_CLASS: Final = "the schema declares no class"
_NO_SUPPORT: Final = "no declared class has a label in the fold"
_ABSENT: Final = "a declared class has no label in the fold"


class SplitMember(NamedTuple):
    """One asset of a fold, and the class of each of its labels."""

    asset_id: UUID
    label_classes: tuple[str, ...]


class SplitClassCell(BaseModel):
    """One class in one fold.

    ``prevalence`` is ``assets`` over the fold's eligible assets, and ``None`` when it has none;
    the fold's population says why.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    annotations: int = Field(ge=0)
    #: Distinct assets holding the class. An asset holding several counts once for each.
    assets: int = Field(ge=0)
    prevalence: float | None = Field(default=None, ge=0.0, le=1.0)


class SplitClassBalance(BaseModel):
    """One class across the folds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    #: Whether the manifest's schema declares it. An undeclared class is in no imbalance ratio.
    declared: bool
    train: SplitClassCell
    val: SplitClassCell
    test: SplitClassCell


class SplitImbalance(BaseModel):
    """How uneven one support is over the declared classes of a fold.

    ``ratio`` is the largest support over the smallest, and ``None`` once a class is absent;
    ``present_ratio`` is the same over the classes that have support.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    ratio: float | None = Field(default=None, ge=1.0)
    present_ratio: float | None = Field(default=None, ge=1.0)
    #: The declared classes with no support, sorted. Empty when the fold has no eligible asset,
    #: which is evidence of no class's absence.
    absent: tuple[str, ...] = ()
    #: Why a ratio is ``None``.
    reason: str | None = None

    @model_validator(mode="after")
    def _unavailable_says_why(self) -> SplitImbalance:
        if (self.ratio is None or self.present_ratio is None) and not self.reason:
            raise ValueError("an unavailable ratio needs a reason")
        return self


class SplitFoldPopulation(BaseModel):
    """The assets of one fold by what is known of them, and how evenly its classes are held."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    assets: int = Field(ge=0)
    labeled: int = Field(ge=0)
    #: Unlabelled, and not named by the publish's consent. Not proof that a person judged it empty.
    negatives: int = Field(ge=0)
    #: Unlabelled, with unreviewed work the publish consented to: neither positive nor negative.
    unreviewed: int = Field(ge=0)
    #: ``labeled`` and ``negatives``: the denominator of every prevalence in the fold.
    eligible: int = Field(ge=0)
    #: Why the fold has no eligible asset; ``None`` when it has one.
    reason: str | None = None
    annotation_imbalance: SplitImbalance
    asset_imbalance: SplitImbalance


class SplitBalance(BaseModel):
    """The class-by-fold matrix of one cut, one row per class sorted by name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    classes: tuple[SplitClassBalance, ...]
    train: SplitFoldPopulation
    val: SplitFoldPopulation
    test: SplitFoldPopulation


class _Fold(NamedTuple):
    population: SplitFoldPopulation
    annotations: Counter[str]
    assets: Counter[str]

    def cell(self, name: str) -> SplitClassCell:
        return SplitClassCell(
            annotations=self.annotations[name],
            assets=self.assets[name],
            prevalence=share(self.assets[name], self.population.eligible),
        )


def split_balance(
    train: Sequence[SplitMember],
    val: Sequence[SplitMember],
    test: Sequence[SplitMember],
    *,
    declared: Collection[str],
    unreviewed: Collection[UUID] = (),
) -> SplitBalance:
    """The support of every class ``declared`` or labelled, in each fold.

    ``unreviewed`` names the assets whose review is not known. It matters only for one without a
    label: a label is support whoever judged it.
    """
    schema, unknown = frozenset(declared), frozenset(unreviewed)
    folds = {
        name: _measured(members, schema, unknown)
        for name, members in (("train", train), ("val", val), ("test", test))
    }
    names = schema.union(*(one.annotations for one in folds.values()))
    return SplitBalance(
        classes=tuple(
            SplitClassBalance(
                name=name,
                declared=name in schema,
                train=folds["train"].cell(name),
                val=folds["val"].cell(name),
                test=folds["test"].cell(name),
            )
            for name in sorted(names)
        ),
        train=folds["train"].population,
        val=folds["val"].population,
        test=folds["test"].population,
    )


def _measured(
    members: Sequence[SplitMember], declared: frozenset[str], unknown: frozenset[UUID]
) -> _Fold:
    annotations: Counter[str] = Counter()
    assets: Counter[str] = Counter()
    labeled = unreviewed = 0
    for member in members:
        annotations.update(member.label_classes)
        assets.update(set(member.label_classes))
        if member.label_classes:
            labeled += 1
        elif member.asset_id in unknown:
            unreviewed += 1
    eligible = len(members) - unreviewed
    reason = None if eligible else _UNKNOWN if members else _EMPTY
    return _Fold(
        SplitFoldPopulation(
            assets=len(members),
            labeled=labeled,
            negatives=eligible - labeled,
            unreviewed=unreviewed,
            eligible=eligible,
            reason=reason,
            annotation_imbalance=_imbalance(annotations, declared, reason),
            asset_imbalance=_imbalance(assets, declared, reason),
        ),
        annotations,
        assets,
    )


def _imbalance(
    support: Mapping[str, int], declared: frozenset[str], unmeasured: str | None
) -> SplitImbalance:
    if unmeasured is not None:
        return SplitImbalance(reason=unmeasured)
    found = imbalance_ratio({name: support[name] for name in declared})
    reason = None
    if found.present_ratio is None:
        reason = _NO_SUPPORT if declared else _NO_CLASS
    elif found.ratio is None:
        reason = _ABSENT
    return SplitImbalance(
        ratio=found.ratio, present_ratio=found.present_ratio, absent=found.absent, reason=reason
    )
