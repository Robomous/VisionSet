# usage: from visionset.kernel.domain import EmbeddingEvidence, assess_embedding_evidence
"""Embedding evidence: what a dataset's stored vectors cover, and which are stale.

A stored vector is stale under a model and a region extraction rule when its key is not
among the keys its asset or one of its annotations would get now. Nothing here reads a
blob, runs a model or writes: the verdict is computed from descriptors and keys alone.

Why a vector is stale is derived from its descriptor, never from stored key material,
so a region whose geometry moved and a region judged under another extraction rule are
one reason, ``region_changed``: the rule a vector was computed under is not stored.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.embedding import (
    EmbeddingModel,
    EmbeddingSubjectKind,
    StoredEmbedding,
)
from visionset.kernel.domain.embedding_region import RegionExtraction
from visionset.kernel.domain.quality import EVIDENCE_CAP

EMBEDDING_EVIDENCE_VERSION: Final = 1
"""Bumped when a field or a stale reason is removed, renamed or changes meaning."""


class StaleReason(StrEnum):
    MODEL_CHANGED = "model_changed"
    ANNOTATION_GONE = "annotation_gone"
    OCCURRENCE_CHANGED = "occurrence_changed"
    REGION_CHANGED = "region_changed"
    CONTENT_CHANGED = "content_changed"
    """Defensive: an asset's content hash never changes once stored, so nothing produces it."""


@dataclass(frozen=True, slots=True)
class RegionNow:
    """The key one 2D annotation would get now, and whether it would be embedded today."""

    annotation_id: UUID
    occurrence_id: UUID | None
    key: str
    eligible: bool


@dataclass(frozen=True, slots=True)
class AssetNow:
    """One member: the keys its subjects would get now, and the vectors it holds."""

    asset_id: UUID
    asset_key: str
    regions: tuple[RegionNow, ...]
    held: tuple[StoredEmbedding, ...]


class EmbeddingProvenance(BaseModel):
    """How many stored vectors one model, revision and preprocessing produced."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    revision: str
    preprocessing_hash: str
    vectors: int = Field(ge=1)


class StaleEmbedding(BaseModel):
    """One stored vector whose key no subject would get now, and why."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    kind: EmbeddingSubjectKind
    reason: StaleReason


class EmbeddingEvidence(BaseModel):
    """The stored vectors of a dataset's trunk, judged against one model and region rule.

    ``assets_current``, ``assets_stale_only`` and ``assets_without`` partition the members:
    holding at least one current vector, holding vectors none of which is current, and
    holding none. ``regions_eligible`` counts the 2D regions embedding would compute today
    (on a confirmed image, with pixels to crop) and ``regions_current`` those of them whose
    current key is stored. ``stale`` lists at most :data:`EVIDENCE_CAP` stale vectors by asset
    id, then key; ``stale_total`` is how many there are.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = EMBEDDING_EVIDENCE_VERSION
    subject_id: str
    model: EmbeddingModel
    extraction: RegionExtraction
    assets: int = Field(ge=0)
    assets_current: int = Field(ge=0)
    assets_stale_only: int = Field(ge=0)
    assets_without: int = Field(ge=0)
    regions_eligible: int = Field(ge=0)
    regions_current: int = Field(ge=0)
    vectors_stored: int = Field(ge=0)
    vectors_stale: int = Field(ge=0)
    provenance: tuple[EmbeddingProvenance, ...] = ()
    stale: tuple[StaleEmbedding, ...] = ()
    stale_total: int = Field(ge=0)
    truncated: bool = False


def stale_reason(
    held: StoredEmbedding, model: EmbeddingModel, regions: dict[UUID, RegionNow]
) -> StaleReason:
    """Why ``held``, already known stale under ``model``, no longer matches its subject."""
    if (held.model_id, held.revision, held.preprocessing_hash) != (
        model.model_id,
        model.revision,
        model.preprocessing_hash,
    ):
        return StaleReason.MODEL_CHANGED
    if held.kind is EmbeddingSubjectKind.ASSET:
        return StaleReason.CONTENT_CHANGED
    region = None if held.annotation_id is None else regions.get(held.annotation_id)
    if region is None:
        return StaleReason.ANNOTATION_GONE
    if region.occurrence_id != held.occurrence_id:
        return StaleReason.OCCURRENCE_CHANGED
    return StaleReason.REGION_CHANGED


def _order(row: StaleEmbedding) -> tuple[str, str]:
    return str(row.asset_id), row.key


def assess_embedding_evidence(
    *,
    subject_id: str,
    model: EmbeddingModel,
    extraction: RegionExtraction,
    members: Iterable[AssetNow],
) -> EmbeddingEvidence:
    """Fold the members, one at a time, into the evidence; any order gives the same answer.

    At most twice :data:`EVIDENCE_CAP` stale rows are kept between members, so memory does
    not grow with the number of stale vectors; what ``members`` holds is the caller's.
    """
    assets = assets_current = assets_stale_only = assets_without = 0
    regions_eligible = regions_current = vectors_stored = vectors_stale = 0
    provenance: dict[tuple[str, str, str], int] = {}
    shown: list[StaleEmbedding] = []
    for member in members:
        assets += 1
        regions = {region.annotation_id: region for region in member.regions}
        current = {member.asset_key, *(region.key for region in member.regions)}
        held_keys = {row.key for row in member.held}
        for region in member.regions:
            if region.eligible:
                regions_eligible += 1
                regions_current += region.key in held_keys
        stale_here = 0
        for row in member.held:
            origin = (row.model_id, row.revision, row.preprocessing_hash)
            provenance[origin] = provenance.get(origin, 0) + 1
            if row.key in current:
                continue
            stale_here += 1
            shown.append(
                StaleEmbedding(
                    key=row.key,
                    asset_id=row.asset_id,
                    annotation_id=row.annotation_id,
                    occurrence_id=row.occurrence_id,
                    kind=row.kind,
                    reason=stale_reason(row, model, regions),
                )
            )
        if len(shown) > 2 * EVIDENCE_CAP:
            shown = sorted(shown, key=_order)[:EVIDENCE_CAP]
        vectors_stored += len(member.held)
        vectors_stale += stale_here
        if not member.held:
            assets_without += 1
        elif stale_here == len(member.held):
            assets_stale_only += 1
        else:
            assets_current += 1
    return EmbeddingEvidence(
        subject_id=subject_id,
        model=model,
        extraction=extraction,
        assets=assets,
        assets_current=assets_current,
        assets_stale_only=assets_stale_only,
        assets_without=assets_without,
        regions_eligible=regions_eligible,
        regions_current=regions_current,
        vectors_stored=vectors_stored,
        vectors_stale=vectors_stale,
        provenance=tuple(
            EmbeddingProvenance(
                model_id=model_id, revision=revision, preprocessing_hash=hashed, vectors=count
            )
            for (model_id, revision, hashed), count in sorted(provenance.items())
        ),
        stale=tuple(sorted(shown, key=_order)[:EVIDENCE_CAP]),
        stale_total=vectors_stale,
        truncated=vectors_stale > EVIDENCE_CAP,
    )
