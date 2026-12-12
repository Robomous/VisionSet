"""What a tracked acceptance refuses, and what keeps two runs from storing one box twice."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from tests.inference.test_track_proposals import Clip, box, car

from visionset.kernel import AnnotationAlreadyObserved, ProposalMismatch, ProposalStale
from visionset.kernel.domain import (
    Annotation,
    AssetProgress,
    AssociationParameters,
    BboxGeometry,
    Candidate,
    ModelCapability,
    SequenceRange,
    TrackProposal,
    TrackProposalFrame,
    TrackProposalOrigin,
    associate,
    track_frame_annotation_id,
    track_proposal_id,
)
from visionset.kernel.services import AnnotationService, JobService, TrackService


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def forged(
    clip: Clip, origin: TrackProposalOrigin, *, position: int, confidence: float
) -> TrackProposal:
    occurrence = next(o for o in clip.occurrences if o.position == position)
    with clip.workspace.unit_of_work() as uow:
        asset = uow.assets.get(occurrence.asset_id)
    assert asset is not None
    geometry = box(9.0)
    annotation_id = track_frame_annotation_id(
        origin,
        label_class="car",
        occurrence_id=occurrence.id,
        position=position,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        geometry=geometry,
        confidence=confidence,
    )
    frame = TrackProposalFrame(
        occurrence_id=occurrence.id,
        position=position,
        asset_id=asset.id,
        content_hash=asset.content_hash,
        annotation_id=annotation_id,
        geometry=geometry,
        confidence=confidence,
    )
    return TrackProposal(
        id=track_proposal_id(origin, label_class="car", annotation_ids=[annotation_id]),
        label_class="car",
        frames=(frame,),
    )


def test_box_ids_are_fixed_by_their_derivation() -> None:
    origin = TrackProposalOrigin(
        job_id=UUID(int=1),
        sequence=SequenceRange(source_id=UUID(int=2), start=0, end=3),
        schema_version=1,
        connection_id=UUID(int=3),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.CLASS_LIST,
        minimum_confidence=0.3,
    )
    arguments = {
        "label_class": "car",
        "occurrence_id": UUID(int=4),
        "position": 2,
        "asset_id": UUID(int=5),
        "content_hash": "ab" * 32,
        "geometry": BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        "confidence": 0.75,
    }
    first = track_frame_annotation_id(origin, **arguments)  # type: ignore[arg-type]

    assert first == UUID("7f577e7f-f368-553a-a80b-f3350fb5e168")
    wider = origin.model_copy(
        update={
            "sequence": SequenceRange(source_id=UUID(int=2), start=0, end=9),
            "parameters": AssociationParameters(iou_threshold=0.2),
            "minimum_confidence": 0.1,
        }
    )
    assert track_frame_annotation_id(wider, **arguments) == first  # type: ignore[arg-type]
    elsewhere = {**arguments, "occurrence_id": UUID(int=6)}
    assert track_frame_annotation_id(origin, **elsewhere) != first  # type: ignore[arg-type]
    # Fixed before seeds existed: an unseeded run's track ids are unchanged by them.
    assert track_proposal_id(
        origin, label_class="car", annotation_ids=[UUID(int=7), UUID(int=8)]
    ) == UUID("85c3a916-afab-5d16-9d47-7540e0cdb407")


def test_two_same_class_tracks_born_together_do_not_depend_on_answer_order() -> None:
    def at(x: float, confidence: float) -> Candidate:
        return Candidate("car", BboxGeometry(x=x, y=0.0, width=10.0, height=10.0), confidence)

    forward = [(0, [at(0, 0.9), at(30, 0.8)]), (1, [at(1, 0.9), at(31, 0.8)])]
    reverse = [(0, [at(30, 0.8), at(0, 0.9)]), (1, [at(31, 0.8), at(1, 0.9)])]

    def boxes(frames: list[tuple[int, list[Candidate]]]) -> list[list[float]]:
        return [
            [frames[f][1][i].box.x for f, i in track]
            for track in associate(frames, AssociationParameters())
        ]

    assert boxes(forward) == boxes(reverse) == [[0.0, 1.0], [30.0, 31.0]]


def test_two_runs_over_one_detection_store_it_once(clip: Clip) -> None:
    strict = clip.propose(parameters=AssociationParameters(iou_threshold=0.5))
    loose = clip.propose(start=0, end=3, parameters=AssociationParameters(iou_threshold=0.4))
    tracks = TrackService(clip.workspace)
    tracks.accept_proposals(clip.job_id, strict.origin, strict.tracks)

    with pytest.raises(AnnotationAlreadyObserved):
        tracks.accept_proposals(clip.job_id, loose.origin, loose.tracks)
    assert len(AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))) == 1
    assert len(tracks.list(clip.source_id)) == 1


def test_a_frame_restored_with_a_person_s_labels_still_stops_the_run(clip: Clip) -> None:
    AnnotationService(clip.workspace).add(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(2),
                label_class="car",
                schema_version=1,
                geometry=box(1.0),
                provenance="human",
            )
        ],
    )
    jobs = JobService(clip.workspace)
    jobs.mark(clip.job_id, clip.asset(2), AssetProgress.SKIPPED)
    jobs.mark(clip.job_id, clip.asset(2), AssetProgress.UNANNOTATED)

    proposed = clip.propose()
    assert (proposed.stopped_at, proposed.stopped_progress) == (2, AssetProgress.UNANNOTATED)
    assert proposed.frames_run == 2


def test_a_stored_box_edited_since_is_stale(clip: Clip) -> None:
    proposed = clip.propose()
    tracks = TrackService(clip.workspace)
    (detail,) = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks).tracks
    tracks.delete(clip.job_id, detail.track.id)
    annotations = AnnotationService(clip.workspace)
    stored = annotations.for_asset(clip.job_id, clip.asset(0))[0]
    annotations.update(clip.job_id, [stored.model_copy(update={"geometry": box(4.0)})])

    with pytest.raises(ProposalStale, match="edited"):
        tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)


def test_a_box_outside_the_range_or_under_the_floor_is_refused(clip: Clip) -> None:
    origin = clip.propose(start=0, end=1, minimum_confidence=0.5).origin
    tracks = TrackService(clip.workspace)

    with pytest.raises(ProposalMismatch, match="outside the range"):
        tracks.accept_proposals(
            clip.job_id, origin, [forged(clip, origin, position=5, confidence=0.9)]
        )
    with pytest.raises(ProposalMismatch, match="under the floor"):
        tracks.accept_proposals(
            clip.job_id, origin, [forged(clip, origin, position=1, confidence=0.1)]
        )
    assert tracks.list(clip.source_id) == []


def test_another_job_or_one_box_in_two_tracks_is_refused(clip: Clip) -> None:
    proposed = clip.propose()
    tracks = TrackService(clip.workspace)
    (track,) = proposed.tracks
    other_job = proposed.origin.model_copy(update={"job_id": UUID(int=7)})

    with pytest.raises(ProposalMismatch, match="not job"):
        tracks.accept_proposals(clip.job_id, other_job, proposed.tracks)
    twin = track.model_copy(
        update={
            "id": track_proposal_id(
                proposed.origin,
                label_class="car",
                annotation_ids=[track.frames[0].annotation_id],
            ),
            "frames": track.frames[:1],
        }
    )
    with pytest.raises(ProposalMismatch, match="two selected tracks"):
        tracks.accept_proposals(clip.job_id, proposed.origin, [track, twin])


def test_an_occurrence_that_moved_is_stale(clip: Clip) -> None:
    origin = clip.propose().origin
    wrong = forged(clip, origin, position=1, confidence=0.9)
    frame = wrong.frames[0]
    moved = frame.model_copy(update={"position": 0})
    annotation_id = track_frame_annotation_id(
        origin,
        label_class="car",
        occurrence_id=moved.occurrence_id,
        position=0,
        asset_id=moved.asset_id,
        content_hash=moved.content_hash,
        geometry=moved.geometry,
        confidence=moved.confidence,
    )
    moved = moved.model_copy(update={"annotation_id": annotation_id})
    track = TrackProposal(
        id=track_proposal_id(origin, label_class="car", annotation_ids=[annotation_id]),
        label_class="car",
        frames=(moved,),
    )

    with pytest.raises(ProposalStale, match="position 0"):
        TrackService(clip.workspace).accept_proposals(clip.job_id, origin, [track])
