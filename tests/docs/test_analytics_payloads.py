"""The example answers in the analytics architecture page parse as the models they illustrate."""

from __future__ import annotations

from tests.docs._fences import REPO, extract_fences

from visionset.kernel.domain import AnalyticsResult, read_export_report

PAGE = REPO / "docs/content/architecture/backend/analytics.md"


def test_the_example_answers_are_what_the_kernel_reads() -> None:
    fences = extract_fences(PAGE.read_text(encoding="utf-8"))
    live, release, export = [fence.body for fence in fences if fence.lang == "json"]

    dataset_scope = AnalyticsResult.model_validate_json(live).scope
    assert dataset_scope.kind == "dataset"
    assert len(dataset_scope.evidence_revision) == 64

    release_scope = AnalyticsResult.model_validate_json(release).scope
    assert release_scope.kind == "release"
    assert release_scope.evidence_revision == str(release_scope.id)

    report = read_export_report(export)
    assert report.compatibility.format_name == "coco"
    assert report.preprocessing is not None
