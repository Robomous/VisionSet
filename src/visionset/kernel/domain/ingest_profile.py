# usage: from visionset.kernel.domain import IngestAttemptProfile, IngestBatchProfile
"""What an ingest attempt read, and what is known about the batch it filled, before any of it is
annotated or promoted.

An attempt is an ingest job or a video import. An **entry** is what its source offered: a file of
a folder, a frame of a clip. An **item** is one image or scan an entry decoded to, so an animation
is one entry and many items. A **unique asset** is one content.

Two rules hold everywhere here. What was not recorded or not measured is null or a stated status,
never zero. And a run's failures belong to the run: :class:`IngestBatchProfile` names the
attempts that filled a batch and says nothing about what they could not read.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from enum import StrEnum
from typing import Final
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from visionset.kernel.domain.batch import BatchState
from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.image_signals import (
    IMAGE_SIGNALS_VERSION,
    ImageSignal,
    ImageSignalThresholds,
)
from visionset.kernel.domain.ingest import IngestFailureKind, IngestState
from visionset.kernel.domain.media import ImageFormat
from visionset.kernel.domain.quality import EVIDENCE_CAP
from visionset.kernel.domain.source import SourceKind
from visionset.kernel.domain.video_import import VideoImportState

INGEST_BATCH_PROFILE_VERSION: Final = 1
"""Part of every batch profile's revision. Raised when equal evidence would be told differently."""

PROFILE_DEFAULT_SAMPLES: Final = 5
PROFILE_MAX_SAMPLES: Final = EVIDENCE_CAP
"""The most ids any one list of a batch profile shows; its count is always exact."""

PROFILE_MAX_ROWS: Final = 50
"""The most sources, attempts or image sizes a batch profile names; the rest are counted."""

UNREVIEWED_IS_NOT_NEGATIVE: Final = (
    "unreviewed means nobody has judged the asset yet; it does not mean the asset holds no object"
)


class IngestAttemptKind(StrEnum):
    INGEST_JOB = "ingest_job"
    VIDEO_IMPORT = "video_import"


class IngestInputOutcome(StrEnum):
    """What reading one item added to the project."""

    #: The first item of content the attempt created an asset for.
    NEW = "new"
    #: The first item of content the project already held.
    REUSED = "reused"
    #: Content the same attempt had already read.
    REPEATED = "repeated"


class IngestInput(BaseModel):
    """One item an attempt read, as recorded when the attempt finished.

    ``asset_id`` is ``None`` once the asset was deleted. ``position`` is the order the item was
    read in, or a video frame's ordinal.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    ingest_job_id: UUID | None = None
    video_import_id: UUID | None = None
    position: int = Field(ge=0)
    name: str
    outcome: IngestInputOutcome
    asset_id: UUID | None = None

    @model_validator(mode="after")
    def _one_owner(self) -> IngestInput:
        if (self.ingest_job_id is None) == (self.video_import_id is None):
            raise ValueError("an ingest input belongs to one ingest job or one video import")
        return self


def recorded_inputs(
    read: Iterable[tuple[int, str, UUID]],
    created: Collection[UUID],
    *,
    ingest_job_id: UUID | None = None,
    video_import_id: UUID | None = None,
) -> list[IngestInput]:
    """The record of what one attempt read: its ``(position, name, asset id)``, in order.

    ``created`` are the assets the attempt added to the project, as ``IngestResult`` counts them.
    """
    added = frozenset(created)
    seen: set[UUID] = set()
    found: list[IngestInput] = []
    for position, name, asset_id in read:
        if asset_id in seen:
            outcome = IngestInputOutcome.REPEATED
        elif asset_id in added:
            outcome = IngestInputOutcome.NEW
        else:
            outcome = IngestInputOutcome.REUSED
        seen.add(asset_id)
        found.append(
            IngestInput(
                ingest_job_id=ingest_job_id,
                video_import_id=video_import_id,
                position=position,
                name=name,
                outcome=outcome,
                asset_id=asset_id,
            )
        )
    return found


class IngestInputTally(BaseModel):
    """What the store counted of one attempt's inputs. ``deleted`` counts distinct assets."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    new: int = Field(default=0, ge=0)
    reused: int = Field(default=0, ge=0)
    repeated: int = Field(default=0, ge=0)
    deleted: int = Field(default=0, ge=0)

    @property
    def total(self) -> int:
        return self.new + self.reused + self.repeated


class BatchAttemptRecord(BaseModel):
    """What the store says of one finished attempt that filled a batch.

    ``unrecorded`` is true when it read something and no record of it was kept.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    source_id: UUID
    kind: IngestAttemptKind
    state: IngestState | VideoImportState
    unrecorded: bool


class BatchSurroundings(BaseModel):
    """What the store counted of the project around one batch."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    assets: int = Field(ge=0)
    batches: int = Field(ge=0)
    sources: int = Field(ge=0)
    #: Assets of the batch that at least one other batch holds too.
    also_in_other_batches: int = Field(ge=0)


class IngestEntryOutcome(StrEnum):
    """What became of one line of an attempt's inputs: an item read, or an entry that was not."""

    NEW = "new"
    REUSED = "reused"
    REPEATED = "repeated"
    #: Entries that could not be read, except the skipped ones.
    FAILED = "failed"
    #: Entries that are not a regular file.
    SKIPPED = "skipped"


class NotRecordedReason(StrEnum):
    """Why an attempt has no record of the items it read."""

    #: It finished before items were recorded; nothing can say now.
    OLDER_RUN = "older_run"
    #: It has not finished, failed, or was aborted; items are recorded when it completes.
    NOT_FINISHED = "not_finished"


class IngestFailureCounts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    unsupported: int = Field(default=0, ge=0)
    corrupt: int = Field(default=0, ge=0)
    unreadable: int = Field(default=0, ge=0)


class IngestEntryCounts(BaseModel):
    """What became of the entries the source offered.

    Of a finished attempt, ``offered`` is ``read + failed + skipped``. A null count was never
    recorded or is gone, and ``reason`` says which.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    offered: int | None = Field(ge=0)
    processed: int | None = Field(ge=0)
    read: int | None = Field(ge=0)
    failed: int = Field(ge=0)
    failed_by_kind: IngestFailureCounts = IngestFailureCounts()
    skipped: int = Field(ge=0)
    reason: str | None = None


class IngestItemCounts(BaseModel):
    """What the items read came to: ``total`` is ``new + reused + repeated``.

    ``unique_assets`` is ``new + reused``, and ``assets_deleted_since`` how many of those assets
    are gone now. Every count is null when nothing was recorded.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    recorded: bool
    not_recorded_reason: NotRecordedReason | None = None
    total: int | None = Field(default=None, ge=0)
    new: int | None = Field(default=None, ge=0)
    reused: int | None = Field(default=None, ge=0)
    repeated: int | None = Field(default=None, ge=0)
    unique_assets: int | None = Field(default=None, ge=0)
    assets_deleted_since: int | None = Field(default=None, ge=0)


class IngestOccurrenceCount(BaseModel):
    """The frame positions of the attempt's source kept now, or why there are none to count."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    count: int | None = Field(default=None, ge=0)
    reason: str | None = None


class IngestAttemptProfile(BaseModel):
    """What one ingest attempt was offered, read and added."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    attempt_id: UUID
    kind: IngestAttemptKind
    project_id: UUID
    source_id: UUID
    source_name: str
    source_kind: SourceKind
    batch_id: UUID | None = None
    state: IngestState | VideoImportState
    entries: IngestEntryCounts
    items: IngestItemCounts
    occurrences: IngestOccurrenceCount


class IngestInputEntry(BaseModel):
    """One item an attempt read, or one entry it could not.

    ``position`` is null for an entry that was not read, and ``asset_id`` is null for one, or for
    an item whose asset was deleted. ``failure`` and ``reason`` are set only when it was not read.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    outcome: IngestEntryOutcome
    name: str
    position: int | None = Field(default=None, ge=0)
    asset_id: UUID | None = None
    failure: IngestFailureKind | None = None
    reason: str | None = None


class IngestInputPage(BaseModel):
    """One page of an attempt's inputs. ``total`` counts every one the filter admits.

    With ``recorded`` false the items read are unknown, so only entries that were not read are
    listed and counted.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    attempt_id: UUID
    items: tuple[IngestInputEntry, ...] = ()
    total: int = Field(ge=0)
    recorded: bool
    not_recorded_reason: NotRecordedReason | None = None


class EvidenceStatus(StrEnum):
    """How much of a kind of evidence a batch has."""

    #: Every asset it applies to has it.
    AVAILABLE = "available"
    #: Some have it.
    PARTIAL = "partial"
    #: None has it.
    MISSING = "missing"
    #: It exists and is too much for this read to answer from.
    UNAVAILABLE = "unavailable"
    #: The batch holds no asset it applies to.
    NOT_APPLICABLE = "not_applicable"


class FormatCount(BaseModel):
    """``format`` is null for images whose encoding was never recorded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    format: ImageFormat | None
    count: int = Field(ge=1)


class DimensionCount(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    width: int = Field(ge=1)
    height: int = Field(ge=1)
    count: int = Field(ge=1)


class ImageDimensions(BaseModel):
    """The batch's image sizes, most common first.

    ``other`` counts the images whose size ``sizes`` does not name, and ``unrecorded`` those with
    no size stored.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    distinct: int = Field(ge=0)
    sizes: tuple[DimensionCount, ...] = ()
    other: int = Field(ge=0)
    unrecorded: int = Field(ge=0)
    min_width: int | None = None
    max_width: int | None = None
    min_height: int | None = None
    max_height: int | None = None


class BatchContents(BaseModel):
    """What the batch holds. ``occurrences`` are the frame positions showing its assets, and
    ``occurrence_assets`` how many of its assets have one."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    assets: int = Field(ge=0)
    images: int = Field(ge=0)
    point_clouds: int = Field(ge=0)
    formats: tuple[FormatCount, ...] = ()
    dimensions: ImageDimensions
    occurrences: int = Field(ge=0)
    occurrence_assets: int = Field(ge=0)


class BatchArrival(BaseModel):
    """How the batch's assets arrived, as the attempts that filled it recorded. Sums to the assets.

    An asset one attempt created and a later one read again is ``new``. ``unknown`` counts those
    no recorded attempt into this batch read: added by hand, imported, or from an older run. While
    an attempt that filled it kept no record, it also counts those otherwise ``reused``, because
    that attempt may have created them.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    new: int = Field(ge=0)
    reused: int = Field(ge=0)
    unknown: int = Field(ge=0)


class BatchGapCode(StrEnum):
    """What the workspace does not know about an asset."""

    NO_PREVIEW = "no_preview"
    NO_SOURCE = "no_source"
    NO_ARRIVAL_TIME = "no_arrival_time"
    NO_CAPTURE_GROUP = "no_capture_group"
    #: A frame of a video with no time in its clip.
    NO_FRAME_TIMESTAMP = "no_frame_timestamp"


class BatchGap(BaseModel):
    """Every asset missing one fact; ``asset_ids`` samples them in batch order."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: BatchGapCode
    count: int = Field(ge=0)
    asset_ids: tuple[UUID, ...] = ()
    truncated: bool = False


class BatchSource(BaseModel):
    """One source of the batch's assets.

    ``first_seen`` counts those stored from it first. ``seen`` adds those it showed later, as far
    as frame occurrences and the attempts that filled this batch recorded.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    name: str
    kind: SourceKind
    first_seen: int = Field(ge=0)
    seen: int = Field(ge=0)


class BatchSources(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[BatchSource, ...] = ()
    total: int = Field(ge=0)
    truncated: bool = False


class BatchAttempt(BaseModel):
    """A finished attempt that filled the batch. Its own profile tells what it could not read."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID
    kind: IngestAttemptKind
    state: IngestState | VideoImportState


class BatchAttempts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: tuple[BatchAttempt, ...] = ()
    total: int = Field(ge=0)
    truncated: bool = False


class BatchLabels(BaseModel):
    """How far a person judged the assets, in any batch. The first three sum to the assets.

    ``skipped`` is apart from them: assets a job of this batch skipped, however they count above.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    labeled: int = Field(ge=0)
    reviewed_empty: int = Field(ge=0)
    unreviewed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    note: str = UNREVIEWED_IS_NOT_NEGATIVE


class PixelEvidence(BaseModel):
    """The kept image measurements of the batch, judged by the default thresholds.

    Nothing is decoded for it. ``unmeasured`` images were never measured with the current meter,
    or did not decode when they were. A signal is not a confirmed defect.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Over the images that can be measured: ``total`` less ``unsupported_bit_depth``.
    status: EvidenceStatus
    revision: str
    version: int = IMAGE_SIGNALS_VERSION
    total: int = Field(ge=0)
    measured: int = Field(ge=0)
    unmeasured: int = Field(ge=0)
    missing_media: int = Field(ge=0)
    unsupported_bit_depth: int = Field(ge=0)
    thresholds: ImageSignalThresholds
    signals: tuple[ImageSignal, ...] = ()


class BatchNearDuplicates(BaseModel):
    """One group of near-duplicate images; ``asset_ids`` samples its ``size`` members."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    size: int = Field(ge=2)
    asset_ids: tuple[UUID, ...]


class VectorEvidence(BaseModel):
    """The batch's stored image vectors under one model, and which images they put together.

    ``total`` is ``current + stale + missing``. ``unusable`` are current and cannot be compared.
    The group counts are null, with ``reason``, when the vectors were not compared.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: EvidenceStatus
    model: EmbeddingModel
    revision: str
    total: int = Field(ge=0)
    current: int = Field(ge=0)
    stale: int = Field(ge=0)
    missing: int = Field(ge=0)
    unusable: int | None = Field(default=None, ge=0)
    min_cosine: float
    group_count: int | None = Field(default=None, ge=0)
    grouped_assets: int | None = Field(default=None, ge=0)
    groups: tuple[BatchNearDuplicates, ...] = ()
    truncated: bool = False
    reason: str | None = None


class IngestBatchProfile(BaseModel):
    """What is known of one batch before it is annotated or promoted, read-only and without time.

    ``revision`` moves with the batch's members, their labels and review, the attempts that filled
    it and the evidence read. ``project`` counts the whole project, not the batch, and is no part
    of it. ``diversity`` is null unless a model was named.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: int = INGEST_BATCH_PROFILE_VERSION
    batch_id: UUID
    batch_name: str
    batch_state: BatchState
    project_id: UUID
    revision: str
    batch: BatchContents
    arrival: BatchArrival
    gaps: tuple[BatchGap, ...]
    sources: BatchSources
    attempts: BatchAttempts
    labels: BatchLabels
    project: BatchSurroundings
    pixels: PixelEvidence
    diversity: VectorEvidence | None = None
