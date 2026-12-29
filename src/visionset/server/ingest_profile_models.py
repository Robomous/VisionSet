# usage: from visionset.server.ingest_profile_models import IngestBatchProfileOut
"""Ingest and batch profiles on the wire.

Beside ``models.py`` for the reason ``signal_models.py`` is. A class docstring ships
verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel

from visionset.kernel import domain
from visionset.kernel.domain import (
    BatchGapCode,
    BatchState,
    EvidenceStatus,
    ImageFormat,
    IngestAttemptKind,
    IngestEntryOutcome,
    IngestFailureKind,
    IngestState,
    NotRecordedReason,
    SourceKind,
    VideoImportState,
)
from visionset.server.embedding_models import EmbeddingModelOut
from visionset.server.signal_models import ImageSignalOut, ImageSignalThresholdsOut


class IngestFailureCountsOut(BaseModel):
    """Entries that could not be read, by why."""

    unsupported: int
    corrupt: int
    unreadable: int


class IngestEntryCountsOut(BaseModel):
    """What became of the entries the source offered. Null is not recorded; `reason` says why."""

    offered: int | None
    processed: int | None
    read: int | None
    failed: int
    failed_by_kind: IngestFailureCountsOut
    skipped: int
    reason: str | None


class IngestItemCountsOut(BaseModel):
    """What the items read came to. Every count is null, never zero, when nothing was recorded."""

    recorded: bool
    not_recorded_reason: NotRecordedReason | None
    total: int | None
    new: int | None
    reused: int | None
    repeated: int | None
    unique_assets: int | None
    assets_deleted_since: int | None


class IngestOccurrenceCountOut(BaseModel):
    """The frame positions kept for the attempt's source, or why there are none to count."""

    count: int | None
    reason: str | None


class IngestAttemptProfileOut(BaseModel):
    """What one ingest job or video import was offered, read and added."""

    attempt_id: UUID
    kind: IngestAttemptKind
    project_id: UUID
    source_id: UUID
    source_name: str
    source_kind: SourceKind
    batch_id: UUID | None
    state: IngestState | VideoImportState
    entries: IngestEntryCountsOut
    items: IngestItemCountsOut
    occurrences: IngestOccurrenceCountOut

    @classmethod
    def of(cls, profile: domain.IngestAttemptProfile) -> Self:
        return cls.model_validate(profile.model_dump(mode="json"))


class IngestInputEntryOut(BaseModel):
    """One item read, or one entry that was not. `asset_id` is null once the asset is deleted."""

    outcome: IngestEntryOutcome
    name: str
    position: int | None
    asset_id: UUID | None
    failure: IngestFailureKind | None
    reason: str | None


class IngestInputPageOut(BaseModel):
    """One page of an attempt's inputs. With `recorded` false only unread entries are listed."""

    attempt_id: UUID
    items: list[IngestInputEntryOut]
    total: int
    recorded: bool
    not_recorded_reason: NotRecordedReason | None

    @classmethod
    def of(cls, page: domain.IngestInputPage) -> Self:
        return cls.model_validate(page.model_dump(mode="json"))


class FormatCountOut(BaseModel):
    """`format` is null for images whose encoding was never recorded."""

    format: ImageFormat | None
    count: int


class DimensionCountOut(BaseModel):
    width: int
    height: int
    count: int


class ImageDimensionsOut(BaseModel):
    """Image sizes, most common first. `other` counts those `sizes` does not name."""

    distinct: int
    sizes: list[DimensionCountOut]
    other: int
    unrecorded: int
    min_width: int | None
    max_width: int | None
    min_height: int | None
    max_height: int | None


class BatchContentsOut(BaseModel):
    """What the batch holds."""

    assets: int
    images: int
    point_clouds: int
    formats: list[FormatCountOut]
    dimensions: ImageDimensionsOut
    occurrences: int
    occurrence_assets: int


class BatchArrivalOut(BaseModel):
    """How the assets arrived. `unknown` counts those no recorded attempt into this batch read, and,
    while an attempt that filled it kept no record, those otherwise `reused`."""

    new: int
    reused: int
    unknown: int


class BatchGapOut(BaseModel):
    """Every asset missing one fact; `asset_ids` is a sample."""

    code: BatchGapCode
    count: int
    asset_ids: list[UUID]
    truncated: bool


class BatchSourceOut(BaseModel):
    id: UUID
    name: str
    kind: SourceKind
    first_seen: int
    seen: int


class BatchSourcesOut(BaseModel):
    items: list[BatchSourceOut]
    total: int
    truncated: bool


class BatchAttemptOut(BaseModel):
    """An attempt that filled the batch. Its own profile tells what it could not read."""

    id: UUID
    kind: IngestAttemptKind
    state: IngestState | VideoImportState


class BatchAttemptsOut(BaseModel):
    items: list[BatchAttemptOut]
    total: int
    truncated: bool


class BatchLabelsOut(BaseModel):
    """How far a person judged the assets. Unreviewed assets are not negatives."""

    labeled: int
    reviewed_empty: int
    unreviewed: int
    skipped: int
    note: str


class BatchSurroundingsOut(BaseModel):
    """Counts of the whole project, not of the batch."""

    assets: int
    batches: int
    sources: int
    also_in_other_batches: int


class PixelEvidenceOut(BaseModel):
    """Kept image measurements judged by the default thresholds. Nothing is decoded for it."""

    status: EvidenceStatus
    revision: str
    version: int
    total: int
    measured: int
    unmeasured: int
    missing_media: int
    unsupported_bit_depth: int
    thresholds: ImageSignalThresholdsOut
    signals: list[ImageSignalOut]


class BatchNearDuplicatesOut(BaseModel):
    size: int
    asset_ids: list[UUID]


class VectorEvidenceOut(BaseModel):
    """Stored image vectors under one model. Group counts are null, with `reason`, if unread."""

    status: EvidenceStatus
    model: EmbeddingModelOut
    revision: str
    total: int
    current: int
    stale: int
    missing: int
    unusable: int | None
    min_cosine: float
    group_count: int | None
    grouped_assets: int | None
    groups: list[BatchNearDuplicatesOut]
    truncated: bool
    reason: str | None


class IngestBatchProfileOut(BaseModel):
    """What is known of one batch before annotation or promotion. `diversity` needs a model."""

    version: int
    batch_id: UUID
    batch_name: str
    batch_state: BatchState
    project_id: UUID
    revision: str
    batch: BatchContentsOut
    arrival: BatchArrivalOut
    gaps: list[BatchGapOut]
    sources: BatchSourcesOut
    attempts: BatchAttemptsOut
    labels: BatchLabelsOut
    project: BatchSurroundingsOut
    pixels: PixelEvidenceOut
    diversity: VectorEvidenceOut | None

    @classmethod
    def of(cls, profile: domain.IngestBatchProfile) -> Self:
        document = profile.model_dump(mode="json")
        document["pixels"]["signals"] = [
            ImageSignalOut.of(one).model_dump(mode="json") for one in profile.pixels.signals
        ]
        return cls.model_validate(document)
