# usage: from visionset.kernel.domain import ProposalStatus, ProposalVerdict
"""Where a sequence suggestion stands for a reviewer: pending, accepted, rejected or stale.

A status is read, never stored. ``accepted`` is the one fact the workspace
keeps: the label sits under the proposal's id. ``rejected`` is what the caller
holds, and ``stale`` and ``pending`` are what deriving the proposals again says.

A pending proposal depends on the seeds it was derived from, in the shape a
stored label's derivation records them (:class:`DerivationSeed`: annotation,
occurrence, revision). Editing or deleting a seed makes exactly the proposals
that name it stale; nothing stored is touched. A proposal kind with seeds of its
own shape maps each to a ``DerivationSeed`` (``keyframe_seed`` for a keyframe)
and asks :func:`stale_dependents`.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

from visionset.kernel.domain.annotation import Annotation, DerivationSeed
from visionset.kernel.domain.derivation import stale_seeds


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


def proposal_status(*, accepted: bool, stale: bool, rejected: bool) -> ProposalStatus:
    """A stored label wins, then staleness, then the caller's rejection; else pending."""
    if accepted:
        return ProposalStatus.ACCEPTED
    if stale:
        return ProposalStatus.STALE
    if rejected:
        return ProposalStatus.REJECTED
    return ProposalStatus.PENDING


def stale_dependents(
    dependencies: Mapping[UUID, Collection[DerivationSeed]],
    current: Mapping[UUID, Annotation],
) -> frozenset[UUID]:
    """The proposals, by id, that depend on a seed gone from ``current`` or edited since.

    ``dependencies`` maps each proposal id to the seeds it was derived from;
    ``current`` maps annotation ids to the annotations as they are now. A
    proposal whose seeds all still read at their revisions is not in the result.
    """
    return frozenset(
        proposal_id for proposal_id, seeds in dependencies.items() if stale_seeds(seeds, current)
    )
