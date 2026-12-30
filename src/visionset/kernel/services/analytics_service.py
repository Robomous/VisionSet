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

A selection token re-derives its occurrences rather than naming stored rows, and it
is refused when the scope's evidence revision has moved since it was minted. Pages of
one selection share the members the first page derived while nothing is committed to
the workspace in between.

A dataset's default answers are read from where ``AnalyticsRefreshService`` keeps them, when they
are there for the dataset as it is now, and are otherwise measured. Nothing here keeps one.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from typing import Final
from uuid import UUID

from visionset.kernel.domain import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_DEFAULT_LIMIT,
    ANALYTICS_MAX_SELECTION_DEPTH,
    ANALYTICS_MAX_TOKEN_LENGTH,
    AnalyticsBucket,
    AnalyticsComparison,
    AnalyticsComparisonQuery,
    AnalyticsComparisonSide,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMetricInfo,
    AnalyticsMode,
    AnalyticsOverlap,
    AnalyticsProvenance,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScope,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    AnalyticsStatus,
    ComparisonSideRef,
    EmbeddingModel,
    EmbeddingVector,
    GeometryThresholds,
    OccurrencePage,
    OccurrenceRef,
    OverlapPart,
    OverlapPayload,
    PreviewScopeKind,
    SelectionPayload,
    SelectionRef,
    overlap_token,
    read_overlap,
    read_preview_token,
    read_selection,
    selection_token,
)
from visionset.kernel.domain.near_pairs import NearPairs
from visionset.kernel.errors import (
    AnalyticsComparisonRefused,
    AnalyticsScopeUnsupported,
    AnalyticsSelectionStale,
    AnalyticsTokenInvalid,
)
from visionset.kernel.services import _analytics_review as review
from visionset.kernel.services._analytics_answers import (
    KEPT_QUERIES,
    KeptAnswers,
    flags_of,
    kept_params,
    measure_of,
    params_of,
    version_of,
)
from visionset.kernel.services._analytics_comparison import (
    SideFacts,
    deltas,
    incompatibilities,
)
from visionset.kernel.services._analytics_composition import AnswerTable, answer, page_after
from visionset.kernel.services._analytics_curation import (
    EMBEDDING_SCORES,
    IMAGE_SCORES,
    SCORE_GROUPINGS,
    compares_vectors,
    curation_digest,
    curation_refusal,
    reads_pixels,
    reads_vectors,
)
from visionset.kernel.services._analytics_geometry import (
    GEOMETRY_GROUPINGS,
    anomaly_thresholds,
)
from visionset.kernel.services._analytics_scores import measure as measure_curation
from visionset.kernel.services._analytics_similarity import Judged
from visionset.kernel.services._preview_evidence import placed_occurrences
from visionset.kernel.services._scope_evidence import (
    NO_SPLITS,
    Evidence,
    Member,
    Reads,
    ScopeEvidence,
    Window,
    check_cursor,
    needs_folds,
    read_cursor,
    refuse_reserved,
)
from visionset.kernel.services._scope_evidence import bound as bound_of
from visionset.kernel.services._scope_evidence import cursor as cursor_of
from visionset.kernel.services.dataset_service import DatasetService
from visionset.kernel.services.embedding_service import EmbeddingService
from visionset.kernel.services.quality_service import QualityService
from visionset.kernel.services.release_service import ReleaseService
from visionset.kernel.services.schema_service import SchemaService
from visionset.kernel.services.selection_cache import SelectionMembers
from visionset.kernel.services.vector_comparison_service import (
    HeldVectors,
    VectorComparisonService,
)
from visionset.kernel.services.workspace_service import WorkspaceService

_NOT_YET = "not computed by this build yet"

CATALOGUE: Final[tuple[AnalyticsMetricInfo, ...]] = (
    AnalyticsMetricInfo(
        name=AnalyticsMetric.CLASS_COUNTS,
        unit="annotations",
        group_by=(AnalyticsGroupBy.CLASS, AnalyticsGroupBy.GEOMETRY_KIND, AnalyticsGroupBy.SPLIT),
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.GEOMETRY_DISTRIBUTION,
        unit="annotations",
        group_by=GEOMETRY_GROUPINGS,
        available=True,
    ),
    *(
        AnalyticsMetricInfo(name=metric, unit=unit, group_by=(), available=False, reason=_NOT_YET)
        for metric, unit in ((AnalyticsMetric.COMPARISON, "annotations"),)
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
        AnalyticsMetricInfo(name=metric, unit="assets", group_by=(), available=True)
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
    AnalyticsMetricInfo(
        name=AnalyticsMetric.IMAGE_QUALITY_DISTRIBUTION,
        unit="images",
        group_by=IMAGE_SCORES,
        available=True,
    ),
    AnalyticsMetricInfo(
        name=AnalyticsMetric.EMBEDDING_SCORE_DISTRIBUTION,
        unit="assets",
        group_by=EMBEDDING_SCORES,
        available=True,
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
_TOO_LONG = (
    "the comparison's tokens nest each side's selection token and would exceed "
    f"{ANALYTICS_MAX_TOKEN_LENGTH} characters"
)
_TOO_DEEP = f"the selection token nests more than {ANALYTICS_MAX_SELECTION_DEPTH} tokens"
_SIDE_TOO_DEEP = (
    f"a comparison side's selection token may nest at most {ANALYTICS_MAX_SELECTION_DEPTH - 1} "
    "tokens, so the tokens the comparison nests it in still resolve"
)
#: The length of each scope kind's evidence revision: a release's id, a trunk's digest.
_REVISION_LENGTH: Final = {AnalyticsScopeKind.RELEASE: 36, AnalyticsScopeKind.DATASET: 64}


_ANOMALY: Final = AnalyticsGroupBy.GEOMETRY_ANOMALY

_PREVIEWED: Final[Mapping[PreviewScopeKind, str]] = {
    PreviewScopeKind.INGEST: "an ingest attempt",
    PreviewScopeKind.BATCH: "a batch",
    PreviewScopeKind.SPLIT: "a proposed split",
    PreviewScopeKind.EXPORT: "an export",
}


class AnalyticsService:
    """The analytics catalogue, queries, and selection tokens over one workspace."""

    def __init__(self, workspace: WorkspaceService) -> None:
        self._workspace = workspace
        self._datasets = DatasetService(workspace)
        self._releases = ReleaseService(workspace)
        self._quality = QualityService(workspace)
        self._embeddings = EmbeddingService(workspace)
        self._comparisons = VectorComparisonService(workspace)
        self._schemas = SchemaService(workspace)
        self._scopes = ScopeEvidence(workspace)
        self._kept = KeptAnswers(workspace)

    def list_metrics(self, scope: AnalyticsScopeRef) -> tuple[AnalyticsMetricInfo, ...]:
        """Every metric in the catalogue, served or not, for a scope that exists.

        Raises:
            AnalyticsScopeUnsupported: the scope kind is ``view``.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
        """
        refuse_reserved(scope.kind)
        if scope.kind is AnalyticsScopeKind.DATASET:
            self._datasets.get(scope.id)
        else:
            self._releases.get(scope.id)
        return CATALOGUE

    def query(self, query: AnalyticsQuery) -> AnalyticsResult:
        """Measure one metric over one scope. Never infers, never writes, whatever the mode.

        A metric this build does not compute, a split grouping or filter over a
        scope without folds, image signals or measurements over images with no kept measurement
        in ``read`` mode, or over more of them than ``ANALYTICS_MAX_DECODED_IMAGES``,
        ``diversity`` or embedding scores without an ``embedding_model``, or ``diversity`` or
        embedding scores over more current vectors than ``ANALYTICS_MAX_COMPARED_VECTORS``, is
        ``status=unavailable`` with a reason, not an error. ``diversity`` and ``split_leakage``
        answer over any number of vectors once ``VectorComparisonService`` keeps a comparison of
        all of the scope's. Without one, ``split_leakage`` over the bound counts identical
        content alone and says so: its ``coverage.measured`` is 0 and ``reason`` is set. A
        cursor is checked whatever the answer. The model is ignored by a metric that compares no
        vectors. A stored vector that cannot be compared counts as missing.

        An answer ``AnalyticsRefreshService`` keeps for the dataset as it is now is the one
        measuring would give, and its ``computed_at`` is when it was computed.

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
        refuse_reserved(query.scope.kind)
        found = self._stored(query, query.limit)
        return found or self._answer(query, self._evidence(query.scope))

    def query_unpaged(self, query: AnalyticsQuery) -> AnalyticsResult:
        """:meth:`query` with every bucket on one page: ``limit`` and ``cursor`` are ignored.

        Raises:
            As :meth:`query`, but for the cursor.
        """
        refuse_reserved(query.scope.kind)
        unpaged = query.model_copy(update={"cursor": None})
        found = self._stored(unpaged, sys.maxsize)
        return found or self._answer(unpaged, self._evidence(query.scope), paged=False)

    def _stored(self, query: AnalyticsQuery, limit: int) -> AnalyticsResult | None:
        """The kept answer of the dataset as it is now. Reads no member and no label."""
        asked = _asked(query)
        kept = (query.metric, asked.group_by)
        if (
            query.scope.kind is not AnalyticsScopeKind.DATASET
            or kept not in KEPT_QUERIES
            or query.group_by not in (None, asked.group_by)
            or asked.params != kept_params(kept)
        ):
            return None
        with self._workspace.unit_of_work() as uow:
            dataset = self._datasets.require_dataset(uow, query.scope.id)
            mark = uow.evidence_mark(dataset.id)
        revision = self._kept.revision(dataset, mark)
        if revision is None:
            return None
        found = self._kept.answers(dataset, revision, (kept,)).get(kept)
        if found is None:
            return None
        cursor = read_cursor(query.cursor, asked.bound)
        check_cursor(cursor, revision)
        return _paged(
            asked,
            found.table,
            revision=revision,
            computed_at=found.computed_at,
            after=None if cursor is None else cursor[0],
            limit=limit,
        )

    def _answer(
        self,
        query: AnalyticsQuery,
        evidence: Evidence,
        within: str | None = None,
        *,
        paged: bool = True,
    ) -> AnalyticsResult:
        limit = query.limit if paged else sys.maxsize
        asked = _asked(query)
        info, group_by, model, flags = asked.info, asked.group_by, asked.model, asked.flags
        computed_at = datetime.now(UTC)
        scope = _scope(query, evidence.revision, computed_at)
        cursor = read_cursor(query.cursor, asked.bound)
        after = None if cursor is None else cursor[0]
        if model is None:
            check_cursor(cursor, evidence.revision)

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
        if needs_folds(group_by, query.filters) and not evidence.has_folds:
            return unavailable(NO_SPLITS)
        if refusal := curation_refusal(group_by, model):
            return unavailable(refusal)
        if refusal := review.unanswerable(query.metric, scope.kind):
            return unavailable(refusal)

        measure = measure_of(query.metric, flags)
        if measure is not None:
            found = measure(evidence.members, query.filters, group_by, query.bins)
            return _paged(
                asked,
                AnswerTable.of(found),
                revision=evidence.revision,
                computed_at=computed_at,
                after=after,
                limit=limit,
                within=within,
            )
        curated = measure_curation(
            self._quality,
            evidence.members,
            query.filters,
            group_by,
            model=model,
            vectors=self._vectors(evidence),
            bins=query.bins,
            project_id=evidence.project_id,
            mode=query.mode,
        )
        assert curated is not None
        revision = evidence.revision
        if curated.vectors is not None:
            revision = f"{evidence.revision}+{curated.vectors}"
            scope = scope.model_copy(update={"evidence_revision": revision})
        if curated.refusal is not None:
            return unavailable(curated.refusal, revision)
        if model is not None:
            check_cursor(cursor, revision)
        counts, assets = curated.counts, curated.assets
        keys = tuple(sorted(counts)) if curated.order is None else curated.order
        rows, more = page_after(keys, after, limit, by_key=curated.order is None)
        page = [keys[row] for row in rows]

        def selection(bucket: str | None, asset_count: int) -> SelectionRef:
            return _selection(
                asked,
                evidence.revision,
                bucket,
                asset_count,
                within=within,
                vectors=curated.vectors if reads_vectors(group_by, bucket) else None,
                measured=curated.measured,
            )

        everything = set[UUID]().union(*assets.values())
        return AnalyticsResult(
            scope=scope,
            metric=query.metric,
            status=AnalyticsStatus.AVAILABLE,
            reason=curated.reason,
            unit=info.unit,
            group_by=group_by,
            denominator=curated.denominator,
            coverage=curated.coverage,
            provenance=AnalyticsProvenance(
                algorithm=str(query.metric),
                version=curated.version,
                params_hash=asked.params,
                thresholds=curated.thresholds,
                embedding_model=curated.embedding_model,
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
            histogram=curated.histogram,
            next_cursor=cursor_of(page[-1], asked.bound, revision) if more else None,
            selection=selection(None, len(everything)),
        )

    def resolve_selection(
        self, token: str, *, limit: int = ANALYTICS_DEFAULT_LIMIT, offset: int = 0
    ) -> OccurrencePage:
        """The occurrences behind a selection token, ordered by source then position.

        Sources come in registration order. Assets with no occurrence follow, by asset id.

        An asset reached at two frame occurrences appears once per occurrence; an
        asset with none appears once with ``occurrence_id`` null.

        Raises:
            AnalyticsTokenInvalid: the token is malformed, too long, altered, nests more than
                ``ANALYTICS_MAX_SELECTION_DEPTH`` tokens, or names a
                metric, grouping or filter its scope cannot answer, such as a signal bucket
                over more unmeasured images than ``ANALYTICS_MAX_DECODED_IMAGES``, a vector
                bucket over more current vectors than ``ANALYTICS_MAX_COMPARED_VECTORS`` whose
                comparison is not kept, or a ``diversity`` selection naming no model.
            AnalyticsScopeUnsupported: the token names a ``view`` scope, or is a preview's.
            AnalyticsSelectionStale: the scope's evidence revision, the metric's thresholds or
                algorithm version, or the stored vectors it compared moved since the token was
                minted, or a leakage selection that compared none was minted before their
                comparison was kept, checked before the vector bound; or the images an
                image-measurement bin measured, or their values, changed.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            EmbeddingNotFound: a vector listed for a member was removed before it was read.
            WorkspaceCorrupt: a member names a missing asset, a manifest is unreadable, or a
                stored vector's blob is gone or does not match its descriptor.
        """
        window = Window(limit=limit, offset=offset)
        found = self._members(token)
        return OccurrencePage(
            items=found.occurrences[window.offset : window.offset + window.limit],
            total=len(found.occurrences),
            assets=found.assets,
        )

    def _members(self, token: str) -> SelectionMembers:
        """The token's members, from the last page's while nothing was committed since.

        The marker is taken before the evidence is read, so a commit during the read leaves an
        entry that no later marker matches.
        """
        _nesting(token)
        algorithms = _algorithms(token)
        marker = self._workspace.metadata_store.change_marker()
        reusable = algorithms is not None and marker is not None
        key = (token, *(algorithms or ()))
        held = self._workspace.selections.get(key, marker) if reusable else None
        if held is None:
            refs = tuple(self._resolved(token))
            held = SelectionMembers(refs, len({ref.asset_id for ref in refs}))
            if reusable:
                self._workspace.selections.keep(key, marker, held)
        return held

    def occurrences(self, token: str) -> tuple[OccurrenceRef, ...]:
        """Every occurrence behind a selection token, ordered by asset then occurrence id.

        Saved views record this order in their ``result_digest``. Always resolved from the
        evidence as it stands, never from a page's members.

        Raises:
            As :meth:`resolve_selection`, but for the window.
        """
        return tuple(
            sorted(
                self._resolved(token),
                key=lambda ref: (str(ref.asset_id), str(ref.occurrence_id or "")),
            )
        )

    def _resolved(self, token: str) -> list[OccurrenceRef]:
        _nesting(token)
        scope, chosen = self._selected(token, {})
        return self._occurrences(self._project_of(scope), chosen)

    def selected_assets(self, token: str) -> tuple[UUID, frozenset[UUID]]:
        """The dataset a selection token was made over, or its release was cut from, and its assets.

        An asset reached at several frame occurrences is there once.

        Raises:
            As :meth:`resolve_selection`, but for the window.
        """
        _nesting(token)
        scope, chosen = self._selected(token, {})
        if scope.kind is AnalyticsScopeKind.DATASET:
            return scope.id, frozenset(chosen)
        return self._releases.get(scope.id).dataset_id, frozenset(chosen)

    def compare(self, query: AnalyticsComparisonQuery) -> AnalyticsComparison:
        """Measure one metric over two sides, and say whether and how the answers differ.

        A side is a scope or a selection token; a token narrows its own scope to the assets it
        resolves to, and a stale or invalid one fails the whole call. Each side is then answered
        by :meth:`query` unchanged, with every bucket and no cursor, so its bounds, such as
        ``ANALYTICS_MAX_DECODED_IMAGES`` and ``ANALYTICS_MAX_COMPARED_VECTORS``, apply per side;
        a comparison kept for a side's whole scope answers for its token's assets.
        Sides that differ in schema, classes, provenance, denominators or histogram edges, that
        are not both available, or that measured less than their whole scope, are reported as
        incompatibilities and every delta is withheld. So are folds on one side only, when the
        metric, grouping or filters use folds. The tokens a side mints resolve within that side.

        The scopes, projects, nesting and the length of the overlap tokens are judged from the
        tokens alone, before anything is measured. A bucket token is judged by its shortest
        possible form there too, and exactly once it is minted.

        Raises:
            AnalyticsComparisonRefused: the two sides belong to different projects, or not to
                the ``project`` the query names.
            AnalyticsScopeUnsupported: a side, or a token's scope, is a ``view``, or a
                token is a preview's.
            AnalyticsTokenInvalid: a side's token is malformed, too long, altered, nests
                ``ANALYTICS_MAX_SELECTION_DEPTH`` tokens or more, or names what its scope cannot
                answer, or a token the comparison mints would exceed
                ``ANALYTICS_MAX_TOKEN_LENGTH``.
            AnalyticsSelectionStale: a side's token was minted at another evidence revision,
                thresholds, algorithm version or set of stored vectors.
            DatasetNotFound: no such dataset in this workspace.
            ReleaseNotFound: no such release in this workspace.
            EmbeddingNotFound: a vector listed for a member was removed before it was read.
            WorkspaceCorrupt: a member names a missing asset, a manifest is unreadable, or a
                stored vector's blob is gone or does not match its descriptor.
        """
        self._admit(query)
        reads: Reads = {}
        sides = [self._side(side, reads) for side in (query.baseline, query.proposed)]
        (base_scope, base, base_within), (prop_scope, prop, prop_within) = sides
        knobs = query.model_dump(exclude={"baseline", "proposed", "project"})
        baseline = self._answer(
            AnalyticsQuery(scope=base_scope, **knobs), base, base_within, paged=False
        )
        proposed = self._answer(
            AnalyticsQuery(scope=prop_scope, **knobs), prop, prop_within, paged=False
        )
        refused = incompatibilities(
            baseline,
            proposed,
            self._facts(base),
            self._facts(prop),
            uses_folds=needs_folds(baseline.group_by, query.filters),
        )
        mine = ComparisonSideRef(
            kind=base_scope.kind, id=base_scope.id, revision=base.revision, within=base_within
        )
        theirs = ComparisonSideRef(
            kind=prop_scope.kind, id=prop_scope.id, revision=prop.revision, within=prop_within
        )
        held = {member.asset_id for member in base.members}
        other = {member.asset_id for member in prop.members}

        def part(kind: OverlapPart, side: ComparisonSideRef, against: ComparisonSideRef) -> str:
            payload = OverlapPayload(overlap=kind, side=side, other=against)
            return _minted(overlap_token(payload))

        return AnalyticsComparison(
            metric=query.metric,
            baseline=baseline,
            proposed=proposed,
            compatible=not refused,
            incompatibilities=refused,
            deltas=deltas(baseline, proposed, compatible=not refused),
            overlap=AnalyticsOverlap(
                shared=SelectionRef(
                    token=part(OverlapPart.SHARED, mine, theirs), assets=len(held & other)
                ),
                only_baseline=SelectionRef(
                    token=part(OverlapPart.ONLY, mine, theirs), assets=len(held - other)
                ),
                only_proposed=SelectionRef(
                    token=part(OverlapPart.ONLY, theirs, mine), assets=len(other - held)
                ),
            ),
        )

    def _admit(self, query: AnalyticsComparisonQuery) -> None:
        """Refuse what the sides' tokens and scopes alone condemn, before anything is measured."""
        scopes = []
        for side in (query.baseline, query.proposed):
            if side.selection is not None and _nesting(side.selection) >= (
                ANALYTICS_MAX_SELECTION_DEPTH
            ):
                raise AnalyticsTokenInvalid(_SIDE_TOO_DEEP)
            scope = _scope_of(side)
            refuse_reserved(scope.kind)
            scopes.append(scope)
        projects = {self._project_of(scope) for scope in scopes}
        if len(projects) > 1:
            raise AnalyticsComparisonRefused(
                "the two sides belong to different projects; compare sides of one project"
            )
        if query.project is not None and projects != {query.project}:
            raise AnalyticsComparisonRefused(
                "the sides belong to another project than the one named"
            )
        refs = [
            ComparisonSideRef(
                kind=scope.kind,
                id=scope.id,
                revision="0" * _REVISION_LENGTH[scope.kind],
                within=side.selection,
            )
            for scope, side in zip(scopes, (query.baseline, query.proposed), strict=True)
        ]
        flags = (
            query.geometry_thresholds
            if query.metric is AnalyticsMetric.GEOMETRY_DISTRIBUTION and query.group_by is _ANOMALY
            else None
        )
        shortest = [
            overlap_token(OverlapPayload(overlap=OverlapPart.SHARED, side=refs[0], other=refs[1]))
        ]
        for ref in refs:
            if ref.within is not None:
                payload = SelectionPayload(
                    kind=ref.kind,
                    id=ref.id,
                    revision=ref.revision,
                    metric=query.metric,
                    group_by=_ANOMALY if flags else None,
                    bucket=None,
                    filters=query.filters,
                    algorithm=curation_digest(_ANOMALY, None, flags) if flags else None,
                    geometry_thresholds=flags,
                    within=ref.within,
                )
                shortest.append(selection_token(payload))
        for token in shortest:
            _minted(token)

    def _project_of(self, scope: AnalyticsScopeRef) -> UUID:
        if scope.kind is AnalyticsScopeKind.DATASET:
            return self._datasets.get(scope.id).project_id
        return self._datasets.get(self._releases.get(scope.id).dataset_id).project_id

    def _side(
        self, side: AnalyticsComparisonSide, reads: Reads
    ) -> tuple[AnalyticsScopeRef, Evidence, str | None]:
        if side.scope is not None:
            refuse_reserved(side.scope.kind)
            return side.scope, self._read(side.scope, reads), None
        assert side.selection is not None
        scope, chosen = self._selected(side.selection, reads)
        return scope, _narrow(self._read(scope, reads), chosen), side.selection

    def _facts(self, evidence: Evidence) -> SideFacts:
        if evidence.schema_version is not None:
            return SideFacts(evidence.schema_version, evidence.classes, evidence.has_folds)
        with self._workspace.unit_of_work() as uow:
            schema = self._schemas.active(uow, evidence.project_id)
        if schema is None:
            return SideFacts(None, (), evidence.has_folds)
        return SideFacts(
            schema.version, tuple(sorted(one.name for one in schema.classes)), evidence.has_folds
        )

    def _read(self, scope: AnalyticsScopeRef, reads: Reads) -> Evidence:
        return self._scopes.read(scope, reads)

    def _selected(self, token: str, reads: Reads) -> tuple[AnalyticsScopeRef, set[UUID]]:
        """The scope a token names and the exact assets it resolves to."""
        overlap = read_overlap(token)
        if overlap is not None:
            scope, held = self._population(overlap.side, reads)
            _, other = self._population(overlap.other, reads)
            return scope, held & other if overlap.overlap is OverlapPart.SHARED else held - other
        payload = read_selection(token)
        if payload is None:
            raise _not_a_selection(token)
        refuse_reserved(payload.kind)
        info = _INFO[payload.metric]
        group_by = payload.group_by
        answerable = group_by in info.group_by if info.group_by else group_by is None
        if not info.available or not answerable or review.unanswerable(info.name, payload.kind):
            raise AnalyticsTokenInvalid("the selection token names no answerable metric grouping")
        flags = payload.geometry_thresholds
        if (flags is not None) != (group_by is _ANOMALY):
            raise AnalyticsTokenInvalid(
                "the selection token's geometry thresholds do not fit its grouping"
            )
        scope = AnalyticsScopeRef(kind=payload.kind, id=payload.id)
        evidence = self._read(scope, reads)
        if needs_folds(group_by, payload.filters) and not evidence.has_folds:
            raise AnalyticsTokenInvalid("the selection token names splits its scope does not have")
        if curation_refusal(group_by, payload.embedding_model):
            raise AnalyticsTokenInvalid("the selection token names no embedding model to compare")
        if evidence.revision != payload.revision:
            raise AnalyticsSelectionStale(
                f"the {payload.kind}'s evidence changed since this selection was made; query again"
            )
        if payload.algorithm != curation_digest(group_by, payload.embedding_model, flags):
            raise AnalyticsSelectionStale(
                "the metric's thresholds or algorithm changed since this selection was made; "
                "query again"
            )
        if payload.within is not None:
            evidence = self._within(scope, evidence, payload.within, reads)
        measure = measure_of(payload.metric, flags)
        curated = measure_curation(
            self._quality,
            evidence.members,
            payload.filters,
            group_by,
            payload.bucket,
            model=payload.embedding_model,
            vectors=self._vectors(evidence),
            bins=payload.bins or ANALYTICS_DEFAULT_BINS,
            project_id=evidence.project_id,
            mode=AnalyticsMode.COMPUTE,
        )
        if curated is not None and curated.uncompared is not None:
            _refuse_uncompared(payload, curated.uncompared, curated.reason)
        if payload.vectors != (curated.vectors if curated else None):
            raise AnalyticsSelectionStale(
                "the stored embedding vectors changed since this selection was made, or their "
                "comparison can be read now; query again"
            )
        if curated is not None and curated.refusal is not None:
            raise AnalyticsTokenInvalid(curated.refusal)
        if payload.measured != (curated.measured if curated else None):
            raise AnalyticsSelectionStale(
                "the images measured, or what they measured, changed since this selection was "
                "made; query again"
            )
        assets: Mapping[str, Iterable[UUID]]
        if measure is not None:
            bins = payload.bins or ANALYTICS_DEFAULT_BINS
            assets = measure(evidence.members, payload.filters, group_by, bins).assets
        else:
            assert curated is not None
            assets = curated.assets
        if payload.bucket is None:
            return scope, set[UUID]().union(*assets.values())
        return scope, set(assets.get(payload.bucket, ()))

    def _population(
        self, side: ComparisonSideRef, reads: Reads
    ) -> tuple[AnalyticsScopeRef, set[UUID]]:
        """Every asset of one comparison side: its scope's members, narrowed by its token."""
        refuse_reserved(side.kind)
        scope = AnalyticsScopeRef(kind=side.kind, id=side.id)
        evidence = self._read(scope, reads)
        if evidence.revision != side.revision:
            raise AnalyticsSelectionStale(
                f"the {side.kind}'s evidence changed since this comparison was made; compare again"
            )
        if side.within is not None:
            evidence = self._within(scope, evidence, side.within, reads)
        return scope, {member.asset_id for member in evidence.members}

    def _within(
        self, scope: AnalyticsScopeRef, evidence: Evidence, within: str, reads: Reads
    ) -> Evidence:
        named, chosen = self._selected(within, reads)
        if named != scope:
            raise AnalyticsTokenInvalid("the selection token is narrowed by another scope's")
        return _narrow(evidence, chosen)

    def _evidence(self, scope: AnalyticsScopeRef) -> Evidence:
        return self._scopes.of(scope)

    def _vectors(self, evidence: Evidence) -> _StoredVectors:
        everyone = evidence.members if evidence.everyone is None else evidence.everyone
        return _StoredVectors(
            self._workspace, self._embeddings, self._comparisons, evidence.project_id, everyone
        )

    def _occurrences(self, project_id: UUID, chosen: set[UUID]) -> list[OccurrenceRef]:
        with self._workspace.unit_of_work() as uow:
            placed = placed_occurrences(uow, project_id, chosen)
        unplaced = chosen - {ref.asset_id for ref in placed}
        return placed + [OccurrenceRef(asset_id=one) for one in sorted(unplaced, key=str)]


@dataclass(frozen=True)
class _StoredVectors(HeldVectors):
    """The stored vectors of one scope, and the comparison of them all when one is kept."""

    embeddings: EmbeddingService
    comparisons: VectorComparisonService
    project_id: UUID
    scope: Sequence[Member]

    def kept(self, whole: Judged, model: EmbeddingModel) -> NearPairs | None:
        return self.comparisons.kept(self.project_id, whole, model)

    def read(self, asset_id: UUID, key: str) -> EmbeddingVector:
        return self.embeddings.read(self.project_id, asset_id, key)


def _narrow(evidence: Evidence, chosen: set[UUID]) -> Evidence:
    return replace(
        evidence,
        members=tuple(one for one in evidence.members if one.asset_id in chosen),
        everyone=evidence.members if evidence.everyone is None else evidence.everyone,
    )


def _scope_of(side: AnalyticsComparisonSide) -> AnalyticsScopeRef:
    if side.scope is not None:
        return side.scope
    assert side.selection is not None
    overlap = read_overlap(side.selection)
    if overlap is not None:
        return AnalyticsScopeRef(kind=overlap.side.kind, id=overlap.side.id)
    payload = read_selection(side.selection)
    if payload is None:
        raise _not_a_selection(side.selection)
    return AnalyticsScopeRef(kind=payload.kind, id=payload.id)


def _not_a_selection(token: str) -> AnalyticsScopeUnsupported | AnalyticsTokenInvalid:
    """Why a token that reads as no selection is refused: a preview's by name, else as malformed."""
    preview = read_preview_token(token)
    if preview is None:
        return AnalyticsTokenInvalid("the selection token is malformed or was altered")
    return AnalyticsScopeUnsupported(
        f"this token names {_PREVIEWED[preview.request.kind]}, which is not a dataset or a "
        "release; analytics and correction take a selection of one of those"
    )


def _nesting(token: str, depth: int = 1) -> int:
    """How many tokens ``token`` nests, itself included, judged without reading any evidence."""
    if depth > ANALYTICS_MAX_SELECTION_DEPTH:
        raise AnalyticsTokenInvalid(_TOO_DEEP)
    overlap = read_overlap(token)
    if overlap is not None:
        inner = [one.within for one in (overlap.side, overlap.other) if one.within is not None]
    else:
        payload = read_selection(token)
        if payload is None:
            raise _not_a_selection(token)
        inner = [] if payload.within is None else [payload.within]
    return max((_nesting(one, depth + 1) for one in inner), default=depth)


def _algorithms(token: str) -> tuple[str, ...] | None:
    """What every token in ``token`` is judged by now, or ``None`` if a commit is not all that
    can change what it resolves to.

    An image's measurements come from its file, which can go missing. A leakage selection that
    compared no vectors goes stale once their comparison is kept.
    """
    overlap = read_overlap(token)
    if overlap is not None:
        found: tuple[str, ...] = ()
        inner = [one.within for one in (overlap.side, overlap.other)]
    else:
        payload = read_selection(token)
        if payload is None or reads_pixels(payload.group_by, payload.bucket):
            return None
        if (
            payload.embedding_model is not None
            and payload.vectors is None
            and reads_vectors(payload.group_by, payload.bucket)
        ):
            return None
        digest = curation_digest(
            payload.group_by, payload.embedding_model, payload.geometry_thresholds
        )
        found = (digest or "",)
        inner = [payload.within]
    for one in inner:
        if one is not None:
            nested = _algorithms(one)
            if nested is None:
                return None
            found += nested
    return found


def _refuse_uncompared(payload: SelectionPayload, digest: str, reason: str | None) -> None:
    """Refuse a selection of compared vectors that are no longer kept compared, or it would
    resolve to the exact-hash groups alone. One of other vectors is stale instead."""
    if payload.vectors == digest or (payload.vectors is None and payload.bucket is not None):
        raise AnalyticsTokenInvalid(f"the selection needs compared vectors; {reason}")


def _minted(token: str) -> str:
    if len(token) > ANALYTICS_MAX_TOKEN_LENGTH:
        raise AnalyticsTokenInvalid(_TOO_LONG)
    return token


@dataclass(frozen=True)
class _Asked:
    """A query with its grouping, and what that grouping reads or judges by, resolved."""

    query: AnalyticsQuery
    info: AnalyticsMetricInfo
    group_by: AnalyticsGroupBy | None
    model: EmbeddingModel | None
    flags: GeometryThresholds | None
    params: str

    @property
    def bound(self) -> str:
        """What a cursor of this query is bound to."""
        return bound_of(
            {
                "kind": str(self.query.scope.kind),
                "id": str(self.query.scope.id),
                "metric": str(self.query.metric),
                "p": self.params,
            }
        )


def _asked(query: AnalyticsQuery) -> _Asked:
    info = _INFO[query.metric]
    group_by = (query.group_by or info.group_by[0]) if info.group_by else None
    model = query.embedding_model if compares_vectors(group_by) else None
    flags = flags_of(group_by, query.geometry_thresholds)
    return _Asked(query, info, group_by, model, flags, params_of(query, group_by, model, flags))


def _scope(query: AnalyticsQuery, revision: str, computed_at: datetime) -> AnalyticsScope:
    return AnalyticsScope(
        kind=query.scope.kind,
        id=query.scope.id,
        evidence_revision=revision,
        computed_at=computed_at,
    )


def _paged(
    asked: _Asked,
    table: AnswerTable,
    *,
    revision: str,
    computed_at: datetime,
    after: str | None,
    limit: int,
    within: str | None = None,
) -> AnalyticsResult:
    """One page of a measured or a stored table, its tokens and cursor minted here."""
    query, flags = asked.query, asked.flags
    return answer(
        table,
        scope=_scope(query, revision, computed_at),
        metric=query.metric,
        unit=asked.info.unit,
        group_by=asked.group_by,
        provenance=AnalyticsProvenance(
            algorithm=str(query.metric),
            version=version_of(query.metric),
            params_hash=asked.params,
            thresholds=None if flags is None else anomaly_thresholds(flags),
        ),
        after=after,
        limit=limit,
        selection=partial(_selection, asked, revision, within=within),
        cursor=lambda last: cursor_of(last, asked.bound, revision),
    )


def _selection(
    asked: _Asked,
    revision: str,
    bucket: str | None,
    asset_count: int,
    *,
    within: str | None,
    vectors: str | None = None,
    measured: str | None = None,
) -> SelectionRef:
    query, group_by = asked.query, asked.group_by
    payload = SelectionPayload(
        kind=query.scope.kind,
        id=query.scope.id,
        revision=revision,
        metric=query.metric,
        group_by=group_by,
        bucket=bucket,
        filters=query.filters,
        bins=query.bins if _binned(query.metric, group_by) else None,
        algorithm=curation_digest(group_by, asked.model, asked.flags),
        embedding_model=asked.model,
        vectors=vectors,
        measured=measured,
        geometry_thresholds=asked.flags,
        within=within,
    )
    return SelectionRef(token=_minted(selection_token(payload)), assets=asset_count)


def _binned(metric: AnalyticsMetric, group_by: AnalyticsGroupBy | None) -> bool:
    """Whether a selection token carries the bins. One of ``class_counts`` never did."""
    if metric is AnalyticsMetric.CLASS_COUNTS:
        return False
    return measure_of(metric, None) is not None or group_by in SCORE_GROUPINGS
