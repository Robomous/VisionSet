# usage: from visionset.kernel.services import QualityService
"""Assess a dataset, a release, or a release for one export target. Reads only; mutates nothing.

Every verdict here is borrowed. The publish guard, the schema check, ``verify``,
the export compatibility rows and the split report are each computed by the code
that enforces them and mapped to an issue; the one thing this module decides is
which reviewed-empty assets are not defects. See
:mod:`visionset.kernel.domain.quality` for the vocabulary.

Draft scope reads metadata only: the members and their labels in blocks, and one
``exists`` per blob, never a blob's bytes. Release scope reads blobs exactly as
``ReleaseService.verify`` does.
"""

from __future__ import annotations

from array import array
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from visionset.kernel.adapters.pillow_image_signal_meter import PillowImageSignalMeter
from visionset.kernel.domain import (
    DEFAULT_REGION_EXTRACTION,
    NEAR_DUPLICATE_MAX_VECTORS,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    AnnotationJob,
    Asset,
    AssetNow,
    AssetReview,
    ClassCount,
    DiscoveryScope,
    EmbeddingEvidence,
    EmbeddingModel,
    EmbeddingOutlierReport,
    EmbeddingProjectionReport,
    EmbeddingRepresentativenessReport,
    EmbeddingSubjectKind,
    EmbeddingSubsetReport,
    EmbeddingVector,
    ExactDuplicateGroup,
    ExportCompatibility,
    ExportTarget,
    ImageMeasurement,
    ImageSignalReport,
    ImageSignalThresholds,
    ManifestAsset,
    MissingAnnotationReport,
    MissingEvidence,
    MissingRegion,
    MissingThresholds,
    NearDuplicateGroup,
    NearDuplicateQuery,
    NearDuplicateReport,
    NearDuplicateStatus,
    NearDuplicateSubject,
    OutlierParameters,
    ProjectionParameters,
    QualityCode,
    QualityIssue,
    QualityReport,
    QualityScope,
    QualitySeverity,
    RegionExtraction,
    RegionNow,
    RepresentativenessGrouping,
    RepresentativenessParameters,
    ReviewEvidence,
    ReviewQueue,
    ReviewQueueParameters,
    ScopedAsset,
    ScopedMissingReport,
    SharedSequenceStatus,
    SourceKind,
    SplitFold,
    SplitGrouping,
    SplitLeakageEvidence,
    SplitLeakageQuery,
    SplitLeakageReport,
    StoredEmbedding,
    SubsetParameters,
    SuspectAnnotationReport,
    SuspectPrediction,
    SuspectPredictions,
    SuspicionThresholds,
    UnmeasuredCounts,
    UnmeasuredReason,
    UnreviewedBatch,
    annotation_revision,
    assess_embedding_evidence,
    asset_embedding_key,
    discovery_evidence_revision,
    discovery_scope_revision,
)
from visionset.kernel.domain.embedding_outliers import (
    OUTLIER_MAX_VECTORS,
    OutlierSubject,
    assess_outliers,
    digest_of,
    too_many,
    unit_of,
    usable,
)
from visionset.kernel.domain.embedding_projection import assess_projection, sample_names
from visionset.kernel.domain.embedding_representativeness import (
    GroupedSubject,
    assess_representativeness,
    too_many_to_score,
)
from visionset.kernel.domain.embedding_subsets import assess_subset, too_many_to_select
from visionset.kernel.domain.image_signals import (
    Finding,
    assemble_signals,
    judge,
    unmeasurable,
)
from visionset.kernel.domain.missing_annotations import (
    UnitSuggestions,
    assemble_missing,
    unit_suggestions,
)
from visionset.kernel.domain.near_duplicates import (
    Pair,
    anchored_groups,
    pair_of,
    subject_pairs,
)
from visionset.kernel.domain.prediction_comparison import GeometryMetric, measurable
from visionset.kernel.domain.quality import assemble, capped
from visionset.kernel.domain.review_queue import PlacedCandidate, build_review_queue
from visionset.kernel.domain.split_leakage import (
    FOLD_ORDER,
    AssetPair,
    assemble_leakage,
    oriented,
    sequences_of,
    structural_pairs,
)
from visionset.kernel.domain.suspect_annotations import (
    SuspectFinding,
    assemble_suspects,
    duplicate_suspects,
    model_suspects,
)
from visionset.kernel.domain.vector_index import IndexedVector, VectorIndexSpec, pair_score
from visionset.kernel.errors import (
    AssetNotInDataset,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    DatasetNotFound,
    DiscoveryScopeStale,
    EmbeddingInvalid,
    InvalidRepresentativenessParameters,
    LabelClassNotInSchema,
    NoSplitRecipe,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    ReleaseNotFound,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import Exporter, ImageSignalMeter, UnitOfWork
from visionset.kernel.services._discovery_scope import (
    FrozenRelease,
    resolve_scope,
    scope_units,
)
from visionset.kernel.services._label_blocks import labels_of
from visionset.kernel.services._scope_evidence import (
    NO_SPLITS,
    Evidence,
    _judged,
    _reviewed,
    asset_review,
    project_evidence,
    refuse_reserved,
)
from visionset.kernel.services._sequences import clip_frames_of
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.embedding_service import (
    _NO_REGION_GEOMETRIES,
    EmbeddingService,
    _confirmed,
    _has_pixels,
    current_regions,
)
from visionset.kernel.services.image_measurement_service import (
    ImageMeasurementService,
    KeptMeasurements,
)
from visionset.kernel.services.project_service import ProjectService
from visionset.kernel.services.release_service import (
    ReleaseService,
    deleted_labels_refusal,
    frozen_assets,
    schema_blockers,
    unreviewed_work_refusal,
)
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.vector_index_service import current_embeddings, index_from
from visionset.kernel.services.workspace_service import WorkspaceService

_B: Final = QualitySeverity.BLOCKING
_W: Final = QualitySeverity.WARNING
_I: Final = QualitySeverity.INFO
_CHUNK: Final = 500
_RELEASE_REGIONS: Final = (
    "near-duplicate regions read the project's current annotations, not a release's frozen "
    "labels; compare a release's images, or the dataset's regions"
)


class QualityService:
    """The quality report over the live trunk, a frozen release, or a release for a target."""

    def __init__(
        self, workspace: WorkspaceService, *, meter: ImageSignalMeter | None = None
    ) -> None:
        self._workspace = workspace
        self._images = ImageMeasurementService(workspace, meter=meter or PillowImageSignalMeter())
        self._datasets = DatasetService(workspace)
        self._releases = ReleaseService(workspace)
        self._schemas = SchemaService(workspace)

    def assess_dataset(self, dataset_id: UUID) -> QualityReport:
        """What a publish of this dataset's trunk, as it stands, would freeze and refuse.

        ``MEMBER_EMPTIED_UNDER_OPEN_WORK``, ``UNREVIEWED_WORK``,
        ``ANNOTATION_SCHEMA_VIOLATION`` and ``DATASET_EMPTY``
        are evaluated by the functions ``ReleaseService.publish`` calls, so the
        report names a blocking issue exactly when publish would refuse.

        Best-effort under concurrent writes: one transaction, but no write lock, so a
        write landing mid-report can leave it mixing two states. Publish re-checks
        under its own lock.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        blobs = self._workspace.blob_store
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = assets_of(uow, dataset)
            issues: list[QualityIssue] = []
            scope = QualityScope.DRAFT

            if not members:
                issues.append(_issue(scope, QualityCode.DATASET_EMPTY, 0, guard="EMPTY_RELEASE"))

            emptied = deleted_labels_refusal(uow, dataset.id)
            if emptied is not None:
                issues.append(_emptied(scope, emptied))
            refusal = unreviewed_work_refusal(uow, dataset.id)
            if refusal is not None:
                issues.append(_unreviewed(scope, refusal))

            uncalibrated: list[str] = []
            mismatched: list[str] = []

            def refused(
                asset: Asset, problem: CalibrationMissing | CalibrationResolutionMismatch
            ) -> None:
                missing_one = isinstance(problem, CalibrationMissing)
                (uncalibrated if missing_one else mismatched).append(str(asset.id))

            built = frozen_assets(uow, members, refused=refused)
            issues.extend(
                _listed(scope, code, ids, guard=guard)
                for code, ids, guard in (
                    (QualityCode.CALIBRATION_MISSING, uncalibrated, "CALIBRATION_MISSING"),
                    (
                        QualityCode.CALIBRATION_RESOLUTION_MISMATCH,
                        mismatched,
                        "CALIBRATION_RESOLUTION_MISMATCH",
                    ),
                )
                if ids
            )

            schema = self._schemas.active(uow, dataset.project_id)
            if schema is None:
                issues.append(
                    _issue(scope, QualityCode.SCHEMA_MISSING, 0, guard="SCHEMA_NOT_FOUND")
                )
                declared: tuple[str, ...] = ()
            else:
                declared = tuple(one.name for one in schema.classes)
                blockers = schema_blockers(
                    schema, ((one.asset_id, one.annotations) for one in built)
                )
                if blockers:
                    issues.append(
                        _issue(
                            scope,
                            QualityCode.ANNOTATION_SCHEMA_VIOLATION,
                            sum(one.annotations for one in blockers),
                            evidence=[one.label_class for one in blockers],
                            guard="RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA",
                        )
                    )

            missing = [str(one.id) for one in members if not blobs.exists(one.content_hash)]
            if missing:
                issues.append(_listed(scope, QualityCode.MEDIA_MISSING, missing))

            issues.extend(self._content(uow, scope, built, declared))
            counts = _class_counts(built)
        return assemble(
            scope=scope,
            subject_id=str(dataset.id),
            assets=len(members),
            issues=issues,
            class_counts=counts,
        )

    def assess_release(
        self,
        release_id: UUID,
        *,
        exporter: Exporter | None = None,
        target: ExportTarget | None = None,
    ) -> QualityReport:
        """What this frozen release holds and, given a format or target, what exporting it loses.

        Read-only: the release, its manifest and its blobs are only read. A
        release whose manifest blob is gone or no longer matches its hash is
        reported as ``MANIFEST_ALTERED`` alone, since an altered inventory is not
        worth walking.

        Raises:
            ReleaseNotFound: no such release in this workspace.
        """
        release = self._releases.get(release_id)
        scope = QualityScope.TARGET if exporter is not None else QualityScope.RELEASE
        issues: list[QualityIssue] = []
        label = QualityScope.RELEASE

        def done(assets: int, counts: tuple[ClassCount, ...] = ()) -> QualityReport:
            return assemble(
                scope=scope,
                subject_id=str(release.id),
                assets=assets,
                issues=issues,
                class_counts=counts,
                format=None if exporter is None else exporter.format_name,
                target=None if target is None else target.name,
            )

        try:
            verification = self._releases.verify(release.id)
        except WorkspaceCorrupt:
            issues.append(_issue(label, QualityCode.MANIFEST_ALTERED, 1))
            return done(release.asset_count)
        if not verification.manifest_intact:
            issues.append(_issue(label, QualityCode.MANIFEST_ALTERED, 1))
            return done(release.asset_count)

        manifest = self._releases.manifest(release.id)
        by_hash: dict[str, list[str]] = {}
        for asset in manifest.assets:
            by_hash.setdefault(asset.content_hash, []).append(str(asset.asset_id))
        for code, hashes in (
            (QualityCode.MEDIA_MISSING, verification.missing),
            (QualityCode.MEDIA_CORRUPT, verification.corrupt),
        ):
            if hashes:
                affected = [one for each in hashes for one in by_hash.get(each, [])]
                issues.append(_listed(label, code, affected))
        if verification.cache_mismatches:
            issues.append(
                _issue(
                    label,
                    QualityCode.RELEASE_CACHE_MISMATCH,
                    len(verification.cache_mismatches),
                    evidence=list(verification.cache_mismatches),
                )
            )

        if release.split is None and manifest.split is None:
            issues.append(_issue(label, QualityCode.SPLIT_NOT_DEFINED, 1))
        else:
            cut = self._releases.split_report(release.id)
            grouped: dict[str, list[str]] = {}
            for warning in cut.warnings:
                grouped.setdefault(warning.code, []).append(warning.message)
            empty = [
                name
                for name in ("train", "val", "test")
                if getattr(cut, name).assets == 0 and getattr(cut, name).requested > 0
            ]
            for code, messages in grouped.items():
                issues.append(
                    _issue(
                        label,
                        f"SPLIT_{code.upper()}",
                        len(messages),
                        evidence=empty if code == "empty_fold" else None,
                        message="; ".join(messages),
                        remedy=_SPLIT_REMEDIES.get(code, _SPLIT_REMEDY),
                        severity=_W,
                    )
                )

        with self._workspace.unit_of_work() as uow:
            issues.extend(
                self._content(
                    uow,
                    label,
                    manifest.assets,
                    tuple(one.name for one in manifest.classes),
                )
            )

        if exporter is not None:
            issues.extend(
                _export_issues(self._releases.check_export(release.id, exporter, target=target))
            )
        return done(len(manifest.assets), _class_counts(manifest.assets))

    def assess_image_signals(
        self, dataset_id: UUID, thresholds: ImageSignalThresholds | None = None
    ) -> ImageSignalReport:
        """Measure every image in the dataset's trunk and list the ones past a threshold.

        Read-only: it reuses kept measurements (``ImageMeasurementService``), decodes every
        other image and changes nothing. A signal is never a defect, and nothing is rejected on
        one. An image that cannot be measured is reported as ``IMAGE_UNMEASURABLE`` and counted
        by reason in ``unmeasured``; members that are not images are counted as ``skipped``.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        limits = thresholds or ImageSignalThresholds()
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = assets_of(uow, dataset)
        images = sorted(
            (str(one.id), one.content_hash) for one in members if one.modality == "image"
        )
        kept = self.kept_measurements(dataset.project_id, images)
        measured, unmeasured, findings = self.measure_images(images, limits, kept)
        return assemble_signals(
            subject_id=str(dataset.id),
            assets=len(members),
            measured=measured,
            unmeasured=unmeasured,
            skipped=len(members) - len(images),
            thresholds=limits,
            findings=findings,
        )

    def kept_measurements(
        self, project_id: UUID, images: Iterable[tuple[str, str]]
    ) -> KeptMeasurements:
        """What is known of these ``(asset id, content hash)`` images without decoding any."""
        return self._images.kept(project_id, {content for _, content in images})

    def measure_images(
        self,
        images: Iterable[tuple[str, str]],
        limits: ImageSignalThresholds,
        kept: KeptMeasurements | None = None,
    ) -> tuple[int, UnmeasuredCounts, list[Finding]]:
        """How many ``(asset id, content hash)`` images have a measurement, how many have none
        and why, and every finding, uncapped.

        An image with no measurement is an ``IMAGE_UNMEASURABLE`` finding.
        """
        findings: list[Finding] = []
        reasons: list[UnmeasuredReason] = []
        measured = 0
        for asset_id, found in self.measurements(images, kept):
            if isinstance(found, UnmeasuredReason):
                reasons.append(found)
                findings.append(unmeasurable(asset_id))
                continue
            measured += 1
            findings.extend(judge(asset_id, found, limits))
        return measured, UnmeasuredCounts.of(reasons), findings

    def measurements(
        self, images: Iterable[tuple[str, str]], kept: KeptMeasurements | None = None
    ) -> Iterator[tuple[str, ImageMeasurement | UnmeasuredReason]]:
        """Each ``(asset id, content hash)`` image's measurement, in order, or why it has none.

        What ``kept`` knows is used; every other image is decoded, one at a time.
        """
        for asset_id, content_hash in images:
            found = None if kept is None else kept.of(content_hash)
            yield asset_id, found or self._images.decode(content_hash, name=asset_id)

    def assess_suspect_annotations(
        self,
        dataset_id: UUID,
        predictions: SuspectPredictions | None = None,
        thresholds: SuspicionThresholds | None = None,
    ) -> SuspectAnnotationReport:
        """Rank the trunk's reviewed labels by evidence that they may be wrong.

        Read-only: no label, progress or ``touched_at`` moves. Runs no model, so no runtime
        admission is consulted: ``predictions`` are values the caller holds, each naming a
        member's asset id or a frame occurrence of one as its ``unit_id``. Without them only
        duplicates are weighed. A trunk label whose job holds its asset at ``unannotated``,
        ``pre_labeled`` or ``skipped`` was judged by no one and is counted as ``unreviewed``.
        Equal workspace state and inputs give an equal report, in any input order.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            AssetNotInDataset: a prediction's ``unit_id`` names neither a member nor a frame
                occurrence of one.
        """
        limits = thresholds or SuspicionThresholds()
        given = predictions.predictions if predictions is not None else ()
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = sorted(assets_of(uow, dataset), key=lambda one: one.id)
            units = _prediction_units(
                uow, dataset_id, {one.unit_id for one in given}, {one.id for one in members}
            )
            reviewed, unreviewed = _reviewed_labels(uow, [one.id for one in members])
        findings: list[SuspectFinding] = []
        for asset_id, labels in reviewed.items():
            findings.extend(duplicate_suspects(asset_id, labels, limits))
        grouped: dict[tuple[str, UUID], list[SuspectPrediction]] = {}
        for one in given:
            grouped.setdefault((one.model, one.unit_id), []).append(one)
        for (model, unit_id), batch in sorted(grouped.items()):
            asset_id = units[unit_id]
            findings.extend(
                model_suspects(
                    model=model,
                    unit_id=unit_id,
                    asset_id=asset_id,
                    labels=reviewed[asset_id],
                    predictions=sorted(batch, key=lambda one: one.id),
                    thresholds=limits,
                )
            )
        return assemble_suspects(
            subject_id=str(dataset.id),
            annotations=sum(len(labels) for labels in reviewed.values()),
            unreviewed=unreviewed,
            unmeasured=sum(
                1
                for labels in reviewed.values()
                for one in labels
                if not measurable(GeometryMetric.BOX_IOU, one.geometry)
            ),
            models=[one.model for one in given],
            predictions=len(given),
            thresholds=limits,
            findings=findings,
        )

    def assess_missing_annotations(
        self,
        dataset_id: UUID,
        evidence: MissingEvidence | None = None,
        thresholds: MissingThresholds | None = None,
    ) -> MissingAnnotationReport:
        """Suggest objects a model found that no stored label on the trunk covers.

        Read-only: nothing is written, and a suggestion never becomes a label. Runs no model,
        so no runtime admission is consulted: ``evidence`` holds predictions the caller
        already made, and the negatives and ignored regions a person states, each naming a
        member's asset id or a frame occurrence of one as its ``unit_id``. Matching is the
        prediction comparison's, against every stored label on the asset. A prediction on an
        asset nobody judged is counted, never suggested; one on a frame a person confirmed
        empty, or inside a stated negative, is a ``reviewed_negative`` suggestion. Equal
        workspace state and inputs give an equal report, in any input order.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            AssetNotInDataset: a prediction's or region's ``unit_id`` names neither a member
                nor a frame occurrence of one.
        """
        limits = thresholds or MissingThresholds()
        given = evidence or MissingEvidence()
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = sorted(assets_of(uow, dataset), key=lambda one: one.id)
            units = _prediction_units(
                uow, dataset_id, given.unit_ids(), {one.id for one in members}
            )
            stored, reviews = _asset_reviews(uow, [one.id for one in members])
        frames = {
            one.id: (one.width, one.height)
            for one in members
            if one.width is not None and one.height is not None
        }
        return _missing_report(str(dataset.id), given, units, stored, reviews, frames, limits)

    def assess_scoped_missing_annotations(
        self,
        project_id: UUID,
        scope: DiscoveryScope,
        evidence: MissingEvidence | None = None,
        thresholds: MissingThresholds | None = None,
        *,
        expected_revision: str | None = None,
        expected_schema_version: int | None = None,
    ) -> ScopedMissingReport:
        """Suggest missing objects within one asset, batch, selection or release of a project.

        Read-only and stateless, like :meth:`assess_missing_annotations`, whose rule it applies
        to the scope's units: nothing is written and nothing about the run is kept. Evidence
        naming a unit outside the scope is not weighed and is counted in ``outside_scope``.
        An open batch is ``editable``; a completed batch, a release or a lone asset is
        ``diagnostic``. A release is judged on its frozen labels, every member it did not
        consent to as unreviewed counting as judged. ``scope_revision`` changes when a label,
        a review, a frame size, the batch state or the pin changes; ``expected_revision`` and
        ``expected_schema_version`` refuse a run against a scope that moved since it was read.

        Raises:
            ProjectNotFound: no such project in this workspace.
            AssetNotFound: an asset scope names no asset of the project.
            FrameOccurrenceNotFound: a named occurrence does not exist, or is not the scoped
                asset's or the selection batch's.
            BatchNotFound: no such batch in the project.
            AssetNotInBatch: a selection names an asset outside its batch.
            ReleaseNotFound: no such release of the project's dataset.
            DiscoveryScopeNotReady: a draft batch, or an asset in a project with no schema.
            EmptyDiscoveryScope: a selection naming nothing.
            DiscoveryScopeStale: ``expected_schema_version`` or ``expected_revision`` is not
                the scope's now.
            LabelClassNotInSchema: an in-scope prediction names a class the pin lacks.
            WorkspaceCorrupt: a release's manifest is gone or unreadable.
        """
        limits = thresholds or MissingThresholds()
        given = evidence or MissingEvidence()
        frozen = None
        if scope.release_id is not None:
            release = self._releases.get(scope.release_id)
            frozen = FrozenRelease(
                release=release,
                manifest=self._releases.manifest(release.id),
                project_id=self._datasets.get(release.dataset_id).project_id,
            )
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            resolved = resolve_scope(self._workspace, uow, project_id, scope, frozen)
            units = scope_units(uow, resolved, given.unit_ids())
            if resolved.frozen is None:
                stored, reviews = _asset_reviews(uow, resolved.asset_ids)
            else:
                stored, reviews = resolved.frozen
        if expected_schema_version is not None and expected_schema_version != (
            resolved.schema_version
        ):
            raise DiscoveryScopeStale(
                f"the scope pins schema version {resolved.schema_version}, "
                f"not {expected_schema_version}"
            )
        revision = discovery_scope_revision(
            scope=scope,
            mode=resolved.mode,
            batch_state=resolved.batch_state,
            schema_version=resolved.schema_version,
            frozen_as=resolved.frozen_as,
            assets=[
                ScopedAsset(
                    asset_id=asset_id,
                    review=reviews[asset_id],
                    frame=resolved.frames.get(asset_id),
                    labels=tuple(
                        (str(one.id), annotation_revision(one), one.provenance, one.confidence)
                        for one in stored[asset_id]
                    ),
                )
                for asset_id in resolved.asset_ids
            ],
            occurrences=resolved.occurrences,
        )
        if expected_revision is not None and expected_revision != revision:
            raise DiscoveryScopeStale("the scope changed since that revision was read")
        inside = MissingEvidence(
            predictions=tuple(one for one in given.predictions if one.unit_id in units),
            negatives=tuple(one for one in given.negatives if one.unit_id in units),
            ignored=tuple(one for one in given.ignored if one.unit_id in units),
        )
        stray = sorted({one.label_class for one in inside.predictions} - resolved.classes)
        if stray:
            raise LabelClassNotInSchema(
                f"schema version {resolved.schema_version} declares no class {stray[0]!r}"
            )
        weighed = len(inside.predictions) + len(inside.negatives) + len(inside.ignored)
        supplied = len(given.predictions) + len(given.negatives) + len(given.ignored)
        return ScopedMissingReport(
            scope=scope,
            mode=resolved.mode,
            project_id=project_id,
            schema_version=resolved.schema_version,
            scope_revision=revision,
            evidence_revision=discovery_evidence_revision(given, limits),
            outside_scope=supplied - weighed,
            report=_missing_report(
                resolved.subject_id,
                inside,
                units,
                {asset_id: stored[asset_id] for asset_id in resolved.asset_ids},
                {asset_id: reviews[asset_id] for asset_id in resolved.asset_ids},
                resolved.frames,
                limits,
            ),
        )

    def rank_review_queue(
        self,
        dataset_id: UUID,
        evidence: ReviewEvidence | None = None,
        parameters: ReviewQueueParameters | None = None,
        *,
        embedding_model: EmbeddingModel | None = None,
    ) -> ReviewQueue:
        """Rank supplied review candidates on the trunk for a person to look at.

        Read-only: nothing is labeled, and no asset, batch, job or annotation moves. Runs no
        model, so no runtime admission is consulted: ``evidence`` holds candidates the caller
        built, each naming a member's asset id or a frame occurrence of one as its
        ``unit_id``. A candidate naming a label no longer stored on its asset is counted as
        ``gone`` and left out. With ``embedding_model``, the stored whole-image vectors of the
        candidates' assets measure diversity when there are at most 500 and every eligible
        candidate's asset holds one; otherwise a categorical distance does. Equal workspace
        state, evidence and parameters give an equal queue, in any input order.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            AssetNotInDataset: a candidate's ``unit_id`` names neither a member nor a frame
                occurrence of one.
            WorkspaceCorrupt: a current vector's blob is gone or altered.
        """
        limits = parameters or ReviewQueueParameters()
        given = evidence or ReviewEvidence()
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = {one.id: one for one in assets_of(uow, dataset)}
            units = _prediction_units(uow, dataset_id, given.unit_ids(), set(members))
            held = sorted(set(units.values()))
            labels = {
                asset_id: {one.id: one for one in uow.annotations.list(asset_id)}
                for asset_id in held
            }
            sequences = _sequences(uow, units)
            scan = (
                None
                if embedding_model is None
                else _scan(
                    uow,
                    [members[asset_id] for asset_id in held],
                    embedding_model,
                    EmbeddingSubjectKind.ASSET,
                    DEFAULT_REGION_EXTRACTION,
                )
            )
        placed: list[PlacedCandidate] = []
        gone: list[str] = []
        for one in given.candidates:
            asset_id = units[one.unit_id]
            label = None if one.annotation_id is None else labels[asset_id].get(one.annotation_id)
            if one.annotation_id is not None and label is None:
                gone.append(one.key)
                continue
            placed.append(
                PlacedCandidate(
                    candidate=one,
                    asset_id=asset_id,
                    sequence_id=sequences[one.unit_id],
                    annotation_revision=None if label is None else annotation_revision(label),
                )
            )
        vectors, reason, digest = self._review_vectors(dataset.project_id, scan, embedding_model)
        return build_review_queue(
            subject_id=str(dataset.id),
            evidence=given,
            parameters=limits,
            placed=placed,
            gone=gone,
            vectors=vectors,
            embedding_model=embedding_model,
            vector_reason=reason,
            vector_digest=digest,
        )

    def _review_vectors(
        self, project_id: UUID, scan: _Scan | None, model: EmbeddingModel | None
    ) -> tuple[dict[UUID, tuple[float, ...]], str | None, str | None]:
        """Unit whole-image vectors by asset, why none were read, and a digest of those used."""
        if scan is None or model is None:
            return {}, "no embedding model was given: distances are categorical", None
        if len(scan.current) > OUTLIER_MAX_VECTORS:
            return (
                {},
                f"{len(scan.current)} current vectors exceed the {OUTLIER_MAX_VECTORS} one queue "
                "reads, so none was read and distances are categorical",
                None,
            )
        embeddings = EmbeddingService(self._workspace)
        subjects = usable(
            [
                OutlierSubject(
                    asset_id=asset_id,
                    annotation_id=None,
                    occurrence_id=None,
                    key=key,
                    values=embeddings.read(project_id, asset_id, key).values,
                )
                for asset_id, _, _, key in scan.current
            ]
        )
        if not subjects:
            return {}, "no candidate's asset holds a usable current vector", digest_of(subjects)
        return (
            {one.asset_id: unit_of(one.values) for one in subjects},
            None,
            digest_of(subjects),
        )

    def assess_embeddings(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingEvidence:
        """Which members carry vectors, and which stored vectors are stale under ``model``.

        Read-only: reads descriptors and annotations, never a vector's bytes, and runs no
        model. A vector is stale when its key is none its asset or annotation would get now
        under ``model`` and ``extraction``, the rule ``EmbeddingService.listing`` applies to
        one asset. Eligibility follows ``EmbeddingService.embed_confirmed``: a 2D region of
        a confirmed image with pixels to crop. One annotation read, and one observation read
        per 2D annotation, for every member. Every member's ``Asset`` is loaded up front, so
        memory grows with the number of members; annotations are read one member at a time.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored.
        """
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = sorted(assets_of(uow, dataset), key=lambda one: one.id)
            return assess_embedding_evidence(
                subject_id=str(dataset.id),
                model=model,
                extraction=extraction,
                members=_members_now(uow, members, model, extraction),
            )

    def assess_embedding_outliers(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        parameters: OutlierParameters | None = None,
        *,
        kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingOutlierReport:
        """Score the trunk's current stored vectors of ``kind`` and list the ones unlike their
        neighbours.

        Read-only: reads descriptors and, when there are few enough, the current vectors; runs
        no model and changes nothing. A vector is current under ``model`` and ``extraction`` by
        the rule :meth:`assess_embeddings` applies; a stale one is counted and never judged.
        Whole-asset vectors are judged among themselves, region vectors among themselves.
        Every flag is ``info``: a signal for a person to look at, never a verdict.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            WorkspaceCorrupt: a member names an asset that is not stored, or a current vector's
                blob is gone or altered.
        """
        given = parameters or OutlierParameters()
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = sorted(assets_of(uow, dataset), key=lambda one: one.id)
            named, stale = _current_vectors(uow, members, model, kind, extraction)
        refused = too_many(len(named))
        embeddings = EmbeddingService(self._workspace)
        current = [
            OutlierSubject(
                asset_id=asset_id,
                annotation_id=annotation_id,
                occurrence_id=occurrence_id,
                key=key,
                values=() if refused else embeddings.read(dataset.project_id, asset_id, key).values,
            )
            for asset_id, annotation_id, occurrence_id, key in named
        ]
        return assess_outliers(
            subject_id=str(dataset.id),
            model=model,
            kind=kind,
            extraction=extraction,
            parameters=given,
            current=current,
            stale=stale,
            refused=refused,
        )

    def assess_embedding_representativeness(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        parameters: RepresentativenessParameters | None = None,
        *,
        kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingRepresentativenessReport:
        """Score how unique and how representative the trunk's current stored vectors of
        ``kind`` are, per group.

        Read-only: reads descriptors and, when there are few enough, the current vectors; runs
        no model and changes nothing. Currency is as in :meth:`assess_embedding_outliers`. With
        ``group_by`` of ``label_class`` (region vectors only) each class is scored among itself.
        Members with no current vector are counted in ``missing``. Every score is ``info``: a
        rare vector is not a defective one.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            InvalidRepresentativenessParameters: ``group_by`` is ``label_class`` for whole-image
                vectors, which have no single class.
            WorkspaceCorrupt: a member names an asset that is not stored, or a current vector's
                blob is gone or altered.
        """
        given = parameters or RepresentativenessParameters()
        by_class = given.group_by is RepresentativenessGrouping.LABEL_CLASS
        if by_class and kind is not EmbeddingSubjectKind.REGION:
            raise InvalidRepresentativenessParameters(
                "group_by label_class needs kind region: a whole-image vector has no single class"
            )
        read = self._grouped_vectors(
            dataset_id, model, kind, extraction, by_class, too_many_to_score
        )
        return assess_representativeness(
            subject_id=read.subject_id,
            model=model,
            kind=kind,
            extraction=extraction,
            parameters=given,
            current=read.current,
            missing=Counter(read.missing),
            stale=read.stale,
            refused=read.refused,
        )

    def preview_embedding_subset(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        parameters: SubsetParameters,
        *,
        kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingSubsetReport:
        """Recommend ``parameters.budget`` diverse subjects among the trunk's current stored
        vectors of ``kind``, as a preview.

        Read-only: reads descriptors and, when there are few enough, the current vectors; runs
        no model and changes nothing. Nothing is selected, moved, deleted or reassigned to a
        split, and no call here applies the subset. Currency is as in
        :meth:`assess_embedding_outliers`. Class constraints (region vectors only) use each
        annotation's class. Members with no current vector are counted in ``missing``.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            InvalidSubsetParameters: a class constraint on whole-image vectors, which have no
                single class, a budget above the comparable vectors, or a class minimum or cap the
                budget cannot satisfy.
            WorkspaceCorrupt: a member names an asset that is not stored, or a current vector's
                blob is gone or altered.
        """
        given = parameters.for_kind(kind)
        read = self._grouped_vectors(
            dataset_id,
            model,
            kind,
            extraction,
            kind is EmbeddingSubjectKind.REGION,
            too_many_to_select,
        )
        return assess_subset(
            subject_id=read.subject_id,
            model=model,
            kind=kind,
            extraction=extraction,
            parameters=given,
            current=read.current,
            missing=len(read.missing),
            stale=read.stale,
            refused=read.refused,
        )

    def project_embeddings(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        parameters: ProjectionParameters | None = None,
        *,
        kind: EmbeddingSubjectKind = EmbeddingSubjectKind.ASSET,
        extraction: RegionExtraction = DEFAULT_REGION_EXTRACTION,
    ) -> EmbeddingProjectionReport:
        """Project a bounded, seeded sample of the trunk's current stored vectors of ``kind`` to
        two dimensions, for looking at them.

        Read-only: reads descriptors and the sampled vectors only, runs no model and changes
        nothing. More than ``parameters.limit`` current vectors are sampled, keeping a minimum of
        each class for region vectors. Currency is as in :meth:`assess_embedding_outliers`.
        The plane is a picture: its distances are never a similarity score, and the report says
        so. Members with no current vector are counted in ``missing``.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            InvalidProjectionParameters: a class minimum on whole-image vectors, which have no
                single class, or class minimums the ``limit`` cannot hold.
            WorkspaceCorrupt: a member names an asset that is not stored, or a sampled vector's
                blob is gone or altered.
        """
        asked = parameters or ProjectionParameters()
        given = asked.for_kind(kind)
        read = self._grouped_vectors(
            dataset_id,
            model,
            kind,
            extraction,
            kind is EmbeddingSubjectKind.REGION,
            lambda _: None,
            (given, asked.min_per_class is not None),
        )
        return assess_projection(
            subject_id=read.subject_id,
            model=model,
            kind=kind,
            extraction=extraction,
            parameters=given,
            sampled=read.current,
            population=read.population,
            population_classes=read.classes,
            missing=len(read.missing),
            stale=read.stale,
            guaranteed_classes=read.guaranteed_classes,
        )

    def _grouped_vectors(
        self,
        dataset_id: UUID,
        model: EmbeddingModel,
        kind: EmbeddingSubjectKind,
        extraction: RegionExtraction,
        by_class: bool,
        too_many: Callable[[int], str | None],
        sampling: tuple[ProjectionParameters, bool] | None = None,
    ) -> _GroupedRead:
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            members = sorted(assets_of(uow, dataset), key=lambda one: one.id)
            scan = _scan(uow, members, model, kind, extraction)
            classes = _classes_of(uow, members) if by_class else {}
        refused = too_many(len(scan.current))
        embeddings = EmbeddingService(self._workspace)

        def group(annotation_id: UUID | None) -> str | None:
            return classes.get(annotation_id) if by_class and annotation_id else None

        population = len(scan.current)
        sizes = Counter(label for one in scan.current if (label := group(one[1])) is not None)
        guaranteed: int | None = None
        if sampling is not None:
            drawn = sample_names(
                [(_name_of(one), group(one[1])) for one in scan.current],
                sampling[0],
                strict=sampling[1],
            )
            guaranteed = drawn.guaranteed_classes if by_class else None
            scan = _Scan(
                [one for one in scan.current if _name_of(one) in drawn.names],
                scan.stale,
                scan.missing,
            )

        current = [
            GroupedSubject(
                OutlierSubject(
                    asset_id=asset_id,
                    annotation_id=annotation_id,
                    occurrence_id=occurrence_id,
                    key=key,
                    values=()
                    if refused
                    else embeddings.read(dataset.project_id, asset_id, key).values,
                ),
                group(annotation_id),
            )
            for asset_id, annotation_id, occurrence_id, key in scan.current
        ]
        return _GroupedRead(
            str(dataset.id),
            current,
            [group(one[1]) for one in scan.missing],
            scan.stale,
            refused,
            population,
            dict(sizes),
            guaranteed,
        )

    def assess_near_duplicates(
        self, project_id: UUID, query: NearDuplicateQuery, model: EmbeddingModel
    ) -> NearDuplicateReport:
        """Exact duplicates by content digest, and near duplicates by stored embedding.

        Read-only: runs no model and deletes, merges or moves nothing. The scope is the
        project's dataset trunk unless ``query.scope`` names a release. Exact groups are the
        scope's members sharing a content hash, the grouping ``DUPLICATE_CONTENT`` reports; they
        share one vector, so they are never a near pair. Near duplicates compare the scope's
        current ``query.kind`` vectors of ``model``: each retrieves its ``query.candidates``
        nearest from the exact vector index, and the pairs at least ``query.threshold`` are
        grouped into anchored cliques (``near_duplicates``), every pair inside a group scored.

        Raises:
            ProjectNotFound: no such project in this workspace.
            DatasetNotFound: the scope names a dataset that is not this project's.
            ReleaseNotFound: the scope names a release that is not of this project's dataset.
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            EmbeddingInvalid: a region comparison over a release, more than
                ``NEAR_DUPLICATE_MAX_VECTORS`` vectors in the scope, or a stored vector an
                index refuses.
            WorkspaceCorrupt: a stored vector's blob is gone or does not match its descriptor,
                or the scope's members cannot be read.
        """
        region = query.kind is EmbeddingSubjectKind.REGION
        trunk = ProjectService(self._workspace).get_dataset(project_id)
        scope = query.scope or AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=trunk.id)
        refuse_reserved(scope.kind)
        evidence = project_evidence(self._workspace, project_id, scope)
        if region and scope.kind is AnalyticsScopeKind.RELEASE:
            raise EmbeddingInvalid(_RELEASE_REGIONS)
        spec = VectorIndexSpec.of(model, query.kind, query.extraction)
        current = current_embeddings(
            self._workspace, project_id, spec, {one.asset_id for one in evidence.members}
        )
        named, unembedded = _compared(evidence, current.values(), model, region)
        if len(named) > NEAR_DUPLICATE_MAX_VECTORS:
            raise EmbeddingInvalid(
                f"at most {NEAR_DUPLICATE_MAX_VECTORS} vectors are compared at once; the scope "
                f"holds {len(named)}: compare a smaller release, or the images rather than "
                "the regions"
            )
        index = index_from(self._workspace, spec, (current[key] for key in named))
        entries = list(index.entries())
        edges: dict[Pair, float] = {}
        saturated = 0
        by_key = {entry.key: entry for entry in entries}

        def others(me: str) -> Callable[[IndexedVector], bool]:
            return lambda other: other.key in named and other.key != me

        for entry in entries:
            found = index.query(
                EmbeddingVector(len(entry.values), array("f", entry.values)),
                model,
                query.candidates,
                accept=others(entry.key),
            )
            near = [hit for hit in found.hits if hit.score >= query.threshold]
            saturated += len(near) == query.candidates < found.considered
            for hit in near:
                edges[pair_of(entry, by_key[hit.key])] = hit.score
        grouped, bridged = anchored_groups(entries, edges, query.threshold)
        order = {entry.key: entry.order for entry in entries}
        groups = [
            NearDuplicateGroup(
                members=tuple(named[key] for key in members),
                pairs=subject_pairs(pairs, named, order),
                min_score=min(pairs.values()),
                max_score=max(pairs.values()),
                chained=any(key in members for pair, _ in bridged for key in pair),
            )
            for members, pairs in grouped
        ]
        bridges = subject_pairs(bridged, named, order)
        exact = (
            []
            if region
            else [
                ExactDuplicateGroup(content_hash=content, asset_ids=tuple(sorted(ids)))
                for content, ids in sorted(
                    content_groups(
                        (one.asset_id, one.content_hash) for one in evidence.members
                    ).items()
                )
            ]
        )
        cap = query.limit
        return NearDuplicateReport(
            identity=index.identity,
            index_version=index.spec.version,
            metric=index.spec.metric,
            model=model,
            extraction=index.spec.extraction,
            subject_kind=query.kind,
            scope=scope,
            evidence_revision=evidence.revision,
            threshold=query.threshold,
            candidates=query.candidates,
            vectors=len(entries),
            unembedded=unembedded,
            saturated=saturated,
            exact=tuple(exact[:cap]),
            exact_total=len(exact),
            groups=tuple(groups[:cap]),
            groups_total=len(groups),
            bridges=bridges[:cap],
            bridges_total=len(bridges),
            truncated=max(len(exact), len(groups), len(bridges)) > cap,
        )

    def assess_split_leakage(
        self, project_id: UUID, query: SplitLeakageQuery, model: EmbeddingModel | None = None
    ) -> SplitLeakageReport:
        """Pairs of a release's assets in different folds that may be one sample.

        Read-only: runs no model and reassigns, deletes or moves nothing. Folds are the
        release's own assignment, so the scope must be a release published with a split recipe.
        Exact identity and shared sequences are read from the frozen manifest, except that a
        release not cut by a sequence recipe froze no clip positions: those are read from the
        workspace's frame occurrences now, and ``shared_sequence_status`` says so. Near duplicates
        compare the current image vectors of ``model``: each retrieves its
        ``query.candidates`` nearest among the vectors of the other folds from the exact vector
        index, and a pair scoring at least ``query.threshold`` is a finding. Without ``model``,
        with no vector, or with more than ``NEAR_DUPLICATE_MAX_VECTORS`` vectors, no pair is
        judged by its vectors, ``vectors`` is zero and ``near_duplicate_status`` says why
        (``split_leakage``). Only findings holding a kind ``query.evidence`` names are listed.

        Raises:
            ProjectNotFound: no such project in this workspace.
            DatasetNotFound: the scope names a dataset that is not this project's.
            ReleaseNotFound: the scope names a release that is not of this project's dataset.
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            NoSplitRecipe: the scope is a dataset, which has no folds, or a release published
                without a split recipe.
            EmbeddingInvalid: a stored vector an index refuses.
            WorkspaceCorrupt: the manifest or a stored vector's blob is gone or does not match
                its name.
        """
        trunk = ProjectService(self._workspace).get_dataset(project_id)
        scope = query.scope
        refuse_reserved(scope.kind)
        if scope.kind is AnalyticsScopeKind.DATASET:
            if scope.id != trunk.id:
                raise DatasetNotFound(f"no dataset {scope.id} in project {project_id}")
            raise NoSplitRecipe(NO_SPLITS)
        release = self._releases.get(scope.id)
        if release.dataset_id != trunk.id:
            raise ReleaseNotFound(f"no release {scope.id} in project {project_id}")
        manifest = self._releases.manifest(release.id)
        assignment = self._releases.assignment(release.id)
        folds: dict[UUID, SplitFold] = {
            asset_id: fold for fold in FOLD_ORDER for asset_id in getattr(assignment, fold)
        }
        assets = sorted(
            (one for one in manifest.assets if one.asset_id in folds),
            key=lambda one: one.asset_id.int,
        )
        shared = SharedSequenceStatus.MANIFEST
        unplaced = 0
        if manifest.split is None or manifest.split.group_by is not SplitGrouping.SEQUENCE:
            assets, unplaced = self._with_live_clip_frames(project_id, assets)
            shared = (
                SharedSequenceStatus.NOT_DETERMINABLE
                if unplaced
                else SharedSequenceStatus.WORKSPACE
            )
        sequences = sequences_of(assets, manifest.sources)
        pairs = structural_pairs(assets, folds, sequences)
        near = _cross_fold_near(self._workspace, project_id, assets, folds, query, model)
        pairs.update(near.scores)
        findings = assemble_leakage(assets, folds, sequences, pairs, near.score, query.threshold)
        cap = query.limit
        listed = [one for one in findings if set(one.evidence) & set(query.evidence)]

        def total(kind: SplitLeakageEvidence) -> int:
            return sum(kind in one.evidence for one in findings)

        return SplitLeakageReport(
            scope=scope,
            assets=len(assets),
            threshold=query.threshold,
            candidates=query.candidates,
            evidence=query.evidence,
            near_duplicate_status=near.status,
            shared_sequence_status=shared,
            unplaced=unplaced,
            model=model,
            identity=near.identity,
            vectors=near.vectors,
            unembedded=near.unembedded,
            saturated=near.saturated,
            findings=tuple(listed[:cap]),
            findings_total=len(listed),
            exact_identity_total=total(SplitLeakageEvidence.EXACT_IDENTITY),
            shared_sequence_total=total(SplitLeakageEvidence.SHARED_SEQUENCE),
            near_duplicate_total=total(SplitLeakageEvidence.NEAR_DUPLICATE),
            truncated=len(listed) > cap,
        )

    def _with_live_clip_frames(
        self, project_id: UUID, assets: Sequence[ManifestAsset]
    ) -> tuple[list[ManifestAsset], int]:
        """``assets`` with the clip positions the workspace records now, and how many of
        them it could not place."""
        with self._workspace.unit_of_work() as uow:
            positions = clip_frames_of(uow, {project_id})
            held = {one.id: one.source_id for one in uow.assets.list(project_id)}
            videos = {
                one.id for one in uow.sources.list(project_id) if one.kind is SourceKind.VIDEO
            }
        unplaced = sum(
            one.asset_id not in held
            or (held[one.asset_id] in videos and one.asset_id not in positions)
            for one in assets
        )
        placed = [
            one.model_copy(update={"clip_frames": positions.get(one.asset_id, ())})
            for one in assets
        ]
        return placed, unplaced

    def _content(
        self,
        uow: UnitOfWork,
        scope: QualityScope,
        assets: Sequence[ManifestAsset],
        declared: Collection[str],
    ) -> list[QualityIssue]:
        issues: list[QualityIssue] = []
        counts = {one.label_class: one.annotations for one in _class_counts(assets)}
        total = sum(counts.values())
        if assets and total == 0:
            issues.append(_issue(scope, QualityCode.NO_ANNOTATIONS, len(assets)))
        unused = [name for name in declared if name not in counts]
        if assets and total and unused:
            issues.append(_listed(scope, QualityCode.CLASS_WITHOUT_EXAMPLES, unused))

        unlabeled = [one.asset_id for one in assets if not one.annotations]
        if unlabeled:
            reviewed = _reviewed(uow, unlabeled)
            ids = [str(one) for one in unlabeled if one not in reviewed]
            if ids:
                issues.append(_listed(scope, QualityCode.UNLABELED_ASSET, ids))

        sizeless = [str(one.asset_id) for one in assets if _lacks_size(one)]
        if sizeless:
            issues.append(_listed(scope, QualityCode.ASSET_SIZE_MISSING, sizeless))

        repeated = content_groups((one.asset_id, one.content_hash) for one in assets)
        if repeated:
            issues.append(
                _issue(
                    scope,
                    QualityCode.DUPLICATE_CONTENT,
                    sum(len(group) - 1 for group in repeated.values()),
                    evidence=list(repeated),
                )
            )
        return issues


@dataclass(frozen=True, slots=True)
class _Near:
    status: NearDuplicateStatus
    scores: dict[AssetPair, float]
    score: Callable[[UUID, UUID], float | None]
    identity: str | None = None
    vectors: int = 0
    unembedded: int = 0
    saturated: int = 0


def _cross_fold_near(
    workspace: WorkspaceService,
    project_id: UUID,
    assets: Sequence[ManifestAsset],
    folds: dict[UUID, SplitFold],
    query: SplitLeakageQuery,
    model: EmbeddingModel | None,
) -> _Near:
    """The pairs across folds whose current image vectors score at least the threshold.

    An image is named by the lowest asset id holding its bytes, since identical bytes share one
    key, and is in that asset's fold. ``score`` scores any pair whose images both hold a vector.
    No blob is read unless the vectors are compared.
    """
    if model is None:
        return _Near(NearDuplicateStatus.MODEL_ABSENT, {}, lambda *_: None)
    spec = VectorIndexSpec.of(model, EmbeddingSubjectKind.ASSET)
    current = current_embeddings(workspace, project_id, spec, {one.asset_id for one in assets})
    key_of = {one.asset_id: asset_embedding_key(one.content_hash, model) for one in assets}
    owners: dict[str, UUID] = {}
    for asset in assets:
        owners.setdefault(key_of[asset.asset_id], asset.asset_id)
    named = {key: owners[key] for key in current if key in owners}
    unembedded = sum(1 for key in key_of.values() if key not in named)
    if not named or len(named) > NEAR_DUPLICATE_MAX_VECTORS:
        status = (
            NearDuplicateStatus.NO_VECTORS if not named else NearDuplicateStatus.TOO_MANY_VECTORS
        )
        return _Near(status, {}, lambda *_: None, unembedded=unembedded)
    index = index_from(workspace, spec, (current[key] for key in sorted(named)))
    by_key = {entry.key: entry for entry in index.entries()}
    fold_of = {key: folds[owner] for key, owner in named.items()}
    scores: dict[AssetPair, float] = {}
    saturated = 0

    def elsewhere(me: str) -> Callable[[IndexedVector], bool]:
        return lambda other: other.key in fold_of and fold_of[other.key] != fold_of[me]

    for key, entry in by_key.items():
        found = index.query(
            EmbeddingVector(len(entry.values), array("f", entry.values)),
            model,
            query.candidates,
            accept=elsewhere(key),
        )
        near = [hit for hit in found.hits if hit.score >= query.threshold]
        saturated += len(near) == query.candidates < found.considered
        for hit in near:
            scores[oriented(named[key], named[hit.key], folds)] = hit.score

    def score(left: UUID, right: UUID) -> float | None:
        pair = oriented(left, right, folds)
        if pair in scores:
            return scores[pair]
        held = by_key.get(key_of[left]), by_key.get(key_of[right])
        if held[0] is None or held[1] is None:
            return None
        return pair_score(held[0], held[1])

    return _Near(
        NearDuplicateStatus.COMPUTED,
        scores,
        score,
        identity=index.identity,
        vectors=len(by_key),
        unembedded=unembedded,
        saturated=saturated,
    )


def content_groups(assets: Iterable[tuple[UUID, str]]) -> dict[str, list[UUID]]:
    """Every content hash two or more of ``(asset id, content hash)`` share, with their ids."""
    by_hash: dict[str, list[UUID]] = {}
    for asset_id, content_hash in assets:
        by_hash.setdefault(content_hash, []).append(asset_id)
    return {content: ids for content, ids in by_hash.items() if len(ids) > 1}


def _compared(
    evidence: Evidence, entries: Iterable[StoredEmbedding], model: EmbeddingModel, region: bool
) -> tuple[dict[str, NearDuplicateSubject], int]:
    """The current vectors the scope admits, as subjects, and how many scope subjects hold none.

    An image is named by the lowest member id holding its bytes, since identical bytes share
    one key. A region is a 2D label of the trunk; a label of a kind with no region is not a
    subject.
    """
    if region:
        labels = {
            label.source.id
            for member in evidence.members
            for label in member.labels
            if label.source is not None and label.source.geometry.type not in _NO_REGION_GEOMETRIES
        }
        named = {
            entry.key: _subject(entry, entry.asset_id)
            for entry in entries
            if entry.annotation_id in labels
        }
        held = {subject.annotation_id for subject in named.values()}
        return named, len(labels - held)
    owners: dict[str, UUID] = {}
    for member in sorted(evidence.members, key=lambda one: one.asset_id):
        owners.setdefault(asset_embedding_key(member.content_hash, model), member.asset_id)
    named = {
        entry.key: _subject(entry, owners[entry.key]) for entry in entries if entry.key in owners
    }
    return named, sum(
        1
        for member in evidence.members
        if asset_embedding_key(member.content_hash, model) not in named
    )


def _subject(entry: StoredEmbedding, asset_id: UUID) -> NearDuplicateSubject:
    return NearDuplicateSubject(
        key=entry.key,
        asset_id=asset_id,
        annotation_id=entry.annotation_id,
        occurrence_id=entry.occurrence_id,
    )


def _members_now(
    uow: UnitOfWork,
    members: Sequence[Asset],
    model: EmbeddingModel,
    extraction: RegionExtraction,
) -> Iterator[AssetNow]:
    for start in range(0, len(members), _CHUNK):
        chunk = members[start : start + _CHUNK]
        held = uow.embeddings.for_assets([one.id for one in chunk])
        confirmed = _confirmed(uow, [one.id for one in chunk if one.modality == "image"])
        for asset in chunk:
            eligible = asset.id in confirmed
            yield AssetNow(
                asset_id=asset.id,
                asset_key=asset_embedding_key(asset.content_hash, model),
                regions=tuple(
                    RegionNow(
                        annotation_id=annotation.id,
                        occurrence_id=occurrence_id,
                        key=key,
                        eligible=eligible and _has_pixels(asset, annotation, extraction),
                    )
                    for annotation, occurrence_id, key in current_regions(
                        uow, asset, model, extraction
                    )
                ),
                held=tuple(held.get(asset.id, ())),
            )


_Named = tuple[UUID, UUID | None, UUID | None, str]


@dataclass(frozen=True, slots=True)
class _GroupedRead:
    subject_id: str
    current: list[GroupedSubject]
    missing: list[str | None]
    stale: int
    refused: str | None
    population: int
    classes: dict[str, int]
    guaranteed_classes: int | None = None


def _name_of(one: _Named) -> str:
    asset_id, annotation_id, _, key = one
    return f"{asset_id}:{annotation_id or ''}:{key}"


@dataclass(frozen=True, slots=True)
class _Scan:
    current: list[_Named]
    stale: int
    missing: list[_Named]


def _current_vectors(
    uow: UnitOfWork,
    members: Sequence[Asset],
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
) -> tuple[list[_Named], int]:
    """The current vectors of ``kind`` as ``(asset, annotation, occurrence, key)``, and how many
    stored vectors of ``kind`` are stale. Reads descriptors, never a vector."""
    scan = _scan(uow, members, model, kind, extraction)
    return scan.current, scan.stale


def _scan(
    uow: UnitOfWork,
    members: Sequence[Asset],
    model: EmbeddingModel,
    kind: EmbeddingSubjectKind,
    extraction: RegionExtraction,
) -> _Scan:
    """What :func:`_current_vectors` returns, and the subjects (every asset, or every eligible
    region) that hold no current vector of ``kind``."""
    current: list[_Named] = []
    missing: list[_Named] = []
    stale = 0
    if kind is EmbeddingSubjectKind.ASSET:
        for start in range(0, len(members), _CHUNK):
            chunk = members[start : start + _CHUNK]
            held = uow.embeddings.for_assets([one.id for one in chunk])
            for asset in chunk:
                key = asset_embedding_key(asset.content_hash, model)
                has_current = False
                for row in held.get(asset.id, ()):
                    if row.kind is not EmbeddingSubjectKind.ASSET:
                        continue
                    if row.key == key:
                        current.append((asset.id, None, None, key))
                        has_current = True
                    else:
                        stale += 1
                if not has_current:
                    missing.append((asset.id, None, None, key))
        return _Scan(current, stale, missing)
    for member in _members_now(uow, members, model, extraction):
        now = {region.key: region for region in member.regions}
        held_keys: set[str] = set()
        for row in member.held:
            if row.kind is not EmbeddingSubjectKind.REGION:
                continue
            region = now.get(row.key)
            if region is None:
                stale += 1
            else:
                held_keys.add(row.key)
                current.append(
                    (member.asset_id, region.annotation_id, region.occurrence_id, row.key)
                )
        missing.extend(
            (member.asset_id, region.annotation_id, region.occurrence_id, region.key)
            for region in member.regions
            if region.eligible and region.key not in held_keys
        )
    return _Scan(current, stale, missing)


def _classes_of(uow: UnitOfWork, members: Sequence[Asset]) -> dict[UUID, str]:
    """The class of every annotation of the members, by annotation id."""
    return {
        one.id: one.label_class
        for _, held in labels_of(uow, [asset.id for asset in members])
        for one in held
    }


def _lacks_size(asset: ManifestAsset) -> bool:
    return asset.modality == "image" and (asset.width is None or asset.height is None)


def _class_counts(assets: Sequence[ManifestAsset]) -> tuple[ClassCount, ...]:
    annotations: dict[str, int] = {}
    holders: dict[str, set[UUID]] = {}
    for asset in assets:
        for annotation in asset.annotations:
            name = annotation.label_class
            annotations[name] = annotations.get(name, 0) + 1
            holders.setdefault(name, set()).add(asset.asset_id)
    return tuple(
        ClassCount(label_class=name, annotations=count, assets=len(holders[name]))
        for name, count in annotations.items()
    )


def _export_issues(compatibility: ExportCompatibility) -> list[QualityIssue]:
    scope = QualityScope.TARGET
    issues: list[QualityIssue] = []
    for code, rows in (
        (QualityCode.EXPORT_CLASS_DROPPED, compatibility.excluded),
        (QualityCode.EXPORT_CLASS_DEGRADED, compatibility.degraded),
    ):
        if rows:
            issues.append(
                _issue(
                    scope,
                    code,
                    sum(one.annotations for one in rows),
                    evidence=[f"{one.label_class}:{one.geometry.value}" for one in rows],
                    message=" ".join(one.reason or "" for one in rows[:3]).strip() or None,
                    guard="LOSSY_EXPORT_NOT_CONSENTED",
                    consent="allow_lossy",
                )
            )
    if compatibility.dropped_modalities:
        modalities = compatibility.dropped_modalities
        issues.append(
            _issue(
                scope,
                QualityCode.EXPORT_MODALITY_DROPPED,
                sum(one.assets for one in modalities),
                evidence=[one.modality for one in modalities],
                guard="LOSSY_EXPORT_NOT_CONSENTED",
                consent="allow_lossy",
            )
        )
    if compatibility.untagged_assets:
        issues.append(
            _issue(scope, QualityCode.EXPORT_ASSETS_UNTAGGED, compatibility.untagged_assets)
        )
    if compatibility.refusal is not None:
        refused = dict(guard="EXPORT_SOURCE_UNREADABLE", consent=None)
        issues = [one.model_copy(update=refused) if one.enforced else one for one in issues]
        issues.append(
            _issue(
                scope,
                QualityCode.EXPORT_REFUSED,
                1,
                message=compatibility.refusal,
                guard="EXPORT_SOURCE_UNREADABLE",
            )
        )
    return issues


def _emptied(scope: QualityScope, refusal: ReleaseHasDeletedLabels) -> QualityIssue:
    batches: tuple[UnreviewedBatch, ...] = refusal.batches  # type: ignore[assignment]
    ids = sorted({str(asset) for each in batches for asset in each.asset_ids})
    evidence, _ = capped(ids)
    total = refusal.asset_total
    return QualityIssue(
        code=QualityCode.MEMBER_EMPTIED_UNDER_OPEN_WORK,
        severity=_B,
        scope=scope,
        message=(
            f"{total} asset(s) in the dataset had labels when {refusal.batch_total} open "
            f"batch(es) began and have none now"
        ),
        remedy=_TABLE[QualityCode.MEMBER_EMPTIED_UNDER_OPEN_WORK][2],
        count=total,
        evidence=evidence,
        evidence_total=total,
        guard="RELEASE_HAS_DELETED_LABELS",
        consent=None,
    )


def _unreviewed(scope: QualityScope, refusal: ReleaseHasUnreviewedWork) -> QualityIssue:
    batches: tuple[UnreviewedBatch, ...] = refusal.batches  # type: ignore[assignment]
    ids = [str(asset) for each in batches for asset in each.asset_ids]
    evidence, _ = capped(ids)
    total = refusal.asset_total
    return QualityIssue(
        code=QualityCode.UNREVIEWED_WORK,
        severity=_B,
        scope=scope,
        message=(
            f"{total} asset(s) in the dataset have saved work or deleted labels in "
            f"{refusal.batch_total} batch(es) that nobody has reviewed"
        ),
        remedy=_TABLE[QualityCode.UNREVIEWED_WORK][2],
        count=total,
        evidence=evidence,
        evidence_total=total,
        guard="RELEASE_HAS_UNREVIEWED_WORK",
        consent="allow_unreviewed",
    )


_SPLIT_REMEDY: Final = "Publish again with a different split recipe, or accept the cut as it is."
_SPLIT_REMEDIES: Final[dict[str, str]] = {
    "too_few_units": (
        "Add assets or groups so there is a unit per fold, or publish with fewer folds; "
        "no seed or fraction fills every fold as it is."
    ),
    "no_sequences": (
        "Publish with group_by group_label or per asset; nothing in this release sits in a "
        "sequence to cut by."
    ),
    "unsequenced_assets": (
        "Import those frames as a clip or a sequence, or accept that they are cut one by one."
    ),
    "sequence_boundaries": (
        "Expected at block boundaries; publish with a larger block_size to leave fewer."
    ),
    "partial_group_labels": (
        "Import the unlabelled assets with group labels into a fresh project, or accept "
        "that they are cut one by one and may leak with correlated frames."
    ),
}

# code -> (severity, message, remedy)
_TABLE: Final[dict[str, tuple[QualitySeverity, str, str]]] = {
    QualityCode.DATASET_EMPTY: (
        _B,
        "The dataset has no assets, so there is nothing to publish.",
        "Promote a completed batch into the dataset.",
    ),
    QualityCode.SCHEMA_MISSING: (
        _B,
        "The project has no annotation schema to pin a release to.",
        "Publish a schema version for the project.",
    ),
    QualityCode.ANNOTATION_SCHEMA_VIOLATION: (
        _B,
        "Annotations in the dataset are rejected by the active schema.",
        "Correct or remove those classes' annotations, or publish a schema that describes them.",
    ),
    QualityCode.UNREVIEWED_WORK: (
        _B,
        "Batches hold unreviewed work on assets the dataset contains.",
        "Complete or correct the open batches. Settle an asset emptied in a batch that then "
        "skipped it or was deleted as annotated in a new correction, or re-label or remove it; "
        "allow_unreviewed snapshots the work as it stands.",
    ),
    QualityCode.MEMBER_EMPTIED_UNDER_OPEN_WORK: (
        _B,
        "Members had labels when an open batch began and have none now, so a release would "
        "ship them as reviewed negatives.",
        "Mark the assets annotated and finish the batch to confirm the deletion, label them "
        "again, or remove them from the dataset; allow_unreviewed does not lift this.",
    ),
    QualityCode.CALIBRATION_MISSING: (
        _B,
        "Assets carrying 3D labels have no calibration.",
        "Add a calibration to the asset or its source.",
    ),
    QualityCode.CALIBRATION_RESOLUTION_MISMATCH: (
        _B,
        "Assets carrying 3D labels have a calibration measured at another size.",
        "Replace the calibration with one measured at the asset's size.",
    ),
    QualityCode.MEDIA_MISSING: (
        _B,
        "The media of some assets is not in the workspace.",
        "Restore the blobs from a backup or re-ingest the source.",
    ),
    QualityCode.MEDIA_CORRUPT: (
        _B,
        "The media of some assets no longer matches its content hash.",
        "Restore the blobs from a backup; a release cannot be repaired in place.",
    ),
    QualityCode.MANIFEST_ALTERED: (
        _B,
        "The release's manifest is missing or no longer matches its hash.",
        "Restore the workspace from a backup, or publish a new release.",
    ),
    QualityCode.RELEASE_CACHE_MISMATCH: (
        _W,
        "The release row disagrees with the manifest it names.",
        "Report this as a defect in the build that wrote the release.",
    ),
    QualityCode.UNLABELED_ASSET: (
        _W,
        "Assets have no annotations and no batch records them as reviewed empty.",
        "Review them: confirm an empty frame in a batch, or label them.",
    ),
    QualityCode.NO_ANNOTATIONS: (
        _W,
        "No asset carries any annotation.",
        "Label the assets before publishing.",
    ),
    QualityCode.CLASS_WITHOUT_EXAMPLES: (
        _W,
        "Schema classes have no annotations.",
        "Label examples of the listed classes, or remove them from the schema.",
    ),
    QualityCode.DUPLICATE_CONTENT: (
        _W,
        "Several assets hold identical bytes.",
        "Remove the extra copies from the dataset; a split keeps them in one fold.",
    ),
    QualityCode.ASSET_SIZE_MISSING: (
        _W,
        "Image assets have no recorded width or height.",
        "Re-ingest the images so their size is recorded.",
    ),
    QualityCode.EXPORT_CLASS_DROPPED: (
        _W,
        "Annotations of some classes are absent from this export.",
        "Choose a format or target that writes these geometries, or export with allow_lossy.",
    ),
    QualityCode.EXPORT_CLASS_DEGRADED: (
        _W,
        "Annotations of some classes are written in a reduced form.",
        "Choose a format that writes these geometries, or export with allow_lossy.",
    ),
    QualityCode.EXPORT_MODALITY_DROPPED: (
        _W,
        "Assets of some modalities are absent from this export.",
        "Choose a format that writes these modalities.",
    ),
    QualityCode.EXPORT_ASSETS_UNTAGGED: (
        _W,
        "Assets without a classification tag arrive without a class in this format.",
        "Tag the assets before publishing, or choose a format that does not need a tag.",
    ),
    QualityCode.EXPORT_REFUSED: (
        _B,
        "This export is refused.",
        "Fix what the message names and publish again, or choose another format or target.",
    ),
    QualityCode.SPLIT_NOT_DEFINED: (
        _I,
        "The release was published without a split recipe.",
        "Publish with a split recipe if a trainer needs folds.",
    ),
}


def _issue(
    scope: QualityScope,
    code: str,
    count: int,
    *,
    evidence: list[str] | None = None,
    message: str | None = None,
    remedy: str | None = None,
    severity: QualitySeverity | None = None,
    guard: str | None = None,
    consent: str | None = None,
) -> QualityIssue:
    default = _TABLE.get(code)
    shown, total = capped(evidence or [])
    return QualityIssue(
        code=code,
        severity=severity or (default[0] if default else _W),
        scope=scope,
        message=message or (default[1] if default else code),
        remedy=remedy or (default[2] if default else ""),
        count=count,
        evidence=shown,
        evidence_total=total,
        guard=guard,
        consent=consent,
    )


def _listed(
    scope: QualityScope, code: str, ids: list[str], *, guard: str | None = None
) -> QualityIssue:
    return _issue(scope, code, len(set(ids)), evidence=ids, guard=guard)


def _prediction_units(
    uow: UnitOfWork,
    dataset_id: UUID,
    unit_ids: Collection[UUID],
    members: Collection[UUID],
) -> dict[UUID, UUID]:
    """Each named unit's asset; a unit is a member's asset or a frame occurrence of one."""
    units: dict[UUID, UUID] = {}
    for unit_id in sorted(unit_ids):
        if unit_id in members:
            units[unit_id] = unit_id
            continue
        occurrence = uow.frame_occurrences.get(unit_id)
        if occurrence is None or occurrence.asset_id not in members:
            raise AssetNotInDataset(
                f"dataset {dataset_id} holds no asset or frame occurrence {unit_id}"
            )
        units[unit_id] = occurrence.asset_id
    return units


def _missing_report(
    subject_id: str,
    given: MissingEvidence,
    units: Mapping[UUID, UUID],
    stored: Mapping[UUID, list[Annotation]],
    reviews: Mapping[UUID, AssetReview],
    frames: Mapping[UUID, tuple[int, int]],
    limits: MissingThresholds,
) -> MissingAnnotationReport:
    """The missing-annotation report of ``given`` over assets already read and judged."""

    def regions(of: Sequence[MissingRegion]) -> dict[UUID, list[MissingRegion]]:
        found: dict[UUID, list[MissingRegion]] = {}
        for one in of:
            found.setdefault(units[one.unit_id], []).append(one)
        return found

    negatives, ignored = regions(given.negatives), regions(given.ignored)
    grouped: dict[tuple[str, UUID], list[SuspectPrediction]] = {}
    for one in given.predictions:
        grouped.setdefault((one.model, one.unit_id), []).append(one)
    outcomes: list[UnitSuggestions] = []
    for (model, unit_id), batch in sorted(grouped.items()):
        asset_id = units[unit_id]
        outcomes.append(
            unit_suggestions(
                model=model,
                unit_id=unit_id,
                asset_id=asset_id,
                review=reviews[asset_id],
                frame=frames.get(asset_id),
                labels=stored[asset_id],
                predictions=sorted(batch, key=lambda one: one.id),
                negatives=negatives.get(asset_id, []),
                ignored=ignored.get(asset_id, []),
                thresholds=limits,
            )
        )
    return assemble_missing(
        subject_id=subject_id,
        reviews=list(reviews.values()),
        models=[one.model for one in given.predictions],
        predictions=len(given.predictions),
        negatives=len(given.negatives),
        ignored_regions=len(given.ignored),
        thresholds=limits,
        units=outcomes,
    )


def _sequences(uow: UnitOfWork, units: dict[UUID, UUID]) -> dict[UUID, UUID | None]:
    """The source each unit sits in: an occurrence's own, an asset's first, or none."""
    found: dict[UUID, UUID | None] = {}
    for unit_id, asset_id in units.items():
        if unit_id != asset_id:
            occurrence = uow.frame_occurrences.get(unit_id)
            found[unit_id] = None if occurrence is None else occurrence.source_id
            continue
        first = next(iter(uow.occurrences_of(asset_id)), None)
        found[unit_id] = None if first is None else first.source_id
    return found


def _reviewed_labels(
    uow: UnitOfWork, asset_ids: Sequence[UUID]
) -> tuple[dict[UUID, list[Annotation]], int]:
    """Each member's labels a person judged, and how many trunk labels nobody did."""
    jobs: dict[UUID, AnnotationJob | None] = {}
    reviewed: dict[UUID, list[Annotation]] = {}
    unreviewed = 0
    for asset_id in asset_ids:
        kept: list[Annotation] = []
        for label in uow.annotations.list(asset_id):
            if not _judged(uow, label, asset_id, jobs):
                unreviewed += 1
                continue
            kept.append(label)
        reviewed[asset_id] = kept
    return reviewed, unreviewed


def _asset_reviews(
    uow: UnitOfWork, asset_ids: Sequence[UUID]
) -> tuple[dict[UUID, list[Annotation]], dict[UUID, AssetReview]]:
    """Each member's stored labels, and how far a person judged it."""
    jobs: dict[UUID, AnnotationJob | None] = {}
    stored = {asset_id: list(uow.annotations.list(asset_id)) for asset_id in asset_ids}
    settled = _reviewed(uow, [asset_id for asset_id, labels in stored.items() if not labels])
    reviews = {
        asset_id: asset_review(
            [_judged(uow, label, asset_id, jobs) for label in labels], asset_id in settled
        )
        for asset_id, labels in stored.items()
    }
    return stored, reviews
