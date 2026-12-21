"""``inference plan|propose|accept`` against the multi-task stand-in."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.cli._flow import (
    ingested_batch,
    jobs_of,
    ok,
    payload,
    project,
    run,
    started_batch,
    stills,
    workspace,
)
from tests.inference._scripted_pose import install_pose_pool, person_class, reordered_person

from visionset.cli import proposals
from visionset.inference import (
    DEFAULT_MINIMUM_CONFIDENCE,
    STUB_MODEL_ID,
    STUB_MULTI_REVISION,
    STUB_TEXT_REVISION,
)
from visionset.kernel.domain import LabelPolicy
from visionset.kernel.services import WORKSPACE_ENV_VAR, AnnotationService, WorkspaceService


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def _opened(root: Path, tmp_path: Path) -> tuple[str, str, str]:
    """A started batch, its job and first asset, and a ready multi-task connection."""
    _, batch = started_batch(root, tmp_path)
    ok(
        root,
        *("inference", "create", "multi", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "multi")
    (job,) = jobs_of(root, batch)
    asset = ok(root, "job", "next", job).splitlines()[1].split()[0]
    return batch, job, asset


def _stored(root: Path, job: str, asset: str) -> list[str]:
    with WorkspaceService.open(root) as service:
        found = AnnotationService(service).for_asset(UUID(job), UUID(asset))
    return [str(one.id) for one in found]


def test_propose_writes_nothing_and_accept_stores_it_once(root: Path, tmp_path: Path) -> None:
    _, job, asset = _opened(root, tmp_path)

    proposed = payload(root, "inference", "propose", job, asset, "multi")
    assert [(one["label_class"], one["label"]) for one in proposed["proposals"]] == [
        ("sign", "sign")
    ]
    assert _stored(root, job, asset) == []

    document = tmp_path / "proposed.json"
    document.write_text(json.dumps(proposed), encoding="utf-8")
    first = payload(root, "inference", "accept", str(document))
    again = payload(root, "inference", "accept", str(document))

    assert [one["id"] for one in first["written"]] == [proposed["proposals"][0]["id"]]
    assert first["written"][0]["inference"] == {
        "model_id": STUB_MODEL_ID,
        "model_revision": STUB_MULTI_REVISION,
        "task": "detect",
        "prompt": "class_list",
        "runtime": None,
        "minimum_confidence": DEFAULT_MINIMUM_CONFIDENCE,
        "components": [],
    }
    assert again == {"written": [], "already_accepted": 1}
    assert _stored(root, job, asset) == [proposed["proposals"][0]["id"]]


def test_accept_only_takes_ids_the_document_holds(root: Path, tmp_path: Path) -> None:
    _, job, asset = _opened(root, tmp_path)
    document = tmp_path / "proposed.json"
    document.write_text(
        json.dumps(payload(root, "inference", "propose", job, asset, "multi")), encoding="utf-8"
    )

    result = run(
        root, "inference", "accept", str(document), "--only", "00000000-0000-0000-0000-000000000001"
    )

    assert result.exit_code == 2
    assert _stored(root, job, asset) == []


def test_plan_names_the_prompt_and_refuses_a_task_the_model_does_not_answer(
    root: Path, tmp_path: Path
) -> None:
    batch, _, _ = _opened(root, tmp_path)

    plan = payload(root, "inference", "plan", batch, "multi")
    refused = run(root, "inference", "plan", batch, "multi", "--task", "pose", "--json")

    assert (plan["prompt"], plan["tasks"], plan["asked_classes"]) == (
        "class_list",
        ["detect"],
        ["sign"],
    )
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["error"]["code"] == "UNSUPPORTED_TASK"


def test_a_draft_plan_says_it_is_provisional_and_the_run_is_refused(
    root: Path, tmp_path: Path
) -> None:
    _, batch = ingested_batch(root, tmp_path)
    ok(
        root,
        *("inference", "create", "multi", "--type", "local", "--model", STUB_MODEL_ID),
        *("--revision", STUB_MULTI_REVISION, "--device", "cpu", "--precision", "fp32"),
    )
    ok(root, "inference", "download", "multi")

    document = payload(root, "inference", "plan", batch, "multi")
    human = run(root, "inference", "plan", batch, "multi")
    launched = run(root, "batch", "pre-label", batch, "multi", "--json")

    assert (document["schema_version"], document["schema_pinned"]) == (1, False)
    assert human.exit_code == 0
    assert "Provisional: the batch is a draft" in human.stderr
    assert "schema version 1" in human.stderr
    assert json.loads(launched.stdout)["error"]["code"] == "BATCH_NOT_IN_ANNOTATION"


def test_propose_narrows_a_class_to_some_of_its_shapes(root: Path, tmp_path: Path) -> None:
    _, job, asset = _opened(root, tmp_path)

    narrowed = payload(
        root, "inference", "propose", job, asset, "multi", "--class-geometry", "sign=bbox"
    )
    refused = run(
        root, "inference", "propose", job, asset, "multi", "--class-geometry", "sign=polygon"
    )
    malformed = run(root, "inference", "propose", job, asset, "multi", "--class-geometry", "sign")

    assert narrowed["plan"]["class_geometries"] == [{"name": "sign", "geometries": ["bbox"]}]
    assert refused.exit_code == 1
    assert malformed.exit_code == 2


def test_label_policy_reaches_propose_and_single_label_is_refused_for_boxes(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, job, asset = _opened(root, tmp_path)

    refused = run(
        root,
        "inference",
        "propose",
        job,
        asset,
        "multi",
        "--label-policy",
        "single_label",
        "--json",
    )
    unknown = run(root, "inference", "propose", job, asset, "multi", "--label-policy", "few")
    asked: dict[str, Any] = {}
    real = proposals.propose

    def recording(workspace: Any, **options: Any) -> Any:
        asked.update(options)
        return real(workspace, **{**options, "label_policy": LabelPolicy.MULTI_LABEL})

    monkeypatch.setattr(proposals, "propose", recording)
    ok(root, "inference", "propose", job, asset, "multi", "--label-policy", "single_label")

    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["error"]["code"] == "UNSUPPORTED_TASK"
    assert unknown.exit_code == 2
    assert (asked["label_policy"], asked["minimum_confidence"]) == (LabelPolicy.SINGLE_LABEL, None)


def _pipeline(
    root: Path, tmp_path: Path, classes: list[dict[str, Any]] | None = None
) -> tuple[str, str]:
    """A started batch over a polygon-only schema, and two stand-ins that pipe into each other."""
    project(root, "lanes")
    document = tmp_path / "lanes.json"
    document.write_text(
        json.dumps({"classes": classes or [{"name": "lane", "geometries": ["polygon"]}]}),
        encoding="utf-8",
    )
    ok(root, "schema", "apply", str(document), "--project", "lanes")
    batch = ok(root, "ingest", str(stills(tmp_path, count=1)), "--project", "lanes")
    ok(root, "batch", "approve", batch)
    ok(root, "batch", "start", batch)
    for name, revision in (("words", STUB_TEXT_REVISION), ("outlines", "stub")):
        ok(
            root,
            *("inference", "create", name, "--type", "local", "--model", STUB_MODEL_ID),
            *("--revision", revision, "--device", "cpu", "--precision", "fp32"),
        )
        ok(root, "inference", "download", name)
    (job,) = jobs_of(root, batch)
    asset = ok(root, "job", "next", job).splitlines()[1].split()[0]
    return job, asset


def test_propose_with_a_segmenter_outlines_each_detection(root: Path, tmp_path: Path) -> None:
    job, asset = _pipeline(root, tmp_path)

    proposed = payload(root, "inference", "propose", job, asset, "words", "--segmenter", "outlines")

    (proposal,) = proposed["proposals"]
    assert (proposal["geometry"]["type"], proposal["mask_confidence"]) == ("polygon", 0.99)
    assert proposed["instances_unsegmented"] == 0
    assert [one["component"]["role"] for one in proposed["origin"]["components"]] == [
        "detector",
        "segmenter",
    ]
    document = tmp_path / "proposed.json"
    document.write_text(json.dumps(proposed), encoding="utf-8")
    (written,) = payload(root, "inference", "accept", str(document))["written"]
    assert written["id"] == proposal["id"]
    assert _stored(root, job, asset) == [proposal["id"]]


def test_one_connection_cannot_be_both_stages(root: Path, tmp_path: Path) -> None:
    job, asset = _pipeline(root, tmp_path)

    result = run(
        root, "inference", "propose", job, asset, "outlines", "--segmenter", "outlines", "--json"
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "PIPELINE_CONNECTION_REUSED"


def test_propose_with_a_pose_model_needs_one_that_estimates_joints(
    root: Path, tmp_path: Path
) -> None:
    job, asset = _pipeline(root, tmp_path)

    result = run(root, "inference", "propose", job, asset, "words", "--pose", "outlines", "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "UNSUPPORTED_PROMPT"


def test_a_segmenter_and_a_pose_model_together_are_refused(root: Path, tmp_path: Path) -> None:
    job, asset = _pipeline(root, tmp_path)

    result = run(
        root,
        *("inference", "propose", job, asset, "words"),
        *("--segmenter", "outlines", "--pose", "outlines", "--json"),
    )

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "UNSUPPORTED_TASK"


def _detector_id(root: Path) -> str:
    return str(payload(root, "inference", "show", "words")["id"])


def test_propose_with_a_pose_model_gives_each_person_joints_and_records_both_stages(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job, asset = _pipeline(root, tmp_path, [person_class()])
    install_pose_pool(monkeypatch, _detector_id(root))

    proposed = payload(root, "inference", "propose", job, asset, "words", "--pose", "outlines")

    (proposal,) = proposed["proposals"]
    assert (proposal["label_class"], proposal["geometry"]["type"]) == ("person", "keypoints")
    assert [one["component"]["role"] for one in proposed["origin"]["components"]] == [
        "detector",
        "pose_estimator",
    ]


def test_a_skeleton_the_model_does_not_share_is_refused_before_either_model_runs(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job, asset = _pipeline(root, tmp_path, [reordered_person()])
    pool = install_pose_pool(monkeypatch, _detector_id(root))

    result = run(root, "inference", "propose", job, asset, "words", "--pose", "outlines", "--json")

    assert result.exit_code == 1
    assert json.loads(result.stdout)["error"]["code"] == "KEYPOINT_SKELETON_MISMATCH"
    assert (pool.detector_asked, pool.estimator_asked) == ([], [])


def test_propose_asks_a_class_under_a_phrase_and_refuses_a_malformed_one(
    root: Path, tmp_path: Path
) -> None:
    job, asset = _pipeline(root, tmp_path, [{"name": "car", "geometries": ["bbox"]}])

    proposed = payload(
        root, "inference", "propose", job, asset, "words", "--phrase", "automobile=car"
    )
    unknown = run(
        root, "inference", "propose", job, asset, "words", "--phrase", "bike=bicycle", "--json"
    )
    malformed = run(root, "inference", "propose", job, asset, "words", "--phrase", "automobile")
    repeated = run(
        root,
        "inference",
        "propose",
        job,
        asset,
        "words",
        "--phrase",
        "automobile=car",
        "--phrase",
        "automobile=person",
    )

    assert [(one["label_class"], one["label"]) for one in proposed["proposals"]] == [
        ("car", "automobile")
    ]
    assert proposed["origin"]["phrases"] == {"automobile": "car"}
    assert json.loads(unknown.stdout)["error"]["code"] == "LABEL_CLASS_NOT_IN_SCHEMA"
    assert malformed.exit_code != 0
    assert repeated.exit_code != 0
    assert "given twice" in repeated.output
