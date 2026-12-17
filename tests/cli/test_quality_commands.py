"""`visionset dataset quality` and `release quality`: text, JSON, and the exit code."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import payload, promoted_project, published_release, run, workspace


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def test_dataset_quality_json_is_the_wire_shape_and_deterministic(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    first = run(root, "dataset", "quality", "-p", name, "--json")
    second = run(root, "dataset", "quality", "-p", name, "--json")

    assert first.exit_code == 0, first.output
    assert first.stdout == second.stdout
    document = json.loads(first.stdout)
    assert document["version"] == 1
    assert document["scope"] == "draft"
    assert document["counts"]["blocking"] == 0


def test_dataset_quality_text_summarises_counts_and_exits_zero(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "dataset", "quality", "-p", name)

    assert result.exit_code == 0, result.output
    assert "0 blocking" in result.stdout
    assert "Quality report v1, draft" in result.stdout


def test_a_blocking_finding_still_exits_zero(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)
    document = payload(root, "release", "quality", "v1.0", "-p", name, "--format", "coco")

    assert document["scope"] == "target"
    assert document["format"] == "coco"
    assert document["counts"]["blocking"] == 0
    result = run(root, "release", "quality", "v1.0", "-p", name)
    assert result.exit_code == 0, result.output
    assert "SPLIT_NOT_DEFINED" in result.stdout
    assert "report only" in result.stdout


def test_a_format_and_a_target_together_are_a_usage_error(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(
        root, "release", "quality", "v1.0", "-p", name, "--format", "coco", "--target", "yolov10"
    )

    assert result.exit_code == 2, result.output


def test_an_unknown_release_exits_one_with_its_code(root: Path, tmp_path: Path) -> None:
    name = published_release(root, tmp_path)

    result = run(root, "release", "quality", "nope", "-p", name, "--json")

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "RELEASE_NOT_FOUND"


@pytest.mark.parametrize("given", ["car", "car=high", "=0.5"])
def test_a_malformed_class_confidence_is_a_usage_error(
    root: Path, tmp_path: Path, given: str
) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "dataset", "missing-annotations", "-p", name, "--class-confidence", given)

    assert result.exit_code == 2, result.output


def test_missing_annotations_without_evidence_suggest_nothing_and_exit_zero(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)

    document = payload(
        root, "dataset", "missing-annotations", "-p", name, "--class-confidence", "a=b=0.25"
    )
    result = run(root, "dataset", "missing-annotations", "-p", name)

    assert document["thresholds"]["class_confidence"] == {"a=b": 0.25}
    assert (document["predictions"], document["count"]) == (0, 0)
    assert result.exit_code == 0, result.output
    assert "Suggestions, not confirmed omissions." in result.stdout


def test_review_queue_without_evidence_queues_nothing_and_exits_zero(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)

    document = payload(root, "dataset", "review-queue", "-p", name, "--size", "5", "--seed", "3")
    result = run(root, "dataset", "review-queue", "-p", name)

    assert (document["candidates"], document["queued"], document["items"]) == (0, 0, [])
    assert (document["parameters"]["size"], document["parameters"]["seed"]) == (5, 3)
    assert result.exit_code == 0, result.output
    assert "Candidates to review, not confirmed errors." in result.stdout


def test_review_queue_reopening_a_key_nobody_reviewed_is_a_usage_error(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "dataset", "review-queue", "-p", name, "--reopen", "never-reviewed")

    assert result.exit_code == 2, result.output


def test_review_queue_unreadable_evidence_is_a_usage_error(root: Path, tmp_path: Path) -> None:
    name = promoted_project(root, tmp_path)
    broken = tmp_path / "queue.json"
    broken.write_text('{"candidates": [{"key": "k"}]}')

    for given in (broken, tmp_path / "absent.json"):
        result = run(root, "dataset", "review-queue", "-p", name, "--evidence", str(given))
        assert result.exit_code == 2, result.output


def test_review_queue_weights_out_of_range_exit_one_with_their_code(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)

    result = run(root, "dataset", "review-queue", "-p", name, "--diversity-weight", "-1", "--json")

    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "INVALID_REVIEW_QUEUE_PARAMETERS"
