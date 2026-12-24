# usage: from visionset.mcp import tracks
"""Track tools: follow one object through the frame occurrences of a sequence source.

Every write answers the whole track; ``list_tracks`` reads them all for a
source, which is where an agent finds a track id in the first place, and
``get_track`` rereads one by id.

``delete_track`` has no ``confirm``, on ``delete_annotations``' rationale: the
job write gate is the guard, so once the batch holding a track's observations
closes nothing here can touch that track. A track with no observations touches
no asset, so any open job of its project may still delete it.
"""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

import anyio.from_thread
from mcp.server.mcpserver import Context
from pydantic import BaseModel, ConfigDict, Field, with_config

from visionset import wire
from visionset.inference import named_prompt, record_tracking_run
from visionset.kernel import InvalidSequenceRange, ProposalMismatch, TrackProposalsNotReady
from visionset.kernel.domain import (
    MAX_ASSOCIATION_GAP,
    MAX_TRACKING_OCCURRENCES,
    AssociationParameters,
    BboxGeometry,
    SequenceRange,
    TrackingMode,
)
from visionset.kernel.services import (
    InferenceConnectionService,
    SourceService,
    TrackService,
)
from visionset.mcp._autostart import autostarting
from visionset.mcp._progress import call_cancelled, reporting
from visionset.mcp._resolve import identifier
from visionset.mcp._workspace import opened_workspace
from visionset.wire import shapes

SourceRef = Annotated[
    str,
    Field(
        description=(
            "The video, image-sequence or point-cloud-sequence source, by id (from `list_sources`)."
        )
    ),
]
TrackRef = Annotated[str, Field(description="The track, by id (from `list_tracks`).")]
JobRef = Annotated[
    str,
    Field(description="The annotation job acting, by id. It must carry the observed assets."),
]
OccurrenceRef = Annotated[
    str, Field(description="The frame occurrence, by id (from `list_frame_occurrences`).")
]
LabelClassRef = Annotated[
    str, Field(min_length=1, description="A class the batch's pinned schema declares.")
]


closed = with_config(ConfigDict(extra="forbid"))


@closed
class TrackProposalsAccepted(shapes.TrackProposalAcceptance):
    job_started: bool


def list_frame_occurrences(source_id: SourceRef) -> shapes.Page[shapes.FrameOccurrence]:
    """List a sequence source's frame occurrences, in position order.

    An occurrence is one position of the clip and the asset it decoded to;
    identical frames at two positions are one asset at two occurrences, and a
    track observes occurrences, not assets. A source that is no video or image sequence has none.
    """
    with opened_workspace() as workspace:
        found = SourceService(workspace).occurrences(identifier(source_id, what="source_id"))
    return wire.page([wire.frame_occurrence(o) for o in found])


def list_asset_occurrences(
    asset_id: Annotated[str, Field(description="The asset, by id (from `list_project_assets`).")],
) -> shapes.Page[shapes.FrameOccurrence]:
    """List an asset's frame occurrences across every sequence source it sits in.

    Identical bytes imported into two sequences are one asset at occurrences of
    both, and each source keeps its own tracks: this is how to find every source
    whose tracks may observe the asset. Ordered by source registration, then
    position; an asset no sequence holds has none.
    """
    with opened_workspace() as workspace:
        found = SourceService(workspace).asset_occurrences(identifier(asset_id, what="asset_id"))
    return wire.page([wire.frame_occurrence(o) for o in found])


def list_tracks(source_id: SourceRef) -> shapes.Page[shapes.Track]:
    """List a sequence source's tracks, in creation order, each with its observations."""
    with opened_workspace() as workspace:
        found = TrackService(workspace).list(identifier(source_id, what="source_id"))
    return wire.page([wire.track(t) for t in found])


def get_track(track_id: TrackRef) -> shapes.Track:
    """Read one track: its class, source and every observation in position order."""
    with opened_workspace() as workspace:
        found = TrackService(workspace).get(identifier(track_id, what="track_id"))
    return wire.track(found)


def get_track_status(
    track_id: TrackRef,
    batch_id: Annotated[str, Field(description="The batch whose work to count, by id.")],
) -> shapes.TrackStatus:
    """Count a track's observations by the progress their assets hold in one batch.

    `outside` counts observations on assets the batch does not hold. `settled`
    is true when the track has at least one observation, the batch holds every
    one (`outside` is 0), and each sits on a settled asset.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).status(
            identifier(track_id, what="track_id"), identifier(batch_id, what="batch_id")
        )
    return wire.track_status(found)


def create_track(
    source_id: SourceRef,
    label_class: LabelClassRef,
    external_id: Annotated[
        str | None,
        Field(
            min_length=1,
            description="An identity the track keeps, unique within the source. Optional.",
        ),
    ] = None,
) -> shapes.Track:
    """Start an empty track of one class on a video, image-sequence or point-cloud-sequence source.

    The class must be declared by the project's active schema version. Then
    attach annotations with `observe_track`. Refused on a source that is not a
    video, an image sequence or a point-cloud sequence, and for an `external_id`
    another track of the source carries.
    """
    with opened_workspace() as workspace:
        created = TrackService(workspace).create(
            identifier(source_id, what="source_id"), label_class, external_id=external_id
        )
    return wire.track(created)


def observe_track(
    job_id: JobRef,
    track_id: TrackRef,
    occurrence_id: OccurrenceRef,
    annotation_id: Annotated[
        str, Field(description="The annotation drawn at that occurrence, by id.")
    ],
) -> shapes.Track:
    """Record that the track is seen at an occurrence, as an annotation drawn there.

    Draw the annotation first with `add_annotations` on the occurrence's asset.
    It must carry the track's class and geometry type and be a 2D label on an
    image or a `cuboid_3d` on a scan, the job must carry that asset at
    a writable progress other than `pre_labeled` (edit or confirm a model's
    labels first), the track may observe an occurrence once, and an annotation
    belongs to at most one observation.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).observe(
            identifier(job_id, what="job_id"),
            identifier(track_id, what="track_id"),
            identifier(occurrence_id, what="occurrence_id"),
            identifier(annotation_id, what="annotation_id"),
        )
    return wire.track(found)


def start_track(
    job_id: JobRef,
    occurrence_id: OccurrenceRef,
    annotation_id: Annotated[
        str, Field(description="The annotation drawn at that occurrence, by id.")
    ],
) -> shapes.Track:
    """Start a track of the annotation's class on the occurrence's source, observing it there.

    One write: a refused observation leaves no track behind, where `create_track`
    then `observe_track` would leave an empty one. Every rule of both holds: the
    source must be a video, image sequence or point-cloud sequence, the class
    declared by the batch's pinned schema, the annotation a 2D label on an image
    or a `cuboid_3d` on a scan and on the occurrence's asset, and the job
    must carry that asset at a writable progress other than `pre_labeled`.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).start(
            identifier(job_id, what="job_id"),
            identifier(occurrence_id, what="occurrence_id"),
            identifier(annotation_id, what="annotation_id"),
        )
    return wire.track(found)


def unobserve_track(
    job_id: JobRef, track_id: TrackRef, occurrence_id: OccurrenceRef
) -> shapes.Track:
    """Remove the track's observation at an occurrence. The annotation stays."""
    with opened_workspace() as workspace:
        found = TrackService(workspace).unobserve(
            identifier(job_id, what="job_id"),
            identifier(track_id, what="track_id"),
            identifier(occurrence_id, what="occurrence_id"),
        )
    return wire.track(found)


def unobserve_tracks(
    job_id: JobRef,
    track_id: TrackRef,
    occurrence_ids: Annotated[
        list[str],
        Field(
            description="The frame occurrences to stop observing, by id.",
            min_length=1,
        ),
    ],
) -> shapes.Track:
    """Remove the track's observations at several occurrences, all or none. The annotations stay.

    Every occurrence is checked before any observation is removed, in one
    transaction: a refusal at any of them - the track observes nothing there, or
    the observed asset's labeling is over - leaves the track as it was. A repeated
    occurrence counts once.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).unobserve_many(
            identifier(job_id, what="job_id"),
            identifier(track_id, what="track_id"),
            [identifier(one, what="occurrence_id") for one in occurrence_ids],
        )
    return wire.track(found)


def set_track_class(job_id: JobRef, track_id: TrackRef, label_class: LabelClassRef) -> shapes.Track:
    """Give a track and every annotation it observes a new class, in one transaction.

    The batch's pinned schema version must declare the class, and the job must
    carry every observed asset at a writable progress. The same class again
    changes nothing.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).change_class(
            identifier(job_id, what="job_id"), identifier(track_id, what="track_id"), label_class
        )
    return wire.track(found)


def merge_tracks(
    job_id: JobRef,
    track_id: TrackRef,
    absorbed_track_id: Annotated[str, Field(description="The track to absorb and delete, by id.")],
) -> shapes.Track:
    """Move every observation of `absorbed_track_id` onto `track_id`, and delete the absorbed one.

    The tracks share a source, a class and a geometry type and observe disjoint
    occurrences, and the job must carry every observed asset of both. The kept track keeps its
    external id, and takes the absorbed one's when it has none.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).merge(
            identifier(job_id, what="job_id"),
            identifier(track_id, what="track_id"),
            identifier(absorbed_track_id, what="absorbed_track_id"),
        )
    return wire.track(found)


def split_track(
    job_id: JobRef, track_id: TrackRef, occurrence_id: OccurrenceRef
) -> shapes.TrackSplit:
    """Cut a track at an occurrence: it and every later observation move to a new track.

    Answers the shortened track as `kept` and the new one as `created`. Refused
    when the cut would leave either track empty.
    """
    with opened_workspace() as workspace:
        kept, created = TrackService(workspace).split(
            identifier(job_id, what="job_id"),
            identifier(track_id, what="track_id"),
            identifier(occurrence_id, what="occurrence_id"),
        )
    return wire.track_split(kept, created)


def delete_track(
    job_id: JobRef,
    track_id: TrackRef,
    with_annotations: Annotated[
        bool,
        Field(description="Also delete every annotation the track observes."),
    ] = False,
) -> shapes.TrackDeletion:
    """Delete a track and its observations; the annotations stay unless `with_annotations`.

    No confirmation is required, as for `delete_annotations`: the guard is that
    the job must carry every observed asset at a writable progress, inside a
    batch still open for annotation. `annotations_deleted` says how many went.
    """
    with opened_workspace() as workspace:
        tracks = TrackService(workspace)
        job, track = identifier(job_id, what="job_id"), identifier(track_id, what="track_id")
        if with_annotations:
            removed = tracks.delete_with_annotations(job, track)
        else:
            tracks.delete(job, track)
            removed = 0
    return wire.track_deletion(track, removed)


class AssociationParametersInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    iou_threshold: float = Field(default=0.5, gt=0.0, le=1.0)
    max_gap: int = Field(default=2, ge=0, le=MAX_ASSOCIATION_GAP)
    minimum_track_length: int = Field(default=1, ge=1, le=MAX_TRACKING_OCCURRENCES)


class TrackProposalOriginInput(BaseModel):
    """`propose_tracks`' `origin`, sent back exactly as it came."""

    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    source_id: UUID
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    schema_version: int = Field(ge=1)
    connection_id: UUID
    model_id: str
    model_revision: str
    model_ref: str
    prompt: str
    runtime: str | None
    mode: str
    algorithm: str
    parameters: AssociationParametersInput
    minimum_confidence: float = Field(ge=0.0, le=1.0)


class TrackProposalFrameInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    occurrence_id: UUID
    position: int = Field(ge=0)
    asset_id: UUID
    content_hash: str
    annotation_id: UUID
    geometry: BboxGeometry
    confidence: float = Field(ge=0.0, le=1.0)
    label: str | None = Field(
        default=None, description="Echoed back as proposed; not part of what is checked."
    )


class TrackProposalInput(BaseModel):
    """One proposed track, exactly as `propose_tracks` returned it."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    label_class: str
    frames: list[TrackProposalFrameInput] = Field(min_length=1)


def propose_tracks(
    job_id: JobRef,
    connection: Annotated[
        str,
        Field(description="The detector connection, by name or id."),
    ],
    source_id: SourceRef,
    start: Annotated[int, Field(ge=0, description="The first position of the range.")],
    end: Annotated[int, Field(ge=0, description="The last position of the range, inclusive.")],
    mode: Annotated[
        TrackingMode,
        Field(
            description=(
                "`detection_association` links a detector's boxes frame to frame. "
                "`mask_propagation` is named and refused with TRACKING_MODE_UNSUPPORTED."
            )
        ),
    ] = TrackingMode.DETECTION_ASSOCIATION,
    prompt: Annotated[
        str | None,
        Field(
            description="`text_detect` or `class_list`; omit to use the first the model answers."
        ),
    ] = None,
    association: Annotated[
        AssociationParametersInput | None,
        Field(
            description=(
                "How boxes link: `iou_threshold` (default 0.5), `max_gap` positions a track "
                "may be missing for (default 2, at most 30), `minimum_track_length` (default 1)."
            )
        ),
    ] = None,
    minimum_confidence: Annotated[
        float | None, Field(ge=0.0, le=1.0, description="Detections below this are not linked.")
    ] = None,
    ctx: Context[Any, Any] | None = None,
) -> shapes.TrackProposalRun:
    """Run a detector over a range of a sequence and link its boxes into tracks.

    Writes nothing to the dataset.

    Blocks until the run is done: one forward pass per distinct asset, so expect
    minutes (send a `progressToken` to receive progress). The run is recorded
    under a `run_id`, named in every progress message and in the answer, and its
    proposals stay readable with `get_track_proposals` after the call: if the
    answer is lost, read them there rather than running again. Cancelling the
    request, as a client's timeout may, stops the run, which then proposes
    nothing. Boxes of one class are
    linked frame to frame by overlap, deterministically; a position the detector
    found nothing at is a gap, never filled in, and a repeated frame is two
    occurrences with two boxes. The run stops before the first occurrence whose
    asset the job does not carry at `unannotated` (`stopped_at`,
    `stopped_progress`), so it never proposes over work somebody did.

    Refused before a model loads: `mask_propagation`, an end the source does not
    hold or a range over 300 occurrences, a source that is no video or image
    sequence, a model that does not detect, a batch that is not `in_annotation`;
    a `start` after `end` is INVALID_SEQUENCE_RANGE.

    To store some, pass `origin` and the chosen `tracks` unchanged to
    `accept_track_proposals`.
    """
    sequence = SequenceRange(
        source_id=identifier(source_id, what="source_id"), start=start, end=end
    )
    message = "Tracking occurrences"

    def recorded(run_id: UUID) -> None:
        nonlocal message
        message = f"Tracking occurrences (run {run_id}; read with get_track_proposals)"

    with opened_workspace() as workspace, reporting(ctx) as report:
        resolved = InferenceConnectionService(workspace).resolve(connection)
        run_id, proposed = record_tracking_run(
            workspace,
            job_id=identifier(job_id, what="job_id"),
            connection_id=resolved.id,
            sequence=sequence,
            parameters=(
                None if association is None else AssociationParameters(**association.model_dump())
            ),
            mode=mode,
            prompt=named_prompt(prompt),
            minimum_confidence=minimum_confidence,
            on_recorded=recorded,
            on_progress=lambda done, total: report(done, total, message),
            should_stop=call_cancelled,
        )
    if proposed is None:
        anyio.from_thread.check_cancelled()
        raise TrackProposalsNotReady(
            f"tracking run {run_id} was cancelled and proposed nothing; propose again"
        )
    return wire.track_proposal_run(run_id, proposed)


def get_track_proposals(
    job_id: JobRef,
    run_id: Annotated[
        str | None,
        Field(
            description=(
                "The tracking run, by the `run_id` `propose_tracks` answered or reported in "
                "its progress. Omit to read the job's newest tracking run."
            )
        ),
    ] = None,
) -> shapes.TrackProposalRun:
    """Read the tracks a finished tracking run of this job proposed. Writes nothing.

    For a `propose_tracks` call whose answer was lost: a run its request did not
    cancel keeps going, and its proposals are here once it succeeded, under the
    same `run_id` and the same track and box ids. A run started over the API
    reads the same way.

    BACKGROUND_JOB_NOT_FOUND for a run that is not this job's tracking run, or a
    job with none; TRACK_PROPOSALS_NOT_READY while it is still running, once it
    failed or was cancelled, or when the server running it stopped first - propose
    again then. Pass `origin` and the chosen `tracks` unchanged to
    `accept_track_proposals`, which refuses them with PROPOSAL_STALE if what they
    were proposed against has changed since.
    """
    with opened_workspace() as workspace:
        found = TrackService(workspace).proposals(
            identifier(job_id, what="job_id"),
            None if run_id is None else identifier(run_id, what="run_id"),
        )
    return wire.track_proposal_run(found.run_id, found.proposals)


def accept_track_proposals(
    job_id: JobRef,
    origin: Annotated[
        TrackProposalOriginInput,
        Field(description="`propose_tracks`' `origin`, unchanged."),
    ],
    tracks: Annotated[
        list[TrackProposalInput],
        Field(
            description="The proposed tracks to store, each exactly as proposed. All or none.",
            min_length=1,
        ),
    ],
) -> TrackProposalsAccepted:
    """Store proposed tracks `propose_tracks` returned, as a person's acceptance. All or none.

    Only a person may authorize this: call it when the person explicitly accepted
    these tracks. Each box is written as a reviewed model label naming the
    detector's exact revision, its frame lands `annotated`, and the track and one
    observation per occurrence are written in the same transaction. An edited
    track is refused with PROPOSAL_MISMATCH; one made against pixels, a schema
    pin or a model revision that has since changed with PROPOSAL_STALE - propose
    again. A track already stored counts in `already_accepted` and is not written
    twice; a frame settled since is ASSET_NOT_WRITABLE. Starts a pending job, and
    `job_started` says so.
    """
    with opened_workspace() as workspace:
        try:
            parsed_origin = wire.track_proposal_origin_from(origin.model_dump(mode="json"))
            parsed = wire.track_proposals_from([one.model_dump(mode="json") for one in tracks])
        except (ValueError, InvalidSequenceRange) as exc:
            raise ProposalMismatch(f"the proposed tracks do not parse as proposed: {exc}") from None
        resolved = identifier(job_id, what="job_id")
        with autostarting(workspace, resolved) as start:
            accepted = TrackService(workspace).accept_proposals(resolved, parsed_origin, parsed)
    return {**wire.track_proposal_acceptance(accepted), "job_started": start.started}
