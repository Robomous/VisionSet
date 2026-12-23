"""A detector's person boxes, each handed to a top-down pose model, proposed and written nowhere."""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterator
from io import BytesIO
from pathlib import Path
from typing import ClassVar
from uuid import UUID, uuid4

import pytest
from PIL import Image
from tests.fixtures.pose import COCO_NAMES, LOOSE, PERSON
from tests.inference.test_prelabel import POST, Fixture

from visionset.formats.coco import ANNOTATIONS_DIRNAME, CocoExporter
from visionset.formats.ultralytics import UltralyticsExporter
from visionset.inference import ProposalSet, propose_pose_pipeline
from visionset.inference.pose_pipeline import (
    MAX_POSE_DETECTIONS,
    joint_name,
    skeleton_matches,
)
from visionset.inference.prelabel import PreLabelExclusionReason
from visionset.kernel import (
    AssetNotInJob,
    GeometryNotProduced,
    KeypointSkeletonMismatch,
    PipelineConnectionReused,
    PoseAnswerMisaligned,
    ProposalStale,
    SchemaHasNoDetectableClass,
    UnsupportedMedia,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    Asset,
    AssetPoses,
    AssetPrediction,
    AssetProgress,
    BboxGeometry,
    BoxPrompt,
    ClassListPrompt,
    ComponentRole,
    ConnectionType,
    EstimatedPose,
    GeometryType,
    InferenceConnection,
    KeypointSpec,
    LabelClass,
    LabelPolicy,
    ModelCapability,
    PredictedRegion,
    PredictionRequest,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    VertexVisibility,
)
from visionset.kernel.services import (
    DatasetService,
    InferenceConnectionService,
    ProjectService,
    ProposalService,
    ReleaseService,
)

WIDTH, HEIGHT = 640, 480
JOINTS = len(COCO_NAMES)

DETECTS = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)
WORDS = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)
POSES = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.POSE,
            prompt=ModelCapability.BOX_SUGGEST,
            produces=frozenset({GeometryType.KEYPOINTS}),
        ),
    )
)
OUTLINES = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.BOX_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
    )
)

LEFT = BboxGeometry(x=40.0, y=60.0, width=120.0, height=300.0)
RIGHT = BboxGeometry(x=400.0, y=80.0, width=100.0, height=280.0)
REGIONS = (
    PredictedRegion(label="person", confidence=0.9, geometry=LEFT),
    PredictedRegion(label="person", confidence=0.6, geometry=RIGHT),
)


def standing_in(box: tuple[float, float, float, float]) -> EstimatedPose:
    """Seventeen distinct points down the box's centre line, each scored by its index."""
    x, y, width, height = box
    return EstimatedPose(
        points=tuple(
            (x + width / 2 + index, y + height * (index + 1) / (JOINTS + 1))
            for index in range(JOINTS)
        ),
        scores=tuple(index / JOINTS for index in range(JOINTS)),
    )


def estimated(prompt: BoxPrompt) -> tuple[EstimatedPose, ...]:
    return tuple(standing_in(box) for box in prompt.boxes)


class Detector:
    model_ref = "acme/dfine@d1"

    def __init__(self, pool: PosePool) -> None:
        self._pool = pool

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        self._pool.detector_asked.append(request)
        for target in request.targets:
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self.model_ref, regions=self._pool.regions
            )


class Estimator:
    model_ref = "robomous/rtmpose@r1"

    def __init__(self, pool: PosePool) -> None:
        self._pool = pool
        self.joints = pool.joints

    def estimate(self, request: PredictionRequest) -> Iterator[AssetPoses]:
        self._pool.estimator_asked.append(request)
        assert isinstance(request.prompt, BoxPrompt)
        for target in request.targets:
            yield AssetPoses(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                poses=self._pool.answer(request.prompt),
            )


class PosePool:
    """Serves a scripted detector for one connection and a scripted estimator for the other."""

    def __init__(
        self,
        detector: InferenceConnection,
        *,
        regions: tuple[PredictedRegion, ...] = REGIONS,
        detector_family: ServedFamily = DETECTS,
        estimator_family: ServedFamily = POSES,
        answer: Callable[[BoxPrompt], tuple[EstimatedPose, ...]] = estimated,
        joints: tuple[str, ...] = COCO_NAMES,
    ) -> None:
        self.detector_id = detector.id
        self.regions = regions
        self.detector_family = detector_family
        self.estimator_family = estimator_family
        self.answer = answer
        self.joints = joints
        self.built = 0
        self.detector_asked: list[PredictionRequest] = []
        self.estimator_asked: list[PredictionRequest] = []

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        if connection.id == self.detector_id:
            return self.detector_family
        return self.estimator_family

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return Detector(self) if connection.id == self.detector_id else Estimator(self)


class World:
    fixture_type: ClassVar[type[Fixture]] = Fixture

    def __init__(
        self, tmp_path: Path, classes: tuple[LabelClass, ...] = (PERSON, POST), **pool: object
    ) -> None:
        self.fixture = self.fixture_type(
            tmp_path, "pose", classes=classes, asset_size=(WIDTH, HEIGHT)
        )
        self.detector = self.fixture.connection
        self.estimator = self.fixture.connections.create(
            "pose",
            connection_type=ConnectionType.HTTP,
            model_id="robomous/rtmpose",
            model_revision="r1",
            endpoint_url="http://localhost:9",
        )
        self.pool = PosePool(self.detector, **pool)  # type: ignore[arg-type]

    def propose(self, **overrides: object) -> ProposalSet:
        arguments: dict[str, object] = {
            "job_id": self.fixture.job_id,
            "asset_id": self.fixture.assets[0],
            "detector_connection_id": self.detector.id,
            "pose_connection_id": self.estimator.id,
            "pool": self.pool,
            **overrides,
        }
        return propose_pose_pipeline(self.fixture.workspace, **arguments)  # type: ignore[arg-type]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.fixture.close()


# --- the skeleton -------------------------------------------------------------


def test_a_joint_name_is_read_with_case_space_and_separators_folded() -> None:
    for spelled, read in [
        ("left_shoulder", "left_shoulder"),
        ("Left Shoulder", "left_shoulder"),
        ("  LEFT-SHOULDER ", "left_shoulder"),
        ("left__shoulder", "left_shoulder"),
    ]:
        assert joint_name(spelled) == read


def test_a_spec_matches_only_the_same_joints_in_the_same_order() -> None:
    swapped = (COCO_NAMES[0], COCO_NAMES[2], COCO_NAMES[1], *COCO_NAMES[3:])
    assert skeleton_matches(COCO_NAMES, COCO_NAMES)
    assert skeleton_matches(
        tuple(name.replace("_", " ").title() for name in COCO_NAMES), COCO_NAMES
    )
    assert not skeleton_matches(swapped, COCO_NAMES)
    assert not skeleton_matches(COCO_NAMES[:-1], COCO_NAMES)
    assert not skeleton_matches((*COCO_NAMES, "neck"), COCO_NAMES)
    assert not skeleton_matches(None, COCO_NAMES)


def test_a_class_of_other_joints_is_left_out_naming_why(tmp_path: Path) -> None:
    made = World(tmp_path, classes=(PERSON, LOOSE, POST))
    proposed = made.propose()

    assert proposed.plan.asked == ("person",)
    reasons = {one.name: one.reasons for one in proposed.plan.excluded}
    assert reasons["landmarks"] == (PreLabelExclusionReason.INCOMPATIBLE_SKELETON,)
    assert reasons["post"] == (PreLabelExclusionReason.NO_PRODUCIBLE_GEOMETRY,)
    made.fixture.close()


def test_a_schema_whose_skeleton_is_not_the_models_is_refused_before_anything_runs(
    tmp_path: Path,
) -> None:
    for case0, names in enumerate(
        [
            (COCO_NAMES[1], COCO_NAMES[0], *COCO_NAMES[2:]),
            COCO_NAMES[:-1],
            (*COCO_NAMES, "neck"),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        person = LabelClass(
            name="person", geometries=(GeometryType.KEYPOINTS,), keypoints=KeypointSpec(names=names)
        )
        made = World(case_dir, classes=(person,))

        with pytest.raises(KeypointSkeletonMismatch, match="never reordered"):
            made.propose()
        assert made.pool.detector_asked == []
        assert made.pool.estimator_asked == []
        made.fixture.close()


def test_a_class_with_no_spec_is_refused_rather_than_given_the_models_joints(
    tmp_path: Path,
) -> None:
    made = World(tmp_path, classes=(LOOSE,))
    with pytest.raises(KeypointSkeletonMismatch):
        made.propose()
    made.fixture.close()


def test_a_schema_with_no_keypoints_class_is_refused_before_a_runner_is_built(
    tmp_path: Path,
) -> None:
    made = World(tmp_path, classes=(POST,))
    with pytest.raises(SchemaHasNoDetectableClass):
        made.propose()
    assert made.pool.built == 0
    made.fixture.close()


# --- what is proposed -------------------------------------------------------------


def test_each_person_is_its_own_proposal_with_its_own_joints(world: World) -> None:
    proposed = world.propose()

    assert [one.label_class for one in proposed.proposals] == ["person", "person"]
    left, right = proposed.proposals
    for proposal, box in ((left, LEFT), (right, RIGHT)):
        assert proposal.task is Task.POSE
        expected = standing_in((box.x, box.y, box.width, box.height))
        assert proposal.geometry.type is GeometryType.KEYPOINTS
        assert [tuple(point) for point in proposal.geometry.points] == list(expected.points)
    assert left.id != right.id
    assert world.fixture.annotations_on(world.fixture.assets[0]) == []


def test_the_detector_is_asked_for_the_pose_classes_and_its_boxes_prompt_the_estimator(
    world: World,
) -> None:
    world.propose()

    (detecting,) = world.pool.detector_asked
    assert detecting.prompt == ClassListPrompt(classes=("person",))
    assert detecting.task is Task.DETECT
    (estimating,) = world.pool.estimator_asked
    assert estimating.prompt == BoxPrompt(
        boxes=((40.0, 60.0, 120.0, 300.0), (400.0, 80.0, 100.0, 280.0))
    )
    assert estimating.task is Task.POSE


def test_a_words_detector_is_asked_with_phrases(tmp_path: Path) -> None:
    made = World(tmp_path, detector_family=WORDS)
    made.propose()
    assert made.pool.detector_asked[0].prompt == TextPrompt(phrases=("person",))
    made.fixture.close()


def test_the_confidence_is_the_detectors_and_no_joint_score_becomes_a_visibility(
    world: World,
) -> None:
    proposed = world.propose()

    assert [one.confidence for one in proposed.proposals] == [0.9, 0.6]
    for proposal in proposed.proposals:
        assert proposal.geometry.type is GeometryType.KEYPOINTS
        assert proposal.geometry.visibility is None
        assert proposal.mask_confidence is None


def test_one_persons_answer_does_not_move_anothers(tmp_path: Path) -> None:
    alone = World(tmp_path / "alone", regions=REGIONS[:1])
    together = World(tmp_path / "together")

    (only,) = alone.propose().proposals
    first, _ = together.propose().proposals

    assert only.geometry == first.geometry
    assert only.confidence == first.confidence
    alone.fixture.close()
    together.fixture.close()


def test_a_box_partly_past_the_frame_is_clipped_and_one_wholly_past_it_is_counted(
    tmp_path: Path,
) -> None:
    made = World(
        tmp_path,
        regions=(
            PredictedRegion(
                label="person",
                confidence=0.9,
                geometry=BboxGeometry(x=-20.0, y=400.0, width=60.0, height=200.0),
            ),
            PredictedRegion(
                label="person",
                confidence=0.9,
                geometry=BboxGeometry(x=700.0, y=10.0, width=30.0, height=30.0),
            ),
        ),
    )
    proposed = made.propose()

    assert proposed.regions_out_of_bounds == 1
    (estimating,) = made.pool.estimator_asked
    assert estimating.prompt == BoxPrompt(boxes=((0.0, 400.0, 40.0, 80.0),))
    made.fixture.close()


def past_the_frame(prompt: BoxPrompt) -> tuple[EstimatedPose, ...]:
    """The nose left of the picture, the left eye on its corner, the right ankle past it."""
    points = (
        ((-5.0, 10.0), (float(WIDTH), 0.0))
        + tuple((100.0 + index, 100.0 + 10 * index) for index in range(2, JOINTS - 1))
        + ((WIDTH + 3.0, HEIGHT + 9.0),)
    )
    return tuple(EstimatedPose(points=points, scores=(0.5,) * JOINTS) for _ in prompt.boxes)


def test_a_joint_placed_past_the_frame_is_moved_onto_its_edge_and_left_unlabeled(
    tmp_path: Path,
) -> None:
    made = World(tmp_path, answer=past_the_frame, regions=REGIONS[:1])
    (proposal,) = made.propose().proposals

    assert proposal.geometry.type is GeometryType.KEYPOINTS
    points = proposal.geometry.points
    assert (points[0], points[1], points[-1]) == (
        (0.0, 10.0),
        (float(WIDTH), 0.0),
        (float(WIDTH), float(HEIGHT)),
    )
    assert proposal.geometry.visibility == (
        VertexVisibility.UNLABELED,
        *(VertexVisibility.VISIBLE,) * (JOINTS - 2),
        VertexVisibility.UNLABELED,
    )
    assert proposal.confidence == 0.9
    made.fixture.close()


def test_a_low_scored_joint_inside_the_frame_stays_a_labeled_point(tmp_path: Path) -> None:
    def doubtful(prompt: BoxPrompt) -> tuple[EstimatedPose, ...]:
        return tuple(
            EstimatedPose(points=pose.points, scores=(0.0,) * JOINTS) for pose in estimated(prompt)
        )

    made = World(tmp_path, answer=doubtful, regions=REGIONS[:1])
    (proposal,) = made.propose().proposals

    assert proposal.geometry.visibility is None
    assert [tuple(point) for point in proposal.geometry.points] == list(
        standing_in((LEFT.x, LEFT.y, LEFT.width, LEFT.height)).points
    )
    made.fixture.close()


def test_a_joint_past_the_frame_is_exported_as_unlabeled_by_coco_and_yolo_pose(
    tmp_path: Path,
) -> None:
    """Accepted, published and exported, read back with plain ``json`` and ``str``."""
    made = photographs(1)(tmp_path, answer=past_the_frame, regions=REGIONS[:1])
    fixture = made.fixture
    proposed = made.propose()
    ProposalService(fixture.workspace).accept(
        fixture.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )
    for asset in fixture.assets[1:]:
        fixture.mark(asset, AssetProgress.ANNOTATED)
    fixture.jobs.complete(fixture.job_id)
    fixture.batches.complete(fixture.batch.id)
    DatasetService(fixture.workspace).promote(fixture.batch.id)
    dataset_id = ProjectService(fixture.workspace).get_dataset(fixture.project.id).id
    releases = ReleaseService(fixture.workspace)
    release_id = releases.publish(dataset_id, "v1").id
    releases.export(release_id, CocoExporter(), tmp_path / "coco", allow_lossy=True)
    releases.export(release_id, UltralyticsExporter(), tmp_path / "yolo", allow_lossy=True)
    fixture.close()

    document = json.loads(
        (tmp_path / "coco" / ANNOTATIONS_DIRNAME / "instances_train.json").read_text()
    )
    (row,) = document["annotations"]
    flat = row["keypoints"]
    triplets = [flat[index : index + 3] for index in range(0, len(flat), 3)]
    assert len(triplets) == JOINTS
    assert triplets[0] == [0, 0, 0]
    assert triplets[1] == [float(WIDTH), 0.0, 2]
    assert triplets[2] == [102.0, 120.0, 2]
    assert triplets[-1] == [0, 0, 0]
    assert row["num_keypoints"] == JOINTS - 2
    assert row["bbox"] == [102.0, 0.0, WIDTH - 102.0, 250.0]

    (line,) = [
        text
        for path in sorted((tmp_path / "yolo" / "labels").rglob("*.txt"))
        for text in path.read_text(encoding="utf-8").splitlines()
    ]
    values = line.split()
    joints = [values[5 + 3 * index : 8 + 3 * index] for index in range(JOINTS)]
    assert len(values) == 5 + 3 * JOINTS
    assert joints[0] == ["0.000000", "0.000000", "0"]
    assert joints[1] == ["1.000000", "0.000000", "2"]
    assert joints[-1] == ["0.000000", "0.000000", "0"]
    assert [joint[2] for joint in joints[1:-1]] == ["2"] * (JOINTS - 2)


def test_a_pose_that_is_not_a_number_is_counted_not_proposed(tmp_path: Path) -> None:
    def broken(prompt: BoxPrompt) -> tuple[EstimatedPose, ...]:
        first, *rest = estimated(prompt)
        nan = EstimatedPose(points=((math.nan, 1.0), *first.points[1:]), scores=first.scores)
        return (nan, *rest)

    made = World(tmp_path, answer=broken)
    proposed = made.propose()

    assert proposed.instances_unsegmented == 1
    assert [one.confidence for one in proposed.proposals] == [0.6]
    made.fixture.close()


def test_only_the_most_confident_people_are_sent_and_the_rest_are_counted(tmp_path: Path) -> None:
    extra = 3
    regions = tuple(
        PredictedRegion(
            label="person",
            confidence=0.5 if index < extra else 0.6 + index / 1000,
            geometry=BboxGeometry(
                x=float(index % 60) * 10, y=float(index // 60) * 10, width=8, height=8
            ),
        )
        for index in range(MAX_POSE_DETECTIONS + extra)
    )
    made = World(tmp_path, regions=regions)
    proposed = made.propose()

    (asked,) = made.pool.estimator_asked
    assert isinstance(asked.prompt, BoxPrompt)
    assert len(asked.prompt.boxes) == MAX_POSE_DETECTIONS
    assert asked.prompt.boxes[0] == (30.0, 0.0, 8.0, 8.0), "the detector's order is kept"
    assert proposed.instances_unsegmented == extra
    made.fixture.close()


def test_nothing_found_asks_the_estimator_nothing(tmp_path: Path) -> None:
    made = World(tmp_path, regions=())
    proposed = made.propose()

    assert proposed.proposals == ()
    assert made.pool.estimator_asked == []
    assert proposed.origin.components[-1].connection_id == made.estimator.id
    made.fixture.close()


def test_an_answer_out_of_step_with_the_boxes_or_the_joints_is_refused_whole(
    tmp_path: Path,
) -> None:
    for case0, answer in enumerate(
        [
            lambda prompt: estimated(prompt)[:1],
            lambda prompt: estimated(prompt) * 2,
            lambda prompt: tuple(
                EstimatedPose(points=pose.points[:-1], scores=pose.scores[:-1])
                for pose in estimated(prompt)
            ),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        made = World(case_dir, answer=answer)
        with pytest.raises(PoseAnswerMisaligned):
            made.propose()
        made.fixture.close()


# --- what is refused before anything loads ---------------------------------------


def test_every_cheap_refusal_comes_before_a_runner_is_built(tmp_path: Path) -> None:
    for case0, (pool, change, refusal) in enumerate(
        [
            ({}, {"pose_connection_id": "detector"}, PipelineConnectionReused),
            ({}, {"task": Task.SEGMENT}, UnsupportedTask),
            ({}, {"prompt": ModelCapability.POINT_SUGGEST}, UnsupportedPrompt),
            ({}, {"geometries": frozenset({GeometryType.BBOX})}, GeometryNotProduced),
            (
                {},
                {"class_geometries": {"person": frozenset({GeometryType.BBOX})}},
                GeometryNotProduced,
            ),
            ({}, {"label_policy": LabelPolicy.SINGLE_LABEL}, UnsupportedTask),
            ({}, {"asset_id": "unknown"}, AssetNotInJob),
            ({"detector_family": POSES}, {}, UnsupportedTask),
            ({"estimator_family": OUTLINES}, {}, UnsupportedPrompt),
            ({"estimator_family": DETECTS}, {}, UnsupportedPrompt),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        made = World(case_dir, **pool)
        resolved = {
            key: made.detector.id
            if value == "detector"
            else uuid4()
            if value == "unknown"
            else value
            for key, value in change.items()
        }

        with pytest.raises(refusal):
            made.propose(**resolved)
        assert made.pool.built == 0
        made.fixture.close()


def jpeg(seed: str, orientation: int) -> bytes:
    """A real JPEG whose EXIF carries ``orientation``, distinct per seed."""
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010E] = seed
    out = BytesIO()
    Image.new("RGB", (WIDTH, HEIGHT), (90, 120, 150)).save(out, format="JPEG", exif=exif)
    return out.getvalue()


def photographs(orientation: int) -> type[World]:
    class Photographs(Fixture):
        def _asset(self, seed: str, *, width: int | None = None, height: int | None = None) -> UUID:
            content_hash = self.workspace.blob_store.put(BytesIO(jpeg(seed, orientation)))
            with self.workspace.unit_of_work() as uow:
                return uow.assets.add(
                    Asset(
                        project_id=self.project.id,
                        content_hash=content_hash,
                        uri=f"/tmp/{seed}.jpg",
                        width=width,
                        height=height,
                    )
                ).id

    class Photographed(World):
        fixture_type = Photographs

    return Photographed


def test_a_photograph_whose_exif_turns_it_is_refused_before_any_model_runs(tmp_path: Path) -> None:
    for case0, orientation in enumerate(
        [
            3,
            6,
            8,
            2,
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        made = photographs(orientation)(case_dir)
        with pytest.raises(UnsupportedMedia, match=f"EXIF orientation {orientation}"):
            made.propose()
        assert made.pool.built == 0
        assert made.pool.detector_asked == []
        made.fixture.close()


def test_an_upright_photograph_is_proposed_for(tmp_path: Path) -> None:
    made = photographs(1)(tmp_path)
    assert len(made.propose().proposals) == 2
    made.fixture.close()


# --- acceptance ------------------------------------------------------------------


def test_the_origin_names_the_estimator_and_records_both_stages_in_order(world: World) -> None:
    origin = world.propose(minimum_confidence=0.5).origin

    assert (origin.connection_id, origin.model_ref) == (world.estimator.id, Estimator.model_ref)
    assert (origin.prompt, origin.task) == (ModelCapability.BOX_SUGGEST, Task.POSE)
    detector, estimator = origin.components
    assert (detector.connection_id, detector.component.role, detector.component.prompt) == (
        world.detector.id,
        ComponentRole.DETECTOR,
        ModelCapability.CLASS_LIST,
    )
    assert detector.component.parameters == {"minimum_confidence": 0.5}
    assert (estimator.connection_id, estimator.component.role, estimator.component.task) == (
        world.estimator.id,
        ComponentRole.POSE_ESTIMATOR,
        Task.POSE,
    )


def test_one_person_is_accepted_alone_and_keeps_both_stages_after_the_connections_go(
    world: World,
) -> None:
    proposed = world.propose()
    asset = world.fixture.assets[0]
    service = ProposalService(world.fixture.workspace)

    service.accept(
        world.fixture.job_id, proposed.origin, proposed.proposals[1:], intent=AcceptIntent.REVIEWED
    )
    connections = InferenceConnectionService(world.fixture.workspace)
    connections.delete(world.detector.id)
    connections.delete(world.estimator.id)

    (stored,) = world.fixture.annotations_on(asset)
    assert (stored.id, stored.confidence, stored.provenance) == (
        proposed.proposals[1].id,
        0.6,
        "model",
    )
    assert stored.geometry == proposed.proposals[1].geometry
    assert stored.inference is not None
    assert (stored.inference.model_id, stored.inference.task, stored.inference.prompt) == (
        "robomous/rtmpose",
        Task.POSE,
        ModelCapability.BOX_SUGGEST,
    )
    assert [(one.role, one.model_id) for one in stored.inference.components] == [
        (ComponentRole.DETECTOR, "acme/detector"),
        (ComponentRole.POSE_ESTIMATOR, "robomous/rtmpose"),
    ]
    assert world.fixture.job().progress[asset] is AssetProgress.ANNOTATED


def test_an_unreviewed_acceptance_lands_pre_labeled(world: World) -> None:
    proposed = world.propose()
    ProposalService(world.fixture.workspace).accept(
        world.fixture.job_id, proposed.origin, proposed.proposals
    )
    asset = world.fixture.assets[0]
    assert len(world.fixture.annotations_on(asset)) == 2
    assert world.fixture.job().progress[asset] is AssetProgress.PRE_LABELED


def test_a_pose_a_person_wrote_is_never_replaced(world: World) -> None:
    proposed = world.propose()
    asset = world.fixture.assets[0]
    written = proposed.proposals[0].geometry
    world.fixture.annotations.add(
        world.fixture.job_id,
        [
            Annotation(
                asset_id=asset,
                label_class="person",
                schema_version=1,
                geometry=written,
                provenance="human",
            )
        ],
    )

    ProposalService(world.fixture.workspace).accept(
        world.fixture.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )

    assert sorted(one.provenance for one in world.fixture.annotations_on(asset)) == [
        "human",
        "model",
        "model",
    ]


@pytest.mark.parametrize("stage", ["detector", "estimator"])
@pytest.mark.parametrize("change", ["revision", "deleted"])
def test_moving_either_stage_makes_the_proposals_stale(
    world: World, stage: str, change: str
) -> None:
    proposed = world.propose()
    connection = world.detector if stage == "detector" else world.estimator
    if change == "deleted":
        InferenceConnectionService(world.fixture.workspace).delete(connection.id)
    else:
        with world.fixture.workspace.unit_of_work() as uow:
            uow.inference_connections.update(connection.model_copy(update={"model_revision": "m"}))

    with pytest.raises(ProposalStale):
        ProposalService(world.fixture.workspace).accept(
            world.fixture.job_id, proposed.origin, proposed.proposals
        )
    assert not world.fixture.annotations_on(world.fixture.assets[0])
