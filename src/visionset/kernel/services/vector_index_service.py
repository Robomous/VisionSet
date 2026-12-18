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

:meth:`VectorIndexService.search` is the one operation the surfaces serve: it builds an
index for the call, ranks the scope's filtered candidates against a subject already embedded,
or against a text query a paired encoder puts in the same space, and pages the result.
"""

from __future__ import annotations

from array import array
from collections.abc import Callable, Collection, Iterable, Mapping
from typing import Final
from uuid import UUID

from visionset.kernel.adapters.in_memory_vector_index import InMemoryVectorIndex
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    SIMILARITY_MAX_DEPTH,
    AdmissionState,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Asset,
    EmbeddingModel,
    EmbeddingSubjectKind,
    EmbeddingVector,
    RegionExtraction,
    SimilarityQuery,
    SimilarityResult,
    SimilaritySubject,
    StoredEmbedding,
    TextEncoderPair,
    TextQueryEcho,
    TextSubject,
    asset_embedding_key,
)
from visionset.kernel.domain.vector_index import (
    IndexedVector,
    VectorIndexSpec,
    VectorQueryResult,
    held_as,
    index_entry,
)
from visionset.kernel.errors import (
    AnalyticsTokenInvalid,
    AnnotationNotFound,
    AssetNotFound,
    EmbeddingInvalid,
    EmbeddingNotFound,
    ProjectNotFound,
    TextEncoderUnsupported,
)
from visionset.kernel.ports import (
    TextEmbeddingProvider,
    UnitOfWork,
    VectorIndex,
    VectorIndexBuilder,
)
from visionset.kernel.services._scope_evidence import (
    bound,
    check_cursor,
    cursor,
    label_admitted,
    member_admitted,
    needs_folds,
    project_evidence,
    read_cursor,
    refuse_reserved,
)
from visionset.kernel.services.embedding_service import current_regions, read_stored
from visionset.kernel.services.project_service import ProjectService
from visionset.kernel.services.workspace_service import WorkspaceService

_CHUNK = 500
_NO_SPLITS: Final = (
    "the scope has no split folds: folds exist only on a release published with a split "
    "recipe, and a region search over a release is refused, so filter by split in an asset "
    "search of such a release"
)
_RELEASE_REGIONS: Final = (
    "a region search reads the project's current annotations, not a release's frozen labels; "
    "search a release by asset, or search the dataset's regions"
)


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
        allowed = None if members is None else frozenset(members)
        return _query(
            index,
            self._current(project_id, index.spec),
            vector,
            model,
            k,
            None if allowed is None else lambda entry: entry.asset_id in allowed,
        )

    def search(
        self,
        project_id: UUID,
        query: SimilarityQuery,
        model: EmbeddingModel,
        *,
        encoder: TextEmbeddingProvider | None = None,
    ) -> SimilarityResult:
        """The dataset images or regions nearest the subject's own current vector, one page.

        The index is built for the call from the project's current ``model`` vectors of the
        subject's kind and dropped after it: nothing is cached and nothing is written. The
        subject is an asset or an annotation of the project whose vector is current; it need
        not be in the scope. Candidates are the scope's members (an asset search) or the
        trunk's annotations (a region search) that the filters admit, without the subject
        when ``exclude_self``; they are filtered before they are ranked. Pages run to rank
        :data:`SIMILARITY_MAX_DEPTH`. A cursor is bound to the query and to the index
        identity and the scope's evidence revision it was issued at.

        A text subject is encoded by ``encoder`` and ranks ``model`` vectors of its ``kind``.
        The encoder must be admitted and its pair's image side must be ``model``, checked
        before anything is read or run; the text is encoded once, after every other check,
        echoed in the result and never stored.

        Raises:
            TextEncoderUnsupported: a text subject with no encoder, one not admitted, or one
                whose text lands in another space than ``model``.
            TextQueryInvalid: the encoder refuses the text, such as one over its token window.
            ProjectNotFound: no such project in this workspace.
            DatasetNotFound: the scope names a dataset that is not this project's.
            ReleaseNotFound: the scope names a release that is not of this project's dataset.
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            AssetNotFound: the subject asset is not in this project.
            AnnotationNotFound: the subject annotation is not in this project.
            EmbeddingInvalid: a region search over a release, a split filter over a scope
                without folds, an annotation with no region of pixels, an ``occurrence_id``
                the annotation is not observed at, or a stored vector an index refuses.
            EmbeddingNotFound: the subject holds no current vector under ``model``.
            AnalyticsTokenInvalid: the cursor is malformed or belongs to another query.
            AnalyticsSelectionStale: the cursor was issued at another index identity or
                evidence revision.
            WorkspaceCorrupt: a stored vector's blob is gone or does not match its
                descriptor, or the scope's members cannot be read.
            InferenceConnectionNotSetUp: a text subject, and the encoder's weights are not
                in the Hugging Face cache.
        """
        subject = query.subject
        text = isinstance(subject, TextSubject)
        encoded_by = _require_pair(encoder, model).text if text else None
        spec = VectorIndexSpec.of(model, subject.kind, query.extraction)
        trunk = ProjectService(self._workspace).get_dataset(project_id)
        scope = query.scope or AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=trunk.id)
        refuse_reserved(scope.kind)
        region = subject.kind is EmbeddingSubjectKind.REGION
        evidence = project_evidence(self._workspace, project_id, scope)
        if region and scope.kind is AnalyticsScopeKind.RELEASE:
            raise EmbeddingInvalid(_RELEASE_REGIONS)
        if needs_folds(None, query.filters) and not evidence.has_folds:
            raise EmbeddingInvalid(_NO_SPLITS)
        shape = query.params(scope, model)
        if encoded_by is not None:
            shape["encoder"] = encoded_by.model_dump(mode="json")
        params = bound(shape)
        read = read_cursor(query.cursor, params)
        offset = _offset(read)
        current = self._current(project_id, spec)
        key = (
            None
            if isinstance(subject, TextSubject)
            else self._subject_key(project_id, subject, spec, current)
        )
        index = self._builder(spec, [self._entry(spec, row) for row in current.values()])
        revision = f"{index.identity}+{evidence.revision}"
        check_cursor(read, revision)
        echo = None
        held = None
        if isinstance(subject, TextSubject):
            assert encoder is not None and encoded_by is not None
            vector = encoder.embed_text(subject.text)
            echo = TextQueryEcho(text=subject.text, model=encoded_by)
        else:
            held = next(entry for entry in index.entries() if entry.key == key)
            vector = EmbeddingVector(len(held.values), array("f", held.values))
        exclude = query.exclude_self and not text
        if region:
            labels = {
                label.source.id
                for member in evidence.members
                for label in member.labels
                if label.source is not None and label_admitted(label, query.filters)
            }

            def keep(entry: IndexedVector) -> bool:
                return entry.annotation_id in labels and not (exclude and entry.key == key)
        else:
            assets = {
                member.asset_id
                for member in evidence.members
                if member_admitted(member, query.filters)
            }

            def keep(entry: IndexedVector) -> bool:
                return entry.asset_id in assets and not (
                    exclude and held is not None and entry.asset_id == held.asset_id
                )

        end = min(offset + query.limit, SIMILARITY_MAX_DEPTH)
        found = _query(index, current, vector, model, end + 1, keep)
        more = len(found.hits) > end and end < SIMILARITY_MAX_DEPTH
        return SimilarityResult(
            identity=index.identity,
            version=index.spec.version,
            metric=index.spec.metric,
            model=model,
            extraction=index.spec.extraction,
            subject_kind=subject.kind,
            text=echo,
            scope=scope,
            evidence_revision=evidence.revision,
            size=found.size,
            considered=found.considered,
            hits=found.hits[offset:end],
            next_cursor=cursor(str(end), params, revision) if more else None,
        )

    def _subject_key(
        self,
        project_id: UUID,
        subject: SimilaritySubject,
        spec: VectorIndexSpec,
        current: Mapping[str, StoredEmbedding],
    ) -> str:
        with self._workspace.unit_of_work() as uow:
            if subject.asset_id is not None:
                asset = uow.assets.get(subject.asset_id)
                if asset is None or asset.project_id != project_id:
                    raise AssetNotFound(f"no asset {subject.asset_id} in project {project_id}")
                key: str = asset_embedding_key(asset.content_hash, spec.model)
                what = f"asset {asset.id}"
            else:
                assert subject.annotation_id is not None and spec.extraction is not None
                annotation = uow.annotations.get(subject.annotation_id)
                asset = None if annotation is None else uow.assets.get(annotation.asset_id)
                if asset is None or asset.project_id != project_id:
                    raise AnnotationNotFound(
                        f"no annotation {subject.annotation_id} in project {project_id}"
                    )
                found = next(
                    (
                        (occurrence_id, region_key)
                        for one, occurrence_id, region_key in current_regions(
                            uow, asset, spec.model, spec.extraction
                        )
                        if one.id == subject.annotation_id
                    ),
                    None,
                )
                if found is None:
                    raise EmbeddingInvalid(
                        f"annotation {subject.annotation_id} has no region of pixels to compare"
                    )
                occurrence_id, key = found
                if subject.occurrence_id is not None and subject.occurrence_id != occurrence_id:
                    raise EmbeddingInvalid(
                        f"annotation {subject.annotation_id} is not observed at occurrence "
                        f"{subject.occurrence_id}"
                    )
                what = f"the region of annotation {subject.annotation_id}"
        row = current.get(key)
        if row is None or row.asset_id != asset.id:
            raise EmbeddingNotFound(
                f"{what} holds no current vector of model {spec.model_id}@{spec.revision}; "
                "embed it first"
            )
        return key

    def _current(self, project_id: UUID, spec: VectorIndexSpec) -> dict[str, StoredEmbedding]:
        return current_embeddings(self._workspace, project_id, spec)

    def _entry(self, spec: VectorIndexSpec, row: StoredEmbedding) -> IndexedVector:
        return index_entry(spec, row, read_stored(self._workspace.blob_store, row))


def _require_pair(encoder: TextEmbeddingProvider | None, model: EmbeddingModel) -> TextEncoderPair:
    if encoder is None:
        raise TextEncoderUnsupported(
            "a text search needs the curated paired image/text encoder, and none was given"
        )
    pair = encoder.pair
    if pair.admission is not AdmissionState.ADMITTED:
        raise TextEncoderUnsupported(
            f"{pair.text.model_id}@{pair.text.revision} is not admitted "
            f"({pair.admission.value}); text is encoded by the admitted pair only"
        )
    if pair.image != model:
        raise TextEncoderUnsupported(
            f"the encoder's text lands in the space of {pair.image.model_id}@"
            f"{pair.image.revision} under preprocessing {pair.image.preprocessing_hash}, and "
            f"the vectors searched are {model.model_id}@{model.revision} under "
            f"{model.preprocessing_hash}; incompatible spaces are never compared"
        )
    return pair


def current_embeddings(
    workspace: WorkspaceService,
    project_id: UUID,
    spec: VectorIndexSpec,
    asset_ids: Collection[UUID] | None = None,
) -> dict[str, StoredEmbedding]:
    """The descriptors of the project's current ``spec`` vectors by key; no blob is read.

    ``asset_ids``, when given, keeps only the vectors of those of the project's assets.

    Raises:
        ProjectNotFound: no such project in this workspace.
    """
    with workspace.unit_of_work() as uow:
        uow.read_snapshot()
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {workspace.workspace.name!r}"
            )
        assets = uow.assets.list(project.id)
        if asset_ids is not None:
            wanted = frozenset(asset_ids)
            assets = [asset for asset in assets if asset.id in wanted]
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


def index_from(
    workspace: WorkspaceService,
    spec: VectorIndexSpec,
    rows: Iterable[StoredEmbedding],
    builder: VectorIndexBuilder = InMemoryVectorIndex.build,
) -> VectorIndex:
    """An index of ``rows``, each blob read and checked.

    Raises:
        EmbeddingInvalid: a vector is all zero, of another dimension, or not of ``spec``.
        WorkspaceCorrupt: a blob is gone, no longer hashes to its name, or does not decode to
            the dimension its descriptor records.
    """
    return builder(
        spec, [index_entry(spec, row, read_stored(workspace.blob_store, row)) for row in rows]
    )


def _query(
    index: VectorIndex,
    current: Mapping[str, StoredEmbedding],
    vector: EmbeddingVector,
    model: EmbeddingModel,
    k: int,
    keep: Callable[[IndexedVector], bool] | None,
) -> VectorQueryResult:
    def live(entry: IndexedVector) -> bool:
        row = current.get(entry.key)
        return row is not None and held_as(row) == entry.held

    def accept(entry: IndexedVector) -> bool:
        return live(entry) and (keep is None or keep(entry))

    found = index.query(vector, model, k, accept=accept)
    stale = sum(not live(entry) for entry in index.entries())
    return found.model_copy(update={"stale": stale})


def _offset(read: tuple[str, str] | None) -> int:
    if read is None:
        return 0
    after = read[0]
    if not after.isdecimal() or not 0 < int(after) < SIMILARITY_MAX_DEPTH:
        raise AnalyticsTokenInvalid("the cursor is malformed or belongs to another query")
    return int(after)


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
