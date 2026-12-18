# usage: from visionset.server.review_queue_models import ReviewQueueBody, ReviewQueueOut
"""A review queue on the wire: the candidates to rank, and the ranked queue.

A class docstring ships verbatim in ``openapi.json``.
"""

from __future__ import annotations

from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    MAX_REVIEW_CANDIDATES,
    MissingAnnotationReport,
    ReviewCandidate,
    ReviewEvidence,
    ReviewQueue,
    SuspectAnnotationReport,
    review_evidence,
)
from visionset.server.embedding_models import EmbeddingModelOut

_FORBID = ConfigDict(extra="forbid")


class ReviewQueueBody(BaseModel):
    """What one queue weighs. Every field is optional; an empty body queues nothing."""

    model_config = _FORBID

    candidates: list[ReviewCandidate] = Field(default=[], max_length=MAX_REVIEW_CANDIDATES)
    #: A suspect-annotations report; its findings become candidates.
    suspect_report: dict[str, Any] | None = None
    #: A CLI or MCP missing-annotations report; `reviewed_negative` suggestions start reviewed.
    missing_report: dict[str, Any] | None = None
    #: Keys a person already reviewed: left out unless reopened.
    reviewed: list[str] = Field(default=[], max_length=MAX_REVIEW_CANDIDATES)
    #: Reviewed keys to queue again.
    reopen: list[str] = Field(default=[], max_length=MAX_REVIEW_CANDIDATES)
    reopen_all: bool = False

    def evidence(self) -> ReviewEvidence:
        """Raises: pydantic.ValidationError: a report, a repeated key or a ``reopen`` key."""
        return review_evidence(
            candidates=self.candidates,
            suspect=None
            if self.suspect_report is None
            else SuspectAnnotationReport.model_validate(self.suspect_report),
            missing=None
            if self.missing_report is None
            else MissingAnnotationReport.model_validate(self.missing_report),
            reviewed=self.reviewed,
            reopen=self.reopen,
            reopen_all=self.reopen_all,
        )


class ReviewWeightsOut(BaseModel):
    uncertainty: float
    diversity: float
    coverage: float


class ReviewComponentsOut(BaseModel):
    """The three normalized components an item was ranked on, each in [0, 1]."""

    uncertainty: float
    diversity: float
    coverage: float


class ReviewQueueParametersOut(BaseModel):
    size: int
    weights: ReviewWeightsOut
    seed: int
    uncertainty: str
    max_per_class: int | None
    max_per_sequence: int | None


class ReviewSourceOut(BaseModel):
    """A report candidates were taken from, and whether its list was cut."""

    name: str
    version: int
    subject_id: str
    count: int
    listed: int
    truncated: bool


class ReviewItemOut(BaseModel):
    """One queued candidate at its rank, with why it is there. Never a confirmed error."""

    rank: int
    key: str
    kind: str
    unit_id: str
    asset_id: str
    annotation_id: str | None
    annotation_revision: str | None
    sequence_id: str | None
    label_class: str
    model: str | None
    score: float
    components: ReviewComponentsOut
    uncertainty: float
    uncertainty_source: str
    distance: float | None
    distance_basis: str | None
    adds_class: bool
    adds_group: bool
    tied: bool
    reopened: bool
    reason: str
    evidence: str | None


class ReviewQueueOut(BaseModel):
    """Supplied candidates ranked for a person to review. A ranking only: nothing is written."""

    version: int
    subject_id: str
    parameters: ReviewQueueParametersOut
    note: str
    workspace_revision: str
    evidence_revision: str
    sources: list[ReviewSourceOut]
    embedding_model: EmbeddingModelOut | None
    vectors: int
    vector_reason: str | None
    candidates: int
    gone: int
    reviewed_excluded: int
    eligible: int
    reopened: int
    queued: int
    remaining: int
    held_by_quota: int
    ties: int
    uncertainty_sources: dict[str, int]
    items: list[ReviewItemOut]

    @classmethod
    def of(cls, queue: ReviewQueue) -> Self:
        return cls.model_validate(queue.model_dump(mode="json"))
