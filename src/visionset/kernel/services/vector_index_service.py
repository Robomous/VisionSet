"""The exact vector index of one project's current embeddings: build, rebuild and query.

The decision is "A vector index is an exact cosine scan over stored embeddings" in
``docs/content/architecture/decisions/``. **Read-only**: it reads descriptors,
annotations and blobs, and writes, changes and deletes nothing.

An index holds the vectors of one model and one subject kind whose key is **current**:
the key ``asset_embedding_key`` gives an asset's content now, or the key
``region_embedding_key`` gives one of its 2D annotations now under the extraction rule,
the judgement ``EmbeddingService.listing`` makes. A stale vector stays stored and is never
indexed; a deleted asset's vectors went with it. :meth:`VectorIndexService.rebuild` reads
only the blobs of keys the index does not hold, and its result equals a fresh
:meth:`VectorIndexService.build`. :meth:`VectorIndexService.query` judges currency again,
so an entry that went stale after the build is never returned.

Not exported from ``visionset.kernel.services`` yet: the query surface lands with #1771.
"""

from __future__ import annotations

from collections.abc import Collection
from uuid import UUID

from visionset.kernel.adapters.in_memory_vector_index import InMemoryVectorIndex
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    Asset,
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    RegionExtraction,
    StoredEmbedding,
    asset_embedding_key,
)
from visionset.kernel.domain.vector_index import (
    IndexedVector,
    VectorIndexSpec,
    VectorQueryResult,
    held_as,
    index_entry,
)
from visionset.kernel.errors import ProjectNotFound
from visionset.kernel.ports import UnitOfWork, VectorIndex, VectorIndexBuilder
from visionset.kernel.services.embedding_service import current_regions, read_stored
from visionset.kernel.services.workspace_service import WorkspaceService

_CHUNK = 500


class VectorIndexService:
    """Index a project's current embeddings of one model, and find a vector's nearest."""

    def __init__(
        self, workspace: WorkspaceService, builder: VectorIndexBuilder = InMemoryVectorIndex.build
    ) -> None:
        self._workspace = workspace
        self._builder = builder

    def build(
        self,
        project_id: UUID,
        model: EmbeddingModel,
        kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> VectorIndex:
        """An index of every current ``kind`` vector of the project under ``model``.

        ``extraction`` is read only for a region index. Every blob is read and checked.

        Raises:
            ProjectNotFound: no such project in this workspace.
            EmbeddingInvalid: a current vector is all zero, or two are of different
                dimensions.
            WorkspaceCorrupt: a blob is gone, no longer hashes to its name, or does not
                decode to the dimension its descriptor records.
        """
        spec = VectorIndexSpec.of(model, kind, extraction)
        current = self._current(project_id, spec)
        return self._builder(spec, [self._entry(spec, row) for row in current.values()])

    def rebuild(self, project_id: UUID, index: VectorIndex) -> VectorIndex:
        """``index`` brought up to the project's current vectors, reading only the new blobs.

        A held entry is dropped unless a current vector has its key, asset, annotation,
        occurrence and blob; a current vector the index does not hold so is added. An asset
        deleted and its bytes ingested again keeps its key under a new asset id, so it is
        dropped and added.
        The result has the identity and the answers of a fresh :meth:`build`.

        Raises:
            ProjectNotFound: no such project in this workspace.
            EmbeddingInvalid: a vector added is all zero, or not of the index's dimension.
            WorkspaceCorrupt: a blob added is gone, no longer hashes to its name, or does
                not decode to the dimension its descriptor records.
        """
        current = self._current(project_id, index.spec)
        wanted = {held_as(row) for row in current.values()}
        held = {entry.held for entry in index.entries()}
        dropped = {entry.key for entry in index.entries() if entry.held not in wanted}
        added = [
            self._entry(index.spec, row) for row in current.values() if held_as(row) not in held
        ]
        return index.updated(added, dropped)

    def query(
        self,
        project_id: UUID,
        index: VectorIndex,
        vector: EmbeddingVector,
        model: EmbeddingModel,
        k: int,
        *,
        members: Collection[UUID] | None = None,
    ) -> VectorQueryResult:
        """The ``k`` current entries of ``index`` closest to ``vector``, best first.

        ``members``, when given, keeps only entries of those assets: a dataset's, a
        class's or a split's, resolved by the caller. An entry that is no longer current,
        by key or by the asset, annotation, occurrence or blob it was held under, is left
        out and counted in ``stale``; a current vector the index does not hold is not found
        until :meth:`rebuild`. Every call reads the project's current keys again, as
        :meth:`build` does, before it scores.

        Raises:
            ProjectNotFound: no such project in this workspace.
            EmbeddingInvalid: ``k`` is below one, ``model`` is not the index's, ``vector``
                is all zero or not of the index's dimension.
        """
        current = self._current(project_id, index.spec)
        allowed = None if members is None else frozenset(members)

        def live(entry: IndexedVector) -> bool:
            row = current.get(entry.key)
            return row is not None and held_as(row) == entry.held

        def accept(entry: IndexedVector) -> bool:
            return live(entry) and (allowed is None or entry.asset_id in allowed)

        found = index.query(vector, model, k, accept=accept)
        stale = sum(not live(entry) for entry in index.entries())
        return found.model_copy(update={"stale": stale})

    def _current(self, project_id: UUID, spec: VectorIndexSpec) -> dict[str, StoredEmbedding]:
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            project = uow.projects.get(project_id)
            if project is None or project.workspace_id != self._workspace.workspace_id:
                raise ProjectNotFound(
                    f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
                )
            assets = uow.assets.list(project.id)
            found: dict[str, StoredEmbedding] = {}
            for start in range(0, len(assets), _CHUNK):
                chunk = assets[start : start + _CHUNK]
                held = uow.embeddings.for_assets([asset.id for asset in chunk])
                for asset in chunk:
                    rows = [row for row in held.get(asset.id, ()) if _of(spec, row)]
                    if rows:
                        keys = _current_keys(uow, asset, spec)
                        found.update((row.key, row) for row in rows if row.key in keys)
        return dict(sorted(found.items()))

    def _entry(self, spec: VectorIndexSpec, row: StoredEmbedding) -> IndexedVector:
        return index_entry(spec, row, read_stored(self._workspace.blob_store, row))


def _of(spec: VectorIndexSpec, row: StoredEmbedding) -> bool:
    return row.kind is spec.subject_kind and (
        row.model_id,
        row.revision,
        row.preprocessing_hash,
    ) == (spec.model_id, spec.revision, spec.preprocessing_hash)


def _current_keys(uow: UnitOfWork, asset: Asset, spec: VectorIndexSpec) -> frozenset[str]:
    if spec.extraction is None:
        return frozenset({asset_embedding_key(asset.content_hash, spec.model)})
    return frozenset(key for _, _, key in current_regions(uow, asset, spec.model, spec.extraction))
