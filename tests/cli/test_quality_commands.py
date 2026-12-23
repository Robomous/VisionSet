"""`visionset dataset quality` and `release quality`: text, JSON, and the exit code."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.cli._flow import ok, payload, promoted_project, published_release, run, workspace


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    return workspace(tmp_path)


def test_the_draft_reports_exit_zero_and_refuse_what_the_line_cannot_mean(
    root: Path, tmp_path: Path
) -> None:
    name = promoted_project(root, tmp_path)
    quality = ("dataset", "quality", "-p", name)
    missing = ("dataset", "missing-annotations", "-p", name)
    queue = ("dataset", "review-queue", "-p", name)

    first, second = run(root, *quality, "--json"), run(root, *quality, "--json")
    assert first.exit_code == 0, first.output
    assert first.stdout == second.stdout
    document = json.loads(first.stdout)
    assert (document["version"], document["scope"]) == (1, "draft")
    assert document["counts"]["blocking"] == 0
    said = ok(root, *quality)
    assert "0 blocking" in said
    assert "Quality report v1, draft" in said

    document = payload(root, *missing, "--class-confidence", "a=b=0.25")
    assert document["thresholds"]["class_confidence"] == {"a=b": 0.25}
    assert (document["predictions"], document["count"]) == (0, 0)
    assert "Suggestions, not confirmed omissions." in ok(root, *missing)

    document = payload(root, *queue, "--size", "5", "--seed", "3")
    assert (document["candidates"], document["queued"], document["items"]) == (0, 0, [])
    assert (document["parameters"]["size"], document["parameters"]["seed"]) == (5, 3)
    assert "Candidates to review, not confirmed errors." in ok(root, *queue)

    broken = tmp_path / "queue.json"
    broken.write_text('{"candidates": [{"key": "k"}]}')
    for argv in (
        *((*missing, "--class-confidence", given) for given in ("car", "car=high", "=0.5")),
        (*queue, "--reopen", "never-reviewed"),
        (*queue, "--evidence", str(broken)),
        (*queue, "--evidence", str(tmp_path / "absent.json")),
    ):
        result = run(root, *argv)
        assert result.exit_code == 2, (argv, result.output)
    result = run(root, *queue, "--diversity-weight", "-1", "--json")
    assert result.exit_code == 1, result.output
    assert json.loads(result.stdout)["error"]["code"] == "INVALID_REVIEW_QUEUE_PARAMETERS"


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
    both = ("--format", "coco", "--target", "yolov10")
    result = run(root, "release", "quality", "v1.0", "-p", name, *both)
    assert result.exit_code == 2, result.output
