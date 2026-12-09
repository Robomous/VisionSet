"""A connection or background-job scenario's outcome says which entity it acted on.

The cross-surface comparison is only as strong as the references in an outcome: a surface that
deleted, downloaded or read the wrong connection, or listed runs out of order, must not compare
equal to one that did not.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import run as cli_run
from tests.surfaces import _world as world_
from tests.surfaces.families import connections
from tests.surfaces.test_cross_surface_parity import SCENARIOS, run_scenario

BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


def _once(
    scenario_name: str,
    surface: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    **arguments: Any,
) -> Any:
    scenario = BY_NAME[scenario_name]
    only = replace(scenario, surfaces=(surface,), arguments={**scenario.arguments, **arguments})
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run_scenario(only, tmp_path, monkeypatch)[surface]["ok"]


def test_a_read_names_the_connection_it_answered_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    web = _once("connection-get", "sdk", tmp_path / "web", monkeypatch)
    det = _once("connection-get", "sdk", tmp_path / "det", monkeypatch, ref="det")

    assert web["answered"]["id"] == "<connection-web>"
    assert det["answered"]["id"] == "<connection-det>"
    assert web != det


@pytest.mark.parametrize("surface", ["sdk", "rest", "cli", "mcp"])
def test_a_delete_names_the_connection_that_left_and_keeps_the_other(
    surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _once("connection-delete", surface, tmp_path, monkeypatch)

    assert done["removed"] == {"name": "det", "id": "<connection-det>"}
    assert [one["id"] for one in done["stored"]] == ["<connection-web>"]


def test_a_delete_of_the_other_connection_does_not_compare_equal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    right = _once("connection-delete", "sdk", tmp_path / "right", monkeypatch)
    wrong = _once("connection-delete", "sdk", tmp_path / "wrong", monkeypatch, ref="web")

    assert right != wrong


@pytest.mark.parametrize("surface", ["rest", "cli", "mcp"])
def test_a_download_sets_up_the_connection_it_named_and_not_the_other(
    surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _once("connection-download", surface, tmp_path, monkeypatch)

    assert done["connection"] == "<connection-det>"
    states = {one["id"]: one["setup_state"] for one in done["stored"]}
    assert states == {"<connection-det>": "ready", "<connection-web>": "ready"}
    ready = next(one for one in done["stored"] if one["id"] == "<connection-det>")
    assert ready["capabilities"] == ["text_detect"]


def test_a_download_before_and_after_differ_in_what_the_connection_declares(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = _once("connection-get", "sdk", tmp_path / "before", monkeypatch, ref="det")
    before_actions = before["answered"]["allowed_actions"]
    after = _once("connection-download", "rest", tmp_path / "after", monkeypatch)
    after_actions = next(c for c in after["stored"] if c["id"] == "<connection-det>")[
        "allowed_actions"
    ]

    assert "check_integrity" not in before_actions
    assert "check_integrity" in after_actions


def test_the_cli_delete_has_no_json_so_a_refusal_is_its_exit_code_and_nothing_removed(
    tmp_path: Path,
) -> None:
    scenario = BY_NAME["connection-delete-unknown"]
    world = world_.build(tmp_path / "ws", scenario.stage)
    assert scenario.prepare is not None
    scenario.prepare(world)

    refused = cli_run(world.root, "inference", "delete", connections.UNKNOWN, "--yes")

    assert refused.exit_code == 1
    assert [c["name"] for c in connections._stored(world)] == ["det"]


def test_an_unconfirmed_mcp_delete_removes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.surfaces._drivers import DRIVERS

    scenario = BY_NAME["connection-delete-unconfirmed-mcp"]
    world = world_.build(tmp_path / "ws", scenario.stage)
    assert scenario.prepare is not None
    scenario.prepare(world)

    outcome = DRIVERS["mcp"](world, tmp_path, monkeypatch).connection_delete("det", confirm=False)

    assert outcome["refused"]["code"] == "CONFIRMATION_REQUIRED"
    assert [c["name"] for c in connections._stored(world)] == ["det"]


@pytest.mark.parametrize("surface", ["rest", "cli"])
def test_the_queue_lists_newest_first_and_names_each_run(
    surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    done = _once("background-job-list", surface, tmp_path, monkeypatch)

    assert [one["id"] for one in done["items"]] == [
        "<bg-queued>",
        "<bg-gone>",
        "<bg-bare>",
        "<bg-failed>",
        "<bg-done>",
    ]
    assert done["total"] == 5


@pytest.mark.parametrize("surface", ["rest", "cli"])
def test_a_job_and_its_artifact_are_the_ones_asked_for(
    surface: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    got = _once("background-job-get", surface, tmp_path / "got", monkeypatch)
    failed = _once("background-job-get", surface, tmp_path / "failed", monkeypatch, which="failed")
    file = _once("background-job-artifact", surface, tmp_path / "file", monkeypatch)

    assert got["job"]["id"] == "<bg-done>"
    assert failed["job"]["id"] == "<bg-failed>"
    assert got != failed
    assert file["job"] == "<bg-done>"
    assert file["bytes"] == len(connections.ARCHIVE)
