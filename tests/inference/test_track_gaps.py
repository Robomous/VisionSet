"""A car occluded for two frames: one proposed track, its gap listed, only its boxes accepted."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.inference.test_track_proposals import Clip, box, car

from visionset.kernel import ProposalMismatch
from visionset.kernel.domain import (
    AssetProgress,
    AssociationGating,
    AssociationParameters,
    ObservationState,
    PredictedRegion,
    TrackProposal,
    TrackProposalSet,
    observation_states,
)
from visionset.kernel.services import AnnotationService, JobService, TrackService

GAPS = AssociationParameters(iou_threshold=0.3, gating=AssociationGating(occlusion_coverage=0.5))
OFF = AssociationParameters(iou_threshold=0.3, gating=AssociationGating())
VISIBLE, OCCLUDED = ObservationState.VISIBLE, ObservationState.OCCLUDED


def person(x: float) -> PredictedRegion:
    return PredictedRegion(label="person", confidence=0.8, geometry=box(x))


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    # The car drifts right half a pixel a frame and a person stands in front of it at 2 and 3.
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (person(1.0),), 3: (person(1.5),)})
    made.answer({5: (car(2.5),)})
    yield made
    made.workspace.close()


def car_track(proposed: TrackProposalSet) -> TrackProposal:
    return next(track for track in proposed.tracks if track.label_class == "car")


def test_an_occluded_car_keeps_one_track_through_the_occlusion(clip: Clip) -> None:
    track = car_track(clip.propose(parameters=GAPS))

    assert observation_states(track) == (
        (0, VISIBLE),
        (1, VISIBLE),
        (2, OCCLUDED),
        (3, OCCLUDED),
        (4, VISIBLE),
        (5, VISIBLE),
    )
    assert [gap.predicted for gap in track.gaps] == [box(1.0), box(1.5)]
    by_position = {one.position: one.id for one in clip.occurrences}
    assert [gap.occurrence_id for gap in track.gaps] == [by_position[2], by_position[3]]


def test_the_option_off_proposes_the_same_frames_and_lists_nothing(clip: Clip) -> None:
    listed, off = clip.propose(parameters=GAPS), clip.propose(parameters=OFF)

    assert car_track(off).gaps == ()
    assert car_track(off).frames == car_track(listed).frames
    assert car_track(off).id != car_track(listed).id
    assert off.detections_unlinked == listed.detections_unlinked
    dumped = json.dumps(off.model_dump(mode="json"))
    assert "gaps" not in dumped and "occlusion_coverage" not in dumped
    assert TrackProposalSet.model_validate(listed.model_dump(mode="json")) == listed


def test_accepting_writes_only_the_visible_frames(clip: Clip) -> None:
    proposed = clip.propose(parameters=GAPS)
    track = car_track(proposed)
    visible_only = car_track(clip.propose(parameters=OFF))

    accepted = TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, [track])

    (detail,) = accepted.tracks
    assert accepted.annotations_written == 4
    assert [o.position for o in detail.observations] == [0, 1, 4, 5]
    assert {o.annotation_id for o in detail.observations} == {
        frame.annotation_id for frame in visible_only.frames
    }
    annotations = AnnotationService(clip.workspace)
    assert annotations.for_asset(clip.job_id, clip.asset(2)) == []
    assert annotations.for_asset(clip.job_id, clip.asset(3)) == []
    progress = JobService(clip.workspace).get(clip.job_id).progress
    assert progress[clip.asset(2)] is AssetProgress.UNANNOTATED
    assert progress[clip.asset(3)] is AssetProgress.UNANNOTATED

    again = TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, [track])
    assert (again.tracks, again.annotations_written, again.already_accepted) == ((), 0, 1)


@pytest.mark.parametrize("edit", ["state", "predicted", "stripped"])
def test_an_edited_gap_is_refused_and_nothing_is_written(clip: Clip, edit: str) -> None:
    proposed = clip.propose(parameters=GAPS)
    track = car_track(proposed)
    first, second = track.gaps
    if edit == "state":
        gaps = (
            first.model_copy(update={"state": ObservationState.MISSING, "predicted": None}),
            second,
        )
    elif edit == "predicted":
        gaps = (first.model_copy(update={"predicted": box(4.0)}), second)
    else:
        gaps = ()
    edited = track.model_copy(update={"gaps": gaps})

    with pytest.raises(ProposalMismatch):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, [edited])
    assert TrackService(clip.workspace).list(clip.source_id) == []
    assert AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0)) == []
