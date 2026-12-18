"""A pipeline specification: parsed, its graph judged, and its id derived from its content."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from visionset.kernel import (
    InvalidPipeline,
    PipelineConnectionReused,
    PipelineStageUnsupported,
)
from visionset.kernel.domain import PipelineSpec, require_runnable_pipeline

DETECTOR, SEGMENTER, POSE = UUID(int=1), UUID(int=2), UUID(int=3)


def detector(**fields: Any) -> dict[str, Any]:
    return {"id": "detector", "role": "detector", "connection_id": str(DETECTOR), **fields}


def segmenter(**fields: Any) -> dict[str, Any]:
    return {
        "id": "segmenter",
        "role": "segmenter",
        "connection_id": str(SEGMENTER),
        "input": "detector",
        **fields,
    }


def pose(**fields: Any) -> dict[str, Any]:
    return {
        "id": "pose",
        "role": "pose_estimator",
        "connection_id": str(POSE),
        "input": "detector",
        **fields,
    }


def judged(*stages: dict[str, Any]) -> PipelineSpec:
    spec = PipelineSpec.read({"stages": list(stages)})
    require_runnable_pipeline(spec)
    return spec


def test_both_built_in_pipelines_are_runnable_specifications() -> None:
    require_runnable_pipeline(PipelineSpec.detector_and_segmenter(DETECTOR, SEGMENTER))
    require_runnable_pipeline(PipelineSpec.detector_and_pose(DETECTOR, POSE))


def test_a_written_out_pipeline_is_its_built_in_form() -> None:
    assert judged(detector(), segmenter()) == PipelineSpec.detector_and_segmenter(
        DETECTOR, SEGMENTER
    )
    assert judged(detector(), pose()) == PipelineSpec.detector_and_pose(DETECTOR, POSE)


def test_the_built_in_ids_are_pinned() -> None:
    # The canonical form is a public contract: a change here changes every pipeline id.
    assert (
        PipelineSpec.detector_and_segmenter(DETECTOR, SEGMENTER).pipeline_id
        == "d5c551c16311e012af81160af67b84281bdefbe5e5d0772f97f9deb3a7fbf158"
    )
    assert (
        PipelineSpec.detector_and_pose(DETECTOR, SEGMENTER).pipeline_id
        == "18e05c40299a0da1543ceff5c43d605b84b6cbe51bbcff2f3b7a11af2d42be23"
    )


def test_equal_content_is_an_equal_id_however_it_is_spelled() -> None:
    plain = judged(detector(parameters={"minimum_confidence": 1}), segmenter())
    spelled = PipelineSpec.read(
        {
            "stages": [
                {
                    "parameters": {"minimum_confidence": 1.0},
                    "connection_id": str(DETECTOR).upper(),
                    "input": "image",
                    "model_revision": None,
                    "role": "detector",
                    "id": "detector",
                },
                segmenter(parameters={}),
            ]
        }
    )

    assert spelled.pipeline_id == plain.pipeline_id


@pytest.mark.parametrize(
    "changed",
    [
        {"model_revision": "d2"},
        {"parameters": {"minimum_confidence": 0.5}},
        {"connection_id": str(UUID(int=9))},
        {"id": "finder"},
    ],
)
def test_any_change_to_a_stage_is_another_pipeline(changed: dict[str, Any]) -> None:
    base = judged(detector(), segmenter())
    other = PipelineSpec.read(
        {"stages": [detector(**changed), segmenter(input=changed.get("id", "detector"))]}
    )

    assert other.pipeline_id != base.pipeline_id


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        {"stages": []},
        {"stages": [detector(role="tracker"), segmenter()]},
        {"stages": [detector(id="Detector!"), segmenter()]},
        {"stages": [detector(colour="red"), segmenter()]},
        {"stages": [detector(connection_id="not-a-uuid"), segmenter()]},
        {"stages": [detector(), segmenter()], "name": "mine"},
        {"stages": [detector(id=f"s{n}") for n in range(9)]},
    ],
)
def test_what_does_not_parse_is_an_invalid_pipeline(raw: Any) -> None:
    with pytest.raises(InvalidPipeline):
        PipelineSpec.read(raw)


@pytest.mark.parametrize(
    ("stages", "reason"),
    [
        pytest.param([detector(input="segmenter"), segmenter()], "not one chain", id="cycle"),
        pytest.param(
            [detector(), segmenter(input="segmenter")], "its own output", id="reads-itself"
        ),
        pytest.param([detector(), segmenter(input="finder")], "no stage", id="unknown-input"),
        pytest.param([detector(), segmenter(id="detector")], "share an id", id="duplicate-id"),
        pytest.param(
            [detector(id="image"), segmenter(input="image")], "cannot be a stage", id="image-id"
        ),
        pytest.param([segmenter(), detector()], "run in the order", id="listed-out-of-order"),
        pytest.param([detector(), segmenter(), pose()], "all read", id="fork"),
        pytest.param([detector(), segmenter(input="image")], "all read", id="two-read-the-image"),
        pytest.param(
            [detector(), segmenter(), detector(id="again", input="segmenter")],
            "role appears twice",
            id="duplicate-role",
        ),
        pytest.param(
            [segmenter(input="image")], "reads boxes, but 'image' gives image", id="port-image"
        ),
        pytest.param(
            [detector(), segmenter(), pose(input="segmenter")],
            "reads boxes, but 'segmenter' gives masks",
            id="port-masks",
        ),
        pytest.param(
            [pose(input="image")], "reads boxes, but 'image' gives image", id="pose-port-image"
        ),
    ],
)
def test_a_malformed_graph_is_refused_for_its_own_reason(
    stages: list[dict[str, Any]], reason: str
) -> None:
    with pytest.raises(InvalidPipeline, match=reason):
        judged(*stages)


@pytest.mark.parametrize(
    "parameters",
    [
        {"prompt": "car"},
        {"text_prompt": "car"},
        {"phrase": "car"},
        {"api_key": "abc"},
        {"secret": "abc"},
        {"access_token": "abc"},
        {"password": "abc"},
        {"minimum_confidence": 1.5},
        {"minimum_confidence": -0.1},
        {"minimum_confidence": "high"},
        {"minimum_confidence": True},
        {"minimum_confidence": float("nan")},
        {"minimum_confidence": 10**400},
    ],
)
def test_a_parameter_that_is_not_a_replayable_value_is_refused(
    parameters: dict[str, Any],
) -> None:
    with pytest.raises(InvalidPipeline):
        judged(detector(parameters=parameters), segmenter())


def test_a_parameter_the_runner_does_not_read_is_unsupported() -> None:
    with pytest.raises(PipelineStageUnsupported, match="no parameters"):
        judged(detector(), pose(parameters={"minimum_confidence": 0.2}))
    with pytest.raises(PipelineStageUnsupported, match="iou"):
        judged(detector(parameters={"iou": 0.5}), segmenter())


def test_a_lone_detector_is_a_composition_this_build_does_not_run() -> None:
    with pytest.raises(PipelineStageUnsupported):
        judged(detector())


def test_one_connection_running_two_stages_is_refused() -> None:
    with pytest.raises(PipelineConnectionReused):
        judged(detector(), segmenter(connection_id=str(DETECTOR)))
