# usage: from visionset.wire import curation
"""Saved curation views as the CLI and MCP publish them, key for key the REST API's shapes.

Beside ``wire/__init__.py`` for the reason ``analytics.py`` is. ``CurationSpecInput`` is
the spec both take, less its scope: each names the scope as it names an analytics one, by
release tag or the dataset's trunk. ``tests/cli/test_json_contract.py`` holds each
projection against its ``server/curation_models.py`` partner.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, with_config
from typing_extensions import TypedDict

from visionset.kernel import domain
from visionset.kernel.domain import (
    CURATION_VIEW_SPEC_VERSION,
    AnalyticsEmbeddingModel,
    AnalyticsFilters,
    AnalyticsScopeRef,
    CurationItemStatus,
    CurationParameter,
    CurationSort,
    CurationViewKind,
    CurationViewSpec,
    EmbeddingModel,
    needs_model,
)
from visionset.wire._moment import moment
from visionset.wire.shapes import EmbeddingModelIdentity

closed = with_config(ConfigDict(extra="forbid"))


@closed
class CurationView(TypedDict):
    id: str
    project_id: str
    name: str
    created_at: str
    updated_at: str
    revisions: int


@closed
class CurationViewPage(TypedDict):
    items: list[CurationView]
    total: int


@closed
class CurationScope(TypedDict):
    kind: str
    id: str


@closed
class CurationFilters(TypedDict):
    classes: list[str]
    geometry_kinds: list[str]
    splits: list[str]


@closed
class CurationSpec(TypedDict):
    version: int
    kind: str
    scope: CurationScope
    filters: CurationFilters
    sort: str
    thresholds: dict[str, float]
    weights: dict[str, float]
    seed: int | None
    parameters: dict[str, CurationParameter]
    embedding_model: EmbeddingModelIdentity | None


@closed
class CurationCoverage(TypedDict):
    vectors: int
    unembedded: int
    saturated: int


@closed
class CurationRevision(TypedDict):
    id: str
    view_id: str
    number: int
    mode: str
    spec: CurationSpec
    spec_digest: str
    evidence: dict[str, str] | None
    result_digest: str | None
    coverage: CurationCoverage | None
    items: int
    created_at: str


@closed
class CurationViewState(TypedDict):
    view: CurationView
    revision: CurationRevision


@closed
class CurationItem(TypedDict):
    position: int
    key: str
    asset_id: str
    occurrence_id: str | None
    annotation_id: str | None
    related_asset_id: str | None
    group: str | None
    score: float | None
    status: str
    status_at: str | None


@closed
class CurationEvidenceCheck(TypedDict):
    component: str
    status: str
    stored: str | None
    current: str | None


@closed
class CurationViewDetail(TypedDict):
    view: CurationView
    revision: CurationRevision
    freshness: str
    evidence: list[CurationEvidenceCheck]
    counts: dict[str, int]
    items: list[CurationItem]
    total: int


@closed
class CurationViewDeleted(TypedDict):
    deleted: CurationView


class CurationFiltersInput(BaseModel):
    """Narrow what is counted. An empty list does not filter."""

    model_config = ConfigDict(extra="forbid")

    classes: list[str] = Field(default=[], description="Only these classes.")
    geometry_kinds: list[str] = Field(default=[], description="Only these geometry kinds.")
    splits: list[str] = Field(default=[], description="Only these folds of a release.")


class CurationSpecInput(BaseModel):
    """A view's spec, less its scope. Everything left out takes the kind's default.

    `docs/content/curation.md` lists each kind's parameters, thresholds and weights.
    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(default=CURATION_VIEW_SPEC_VERSION, description="The spec version.")
    filters: CurationFiltersInput = CurationFiltersInput()
    sort: CurationSort = Field(
        default=CurationSort.RANKED,
        description="`ranked` keeps the computation's own order; `asset` orders by asset id.",
    )
    thresholds: dict[str, float] = Field(default={}, description="By name, e.g. `similarity`.")
    weights: dict[str, float] = Field(
        default={}, description="Review-queue weight per reason, 0 to 100; 0 drops the reason."
    )
    seed: int | None = Field(default=None, description="The subset preview's seed.")
    parameters: dict[str, CurationParameter] = Field(
        default={}, description="The kind's parameters, e.g. `metric` or `budget`."
    )
    embedding_model: AnalyticsEmbeddingModel | None = Field(
        default=None,
        description="`curated`, the workspace's curated model. `subset_preview` and "
        "`near_duplicates` read it whether or not this is given; `split_leakage` needs it "
        "given unless `evidence` leaves out `near_duplicate`.",
    )

    def to_spec(
        self, kind: CurationViewKind, scope: AnalyticsScopeRef, curated: EmbeddingModel | None
    ) -> CurationViewSpec:
        """The domain spec, the curated model filled in where the kind needs or asks for one."""
        wanted = self.embedding_model is not None or needs_model(kind)
        return CurationViewSpec(
            version=self.version,
            kind=kind,
            scope=scope,
            filters=AnalyticsFilters.model_validate(self.filters.model_dump()),
            sort=self.sort,
            thresholds=self.thresholds,
            weights=self.weights,
            seed=self.seed,
            parameters=self.parameters,
            embedding_model=curated if wanted else None,
        )


def view(value: domain.CurationView) -> CurationView:
    return {
        "id": str(value.id),
        "project_id": str(value.project_id),
        "name": value.name,
        "created_at": moment(value.created_at),
        "updated_at": moment(value.updated_at),
        "revisions": value.revisions,
    }


def view_page(values: Sequence[domain.CurationView]) -> CurationViewPage:
    """A project's views, oldest first, in the envelope every listing uses."""
    return {"items": [view(one) for one in values], "total": len(values)}


def spec(value: CurationViewSpec) -> CurationSpec:
    """The stored spec, every default written out."""
    model = value.embedding_model
    return {
        "version": value.version,
        "kind": value.kind.value,
        "scope": {"kind": value.scope.kind.value, "id": str(value.scope.id)},
        "filters": {
            "classes": list(value.filters.classes),
            "geometry_kinds": [one.value for one in value.filters.geometry_kinds],
            "splits": [str(one) for one in value.filters.splits],
        },
        "sort": value.sort.value,
        "thresholds": dict(value.thresholds),
        "weights": dict(value.weights),
        "seed": value.seed,
        "parameters": {
            key: list(one) if isinstance(one, list) else one
            for key, one in value.parameters.items()
        },
        "embedding_model": None
        if model is None
        else {
            "model_id": model.model_id,
            "revision": model.revision,
            "preprocessing_hash": model.preprocessing_hash,
        },
    }


def revision(value: domain.CurationViewRevision) -> CurationRevision:
    """One immutable revision: its spec, the evidence it was computed from, and its size."""
    return {
        "id": str(value.id),
        "view_id": str(value.view_id),
        "number": value.number,
        "mode": value.mode.value,
        "spec": spec(value.spec),
        "spec_digest": value.spec_digest,
        "evidence": None if value.evidence is None else dict(value.evidence),
        "result_digest": value.result_digest,
        "coverage": None
        if value.coverage is None
        else {
            "vectors": value.coverage.vectors,
            "unembedded": value.coverage.unembedded,
            "saturated": value.coverage.saturated,
        },
        "items": value.items,
        "created_at": moment(value.created_at),
    }


def state(value: domain.CurationViewState) -> CurationViewState:
    """A view and the revision a write left newest."""
    return {"view": view(value.view), "revision": revision(value.revision)}


def item(value: domain.CurationItem) -> CurationItem:
    return {
        "position": value.position,
        "key": value.key,
        "asset_id": str(value.asset_id),
        "occurrence_id": _id(value.occurrence_id),
        "annotation_id": _id(value.annotation_id),
        "related_asset_id": _id(value.related_asset_id),
        "group": value.group,
        "score": value.score,
        "status": value.status.value,
        "status_at": None if value.status_at is None else moment(value.status_at),
    }


def detail(value: domain.CurationViewDetail) -> CurationViewDetail:
    """One revision, its evidence against the workspace now, its counts and a page of items."""
    return {
        "view": view(value.view),
        "revision": revision(value.revision),
        "freshness": value.freshness.value,
        "evidence": [
            {
                "component": one.component,
                "status": one.status.value,
                "stored": one.stored,
                "current": one.current,
            }
            for one in value.evidence
        ],
        "counts": {status.value: value.counts.get(status, 0) for status in CurationItemStatus},
        "items": [item(one) for one in value.items],
        "total": value.total,
    }


def _id(value: object) -> str | None:
    return None if value is None else str(value)
