"""The SDK, REST, the CLI and MCP agree on what the same workflow does, and on what it refuses.

Each row of ``SCENARIOS`` is one operation with one input, run on a fresh workspace per
surface that offers it. Ids, timestamps and paths are scrubbed; what is compared is the data
a client reads and the code and detail it branches on. A refusal is a result too, so a row
says which code every surface must answer with.

Which operations a surface offers, which are deliberately absent and which of them these
scenarios verify is declared in ``_coverage.py`` and enforced by ``test_surface_coverage.py``.
"""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

import pytest
from tests.cli._flow import run as cli_run
from tests.formats.test_obb_export import ROTATED, SHIP
from tests.formats.test_ultralytics import Fixture
from tests.server._jobs import InlineDispatcher
from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS, FAMILY_SCENARIOS
from tests.surfaces._scenario import ALL, KERNEL_AND_HTTP, NO_MCP, NO_REST, Scenario
from tests.surfaces._surfaces import Cli, Outcome, Surface, rest_client

from visionset.kernel.domain import Annotation, BboxGeometry, GeometryType, LabelClass

SIGN = world_.SIGN
LANE = world_.LANE
BOX = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 8.0}
OCCLUDED = {"occluded": False}


def _label(asset: int = 0, label_class: str = "sign", **overrides: Any) -> dict[str, Any]:
    return {
        "asset": asset,
        "label_class": label_class,
        "geometry": BOX,
        "attributes": OCCLUDED,
        **overrides,
    }


def _schema(*classes: dict[str, Any], allow_destructive: bool = False) -> dict[str, Any]:
    return {"classes": list(classes), "allow_destructive": allow_destructive}


_CORE: Final = (
    Scenario(
        "schema-first-version",
        "project",
        "schema_create",
        _schema(SIGN),
        ALL,
        expected={"version": 1},
    ),
    Scenario(
        "schema-reapplied-unchanged",
        "schema",
        "schema_create",
        _schema(SIGN),
        ALL,
        expected={"version": 1},
    ),
    Scenario(
        "schema-widened",
        "schema",
        "schema_create",
        _schema(SIGN, LANE),
        ALL,
        expected={"version": 2},
    ),
    Scenario(
        "schema-narrowing-refused",
        "schema",
        "schema_create",
        _schema(LANE),
        ALL,
        refusal="DESTRUCTIVE_SCHEMA_CHANGE",
    ),
    Scenario(
        "schema-narrowing-consented",
        "schema",
        "schema_create",
        _schema(LANE, allow_destructive=True),
        ALL,
        expected={"version": 2},
    ),
    Scenario(
        "batch-empty",
        "schema",
        "batch_create",
        {"name": "curated", "project": "known", "assets": []},
        ALL,
    ),
    Scenario(
        "batch-of-existing-assets",
        "open",
        "batch_create",
        {"name": "curated", "project": "known", "assets": [0, 1]},
        ALL,
        expected={"asset_count": 2, "state": "draft"},
    ),
    Scenario(
        "batch-unknown-project",
        "schema",
        "batch_create",
        {"name": "curated", "project": "unknown", "assets": []},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "batch-unknown-asset",
        "open",
        "batch_create",
        {"name": "curated", "project": "known", "assets": [None]},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "batch-blank-name",
        "schema",
        "batch_create",
        {"name": "   ", "project": "known", "assets": []},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "batch-delete-needs-confirmation",
        "open",
        "batch_delete",
        {"target": "open", "confirm": False},
        ALL,
        refusal="CONFIRMATION_REQUIRED",
    ),
    Scenario(
        "batch-delete-confirmed",
        "open",
        "batch_delete",
        {"target": "open", "confirm": True},
        ALL,
        expected={"deleted": True},
    ),
    Scenario(
        "batch-delete-completed-refused-even-confirmed",
        "promoted",
        "batch_delete",
        {"target": "open", "confirm": True},
        ALL,
        refusal="BATCH_IMMUTABLE",
    ),
    Scenario(
        "batch-add-assets-to-a-draft",
        world_.DRAFT,
        "batch_add_assets",
        {"target": "draft", "assets": [1, 2]},
        ALL,
        expected={"asset_count": 3, "state": "draft", "changed": ["<asset-1>", "<asset-2>"]},
    ),
    Scenario(
        "batch-add-assets-already-members",
        world_.DRAFT,
        "batch_add_assets",
        {"target": "draft", "assets": [0]},
        ALL,
        expected={"asset_count": 1, "changed": []},
    ),
    Scenario(
        "batch-add-unknown-asset",
        world_.DRAFT,
        "batch_add_assets",
        {"target": "draft", "assets": [1, None]},
        ALL,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "batch-add-assets-to-an-open-batch",
        "open",
        "batch_add_assets",
        {"target": "open", "assets": [0]},
        ALL,
        refusal="BATCH_NOT_EDITABLE",
    ),
    Scenario(
        "batch-remove-assets-from-a-draft",
        world_.DRAFT,
        "batch_remove_assets",
        {"target": "draft", "assets": [0, 1]},
        ALL,
        expected={"asset_count": 0, "state": "draft", "changed": ["<asset-0>"]},
    ),
    Scenario(
        "batch-remove-assets-from-an-open-batch",
        "open",
        "batch_remove_assets",
        {"target": "open", "assets": [0]},
        ALL,
        refusal="BATCH_NOT_EDITABLE",
    ),
    Scenario(
        "job-assign",
        "open",
        "job_assign",
        {"assignee": "alice"},
        NO_MCP,
        expected={"assignee": "alice"},
    ),
    Scenario(
        "job-assign-clear",
        "open",
        "job_assign",
        {"assignee": None},
        NO_MCP,
        expected={"assignee": None},
    ),
    Scenario(
        "job-assign-blank-name",
        "open",
        "job_assign",
        {"assignee": "   "},
        NO_MCP,
        refusal="INVALID_NAME",
    ),
    Scenario("annotation-valid", "open", "annotation_add", {"items": [_label()]}, ALL),
    Scenario("annotation-empty", "open", "annotation_add", {"items": []}, ALL),
    Scenario(
        "annotation-two-assets",
        "open",
        "annotation_add",
        {"items": [_label(0), _label(1)]},
        ALL,
    ),
    Scenario(
        "annotation-unknown-class",
        "open",
        "annotation_add",
        {"items": [_label(label_class="boat")]},
        ALL,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    Scenario(
        "annotation-wrong-geometry",
        "open",
        "annotation_add",
        {
            "items": [
                _label(geometry={"type": "polygon", "points": [[1.0, 1.0], [9.0, 1.0], [5.0, 8.0]]})
            ]
        },
        ALL,
        refusal="DISALLOWED_GEOMETRY",
    ),
    Scenario(
        "annotation-missing-attribute",
        "open",
        "annotation_add",
        {"items": [_label(attributes={})]},
        ALL,
        refusal="MISSING_REQUIRED_ATTRIBUTE",
    ),
    Scenario(
        "annotation-one-bad-refuses-all",
        "open",
        "annotation_add",
        {"items": [_label(0), _label(1, label_class="boat")]},
        ALL,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
    ),
    Scenario(
        "confirm-pre-labeled",
        world_.PRE_LABELED,
        "confirm_pre_labeled",
        {"min_confidence": None},
        ALL,
        expected={"confirmed": ["<asset-0>", "<asset-1>"], "below_threshold": 0},
    ),
    Scenario(
        "confirm-pre-labeled-above-a-threshold",
        world_.PRE_LABELED,
        "confirm_pre_labeled",
        {"min_confidence": 0.5},
        ALL,
        expected={"confirmed": ["<asset-0>"], "below_threshold": 1, "unscored": 0},
    ),
    Scenario(
        "confirm-pre-labeled-in-a-closed-batch",
        "promoted",
        "confirm_pre_labeled",
        {"min_confidence": None},
        ALL,
        refusal="BATCH_NOT_IN_ANNOTATION",
    ),
    Scenario(
        "release-publish",
        "promoted",
        "release_publish",
        {"tag": "v1"},
        ALL,
        expected={"asset_count": 3, "annotation_count": 3},
    ),
    Scenario(
        "release-blank-tag", "promoted", "release_publish", {"tag": "  "}, ALL, "INVALID_NAME"
    ),
    Scenario(
        "release-tag-taken",
        "released",
        "release_publish",
        {"tag": "v1"},
        ALL,
        refusal="RELEASE_TAG_TAKEN",
    ),
    Scenario("check-lossless", "released", "export_check", {"format_name": "coco"}, ALL),
    Scenario(
        "check-lossy-by-declaration",
        "released",
        "export_check",
        {"format_name": "cvat-images"},
        ALL,
    ),
    Scenario(
        "check-unknown-format",
        "released",
        "export_check",
        {"format_name": "no-such-format"},
        ALL,
        refusal="EXPORT_FORMAT_NOT_FOUND",
    ),
    Scenario(
        "export-lossless",
        "released",
        "export",
        {"format_name": "coco", "allow_lossy": False},
        ALL,
        expected={"file_count": 4, "format": "coco"},
    ),
    Scenario(
        "export-lossy-refused",
        "released",
        "export",
        {"format_name": "cvat-images", "allow_lossy": False},
        ALL,
        refusal="LOSSY_EXPORT_NOT_CONSENTED",
    ),
    Scenario(
        "export-lossy-consented",
        "released",
        "export",
        {"format_name": "cvat-images", "allow_lossy": True},
        ALL,
        expected={"file_count": 4, "format": "cvat-images"},
    ),
    Scenario(
        "check-class-not-frozen",
        "released",
        "export_check",
        {"format_name": "coco", "exclude": ["no-such-class"]},
        ALL,
        refusal="INVALID_CLASS_SELECTION",
    ),
    Scenario(
        "export-class-include-and-exclude",
        "released",
        "export",
        {"format_name": "coco", "allow_lossy": False, "include": ["sign"], "exclude": ["sign"]},
        ALL,
        refusal="INVALID_CLASS_SELECTION",
    ),
    Scenario(
        "export-class-leaves-none",
        "released",
        "export",
        {"format_name": "coco", "allow_lossy": True, "exclude": ["sign"]},
        ALL,
        refusal="INVALID_CLASS_SELECTION",
    ),
    Scenario("dataset-changes-none-yet", "schema", "dataset_changes", {}, ALL),
    Scenario(
        "dataset-changes-after-promotion",
        "promoted",
        "dataset_changes",
        {},
        ALL,
        expected={"total": 1},
    ),
    Scenario("dataset-remove-a-member", "promoted", "dataset_remove_asset", {"asset": 0}, NO_MCP),
    Scenario(
        "dataset-remove-a-non-member", "promoted", "dataset_remove_asset", {"asset": None}, NO_MCP
    ),
    Scenario("quality-clean-draft", "promoted", "quality_dataset", {}, ALL),
    Scenario("image-signals-defaults", "promoted", "image_signals", {"min_short_edge": None}, ALL),
    Scenario("image-signals-configured", "messy", "image_signals", {"min_short_edge": 8}, ALL),
    Scenario(
        "image-signals-invalid-threshold",
        "promoted",
        "image_signals",
        {"min_short_edge": 0},
        ALL,
        refusal="INVALID_IMAGE_SIGNAL_THRESHOLDS",
    ),
    Scenario(
        "suspects-duplicates-only",
        "promoted",
        "suspect_annotations",
        {"evidence": "none", "min_confidence": None},
        ALL,
    ),
    Scenario(
        "suspects-from-predictions",
        "promoted",
        "suspect_annotations",
        {"evidence": "models", "min_confidence": 0.5},
        ALL,
    ),
    Scenario(
        "suspects-unit-outside-dataset",
        "promoted",
        "suspect_annotations",
        {"evidence": "stray", "min_confidence": None},
        ALL,
        refusal="ASSET_NOT_IN_DATASET",
    ),
    Scenario(
        "suspects-invalid-threshold",
        "promoted",
        "suspect_annotations",
        {"evidence": "none", "min_confidence": 1.5},
        ALL,
        refusal="INVALID_SUSPICION_THRESHOLDS",
    ),
    Scenario(
        "missing-annotations-from-predictions",
        "promoted",
        "missing_annotations",
        {"evidence": "models", "min_confidence": None, "class_confidence": {}},
        NO_REST,
    ),
    Scenario(
        "missing-annotations-with-a-class-confidence",
        "promoted",
        "missing_annotations",
        {"evidence": "models", "min_confidence": 0.3, "class_confidence": {"sign": 0.65}},
        NO_REST,
    ),
    Scenario(
        "missing-annotations-unit-outside-dataset",
        "promoted",
        "missing_annotations",
        {"evidence": "stray", "min_confidence": None, "class_confidence": {}},
        NO_REST,
        refusal="ASSET_NOT_IN_DATASET",
    ),
    Scenario(
        "missing-annotations-invalid-threshold",
        "promoted",
        "missing_annotations",
        {"evidence": "models", "min_confidence": None, "class_confidence": {"sign": 1.5}},
        NO_REST,
        refusal="INVALID_MISSING_THRESHOLDS",
    ),
    Scenario(
        "review-queue-from-candidates",
        "promoted",
        "review_queue",
        {"evidence": "candidates", "size": None},
        NO_REST,
        expected={
            "report.candidates": 6,
            "report.gone": 1,
            "report.reviewed_excluded": 1,
            "report.queued": 4,
            "report.items.0.key": "entropy",
        },
    ),
    Scenario(
        "review-queue-reopened",
        "promoted",
        "review_queue",
        {"evidence": "reopen", "size": 3},
        NO_REST,
        expected={"report.reopened": 1, "report.queued": 3, "report.remaining": 2},
    ),
    Scenario(
        "review-queue-unit-outside-dataset",
        "promoted",
        "review_queue",
        {"evidence": "stray", "size": None},
        NO_REST,
        refusal="ASSET_NOT_IN_DATASET",
    ),
    Scenario(
        "review-queue-invalid-size",
        "promoted",
        "review_queue",
        {"evidence": "candidates", "size": 0},
        NO_REST,
        refusal="INVALID_REVIEW_QUEUE_PARAMETERS",
    ),
    Scenario("quality-draft-with-open-work", "messy", "quality_dataset", {}, ALL),
    Scenario("quality-release", "messy", "quality_release", {"format_name": None}, ALL),
    Scenario(
        "quality-release-for-a-lossy-format",
        "messy",
        "quality_release",
        {"format_name": "cvat-images"},
        ALL,
    ),
    Scenario(
        "quality-release-unknown-format",
        "messy",
        "quality_release",
        {"format_name": "no-such-format"},
        ALL,
        refusal="EXPORT_FORMAT_NOT_FOUND",
    ),
    Scenario(
        "cancel-queued-job",
        "empty",
        "cancel_job",
        {"which": "queued"},
        KERNEL_AND_HTTP,
        expected={"state": "cancelled"},
    ),
    Scenario(
        "cancel-unknown-job",
        "empty",
        "cancel_job",
        {"which": "unknown"},
        KERNEL_AND_HTTP,
        refusal="BACKGROUND_JOB_NOT_FOUND",
    ),
    Scenario(
        "cancel-queued-pre-label-run",
        "open",
        "cancel_pre_label",
        {"which": "open"},
        ALL,
        expected={"state": "cancelled"},
    ),
    Scenario(
        "cancel-pre-label-on-an-unknown-job",
        "open",
        "cancel_pre_label",
        {"which": "unknown"},
        ALL,
        refusal="JOB_NOT_FOUND",
    ),
    Scenario(
        "abandon-a-run-owned-elsewhere",
        "open",
        "abandon_pre_label",
        {"owner": world_.ELSEWHERE},
        NO_MCP,
        expected={"state": "failed", "error_code": "PRE_LABEL_RUN_ABANDONED", "owner": None},
    ),
    Scenario(
        "abandon-under-a-stale-owner",
        "open",
        "abandon_pre_label",
        {"owner": "inline:elsewhere:4243:1:another-machine"},
        NO_MCP,
        refusal="PRE_LABEL_RUN_STALE",
    ),
    Scenario(
        "ingest-fresh-folder",
        "project",
        "ingest",
        {"folder": "fresh", "project": "known", "batch_name": "first"},
        ALL,
        expected={"processed": 3, "project_assets": 3, "project_batches": 1},
    ),
    Scenario(
        "ingest-duplicate-and-unreadable-files",
        "project",
        "ingest",
        {"folder": "mixed", "project": "known", "batch_name": "first"},
        ALL,
        expected={"processed": 4, "project_assets": 2, "project_batches": 1},
    ),
    Scenario(
        "ingest-nothing-new",
        "open",
        "ingest",
        {"folder": "known", "project": "known", "batch_name": None},
        ALL,
        expected={"processed": 3, "batch": None, "project_assets": 3, "project_batches": 1},
    ),
    Scenario(
        "ingest-into-an-approved-batch",
        "open",
        "ingest",
        {"folder": "fresh", "project": "known", "batch_name": None, "batch": "approved"},
        ALL,
        refusal="BATCH_NOT_EDITABLE",
    ),
    Scenario(
        "ingest-into-an-unknown-batch",
        "open",
        "ingest",
        {"folder": "fresh", "project": "known", "batch_name": None, "batch": "unknown"},
        ALL,
        refusal="BATCH_NOT_FOUND",
    ),
    Scenario(
        "ingest-blank-batch-name",
        "project",
        "ingest",
        {"folder": "fresh", "project": "known", "batch_name": "   "},
        ALL,
        refusal="INVALID_NAME",
    ),
    Scenario(
        "ingest-unknown-project",
        "project",
        "ingest",
        {"folder": "fresh", "project": "unknown", "batch_name": None},
        ALL,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "ingest-video",
        "project",
        "ingest_video",
        {"decoder": "system", "options": {"fps": 2}},
        ALL,
        expected={"frame_count": 8, "cancelled": False},
    ),
    Scenario(
        "ingest-video-window-and-scale",
        "project",
        "ingest_video",
        {
            "decoder": "system",
            "options": {
                "fps": 2,
                "start_seconds": 1,
                "end_seconds": 3,
                "scale": 50,
                "batch_name": "window",
            },
        },
        ALL,
        expected={"frame_count": 4, "batch": {"name": "window", "state": "draft"}},
    ),
    Scenario(
        "ingest-video-ranges",
        "project",
        "ingest_video",
        {
            "decoder": "system",
            "options": {
                "fps": 2,
                "ranges": [
                    {"start_seconds": 2.5},
                    {"start_seconds": 0, "end_seconds": 1},
                    {"start_seconds": 2, "end_seconds": 3},
                ],
            },
        },
        ALL,
        expected={"frame_count": 6, "cancelled": False},
    ),
    Scenario(
        "ingest-video-counted-ranges",
        "project",
        "ingest_video",
        {
            "decoder": "system",
            "options": {
                "ranges": [
                    {"start_seconds": 2, "end_seconds": 4, "count": 5},
                    {"start_seconds": 0, "end_seconds": 1, "count": 3},
                ],
            },
        },
        ALL,
        expected={"frame_count": 8, "cancelled": False},
    ),
    Scenario(
        "ingest-video-whole-clip-count",
        "project",
        "ingest_video",
        {"decoder": "system", "options": {"sample_count": 7}},
        ALL,
        expected={"frame_count": 7, "cancelled": False},
    ),
    Scenario(
        "ingest-video-without-a-decoder",
        "project",
        "ingest_video",
        {"decoder": "missing", "options": {"fps": 2}},
        ALL,
        refusal="VIDEO_DECODER_UNAVAILABLE",
    ),
    Scenario(
        "import-lossless",
        "project",
        "import_dataset",
        {"source": "coco", "lossy": False, "consent": []},
        NO_REST,
        expected={"asset_count": 2, "annotations_written": 3, "schema_version": 1, "losses": []},
    ),
    Scenario(
        "import-lossy-refused",
        "project",
        "import_dataset",
        {"source": "coco", "lossy": True, "consent": []},
        NO_REST,
        refusal="IMPORT_NOT_CONSENTED",
    ),
    Scenario(
        "import-lossy-consent-for-the-wrong-kind",
        "project",
        "import_dataset",
        {"source": "coco", "lossy": True, "consent": ["image"]},
        NO_REST,
        refusal="IMPORT_NOT_CONSENTED",
    ),
    Scenario(
        "import-lossy-consented",
        "project",
        "import_dataset",
        {"source": "coco", "lossy": True, "consent": ["label"]},
        NO_REST,
        expected={"asset_count": 2, "annotations_written": 3},
    ),
    Scenario(
        "import-unknown-format",
        "project",
        "import_dataset",
        {"source": "no-such-format", "lossy": False, "consent": []},
        NO_REST,
        refusal="IMPORT_FORMAT_NOT_FOUND",
    ),
)

SCENARIOS: Final = _CORE + FAMILY_SCENARIOS


QUALITY_BLOCKING: Final = {
    "quality-clean-draft": 0,
    "quality-draft-with-open-work": 1,
    "quality-release": 0,
    "quality-release-for-a-lossy-format": 0,
}


def _surface(
    name: str, world: world_.World, scratch: Path, stack: ExitStack, monkeypatch: pytest.MonkeyPatch
) -> Surface:
    if name == "sdk":
        return DRIVERS["sdk"](world, scratch)
    if name == "rest":
        client = stack.enter_context(rest_client(world, InlineDispatcher()))
        return DRIVERS["rest"](world, scratch, client)
    if name == "cli":
        return DRIVERS["cli"](world, scratch)
    return DRIVERS["mcp"](world, scratch, monkeypatch)


def run_scenario(
    scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Outcome]:
    outcomes: dict[str, Outcome] = {}
    for name in scenario.surfaces:
        base = tmp_path / name
        base.mkdir()
        world = world_.build(base / "ws", scenario.stage)
        if scenario.prepare is not None:
            scenario.prepare(world)
        if scenario.verb == "cancel_job":
            world_.queue_job(world)
        if scenario.verb == "cancel_pre_label":
            world_.queue_pre_label(world)
        if scenario.verb == "abandon_pre_label":
            world_.run_pre_label_elsewhere(world)
        with ExitStack() as stack:
            surface = _surface(name, world, base, stack, monkeypatch)
            outcomes[name] = getattr(surface, scenario.verb)(**scenario.arguments)
    return outcomes


def _at(document: Any, path: str) -> Any:
    for part in path.split("."):
        document = document[int(part)] if isinstance(document, list) else document[part]
    return document


def _without_start(value: Any) -> Any:
    """MCP withholds `start` from a job's `allowed_actions` (docs/content/mcp.md)."""
    if isinstance(value, dict):
        return {
            k: [a for a in v if a != "start"]
            if k == "allowed_actions" and "batch_id" in value
            else _without_start(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [_without_start(v) for v in value]
    return value


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_every_offering_surface_answers_the_same(
    scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = run_scenario(scenario, tmp_path, monkeypatch)
    reference = next(iter(outcomes.values()))

    for name, outcome in outcomes.items():
        if name == "mcp":
            assert outcome == _without_start(reference), f"mcp differs from {next(iter(outcomes))}"
        else:
            assert outcome == reference, f"{name} differs from {next(iter(outcomes))}"
    if scenario.refusal is None:
        assert "ok" in reference, reference
        if scenario.verb.startswith("quality_"):
            report = reference["ok"]["report"]
            assert report["version"] == 1
            assert report["counts"]["blocking"] == QUALITY_BLOCKING[scenario.name]
        for key, value in scenario.expected.items():
            assert _at(reference["ok"], key) == value, (key, reference)
    else:
        assert reference["refused"]["code"] == scenario.refusal, reference


def test_the_cli_declines_an_unconfirmed_delete_by_aborting_its_prompt(tmp_path: Path) -> None:
    world = world_.build(tmp_path / "ws", "open")

    result = cli_run(world.root, "batch", "delete", str(world.batch_id))

    assert result.exit_code == 1
    assert "Aborted" in result.output
    assert Cli(world, tmp_path).batch_add_assets("open", [0])["refused"]["code"] == (
        "BATCH_NOT_EDITABLE"
    )


def _checked_everywhere(
    world: world_.World, format_name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Outcome]:
    outcomes: dict[str, Outcome] = {}
    for name in ALL:
        scratch = tmp_path / name
        scratch.mkdir()
        with ExitStack() as stack:
            outcomes[name] = _surface(name, world, scratch, stack, monkeypatch).export_check(
                format_name
            )
    return outcomes


def test_a_lossy_format_asks_on_every_surface_for_the_attributes_it_drops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "released")
    outcomes = _checked_everywhere(world, "ultralytics", tmp_path, monkeypatch)

    for outcome in outcomes.values():
        report = outcome["ok"]["report"]
        assert report["compatible"] and report["consent_required"]
        assert report["uncarried"] == ["attributes"]


def test_a_lossy_format_asks_nothing_on_any_surface_of_a_release_it_carries_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture = Fixture(tmp_path, classes=(SHIP,))
    fixture.label(
        {
            0: [
                Annotation(
                    asset_id=uuid4(),
                    label_class="ship",
                    schema_version=1,
                    geometry=ROTATED,
                    provenance="human",
                )
            ]
        }
    )
    release_id = fixture.publish(world_.TAG)
    fixture.close()
    world = world_.World(tmp_path / "ws", release_id=release_id)

    outcomes = _checked_everywhere(world, "yolo-obb", tmp_path, monkeypatch)

    for outcome in outcomes.values():
        report = outcome["ok"]["report"]
        assert report["compatible"] and not report["consent_required"]
        assert report["format_is_lossy"] and report["uncarried"] == []


def _three_class_world(tmp_path: Path) -> world_.World:
    names = ("car", "person", "truck")
    fixture = Fixture(
        tmp_path,
        classes=tuple(LabelClass(name=one, geometries=(GeometryType.BBOX,)) for one in names),
    )

    def box(name: str, x: float) -> Annotation:
        return Annotation(
            asset_id=uuid4(),
            label_class=name,
            schema_version=1,
            geometry=BboxGeometry(x=x, y=4, width=8, height=8),
            provenance="human",
        )

    fixture.label({0: [box("car", 4), box("person", 20)], 1: [box("truck", 36)]})
    release_id = fixture.publish(world_.TAG)
    fixture.close()
    return world_.World(tmp_path / "ws", release_id=release_id)


@pytest.mark.parametrize(
    ("selection", "exported", "excluded"),
    [
        ({"exclude": ["person"]}, ["car", "truck"], ["person"]),
        ({"include": ["truck", "car"]}, ["car", "truck"], ["person"]),
    ],
    ids=["exclude", "include"],
)
def test_every_surface_writes_the_same_selected_classes_and_reports_them_alike(
    selection: dict[str, list[str]],
    exported: list[str],
    excluded: list[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    world = _three_class_world(tmp_path)
    checks: dict[str, Outcome] = {}
    exports: dict[str, Outcome] = {}
    for name in ALL:
        scratch = tmp_path / name
        scratch.mkdir()
        with ExitStack() as stack:
            surface = _surface(name, world, scratch, stack, monkeypatch)
            checks[name] = surface.export_check("ultralytics", **selection)
            exports[name] = surface.export("ultralytics", allow_lossy=True, **selection)

    reference = checks["sdk"]["ok"]["report"]["class_selection"]
    assert reference["exported_classes"] == exported
    assert [one["name"] for one in reference["excluded_classes"]] == excluded
    assert (reference["removed_annotations"], reference["affected_assets"]) == (1, 1)
    for name in ALL:
        assert checks[name] == checks["sdk"], f"{name} check differs from sdk"
        assert exports[name] == exports["sdk"], f"{name} export differs from sdk"
        written = exports[name]["ok"]["files"]["visionset-export-report.json"]
        assert written["class_selection"] == reference
        assert written["report_version"] == 5
