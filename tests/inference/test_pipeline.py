"""A detector's boxes prompting a segmenter: early refusals, two confidences, two stages."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from tests.inference.test_prelabel import CAR, LANE, POST, Fixture

from visionset.inference import ProposalSet, propose_pipeline
from visionset.inference.pipeline import MAX_SEGMENTED_DETECTIONS
from visionset.kernel import (
    AssetNotInJob,
    GeometryNotProduced,
    LabelClassNotInSchema,
    PipelineConnectionReused,
    ProposalStale,
    SchemaHasNoDetectableClass,
    SegmenterAnswerMisaligned,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    AcceptIntent,
    Annotation,
    AssetPrediction,
    AssetProgress,
    AssetSegmentation,
    BboxGeometry,
    BoxPrompt,
    ComponentRole,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelPolicy,
    ModelCapability,
    PolygonGeometry,
    PredictedRegion,
    PredictionRequest,
    SegmentedMask,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
)
from visionset.kernel.services import InferenceConnectionService, ProposalService

WIDTH, HEIGHT = 64, 48

DETECTS = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.TEXT_DETECT,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)
OUTLINES = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.POINT_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.BOX_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
    )
)
CLASS_LIST_DETECTOR = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.DETECT,
            prompt=ModelCapability.CLASS_LIST,
            produces=frozenset({GeometryType.BBOX}),
        ),
    )
)
POINTS_ONLY = ServedFamily(
    offers=(
        ServedCapability(
            task=Task.SEGMENT,
            prompt=ModelCapability.POINT_SUGGEST,
            produces=frozenset({GeometryType.POLYGON}),
        ),
    )
)

CAR_BOX = BboxGeometry(x=4.0, y=6.0, width=20.0, height=12.0)
LANE_BOX = BboxGeometry(x=30.0, y=20.0, width=24.0, height=20.0)
REGIONS = (
    PredictedRegion(label="car", confidence=0.8, geometry=CAR_BOX),
    PredictedRegion(label="Lane", confidence=0.6, geometry=LANE_BOX),
)
MASK_SCORE = 0.55


def filled(box: tuple[float, float, float, float]) -> list[list[bool]]:
    x, y, width, height = (int(value) for value in box)
    return [
        [x <= column < x + width and y <= row < y + height for column in range(WIDTH)]
        for row in range(HEIGHT)
    ]


def outlined(prompt: BoxPrompt) -> tuple[SegmentedMask, ...]:
    return tuple(SegmentedMask(mask=filled(box), score=MASK_SCORE) for box in prompt.boxes)


class Detector:
    model_ref = "acme/open-vocab@d1"

    def __init__(self, pool: PipelinePool) -> None:
        self._pool = pool

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        self._pool.detector_asked.append(request)
        for target in request.targets:
            yield AssetPrediction(
                asset_id=target.asset_id, model_ref=self.model_ref, regions=self._pool.regions
            )


class Segmenter:
    model_ref = "acme/sam@s1"

    def __init__(self, pool: PipelinePool) -> None:
        self._pool = pool

    def segment(self, request: PredictionRequest) -> Iterator[AssetSegmentation]:
        self._pool.segmenter_asked.append(request)
        assert isinstance(request.prompt, BoxPrompt)
        for target in request.targets:
            yield AssetSegmentation(
                asset_id=target.asset_id,
                model_ref=self.model_ref,
                segments=self._pool.answer(request.prompt),
            )


class PipelinePool:
    """Serves a scripted detector for one connection and a scripted segmenter for the other."""

    def __init__(
        self,
        detector: InferenceConnection,
        *,
        regions: tuple[PredictedRegion, ...] = REGIONS,
        detector_family: ServedFamily = DETECTS,
        segmenter_family: ServedFamily = OUTLINES,
        answer: Callable[[BoxPrompt], tuple[SegmentedMask, ...]] = outlined,
    ) -> None:
        self.detector_id = detector.id
        self.regions = regions
        self.detector_family = detector_family
        self.segmenter_family = segmenter_family
        self.answer = answer
        self.built = 0
        self.detector_asked: list[PredictionRequest] = []
        self.segmenter_asked: list[PredictionRequest] = []

    def served(self, connection: InferenceConnection, *, workspace_root: Path) -> ServedFamily:
        if connection.id == self.detector_id:
            return self.detector_family
        return self.segmenter_family

    def get(self, connection: InferenceConnection, *, workspace_root: Path) -> object:
        self.built += 1
        return Detector(self) if connection.id == self.detector_id else Segmenter(self)


class World:
    def __init__(self, tmp_path: Path, **pool: object) -> None:
        self.fixture = Fixture(
            tmp_path, "pipeline", classes=(CAR, LANE, POST), asset_size=(WIDTH, HEIGHT)
        )
        self.detector = self.fixture.connection
        self.segmenter = self.fixture.connections.create(
            "segmenter",
            connection_type=ConnectionType.HTTP,
            model_id="acme/sam",
            model_revision="s1",
            endpoint_url="http://localhost:9",
        )
        self.pool = PipelinePool(self.detector, **pool)  # type: ignore[arg-type]

    def propose(self, **overrides: object) -> ProposalSet:
        arguments: dict[str, object] = {
            "job_id": self.fixture.job_id,
            "asset_id": self.fixture.assets[0],
            "detector_connection_id": self.detector.id,
            "segmenter_connection_id": self.segmenter.id,
            "pool": self.pool,
            **overrides,
        }
        return propose_pipeline(self.fixture.workspace, **arguments)  # type: ignore[arg-type]


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    made = World(tmp_path)
    yield made
    made.fixture.close()


def _world(tmp_path: Path, **pool: object) -> World:
    return World(tmp_path, **pool)


# --- what it proposes ----------------------------------------------------------


def test_each_detection_becomes_one_outline_in_the_detectors_order(world: World) -> None:
    proposed = world.propose()

    assert [one.label_class for one in proposed.proposals] == ["car", "lane"]
    assert all(isinstance(one.geometry, PolygonGeometry) for one in proposed.proposals)
    assert all(one.task is Task.SEGMENT for one in proposed.proposals)
    assert [one.label for one in proposed.proposals] == ["car", "Lane"]
    for proposal, box in zip(proposed.proposals, (CAR_BOX, LANE_BOX), strict=True):
        assert isinstance(proposal.geometry, PolygonGeometry)
        xs = [x for x, _ in proposal.geometry.points]
        ys = [y for _, y in proposal.geometry.points]
        assert box.x <= min(xs) and max(xs) <= box.x + box.width
        assert box.y <= min(ys) and max(ys) <= box.y + box.height
    assert proposed.plan.asked == ("car", "lane")
    assert proposed.plan.tasks == (Task.SEGMENT,)


def test_the_schema_is_the_detectors_prompt_and_its_boxes_are_the_segmenters(
    world: World,
) -> None:
    world.propose()

    (detecting,) = world.pool.detector_asked
    (outlining,) = world.pool.segmenter_asked
    assert detecting.prompt == TextPrompt(phrases=("car", "lane"))
    assert detecting.task is Task.DETECT
    assert outlining.prompt == BoxPrompt(boxes=((4.0, 6.0, 20.0, 12.0), (30.0, 20.0, 24.0, 20.0)))
    assert outlining.targets[0].asset_id == world.fixture.assets[0]


def test_only_the_classes_named_are_asked_and_proposed(world: World) -> None:
    proposed = world.propose(classes=["lane"])

    (detecting,) = world.pool.detector_asked
    assert detecting.prompt == TextPrompt(phrases=("lane",))
    assert [one.label_class for one in proposed.proposals] == ["lane"]
    assert proposed.plan.asked == ("lane",)
    assert proposed.plan.excluded == ()


def test_the_detectors_confidence_is_the_claim_and_the_mask_score_rides_beside_it(
    world: World,
) -> None:
    proposed = world.propose()

    assert [one.confidence for one in proposed.proposals] == [0.8, 0.6]
    assert [one.mask_confidence for one in proposed.proposals] == [MASK_SCORE, MASK_SCORE]


def test_ids_are_derived_from_the_answer_and_both_stages(world: World) -> None:
    first, again = world.propose(), world.propose()

    assert [one.id for one in first.proposals] == [one.id for one in again.proposals]
    assert len({one.id for one in first.proposals}) == 2


def test_the_origin_names_the_segmenter_and_records_both_stages_in_order(world: World) -> None:
    origin = world.propose(minimum_confidence=0.5, segmenter_minimum_confidence=0.25).origin

    assert (origin.connection_id, origin.model_id, origin.model_ref) == (
        world.segmenter.id,
        "acme/sam",
        Segmenter.model_ref,
    )
    assert (origin.prompt, origin.task) == (ModelCapability.BOX_SUGGEST, Task.SEGMENT)
    detector, segmenter = origin.components
    assert detector.connection_id == world.detector.id
    assert (detector.component.role, detector.component.prompt) == (
        ComponentRole.DETECTOR,
        ModelCapability.TEXT_DETECT,
    )
    assert detector.component.parameters == {"minimum_confidence": 0.5}
    assert segmenter.connection_id == world.segmenter.id
    assert (segmenter.component.role, segmenter.component.prompt) == (
        ComponentRole.SEGMENTER,
        ModelCapability.BOX_SUGGEST,
    )
    assert segmenter.component.parameters == {"minimum_confidence": 0.25}


def test_a_box_partly_past_the_frame_is_clipped_and_one_wholly_past_it_is_counted(
    tmp_path: Path,
) -> None:
    made = _world(
        tmp_path,
        regions=(
            PredictedRegion(
                label="car",
                confidence=0.9,
                geometry=BboxGeometry(x=-10.0, y=-4.0, width=30.0, height=20.0),
            ),
            PredictedRegion(
                label="car",
                confidence=0.9,
                geometry=BboxGeometry(x=200.0, y=200.0, width=10.0, height=10.0),
            ),
        ),
    )
    proposed = made.propose()

    assert proposed.regions_out_of_bounds == 1
    (outlining,) = made.pool.segmenter_asked
    assert outlining.prompt == BoxPrompt(boxes=((0.0, 0.0, 20.0, 16.0),))
    assert len(proposed.proposals) == 1
    made.fixture.close()


def test_nothing_found_asks_the_segmenter_nothing(tmp_path: Path) -> None:
    made = _world(tmp_path, regions=())
    proposed = made.propose()

    assert proposed.proposals == ()
    assert made.pool.segmenter_asked == []
    assert proposed.origin.components[-1].connection_id == made.segmenter.id
    made.fixture.close()


def test_an_unmapped_or_unsure_detection_is_never_sent_to_the_segmenter(tmp_path: Path) -> None:
    made = _world(
        tmp_path,
        regions=(
            PredictedRegion(label="giraffe", confidence=0.9, geometry=CAR_BOX),
            PredictedRegion(label="car", confidence=0.1, geometry=CAR_BOX),
            PredictedRegion(label="lane", confidence=0.9, geometry=LANE_BOX),
        ),
    )
    proposed = made.propose()

    assert proposed.regions_discarded == 1
    assert [one.label_class for one in proposed.proposals] == ["lane"]
    assert made.pool.segmenter_asked[0].prompt == BoxPrompt(boxes=((30.0, 20.0, 24.0, 20.0),))
    made.fixture.close()


def test_only_the_most_confident_detections_are_segmented_and_the_rest_are_counted(
    tmp_path: Path,
) -> None:
    extra = 5
    total = MAX_SEGMENTED_DETECTIONS + extra
    regions = tuple(
        PredictedRegion(
            label="car",
            confidence=0.5 if index < extra else 0.9,
            geometry=BboxGeometry(x=float(index % 40), y=float(index // 40), width=8, height=8),
        )
        for index in range(total)
    )
    made = _world(tmp_path, regions=regions)
    proposed = made.propose()

    (asked,) = made.pool.segmenter_asked
    assert isinstance(asked.prompt, BoxPrompt)
    assert len(asked.prompt.boxes) == MAX_SEGMENTED_DETECTIONS
    assert (0.0, 0.0, 8.0, 8.0) not in asked.prompt.boxes
    assert asked.prompt.boxes[0] == (float(extra), 0.0, 8.0, 8.0), "the detector's order is kept"
    assert proposed.instances_unsegmented == extra
    assert len(proposed.proposals) == MAX_SEGMENTED_DETECTIONS


def test_a_detection_the_segmenter_could_not_outline_is_dropped_and_counted(tmp_path: Path) -> None:
    for case0, unusable in enumerate(
        [
            SegmentedMask(mask=(), score=0.9),
            SegmentedMask(mask=[[False] * WIDTH for _ in range(HEIGHT)], score=0.9),
            SegmentedMask(mask=[[True] * 10 for _ in range(10)], score=0.9),
            SegmentedMask(mask=filled((4.0, 6.0, 20.0, 12.0)), score=0.1),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()

        def answer(
            prompt: BoxPrompt, unusable: SegmentedMask = unusable
        ) -> tuple[SegmentedMask, ...]:
            return (unusable, *outlined(prompt)[1:])

        made = _world(case_dir, answer=answer)
        proposed = made.propose(segmenter_minimum_confidence=0.5)

        assert proposed.instances_unsegmented == 1
        assert [one.label_class for one in proposed.proposals] == ["lane"]
        made.fixture.close()


@pytest.mark.parametrize("count", [1, 3])
def test_an_answer_out_of_step_with_the_boxes_is_refused_whole(tmp_path: Path, count: int) -> None:
    def answer(prompt: BoxPrompt) -> tuple[SegmentedMask, ...]:
        return (outlined(prompt) * 2)[:count]

    made = _world(tmp_path, answer=answer)
    with pytest.raises(SegmenterAnswerMisaligned):
        made.propose()
    made.fixture.close()


# --- what is refused before anything loads -------------------------------------


def test_every_cheap_refusal_comes_before_a_runner_is_built(tmp_path: Path) -> None:
    for case0, (pool, change, refusal) in enumerate(
        [
            ({}, {"segmenter_connection_id": "detector"}, PipelineConnectionReused),
            ({}, {"task": Task.DETECT}, UnsupportedTask),
            ({}, {"prompt": ModelCapability.CLASS_LIST}, UnsupportedPrompt),
            ({}, {"geometries": frozenset({GeometryType.BBOX})}, GeometryNotProduced),
            (
                {},
                {"class_geometries": {"car": frozenset({GeometryType.BBOX})}},
                GeometryNotProduced,
            ),
            ({}, {"classes": ["giraffe"]}, LabelClassNotInSchema),
            ({}, {"classes": ["post"]}, SchemaHasNoDetectableClass),
            (
                {},
                {
                    "classes": ["car"],
                    "class_geometries": {"lane": frozenset({GeometryType.POLYGON})},
                },
                GeometryNotProduced,
            ),
            ({}, {"label_policy": LabelPolicy.SINGLE_LABEL}, UnsupportedTask),
            ({}, {"asset_id": "unknown"}, AssetNotInJob),
            ({"detector_family": CLASS_LIST_DETECTOR}, {}, UnsupportedPrompt),
            ({"detector_family": OUTLINES}, {}, UnsupportedTask),
            ({"segmenter_family": POINTS_ONLY}, {}, UnsupportedPrompt),
            ({"segmenter_family": DETECTS}, {}, UnsupportedPrompt),
        ]
    ):
        case_dir = tmp_path / f"{case0}"
        case_dir.mkdir()
        made = _world(case_dir, **pool)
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


def test_a_schema_with_no_class_an_outline_can_land_on_is_refused(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, "boxes-only", classes=(POST,), asset_size=(WIDTH, HEIGHT))
    segmenter = fixture.connections.create(
        "segmenter",
        connection_type=ConnectionType.HTTP,
        model_id="acme/sam",
        model_revision="s1",
        endpoint_url="http://localhost:9",
    )
    pool = PipelinePool(fixture.connection)

    with pytest.raises(SchemaHasNoDetectableClass):
        propose_pipeline(
            fixture.workspace,
            job_id=fixture.job_id,
            asset_id=fixture.assets[0],
            detector_connection_id=fixture.connection.id,
            segmenter_connection_id=segmenter.id,
            pool=pool,  # type: ignore[arg-type]
        )
    assert pool.built == 0
    fixture.close()


# --- acceptance ------------------------------------------------------------------


def test_each_instance_is_accepted_on_its_own_with_both_stages_recorded(world: World) -> None:
    proposed = world.propose()
    service = ProposalService(world.fixture.workspace)
    asset = world.fixture.assets[0]

    service.accept(
        world.fixture.job_id, proposed.origin, proposed.proposals[1:], intent=AcceptIntent.REVIEWED
    )
    (only,) = world.fixture.annotations_on(asset)
    assert proposed.already_labeled == ()
    assert world.propose().already_labeled == (only.id,)
    again = service.accept(
        world.fixture.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )

    stored = {one.id: one for one in world.fixture.annotations_on(asset)}
    assert only.label_class == "lane"
    assert again.already_accepted == 1
    assert set(stored) == {one.id for one in proposed.proposals}
    car = stored[proposed.proposals[0].id]
    assert (car.provenance, car.model_ref, car.confidence) == ("model", Segmenter.model_ref, 0.8)
    assert car.inference is not None
    assert (car.inference.model_id, car.inference.task, car.inference.prompt) == (
        "acme/sam",
        Task.SEGMENT,
        ModelCapability.BOX_SUGGEST,
    )
    assert [(one.role, one.model_id) for one in car.inference.components] == [
        (ComponentRole.DETECTOR, "acme/detector"),
        (ComponentRole.SEGMENTER, "acme/sam"),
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


def test_a_label_a_person_reviewed_is_never_replaced(world: World) -> None:
    proposed = world.propose()
    asset = world.fixture.assets[0]
    world.fixture.annotations.add(
        world.fixture.job_id,
        [
            Annotation(
                asset_id=asset,
                label_class="car",
                schema_version=1,
                geometry=CAR_BOX,
                provenance="human",
            )
        ],
    )

    ProposalService(world.fixture.workspace).accept(
        world.fixture.job_id, proposed.origin, proposed.proposals, intent=AcceptIntent.REVIEWED
    )

    stored = world.fixture.annotations_on(asset)
    assert sorted(one.provenance for one in stored) == ["human", "model", "model"]


@pytest.mark.parametrize("stage", ["detector", "segmenter"])
@pytest.mark.parametrize("change", ["revision", "driver", "deleted"])
def test_moving_either_stage_makes_the_proposals_stale(
    world: World, stage: str, change: str
) -> None:
    proposed = world.propose()
    connection = world.detector if stage == "detector" else world.segmenter
    if change == "deleted":
        InferenceConnectionService(world.fixture.workspace).delete(connection.id)
    else:
        update = {"model_revision": "moved"} if change == "revision" else {"provider_id": "other"}
        with world.fixture.workspace.unit_of_work() as uow:
            uow.inference_connections.update(connection.model_copy(update=update))

    with pytest.raises(ProposalStale):
        ProposalService(world.fixture.workspace).accept(
            world.fixture.job_id, proposed.origin, proposed.proposals
        )
    assert not world.fixture.annotations_on(world.fixture.assets[0])
