# usage: from visionset.kernel.domain import PropagationDirection, PropagationProposal
"""Carrying confirmed keyframes of one object through a bounded range, proposed and never stored.

**One object, seeded on one or more keyframes.** Each seed is carried away from
its own occurrence in the requested direction - forward to later positions,
backward to earlier ones, or both - and stops before the next occurrence that is
a seed's or shows a seed's asset, so a confirmed keyframe is a boundary no other
seed proposes across. A seed's own frame is never proposed.

**Overlap is ranked, never merged.** Where two seeds reach the same occurrence
(bidirectional, or two seeds on one frame), each answer is its own proposal:
rank ``0`` goes to the nearest seed by position, then the earlier seed, then the
lower annotation id. The others stay suggestions at rank ``1`` and up; nothing
averages or discards them.

**A proposal carries its own proof**, as an interpolated one does: its id is
derived from what it says and from :class:`PropagationOrigin`, which names every
seed by occurrence, annotation and revision, and the model that answered.

**A correction reruns only what it changes.** Editing, deleting or adding a
keyframe affects exactly the occurrences whose ranked seeds differ before and
after it (:func:`affected_occurrences`); a confirmed keyframe the correction does
not touch bounds that window, and every other proposal is carried unchanged.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from enum import StrEnum
from typing import Final
from uuid import UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.geometry import Geometry
from visionset.kernel.domain.interpolation import SkippedOccurrence
from visionset.kernel.domain.keyframe import Keyframe
from visionset.kernel.domain.occurrence import FrameOccurrence
from visionset.kernel.domain.schema import AttributeValue
from visionset.kernel.domain.tracking import SequenceRange

PROPAGATION_NAMESPACE: Final = UUID("8f2c6d41-5a07-5e93-b1d8-2c74e9a0f615")
"""The UUIDv5 namespace propagated proposal and seed object ids are derived in."""

PROPAGATION_ALGORITHM: Final = "nearest_seed_v1"
"""The rule overlapping seeds are ranked by, recorded in the origin."""


class PropagationDirection(StrEnum):
    """Which way from each seed its object is carried."""

    FORWARD = "forward"
    BACKWARD = "backward"
    BIDIRECTIONAL = "bidirectional"


class PropagationOrigin(BaseModel):
    """Everything a propagation was made against. A change to any of it makes it stale."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    sequence: SequenceRange
    direction: PropagationDirection
    #: The schema version the job's batch was pinned to.
    schema_version: int = Field(ge=1)
    label_class: str
    #: Ascending by position, then annotation id.
    seeds: tuple[Keyframe, ...] = Field(min_length=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    runtime: str | None = None
    algorithm: str = PROPAGATION_ALGORITHM
    #: Confirmed labels of the class in the range that were not seeds when the run was
    #: planned, ascending; one confirmed since that changes a seed's reach makes it stale.
    known: tuple[UUID, ...] = ()
    #: Keyframes of the runs this one refreshes that no longer seed it, by annotation id,
    #: ascending; a label propagated from one is still this object's.
    earlier_seeds: tuple[UUID, ...] = ()

    @property
    def lineage(self) -> frozenset[UUID]:
        """Every keyframe, current or earlier, a label of this object can be derived from."""
        return frozenset({*(seed.annotation_id for seed in self.seeds), *self.earlier_seeds})


class PropagationProposal(BaseModel):
    """Where one seed's object is at one occurrence, as the model answered."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)

    #: The id the label is stored under when accepted.
    id: UUID
    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    content_hash: str
    #: The seed this answer was carried from.
    seed_annotation_id: UUID
    seed_occurrence_id: UUID
    #: ``0`` for the nearest seed at this occurrence; higher ranks are the other seeds' answers.
    rank: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    #: In the asset's native pixel frame, like every stored geometry.
    geometry: Geometry
    #: The seed's attributes, unchanged.
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)


class PropagationProposalSet(BaseModel):
    """What a propagation proposes, in position then rank order, and what it passed over."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: PropagationOrigin
    proposals: tuple[PropagationProposal, ...]
    #: Reached occurrences whose progress takes no label from a model's proposal.
    skipped: tuple[SkippedOccurrence, ...] = ()
    #: Answers dropped for a geometry the class does not admit or that misses the frame.
    discarded: int = Field(default=0, ge=0)
    #: Occurrences the session was asked about.
    frames_run: int = Field(default=0, ge=0)


class PropagationRefresh(BaseModel):
    """A propagation recomputed after a correction to its keyframes, against a new origin."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    #: Every proposal of the new origin: rerun inside the affected window, carried outside it.
    proposals: PropagationProposalSet
    #: The occurrences the correction changed, ascending by position.
    affected: tuple[UUID, ...] = ()
    #: Each carried proposal's old id, mapped to its id under the new origin.
    carried: dict[UUID, UUID] = Field(default_factory=dict)
    #: Old proposals neither carried nor already stored: no longer to be reviewed.
    superseded: tuple[UUID, ...] = ()


def seed_order(seed: Keyframe) -> tuple[int, str]:
    """The order an origin holds its seeds in."""
    return seed.position, str(seed.annotation_id)


def seed_object_id(seed: Keyframe) -> UUID:
    """The handle a session is given for ``seed``: one per occurrence and annotation."""
    return uuid5(PROPAGATION_NAMESPACE, f"seed:{seed.occurrence_id}:{seed.annotation_id}")


def propagation_reach(
    occurrences: Sequence[FrameOccurrence],
    seeds: Sequence[Keyframe],
    direction: PropagationDirection,
) -> dict[UUID, tuple[FrameOccurrence, ...]]:
    """Each seed's object id, mapped to the occurrences it is carried to, ascending.

    ``occurrences`` are ascending by position and hold every seed's occurrence. A
    walk leaves the seed's occurrence and stops before any occurrence that is a
    seed's or decodes to a seed's asset.
    """
    seeded = {seed.occurrence_id for seed in seeds} | {seed.asset_id for seed in seeds}
    index = {one.id: at for at, one in enumerate(occurrences)}
    reach: dict[UUID, tuple[FrameOccurrence, ...]] = {}
    for seed in seeds:
        at = index[seed.occurrence_id]
        before: list[FrameOccurrence] = []
        after: list[FrameOccurrence] = []
        if direction is not PropagationDirection.FORWARD:
            for one in reversed(occurrences[:at]):
                if one.id in seeded or one.asset_id in seeded:
                    break
                before.append(one)
        if direction is not PropagationDirection.BACKWARD:
            for one in occurrences[at + 1 :]:
                if one.id in seeded or one.asset_id in seeded:
                    break
                after.append(one)
        reach[seed_object_id(seed)] = (*reversed(before), *after)
    return reach


def affected_occurrences(
    occurrences: Sequence[FrameOccurrence],
    before: Sequence[Keyframe],
    after: Sequence[Keyframe],
    direction: PropagationDirection,
) -> tuple[FrameOccurrence, ...]:
    """The occurrences whose proposals change when ``before``'s seeds become ``after``'s.

    An occurrence is affected when the seeds reaching it, in rank order and at the
    revisions they were read at, differ: an edited seed's reach, a deleted seed's
    frame and the reach its neighbours gain, an added keyframe's frame and what it
    takes over. ``occurrences`` are ascending and hold every seed of both.
    """

    def ranked(seeds: Sequence[Keyframe]) -> dict[UUID, tuple[tuple[UUID, UUID, str], ...]]:
        reach = propagation_reach(occurrences, seeds, direction)
        reaching: dict[UUID, list[Keyframe]] = {}
        for seed in seeds:
            for occurrence in reach[seed_object_id(seed)]:
                reaching.setdefault(occurrence.id, []).append(seed)
        return {
            one.id: tuple(
                (seed.annotation_id, seed.occurrence_id, seed.revision)
                for seed in rank_seeds(one.position, reaching[one.id])
            )
            for one in occurrences
            if one.id in reaching
        }

    old, new = ranked(before), ranked(after)
    return tuple(one for one in occurrences if old.get(one.id, ()) != new.get(one.id, ()))


def rank_seeds(position: int, seeds: Sequence[Keyframe]) -> list[Keyframe]:
    """``seeds`` in the order their answers at ``position`` are ranked."""
    return sorted(
        seeds,
        key=lambda seed: (abs(seed.position - position), seed.position, str(seed.annotation_id)),
    )


def propagation_proposal_id(
    origin: PropagationOrigin,
    *,
    occurrence_id: UUID,
    position: int,
    asset_id: UUID,
    content_hash: str,
    seed_annotation_id: UUID,
    seed_occurrence_id: UUID,
    rank: int,
    confidence: float,
    geometry: Geometry,
    attributes: Mapping[str, AttributeValue],
) -> UUID:
    """The id a propagated proposal with this content, made against this origin, has.

    An origin with no earlier seeds gives the ids it gave before they were recorded.
    """
    canonical = json.dumps(
        {
            "origin": origin.model_dump(
                mode="json", exclude=None if origin.earlier_seeds else {"earlier_seeds"}
            ),
            "occurrence_id": str(occurrence_id),
            "position": position,
            "asset_id": str(asset_id),
            "content_hash": content_hash,
            "seed_annotation_id": str(seed_annotation_id),
            "seed_occurrence_id": str(seed_occurrence_id),
            "rank": rank,
            "confidence": confidence,
            "geometry": geometry.model_dump(mode="json"),
            "attributes": dict(attributes),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return uuid5(PROPAGATION_NAMESPACE, canonical)


def propagation_proposal_matches(origin: PropagationOrigin, proposal: PropagationProposal) -> bool:
    """Whether ``proposal`` is, unchanged, one that was proposed against ``origin``."""
    return proposal.id == propagation_proposal_id(
        origin,
        occurrence_id=proposal.occurrence_id,
        position=proposal.position,
        asset_id=proposal.asset_id,
        content_hash=proposal.content_hash,
        seed_annotation_id=proposal.seed_annotation_id,
        seed_occurrence_id=proposal.seed_occurrence_id,
        rank=proposal.rank,
        confidence=proposal.confidence,
        geometry=proposal.geometry,
        attributes=proposal.attributes,
    )
