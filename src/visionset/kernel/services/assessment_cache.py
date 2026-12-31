"""Format dry runs for recipe assessments, kept so a repeat does not run the format again.

A format's ``refusal_in`` answer is kept here too, under a key of its own, as a dry
run holding the refusal or nothing.

Keyed by everything the dry run reads: the release and its manifest, the split,
the recipe's canonical hash, the format and the target. A release is immutable
and a recipe is named by its content, so an entry can only describe the inputs
it was computed from. What depends on the workspace's blobs, the export budget
or the installed drivers is not in an entry; the caller answers it afresh.

Bounded by entries and by the estimated bytes the entries hold, least recently
used first out. An entry larger than the whole byte bound is served and never
kept. Concurrent misses on one key run once: the others wait for that run and
share its answer or its error; an error is not kept. A run still going when the
cache is cleared answers its callers and is not kept.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import Final

from visionset.kernel.domain import RecipeCounts, RecipeRefusal

DEFAULT_ASSESSMENT_CACHE_BYTES: Final = 64 << 20
DEFAULT_ASSESSMENT_CACHE_ENTRIES: Final = 256

#: A ``(hash, count)`` pair: the tuple, the 64-character string and its slot.
_BYTES_PER_SOURCE: Final = 192
_BYTES_PER_ENTRY: Final = 1024

AssessmentKey = tuple[str, ...]


@dataclass(frozen=True)
class DryRun:
    """What the format's dry run decided: a refusal, or counts and the sources it read.

    ``counts`` carries no ``estimated_bytes``; ``sources`` are the distinct
    content hashes the plugin read, each with how many files it was read for,
    from which the caller sums sizes as they stand.
    """

    refusal: RecipeRefusal | None = None
    counts: RecipeCounts | None = None
    sources: tuple[tuple[str, int], ...] = ()

    @property
    def nbytes(self) -> int:
        return _BYTES_PER_ENTRY + _BYTES_PER_SOURCE * len(self.sources)


class AssessmentCache:
    """A least-recently-used map from an assessment's inputs to its :class:`DryRun`."""

    def __init__(
        self,
        max_bytes: int = DEFAULT_ASSESSMENT_CACHE_BYTES,
        max_entries: int = DEFAULT_ASSESSMENT_CACHE_ENTRIES,
    ) -> None:
        if max_bytes < 0:
            raise ValueError(f"max_bytes must not be negative, got {max_bytes}")
        if max_entries < 1:
            raise ValueError(f"max_entries must be at least 1, got {max_entries}")
        self._max_bytes = max_bytes
        self._max_entries = max_entries
        self._entries: OrderedDict[AssessmentKey, DryRun] = OrderedDict()
        self._loading: dict[AssessmentKey, Future[DryRun]] = {}
        self._bytes = 0
        self._generation = 0
        self._lock = threading.Lock()

    @property
    def nbytes(self) -> int:
        with self._lock:
            return self._bytes

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)

    def __contains__(self, key: object) -> bool:
        with self._lock:
            return key in self._entries

    def get_or_run(self, key: AssessmentKey, run: Callable[[], DryRun]) -> DryRun:
        """The dry run under ``key``, calling ``run`` only when no one has it or is making it."""
        with self._lock:
            cached = self._entries.get(key)
            if cached is not None:
                self._entries.move_to_end(key)
                return cached
            pending = self._loading.get(key)
            if pending is None:
                owner: Future[DryRun] = Future()
                self._loading[key] = owner
                generation = self._generation
        if pending is not None:
            return pending.result()

        try:
            dry = run()
        except BaseException as exc:
            with self._lock:
                del self._loading[key]
            owner.set_exception(exc)
            raise
        with self._lock:
            del self._loading[key]
            if generation == self._generation:
                self._keep(key, dry)
        owner.set_result(dry)
        return dry

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._bytes = 0
            self._generation += 1

    def _keep(self, key: AssessmentKey, dry: DryRun) -> None:
        if dry.nbytes > self._max_bytes:
            return
        self._entries[key] = dry
        self._bytes += dry.nbytes
        while self._bytes > self._max_bytes or len(self._entries) > self._max_entries:
            _, evicted = self._entries.popitem(last=False)
            self._bytes -= evicted.nbytes
