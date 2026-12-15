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
A changed asset, model revision, preprocessing, region extraction rule or region geometry
is a new key; the old vector stops matching and stays, listed by :meth:`list`, and
:meth:`listing` says which are still current.

**Only confirmed labels are embedded.** A region is embedded only when a person has
confirmed the asset it is drawn on (:func:`_confirmed`); every other region is reported
``excluded`` and neither reaches the provider nor stores anything. A whole-asset subject
reads no label and is not subject to it.

Composition follows ``DepthService``: an open ``WorkspaceService`` and nothing else.
The provider is passed to :meth:`embed` and runs outside any transaction.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from uuid import UUID

from visionset.kernel.domain import (
    CONFIRMED_PROGRESS,
    DEFAULT_REGION_EXTRACTION,
    MAX_EMBEDDING_SUBJECTS,
    PROMOTABLE_STATES,
    THREE_DIMENSIONAL_GEOMETRIES,
    Annotation,
    Asset,
    AssetProgress,
    AssetTarget,
    EmbeddingExclusion,
    EmbeddingKey,
    EmbeddingListing,
    EmbeddingModel,
    EmbeddingOutcome,
    EmbeddingReport,
    EmbeddingRequest,
    EmbeddingStatus,
    EmbeddingSubject,
    EmbeddingSubjectKind,
    EmbeddingVector,
    GeometryType,
    ProgressHeld,
    RegionExtraction,
    RegionTarget,
    StoredEmbedding,
    asset_embedding_key,
    decode_embedding,
    encode_embedding,
    region_crop,
    region_embedding_key,
    require_image,
    sha256_hex,
)
from visionset.kernel.errors import (
    AnnotationNotAtOccurrence,
    AnnotationNotFound,
    AssetNotFound,
    BatchNotFound,
    EmbeddingInvalid,
    EmbeddingNotFound,
    ProjectNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import BlobStore, EmbeddingProvider, UnitOfWork
from visionset.kernel.services.workspace_service import WorkspaceService

_NO_BATCH = UUID(int=0)

_PROGRESS_CHUNK = 500

_NO_REGION_GEOMETRIES = THREE_DIMENSIONAL_GEOMETRIES | {GeometryType.CLASSIFICATION_TAG}


@dataclass(frozen=True, slots=True)
class _Item:
    subject: EmbeddingSubject
    asset_id: UUID
    key: EmbeddingKey | None
    region: RegionTarget | None
    excluded: EmbeddingExclusion | None = None

    @property
    def identity(self) -> tuple[UUID, EmbeddingKey | None, EmbeddingExclusion | None]:
        return self.asset_id, self.key, self.excluded


_Plan = tuple[_Item, ...]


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
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingReport:
        """Make sure every subject has a vector under ``model``, computing only the missing.

        Duplicate subjects are one subject, reported once. The report lists each
        in the order first asked, ``reused`` when a vector was already stored
        under its key, ``computed`` when the provider was asked for it, and ``excluded``
        for a region of an asset no person has confirmed. ``extraction`` is how each
        region becomes model input and is part of its key.

        Raises:
            EmbeddingInvalid: no subjects, more than ``MAX_EMBEDDING_SUBJECTS``, a
                region of a 3D geometry or a tag, a region with no pixels to crop
                (an empty mask, a mask of another size than its asset, an asset
                with no recorded size), an occurrence of another asset, the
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
            plan, assets, stored = self._plan(uow, project_id, distinct, model, extraction)
        missing = {
            (item.asset_id, item.key)
            for item in plan
            if item.key is not None and item.key not in stored.get(item.asset_id, frozenset())
        }
        request = _request(model, plan, assets, missing)
        computed = self._ask(provider, request) if request.assets else {}
        if computed:
            self._store(project_id, distinct, model, extraction, computed, plan)
        return EmbeddingReport(
            outcomes=tuple(_outcome(item, missing) for item in plan),
        )

    def embed_confirmed(
        self,
        project_id: UUID,
        model: EmbeddingModel,
        provider: EmbeddingProvider,
        *,
        asset_ids: Sequence[UUID] | None = None,
        batch_id: UUID | None = None,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingReport:
        """Embed every 2D region of the confirmed assets among the ones named, via :meth:`embed`.

        Name the assets, or a batch and so its members; not both. Assets nobody confirmed,
        and assets that are not images, are left out rather than reported, as are
        annotations with no region by kind (tags, 3D). A region that has no pixels to crop
        (an empty mask, a mask of another size than its asset, an asset with no recorded
        size, no labeled vertex) is reported ``excluded`` with ``no_pixels`` and does not stop
        the rest. The report lists the regions in asset order and then annotation order, and is
        empty when there are none. More than ``MAX_EMBEDDING_SUBJECTS`` regions to embed is
        refused before any is computed.

        Raises:
            EmbeddingInvalid: neither or both of ``asset_ids`` and ``batch_id``, no asset in
                ``asset_ids``, more than
                ``MAX_EMBEDDING_SUBJECTS`` regions to embed, or whatever :meth:`embed` refuses.
            ProjectNotFound: no such project in this workspace.
            BatchNotFound: no such batch in that project.
            AssetNotFound: an asset is not in that project.
        """
        if (asset_ids is None) == (batch_id is None):
            raise EmbeddingInvalid("name the assets to embed, or a batch, and not both")
        if asset_ids is not None and not asset_ids:
            raise EmbeddingInvalid("name at least one asset to embed, or a batch")
        with self._workspace.unit_of_work() as uow:
            wanted = self._members(uow, project_id, asset_ids, batch_id)
            images = [a.id for a in wanted if a.modality == "image"]
            confirmed = _confirmed(uow, images)
            by_id = {asset.id: asset for asset in wanted}
            found = [
                (
                    EmbeddingSubject.of_region(annotation.id),
                    asset_id,
                    _has_pixels(by_id[asset_id], annotation, extraction),
                )
                for asset_id in images
                if asset_id in confirmed
                for annotation in uow.annotations.list(asset_id)
                if annotation.geometry.type not in _NO_REGION_GEOMETRIES
            ]
        subjects = [subject for subject, _, has_pixels in found if has_pixels]
        done: dict[EmbeddingSubject, EmbeddingOutcome] = {}
        if subjects:
            for outcome in self.embed(project_id, subjects, model, provider, extraction).outcomes:
                done[outcome.subject] = outcome
        return EmbeddingReport(
            outcomes=tuple(
                done[subject]
                if has_pixels
                else EmbeddingOutcome(
                    subject=subject,
                    asset_id=asset_id,
                    key=None,
                    status=EmbeddingStatus.EXCLUDED,
                    reason=EmbeddingExclusion.NO_PIXELS,
                )
                for subject, asset_id, has_pixels in found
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

    def listing(
        self,
        project_id: UUID,
        asset_id: UUID,
        model: EmbeddingModel,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> tuple[EmbeddingListing, ...]:
        """:meth:`list`, each vector marked ``current`` or stale under ``model`` and ``extraction``.

        A vector is current when its key is one the asset or one of its annotations would
        get now, so a moved box, a changed image, another model or another extraction rule
        leaves the old vector stale, and so does a deleted annotation. Eligibility is not
        part of it: a current key says the vector still describes what is there, not that
        :meth:`embed` would compute it today.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: no such asset in that project.
        """
        with self._workspace.unit_of_work() as uow:
            asset = self._require_asset(uow, project_id, asset_id)
            held = uow.embeddings.for_asset(asset.id)
            current = current_keys(uow, asset, model, extraction)
        return tuple(EmbeddingListing(embedding=row, current=row.key in current) for row in held)

    def current(
        self,
        project_id: UUID,
        asset_id: UUID,
        model: EmbeddingModel,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> tuple[StoredEmbedding, ...]:
        """The stored vectors of the asset that :meth:`listing` marks current."""
        return tuple(
            item.embedding
            for item in self.listing(project_id, asset_id, model, extraction)
            if item.current
        )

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
        return read_stored(self._workspace.blob_store, descriptor)

    def _plan(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        subjects: tuple[EmbeddingSubject, ...],
        model: EmbeddingModel,
        extraction: RegionExtraction,
    ) -> tuple[_Plan, dict[UUID, Asset], dict[UUID, frozenset[str]]]:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        assets: dict[UUID, Asset] = {}
        found: list[tuple[EmbeddingSubject, Asset, Annotation | None, UUID | None]] = []
        for subject in subjects:
            if subject.kind is EmbeddingSubjectKind.ASSET:
                assert subject.asset_id is not None
                found.append(
                    (subject, self._asset(uow, project_id, subject.asset_id, assets), None, None)
                )
                continue
            assert subject.annotation_id is not None
            annotation = uow.annotations.get(subject.annotation_id)
            if annotation is None:
                raise AnnotationNotFound(f"no annotation {subject.annotation_id}")
            asset = self._asset(uow, project_id, annotation.asset_id, assets)
            if annotation.geometry.type in _NO_REGION_GEOMETRIES:
                raise EmbeddingInvalid(
                    f"annotation {annotation.id} is a {annotation.geometry.type.value}, "
                    f"which has no region of pixels to embed"
                )
            found.append(
                (subject, asset, annotation, self._occurrence(uow, subject, annotation, asset))
            )
        confirmed = _confirmed(
            uow, [asset.id for _, asset, annotation, _ in found if annotation is not None]
        )
        plan: list[_Item] = []
        for subject, asset, annotation, occurrence_id in found:
            if annotation is None:
                key = asset_embedding_key(asset.content_hash, model)
                plan.append(_Item(subject, asset.id, key, None))
            elif asset.id not in confirmed:
                plan.append(_Item(subject, asset.id, None, None, EmbeddingExclusion.NOT_CONFIRMED))
            else:
                region = _region(asset, annotation, occurrence_id, model, extraction)
                plan.append(_Item(subject, asset.id, region.key, region))
        rows = uow.embeddings.for_assets(list(assets))
        stored = {asset_id: frozenset(row.key for row in held) for asset_id, held in rows.items()}
        return tuple(plan), assets, stored

    def _occurrence(
        self,
        uow: UnitOfWork,
        subject: EmbeddingSubject,
        annotation: Annotation,
        asset: Asset,
    ) -> UUID | None:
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
                    f"no track observes annotation {annotation.id} at occurrence {occurrence_id}"
                )
        elif observation is not None:
            occurrence_id = observation.occurrence_id
        return occurrence_id

    def _members(
        self,
        uow: UnitOfWork,
        project_id: UUID,
        asset_ids: Sequence[UUID] | None,
        batch_id: UUID | None,
    ) -> tuple[Asset, ...]:
        if batch_id is not None:
            batch = uow.batches.get(batch_id)
            project = uow.projects.get(project_id)
            if project is None or project.workspace_id != self._workspace.workspace_id:
                raise ProjectNotFound(f"no project {project_id}")
            if batch is None or batch.project_id != project.id:
                raise BatchNotFound(f"no batch {batch_id} in project {project.name!r}")
            asset_ids = batch.asset_ids
        assert asset_ids is not None
        return tuple(
            self._require_asset(uow, project_id, asset_id) for asset_id in dict.fromkeys(asset_ids)
        )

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
        extraction: RegionExtraction,
        computed: dict[EmbeddingKey, EmbeddingVector],
        plan: _Plan,
    ) -> None:
        now = datetime.now(UTC)
        with self._workspace.unit_of_work() as uow:
            uow.hold_writes()
            again, _, _ = self._plan(uow, project_id, subjects, model, extraction)
            if [item.identity for item in again] != [item.identity for item in plan]:
                raise EmbeddingInvalid(
                    "an asset, annotation or occurrence changed while its embedding was computed; "
                    "ask again"
                )
            for item in plan:
                subject, asset_id, key, region = item.subject, item.asset_id, item.key, item.region
                vector = None if key is None else computed.get(key)
                if key is None or vector is None:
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
    for item in plan:
        asset_id, key, region = item.asset_id, item.key, item.region
        if key is None or (asset_id, key) not in missing or (asset_id, key) in asked:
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


def _outcome(item: _Item, missing: set[tuple[UUID, EmbeddingKey]]) -> EmbeddingOutcome:
    if item.excluded is not None:
        return EmbeddingOutcome(
            subject=item.subject,
            asset_id=item.asset_id,
            key=None,
            status=EmbeddingStatus.EXCLUDED,
            reason=item.excluded,
        )
    return EmbeddingOutcome(
        subject=item.subject,
        asset_id=item.asset_id,
        key=item.key,
        status=(
            EmbeddingStatus.COMPUTED
            if (item.asset_id, item.key) in missing
            else EmbeddingStatus.REUSED
        ),
    )


def _region(
    asset: Asset,
    annotation: Annotation,
    occurrence_id: UUID | None,
    model: EmbeddingModel,
    extraction: RegionExtraction,
) -> RegionTarget:
    if asset.width is None or asset.height is None:
        raise EmbeddingInvalid(f"asset {asset.id} records no size, so a region cannot be cropped")
    crop = region_crop(
        annotation.geometry, width=asset.width, height=asset.height, extraction=extraction
    )
    key = region_embedding_key(
        asset.content_hash, annotation.id, occurrence_id, annotation.geometry, model, extraction
    )
    return RegionTarget(key, annotation.id, occurrence_id, annotation.geometry, crop)


def read_stored(blobs: BlobStore, descriptor: StoredEmbedding) -> EmbeddingVector:
    """The vector ``descriptor`` names, checked against its hash and its dimension.

    Raises:
        WorkspaceCorrupt: the blob is gone, no longer hashes to its name, or does not
            decode to the dimension the descriptor records.
    """
    subject = (
        f"the embedding {descriptor.key} of asset {descriptor.asset_id} ({descriptor.content_hash})"
    )
    try:
        with blobs.get(descriptor.content_hash) as stream:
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


def current_regions(
    uow: UnitOfWork, asset: Asset, model: EmbeddingModel, extraction: RegionExtraction
) -> Iterator[tuple[Annotation, UUID | None, EmbeddingKey]]:
    """Each 2D annotation of the asset, its occurrence and the key its region would get now."""
    for annotation in uow.annotations.list(asset.id):
        if annotation.geometry.type in _NO_REGION_GEOMETRIES:
            continue
        observation = uow.observation_of(annotation.id)
        occurrence_id = None if observation is None else observation.occurrence_id
        yield (
            annotation,
            occurrence_id,
            region_embedding_key(
                asset.content_hash,
                annotation.id,
                occurrence_id,
                annotation.geometry,
                model,
                extraction,
            ),
        )


def current_keys(
    uow: UnitOfWork, asset: Asset, model: EmbeddingModel, extraction: RegionExtraction
) -> frozenset[str]:
    """Every key the asset and its annotations would get now under ``model`` and ``extraction``."""
    return frozenset(
        {
            asset_embedding_key(asset.content_hash, model),
            *(key for _, _, key in current_regions(uow, asset, model, extraction)),
        }
    )


def _confirmed(uow: UnitOfWork, asset_ids: Sequence[UUID]) -> frozenset[UUID]:
    """Those of ``asset_ids`` a person confirmed and nobody has written to since.

    The reading of ``annotation_service.confirmed_elsewhere`` without a job to excuse. A
    confirmation is a job holding the asset at a ``CONFIRMED_PROGRESS`` state that a person
    moved it to (its move is stamped) or that its batch's completion settled. The asset is
    eligible only when no job holds it ``pre_labeled`` and no other job's stamped move is at
    least as new as every confirmation (an unstamped one counts as oldest, so a stamped
    move after it wins). Annotations carry no timestamps, so a label added or edited in a
    batch without moving the asset's progress is invisible here, and a seeded ``annotated``
    state in a completed batch counts as confirmed, exactly as ``confirmed_elsewhere`` has it.
    It is about the asset, not each label's provenance.
    """
    ids = list(asset_ids)
    held: dict[UUID, list[ProgressHeld]] = {}
    for start in range(0, len(ids), _PROGRESS_CHUNK):
        for each in uow.progress_held(
            ids[start : start + _PROGRESS_CHUNK],
            progress=tuple(AssetProgress),
            outside_batch=_NO_BATCH,
        ):
            held.setdefault(each.asset_id, []).append(each)
    return frozenset(asset_id for asset_id, rows in held.items() if _stands_confirmed(rows))


def _stands_confirmed(rows: Sequence[ProgressHeld]) -> bool:
    if any(each.progress is AssetProgress.PRE_LABELED for each in rows):
        return False
    confirmations = [
        each
        for each in rows
        if each.progress in CONFIRMED_PROGRESS
        and (each.touched_at is not None or each.batch_state in PROMOTABLE_STATES)
    ]
    if not confirmations:
        return False
    stamps = [each.touched_at for each in confirmations]
    return not any(
        each.touched_at is not None
        and all(stamp is None or stamp < each.touched_at for stamp in stamps)
        for each in rows
        if each not in confirmations
    )


def _has_pixels(asset: Asset, annotation: Annotation, extraction: RegionExtraction) -> bool:
    if asset.width is None or asset.height is None:
        return False
    try:
        region_crop(
            annotation.geometry, width=asset.width, height=asset.height, extraction=extraction
        )
    except EmbeddingInvalid:
        return False
    return True
