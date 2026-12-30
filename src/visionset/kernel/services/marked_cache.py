"""Values read from a workspace, kept in memory until anything is committed to it.

Each entry carries the store's change marker from before its evidence was read, and answers only
while the marker is the same: with nothing committed since, what was read still holds. A commit
of any kind is a miss, and whoever asked judges the evidence again.

Bounded by entries and by the estimated bytes the values hold, least recently used first out. A
value larger than the whole byte bound is never kept.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Hashable
from typing import Generic, Protocol, TypeVar

CacheKey = tuple[str, ...]


class Sized(Protocol):
    @property
    def nbytes(self) -> int: ...


V = TypeVar("V", bound=Sized)


class MarkedCache(Generic[V]):
    """A least-recently-used map from a key to its value at one change marker."""

    def __init__(self, max_bytes: int, max_entries: int) -> None:
        if max_bytes < 0:
            raise ValueError(f"max_bytes must not be negative, got {max_bytes}")
        if max_entries < 1:
            raise ValueError(f"max_entries must be at least 1, got {max_entries}")
        self._max_bytes = max_bytes
        self._max_entries = max_entries
        self._entries: OrderedDict[CacheKey, tuple[Hashable, V]] = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    @property
    def nbytes(self) -> int:
        with self._lock:
            return self._bytes

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def get(self, key: CacheKey, marker: Hashable) -> V | None:
        """The value kept under ``key`` at ``marker``, dropping any kept at another."""
        with self._lock:
            held = self._entries.get(key)
            if held is None:
                return None
            if held[0] != marker:
                self._drop(key)
                return None
            self._entries.move_to_end(key)
            return held[1]

    def keep(self, key: CacheKey, marker: Hashable, value: V) -> None:
        """Keep ``value``, read after ``marker`` was, in place of any entry under ``key``."""
        with self._lock:
            if key in self._entries:
                self._drop(key)
            if value.nbytes > self._max_bytes:
                return
            self._entries[key] = (marker, value)
            self._bytes += value.nbytes
            while self._bytes > self._max_bytes or len(self._entries) > self._max_entries:
                self._drop(next(iter(self._entries)))

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._bytes = 0

    def _drop(self, key: CacheKey) -> None:
        self._bytes -= self._entries.pop(key)[1].nbytes
