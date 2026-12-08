"""The SDK, REST, the CLI and MCP agree on what the same workflow does, and on what it refuses.

Each row of ``SCENARIOS`` is one operation with one input, run on a fresh workspace per
surface that offers it. Ids, timestamps and paths are scrubbed; what is compared is the data
a client reads and the code and detail it branches on. A refusal is a result too, so a row
says which code every surface must answer with.

An operation a surface does not offer is a named row in ``NOT_OFFERED``, asserted against the
real command tree or tool list, so giving one a surface fails a test until the row is moved
into ``SCENARIOS`` on purpose.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from uuid import uuid4

import pytest
import typer.main
from tests.formats.test_obb_export import ROTATED, SHIP
from tests.formats.test_ultralytics import Fixture
from tests.mcp._flow import tool_names
from tests.server._jobs import InlineDispatcher
from tests.surfaces import _world as world_
from tests.surfaces._surfaces import Cli, Mcp, Outcome, Rest, Sdk, Surface, rest_client

from visionset.cli.main import app
from visionset.kernel.domain import Annotation
from visionset.server.main import create_app

ALL: Final = ("sdk", "rest", "cli", "mcp")
NO_CLI: Final = ("sdk", "rest", "mcp")
KERNEL_AND_HTTP: Final = ("sdk", "rest")
NO_REST: Final = ("sdk", "cli", "mcp")

SIGN = world_.SIGN
LANE = world_.LANE
BOX = {"type": "bbox", "x": 1.0, "y": 2.0, "width": 10.0, "height": 8.0}
OCCLUDED = {"occluded": False}


@dataclass(frozen=True)
class Scenario:
    name: str
    stage: str
    verb: str
    arguments: dict[str, Any]
    surfaces: tuple[str, ...]
    refusal: str | None = None
    expected: dict[str, Any] = field(default_factory=dict)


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


SCENARIOS: Final = (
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
        NO_CLI,
    ),
    Scenario(
        "batch-of-existing-assets",
        "open",
        "batch_create",
        {"name": "curated", "project": "known", "assets": [0, 1]},
        NO_CLI,
        expected={"asset_count": 2, "state": "draft"},
    ),
    Scenario(
        "batch-unknown-project",
        "schema",
        "batch_create",
        {"name": "curated", "project": "unknown", "assets": []},
        NO_CLI,
        refusal="PROJECT_NOT_FOUND",
    ),
    Scenario(
        "batch-unknown-asset",
        "open",
        "batch_create",
        {"name": "curated", "project": "known", "assets": [None]},
        NO_CLI,
        refusal="ASSET_NOT_FOUND",
    ),
    Scenario(
        "batch-blank-name",
        "schema",
        "batch_create",
        {"name": "   ", "project": "known", "assets": []},
        NO_CLI,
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
    Scenario("quality-clean-draft", "promoted", "quality_dataset", {}, ALL),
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
        return Sdk(world, scratch)
    if name == "rest":
        client = stack.enter_context(rest_client(world, InlineDispatcher()))
        return Rest(world, scratch, client)
    if name == "cli":
        return Cli(world, scratch)
    return Mcp(world, scratch, monkeypatch)


def run_scenario(
    scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Outcome]:
    outcomes: dict[str, Outcome] = {}
    for name in scenario.surfaces:
        base = tmp_path / name
        base.mkdir()
        world = world_.build(base / "ws", scenario.stage)
        if scenario.verb == "cancel_job":
            world_.queue_job(world)
        if scenario.verb == "cancel_pre_label":
            world_.queue_pre_label(world)
        with ExitStack() as stack:
            surface = _surface(name, world, base, stack, monkeypatch)
            outcomes[name] = getattr(surface, scenario.verb)(**scenario.arguments)
    return outcomes


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_every_offering_surface_answers_the_same(
    scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcomes = run_scenario(scenario, tmp_path, monkeypatch)
    reference = outcomes["sdk"]

    for name, outcome in outcomes.items():
        assert outcome == reference, f"{name} differs from sdk"
    if scenario.refusal is None:
        assert "ok" in reference, reference
        if scenario.verb.startswith("quality_"):
            report = reference["ok"]["report"]
            assert report["version"] == 1
            assert report["counts"]["blocking"] == QUALITY_BLOCKING[scenario.name]
        for key, value in scenario.expected.items():
            assert reference["ok"][key] == value, (key, reference)
    else:
        assert reference["refused"]["code"] == scenario.refusal, reference


def _cli_paths() -> set[tuple[str, ...]]:
    found: set[tuple[str, ...]] = set()

    def walk(command: Any, path: tuple[str, ...]) -> None:
        for name, child in getattr(command, "commands", {}).items():
            found.add((*path, name))
            walk(child, (*path, name))

    walk(typer.main.get_command(app), ())
    return found


def _cli_has(*words: str) -> bool:
    return any(word in segment for path in _cli_paths() for segment in path for word in words)


@dataclass(frozen=True)
class Gap:
    probe: Callable[[], bool]
    reason: str
    doc: str
    limit: str


def _rest_paths() -> set[str]:
    return {getattr(route, "path", "") for route in create_app().routes}


NOT_OFFERED: Final[dict[tuple[str, str], Gap]] = {
    ("batch_create", "cli"): Gap(
        lambda: ("batch", "create") in _cli_paths(),
        "the CLI opens batches by ingest; creating one directly is an API and MCP step",
        "batches.md",
        "There is no `batch create`",
    ),
    ("cancel_job", "cli"): Gap(
        lambda: any(
            "cancel" in segment
            for path in _cli_paths() - {("job", "cancel-pre-label")}
            for segment in path
        ),
        "the CLI has no background-job commands; it cancels a pre-labeling run by its job only",
        "surfaces.md",
        "The CLI and MCP cancel only pre-labeling runs.",
    ),
    ("cancel_job", "mcp"): Gap(
        lambda: any("cancel" in name for name in set(tool_names()) - {"cancel_pre_label"}),
        "background jobs are followed and stopped by a browser or a REST client, not a tool call",
        "surfaces.md",
        "The CLI and MCP cancel only pre-labeling runs.",
    ),
    ("import_dataset", "rest"): Gap(
        lambda: any("import" in path and "video-import" not in path for path in _rest_paths()),
        "a server-side path route would give every token holder an arbitrary-directory read",
        "surfaces.md",
        "No dataset import over REST or in the browser.",
    ),
}
"""Each known gap: the probe that finds the entry point if someone adds it, why it is absent,
and the sentence in the docs that states the limit."""

DRIVERS: Final = {"sdk": Sdk, "rest": Rest, "cli": Cli, "mcp": Mcp}


@pytest.mark.parametrize("gap", NOT_OFFERED, ids=lambda g: f"{g[0]}-on-{g[1]}")
def test_a_known_gap_has_no_entry_point(gap: tuple[str, str]) -> None:
    assert not NOT_OFFERED[gap].probe(), (
        f"{gap[1]} now offers {gap[0]}: move it from NOT_OFFERED into the scenarios that cover it"
    )


def test_the_gaps_are_exactly_the_verbs_no_scenario_runs_on_a_surface() -> None:
    verbs = {scenario.verb for scenario in SCENARIOS}
    covered = {(s.verb, surface) for s in SCENARIOS for surface in s.surfaces}
    uncovered = {(verb, surface) for verb in verbs for surface in ALL} - covered

    assert uncovered == set(NOT_OFFERED)
    for verb, surface in covered | uncovered:
        assert hasattr(DRIVERS[surface], verb) is ((verb, surface) in covered)


DOCS: Final = Path(__file__).resolve().parents[2] / "docs" / "content"


@pytest.mark.parametrize("gap", NOT_OFFERED, ids=lambda g: f"{g[0]}-on-{g[1]}")
def test_a_known_gap_has_a_reason_and_the_docs_state_the_limit(gap: tuple[str, str]) -> None:
    entry = NOT_OFFERED[gap]

    assert entry.reason.strip(), f"{gap} has no reason"
    assert entry.limit in (DOCS / entry.doc).read_text(encoding="utf-8"), (
        f"{entry.doc} no longer states the limit for {gap}: {entry.limit!r}"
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
