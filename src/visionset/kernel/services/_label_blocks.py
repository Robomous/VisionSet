"""Walk the labels of many assets without a read per asset or every label in memory."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Final
from uuid import UUID

from visionset.kernel.domain import Annotation
from visionset.kernel.ports import UnitOfWork

#: Assets whose labels are held at once.
LABEL_BLOCK: Final = 500


def labels_of(
    uow: UnitOfWork, asset_ids: Sequence[UUID]
) -> Iterator[tuple[UUID, list[Annotation]]]:
    """Each of ``asset_ids`` in the order given, with its labels, none being an empty list."""
    for start in range(0, len(asset_ids), LABEL_BLOCK):
        block = asset_ids[start : start + LABEL_BLOCK]
        stored = uow.annotations.list_many(block)
        for asset_id in block:
            yield asset_id, stored.get(asset_id, [])
