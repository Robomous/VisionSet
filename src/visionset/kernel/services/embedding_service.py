# usage: from visionset.kernel.services import EmbeddingService
"""Dataset embeddings: the one writer of the vectors kept beside an asset.

The decision is "Dataset embeddings are server-side vectors keyed by content" in
``docs/content/architecture/decisions/``. A request names subjects (assets, or
the regions of annotations) and a model. Each subject's key is computed from its
content, so a vector already stored under it is reused and the provider is asked
only for the keys with none, each asset once however many of its regions are
wanted.

**Strictly additive.** This service writes descriptors and blobs and nothing else:
it never changes, deletes or transfers an annotation, an asset or a stored vector.
A changed asset, model revision, preprocessing or region geometry is a new key; the
old vector stops matching and stays, listed by :meth:`list`.

Composition follows ``DepthService``: an open ``WorkspaceService`` and nothing else.
The provider is passed to :meth:`embed` and runs outside any transaction.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from io import BytesIO
from uuid import UUID

from visionset.kernel.domain import (
    MAX_EMBEDDING_SUBJECTS,
    THREE_DIMENSIONAL_GEOMETRIES,
    Asset,
    AssetTarget,
    EmbeddingKey,
    EmbeddingModel,
    EmbeddingOutcome,
    EmbeddingReport,
    EmbeddingRequest,
    EmbeddingStatus,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    EmbeddingVector,
    RegionTarget,
    StoredEmbedding,
    asset_embedding_key,
    decode_embedding,
    encode_embedding,
    region_embedding_key,
    require_image,
    sha256_hex,
)
from visionset.kernel.errors import (
    AnnotationNotAtOccurrence,
    AnnotationNotFound,
    AssetNotFound,
    EmbeddingInvalid,
    EmbeddingNotFound,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import EmbeddingProvider, UnitOfWork
from visionset.kernel.services.workspace_service import WorkspaceService

_Plan = tuple[
    tuple[EmbeddingSubject, UUID, EmbeddingKey, RegionTarget | None],
    ...,
]


class EmbeddingService:
    """Embed assets and regions, reuse what is stored, and read a vector back."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace

    def embed(
        self,
        project_id: UUID,
        subjects: Sequence[EmbeddingSubject],
        model: EmbeddingModel,
        provider: EmbeddingProvider,
    ) -> EmbeddingReport:
        """Make sure every subject has a vector under ``model``, computing only the missing.

        Duplicate subjects are one subject, reported once. The report lists each
        in the order first asked, ``reused`` when a vector was already stored
        under its key and ``computed`` when the provider was asked for it.

        Raises:
            EmbeddingInvalid: no subjects, more than ``MAX_EMBEDDING_SUBJECTS``, a
                region of a 3D geometry, an occurrence of another asset, the
                provider answered other keys, or another number of them, than it
                was asked, a vector it answered is not valid, or its vectors do
                not share one dimension.
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: a subject names an asset not in that project.
            AnnotationNotFound: a region names an annotation not in that project.
            UnsupportedMedia: a subject is on an asset that is not an image.
            AnnotationNotAtOccurrence: the occurrence is not one its annotation's
                track observes it at.
            VisionSetError: the provider refused the request.

        A provider exception that is not a ``VisionSetError`` propagates as it is;
        nothing has been written by then.
        """
        distinct = tuple(dict.fromkeys(subjects))
        if not distinct:
            raise EmbeddingInvalid("an embedding request names at least one subject")
        if len(distinct) > MAX_EMBEDDING_SUBJECTS:
            raise EmbeddingInvalid(
                f"an embedding request names at most {MAX_EMBEDDING_SUBJECTS} subjects; "
                f"got {len(distinct)}"
            )
        with self._workspace.unit_of_work() as uow:
            plan, assets, stored = self._plan(uow, project_id, distinct, model)
        missing = {
            (asset_id, key)
            for _, asset_id, key, _ in plan
            if key not in stored.get(asset_id, frozenset())
        }
        request = _request(model, plan, assets, missing)
        computed = self._ask(provider, request) if request.assets else {}
        if computed:
            self._store(project_id, distinct, model, computed, plan)
        return EmbeddingReport(
            outcomes=tuple(
                EmbeddingOutcome(
                    subject=subject,
                    asset_id=asset_id,
                    key=key,
                    status=(
                        EmbeddingStatus.COMPUTED
                        if (asset_id, key) in missing
                        else EmbeddingStatus.REUSED
                    ),
                )
                for subject, asset_id, key, _ in plan
            )
        )

    def list(self, project_id: UUID, asset_id: UUID) -> tuple[StoredEmbedding, ...]:
        """Every embedding the asset carries, current or stale, oldest first.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
        """
        with self._workspace.unit_of_work() as uow:
            asset = self._require_asset(uow, project_id, asset_id)
            return tuple(uow.embeddings.for_asset(asset.id))

    def read(self, project_id: UUID, asset_id: UUID, key: str) -> EmbeddingVector:
        """The vector stored under ``key`` for the asset, checked against its hash.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
            EmbeddingNotFound: the asset holds no vector under that key.
            WorkspaceCorrupt: the blob is gone, no longer hashes to its name, or
                does not decode to the dimension the descriptor records.
        """
        with self._workspace.unit_of_work() as uow:
            asset = self._require_asset(uow, project_id, asset_id)
            descriptor = next((e for e in uow.embeddings.for_asset(asset.id) if e.key == key), None)
        if descriptor is None:
            raise EmbeddingNotFound(f"asset {asset_id} holds no embedding under key {key}")
        subject = f"the embedding {key} of asset {asset_id} ({descriptor.content_hash})"
        try:
            with self._workspace.blob_store.get(descriptor.content_hash) as stream:
                data = stream.read()
        except FileNotFoundError as exc:
            raise WorkspaceCorrupt(f"{subject} is not in the blob store") from exc
        if sha256_hex(data) != descriptor.content_hash:
            raise WorkspaceCorrupt(f"{subject} no longer matches its content hash")
        try:
            vector = decode_embedding(data)
        except EmbeddingInvalid as exc:
            raise WorkspaceCorrupt(f"{subject} does not decode: {exc}") from exc
        if vector.dimension != descriptor.dimension:
            raise WorkspaceCorrupt(
                f"{subject} has dimension {vector.dimension}, and its descriptor says "
                f"{descriptor.dimension}"
            )
        return vector

    def _plan(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        subjects: tuple[EmbeddingSubject, ...],
        model: EmbeddingModel,
    ) -> tuple[_Plan, dict[UUID, Asset], dict[UUID, frozenset[str]]]:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        assets: dict[UUID, Asset] = {}
        plan: list[tuple[EmbeddingSubject, UUID, EmbeddingKey, RegionTarget | None]] = []
        for subject in subjects:
            if subject.kind is EmbeddingSubjectKind.ASSET:
                assert subject.asset_id is not None
                asset = self._asset(uow, project_id, subject.asset_id, assets)
                plan.append(
                    (subject, asset.id, asset_embedding_key(asset.content_hash, model), None)
                )
                continue
            assert subject.annotation_id is not None
            annotation = uow.annotations.get(subject.annotation_id)
            if annotation is None:
                raise AnnotationNotFound(f"no annotation {subject.annotation_id}")
            asset = self._asset(uow, project_id, annotation.asset_id, assets)
            if annotation.geometry.type in THREE_DIMENSIONAL_GEOMETRIES:
                raise EmbeddingInvalid(
                    f"annotation {annotation.id} is a {annotation.geometry.type.value}, "
                    f"which has no region of pixels to embed"
                )
            occurrence_id = subject.occurrence_id
            observation = uow.observation_of(annotation.id)
            if occurrence_id is not None:
                occurrence = uow.frame_occurrences.get(occurrence_id)
                if occurrence is None or occurrence.asset_id != asset.id:
                    raise EmbeddingInvalid(
                        f"occurrence {occurrence_id} is not an occurrence of the asset "
                        f"{asset.id} that annotation {annotation.id} is drawn on"
                    )
                if observation is None or observation.occurrence_id != occurrence_id:
                    raise AnnotationNotAtOccurrence(
                        f"no track observes annotation {annotation.id} at occurrence "
                        f"{occurrence_id}"
                    )
            elif observation is not None:
                occurrence_id = observation.occurrence_id
            key = region_embedding_key(
                asset.content_hash, annotation.id, occurrence_id, annotation.geometry, model
            )
            region = RegionTarget(key, annotation.id, occurrence_id, annotation.geometry)
            plan.append((subject, asset.id, key, region))
        rows = uow.embeddings.for_assets(list(assets))
        stored = {asset_id: frozenset(row.key for row in held) for asset_id, held in rows.items()}
        return tuple(plan), assets, stored

    def _ask(
        self, provider: EmbeddingProvider, request: EmbeddingRequest
    ) -> dict[EmbeddingKey, EmbeddingVector]:
        wanted = request.expected_keys()
        results = list(provider.embed(request))
        if tuple(result.key for result in results) != wanted:
            raise EmbeddingInvalid(
                f"the provider was asked for {len(wanted)} embedding(s) and answered "
                f"{len(results)}, or in another order or for other keys"
            )
        checked = {
            result.key: EmbeddingVector(
                dimension=result.vector.dimension, values=result.vector.values
            )
            for result in results
        }
        if len({vector.dimension for vector in checked.values()}) > 1:
            raise EmbeddingInvalid(
                "the provider answered vectors of different dimensions for one model"
            )
        return checked

    def _store(
        self,
        project_id: UUID,
        subjects: tuple[EmbeddingSubject, ...],
        model: EmbeddingModel,
        computed: dict[EmbeddingKey, EmbeddingVector],
        plan: _Plan,
    ) -> None:
        now = datetime.now(UTC)
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            again, _, _ = self._plan(uow, project_id, subjects, model)
            if [(asset_id, key) for _, asset_id, key, _ in again] != [
                (asset_id, key) for _, asset_id, key, _ in plan
            ]:
                raise EmbeddingInvalid(
                    "an asset, annotation or occurrence changed while its embedding was computed; "
                    "ask again"
                )
            for subject, asset_id, key, region in plan:
                vector = computed.get(key)
                if vector is None:
                    continue
                content_hash = self._workspace.blob_store.put(BytesIO(encode_embedding(vector)))
                uow.embeddings.put(
                    StoredEmbedding(
                        key=key,
                        kind=subject.kind,
                        asset_id=asset_id,
                        annotation_id=None if region is None else region.annotation_id,
                        occurrence_id=None if region is None else region.occurrence_id,
                        model_id=model.model_id,
                        revision=model.revision,
                        preprocessing_hash=model.preprocessing_hash,
                        dimension=vector.dimension,
                        content_hash=content_hash,
                        created_at=now,
                    )
                )

    def _asset(
        self, uow: UnitOfWork, project_id: UUID, asset_id: UUID, seen: dict[UUID, Asset]
    ) -> Asset:
        if asset_id not in seen:
            seen[asset_id] = require_image(self._require_asset(uow, project_id, asset_id))
        return seen[asset_id]

    def _require_asset(self, uow: UnitOfWork, project_id: UUID, asset_id: UUID) -> Asset:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        asset = uow.assets.get(asset_id)
        if asset is None or asset.project_id != project.id:
            raise AssetNotFound(f"no asset {asset_id} in project {project.name!r}")
        return asset


def _request(
    model: EmbeddingModel,
    plan: _Plan,
    assets: dict[UUID, Asset],
    missing: set[tuple[UUID, EmbeddingKey]],
) -> EmbeddingRequest:
    wanted: dict[UUID, tuple[EmbeddingKey | None, list[RegionTarget]]] = {}
    asked: set[tuple[UUID, EmbeddingKey]] = set()
    for _, asset_id, key, region in plan:
        if (asset_id, key) not in missing or (asset_id, key) in asked:
            continue
        asked.add((asset_id, key))
        asset_key, regions = wanted.setdefault(asset_id, (None, []))
        if region is None:
            wanted[asset_id] = (key, regions)
        else:
            regions.append(region)
    return EmbeddingRequest(
        model=model,
        assets=tuple(
            AssetTarget(
                asset_id=asset_id,
                content_hash=assets[asset_id].content_hash,
                asset_key=asset_key,
                regions=tuple(regions),
            )
            for asset_id, (asset_key, regions) in wanted.items()
        ),
    )
