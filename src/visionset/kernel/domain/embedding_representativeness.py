# usage: from visionset.kernel.domain import RepresentativenessParameters
"""Embedding uniqueness and representativeness: two independent signals, never defects.

Over the unit-normalised stored vectors, by brute force in pure Python over cosine distance (one
minus the cosine of the angle, so 0 to 2):

- **Uniqueness** of a vector is its mean distance to its ``k`` nearest other vectors. Higher is
  rarer. A vector with ``k`` or more identical twins scores 0.
- **Representativeness** comes from a seeded spherical k-means. Each cluster's medoid is its
  member nearest the rest of the cluster; a vector's representativeness is ``1 - d / 2`` for ``d``
  its distance to its own cluster's medoid, so 1 is the medoid itself. Coverage is the share of
  vectors within ``coverage_radius`` of some medoid.

Everything is deterministic: vectors are ordered by subject name, ties break toward the lower
position, and the only randomness is a seeded SplitMix64 stream used to seed the centres (the
domain imports no random source). The
defaults are uncalibrated. A group is judged separately, and one with fewer than
``max(min_group_size, k + 1)`` vectors is not judged; more than :data:`OUTLIER_MAX_VECTORS` in the
call are refused unread.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from operator import mul
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_evidence import EMBEDDING_EVIDENCE_VERSION
from visionset.kernel.domain.embedding_outliers import (
    OUTLIER_MAX_VECTORS,
    OutlierSubject,
    cosine_distances,
    digest_of,
    nearest,
    unit_of,
    usable,
)
from visionset.kernel.domain.embedding_region import RegionExtraction
from visionset.kernel.domain.quality import EVIDENCE_CAP, QualityLimits, QualitySeverity
from visionset.kernel.errors import InvalidRepresentativenessParameters

EMBEDDING_REPRESENTATIVENESS_VERSION: Final = 1
"""Bumped when a field, a score or a status is removed, renamed or changes meaning."""

MAX_CLUSTERS: Final = 50
KMEANS_MAX_ITERATIONS: Final = 30
"""Lloyd iterations at most; the partition is whatever the last one left."""

_DEFAULT_CLUSTER_CAP: Final = 8


class RepresentativenessStatus(StrEnum):
    JUDGED = "judged"
    NOT_ENOUGH_VECTORS = "not_enough_vectors"
    TOO_MANY_VECTORS = "too_many_vectors"


class RepresentativenessGrouping(StrEnum):
    NONE = "none"
    LABEL_CLASS = "label_class"


# name -> (lowest allowed, highest allowed)
_RANGES: Final[dict[str, tuple[float, float]]] = {
    "k": (1, 50),
    "min_group_size": (2, OUTLIER_MAX_VECTORS),
    "coverage_radius": (0.0, 2.0),
    "seed": (0, 2**31 - 1),
}


def _bound(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:g}"


class RepresentativenessParameters(BaseModel):
    """How vectors are scored. Every field has a default, none of them calibrated.

    ``clusters`` of ``None`` means ``min(8, compared // min_group_size)`` per group; a number is
    capped at the group's size.

    Raises:
        InvalidRepresentativenessParameters: a value outside its range or not finite.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    k: int = 5
    clusters: int | None = None
    min_group_size: int = 5
    coverage_radius: float = 0.3
    seed: int = 0
    group_by: RepresentativenessGrouping = RepresentativenessGrouping.NONE

    @model_validator(mode="after")
    def _in_range(self) -> RepresentativenessParameters:
        named: dict[str, float] = {name: getattr(self, name) for name in _RANGES}
        if self.clusters is not None:
            named["clusters"] = self.clusters
        for name, value in named.items():
            low, high = _RANGES.get(name, (1, MAX_CLUSTERS))
            if not math.isfinite(value) or not low <= value <= high:
                raise InvalidRepresentativenessParameters(
                    f"{name} must be between {_bound(low)} and {_bound(high)}, not {value}"
                )
        return self

    @classmethod
    def overriding(cls, **given: object) -> RepresentativenessParameters:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )

    @property
    def needed(self) -> int:
        """The fewest comparable vectors a group needs to be judged."""
        return max(self.min_group_size, self.k + 1)


class RepresentativenessSubject(BaseModel):
    """One vector, who it belongs to, and both of its scores. A signal, never a defect."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None
    key: str
    severity: Literal[QualitySeverity.INFO] = QualitySeverity.INFO
    uniqueness: float = Field(ge=0)
    representativeness: float = Field(ge=0, le=1)
    cluster: int = Field(ge=0)
    reason: str


class RepresentativenessCluster(BaseModel):
    """One cluster: its size, share of the group, medoid and mean distance to that medoid.

    A small cluster is a minority, reported as one and never flagged.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int = Field(ge=0)
    size: int = Field(ge=1)
    share: float = Field(ge=0, le=1)
    medoid: RepresentativenessSubject
    mean_distance: float = Field(ge=0)


class RepresentativenessGroup(BaseModel):
    """The vectors of one group (``label`` is null unless grouped), judged among themselves.

    ``missing`` counts the group's members with no current vector. ``coverage`` is null unless
    the group was judged.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str | None = None
    status: RepresentativenessStatus
    reason: str | None = None
    compared: int = Field(ge=0)
    missing: int = Field(ge=0)
    coverage: float | None = Field(default=None, ge=0, le=1)
    clusters: tuple[RepresentativenessCluster, ...] = ()
    most_unique: tuple[RepresentativenessSubject, ...] = ()
    least_represented: tuple[RepresentativenessSubject, ...] = ()
    truncated: bool = False


class EmbeddingRepresentativenessReport(BaseModel):
    """Uniqueness and representativeness of a dataset's trunk vectors, read-only and timeless.

    ``current``, ``stale``, ``unusable``, ``compared`` and ``digest`` mean what they do in the
    embedding-outlier report. ``missing`` counts the members with no current vector under the
    model (every asset, or every eligible region). ``status`` is ``judged`` when any group was.
    At most :data:`EVIDENCE_CAP` groups are listed, largest first; ``groups_total`` is exact.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = EMBEDDING_REPRESENTATIVENESS_VERSION
    evidence_version: int = EMBEDDING_EVIDENCE_VERSION
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: RepresentativenessParameters
    status: RepresentativenessStatus
    reason: str | None = None
    current: int = Field(ge=0)
    stale: int = Field(ge=0)
    unusable: int = Field(ge=0)
    compared: int = Field(ge=0)
    missing: int = Field(ge=0)
    digest: str
    groups_total: int = Field(ge=0)
    groups: tuple[RepresentativenessGroup, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


@dataclass(frozen=True, slots=True)
class GroupedSubject:
    """One current vector and the group it is judged in (``None`` when not grouped)."""

    subject: OutlierSubject
    group: str | None


def uniqueness_scores(distance: Sequence[list[float]], k: int) -> list[float]:
    """The mean distance of each vector to its ``k`` nearest others; more than ``k`` vectors."""
    return [
        math.fsum(distance[one][other] for other in nearest(distance[one], one, k)) / k
        for one in range(len(distance))
    ]


def _dot(left: Sequence[float], right: Sequence[float]) -> float:
    return math.fsum(map(mul, left, right))


class Draws:
    """SplitMix64: the same seed gives the same stream on every platform and Python version."""

    _MASK = (1 << 64) - 1

    def __init__(self, seed: int) -> None:
        self._state = seed

    def _next(self) -> int:
        self._state = (self._state + 0x9E3779B97F4A7C15) & self._MASK
        mixed = self._state
        mixed = ((mixed ^ (mixed >> 30)) * 0xBF58476D1CE4E5B9) & self._MASK
        mixed = ((mixed ^ (mixed >> 27)) * 0x94D049BB133111EB) & self._MASK
        return mixed ^ (mixed >> 31)

    def below(self, bound: int) -> int:
        return self._next() % bound

    def unit(self) -> float:
        return (self._next() >> 11) / (1 << 53)


def _seed_centres(
    units: Sequence[Sequence[float]], distance: Sequence[list[float]], count: int, seed: int
) -> list[Sequence[float]]:
    """k-means++: the first centre uniformly, each next with weight the squared distance to the
    nearest chosen one. When every remaining vector duplicates a chosen one, the lowest unchosen
    position is taken."""
    draws = Draws(seed)
    chosen = [draws.below(len(units))]
    closest = list(distance[chosen[0]])
    while len(chosen) < count:
        weights = [apart * apart for apart in closest]
        total = math.fsum(weights)
        if total <= 0.0:
            pick = next(at for at in range(len(units)) if at not in chosen)
        else:
            target, running, pick = draws.unit() * total, 0.0, -1
            for at, weight in enumerate(weights):
                running += weight
                if weight > 0.0 and running >= target:
                    pick = at
                    break
            if pick < 0:
                pick = max(range(len(units)), key=lambda at: (weights[at], -at))
        chosen.append(pick)
        closest = [min(old, new) for old, new in zip(closest, distance[pick], strict=True)]
    return [units[at] for at in chosen]


def spherical_kmeans(
    units: Sequence[Sequence[float]], distance: Sequence[list[float]], count: int, seed: int
) -> list[list[int]]:
    """Partition unit vectors into at most ``count`` non-empty clusters of positions.

    Seeded as :func:`_seed_centres`, then up to :data:`KMEANS_MAX_ITERATIONS` rounds of: assign
    every vector to the centre of highest cosine (the lower centre on a tie), move each centre to
    the normalised sum of its members. A centre with no members takes the vector farthest from
    its own centre that no other empty centre has taken; a sum of zero keeps the old centre. A
    cluster still empty at the end is dropped. Clusters are ordered by their lowest position.
    """
    centres = _seed_centres(units, distance, count, seed)
    assigned: list[int] = []
    for _ in range(KMEANS_MAX_ITERATIONS):
        dots = [[_dot(one, centre) for centre in centres] for one in units]
        now = [_best(row) for row in dots]
        if now == assigned:
            break
        assigned = now
        centres = _moved(units, dots, assigned, centres)
    clusters = [[at for at, home in enumerate(assigned) if home == one] for one in range(count)]
    return sorted((one for one in clusters if one), key=lambda members: members[0])


def _best(row: Sequence[float]) -> int:
    return max(range(len(row)), key=lambda at: (row[at], -at))


def _moved(
    units: Sequence[Sequence[float]],
    dots: Sequence[Sequence[float]],
    assigned: Sequence[int],
    centres: Sequence[Sequence[float]],
) -> list[Sequence[float]]:
    moved: list[Sequence[float]] = []
    taken: set[int] = set()
    for home, centre in enumerate(centres):
        members = [at for at, one in enumerate(assigned) if one == home]
        if not members:
            far = max(
                (at for at in range(len(units)) if at not in taken),
                key=lambda at: (1.0 - dots[at][assigned[at]], -at),
            )
            taken.add(far)
            moved.append(units[far])
            continue
        total = [math.fsum(units[at][axis] for at in members) for axis in range(len(centre))]
        norm = math.sqrt(math.fsum(value * value for value in total))
        moved.append(centre if norm == 0.0 else tuple(value / norm for value in total))
    return moved


def _medoid(members: Sequence[int], distance: Sequence[list[float]]) -> int:
    return min(
        members,
        key=lambda at: (math.fsum(distance[at][other] for other in members) / len(members), at),
    )


def _row(
    subject: OutlierSubject, unique: float, represent: float, cluster: int, reason: str
) -> RepresentativenessSubject:
    return RepresentativenessSubject(
        asset_id=subject.asset_id,
        annotation_id=subject.annotation_id,
        occurrence_id=subject.occurrence_id,
        key=subject.key,
        uniqueness=round(unique, 4),
        representativeness=round(represent, 4),
        cluster=cluster,
        reason=reason,
    )


def not_enough(count: int, parameters: RepresentativenessParameters) -> str | None:
    """Why ``count`` comparable vectors are too few to score as one group, or ``None``."""
    needed = parameters.needed
    if count >= needed:
        return None
    return (
        f"{count} comparable vector(s) cannot be judged with k={parameters.k} and "
        f"min_group_size={parameters.min_group_size}: at least {needed} are needed, so "
        "nothing is scored"
    )


@dataclass(frozen=True, slots=True)
class GroupScores:
    """Every position's scores in one judged group, and the partition they came from."""

    distance: list[list[float]]
    clusters: list[list[int]]
    medoids: list[int]
    home: list[int]
    unique: list[float]
    represent: list[float]


def group_scores(
    ordered: Sequence[OutlierSubject], parameters: RepresentativenessParameters
) -> GroupScores:
    """Uniqueness and representativeness of every subject, in the order given (by name).

    At least ``parameters.needed`` usable subjects: :func:`not_enough` first.
    """
    count = len(ordered)
    units = [unit_of(one.values) for one in ordered]
    distance = cosine_distances(units)
    wanted = parameters.clusters or min(_DEFAULT_CLUSTER_CAP, count // parameters.min_group_size)
    clusters = spherical_kmeans(units, distance, min(wanted, count), parameters.seed)
    unique = uniqueness_scores(distance, parameters.k)
    home = [0] * count
    medoids: list[int] = []
    for number, members in enumerate(clusters):
        medoids.append(_medoid(members, distance))
        for at in members:
            home[at] = number
    represent = [1.0 - distance[at][medoids[home[at]]] / 2.0 for at in range(count)]
    return GroupScores(distance, clusters, medoids, home, unique, represent)


def _judge_group(
    label: str | None,
    ordered: Sequence[OutlierSubject],
    missing: int,
    parameters: RepresentativenessParameters,
) -> RepresentativenessGroup:
    refusal = not_enough(len(ordered), parameters)
    if refusal is not None:
        return RepresentativenessGroup(
            label=label,
            status=RepresentativenessStatus.NOT_ENOUGH_VECTORS,
            reason=refusal,
            compared=0,
            missing=missing,
        )
    count = len(ordered)
    scores = group_scores(ordered, parameters)
    distance, clusters, medoids = scores.distance, scores.clusters, scores.medoids
    home, unique, represent = scores.home, scores.unique, scores.represent
    covered = sum(
        min(distance[at][one] for one in medoids) <= parameters.coverage_radius
        for at in range(count)
    )

    def unique_reason(at: int) -> str:
        return (
            f"mean cosine distance {unique[at]:.4f} to its {parameters.k} nearest neighbours: "
            "rarer than most, which is not a defect"
        )

    def represent_reason(at: int) -> str:
        return (
            f"{distance[at][medoids[home[at]]]:.4f} from the medoid of cluster {home[at]}: "
            "far from what the group typically looks like, which is not a defect"
        )

    shown = [
        RepresentativenessCluster(
            id=number,
            size=len(members),
            share=round(len(members) / count, 4),
            medoid=_row(
                ordered[medoids[number]],
                unique[medoids[number]],
                represent[medoids[number]],
                number,
                f"the medoid of cluster {number}: the member nearest the rest of it",
            ),
            mean_distance=round(
                math.fsum(distance[at][medoids[number]] for at in members) / len(members), 4
            ),
        )
        for number, members in enumerate(clusters)
    ]
    by_unique = sorted(range(count), key=lambda at: (-unique[at], at))[:EVIDENCE_CAP]
    by_distance = sorted(range(count), key=lambda at: (represent[at], at))[:EVIDENCE_CAP]
    return RepresentativenessGroup(
        label=label,
        status=RepresentativenessStatus.JUDGED,
        compared=count,
        missing=missing,
        coverage=round(covered / count, 4),
        clusters=tuple(shown),
        most_unique=tuple(
            _row(ordered[at], unique[at], represent[at], home[at], unique_reason(at))
            for at in by_unique
        ),
        least_represented=tuple(
            _row(ordered[at], unique[at], represent[at], home[at], represent_reason(at))
            for at in by_distance
        ),
        truncated=count > EVIDENCE_CAP,
    )


def too_many_to_score(current: int) -> str | None:
    """Why ``current`` vectors are too many to score, or ``None``."""
    if current <= OUTLIER_MAX_VECTORS:
        return None
    return (
        f"{current} current vectors exceed the {OUTLIER_MAX_VECTORS} one call scores, so none "
        "was read and nothing is scored"
    )


def assess_representativeness(
    *,
    subject_id: str,
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
    parameters: RepresentativenessParameters,
    current: Sequence[GroupedSubject],
    missing: Mapping[str | None, int],
    stale: int,
    refused: str | None = None,
) -> EmbeddingRepresentativenessReport:
    """The one place a report is built. ``missing`` counts the members with no current vector by
    group; ``refused`` is :func:`too_many_to_score`'s answer, when the vectors were not read
    (their values are then ignored and no group is listed)."""
    header = _Header(subject_id, model, kind, extraction, parameters, len(current), stale)
    absent = sum(missing.values())
    if refused is not None:
        return header.report(RepresentativenessStatus.TOO_MANY_VECTORS, refused, absent)
    comparable = usable([one.subject for one in current])
    group_of = {one.subject.name: one.group for one in current}
    members: dict[str | None, list[OutlierSubject]] = {}
    for subject in comparable:
        members.setdefault(group_of[subject.name], []).append(subject)
    judged = [
        _judge_group(
            label,
            sorted(members.get(label, ()), key=lambda one: one.name),
            missing.get(label, 0),
            parameters,
        )
        for label in members.keys() | missing.keys()
    ]
    judged.sort(key=lambda one: (-one.compared, one.label or ""))
    scored = {one.label for one in judged if one.status is RepresentativenessStatus.JUDGED}
    compared = [one for one in comparable if group_of[one.name] in scored]
    listed = judged[:EVIDENCE_CAP]
    return header.report(
        RepresentativenessStatus.JUDGED if scored else RepresentativenessStatus.NOT_ENOUGH_VECTORS,
        None
        if scored
        else f"no group has the {parameters.needed} comparable vectors needed: nothing is scored",
        absent,
        unusable=len(current) - len(comparable),
        compared=compared,
        groups_total=len(judged),
        groups=listed,
        truncated=len(judged) > EVIDENCE_CAP or any(one.truncated for one in listed),
    )


@dataclass(frozen=True, slots=True)
class _Header:
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: RepresentativenessParameters
    current: int
    stale: int

    def report(
        self,
        status: RepresentativenessStatus,
        reason: str | None,
        missing: int,
        *,
        unusable: int = 0,
        compared: Sequence[OutlierSubject] = (),
        groups_total: int = 0,
        groups: Sequence[RepresentativenessGroup] = (),
        truncated: bool = False,
    ) -> EmbeddingRepresentativenessReport:
        return EmbeddingRepresentativenessReport(
            subject_id=self.subject_id,
            model=self.model,
            kind=self.kind,
            extraction=self.extraction,
            parameters=self.parameters,
            status=status,
            reason=reason,
            current=self.current,
            stale=self.stale,
            unusable=unusable,
            compared=len(compared),
            missing=missing,
            digest=digest_of(compared),
            groups_total=groups_total,
            groups=tuple(groups),
            truncated=truncated,
        )
