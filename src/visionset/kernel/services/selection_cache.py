"""The occurrences behind selection tokens, kept so the next page does not resolve one again.

Keyed by the token and by the algorithm each token in it resolves under. A token names its
scope, evidence revision, metric, grouping, bucket, filters, bins, vectors and the selection it
sits within, so two selections never share an entry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from visionset.kernel.domain import OccurrenceRef
from visionset.kernel.services.marked_cache import MarkedCache

DEFAULT_SELECTION_CACHE_BYTES: Final = 64 << 20
DEFAULT_SELECTION_CACHE_ENTRIES: Final = 32

#: One ``OccurrenceRef`` with its ids and its slot, measured and rounded up.
_BYTES_PER_OCCURRENCE: Final = 1024


@dataclass(frozen=True)
class SelectionMembers:
    """A resolved selection, in page order, and how many assets it shows."""

    occurrences: tuple[OccurrenceRef, ...]
    assets: int

    @property
    def nbytes(self) -> int:
        return _BYTES_PER_OCCURRENCE * (1 + len(self.occurrences))


class SelectionCache(MarkedCache[SelectionMembers]):
    def __init__(
        self,
        max_bytes: int = DEFAULT_SELECTION_CACHE_BYTES,
        max_entries: int = DEFAULT_SELECTION_CACHE_ENTRIES,
    ) -> None:
        super().__init__(max_bytes, max_entries)
