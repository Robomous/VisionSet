"""Near-duplicate groups over the stored asset vectors of one named embedding model.

Only whole-asset vectors are compared. A member's vector is current when it is stored under
the key ``asset_embedding_key`` gives its content and the model now, the judgement embedding
evidence makes; a member holding asset vectors none of which is current is stale, and one
holding none is missing. Region vectors never count. Stale vectors are reported and never
compared. The current ones are counted before any blob is read, and a scope over the bound
reads none. A current vector that cannot be compared, all zero or of a minority dimension,
is counted missing rather than refused.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from visionset.kernel.domain import (
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    StoredEmbedding,
    asset_embedding_key,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_COMPARED_VECTORS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.vector_similarity import near_duplicate_groups, unit
from visionset.kernel.errors import EmbeddingInvalid

NEAR_DUPLICATE_VERSION: Final = 1
_CHUNK: Final = 500


class VectorSource(Protocol):
    def held(self, asset_ids: Sequence[UUID]) -> Mapping[UUID, Sequence[StoredEmbedding]]: ...

    def read(self, asset_id: UUID, key: str) -> EmbeddingVector: ...


class _Hashed(Protocol):
    @property
    def asset_id(self) -> UUID: ...
    @property
    def content_hash(self) -> str: ...


@dataclass(frozen=True)
class Judged:
    current: dict[UUID, str]
    stale: int
    missing: int

    @property
    def digest(self) -> str:
        """Which vectors are current, so a selection or cursor is refused once that moves."""
        lines = sorted(f"{asset_id}:{key}" for asset_id, key in self.current.items())
        return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def judge(source: VectorSource, members: Sequence[_Hashed], model: EmbeddingModel) -> Judged:
    """Which members hold a current asset vector under ``model``. Reads descriptors only."""
    current: dict[UUID, str] = {}
    stale = missing = 0
    for start in range(0, len(members), _CHUNK):
        chunk = members[start : start + _CHUNK]
        held = source.held([one.asset_id for one in chunk])
        for member in chunk:
            rows = [
                row
                for row in held.get(member.asset_id, ())
                if row.kind is EmbeddingSubjectKind.ASSET
            ]
            key = asset_embedding_key(member.content_hash, model)
            if any(row.key == key for row in rows):
                current[member.asset_id] = key
            elif rows:
                stale += 1
            else:
                missing += 1
    return Judged(current=current, stale=stale, missing=missing)


def too_many(judged: Judged) -> str | None:
    """Why the current vectors are too many to compare, or ``None``."""
    if len(judged.current) <= ANALYTICS_MAX_COMPARED_VECTORS:
        return None
    return (
        f"scope too large: {len(judged.current)} vectors exceed the "
        f"{ANALYTICS_MAX_COMPARED_VECTORS} an analytics query compares; narrow it with class, "
        "geometry or split filters"
    )


@dataclass(frozen=True)
class Compared:
    groups: tuple[tuple[UUID, ...], ...]
    #: The current vectors compared: every one but the unusable.
    usable: frozenset[UUID]
    #: Current vectors that are all zero, or of another dimension than most of the scope's.
    unusable: int


def groups_of(source: VectorSource, judged: Judged) -> Compared:
    """The near-duplicate groups among the usable current vectors. Call :func:`too_many` first.

    A zero vector has no direction, and vectors of two dimensions cannot be compared; such a
    vector is counted unusable rather than refused, keeping the dimension most vectors have
    (the smaller on a tie).
    """
    read = {
        asset_id: source.read(asset_id, key).values
        for asset_id, key in sorted(judged.current.items(), key=lambda pair: str(pair[0]))
    }
    directed = {asset_id: values for asset_id, values in read.items() if _directed(values)}
    sizes = Counter(len(values) for values in directed.values())
    kept = min(sizes, key=lambda size: (-sizes[size], size)) if sizes else 0
    usable = {asset_id: values for asset_id, values in directed.items() if len(values) == kept}
    found = near_duplicate_groups(
        ((str(asset_id), values) for asset_id, values in usable.items()),
        ANALYTICS_NEAR_DUPLICATE_COSINE,
        ANALYTICS_MAX_COMPARED_VECTORS,
    )
    return Compared(
        groups=tuple(tuple(UUID(one) for one in group) for group in found),
        usable=frozenset(usable),
        unusable=len(read) - len(usable),
    )


def _directed(values: Sequence[float]) -> bool:
    try:
        unit(values)
    except EmbeddingInvalid:
        return False
    return True
