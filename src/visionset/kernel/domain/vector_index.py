# usage: from visionset.kernel.domain.vector_index import VectorIndexSpec, exact_top_k
"""An exact nearest-neighbour index over stored embeddings, deterministic by construction.

The decision is "A vector index is an exact cosine scan over stored embeddings" in
``docs/content/architecture/decisions/``. An index is derived: it is built from the
descriptors and blobs ``EmbeddingService`` stored, it stores nothing itself, and building
or querying one changes nothing.

**The score** is the cosine of the stored ``float32`` values, computed in double
precision. The product of two ``float32`` values is exact in a double, and the dot
product and each squared norm are ``math.fsum`` over those products, so each is the
exact sum correctly rounded: a score does not depend on the order the values are summed
in or the entries were given in. It is clamped to ``[-1, 1]``, and identical values score
exactly 1, which rounding the two norms would not always give. The same arithmetic is the
oracle an approximate index would be measured against.

**Ties** are broken by subject, never by arrival: score descending, then asset id,
annotation id and occurrence id ascending, an absent id before any present one, then
the embedding key.

**Refusals** are :class:`~visionset.kernel.errors.EmbeddingInvalid`: an entry of another
model or subject kind than the index's spec, entries of two dimensions, a key given
twice, a zero vector, a query of another model or dimension, a zero query and ``k`` below
one. Analytics counts a zero vector as missing and goes on; an index refuses it, because
an index silently shorter than the stored vectors would answer as if one were not stored.
An index with no entries answers every valid query with no hits.

Pure Python over :mod:`array`, because numpy is not a dependency of the kernel.
"""

from __future__ import annotations

import heapq
import json
import math
from array import array
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from operator import mul
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.embedding import (
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    StoredEmbedding,
)
from visionset.kernel.domain.embedding_region import DEFAULT_REGION_EXTRACTION, RegionExtraction
from visionset.kernel.domain.release import canonical_bytes, sha256_hex
from visionset.kernel.errors import EmbeddingInvalid

VECTOR_INDEX_VERSION: Final = 1
"""Bumped when the score, the tie order or the identity changes meaning."""

VECTOR_INDEX_DOMAIN: Final = b"visionset.vector-index.v1\x00"

_ABSENT: Final = -1

HeldVector = tuple[str, UUID, UUID | None, UUID | None, str]


class VectorMetric(StrEnum):
    COSINE = "cosine"


class VectorIndexSpec(BaseModel):
    """What an index holds and how it answers; every field is part of its identity.

    ``extraction`` is the region rule and is set only for a region index. Exact search
    reads no ``parameters`` and draws nothing from ``seed``: both are recorded so that an
    index built another way could never share an identity with this one.

    Raises:
        EmbeddingInvalid: a region index without an extraction rule, an asset index with
            one, or a version other than :data:`VECTOR_INDEX_VERSION`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    revision: str
    preprocessing_hash: str
    subject_kind: EmbeddingSubjectKind
    extraction: RegionExtraction | None
    metric: VectorMetric = VectorMetric.COSINE
    version: int = VECTOR_INDEX_VERSION
    parameters: dict[str, str] = Field(default_factory=dict)
    seed: int = 0

    @classmethod
    def of(
        cls,
        model: EmbeddingModel,
        kind: EmbeddingSubjectKind,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> VectorIndexSpec:
        """The spec of an exact cosine index of ``kind`` vectors under ``model``."""
        return cls(
            **model.model_dump(),
            subject_kind=kind,
            extraction=extraction if kind is EmbeddingSubjectKind.REGION else None,
        )

    @property
    def model(self) -> EmbeddingModel:
        return EmbeddingModel(
            model_id=self.model_id,
            revision=self.revision,
            preprocessing_hash=self.preprocessing_hash,
        )

    def model_post_init(self, __context: object) -> None:
        if (self.subject_kind is EmbeddingSubjectKind.REGION) != (self.extraction is not None):
            raise EmbeddingInvalid(
                "a region index names its extraction rule, and an asset index names none"
            )
        if self.version != VECTOR_INDEX_VERSION:
            raise EmbeddingInvalid(
                f"this build answers vector index version {VECTOR_INDEX_VERSION}, "
                f"not {self.version}"
            )


@dataclass(frozen=True, slots=True)
class IndexedVector:
    """One stored embedding held by an index: its subject, its blob and its values.

    ``values`` are the stored ``float32`` values as they are, and ``norm`` their length.
    Build one with :func:`index_entry`, which checks it against the index's spec.
    """

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    content_hash: str
    values: array[float]
    norm: float

    @property
    def held(self) -> HeldVector:
        """Key, asset, annotation, occurrence and blob: what makes two entries the same."""
        return (self.key, self.asset_id, self.annotation_id, self.occurrence_id, self.content_hash)

    @property
    def order(self) -> tuple[int, int, int, str]:
        """Where the entry falls among equal scores."""
        return (
            self.asset_id.int,
            _ABSENT if self.annotation_id is None else self.annotation_id.int,
            _ABSENT if self.occurrence_id is None else self.occurrence_id.int,
            self.key,
        )


class VectorHit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    score: float


class VectorQueryResult(BaseModel):
    """The ``k`` best entries, best first, of the index whose identity is ``identity``.

    ``considered`` counts the entries the caller's filter let through; ``stale`` counts the
    entries left out because their vector is no longer current, and is set only by a reader
    that judged currency.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    identity: str
    size: int = Field(ge=0)
    considered: int = Field(ge=0)
    stale: int = Field(default=0, ge=0)
    hits: tuple[VectorHit, ...]


def vector_norm(values: Sequence[float]) -> float:
    return math.sqrt(math.fsum(map(mul, values, values)))


def index_entry(
    spec: VectorIndexSpec, embedding: StoredEmbedding, vector: EmbeddingVector
) -> IndexedVector:
    """The entry ``embedding`` becomes in an index of ``spec``, its values ``vector``.

    Raises:
        EmbeddingInvalid: the embedding is of another subject kind or model than ``spec``,
            ``vector`` is not of the dimension the descriptor records, or it is all zero.
    """
    where = f"the embedding {embedding.key} of asset {embedding.asset_id}"
    if embedding.kind is not spec.subject_kind:
        raise EmbeddingInvalid(
            f"{where} is of a {embedding.kind.value}, and the index holds "
            f"{spec.subject_kind.value} vectors"
        )
    held = (embedding.model_id, embedding.revision, embedding.preprocessing_hash)
    if held != (spec.model_id, spec.revision, spec.preprocessing_hash):
        raise EmbeddingInvalid(
            f"{where} is of model {embedding.model_id}@{embedding.revision}, and one index "
            f"holds the vectors of one model, {spec.model_id}@{spec.revision}"
        )
    if vector.dimension != embedding.dimension:
        raise EmbeddingInvalid(
            f"{where} records dimension {embedding.dimension} and holds {vector.dimension}"
        )
    values = array("f", vector.values)
    norm = vector_norm(values)
    if norm == 0.0:
        raise EmbeddingInvalid(f"{where} is all zero, which has no direction to index")
    return IndexedVector(
        key=embedding.key,
        asset_id=embedding.asset_id,
        annotation_id=embedding.annotation_id,
        occurrence_id=embedding.occurrence_id,
        content_hash=embedding.content_hash,
        values=values,
        norm=norm,
    )


def checked_entries(
    entries: Iterable[IndexedVector],
) -> tuple[tuple[IndexedVector, ...], int | None]:
    """The entries in key order, and their one dimension (``None`` when there are none).

    Raises:
        EmbeddingInvalid: a key is given twice, or the entries have two dimensions.
    """
    ordered = tuple(sorted(entries, key=lambda entry: entry.key))
    for before, after in pairwise(ordered):
        if before.key == after.key:
            raise EmbeddingInvalid(f"the embedding {after.key} is given to one index twice")
    dimensions = sorted({len(entry.values) for entry in ordered})
    if len(dimensions) > 1:
        raise EmbeddingInvalid(
            f"one index holds vectors of one dimension; got {', '.join(map(str, dimensions))}"
        )
    return ordered, dimensions[0] if dimensions else None


def held_as(embedding: StoredEmbedding) -> HeldVector:
    """What an index holding ``embedding`` holds: the same tuple as ``IndexedVector.held``."""
    return (
        embedding.key,
        embedding.asset_id,
        embedding.annotation_id,
        embedding.occurrence_id,
        embedding.content_hash,
    )


def index_identity(spec: VectorIndexSpec, entries: Iterable[IndexedVector]) -> str:
    """The SHA-256 of the spec and every entry's ``held`` tuple, whatever their order.

    Each tuple is one JSON array on its own line, so no two sets of entries share the bytes.
    The asset is in it because an asset key is a function of content and model alone: an
    asset deleted and its bytes ingested again is the same key under another asset id.
    """
    return held_identity(spec, (entry.held for entry in entries))


def held_identity(spec: VectorIndexSpec, held: Iterable[HeldVector]) -> str:
    """:func:`index_identity` from the ``held`` tuples alone, so descriptors need no blob read."""
    lines = sorted(
        json.dumps([None if part is None else str(part) for part in one]) for one in held
    )
    return sha256_hex(
        VECTOR_INDEX_DOMAIN + canonical_bytes(spec) + b"\x00" + "\n".join(lines).encode("utf-8")
    )


def exact_top_k(
    spec: VectorIndexSpec,
    entries: Iterable[IndexedVector],
    dimension: int | None,
    vector: EmbeddingVector,
    model: EmbeddingModel,
    k: int,
    accept: Callable[[IndexedVector], bool] | None = None,
) -> tuple[tuple[VectorHit, ...], int]:
    """The ``k`` entries closest to ``vector`` among those ``accept`` lets through, and their count.

    Every entry is scored; fewer than ``k`` entries give them all.

    Raises:
        EmbeddingInvalid: ``k`` is below one, ``model`` is not the spec's, ``vector`` is
            all zero or, when there are entries, not of ``dimension``.
    """
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise EmbeddingInvalid(f"a query asks for at least one neighbour; got {k!r}")
    if model != spec.model:
        raise EmbeddingInvalid(
            f"the query is a vector of model {model.model_id}@{model.revision}, and the index "
            f"holds model {spec.model_id}@{spec.revision}"
        )
    query = array("f", vector.values)
    query_norm = vector_norm(query)
    if query_norm == 0.0:
        raise EmbeddingInvalid("a zero query vector has no direction to compare")
    if dimension is not None and len(query) != dimension:
        raise EmbeddingInvalid(
            f"the query has dimension {len(query)}, and the index holds dimension {dimension}"
        )
    considered = 0
    scored: list[tuple[float, tuple[int, int, int, str], IndexedVector]] = []
    for entry in entries:
        if accept is not None and not accept(entry):
            continue
        considered += 1
        scored.append((-_cosine(query, query_norm, entry), entry.order, entry))
    best = heapq.nsmallest(k, scored, key=lambda item: (item[0], item[1]))
    return (
        tuple(
            VectorHit(
                key=entry.key,
                asset_id=entry.asset_id,
                annotation_id=entry.annotation_id,
                occurrence_id=entry.occurrence_id,
                score=-negated,
            )
            for negated, _, entry in best
        ),
        considered,
    )


def pair_score(left: IndexedVector, right: IndexedVector) -> float:
    """The score a query by ``left``'s values gives ``right``; the same either way round."""
    return _cosine(left.values, left.norm, right)


def _cosine(query: array[float], query_norm: float, entry: IndexedVector) -> float:
    if query == entry.values:
        return 1.0
    score = math.fsum(map(mul, query, entry.values)) / (query_norm * entry.norm)
    return max(-1.0, min(1.0, score))
