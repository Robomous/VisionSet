"""Proposals over MCP: ephemeral until accepted, and accepted all or none."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.inference._scripted_pose import install_pose_pool, person_class, reordered_person
from tests.mcp._flow import call, error, open_batch, payload

from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    STUB_TEXT_REVISION,
)

CLASSES: list[dict[str, Any]] = [
    {"name": "car", "geometries": ["bbox"]},
    {"name": "weather", "geometries": ["classification_tag"]},
]


def _multi_task_connection() -> str:
    created = payload(
        call(
            "create_inference_connection",
            name="multi",
            connection_type="local",
            model_id=STUB_MODEL_ID,
            model_revision=STUB_MULTI_REVISION,
            device="cpu",
            precision="fp32",
        )
    )
    payload(call("download_connection_weights", connection=created["id"]))
    return str(created["id"])


def _first_asset(batch_id: str) -> str:
    listed = payload(call("list_batch_assets", batch_id=batch_id))
    return str(listed["items"][0]["id"])


def _stored(job_id: str, asset_id: str) -> list[dict[str, Any]]:
    listed = payload(call("list_asset_annotations", job_id=job_id, asset_id=asset_id))
    items: list[dict[str, Any]] = listed["items"]
    return items


def test_a_proposal_is_written_nowhere_until_it_is_accepted_and_accepted_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=CLASSES)
    connection = _multi_task_connection()
    asset_id = _first_asset(batch_id)

    proposed = payload(
        call("propose_annotations", job_id=job_id, asset_id=asset_id, connection=connection)
    )
    assert proposed["plan"]["prompt"] == "class_list"
    assert [one["label_class"] for one in proposed["proposals"]] == ["car"]
    assert _stored(job_id, asset_id) == []

    accept = {"job_id": job_id, "origin": proposed["origin"], "proposals": proposed["proposals"]}
    first = payload(call("accept_proposals", **accept))
    again = payload(call("accept_proposals", **accept))

    (written,) = first["written"]
    assert (written["id"], written["provenance"]) == (proposed["proposals"][0]["id"], "model")
    assert written["inference"] == {
        "model_id": STUB_MODEL_ID,
        "model_revision": STUB_MULTI_REVISION,
        "task": "detect",
        "prompt": "class_list",
        "runtime": None,
        "minimum_confidence": DEFAULT_MINIMUM_CONFIDENCE,
        "components": [],
    }
    assert first["job_started"] is True
    assert again == {"written": [], "already_accepted": 1, "job_started": False}
    assert payload(call("get_job", job_id=job_id))["state"] == "in_progress"
    assert _stored(job_id, asset_id) == [written]


def test_an_unprompted_task_answers_the_whole_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=CLASSES)
    connection = _multi_task_connection()

    plan = payload(
        call("get_pre_label_plan", batch_id=batch_id, connection=connection, task="classify")
    )

    assert (plan["prompt"], plan["tasks"], plan["asked_classes"]) == (
        "unprompted",
        ["classify"],
        ["weather"],
    )


@pytest.mark.parametrize(
    ("argument", "code"),
    [
        ({"task": "pose"}, "UNSUPPORTED_TASK"),
        ({"prompt": "point_suggest"}, "UNSUPPORTED_PROMPT"),
        ({"label_policy": "single_label"}, "UNSUPPORTED_TASK"),
    ],
)
def test_a_question_the_model_does_not_answer_is_refused_by_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argument: dict[str, str], code: str
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=CLASSES)
    connection = _multi_task_connection()

    refused = error(
        call(
            "propose_annotations",
            job_id=job_id,
            asset_id=_first_asset(batch_id),
            connection=connection,
            **argument,
        )
    )

    assert refused["code"] == code


def test_an_edited_proposal_is_refused_and_nothing_is_stored(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=CLASSES)
    connection = _multi_task_connection()
    asset_id = _first_asset(batch_id)
    proposed = payload(
        call("propose_annotations", job_id=job_id, asset_id=asset_id, connection=connection)
    )
    (one,) = proposed["proposals"]

    refused = error(
        call(
            "accept_proposals",
            job_id=job_id,
            origin=proposed["origin"],
            proposals=[{**one, "confidence": 0.5}],
        )
    )

    assert refused["code"] == "PROPOSAL_MISMATCH"
    assert _stored(job_id, asset_id) == []


def test_a_single_label_tag_is_proposed_once_and_not_again_once_accepted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, classes=[{"name": "car", "geometries": ["classification_tag"]}]
    )
    connection = _multi_task_connection()
    asset_id = _first_asset(batch_id)
    ask = {
        "job_id": job_id,
        "asset_id": asset_id,
        "connection": connection,
        "task": "classify",
        "label_policy": "single_label",
    }

    proposed = payload(call("propose_annotations", **ask))
    payload(
        call(
            "accept_proposals",
            job_id=job_id,
            origin=proposed["origin"],
            proposals=proposed["proposals"],
        )
    )
    again = payload(call("propose_annotations", **ask))

    assert [one["label_class"] for one in proposed["proposals"]] == ["car"]
    assert (again["proposals"], again["regions_already_tagged"]) == ([], 1)


def _stand_in(name: str, revision: str) -> str:
    created = payload(
        call(
            "create_inference_connection",
            name=name,
            connection_type="local",
            model_id=STUB_MODEL_ID,
            model_revision=revision,
            device="cpu",
            precision="fp32",
        )
    )
    payload(call("download_connection_weights", connection=created["id"]))
    return str(created["id"])


def test_a_segmenter_outlines_each_detection_and_both_stages_are_recorded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, classes=[{"name": "lane", "geometries": ["polygon"]}]
    )
    _stand_in("words", STUB_TEXT_REVISION)
    _stand_in("outlines", "stub")
    asset_id = _first_asset(batch_id)

    proposed = payload(
        call(
            "propose_annotations",
            job_id=job_id,
            asset_id=asset_id,
            connection="words",
            segmenter="outlines",
        )
    )
    (proposal,) = proposed["proposals"]
    assert (proposal["geometry"]["type"], proposal["mask_confidence"]) == ("polygon", 0.99)
    assert proposed["instances_unsegmented"] == 0
    assert [one["component"]["role"] for one in proposed["origin"]["components"]] == [
        "detector",
        "segmenter",
    ]

    accepted = payload(
        call(
            "accept_proposals",
            job_id=job_id,
            origin=proposed["origin"],
            proposals=proposed["proposals"],
        )
    )
    (written,) = accepted["written"]
    assert written["id"] == proposal["id"]
    assert [one["role"] for one in written["inference"]["components"]] == ["detector", "segmenter"]


def test_one_connection_cannot_be_both_stages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, classes=[{"name": "lane", "geometries": ["polygon"]}]
    )
    _stand_in("outlines", "stub")

    refused = call(
        "propose_annotations",
        job_id=job_id,
        asset_id=_first_asset(batch_id),
        connection="outlines",
        segmenter="outlines",
    )

    assert error(refused)["code"] == "PIPELINE_CONNECTION_REUSED"


@pytest.mark.parametrize(
    ("second", "code"),
    [
        ({"pose": "outlines"}, "UNSUPPORTED_PROMPT"),
        ({"pose": "outlines", "segmenter": "outlines"}, "UNSUPPORTED_TASK"),
    ],
    ids=["not-a-pose-model", "both-second-stages"],
)
def test_a_pose_pairing_that_cannot_run_is_refused_with_its_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, second: dict[str, str], code: str
) -> None:
    _, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, classes=[{"name": "lane", "geometries": ["polygon"]}]
    )
    _stand_in("words", STUB_TEXT_REVISION)
    _stand_in("outlines", "stub")

    refused = call(
        "propose_annotations",
        job_id=job_id,
        asset_id=_first_asset(batch_id),
        connection="words",
        **second,
    )

    assert error(refused)["code"] == code


def test_a_detector_and_a_pose_model_propose_one_person_with_both_stages_recorded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=[person_class()])
    detector = _stand_in("words", STUB_TEXT_REVISION)
    _stand_in("poses", "stub")
    install_pose_pool(monkeypatch, detector)

    proposed = payload(
        call(
            "propose_annotations",
            job_id=job_id,
            asset_id=_first_asset(batch_id),
            connection="words",
            pose="poses",
        )
    )

    (proposal,) = proposed["proposals"]
    assert (proposal["label_class"], proposal["geometry"]["type"]) == ("person", "keypoints")
    assert [one["component"]["role"] for one in proposed["origin"]["components"]] == [
        "detector",
        "pose_estimator",
    ]


def test_a_skeleton_the_model_does_not_share_is_refused_before_either_model_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(monkeypatch, tmp_path, classes=[reordered_person()])
    detector = _stand_in("words", STUB_TEXT_REVISION)
    _stand_in("poses", "stub")
    pool = install_pose_pool(monkeypatch, detector)

    refused = call(
        "propose_annotations",
        job_id=job_id,
        asset_id=_first_asset(batch_id),
        connection="words",
        pose="poses",
    )

    assert error(refused)["code"] == "KEYPOINT_SKELETON_MISMATCH"
    assert (pool.detector_asked, pool.estimator_asked) == ([], [])


def test_a_phrase_asks_for_a_class_and_one_the_schema_lacks_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _, batch_id, job_id = open_batch(
        monkeypatch, tmp_path, classes=[{"name": "car", "geometries": ["bbox"]}]
    )
    _stand_in("words", STUB_TEXT_REVISION)
    asset_id = _first_asset(batch_id)

    proposed = payload(
        call(
            "propose_annotations",
            job_id=job_id,
            asset_id=asset_id,
            connection="words",
            phrases={"automobile": "car"},
        )
    )
    refused = call(
        "propose_annotations",
        job_id=job_id,
        asset_id=asset_id,
        connection="words",
        phrases={"bike": "bicycle"},
    )

    assert [(one["label_class"], one["label"]) for one in proposed["proposals"]] == [
        ("car", "automobile")
    ]
    assert proposed["origin"]["phrases"] == {"automobile": "car"}
    assert error(refused)["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"
