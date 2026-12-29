"""The members and labels of a dataset's trunk or a release, and the cursors read over them.

Shared by ``AnalyticsService`` and ``VectorIndexService.search``, so a class or split filter
narrows both the same way and a cursor goes stale on the same evidence revision. A dataset is
read through ``assets_of`` and the annotation port exactly as ``DatasetService.stats`` walks
it, and a release through ``ReleaseService.manifest`` and ``assignment``, so a release's frozen
document is read and never written.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import islice
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    ANALYTICS_MAX_LIMIT,
    KEYFRAME_WITHHOLDINGS,
    PROMOTABLE_PROGRESS,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    Annotation,
    AnnotationJob,
    AssetProgress,
    AssetReview,
    Geometry,
    OccurrenceRef,
    annotation_revision,
    decode_token,
    encode_token,
)
from visionset.kernel.errors import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    DatasetNotFound,
    NoSplitRecipe,
    ReleaseNotFound,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.release_service import ReleaseService
from visionset.kernel.services.workspace_service import WorkspaceService

NO_SPLITS: Final = "the scope has no split folds; query a release published with a split recipe"

#: What the dataset's digest is composed of. Raise it whenever the same rows would digest to
#: another revision, so that nothing found through a mark names the older one.
EVIDENCE_VERSION: Final = 1

_NO_BATCH: Final = UUID(int=0)
_CHUNK: Final = 500

_Line = tuple[str, str, str, float | None, bool | None]


@dataclass(frozen=True)
class Label:
    label_class: str
    geometry_kind: str
    geometry: Geometry
    provenance: str
    confidence: float | None
    #: Whether a person judged it; ``None`` over a release, which does not record it.
    reviewed: bool | None = None
    #: The live label, over a dataset only.
    source: Annotation | None = None


@dataclass(frozen=True)
class Member:
    asset_id: UUID
    labels: tuple[Label, ...]
    fold: str | None
    width: int | None
    height: int | None
    content_hash: str
    modality: str
    #: How far a person judged the asset; ``None`` over a release, which does not record it.
    review: AssetReview | None = None


@dataclass(frozen=True)
class Evidence:
    revision: str
    members: tuple[Member, ...]
    has_folds: bool
    project_id: UUID
    #: A release's frozen schema; ``None`` for a trunk, whose schema is read when compared.
    schema_version: int | None = None
    classes: tuple[str, ...] = ()
    #: Every member of the scope, once ``members`` holds only some of them.
    everyone: tuple[Member, ...] | None = None
    #: ``UnitOfWork.evidence_mark`` as of this read; ``None`` for a release, which never changes.
    mark: str | None = None


class Window(BaseModel):
    """One page of a selection's or a preview's members."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    limit: int = Field(ge=1, le=ANALYTICS_MAX_LIMIT)
    offset: int = Field(ge=0)


Reads = dict[AnalyticsScopeRef, Evidence]


class ScopeEvidence:
    """Read the evidence of one scope of a workspace."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._datasets = DatasetService(workspace)
        self._releases = ReleaseService(workspace)

    def of(self, scope: AnalyticsScopeRef) -> Evidence:
        """The members, labels and evidence revision of ``scope``.

        Raises:
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            WorkspaceCorrupt: a member names a missing asset, or a manifest is unreadable.
        """
        if scope.kind is AnalyticsScopeKind.DATASET:
            return self._dataset(scope.id)
        return self._release(scope.id)

    def read(self, scope: AnalyticsScopeRef, reads: Reads) -> Evidence:
        """One evidence read per scope per call, so every token in it sees the same revision."""
        found = reads.get(scope)
        if found is None:
            found = reads[scope] = self.of(scope)
        return found

    def _dataset(self, dataset_id: UUID) -> Evidence:
        members: list[Member] = []
        lines: list[tuple[str, str, list[int | str | None], list[_Line], list[str]]] = []
        jobs: dict[UUID, AnnotationJob | None] = {}
        with self._workspace.unit_of_work() as uow:
            uow.read_snapshot()
            dataset = self._datasets.require_dataset(uow, dataset_id)
            mark = uow.evidence_mark(dataset.id)
            assets = assets_of(uow, dataset)
            asset_ids = [asset.id for asset in assets]
            occurrences = occurrences_by_asset(uow, asset_ids)
            stored = uow.annotations.list_many(asset_ids)
            settled = _reviewed(uow, [one for one in asset_ids if one not in stored])
            for asset in assets:
                found = stored.get(asset.id, [])
                labels = tuple(
                    Label(
                        a.label_class,
                        str(a.geometry.type),
                        a.geometry,
                        a.provenance,
                        a.confidence,
                        reviewed=_judged(uow, a, asset.id, jobs),
                        source=a,
                    )
                    for a in found
                )
                review = asset_review(
                    [bool(label.reviewed) for label in labels], asset.id in settled
                )
                members.append(
                    Member(
                        asset_id=asset.id,
                        labels=labels,
                        fold=None,
                        width=asset.width,
                        height=asset.height,
                        content_hash=asset.content_hash,
                        modality=asset.modality,
                        review=review,
                    )
                )
                lines.append(
                    (
                        str(asset.id),
                        asset.content_hash,
                        [asset.width, asset.height, asset.modality, review.value],
                        sorted(
                            (
                                (str(one.id), annotation_revision(one))
                                + (one.provenance, one.confidence, label.reviewed)
                                for one, label in zip(found, labels, strict=True)
                            ),
                            key=lambda line: line[0],
                        ),
                        sorted(map(str, occurrences.get(asset.id, []))),
                    )
                )
        document = {"dataset": str(dataset.id), "members": sorted(lines, key=lambda line: line[0])}
        revision = hashlib.sha256(
            json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return Evidence(
            revision=revision,
            members=tuple(members),
            has_folds=False,
            project_id=dataset.project_id,
            mark=mark,
        )

    def _release(self, release_id: UUID) -> Evidence:
        release = self._releases.get(release_id)
        manifest = self._releases.manifest(release.id)
        folds: dict[UUID, str] = {}
        has_folds = True
        try:
            assignment = self._releases.assignment(release.id)
        except NoSplitRecipe:
            has_folds = False
        else:
            for fold in ("train", "val", "test"):
                folds.update(dict.fromkeys(getattr(assignment, fold), fold))
        members = tuple(
            Member(
                asset_id=asset.asset_id,
                labels=tuple(
                    Label(
                        a.label_class, str(a.geometry.type), a.geometry, a.provenance, a.confidence
                    )
                    for a in asset.annotations
                ),
                fold=folds.get(asset.asset_id),
                width=asset.width,
                height=asset.height,
                content_hash=asset.content_hash,
                modality=asset.modality,
            )
            for asset in manifest.assets
        )
        return Evidence(
            revision=str(release.id),
            members=members,
            has_folds=has_folds,
            project_id=self._datasets.get(release.dataset_id).project_id,
            schema_version=manifest.schema_version,
            classes=tuple(sorted(one.name for one in manifest.classes)),
        )


def occurrences_by_asset(uow: UnitOfWork, asset_ids: Collection[UUID]) -> dict[UUID, list[UUID]]:
    """The frame occurrences of each of ``asset_ids`` that any sequence shows."""
    found: dict[UUID, list[UUID]] = {}
    for occurrence in uow.occurrences_showing(list(asset_ids)):
        found.setdefault(occurrence.asset_id, []).append(occurrence.id)
    return found


def placed_occurrences(
    uow: UnitOfWork, project_id: UUID, asset_ids: Collection[UUID]
) -> list[OccurrenceRef]:
    """Every occurrence of ``asset_ids``, by source in registration order, then position."""
    sources = sorted(uow.sources.list(project_id), key=lambda one: (one.registered_at, str(one.id)))
    rank = {source.id: place for place, source in enumerate(sources)}
    shown = uow.occurrences_showing(list(asset_ids))
    shown_here = [one for one in shown if one.source_id in rank]
    return [
        OccurrenceRef(
            asset_id=one.asset_id,
            occurrence_id=one.id,
            source_id=one.source_id,
            position=one.position,
        )
        for one in sorted(shown_here, key=lambda one: (rank[one.source_id], one.position))
    ]


def project_evidence(
    workspace: WorkspaceService, project_id: UUID, scope: AnalyticsScopeRef
) -> Evidence:
    """The evidence of ``scope``, refused as not found unless it is of ``project_id``.

    Raises:
        DatasetNotFound: the scope names a dataset that is not this project's.
        ReleaseNotFound: the scope names a release that is not of this project's dataset.
        WorkspaceCorrupt: as :meth:`ScopeEvidence.of`.
    """
    evidence = ScopeEvidence(workspace).of(scope)
    if evidence.project_id != project_id:
        if scope.kind is AnalyticsScopeKind.DATASET:
            raise DatasetNotFound(f"no dataset {scope.id} in project {project_id}")
        raise ReleaseNotFound(f"no release {scope.id} in project {project_id}")
    return evidence


def needs_folds(group_by: AnalyticsGroupBy | None, filters: AnalyticsFilters) -> bool:
    return group_by in (AnalyticsGroupBy.SPLIT, AnalyticsGroupBy.SPLIT_PAIR) or bool(filters.splits)


def refuse_reserved(kind: AnalyticsScopeKind) -> None:
    if kind is AnalyticsScopeKind.VIEW:
        raise AnalyticsScopeUnsupported("the 'view' analytics scope is reserved and not served yet")


def label_admitted(label: Label, filters: AnalyticsFilters) -> bool:
    """Whether the label is of a class and geometry kind the filters name, when they name any."""
    kinds = {str(kind) for kind in filters.geometry_kinds}
    return (not filters.classes or label.label_class in filters.classes) and (
        not kinds or label.geometry_kind in kinds
    )


def member_admitted(member: Member, filters: AnalyticsFilters) -> bool:
    """Whether the member is in a fold the filters name and holds one label they admit."""
    if filters.splits and member.fold not in filters.splits:
        return False
    if not filters.classes and not filters.geometry_kinds:
        return True
    return any(label_admitted(label, filters) for label in member.labels)


def bound(document: dict[str, Any]) -> str:
    """The digest a cursor is bound to: the query's scope and parameters, not its position."""
    return encode_token(document).rpartition(".")[2]


def cursor(after: str, params: str, revision: str) -> str:
    return encode_token({"after": after, "params": params, "revision": revision})


def read_cursor(token: str | None, params: str) -> tuple[str, str] | None:
    """The cursor's ``(after, revision)``, refusing one malformed or minted for other parameters."""
    if token is None:
        return None
    document = decode_token(token)
    if (
        not isinstance(document, dict)
        or set(document) != {"after", "params", "revision"}
        or not isinstance(document["after"], str)
        or not isinstance(document["revision"], str)
        or document["params"] != params
    ):
        raise AnalyticsTokenInvalid("the cursor is malformed or belongs to another query")
    return document["after"], document["revision"]


def check_cursor(read: tuple[str, str] | None, revision: str) -> None:
    if read is not None and read[1] != revision:
        raise AnalyticsSelectionStale("the scope's evidence changed since this cursor was issued")


def _judged(
    uow: UnitOfWork, label: Annotation, asset_id: UUID, jobs: dict[UUID, AnnotationJob | None]
) -> bool:
    """A job's judgment of the label's asset, or, with no job, a person's or an import's label."""
    if label.job_id is None:
        return label_judged(label, None)
    if label.job_id not in jobs:
        jobs[label.job_id] = uow.annotation_jobs.get(label.job_id)
    job = jobs[label.job_id]
    return label_judged(label, None if job is None else job.progress.get(asset_id))


def label_judged(label: Annotation, progress: AssetProgress | None) -> bool:
    """Whether a person judged the label, from its asset's progress in the label's own job."""
    if label.job_id is None:
        return label.provenance != "model"
    return progress is not None and progress not in KEYFRAME_WITHHOLDINGS


def _reviewed(uow: UnitOfWork, asset_ids: Sequence[UUID]) -> frozenset[UUID]:
    """Assets some job settled as annotated or accepted: an empty one of these is a negative."""
    found: set[UUID] = set()
    iterator = iter(asset_ids)
    while chunk := list(islice(iterator, _CHUNK)):
        found.update(
            held.asset_id
            for held in uow.progress_held(
                chunk, progress=PROMOTABLE_PROGRESS, outside_batch=_NO_BATCH
            )
        )
    return frozenset(found)


def asset_review(judged: Sequence[bool], settled: bool) -> AssetReview:
    """The review state of an asset, from whether each stored label was judged.

    ``settled`` is :func:`_reviewed` for an asset with no label.
    """
    if any(judged):
        return AssetReview.LABELED
    if not judged and settled:
        return AssetReview.REVIEWED_EMPTY
    return AssetReview.UNREVIEWED
