# usage: from visionset.server.sequence_models import SequenceProposalRequest, SequenceRunOut
"""Sequence auto-labeling on the wire: propose and refresh requests, the run, review, acceptance.

Beside ``models.py`` rather than in it, for the reason ``signal_models.py`` is: the
module is at its size ceiling. A class docstring ships verbatim in ``openapi.json``.
Request bodies become the SDK's request mappings unchanged, so the SDK's validation
is the one that refuses them.
"""

from __future__ import annotations

from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain import (
    AssetProgress,
    BackgroundJobState,
    GeometryType,
    Keyframe,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    ProposalStaleReason,
    ProposalStatus,
    SequenceOutcome,
    SequenceProposalState,
    SequenceRefreshChanges,
    SequenceRun,
)
from visionset.kernel.errors import InvalidSequenceRange, ProposalMismatch
from visionset.kernel.services.propagation_service import PropagationAcceptance
from visionset.server.models import AnnotationOut, GeometryBody, ProposalAcceptanceOut, geometry_of

_FORBID = ConfigDict(extra="forbid")


class KeyframeRefBody(BaseModel):
    """A confirmed label at one occurrence, to seed the run from."""

    model_config = _FORBID

    occurrence_id: UUID
    annotation_id: UUID


class SequenceProposalRequest(BaseModel):
    """Carry one object from its keyframes through positions `start` to `end` of a sequence."""

    model_config = _FORBID

    connection_id: UUID
    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    #: Keyframes of one object: one class, inside the range.
    seeds: list[KeyframeRefBody]
    #: Required; there is no default direction.
    direction: PropagationDirection
    #: The driver the caller expects the connection to record; another is `PROPOSAL_STALE`.
    runtime: str | None = None


class KeyframeBody(BaseModel):
    """A seed as the run read it; `revision` is its label's content at that moment."""

    model_config = _FORBID

    source_id: UUID
    occurrence_id: UUID
    position: int
    asset_id: UUID
    annotation_id: UUID
    label_class: str
    geometry_type: GeometryType
    revision: str

    @classmethod
    def of(cls, keyframe: Keyframe) -> Self:
        return cls.model_validate(keyframe.model_dump())


class PropagationOriginBody(BaseModel):
    """What a run was made against. Sent back unchanged to review or accept from it."""

    model_config = _FORBID

    job_id: UUID
    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    direction: PropagationDirection
    schema_version: int = Field(ge=1)
    label_class: str
    seeds: list[KeyframeBody]
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    runtime: str | None
    algorithm: str
    #: Confirmed labels of the class in the range that are not seeds.
    known: list[UUID]
    #: Keyframes of the runs this one refreshes that no longer seed it, by annotation id.
    earlier_seeds: list[UUID] = Field(default_factory=list)

    @classmethod
    def of(cls, origin: PropagationOrigin) -> Self:
        fields = origin.model_dump(exclude={"sequence", "seeds"})
        return cls(
            **fields,
            source_id=origin.sequence.source_id,
            start=origin.sequence.start,
            end=origin.sequence.end,
            seeds=[KeyframeBody.of(one) for one in origin.seeds],
        )

    def asked(self) -> dict[str, Any]:
        fields = self.model_dump(exclude={"source_id", "start", "end"})
        fields["sequence"] = {"source_id": self.source_id, "start": self.start, "end": self.end}
        return fields


class PropagationProposalBody(BaseModel):
    """Where one seed's object is at one occurrence. Sent back unchanged."""

    model_config = _FORBID

    #: The id the label is stored under once accepted.
    id: UUID
    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    content_hash: str
    seed_annotation_id: UUID
    seed_occurrence_id: UUID
    #: `0` for the nearest seed at this occurrence; higher ranks are other seeds' answers.
    rank: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    #: In the asset's native pixel frame.
    geometry: GeometryBody
    attributes: dict[str, bool | float | str] = Field(default_factory=dict)

    @classmethod
    def of(cls, proposal: PropagationProposal) -> Self:
        return cls(
            **proposal.model_dump(exclude={"geometry"}), geometry=geometry_of(proposal.geometry)
        )

    def asked(self) -> dict[str, Any]:
        return {**self.model_dump(exclude={"geometry"}), "geometry": self.geometry.to_domain()}


class SkippedOccurrenceOut(BaseModel):
    """A reached occurrence that got no proposal; `progress` is null when the job lacks it."""

    occurrence_id: UUID
    position: int
    asset_id: UUID
    progress: AssetProgress | None


class PropagationProposalSetOut(BaseModel):
    """What a run proposed, in position then rank order. Nothing is stored."""

    origin: PropagationOriginBody
    proposals: list[PropagationProposalBody]
    skipped: list[SkippedOccurrenceOut]
    #: Answers dropped for a geometry the class does not admit or that misses the frame.
    discarded: int
    frames_run: int

    @classmethod
    def of(cls, proposed: PropagationProposalSet) -> Self:
        return cls(
            origin=PropagationOriginBody.of(proposed.origin),
            proposals=[PropagationProposalBody.of(one) for one in proposed.proposals],
            skipped=[SkippedOccurrenceOut(**one.model_dump()) for one in proposed.skipped],
            discarded=proposed.discarded,
            frames_run=proposed.frames_run,
        )


class CarriedProposalOut(BaseModel):
    """A proposal kept unchanged: its id in the corrected run and in this one."""

    old_id: UUID
    new_id: UUID


class SequenceRefreshOut(BaseModel):
    """What a refresh run changed against the run it corrected."""

    #: Occurrences the correction changed, by position.
    affected: list[UUID]
    carried: list[CarriedProposalOut]
    #: Old proposals neither carried nor accepted.
    superseded: list[UUID]

    @classmethod
    def of(cls, changes: SequenceRefreshChanges) -> Self:
        return cls(
            affected=list(changes.affected),
            carried=[
                CarriedProposalOut(old_id=old, new_id=new) for old, new in changes.carried.items()
            ],
            superseded=list(changes.superseded),
        )


class SequenceRunOut(BaseModel):
    """A propose or refresh run as it stands; its proposals once completed or cancelled."""

    id: UUID
    state: BackgroundJobState
    #: Frames answered of `total`; both null until the run has counted its frames.
    done: int | None
    total: int | None
    #: A failed run's stable refusal code, such as `SEQUENCE_SESSION_UNSUPPORTED`.
    error_code: str | None
    outcome: SequenceOutcome | None
    proposals: PropagationProposalSetOut | None
    #: Frames a cancelled run never answered.
    unanswered: int
    #: Null except for a refresh run with proposals.
    refresh: SequenceRefreshOut | None

    @classmethod
    def of(cls, run: SequenceRun) -> Self:
        result = run.result
        return cls(
            id=run.id,
            state=run.state,
            done=None if run.progress is None else run.progress.done,
            total=None if run.progress is None else run.progress.total,
            error_code=run.error_code,
            outcome=None if result is None else result.outcome,
            proposals=None if result is None else PropagationProposalSetOut.of(result.proposals),
            unanswered=0 if result is None else result.unanswered,
            refresh=None if run.refresh is None else SequenceRefreshOut.of(run.refresh),
        )


def selection(
    origin: PropagationOriginBody, proposals: list[PropagationProposalBody]
) -> tuple[PropagationOrigin, list[PropagationProposal]]:
    """The origin and proposals as proposed.

    Raises:
        ProposalMismatch: they do not parse as an origin and proposals.
    """
    try:
        return (
            PropagationOrigin.model_validate(origin.asked()),
            [PropagationProposal.model_validate(one.asked()) for one in proposals],
        )
    except (ValueError, InvalidSequenceRange) as exc:
        raise ProposalMismatch(f"the proposals do not parse as proposed: {exc}") from None


class SequenceReviewRequest(BaseModel):
    """Proposals of one run to read the status of; `rejected` is the caller's, never stored."""

    model_config = _FORBID

    origin: PropagationOriginBody
    proposals: list[PropagationProposalBody]
    rejected: list[UUID] = Field(default_factory=list)


class SequenceRefreshRequest(BaseModel):
    """A run to recompute, and every keyframe of the object now."""

    model_config = _FORBID

    origin: PropagationOriginBody
    proposals: list[PropagationProposalBody]
    seeds: list[KeyframeRefBody]


class SequenceProposalStateOut(BaseModel):
    proposal: PropagationProposalBody
    status: ProposalStatus
    #: Why it is `stale`; empty otherwise.
    reasons: list[ProposalStaleReason]


class SequenceReviewOut(BaseModel):
    """Each distinct proposal with its status, in the order sent."""

    proposals: list[SequenceProposalStateOut]

    @classmethod
    def of(cls, states: tuple[SequenceProposalState, ...]) -> Self:
        return cls(
            proposals=[
                SequenceProposalStateOut(
                    proposal=PropagationProposalBody.of(one.proposal),
                    status=one.status,
                    reasons=list(one.reasons),
                )
                for one in states
            ]
        )


class SequenceAcceptRequest(BaseModel):
    """The proposals a person selected, and the origin they were proposed against."""

    model_config = _FORBID

    origin: PropagationOriginBody
    proposals: list[PropagationProposalBody]


def acceptance_of(acceptance: PropagationAcceptance) -> ProposalAcceptanceOut:
    return ProposalAcceptanceOut(
        written=[AnnotationOut.of(one) for one in acceptance.written],
        already_accepted=acceptance.already_accepted,
    )
