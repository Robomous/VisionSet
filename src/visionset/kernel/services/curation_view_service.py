# usage: from visionset.kernel.services import CurationViewService
"""Saved curation views: store a query, rerun or freeze it, read it against current evidence.

A view is a project resource holding immutable revisions (``kernel/domain/curation_view.py``).
Writing a revision is the only way its result changes: ``run`` reruns a query revision and
``freeze`` captures a result, each into a new revision. Reading a view never recomputes it.
:meth:`CurationViewService.show` compares the evidence digests the revision recorded with the
evidence now, component by component, and reports each ``fresh``, ``stale`` or ``missing``:

- ``scope``: the scope's evidence revision, the one an analytics selection token is bound to
  (a dataset's digest of its members, labels and frame occurrences, a release's own id), and for
  a release whose members have occurrences also a digest of those;
- ``algorithm``: a digest of what the kind judges by beyond its spec - versions, the review
  thresholds, the analytics curation digest;
- ``vectors``, for a spec naming a model: the vector-index identity of the scope's current
  stored vectors of that model, read from descriptors only.

The computations are the kernel's own, called as their surfaces call them: ``AnalyticsService``
for selections and the review queue, ``QualityService`` for subsets, near duplicates and split
leakage. Every one of them only reads. A review status is a column of the view's item rows:
recording one writes nothing else, not an annotation, asset progress, a batch, a job or a
release, so a review action itself still goes through the services that own it.

Composition follows ``docs/content/workspaces.md``: this service takes an open
:class:`WorkspaceService` and nothing else.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    CURATION_VIEW_DEFAULT_LIMIT,
    CURATION_VIEW_MAX_ITEMS,
    CURATION_VIEW_MAX_LIMIT,
    CURATION_VIEW_SPEC_VERSION,
    EMBEDDING_EVIDENCE_VERSION,
    EMBEDDING_SUBSET_VERSION,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsStatus,
    CurationCoverage,
    CurationItem,
    CurationItemStatus,
    CurationView,
    CurationViewDetail,
    CurationViewKind,
    CurationViewMode,
    CurationViewRevision,
    CurationViewSpec,
    CurationViewState,
    NearDuplicateStatus,
    OccurrenceRef,
    Project,
    SubsetStatus,
    analytics_query,
    asks_near_duplicates,
    compare_evidence,
    near_duplicate_query,
    normalize_curation_spec,
    normalize_name,
    overall_freshness,
    result_digest,
    sorted_items,
    spec_digest,
    split_leakage_query,
    subject_of,
    subset_parameters,
)
from visionset.kernel.domain.near_duplicates import (
    NEAR_DUPLICATE_MAX_LIMIT,
    NEAR_DUPLICATE_MAX_VECTORS,
    NEAR_DUPLICATE_REPORT_VERSION,
)
from visionset.kernel.domain.split_leakage import (
    SPLIT_LEAKAGE_REPORT_VERSION,
    SharedSequenceStatus,
    SplitLeakageEvidence,
)
from visionset.kernel.domain.suspect_annotations import SuspicionThresholds
from visionset.kernel.domain.vector_index import (
    VECTOR_INDEX_VERSION,
    VectorIndexSpec,
    held_as,
    held_identity,
)
from visionset.kernel.errors import (
    ConstraintViolated,
    CurationItemNotFound,
    CurationViewFrozen,
    CurationViewNameTaken,
    CurationViewNotFound,
    CurationViewSpecInvalid,
    DatasetNotFound,
    InvalidName,
    ProjectNotFound,
    ReleaseNotFound,
    StaleWrite,
)
from visionset.kernel.ports import UnitOfWork
from visionset.kernel.services import _analytics_review as review
from visionset.kernel.services._analytics_curation import (
    compares_vectors,
    curation_algorithm,
    reads_vectors,
)
from visionset.kernel.services._scope_evidence import (
    Evidence,
    occurrences_by_asset,
    project_evidence,
)
from visionset.kernel.services.analytics_service import CATALOGUE, AnalyticsService
from visionset.kernel.services.quality_service import QualityService
from visionset.kernel.services.vector_index_service import current_embeddings
from visionset.kernel.services.workspace_service import WorkspaceService

_SLUG: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_NAME_INDEX_MESSAGE: Final = "curation_view.project_id, curation_view.name"
_SCOPE: Final = "scope"
_ALGORITHM: Final = "algorithm"
_VECTORS: Final = "vectors"
_NONE: Final = "-"

_COVERAGE_VERSION: Final = 1
"""Folded into the identity of a vector comparison that could once be stored unanswered, so a
result stored then reads as stale instead of as an answer."""

Found = tuple[list[CurationItem], CurationCoverage | None]
Runner = Callable[[UUID, CurationViewSpec], Found]


@dataclass(frozen=True, slots=True)
class _Computed:
    items: list[CurationItem]
    evidence: dict[str, str]
    coverage: CurationCoverage | None


class _Window(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    limit: int = Field(ge=1, le=CURATION_VIEW_MAX_LIMIT)
    offset: int = Field(ge=0)


class CurationViewService:
    """Create, read, revise, run, freeze, review and delete the curation views of a project."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._analytics = AnalyticsService(workspace)
        self._quality = QualityService(workspace)
        self._runners: Mapping[CurationViewKind, Runner] = {
            CurationViewKind.ANALYTICS_SELECTION: self._selection,
            CurationViewKind.REVIEW_QUEUE: self._review_queue,
            CurationViewKind.SUBSET_PREVIEW: self._subset,
            CurationViewKind.NEAR_DUPLICATES: self._near_duplicates,
            CurationViewKind.SPLIT_LEAKAGE: self._split_leakage,
        }

    def create(
        self,
        project_id: UUID,
        name: str,
        spec: CurationViewSpec,
        *,
        mode: CurationViewMode = CurationViewMode.QUERY,
    ) -> CurationViewState:
        """Store a new view under ``name`` with ``spec`` as revision 1.

        A ``query`` revision is stored without running it; a ``frozen`` one is computed now.

        Raises:
            ProjectNotFound: no such project in this workspace.
            InvalidName: the name is not a slug.
            CurationViewSpecInvalid: the spec cannot be stored or, when frozen, run.
            DatasetNotFound: the spec's scope names a dataset that is not this project's.
            ReleaseNotFound: the spec's scope names a release that is not of this project.
            CurationViewNameTaken: the project already has a view of that name.
            StaleWrite: frozen, and the evidence changed while it was computed.
        """
        cleaned = _slug(name)
        normalized = self._admit(project_id, spec)
        computed = (
            self._compute(project_id, normalized) if mode is CurationViewMode.FROZEN else None
        )
        now = datetime.now(UTC)
        try:
            with self._workspace.unit_of_work() as uow:
                self._require_project(uow, project_id)
                if uow.curation_views.view(project_id, cleaned) is not None:
                    raise CurationViewNameTaken(
                        f"project {project_id} already has a curation view named {cleaned!r}; "
                        "choose another name or revise that one"
                    )
                view = uow.curation_views.add_view(
                    CurationView(
                        project_id=project_id, name=cleaned, created_at=now, updated_at=now
                    )
                )
                revision = self._write(uow, view, 1, mode, normalized, computed, now)
                return CurationViewState(
                    view=view.model_copy(update={"revisions": 1}), revision=revision
                )
        except ConstraintViolated as exc:
            if _NAME_INDEX_MESSAGE in str(exc):
                raise CurationViewNameTaken(
                    f"another writer created a curation view named {cleaned!r} first; "
                    "choose another name"
                ) from exc
            raise

    def show(
        self,
        project_id: UUID,
        name: str,
        *,
        revision: int | None = None,
        status: CurationItemStatus | None = None,
        limit: int = CURATION_VIEW_DEFAULT_LIMIT,
        offset: int = 0,
    ) -> CurationViewDetail:
        """A revision (the newest by default), one page of its items, and its evidence now.

        Never recomputes and never writes: the current evidence is read, as an analytics
        selection token's is, and compared with what the revision recorded.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no such view, or the view no such revision.
            ValidationError: ``limit`` or ``offset`` out of bounds.
        """
        window = _Window(limit=limit, offset=offset)
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            view = self._require(uow, project_id, name)
            stored = self._require_revision(uow, view, revision)
            counts = uow.curation_views.counts(stored.id)
            items = uow.curation_views.items(
                stored.id, status=status, limit=window.limit, offset=window.offset
            )
        current = self._current(project_id, stored.spec)
        checks = compare_evidence(stored.evidence, current)
        return CurationViewDetail(
            view=view,
            revision=stored,
            freshness=overall_freshness(checks),
            evidence=checks,
            counts=counts,
            items=tuple(items),
            total=counts[status] if status is not None else sum(counts.values()),
        )

    def revise(
        self,
        project_id: UUID,
        name: str,
        spec: CurationViewSpec,
        *,
        mode: CurationViewMode = CurationViewMode.QUERY,
    ) -> CurationViewState:
        """Add a revision holding ``spec``; earlier revisions stay as they were.

        A ``query`` revision is stored without running it; a ``frozen`` one is computed now.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no view of that name.
            CurationViewSpecInvalid: the spec cannot be stored or, when frozen, run.
            DatasetNotFound: the spec's scope names a dataset that is not this project's.
            ReleaseNotFound: the spec's scope names a release that is not of this project.
            StaleWrite: another writer added a revision first, or the evidence changed while
                the view was computed.
        """
        normalized = self._admit(project_id, spec)
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            head = self._require(uow, project_id, name).revisions
        computed = (
            self._compute(project_id, normalized) if mode is CurationViewMode.FROZEN else None
        )
        return self._append(project_id, name, head, mode, normalized, computed)

    def run(self, project_id: UUID, name: str) -> CurationViewState:
        """Rerun the newest revision's query into a new revision, with the evidence it read.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no view of that name.
            CurationViewFrozen: the newest revision is frozen.
            CurationViewSpecInvalid: the computation cannot answer over its scope now, or its
                result holds more than ``CURATION_VIEW_MAX_ITEMS`` items.
            DatasetNotFound: the scope's dataset is gone.
            ReleaseNotFound: the scope's release is gone.
            AnalyticsSelectionStale: the evidence moved while the selection was resolved.
            StaleWrite: another writer added a revision first, or the evidence changed while
                the view was computed.
        """
        head = self._head(project_id, name)
        if head.mode is CurationViewMode.FROZEN:
            raise CurationViewFrozen(
                f"revision {head.number} of {name!r} is frozen and is not rerun; freeze it again "
                "to capture a new selection, or revise it as a query"
            )
        computed = self._compute(project_id, head.spec)
        return self._append(project_id, name, head.number, head.mode, head.spec, computed)

    def freeze(self, project_id: UUID, name: str) -> CurationViewState:
        """Compute the newest revision's spec and keep the result as a new frozen revision.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no view of that name.
            CurationViewSpecInvalid: the computation cannot answer over its scope now, or its
                result holds more than ``CURATION_VIEW_MAX_ITEMS`` items.
            DatasetNotFound: the scope's dataset is gone.
            ReleaseNotFound: the scope's release is gone.
            AnalyticsSelectionStale: the evidence moved while the selection was resolved.
            StaleWrite: another writer added a revision first, or the evidence changed while
                the view was computed.
        """
        head = self._head(project_id, name)
        computed = self._compute(project_id, head.spec)
        return self._append(
            project_id, name, head.number, CurationViewMode.FROZEN, head.spec, computed
        )

    def set_item_status(
        self,
        project_id: UUID,
        name: str,
        key: str,
        status: CurationItemStatus,
        *,
        revision: int | None = None,
    ) -> CurationItem:
        """Record where one item of a revision (the newest by default) stands in a review.

        Bookkeeping on the view only: nothing else is read or written.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no such view, or the view no such revision.
            CurationItemNotFound: the revision holds no item under ``key``.
        """
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            view = self._require(uow, project_id, name)
            stored = self._require_revision(uow, view, revision)
            item = uow.curation_views.set_status(stored.id, key, status, datetime.now(UTC))
            if item is None:
                raise CurationItemNotFound(
                    f"revision {stored.number} of {name!r} holds no item {key!r}; show the view "
                    "to see its item keys"
                )
            return item

    def delete(self, project_id: UUID, name: str) -> CurationView:
        """Remove the view with its revisions and items, and answer what was removed.

        Nothing a view names is touched: no asset, label, dataset or release.

        Raises:
            ProjectNotFound: no such project in this workspace.
            CurationViewNotFound: the project has no view of that name.
        """
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            view = self._require(uow, project_id, name)
            uow.curation_views.delete_view(view.id)
            return view

    def _admit(self, project_id: UUID, spec: CurationViewSpec) -> CurationViewSpec:
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
        normalized = normalize_curation_spec(spec)
        project_evidence(self._workspace, project_id, normalized.scope)
        if normalized.kind is CurationViewKind.ANALYTICS_SELECTION:
            _require_answerable(normalized)
        return normalized

    def _head(self, project_id: UUID, name: str) -> CurationViewRevision:
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            view = self._require(uow, project_id, name)
            return self._require_revision(uow, view, None)

    def _append(
        self,
        project_id: UUID,
        name: str,
        head: int,
        mode: CurationViewMode,
        spec: CurationViewSpec,
        computed: _Computed | None,
    ) -> CurationViewState:
        now = datetime.now(UTC)
        moved = StaleWrite(
            f"curation view {name!r} gained a revision after revision {head} was read; "
            "read the view again and retry"
        )
        try:
            with self._workspace.unit_of_work() as uow:
                self._require_project(uow, project_id)
                view = self._require(uow, project_id, name)
                newest = uow.curation_views.revision(view.id)
                if newest is None or newest.number != head:
                    raise moved
                revision = self._write(uow, view, head + 1, mode, spec, computed, now)
                return CurationViewState(
                    view=view.model_copy(update={"revisions": head + 1, "updated_at": now}),
                    revision=revision,
                )
        except ConstraintViolated as exc:
            raise moved from exc

    def _write(
        self,
        uow: UnitOfWork,
        view: CurationView,
        number: int,
        mode: CurationViewMode,
        spec: CurationViewSpec,
        computed: _Computed | None,
        now: datetime,
    ) -> CurationViewRevision:
        items: list[CurationItem] = []
        if computed is not None:
            held = uow.curation_views.statuses(view.id)
            items = [
                one.model_copy(update={"status": held[one.key][0], "status_at": held[one.key][1]})
                if one.key in held
                else one
                for one in computed.items
            ]
        revision = CurationViewRevision(
            view_id=view.id,
            number=number,
            mode=mode,
            spec=spec,
            spec_digest=spec_digest(spec),
            evidence=None if computed is None else computed.evidence,
            result_digest=None if computed is None else result_digest(items),
            coverage=None if computed is None else computed.coverage,
            items=len(items),
            created_at=now,
        )
        return uow.curation_views.add_revision(revision, items, at=now)

    def _compute(self, project_id: UUID, spec: CurationViewSpec) -> _Computed:
        recorded = self._recorded(project_id, spec)
        found, coverage = self._runners[spec.kind](project_id, spec)
        if self._recorded(project_id, spec) != recorded:
            raise StaleWrite(
                f"the evidence of curation view scope {spec.scope.id} changed while the view "
                "was computed; run it again"
            )
        if len(found) > CURATION_VIEW_MAX_ITEMS:
            raise CurationViewSpecInvalid(
                f"the view would hold {len(found)} items, more than the "
                f"{CURATION_VIEW_MAX_ITEMS} a revision stores; narrow its filters or limits"
            )
        return _Computed(sorted_items(_unique(found), spec.sort), recorded, coverage)

    def _recorded(self, project_id: UUID, spec: CurationViewSpec) -> dict[str, str]:
        evidence = project_evidence(self._workspace, project_id, spec.scope)
        recorded = {_SCOPE: self._scope_value(spec, evidence), _ALGORITHM: algorithm_identity(spec)}
        if spec.embedding_model is not None:
            recorded[_VECTORS] = self._vectors(
                project_id, spec, [one.asset_id for one in evidence.members]
            )
        return recorded

    def _current(self, project_id: UUID, spec: CurationViewSpec) -> dict[str, str | None]:
        current: dict[str, str | None] = {_SCOPE: None, _ALGORITHM: algorithm_identity(spec)}
        members: list[UUID] | None = None
        try:
            evidence = project_evidence(self._workspace, project_id, spec.scope)
        except (DatasetNotFound, ReleaseNotFound):
            pass
        else:
            current[_SCOPE] = self._scope_value(spec, evidence)
            members = [one.asset_id for one in evidence.members]
        if spec.embedding_model is not None:
            current[_VECTORS] = (
                None if members is None else self._vectors(project_id, spec, members)
            )
        return current

    def _scope_value(self, spec: CurationViewSpec, evidence: Evidence) -> str:
        """A release never changes, but a later clip can add occurrences of its members."""
        if spec.scope.kind is not AnalyticsScopeKind.RELEASE:
            return evidence.revision
        with self._workspace.unit_of_work() as uow:
            found = occurrences_by_asset(uow, [one.asset_id for one in evidence.members])
        if not found:
            return evidence.revision
        ids = sorted(str(one) for held in found.values() for one in held)
        return f"{evidence.revision}+{hashlib.sha256(json.dumps(ids).encode()).hexdigest()}"

    def _vectors(self, project_id: UUID, spec: CurationViewSpec, members: Sequence[UUID]) -> str:
        assert spec.embedding_model is not None
        kind, extraction = subject_of(spec)
        index = VectorIndexSpec.of(spec.embedding_model, kind, extraction)
        rows = current_embeddings(self._workspace, project_id, index, members)
        return held_identity(index, (held_as(row) for row in rows.values()))

    def _selection(self, project_id: UUID, spec: CurationViewSpec) -> Found:
        result = self._analytics.query_unpaged(analytics_query(spec))
        _require_available(result.status, result.reason)
        bucket = spec.parameters["bucket"]
        coverage = None
        if _selects_by_vector(spec):
            counts = result.coverage
            if result.metric is AnalyticsMetric.SPLIT_LEAKAGE and result.reason is not None:
                raise CurationViewSpecInvalid(f"the analytics answer is partial: {result.reason}")
            if counts is None or counts.measured == 0:
                raise _uncompared(NearDuplicateStatus.NO_VECTORS)
            coverage = CurationCoverage(
                vectors=counts.measured, unembedded=counts.missing + counts.stale
            )
        if bucket is None:
            token = None if result.selection is None else result.selection.token
        else:
            token = next((one.selection.token for one in result.buckets if one.key == bucket), None)
            if token is None:
                keys = ", ".join(repr(one.key) for one in result.buckets[:10]) or "none"
                raise CurationViewSpecInvalid(
                    f"the {spec.parameters['metric']} answer has no bucket {bucket!r}; its "
                    f"buckets are {keys}"
                )
        refs = () if token is None else self._analytics.occurrences(token)
        return [
            CurationItem(
                position=index,
                key=f"{ref.asset_id}/{ref.occurrence_id or _NONE}",
                asset_id=ref.asset_id,
                occurrence_id=ref.occurrence_id,
            )
            for index, ref in enumerate(refs)
        ], coverage

    def _review_queue(self, project_id: UUID, spec: CurationViewSpec) -> Found:
        result = self._analytics.query_unpaged(analytics_query(spec))
        _require_available(result.status, result.reason)
        if not result.buckets or result.selection is None:
            return [], None
        at: dict[UUID, list[OccurrenceRef]] = {}
        for ref in self._analytics.occurrences(result.selection.token):
            at.setdefault(ref.asset_id, []).append(ref)
        entries: list[tuple[float, str, str, UUID]] = []
        with self._workspace.unit_of_work() as uow:
            for bucket in result.buckets:
                annotation, reason = bucket.key, bucket.facet or ""
                weight = spec.weights.get(reason, 0.0)
                label = uow.annotations.get(UUID(annotation))
                if weight == 0.0 or label is None:
                    continue
                entries.append(
                    (round(weight * float(bucket.value), 4), annotation, reason, label.asset_id)
                )
        entries.sort(key=lambda entry: (-entry[0], entry[1], entry[2]))
        return [
            CurationItem(
                position=0,
                key=f"{reason}/{annotation}/{ref.occurrence_id or _NONE}",
                asset_id=asset_id,
                occurrence_id=ref.occurrence_id,
                annotation_id=UUID(annotation),
                group=reason,
                score=score,
            )
            for score, annotation, reason, asset_id in entries
            for ref in at.get(asset_id, [OccurrenceRef(asset_id=asset_id, occurrence_id=None)])
        ], None

    def _subset(self, project_id: UUID, spec: CurationViewSpec) -> Found:
        assert spec.embedding_model is not None
        kind, extraction = subject_of(spec)
        report = self._quality.preview_embedding_subset(
            spec.scope.id,
            spec.embedding_model,
            subset_parameters(spec),
            kind=kind,
            extraction=extraction,
        )
        if report.status is not SubsetStatus.JUDGED:
            raise CurationViewSpecInvalid(
                f"the subset preview chose nothing: {report.status}; embed the dataset, or "
                "lower the budget"
            )
        return [
            CurationItem(
                position=0,
                key=f"{pick.asset_id}/{pick.annotation_id or _NONE}/{pick.occurrence_id or _NONE}",
                asset_id=pick.asset_id,
                occurrence_id=pick.occurrence_id,
                annotation_id=pick.annotation_id,
                group=pick.label_class,
                score=pick.distance,
            )
            for pick in report.picks
        ], CurationCoverage(vectors=report.compared, unembedded=report.missing + report.unusable)

    def _near_duplicates(self, project_id: UUID, spec: CurationViewSpec) -> Found:
        assert spec.embedding_model is not None
        report = self._quality.assess_near_duplicates(
            project_id, near_duplicate_query(spec), spec.embedding_model
        )
        if report.vectors == 0:
            raise _uncompared(NearDuplicateStatus.NO_VECTORS)
        if len(report.exact) < report.exact_total or len(report.groups) < report.groups_total:
            raise CurationViewSpecInvalid(
                f"the near-duplicate report found {report.exact_total} exact and "
                f"{report.groups_total} near groups, more than its limit of "
                f"{spec.parameters['limit']} lists; raise the `limit` parameter (at most "
                f"{NEAR_DUPLICATE_MAX_LIMIT}) or the `similarity` threshold"
            )
        exact = [
            CurationItem(
                position=0,
                key=f"exact/{asset_id}",
                asset_id=asset_id,
                group=f"exact:{group.content_hash}",
            )
            for group in report.exact
            for asset_id in group.asset_ids
        ]
        near = [
            CurationItem(
                position=0,
                key=(
                    f"near/{one.asset_id}/{one.annotation_id or _NONE}/{one.occurrence_id or _NONE}"
                ),
                asset_id=one.asset_id,
                occurrence_id=one.occurrence_id,
                annotation_id=one.annotation_id,
                group=f"near:{number}",
                score=group.min_score,
            )
            for number, group in enumerate(report.groups, start=1)
            for one in group.members
        ]
        return exact + near, CurationCoverage(
            vectors=report.vectors, unembedded=report.unembedded, saturated=report.saturated
        )

    def _split_leakage(self, project_id: UUID, spec: CurationViewSpec) -> Found:
        report = self._quality.assess_split_leakage(
            project_id, split_leakage_query(spec), spec.embedding_model
        )
        if (
            SplitLeakageEvidence.SHARED_SEQUENCE in report.evidence
            and report.shared_sequence_status is SharedSequenceStatus.NOT_DETERMINABLE
        ):
            raise CurationViewSpecInvalid(
                f"shared sequences are {report.shared_sequence_status}: the clip positions of "
                f"{report.unplaced} assets could not be read; leave `shared_sequence` out of "
                "the `evidence` parameter"
            )
        coverage = None
        if asks_near_duplicates(spec):
            if report.near_duplicate_status is not NearDuplicateStatus.COMPUTED:
                raise _uncompared(
                    report.near_duplicate_status,
                    ", or leave `near_duplicate` out of the `evidence` parameter",
                )
            coverage = CurationCoverage(
                vectors=report.vectors, unembedded=report.unembedded, saturated=report.saturated
            )
        if len(report.findings) < report.findings_total:
            raise CurationViewSpecInvalid(
                f"the split-leakage report found {report.findings_total} pairs, more than its "
                f"limit of {spec.parameters['limit']} lists; raise the `limit` parameter (at "
                f"most {NEAR_DUPLICATE_MAX_LIMIT}), narrow `evidence` or raise the threshold"
            )
        return [
            CurationItem(
                position=0,
                key=f"{finding.left.asset_id}~{finding.right.asset_id}",
                asset_id=finding.left.asset_id,
                related_asset_id=finding.right.asset_id,
                group=f"{finding.split_pair[0]}:{finding.split_pair[1]}",
                score=finding.similarity,
            )
            for finding in report.findings
        ], coverage

    def _require_project(self, uow: UnitOfWork, project_id: UUID) -> Project:
        project = uow.projects.get(project_id)
        if project is None or project.workspace_id != self._workspace.workspace_id:
            raise ProjectNotFound(
                f"no project {project_id} in workspace {self._workspace.workspace.name!r}"
            )
        return project

    def _require(self, uow: UnitOfWork, project_id: UUID, name: str) -> CurationView:
        view = uow.curation_views.view(project_id, name)
        if view is None:
            raise CurationViewNotFound(
                f"project {project_id} has no curation view named {name!r}; list the project's "
                "views to see which exist"
            )
        return view

    def _require_revision(
        self, uow: UnitOfWork, view: CurationView, number: int | None
    ) -> CurationViewRevision:
        found = uow.curation_views.revision(view.id, number)
        if found is None:
            raise CurationViewNotFound(
                f"curation view {view.name!r} has no revision {number}; it has {view.revisions}"
            )
        return found

    def list(self, project_id: UUID) -> list[CurationView]:
        """Every view of the project, oldest first.

        Last in the class on purpose: an annotation after a method named ``list`` would
        resolve it to this method rather than to the builtin.

        Raises:
            ProjectNotFound: no such project in this workspace.
        """
        with self._workspace.unit_of_work() as uow:
            self._require_project(uow, project_id)
            return uow.curation_views.views(project_id)


def algorithm_identity(spec: CurationViewSpec) -> str:
    """A digest of what ``spec``'s kind judges by beyond the spec: versions and thresholds."""
    document: dict[str, Any] = {"kind": spec.kind.value, "spec": CURATION_VIEW_SPEC_VERSION}
    if spec.kind in (CurationViewKind.ANALYTICS_SELECTION, CurationViewKind.REVIEW_QUEUE):
        query = analytics_query(spec)
        group_by = _grouping(query)
        model = query.embedding_model if compares_vectors(group_by) else None
        document["curation"] = curation_algorithm(group_by, model, query.geometry_thresholds)
        if query.metric in review.MEASURES:
            document["review"] = {
                "suspicion": SuspicionThresholds().model_dump(mode="json"),
                "low_confidence_below": review.LOW_CONFIDENCE_BELOW,
            }
    elif spec.kind is CurationViewKind.SUBSET_PREVIEW:
        document["subset"] = EMBEDDING_SUBSET_VERSION
        document["evidence"] = EMBEDDING_EVIDENCE_VERSION
    elif spec.kind is CurationViewKind.NEAR_DUPLICATES:
        document["near_duplicates"] = NEAR_DUPLICATE_REPORT_VERSION
        document["index"] = VECTOR_INDEX_VERSION
    else:
        document["split_leakage"] = SPLIT_LEAKAGE_REPORT_VERSION
        document["index"] = VECTOR_INDEX_VERSION
    if asks_near_duplicates(spec) or _selects_by_vector(spec):
        document["coverage"] = _COVERAGE_VERSION
    body = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(body).hexdigest()


def _grouping(query: AnalyticsQuery) -> AnalyticsGroupBy | None:
    info = next(one for one in CATALOGUE if one.name is query.metric)
    return query.group_by or (info.group_by[0] if info.group_by else None)


def _selects_by_vector(spec: CurationViewSpec) -> bool:
    """Whether an analytics selection holds what a comparison of stored vectors found."""
    if spec.kind is not CurationViewKind.ANALYTICS_SELECTION or spec.embedding_model is None:
        return False
    bucket = spec.parameters["bucket"]
    return reads_vectors(_grouping(analytics_query(spec)), None if bucket is None else str(bucket))


def _require_answerable(spec: CurationViewSpec) -> None:
    query = analytics_query(spec)
    info = next(one for one in CATALOGUE if one.name is query.metric)
    if not info.available:
        raise CurationViewSpecInvalid(f"{query.metric} is not served: {info.reason}")
    if query.group_by is not None and query.group_by not in info.group_by:
        raise CurationViewSpecInvalid(f"{query.metric} cannot be grouped by {query.group_by}")
    if (
        query.metric is AnalyticsMetric.REVIEW_QUEUE
        and query.scope.kind is AnalyticsScopeKind.RELEASE
    ):
        raise CurationViewSpecInvalid("the review queue is answered over a dataset only")


def _require_available(status: AnalyticsStatus, reason: str | None) -> None:
    if status is not AnalyticsStatus.AVAILABLE:
        raise CurationViewSpecInvalid(f"the analytics answer is {status}: {reason}")


def _uncompared(status: NearDuplicateStatus, otherwise: str = "") -> CurationViewSpecInvalid:
    remedy = {
        NearDuplicateStatus.MODEL_ABSENT: "name an `embedding_model`",
        NearDuplicateStatus.NO_VECTORS: "the scope holds no current vector of the model; embed it",
        NearDuplicateStatus.TOO_MANY_VECTORS: (
            f"at most {NEAR_DUPLICATE_MAX_VECTORS} vectors are compared at once; view a smaller "
            "scope"
        ),
    }[status]
    return CurationViewSpecInvalid(
        f"stored vectors were not compared ({status}): {remedy}{otherwise}"
    )


def _unique(items: Sequence[CurationItem]) -> list[CurationItem]:
    seen: dict[str, int] = {}
    unique = []
    for item in items:
        count = seen.get(item.key, 0) + 1
        seen[item.key] = count
        unique.append(
            item if count == 1 else item.model_copy(update={"key": f"{item.key}#{count}"})
        )
    return unique


def _slug(name: str) -> str:
    cleaned = normalize_name(name, what="curation view")
    if not _SLUG.match(cleaned):
        raise InvalidName(
            f"{cleaned!r} is not a curation view name: use lowercase letters, digits, dots, "
            "hyphens and underscores, starting with a letter or digit, at most 64 characters"
        )
    return cleaned
