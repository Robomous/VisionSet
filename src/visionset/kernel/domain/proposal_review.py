# usage: from visionset.kernel.domain import ProposalStatus, ProposalVerdict
"""Where a sequence suggestion stands for a reviewer: pending, accepted, rejected or stale.

A status is read, never stored. ``accepted`` is the one fact the workspace
keeps: the label sits under the proposal's id. ``rejected`` is what the caller
holds, and ``stale`` and ``pending`` are what deriving the proposals again says.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class ProposalStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    STALE = "stale"


@dataclass(frozen=True, slots=True)
class ProposalVerdict:
    """One proposal's status at the moment it was read."""

    proposal_id: UUID
    status: ProposalStatus
