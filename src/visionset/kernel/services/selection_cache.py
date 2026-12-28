"""The occurrences behind selection tokens, kept so the next page does not resolve one again.

Keyed by the token and by the algorithm each token in it resolves under. A token names its
scope, evidence revision, metric, grouping, bucket, filters, bins, vectors and the selection it
sits within, so two selections never share an entry. Each entry also carries the store's change
marker from before its evidence was read, and answers only while the marker is the same: with
nothing committed since, the evidence is still at the revision the token names. A commit of any
kind is a miss, and the token is judged against the evidence again.

Bounded by entries and by the estimated bytes the occurrences hold, least recently used first
out. A selection larger than the whole byte bound is served and never kept.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Final

from visionset.kernel.domain import OccurrenceRef

DEFAULT_SELECTION_CACHE_BYTES: Final = 64 << 20
DEFAULT_SELECTION_CACHE_ENTRIES: Final = 32

#: One ``OccurrenceRef`` with its ids and its slot, measured and rounded up.
_BYTES_PER_OCCURRENCE: Final = 1024

SelectionKey = tuple[str, ...]


@dataclass(frozen=True)
class SelectionMembers:
    """A resolved selection, in page order, and how many assets it shows."""

    occurrences: tuple[OccurrenceRef, ...]
    assets: int

    @property
    def nbytes(self) -> int:
        return _BYTES_PER_OCCURRENCE * (1 + len(self.occurrences))


class SelectionCache:
    """A least-recently-used map from a selection to its members at one change marker."""

    def __init__(
        self,
        max_bytes: int = DEFAULT_SELECTION_CACHE_BYTES,
        max_entries: int = DEFAULT_SELECTION_CACHE_ENTRIES,
    ) -> None:
        if max_bytes < 0:
            raise ValueError(f"max_bytes must not be negative, got {max_bytes}")
        if max_entries < 1:
            raise ValueError(f"max_entries must be at least 1, got {max_entries}")
        self._max_bytes = max_bytes
        self._max_entries = max_entries
        self._entries: OrderedDict[SelectionKey, tuple[Hashable, SelectionMembers]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    @property
    def nbytes(self) -> int:
        with self._lock:
            return self._bytes

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def get(self, key: SelectionKey, marker: Hashable) -> SelectionMembers | None:
        """The members kept under ``key`` at ``marker``, dropping any kept at another."""
        with self._lock:
            held = self._entries.get(key)
            if held is None:
                return None
            if held[0] != marker:
                self._drop(key)
                return None
            self._entries.move_to_end(key)
            return held[1]

    def keep(self, key: SelectionKey, marker: Hashable, members: SelectionMembers) -> None:
        """Keep ``members``, read after ``marker`` was, in place of any entry under ``key``."""
        with self._lock:
            if key in self._entries:
                self._drop(key)
            if members.nbytes > self._max_bytes:
                return
            self._entries[key] = (marker, members)
            self._bytes += members.nbytes
            while self._bytes > self._max_bytes or len(self._entries) > self._max_entries:
                self._drop(next(iter(self._entries)))

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._bytes = 0

    def _drop(self, key: SelectionKey) -> None:
        self._bytes -= self._entries.pop(key)[1].nbytes
