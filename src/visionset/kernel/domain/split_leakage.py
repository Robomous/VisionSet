# usage: from visionset.kernel.domain import SplitLeakageQuery, SplitLeakageReport
"""Split leakage: pairs of a release's assets in two different folds that may be one sample.

A release's split recipe keeps identical bytes in one fold, and a grouped recipe keeps a group
label or a sequence block together; nothing keeps two frames of one sequence, one scene, or two
near-identical images apart. This module names the pairs a person should look at. Three kinds
of evidence, each a property of one pair of assets in different folds:

- ``exact_identity``: the two hold the same content digest. The recipe keeps identical bytes in
  one fold, so this is a consistency check: it fires only on a forged or corrupt manifest.
- ``shared_sequence``: the two occur in one sequence (an image or point-cloud sequence source,
  or the clip a video import cut them from), or carry one group label. A sequence recipe froze
  the clip positions in the manifest; for any other recipe they are read from the workspace.
- ``near_duplicate``: their current stored vectors of one embedding model score at least the
  threshold, by the vector index's own arithmetic.

**Which pairs are listed.** Every exact pair across folds; every pair of neighbouring held
positions of one sequence whose assets sit in different folds; for each group label held in
two folds, one pair per pair of folds, the lowest asset id of each; and every pair across folds
the vector index retrieves at least the threshold. A listed pair carries every kind of evidence
it holds, so an adjacent frame that is also a near duplicate says both. Two assets of one fold
are never a finding. ``evidence`` on the query lists only the findings holding one of the kinds
it names, so a kind ranked below another is never hidden behind ``limit``.

Everything is a finding for a person to review: nothing is reassigned, deleted or moved.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from enum import StrEnum
from itertools import combinations, pairwise
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from visionset.kernel.domain.analytics import AnalyticsScopeRef
from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.near_duplicates import (
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    NEAR_DUPLICATE_MAX_CANDIDATES,
    NEAR_DUPLICATE_MAX_LIMIT,
    NEAR_DUPLICATE_MIN_THRESHOLD,
)
from visionset.kernel.domain.release import ManifestAsset, ManifestSource, SplitFold

SPLIT_LEAKAGE_REPORT_VERSION: Final = 2
"""Bumped when a kind of evidence, the listed pairs, the order or a field changes meaning."""

FOLD_ORDER: Final[tuple[SplitFold, ...]] = ("train", "val", "test")

AssetPair = tuple[UUID, UUID]


class SplitLeakageEvidence(StrEnum):
    """What ties two assets in different folds, strongest first."""

    EXACT_IDENTITY = "exact_identity"
    SHARED_SEQUENCE = "shared_sequence"
    NEAR_DUPLICATE = "near_duplicate"


class NearDuplicateStatus(StrEnum):
    """Whether near-duplicate evidence was computed, and if not, why not.

    Anything but ``computed`` means no pair was judged by its vectors: an absence of
    ``near_duplicate`` findings then says nothing about near duplicates.
    """

    COMPUTED = "computed"
    MODEL_ABSENT = "model_absent"
    NO_VECTORS = "no_vectors"
    TOO_MANY_VECTORS = "too_many_vectors"


class SharedSequenceStatus(StrEnum):
    """Where the clip positions behind shared-sequence evidence were read.

    ``manifest`` means the recipe froze them, ``workspace`` that they were read from the
    workspace's frame occurrences now. Under ``not_determinable`` the positions of at least one
    asset could not be found: a low or zero total then does not rule out shared clips.
    """

    MANIFEST = "manifest"
    WORKSPACE = "workspace"
    NOT_DETERMINABLE = "not_determinable"


class SplitLeakageQuery(BaseModel):
    """Which release to read, and the near-duplicate knobs of ``near_duplicates``.

    ``scope`` must name a release published with a split recipe: only there do folds exist.
    ``candidates`` bounds how many nearest vectors of the other folds each vector retrieves;
    ``limit`` bounds the findings returned. ``evidence`` names the kinds a listed finding must
    hold at least one of; every kind by default.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: AnalyticsScopeRef
    threshold: float = Field(
        default=NEAR_DUPLICATE_DEFAULT_THRESHOLD, ge=NEAR_DUPLICATE_MIN_THRESHOLD, le=1.0
    )
    candidates: int = Field(
        default=NEAR_DUPLICATE_DEFAULT_CANDIDATES, ge=1, le=NEAR_DUPLICATE_MAX_CANDIDATES
    )
    limit: int = Field(default=NEAR_DUPLICATE_DEFAULT_LIMIT, ge=1, le=NEAR_DUPLICATE_MAX_LIMIT)
    evidence: tuple[SplitLeakageEvidence, ...] = Field(
        default=tuple(SplitLeakageEvidence), min_length=1
    )

    @field_validator("evidence")
    @classmethod
    def _in_rank_order(
        cls, value: tuple[SplitLeakageEvidence, ...]
    ) -> tuple[SplitLeakageEvidence, ...]:
        return tuple(kind for kind in SplitLeakageEvidence if kind in value)


class SplitLeakageSubject(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    asset_id: UUID
    fold: SplitFold
    content_hash: str


class SplitLeakageSequence(BaseModel):
    """The nearest positions at which the two assets occur in one sequence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source_id: UUID
    left_position: int = Field(ge=0)
    right_position: int = Field(ge=0)


class SplitLeakageFinding(BaseModel):
    """Two assets in two folds, ``left`` in the earlier of ``split_pair``.

    ``similarity`` is the pair's cosine when both hold a current vector of the model, whether
    or not it clears the threshold. ``sequence`` and ``group_label`` are the provenance the two
    share, if any.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    split_pair: tuple[SplitFold, SplitFold]
    left: SplitLeakageSubject
    right: SplitLeakageSubject
    evidence: tuple[SplitLeakageEvidence, ...] = Field(min_length=1)
    similarity: float | None
    sequence: SplitLeakageSequence | None
    group_label: str | None


class SplitLeakageReport(BaseModel):
    """The cross-fold findings of one release. Changes nothing.

    ``assets`` counts the release's assets in a fold. ``vectors`` counts the current vectors
    compared, zero unless ``near_duplicate_status`` is ``computed``; ``unembedded`` the assets
    holding none, and ``saturated`` the vectors whose last retrieved candidate still cleared the
    threshold, so more near pairs may exist. ``findings_total`` counts the findings ``evidence``
    admits, before ``limit``; the three per-kind totals count every finding holding that kind,
    whatever ``evidence`` admits. ``unplaced`` counts the assets in a fold whose clip positions
    could not be read from the workspace, zero when ``shared_sequence_status`` is ``manifest``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = SPLIT_LEAKAGE_REPORT_VERSION
    scope: AnalyticsScopeRef
    assets: int = Field(ge=0)
    threshold: float
    candidates: int
    evidence: tuple[SplitLeakageEvidence, ...]
    near_duplicate_status: NearDuplicateStatus
    shared_sequence_status: SharedSequenceStatus
    unplaced: int = Field(ge=0)
    model: EmbeddingModel | None
    identity: str | None
    vectors: int = Field(ge=0)
    unembedded: int = Field(ge=0)
    saturated: int = Field(ge=0)
    findings: tuple[SplitLeakageFinding, ...]
    findings_total: int = Field(ge=0)
    exact_identity_total: int = Field(ge=0)
    shared_sequence_total: int = Field(ge=0)
    near_duplicate_total: int = Field(ge=0)
    truncated: bool


def oriented(left: UUID, right: UUID, folds: Mapping[UUID, SplitFold]) -> AssetPair:
    """The pair with the asset of the earlier fold first, so one pair has one name."""
    return (left, right) if _rank(left, folds) <= _rank(right, folds) else (right, left)


def sequences_of(
    assets: Sequence[ManifestAsset], sources: Sequence[ManifestSource]
) -> dict[UUID, list[tuple[int, UUID]]]:
    """Each sequence's held ``(position, asset id)``, ascending: a manifest source's
    occurrences and the clip frames its assets list."""
    held: dict[UUID, set[tuple[int, UUID]]] = {}
    for source in sources:
        for one in source.occurrences:
            held.setdefault(source.source_id, set()).add((one.position, one.asset_id))
    for asset in assets:
        for frame in asset.clip_frames:
            held.setdefault(frame.source_id, set()).add((frame.position, asset.asset_id))
    return {
        source_id: sorted(positions, key=lambda one: (one[0], one[1].int))
        for source_id, positions in sorted(held.items(), key=lambda item: item[0].int)
    }


def structural_pairs(
    assets: Sequence[ManifestAsset],
    folds: Mapping[UUID, SplitFold],
    sequences: Mapping[UUID, Sequence[tuple[int, UUID]]],
) -> set[AssetPair]:
    """The pairs across folds that identical bytes, neighbouring positions of one sequence, or
    one group label name, as :func:`oriented` names them."""
    found: set[AssetPair] = set()
    folded = [one for one in assets if one.asset_id in folds]
    by_hash: dict[str, list[UUID]] = {}
    by_label: dict[str, dict[SplitFold, UUID]] = {}
    for asset in sorted(folded, key=lambda one: one.asset_id.int):
        by_hash.setdefault(asset.content_hash, []).append(asset.asset_id)
        if asset.group_label is not None:
            by_label.setdefault(asset.group_label, {}).setdefault(
                folds[asset.asset_id], asset.asset_id
            )
    for ids in by_hash.values():
        found.update(_across(ids, folds))
    for positions in sequences.values():
        for (_, before), (_, after) in pairwise(positions):
            found.update(_across((before, after), folds))
    for first in by_label.values():
        found.update(_across(list(first.values()), folds))
    return found


def assemble_leakage(
    assets: Sequence[ManifestAsset],
    folds: Mapping[UUID, SplitFold],
    sequences: Mapping[UUID, Sequence[tuple[int, UUID]]],
    pairs: set[AssetPair],
    score: Callable[[UUID, UUID], float | None],
    threshold: float,
) -> list[SplitLeakageFinding]:
    """Every pair across folds as a finding with all the evidence it holds, in report order.

    The order is the strongest evidence first, then similarity descending with an unscored
    pair last, then the pair of folds, then the left and the right asset id.
    """
    by_id = {one.asset_id: one for one in assets}
    occurs: dict[UUID, list[tuple[UUID, int]]] = {}
    for source_id, positions in sequences.items():
        for position, asset_id in positions:
            occurs.setdefault(asset_id, []).append((source_id, position))
    findings: list[SplitLeakageFinding] = []
    for left_id, right_id in pairs:
        left, right = by_id[left_id], by_id[right_id]
        if folds[left_id] == folds[right_id]:
            continue
        similarity = score(left_id, right_id)
        sequence = _nearest(occurs.get(left_id, ()), occurs.get(right_id, ()))
        label = left.group_label if left.group_label == right.group_label else None
        evidence = [
            kind
            for kind, held in (
                (SplitLeakageEvidence.EXACT_IDENTITY, left.content_hash == right.content_hash),
                (SplitLeakageEvidence.SHARED_SEQUENCE, sequence is not None or label is not None),
                (
                    SplitLeakageEvidence.NEAR_DUPLICATE,
                    similarity is not None and similarity >= threshold,
                ),
            )
            if held
        ]
        if not evidence:
            continue
        findings.append(
            SplitLeakageFinding(
                split_pair=(folds[left_id], folds[right_id]),
                left=_subject(left, folds),
                right=_subject(right, folds),
                evidence=tuple(evidence),
                similarity=similarity,
                sequence=sequence,
                group_label=label,
            )
        )
    findings.sort(key=_order)
    return findings


def _rank(asset_id: UUID, folds: Mapping[UUID, SplitFold]) -> tuple[int, int]:
    return FOLD_ORDER.index(folds[asset_id]), asset_id.int


def _across(ids: Sequence[UUID], folds: Mapping[UUID, SplitFold]) -> list[AssetPair]:
    return [
        oriented(left, right, folds)
        for left, right in combinations(ids, 2)
        if left in folds and right in folds and folds[left] != folds[right]
    ]


def _nearest(
    left: Sequence[tuple[UUID, int]], right: Sequence[tuple[UUID, int]]
) -> SplitLeakageSequence | None:
    shared = [
        (abs(at - other), source.int, at, other, source)
        for source, at in left
        for elsewhere, other in right
        if source == elsewhere
    ]
    if not shared:
        return None
    _, _, at, other, source = min(shared)
    return SplitLeakageSequence(source_id=source, left_position=at, right_position=other)


def _subject(asset: ManifestAsset, folds: Mapping[UUID, SplitFold]) -> SplitLeakageSubject:
    return SplitLeakageSubject(
        asset_id=asset.asset_id, fold=folds[asset.asset_id], content_hash=asset.content_hash
    )


def _order(finding: SplitLeakageFinding) -> tuple[int, bool, float, int, int, int, int]:
    strongest = min(list(SplitLeakageEvidence).index(kind) for kind in finding.evidence)
    unscored = finding.similarity is None
    return (
        strongest,
        unscored,
        0.0 if finding.similarity is None else -finding.similarity,
        FOLD_ORDER.index(finding.split_pair[0]),
        FOLD_ORDER.index(finding.split_pair[1]),
        finding.left.asset_id.int,
        finding.right.asset_id.int,
    )
