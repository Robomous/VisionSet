# usage: from visionset.kernel.services.preview_scope_service import PreviewScopeService

"""What an ingest attempt, a batch, a proposed split or an export holds, and its exact members.

Each is its own population, reported under its own kind and its own revision, never as a dataset
or a release. :meth:`PreviewScopeService.open` counts every unit and mints a token;
:meth:`PreviewScopeService.members` answers the token's request again and pages one unit, or
refuses once anything it was read from moved. Neither writes: no row, no blob, no file, no job.

The kernel may not scan entry points, so whoever composes this passes the installed exporters and
pre-processing drivers, as :class:`ReleaseService` is passed them per call.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_TOKEN_LENGTH,
    DEFAULT_EXPORT_BUDGET,
    KEYFRAME_WITHHOLDINGS,
    PROMOTABLE_PROGRESS,
    SPLIT_ASSIGNMENT_VERSION,
    AnnotationMember,
    AssetMember,
    AssetProgress,
    BatchScopeRequest,
    BatchState,
    DerivedSampleMember,
    ExportBudget,
    ExportScopeRequest,
    ExportTarget,
    FileEntryMember,
    IngestScopeRequest,
    IngestState,
    OccurrenceMember,
    OccurrenceRef,
    PreviewMember,
    PreviewMemberPage,
    PreviewScope,
    PreviewScopeKind,
    PreviewScopeRequest,
    PreviewTokenPayload,
    PreviewUnit,
    PreviewUnitCount,
    SplitAssignment,
    SplitFold,
    SplitScopeRequest,
    annotation_revision,
    assign_split,
    canonical_bytes,
    preview_token,
    read_preview_token,
)
from visionset.kernel.errors import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    BatchNotFound,
    CalibrationMissing,
    CalibrationResolutionMismatch,
    DatasetNotFound,
    EmptyRelease,
    ExportFormatNotFound,
    ExportTargetNotFound,
    IngestJobNotFound,
    ReleaseContentWouldViolateSchema,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    ReleaseNotFound,
    SchemaNotFound,
    SequenceSplitRefused,
    UnserializableManifest,
    WorkspaceCorrupt,
)
from visionset.kernel.ports import Exporter, PreprocessingDriver
from visionset.kernel.services._label_blocks import labels_of
from visionset.kernel.services._scope_evidence import Window, placed_occurrences
from visionset.kernel.services.batch_service import BatchService, jobs_of
from visionset.kernel.services.dataset_service import DatasetService
from visionset.kernel.services.ingest_service import IngestService
from visionset.kernel.services.release_service import (
    ReleaseService,
    planned_export,
    prepared_manifest,
)
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.workspace_service import WorkspaceService

#: Part of every revision. Raise it when equal evidence would be counted or paged differently.
_DERIVATION_VERSION: Final = 1

_ONLY_INGEST: Final = "only an ingest attempt reads file entries"
_ONLY_EXPORT: Final = "only an export derives samples"
_NOT_LISTED: Final = "the attempt has not listed its source yet"
_INGEST_NAMES_NO_ASSET: Final = (
    "a preview does not list what an ingest read; the attempt's own profile and inputs do, "
    "and its batch can hold assets the attempt did not read"
)
_UPPER_BOUND: Final = (
    "the images handed to the format, which may still leave one out or refuse while writing; "
    "their exported hashes are not known before they are written"
)
_NEEDS_CONSENT: Final = (
    "the format cannot carry everything this release holds, so the export is refused until that "
    "loss is consented to"
)

#: What a proposed split refuses when the dataset can no longer be published.
_NO_LONGER_PUBLISHABLE: Final = (
    CalibrationMissing,
    CalibrationResolutionMismatch,
    EmptyRelease,
    ReleaseContentWouldViolateSchema,
    ReleaseHasDeletedLabels,
    ReleaseHasUnreviewedWork,
    SchemaNotFound,
    SequenceSplitRefused,
    UnserializableManifest,
)


@dataclass(frozen=True)
class _Unavailable:
    reason: str


@dataclass(frozen=True)
class _Listed:
    members: Sequence[PreviewMember]
    unlisted: int = 0
    reason: str | None = None


@dataclass(frozen=True)
class _Evidence:
    revision: str
    schema_version: int | None
    units: Mapping[PreviewUnit, _Listed | _Unavailable]
    notes: tuple[str, ...] = ()


class PreviewScopeService:
    """Open a population that is neither a dataset nor a release, and page its exact members."""

    def __init__(
        self,
        workspace: WorkspaceService,
        *,
        exporters: Mapping[str, Exporter] | None = None,
        drivers: Mapping[str, PreprocessingDriver] | None = None,
        export_budget: ExportBudget = DEFAULT_EXPORT_BUDGET,
    ) -> None:
        self._workspace = workspace
        self._exporters = {} if exporters is None else dict(exporters)
        self._drivers = {} if drivers is None else dict(drivers)
        self._export_budget = export_budget
        self._batches = BatchService(workspace)
        self._datasets = DatasetService(workspace)
        self._ingests = IngestService(workspace)
        self._releases = ReleaseService(workspace)
        self._schemas = SchemaService(workspace)

    def open(self, project_id: UUID, request: PreviewScopeRequest) -> PreviewScope:
        """Every unit of ``request``'s population as it stands, and a token naming its members.

        A unit this kind cannot answer is unavailable with a reason, never zero. An export the
        release, format or recipe refuses is answered with every unit unavailable for that
        refusal; one that only needs consent to a loss is answered, with a note saying so. A
        split is refused exactly as :meth:`ReleaseService.publish` would refuse it.

        Raises:
            IngestJobNotFound, BatchNotFound, DatasetNotFound, ReleaseNotFound: the request names
                nothing of this project.
            ExportFormatNotFound: no exporter was given under that format name.
            ExportTargetNotFound: the exporter declares no target of that name.
            InvalidClassSelection: the selection cannot be applied to the release's classes.
            SchemaNotFound, EmptyRelease, ReleaseHasUnreviewedWork, ReleaseHasDeletedLabels,
            ReleaseContentWouldViolateSchema, SequenceSplitRefused, CalibrationMissing,
            CalibrationResolutionMismatch, UnserializableManifest: a split, as
                :meth:`ReleaseService.publish`.
            WorkspaceCorrupt: the stored evidence is unreadable.
        """
        found = self._read(project_id, request)
        token: str | None = preview_token(
            PreviewTokenPayload(revision=found.revision, request=request)
        )
        reason = None
        if token is not None and len(token) > ANALYTICS_MAX_TOKEN_LENGTH:
            token = None
            reason = (
                f"the request is too large for a token of {ANALYTICS_MAX_TOKEN_LENGTH} "
                "characters, so its members cannot be paged; shorten the class selection or the "
                "recipe"
            )
        return PreviewScope(
            request=request,
            project_id=project_id,
            evidence_revision=found.revision,
            computed_at=datetime.now(UTC),
            schema_version=found.schema_version,
            units=tuple(_counted(unit, found.units[unit]) for unit in PreviewUnit),
            notes=found.notes,
            token=token,
            token_reason=reason,
        )

    def members(
        self,
        project_id: UUID,
        token: str,
        unit: PreviewUnit,
        *,
        limit: int = ANALYTICS_DEFAULT_LIMIT,
        offset: int = 0,
    ) -> PreviewMemberPage:
        """One page of a unit's exact members, answered from the workspace as it stands.

        The token grants nothing: it is resolved as :meth:`open` resolves its request, in the
        project named here. Members keep the scope's own order: a batch's, or a manifest's, then
        annotations by id, occurrences by source and position, and variants ascending.

        Raises:
            AnalyticsTokenInvalid: the token is malformed, too long, altered, or not a preview's.
            AnalyticsSelectionStale: what the preview read, or what it was judged by, moved.
            AnalyticsScopeUnsupported: the unit is unavailable in this scope.
            IngestJobNotFound, BatchNotFound, DatasetNotFound, ReleaseNotFound,
            ExportFormatNotFound, ExportTargetNotFound, InvalidClassSelection, WorkspaceCorrupt:
                as :meth:`open`.
        """
        window = Window(limit=limit, offset=offset)
        unit = PreviewUnit(unit)
        payload = read_preview_token(token)
        if payload is None:
            raise AnalyticsTokenInvalid("the preview token is malformed or was altered")
        kind = payload.request.kind
        try:
            found = self._read(project_id, payload.request)
        except _NO_LONGER_PUBLISHABLE as refused:
            raise AnalyticsSelectionStale(
                f"the {kind} changed since this preview was made and is refused now: {refused}"
            ) from refused
        if found.revision != payload.revision:
            raise AnalyticsSelectionStale(
                f"the {kind}'s evidence changed since this preview was made; preview it again"
            )
        listed = found.units[unit]
        if isinstance(listed, _Unavailable):
            raise AnalyticsScopeUnsupported(
                f"the {kind} preview cannot list {unit} members: {listed.reason}"
            )
        return PreviewMemberPage(
            unit=unit,
            items=tuple(listed.members[window.offset : window.offset + window.limit]),
            total=len(listed.members),
        )

    def _read(self, project_id: UUID, request: PreviewScopeRequest) -> _Evidence:
        if isinstance(request, IngestScopeRequest):
            return self._ingest(project_id, request)
        if isinstance(request, BatchScopeRequest):
            return self._batch(project_id, request)
        if isinstance(request, SplitScopeRequest):
            return self._split(project_id, request)
        return self._export(project_id, request)

    def _ingest(self, project_id: UUID, request: IngestScopeRequest) -> _Evidence:
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            job = self._ingests.require_job(uow, request.job_id)
            source = uow.sources.get(job.source_id)
        if source is None or source.project_id != project_id:
            raise IngestJobNotFound(f"no ingest job {request.job_id} in project {project_id}")
        entries: _Listed | _Unavailable = _Unavailable(_NOT_LISTED)
        if job.total is not None:
            unreached = max(job.total - job.processed, 0)
            whole = max(job.processed - len(job.failures), 0)
            entries = _Listed(
                tuple(
                    FileEntryMember(position=at, name=one.name, kind=one.kind, reason=one.reason)
                    for at, one in enumerate(job.failures)
                ),
                unlisted=whole + unreached,
                reason=(
                    f"the attempt names only the entries it could not read; {whole} it read "
                    f"whole and {unreached} it has not reached are not named"
                    if whole or unreached
                    else None
                ),
            )
        revision = _revision(
            PreviewScopeKind.INGEST,
            {
                "job": str(job.id),
                "state": job.state,
                "error": job.error,
                "source": [str(source.id), source.kind],
                "batch": None if job.batch_id is None else str(job.batch_id),
                "progress": [job.processed, job.total],
                "failures": [one.model_dump(mode="json") for one in job.failures],
            },
        )
        no_asset = _Unavailable(_INGEST_NAMES_NO_ASSET)
        return _Evidence(
            revision,
            None,
            {
                PreviewUnit.FILE_ENTRY: entries,
                PreviewUnit.ASSET: no_asset,
                PreviewUnit.OCCURRENCE: no_asset,
                PreviewUnit.ANNOTATION: no_asset,
                PreviewUnit.DERIVED_SAMPLE: _Unavailable(_ONLY_EXPORT),
            },
            notes=()
            if job.state is IngestState.COMPLETED
            else (f"the attempt is {job.state}, so its report is not final",),
        )

    def _batch(self, project_id: UUID, request: BatchScopeRequest) -> _Evidence:
        members: list[PreviewMember] = []
        labels: list[PreviewMember] = []
        lines: list[Any] = []
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            batch = self._batches.require_batch(uow, request.batch_id)
            if batch.project_id != project_id:
                raise BatchNotFound(f"no batch {batch.id} in project {project_id}")
            pinned = next(
                (
                    one
                    for one in uow.schemas.list(project_id)
                    if batch.schema_version is not None and one.version == batch.schema_version
                ),
                None,
            )
            if pinned is None and batch.schema_version is not None:
                raise WorkspaceCorrupt(
                    f"batch {batch.id} pins schema version {batch.schema_version}, which does "
                    "not exist"
                )
            held = {
                asset_id: (job.id, progress)
                for job in jobs_of(uow, batch)
                for asset_id, progress in job.progress.items()
            }
            assets = uow.assets.get_many(batch.asset_ids)
            for asset_id, found in labels_of(uow, batch.asset_ids):
                asset = assets.get(asset_id)
                if asset is None:
                    raise WorkspaceCorrupt(f"batch {batch.id} holds asset {asset_id}, not stored")
                job_id, progress = held.get(asset_id, (None, None))
                members.append(_batch_asset(asset_id, progress))
                stored = sorted(found, key=lambda one: str(one.id))
                labels += [
                    AnnotationMember(
                        annotation_id=one.id, asset_id=asset_id, label_class=one.label_class
                    )
                    for one in stored
                ]
                lines.append(
                    [
                        str(asset_id),
                        [asset.content_hash, asset.width, asset.height, asset.modality],
                        [None if job_id is None else str(job_id), progress],
                        [
                            [str(one.id), annotation_revision(one), one.provenance, one.confidence]
                            for one in stored
                        ],
                    ]
                )
            placed = placed_occurrences(uow, project_id, set(batch.asset_ids))
        revision = _revision(
            PreviewScopeKind.BATCH,
            {
                "batch": str(batch.id),
                "state": batch.state,
                "schema": None
                if pinned is None
                else [pinned.version, [one.model_dump(mode="json") for one in pinned.classes]],
                "members": lines,
                "occurrences": _occurrence_lines(placed),
            },
        )
        notes = ["labels are every label on the batch's assets, whichever batch wrote them"]
        if batch.state is BatchState.DRAFT:
            notes.append("the batch is a draft, so it pins no schema version and has no jobs")
        return _Evidence(
            revision,
            batch.schema_version,
            {
                PreviewUnit.FILE_ENTRY: _Unavailable(_ONLY_INGEST),
                PreviewUnit.ASSET: _Listed(members),
                PreviewUnit.OCCURRENCE: _Listed(_occurrences(placed, {})),
                PreviewUnit.ANNOTATION: _Listed(labels),
                PreviewUnit.DERIVED_SAMPLE: _Unavailable(_ONLY_EXPORT),
            },
            notes=tuple(notes),
        )

    def _split(self, project_id: UUID, request: SplitScopeRequest) -> _Evidence:
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, request.dataset_id)
            if dataset.project_id != project_id:
                raise DatasetNotFound(f"no dataset {dataset.id} in project {project_id}")
            manifest, consent = prepared_manifest(
                uow,
                self._schemas,
                dataset,
                request.recipe,
                allow_unreviewed=request.allow_unreviewed,
            )
            placed = placed_occurrences(
                uow, project_id, {asset.asset_id for asset in manifest.assets}
            )
        folds = _folds(assign_split(request.recipe, manifest.assets, manifest.sources))
        revision = _revision(
            PreviewScopeKind.SPLIT,
            {
                "dataset": str(dataset.id),
                "allow_unreviewed": request.allow_unreviewed,
                "assignment": SPLIT_ASSIGNMENT_VERSION,
                "manifest": hashlib.sha256(canonical_bytes(manifest)).hexdigest(),
                "occurrences": _occurrence_lines(placed),
            },
        )
        return _Evidence(
            revision,
            manifest.schema_version,
            {
                PreviewUnit.FILE_ENTRY: _Unavailable(_ONLY_INGEST),
                PreviewUnit.ASSET: _Listed(
                    [
                        AssetMember(asset_id=one.asset_id, fold=folds.get(one.asset_id))
                        for one in manifest.assets
                    ]
                ),
                PreviewUnit.OCCURRENCE: _Listed(_occurrences(placed, folds)),
                PreviewUnit.ANNOTATION: _Listed(
                    [
                        AnnotationMember(
                            annotation_id=one.id,
                            asset_id=asset.asset_id,
                            label_class=one.label_class,
                            fold=folds.get(asset.asset_id),
                        )
                        for asset in manifest.assets
                        for one in asset.annotations
                    ]
                ),
                PreviewUnit.DERIVED_SAMPLE: _Unavailable(_ONLY_EXPORT),
            },
            notes=()
            if consent is None
            else (f"{len(consent.asset_ids)} asset(s) hold unreviewed work, consented to",),
        )

    def _export(self, project_id: UUID, request: ExportScopeRequest) -> _Evidence:
        release = self._releases.get(request.release_id)
        if self._datasets.get(release.dataset_id).project_id != project_id:
            raise ReleaseNotFound(f"no release {release.id} in project {project_id}")
        exporter, target = self._addressed(request)
        plan = planned_export(
            release,
            self._releases.manifest(release.id),
            exporter,
            target=target,
            recipe=request.recipe,
            drivers=self._drivers,
            class_selection=request.class_selection,
            budget=self._export_budget,
            blobs=self._workspace.blob_store,
        )
        folds = {} if plan.assignment is None else _folds(plan.assignment)
        placed: list[OccurrenceRef] = []
        if plan.refusal is None:
            with self._workspace.unit_of_work() as uow:
                uow.read_snapshot()
                placed = placed_occurrences(
                    uow, project_id, {asset.asset_id for asset in plan.manifest.assets}
                )
        labels = [
            AnnotationMember(
                annotation_id=one.id,
                asset_id=asset.asset_id,
                label_class=one.label_class,
                fold=folds.get(asset.asset_id),
            )
            for asset in plan.manifest.assets
            for one in asset.annotations
            if one.id in plan.written
        ]
        revision = _revision(
            PreviewScopeKind.EXPORT,
            {
                "identity": plan.identity,
                "refusal": plan.refusal,
                "files": [[key, str(asset_id)] for key, asset_id, _, _ in plan.files],
                "folds": sorted([str(asset_id), fold] for asset_id, fold in folds.items()),
                "labels": [str(one.annotation_id) for one in labels],
                "assets": [str(asset.asset_id) for asset in plan.manifest.assets],
                "occurrences": _occurrence_lines(placed),
            },
        )
        units: dict[PreviewUnit, _Listed | _Unavailable] = {
            PreviewUnit.FILE_ENTRY: _Unavailable(_ONLY_INGEST)
        }
        if plan.refusal is not None:
            refused = _Unavailable(plan.refusal)
            units |= {unit: refused for unit in PreviewUnit if unit not in units}
        else:
            units |= {
                PreviewUnit.ASSET: _Listed(
                    [
                        AssetMember(asset_id=one.asset_id, fold=folds.get(one.asset_id))
                        for one in plan.manifest.assets
                    ]
                ),
                PreviewUnit.OCCURRENCE: _Listed(_occurrences(placed, folds)),
                PreviewUnit.ANNOTATION: _Listed(labels),
                PreviewUnit.DERIVED_SAMPLE: _Listed(
                    [
                        DerivedSampleMember(
                            asset_id=asset_id,
                            source_content_hash=content_hash,
                            variant=variant,
                            fold=folds.get(asset_id),
                        )
                        for _, asset_id, content_hash, variant in plan.files
                    ],
                    reason=_UPPER_BOUND,
                ),
            }
        notes = (_NEEDS_CONSENT,) if plan.consent_required else ()
        return _Evidence(revision, release.schema_version, units, notes=notes)

    def _addressed(self, request: ExportScopeRequest) -> tuple[Exporter, ExportTarget | None]:
        exporter = self._exporters.get(request.format_name)
        if exporter is None:
            known = ", ".join(sorted(self._exporters)) or "none"
            raise ExportFormatNotFound(
                f"no exporter for format {request.format_name!r} was given; given: {known}"
            )
        if request.target is None:
            return exporter, None
        for target in exporter.targets:
            if target.name == request.target:
                return exporter, target
        declared = tuple(sorted(one.name for one in exporter.targets))
        raise ExportTargetNotFound(
            f"format {request.format_name!r} declares no target {request.target!r}; it declares: "
            f"{', '.join(declared)}",
            installed=declared,
        )


def _counted(unit: PreviewUnit, found: _Listed | _Unavailable) -> PreviewUnitCount:
    if isinstance(found, _Unavailable):
        return PreviewUnitCount(unit=unit, reason=found.reason)
    return PreviewUnitCount(
        unit=unit, count=len(found.members), unlisted=found.unlisted, reason=found.reason
    )


def _batch_asset(asset_id: UUID, progress: AssetProgress | None) -> AssetMember:
    if progress is None:
        return AssetMember(asset_id=asset_id)
    return AssetMember(
        asset_id=asset_id,
        progress=progress,
        reviewed=progress not in KEYFRAME_WITHHOLDINGS,
        promotable=progress in PROMOTABLE_PROGRESS,
    )


def _folds(assignment: SplitAssignment) -> dict[UUID, SplitFold]:
    return {
        **dict.fromkeys(assignment.train, "train"),
        **dict.fromkeys(assignment.val, "val"),
        **dict.fromkeys(assignment.test, "test"),
    }


def _occurrences(
    placed: Iterable[OccurrenceRef], folds: Mapping[UUID, SplitFold]
) -> list[OccurrenceMember]:
    return [
        OccurrenceMember(
            occurrence_id=one.occurrence_id,
            asset_id=one.asset_id,
            source_id=one.source_id,
            position=one.position,
            fold=folds.get(one.asset_id),
        )
        for one in placed
        if one.occurrence_id is not None and one.source_id is not None and one.position is not None
    ]


def _occurrence_lines(placed: Iterable[OccurrenceRef]) -> list[list[str | int | None]]:
    return [
        [str(one.occurrence_id), str(one.asset_id), str(one.source_id), one.position]
        for one in placed
    ]


def _revision(kind: PreviewScopeKind, document: dict[str, Any]) -> str:
    whole = {"scope": kind, "derivation": _DERIVATION_VERSION, **document}
    return hashlib.sha256(
        json.dumps(whole, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
