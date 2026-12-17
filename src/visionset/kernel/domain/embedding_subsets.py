# usage: from visionset.kernel.domain import SubsetParameters
"""A preview of a diverse subset of a dataset's stored vectors: a recommendation, never a change.

Over the unit-normalised vectors of one kind, by brute force in pure Python over cosine distance
(one minus the cosine of the angle, so 0 to 2), ``budget`` subjects are chosen greedily by one of
two methods:

- **kcenter** (the default) is seeded farthest-first traversal: the first centre is drawn from
  the seed, each next is the subject farthest from the nearest chosen one.
- **facility** is greedy facility location: each next is the subject that adds the most
  similarity coverage, where the similarity of two subjects is ``1 - d / 2`` and a subject is
  covered by its most similar chosen one. It is deterministic and ignores the seed.

Class constraints apply to region vectors only. ``min_per_class`` protects rare classes: every
class gets at least that many picks (or all of its members, when it has fewer, and it is then
reported ``short``) before the criterion fills the rest, and ``max_per_class`` caps any one class.
Constraints that cannot be met are refused with the numbers, never silently relaxed.

Everything is deterministic: subjects are ordered by name, every tie goes to the lower position,
and the only randomness is a seeded SplitMix64 stream (the domain imports no random source). The
report measures the selection and two seeded baselines of the same size, a random sample and a
sample stratified by class, so the gain over chance is visible. The defaults are uncalibrated.
"""

from __future__ import annotations

import heapq
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_evidence import EMBEDDING_EVIDENCE_VERSION
from visionset.kernel.domain.embedding_outliers import (
    OUTLIER_MAX_VECTORS,
    OutlierSubject,
    cosine_distances,
    digest_of,
    unit_of,
    usable,
)
from visionset.kernel.domain.embedding_region import RegionExtraction
from visionset.kernel.domain.embedding_representativeness import Draws, GroupedSubject
from visionset.kernel.errors import InvalidSubsetParameters

EMBEDDING_SUBSET_VERSION: Final = 1
"""Bumped when a field, a score or a status is removed, renamed or changes meaning."""

REDUNDANCY_RADIUS: Final = 0.1
"""Cosine distance within which two chosen subjects count as near-duplicates of one another."""

PREVIEW_NOTE: Final = (
    "A preview: nothing in the dataset was selected, moved, deleted or reassigned to a split. "
    "Applying a subset is a separate action this call does not offer."
)


class SubsetMethod(StrEnum):
    KCENTER = "kcenter"
    FACILITY = "facility"


class SubsetStatus(StrEnum):
    JUDGED = "judged"
    NOT_ENOUGH_VECTORS = "not_enough_vectors"
    TOO_MANY_VECTORS = "too_many_vectors"


# name -> (lowest allowed, highest allowed)
_RANGES: Final[dict[str, tuple[int, int]]] = {
    "budget": (1, OUTLIER_MAX_VECTORS),
    "seed": (0, 2**31 - 1),
    "min_per_class": (0, OUTLIER_MAX_VECTORS),
    "max_per_class": (1, OUTLIER_MAX_VECTORS),
}


class SubsetParameters(BaseModel):
    """How a subset is chosen. ``budget`` is required; the rest default, none of it calibrated.

    ``min_per_class`` of ``None`` means 1 for region vectors and no constraint for whole-image
    vectors, which have no class; a class constraint on whole-image vectors is refused.

    Raises:
        InvalidSubsetParameters: a value outside its range, or ``min_per_class`` above
            ``max_per_class``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    budget: int
    method: SubsetMethod = SubsetMethod.KCENTER
    seed: int = 0
    min_per_class: int | None = None
    max_per_class: int | None = None

    @model_validator(mode="after")
    def _in_range(self) -> SubsetParameters:
        for name, (low, high) in _RANGES.items():
            value = getattr(self, name)
            if value is not None and not low <= value <= high:
                raise InvalidSubsetParameters(
                    f"{name} must be between {low} and {high}, not {value}"
                )
        if (
            self.min_per_class is not None
            and self.max_per_class is not None
            and self.min_per_class > self.max_per_class
        ):
            raise InvalidSubsetParameters(
                f"min_per_class={self.min_per_class} is above max_per_class={self.max_per_class}: "
                "no class could satisfy both"
            )
        return self

    @classmethod
    def overriding(cls, **given: object) -> SubsetParameters:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )

    def for_kind(self, kind: EmbeddingSubjectKind) -> SubsetParameters:
        """These parameters with the default class minimum resolved for ``kind``."""
        if kind is EmbeddingSubjectKind.REGION:
            return (
                self
                if self.min_per_class is not None
                else self.model_copy(update={"min_per_class": 1})
            )
        if self.min_per_class is not None or self.max_per_class is not None:
            raise InvalidSubsetParameters(
                "min_per_class and max_per_class need kind region: a whole-image vector has "
                "no single class"
            )
        return self


class SubsetPick(BaseModel):
    """One chosen subject, in the order it was chosen."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None
    key: str
    label_class: str | None = None
    rank: int = Field(ge=1)
    #: Cosine distance to the nearest subject chosen before it; null for the first.
    distance: float | None = Field(default=None, ge=0)
    reason: str


class SubsetClass(BaseModel):
    """One class among the region vectors compared: its members, its picks, and whether it holds
    fewer members than ``min_per_class``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    members: int = Field(ge=1)
    selected: int = Field(ge=0)
    short: bool


class SubsetQuality(BaseModel):
    """How well a set of subjects stands for all the compared vectors.

    ``coverage_radius`` is the largest, and ``mean_distance`` the mean, over every compared
    vector, of its cosine distance to the nearest member of the set (lower is better).
    ``classes_selected`` of ``classes_present`` classes hold a member. ``redundancy`` is the share
    of the set with another member within :data:`REDUNDANCY_RADIUS` (lower is better).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    coverage_radius: float = Field(ge=0)
    mean_distance: float = Field(ge=0)
    classes_present: int = Field(ge=0)
    classes_selected: int = Field(ge=0)
    redundancy: float = Field(ge=0, le=1)


class EmbeddingSubsetReport(BaseModel):
    """A recommended subset of a dataset's trunk vectors, read-only and timeless.

    ``current``, ``stale``, ``unusable``, ``compared``, ``missing`` and ``digest`` mean what they
    do in the representativeness report. ``preview`` is always true. ``picks`` lists every
    chosen subject, at most ``parameters.budget``; ``classes`` lists every class among the
    compared vectors, those ``short`` first. ``quality`` measures the selection and ``baselines``
    the random sample and, among region vectors, the class-stratified one of the same size.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = EMBEDDING_SUBSET_VERSION
    evidence_version: int = EMBEDDING_EVIDENCE_VERSION
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: SubsetParameters
    preview: bool = True
    note: str = PREVIEW_NOTE
    status: SubsetStatus
    reason: str | None = None
    current: int = Field(ge=0)
    stale: int = Field(ge=0)
    unusable: int = Field(ge=0)
    compared: int = Field(ge=0)
    missing: int = Field(ge=0)
    digest: str
    selected: int = Field(ge=0)
    picks: tuple[SubsetPick, ...] = ()
    classes: tuple[SubsetClass, ...] = ()
    quality: SubsetQuality | None = None
    baselines: tuple[SubsetQuality, ...] = ()


@dataclass(frozen=True, slots=True)
class _Chosen:
    at: int
    distance: float | None
    reason: str


BASELINE_SALT: Final = 0x5DEECE66D


def _choose(
    distance: Sequence[list[float]],
    groups: Sequence[str | None],
    quota: Mapping[str, int],
    parameters: SubsetParameters,
) -> list[_Chosen]:
    """Greedy selection in two phases: while any class owes picks, only its members compete;
    then everyone under the class cap does. Positions are in subject-name order."""
    count = len(distance)
    similarity = [[1.0 - apart / 2.0 for apart in row] for row in distance]
    nearest = [math.inf] * count
    covered = [0.0] * count
    bound = [math.fsum(max(0.0, one) for one in row) for row in similarity]
    fresh = [-1] * count
    taken = [False] * count
    held: Counter[str] = Counter()
    draws = Draws(parameters.seed)
    chosen: list[_Chosen] = []

    def owes(label: str | None) -> bool:
        return label is not None and held[label] < quota.get(label, 0)

    def room(label: str | None) -> bool:
        return (
            label is None
            or parameters.max_per_class is None
            or (held[label] < parameters.max_per_class)
        )

    while len(chosen) < parameters.budget:
        protecting = any(held[label] < owed for label, owed in quota.items())
        fits = owes if protecting else room
        eligible = [at for at in range(count) if not taken[at] and fits(groups[at])]
        step = len(chosen)
        if parameters.method is SubsetMethod.FACILITY:
            at, gain = _most_gain(eligible, similarity, covered, bound, fresh, step)
            why = f"largest coverage gain ({gain:.4f})"
        elif not chosen:
            at = eligible[draws.below(len(eligible))]
            why = f"first centre, drawn from seed {parameters.seed}"
        else:
            at = max(eligible, key=lambda one: (nearest[one], -one))
            why = f"farthest from the chosen ({nearest[at]:.4f})"
        label = groups[at]
        if protecting and label is not None:
            why = f"class minimum of {label}: {why}"
        chosen.append(_Chosen(at, None if not chosen else nearest[at], why))
        taken[at] = True
        if label is not None:
            held[label] += 1
        for other in range(count):
            nearest[other] = min(nearest[other], distance[at][other])
            covered[other] = max(covered[other], similarity[at][other])
    return chosen


def _most_gain(
    eligible: Sequence[int],
    similarity: Sequence[Sequence[float]],
    covered: Sequence[float],
    bound: list[float],
    fresh: list[int],
    step: int,
) -> tuple[int, float]:
    """The eligible position adding the most coverage, the lower on a tie. Lazy greedy: a gain
    only falls as more is chosen, so a stored gain is an upper bound, and the first entry whose
    gain was recomputed this step and still leads the rest is the exact best."""
    heap = [(-bound[at], at) for at in eligible]
    heapq.heapify(heap)
    while True:
        _, at = heapq.heappop(heap)
        if fresh[at] == step:
            return at, bound[at]
        bound[at] = math.fsum(
            max(0.0, one - held) for one, held in zip(similarity[at], covered, strict=True)
        )
        fresh[at] = step
        heapq.heappush(heap, (-bound[at], at))


def _sample(count: int, size: int, draws: Draws) -> list[int]:
    pool = list(range(count))
    for at in range(size):
        other = at + draws.below(count - at)
        pool[at], pool[other] = pool[other], pool[at]
    return sorted(pool[:size])


def _stratified(groups: Sequence[str | None], size: int, draws: Draws) -> list[int]:
    """A sample with each class its proportional share (largest remainders, ties by name)."""
    strata: dict[str, list[int]] = {}
    for at, label in enumerate(groups):
        strata.setdefault(label or "", []).append(at)
    total = len(groups)
    share = {name: size * len(members) // total for name, members in strata.items()}
    spare = size - sum(share.values())
    for name in sorted(strata, key=lambda one: (-(size * len(strata[one]) % total), one))[:spare]:
        share[name] += 1
    picked: list[int] = []
    for name in sorted(strata):
        members = strata[name]
        picked.extend(members[at] for at in _sample(len(members), share[name], draws))
    return sorted(picked)


def _measure(
    name: str, picks: Sequence[int], distance: Sequence[list[float]], groups: Sequence[str | None]
) -> SubsetQuality:
    nearest = [min(distance[at][pick] for pick in picks) for at in range(len(distance))]
    twinned = sum(
        any(distance[pick][other] <= REDUNDANCY_RADIUS for other in picks if other != pick)
        for pick in picks
    )
    return SubsetQuality(
        name=name,
        coverage_radius=round(max(nearest), 4),
        mean_distance=round(math.fsum(nearest) / len(nearest), 4),
        classes_present=len({one for one in groups if one is not None}),
        classes_selected=len({groups[pick] for pick in picks} - {None}),
        redundancy=round(twinned / len(picks), 4),
    )


def too_many_to_select(current: int) -> str | None:
    """Why ``current`` vectors are too many to choose among, or ``None``."""
    if current <= OUTLIER_MAX_VECTORS:
        return None
    return (
        f"{current} current vectors exceed the {OUTLIER_MAX_VECTORS} one call chooses among, so "
        "none was read and nothing is selected"
    )


def _refuse_infeasible(
    parameters: SubsetParameters, sizes: Mapping[str, int], unclassed: int, compared: int
) -> dict[str, int]:
    """The picks each class is owed, or the refusal naming the constraint and its numbers."""
    budget = parameters.budget
    if budget > compared:
        raise InvalidSubsetParameters(
            f"budget={budget} is more than the {compared} comparable vectors: lower the budget"
        )
    minimum = parameters.min_per_class or 0
    quota = {label: min(minimum, size) for label, size in sizes.items()}
    owed = sum(quota.values())
    if owed > budget:
        raise InvalidSubsetParameters(
            f"min_per_class={minimum} over {len(sizes)} class(es) needs {owed} picks, more than "
            f"budget={budget}: raise the budget or lower min_per_class"
        )
    cap = parameters.max_per_class
    room = unclassed + sum(
        sizes.values() if cap is None else (min(cap, one) for one in sizes.values())
    )
    if room < budget:
        raise InvalidSubsetParameters(
            f"max_per_class={cap} over {len(sizes)} class(es) allows {room} picks, fewer than "
            f"budget={budget}: lower the budget or raise max_per_class"
        )
    return quota


def assess_subset(
    *,
    subject_id: str,
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
    parameters: SubsetParameters,
    current: Sequence[GroupedSubject],
    missing: int,
    stale: int,
    refused: str | None = None,
) -> EmbeddingSubsetReport:
    """The one place a report is built. ``missing`` counts the members with no current vector;
    ``refused`` is :func:`too_many_to_select`'s answer, when the vectors were not read.

    Raises:
        InvalidSubsetParameters: class constraints on whole-image vectors, a budget above the
            comparable vectors, or a minimum or cap the budget cannot satisfy.
    """
    given = parameters.for_kind(kind)
    comparable = sorted(usable([one.subject for one in current]), key=lambda one: one.name)
    header = _Header(
        subject_id, model, kind, extraction, given, len(current), stale, missing, comparable
    )
    if refused is not None:
        return header.report(SubsetStatus.TOO_MANY_VECTORS, refused, read=False)
    if not comparable:
        return header.report(
            SubsetStatus.NOT_ENOUGH_VECTORS, "no comparable vector: nothing can be selected"
        )
    group_of = {one.subject.name: one.group for one in current}
    groups = [group_of[one.name] for one in comparable]
    sizes = Counter(one for one in groups if one is not None)
    quota = _refuse_infeasible(given, sizes, groups.count(None), len(comparable))
    distance = cosine_distances([unit_of(one.values) for one in comparable])
    chosen = _choose(distance, groups, quota, given)
    positions = [one.at for one in chosen]
    held = Counter(groups[at] for at in positions)
    minimum = given.min_per_class or 0
    classes = sorted(
        (
            SubsetClass(label=name, members=size, selected=held[name], short=size < minimum)
            for name, size in sizes.items()
        ),
        key=lambda one: (not one.short, one.label),
    )
    draws = Draws(given.seed ^ BASELINE_SALT)
    baselines = [
        _measure("random", _sample(len(comparable), len(positions), draws), distance, groups)
    ]
    if sizes:
        baselines.append(
            _measure(
                "stratified",
                _stratified(groups, len(positions), Draws(given.seed ^ BASELINE_SALT)),
                distance,
                groups,
            )
        )
    return header.report(
        SubsetStatus.JUDGED,
        None,
        picks=tuple(
            SubsetPick(
                asset_id=comparable[one.at].asset_id,
                annotation_id=comparable[one.at].annotation_id,
                occurrence_id=comparable[one.at].occurrence_id,
                key=comparable[one.at].key,
                label_class=groups[one.at],
                rank=rank,
                distance=None if one.distance is None else round(one.distance, 4),
                reason=one.reason,
            )
            for rank, one in enumerate(chosen, start=1)
        ),
        classes=tuple(classes),
        quality=_measure(given.method.value, positions, distance, groups),
        baselines=tuple(baselines),
    )


@dataclass(frozen=True, slots=True)
class _Header:
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: SubsetParameters
    current: int
    stale: int
    missing: int
    comparable: Sequence[OutlierSubject]

    def report(
        self,
        status: SubsetStatus,
        reason: str | None,
        *,
        read: bool = True,
        picks: tuple[SubsetPick, ...] = (),
        classes: tuple[SubsetClass, ...] = (),
        quality: SubsetQuality | None = None,
        baselines: tuple[SubsetQuality, ...] = (),
    ) -> EmbeddingSubsetReport:
        counted = self.comparable if read else ()
        return EmbeddingSubsetReport(
            subject_id=self.subject_id,
            model=self.model,
            kind=self.kind,
            extraction=self.extraction,
            parameters=self.parameters,
            status=status,
            reason=reason,
            current=self.current,
            stale=self.stale,
            unusable=self.current - len(counted) if read else 0,
            compared=len(counted),
            missing=self.missing,
            digest=digest_of(counted),
            selected=len(picks),
            picks=picks,
            classes=classes,
            quality=quality,
            baselines=baselines,
        )


__all__ = [
    "EMBEDDING_SUBSET_VERSION",
    "PREVIEW_NOTE",
    "REDUNDANCY_RADIUS",
    "EmbeddingSubsetReport",
    "SubsetClass",
    "SubsetMethod",
    "SubsetParameters",
    "SubsetPick",
    "SubsetQuality",
    "SubsetStatus",
    "assess_subset",
    "too_many_to_select",
]
