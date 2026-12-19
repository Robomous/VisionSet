"""Proposing through a written-out pipeline: refused before any runner, identical to the built-ins.

The built-in detector-and-segmenter and detector-and-pose requests are shorthand for two
specifications, so their proposals, ids included, must not move: the origins below are
spelled out field by field as the two-model pipelines have always recorded them.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tests.inference.test_pipeline import POINTS_ONLY, Segmenter
from tests.inference.test_pipeline import World as SegmentWorld
from tests.inference.test_pose_pipeline import World as PoseWorld

from visionset.inference import (
    ProposalSet,
    propose_with_pipeline,
    require_one_composition,
    validate_pipeline,
)
from visionset.kernel import (
    InferenceConnectionNotFound,
    InvalidConfidenceFloor,
    InvalidPipeline,
    LabelClassNotInSchema,
    PipelineConnectionReused,
    PipelineRevisionMismatch,
    PipelineStageUnsupported,
    UnsupportedPrompt,
    UnsupportedTask,
)
from visionset.kernel.domain import (
    BboxGeometry,
    ComponentRole,
    GeometryType,
    InferenceComponent,
    InferenceConnection,
    ModelCapability,
    OriginComponent,
    PipelineSpec,
    ProposalOrigin,
    Task,
    proposal_id,
)
from visionset.kernel.services import ProposalService


@pytest.fixture
def world(tmp_path: Path) -> Iterator[SegmentWorld]:
    made = SegmentWorld(tmp_path)
    yield made
    made.fixture.close()


@pytest.fixture
def pose_world(tmp_path: Path) -> Iterator[PoseWorld]:
    made = PoseWorld(tmp_path)
    yield made
    made.fixture.close()


def stages(world: SegmentWorld, **segmenter: Any) -> dict[str, Any]:
    return {
        "stages": [
            {"id": "detector", "role": "detector", "connection_id": str(world.detector.id)},
            {
                "id": "segmenter",
                "role": "segmenter",
                "connection_id": str(world.segmenter.id),
                "input": "detector",
                **segmenter,
            },
        ]
    }


def through(world: SegmentWorld, pipeline: Any, **overrides: Any) -> ProposalSet:
    return propose_with_pipeline(
        world.fixture.workspace,
        job_id=world.fixture.job_id,
        asset_id=world.fixture.assets[0],
        pipeline=PipelineSpec.read(pipeline),
        pool=world.pool,  # type: ignore[arg-type]
        **overrides,
    )


def component(
    connection: InferenceConnection,
    role: ComponentRole,
    task: Task,
    prompt: ModelCapability,
    floor: float,
) -> OriginComponent:
    return OriginComponent(
        connection_id=connection.id,
        component=InferenceComponent(
            role=role,
            model_id=connection.model_id,
            model_revision=connection.model_revision,
            task=task,
            prompt=prompt,
            runtime=connection.recorded_runtime,
            parameters={"minimum_confidence": floor},
        ),
    )


# --- the built-in pipelines did not move -------------------------------------------------


def test_a_proposal_id_derivation_is_pinned() -> None:
    detector, segmenter = UUID(int=1), UUID(int=2)
    stage = {"model_id": "acme/sam", "model_revision": "s1", "runtime": "http"}
    origin = ProposalOrigin(
        job_id=UUID(int=10),
        asset_id=UUID(int=11),
        content_hash="a" * 64,
        schema_version=2,
        connection_id=segmenter,
        model_ref="acme/sam@s1",
        prompt=ModelCapability.BOX_SUGGEST,
        task=Task.SEGMENT,
        components=(
            OriginComponent(
                connection_id=detector,
                component=InferenceComponent(
                    role=ComponentRole.DETECTOR,
                    model_id="acme/open-vocab",
                    model_revision="d1",
                    runtime="http",
                    task=Task.DETECT,
                    prompt=ModelCapability.TEXT_DETECT,
                    parameters={"minimum_confidence": 0.3},
                ),
            ),
            OriginComponent(
                connection_id=segmenter,
                component=InferenceComponent(
                    role=ComponentRole.SEGMENTER,
                    task=Task.SEGMENT,
                    prompt=ModelCapability.BOX_SUGGEST,
                    parameters={"minimum_confidence": 0.0},
                    **stage,
                ),
            ),
        ),
        **stage,
    )

    assert (
        str(
            proposal_id(
                origin,
                label_class="car",
                confidence=0.8,
                geometry=BboxGeometry(x=1, y=2, width=3, height=4),
                task=Task.SEGMENT,
            )
        )
        == "fa1af402-339e-5d9d-864f-358348e48844"
    )


def test_the_segmenter_shorthand_records_the_origin_it_always_has(world: SegmentWorld) -> None:
    proposed = world.propose(minimum_confidence=0.5, segmenter_minimum_confidence=0.25)

    fixture = world.fixture
    expected = ProposalOrigin(
        job_id=fixture.job_id,
        asset_id=fixture.assets[0],
        content_hash=proposed.origin.content_hash,
        schema_version=proposed.origin.schema_version,
        connection_id=world.segmenter.id,
        model_id=world.segmenter.model_id,
        model_revision=world.segmenter.model_revision,
        model_ref=Segmenter.model_ref,
        prompt=ModelCapability.BOX_SUGGEST,
        task=Task.SEGMENT,
        runtime=world.segmenter.recorded_runtime,
        components=(
            component(
                world.detector,
                ComponentRole.DETECTOR,
                Task.DETECT,
                ModelCapability.TEXT_DETECT,
                0.5,
            ),
            component(
                world.segmenter,
                ComponentRole.SEGMENTER,
                Task.SEGMENT,
                ModelCapability.BOX_SUGGEST,
                0.25,
            ),
        ),
    )
    assert proposed.origin.model_dump(mode="json") == expected.model_dump(mode="json")
    assert proposed.proposals
    for one in proposed.proposals:
        assert one.id == proposal_id(
            expected,
            label_class=one.label_class,
            confidence=one.confidence,
            geometry=one.geometry,
            task=one.task,
        )


def test_the_pose_shorthand_records_the_origin_it_always_has(pose_world: PoseWorld) -> None:
    proposed = pose_world.propose(minimum_confidence=0.5)

    origin = proposed.origin
    expected = ProposalOrigin(
        job_id=pose_world.fixture.job_id,
        asset_id=pose_world.fixture.assets[0],
        content_hash=origin.content_hash,
        schema_version=origin.schema_version,
        connection_id=pose_world.estimator.id,
        model_id=pose_world.estimator.model_id,
        model_revision=pose_world.estimator.model_revision,
        model_ref=origin.model_ref,
        prompt=ModelCapability.BOX_SUGGEST,
        task=Task.POSE,
        runtime=pose_world.estimator.recorded_runtime,
        components=(
            component(
                pose_world.detector,
                ComponentRole.DETECTOR,
                Task.DETECT,
                ModelCapability.CLASS_LIST,
                0.5,
            ),
            component(
                pose_world.estimator,
                ComponentRole.POSE_ESTIMATOR,
                Task.POSE,
                ModelCapability.BOX_SUGGEST,
                0.0,
            ),
        ),
    )
    assert origin.model_dump(mode="json") == expected.model_dump(mode="json")
    assert proposed.proposals
    assert all(
        one.id
        == proposal_id(
            expected,
            label_class=one.label_class,
            confidence=one.confidence,
            geometry=one.geometry,
            task=one.task,
        )
        for one in proposed.proposals
    )


# --- a written-out pipeline runs the same runner ------------------------------------------


def test_a_written_out_pipeline_proposes_exactly_what_the_shorthand_does(
    world: SegmentWorld,
) -> None:
    assert through(world, stages(world)) == world.propose()


def test_a_written_out_pose_pipeline_proposes_exactly_what_the_shorthand_does(
    pose_world: PoseWorld,
) -> None:
    spec = PipelineSpec.detector_and_pose(pose_world.detector.id, pose_world.estimator.id)
    written = propose_with_pipeline(
        pose_world.fixture.workspace,
        job_id=pose_world.fixture.job_id,
        asset_id=pose_world.fixture.assets[0],
        pipeline=spec,
        pool=pose_world.pool,  # type: ignore[arg-type]
    )

    assert written == pose_world.propose()


def test_the_same_specification_proposes_the_same_ids_every_time(world: SegmentWorld) -> None:
    first, again = through(world, stages(world)), through(world, stages(world))

    assert first == again
    assert (
        PipelineSpec.read(stages(world)).pipeline_id
        == PipelineSpec.detector_and_segmenter(world.detector.id, world.segmenter.id).pipeline_id
    )


def test_stage_floors_are_the_floors_the_shorthand_takes_as_arguments(world: SegmentWorld) -> None:
    pipeline = stages(world, parameters={"minimum_confidence": 0.25})
    pipeline["stages"][0]["parameters"] = {"minimum_confidence": 0.7}

    assert through(world, pipeline) == world.propose(
        minimum_confidence=0.7, segmenter_minimum_confidence=0.25
    )
    assert through(world, stages(world), minimum_confidence=0.7) == world.propose(
        minimum_confidence=0.7
    )


def test_a_pinned_revision_the_connection_still_runs_is_accepted(world: SegmentWorld) -> None:
    pinned = stages(world, model_revision=world.segmenter.model_revision)

    assert through(world, pinned).proposals == world.propose().proposals


def test_the_validated_pipeline_names_each_stage_and_what_it_writes(world: SegmentWorld) -> None:
    spec = PipelineSpec.read(stages(world))
    validated = validate_pipeline(world.fixture.workspace, spec, pool=world.pool)  # type: ignore[arg-type]

    assert validated.pipeline_id == spec.pipeline_id
    assert [one.id for one in validated.connections] == [world.detector.id, world.segmenter.id]
    assert validated.author is ComponentRole.SEGMENTER
    assert validated.composite.prompt is ModelCapability.TEXT_DETECT
    assert validated.composite.produces == frozenset({GeometryType.POLYGON})
    assert world.pool.built == 0


# --- refused before any runner is built ---------------------------------------------------


def _refused(world: SegmentWorld, pipeline: Any, error: type[Exception], **overrides: Any) -> None:
    with pytest.raises(error):
        through(world, pipeline, **overrides)
    assert world.pool.built == 0
    assert world.pool.detector_asked == []
    assert world.pool.segmenter_asked == []


def _rewired(world: SegmentWorld, **first: Any) -> dict[str, Any]:
    pipeline = stages(world)
    pipeline["stages"][0].update(first)
    return pipeline


@pytest.mark.parametrize(
    ("change", "error"),
    [
        pytest.param({"input": "segmenter"}, InvalidPipeline, id="cycle"),
        pytest.param({"input": "nowhere"}, InvalidPipeline, id="unknown-input"),
        pytest.param({"role": "segmenter"}, InvalidPipeline, id="duplicate-role"),
        pytest.param({"id": "segmenter"}, InvalidPipeline, id="duplicate-id"),
        pytest.param(
            {"parameters": {"prompt_text": "car"}}, InvalidPipeline, id="prompt-parameter"
        ),
        pytest.param({"parameters": {"api_key": "x"}}, InvalidPipeline, id="secret-parameter"),
        pytest.param(
            {"parameters": {"tile_size": 4}}, PipelineStageUnsupported, id="unknown-parameter"
        ),
    ],
)
def test_a_malformed_specification_is_refused_before_any_runner(
    world: SegmentWorld, change: dict[str, Any], error: type[Exception]
) -> None:
    _refused(world, _rewired(world, **change), error)


def test_a_port_mismatch_is_refused_before_any_runner(world: SegmentWorld) -> None:
    lone_segmenter = {"stages": stages(world, input="image")["stages"][1:]}

    with pytest.raises(InvalidPipeline, match="reads boxes, but 'image' gives image"):
        through(world, lone_segmenter)
    assert world.pool.built == 0


def test_a_lone_detector_is_refused_before_any_runner(world: SegmentWorld) -> None:
    _refused(world, {"stages": stages(world)["stages"][:1]}, PipelineStageUnsupported)


def test_one_connection_for_two_stages_is_refused_before_any_runner(world: SegmentWorld) -> None:
    _refused(world, stages(world, connection_id=str(world.detector.id)), PipelineConnectionReused)


def test_a_pin_the_connection_no_longer_runs_is_refused_before_any_runner(
    world: SegmentWorld,
) -> None:
    _refused(world, stages(world, model_revision="s0"), PipelineRevisionMismatch)


def test_an_unknown_connection_is_refused_before_any_runner(world: SegmentWorld) -> None:
    _refused(world, stages(world, connection_id=str(uuid4())), InferenceConnectionNotFound)


def test_a_stage_whose_model_cannot_play_its_role_is_refused_before_any_runner(
    tmp_path: Path,
) -> None:
    made = SegmentWorld(tmp_path, segmenter_family=POINTS_ONLY)
    try:
        _refused(made, stages(made), UnsupportedPrompt)
    finally:
        made.fixture.close()


def test_a_task_the_pipeline_does_not_answer_is_refused_before_any_runner(
    world: SegmentWorld,
) -> None:
    _refused(world, stages(world), UnsupportedTask, task=Task.DETECT)


def test_a_request_naming_another_first_connection_is_refused(world: SegmentWorld) -> None:
    _refused(world, stages(world), InvalidPipeline, connection_id=world.segmenter.id)


def test_a_request_floor_disagreeing_with_the_detector_stage_is_refused(
    world: SegmentWorld,
) -> None:
    pipeline = _rewired(world, parameters={"minimum_confidence": 0.7})

    _refused(world, pipeline, InvalidPipeline, minimum_confidence=0.5)
    assert through(world, pipeline, minimum_confidence=0.7) == world.propose(minimum_confidence=0.7)


@pytest.mark.parametrize(
    ("floors", "error"),
    [
        ({"plane": 0.5}, LabelClassNotInSchema),
        ({"post": 0.5}, InvalidConfidenceFloor),
        ({"car": -0.1}, InvalidConfidenceFloor),
    ],
)
def test_a_class_floor_that_cannot_mean_what_it_says_is_refused_before_any_runner(
    world: SegmentWorld, floors: dict[str, float], error: type[Exception]
) -> None:
    _refused(world, stages(world), error, class_minimum_confidence=floors)


# --- per-class floors ----------------------------------------------------------------


def test_a_class_floor_cuts_the_detectors_boxes_and_the_origin_records_it(
    world: SegmentWorld,
) -> None:
    pipeline = _rewired(world, parameters={"minimum_confidence": 0.5})
    floors = {"car": 0.8000001, "lane": 0.6}

    proposed = through(world, pipeline, class_minimum_confidence=floors)

    assert [one.label_class for one in proposed.proposals] == ["lane"]
    assert [one.minimum_confidence for one in world.pool.detector_asked] == [0.5]
    assert proposed.origin.class_minimum_confidence == floors
    assert proposed.origin.minimum_confidence is None
    assert proposed.origin.run_floor == 0.5
    assert proposed == world.propose(minimum_confidence=0.5, class_minimum_confidence=floors)


def test_an_accepted_pipeline_label_records_its_class_floor_else_the_detectors(
    world: SegmentWorld,
) -> None:
    proposed = through(
        world, stages(world), minimum_confidence=0.5, class_minimum_confidence={"car": 0.7}
    )
    ProposalService(world.fixture.workspace).accept(
        world.fixture.job_id, proposed.origin, proposed.proposals
    )

    stored = world.fixture.annotations_on(world.fixture.assets[0])
    assert {
        one.label_class: None if one.inference is None else one.inference.minimum_confidence
        for one in stored
    } == {"car": 0.7, "lane": 0.5}


def test_a_pose_pipeline_takes_class_floors_on_its_detector(pose_world: PoseWorld) -> None:
    proposed = pose_world.propose(minimum_confidence=0.5, class_minimum_confidence={"person": 0.9})

    assert [one.confidence for one in proposed.proposals] == [0.9]
    assert proposed.origin.class_minimum_confidence == {"person": 0.9}
    assert proposed.origin.floor_of("person") == 0.9


def test_a_pose_floor_for_a_class_the_run_does_not_write_is_refused_before_any_runner(
    pose_world: PoseWorld,
) -> None:
    with pytest.raises(InvalidConfidenceFloor, match="'post'"):
        pose_world.propose(class_minimum_confidence={"post": 0.5})
    assert pose_world.pool.built == 0


def test_validation_alone_builds_nothing_and_refuses_the_same(world: SegmentWorld) -> None:
    with pytest.raises(PipelineRevisionMismatch):
        validate_pipeline(
            world.fixture.workspace,
            PipelineSpec.read(stages(world, model_revision="s0")),
            pool=world.pool,  # type: ignore[arg-type]
        )
    assert world.pool.built == 0


def test_a_pipeline_beside_a_second_connection_is_refused() -> None:
    require_one_composition(None, uuid4(), None)
    require_one_composition({"stages": []}, None, None)
    with pytest.raises(InvalidPipeline):
        require_one_composition({"stages": []}, uuid4(), None)
    with pytest.raises(InvalidPipeline):
        require_one_composition({"stages": []}, None, "pose")


def test_the_specification_round_trips_through_json(world: SegmentWorld) -> None:
    spec = PipelineSpec.read(stages(world, parameters={"minimum_confidence": 0.25}))

    assert PipelineSpec.read(json.loads(spec.model_dump_json())) == spec
