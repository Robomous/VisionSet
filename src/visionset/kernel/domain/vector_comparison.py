# usage: from visionset.kernel.domain import VectorComparisonRun, VectorComparisonStatus
"""A kept comparison of every stored vector of a scope: what is there, and what a run did."""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.analytics import AnalyticsScopeRef
from visionset.kernel.domain.embedding import EmbeddingModel
from visionset.kernel.domain.job import BackgroundJob

VECTOR_COMPARISON_JOB_TYPE: Final = "analytics.compare_vectors"


class VectorComparisonStatus(BaseModel):
    """The vectors of a scope under one model, and whether their comparison is kept."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: AnalyticsScopeRef
    model: EmbeddingModel
    #: Names the current vectors and their contents. Two scopes holding the same share a comparison.
    revision: str
    #: Members with a current vector, with only an outdated one, and with none.
    vectors: int = Field(ge=0)
    stale: int = Field(ge=0)
    missing: int = Field(ge=0)
    #: The most vectors one comparison takes.
    max_vectors: int = Field(ge=0)
    compared: bool
    #: The latest background comparison of this scope and model, whatever vectors it was for.
    job: BackgroundJob | None = None


class VectorComparisonRun(BaseModel):
    """What one comparison came to. A stopped one kept nothing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scope: AnalyticsScopeRef
    revision: str
    vectors: int = Field(ge=0)
    stale: int = Field(ge=0)
    missing: int = Field(ge=0)
    #: Pairs compared, or that the kept comparison had compared.
    pairs: int = Field(ge=0)
    #: Whether the comparison was already kept, so nothing was compared.
    reused: bool
    stopped_early: bool
