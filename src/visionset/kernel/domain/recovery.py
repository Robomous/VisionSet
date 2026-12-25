# usage: from visionset.kernel.domain import WorkspaceCheck, WorkspaceOutcome
"""What this build can do with a workspace's database, and what recovering one wrote."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class WorkspaceOutcome(StrEnum):
    CURRENT = "current"
    UPGRADABLE = "upgradable"
    RECOVERABLE = "recoverable"
    REFUSED = "refused"


class WorkspaceCheck(BaseModel):
    """What opening a workspace with this build would do. A report, never a refusal.

    ``refusal`` is why it does not open. ``differences`` lists how its schema differs from
    the one its stamp names, ``repairs`` what a recovery into a new directory would do, and
    ``blockers`` why a recovery would be refused. ``format_version`` is ``None`` when the
    file states none that can be read.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    outcome: WorkspaceOutcome
    format_version: int | None
    latest_format_version: int
    differences: tuple[str, ...] = ()
    repairs: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    refusal: str | None = None

    @property
    def opens(self) -> bool:
        return self.outcome in (WorkspaceOutcome.CURRENT, WorkspaceOutcome.UPGRADABLE)


class RecoverySummary(BaseModel):
    """What one recovery wrote, and how the new workspace differs from its source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    source_format_version: int
    format_version: int
    repairs: tuple[str, ...]
    files: int
    bytes: int
