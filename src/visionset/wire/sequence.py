# usage: from visionset.wire import sequence
"""Sequence auto-labeling as the CLI and MCP publish it: a run, a review, an acceptance.

Beside ``wire/__init__.py`` rather than in it, so the two surfaces' projections of
:mod:`visionset.kernel.domain.sequence_labeling` read as one unit. The keys agree, key
for key and value for value, with ``visionset.server.sequence_models``: a run here is
``GET /jobs/{id}/sequence-proposals/{run_id}``, a review the review route's answer and
an acceptance the accept route's. The ``*_from`` readers take a run's ``origin`` and
``proposals`` back exactly as they were published, for review, accept or refresh.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from pydantic import ConfigDict, with_config
from typing_extensions import TypedDict

from visionset.kernel.domain import (
    Keyframe,
    PropagationOrigin,
    PropagationProposal,
    PropagationProposalSet,
    SequenceProposalState,
    SequenceRefreshChanges,
    SequenceRun,
)
from visionset.kernel.services.propagation_service import PropagationAcceptance
from visionset.wire import annotation, geometry, shapes

closed = with_config(ConfigDict(extra="forbid"))

Direction = Literal["forward", "backward", "bidirectional"]


@closed
class SequenceKeyframe(TypedDict):
    source_id: str
    occurrence_id: str
    position: int
    asset_id: str
    annotation_id: str
    label_class: str
    geometry_type: str
    revision: str


@closed
class SequenceOrigin(TypedDict):
    job_id: str
    source_id: str
    start: int
    end: int
    direction: Direction
    schema_version: int
    label_class: str
    seeds: list[SequenceKeyframe]
    connection_id: str
    model_id: str
    model_revision: str
    model_ref: str
    runtime: str | None
    algorithm: str
    known: list[str]
    earlier_seeds: list[str]


@closed
class SequenceProposal(TypedDict):
    id: str
    occurrence_id: str
    position: int
    asset_id: str
    content_hash: str
    seed_annotation_id: str
    seed_occurrence_id: str
    rank: int
    confidence: float
    geometry: shapes.Geometry
    attributes: dict[str, shapes.AttributeValue]


@closed
class SkippedOccurrence(TypedDict):
    occurrence_id: str
    position: int
    asset_id: str
    progress: str | None


@closed
class SequenceProposalSet(TypedDict):
    origin: SequenceOrigin
    proposals: list[SequenceProposal]
    skipped: list[SkippedOccurrence]
    discarded: int
    frames_run: int


@closed
class CarriedProposal(TypedDict):
    old_id: str
    new_id: str


@closed
class SequenceRefreshShape(TypedDict):
    affected: list[str]
    carried: list[CarriedProposal]
    superseded: list[str]


@closed
class SequenceRunShape(TypedDict):
    id: str
    state: str
    done: int | None
    total: int | None
    error_code: str | None
    outcome: Literal["completed", "cancelled"] | None
    proposals: SequenceProposalSet | None
    unanswered: int
    refresh: SequenceRefreshShape | None


@closed
class SequenceProposalStatus(TypedDict):
    proposal: SequenceProposal
    status: str
    reasons: list[str]


@closed
class SequenceReview(TypedDict):
    proposals: list[SequenceProposalStatus]


def keyframe(value: Keyframe) -> SequenceKeyframe:
    return {
        "source_id": str(value.source_id),
        "occurrence_id": str(value.occurrence_id),
        "position": value.position,
        "asset_id": str(value.asset_id),
        "annotation_id": str(value.annotation_id),
        "label_class": value.label_class,
        "geometry_type": value.geometry_type.value,
        "revision": value.revision,
    }


def origin(value: PropagationOrigin) -> SequenceOrigin:
    """What a run was made against: sent back unchanged to review or accept from it."""
    return {
        "job_id": str(value.job_id),
        "source_id": str(value.sequence.source_id),
        "start": value.sequence.start,
        "end": value.sequence.end,
        "direction": value.direction.value,
        "schema_version": value.schema_version,
        "label_class": value.label_class,
        "seeds": [keyframe(one) for one in value.seeds],
        "connection_id": str(value.connection_id),
        "model_id": value.model_id,
        "model_revision": value.model_revision,
        "model_ref": value.model_ref,
        "runtime": value.runtime,
        "algorithm": value.algorithm,
        "known": [str(one) for one in value.known],
        "earlier_seeds": [str(one) for one in value.earlier_seeds],
    }


def proposal(value: PropagationProposal) -> SequenceProposal:
    return {
        "id": str(value.id),
        "occurrence_id": str(value.occurrence_id),
        "position": value.position,
        "asset_id": str(value.asset_id),
        "content_hash": value.content_hash,
        "seed_annotation_id": str(value.seed_annotation_id),
        "seed_occurrence_id": str(value.seed_occurrence_id),
        "rank": value.rank,
        "confidence": value.confidence,
        "geometry": geometry(value.geometry),
        "attributes": dict(value.attributes),
    }


def proposal_set(value: PropagationProposalSet) -> SequenceProposalSet:
    """What a run proposed, in position then rank order. Nothing of it is stored."""
    return {
        "origin": origin(value.origin),
        "proposals": [proposal(one) for one in value.proposals],
        "skipped": [
            {
                "occurrence_id": str(one.occurrence_id),
                "position": one.position,
                "asset_id": str(one.asset_id),
                "progress": None if one.progress is None else one.progress.value,
            }
            for one in value.skipped
        ],
        "discarded": value.discarded,
        "frames_run": value.frames_run,
    }


def refresh(value: SequenceRefreshChanges) -> SequenceRefreshShape:
    """What a refresh run changed against the run it corrected."""
    return {
        "affected": [str(one) for one in value.affected],
        "carried": [{"old_id": str(old), "new_id": str(new)} for old, new in value.carried.items()],
        "superseded": [str(one) for one in value.superseded],
    }


def run(value: SequenceRun) -> SequenceRunShape:
    """A propose or refresh run as it stands; its proposals once it completed or was cancelled."""
    result = value.result
    return {
        "id": str(value.id),
        "state": value.state.value,
        "done": None if value.progress is None else value.progress.done,
        "total": None if value.progress is None else value.progress.total,
        "error_code": value.error_code,
        "outcome": None if result is None else result.outcome.value,
        "proposals": None if result is None else proposal_set(result.proposals),
        "unanswered": 0 if result is None else result.unanswered,
        "refresh": None if value.refresh is None else refresh(value.refresh),
    }


def review(states: Sequence[SequenceProposalState]) -> SequenceReview:
    """Each distinct proposal with its status, in the order asked."""
    return {
        "proposals": [
            {
                "proposal": proposal(one.proposal),
                "status": one.status.value,
                "reasons": [reason.value for reason in one.reasons],
            }
            for one in states
        ]
    }


def acceptance(value: PropagationAcceptance) -> shapes.ProposalAcceptance:
    """What an acceptance stored, and how many selected proposals were already stored."""
    return {
        "written": [annotation(one) for one in value.written],
        "already_accepted": value.already_accepted,
    }


def origin_from(raw: Mapping[str, Any]) -> PropagationOrigin:
    """A run's ``origin``, read back.

    Raises:
        ValueError: it does not parse as an origin.
        InvalidSequenceRange: its range starts after its end.
    """
    fields = dict(raw)
    try:
        sequence = {key: fields.pop(key) for key in ("source_id", "start", "end")}
    except KeyError as exc:
        raise ValueError(f"the origin has no {exc.args[0]}") from None
    return PropagationOrigin.model_validate({**fields, "sequence": sequence})


def proposals_from(raw: Sequence[Mapping[str, Any]]) -> list[PropagationProposal]:
    """A run's ``proposals``, read back. Raises ``ValueError`` if one does not parse."""
    return [PropagationProposal.model_validate(one) for one in raw]
