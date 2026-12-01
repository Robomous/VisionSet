# usage: from visionset.kernel.domain import variant_counts, balance_report
"""How many augmented variants each train image gets, planned from the manifest alone.

Without a :class:`~visionset.kernel.domain.ClassBalance` every train image gets
``variants_per_asset``. With one, :func:`plan_balance` plans the count per image
as a pure function of the manifest the export hands its format, the release's
folds and the spec: no draw, no clock, no order but the manifest's own. A
variant's plan is a function of ``(recipe, content hash, k)`` and never of how
many variants its image got, so a balanced export keeps every seed and replay
guarantee an unbalanced one has.

Classes are counted in labels on the train fold's base images. An image's
count is driven by its *driving class*: of the classes it holds that have a
target, the one furthest below it, ties broken by name. Rounds hand each image
whose driving class is still short one more variant, in manifest order, until
no image qualifies, ``variants_per_asset`` rounds have run or ``max_variants``
is reached. Every label on a copied image is copied, so a class that shares
images with a rare class is inflated with it; the report counts that. A class
with no label on the train fold cannot gain any, and its ``after`` stays 0.
Validation and test images are never touched.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.preprocessing import BalancePolicy, RecipeSpec
from visionset.kernel.domain.release import Manifest, ManifestAsset, SplitAssignment


class BalancedClass(BaseModel):
    """One class's training labels before and after a balance, and its target.

    ``before`` counts the labels on the train fold's base images, ``after``
    adds every copy the planned variants carry, before any loss a lossy step
    causes. ``target`` is ``None`` for a class the balance does not aim at.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    label_class: str
    before: int = Field(ge=0)
    after: int = Field(ge=0)
    target: int | None = Field(default=None, ge=0)


class BalanceReport(BaseModel):
    """What a balance planned: its policy, the variants drawn and every class's counts.

    ``classes`` lists the schema's classes in their authored order, then any
    other class a label or a target names, by name. ``variants`` is the
    augmented train images planned and ``images`` how many train images got
    at least one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    policy: BalancePolicy
    variants: int = Field(ge=0)
    images: int = Field(ge=0)
    classes: tuple[BalancedClass, ...] = ()


@dataclass(frozen=True)
class BalancePlan:
    """The variant count of every train image a balance gives one, and its report."""

    counts: Mapping[UUID, int]
    report: BalanceReport


_NO_COUNTS: Final[Mapping[UUID, int]] = {}


def plan_balance(
    manifest: Manifest, spec: RecipeSpec, folds: SplitAssignment | None
) -> BalancePlan | None:
    """The balance ``spec`` asks for over ``manifest``, or ``None`` when it asks for none.

    Without folds there is no train fold, so nothing is planned and every
    class keeps its count; :func:`transform_manifest` refuses that export.
    """
    balance = spec.balance
    if balance is None:
        return None
    train_ids = frozenset(() if folds is None else folds.train)
    train = [asset for asset in manifest.assets if asset.asset_id in train_ids]
    held = {asset.asset_id: _labels(asset) for asset in train}
    before: Counter[str] = Counter()
    for labels in held.values():
        before.update(labels)
    if balance.policy is BalancePolicy.UNIFORM:
        largest = max(before.values(), default=0)
        targets = {name: largest for name in _class_order(manifest, before, {})} if largest else {}
    else:
        targets = dict(balance.targets)
    driving = {asset_id: _driving(labels, before, targets) for asset_id, labels in held.items()}
    remaining = {name: target - before[name] for name, target in targets.items()}
    counts: dict[UUID, int] = {}
    total = 0
    limit = balance.max_variants
    for _ in range(spec.variants_per_asset):
        granted = False
        for asset in train:
            if limit is not None and total >= limit:
                break
            driver = driving[asset.asset_id]
            if driver is None or remaining[driver] <= 0:
                continue
            counts[asset.asset_id] = counts.get(asset.asset_id, 0) + 1
            total += 1
            granted = True
            for name, copies in held[asset.asset_id].items():
                if name in remaining:
                    remaining[name] -= copies
        if not granted:
            break
    after = Counter(before)
    for asset_id, n in counts.items():
        for name, copies in held[asset_id].items():
            after[name] += n * copies
    return BalancePlan(
        counts=counts,
        report=BalanceReport(
            policy=balance.policy,
            variants=total,
            images=len(counts),
            classes=tuple(
                BalancedClass(
                    label_class=name,
                    before=before[name],
                    after=after[name],
                    target=targets.get(name),
                )
                for name in _class_order(manifest, before, targets)
            ),
        ),
    )


def variant_counts(
    manifest: Manifest, spec: RecipeSpec, folds: SplitAssignment | None
) -> Mapping[UUID, int]:
    """How many augmented variants each asset gets; an asset absent from it gets none.

    Only train-fold assets are ever listed. Without a balance each gets
    ``variants_per_asset``; with one, :func:`plan_balance` decides.
    """
    if folds is None or spec.variants_per_asset < 1:
        return _NO_COUNTS
    plan = plan_balance(manifest, spec, folds)
    if plan is not None:
        return plan.counts
    train = frozenset(folds.train)
    return {
        asset.asset_id: spec.variants_per_asset
        for asset in manifest.assets
        if asset.asset_id in train
    }


def _labels(asset: ManifestAsset) -> Counter[str]:
    return Counter(annotation.label_class for annotation in asset.annotations)


def _driving(labels: Counter[str], before: Counter[str], targets: Mapping[str, int]) -> str | None:
    aimed = [name for name in labels if name in targets]
    if not aimed:
        return None
    return min(aimed, key=lambda name: (Fraction(before[name], targets[name]), name))


def _class_order(manifest: Manifest, before: Counter[str], targets: Mapping[str, int]) -> list[str]:
    authored = [one.name for one in manifest.classes]
    known = set(authored)
    others = sorted((set(before) | set(targets)) - known)
    return [*authored, *others]
