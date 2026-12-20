# usage: from visionset.kernel.domain import EmbeddingOutlierReport, OutlierParameters
"""Embedding outliers: stored vectors unlike their neighbours, a signal and never a defect.

Two local scores are computed for every vector, by brute force in pure Python over cosine
distance (one minus the cosine of the angle, so 0 to 2): the mean distance to its ``k`` nearest
neighbours, and the Local Outlier Factor, which divides its neighbours' local density by its
own. ``method`` chooses which score flags; both are always reported. Neighbours are ordered by
distance, then by subject id, so ties are broken the same way everywhere.

A group of fewer than ``k + 1`` vectors is not judged at all, and more than
:data:`OUTLIER_MAX_VECTORS` are refused unread: every pair is compared, so the time grows with
the square of the vectors.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from operator import mul
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.analytics import ANALYTICS_MAX_COMPARED_VECTORS
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_evidence import EMBEDDING_EVIDENCE_VERSION
from visionset.kernel.domain.embedding_region import RegionExtraction
from visionset.kernel.domain.quality import EVIDENCE_CAP, QualityLimits, QualitySeverity
from visionset.kernel.errors import InvalidOutlierParameters

EMBEDDING_OUTLIERS_VERSION: Final = 1
"""Bumped when a field, a score or a status is removed, renamed or changes meaning."""

OUTLIER_MAX_VECTORS: Final = ANALYTICS_MAX_COMPARED_VECTORS
"""The most vectors one call judges; above it nothing is read."""

_LRD_FLOOR: Final = 1e-10
"""Added to a mean reachability distance, so exact duplicates give a finite density."""


class OutlierMethod(StrEnum):
    LOF = "lof"
    KNN = "knn"


class OutlierStatus(StrEnum):
    JUDGED = "judged"
    NOT_ENOUGH_VECTORS = "not_enough_vectors"
    TOO_MANY_VECTORS = "too_many_vectors"


# name -> (lowest allowed, highest allowed)
_RANGES: Final[dict[str, tuple[float, float]]] = {
    "k": (1, 50),
    "max_lof": (1.0, 100.0),
    "max_knn_distance": (0.0, 2.0),
}


class OutlierParameters(BaseModel):
    """How vectors are judged. Every field has a default.

    Raises:
        InvalidOutlierParameters: a value outside its range or not finite.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    method: OutlierMethod = OutlierMethod.LOF
    k: int = 5
    max_lof: float = 1.5
    max_knn_distance: float = 0.5

    @model_validator(mode="after")
    def _in_range(self) -> OutlierParameters:
        for name, (low, high) in _RANGES.items():
            value = getattr(self, name)
            if not math.isfinite(value) or not low <= value <= high:
                raise InvalidOutlierParameters(
                    f"{name} must be between {low:g} and {high:g}, not {value}"
                )
        return self

    @classmethod
    def overriding(cls, **given: object) -> OutlierParameters:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        return cls.model_validate(
            {name: value for name, value in given.items() if value is not None}
        )


class EmbeddingOutlier(BaseModel):
    """One flagged vector, the subject it belongs to, and both of its scores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    annotation_id: UUID | None = None
    occurrence_id: UUID | None = None
    key: str
    severity: Literal[QualitySeverity.INFO] = QualitySeverity.INFO
    score: float
    knn_distance: float = Field(ge=0)
    lof: float = Field(ge=0)
    reason: str


class EmbeddingOutlierReport(BaseModel):
    """The embedding outliers of a dataset's trunk, read-only and without time.

    ``current`` counts the stored vectors of ``kind`` whose key is current under ``model``,
    ``stale`` those of ``kind`` that are not (excluded, never judged), and ``unusable`` the
    current ones that cannot be compared (all zero, or of a minority dimension). ``compared``
    is how many were judged: zero unless ``status`` is ``judged``. ``digest`` names exactly which
    vectors were compared (the hash of nothing when none was), so a rerun can tell the same
    input from a changed one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = EMBEDDING_OUTLIERS_VERSION
    evidence_version: int = EMBEDDING_EVIDENCE_VERSION
    subject_id: str
    model: EmbeddingModel
    kind: EmbeddingSubjectKind
    extraction: RegionExtraction
    parameters: OutlierParameters
    status: OutlierStatus
    reason: str | None = None
    current: int = Field(ge=0)
    stale: int = Field(ge=0)
    unusable: int = Field(ge=0)
    compared: int = Field(ge=0)
    digest: str
    flagged: int = Field(ge=0)
    outliers: tuple[EmbeddingOutlier, ...] = ()
    truncated: bool = False
    limits: QualityLimits = QualityLimits()


@dataclass(frozen=True, slots=True)
class OutlierSubject:
    """One current vector: whose it is, its key, and its values."""

    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    key: str
    values: Sequence[float]

    @property
    def name(self) -> str:
        return f"{self.asset_id}:{self.annotation_id or ''}:{self.key}"


@dataclass(frozen=True, slots=True)
class OutlierScores:
    knn_distance: float
    lof: float


def outlier_scores(vectors: Sequence[Sequence[float]], k: int) -> list[OutlierScores]:
    """The mean k-nearest-neighbour cosine distance and the LOF of every vector, in order.

    Every vector is non-zero and of one dimension; there are more than ``k`` of them. The
    caller orders the vectors, and that order breaks distance ties.
    """
    count = len(vectors)
    distance = cosine_distances([unit_of(one) for one in vectors])
    neighbours = [nearest(distance[one], one, k) for one in range(count)]
    reach = [distance[one][neighbours[one][-1]] for one in range(count)]
    density = [
        1.0
        / (
            math.fsum(max(reach[other], distance[one][other]) for other in neighbours[one]) / k
            + _LRD_FLOOR
        )
        for one in range(count)
    ]
    return [
        OutlierScores(
            knn_distance=math.fsum(distance[one][other] for other in neighbours[one]) / k,
            lof=math.fsum(density[other] for other in neighbours[one]) / k / density[one],
        )
        for one in range(count)
    ]


def cosine_distances(units: Sequence[Sequence[float]]) -> list[list[float]]:
    """Every pairwise cosine distance of unit vectors: symmetric, zero on the diagonal."""
    count = len(units)
    distance = [[0.0] * count for _ in range(count)]
    for left in range(count):
        for right in range(left + 1, count):
            apart = max(0.0, 1.0 - math.fsum(map(mul, units[left], units[right])))
            distance[left][right] = distance[right][left] = apart
    return distance


def nearest(row: list[float], one: int, k: int) -> list[int]:
    """The ``k`` indices nearest ``one``, by distance and then by index."""
    return sorted((at for at in range(len(row)) if at != one), key=lambda at: (row[at], at))[:k]


def usable(subjects: Sequence[OutlierSubject]) -> list[OutlierSubject]:
    """The subjects that can be compared: non-zero, of the dimension most have (the smaller on
    a tie). A zero vector has no direction, and two dimensions cannot be compared."""
    directed = [one for one in subjects if any(value != 0.0 for value in one.values)]
    sizes = Counter(len(one.values) for one in directed)
    if not sizes:
        return []
    kept = min(sizes, key=lambda size: (-sizes[size], size))
    return [one for one in directed if len(one.values) == kept]


def unit_of(values: Sequence[float]) -> tuple[float, ...]:
    norm = math.sqrt(math.fsum(value * value for value in values))
    return tuple(value / norm for value in values)


def digest_of(subjects: Sequence[OutlierSubject]) -> str:
    """Which vectors were judged, independent of order."""
    lines = sorted(one.name for one in subjects)
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _reason(method: OutlierMethod, scores: OutlierScores, parameters: OutlierParameters) -> str:
    if method is OutlierMethod.LOF:
        said = (
            f"local outlier factor {scores.lof:.4f} is above {parameters.max_lof:g}: its "
            f"{parameters.k} nearest neighbours sit closer to their own neighbours than to it"
        )
    else:
        said = (
            f"mean cosine distance {scores.knn_distance:.4f} to its {parameters.k} nearest "
            f"neighbours is above {parameters.max_knn_distance:g}"
        )
    return f"{said}. A signal, not a confirmed defect."


def flagged(scores: OutlierScores, parameters: OutlierParameters) -> bool:
    if parameters.method is OutlierMethod.LOF:
        return scores.lof > parameters.max_lof
    return scores.knn_distance > parameters.max_knn_distance


def method_score(scores: OutlierScores, parameters: OutlierParameters) -> float:
    """The score ``parameters.method`` flags by."""
    return scores.lof if parameters.method is OutlierMethod.LOF else scores.knn_distance


def scored_subjects(
    subjects: Sequence[OutlierSubject], parameters: OutlierParameters
) -> tuple[str | None, list[tuple[OutlierSubject, OutlierScores]]]:
    """Every subject with both of its scores, in name order; or why none can be scored.

    ``subjects`` are usable: non-zero, of one dimension, at most :data:`OUTLIER_MAX_VECTORS`.
    """
    needed = parameters.k + 1
    if len(subjects) < needed:
        return (
            f"{len(subjects)} comparable vector(s) cannot be judged with k={parameters.k}: at "
            f"least {needed} are needed, so nothing is flagged",
            [],
        )
    ordered = sorted(subjects, key=lambda one: one.name)
    scores = outlier_scores([one.values for one in ordered], parameters.k)
    return None, list(zip(ordered, scores, strict=True))


def judge_outliers(
    subjects: Sequence[OutlierSubject], parameters: OutlierParameters
) -> tuple[OutlierStatus, str | None, list[EmbeddingOutlier]]:
    """Every flagged subject, highest score first, uncapped; or why none was judged.

    ``subjects`` are usable: non-zero, of one dimension, at most :data:`OUTLIER_MAX_VECTORS`.
    """
    refusal, scored = scored_subjects(subjects, parameters)
    if refusal is not None:
        return OutlierStatus.NOT_ENOUGH_VECTORS, refusal, []
    found: list[EmbeddingOutlier] = []
    for subject, scores in scored:
        if not flagged(scores, parameters):
            continue
        score = method_score(scores, parameters)
        found.append(
            EmbeddingOutlier(
                asset_id=subject.asset_id,
                annotation_id=subject.annotation_id,
                occurrence_id=subject.occurrence_id,
                key=subject.key,
                score=round(score, 4),
                knn_distance=round(scores.knn_distance, 4),
                lof=round(scores.lof, 4),
                reason=_reason(parameters.method, scores, parameters),
            )
        )
    found.sort(key=lambda one: (-one.score, str(one.asset_id), str(one.annotation_id), one.key))
    return OutlierStatus.JUDGED, None, found


def too_many(current: int) -> str | None:
    """Why ``current`` vectors are too many to judge, or ``None``."""
    if current <= OUTLIER_MAX_VECTORS:
        return None
    return (
        f"{current} current vectors exceed the {OUTLIER_MAX_VECTORS} one call judges, so none "
        "was read and nothing is flagged"
    )


def assess_outliers(
    *,
    subject_id: str,
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
    parameters: OutlierParameters,
    current: Sequence[OutlierSubject],
    stale: int,
    refused: str | None = None,
) -> EmbeddingOutlierReport:
    """The one place a report is built. ``refused`` is :func:`too_many`'s answer, when the
    vectors of ``current`` were not read (their values are then ignored)."""
    status: OutlierStatus
    reason: str | None
    found: list[EmbeddingOutlier]
    compared: list[OutlierSubject]
    if refused is not None:
        status, reason, found, compared, unusable = (
            OutlierStatus.TOO_MANY_VECTORS,
            refused,
            [],
            [],
            0,
        )
    else:
        compared = usable(current)
        unusable = len(current) - len(compared)
        status, reason, found = judge_outliers(compared, parameters)
        if status is not OutlierStatus.JUDGED:
            compared = []
    return EmbeddingOutlierReport(
        subject_id=subject_id,
        model=model,
        kind=kind,
        extraction=extraction,
        parameters=parameters,
        status=status,
        reason=reason,
        current=len(current),
        stale=stale,
        unusable=unusable,
        compared=len(compared),
        digest=digest_of(compared),
        flagged=len(found),
        outliers=tuple(found[:EVIDENCE_CAP]),
        truncated=len(found) > EVIDENCE_CAP,
    )
