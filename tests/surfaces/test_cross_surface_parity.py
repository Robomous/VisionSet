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

import pytest
import typer.main
from tests.mcp._flow import tool_names
from tests.server._jobs import InlineDispatcher
from tests.surfaces import _world as world_
from tests.surfaces._surfaces import Cli, Mcp, Outcome, Rest, Sdk, Surface, rest_client

from visionset.cli.main import app

ALL: Final = ("sdk", "rest", "cli", "mcp")
NO_CLI: Final = ("sdk", "rest", "mcp")
KERNEL_AND_HTTP: Final = ("sdk", "rest")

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
    Scenario("annotation-valid", "open", "annotation_add", {"items": [_label()]}, NO_CLI),
    Scenario(
        "annotation-two-assets",
        "open",
        "annotation_add",
        {"items": [_label(0), _label(1)]},
        NO_CLI,
    ),
    Scenario(
        "annotation-unknown-class",
        "open",
        "annotation_add",
        {"items": [_label(label_class="boat")]},
        NO_CLI,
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
        NO_CLI,
        refusal="DISALLOWED_GEOMETRY",
    ),
    Scenario(
        "annotation-missing-attribute",
        "open",
        "annotation_add",
        {"items": [_label(attributes={})]},
        NO_CLI,
        refusal="MISSING_REQUIRED_ATTRIBUTE",
    ),
    Scenario(
        "annotation-one-bad-refuses-all",
        "open",
        "annotation_add",
        {"items": [_label(0), _label(1, label_class="boat")]},
        NO_CLI,
        refusal="LABEL_CLASS_NOT_IN_SCHEMA",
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


NOT_OFFERED: Final[dict[tuple[str, str], Callable[[], bool]]] = {
    ("batch_create", "cli"): lambda: ("batch", "create") in _cli_paths(),
    ("annotation_add", "cli"): lambda: _cli_has("annotat"),
    ("cancel_job", "cli"): lambda: _cli_has("cancel"),
    ("cancel_job", "mcp"): lambda: any("cancel" in name for name in tool_names()),
}
"""Each known gap, and the probe that finds the entry point if someone adds it."""

DRIVERS: Final = {"sdk": Sdk, "rest": Rest, "cli": Cli, "mcp": Mcp}


@pytest.mark.parametrize("gap", NOT_OFFERED, ids=lambda g: f"{g[0]}-on-{g[1]}")
def test_a_known_gap_has_no_entry_point(gap: tuple[str, str]) -> None:
    assert not NOT_OFFERED[gap](), (
        f"{gap[1]} now offers {gap[0]}: move it from NOT_OFFERED into the scenarios that cover it"
    )


def test_the_gaps_are_exactly_the_verbs_no_scenario_runs_on_a_surface() -> None:
    verbs = {scenario.verb for scenario in SCENARIOS}
    covered = {(s.verb, surface) for s in SCENARIOS for surface in s.surfaces}
    uncovered = {(verb, surface) for verb in verbs for surface in ALL} - covered

    assert uncovered == set(NOT_OFFERED)
    for verb, surface in covered | uncovered:
        assert hasattr(DRIVERS[surface], verb) is ((verb, surface) in covered)
