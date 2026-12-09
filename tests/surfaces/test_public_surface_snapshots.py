"""The public SDK, CLI and MCP surfaces match their committed snapshots.

A change to a name, a parameter, a type or a default that users call, or to the shape of an
MCP result or a `--json` document, fails here until the snapshot is regenerated, which puts
the change in the diff for review. The policy a change is
judged by is `docs/content/compatibility.md`.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "export_public_surface.py"

REGENERATE = (
    "The public {surface} surface changed. If that is intended, regenerate the snapshot with "
    "`uv run python scripts/export_public_surface.py`, add a changelog.d/ fragment, and, if the "
    "change removes, renames or narrows something, follow the policy in "
    "docs/content/compatibility.md."
)


@pytest.fixture(scope="module")
def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_public_surface", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _golden(script: ModuleType, surface: str) -> Path:
    return script.OUTPUT_DIR / f"{surface}.json"


@pytest.mark.parametrize("surface", ["sdk", "cli", "mcp", "mcp_outputs", "cli_json"])
def test_the_surface_matches_its_committed_snapshot(script: ModuleType, surface: str) -> None:
    committed = _golden(script, surface).read_text(encoding="utf-8")

    assert script.render(surface) == committed, REGENERATE.format(surface=surface.upper())


def _load(script: ModuleType, surface: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(_golden(script, surface).read_text(encoding="utf-8"))
    return loaded


def test_the_sdk_snapshot_is_not_empty_and_names_known_entry_points(script: ModuleType) -> None:
    sdk = _load(script, "sdk")

    assert {"BatchService", "ProjectService", "ReleaseService", "WorkspaceService"} <= set(
        sdk["services"]
    )
    assert "approve" in sdk["services"]["BatchService"]["members"]
    assert "ProjectNotFound" in sdk["error_classes"]
    assert sdk["error_codes"]["ProjectNotFound"] == "PROJECT_NOT_FOUND"
    assert {"error_code", "error_detail"} <= set(sdk["error_code_functions"])


def test_the_cli_snapshot_is_not_empty_and_names_known_commands(script: ModuleType) -> None:
    commands = _load(script, "cli")["commands"]

    assert {
        "init",
        "ingest",
        "export",
        "project create",
        "batch approve",
        "release publish",
    } <= set(commands)
    project_create = {p["name"]: p for p in commands["project create"]["parameters"]}
    assert "--workspace" in project_create["workspace"]["opts"]


def test_the_mcp_snapshot_is_not_empty_and_names_known_tools(script: ModuleType) -> None:
    tools = _load(script, "mcp")["tools"]

    assert {"create_project", "create_batch", "export_release", "delete_batch"} <= set(tools)
    assert tools["delete_batch"]["destructive"] is True
    assert tools["create_batch"]["destructive"] is False
    assert "properties" in tools["create_batch"]["input_schema"]


def test_the_script_check_passes() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
