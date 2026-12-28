"""Compare every two stored vectors of one dimension once, block by block."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from visionset.kernel.domain.near_pairs import NearPairs, pairs_among
from visionset.kernel.domain.vector_similarity import unit
from visionset.kernel.errors import EmbeddingInvalid
from visionset.kernel.ports import VectorBlockComparer


@dataclass
class _Held:
    """The vectors of one dimension: loaded blocks, and the units the next one waits for."""

    asset_ids: list[UUID] = field(default_factory=list)
    blocks: list[tuple[int, Any]] = field(default_factory=list)
    waiting: list[tuple[float, ...]] = field(default_factory=list)

    def load(self, comparer: VectorBlockComparer) -> None:
        if self.waiting:
            start = len(self.asset_ids) - len(self.waiting)
            self.blocks.append((start, comparer.load(self.waiting)))
            self.waiting = []


def find_near_pairs(
    vectors: Iterable[tuple[UUID, Sequence[float]]],
    threshold: float,
    comparer: VectorBlockComparer,
    *,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
    should_stop: Callable[[], bool] = lambda: False,
) -> NearPairs | None:
    """Every pair with cosine at least ``threshold``, or ``None`` when ``should_stop`` said so.

    ``vectors`` come in the order of their ids and are read once; only their unit vectors are
    held. ``should_stop`` is asked before each vector and before each two blocks, and
    ``on_progress`` is told the pairs compared and how many there are.

    Raises:
        EmbeddingInvalid: an id given twice, or out of order.
    """
    by_dimension: dict[int, _Held] = {}
    last: UUID | None = None
    for asset_id, values in vectors:
        if should_stop():
            return None
        if last is not None and asset_id <= last:
            raise EmbeddingInvalid("each vector compared is named once, in the order of its id")
        last = asset_id
        try:
            direction = unit(values)
        except EmbeddingInvalid:
            by_dimension.setdefault(0, _Held()).asset_ids.append(asset_id)
            continue
        held = by_dimension.setdefault(len(direction), _Held())
        held.asset_ids.append(asset_id)
        held.waiting.append(direction)
        if len(held.waiting) >= comparer.block_size:
            held.load(comparer)

    asset_ids: list[UUID] = []
    dimensions: list[int] = []
    rows: list[int] = []
    done = 0
    total = pairs_among(Counter({size: len(one.asset_ids) for size, one in by_dimension.items()}))
    on_progress(done, total)
    for dimension, held in sorted(by_dimension.items()):
        held.load(comparer)
        base = len(asset_ids)
        asset_ids += held.asset_ids
        dimensions += [dimension] * len(held.asset_ids)
        rows += [0] * len(held.asset_ids)
        for index, (start, block) in enumerate(held.blocks):
            for other_start, other in held.blocks[index:]:
                if should_stop():
                    return None
                if other_start == start:
                    within = comparer.within(block, threshold)
                    _put(rows, within, base + start, base + start)
                    done += len(within) * (len(within) - 1) // 2
                else:
                    ours, theirs = comparer.between(block, other, threshold)
                    _put(rows, ours, base + start, base + other_start)
                    _put(rows, theirs, base + other_start, base + start)
                    done += len(ours) * len(theirs)
                on_progress(done, total)
    return NearPairs(tuple(asset_ids), tuple(dimensions), tuple(rows))


def _put(rows: list[int], found: Sequence[int], first: int, over: int) -> None:
    for at, row in enumerate(found, first):
        rows[at] |= row << over
