# usage: from visionset.kernel.domain import AnalyticsRefreshRun, AnalyticsRefreshStatus
"""A dataset's kept analytics answers: how many are there, and what computing them came to."""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.job import BackgroundJob

ANALYTICS_REFRESH_JOB_TYPE: Final = "analytics.refresh_answers"


class AnalyticsRefreshStatus(BaseModel):
    """Which of a dataset's default answers are kept for the dataset as it is now."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: UUID
    #: How many answers a refresh keeps, and how many of them are kept now.
    answers: int = Field(ge=0)
    kept: int = Field(ge=0)
    #: Whether a refresh ran since the dataset last changed. An answer may still be missing: one
    #: too large to keep, or one evicted since.
    current: bool
    #: When the oldest kept answer was computed, or null when none is kept.
    computed_at: datetime | None = None
    #: The dataset's latest background refresh, whatever it was asked for.
    job: BackgroundJob | None = None


class AnalyticsRefreshRun(BaseModel):
    """What one refresh came to. A stopped one kept nothing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dataset_id: UUID
    #: The evidence revision every answer is for.
    revision: str
    answers: int = Field(ge=0)
    #: Answers that were already kept, and those computed by this run.
    reused: int = Field(ge=0)
    computed: int = Field(ge=0)
    #: Computed answers left out because the store does not take one that large.
    too_large: int = Field(default=0, ge=0)
    stopped_early: bool = False
