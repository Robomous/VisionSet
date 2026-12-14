# usage: from visionset.kernel.services import AnalyticsService
"""Answer analytics queries over a dataset's trunk or a release. Reads only; mutates nothing.

No parallel engine: a dataset is read through ``assets_of`` and the annotation port
exactly as ``DatasetService.stats`` walks it, and a release through
``ReleaseService.manifest`` and ``assignment``, so a release's frozen document is
read and never written. Where an asset's bytes sat in a clip is a fact about the
asset rather than about a curation, so a selection over either scope reads its
frame occurrences from the workspace. No inference port is reachable from here: the service
holds a workspace and nothing else, so ``compute`` can only derive from stored
evidence.

A selection token re-derives its occurrences on every resolve rather than naming
stored rows, and it is refused when the scope's evidence revision has moved since
it was minted.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_LIMIT,
    AnalyticsBucket,
    AnalyticsCoverage,
    AnalyticsDenominator,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMetricInfo,
    AnalyticsMode,
    AnalyticsProvenance,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScope,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    Annotation,
    AnnotationJob,
    EmbeddingVector,
    Geometry,
    OccurrencePage,
    OccurrenceRef,
    SelectionPayload,
    SelectionRef,
    StoredEmbedding,
    annotation_revision,
    decode_token,
    encode_token,
    read_selection,
    selection_token,
)
from visionset.kernel.errors import (
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
    NoSplitRecipe,
)
from visionset.kernel.services import _analytics_review as review
from visionset.kernel.services._analytics_composition import MEASURES as COMPOSITION
from visionset.kernel.services._analytics_composition import Measured, answer
from visionset.kernel.services._analytics_curation import (
    compares_vectors,
    curation_algorithm,
    curation_digest,
    curation_refusal,
    measure_curation,
    reads_vectors,
)
from visionset.kernel.services.dataset_service import DatasetService, assets_of
from visionset.kernel.services.embedding_service import EmbeddingService
from visionset.kernel.services.quality_service import QualityService, _judged
from visionset.kernel.services.release_service import ReleaseService
from visionset.kernel.services.workspace_service import WorkspaceService

_NOT_YET = "not computed by this build yet"
_JOB = "review progress is per-job evidence that neither a dataset's trunk nor a release records"

CATALOGUE: Final[tuple[AnalyticsMetricInfo, ...]] = (
    AnalyticsMetricInfo(
        name=AnalyticsMetric.CLASS_COUNTS,
        unit="annotations",
        group_by=(AnalyticsGroupBy.CLASS, AnalyticsGroupBy.GEOMETRY_KIND, AnalyticsGroupBy.SPLIT),
        available=True,
    ),
    *(
        AnalyticsMetricInfo(name=metric, unit=unit, group_by=(), available=False, reason=_NOT_YET)
        for metric, unit in (
            (AnalyticsMetric.GEOMETRY_DISTRIBUTION, "annotations"),
            (AnalyticsMetric.COMPARISON, "annotations"),
        )
    ),
    *(
        AnalyticsMetricInfo(name=metric, unit=unit, group_by=group_by, available=True)
        for metric, unit, group_by in (
            (AnalyticsMetric.CLASS_DISTRIBUTION, "annotations", (AnalyticsGroupBy.CLASS,)),
            (AnalyticsMetric.SPLIT_BREAKDOWN, "annotations", (AnalyticsGroupBy.SPLIT,)),
            (
                AnalyticsMetric.IMAGE_DIMENSIONS,
                "assets",
                (AnalyticsGroupBy.WIDTH, AnalyticsGroupBy.HEIGHT, AnalyticsGroupBy.ASPECT_RATIO),
            ),
            (AnalyticsMetric.OBJECT_COUNT_HISTOGRAM, "assets", ()),
            (AnalyticsMetric.SPATIAL_DISTRIBUTION, "annotations", ()),
        )
    ),
    *(
        AnalyticsMetricInfo(name=metric, unit="assets", group_by=(), available=False, reason=_JOB)
        for metric in (AnalyticsMetric.REVIEW_STATUS_BREAKDOWN, AnalyticsMetric.REVIEWED_NEGATIVES)
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.QUALITY_ISSUE_COUNTS,
        unit="issues",
        group_by=(AnalyticsGroupBy.ISSUE,),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.SPLIT_LEAKAGE,
        unit="groups",
        group_by=(AnalyticsGroupBy.SPLIT_PAIR,),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.DIVERSITY,
        unit="groups",
        group_by=(AnalyticsGroupBy.SIMILARITY,),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.LABEL_VERIFICATION,
        unit="labels",
        group_by=(AnalyticsGroupBy.CLASS, AnalyticsGroupBy.PROVENANCE),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.CONFIDENCE_DISTRIBUTION,
        unit=review.CONFIDENCE_UNIT,
        group_by=(),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.REVIEW_QUEUE, unit="review priority", group_by=(), available=True
    ),
    *(
        AnalyticsMetricInfo(
            name=metric, unit=unit, group_by=(), available=False, reason=review.NEEDS_PREDICTIONS
        )
        for metric, unit in (
            (AnalyticsMetric.DISAGREEMENT, "annotations"),
            (AnalyticsMetric.CLASS_CONFUSION, "annotations"),
            (AnalyticsMetric.PRECISION_RECALL, "ratio"),
        )
    ),
)
_INFO: Final[Mapping[AnalyticsMetric, AnalyticsMetricInfo]] = {
    info.name: info for info in CATALOGUE
}
_ALGORITHM_VERSION: Final = 1
_NO_SPLITS = "the scope has no split folds; query a release published with a split recipe"


_Line = tuple[str, str, str, float | None, bool | None]


@dataclass(frozen=True)
class _Label:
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
class _Member:
    asset_id: UUID
    labels: tuple[_Label, ...]
    fold: str | None
    width: int | None
    height: int | None
    content_hash: str
    modality: str


@dataclass(frozen=True)
class _Evidence:
    revision: str
    members: tuple[_Member, ...]
    has_folds: bool
    project_id: UUID


MEASURES: Final[
    Mapping[
        AnalyticsMetric,
        Callable[[Sequence[_Member], AnalyticsFilters, AnalyticsGroupBy | None, int], Measured],
    ]
] = {**COMPOSITION, **review.MEASURES}


class _Window(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    limit: int = Field(ge=1, le=ANALYTICS_MAX_LIMIT)
    offset: int = Field(ge=0)


class AnalyticsService:
    """The analytics catalogue, queries, and selection tokens over one workspace."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._datasets = DatasetService(workspace)
        self._releases = ReleaseService(workspace)
        self._quality = QualityService(workspace)
        self._embeddings = EmbeddingService(workspace)

    def list_metrics(self, scope: AnalyticsScopeRef) -> tuple[AnalyticsMetricInfo, ...]:
        """Every metric in the catalogue, served or not, for a scope that exists.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
        """
        _refuse_reserved(scope.kind)
        if scope.kind is AnalyticsScopeKind.DATASET:
            self._datasets.get(scope.id)
        else:
            self._releases.get(scope.id)
        return CATALOGUE

    def query(self, query: AnalyticsQuery) -> AnalyticsResult:
        """Measure one metric over one scope. Never infers, never writes, whatever the mode.

        A metric this build does not compute, a split grouping or filter over a
        scope without folds, image signals in ``read`` mode, image signals over more
        images than ``ANALYTICS_MAX_DECODED_IMAGES``, ``diversity`` without an
        ``embedding_model``, or a vector comparison over more current vectors than
        ``ANALYTICS_MAX_COMPARED_VECTORS``, is ``status=unavailable`` with a reason, not an
        error. A cursor is checked whatever the answer. The model is ignored by a metric that
        compares no vectors. A stored vector that cannot be compared counts as missing.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            AnalyticsTokenInvalid: the cursor is malformed, too long, or for other parameters.
            AnalyticsSelectionStale: the cursor was issued at another evidence revision.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            EmbeddingNotFound: a vector listed for a member was removed before it was read.
            WorkspaceCorrupt: a member names a missing asset, a manifest is unreadable, or a
                stored vector's blob is gone or does not match its descriptor.
        """
        _refuse_reserved(query.scope.kind)
        evidence = self._evidence(query.scope)
        scope = AnalyticsScope(
            kind=query.scope.kind,
            id=query.scope.id,
            evidence_revision=evidence.revision,
            computed_at=datetime.now(UTC),
        )
        info = _INFO[query.metric]
        group_by = (query.group_by or info.group_by[0]) if info.group_by else None
        model = query.embedding_model if compares_vectors(group_by) else None
        params = query.params_hash(group_by, curation_algorithm(group_by, model))
        bound = _bound(query, params)
        cursor = _read_cursor(query.cursor, bound)
        after = None if cursor is None else cursor[0]
        if model is None:
            _check_cursor(cursor, evidence.revision)

        def unavailable(reason: str, revision: str = evidence.revision) -> AnalyticsResult:
            return AnalyticsResult(
                scope=scope.model_copy(update={"evidence_revision": revision}),
                metric=query.metric,
                status=AnalyticsStatus.UNAVAILABLE,
                reason=reason,
                unit=info.unit,
                group_by=group_by,
            )

        if not info.available:
            return unavailable(info.reason or _NOT_YET)
        if query.group_by is not None and query.group_by not in info.group_by:
            return unavailable(f"{query.metric} cannot be grouped by {query.group_by}")
        if _needs_folds(group_by, query.filters) and not evidence.has_folds:
            return unavailable(_NO_SPLITS)
        if refusal := curation_refusal(group_by, query.mode, model):
            return unavailable(refusal)
        if refusal := review.unanswerable(query.metric, scope.kind):
            return unavailable(refusal)

        compared: str | None = None

        def selection(bucket: str | None, asset_count: int) -> SelectionRef:
            payload = SelectionPayload(
                kind=scope.kind,
                id=scope.id,
                revision=evidence.revision,
                metric=query.metric,
                group_by=group_by,
                bucket=bucket,
                filters=query.filters,
                bins=query.bins if query.metric in MEASURES else None,
                algorithm=curation_digest(group_by, model),
                embedding_model=model,
                vectors=compared if reads_vectors(group_by, bucket) else None,
            )
            return SelectionRef(token=selection_token(payload), assets=asset_count)

        measure = MEASURES.get(query.metric)
        if measure is not None:
            return answer(
                measure(evidence.members, query.filters, group_by, query.bins),
                scope=scope,
                metric=query.metric,
                unit=info.unit,
                group_by=group_by,
                provenance=AnalyticsProvenance(
                    algorithm=str(query.metric), version=_ALGORITHM_VERSION, params_hash=params
                ),
                after=after,
                limit=query.limit,
                selection=selection,
                cursor=lambda last: _cursor(last, bound, evidence.revision),
            )
        curated = measure_curation(
            self._quality,
            evidence.members,
            query.filters,
            group_by,
            model=model,
            vectors=self._vectors(evidence.project_id),
        )
        revision = evidence.revision
        if curated is not None and curated.vectors is not None:
            compared = curated.vectors
            revision = f"{evidence.revision}+{curated.vectors}"
            scope = scope.model_copy(update={"evidence_revision": revision})
        if curated is not None and curated.refusal is not None:
            return unavailable(curated.refusal, revision)
        if curated is None:
            counts, assets = _tally(evidence.members, query.filters, group_by)
        else:
            counts, assets = curated.counts, curated.assets
        if model is not None:
            _check_cursor(cursor, revision)
        keys = sorted(counts)
        remaining = [key for key in keys if after is None or key > after]
        page = remaining[: query.limit]
        more = len(remaining) > len(page)

        everything = set[UUID]().union(*assets.values())
        return AnalyticsResult(
            scope=scope,
            metric=query.metric,
            status=AnalyticsStatus.AVAILABLE,
            unit=info.unit,
            group_by=group_by,
            denominator=curated.denominator
            if curated
            else AnalyticsDenominator(name=info.unit, value=sum(counts.values())),
            coverage=curated.coverage
            if curated
            else AnalyticsCoverage(
                total=len(evidence.members),
                measured=len(evidence.members),
                missing=0,
                stale=0,
            ),
            provenance=AnalyticsProvenance(
                algorithm=str(query.metric),
                version=curated.version if curated else _ALGORITHM_VERSION,
                params_hash=params,
                thresholds=curated.thresholds if curated else None,
                embedding_model=curated.embedding_model if curated else None,
            ),
            buckets=tuple(
                AnalyticsBucket(
                    key=key,
                    value=counts[key],
                    assets=len(assets[key]),
                    selection=selection(key, len(assets[key])),
                )
                for key in page
            ),
            next_cursor=_cursor(page[-1], bound, revision) if more else None,
            selection=selection(None, len(everything)),
        )

    def resolve_selection(
        self, token: str, *, limit: int = ANALYTICS_DEFAULT_LIMIT, offset: int = 0
    ) -> OccurrencePage:
        """The occurrences behind a selection token, ordered by asset then occurrence id.

        An asset reached at two frame occurrences appears once per occurrence; an
        asset with none appears once with ``occurrence_id`` null.

        Raises:
            AnalyticsTokenInvalid: the token is malformed, too long, altered, or names a
                metric, grouping or filter its scope cannot answer, such as a signal bucket
                over more images than ``ANALYTICS_MAX_DECODED_IMAGES``, a vector bucket over
                more current vectors than ``ANALYTICS_MAX_COMPARED_VECTORS``, or a
                ``diversity`` selection naming no model.
            AnalyticsScopeUnsupported: the token names a ``view`` scope.
            AnalyticsSelectionStale: the scope's evidence revision, the metric's thresholds or
                algorithm version, or the stored vectors it compared moved since the token was
                minted; checked before the vector bound.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            EmbeddingNotFound: a vector listed for a member was removed before it was read.
            WorkspaceCorrupt: a member names a missing asset, a manifest is unreadable, or a
                stored vector's blob is gone or does not match its descriptor.
        """
        window = _Window(limit=limit, offset=offset)
        payload = read_selection(token)
        if payload is None:
            raise AnalyticsTokenInvalid("the selection token is malformed or was altered")
        _refuse_reserved(payload.kind)
        info = _INFO[payload.metric]
        group_by = payload.group_by
        answerable = group_by in info.group_by if info.group_by else group_by is None
        if not info.available or not answerable or review.unanswerable(info.name, payload.kind):
            raise AnalyticsTokenInvalid("the selection token names no answerable metric grouping")
        scope = AnalyticsScopeRef(kind=payload.kind, id=payload.id)
        evidence = self._evidence(scope)
        if _needs_folds(group_by, payload.filters) and not evidence.has_folds:
            raise AnalyticsTokenInvalid("the selection token names splits its scope does not have")
        if curation_refusal(group_by, AnalyticsMode.COMPUTE, payload.embedding_model):
            raise AnalyticsTokenInvalid("the selection token names no embedding model to compare")
        if evidence.revision != payload.revision:
            raise AnalyticsSelectionStale(
                f"the {payload.kind}'s evidence changed since this selection was made; query again"
            )
        if payload.algorithm != curation_digest(group_by, payload.embedding_model):
            raise AnalyticsSelectionStale(
                "the metric's thresholds or algorithm changed since this selection was made; "
                "query again"
            )
        measure = MEASURES.get(payload.metric)
        curated = measure_curation(
            self._quality,
            evidence.members,
            payload.filters,
            group_by,
            payload.bucket,
            model=payload.embedding_model,
            vectors=self._vectors(evidence.project_id),
        )
        if payload.vectors != (curated.vectors if curated else None):
            raise AnalyticsSelectionStale(
                "the stored embedding vectors changed since this selection was made; query again"
            )
        if curated is not None and curated.refusal is not None:
            raise AnalyticsTokenInvalid(curated.refusal)
        assets: Mapping[str, Iterable[UUID]]
        if measure is not None:
            bins = payload.bins or ANALYTICS_DEFAULT_BINS
            assets = measure(evidence.members, payload.filters, group_by, bins).assets
        elif curated is not None:
            assets = curated.assets
        else:
            _, assets = _tally(evidence.members, payload.filters, group_by)
        if payload.bucket is None:
            chosen = set[UUID]().union(*assets.values())
        else:
            chosen = set(assets.get(payload.bucket, ()))
        refs = sorted(
            self._occurrences(chosen),
            key=lambda ref: (str(ref.asset_id), str(ref.occurrence_id or "")),
        )
        return OccurrencePage(
            items=tuple(refs[window.offset : window.offset + window.limit]), total=len(refs)
        )

    def _evidence(self, scope: AnalyticsScopeRef) -> _Evidence:
        if scope.kind is AnalyticsScopeKind.DATASET:
            return self._dataset_evidence(scope.id)
        return self._release_evidence(scope.id)

    def _dataset_evidence(self, dataset_id: UUID) -> _Evidence:
        members: list[_Member] = []
        lines: list[tuple[str, str, list[int | str | None], list[_Line]]] = []
        jobs: dict[UUID, AnnotationJob | None] = {}
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, dataset_id)
            for asset in assets_of(uow, dataset):
                found = uow.annotations.list(asset.id)
                labels = tuple(
                    _Label(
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
                members.append(
                    _Member(
                        asset_id=asset.id,
                        labels=labels,
                        fold=None,
                        width=asset.width,
                        height=asset.height,
                        content_hash=asset.content_hash,
                        modality=asset.modality,
                    )
                )
                lines.append(
                    (
                        str(asset.id),
                        asset.content_hash,
                        [asset.width, asset.height, asset.modality],
                        sorted(
                            (
                                (str(one.id), annotation_revision(one))
                                + (one.provenance, one.confidence, label.reviewed)
                                for one, label in zip(found, labels, strict=True)
                            ),
                            key=lambda line: line[0],
                        ),
                    )
                )
        document = {"dataset": str(dataset.id), "members": sorted(lines, key=lambda line: line[0])}
        revision = hashlib.sha256(
            json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return _Evidence(
            revision=revision,
            members=tuple(members),
            has_folds=False,
            project_id=dataset.project_id,
        )

    def _release_evidence(self, release_id: UUID) -> _Evidence:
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
            _Member(
                asset_id=asset.asset_id,
                labels=tuple(
                    _Label(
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
        return _Evidence(
            revision=str(release.id),
            members=members,
            has_folds=has_folds,
            project_id=self._datasets.get(release.dataset_id).project_id,
        )

    def _vectors(self, project_id: UUID) -> _StoredVectors:
        return _StoredVectors(self._workspace, self._embeddings, project_id)

    def _occurrences(self, chosen: set[UUID]) -> list[OccurrenceRef]:
        found: dict[UUID, list[UUID | None]] = {}
        with self._workspace.unit_of_work() as uow:
            sources = {
                asset.source_id
                for asset in (uow.assets.get(asset_id) for asset_id in chosen)
                if asset is not None and asset.source_id is not None
            }
            for source_id in sources:
                for occurrence in uow.frame_occurrences.list(source_id):
                    if occurrence.asset_id in chosen:
                        found.setdefault(occurrence.asset_id, []).append(occurrence.id)
        return [
            OccurrenceRef(asset_id=asset_id, occurrence_id=occurrence_id)
            for asset_id in chosen
            for occurrence_id in found.get(asset_id, [None])
        ]


@dataclass(frozen=True)
class _StoredVectors:
    """The stored vectors of one project, read through the embedding store and service."""

    workspace: WorkspaceService
    embeddings: EmbeddingService
    project_id: UUID

    def held(self, asset_ids: Sequence[UUID]) -> dict[UUID, list[StoredEmbedding]]:
        with self.workspace.unit_of_work() as uow:
            return uow.embeddings.for_assets(asset_ids)

    def read(self, asset_id: UUID, key: str) -> EmbeddingVector:
        return self.embeddings.read(self.project_id, asset_id, key)


def _needs_folds(group_by: AnalyticsGroupBy | None, filters: AnalyticsFilters) -> bool:
    return group_by in (AnalyticsGroupBy.SPLIT, AnalyticsGroupBy.SPLIT_PAIR) or bool(filters.splits)


def _refuse_reserved(kind: AnalyticsScopeKind) -> None:
    if kind is AnalyticsScopeKind.VIEW:
        raise AnalyticsScopeUnsupported("the 'view' analytics scope is reserved and not served yet")


def _tally(
    members: Iterable[_Member], filters: AnalyticsFilters, group_by: AnalyticsGroupBy | None
) -> tuple[dict[str, int], dict[str, set[UUID]]]:
    classes = set(filters.classes)
    kinds = {str(kind) for kind in filters.geometry_kinds}
    splits = set(filters.splits)
    counts: dict[str, int] = {}
    assets: dict[str, set[UUID]] = {}
    for member in members:
        if splits and member.fold not in splits:
            continue
        for label in member.labels:
            if classes and label.label_class not in classes:
                continue
            if kinds and label.geometry_kind not in kinds:
                continue
            if group_by is AnalyticsGroupBy.CLASS:
                key = label.label_class
            elif group_by is AnalyticsGroupBy.GEOMETRY_KIND:
                key = label.geometry_kind
            else:
                key = member.fold or ""
            counts[key] = counts.get(key, 0) + 1
            assets.setdefault(key, set()).add(member.asset_id)
    return counts, assets


def _bound(query: AnalyticsQuery, params: str) -> str:
    return encode_token(
        {
            "kind": str(query.scope.kind),
            "id": str(query.scope.id),
            "metric": str(query.metric),
            "p": params,
        }
    ).rpartition(".")[2]


def _cursor(after: str, params: str, revision: str) -> str:
    return encode_token({"after": after, "params": params, "revision": revision})


def _read_cursor(cursor: str | None, params: str) -> tuple[str, str] | None:
    """The cursor's ``(after, revision)``, refusing one malformed or minted for other parameters."""
    if cursor is None:
        return None
    document = decode_token(cursor)
    if (
        not isinstance(document, dict)
        or set(document) != {"after", "params", "revision"}
        or not isinstance(document["after"], str)
        or not isinstance(document["revision"], str)
        or document["params"] != params
    ):
        raise AnalyticsTokenInvalid("the cursor is malformed or belongs to another query")
    return document["after"], document["revision"]


def _check_cursor(cursor: tuple[str, str] | None, revision: str) -> None:
    if cursor is not None and cursor[1] != revision:
        raise AnalyticsSelectionStale("the scope's evidence changed since this cursor was issued")
