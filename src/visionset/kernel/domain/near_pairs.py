# usage: from visionset.kernel.domain.near_pairs import NearPairs
"""Which stored vectors are near each other, kept as pairs so any subset can be grouped.

A group is a connected component, and a filter, a fold or a nested selection changes the
components: two vectors joined only through a third are apart once that one is left out. So
the pairs are what is kept, and :meth:`NearPairs.groups` answers for the vectors asked about
exactly what comparing those alone would.

The bytes are a header, then the ids, the dimensions and one row of bits per vector, compressed.
Reading refuses bytes of any other shape: a wrong length, ids out of order, or a row naming a
vector it was never compared with.
"""

from __future__ import annotations

import struct
import zlib
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from itertools import groupby
from typing import Final
from uuid import UUID

from visionset.kernel.domain.analytics import ANALYTICS_MAX_BACKGROUND_VECTORS

_HEADER: Final = struct.Struct("<8sI")
_MAGIC: Final = b"VSNEAR\x00\x01"
_ID_BYTES: Final = 16
_DIMENSION_BYTES: Final = 4


@dataclass(frozen=True)
class Compared:
    """The near-duplicate groups among some vectors."""

    groups: tuple[tuple[UUID, ...], ...]
    #: The current vectors compared: every one but the unusable.
    usable: frozenset[UUID]
    #: Current vectors that are all zero, or of another dimension than most of the scope's.
    unusable: int


@dataclass(frozen=True)
class NearPairs:
    """Every pair of vectors whose cosine reached the threshold, among those of one dimension."""

    #: Ordered by dimension, then by id.
    asset_ids: tuple[UUID, ...]
    #: The dimension of each vector, 0 for one that is all zero and near nothing.
    dimensions: tuple[int, ...]
    #: Bit ``j`` of row ``i`` is set when vectors ``i`` and ``j`` are near. Symmetric.
    rows: tuple[int, ...]

    @property
    def compared(self) -> int:
        """How many pairs were compared: every two vectors of one dimension."""
        return pairs_among(Counter(self.dimensions))

    def groups(self, subset: Collection[UUID]) -> Compared:
        """The groups among ``subset``, as if those vectors alone had been compared.

        Zero vectors are left out, and so is every vector not of the dimension most of the
        subset has, the smaller on a tie. Groups and their members are sorted by id.
        """
        wanted = set(subset)
        held = [at for at, one in enumerate(self.asset_ids) if one in wanted]
        sizes = Counter(self.dimensions[at] for at in held if self.dimensions[at])
        kept = min(sizes, key=lambda size: (-sizes[size], size)) if sizes else 0
        usable = [at for at in held if kept and self.dimensions[at] == kept]
        left = sum(1 << at for at in usable)
        groups = []
        while left:
            todo = left & -left
            left ^= todo
            members = []
            while todo:
                bit = todo & -todo
                at = bit.bit_length() - 1
                members.append(at)
                reached = self.rows[at] & left
                left ^= reached
                todo ^= bit | reached
            if len(members) > 1:
                groups.append(tuple(self.asset_ids[at] for at in sorted(members)))
        return Compared(
            groups=tuple(groups),
            usable=frozenset(self.asset_ids[at] for at in usable),
            unusable=len(held) - len(usable),
        )

    def to_bytes(self) -> bytes:
        """The bytes :meth:`from_bytes` reads back; equal pairs give equal bytes."""
        width = _row_bytes(len(self.asset_ids))
        body = b"".join(
            (
                *(one.bytes for one in self.asset_ids),
                *(size.to_bytes(_DIMENSION_BYTES, "little") for size in self.dimensions),
                *(row.to_bytes(width, "little") for row in self.rows),
            )
        )
        return _HEADER.pack(_MAGIC, len(self.asset_ids)) + zlib.compress(body, 1)

    @classmethod
    def from_bytes(cls, data: bytes) -> NearPairs | None:
        """The pairs ``data`` holds, or ``None`` when they are not of the shape written."""
        if len(data) < _HEADER.size:
            return None
        magic, count = _HEADER.unpack_from(data)
        if magic != _MAGIC or count > ANALYTICS_MAX_BACKGROUND_VECTORS:
            return None
        width = _row_bytes(count)
        size = count * (_ID_BYTES + _DIMENSION_BYTES + width)
        reader = zlib.decompressobj()
        try:
            body = reader.decompress(data[_HEADER.size :], size + 1)
        except zlib.error:
            return None
        if len(body) != size or not reader.eof or reader.unused_data:
            return None
        at = 0

        def fields(length: int) -> list[bytes]:
            nonlocal at
            start, at = at, at + count * length
            return [body[one : one + length] for one in range(start, at, length)] if length else []

        found = cls(
            asset_ids=tuple(UUID(bytes=one) for one in fields(_ID_BYTES)),
            dimensions=tuple(int.from_bytes(one, "little") for one in fields(_DIMENSION_BYTES)),
            rows=tuple(int.from_bytes(one, "little") for one in fields(width)),
        )
        return found if found._well_formed() else None

    def _well_formed(self) -> bool:
        order = list(zip(self.dimensions, self.asset_ids, strict=True))
        if any(one >= other for one, other in zip(order, order[1:], strict=False)):
            return False
        for dimension, members in groupby(range(len(order)), key=self.dimensions.__getitem__):
            span = list(members)
            peers = ((1 << len(span)) - 1) << span[0] if dimension else 0
            if any(self.rows[at] & ~(peers & ~(1 << at)) for at in span):
                return False
        return True


def pairs_among(sizes: Counter[int]) -> int:
    """How many pairs share a dimension, given how many vectors have each."""
    return sum(size * (size - 1) // 2 for dimension, size in sizes.items() if dimension)


def _row_bytes(count: int) -> int:
    return (count + 7) // 8
