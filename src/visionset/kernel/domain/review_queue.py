# usage: from visionset.kernel.domain import ReviewEvidence, ReviewQueueParameters
"""A review queue: supplied review candidates ranked for a person to look at, never a change.

A candidate is a review task the caller already holds evidence for - a suspect label, a
suggested missing object, or one of its own - naming a dataset member's asset or a frame
occurrence of one. Nothing here runs a model, labels, or moves any state.

The queue is built greedily, ``size`` items at most. At each step every open candidate gets three
components, each normalized on its own to [0, 1]:

- **uncertainty**: entropy or margin of a full class distribution when the candidate carries
  one, otherwise a stated proxy (the evidence's disagreement, else one minus a reported
  confidence), min-max normalized over the eligible candidates;
- **diversity**: the distance to the nearest item already queued, divided by the largest such
  distance among the open candidates (greedy k-center); 1 for every candidate at the first step;
- **coverage**: how many of the candidate's class and group (its sequence, or its asset when it
  is in none) the queue does not hold yet, divided by the most any open candidate adds.

The weighted mean of the three decides; equal scores go to the candidate earlier in a seeded
permutation of the keys. ``max_per_class`` and ``max_per_sequence`` cap what the queue takes.
Candidates a person already reviewed are left out unless explicitly reopened.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.embedding_representativeness import Draws
from visionset.kernel.domain.missing_annotations import MissingAnnotationReport, MissingKind
from visionset.kernel.domain.names import NAME_MAX_LENGTH
from visionset.kernel.domain.suspect_annotations import SuspectAnnotationReport
from visionset.kernel.errors import InvalidReviewQueueParameters

REVIEW_QUEUE_VERSION: Final = 1
"""Bumped when a field, a component or a score is removed, renamed or changes meaning."""

MAX_REVIEW_CANDIDATES: Final = 10_000
"""Candidates, and separately reviewed keys, one queue weighs at most."""

MAX_QUEUE_SIZE: Final = 500
MAX_WEIGHT: Final = 1_000.0
MAX_DISTRIBUTION_CLASSES: Final = 1_000
DISTRIBUTION_TOLERANCE: Final = 1e-3
"""How far a full class distribution's probabilities may sum from 1."""

KEY_MAX_LENGTH: Final = 1_024
_PRECISION: Final = 9

READ_ONLY_NOTE: Final = (
    "A ranking to review: nothing was labeled, and no asset, batch, job or annotation changed. "
    "Every item is a candidate, not a confirmed error."
)
_A_CANDIDATE: Final = " A candidate to review, not a confirmed error."

Key = Annotated[str, Field(min_length=1, max_length=KEY_MAX_LENGTH)]


class UncertaintyMethod(StrEnum):
    ENTROPY = "entropy"
    MARGIN = "margin"


class UncertaintySource(StrEnum):
    """Where a candidate's uncertainty came from, in the order they are tried."""

    ENTROPY = "entropy"
    MARGIN = "margin"
    DISAGREEMENT = "disagreement"
    CONFIDENCE = "confidence"
    NONE = "none"


class DistanceBasis(StrEnum):
    #: Cosine distance of the two assets' stored whole-image vectors, halved.
    VECTOR = "vector"
    #: The share of asset, class and group the two candidates differ in.
    CATEGORICAL = "categorical"


class ReviewWeights(BaseModel):
    """How much each component counts. At least one is above 0.

    Raises:
        InvalidReviewQueueParameters: a weight below 0, above ``MAX_WEIGHT`` or not finite, or
            every weight 0.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    uncertainty: float = 1.0
    diversity: float = 1.0
    coverage: float = 1.0

    @model_validator(mode="after")
    def _usable(self) -> ReviewWeights:
        for name in ReviewWeights.model_fields:
            value = getattr(self, name)
            if not math.isfinite(value) or not 0.0 <= value <= MAX_WEIGHT:
                raise InvalidReviewQueueParameters(
                    f"weight {name} must be in [0, {MAX_WEIGHT:g}], not {value}"
                )
        if self.total() <= 0.0:
            raise InvalidReviewQueueParameters("at least one weight must be above 0")
        return self

    def total(self) -> float:
        return self.uncertainty + self.diversity + self.coverage


_RANGES: Final[dict[str, tuple[int, int]]] = {
    "size": (1, MAX_QUEUE_SIZE),
    "seed": (0, 2**31 - 1),
    "max_per_class": (1, MAX_REVIEW_CANDIDATES),
    "max_per_sequence": (1, MAX_REVIEW_CANDIDATES),
}


class ReviewQueueParameters(BaseModel):
    """How a queue is built. Every field has a default, none of it calibrated.

    Raises:
        InvalidReviewQueueParameters: a value outside its range, or an unusable weight.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    size: int = 50
    weights: ReviewWeights = ReviewWeights()
    seed: int = 0
    uncertainty: UncertaintyMethod = UncertaintyMethod.ENTROPY
    max_per_class: int | None = None
    max_per_sequence: int | None = None

    @model_validator(mode="after")
    def _in_range(self) -> ReviewQueueParameters:
        for name, (low, high) in _RANGES.items():
            value = getattr(self, name)
            if value is not None and not low <= value <= high:
                raise InvalidReviewQueueParameters(
                    f"{name} must be between {low} and {high}, not {value}"
                )
        return self

    @classmethod
    def overriding(
        cls,
        *,
        uncertainty_weight: float | None = None,
        diversity_weight: float | None = None,
        coverage_weight: float | None = None,
        **given: object,
    ) -> ReviewQueueParameters:
        """The defaults, with every value the caller gave (``None`` means not given)."""
        values: dict[str, object] = {
            name: value for name, value in given.items() if value is not None
        }
        weights = {
            name: value
            for name, value in (
                ("uncertainty", uncertainty_weight),
                ("diversity", diversity_weight),
                ("coverage", coverage_weight),
            )
            if value is not None
        }
        if weights:
            values["weights"] = ReviewWeights.model_validate(weights)
        return cls.model_validate(values)


class ReviewCandidate(BaseModel):
    """One review task and the evidence for it.

    ``unit_id`` is a dataset member's asset id or a frame occurrence of one; ``annotation_id``
    the stored label it is about, if any. ``probabilities`` is a full class distribution: at
    least two classes, summing to 1 within ``DISTRIBUTION_TOLERANCE``. ``disagreement`` is how
    strongly the evidence disagrees with what is stored, in [0, 1]; ``confidence`` a model's
    reported confidence in its own label.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    key: Key
    kind: str = Field(min_length=1, max_length=64)
    unit_id: UUID
    annotation_id: UUID | None = None
    label_class: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    model: str | None = Field(default=None, min_length=1, max_length=NAME_MAX_LENGTH)
    probabilities: dict[str, float] | None = None
    disagreement: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    reason: str | None = Field(default=None, max_length=2_000)

    @model_validator(mode="after")
    def _full_distribution(self) -> ReviewCandidate:
        given = self.probabilities
        if given is None:
            return self
        if not 2 <= len(given) <= MAX_DISTRIBUTION_CLASSES:
            raise ValueError(
                f"probabilities must name 2 to {MAX_DISTRIBUTION_CLASSES} classes, not {len(given)}"
            )
        for name, value in given.items():
            if not 1 <= len(name) <= NAME_MAX_LENGTH:
                raise ValueError(f"probabilities name classes of 1 to {NAME_MAX_LENGTH} characters")
            if not (math.isfinite(value) and 0.0 <= value <= 1.0):
                raise ValueError(f"probability of {name} must be in [0, 1], not {value}")
        total = math.fsum(given.values())
        if abs(total - 1.0) > DISTRIBUTION_TOLERANCE:
            raise ValueError(
                f"probabilities must sum to 1 within {DISTRIBUTION_TOLERANCE:g}, not {total:.6g}: "
                "a full class distribution"
            )
        return self


class ReviewSource(BaseModel):
    """A report candidates were taken from: what it was, and whether its list was cut."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    version: int = Field(ge=1)
    subject_id: str = Field(min_length=1, max_length=NAME_MAX_LENGTH)
    count: int = Field(ge=0)
    listed: int = Field(ge=0)
    truncated: bool


class ReviewEvidence(BaseModel):
    """What one queue weighs: the candidates, and which of them a person already reviewed.

    Keys are distinct. A ``reviewed`` key is left out of the queue unless it is in ``reopen``
    or ``reopen_all`` is set; every ``reopen`` key must be a ``reviewed`` one.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    candidates: tuple[ReviewCandidate, ...] = Field(default=(), max_length=MAX_REVIEW_CANDIDATES)
    reviewed: tuple[Key, ...] = Field(default=(), max_length=MAX_REVIEW_CANDIDATES)
    reopen: tuple[Key, ...] = Field(default=(), max_length=MAX_REVIEW_CANDIDATES)
    reopen_all: bool = False
    sources: tuple[ReviewSource, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def _consistent(self) -> ReviewEvidence:
        keys = [one.key for one in self.candidates]
        if len(keys) != len(set(keys)):
            raise ValueError("candidate keys must be distinct")
        stray = sorted(set(self.reopen) - set(self.reviewed))
        if stray:
            raise ValueError(f"reopen names keys that were not reviewed: {stray[:3]}")
        return self

    def unit_ids(self) -> set[UUID]:
        return {one.unit_id for one in self.candidates}

    def digest(self) -> str:
        """The supplied evidence, independent of the order it was given in."""
        document = {
            "candidates": [
                one.model_dump(mode="json") for one in sorted(self.candidates, key=_key_of)
            ],
            "reviewed": sorted(set(self.reviewed)),
            "reopen": sorted(set(self.reopen)),
            "reopen_all": self.reopen_all,
            "sources": sorted(
                (one.model_dump(mode="json") for one in self.sources),
                key=lambda one: json.dumps(one, sort_keys=True),
            ),
        }
        return _sha256(document)


def _key_of(one: ReviewCandidate) -> str:
    return one.key


def _sha256(document: object) -> str:
    return hashlib.sha256(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


class ReviewComponents(BaseModel):
    """The three normalized components an item was ranked on, each in [0, 1]."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uncertainty: float = Field(ge=0.0, le=1.0)
    diversity: float = Field(ge=0.0, le=1.0)
    coverage: float = Field(ge=0.0, le=1.0)


class ReviewItem(BaseModel):
    """One queued candidate, at its rank, with why it is there. Never a confirmed error.

    ``uncertainty`` is the raw value before normalization and ``uncertainty_source`` where it
    came from. ``distance`` is to the nearest item queued before it (null for the first), on
    ``distance_basis``. ``tied`` says another open candidate scored the same and the seeded
    order decided.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    rank: int = Field(ge=1)
    key: str
    kind: str
    unit_id: UUID
    asset_id: UUID
    annotation_id: UUID | None
    annotation_revision: str | None
    sequence_id: UUID | None
    label_class: str
    model: str | None
    score: float = Field(ge=0.0, le=1.0)
    components: ReviewComponents
    uncertainty: float = Field(ge=0.0, le=1.0)
    uncertainty_source: UncertaintySource
    distance: float | None = Field(ge=0.0, le=1.0)
    distance_basis: DistanceBasis | None
    adds_class: bool
    adds_group: bool
    tied: bool
    reopened: bool
    reason: str
    evidence: str | None


class ReviewQueue(BaseModel):
    """A ranked review queue over a dataset's trunk, read-only and without time.

    ``workspace_revision`` digests what was read from the workspace (each candidate's asset,
    label revision and sequence, and the vectors used); ``evidence_revision`` digests the
    supplied evidence. Equal revisions and parameters give an equal queue. Of ``candidates``,
    ``gone`` name a label no longer stored on their asset, ``reviewed_excluded`` were reviewed
    and not reopened, and the rest are ``eligible``; ``reopened`` of those were reviewed.
    ``queued`` are listed in ``items``; ``remaining`` were not, ``held_by_quota`` of them
    because a cap stopped the queue before ``size``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = REVIEW_QUEUE_VERSION
    subject_id: str
    parameters: ReviewQueueParameters
    note: str = READ_ONLY_NOTE
    workspace_revision: str
    evidence_revision: str
    sources: tuple[ReviewSource, ...] = ()
    embedding_model: EmbeddingModel | None = None
    vectors: int = Field(ge=0)
    vector_reason: str | None = None
    candidates: int = Field(ge=0)
    gone: int = Field(ge=0)
    reviewed_excluded: int = Field(ge=0)
    eligible: int = Field(ge=0)
    reopened: int = Field(ge=0)
    queued: int = Field(ge=0)
    remaining: int = Field(ge=0)
    held_by_quota: int = Field(ge=0)
    ties: int = Field(ge=0)
    uncertainty_sources: dict[str, int]
    items: tuple[ReviewItem, ...] = ()


@dataclass(frozen=True, slots=True)
class PlacedCandidate:
    """A candidate where the workspace holds it now."""

    candidate: ReviewCandidate
    asset_id: UUID
    sequence_id: UUID | None
    annotation_revision: str | None


def review_evidence(
    *,
    candidates: Sequence[ReviewCandidate] = (),
    suspect: SuspectAnnotationReport | None = None,
    missing: MissingAnnotationReport | None = None,
    reviewed: Sequence[str] = (),
    reopen: Sequence[str] = (),
    reopen_all: bool = False,
) -> ReviewEvidence:
    """Queue input from the candidates given and what a suspect and a missing report list.

    A finding or a suggestion becomes a candidate whose ``disagreement`` is its score. A
    ``reviewed_negative`` suggestion contradicts what a person stated, so its key is added to
    ``reviewed``: it is left out unless reopened. Only what a report lists is taken; a cut list
    is recorded in ``sources``.

    Raises:
        pydantic.ValidationError: a key given twice, or a ``reopen`` key that is not reviewed.
    """
    found = list(candidates)
    stated = list(reviewed)
    sources: list[ReviewSource] = []
    if suspect is not None:
        sources.append(
            ReviewSource(
                name="suspect_annotations",
                version=suspect.version,
                subject_id=suspect.subject_id,
                count=suspect.count,
                listed=len(suspect.findings),
                truncated=suspect.truncated,
            )
        )
        found.extend(
            ReviewCandidate(
                key=f"suspect/{one.kind.value}/{one.model or '-'}/{one.annotation_id}/"
                f"{one.related_id}",
                kind=f"suspect_{one.kind.value}",
                unit_id=one.unit_id,
                annotation_id=one.annotation_id,
                label_class=one.label_class,
                model=one.model,
                disagreement=one.score,
                reason=one.reason,
            )
            for one in suspect.findings
        )
    if missing is not None:
        sources.append(
            ReviewSource(
                name="missing_annotations",
                version=missing.version,
                subject_id=missing.subject_id,
                count=missing.count,
                listed=len(missing.suggestions),
                truncated=missing.truncated,
            )
        )
        for one in missing.suggestions:
            key = f"missing/{one.model}/{one.prediction_id}"
            negative = one.kind is MissingKind.REVIEWED_NEGATIVE
            if negative:
                stated.append(key)
            found.append(
                ReviewCandidate(
                    key=key,
                    kind="missing_reviewed_negative" if negative else "missing",
                    unit_id=one.unit_id,
                    label_class=one.label_class,
                    model=one.model,
                    disagreement=one.score,
                    reason=one.reason,
                )
            )
    return ReviewEvidence(
        candidates=tuple(found),
        reviewed=tuple(dict.fromkeys(stated)),
        reopen=tuple(reopen),
        reopen_all=reopen_all,
        sources=tuple(sources),
    )


@dataclass(frozen=True, slots=True)
class _Uncertainty:
    value: float
    source: UncertaintySource
    said: str


def uncertainty_of(candidate: ReviewCandidate, method: UncertaintyMethod) -> _Uncertainty:
    """The raw uncertainty of a candidate in [0, 1], from the first evidence it carries."""
    given = candidate.probabilities
    if given is not None:
        total = math.fsum(given.values())
        shares = sorted((value / total for value in given.values()), reverse=True)
        if method is UncertaintyMethod.MARGIN:
            value = 1.0 - (shares[0] - shares[1])
            return _Uncertainty(
                value,
                UncertaintySource.MARGIN,
                f"margin between the top two of {len(shares)} class probabilities",
            )
        entropy = -math.fsum(share * math.log(share) for share in shares if share > 0.0)
        return _Uncertainty(
            entropy / math.log(len(shares)),
            UncertaintySource.ENTROPY,
            f"normalized entropy of {len(shares)} class probabilities",
        )
    if candidate.disagreement is not None:
        return _Uncertainty(
            candidate.disagreement,
            UncertaintySource.DISAGREEMENT,
            "the disagreement its evidence reports",
        )
    if candidate.confidence is not None:
        return _Uncertainty(
            1.0 - candidate.confidence,
            UncertaintySource.CONFIDENCE,
            f"one minus the reported confidence {candidate.confidence:.2f}",
        )
    return _Uncertainty(0.0, UncertaintySource.NONE, "no uncertainty evidence")


def tie_order(count: int, seed: int) -> list[int]:
    """Each position's place in a seeded permutation: the lower place wins a tie."""
    draws = Draws(seed)
    pool = list(range(count))
    for at in range(count - 1, 0, -1):
        other = draws.below(at + 1)
        pool[at], pool[other] = pool[other], pool[at]
    order = [0] * count
    for place, at in enumerate(pool):
        order[at] = place
    return order


class _Distances:
    """Distances between candidates: vectors when both assets hold one, else categorical."""

    def __init__(
        self, placed: Sequence[PlacedCandidate], vectors: Mapping[UUID, Sequence[float]]
    ) -> None:
        self._placed = placed
        self._vectors = vectors
        self._cosine: dict[tuple[UUID, UUID], float] = {}

    def between(self, left: int, right: int) -> tuple[float, DistanceBasis]:
        one, other = self._placed[left], self._placed[right]
        first, second = self._vectors.get(one.asset_id), self._vectors.get(other.asset_id)
        if first is not None and second is not None:
            pair = (min(one.asset_id, other.asset_id), max(one.asset_id, other.asset_id))
            found = self._cosine.get(pair)
            if found is None:
                dot = math.fsum(a * b for a, b in zip(first, second, strict=True))
                found = self._cosine[pair] = min(1.0, max(0.0, 1.0 - dot) / 2.0)
            return found, DistanceBasis.VECTOR
        differs = (
            (one.asset_id != other.asset_id)
            + (one.candidate.label_class != other.candidate.label_class)
            + (group_of(one) != group_of(other))
        )
        return differs / 3.0, DistanceBasis.CATEGORICAL


def group_of(one: PlacedCandidate) -> UUID:
    """The sequence a candidate sits in, or its asset when it is in none."""
    return one.sequence_id if one.sequence_id is not None else one.asset_id


@dataclass(frozen=True, slots=True)
class _Pick:
    at: int
    score: float
    components: ReviewComponents
    distance: float | None
    basis: DistanceBasis | None
    adds_class: bool
    adds_group: bool
    tied: bool


def greedy_queue(
    placed: Sequence[PlacedCandidate],
    uncertainty: Sequence[float],
    vectors: Mapping[UUID, Sequence[float]],
    parameters: ReviewQueueParameters,
) -> tuple[list[_Pick], bool]:
    """Pick up to ``size`` candidates, and whether a cap stopped the queue before then.

    ``uncertainty`` is each candidate's normalized uncertainty, in ``placed`` order.
    """
    count = len(placed)
    weights = parameters.weights
    total = weights.total()
    order = tie_order(count, parameters.seed)
    distances = _Distances(placed, vectors)
    nearest = [math.inf] * count
    basis: list[DistanceBasis | None] = [None] * count
    taken = [False] * count
    per_class: Counter[str] = Counter()
    per_sequence: Counter[UUID] = Counter()
    classes: set[str] = set()
    groups: set[UUID] = set()
    picks: list[_Pick] = []

    def room(at: int) -> bool:
        one = placed[at]
        if (
            parameters.max_per_class is not None
            and per_class[one.candidate.label_class] >= parameters.max_per_class
        ):
            return False
        return (
            parameters.max_per_sequence is None
            or one.sequence_id is None
            or per_sequence[one.sequence_id] < parameters.max_per_sequence
        )

    while len(picks) < parameters.size:
        open_ = [at for at in range(count) if not taken[at] and room(at)]
        if not open_:
            return picks, any(not one for one in taken)
        farthest = max(nearest[at] for at in open_) if picks else 1.0
        gains = {
            at: (placed[at].candidate.label_class not in classes)
            + (group_of(placed[at]) not in groups)
            for at in open_
        }
        most = max(gains.values())
        parts: dict[int, tuple[float, float, float]] = {}
        scores: dict[int, float] = {}
        for at in open_:
            spread = 1.0 if not picks else (nearest[at] / farthest if farthest > 0.0 else 0.0)
            parts[at] = (uncertainty[at], min(1.0, spread), gains[at] / most if most else 0.0)
            scores[at] = round(
                (
                    weights.uncertainty * parts[at][0]
                    + weights.diversity * parts[at][1]
                    + weights.coverage * parts[at][2]
                )
                / total,
                _PRECISION,
            )
        best = max(open_, key=lambda at: (scores[at], -order[at]))
        chosen = placed[best]
        uncertain, spread, cover = parts[best]
        picks.append(
            _Pick(
                at=best,
                score=min(1.0, scores[best]),
                components=ReviewComponents(
                    uncertainty=round(uncertain, 4),
                    diversity=round(spread, 4),
                    coverage=round(cover, 4),
                ),
                distance=None if not picks else round(nearest[best], 4),
                basis=basis[best] if picks else None,
                adds_class=chosen.candidate.label_class not in classes,
                adds_group=group_of(chosen) not in groups,
                tied=sum(1 for at in open_ if scores[at] == scores[best]) > 1,
            )
        )
        taken[best] = True
        per_class[chosen.candidate.label_class] += 1
        if chosen.sequence_id is not None:
            per_sequence[chosen.sequence_id] += 1
        classes.add(chosen.candidate.label_class)
        groups.add(group_of(chosen))
        for at in range(count):
            if taken[at]:
                continue
            apart, how = distances.between(best, at)
            if apart < nearest[at]:
                nearest[at], basis[at] = apart, how
    return picks, False


def normalized(values: Sequence[float]) -> list[float]:
    """Min-max over ``values``; all 0 when they are all equal."""
    if not values:
        return []
    low, high = min(values), max(values)
    if high <= low:
        return [0.0] * len(values)
    return [(value - low) / (high - low) for value in values]


def _reason(pick: _Pick, raw: _Uncertainty, one: PlacedCandidate, seed: int, reopened: bool) -> str:
    said = [f"uncertainty {raw.value:.2f} from {raw.said}"]
    if pick.distance is None:
        said.append("first in the queue")
    else:
        basis = "" if pick.basis is None else f", {pick.basis.value}"
        said.append(f"{pick.distance:.2f} from the nearest earlier item{basis}")
    group = "sequence" if one.sequence_id is not None else "asset"
    added = [
        text
        for text, adds in (
            (f"class {one.candidate.label_class}", pick.adds_class),
            (f"a new {group}", pick.adds_group),
        )
        if adds
    ]
    said.append("adds " + " and ".join(added) if added else f"adds no new class or {group}")
    if pick.tied:
        said.append(f"tied, ordered by seed {seed}")
    if reopened:
        said.append("reopened after review")
    text = "; ".join(said)
    return text[:1].upper() + text[1:] + "." + _A_CANDIDATE


def build_review_queue(
    *,
    subject_id: str,
    evidence: ReviewEvidence,
    parameters: ReviewQueueParameters,
    placed: Sequence[PlacedCandidate],
    gone: Sequence[str],
    vectors: Mapping[UUID, Sequence[float]],
    embedding_model: EmbeddingModel | None = None,
    vector_reason: str | None = None,
    vector_digest: str | None = None,
) -> ReviewQueue:
    """The one place a queue is built. ``placed`` are the candidates whose label, if any, is
    still stored; ``gone`` the keys of those whose label is not. ``vectors`` are unit-length
    whole-image vectors by asset id."""
    reviewed = set(evidence.reviewed)
    reopening = reviewed if evidence.reopen_all else set(evidence.reopen)
    ordered = sorted(placed, key=lambda one: one.candidate.key)
    eligible = [
        one
        for one in ordered
        if one.candidate.key not in reviewed or one.candidate.key in reopening
    ]
    raw = [uncertainty_of(one.candidate, parameters.uncertainty) for one in eligible]
    lacking = sum(1 for one in eligible if one.asset_id not in vectors)
    if vectors and lacking:
        vectors = {}
        vector_reason = (
            f"{lacking} eligible candidate(s) sit on an asset with no usable vector, so every "
            "distance is categorical"
        )
    picks, capped = greedy_queue(
        eligible,
        normalized([round(one.value, _PRECISION) for one in raw]),
        vectors,
        parameters,
    )
    items = tuple(
        _item(rank, pick, eligible[pick.at], raw[pick.at], parameters.seed, reviewed)
        for rank, pick in enumerate(picks, start=1)
    )
    sources = Counter(one.source.value for one in raw)
    used = {one.asset_id for one in eligible if one.asset_id in vectors}
    return ReviewQueue(
        subject_id=subject_id,
        parameters=parameters,
        workspace_revision=_sha256(
            {
                "placed": sorted(
                    [
                        one.candidate.key,
                        str(one.asset_id),
                        None
                        if one.candidate.annotation_id is None
                        else str(one.candidate.annotation_id),
                        one.annotation_revision,
                        None if one.sequence_id is None else str(one.sequence_id),
                    ]
                    for one in ordered
                ),
                "gone": sorted(gone),
                "vectors": vector_digest,
            }
        ),
        evidence_revision=evidence.digest(),
        sources=evidence.sources,
        embedding_model=embedding_model,
        vectors=len(used),
        vector_reason=vector_reason,
        candidates=len(placed) + len(gone),
        gone=len(gone),
        reviewed_excluded=len(ordered) - len(eligible),
        eligible=len(eligible),
        reopened=sum(1 for one in eligible if one.candidate.key in reviewed),
        queued=len(items),
        remaining=len(eligible) - len(items),
        held_by_quota=len(eligible) - len(items) if capped else 0,
        ties=sum(1 for pick in picks if pick.tied),
        uncertainty_sources={source.value: sources[source.value] for source in UncertaintySource},
        items=items,
    )


def _item(
    rank: int,
    pick: _Pick,
    one: PlacedCandidate,
    raw: _Uncertainty,
    seed: int,
    reviewed: set[str],
) -> ReviewItem:
    candidate = one.candidate
    reopened = candidate.key in reviewed
    return ReviewItem(
        rank=rank,
        key=candidate.key,
        kind=candidate.kind,
        unit_id=candidate.unit_id,
        asset_id=one.asset_id,
        annotation_id=candidate.annotation_id,
        annotation_revision=one.annotation_revision,
        sequence_id=one.sequence_id,
        label_class=candidate.label_class,
        model=candidate.model,
        score=round(pick.score, 4),
        components=pick.components,
        uncertainty=round(min(1.0, max(0.0, raw.value)), 4),
        uncertainty_source=raw.source,
        distance=pick.distance,
        distance_basis=pick.basis,
        adds_class=pick.adds_class,
        adds_group=pick.adds_group,
        tied=pick.tied,
        reopened=reopened,
        reason=_reason(pick, raw, one, seed, reopened),
        evidence=candidate.reason,
    )


__all__ = [
    "MAX_QUEUE_SIZE",
    "MAX_REVIEW_CANDIDATES",
    "READ_ONLY_NOTE",
    "REVIEW_QUEUE_VERSION",
    "DistanceBasis",
    "PlacedCandidate",
    "ReviewCandidate",
    "ReviewComponents",
    "ReviewEvidence",
    "ReviewItem",
    "ReviewQueue",
    "ReviewQueueParameters",
    "ReviewSource",
    "ReviewWeights",
    "UncertaintyMethod",
    "UncertaintySource",
    "build_review_queue",
    "review_evidence",
]
