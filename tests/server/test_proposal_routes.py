"""Task-aware plans and single-image proposals over REST, against the multi-task stand-in."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.inference._scripted_pose import (
    install_pose_pool,
    person_class,
    reordered_person,
)
from tests.server._api import api_client
from tests.server._flow import asset_ids, batch_from_ingest, open_job, project_with_schema
from tests.server._jobs import InlineDispatcher

from visionset.inference import (
    DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE,
    DEFAULT_MINIMUM_CONFIDENCE,
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    STUB_TEXT_REVISION,
    PreLabelOutcome,
)
from visionset.jobs import prelabel as prelabel_handler
from visionset.kernel.domain import LabelPolicy, ModelCapability, ProposalOrigin, Task
from visionset.server.proposal_models import ProposalOriginBody

#: How the stand-in's box was made, as every surface reports it once accepted. The
#: stand-in's download records no driver, so the runtime is honestly unknown.
INFERENCE = {
    "model_id": STUB_MODEL_ID,
    "model_revision": STUB_MULTI_REVISION,
    "task": "detect",
    "prompt": "class_list",
    "runtime": None,
    "minimum_confidence": DEFAULT_MINIMUM_CONFIDENCE,
    "components": [],
}

CLASSES = [
    {"name": "car", "geometries": ["bbox"]},
    {"name": "weather", "geometries": ["classification_tag"]},
]


@dataclass(frozen=True)
class World:
    client: TestClient
    batch_id: str
    job_id: str
    asset_id: str
    connection_id: str
    runner: InlineDispatcher


@pytest.fixture()
def world(tmp_path: Path) -> Iterator[World]:
    runner = InlineDispatcher()
    with api_client(tmp_path / "ws", dispatcher=runner) as client:
        connection = client.post(
            "/inference/connections",
            json={
                "name": "multi",
                "connection_type": "local",
                "model_id": STUB_MODEL_ID,
                "model_revision": STUB_MULTI_REVISION,
                "device": "cpu",
                "precision": "fp32",
            },
        ).json()
        assert client.post(f"/inference/connections/{connection['id']}/download").status_code == 202
        runner.wait()
        batch_id, job_id = open_job(client, runner, tmp_path, images=2, classes=CLASSES)
        asset_id = asset_ids(client, batch_id)[0]
        yield World(client, batch_id, job_id, asset_id, connection["id"], runner)


def _stored(world: World) -> list[object]:
    items: list[object] = world.client.get(
        f"/jobs/{world.job_id}/assets/{world.asset_id}/annotations"
    ).json()["items"]
    return items


def _plan(world: World, **query: str) -> object:
    return world.client.get(
        f"/batches/{world.batch_id}/pre-label",
        params={"connection_id": world.connection_id, **query},
    )


def test_the_plan_names_the_task_prompt_and_shapes_it_will_ask_under(world: World) -> None:
    detect = _plan(world).json()  # type: ignore[attr-defined]
    classify = _plan(world, task="classify").json()  # type: ignore[attr-defined]

    assert (detect["prompt"], detect["tasks"], detect["asked_classes"]) == (
        "class_list",
        ["detect"],
        ["car"],
    )
    assert classify["prompt"] == "unprompted"
    assert classify["class_geometries"] == [
        {"name": "weather", "geometries": ["classification_tag"]}
    ]


@pytest.mark.parametrize("task", ["pose", "nonsense"])
def test_a_task_the_model_does_not_answer_is_422_before_anything_runs(
    world: World, task: str
) -> None:
    response = _plan(world, task=task)
    assert response.status_code == 422  # type: ignore[attr-defined]
    assert response.json()["code"] == "UNSUPPORTED_TASK"  # type: ignore[attr-defined]


def test_propose_then_accept_then_accept_again(world: World) -> None:
    proposals_url = f"/jobs/{world.job_id}/assets/{world.asset_id}/proposals"
    proposed = world.client.post(proposals_url, json={"connection_id": world.connection_id})
    assert proposed.status_code == 200, proposed.text
    body = proposed.json()
    assert [(one["label_class"], one["geometry"]["type"]) for one in body["proposals"]] == [
        ("car", "bbox")
    ]
    assert _stored(world) == []

    selected = body["proposals"]
    accept = {"origin": body["origin"], "proposals": selected}
    first = world.client.post(f"{proposals_url}/accept", json=accept)
    again = world.client.post(f"{proposals_url}/accept", json=accept)

    assert first.status_code == 200, first.text
    (written,) = first.json()["written"]
    assert (written["id"], written["provenance"]) == (selected[0]["id"], "model")
    assert (selected[0]["task"], written["inference"]) == ("detect", INFERENCE)
    assert _stored(world) == [written]
    assert again.json() == {"written": [], "already_accepted": 1}


def test_an_edited_proposal_is_422_and_writes_nothing(world: World) -> None:
    proposals_url = f"/jobs/{world.job_id}/assets/{world.asset_id}/proposals"
    body = world.client.post(proposals_url, json={"connection_id": world.connection_id}).json()
    (one,) = body["proposals"]
    edited = {**one, "confidence": 0.5}

    refused = world.client.post(
        f"{proposals_url}/accept", json={"origin": body["origin"], "proposals": [edited]}
    )

    assert refused.status_code == 422
    assert refused.json()["code"] == "PROPOSAL_MISMATCH"
    assert _stored(world) == []


def _proposed(world: World) -> dict[str, object]:
    body: dict[str, object] = world.client.post(
        f"/jobs/{world.job_id}/assets/{world.asset_id}/proposals",
        json={"connection_id": world.connection_id},
    ).json()
    return body


def test_a_malformed_proposal_geometry_is_422_not_500(world: World) -> None:
    body = _proposed(world)
    (one,) = body["proposals"]  # type: ignore[misc]
    flat = {**one, "geometry": {**one["geometry"], "width": 0}}

    refused = world.client.post(
        f"/jobs/{world.job_id}/assets/{world.asset_id}/proposals/accept",
        json={"origin": body["origin"], "proposals": [flat]},
    )

    assert refused.status_code == 422
    assert refused.json()["code"] == "VALIDATION_ERROR"


def test_proposals_sent_to_another_asset_s_route_are_refused(world: World) -> None:
    body = _proposed(world)
    other = asset_ids(world.client, world.batch_id)[1]

    refused = world.client.post(
        f"/jobs/{world.job_id}/assets/{other}/proposals/accept",
        json={"origin": body["origin"], "proposals": body["proposals"]},
    )

    assert refused.status_code == 422
    assert refused.json()["code"] == "PROPOSAL_MISMATCH"
    assert _stored(world) == []


def test_an_origin_survives_the_round_trip_through_its_body() -> None:
    origin = ProposalOrigin(
        job_id=uuid4(),
        asset_id=uuid4(),
        content_hash="deadbeef",
        schema_version=2,
        connection_id=uuid4(),
        model_id="acme/detector",
        model_revision="abc123",
        model_ref="acme/detector@abc123",
        prompt=ModelCapability.TEXT_DETECT,
        task=Task.SEGMENT,
        runtime="grounding-dino",
    )
    assert ProposalOriginBody.of(origin).to_domain() == origin


def _tag_job(world: World, tmp_path: Path) -> tuple[str, str]:
    """A job over one image whose only class is the tag the stand-in answers with."""
    project_id = project_with_schema(
        world.client, "tags", classes=[{"name": "car", "geometries": ["classification_tag"]}]
    )
    batch_id = batch_from_ingest(
        world.client, world.runner, tmp_path / "tags", project_id, images=1
    )
    world.client.post(f"/batches/{batch_id}/approve")
    world.client.post(f"/batches/{batch_id}/start")
    job_id: str = world.client.get(f"/batches/{batch_id}/jobs").json()["items"][0]["id"]
    world.client.post(f"/jobs/{job_id}/start")
    return job_id, asset_ids(world.client, batch_id)[0]


def test_single_label_is_422_unsupported_task_unless_the_run_only_classifies(
    world: World, tmp_path: Path
) -> None:
    refused = world.client.post(
        f"/jobs/{world.job_id}/assets/{world.asset_id}/proposals",
        json={"connection_id": world.connection_id, "label_policy": "single_label"},
    )
    job_id, asset_id = _tag_job(world, tmp_path)
    proposals_url = f"/jobs/{job_id}/assets/{asset_id}/proposals"
    tagged = world.client.post(
        proposals_url,
        json={
            "connection_id": world.connection_id,
            "task": "classify",
            "label_policy": "single_label",
        },
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED_TASK")
    assert tagged.status_code == 200, tagged.text
    body = tagged.json()
    assert [one["label_class"] for one in body["proposals"]] == ["car"]
    assert body["regions_already_tagged"] == 0

    accepted = world.client.post(
        f"{proposals_url}/accept", json={"origin": body["origin"], "proposals": body["proposals"]}
    )
    assert accepted.status_code == 200, accepted.text
    again = world.client.post(
        proposals_url, json={"connection_id": world.connection_id, "task": "classify"}
    ).json()
    assert (again["proposals"], again["regions_already_tagged"]) == ([], 1)


def test_a_classify_launch_without_a_floor_queues_the_classify_floor_and_its_policy(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}

    def fake_pre_label(workspace: object, **kwargs: Any) -> PreLabelOutcome:
        captured.update(kwargs)
        return PreLabelOutcome(assets_considered=0, assets_labeled=0, annotations_written=0)

    monkeypatch.setattr(prelabel_handler, "pre_label", fake_pre_label)
    refused = world.client.post(
        f"/jobs/{world.job_id}/pre-label",
        json={"connection_id": world.connection_id, "label_policy": "single_label"},
    )
    launched = world.client.post(
        f"/jobs/{world.job_id}/pre-label",
        json={
            "connection_id": world.connection_id,
            "task": "classify",
            "label_policy": "single_label",
        },
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED_TASK")
    assert launched.status_code == 202, launched.text
    world.runner.wait()
    assert captured["minimum_confidence"] == DEFAULT_CLASSIFY_MINIMUM_CONFIDENCE
    assert captured["label_policy"] is LabelPolicy.SINGLE_LABEL


# --- a detector's boxes prompting a segmenter ------------------------------------


def _stand_in(client: TestClient, runner: InlineDispatcher, name: str, revision: str) -> str:
    made = client.post(
        "/inference/connections",
        json={
            "name": name,
            "connection_type": "local",
            "model_id": STUB_MODEL_ID,
            "model_revision": revision,
            "device": "cpu",
            "precision": "fp32",
        },
    ).json()
    assert client.post(f"/inference/connections/{made['id']}/download").status_code == 202
    runner.wait()
    return str(made["id"])


@dataclass(frozen=True)
class Pipeline:
    client: TestClient
    proposals_url: str
    detector: str
    segmenter: str
    multi: str


@pytest.fixture()
def pipeline(tmp_path: Path) -> Iterator[Pipeline]:
    runner = InlineDispatcher()
    with api_client(tmp_path / "ws", dispatcher=runner) as client:
        detector = _stand_in(client, runner, "words", STUB_TEXT_REVISION)
        segmenter = _stand_in(client, runner, "outlines", "stub")
        multi = _stand_in(client, runner, "multi", STUB_MULTI_REVISION)
        batch_id, job_id = open_job(
            client,
            runner,
            tmp_path,
            images=1,
            classes=[
                {"name": "lane", "geometries": ["polygon"]},
                {"name": "car", "geometries": ["bbox"]},
            ],
        )
        asset_id = asset_ids(client, batch_id)[0]
        yield Pipeline(
            client, f"/jobs/{job_id}/assets/{asset_id}/proposals", detector, segmenter, multi
        )


def test_a_detector_and_a_segmenter_propose_one_outline_per_detection(pipeline: Pipeline) -> None:
    response = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": pipeline.detector, "segmenter_connection_id": pipeline.segmenter},
    )
    assert response.status_code == 200, response.text
    body = response.json()

    (proposal,) = body["proposals"]
    assert (proposal["label_class"], proposal["geometry"]["type"], proposal["task"]) == (
        "lane",
        "polygon",
        "segment",
    )
    assert (proposal["confidence"], proposal["mask_confidence"]) == (0.99, 0.99)
    assert body["instances_unsegmented"] == 0
    assert body["plan"]["asked_classes"] == ["lane"]
    origin = body["origin"]
    assert (origin["connection_id"], origin["prompt"], origin["task"]) == (
        pipeline.segmenter,
        "box_suggest",
        "segment",
    )
    assert [
        (one["connection_id"], one["component"]["role"], one["component"]["prompt"])
        for one in origin["components"]
    ] == [
        (pipeline.detector, "detector", "text_detect"),
        (pipeline.segmenter, "segmenter", "box_suggest"),
    ]

    accepted = pipeline.client.post(
        f"{pipeline.proposals_url}/accept",
        json={"origin": origin, "proposals": body["proposals"], "intent": "reviewed"},
    )
    assert accepted.status_code == 200, accepted.text
    (written,) = accepted.json()["written"]
    assert written["id"] == proposal["id"]
    assert [one["role"] for one in written["inference"]["components"]] == ["detector", "segmenter"]


def test_one_model_without_a_segmenter_answers_no_mask_confidence(pipeline: Pipeline) -> None:
    body = pipeline.client.post(
        pipeline.proposals_url, json={"connection_id": pipeline.multi}
    ).json()

    assert body["proposals"] and all(one["mask_confidence"] is None for one in body["proposals"])
    assert body["origin"]["components"] == []
    assert body["instances_unsegmented"] == 0


@pytest.mark.parametrize(
    ("detector", "segmenter", "code"),
    [
        ("detector", "detector", "PIPELINE_CONNECTION_REUSED"),
        ("segmenter", "segmenter_as_detector", "UNSUPPORTED_PROMPT"),
        ("detector", "multi", "UNSUPPORTED_PROMPT"),
    ],
)
def test_a_pairing_that_cannot_run_is_refused_with_its_code(
    pipeline: Pipeline, detector: str, segmenter: str, code: str
) -> None:
    named = {
        "detector": pipeline.detector,
        "segmenter": pipeline.segmenter,
        "segmenter_as_detector": pipeline.detector,
        "multi": pipeline.multi,
    }
    response = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": named[detector], "segmenter_connection_id": named[segmenter]},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code


def test_a_phrase_asks_for_a_class_and_the_proposal_keeps_the_phrase(pipeline: Pipeline) -> None:
    response = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": pipeline.detector, "phrases": {"automobile": "car"}},
    )
    assert response.status_code == 200, response.text
    proposed = response.json()
    assert [(one["label_class"], one["label"]) for one in proposed["proposals"]] == [
        ("car", "automobile")
    ]
    assert proposed["origin"]["phrases"] == {"automobile": "car"}


@pytest.mark.parametrize(
    "phrases",
    [None, {"sedan": "car"}, {}],
    ids=["dropped", "another-map", "empty"],
)
def test_an_origin_whose_phrases_were_changed_is_a_mismatch(
    pipeline: Pipeline, phrases: dict[str, str] | None
) -> None:
    proposed = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": pipeline.detector, "phrases": {"automobile": "car"}},
    ).json()
    response = pipeline.client.post(
        f"{pipeline.proposals_url}/accept",
        json={
            "origin": {**proposed["origin"], "phrases": phrases},
            "proposals": proposed["proposals"],
        },
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "PROPOSAL_MISMATCH"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"phrases": {"bicycle": "bike"}}, "LABEL_CLASS_NOT_IN_SCHEMA"),
        ({"phrases": {"Car": "lane"}}, "GEOMETRY_NOT_PRODUCED"),
        ({"phrases": {" ": "car"}}, "UNSUPPORTED_PROMPT"),
        ({"phrases": {"car": "car"}, "segmenter_connection_id": "segmenter"}, "UNSUPPORTED_PROMPT"),
        ({"prompt": "visual_prompt"}, "UNSUPPORTED_PROMPT"),
    ],
    ids=["unknown-class", "class-not-asked", "blank", "beside-a-second-stage", "visual-prompt"],
)
def test_a_prompt_the_run_cannot_ask_is_refused_with_its_code(
    pipeline: Pipeline, body: dict[str, object], code: str
) -> None:
    if body.get("segmenter_connection_id") == "segmenter":
        body = {**body, "segmenter_connection_id": pipeline.segmenter}
    response = pipeline.client.post(
        pipeline.proposals_url, json={"connection_id": pipeline.detector, **body}
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code


# --- a detector's boxes prompting a pose model ------------------------------------


@pytest.mark.parametrize(
    ("second", "code"),
    [
        ({"pose_connection_id": "segmenter"}, "UNSUPPORTED_PROMPT"),
        ({"pose_connection_id": "detector"}, "PIPELINE_CONNECTION_REUSED"),
        (
            {"pose_connection_id": "multi", "segmenter_connection_id": "segmenter"},
            "UNSUPPORTED_TASK",
        ),
    ],
    ids=["not-a-pose-model", "same-connection", "both-second-stages"],
)
def test_a_pose_pairing_that_cannot_run_is_refused_with_its_code(
    pipeline: Pipeline, second: dict[str, str], code: str
) -> None:
    named = {
        "detector": pipeline.detector,
        "segmenter": pipeline.segmenter,
        "multi": pipeline.multi,
    }
    response = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": pipeline.detector, **{k: named[v] for k, v in second.items()}},
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code


@pytest.fixture()
def pose_world(tmp_path: Path) -> Iterator[Pipeline]:
    runner = InlineDispatcher()
    with api_client(tmp_path / "ws", dispatcher=runner) as client:
        detector = _stand_in(client, runner, "words", STUB_TEXT_REVISION)
        estimator = _stand_in(client, runner, "poses", "stub")
        batch_id, job_id = open_job(client, runner, tmp_path, images=1, classes=[person_class()])
        asset_id = asset_ids(client, batch_id)[0]
        yield Pipeline(
            client, f"/jobs/{job_id}/assets/{asset_id}/proposals", detector, estimator, estimator
        )


def test_a_detector_and_a_pose_model_propose_one_person_with_both_stages_recorded(
    pose_world: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_pose_pool(monkeypatch, pose_world.detector)

    response = pose_world.client.post(
        pose_world.proposals_url,
        json={"connection_id": pose_world.detector, "pose_connection_id": pose_world.segmenter},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    (proposal,) = body["proposals"]
    assert (proposal["label_class"], proposal["geometry"]["type"], proposal["task"]) == (
        "person",
        "keypoints",
        "pose",
    )
    assert [one["component"]["role"] for one in body["origin"]["components"]] == [
        "detector",
        "pose_estimator",
    ]


def test_a_skeleton_the_model_does_not_share_is_refused_before_either_model_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = InlineDispatcher()
    with api_client(tmp_path / "ws", dispatcher=runner) as client:
        detector = _stand_in(client, runner, "words", STUB_TEXT_REVISION)
        estimator = _stand_in(client, runner, "poses", "stub")
        batch_id, job_id = open_job(
            client, runner, tmp_path, images=1, classes=[reordered_person()]
        )
        asset_id = asset_ids(client, batch_id)[0]
        pool = install_pose_pool(monkeypatch, detector)

        response = client.post(
            f"/jobs/{job_id}/assets/{asset_id}/proposals",
            json={"connection_id": detector, "pose_connection_id": estimator},
        )

    assert response.status_code == 409, response.text
    assert response.json()["code"] == "KEYPOINT_SKELETON_MISMATCH"
    assert (pool.detector_asked, pool.estimator_asked) == ([], [])


@pytest.mark.parametrize(
    "update",
    [{"phrases": {}}, {"prompt": "class_list"}],
    ids=["empty-phrases", "phrases-without-text-detect"],
)
def test_an_origin_recording_phrases_wrongly_is_refused_for_that_reason(
    pipeline: Pipeline, update: dict[str, object]
) -> None:
    proposed = pipeline.client.post(
        pipeline.proposals_url,
        json={"connection_id": pipeline.detector, "phrases": {"automobile": "car"}},
    ).json()
    response = pipeline.client.post(
        f"{pipeline.proposals_url}/accept",
        json={
            "origin": {**proposed["origin"], **update},
            "proposals": proposed["proposals"],
        },
    )

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "PROPOSAL_MISMATCH"
    assert "is not one that was proposed" in response.json()["message"]
    assert "no known task" not in response.json()["message"]
