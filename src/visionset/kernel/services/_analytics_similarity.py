"""Near-duplicate groups over the stored asset vectors of one named embedding model.

Only whole-asset vectors are compared. A member's vector is current when it is stored under
the key ``asset_embedding_key`` gives its content and the model now, the judgement embedding
evidence makes; a member holding asset vectors none of which is current is stale, and one
holding none is missing. Region vectors never count. Stale vectors are reported and never
compared. A comparison kept for the whole scope's vectors answers for any of its members and
any number of them. Without one the current vectors are counted before any blob is read, and
more than the bound are not compared. A current vector that cannot be compared, all zero or of a
minority dimension, is counted missing rather than refused.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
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
    ANALYTICS_MAX_BACKGROUND_VECTORS,
    ANALYTICS_MAX_COMPARED_VECTORS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.near_pairs import Compared, NearPairs
from visionset.kernel.domain.vector_similarity import near_duplicate_groups, unit
from visionset.kernel.errors import EmbeddingInvalid

NEAR_DUPLICATE_VERSION: Final = 1
_CHUNK: Final = 500


class _Hashed(Protocol):
    @property
    def asset_id(self) -> UUID: ...
    @property
    def content_hash(self) -> str: ...


class Descriptors(Protocol):
    def held(self, asset_ids: Sequence[UUID]) -> Mapping[UUID, Sequence[StoredEmbedding]]: ...


class VectorSource(Descriptors, Protocol):
    @property
    def scope(self) -> Sequence[_Hashed]:
        """Every member of the scope, whatever a query narrows it to."""
        ...

    def read(self, asset_id: UUID, key: str) -> EmbeddingVector: ...

    def kept(self, whole: Judged, model: EmbeddingModel) -> NearPairs | None:
        """The kept comparison of the whole scope's current vectors, or ``None``."""
        ...


@dataclass(frozen=True)
class Judged:
    current: dict[UUID, StoredEmbedding]
    outdated: frozenset[UUID]
    absent: frozenset[UUID]

    @property
    def stale(self) -> int:
        return len(self.outdated)

    @property
    def missing(self) -> int:
        return len(self.absent)

    @property
    def digest(self) -> str:
        """Which vectors are current, so a selection or cursor is refused once that moves."""
        return _digest(f"{asset_id}:{row.key}" for asset_id, row in self.current.items())

    @property
    def revision(self) -> str:
        """:attr:`digest` with the content of each vector, so a kept comparison is of these."""
        return _digest(
            f"{asset_id}:{row.key}:{row.content_hash}" for asset_id, row in self.current.items()
        )

    def among(self, asset_ids: Collection[UUID]) -> Judged:
        """The same judgement of some of the members."""
        named = frozenset(asset_ids)
        return Judged(
            current={one: row for one, row in self.current.items() if one in named},
            outdated=self.outdated & named,
            absent=self.absent & named,
        )


def _digest(lines: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8")).hexdigest()


def judge(source: Descriptors, members: Sequence[_Hashed], model: EmbeddingModel) -> Judged:
    """Which members hold a current asset vector under ``model``. Reads descriptors only."""
    current: dict[UUID, StoredEmbedding] = {}
    outdated: set[UUID] = set()
    absent: set[UUID] = set()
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
            found = next((row for row in rows if row.key == key), None)
            if found is not None:
                current[member.asset_id] = found
            elif rows:
                outdated.add(member.asset_id)
            else:
                absent.add(member.asset_id)
    return Judged(current, frozenset(outdated), frozenset(absent))


def too_many(judged: Judged, *, keepable: bool = False) -> str | None:
    """Why the current vectors are too many to compare now, or ``None``.

    ``keepable`` says a kept comparison would have answered. A store that could not be read is
    the same miss as one that never held it, so the reason allows for both.
    """
    if len(judged.current) <= ANALYTICS_MAX_COMPARED_VECTORS:
        return None
    unread = ", and their comparison is not kept or could not be read just now" if keepable else ""
    remedy = ", or compare the scope's vectors first" if keepable else ""
    return (
        f"scope too large: {len(judged.current)} vectors exceed the "
        f"{ANALYTICS_MAX_COMPARED_VECTORS} an analytics query compares{unread}; narrow it with "
        f"class, geometry or split filters{remedy}"
    )


def near_duplicates(
    source: VectorSource, members: Sequence[_Hashed], model: EmbeddingModel
) -> tuple[Judged, Compared | str]:
    """Which of ``members`` hold a current vector, and their groups or why they have none.

    The whole scope is judged, because its vectors are what a comparison is kept for. The groups
    are the same whether they come from a kept comparison or are compared now.
    """
    whole = judge(source, source.scope, model)
    judged = whole.among([one.asset_id for one in members])
    pairs = source.kept(whole, model)
    if pairs is not None:
        return judged, pairs.groups(judged.current)
    refusal = too_many(judged, keepable=len(whole.current) <= ANALYTICS_MAX_BACKGROUND_VECTORS)
    return judged, groups_of(source, judged) if refusal is None else refusal


def groups_of(source: VectorSource, judged: Judged) -> Compared:
    """The near-duplicate groups among the usable current vectors. Call :func:`too_many` first.

    A zero vector has no direction, and vectors of two dimensions cannot be compared; such a
    vector is counted unusable rather than refused, keeping the dimension most vectors have
    (the smaller on a tie).
    """
    read = {
        asset_id: source.read(asset_id, row.key).values
        for asset_id, row in sorted(judged.current.items(), key=lambda pair: str(pair[0]))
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
