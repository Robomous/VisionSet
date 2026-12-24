# usage: from visionset.mcp import sequences
"""Sequence tools: carry one object from confirmed keyframes through a sequence, then accept.

Each tool is a call of ``visionset.inference.SequenceLabeling``. ``propose_sequence``
and ``refresh_sequence_proposals`` block and record their run, as ``propose_tracks``
does, so ``get_sequence_run`` reads a run whose answer was lost. There is no cancel
tool: cancelling the request stops the run between answers, and its answered frames'
proposals stay readable by run id.
Nothing is written to the dataset except by ``accept_sequence_proposals``.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

import anyio.from_thread
from mcp.server.mcpserver import Context
from pydantic import BaseModel, ConfigDict, Field, with_config

from visionset.inference import (
    SequenceLabeling,
    keyframe_propose_request,
    keyframe_refresh_request,
    record_refresh_run,
    record_sequence_run,
)
from visionset.kernel import InvalidSequenceRange, ProposalMismatch
from visionset.kernel.domain import (
    Geometry,
    GeometryType,
    PropagationDirection,
    PropagationOrigin,
    PropagationProposal,
    SequenceOutcome,
)
from visionset.kernel.services import InferenceConnectionService
from visionset.mcp._autostart import autostarting
from visionset.mcp._progress import call_cancelled, reporting
from visionset.mcp._resolve import identifier
from visionset.mcp._workspace import opened_workspace
from visionset.wire import sequence as wire_sequence
from visionset.wire import shapes

JobRef = Annotated[
    str, Field(description="The annotation job, by id. It must carry the sequence's frames.")
]
RunRef = Annotated[
    str,
    Field(
        description="The run, by the `id` `propose_sequence` or `refresh_sequence_proposals` "
        "answered or reported."
    ),
]


closed = with_config(ConfigDict(extra="forbid"))


@closed
class SequenceProposalsAccepted(shapes.ProposalAcceptance):
    job_started: bool


class KeyframeRefInput(BaseModel):
    """A confirmed label of the object at one occurrence, to seed the run from."""

    model_config = ConfigDict(extra="forbid")

    occurrence_id: UUID
    annotation_id: UUID


class SequenceKeyframeInput(BaseModel):
    """A seed as the run read it, sent back unchanged."""

    model_config = ConfigDict(extra="forbid")

    source_id: UUID
    occurrence_id: UUID
    position: int
    asset_id: UUID
    annotation_id: UUID
    label_class: str
    geometry_type: GeometryType
    revision: str


class SequenceOriginInput(BaseModel):
    """`propose_sequence`'s `proposals.origin`, sent back unchanged."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    direction: PropagationDirection
    schema_version: int = Field(ge=1)
    label_class: str
    seeds: list[SequenceKeyframeInput]
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    runtime: str | None
    algorithm: str
    known: list[UUID]
    earlier_seeds: list[UUID] = Field(default_factory=list)


class SequenceProposalInput(BaseModel):
    """One proposal, exactly as `propose_sequence` returned it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    content_hash: str
    seed_annotation_id: UUID
    seed_occurrence_id: UUID
    rank: int = Field(ge=0)
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry
    attributes: dict[str, bool | float | str] = Field(default_factory=dict)


OriginArgument = Annotated[
    SequenceOriginInput, Field(description="The run's `proposals.origin`, unchanged.")
]


def _selection(
    origin: SequenceOriginInput, proposals: list[SequenceProposalInput]
) -> tuple[PropagationOrigin, list[PropagationProposal]]:
    try:
        return (
            wire_sequence.origin_from(origin.model_dump(mode="json")),
            wire_sequence.proposals_from([one.model_dump(mode="json") for one in proposals]),
        )
    except (ValueError, InvalidSequenceRange) as exc:
        raise ProposalMismatch(f"the proposals do not parse as proposed: {exc}") from None


def propose_sequence(
    job_id: JobRef,
    connection: Annotated[
        str, Field(description="A connection whose model opens a sequence session, by name or id.")
    ],
    source_id: Annotated[
        str, Field(description="The video or image-sequence source, by id (from `list_sources`).")
    ],
    start: Annotated[int, Field(ge=0, description="The first position of the range.")],
    end: Annotated[int, Field(ge=0, description="The last position of the range, inclusive.")],
    seeds: Annotated[
        list[KeyframeRefInput],
        Field(
            description=(
                "Confirmed labels of one object, one class, inside the range: each an "
                "`occurrence_id` (from `list_frame_occurrences`) and an `annotation_id`."
            )
        ),
    ],
    direction: Annotated[
        PropagationDirection,
        Field(description="Which way from each seed. Required: there is no default."),
    ],
    runtime: Annotated[
        str | None,
        Field(description="The driver the connection must record; another is PROPOSAL_STALE."),
    ] = None,
    ctx: Context[Any, Any] | None = None,
) -> wire_sequence.SequenceRunShape:
    """Carry one object from its confirmed keyframes through a range of a sequence.

    Writes nothing to the dataset and accepts nothing. Blocks until the run ends: one
    session answer per frame (send a `progressToken` for progress). The run is
    recorded under an `id`, named in the first progress message and in the answer;
    if the answer is lost, read it with `get_sequence_run` rather than running again.
    Cancelling the request stops the run at its next frame: the answered frames'
    proposals are kept, `outcome: cancelled`, and readable there.

    Refused before anything runs: INFERENCE_CONNECTION_NOT_SET_UP (and the other
    runtime refusals) for a connection that cannot run here, INVALID_SEQUENCE_REQUEST
    (no seed, a seed twice), INVALID_SEQUENCE_RANGE, SEQUENCE_LIMIT_EXCEEDED, SOURCE_NOT_SEQUENCE,
    KEYFRAME_SOURCE_MISMATCH, KEYFRAME_CLASS_MISMATCH, ASSET_NOT_JUDGED for a seed nobody
    judged, PROMPT_POINT_OUT_OF_BOUNDS for a seed box with no area on its frame,
    PROPOSAL_STALE for another `runtime`. A model with no sequence session is
    SEQUENCE_SESSION_UNSUPPORTED.

    To read statuses pass `proposals.origin` and some `proposals.proposals` unchanged
    to `review_sequence_proposals`; to store some, to `accept_sequence_proposals`.
    """
    message = "Propagating frames"

    def recorded(run_id: UUID) -> None:
        nonlocal message
        message = f"Propagating frames (run {run_id}; read with get_sequence_run)"

    job = identifier(job_id, what="job_id")
    with opened_workspace() as workspace, reporting(ctx) as report:
        request = keyframe_propose_request(
            workspace,
            job_id=job,
            connection_id=InferenceConnectionService(workspace).resolve(connection).id,
            source_id=identifier(source_id, what="source_id"),
            start=start,
            end=end,
            seeds=[(one.occurrence_id, one.annotation_id) for one in seeds],
            direction=direction,
            runtime=runtime,
        )
        found = record_sequence_run(
            workspace,
            request,
            on_recorded=recorded,
            on_progress=lambda progress: report(progress.done, progress.total, message),
            should_stop=call_cancelled,
        )
    if (
        found.result is not None
        and found.result.outcome is SequenceOutcome.CANCELLED
        and call_cancelled()
    ):
        anyio.from_thread.check_cancelled()
    return wire_sequence.run(found)


def refresh_sequence_proposals(
    job_id: JobRef,
    origin: OriginArgument,
    proposals: Annotated[
        list[SequenceProposalInput],
        Field(description="The run's `proposals.proposals`, each exactly as proposed."),
    ],
    seeds: Annotated[
        list[KeyframeRefInput],
        Field(
            description=(
                "Every keyframe of the object now, after the person's correction: each an "
                "`occurrence_id` and an `annotation_id`."
            )
        ),
    ],
    ctx: Context[Any, Any] | None = None,
) -> wire_sequence.SequenceRunShape:
    """Recompute a sequence run after a person corrected its keyframes. Writes nothing.

    Only the frames whose ranked seeds changed are rerun; a keyframe the correction did
    not touch bounds them, and when none changed no model runs. The answer is a new run:
    its `proposals`, and `refresh` with `affected` occurrences, `carried` (each kept
    proposal's `old_id` and `new_id`) and `superseded` old ids. Blocks and records the
    run as `propose_sequence` does, and cancelling the request stops it the same way.

    Refused before anything runs: PROPOSAL_MISMATCH for an origin or proposal not as
    proposed, KEYFRAME_CLASS_MISMATCH for seeds of another class, PROPOSAL_STALE when the
    schema pin or the connection's model moved, INVALID_SEQUENCE_REQUEST for no seed, and
    every keyframe refusal of `propose_sequence`. Never call it on your own judgment to
    get rid of stale proposals: a correction is the person's.
    """
    message = "Propagating frames"

    def recorded(run_id: UUID) -> None:
        nonlocal message
        message = f"Propagating frames (run {run_id}; read with get_sequence_run)"

    parsed_origin, parsed = _selection(origin, proposals)
    with opened_workspace() as workspace, reporting(ctx) as report:
        request = keyframe_refresh_request(
            workspace,
            job_id=identifier(job_id, what="job_id"),
            origin=parsed_origin,
            proposals=parsed,
            seeds=[(one.occurrence_id, one.annotation_id) for one in seeds],
        )
        found = record_refresh_run(
            workspace,
            request,
            on_recorded=recorded,
            on_progress=lambda progress: report(progress.done, progress.total, message),
            should_stop=call_cancelled,
        )
    if (
        found.result is not None
        and found.result.outcome is SequenceOutcome.CANCELLED
        and call_cancelled()
    ):
        anyio.from_thread.check_cancelled()
    return wire_sequence.run(found)


def get_sequence_run(job_id: JobRef, run_id: RunRef) -> wire_sequence.SequenceRunShape:
    """Read where a propose or refresh run of this job stands, and its proposals once it ended.

    Writes nothing. `state` is the run's; `done` of `total` frames are answered.
    Once it completed or was cancelled, `outcome`, `proposals` and `unanswered` are
    set; a failed run carries `error_code`. A run started over the API or the CLI
    reads the same way. BACKGROUND_JOB_NOT_FOUND for a run that is not this job's.
    """
    with opened_workspace() as workspace:
        found = SequenceLabeling(workspace).run(
            identifier(job_id, what="job_id"), identifier(run_id, what="run_id")
        )
    return wire_sequence.run(found)


def review_sequence_proposals(
    job_id: JobRef,
    origin: OriginArgument,
    proposals: Annotated[
        list[SequenceProposalInput],
        Field(description="The proposals to read the status of, each exactly as proposed."),
    ],
    rejected: Annotated[
        list[UUID] | None,
        Field(description="Proposal ids the person rejected; answered `rejected`, never stored."),
    ] = None,
) -> wire_sequence.SequenceReview:
    """Read each proposal's status: `pending`, `accepted`, `rejected` or `stale`. Writes nothing.

    `stale` means a seed, the schema pin, the connection or the frame moved since the
    run; `reasons` names the causes found. A seed restored to what the run read makes its
    proposals current again; after a real correction, refresh or propose again.
    PROPOSAL_MISMATCH for a proposal that is not, unchanged, one made against `origin`.
    """
    parsed_origin, parsed = _selection(origin, proposals)
    with opened_workspace() as workspace:
        states = SequenceLabeling(workspace).review(
            {
                "job_id": identifier(job_id, what="job_id"),
                "origin": parsed_origin,
                "proposals": parsed,
                "rejected": rejected or [],
            }
        )
    return wire_sequence.review(states)


def accept_sequence_proposals(
    job_id: JobRef,
    origin: OriginArgument,
    proposals: Annotated[
        list[SequenceProposalInput],
        Field(description="The proposals to store, each exactly as proposed. All or none."),
    ],
) -> SequenceProposalsAccepted:
    """Store proposals `propose_sequence` returned, as reviewed labels. All or none.

    Only a person may authorize this: call it only when the person explicitly
    accepted these proposals, never on your own judgment. Each is written as a
    reviewed model label and its frame lands `annotated`. One already stored counts
    in `already_accepted` and is not written twice. An edited proposal is
    PROPOSAL_MISMATCH; one made against a seed, a pin, a connection or a frame that
    has since changed is PROPOSAL_STALE - propose again. Starts a pending job, and
    `job_started` says so.
    """
    parsed_origin, parsed = _selection(origin, proposals)
    with opened_workspace() as workspace:
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            accepted = SequenceLabeling(workspace).accept(
                {"job_id": resolved, "origin": parsed_origin, "proposals": parsed}
            )
    return {**wire_sequence.acceptance(accepted), "job_started": start.started}
