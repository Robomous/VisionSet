# usage: from visionset.server.embedding_evidence_models import EmbeddingEvidenceOut
"""Embedding evidence on the wire: what a dataset's stored vectors cover, and which are stale.

Beside ``embedding_models.py`` rather than in it, for the reason that module gives. A class
docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from visionset.kernel.domain import (
    EmbeddingEvidence,
    EmbeddingOutlierReport,
    EmbeddingProjectionReport,
    EmbeddingRepresentativenessReport,
    EmbeddingSubsetReport,
)
from visionset.server.embedding_models import EmbeddingModelOut
from visionset.server.models import QualityLimitsOut

_FORBID = ConfigDict(extra="forbid")


class RegionExtractionOut(BaseModel):
    """The region extraction rule the evidence was judged under."""

    model_config = _FORBID

    context_margin: float
    min_side: int
    square: bool
    mask_outside: bool


class EmbeddingProvenanceOut(BaseModel):
    """How many stored vectors one model, revision and preprocessing produced."""

    model_config = _FORBID

    model_id: str
    revision: str
    preprocessing_hash: str
    vectors: int


class StaleEmbeddingOut(BaseModel):
    """A stored vector whose key no subject would get now, and why."""

    model_config = _FORBID

    key: str
    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    kind: str
    #: `model_changed`, `annotation_gone`, `occurrence_changed`, `region_changed` or
    #: `content_changed`.
    reason: str


class EmbeddingEvidenceOut(BaseModel):
    """The trunk's stored vectors judged against one model and region rule. Changes nothing."""

    model_config = _FORBID

    version: int
    subject_id: str
    model: EmbeddingModelOut
    extraction: RegionExtractionOut
    #: Members; `assets_current`, `assets_stale_only` and `assets_without` partition them.
    assets: int
    assets_current: int
    assets_stale_only: int
    assets_without: int
    #: 2D regions of confirmed images with pixels to crop: what embedding would compute today.
    regions_eligible: int
    regions_current: int
    vectors_stored: int
    vectors_stale: int
    provenance: list[EmbeddingProvenanceOut]
    #: At most 20, by asset id then key; `stale_total` is the true count.
    stale: list[StaleEmbeddingOut]
    stale_total: int
    truncated: bool

    @classmethod
    def of(cls, evidence: EmbeddingEvidence) -> Self:
        return cls.model_validate(evidence.model_dump(mode="json"))


class OutlierParametersOut(BaseModel):
    """How the vectors were judged."""

    model_config = _FORBID

    #: `lof` or `knn`: the score that flags. Both are always reported.
    method: str
    k: int
    max_lof: float
    max_knn_distance: float


class EmbeddingOutlierOut(BaseModel):
    """One vector unlike its neighbours: a signal for a person to look at, never a defect."""

    model_config = _FORBID

    asset_id: UUID
    #: Set for a region vector, with its occurrence when the region is observed at one.
    annotation_id: UUID | None
    occurrence_id: UUID | None
    key: str
    #: Always `info`.
    severity: str
    #: The score of the method that flagged it.
    score: float
    knn_distance: float
    lof: float
    reason: str


class EmbeddingOutlierReportOut(BaseModel):
    """The trunk's current vectors of one kind scored against their neighbours. Changes nothing."""

    model_config = _FORBID

    version: int
    #: The embedding-evidence version whose currency rule chose the vectors.
    evidence_version: int
    subject_id: str
    model: EmbeddingModelOut
    #: `asset` or `region`: which vectors were judged, among themselves.
    kind: str
    extraction: RegionExtractionOut
    parameters: OutlierParametersOut
    #: `judged`, `not_enough_vectors` or `too_many_vectors`.
    status: str
    #: Why nothing was judged; null when `status` is `judged`.
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    #: Which vectors were compared, so a rerun can tell the same input from a changed one.
    digest: str
    flagged: int
    #: At most 20, highest score first; `flagged` is the true count.
    outliers: list[EmbeddingOutlierOut]
    truncated: bool
    limits: QualityLimitsOut

    @classmethod
    def of(cls, report: EmbeddingOutlierReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))


class RepresentativenessParametersOut(BaseModel):
    """How the vectors were scored; none of the defaults is calibrated."""

    model_config = _FORBID

    k: int
    #: Null means `min(8, compared // min_group_size)` for each group.
    clusters: int | None
    min_group_size: int
    coverage_radius: float
    seed: int
    #: `none` or `label_class`.
    group_by: str


class RepresentativenessSubjectOut(BaseModel):
    """One vector and its scores: a signal for a person to look at, never a defect."""

    model_config = _FORBID

    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    key: str
    #: Always `info`.
    severity: str
    #: Mean cosine distance to its `k` nearest neighbours, 0 to 2; higher is rarer.
    uniqueness: float
    #: `1 - d / 2` for `d` its distance to its cluster's medoid, 0 to 1; higher is more typical.
    representativeness: float
    cluster: int
    reason: str


class RepresentativenessClusterOut(BaseModel):
    """A cluster of a group; a small one is a minority, never a defect."""

    model_config = _FORBID

    id: int
    size: int
    share: float
    medoid: RepresentativenessSubjectOut
    mean_distance: float


class RepresentativenessGroupOut(BaseModel):
    """The vectors of one group (one class when grouped by class), judged among themselves."""

    model_config = _FORBID

    label: str | None
    #: `judged`, `not_enough_vectors` or `too_many_vectors`.
    status: str
    reason: str | None
    compared: int
    #: Members of the group with no current vector under the model.
    missing: int
    #: Share of the group within `coverage_radius` of some medoid; null unless judged.
    coverage: float | None
    clusters: list[RepresentativenessClusterOut]
    #: At most 20, rarest first.
    most_unique: list[RepresentativenessSubjectOut]
    #: At most 20, farthest from their medoid first.
    least_represented: list[RepresentativenessSubjectOut]
    truncated: bool


class EmbeddingRepresentativenessReportOut(BaseModel):
    """How unique and how representative the trunk's vectors of one kind are. Changes nothing."""

    model_config = _FORBID

    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelOut
    kind: str
    extraction: RegionExtractionOut
    parameters: RepresentativenessParametersOut
    #: `judged` when any group was, else `not_enough_vectors`; `too_many_vectors` reads nothing.
    status: str
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    #: Members (every asset, or every eligible region) with no current vector under the model.
    missing: int
    digest: str
    groups_total: int
    #: At most 20, largest first.
    groups: list[RepresentativenessGroupOut]
    truncated: bool
    limits: QualityLimitsOut

    @classmethod
    def of(cls, report: EmbeddingRepresentativenessReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))


class SubsetParametersOut(BaseModel):
    """How the subset was chosen."""

    model_config = _FORBID

    budget: int
    #: `kcenter` or `facility`.
    method: str
    seed: int
    #: Null when no class minimum applies (whole-image vectors have no class).
    min_per_class: int | None
    max_per_class: int | None


class SubsetPickOut(BaseModel):
    """One recommended subject."""

    model_config = _FORBID

    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    key: str
    label_class: str | None
    rank: int
    #: Cosine distance to the nearest subject chosen before it; null for the first.
    distance: float | None
    reason: str


class SubsetClassOut(BaseModel):
    """One class of the compared vectors."""

    model_config = _FORBID

    label: str
    members: int
    selected: int
    #: The class holds fewer members than `min_per_class`.
    short: bool


class SubsetQualityOut(BaseModel):
    """How well a set stands for the compared vectors."""

    model_config = _FORBID

    #: The method, or the `random` or `stratified` baseline of the same size.
    name: str
    #: Largest distance from a compared vector to the nearest member; lower is better.
    coverage_radius: float
    mean_distance: float
    classes_present: int
    classes_selected: int
    #: Share of the set with another member within 0.1; lower is better.
    redundancy: float


class EmbeddingSubsetReportOut(BaseModel):
    """A recommended subset of the trunk's vectors: a preview only."""

    model_config = _FORBID

    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelOut
    kind: str
    extraction: RegionExtractionOut
    parameters: SubsetParametersOut
    #: Always true: applying a subset is a separate action no call here offers.
    preview: bool
    note: str
    #: `judged`, `not_enough_vectors` or `too_many_vectors`.
    status: str
    reason: str | None
    current: int
    stale: int
    unusable: int
    compared: int
    #: Members (every asset, or every eligible region) with no current vector under the model.
    missing: int
    digest: str
    selected: int
    picks: list[SubsetPickOut]
    #: Every class among the compared vectors, those short first.
    classes: list[SubsetClassOut]
    quality: SubsetQualityOut | None
    baselines: list[SubsetQualityOut]

    @classmethod
    def of(cls, report: EmbeddingSubsetReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))


class ProjectionParametersOut(BaseModel):
    """How the vectors were sampled and projected."""

    model_config = _FORBID

    method: str
    limit: int
    k: int
    seed: int
    min_per_class: int | None


class ProjectionPointOut(BaseModel):
    """One projected vector and the asset, annotation and occurrence it came from."""

    model_config = _FORBID

    asset_id: UUID
    annotation_id: UUID | None
    occurrence_id: UUID | None
    key: str
    label_class: str | None
    x: float
    y: float


class ProjectionClassOut(BaseModel):
    """One class among the current region vectors."""

    model_config = _FORBID

    label: str
    members: int
    projected: int


class ProjectionQualityOut(BaseModel):
    """How well the plane keeps neighbourhoods, on the sample."""

    model_config = _FORBID

    k: int
    trustworthiness: float
    explained_variance_ratio: tuple[float, float]
    converged: bool


class ProjectionRuntimeOut(BaseModel):
    """What produced the coordinates."""

    model_config = _FORBID

    visionset: str
    python: str
    algorithm: str


class EmbeddingProjectionReportOut(BaseModel):
    """The trunk's vectors on a plane: a picture, never a similarity. Read-only."""

    model_config = _FORBID

    version: int
    evidence_version: int
    subject_id: str
    model: EmbeddingModelOut
    kind: str
    extraction: RegionExtractionOut
    parameters: ProjectionParametersOut
    read_only: bool
    note: str
    status: str
    reason: str | None
    current: int
    sampled: int
    stale: int
    unusable: int
    compared: int
    missing: int
    digest: str
    guaranteed_classes: int | None
    runtime: ProjectionRuntimeOut
    points: list[ProjectionPointOut]
    classes: list[ProjectionClassOut]
    quality: ProjectionQualityOut | None

    @classmethod
    def of(cls, report: EmbeddingProjectionReport) -> Self:
        return cls.model_validate(report.model_dump(mode="json"))
