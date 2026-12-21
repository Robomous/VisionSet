# usage: from visionset.kernel.domain import ProposeSequenceRequest, sequence_request
"""The typed contract every sequence auto-labeling operation is asked and answered in.

Four operations - propose, refresh, review and accept - each take one frozen
request model and pass it through :func:`sequence_request`, the one validation
boundary: a field of the wrong type, a missing one or an unknown one is refused
as ``INVALID_SEQUENCE_REQUEST`` before anything is read. ``direction`` has no
default. What a request means is then decided by ``PropagationService``, whose
reads come from one snapshot and whose ``accept`` writes all or none; nothing
here reads or writes the workspace.

A run reports :class:`SequenceProgress` and ends ``completed`` or ``cancelled``.
A cancelled run keeps the proposals for the frames already answered, reviewable
and acceptable like any others, and discards the rest. Nothing is confirmed
except by ``accept``.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.kernel.domain.job import BackgroundJobState
from visionset.kernel.domain.keyframe import Keyframe
from visionset.kernel.domain.propagation import (
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    PropagationRefresh,
)
from visionset.kernel.domain.proposal_review import ProposalStaleReason, ProposalStatus
from visionset.kernel.domain.tracking import SequenceRange
from visionset.kernel.errors import InvalidSequenceRequest

_STRICT = ConfigDict(frozen=True, extra="forbid")

#: A queued propose run: its payload is a ``ProposeSequenceRequest``, its result
#: a ``SequenceProposalResult`` under :data:`SEQUENCE_PROPOSALS_RESULT_KEY`.
SEQUENCE_PROPOSAL_JOB_TYPE: Final = "annotation.sequence_proposal"
SEQUENCE_PROPOSALS_RESULT_KEY: Final = "sequence_proposals"
#: A queued refresh run: its payload is a ``RefreshSequenceRequest``, its result
#: a ``SequenceRefreshResult`` under :data:`SEQUENCE_REFRESH_RESULT_KEY`.
SEQUENCE_REFRESH_JOB_TYPE: Final = "annotation.sequence_refresh"
SEQUENCE_REFRESH_RESULT_KEY: Final = "sequence_refresh"


class ProposeSequenceRequest(BaseModel):
    """Carry one object from ``seeds`` through ``sequence`` in ``direction``."""

    model_config = _STRICT

    job_id: UUID
    connection_id: UUID
    #: Keyframes as ``KeyframeService`` read them, all of one object.
    seeds: tuple[Keyframe, ...]
    sequence: SequenceRange
    direction: PropagationDirection
    #: The driver the caller expects the connection to record; another one is
    #: ``PROPOSAL_STALE``. ``None`` accepts whichever it records.
    runtime: str | None = None


class RefreshSequenceRequest(BaseModel):
    """Rerun ``origin``'s proposals after a correction to its keyframes."""

    model_config = _STRICT

    job_id: UUID
    origin: PropagationOrigin
    proposals: tuple[PropagationProposal, ...]
    #: The object's keyframes as read after the correction.
    seeds: tuple[Keyframe, ...]


class ReviewSequenceRequest(BaseModel):
    """Read where each of ``proposals`` stands."""

    model_config = _STRICT

    job_id: UUID
    origin: PropagationOrigin
    proposals: tuple[PropagationProposal, ...]
    #: The proposals the caller holds as rejected; never stored.
    rejected: tuple[UUID, ...] = ()


class AcceptSequenceRequest(BaseModel):
    """Store the selected ``proposals``, all or none."""

    model_config = _STRICT

    job_id: UUID
    origin: PropagationOrigin
    proposals: tuple[PropagationProposal, ...]


SequenceRequestModel = TypeVar(
    "SequenceRequestModel",
    ProposeSequenceRequest,
    RefreshSequenceRequest,
    ReviewSequenceRequest,
    AcceptSequenceRequest,
)


class SequenceOutcome(StrEnum):
    """How a run ended."""

    COMPLETED = "completed"
    #: Told to stop: the answered frames' proposals are kept, the rest discarded.
    CANCELLED = "cancelled"


class SequenceProgress(BaseModel):
    """Frames answered of the frames a run asks; ``done`` never decreases within a run."""

    model_config = _STRICT

    done: int = Field(ge=0)
    total: int = Field(ge=0)

    @model_validator(mode="after")
    def _bounded(self) -> SequenceProgress:
        if self.done > self.total:
            raise ValueError(f"done ({self.done}) exceeds total ({self.total})")
        return self


class SequenceProposalResult(BaseModel):
    """What a propose run made, and how it ended."""

    model_config = _STRICT

    outcome: SequenceOutcome
    proposals: PropagationProposalSet
    #: Frames the run asked about and never got an answer for; ``0`` unless cancelled.
    unanswered: int = Field(default=0, ge=0)


class SequenceRefreshChanges(BaseModel):
    """What a refresh run changed against the run it corrected; see ``PropagationRefresh``."""

    model_config = _STRICT

    affected: tuple[UUID, ...] = ()
    carried: dict[UUID, UUID] = Field(default_factory=dict)
    superseded: tuple[UUID, ...] = ()


class SequenceRefreshResult(BaseModel):
    """What a refresh run made, and how it ended."""

    model_config = _STRICT

    outcome: SequenceOutcome
    refresh: PropagationRefresh
    unanswered: int = Field(default=0, ge=0)

    def proposed(self) -> SequenceProposalResult:
        """The run's proposals, as a propose run reports them."""
        return SequenceProposalResult(
            outcome=self.outcome, proposals=self.refresh.proposals, unanswered=self.unanswered
        )

    def changes(self) -> SequenceRefreshChanges:
        return SequenceRefreshChanges(
            affected=self.refresh.affected,
            carried=self.refresh.carried,
            superseded=self.refresh.superseded,
        )


class SequenceProposalState(BaseModel):
    """One proposal and its status at the moment it was read; ``reasons`` only when stale."""

    model_config = _STRICT

    proposal: PropagationProposal
    status: ProposalStatus
    reasons: tuple[ProposalStaleReason, ...] = ()


class SequenceRun(BaseModel):
    """A queued propose or refresh run as it stands.

    ``result`` is kept once it completed or was cancelled; a refresh run's also
    carries ``refresh``, what it changed against the run it corrected.
    """

    model_config = _STRICT

    id: UUID
    state: BackgroundJobState
    #: ``None`` until the run has counted the frames it asks.
    progress: SequenceProgress | None = None
    #: The stable code of a failed run's refusal, when it was a declared one.
    error_code: str | None = None
    result: SequenceProposalResult | None = None
    refresh: SequenceRefreshChanges | None = None


def sequence_request(
    model: type[SequenceRequestModel],
    request: SequenceRequestModel | Mapping[str, Any],
) -> SequenceRequestModel:
    """``request`` as ``model``: the one validation every operation passes through.

    Raises:
        InvalidSequenceRequest: a field is missing, unknown or of the wrong type,
            or ``request`` is another operation's model.
        InvalidSequenceRange: the range starts after its end.
    """
    if isinstance(request, BaseModel):
        if not isinstance(request, model):
            raise InvalidSequenceRequest(
                f"a {model.__name__} is required, not a {type(request).__name__}"
            )
        # model_construct and model_copy(update=...) skip validation, so an instance is
        # validated again from its fields.
        request = request.model_dump(warnings=False)
    try:
        return model.model_validate(request)
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "request"
        raise InvalidSequenceRequest(
            f"{model.__name__}.{where}: {first['msg']} ({error.error_count()} problem(s) in all)"
        ) from error
