"""The example answers in the analytics architecture page parse as the models they illustrate."""

from __future__ import annotations

import json

import pytest
from tests.docs._fences import REPO, extract_fences

from visionset.kernel.domain import AnalyticsResult, read_export_report

PAGE = "architecture/backend/analytics.md"


def _examples(tree: str) -> list[str]:
    text = (REPO / "docs" / tree / PAGE).read_text(encoding="utf-8")
    return [fence.body for fence in extract_fences(text) if fence.lang == "json"]


@pytest.mark.parametrize("tree", ["content", "content-es"])
def test_the_example_answers_are_what_the_kernel_reads(tree: str) -> None:
    live, release, export = _examples(tree)

    dataset_scope = AnalyticsResult.model_validate_json(live).scope
    assert dataset_scope.kind == "dataset"
    assert len(dataset_scope.evidence_revision) == 64

    release_scope = AnalyticsResult.model_validate_json(release).scope
    assert release_scope.kind == "release"
    assert release_scope.evidence_revision == str(release_scope.id)

    report = read_export_report(export)
    assert report.compatibility.format_name == "coco"
    assert report.preprocessing is not None


def test_both_languages_show_the_same_answers() -> None:
    english, spanish = _examples("content"), _examples("content-es")
    assert [json.loads(one) for one in english] == [json.loads(one) for one in spanish]
