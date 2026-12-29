"""Translation between SQLAlchemy rows and pydantic domain models.

This module is the reason the domain never sees a SQLAlchemy type. Each entity
gets one ``EntityMapping`` describing its table, its parent column, and the two
directions of the conversion; the repository in
``sqlite_metadata_store`` is written once against that description rather than
fifteen times against fifteen tables.

Most entities are flat — every field is a column — and share
``_flat_mapping``. The twelve that are not say so explicitly:

- ``AnnotationSchema``, ``Annotation``, ``IngestJob`` and ``SchemaDraft`` hold
  immutable nested values, encoded as JSON. ``AnnotationSchema`` and
  ``SchemaDraft`` also carry a timestamp, so each loses ``_flat_mapping`` twice
  over.
- ``Batch`` and ``AnnotationJob`` own child tables, so their mappings carry a
  ``write_children`` hook and rebuild their collections on read.
- ``Asset``, ``DatasetChange``, ``Release``, ``Source`` and ``Token`` encode a
  timezone-aware timestamp, which a ``String`` column must be handed as text
  rather than as a ``datetime``. ``Source`` also carries a nested
  ``VideoProvenance`` as JSON.
- ``BackgroundJob`` does both, and is the only entity here that does: three
  timestamps *and* a tuple of ``ItemFailure`` models.

Adding a timestamp to an entity costs it its flat mapping, which is worth
knowing before adding the next one.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final, Generic, Protocol, TypeVar, cast
from uuid import UUID, uuid5

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import delete, exists, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from visionset.kernel.adapters import _tables as t
from visionset.kernel.domain import (
    Annotation,
    AnnotationExample,
    AnnotationJob,
    AnnotationSchema,
    Asset,
    AssetDepth,
    AssetProgress,
    BackgroundJob,
    BackgroundJobState,
    BankEmbeddingRef,
    Batch,
    Calibration,
    ConnectionSetupState,
    ConnectionType,
    CurationItem,
    CurationItemStatus,
    CurationView,
    CurationViewMode,
    CurationViewRevision,
    CurationViewSpec,
    Dataset,
    DatasetChange,
    DatasetMember,
    DepthOrigin,
    EmbeddingSubjectKind,
    ExampleBankEntry,
    ExamplePolarity,
    FrameOccurrence,
    Geometry,
    ImageFormat,
    InferenceConnection,
    InferenceProvenance,
    IngestFailure,
    IngestInput,
    IngestJob,
    IngestState,
    ItemFailure,
    LabelClass,
    PointCloudMetadata,
    PreprocessingRecipe,
    Project,
    Release,
    ScanFrame,
    SchemaDraft,
    Source,
    SourceKind,
    SplitRecipe,
    StagedFrame,
    StoredEmbedding,
    TaskGroup,
    Token,
    Track,
    TrackObservation,
    VideoImport,
    VideoImportState,
    VideoProvenance,
    Workspace,
)
from visionset.kernel.domain.geometry import STORED_CANONICAL
from visionset.kernel.errors import WorkspaceCorrupt

_geometry_adapter: TypeAdapter[Geometry] = TypeAdapter(Geometry)


class Entity(Protocol):
    """Anything the store persists: a pydantic model addressed by a UUID."""

    id: UUID


T = TypeVar("T", bound=Entity)
M = TypeVar("M", bound=Entity)
#: Contravariant: used only as a parameter type below, and the PEP 695 ``[T]``
#: this class used to declare its type parameter with infers exactly this
#: variance automatically — a plain ``TypeVar`` does not, and defaults to
#: invariant, which a strict Protocol check on a write-only position rejects.
T_contra = TypeVar("T_contra", bound=Entity, contravariant=True)


class ChildWriter(Protocol[T_contra]):
    """How an entity's child rows are written, told whether the parent is new.

    ``inserting`` is keyword-only because it is the whole of what distinguishes
    the two calls, and a bare ``True`` at a call site says nothing. Batches use
    it to write membership once and never again; jobs ignore it, and say so.
    """

    def __call__(self, session: Session, entity: T_contra, *, inserting: bool) -> None: ...


@dataclass(frozen=True)
class EntityMapping(Generic[T]):
    """How one domain model is stored, read back, and scoped to its parent.

    ``parent_column`` is ``None`` only for ``Workspace``, the single root
    entity; for everything else it names the one foreign key that
    ``Repository.list`` filters on.
    """

    row: type[t.Base]
    parent_column: str | None
    to_row: Callable[[T], t.Base]
    to_domain: Callable[[Session, Any], T]
    write_children: ChildWriter[T] | None = None
    #: Reads what ``to_domain`` looks up for each of ``rows`` at once. ``to_domain`` finds it in
    #: the session for as long as the caller holds what this returns.
    preload: Callable[[Session, Sequence[Any]], object] | None = None


def _columns(row: Any) -> dict[str, Any]:
    return {column.name: getattr(row, column.name) for column in row.__table__.columns}


def _flat_mapping(
    domain: type[M], row: type[t.Base], parent_column: str | None
) -> EntityMapping[M]:
    """Mapping for an entity whose fields are exactly its table's columns.

    The casts bridge ``Entity`` (which promises only a ``id``) and pydantic's
    API. Every call site below passes a real ``BaseModel`` subclass; expressing
    that as a bound would need an intersection type, which Python has no syntax
    for.
    """
    model = cast(type[BaseModel], domain)

    def to_row(entity: M) -> t.Base:
        return row(**cast(BaseModel, entity).model_dump())

    def to_domain(_: Session, stored: Any) -> M:
        return cast(M, model.model_validate(_columns(stored)))

    return EntityMapping(row=row, parent_column=parent_column, to_row=to_row, to_domain=to_domain)


# --- Entities with nested immutable values, stored as JSON ------------------


def _project_to_row(entity: Project) -> t.Base:
    """Hand-written for ``created_at``, for the reason ``_schema_to_row`` gives."""
    return t.ProjectRow(
        id=entity.id,
        workspace_id=entity.workspace_id,
        name=entity.name,
        description=entity.description,
        created_at=None if entity.created_at is None else entity.created_at.isoformat(),
    )


def _project_to_domain(_: Session, row: Any) -> Project:
    return Project(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        description=row.description,
        created_at=None if row.created_at is None else datetime.fromisoformat(row.created_at),
    )


def _schema_to_row(entity: AnnotationSchema) -> t.Base:
    """Hand-written because ``classes`` and ``created_at`` both need it.

    A timestamp is what costs an entity its ``_flat_mapping``: that dumps in
    python mode and would hand sqlite3's deprecated adapter a ``datetime``,
    writing a second timestamp format. A tuple of ``LabelClass`` models is not a
    JSON column's business either.
    """
    return t.AnnotationSchemaRow(
        id=entity.id,
        project_id=entity.project_id,
        version=entity.version,
        classes=[c.model_dump(mode="json") for c in entity.classes],
        description=entity.description,
        created_at=None if entity.created_at is None else entity.created_at.isoformat(),
        # ``.value``, not the member: a ``StrEnum`` *is* a ``str``, so writing the
        # member works and stores the same text — but only by accident of the
        # subclass, and nothing here would notice if the enum stopped being one.
        provenance=None if entity.provenance is None else entity.provenance.value,
    )


def _schema_to_domain(_: Session, row: Any) -> AnnotationSchema:
    return AnnotationSchema(
        id=row.id,
        project_id=row.project_id,
        version=row.version,
        classes=tuple(LabelClass.model_validate(c) for c in row.classes),
        description=row.description,
        created_at=None if row.created_at is None else datetime.fromisoformat(row.created_at),
        provenance=row.provenance,
    )


def _schema_draft_to_row(entity: SchemaDraft) -> t.Base:
    """Hand-written for ``_schema_to_row``'s two reasons: JSON classes, and a timestamp."""
    return t.SchemaDraftRow(
        id=entity.id,
        project_id=entity.project_id,
        kind=entity.kind.value,
        classes=[declared.model_dump(mode="json") for declared in entity.classes],
        note=entity.note,
        based_on=entity.based_on,
        revision=entity.revision,
        updated_at=entity.updated_at.isoformat(),
    )


def _schema_draft_to_domain(_: Session, stored: Any) -> SchemaDraft:
    return SchemaDraft.model_validate(_columns(stored))


def _ingest_job_to_row(entity: IngestJob) -> t.Base:
    """Spelled out rather than left to ``_flat_mapping``, which dumps in python
    mode and would hand a tuple of ``IngestFailure`` models to a ``JSON`` column.
    """
    return t.IngestJobRow(
        id=entity.id,
        source_id=entity.source_id,
        state=entity.state,
        error=entity.error,
        batch_id=entity.batch_id,
        batch_name=entity.batch_name,
        processed=entity.processed,
        total=entity.total,
        failures=[failure.model_dump(mode="json") for failure in entity.failures],
        group_label=entity.group_label,
    )


def _ingest_job_to_domain(_: Session, row: Any) -> IngestJob:
    return IngestJob(
        id=row.id,
        source_id=row.source_id,
        state=IngestState(row.state),
        error=row.error,
        batch_id=row.batch_id,
        batch_name=row.batch_name,
        processed=row.processed,
        total=row.total,
        failures=tuple(IngestFailure.model_validate(f) for f in row.failures),
        group_label=row.group_label,
    )


def _background_job_to_row(entity: BackgroundJob) -> t.Base:
    """Both reasons an entity loses ``_flat_mapping``, in one model.

    Three timestamps that a ``String`` column must be handed as text, and a tuple
    of ``ItemFailure`` models a ``JSON`` column has no business receiving. Either
    alone would cost this pair; it has both.
    """
    return t.JobRow(
        id=entity.id,
        type=entity.type,
        payload=dict(entity.payload),
        state=entity.state,
        idempotent=entity.idempotent,
        processed=entity.processed,
        total=entity.total,
        failures=[failure.model_dump(mode="json") for failure in entity.failures],
        error=entity.error,
        result=dict(entity.result),
        cancel_requested=entity.cancel_requested,
        attempt=entity.attempt,
        worker=entity.worker,
        created_at=entity.created_at.isoformat(),
        started_at=None if entity.started_at is None else entity.started_at.isoformat(),
        finished_at=None if entity.finished_at is None else entity.finished_at.isoformat(),
        error_code=entity.error_code,
    )


def _background_job_to_domain(_: Session, row: Any) -> BackgroundJob:
    return BackgroundJob(
        id=row.id,
        type=row.type,
        payload=row.payload,
        state=BackgroundJobState(row.state),
        idempotent=bool(row.idempotent),
        processed=row.processed,
        total=row.total,
        failures=tuple(ItemFailure.model_validate(f) for f in row.failures),
        error=row.error,
        result=row.result,
        cancel_requested=bool(row.cancel_requested),
        attempt=row.attempt,
        worker=row.worker,
        created_at=datetime.fromisoformat(row.created_at),
        started_at=None if row.started_at is None else datetime.fromisoformat(row.started_at),
        finished_at=None if row.finished_at is None else datetime.fromisoformat(row.finished_at),
        error_code=row.error_code,
    )


INFERENCE_PROVENANCE_NAMESPACE: Final = UUID("c8e7cf07-96eb-4aa8-9563-ad183631ccbd")
"""The UUIDv5 namespace ``inference_provenance`` ids are derived in. Changing it splits rows."""


def _inference_columns(value: InferenceProvenance) -> dict[str, Any]:
    """The stored content; an unrecorded field is absent, so a record's id never changes."""
    columns = value.model_dump(mode="json")
    if not value.components:
        del columns["components"]
    if value.minimum_confidence is None:
        del columns["minimum_confidence"]
    return columns


def inference_provenance_id(value: InferenceProvenance) -> UUID:
    """The id of the stored row holding exactly ``value``: equal content, one row."""
    canonical = json.dumps(_inference_columns(value), sort_keys=True, separators=(",", ":"))
    return uuid5(INFERENCE_PROVENANCE_NAMESPACE, canonical)


def _annotation_to_row(entity: Annotation) -> t.Base:
    return t.AnnotationRow(
        id=entity.id,
        asset_id=entity.asset_id,
        label_class=entity.label_class,
        schema_version=entity.schema_version,
        geometry=entity.geometry.model_dump(mode="json"),
        attributes=dict(entity.attributes),
        provenance=entity.provenance,
        model_ref=entity.model_ref,
        confidence=entity.confidence,
        job_id=entity.job_id,
        inference_id=(
            None if entity.inference is None else inference_provenance_id(entity.inference)
        ),
        derivation=None if entity.derivation is None else entity.derivation.model_dump(mode="json"),
    )


def _annotation_write_children(session: Session, entity: Annotation, *, inserting: bool) -> None:
    """Store the label's inference record unless an equal one is already stored."""
    if entity.inference is None:
        return
    session.execute(
        sqlite_insert(t.InferenceProvenanceRow)
        .values(
            id=inference_provenance_id(entity.inference),
            **(
                {"components": None, "minimum_confidence": None}
                | _inference_columns(entity.inference)
            ),
        )
        .on_conflict_do_nothing(index_elements=["id"])
    )


def _inference_of(session: Session, inference_id: UUID | None) -> InferenceProvenance | None:
    if inference_id is None:
        return None
    row = session.get(t.InferenceProvenanceRow, inference_id)
    if row is None:
        raise WorkspaceCorrupt(
            f"an annotation names inference record {inference_id}, which is not stored"
        )
    return InferenceProvenance.model_validate(
        {
            name: getattr(row, name)
            for name in InferenceProvenance.model_fields
            if name != "components"
        }
        | {"components": row.components or ()}
    )


#: Ids in one related read, under the host-parameter ceiling builds before 3.32 put at 999.
_RELATED_READ: Final = 900


def _preload_inference(session: Session, rows: Sequence[Any]) -> object:
    record = t.InferenceProvenanceRow
    named = list({row.inference_id for row in rows if row.inference_id is not None})
    return [
        session.scalars(select(record).where(record.id.in_(named[at : at + _RELATED_READ]))).all()
        for at in range(0, len(named), _RELATED_READ)
    ]


def _annotation_to_domain(session: Session, row: Any) -> Annotation:
    return Annotation(
        id=row.id,
        asset_id=row.asset_id,
        label_class=row.label_class,
        schema_version=row.schema_version,
        geometry=_geometry_adapter.validate_python(row.geometry, context={STORED_CANONICAL: True}),
        attributes=row.attributes,
        provenance=row.provenance,
        model_ref=row.model_ref,
        confidence=row.confidence,
        job_id=row.job_id,
        inference=_inference_of(session, row.inference_id),
        derivation=row.derivation,
    )


def _change_to_row(entity: DatasetChange) -> t.Base:
    return t.DatasetChangeRow(
        id=entity.id,
        dataset_id=entity.dataset_id,
        operation=entity.operation,
        subject_ids=[str(s) for s in entity.subject_ids],
        actor=entity.actor,
        occurred_at=entity.occurred_at.isoformat(),
    )


def _change_to_domain(_: Session, row: Any) -> DatasetChange:
    return DatasetChange(
        id=row.id,
        dataset_id=row.dataset_id,
        operation=row.operation,
        subject_ids=[UUID(s) for s in row.subject_ids],
        actor=row.actor,
        occurred_at=datetime.fromisoformat(row.occurred_at),
    )


def _video_to_json(video: VideoProvenance | None) -> dict[str, Any] | None:
    """``VideoProvenance`` as stored, with the default cut keys omitted.

    Omitted, not stored as ``[]`` or ``100``: the source-origin index compares
    ``json_extract`` of these keys, and rows written before each feature
    existed have no key — a whole-clip, unscaled selection must serialize the
    same way, or the index would hold two spellings of one origin.

    ``materializer`` and ``policy_version`` are dropped on the same terms, one
    step weaker: neither is an index term, so this is about the blob rather than
    about uniqueness. A source nothing materialized under a policy this build
    knows — every clip registered before browser import — carries neither key,
    and ``null`` would be a second spelling of that same absence. Both are
    dropped only when they are ``None``, never at a matching value: a stamped
    ``policy_version`` is written out even when it equals today's constant,
    because the constant is expected to move and an omitted one would then be
    indistinguishable from the legacy row that never had the key.

    ``sample_counts`` is dropped when empty, so a rate cut's blob is what it was
    before exact counts existed. An exact-count cut stores ``extraction_fps`` as
    ``null``, which the origin index reads as ``0``.
    """
    if video is None:
        return None
    dump = video.model_dump(mode="json")
    if not dump["ranges"]:
        del dump["ranges"]
    if not dump["sample_counts"]:
        del dump["sample_counts"]
    if dump["scale_percent"] == 100:
        del dump["scale_percent"]
    if dump["materializer"] is None:
        del dump["materializer"]
    if dump["policy_version"] is None:
        del dump["policy_version"]
    return dump


def _calibration_to_json(calibration: Calibration | None) -> dict[str, Any] | None:
    return None if calibration is None else calibration.model_dump(mode="json")


def _calibration_from_json(stored: dict[str, Any] | None) -> Calibration | None:
    return None if stored is None else Calibration.model_validate(stored)


def _source_to_row(entity: Source) -> t.Base:
    return t.SourceRow(
        id=entity.id,
        project_id=entity.project_id,
        kind=entity.kind,
        # ``path`` is the column's historical name; the domain field is `locator`.
        path=entity.locator,
        display_name=entity.display_name,
        # Spelled out for the reason ``_release_to_row`` is: ``_flat_mapping``
        # dumps in python mode and would hand a ``datetime`` to a ``String``
        # column, which sqlite3 accepts through a deprecated adapter and writes
        # in a second timestamp format.
        registered_at=entity.registered_at.isoformat(),
        capture_params=dict(entity.capture_params),
        video=_video_to_json(entity.video),
        calibration=_calibration_to_json(entity.calibration),
        frame=None if entity.frame is None else entity.frame.value,
    )


def _source_to_domain(_: Session, row: Any) -> Source:
    return Source(
        id=row.id,
        project_id=row.project_id,
        kind=SourceKind(row.kind),
        # ``row.path`` is the column's historical name; it fills the domain's `locator`.
        locator=row.path,
        display_name=row.display_name,
        registered_at=datetime.fromisoformat(row.registered_at),
        capture_params=row.capture_params,
        video=None if row.video is None else VideoProvenance.model_validate(row.video),
        calibration=_calibration_from_json(row.calibration),
        frame=None if row.frame is None else ScanFrame(row.frame),
    )


def _video_import_to_row(entity: VideoImport) -> t.Base:
    """Spelled out for ``_release_to_row``'s reason: two ``datetime`` columns."""
    return t.VideoImportRow(
        id=entity.id,
        project_id=entity.project_id,
        source_id=entity.source_id,
        state=entity.state,
        expected_frame_count=entity.expected_frame_count,
        received_frame_count=entity.received_frame_count,
        batch_name=entity.batch_name,
        group_label=entity.group_label,
        target_batch_id=entity.target_batch_id,
        batch_id=entity.batch_id,
        started_at=entity.started_at.isoformat(),
        updated_at=entity.updated_at.isoformat(),
    )


def _video_import_to_domain(_: Session, row: Any) -> VideoImport:
    return VideoImport(
        id=row.id,
        project_id=row.project_id,
        source_id=row.source_id,
        state=VideoImportState(row.state),
        expected_frame_count=row.expected_frame_count,
        received_frame_count=row.received_frame_count,
        batch_name=row.batch_name,
        group_label=row.group_label,
        target_batch_id=row.target_batch_id,
        batch_id=row.batch_id,
        started_at=datetime.fromisoformat(row.started_at),
        updated_at=datetime.fromisoformat(row.updated_at),
    )


def _asset_to_row(entity: Asset) -> t.Base:
    """Spelled out rather than flat, for ``_release_to_row``'s reason.

    ``ingested_at`` made this the fifth entity that cannot use
    ``_flat_mapping``: it dumps in python mode and would hand a ``datetime`` to
    a ``String`` column, which sqlite3 accepts through a deprecated adapter and
    writes in a second format alongside every other timestamp in the schema.
    """
    return t.AssetRow(
        id=entity.id,
        project_id=entity.project_id,
        modality=entity.modality,
        content_hash=entity.content_hash,
        uri=entity.uri,
        width=entity.width,
        height=entity.height,
        format=entity.format,
        source_id=entity.source_id,
        frame_index=entity.frame_index,
        frame_timestamp=entity.frame_timestamp,
        thumbnail_hash=entity.thumbnail_hash,
        ingested_at=None if entity.ingested_at is None else entity.ingested_at.isoformat(),
        calibration=_calibration_to_json(entity.calibration),
        point_cloud=(
            None if entity.point_cloud is None else entity.point_cloud.model_dump(mode="json")
        ),
        group_label=entity.group_label,
    )


def _asset_to_domain(_: Session, row: Any) -> Asset:
    return Asset(
        id=row.id,
        project_id=row.project_id,
        modality=row.modality,
        content_hash=row.content_hash,
        uri=row.uri,
        width=row.width,
        height=row.height,
        format=None if row.format is None else ImageFormat(row.format),
        source_id=row.source_id,
        frame_index=row.frame_index,
        frame_timestamp=row.frame_timestamp,
        thumbnail_hash=row.thumbnail_hash,
        ingested_at=None if row.ingested_at is None else datetime.fromisoformat(row.ingested_at),
        calibration=_calibration_from_json(row.calibration),
        point_cloud=(
            None if row.point_cloud is None else PointCloudMetadata.model_validate(row.point_cloud)
        ),
        group_label=row.group_label,
        has_depth=bool(row.has_depth),
    )


def _token_to_row(entity: Token) -> t.Base:
    return t.TokenRow(
        id=entity.id,
        workspace_id=entity.workspace_id,
        name=entity.name,
        secret_hash=entity.secret_hash,
        # Spelled out for ``_source_to_row``'s reason: ``_flat_mapping`` dumps in
        # python mode and would hand a ``datetime`` to a ``String`` column.
        created_at=entity.created_at.isoformat(),
        revoked_at=None if entity.revoked_at is None else entity.revoked_at.isoformat(),
    )


def _token_to_domain(_: Session, row: Any) -> Token:
    return Token(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        secret_hash=row.secret_hash,
        created_at=datetime.fromisoformat(row.created_at),
        revoked_at=None if row.revoked_at is None else datetime.fromisoformat(row.revoked_at),
    )


def _connection_to_row(entity: InferenceConnection) -> t.Base:
    """Two timestamps are already enough to cost this pair ``_flat_mapping``.

    The two enums are written as members rather than as ``.value`` on the warning
    this module carries above: a ``StrEnum`` member is a ``str``, so the wrong
    spelling round-trips through SQLite unnoticed and shows up as a value nobody
    can match on.
    """
    return t.InferenceConnectionRow(
        id=entity.id,
        name=entity.name,
        connection_type=entity.connection_type.value,
        model_id=entity.model_id,
        model_revision=entity.model_revision,
        device=entity.device,
        precision=entity.precision,
        endpoint_url=entity.endpoint_url,
        setup_state=entity.setup_state.value,
        created_at=entity.created_at.isoformat(),
        updated_at=entity.updated_at.isoformat(),
        model_family=entity.model_family,
        provider_id=entity.provider_id,
        credential_env=entity.credential_env,
        origin=entity.origin.value,
    )


def _connection_to_domain(_: Session, row: Any) -> InferenceConnection:
    return InferenceConnection(
        id=row.id,
        name=row.name,
        connection_type=ConnectionType(row.connection_type),
        model_id=row.model_id,
        model_revision=row.model_revision,
        device=row.device,
        precision=row.precision,
        endpoint_url=row.endpoint_url,
        setup_state=ConnectionSetupState(row.setup_state),
        created_at=datetime.fromisoformat(row.created_at),
        updated_at=datetime.fromisoformat(row.updated_at),
        # Read straight through, empty string included: a row that was looked at
        # and declared nothing must not come back as one nobody has looked at.
        model_family=row.model_family,
        provider_id=row.provider_id,
        credential_env=row.credential_env,
        origin=row.origin,
    )


def _release_to_row(entity: Release) -> t.Base:
    return t.ReleaseRow(
        id=entity.id,
        dataset_id=entity.dataset_id,
        tag=entity.tag,
        manifest_hash=entity.manifest_hash,
        schema_version=entity.schema_version,
        asset_count=entity.asset_count,
        annotation_count=entity.annotation_count,
        split=None if entity.split is None else entity.split.model_dump(mode="json"),
        # Spelled out rather than left to ``_flat_mapping``, which dumps in
        # python mode and would hand a ``datetime`` object to a ``String``
        # column. sqlite3 would take it, via a deprecated adapter, and write a
        # second timestamp format alongside ``dataset_change.occurred_at``.
        created_at=entity.created_at.isoformat(),
        visionset_version=entity.visionset_version,
        unreviewed_asset_count=entity.unreviewed_asset_count,
        excluded_estimated_depth_count=entity.excluded_estimated_depth_count,
    )


def _recipe_to_row(entity: PreprocessingRecipe) -> t.Base:
    return t.PreprocessingRecipeRow(
        id=entity.id,
        project_id=entity.project_id,
        name=entity.name,
        spec=entity.spec.model_dump(mode="json"),
        created_at=entity.created_at.isoformat(),
        updated_at=entity.updated_at.isoformat(),
    )


def _recipe_to_domain(_: Session, row: Any) -> PreprocessingRecipe:
    return PreprocessingRecipe.model_validate(_columns(row))


def _release_to_domain(_: Session, row: Any) -> Release:
    return Release(
        id=row.id,
        dataset_id=row.dataset_id,
        tag=row.tag,
        manifest_hash=row.manifest_hash,
        schema_version=row.schema_version,
        asset_count=row.asset_count,
        annotation_count=row.annotation_count,
        split=None if row.split is None else SplitRecipe.model_validate(row.split),
        unreviewed_asset_count=row.unreviewed_asset_count or 0,
        excluded_estimated_depth_count=row.excluded_estimated_depth_count or 0,
        created_at=datetime.fromisoformat(row.created_at),
        visionset_version=row.visionset_version,
    )


# --- Entities owning a child table -----------------------------------------


def _batch_to_row(entity: Batch) -> t.Base:
    return t.BatchRow(
        id=entity.id,
        project_id=entity.project_id,
        name=entity.name,
        state=entity.state,
        schema_version=entity.schema_version,
        parent_batch_id=entity.parent_batch_id,
    )


def _batch_to_domain(session: Session, row: Any) -> Batch:
    members = session.scalars(
        select(t.BatchAssetRow.asset_id)
        .where(t.BatchAssetRow.batch_id == row.id)
        .order_by(t.BatchAssetRow.position)
    ).all()
    return batch_head(row, members)


def batch_head(row: Any, members: Sequence[UUID] = ()) -> Batch:
    return Batch(
        id=row.id,
        project_id=row.project_id,
        name=row.name,
        state=row.state,
        schema_version=row.schema_version,
        parent_batch_id=row.parent_batch_id,
        asset_ids=list(members),
    )


def _batch_write_children(session: Session, entity: Batch, *, inserting: bool) -> None:
    """Write the batch's membership — **at creation, and never again**.

    ``Repository.update`` replaces a whole entity and a ``Batch`` carries every
    member, so a delete-and-reinsert here let two callers adding *different*
    assets to one draft clobber each other while both answered ``200``.
    Insert-if-absent is not the fix: a stale entity would then *resurrect* a
    member another writer had just removed. Both directions come from writing a
    whole collection derived from an already-stale copy, so the write is removed
    rather than narrowed.

    Membership is written exactly once per member, when the batch is created,
    and from then on only by ``UnitOfWork.add_batch_assets`` /
    ``remove_batch_assets``. Every other update of a batch — a state transition,
    a schema pin — leaves its membership entirely alone.

    The cost: **``Batch.asset_ids`` is not writable through
    ``Repository.update``**, so a stored membership cannot be reordered by
    handing back a permuted list. Nothing offers that — order is the order
    assets were added, and the two narrow writes preserve it.
    """
    if not inserting or not entity.asset_ids:
        return
    session.add_all(
        t.BatchAssetRow(batch_id=entity.id, asset_id=asset_id, position=position)
        for position, asset_id in enumerate(entity.asset_ids)
    )


def _job_to_row(entity: AnnotationJob) -> t.Base:
    return t.AnnotationJobRow(
        id=entity.id,
        task_group_id=entity.task_group_id,
        state=entity.state,
        assignee=entity.assignee,
    )


def _job_to_domain(session: Session, row: Any) -> AnnotationJob:
    # Ordered, and that is a contract rather than a nicety: the dict this builds
    # is what JobService.next_pending pages through, so the batch's asset order
    # has to survive the round trip.
    rows = session.execute(
        select(t.AnnotationJobAssetRow.asset_id, t.AnnotationJobAssetRow.progress)
        .where(t.AnnotationJobAssetRow.job_id == row.id)
        .order_by(t.AnnotationJobAssetRow.position)
    ).all()
    return job_head(row, {asset_id: AssetProgress(progress) for asset_id, progress in rows})


def job_head(row: Any, progress: Mapping[UUID, AssetProgress] | None = None) -> AnnotationJob:
    return AnnotationJob(
        id=row.id,
        task_group_id=row.task_group_id,
        state=row.state,
        assignee=row.assignee,
        progress=dict(progress or {}),
    )


def _job_write_children(session: Session, entity: AnnotationJob, *, inserting: bool) -> None:
    """Write the job's per-asset rows — but never overwrite a stored ``progress``.

    Reconciled on every write, unlike ``_batch_write_children``, because a job's
    membership is fixed at approval and never edited, so there is no second
    writer for this delete to lose. It is **not** delete-everything-and-insert:
    it upserts by key and deletes only what the entity no longer carries.

    ``progress`` is the one child column two callers contend over, so it has its
    own narrow write (``UnitOfWork.set_asset_progress``). A wholesale rewrite
    here would silently undo one of those every time an unrelated field of the
    job moved — ``JobService.complete`` reads a job, sets ``state``, and would
    put back the progress map as it stood before whatever landed while it was
    deciding. So the row's progress is written exactly once, when the row is
    inserted, and from then on only by the guarded update. ``position`` is still
    reconciled, because it is derived from the entity's own ordering and nothing
    else writes it.
    """
    session.execute(
        delete(t.AnnotationJobAssetRow)
        .where(t.AnnotationJobAssetRow.job_id == entity.id)
        .where(t.AnnotationJobAssetRow.asset_id.not_in(entity.progress))
    )
    if not entity.progress:
        return
    statement = sqlite_insert(t.AnnotationJobAssetRow).values(
        [
            {
                "job_id": entity.id,
                "asset_id": asset_id,
                "progress": progress,
                "position": position,
                "began_labeled": exists().where(t.AnnotationRow.asset_id == asset_id),
            }
            for position, (asset_id, progress) in enumerate(entity.progress.items())
        ]
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["job_id", "asset_id"],
            set_={"position": statement.excluded.position},
        )
    )


def asset_depth_to_row(depth: AssetDepth) -> t.AssetDepthRow:
    """Hand-written for ``created_at``, for the reason ``_schema_to_row`` gives."""
    return t.AssetDepthRow(
        asset_id=depth.asset_id,
        content_hash=depth.content_hash,
        width=depth.width,
        height=depth.height,
        valid_pixel_count=depth.valid_pixel_count,
        min_depth_m=depth.min_depth_m,
        max_depth_m=depth.max_depth_m,
        source=depth.source,
        origin=depth.origin.value,
        created_at=depth.created_at.isoformat(),
    )


def asset_depth_to_domain(row: Any) -> AssetDepth:
    return AssetDepth(
        asset_id=row.asset_id,
        content_hash=row.content_hash,
        width=row.width,
        height=row.height,
        valid_pixel_count=row.valid_pixel_count,
        min_depth_m=row.min_depth_m,
        max_depth_m=row.max_depth_m,
        source=row.source,
        origin=DepthOrigin(row.origin),
        created_at=datetime.fromisoformat(row.created_at),
    )


def stored_embedding_to_row(embedding: StoredEmbedding) -> t.AssetEmbeddingRow:
    """Hand-written for ``created_at``, for the reason ``_schema_to_row`` gives."""
    return t.AssetEmbeddingRow(
        key=embedding.key,
        asset_id=embedding.asset_id,
        kind=embedding.kind.value,
        annotation_id=embedding.annotation_id,
        occurrence_id=embedding.occurrence_id,
        model_id=embedding.model_id,
        revision=embedding.revision,
        preprocessing_hash=embedding.preprocessing_hash,
        dimension=embedding.dimension,
        content_hash=embedding.content_hash,
        created_at=embedding.created_at.isoformat(),
    )


def ingest_input_to_domain(row: Any) -> IngestInput:
    return IngestInput.model_validate(_columns(row))


def stored_embedding_to_domain(row: Any) -> StoredEmbedding:
    return StoredEmbedding(
        key=row.key,
        kind=EmbeddingSubjectKind(row.kind),
        asset_id=row.asset_id,
        annotation_id=row.annotation_id,
        occurrence_id=row.occurrence_id,
        model_id=row.model_id,
        revision=row.revision,
        preprocessing_hash=row.preprocessing_hash,
        dimension=row.dimension,
        content_hash=row.content_hash,
        created_at=datetime.fromisoformat(row.created_at),
    )


def example_bank_entry_to_row(
    project_id: UUID, entry: ExampleBankEntry
) -> t.ClassExampleBankEntryRow:
    example, embedding = entry.example, entry.embedding
    _, entry_key = example.key
    return t.ClassExampleBankEntryRow(
        project_id=project_id,
        schema_version=example.schema_version,
        label_class=example.label_class,
        polarity=example.polarity.value,
        occurrence_id=example.occurrence_id,
        entry_key=entry_key,
        source_id=example.source_id,
        position=example.position,
        asset_id=example.asset_id,
        annotation_id=example.annotation_id,
        geometry=None if example.geometry is None else example.geometry.model_dump(mode="json"),
        revision=example.revision,
        asset_content_hash=entry.asset_content_hash,
        embedding_key=None if embedding is None else embedding.key,
        embedding_model_id=None if embedding is None else embedding.model_id,
        embedding_revision=None if embedding is None else embedding.revision,
        embedding_preprocessing_hash=None if embedding is None else embedding.preprocessing_hash,
    )


def example_bank_entry_to_domain(row: Any) -> ExampleBankEntry:
    embedding = None
    if row.embedding_key is not None:
        embedding = BankEmbeddingRef(
            key=row.embedding_key,
            model_id=row.embedding_model_id,
            revision=row.embedding_revision,
            preprocessing_hash=row.embedding_preprocessing_hash,
        )
    geometry = (
        None
        if row.geometry is None
        else _geometry_adapter.validate_python(row.geometry, context={STORED_CANONICAL: True})
    )
    return ExampleBankEntry(
        example=AnnotationExample(
            polarity=ExamplePolarity(row.polarity),
            source_id=row.source_id,
            occurrence_id=row.occurrence_id,
            position=row.position,
            asset_id=row.asset_id,
            annotation_id=row.annotation_id,
            label_class=row.label_class,
            schema_version=row.schema_version,
            geometry=geometry,
            revision=row.revision,
        ),
        asset_content_hash=row.asset_content_hash,
        embedding=embedding,
    )


WORKSPACES = _flat_mapping(Workspace, t.WorkspaceRow, None)
PROJECTS = EntityMapping(
    row=t.ProjectRow,
    parent_column="workspace_id",
    to_row=_project_to_row,
    to_domain=_project_to_domain,
)
ASSETS = EntityMapping(
    row=t.AssetRow,
    parent_column="project_id",
    to_row=_asset_to_row,
    to_domain=_asset_to_domain,
)
TASK_GROUPS = _flat_mapping(TaskGroup, t.TaskGroupRow, "batch_id")
DATASETS = _flat_mapping(Dataset, t.DatasetRow, "project_id")
DATASET_MEMBERS = _flat_mapping(DatasetMember, t.DatasetMemberRow, "dataset_id")

SCHEMAS: EntityMapping[AnnotationSchema] = EntityMapping(
    row=t.AnnotationSchemaRow,
    parent_column="project_id",
    to_row=_schema_to_row,
    to_domain=_schema_to_domain,
)
SCHEMA_DRAFTS: EntityMapping[SchemaDraft] = EntityMapping(
    row=t.SchemaDraftRow,
    parent_column="project_id",
    to_row=_schema_draft_to_row,
    to_domain=_schema_draft_to_domain,
)
ANNOTATIONS: EntityMapping[Annotation] = EntityMapping(
    row=t.AnnotationRow,
    parent_column="asset_id",
    to_row=_annotation_to_row,
    to_domain=_annotation_to_domain,
    write_children=_annotation_write_children,
    preload=_preload_inference,
)
#: ``parent_column=None``, like ``Workspace`` and unlike everything else here.
#:
#: A job has no parent to be scoped by — see ``JobRow`` for why it carries no
#: foreign key. The consequence is the trap worth stating:
#: ``SqlRepository.list(None)`` on a *scoped* entity silently returns every row
#: in the table, so a root entity is the one place that call is correct.
#: ``JobQueue.list`` is what callers use, and it filters by state rather than by
#: parent.
BACKGROUND_JOBS: EntityMapping[BackgroundJob] = EntityMapping(
    row=t.JobRow,
    parent_column=None,
    to_row=_background_job_to_row,
    to_domain=_background_job_to_domain,
)
INGEST_JOBS: EntityMapping[IngestJob] = EntityMapping(
    row=t.IngestJobRow,
    parent_column="source_id",
    to_row=_ingest_job_to_row,
    to_domain=_ingest_job_to_domain,
)
VIDEO_IMPORTS: EntityMapping[VideoImport] = EntityMapping(
    row=t.VideoImportRow,
    parent_column="project_id",
    to_row=_video_import_to_row,
    to_domain=_video_import_to_domain,
)
#: Parented on the session rather than on the project: a staged frame is only
#: ever read as "everything this import holds", which is the one query shape
#: ``Repository`` has.
VIDEO_IMPORT_FRAMES: EntityMapping[StagedFrame] = _flat_mapping(
    StagedFrame, t.VideoImportFrameRow, "import_id"
)
FRAME_OCCURRENCES: EntityMapping[FrameOccurrence] = _flat_mapping(
    FrameOccurrence, t.FrameOccurrenceRow, "source_id"
)
TRACKS: EntityMapping[Track] = _flat_mapping(Track, t.TrackRow, "source_id")
TRACK_OBSERVATIONS: EntityMapping[TrackObservation] = _flat_mapping(
    TrackObservation, t.TrackObservationRow, "track_id"
)
SOURCES: EntityMapping[Source] = EntityMapping(
    row=t.SourceRow,
    parent_column="project_id",
    to_row=_source_to_row,
    to_domain=_source_to_domain,
)
TOKENS: EntityMapping[Token] = EntityMapping(
    row=t.TokenRow,
    parent_column="workspace_id",
    to_row=_token_to_row,
    to_domain=_token_to_domain,
)
PREPROCESSING_RECIPES: EntityMapping[PreprocessingRecipe] = EntityMapping(
    row=t.PreprocessingRecipeRow,
    parent_column="project_id",
    to_row=_recipe_to_row,
    to_domain=_recipe_to_domain,
)
RELEASES: EntityMapping[Release] = EntityMapping(
    row=t.ReleaseRow,
    parent_column="dataset_id",
    to_row=_release_to_row,
    to_domain=_release_to_domain,
)
DATASET_CHANGES: EntityMapping[DatasetChange] = EntityMapping(
    row=t.DatasetChangeRow,
    parent_column="dataset_id",
    to_row=_change_to_row,
    to_domain=_change_to_domain,
)
BATCHES: EntityMapping[Batch] = EntityMapping(
    row=t.BatchRow,
    parent_column="project_id",
    to_row=_batch_to_row,
    to_domain=_batch_to_domain,
    write_children=_batch_write_children,
)
ANNOTATION_JOBS: EntityMapping[AnnotationJob] = EntityMapping(
    row=t.AnnotationJobRow,
    parent_column="task_group_id",
    to_row=_job_to_row,
    to_domain=_job_to_domain,
    write_children=_job_write_children,
)
#: ``parent_column=None``, like ``BACKGROUND_JOBS`` and unlike ``TOKENS``.
#:
#: A connection has no parent inside the file to be scoped by — see
#: ``InferenceConnectionRow`` for why it carries no workspace key — so
#: ``list(None)`` is the correct read here rather than the trap it is on a scoped
#: entity.
INFERENCE_CONNECTIONS: EntityMapping[InferenceConnection] = EntityMapping(
    row=t.InferenceConnectionRow,
    parent_column=None,
    to_row=_connection_to_row,
    to_domain=_connection_to_domain,
)


def curation_view_to_row(entity: CurationView) -> t.CurationViewRow:
    return t.CurationViewRow(
        id=entity.id,
        project_id=entity.project_id,
        name=entity.name,
        created_at=entity.created_at.isoformat(),
        updated_at=entity.updated_at.isoformat(),
    )


def curation_view_to_domain(row: Any, revisions: int) -> CurationView:
    return CurationView(
        id=row.id,
        project_id=row.project_id,
        name=row.name,
        created_at=datetime.fromisoformat(row.created_at),
        updated_at=datetime.fromisoformat(row.updated_at),
        revisions=revisions,
    )


def curation_revision_to_row(entity: CurationViewRevision) -> t.CurationViewRevisionRow:
    return t.CurationViewRevisionRow(
        id=entity.id,
        view_id=entity.view_id,
        number=entity.number,
        mode=entity.mode.value,
        spec=entity.spec.model_dump(mode="json"),
        spec_digest=entity.spec_digest,
        evidence=None if entity.evidence is None else dict(entity.evidence),
        result_digest=entity.result_digest,
        coverage=None if entity.coverage is None else entity.coverage.model_dump(),
        items=entity.items,
        created_at=entity.created_at.isoformat(),
    )


def curation_revision_to_domain(row: Any) -> CurationViewRevision:
    return CurationViewRevision(
        id=row.id,
        view_id=row.view_id,
        number=row.number,
        mode=CurationViewMode(row.mode),
        spec=CurationViewSpec.model_validate(row.spec),
        spec_digest=row.spec_digest,
        evidence=row.evidence,
        result_digest=row.result_digest,
        coverage=row.coverage,
        items=row.items,
        created_at=datetime.fromisoformat(row.created_at),
    )


def curation_item_to_row(revision_id: UUID, entity: CurationItem) -> t.CurationViewItemRow:
    return t.CurationViewItemRow(
        revision_id=revision_id,
        position=entity.position,
        item_key=entity.key,
        asset_id=entity.asset_id,
        occurrence_id=entity.occurrence_id,
        annotation_id=entity.annotation_id,
        related_asset_id=entity.related_asset_id,
        item_group=entity.group,
        score=entity.score,
        status=entity.status.value,
        status_at=None if entity.status_at is None else entity.status_at.isoformat(),
    )


def curation_item_to_domain(row: Any) -> CurationItem:
    return CurationItem(
        position=row.position,
        key=row.item_key,
        asset_id=row.asset_id,
        occurrence_id=row.occurrence_id,
        annotation_id=row.annotation_id,
        related_asset_id=row.related_asset_id,
        group=row.item_group,
        score=row.score,
        status=CurationItemStatus(row.status),
        status_at=None if row.status_at is None else datetime.fromisoformat(row.status_at),
    )
