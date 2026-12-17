# usage: from visionset.kernel.domain import NearDuplicateQuery, NearDuplicateReport
"""Near-duplicate evidence: subjects whose stored embeddings point almost the same way.

The decision is "A near-duplicate group is an anchored clique" in
``docs/content/architecture/decisions/``. Exact duplicates are identical bytes, found by
content digest; near duplicates are two subjects of one embedding model whose cosine is at
least a threshold. Candidates come from the exact vector index (``vector_index``), at most
``candidates`` per vector, and every pair a group holds is scored again by the same
arithmetic, so a group never rests on a score it did not compute.

**A group is an anchored clique**, never a connected component: it is seeded by the
strongest pair of two subjects in no group yet, then grown by the candidate whose weakest
score to every member is highest, while that weakest score is at least the threshold. Every
pair inside a group clears the threshold. A subject joins one group at most. A pair that clears
the threshold but is not inside one group is a **bridge**, and a group one touches is
``chained``: a chain A~B~C with A and C apart is a group and a bridge, never one group.

Everything is a finding for a person to review: nothing is deleted, merged or moved.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.analytics import ANALYTICS_NEAR_DUPLICATE_COSINE, AnalyticsScopeRef
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_region import DEFAULT_REGION_EXTRACTION, RegionExtraction
from visionset.kernel.domain.similarity_search import SIMILARITY_SCORE
from visionset.kernel.domain.vector_index import IndexedVector, VectorMetric, pair_score

NEAR_DUPLICATE_REPORT_VERSION: Final = 1
"""Bumped when the grouping, the score or a field changes meaning."""
NEAR_DUPLICATE_DEFAULT_THRESHOLD: Final = ANALYTICS_NEAR_DUPLICATE_COSINE
NEAR_DUPLICATE_MIN_THRESHOLD: Final = 0.5
NEAR_DUPLICATE_DEFAULT_CANDIDATES: Final = 10
NEAR_DUPLICATE_MAX_CANDIDATES: Final = 50
NEAR_DUPLICATE_DEFAULT_LIMIT: Final = 50
NEAR_DUPLICATE_MAX_LIMIT: Final = 200
#: The most vectors one report compares; each is a query of the whole scope.
NEAR_DUPLICATE_MAX_VECTORS: Final = 1000

Pair = tuple[str, str]
Order = tuple[int, int, int, str]


class NearDuplicateQuery(BaseModel):
    """What to compare: one subject kind over one scope, at one threshold.

    ``scope`` is the project's dataset trunk when omitted. ``candidates`` bounds how many
    nearest vectors each vector retrieves; ``limit`` bounds each list the report returns.
    ``extraction`` is the region rule, read only for ``kind`` ``region``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET
    scope: AnalyticsScopeRef | None = None
    threshold: float = Field(
        default=NEAR_DUPLICATE_DEFAULT_THRESHOLD, ge=NEAR_DUPLICATE_MIN_THRESHOLD, le=1.0
    )
    candidates: int = Field(
        default=NEAR_DUPLICATE_DEFAULT_CANDIDATES, ge=1, le=NEAR_DUPLICATE_MAX_CANDIDATES
    )
    extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION
    limit: int = Field(default=NEAR_DUPLICATE_DEFAULT_LIMIT, ge=1, le=NEAR_DUPLICATE_MAX_LIMIT)


class NearDuplicateSubject(BaseModel):
    """One compared vector: an image, or a region on a frame occurrence when it names one.

    For an image, ``asset_id`` is the lowest id among the scope's members holding its bytes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None


class NearDuplicatePair(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    left: NearDuplicateSubject
    right: NearDuplicateSubject
    score: float


class NearDuplicateGroup(BaseModel):
    """An anchored clique: every pair in ``pairs`` is at least the threshold.

    ``chained`` is true when a bridge touches a member: something near one member is not near
    them all.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    members: tuple[NearDuplicateSubject, ...]
    pairs: tuple[NearDuplicatePair, ...]
    min_score: float
    max_score: float
    chained: bool


class ExactDuplicateGroup(BaseModel):
    """Scope members holding identical bytes: one content digest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    content_hash: str
    asset_ids: tuple[UUID, ...]


class NearDuplicateReport(BaseModel):
    """Exact and near duplicates in one scope, under one model and threshold. Changes nothing.

    ``vectors`` counts the current vectors compared and ``unembedded`` the scope's subjects
    holding none. ``saturated`` counts vectors whose last retrieved candidate still cleared the
    threshold, so more pairs may exist than were retrieved. ``exact`` is empty for regions.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = NEAR_DUPLICATE_REPORT_VERSION
    identity: str
    index_version: int
    metric: VectorMetric
    score: str = SIMILARITY_SCORE
    model: EmbeddingModel
    extraction: RegionExtraction | None
    subject_kind: EmbeddingSubjectKind
    scope: AnalyticsScopeRef
    evidence_revision: str
    threshold: float
    candidates: int
    vectors: int = Field(ge=0)
    unembedded: int = Field(ge=0)
    saturated: int = Field(ge=0)
    exact: tuple[ExactDuplicateGroup, ...]
    exact_total: int = Field(ge=0)
    groups: tuple[NearDuplicateGroup, ...]
    groups_total: int = Field(ge=0)
    bridges: tuple[NearDuplicatePair, ...]
    bridges_total: int = Field(ge=0)
    truncated: bool


def pair_of(left: IndexedVector, right: IndexedVector) -> Pair:
    """The two keys in tie order, so one pair has one name."""
    return (left.key, right.key) if left.order <= right.order else (right.key, left.key)


def anchored_groups(
    entries: Iterable[IndexedVector], edges: Mapping[Pair, float], threshold: float
) -> tuple[list[tuple[list[str], dict[Pair, float]]], list[tuple[Pair, float]]]:
    """The anchored cliques over ``edges``, with every pair's score, and the bridges.

    ``edges`` are the retrieved pairs at least ``threshold``, named by :func:`pair_of`. A
    candidate's scores to members it was not retrieved with are computed by
    :func:`~visionset.kernel.domain.vector_index.pair_score`. Groups come strongest seed first,
    members and pairs in tie order; bridges by score descending, then tie order.
    """
    by_key = {entry.key: entry for entry in entries}
    neighbours: dict[str, set[str]] = {}
    for left, right in edges:
        neighbours.setdefault(left, set()).add(right)
        neighbours.setdefault(right, set()).add(left)
    scores = dict(edges)

    def score(left: str, right: str) -> float:
        pair = pair_of(by_key[left], by_key[right])
        if pair not in scores:
            scores[pair] = pair_score(by_key[left], by_key[right])
        return scores[pair]

    def rank(item: tuple[Pair, float]) -> tuple[float, Order, Order]:
        (left, right), value = item
        return (-value, by_key[left].order, by_key[right].order)

    placed: set[str] = set()
    groups: list[tuple[list[str], dict[Pair, float]]] = []
    for (seed_left, seed_right), _ in sorted(edges.items(), key=rank):
        if seed_left in placed or seed_right in placed:
            continue
        members = [seed_left, seed_right]
        while True:
            pool = {near for member in members for near in neighbours[member]}
            best: tuple[float, str] | None = None
            for candidate in sorted(pool - placed - set(members), key=lambda k: by_key[k].order):
                weakest = min(score(candidate, member) for member in members)
                if weakest >= threshold and (best is None or weakest > best[0]):
                    best = (weakest, candidate)
            if best is None:
                break
            members.append(best[1])
        members.sort(key=lambda k: by_key[k].order)
        placed.update(members)
        inside = {
            pair_of(by_key[a], by_key[b]): score(a, b)
            for at, a in enumerate(members)
            for b in members[at + 1 :]
        }
        groups.append((members, inside))
    grouped = {key: at for at, (members, _) in enumerate(groups) for key in members}
    bridges = sorted(
        (
            (pair, value)
            for pair, value in edges.items()
            if pair[0] not in grouped or grouped[pair[0]] != grouped.get(pair[1])
        ),
        key=rank,
    )
    return groups, bridges


def subject_pairs(
    pairs: Mapping[Pair, float] | Sequence[tuple[Pair, float]],
    subjects: Mapping[str, NearDuplicateSubject],
    order: Mapping[str, Order],
) -> tuple[NearDuplicatePair, ...]:
    """``pairs`` as wire pairs, score descending, then by their keys' tie order."""
    items = list(pairs.items()) if isinstance(pairs, Mapping) else list(pairs)
    items.sort(key=lambda item: (-item[1], order[item[0][0]], order[item[0][1]]))
    return tuple(
        NearDuplicatePair(left=subjects[left], right=subjects[right], score=value)
        for (left, right), value in items
    )
