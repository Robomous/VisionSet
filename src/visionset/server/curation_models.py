# usage: from visionset.server.curation_models import CurationViewCreate, CurationViewDetailOut
"""Saved curation views on the wire: a spec, its immutable revisions and their items.

Beside ``models.py`` for the reason ``analytics_models.py`` is. A class docstring ships
verbatim in ``openapi.json``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    CURATION_VIEW_SPEC_VERSION,
    AnalyticsEmbeddingModel,
    AnalyticsFilters,
    AnalyticsScopeRef,
    CurationFreshness,
    CurationItem,
    CurationItemStatus,
    CurationParameter,
    CurationSort,
    CurationView,
    CurationViewDetail,
    CurationViewKind,
    CurationViewMode,
    CurationViewRevision,
    CurationViewSpec,
    CurationViewState,
    EmbeddingModel,
    needs_model,
)
from visionset.server.analytics_models import AnalyticsFiltersBody, AnalyticsScopeBody
from visionset.server.embedding_models import EmbeddingModelOut
from visionset.server.models import WireText
from visionset.server.page import Page

_FORBID = ConfigDict(extra="forbid")


class CurationSpecBody(BaseModel):
    """What a view computes and over what; omitted fields take the kind's defaults.

    `subset_preview` and `near_duplicates` read the `curated` model whether or not it is named;
    `split_leakage` needs it named unless `evidence` leaves out `near_duplicate`. Each kind's
    fields: `docs/content/curation.md`.
    """

    model_config = _FORBID

    version: int = CURATION_VIEW_SPEC_VERSION
    kind: CurationViewKind
    scope: AnalyticsScopeBody
    filters: AnalyticsFiltersBody = AnalyticsFiltersBody()
    sort: CurationSort = CurationSort.RANKED
    thresholds: dict[str, float] = {}
    weights: dict[str, float] = {}
    seed: int | None = None
    parameters: dict[str, CurationParameter] = {}
    embedding_model: AnalyticsEmbeddingModel | None = None

    def needs_model(self) -> bool:
        return self.embedding_model is not None or needs_model(self.kind)

    def to_spec(self, curated: EmbeddingModel | None) -> CurationViewSpec:
        return CurationViewSpec(
            version=self.version,
            kind=self.kind,
            scope=AnalyticsScopeRef(kind=self.scope.kind, id=self.scope.id),
            filters=AnalyticsFilters.model_validate(self.filters.model_dump()),
            sort=self.sort,
            thresholds=self.thresholds,
            weights=self.weights,
            seed=self.seed,
            parameters=self.parameters,
            embedding_model=curated,
        )


class CurationViewCreate(BaseModel):
    """A new view: its name, its spec, and whether to freeze its result now."""

    model_config = _FORBID

    name: WireText
    mode: CurationViewMode = CurationViewMode.QUERY
    spec: CurationSpecBody


class CurationViewRevise(BaseModel):
    model_config = _FORBID

    mode: CurationViewMode = CurationViewMode.QUERY
    spec: CurationSpecBody


class CurationItemStatusBody(BaseModel):
    """One item's review status, by its key, in the newest revision unless `revision` names one."""

    model_config = _FORBID

    key: str = Field(min_length=1, max_length=1024)
    status: CurationItemStatus
    revision: int | None = Field(default=None, ge=1)


class CurationViewOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    created_at: datetime
    updated_at: datetime
    revisions: int

    @classmethod
    def of(cls, value: CurationView) -> Self:
        return cls.model_validate(value.model_dump())


class CurationViewPage(Page[CurationViewOut]):
    """A project's saved curation views, oldest first."""


class CurationSpecOut(BaseModel):
    """The stored spec with every default written out; the model is the one it read."""

    version: int
    kind: CurationViewKind
    scope: AnalyticsScopeBody
    filters: AnalyticsFiltersBody
    sort: CurationSort
    thresholds: dict[str, float]
    weights: dict[str, float]
    seed: int | None
    parameters: dict[str, Any]
    embedding_model: EmbeddingModelOut | None


class CurationCoverageOut(BaseModel):
    """How much of its scope a vector comparison read.

    The result says nothing about the `unembedded` assets or regions, which hold no vector to
    compare. `saturated` vectors may have more pairs than were found.
    """

    vectors: int
    unembedded: int
    saturated: int


class CurationRevisionOut(BaseModel):
    """One immutable revision. `evidence` is null until it is computed.

    `coverage` is null when the result does not depend on comparing vectors, or did not record
    how many were.
    """

    id: UUID
    view_id: UUID
    number: int
    mode: CurationViewMode
    spec: CurationSpecOut
    spec_digest: str
    evidence: dict[str, str] | None
    result_digest: str | None
    coverage: CurationCoverageOut | None
    items: int
    created_at: datetime

    @classmethod
    def of(cls, value: CurationViewRevision) -> Self:
        return cls.model_validate(value.model_dump())


class CurationViewStateOut(BaseModel):
    view: CurationViewOut
    revision: CurationRevisionOut

    @classmethod
    def of(cls, value: CurationViewState) -> Self:
        return cls(
            view=CurationViewOut.of(value.view), revision=CurationRevisionOut.of(value.revision)
        )


class CurationItemOut(BaseModel):
    position: int
    key: str
    asset_id: UUID
    occurrence_id: UUID | None
    annotation_id: UUID | None
    related_asset_id: UUID | None
    group: str | None
    score: float | None
    status: CurationItemStatus
    status_at: datetime | None

    @classmethod
    def of(cls, value: CurationItem) -> Self:
        return cls.model_validate(value.model_dump())


class CurationEvidenceCheckOut(BaseModel):
    component: str
    status: CurationFreshness
    stored: str | None
    current: str | None


class CurationViewDetailOut(BaseModel):
    """A revision, its evidence against the workspace now, and a page of its items.

    Reading never recomputes: `freshness` is `missing` when the revision holds no result,
    `stale` when the scope, algorithm or vectors moved since, and `fresh` otherwise.
    """

    view: CurationViewOut
    revision: CurationRevisionOut
    freshness: CurationFreshness
    evidence: list[CurationEvidenceCheckOut]
    counts: dict[str, int]
    items: list[CurationItemOut]
    total: int

    @classmethod
    def of(cls, value: CurationViewDetail) -> Self:
        return cls(
            view=CurationViewOut.of(value.view),
            revision=CurationRevisionOut.of(value.revision),
            freshness=value.freshness,
            evidence=[
                CurationEvidenceCheckOut.model_validate(one.model_dump()) for one in value.evidence
            ],
            counts={status.value: value.counts.get(status, 0) for status in CurationItemStatus},
            items=[CurationItemOut.of(one) for one in value.items],
            total=value.total,
        )
