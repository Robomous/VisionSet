# usage: from visionset.kernel.domain import ProjectionParameters
"""A reproducible two-dimensional projection of a dataset's stored vectors, for looking at them.

A projection is a picture, never a measurement: distance in the plane is not similarity, and no
caller may rank, filter or select by it. Similarity is the cosine of the stored vectors, which the
embedding reports and the vector index answer.

**Method.** ``pca`` is principal component analysis of the unit-normalised vectors, in pure
Python: the pairwise cosine distances give the Gram matrix, which is double-centred, and its two
leading eigenvectors are found by power iteration from a seeded start. No numerical library is
involved, so the same input, seed and version give the same coordinates on every platform. The
sign of a component is fixed, since eigenvectors are only defined up to it: the entry of largest
magnitude (the lowest position on a tie) is positive. UMAP is a nonlinear method this module does
not ship; it would need a dependency decision first.

**Bounded sampling.** At most ``limit`` vectors are projected, because every pair is compared.
When more are current, a seeded sample is drawn: with region vectors every class first gets
``min_per_class`` of its members (all of them when it has fewer), so rare classes survive, and the
rest is filled uniformly from what remains. Subjects are ordered by name and the only randomness is
a SplitMix64 stream, so the sample is reproducible too.

**Quality.** ``trustworthiness`` (Venna and Kaski) is computed exactly on the sample: 1 when every
point's ``k`` nearest neighbours in the plane were among its ``k`` nearest in the vectors, lower as
false neighbours intrude, weighted by how far they ranked. ``explained_variance_ratio`` is the
share of the vectors' variance each component carries.
"""

from __future__ import annotations

import hashlib
import math
import platform
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from operator import mul
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from visionset import __version__
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_evidence import EMBEDDING_EVIDENCE_VERSION
from visionset.kernel.domain.embedding_outliers import (
    OUTLIER_MAX_VECTORS,
    OutlierSubject,
    cosine_distances,
    unit_of,
    usable,
)
from visionset.kernel.domain.embedding_region import RegionExtraction
from visionset.kernel.domain.embedding_representativeness import Draws, GroupedSubject
from visionset.kernel.errors import InvalidProjectionParameters

EMBEDDING_PROJECTION_VERSION: Final = 1
"""Bumped when a field, a score or a status is removed, renamed or changes meaning."""

ALGORITHM: Final = "pca-gram-power-iteration/1"
"""Names the arithmetic: a change that can move a coordinate gets a new number."""

SAMPLE_SALT: Final = 0x2545F4914F6CDD1D
START_SALT: Final = 0x1B873593
POWER_ITERATIONS: Final = 300
POWER_TOLERANCE: Final = 1e-9
AMBIGUITY: Final = 1e-6
"""Relative gap between neighbouring leading variances below which an axis is ambiguous."""
_NO_VARIANCE: Final = 1e-12
_PLACES: Final = 6

PROJECTION_NOTE: Final = (
    "A read-only picture of stored vectors in two dimensions. Distance in the plane is not "
    "similarity: points close here may be far apart in the vectors and the reverse, so never rank, "
    "filter or select by it; use the embedding reports for similarity. Nothing in the dataset was "
    "changed."
)


class ProjectionMethod(StrEnum):
    PCA = "pca"


class ProjectionStatus(StrEnum):
    PROJECTED = "projected"
    NOT_ENOUGH_VECTORS = "not_enough_vectors"


# name -> (lowest allowed, highest allowed)
_RANGES: Final[dict[str, tuple[int, int]]] = {
    "limit": (3, OUTLIER_MAX_VECTORS),
    "k": (1, 50),
    "seed": (0, 2**31 - 1),
    "min_per_class": (0, OUTLIER_MAX_VECTORS),
}


class ProjectionParameters(BaseModel):
    """How vectors are sampled and projected. Every field has a default.

    ``min_per_class`` of ``None`` means 1 for region vectors; whole-image vectors have no class, so
    a value there is refused. ``k`` is the neighbourhood size of the trustworthiness score and
    needs ``limit >= 2k + 1`` for the score to be defined.

    Raises:
        InvalidProjectionParameters: an unknown ``method``, a value outside its range, or a
            ``limit`` too small for ``k``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    method: ProjectionMethod = ProjectionMethod.PCA
    limit: int = OUTLIER_MAX_VECTORS
    k: int = 5
    seed: int = 0
    min_per_class: int | None = None

    @field_validator("method", mode="before")
    @classmethod
    def _known_method(cls, value: object) -> object:
        if isinstance(value, ProjectionMethod):
            return value
        if value not in [one.value for one in ProjectionMethod]:
            offered = ", ".join(one.value for one in ProjectionMethod)
            raise InvalidProjectionParameters(
                f"method {value!r} is not offered; the only method is {offered}"
            )
        return value

    @model_validator(mode="after")
    def _in_range(self) -> ProjectionParameters:
        for name, (low, high) in _RANGES.items():
            value = getattr(self, name)
            if value is not None and not low <= value <= high:
                raise InvalidProjectionParameters(
                    f"{name} must be between {low} and {high}, not {value}"
                )
        if self.limit < 2 * self.k + 1:
            raise InvalidProjectionParameters(
                f"k={self.k} needs limit of at least {2 * self.k + 1}, not {self.limit}"
            )
        return self

    @classmethod
    def overriding(cls, **given: object) -> ProjectionParameters:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )

    def for_kind(self, kind: EmbeddingSubjectKind) -> ProjectionParameters:
        """These parameters with the default class minimum resolved for ``kind``."""
        if kind is EmbeddingSubjectKind.REGION:
            return (
                self
                if self.min_per_class is not None
                else self.model_copy(update={"min_per_class": 1})
            )
        if self.min_per_class is not None:
            raise InvalidProjectionParameters(
                "min_per_class needs kind region: a whole-image vector has no single class"
            )
        return self


class ProjectionPoint(BaseModel):
    """One projected vector, with the identity that maps a selection back to its occurrence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None
    key: str
    label_class: str | None = None
    x: float
    y: float


class ProjectionClass(BaseModel):
    """One class among the current region vectors: ``members`` is how many are current, and
    ``projected`` how many of them are points on the plane, so after the draw and after the
    vectors that could not be compared were dropped."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    members: int = Field(ge=1)
    projected: int = Field(ge=0)


class ProjectionQuality(BaseModel):
    """How faithfully the plane keeps the vectors' neighbourhoods, on the sample.

    ``converged`` is false when power iteration stopped at its cap, or when the variances of two
    neighbouring components among the leading three are within :data:`AMBIGUITY` of equal, so an
    axis is only defined up to a rotation and depends on ``seed``. It stays deterministic.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    k: int = Field(ge=1)
    trustworthiness: float = Field(ge=0, le=1)
    explained_variance_ratio: tuple[float, float]
    converged: bool


class ProjectionRuntime(BaseModel):
    """What produced the coordinates; a different value may move them."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    visionset: str
    python: str
    algorithm: str


def _runtime() -> ProjectionRuntime:
    return ProjectionRuntime(
        visionset=__version__, python=platform.python_version(), algorithm=ALGORITHM
    )


class EmbeddingProjectionReport(BaseModel):
    """A projection of a dataset's trunk vectors, read-only.

    ``current`` counts every current vector of the kind; ``sampled`` how many of them were drawn,
    of which ``unusable`` could not be compared and ``compared`` were projected. ``stale`` and
    ``missing`` mean what they do in the other embedding reports. ``digest`` hashes the compared
    subjects, each named with the key that holds its model and content and, for region vectors,
    its class: a projection whose digest differs from a fresh one is stale. ``guaranteed_classes``
    is how many classes were guaranteed ``min_per_class`` members in the sample (region vectors
    only); fewer than the classes when they outnumbered ``limit``. ``points`` are in
    subject-name order.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = EMBEDDING_PROJECTION_VERSION
    evidence_version: int = EMBEDDING_EVIDENCE_VERSION
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: ProjectionParameters
    read_only: bool = True
    note: str = PROJECTION_NOTE
    status: ProjectionStatus
    reason: str | None = None
    current: int = Field(ge=0)
    sampled: int = Field(ge=0)
    stale: int = Field(ge=0)
    unusable: int = Field(ge=0)
    compared: int = Field(ge=0)
    missing: int = Field(ge=0)
    digest: str
    guaranteed_classes: int | None = None
    runtime: ProjectionRuntime
    points: tuple[ProjectionPoint, ...] = ()
    classes: tuple[ProjectionClass, ...] = ()
    quality: ProjectionQuality | None = None


def _draw(pool: list[int], size: int, draws: Draws) -> list[int]:
    """``size`` of ``pool`` by a seeded partial Fisher-Yates shuffle; the pool is reordered."""
    for at in range(size):
        other = at + draws.below(len(pool) - at)
        pool[at], pool[other] = pool[other], pool[at]
    return pool[:size]


@dataclass(frozen=True, slots=True)
class ProjectionSample:
    """The names drawn, and how many classes were guaranteed their minimum."""

    names: set[str]
    guaranteed_classes: int


def sample_names(
    entries: Sequence[tuple[str, str | None]],
    parameters: ProjectionParameters,
    *,
    strict: bool = True,
) -> ProjectionSample:
    """The subjects to project, among ``(name, class)`` entries.

    Everything when there are at most ``limit``; otherwise each class's minimum, then a uniform
    fill. Names are unique. With ``strict`` false, the minimum is a default: when the classes
    cannot all be owed it within ``limit``, a seeded subset of them (the order drawn, then as many
    as fit) is, and the rest are sampled like everything else.

    Raises:
        InvalidProjectionParameters: with ``strict``, the class minimums alone exceed ``limit``.
    """
    ordered = sorted(entries)
    strata: dict[str, list[int]] = {}
    for at, (_, label) in enumerate(ordered):
        if label is not None:
            strata.setdefault(label, []).append(at)
    if len(ordered) <= parameters.limit:
        return ProjectionSample({name for name, _ in ordered}, len(strata))
    draws = Draws(parameters.seed ^ SAMPLE_SALT)
    minimum = parameters.min_per_class or 0
    owed = {label: min(minimum, len(members)) for label, members in strata.items()}
    guaranteed = sorted(strata)
    if sum(owed.values()) > parameters.limit:
        if strict:
            lower = "lower min_per_class"
            if parameters.limit < OUTLIER_MAX_VECTORS:
                lower = f"raise the limit (at most {OUTLIER_MAX_VECTORS}) or {lower}"
            raise InvalidProjectionParameters(
                f"min_per_class={minimum} over {len(strata)} class(es) needs "
                f"{sum(owed.values())} vectors, more than limit={parameters.limit}: {lower}"
            )
        guaranteed, room = [], parameters.limit
        for at in _draw(list(range(len(strata))), len(strata), draws):
            label = sorted(strata)[at]
            if owed[label] > room:
                break
            guaranteed.append(label)
            room -= owed[label]
    chosen: set[int] = set()
    for label in sorted(guaranteed):
        chosen.update(_draw(list(strata[label]), owed[label], draws))
    rest = [at for at in range(len(ordered)) if at not in chosen]
    chosen.update(_draw(rest, parameters.limit - len(chosen), draws))
    return ProjectionSample({ordered[at][0] for at in chosen}, len(guaranteed))


def _centred_gram(distance: Sequence[Sequence[float]]) -> list[list[float]]:
    count = len(distance)
    gram = [[1.0 - apart for apart in row] for row in distance]
    rows = [math.fsum(row) / count for row in gram]
    grand = math.fsum(rows) / count
    return [[gram[i][j] - rows[i] - rows[j] + grand for j in range(count)] for i in range(count)]


def _norm(vector: Sequence[float]) -> float:
    return math.sqrt(math.fsum(value * value for value in vector))


def _times(matrix: Sequence[Sequence[float]], vector: Sequence[float]) -> list[float]:
    return [sum(map(mul, row, vector)) for row in matrix]


def _without(vector: list[float], found: Sequence[Sequence[float]]) -> list[float]:
    for basis in found:
        along = math.fsum(map(mul, vector, basis))
        vector = [value - along * unit for value, unit in zip(vector, basis, strict=True)]
    return vector


def _fixed_sign(vector: list[float]) -> list[float]:
    at = max(range(len(vector)), key=lambda one: (round(abs(vector[one]), 9), -one))
    return [-value for value in vector] if vector[at] < 0 else vector


def _components(
    matrix: Sequence[Sequence[float]], count: int, seed: int
) -> tuple[list[tuple[float, list[float]]], bool]:
    """The leading ``count`` eigenpairs of a positive semi-definite matrix, by power iteration
    from a seeded start with the earlier eigenvectors projected out; and whether all converged."""
    size = len(matrix)
    draws = Draws(seed)
    found: list[list[float]] = []
    pairs: list[tuple[float, list[float]]] = []
    converged = True
    for _ in range(count):
        vector = _without([draws.unit() - 0.5 for _ in range(size)], found)
        length = _norm(vector)
        vector = [value / length for value in vector]
        for _ in range(POWER_ITERATIONS):
            pushed = _without(_times(matrix, vector), found)
            length = _norm(pushed)
            if length < _NO_VARIANCE:
                break
            pushed = [value / length for value in pushed]
            moved = _norm([a - b for a, b in zip(pushed, vector, strict=True)])
            vector = pushed
            if moved < POWER_TOLERANCE:
                break
        else:
            converged = False
        vector = _fixed_sign(vector)
        value = math.fsum(map(mul, _times(matrix, vector), vector))
        found.append(vector)
        pairs.append((max(value, 0.0), vector))
    return pairs, converged


def _ambiguous(variances: Sequence[float]) -> bool:
    """Whether two neighbouring leading variances are too close for either axis to be defined."""
    return any(
        later > (1.0 - AMBIGUITY) * earlier and earlier > 0
        for earlier, later in zip(variances, variances[1:], strict=False)
    )


def trustworthiness(
    distance: Sequence[Sequence[float]], plane: Sequence[tuple[float, float]], k: int
) -> float:
    """Trustworthiness of ``plane`` as a layout of the points whose pairwise distances are
    ``distance``: 1 minus the rank-weighted share of false neighbours among the ``k`` nearest.

    Needs ``2k + 1`` points. Ties in either space go to the lower position.
    """
    count = len(distance)
    penalty = 0
    for one in range(count):
        others = [at for at in range(count) if at != one]
        by_vector = sorted(others, key=lambda at: (distance[one][at], at))
        rank = {at: place for place, at in enumerate(by_vector, start=1)}
        true_near = set(by_vector[:k])
        x, y = plane[one]
        by_plane = sorted(
            others,
            key=lambda at: (math.sqrt((plane[at][0] - x) ** 2 + (plane[at][1] - y) ** 2), at),
        )
        penalty += sum(rank[at] - k for at in by_plane[:k] if at not in true_near)
    return 1.0 - 2.0 * penalty / (count * k * (2 * count - 3 * k - 1))


def _flat(value: float) -> float:
    return round(value, _PLACES) + 0.0


def _digest(subjects: Sequence[OutlierSubject], group_of: Mapping[str, str | None]) -> str:
    """Which vectors were projected, and under which class, independent of order."""
    lines = sorted(
        one.name if group_of[one.name] is None else f"{one.name}\x00{group_of[one.name]}"
        for one in subjects
    )
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def too_few(compared: int, parameters: ProjectionParameters) -> str | None:
    """Why ``compared`` vectors cannot be projected and scored, or ``None``."""
    need = 2 * parameters.k + 1
    if compared >= need:
        return None
    return (
        f"{compared} comparable vector(s) is fewer than the {need} that k={parameters.k} needs "
        "to score a projection"
    )


def assess_projection(
    *,
    subject_id: str,
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
    parameters: ProjectionParameters,
    sampled: Sequence[GroupedSubject],
    population: int,
    population_classes: Mapping[str, int],
    missing: int,
    stale: int,
    guaranteed_classes: int | None = None,
) -> EmbeddingProjectionReport:
    """The one place a report is built. ``sampled`` are the drawn current vectors, ``population``
    how many were current before the draw and ``population_classes`` their class counts.

    Raises:
        InvalidProjectionParameters: a class minimum on whole-image vectors.
    """
    given = parameters.for_kind(kind)
    comparable = sorted(usable([one.subject for one in sampled]), key=lambda one: one.name)
    group_of = {one.subject.name: one.group for one in sampled}
    held = Counter(group_of[one.name] for one in comparable)
    classes = tuple(
        ProjectionClass(label=label, members=size, projected=held[label])
        for label, size in sorted(population_classes.items())
    )

    def report(
        status: ProjectionStatus,
        reason: str | None,
        points: tuple[ProjectionPoint, ...] = (),
        quality: ProjectionQuality | None = None,
    ) -> EmbeddingProjectionReport:
        return EmbeddingProjectionReport(
            subject_id=subject_id,
            model=model,
            kind=kind,
            extraction=extraction,
            parameters=given,
            status=status,
            reason=reason,
            current=population,
            sampled=len(sampled),
            stale=stale,
            unusable=len(sampled) - len(comparable),
            compared=len(comparable),
            missing=missing,
            digest=_digest(comparable, group_of),
            guaranteed_classes=guaranteed_classes,
            runtime=_runtime(),
            points=points,
            classes=classes,
            quality=quality,
        )

    reason = too_few(len(comparable), given)
    if reason is not None:
        return report(ProjectionStatus.NOT_ENOUGH_VECTORS, reason)
    distance = cosine_distances([unit_of(one.values) for one in comparable])
    gram = _centred_gram(distance)
    total = math.fsum(gram[at][at] for at in range(len(gram)))
    if total < _NO_VARIANCE:
        return report(
            ProjectionStatus.NOT_ENOUGH_VECTORS,
            "every vector points the same way once normalised: there is nothing to project",
        )
    pairs, converged = _components(gram, 3, given.seed ^ START_SALT)
    converged = converged and not _ambiguous([value for value, _ in pairs])
    scales = [math.sqrt(value) for value, _ in pairs]
    plane = [
        (scales[0] * pairs[0][1][at], scales[1] * pairs[1][1][at]) for at in range(len(comparable))
    ]
    return report(
        ProjectionStatus.PROJECTED,
        None,
        points=tuple(
            _point(one, group_of[one.name], x, y)
            for one, (x, y) in zip(comparable, plane, strict=True)
        ),
        quality=ProjectionQuality(
            k=given.k,
            trustworthiness=round(trustworthiness(distance, plane, given.k), 4),
            explained_variance_ratio=(
                round(pairs[0][0] / total, 4),
                round(pairs[1][0] / total, 4),
            ),
            converged=converged,
        ),
    )


def _point(subject: OutlierSubject, label: str | None, x: float, y: float) -> ProjectionPoint:
    return ProjectionPoint(
        asset_id=subject.asset_id,
        annotation_id=subject.annotation_id,
        occurrence_id=subject.occurrence_id,
        key=subject.key,
        label_class=label,
        x=_flat(x),
        y=_flat(y),
    )


__all__ = [
    "EMBEDDING_PROJECTION_VERSION",
    "PROJECTION_NOTE",
    "EmbeddingProjectionReport",
    "ProjectionClass",
    "ProjectionMethod",
    "ProjectionParameters",
    "ProjectionPoint",
    "ProjectionQuality",
    "ProjectionRuntime",
    "ProjectionStatus",
    "assess_projection",
    "sample_names",
    "trustworthiness",
]
