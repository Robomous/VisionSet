"""An exact vector index held in the process's memory: every query scans every entry.

Each entry keeps the stored ``float32`` values in an ``array``, four bytes a value, so
100,000 vectors of 768 values hold about 300 MiB of values. Nothing is written to disk.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence

from visionset.kernel.domain import EmbeddingModel, EmbeddingVector
from visionset.kernel.domain.vector_index import (
    IndexedVector,
    VectorIndexSpec,
    VectorQueryResult,
    checked_entries,
    exact_top_k,
    index_identity,
)


class InMemoryVectorIndex:
    def __init__(self, spec: VectorIndexSpec, entries: Iterable[IndexedVector]) -> None:
        """An index of ``spec`` holding ``entries``.

        Raises:
            EmbeddingInvalid: a key given twice, or entries of two dimensions.
        """
        self._spec = spec
        self._entries, self._dimension = checked_entries(entries)
        self._identity = index_identity(spec, self._entries)

    @classmethod
    def build(cls, spec: VectorIndexSpec, entries: Iterable[IndexedVector]) -> InMemoryVectorIndex:
        """An index of ``spec`` holding ``entries``; the default ``VectorIndexBuilder``.

        Raises:
            EmbeddingInvalid: a key given twice, or entries of two dimensions.
        """
        return cls(spec, entries)

    @property
    def spec(self) -> VectorIndexSpec:
        return self._spec

    @property
    def identity(self) -> str:
        return self._identity

    @property
    def dimension(self) -> int | None:
        return self._dimension

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> tuple[IndexedVector, ...]:
        return self._entries

    def query(
        self,
        vector: EmbeddingVector,
        model: EmbeddingModel,
        k: int,
        *,
        accept: Callable[[IndexedVector], bool] | None = None,
    ) -> VectorQueryResult:
        """The ``k`` entries closest to ``vector`` among those ``accept`` lets through.

        Raises:
            EmbeddingInvalid: what ``exact_top_k`` refuses.
        """
        hits, considered = exact_top_k(
            self._spec, self._entries, self._dimension, vector, model, k, accept
        )
        return VectorQueryResult(
            identity=self._identity, size=len(self._entries), considered=considered, hits=hits
        )

    def updated(
        self, added: Sequence[IndexedVector], dropped: Collection[str]
    ) -> InMemoryVectorIndex:
        """Another index: these entries without the ``dropped`` keys, with ``added``.

        Raises:
            EmbeddingInvalid: a key given twice, or entries of two dimensions.
        """
        gone = frozenset(dropped)
        kept = [entry for entry in self._entries if entry.key not in gone]
        return InMemoryVectorIndex(self._spec, [*kept, *added])
