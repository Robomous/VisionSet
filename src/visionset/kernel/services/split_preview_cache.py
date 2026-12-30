"""The members of split previews, kept so the next page does not build the manifest again.

Members are kept as plain rows, a third of the size of the models a page returns, and one entry
answers every unit, fold and class of its preview.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, NamedTuple
from uuid import UUID

from visionset.kernel.domain import AnnotationMember, AssetMember, OccurrenceMember, SplitFold
from visionset.kernel.services.marked_cache import MarkedCache

DEFAULT_SPLIT_PREVIEW_CACHE_BYTES: Final = 64 << 20
DEFAULT_SPLIT_PREVIEW_CACHE_ENTRIES: Final = 8

# One row with its ids and its slot, measured and rounded up.
_BYTES_PER_ASSET: Final = 256
_BYTES_PER_OCCURRENCE: Final = 512
_BYTES_PER_ANNOTATION: Final = 256


class AssetRow(NamedTuple):
    asset_id: UUID
    fold: SplitFold | None

    def member(self) -> AssetMember:
        return AssetMember(asset_id=self.asset_id, fold=self.fold)


class OccurrenceRow(NamedTuple):
    occurrence_id: UUID
    asset_id: UUID
    source_id: UUID
    position: int
    fold: SplitFold | None

    def member(self) -> OccurrenceMember:
        return OccurrenceMember(
            occurrence_id=self.occurrence_id,
            asset_id=self.asset_id,
            source_id=self.source_id,
            position=self.position,
            fold=self.fold,
        )


class AnnotationRow(NamedTuple):
    annotation_id: UUID
    asset_id: UUID
    label_class: str
    fold: SplitFold | None

    def member(self) -> AnnotationMember:
        return AnnotationMember(
            annotation_id=self.annotation_id,
            asset_id=self.asset_id,
            label_class=self.label_class,
            fold=self.fold,
        )


@dataclass(frozen=True)
class SplitMembers:
    """Everything a split preview lists, in page order, at the revision its token names."""

    revision: str
    schema_version: int
    assets: tuple[AssetRow, ...]
    occurrences: tuple[OccurrenceRow, ...]
    annotations: tuple[AnnotationRow, ...]
    notes: tuple[str, ...] = ()

    @property
    def nbytes(self) -> int:
        return (
            _BYTES_PER_ASSET * (1 + len(self.assets))
            + _BYTES_PER_OCCURRENCE * len(self.occurrences)
            + _BYTES_PER_ANNOTATION * len(self.annotations)
        )


class SplitPreviewCache(MarkedCache[SplitMembers]):
    def __init__(
        self,
        max_bytes: int = DEFAULT_SPLIT_PREVIEW_CACHE_BYTES,
        max_entries: int = DEFAULT_SPLIT_PREVIEW_CACHE_ENTRIES,
    ) -> None:
        super().__init__(max_bytes, max_entries)
