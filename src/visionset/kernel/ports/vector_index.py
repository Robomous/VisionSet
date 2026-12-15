"""The port a nearest-neighbour index over stored embeddings is held behind (#1770).

An index is derived and immutable: it is built from entries, never written to, and an
update returns another index. Whatever holds it, an update that adds and drops entries
must equal a fresh build over the entries it ends with, identity and answers alike.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Sequence
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import EmbeddingModel, EmbeddingVector
from visionset.kernel.domain.vector_index import IndexedVector, VectorIndexSpec, VectorQueryResult


@runtime_checkable
class VectorIndex(Protocol):
    @property
    def spec(self) -> VectorIndexSpec: ...

    @property
    def identity(self) -> str:
        """``index_identity`` of the spec and the entries held."""
        ...

    @property
    def dimension(self) -> int | None:
        """The one dimension of the entries, ``None`` when there are none."""
        ...

    def __len__(self) -> int: ...

    def entries(self) -> tuple[IndexedVector, ...]:
        """Every entry held, in key order."""
        ...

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
        ...

    def updated(self, added: Sequence[IndexedVector], dropped: Collection[str]) -> VectorIndex:
        """Another index: these entries without the ``dropped`` keys, with ``added``.

        Raises:
            EmbeddingInvalid: what a build refuses, over the entries it ends with.
        """
        ...


class VectorIndexBuilder(Protocol):
    def __call__(self, spec: VectorIndexSpec, entries: Iterable[IndexedVector]) -> VectorIndex:
        """An index of ``spec`` holding ``entries``.

        Raises:
            EmbeddingInvalid: a key given twice, or entries of two dimensions.
        """
        ...
