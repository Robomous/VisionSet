"""Detection-based tracking over a sequence range: proposed, linked by occurrence, accepted."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from uuid import UUID

import pytest
from tests.fixtures.tracks import _import_clip

from visionset.inference import propose_tracks
from visionset.kernel import (
    AssetNotJudged,
    AssetNotWritable,
    InvalidSequenceRange,
    ProposalMismatch,
    ProposalStale,
    SourceNotSequence,
    TrackingModeUnsupported,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    Annotation,
    AssetPrediction,
    AssetProgress,
    AssociationParameters,
    BboxGeometry,
    ClassListPrompt,
    ConnectionType,
    FrameOccurrence,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    SequenceRange,
    ServedCapability,
    ServedFamily,
    Task,
    TrackingMode,
    TrackProposalSet,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    InferenceConnectionService,
    JobService,
    ProjectService,
    SchemaService,
    SourceService,
    TrackService,
    WorkspaceService,
)

DETECTOR = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)
SEGMENTER = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.POINT_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
    )
)

#: Positions 1 and 4 decode to the bytes of position 0's seed and 3's: repeated assets.
SEEDS = (0, 1, 2, 3, 1, 5)


def box(x: float) -> BboxGeometry:
    return BboxGeometry(x=x, y=2.0, width=6.0, height=6.0)


class Detector:
    model_ref = "acme/detector@abc123"

    def __init__(self, pool: Pool) -> None:
        self._pool = pool

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        self._pool.asked.append(request)
        for target in request.targets:
            yield AssetPrediction(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                regions=self._pool.answers.get(target.asset_id, ()),
            )


class Pool:
    def __init__(self, family: ServedFamily = DETECTOR) -> None:
        self.family = family
        self.answers: dict[UUID, tuple[PredictedRegion, ...]] = {}
        self.asked: list[PredictionRequest] = []
        self.built = 0

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        return self.family

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return Detector(self)


class Clip:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace = WorkspaceService.init(tmp_path / "ws")
        project = ProjectService(self.workspace).create("clips")
        SchemaService(self.workspace).create_version(
            project.id,
            [
                LabelClass(name="car", geometries=(GeometryType.BBOX,)),
                LabelClass(name="person", geometries=(GeometryType.BBOX,)),
            ],
        )
        batch, self.source_id = _import_clip(self.workspace, project.id, "clip", SEEDS)
        self.occurrences: list[FrameOccurrence] = SourceService(self.workspace).occurrences(
            self.source_id
        )
        batches, jobs = BatchService(self.workspace), JobService(self.workspace)
        batches.approve(batch.id)
        batches.start(batch.id)
        (job,) = batches.jobs(batch.id)
        jobs.start(job.id)
        self.job_id = job.id
        self.connections = InferenceConnectionService(self.workspace)
        self.connection = self.connections.create(
            "detector",
            connection_type=ConnectionType.HTTP,
            model_id="acme/detector",
            model_revision="abc123",
            endpoint_url="http://localhost:9",
        )
        self.pool = Pool()

    def asset(self, position: int) -> UUID:
        return next(o.asset_id for o in self.occurrences if o.position == position)

    def answer(self, answers: Mapping[int, tuple[PredictedRegion, ...]]) -> None:
        for position, regions in answers.items():
            self.pool.answers[self.asset(position)] = regions

    def propose(self, start: int = 0, end: int = 5, **overrides: object) -> TrackProposalSet:
        arguments: dict[str, object] = {
            "job_id": self.job_id,
            "connection_id": self.connection.id,
            "sequence": SequenceRange(source_id=self.source_id, start=start, end=end),
            "pool": self.pool,
            **overrides,
        }
        proposed = propose_tracks(self.workspace, **arguments)  # type: ignore[arg-type]
        assert proposed is not None
        return proposed


def car(x: float, confidence: float = 0.9) -> PredictedRegion:
    return PredictedRegion(label="car", confidence=confidence, geometry=box(x))


@pytest.fixture
def clip(tmp_path: Path) -> Iterator[Clip]:
    made = Clip(tmp_path)
    # The car drifts right half a pixel a frame; position 4 repeats position 1's bytes.
    made.answer({0: (car(0.0),), 1: (car(0.5),), 2: (car(1.0),), 3: (car(1.5),), 5: (car(2.5),)})
    yield made
    made.workspace.close()


def test_repeated_bytes_are_two_occurrences_with_two_boxes(clip: Clip) -> None:
    assert clip.asset(1) == clip.asset(4)
    proposed = clip.propose()

    (track,) = proposed.tracks
    assert [frame.position for frame in track.frames] == [0, 1, 2, 3, 4, 5]
    one, four = track.frames[1], track.frames[4]
    assert one.asset_id == four.asset_id
    assert one.occurrence_id != four.occurrence_id
    assert one.annotation_id != four.annotation_id
    assert len(clip.pool.asked) == 5, "a repeated asset is asked about once"
    assert proposed.frames_run == 6


def test_the_detector_is_asked_with_the_schema_class_list(clip: Clip) -> None:
    clip.propose()

    request = clip.pool.asked[0]
    assert request.prompt == ClassListPrompt(classes=("car", "person"))
    assert request.task is Task.DETECT
    assert request.geometries == frozenset({GeometryType.BBOX})


def test_identical_inputs_propose_identical_tracks_and_ids(clip: Clip) -> None:
    first, again = clip.propose(), clip.propose()

    assert first == again


def test_answer_order_does_not_change_the_association(clip: Clip) -> None:
    person = PredictedRegion(label="person", confidence=0.8, geometry=box(9.0))
    clip.answer({2: (car(2.0), person)})
    forward = clip.propose()
    clip.answer({2: (person, car(2.0))})

    assert clip.propose() == forward


def test_a_gap_within_tolerance_continues_and_beyond_it_splits(clip: Clip) -> None:
    clip.answer({2: (), 3: ()})

    (bridged,) = clip.propose(parameters=AssociationParameters(max_gap=2)).tracks
    assert [f.position for f in bridged.frames] == [0, 1, 4, 5]
    split = clip.propose(parameters=AssociationParameters(max_gap=1)).tracks
    assert [[f.position for f in t.frames] for t in split] == [[0, 1], [4, 5]]


def test_nothing_is_invented_where_the_detector_found_nothing(clip: Clip) -> None:
    clip.answer({3: ()})

    (track,) = clip.propose().tracks
    assert 3 not in [f.position for f in track.frames]


def test_a_box_below_the_iou_threshold_starts_another_track(clip: Clip) -> None:
    clip.answer({3: (car(9.0),)})

    tracks = clip.propose(parameters=AssociationParameters(iou_threshold=0.5, max_gap=0)).tracks
    assert [[f.position for f in t.frames] for t in tracks] == [[0, 1, 2], [3], [4, 5]]


def test_the_parameters_and_revision_are_recorded_in_the_origin(clip: Clip) -> None:
    parameters = AssociationParameters(iou_threshold=0.3, max_gap=4, minimum_track_length=2)
    proposed = clip.propose(parameters=parameters, minimum_confidence=0.4)

    origin = proposed.origin
    assert origin.parameters == parameters
    assert origin.minimum_confidence == 0.4
    assert (origin.model_id, origin.model_revision) == ("acme/detector", "abc123")
    assert origin.model_ref == "acme/detector@abc123"
    assert origin.algorithm == "greedy_iou_v1"
    assert origin.mode is TrackingMode.DETECTION_ASSOCIATION
    other = clip.propose(parameters=AssociationParameters(iou_threshold=0.31))
    assert other.tracks[0].id != proposed.tracks[0].id


def test_the_run_stops_before_a_frame_somebody_worked(clip: Clip) -> None:
    AnnotationService(clip.workspace).add(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(3),
                label_class="car",
                schema_version=1,
                geometry=box(3.0),
                provenance="human",
            )
        ],
    )

    proposed = clip.propose()
    assert proposed.stopped_at == 3
    assert proposed.stopped_progress is AssetProgress.ANNOTATED
    assert [f.position for f in proposed.tracks[0].frames] == [0, 1, 2]


def test_the_run_stops_before_a_model_s_unjudged_frame(clip: Clip) -> None:
    AnnotationService(clip.workspace).enter_unreviewed(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(2),
                label_class="car",
                schema_version=1,
                geometry=box(2.0),
                provenance="model",
                model_ref="acme/detector@abc123",
            )
        ],
    )

    proposed = clip.propose()
    assert (proposed.stopped_at, proposed.stopped_progress) == (2, AssetProgress.PRE_LABELED)
    assert proposed.frames_run == 2


def test_a_stopped_run_answers_nothing(clip: Clip) -> None:
    asked = iter([False, False, True])
    seen: list[tuple[int, int]] = []

    stopped = propose_tracks(
        clip.workspace,
        job_id=clip.job_id,
        connection_id=clip.connection.id,
        sequence=SequenceRange(source_id=clip.source_id, start=0, end=5),
        pool=clip.pool,  # type: ignore[arg-type]
        should_stop=lambda: next(asked),
        on_progress=lambda done, total: seen.append((done, total)),
    )

    assert stopped is None
    assert seen == [(0, 6), (1, 6), (2, 6)]


def test_mask_propagation_is_refused_before_anything_is_read(clip: Clip) -> None:
    with pytest.raises(TrackingModeUnsupported, match="mask_propagation"):
        clip.propose(mode=TrackingMode.MASK_PROPAGATION)
    assert clip.pool.built == 0


def test_a_model_that_does_not_detect_is_refused(clip: Clip) -> None:
    clip.pool.family = SEGMENTER
    with pytest.raises(UnsupportedTask):
        clip.propose()
    assert clip.pool.built == 0


def test_a_range_must_start_and_end_at_held_positions(clip: Clip) -> None:
    with pytest.raises(InvalidSequenceRange, match="position 9"):
        clip.propose(start=0, end=9)
    with pytest.raises(InvalidSequenceRange, match="starts at or before its end"):
        SequenceRange(source_id=clip.source_id, start=4, end=1)


def test_a_source_that_is_not_a_sequence_is_refused(clip: Clip, tmp_path: Path) -> None:
    (tmp_path / "stills").mkdir()
    project_id = SourceService(clip.workspace).get(clip.source_id).project_id
    stills = SourceService(clip.workspace).register_images(project_id, tmp_path / "stills")
    with pytest.raises(SourceNotSequence):
        propose_tracks(
            clip.workspace,
            job_id=clip.job_id,
            connection_id=clip.connection.id,
            sequence=SequenceRange(source_id=stills.id, start=0, end=0),
            pool=clip.pool,  # type: ignore[arg-type]
        )


# --- acceptance -------------------------------------------------------------------


def test_accepting_writes_reviewed_boxes_and_one_observation_per_occurrence(clip: Clip) -> None:
    proposed = clip.propose()
    tracks = TrackService(clip.workspace)

    accepted = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)

    (detail,) = accepted.tracks
    assert accepted.annotations_written == 6
    assert detail.track.id == proposed.tracks[0].id
    assert [o.position for o in detail.observations] == [0, 1, 2, 3, 4, 5]
    assert len({o.annotation_id for o in detail.observations}) == 6
    job = JobService(clip.workspace).get(clip.job_id)
    assert {job.progress[o.asset_id] for o in clip.occurrences} == {AssetProgress.ANNOTATED}
    stored = AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(1))
    assert len(stored) == 2, "the asset at positions 1 and 4 carries one box per occurrence"
    label = stored[0]
    assert label.provenance == "model"
    assert label.inference is not None
    assert (label.inference.model_id, label.inference.model_revision) == ("acme/detector", "abc123")
    assert label.inference.task is Task.DETECT


def test_accepting_twice_writes_nothing_more(clip: Clip) -> None:
    proposed = clip.propose()
    tracks = TrackService(clip.workspace)
    tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)

    again = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks)

    assert (again.tracks, again.annotations_written, again.already_accepted) == ((), 0, 1)
    assert len(tracks.list(clip.source_id)) == 1


def test_an_edited_proposal_is_refused(clip: Clip) -> None:
    proposed = clip.propose()
    (track,) = proposed.tracks
    moved = track.frames[0].model_copy(update={"geometry": box(0.25)})
    edited = track.model_copy(update={"frames": (moved, *track.frames[1:])})

    with pytest.raises(ProposalMismatch):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, [edited])


def test_a_new_revision_makes_the_proposal_stale(clip: Clip) -> None:
    proposed = clip.propose()
    with clip.workspace.unit_of_work() as uow:
        uow.inference_connections.update(
            clip.connection.model_copy(update={"model_revision": "def456"})
        )

    with pytest.raises(ProposalStale):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, proposed.tracks)


def test_a_frame_settled_since_refuses_the_whole_acceptance(clip: Clip) -> None:
    proposed = clip.propose()
    JobService(clip.workspace).mark(clip.job_id, clip.asset(5), AssetProgress.SKIPPED)

    with pytest.raises(AssetNotWritable):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    assert TrackService(clip.workspace).list(clip.source_id) == []
    assert not AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))


def _drawn_by_a_person(clip: Clip, position: int) -> None:
    AnnotationService(clip.workspace).add(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(position),
                label_class="car",
                schema_version=1,
                geometry=box(4.0),
                provenance="human",
            )
        ],
    )


def test_a_frame_a_person_labeled_since_makes_the_acceptance_stale(clip: Clip) -> None:
    proposed = clip.propose()
    _drawn_by_a_person(clip, 3)
    assert JobService(clip.workspace).get(clip.job_id).progress[clip.asset(3)] is (
        AssetProgress.ANNOTATED
    )

    with pytest.raises(ProposalStale, match=str(clip.asset(3))):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    assert TrackService(clip.workspace).list(clip.source_id) == []
    assert not AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(0))
    assert len(AnnotationService(clip.workspace).for_asset(clip.job_id, clip.asset(3))) == 1


def _a_car_and_a_person(clip: Clip) -> None:
    clip.answer(
        {
            p: (
                car(0.5 * p),
                PredictedRegion(label="person", confidence=0.8, geometry=box(0.5 * p)),
            )
            for p in (0, 1, 2, 3, 5)
        }
    )


def test_a_second_track_of_one_run_is_accepted_over_the_first_s_frames(clip: Clip) -> None:
    _a_car_and_a_person(clip)
    proposed = clip.propose()
    first, second = proposed.tracks
    tracks = TrackService(clip.workspace)
    tracks.accept_proposals(clip.job_id, proposed.origin, [first])

    accepted = tracks.accept_proposals(clip.job_id, proposed.origin, [second])

    assert accepted.annotations_written == 6
    assert len(tracks.list(clip.source_id)) == 2


def test_a_person_s_label_after_the_first_acceptance_stops_the_second(clip: Clip) -> None:
    _a_car_and_a_person(clip)
    proposed = clip.propose()
    first, second = proposed.tracks
    tracks = TrackService(clip.workspace)
    tracks.accept_proposals(clip.job_id, proposed.origin, [first])
    _drawn_by_a_person(clip, 3)

    with pytest.raises(ProposalStale):
        tracks.accept_proposals(clip.job_id, proposed.origin, [second])
    assert len(tracks.list(clip.source_id)) == 1


def test_a_frame_pre_labeled_since_is_not_taken_over(clip: Clip) -> None:
    proposed = clip.propose()
    AnnotationService(clip.workspace).enter_unreviewed(
        clip.job_id,
        [
            Annotation(
                asset_id=clip.asset(3),
                label_class="car",
                schema_version=1,
                geometry=box(3.0),
                provenance="model",
                model_ref="acme/detector@abc123",
            )
        ],
    )

    with pytest.raises(AssetNotJudged):
        TrackService(clip.workspace).accept_proposals(clip.job_id, proposed.origin, proposed.tracks)
    job = JobService(clip.workspace).get(clip.job_id)
    assert job.progress[clip.asset(3)] is AssetProgress.PRE_LABELED
    assert job.progress[clip.asset(0)] is AssetProgress.UNANNOTATED


def test_accepted_tracks_take_the_ordinary_track_operations(clip: Clip) -> None:
    proposed = clip.propose()
    tracks = TrackService(clip.workspace)
    (detail,) = tracks.accept_proposals(clip.job_id, proposed.origin, proposed.tracks).tracks

    _, later = tracks.split(clip.job_id, detail.track.id, detail.observations[3].occurrence_id)
    merged = tracks.merge(clip.job_id, detail.track.id, later.track.id)

    assert [o.position for o in merged.observations] == [0, 1, 2, 3, 4, 5]
