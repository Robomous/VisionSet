# usage: from visionset.kernel.domain import CurationViewSpec, normalize_curation_spec
"""Saved curation views: a named, versioned query over curation evidence, and its review state.

A view belongs to one project and holds immutable revisions. Each revision records a
:class:`CurationViewSpec` - which curation computation to run (its ``kind``), over which scope,
with which filters, sort, thresholds, weights, seed and kind-specific parameters, and the
embedding model it reads, if any - and its ``mode``:

- ``query``: a rerunnable recipe. Running it records a new revision holding the result.
- ``frozen``: the ordered result captured once, with the evidence digests it was computed at.

The five kinds wrap computations the kernel already has, and their parameters are validated by
those computations' own query models, so a view can never ask for something they would refuse:

- ``analytics_selection``: the occurrences behind one analytics bucket, or behind everything
  a metric counted (``AnalyticsQuery`` and its selection token).
- ``review_queue``: the analytics review queue, re-ranked by per-reason ``weights``.
- ``subset_preview``: a diverse subset preview of the trunk's stored vectors.
- ``near_duplicates``: exact and near-duplicate groups.
- ``split_leakage``: pairs of a release's assets across folds.

A spec is normalized before it is stored: every default is written out, so a stored spec means
the same thing whatever later builds choose as defaults, and two equal specs have the same
canonical bytes and digest. Per-item review status is bookkeeping on the view: nothing here
reads or writes an annotation, asset progress, a batch, a job or a release.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any, Final
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from visionset.kernel.domain.analytics import (
    ANALYTICS_DEFAULT_BINS,
    ANALYTICS_MAX_LIMIT,
    AnalyticsFilters,
    AnalyticsGroupBy,
    AnalyticsMetric,
    AnalyticsMode,
    AnalyticsQuery,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    GeometryThresholds,
)
from visionset.kernel.domain.embedding import EmbeddingModel, EmbeddingSubjectKind
from visionset.kernel.domain.embedding_region import DEFAULT_REGION_EXTRACTION, RegionExtraction
from visionset.kernel.domain.embedding_subsets import SubsetMethod, SubsetParameters
from visionset.kernel.domain.near_duplicates import (
    NEAR_DUPLICATE_DEFAULT_CANDIDATES,
    NEAR_DUPLICATE_DEFAULT_LIMIT,
    NEAR_DUPLICATE_DEFAULT_THRESHOLD,
    NearDuplicateQuery,
)
from visionset.kernel.domain.release import canonical_bytes, sha256_hex
from visionset.kernel.domain.split_leakage import SplitLeakageEvidence, SplitLeakageQuery
from visionset.kernel.errors import CurationViewSpecInvalid, VisionSetError

CURATION_VIEW_SPEC_VERSION: Final = 1
"""Bumped when a spec field or a kind's parameter is removed, renamed or changes meaning."""

CURATION_VIEW_MAX_ITEMS: Final = 10_000
"""The most items one revision stores; a larger result is refused, never truncated."""

CURATION_VIEW_DEFAULT_LIMIT: Final = 50
CURATION_VIEW_MAX_LIMIT: Final = 500
CURATION_VIEW_MAX_WEIGHT: Final = 100.0
CURATION_BUCKET_MAX_LENGTH: Final = 255
"""The longest bucket key a spec names: the wire's text bound, which a class name also keeps."""

REVIEW_QUEUE_REASONS: Final = ("duplicate", "low_confidence", "unreviewed_model")
"""The review queue's reasons, in the analytics review queue's own words."""

SIMILARITY: Final = "similarity"
"""The one threshold the vector kinds take: the lowest cosine of a near pair."""


class CurationViewKind(StrEnum):
    """Which curation computation a view runs."""

    ANALYTICS_SELECTION = "analytics_selection"
    REVIEW_QUEUE = "review_queue"
    SUBSET_PREVIEW = "subset_preview"
    NEAR_DUPLICATES = "near_duplicates"
    SPLIT_LEAKAGE = "split_leakage"


class CurationViewMode(StrEnum):
    """``query`` is rerun on request; ``frozen`` keeps the result it captured."""

    QUERY = "query"
    FROZEN = "frozen"


class CurationSort(StrEnum):
    """``ranked`` keeps the computation's own order; ``asset`` orders by asset, then occurrence."""

    RANKED = "ranked"
    ASSET = "asset"


class CurationItemStatus(StrEnum):
    """Where an item stands in a person's review of the view. Recorded on the view only."""

    PENDING = "pending"
    REVIEWED = "reviewed"
    SKIPPED = "skipped"


class CurationFreshness(StrEnum):
    """How stored evidence compares with the evidence now.

    ``missing`` is evidence that was never captured or can no longer be read, such as a
    revision never run or a scope that is gone.
    """

    FRESH = "fresh"
    STALE = "stale"
    MISSING = "missing"


CurationParameter = bool | int | float | str | list[str] | None


class CurationViewSpec(BaseModel):
    """What a view runs. Only the fields its ``kind`` reads may be set.

    ``thresholds`` and ``weights`` are named numbers, ``parameters`` the kind's other knobs; an
    unnamed one takes its default and an unknown one is refused. See
    :func:`normalize_curation_spec`.
    """

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    version: int = CURATION_VIEW_SPEC_VERSION
    kind: CurationViewKind
    scope: AnalyticsScopeRef
    filters: AnalyticsFilters = AnalyticsFilters()
    sort: CurationSort = CurationSort.RANKED
    thresholds: dict[str, float] = Field(default_factory=dict)
    weights: dict[str, float] = Field(default_factory=dict)
    seed: int | None = None
    parameters: dict[str, CurationParameter] = Field(default_factory=dict)
    embedding_model: EmbeddingModel | None = None


class CurationView(BaseModel):
    """A named view of one project. ``revisions`` counts its revisions, the newest last."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    project_id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
    revisions: int = Field(default=0, ge=0)


class CurationCoverage(BaseModel):
    """How much of its scope a vector comparison read.

    ``vectors`` counts the vectors compared and ``unembedded`` the scope's subjects holding none
    that could be, about which the result says nothing. ``saturated`` counts the vectors whose
    last retrieved candidate still cleared the threshold, so more pairs may exist than were found.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    vectors: int = Field(ge=1)
    unembedded: int = Field(ge=0)
    saturated: int = Field(default=0, ge=0)


class CurationViewRevision(BaseModel):
    """One immutable revision of a view.

    ``evidence`` maps each evidence component to the digest it had when the result was
    computed; it and ``result_digest`` are ``None`` for a query revision never run. ``coverage``
    is ``None`` then too, for a result that does not depend on comparing vectors, and for one
    stored before coverage was recorded.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    view_id: UUID
    number: int = Field(ge=1)
    mode: CurationViewMode
    spec: CurationViewSpec
    spec_digest: str
    evidence: dict[str, str] | None = None
    result_digest: str | None = None
    coverage: CurationCoverage | None = None
    items: int = Field(default=0, ge=0)
    created_at: datetime


class CurationItem(BaseModel):
    """One item of a revision's result, at its 0-based ``position``.

    ``key`` is stable across reruns for the same subject, so a review status carries over to a
    newer revision holding the same key. ``related_asset_id`` is the other asset of a pair.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    position: int = Field(ge=0)
    key: str = Field(min_length=1)
    asset_id: UUID
    occurrence_id: UUID | None = None
    annotation_id: UUID | None = None
    related_asset_id: UUID | None = None
    group: str | None = None
    score: float | None = None
    status: CurationItemStatus = CurationItemStatus.PENDING
    status_at: datetime | None = None


class CurationEvidenceCheck(BaseModel):
    """One evidence component of a revision: what it was, what it is, and how they compare."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    component: str
    status: CurationFreshness
    stored: str | None
    current: str | None


class CurationViewState(BaseModel):
    """A view and one of its revisions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    view: CurationView
    revision: CurationViewRevision


class CurationViewDetail(BaseModel):
    """A view, one revision, its evidence compared with now, and one page of its items."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    view: CurationView
    revision: CurationViewRevision
    freshness: CurationFreshness
    evidence: tuple[CurationEvidenceCheck, ...]
    counts: dict[CurationItemStatus, int]
    items: tuple[CurationItem, ...]
    total: int = Field(ge=0)


def overall_freshness(checks: Sequence[CurationEvidenceCheck]) -> CurationFreshness:
    """``missing`` if any component is, else ``stale`` if any is, else ``fresh``."""
    statuses = {check.status for check in checks}
    if CurationFreshness.MISSING in statuses:
        return CurationFreshness.MISSING
    if CurationFreshness.STALE in statuses:
        return CurationFreshness.STALE
    return CurationFreshness.FRESH


def compare_evidence(
    stored: Mapping[str, str] | None, current: Mapping[str, str | None]
) -> tuple[CurationEvidenceCheck, ...]:
    """Each component of ``current``, in its order, against what ``stored`` recorded."""
    checks = []
    for component, now in current.items():
        then = None if stored is None else stored.get(component)
        if then is None or now is None:
            status = CurationFreshness.MISSING
        elif then == now:
            status = CurationFreshness.FRESH
        else:
            status = CurationFreshness.STALE
        checks.append(
            CurationEvidenceCheck(component=component, status=status, stored=then, current=now)
        )
    return tuple(checks)


def spec_digest(spec: CurationViewSpec) -> str:
    """The SHA-256 of the spec's canonical bytes, the manifest's encoding."""
    return sha256_hex(canonical_bytes(spec))


def result_digest(items: Sequence[CurationItem]) -> str:
    """The SHA-256 of the ordered result, review status excluded."""
    lines = [
        [
            one.position,
            one.key,
            str(one.asset_id),
            None if one.occurrence_id is None else str(one.occurrence_id),
            None if one.annotation_id is None else str(one.annotation_id),
            None if one.related_asset_id is None else str(one.related_asset_id),
            one.group,
            one.score,
        ]
        for one in items
    ]
    return sha256_hex(_Lines(lines=lines).model_dump_json().encode("utf-8"))


class _Lines(BaseModel):
    lines: list[list[Any]]


def sorted_items(items: Sequence[CurationItem], sort: CurationSort) -> list[CurationItem]:
    """The items in ``sort`` order, renumbered from 0. ``ranked`` keeps them as given."""
    ordered = list(items)
    if sort is CurationSort.ASSET:
        ordered.sort(key=lambda one: (str(one.asset_id), str(one.occurrence_id or ""), one.key))
    return [one.model_copy(update={"position": index}) for index, one in enumerate(ordered)]


@dataclass(frozen=True)
class _Rule:
    scopes: frozenset[AnalyticsScopeKind]
    model: str
    filters: bool = False
    seeded: bool = False
    required: frozenset[str] = frozenset()
    parameters: Mapping[str, CurationParameter] = field(default_factory=dict)
    thresholds: Mapping[str, float] = field(default_factory=dict)
    weights: Mapping[str, float] = field(default_factory=dict)


_EXTRACTION: Final[Mapping[str, CurationParameter]] = DEFAULT_REGION_EXTRACTION.model_dump()
_BOTH: Final = frozenset({AnalyticsScopeKind.DATASET, AnalyticsScopeKind.RELEASE})
_DATASET: Final = frozenset({AnalyticsScopeKind.DATASET})
_RELEASE: Final = frozenset({AnalyticsScopeKind.RELEASE})
_REQUIRED: Final = "required"
_OPTIONAL: Final = "optional"
_NONE: Final = "none"

RULES: Final[Mapping[CurationViewKind, _Rule]] = {
    CurationViewKind.ANALYTICS_SELECTION: _Rule(
        scopes=_BOTH,
        model=_OPTIONAL,
        filters=True,
        required=frozenset({"metric"}),
        parameters={
            "metric": None,
            "group_by": None,
            "bucket": None,
            "bins": ANALYTICS_DEFAULT_BINS,
            "mode": AnalyticsMode.READ.value,
        },
    ),
    CurationViewKind.REVIEW_QUEUE: _Rule(
        scopes=_DATASET,
        model=_NONE,
        filters=True,
        weights=dict.fromkeys(REVIEW_QUEUE_REASONS, 1.0),
    ),
    CurationViewKind.SUBSET_PREVIEW: _Rule(
        scopes=_DATASET,
        model=_REQUIRED,
        seeded=True,
        required=frozenset({"budget"}),
        parameters={
            "budget": None,
            "method": SubsetMethod.KCENTER.value,
            "min_per_class": None,
            "max_per_class": None,
            "subject": EmbeddingSubjectKind.ASSET.value,
            **_EXTRACTION,
        },
    ),
    CurationViewKind.NEAR_DUPLICATES: _Rule(
        scopes=_BOTH,
        model=_REQUIRED,
        parameters={
            "subject": EmbeddingSubjectKind.ASSET.value,
            "candidates": NEAR_DUPLICATE_DEFAULT_CANDIDATES,
            "limit": NEAR_DUPLICATE_DEFAULT_LIMIT,
            **_EXTRACTION,
        },
        thresholds={SIMILARITY: NEAR_DUPLICATE_DEFAULT_THRESHOLD},
    ),
    CurationViewKind.SPLIT_LEAKAGE: _Rule(
        scopes=_RELEASE,
        model=_OPTIONAL,
        parameters={
            "candidates": NEAR_DUPLICATE_DEFAULT_CANDIDATES,
            "limit": NEAR_DUPLICATE_DEFAULT_LIMIT,
            "evidence": [one.value for one in SplitLeakageEvidence],
        },
        thresholds={SIMILARITY: NEAR_DUPLICATE_DEFAULT_THRESHOLD},
    ),
}


def needs_model(kind: CurationViewKind) -> bool:
    """Whether a spec of ``kind`` must name an embedding model."""
    return RULES[kind].model == _REQUIRED


def normalize_curation_spec(spec: CurationViewSpec) -> CurationViewSpec:
    """``spec`` with every default written out and each value in its canonical form.

    Validated by the query model the kind runs: ``AnalyticsQuery``, ``SubsetParameters`` with
    ``RegionExtraction``, ``NearDuplicateQuery`` or ``SplitLeakageQuery``. Normalizing a
    normalized spec changes nothing.

    Raises:
        CurationViewSpecInvalid: another spec version, a scope kind or a field the kind does
            not read, an unknown or missing name, a missing or unwanted embedding model, or a
            value its query model refuses.
    """
    rule = RULES[spec.kind]
    if spec.version != CURATION_VIEW_SPEC_VERSION:
        raise CurationViewSpecInvalid(
            f"spec version {spec.version} is not served; this build reads version "
            f"{CURATION_VIEW_SPEC_VERSION}"
        )
    if spec.scope.kind not in rule.scopes:
        allowed = " or ".join(sorted(one.value for one in rule.scopes))
        raise CurationViewSpecInvalid(
            f"a {spec.kind} view reads a {allowed}, not a {spec.scope.kind}"
        )
    if not rule.filters and spec.filters != AnalyticsFilters():
        raise CurationViewSpecInvalid(
            f"a {spec.kind} view takes no class, geometry or split filter"
        )
    if spec.seed is not None and not rule.seeded:
        raise CurationViewSpecInvalid(f"a {spec.kind} view takes no seed")
    if rule.model == _REQUIRED and spec.embedding_model is None:
        raise CurationViewSpecInvalid(f"a {spec.kind} view needs an embedding model")
    if rule.model == _NONE and spec.embedding_model is not None:
        raise CurationViewSpecInvalid(f"a {spec.kind} view reads no embedding model")
    parameters = _merged("parameter", spec.parameters, rule.parameters)
    missing = sorted(name for name in rule.required if parameters.get(name) is None)
    if missing:
        raise CurationViewSpecInvalid(f"a {spec.kind} view needs {', '.join(missing)}")
    thresholds = _merged(
        "threshold", spec.thresholds, {**rule.thresholds, **_grouping_thresholds(spec, parameters)}
    )
    weights = _merged("weight", spec.weights, rule.weights)
    seed = (spec.seed if spec.seed is not None else 0) if rule.seeded else None
    drafted = spec.model_copy(
        update={
            "parameters": parameters,
            "thresholds": thresholds,
            "weights": weights,
            "seed": seed,
        }
    )
    try:
        canonical = _CANONICAL[spec.kind](drafted)
    except (ValidationError, VisionSetError, TypeError, ValueError) as exc:
        raise CurationViewSpecInvalid(f"the {spec.kind} spec is refused: {_reason(exc)}") from exc
    return CurationViewSpec.model_validate(
        drafted.model_copy(update={"parameters": canonical}).model_dump(mode="json")
    )


def analytics_query(spec: CurationViewSpec) -> AnalyticsQuery:
    """The analytics query an ``analytics_selection`` or ``review_queue`` spec runs."""
    if spec.kind is CurationViewKind.REVIEW_QUEUE:
        return AnalyticsQuery(
            scope=spec.scope,
            metric=AnalyticsMetric.REVIEW_QUEUE,
            filters=spec.filters,
            limit=ANALYTICS_MAX_LIMIT,
        )
    given = spec.parameters
    return AnalyticsQuery.model_validate(
        {
            "scope": spec.scope,
            "metric": given["metric"],
            "filters": spec.filters,
            "group_by": given["group_by"],
            "bins": given["bins"],
            "mode": given["mode"],
            "embedding_model": spec.embedding_model,
            "geometry_thresholds": spec.thresholds,
            "limit": ANALYTICS_MAX_LIMIT,
        }
    )


def subject_of(spec: CurationViewSpec) -> tuple[EmbeddingSubjectKind, RegionExtraction]:
    """The kind of vector a spec compares, and the region rule a region vector is cut by."""
    given = spec.parameters
    kind = EmbeddingSubjectKind(str(given.get("subject", EmbeddingSubjectKind.ASSET.value)))
    if kind is EmbeddingSubjectKind.ASSET:
        if any(given.get(name, value) != value for name, value in _EXTRACTION.items()):
            raise ValueError("a region rule applies to subject region only")
        return kind, DEFAULT_REGION_EXTRACTION
    return kind, RegionExtraction.model_validate({name: given[name] for name in _EXTRACTION})


def subset_parameters(spec: CurationViewSpec) -> SubsetParameters:
    """The subset parameters a ``subset_preview`` spec runs, resolved for its subject kind."""
    given = spec.parameters
    kind, _ = subject_of(spec)
    return SubsetParameters.model_validate(
        {
            "budget": given["budget"],
            "method": given["method"],
            "seed": spec.seed,
            "min_per_class": given["min_per_class"],
            "max_per_class": given["max_per_class"],
        }
    ).for_kind(kind)


def near_duplicate_query(spec: CurationViewSpec) -> NearDuplicateQuery:
    """The near-duplicate query a ``near_duplicates`` spec runs."""
    given = spec.parameters
    kind, extraction = subject_of(spec)
    return NearDuplicateQuery(
        kind=kind,
        scope=spec.scope,
        threshold=spec.thresholds[SIMILARITY],
        candidates=_integer(given["candidates"]),
        extraction=extraction,
        limit=_integer(given["limit"]),
    )


def split_leakage_query(spec: CurationViewSpec) -> SplitLeakageQuery:
    """The split-leakage query a ``split_leakage`` spec runs."""
    given = spec.parameters
    evidence = given["evidence"]
    if not isinstance(evidence, list):
        raise TypeError("evidence is a list of evidence kinds")
    return SplitLeakageQuery.model_validate(
        {
            "scope": spec.scope,
            "threshold": spec.thresholds[SIMILARITY],
            "candidates": given["candidates"],
            "limit": given["limit"],
            "evidence": evidence,
        }
    )


def asks_near_duplicates(spec: CurationViewSpec) -> bool:
    """Whether the result of ``spec`` claims to hold the near duplicates of its scope."""
    if spec.kind is CurationViewKind.SPLIT_LEAKAGE:
        return SplitLeakageEvidence.NEAR_DUPLICATE in split_leakage_query(spec).evidence
    return spec.kind is CurationViewKind.NEAR_DUPLICATES


def _merged(what: str, given: Mapping[str, Any], defaults: Mapping[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(given) - set(defaults))
    if unknown:
        known = ", ".join(sorted(defaults)) or "none"
        raise CurationViewSpecInvalid(
            f"unknown {what} {', '.join(unknown)}; this kind takes: {known}"
        )
    return {**defaults, **given}


def _grouping_thresholds(
    spec: CurationViewSpec, parameters: Mapping[str, CurationParameter]
) -> dict[str, float]:
    """The thresholds an analytics selection takes: a geometry-anomaly grouping's, else none."""
    if (
        spec.kind is CurationViewKind.ANALYTICS_SELECTION
        and parameters["metric"] == AnalyticsMetric.GEOMETRY_DISTRIBUTION
        and parameters["group_by"] == AnalyticsGroupBy.GEOMETRY_ANOMALY
    ):
        return GeometryThresholds().model_dump()
    return {}


def _integer(value: CurationParameter) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{value!r} is not an integer")
    return value


def _region(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    _, extraction = subject_of(spec)
    return {**extraction.model_dump(mode="json")}


def _canonical_analytics(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    bucket = spec.parameters["bucket"]
    if bucket is not None and not isinstance(bucket, str):
        raise TypeError("bucket is a bucket key, a string")
    if bucket is not None and not 1 <= len(bucket) <= CURATION_BUCKET_MAX_LENGTH:
        raise ValueError(f"bucket is a bucket key of 1 to {CURATION_BUCKET_MAX_LENGTH} characters")
    query = analytics_query(spec)
    return {
        "metric": query.metric.value,
        "group_by": None if query.group_by is None else query.group_by.value,
        "bucket": bucket,
        "bins": query.bins,
        "mode": query.mode.value,
    }


def _canonical_review(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    weights = spec.weights
    if any(not 0.0 <= weight <= CURATION_VIEW_MAX_WEIGHT for weight in weights.values()):
        raise ValueError(f"a weight is between 0 and {CURATION_VIEW_MAX_WEIGHT:g}")
    if not any(weights.values()):
        raise ValueError("at least one reason needs a weight above 0")
    analytics_query(spec)
    return {}


def _canonical_subset(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    kind, _ = subject_of(spec)
    chosen = subset_parameters(spec)
    asked = spec.parameters
    return {
        "budget": chosen.budget,
        "method": chosen.method.value,
        "min_per_class": None if asked["min_per_class"] is None else chosen.min_per_class,
        "max_per_class": chosen.max_per_class,
        "subject": kind.value,
        **_region(spec),
    }


def _canonical_near(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    query = near_duplicate_query(spec)
    return {
        "subject": query.kind.value,
        "candidates": query.candidates,
        "limit": query.limit,
        **_region(spec),
    }


def _canonical_leakage(spec: CurationViewSpec) -> dict[str, CurationParameter]:
    query = split_leakage_query(spec)
    if asks_near_duplicates(spec) and spec.embedding_model is None:
        others = ", ".join(
            one.value
            for one in SplitLeakageEvidence
            if one is not SplitLeakageEvidence.NEAR_DUPLICATE
        )
        raise ValueError(
            "near_duplicate evidence compares stored vectors, so name an embedding_model or set "
            f"evidence to the kinds that need none: {others}"
        )
    return {
        "candidates": query.candidates,
        "limit": query.limit,
        "evidence": [one.value for one in query.evidence],
    }


_CANONICAL: Final[
    Mapping[CurationViewKind, Callable[[CurationViewSpec], dict[str, CurationParameter]]]
] = {
    CurationViewKind.ANALYTICS_SELECTION: _canonical_analytics,
    CurationViewKind.REVIEW_QUEUE: _canonical_review,
    CurationViewKind.SUBSET_PREVIEW: _canonical_subset,
    CurationViewKind.NEAR_DUPLICATES: _canonical_near,
    CurationViewKind.SPLIT_LEAKAGE: _canonical_leakage,
}


def _reason(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "value"
        return f"{where}: {first['msg']}"
    return str(exc)
