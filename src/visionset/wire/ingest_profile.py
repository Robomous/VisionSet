# usage: from visionset.wire import ingest_profile
"""Ingest and batch profiles as the CLI and MCP publish them, key for key the REST API's shapes.

Beside ``wire/__init__.py`` for the reason ``analytics.py`` is.
"""

from __future__ import annotations

from typing import cast

from pydantic import ConfigDict, with_config
from typing_extensions import TypedDict

from visionset.kernel import domain
from visionset.wire import image_signal, image_signal_thresholds
from visionset.wire.shapes import EmbeddingModelIdentity, ImageSignal, ImageSignalThresholds

closed = with_config(ConfigDict(extra="forbid"))


@closed
class IngestFailureCounts(TypedDict):
    unsupported: int
    corrupt: int
    unreadable: int


@closed
class IngestEntryCounts(TypedDict):
    offered: int | None
    processed: int | None
    read: int | None
    failed: int
    failed_by_kind: IngestFailureCounts
    skipped: int
    reason: str | None


@closed
class IngestItemCounts(TypedDict):
    recorded: bool
    not_recorded_reason: str | None
    total: int | None
    new: int | None
    reused: int | None
    repeated: int | None
    unique_assets: int | None
    assets_deleted_since: int | None


@closed
class IngestOccurrenceCount(TypedDict):
    count: int | None
    reason: str | None


@closed
class IngestAttemptProfile(TypedDict):
    attempt_id: str
    kind: str
    project_id: str
    source_id: str
    source_name: str
    source_kind: str
    batch_id: str | None
    state: str
    entries: IngestEntryCounts
    items: IngestItemCounts
    occurrences: IngestOccurrenceCount


@closed
class IngestInputEntry(TypedDict):
    outcome: str
    name: str
    position: int | None
    asset_id: str | None
    failure: str | None
    reason: str | None


@closed
class IngestInputPage(TypedDict):
    attempt_id: str
    items: list[IngestInputEntry]
    total: int
    recorded: bool
    not_recorded_reason: str | None


@closed
class FormatCount(TypedDict):
    format: str | None
    count: int


@closed
class DimensionCount(TypedDict):
    width: int
    height: int
    count: int


@closed
class ImageDimensions(TypedDict):
    distinct: int
    sizes: list[DimensionCount]
    other: int
    unrecorded: int
    min_width: int | None
    max_width: int | None
    min_height: int | None
    max_height: int | None


@closed
class BatchContents(TypedDict):
    assets: int
    images: int
    point_clouds: int
    formats: list[FormatCount]
    dimensions: ImageDimensions
    occurrences: int
    occurrence_assets: int


@closed
class BatchArrival(TypedDict):
    new: int
    reused: int
    unknown: int


@closed
class BatchGap(TypedDict):
    code: str
    count: int
    asset_ids: list[str]
    truncated: bool


@closed
class BatchSource(TypedDict):
    id: str
    name: str
    kind: str
    first_seen: int
    seen: int


@closed
class BatchSources(TypedDict):
    items: list[BatchSource]
    total: int
    truncated: bool


@closed
class BatchAttempt(TypedDict):
    id: str
    kind: str
    state: str


@closed
class BatchAttempts(TypedDict):
    items: list[BatchAttempt]
    total: int
    truncated: bool


@closed
class BatchLabels(TypedDict):
    labeled: int
    reviewed_empty: int
    unreviewed: int
    skipped: int
    note: str


@closed
class BatchSurroundings(TypedDict):
    assets: int
    batches: int
    sources: int
    also_in_other_batches: int


@closed
class PixelEvidence(TypedDict):
    status: str
    revision: str
    version: int
    total: int
    measured: int
    unmeasured: int
    missing_media: int
    unsupported_bit_depth: int
    thresholds: ImageSignalThresholds
    signals: list[ImageSignal]


@closed
class BatchNearDuplicates(TypedDict):
    size: int
    asset_ids: list[str]


@closed
class VectorEvidence(TypedDict):
    status: str
    model: EmbeddingModelIdentity
    revision: str
    total: int
    current: int
    stale: int
    missing: int
    unusable: int | None
    min_cosine: float
    group_count: int | None
    grouped_assets: int | None
    groups: list[BatchNearDuplicates]
    truncated: bool
    reason: str | None


@closed
class IngestBatchProfile(TypedDict):
    version: int
    batch_id: str
    batch_name: str
    batch_state: str
    project_id: str
    revision: str
    batch: BatchContents
    arrival: BatchArrival
    gaps: list[BatchGap]
    sources: BatchSources
    attempts: BatchAttempts
    labels: BatchLabels
    project: BatchSurroundings
    pixels: PixelEvidence
    diversity: VectorEvidence | None


def attempt_profile(value: domain.IngestAttemptProfile) -> IngestAttemptProfile:
    """What one ingest job or video import was offered, read and added."""
    return cast(IngestAttemptProfile, value.model_dump(mode="json"))


def input_page(value: domain.IngestInputPage) -> IngestInputPage:
    """One page of what an attempt read and what it could not."""
    return cast(IngestInputPage, value.model_dump(mode="json"))


def batch_profile(value: domain.IngestBatchProfile) -> IngestBatchProfile:
    """What is known of one batch before it is annotated or promoted."""
    document = value.model_dump(mode="json")
    document["pixels"]["thresholds"] = image_signal_thresholds(value.pixels.thresholds)
    document["pixels"]["signals"] = [image_signal(one) for one in value.pixels.signals]
    return cast(IngestBatchProfile, document)
