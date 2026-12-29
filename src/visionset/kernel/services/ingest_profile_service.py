# usage: from visionset.kernel.services import IngestProfileService
"""Tell what an ingest attempt read, and what is known of a batch before it is annotated.

Reads only: no row, no blob, no kept result, no job. Pixel and vector evidence is whatever was
measured or embedded before; nothing is decoded or embedded to answer.

A batch is read in blocks of a fixed number of assets, so the statements grow with the blocks and
not with the assets, labels, jobs or vectors.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    INGEST_BATCH_PROFILE_VERSION,
    PROFILE_DEFAULT_SAMPLES,
    PROFILE_MAX_ROWS,
    PROFILE_MAX_SAMPLES,
    PROMOTABLE_PROGRESS,
    Asset,
    AssetProgress,
    AssetReview,
    Batch,
    BatchArrival,
    BatchAttempt,
    BatchAttempts,
    BatchContents,
    BatchGap,
    BatchGapCode,
    BatchLabels,
    BatchNearDuplicates,
    BatchSource,
    BatchSources,
    DimensionCount,
    EmbeddingModel,
    EmbeddingVector,
    EvidenceStatus,
    FormatCount,
    FrameOccurrence,
    ImageDimensions,
    ImageMeasurement,
    ImageSignalThresholds,
    IngestAttemptKind,
    IngestAttemptProfile,
    IngestBatchProfile,
    IngestEntryCounts,
    IngestEntryOutcome,
    IngestFailure,
    IngestFailureCounts,
    IngestFailureKind,
    IngestInputEntry,
    IngestInputOutcome,
    IngestInputPage,
    IngestInputTally,
    IngestItemCounts,
    IngestJob,
    IngestOccurrenceCount,
    IngestState,
    NotRecordedReason,
    PixelEvidence,
    Source,
    SourceKind,
    StoredEmbedding,
    VectorEvidence,
    VideoImport,
    VideoImportState,
    annotation_revision,
)
from visionset.kernel.domain.analytics import (
    ANALYTICS_MAX_COMPARED_VECTORS,
    ANALYTICS_NEAR_DUPLICATE_COSINE,
)
from visionset.kernel.domain.image_signals import assemble_signals, judge
from visionset.kernel.domain.near_pairs import NearPairs
from visionset.kernel.errors import IngestJobNotFound, WorkspaceCorrupt
from visionset.kernel.ports import BlobStore, UnitOfWork
from visionset.kernel.services._analytics_similarity import Judged, near_duplicates
from visionset.kernel.services._label_blocks import LABEL_BLOCK, labels_of
from visionset.kernel.services._scope_evidence import Window, asset_review, label_judged
from visionset.kernel.services.batch_service import BatchService
from visionset.kernel.services.embedding_service import read_stored
from visionset.kernel.services.image_measurement_service import (
    ImageMeasurementService,
    KeptMeasurements,
)
from visionset.kernel.services.ingest_service import IngestService
from visionset.kernel.services.vector_comparison_service import VectorComparisonService
from visionset.kernel.services.video_import_service import VideoImportService
from visionset.kernel.services.workspace_service import WorkspaceService

_NO_BATCH: Final = UUID(int=0)

_NOT_LISTED: Final = "the attempt has not listed its source yet"
_ABORTED: Final = "an aborted import keeps no count of the frames it had received"
_NO_POSITIONS: Final = "a folder has no frame positions"
_POSITIONS_LATER: Final = "frame positions are kept when the import is committed"

_READ: Final = {IngestEntryOutcome(one.value): one for one in IngestInputOutcome}

#: A label's id, content revision and provenance, and whether a person judged it.
_LabelLine = tuple[str, str, str, bool]


@dataclass(frozen=True)
class _Attempt:
    record: IngestJob | VideoImport
    source: Source

    @property
    def finished(self) -> bool:
        return self.record.state in (IngestState.COMPLETED, VideoImportState.COMMITTED)

    @property
    def failures(self) -> tuple[IngestFailure, ...]:
        return self.record.failures if isinstance(self.record, IngestJob) else ()


@dataclass(frozen=True)
class _Evidence:
    """One consistent read of a batch and everything stored about its members."""

    batch: Batch
    assets: Sequence[Asset]
    sources: Mapping[UUID, Source]
    occurrences: Sequence[FrameOccurrence]
    attempts: Sequence[IngestJob | VideoImport]
    reads: Mapping[UUID, Mapping[UUID, IngestInputOutcome]]
    reviews: Mapping[UUID, AssetReview]
    skipped: frozenset[UUID]
    labels: Mapping[UUID, Sequence[_LabelLine]]


@dataclass(frozen=True)
class _Image:
    asset_id: UUID
    content_hash: str


@dataclass(frozen=True)
class _BatchVectors:
    """The vectors of a batch's images, from descriptors read once with the batch."""

    blobs: BlobStore
    comparisons: VectorComparisonService
    project_id: UUID
    scope: Sequence[_Image]
    stored: Mapping[UUID, Sequence[StoredEmbedding]]

    def held(self, asset_ids: Sequence[UUID]) -> Mapping[UUID, Sequence[StoredEmbedding]]:
        return {one: self.stored[one] for one in asset_ids if one in self.stored}

    def kept(self, whole: Judged, model: EmbeddingModel) -> NearPairs | None:
        return self.comparisons.kept(self.project_id, whole, model)

    def read(self, asset_id: UUID, key: str) -> EmbeddingVector:
        return read_stored(self.blobs, next(one for one in self.stored[asset_id] if one.key == key))


class _Samples(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_samples: int = Field(ge=1, le=PROFILE_MAX_SAMPLES)


class IngestProfileService:
    """Profile the ingest attempts and the batches of one workspace."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._batches = BatchService(workspace)
        self._ingests = IngestService(workspace)
        self._imports = VideoImportService(workspace)
        self._measurements = ImageMeasurementService(workspace)
        self._comparisons = VectorComparisonService(workspace)

    def attempt(self, attempt_id: UUID) -> IngestAttemptProfile:
        """What one ingest job or video import was offered, read and added.

        Raises:
            IngestJobNotFound: the id names neither an ingest job nor a video import of this
                workspace.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            attempt = self._attempt(uow, attempt_id)
            tally = uow.ingest_inputs.tally(attempt_id)
            occurrences = _positions(uow, attempt)
        record, source = attempt.record, attempt.source
        entries = _entries(attempt)
        return IngestAttemptProfile(
            attempt_id=attempt_id,
            kind=_kind(record),
            project_id=source.project_id,
            source_id=source.id,
            source_name=source.name,
            source_kind=source.kind,
            batch_id=record.batch_id,
            state=record.state,
            entries=entries,
            items=_items(attempt, tally, entries),
            occurrences=occurrences,
        )

    def inputs(
        self,
        attempt_id: UUID,
        *,
        outcome: IngestEntryOutcome | None = None,
        limit: int = ANALYTICS_DEFAULT_LIMIT,
        offset: int = 0,
    ) -> IngestInputPage:
        """One page of exactly what the attempt read and what it could not.

        The items read come first, in the order they were read, then the entries that were not,
        in the order they were reported. ``outcome`` keeps one kind of either.

        Raises:
            IngestJobNotFound: as :meth:`attempt`.
            ValueError: ``outcome`` is not one, ``limit`` is not between 1 and
                ``ANALYTICS_MAX_LIMIT``, or ``offset`` is negative.
        """
        window = Window(limit=limit, offset=offset)
        wanted = None if outcome is None else IngestEntryOutcome(outcome)
        read = _READ.get(wanted) if wanted is not None else None
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            attempt = self._attempt(uow, attempt_id)
            tally = uow.ingest_inputs.tally(attempt_id)
            listed = 0
            if tally is not None and (wanted is None or read is not None):
                listed = tally.total if read is None else getattr(tally, read.value)
            rows = (
                uow.ingest_inputs.page(
                    attempt_id, outcome=read, limit=window.limit, offset=window.offset
                )
                if window.offset < listed
                else []
            )
        unread = [
            IngestInputEntry(
                outcome=_unread(one.kind), name=one.name, failure=one.kind, reason=one.reason
            )
            for one in attempt.failures
            if wanted is None or _unread(one.kind) is wanted
        ]
        start = max(window.offset - listed, 0)
        reason = _unrecorded(attempt, tally, _entries(attempt))
        return IngestInputPage(
            attempt_id=attempt_id,
            items=(
                *(
                    IngestInputEntry(
                        outcome=IngestEntryOutcome(row.outcome.value),
                        name=row.name,
                        position=row.position,
                        asset_id=row.asset_id,
                    )
                    for row in rows
                ),
                *unread[start : start + window.limit - len(rows)],
            ),
            total=listed + len(unread),
            recorded=reason is None,
            not_recorded_reason=reason,
        )

    def batch(
        self,
        batch_id: UUID,
        *,
        model: EmbeddingModel | None = None,
        max_samples: int = PROFILE_DEFAULT_SAMPLES,
    ) -> IngestBatchProfile:
        """What the batch holds, where it came from, and how much evidence exists about it.

        ``model`` adds ``diversity``: the stored vectors of that model and the near-duplicate
        groups among them. ``max_samples`` bounds every list of ids; the counts stay exact.

        Raises:
            BatchNotFound: no such batch in this workspace.
            ValueError: ``max_samples`` is not between 1 and ``PROFILE_MAX_SAMPLES``.
            WorkspaceCorrupt: a member names an asset that is not stored, or a stored vector
                cannot be read.
        """
        samples = _Samples(max_samples=max_samples).max_samples
        stored: dict[UUID, list[StoredEmbedding]] = {}
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            found = self._read(uow, self._batches.require_batch(uow, batch_id))
            project = uow.batch_surroundings(batch_id)
            images = [one for one in found.assets if one.modality == "image"]
            if model is not None:
                stored = uow.embeddings.for_assets([one.id for one in images])
        batch = found.batch
        kept = self._measurements.kept(batch.project_id, [one.content_hash for one in images])
        pixels = _pixels(batch.id, images, kept, samples)
        diversity = None
        if model is not None:
            diversity = _diversity(
                _BatchVectors(
                    blobs=self._workspace.blob_store,
                    comparisons=self._comparisons,
                    project_id=batch.project_id,
                    scope=[_Image(one.id, one.content_hash) for one in images],
                    stored=stored,
                ),
                model,
                samples,
            )
        shown: dict[UUID, set[UUID]] = {}
        for occurrence in found.occurrences:
            shown.setdefault(occurrence.source_id, set()).add(occurrence.asset_id)
        return IngestBatchProfile(
            batch_id=batch.id,
            batch_name=batch.name,
            batch_state=batch.state,
            project_id=batch.project_id,
            revision=_revision(found, pixels, diversity),
            batch=_contents(found, images),
            arrival=_arrival(found),
            gaps=_gaps(found, samples),
            sources=_sources(found, shown),
            attempts=_attempts(found),
            labels=_labels(found),
            project=project,
            pixels=pixels,
            diversity=diversity,
        )

    def _attempt(self, uow: UnitOfWork, attempt_id: UUID) -> _Attempt:
        record: IngestJob | VideoImport
        if uow.video_imports.get(attempt_id) is not None:
            record = self._imports.require_import(uow, attempt_id)
        elif uow.ingest_jobs.get(attempt_id) is not None:
            record = self._ingests.require_job(uow, attempt_id)
        else:
            raise IngestJobNotFound(
                f"no ingest attempt {attempt_id} in workspace "
                f"{self._workspace.workspace.name!r}: it is neither an ingest job nor a video "
                "import"
            )
        source = uow.sources.get(record.source_id)
        if source is None:
            raise WorkspaceCorrupt(f"ingest attempt {attempt_id} names a source that is not stored")
        return _Attempt(record, source)

    def _read(self, uow: UnitOfWork, batch: Batch) -> _Evidence:
        held = uow.assets.get_many(batch.asset_ids)
        for asset_id in batch.asset_ids:
            if asset_id not in held:
                raise WorkspaceCorrupt(f"batch {batch.id} holds asset {asset_id}, not stored")
        sources = {one.id: one for one in uow.sources.list(batch.project_id)}
        jobs = uow.ingest_jobs.list_many(list(sources))
        attempts: list[IngestJob | VideoImport] = [
            job
            for source_id in sources
            for job in jobs.get(source_id, ())
            if job.batch_id == batch.id
        ]
        attempts += [
            one for one in uow.video_imports.list(batch.project_id) if one.batch_id == batch.id
        ]
        reviews: dict[UUID, AssetReview] = {}
        skipped: set[UUID] = set()
        labels: dict[UUID, list[_LabelLine]] = {}
        for start in range(0, len(batch.asset_ids), LABEL_BLOCK):
            block = batch.asset_ids[start : start + LABEL_BLOCK]
            everywhere = uow.progress_held(
                block, progress=tuple(AssetProgress), outside_batch=_NO_BATCH
            )
            elsewhere = uow.progress_held(
                block, progress=(AssetProgress.SKIPPED,), outside_batch=batch.id
            )
            progress = {(one.job_id, one.asset_id): one.progress for one in everywhere}
            settled = {one.asset_id for one in everywhere if one.progress in PROMOTABLE_PROGRESS}
            not_here = {(one.job_id, one.asset_id) for one in elsewhere}
            skipped |= {
                asset_id
                for (job_id, asset_id), state in progress.items()
                if state is AssetProgress.SKIPPED and (job_id, asset_id) not in not_here
            }
            for asset_id, found in labels_of(uow, block):
                judged = [
                    label_judged(
                        one, None if one.job_id is None else progress.get((one.job_id, asset_id))
                    )
                    for one in found
                ]
                reviews[asset_id] = asset_review(judged, asset_id in settled)
                labels[asset_id] = sorted(
                    (str(one.id), annotation_revision(one), one.provenance, mark)
                    for one, mark in zip(found, judged, strict=True)
                )
        return _Evidence(
            batch=batch,
            assets=[held[one] for one in batch.asset_ids],
            sources=sources,
            occurrences=uow.occurrences_showing(batch.asset_ids),
            attempts=attempts,
            reads=uow.ingest_inputs.first_reads([one.id for one in attempts]),
            reviews=reviews,
            skipped=frozenset(skipped),
            labels=labels,
        )


def _kind(record: IngestJob | VideoImport) -> IngestAttemptKind:
    if isinstance(record, IngestJob):
        return IngestAttemptKind.INGEST_JOB
    return IngestAttemptKind.VIDEO_IMPORT


def _entries(attempt: _Attempt) -> IngestEntryCounts:
    record = attempt.record
    if isinstance(record, VideoImport):
        # An abort resets the row's count, so its zero says nothing about what had arrived.
        aborted = record.state is VideoImportState.ABORTED
        received = None if aborted else record.received_frame_count
        return IngestEntryCounts(
            offered=record.expected_frame_count,
            processed=received,
            read=received,
            failed=0,
            skipped=0,
            reason=_ABORTED if aborted else None,
        )
    kinds = Counter(one.kind for one in record.failures)
    skipped = kinds[IngestFailureKind.SKIPPED]
    return IngestEntryCounts(
        offered=record.total,
        processed=record.processed,
        read=max(record.processed - len(record.failures), 0),
        failed=len(record.failures) - skipped,
        failed_by_kind=IngestFailureCounts(
            unsupported=kinds[IngestFailureKind.UNSUPPORTED],
            corrupt=kinds[IngestFailureKind.CORRUPT],
            unreadable=kinds[IngestFailureKind.UNREADABLE],
        ),
        skipped=skipped,
        reason=_NOT_LISTED if record.total is None else None,
    )


def _unrecorded(
    attempt: _Attempt, tally: IngestInputTally | None, entries: IngestEntryCounts
) -> NotRecordedReason | None:
    """Why there is no record, or ``None`` when there is one: rows, or nothing read to record."""
    if tally is not None:
        return None
    if not attempt.finished:
        return NotRecordedReason.NOT_FINISHED
    return NotRecordedReason.OLDER_RUN if entries.read else None


def _items(
    attempt: _Attempt, tally: IngestInputTally | None, entries: IngestEntryCounts
) -> IngestItemCounts:
    reason = _unrecorded(attempt, tally, entries)
    if reason is not None:
        return IngestItemCounts(recorded=False, not_recorded_reason=reason)
    counted = tally or IngestInputTally()
    return IngestItemCounts(
        recorded=True,
        total=counted.total,
        new=counted.new,
        reused=counted.reused,
        repeated=counted.repeated,
        unique_assets=counted.new + counted.reused,
        assets_deleted_since=counted.deleted,
    )


def _positions(uow: UnitOfWork, attempt: _Attempt) -> IngestOccurrenceCount:
    if isinstance(attempt.record, IngestJob):
        return IngestOccurrenceCount(reason=_NO_POSITIONS)
    if not attempt.finished:
        return IngestOccurrenceCount(reason=_POSITIONS_LATER)
    return IngestOccurrenceCount(count=uow.source_overlap_tally(attempt.source.id).occurrences)


def _unread(kind: IngestFailureKind) -> IngestEntryOutcome:
    if kind is IngestFailureKind.SKIPPED:
        return IngestEntryOutcome.SKIPPED
    return IngestEntryOutcome.FAILED


def _contents(found: _Evidence, images: Sequence[Asset]) -> BatchContents:
    formats = Counter(one.format for one in images)
    sizes = Counter(
        (one.width, one.height)
        for one in images
        if one.width is not None and one.height is not None
    )
    named = sorted(sizes.items(), key=lambda one: (-one[1], one[0]))[:PROFILE_MAX_ROWS]
    widths = [width for width, _ in sizes]
    heights = [height for _, height in sizes]
    return BatchContents(
        assets=len(found.assets),
        images=len(images),
        point_clouds=len(found.assets) - len(images),
        formats=tuple(
            FormatCount(format=kind, count=count)
            for kind, count in sorted(formats.items(), key=lambda one: (-one[1], str(one[0])))
        ),
        dimensions=ImageDimensions(
            distinct=len(sizes),
            sizes=tuple(
                DimensionCount(width=width, height=height, count=count)
                for (width, height), count in named
            ),
            other=sizes.total() - sum(count for _, count in named),
            unrecorded=len(images) - sizes.total(),
            min_width=min(widths, default=None),
            max_width=max(widths, default=None),
            min_height=min(heights, default=None),
            max_height=max(heights, default=None),
        ),
        occurrences=len(found.occurrences),
        occurrence_assets=len({one.asset_id for one in found.occurrences}),
    )


def _arrival(found: _Evidence) -> BatchArrival:
    outcomes: dict[UUID, set[IngestInputOutcome]] = {}
    for read in found.reads.values():
        for asset_id, outcome in read.items():
            outcomes.setdefault(asset_id, set()).add(outcome)
    known = [outcomes[one.id] for one in found.assets if one.id in outcomes]
    new = sum(1 for one in known if IngestInputOutcome.NEW in one)
    return BatchArrival(new=new, reused=len(known) - new, unknown=len(found.assets) - len(known))


def _gaps(found: _Evidence, samples: int) -> tuple[BatchGap, ...]:
    videos = {one.id for one in found.sources.values() if one.kind is SourceKind.VIDEO}
    untimed = {
        one.asset_id
        for one in found.occurrences
        if one.source_id in videos and one.timestamp is None
    }

    def gap(code: BatchGapCode, lacking: Iterable[Asset]) -> BatchGap:
        ids = [one.id for one in lacking]
        return BatchGap(
            code=code,
            count=len(ids),
            asset_ids=tuple(ids[:samples]),
            truncated=len(ids) > samples,
        )

    members = found.assets
    return (
        gap(BatchGapCode.NO_PREVIEW, (one for one in members if one.thumbnail_hash is None)),
        gap(BatchGapCode.NO_SOURCE, (one for one in members if one.source_id is None)),
        gap(BatchGapCode.NO_ARRIVAL_TIME, (one for one in members if one.ingested_at is None)),
        gap(BatchGapCode.NO_CAPTURE_GROUP, (one for one in members if one.group_label is None)),
        gap(
            BatchGapCode.NO_FRAME_TIMESTAMP,
            (
                one
                for one in members
                if one.id in untimed or (one.source_id in videos and one.frame_timestamp is None)
            ),
        ),
    )


def _sources(found: _Evidence, shown: Mapping[UUID, set[UUID]]) -> BatchSources:
    members = {one.id for one in found.assets}
    first = Counter(one.source_id for one in found.assets if one.source_id is not None)
    seen: dict[UUID, set[UUID]] = {source_id: set(ids) for source_id, ids in shown.items()}
    for asset in found.assets:
        if asset.source_id is not None:
            seen.setdefault(asset.source_id, set()).add(asset.id)
    for attempt in found.attempts:
        read = found.reads.get(attempt.id, {}).keys() & members
        if read:
            seen.setdefault(attempt.source_id, set()).update(read)
    registered = {source_id: place for place, source_id in enumerate(found.sources)}
    ranked = sorted(
        (one for one in seen if one in registered),
        key=lambda one: (-len(seen[one]), registered[one]),
    )
    return BatchSources(
        items=tuple(
            BatchSource(
                id=one,
                name=found.sources[one].name,
                kind=found.sources[one].kind,
                first_seen=first[one],
                seen=len(seen[one]),
            )
            for one in ranked[:PROFILE_MAX_ROWS]
        ),
        total=len(ranked),
        truncated=len(ranked) > PROFILE_MAX_ROWS,
    )


def _attempts(found: _Evidence) -> BatchAttempts:
    return BatchAttempts(
        items=tuple(
            BatchAttempt(id=one.id, kind=_kind(one), state=one.state)
            for one in found.attempts[:PROFILE_MAX_ROWS]
        ),
        total=len(found.attempts),
        truncated=len(found.attempts) > PROFILE_MAX_ROWS,
    )


def _labels(found: _Evidence) -> BatchLabels:
    counts = Counter(found.reviews.values())
    return BatchLabels(
        labeled=counts[AssetReview.LABELED],
        reviewed_empty=counts[AssetReview.REVIEWED_EMPTY],
        unreviewed=counts[AssetReview.UNREVIEWED],
        skipped=len(found.skipped),
    )


def _status(settled: int, total: int) -> EvidenceStatus:
    if total == 0:
        return EvidenceStatus.NOT_APPLICABLE
    if settled == 0:
        return EvidenceStatus.MISSING
    return EvidenceStatus.AVAILABLE if settled == total else EvidenceStatus.PARTIAL


def _pixels(
    batch_id: UUID, images: Sequence[Asset], kept: KeptMeasurements, samples: int
) -> PixelEvidence:
    thresholds = ImageSignalThresholds()
    lines: list[list[Any]] = []
    findings = []
    measured = 0
    for one in images:
        known = kept.of(one.content_hash)
        if isinstance(known, ImageMeasurement):
            measured += 1
            findings += judge(str(one.id), known, thresholds)
            lines.append([one.content_hash, known.model_dump(mode="json")])
        else:
            lines.append([one.content_hash, None if known is None else known.value])
    pending = len(kept.pending([one.content_hash for one in images]))
    report = assemble_signals(
        subject_id=str(batch_id),
        assets=len(images),
        measured=measured,
        skipped=0,
        thresholds=thresholds,
        findings=findings,
    )
    return PixelEvidence(
        status=_status(measured, len(images)),
        revision=_digest(
            {
                "version": report.version,
                "thresholds": thresholds.model_dump(mode="json"),
                "images": sorted(lines, key=lambda line: str(line[0])),
            }
        ),
        version=report.version,
        total=len(images),
        measured=measured,
        unmeasured=pending,
        missing_media=len(kept.missing),
        unsupported_bit_depth=len(kept.unsupported),
        thresholds=thresholds,
        signals=tuple(
            one.model_copy(update={"evidence": one.evidence[:samples]}) for one in report.signals
        ),
    )


def _diversity(vectors: _BatchVectors, model: EmbeddingModel, samples: int) -> VectorEvidence:
    total = len(vectors.scope)
    judged, compared = near_duplicates(vectors, vectors.scope, model)
    current = len(judged.current)
    known: dict[str, Any] = {
        "model": model,
        "revision": judged.revision,
        "total": total,
        "current": current,
        "stale": judged.stale,
        "missing": judged.missing,
        "min_cosine": ANALYTICS_NEAR_DUPLICATE_COSINE,
    }
    if isinstance(compared, str):
        return VectorEvidence(
            **known,
            status=EvidenceStatus.UNAVAILABLE,
            reason=(
                f"{current} current vectors exceed the {ANALYTICS_MAX_COMPARED_VECTORS} compared "
                "for one answer, and no comparison of exactly these is kept"
            ),
        )
    status = _status(len(compared.usable), total)
    reason = "no image of the batch has a current vector under this model"
    if status is EvidenceStatus.MISSING:
        if current:
            reason = "no current vector of the batch can be compared"
        return VectorEvidence(**known, status=status, unusable=compared.unusable, reason=reason)
    ranked = sorted(compared.groups, key=lambda one: (-len(one), str(one[0])))
    return VectorEvidence(
        **known,
        status=status,
        unusable=compared.unusable,
        group_count=len(ranked),
        grouped_assets=sum(len(one) for one in ranked),
        groups=tuple(
            BatchNearDuplicates(size=len(one), asset_ids=one[:samples]) for one in ranked[:samples]
        ),
        truncated=len(ranked) > samples,
    )


def _revision(found: _Evidence, pixels: PixelEvidence, diversity: VectorEvidence | None) -> str:
    return _digest(
        {
            "version": INGEST_BATCH_PROFILE_VERSION,
            "batch": [str(found.batch.id), found.batch.state],
            "members": sorted(
                (
                    [
                        str(one.id),
                        [one.content_hash, one.modality, one.format, one.width, one.height],
                        [
                            None if one.source_id is None else str(one.source_id),
                            one.frame_timestamp,
                            one.group_label,
                            one.thumbnail_hash is None,
                            None if one.ingested_at is None else one.ingested_at.isoformat(),
                        ],
                        [found.reviews[one.id], one.id in found.skipped],
                        found.labels[one.id],
                    ]
                    for one in found.assets
                ),
                key=lambda line: str(line[0]),
            ),
            "occurrences": sorted(
                [str(one.source_id), one.position, str(one.asset_id), one.timestamp]
                for one in found.occurrences
            ),
            "attempts": [
                [
                    str(one.id),
                    one.state,
                    sorted([str(key), kind] for key, kind in found.reads.get(one.id, {}).items()),
                ]
                for one in found.attempts
            ],
            "pixels": pixels.revision,
            "vectors": None
            if diversity is None
            else [
                diversity.model.model_dump(mode="json"),
                diversity.revision,
                diversity.stale,
                diversity.missing,
                diversity.status,
            ],
        }
    )


def _digest(document: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
