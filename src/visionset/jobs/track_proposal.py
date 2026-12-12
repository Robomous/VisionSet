# usage: registered as job type "annotation.track_proposal"
"""The tracking handler: run a detector over a sequence range and link what it finds.

A background job for the reason pre-labeling is one: a range is up to
``MAX_TRACKING_OCCURRENCES`` forward passes. The work is one call,
``visionset.inference.propose_tracks``, the same call a command or a tool makes.

**Idempotent because it writes nothing to the dataset.** The proposed tracks are
the row's result, bounded by the range cap, and only a person's acceptance
stores them. A cancelled run answers ``{}`` and leaves every frame as it was.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from pydantic import JsonValue

from visionset.inference import propose_tracks, track_proposals_result
from visionset.jobs.context import workspace_for
from visionset.jobs.registry import HandlerRef, register
from visionset.kernel.domain import (
    ASSOCIATION_KEY,
    RANGE_END_KEY,
    RANGE_START_KEY,
    SOURCE_JOB_KEY,
    TRACK_PROPOSAL_JOB_TYPE,
    TRACKING_CONFIDENCE_KEY,
    TRACKING_MODE_KEY,
    TRACKING_PROMPT_KEY,
    TRACKING_SEEDS_KEY,
    AssociationParameters,
    Keyframe,
    ModelCapability,
    SequenceRange,
    TrackingMode,
    track_proposal_job_payload,
)
from visionset.kernel.ports import ProgressReporter

JOB_TYPE = TRACK_PROPOSAL_JOB_TYPE

HANDLER = register(HandlerRef(type=JOB_TYPE, func=f"{__name__}:run", idempotent=True))

payload_for = track_proposal_job_payload


def run(
    workspace_root: Path,
    payload: dict[str, JsonValue],
    reporter: ProgressReporter,
) -> dict[str, JsonValue]:
    """Propose tracks over the payload's range; the result is the proposal set.

    Progress counts occurrences. Cancellation is read between occurrences, never
    inside a forward pass.
    """
    if reporter.is_cancelled():
        return {}
    prompt = payload.get(TRACKING_PROMPT_KEY)
    confidence = payload.get(TRACKING_CONFIDENCE_KEY)
    seeds = payload.get(TRACKING_SEEDS_KEY)
    proposed = propose_tracks(
        workspace_for(workspace_root),
        job_id=UUID(str(payload["job_id"])),
        connection_id=UUID(str(payload["connection_id"])),
        sequence=SequenceRange(
            source_id=UUID(str(payload[SOURCE_JOB_KEY])),
            start=int(str(payload[RANGE_START_KEY])),
            end=int(str(payload[RANGE_END_KEY])),
        ),
        parameters=AssociationParameters.model_validate(payload.get(ASSOCIATION_KEY) or {}),
        mode=TrackingMode(str(payload.get(TRACKING_MODE_KEY, TrackingMode.DETECTION_ASSOCIATION))),
        prompt=None if prompt is None else ModelCapability(str(prompt)),
        minimum_confidence=None if confidence is None else float(str(confidence)),
        on_progress=lambda done, total: reporter.report(processed=done, total=total),
        should_stop=reporter.is_cancelled,
        seeds=[Keyframe.model_validate(one) for one in seeds] if isinstance(seeds, list) else (),
    )
    return track_proposals_result(proposed)
