"""The jobs family keeps its entities apart, and its documented differences hold (#1627)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call as mcp_call
from tests.surfaces import _world as world_
from tests.surfaces._drivers import DRIVERS
from tests.surfaces._scenario import ALL, Scenario
from tests.surfaces.families import jobs
from tests.surfaces.test_cross_surface_parity import _without_start, run_scenario

BY_NAME = {scenario.name: scenario for scenario in jobs.SCENARIOS}


def _sub(base: Path, name: str) -> Path:
    directory = base / name
    directory.mkdir()
    return directory


def _reference(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    outcomes = run_scenario(BY_NAME[name], tmp_path, monkeypatch)
    reference = outcomes["sdk" if "sdk" in outcomes else "rest"]
    for name, outcome in outcomes.items():
        expected = _without_start(reference) if name == "mcp" else reference
        assert outcome == expected, (name, outcomes)
    return reference


def test_next_pending_names_each_asset_once_and_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("job-next-all", tmp_path, monkeypatch)["ok"]

    assert [item["id"] for item in found["items"]] == ["<asset-0>", "<asset-1>", "<asset-2>"]
    assert found["total"] == 3


def test_next_pending_leaves_out_the_asset_that_was_settled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("job-next-skips-settled-assets", tmp_path, monkeypatch)["ok"]

    assert [item["id"] for item in found["items"]] == ["<asset-0>", "<asset-2>"]


def test_marking_another_asset_would_change_the_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marked = _reference("job-mark-skipped", _sub(tmp_path, "one"), monkeypatch)
    world = world_.build((tmp_path / "other").joinpath("ws"), "open")
    wrong = DRIVERS["sdk"](world, tmp_path / "other").job_mark("job", 2, "skipped")

    assert marked["ok"]["asset"] == "<asset-1>"
    assert wrong["ok"]["asset"] == "<asset-2>"
    assert wrong != marked


def test_a_mark_in_the_same_job_changes_only_that_jobs_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("job-mark-skipped", tmp_path, monkeypatch)["ok"]

    assert found["after"] == jobs._counts(skipped=1, unannotated=2)


def test_a_launched_run_is_the_run_the_job_afterwards_remembers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("prelabel-batch-open", tmp_path, monkeypatch)["ok"]

    (launched,) = found["launched"]
    (job,) = found["jobs"]
    assert launched["job"] == job["id"] == "<job>"
    assert launched["run"] == job["pre_label_run"]["job_id"]
    assert job["pre_label_run"]["annotation_job_id"] == "<job>"


def test_a_project_launch_pairs_each_run_with_its_own_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("prelabel-project-every-open-batch", tmp_path, monkeypatch)["ok"]

    runs = {item["job"]: item["run"] for item in found["launched"]}
    remembered = {job["id"]: job["pre_label_run"]["job_id"] for job in found["jobs"]}
    assert set(runs) == {"<job>", "<second-job>"}
    assert len(set(runs.values())) == 2
    assert runs == remembered
    assert {item["batch"] for item in found["launched"]} == {"<batch>", "<second>"}


def test_a_named_batch_leaves_the_other_batch_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = _reference("prelabel-project-one-named-batch", tmp_path, monkeypatch)["ok"]

    (launched,) = found["launched"]
    untouched, labeled = found["jobs"]
    assert launched["batch"] == "<second>"
    assert untouched["id"] == "<job>" and untouched["pre_label_run"] is None
    assert labeled["id"] == "<second-job>" and labeled["pre_label_run"]["state"] == "succeeded"


def test_joining_a_live_run_names_that_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    batch = _reference("prelabel-batch-joins-a-live-run", _sub(tmp_path, "batch"), monkeypatch)[
        "ok"
    ]
    job = _reference("prelabel-job-joins-a-live-run", _sub(tmp_path, "job"), monkeypatch)["ok"]

    assert batch["launched"] == [{"job": "<job>", "joined": True, "run": "<run>"}]
    assert job["launched"] == [{"run": "<run>"}]


def _run(scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    return run_scenario(scenario, tmp_path, monkeypatch)


def test_mcp_completes_a_job_nobody_started_and_the_others_refuse_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = Scenario(
        "complete-a-pending-job",
        "schema",
        "job_complete",
        {"job": "job"},
        ALL,
        prepare=jobs._chain(jobs._pending, jobs._settled),
    )

    outcomes = _run(scenario, tmp_path, monkeypatch)

    for door in ("sdk", "rest", "cli"):
        assert outcomes[door]["refused"]["code"] == "INVALID_TRANSITION", door
    assert outcomes["mcp"]["ok"]["after"]["state"] == "completed"
    assert outcomes["mcp"]["ok"]["job"]["state"] == "completed"


def test_mcp_reports_that_its_complete_started_the_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "schema")
    jobs._chain(jobs._pending, jobs._settled)(world)
    DRIVERS["mcp"](world, tmp_path, monkeypatch)

    found = mcp_call("complete_job", job_id=str(world.job_id)).structured_content

    assert found is not None and found["job_started"] is True and found["state"] == "completed"


def test_mcp_withholds_the_start_action_the_other_surfaces_offer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "schema")
    jobs._pending(world)
    DRIVERS["mcp"](world, tmp_path, monkeypatch)

    over_mcp = mcp_call("get_job", job_id=str(world.job_id)).structured_content
    over_cli = json.loads(cli_run(world.root, "job", "show", str(world.job_id), "--json").stdout)

    assert over_mcp is not None
    assert "start" in over_cli["allowed_actions"]
    assert "start" not in over_mcp["allowed_actions"]
    assert [a for a in over_cli["allowed_actions"] if a != "start"] == over_mcp["allowed_actions"]


def test_pre_labeled_is_never_a_mark_and_only_the_cli_says_so_before_asking(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = Scenario(
        "mark-pre-labeled",
        "open",
        "job_mark",
        {"job": "job", "asset": 0, "progress": "pre_labeled"},
        ("sdk", "rest", "mcp"),
    )
    outcomes = _run(scenario, _sub(tmp_path, "doors"), monkeypatch)
    world = world_.build(tmp_path / "cli" / "ws", "open")

    assert {door: o["refused"]["code"] for door, o in outcomes.items()} == dict.fromkeys(
        ("sdk", "rest", "mcp"), "INVALID_TRANSITION"
    )
    result = cli_run(
        world.root,
        "job",
        "mark",
        str(world.job_id),
        str(world.assets[0]),
        "--progress",
        "pre_labeled",
        "--json",
    )
    assert result.exit_code == 2


def test_a_count_below_one_is_refused_by_each_transport_before_the_kernel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = world_.build(tmp_path / "ws", "open")
    cli = cli_run(world.root, "job", "next", str(world.job_id), "--count", "0", "--json")
    DRIVERS["mcp"](world, tmp_path, monkeypatch)
    over_mcp = mcp_call("next_pending_assets", job_id=str(world.job_id), count=0)

    over_rest = _run(
        Scenario("count-zero", "open", "job_next", {"job": "job", "count": 0}, ("rest",)),
        _sub(tmp_path, "rest"),
        monkeypatch,
    )["rest"]

    assert cli.exit_code == 2
    assert over_mcp.is_error
    assert "refused" in over_rest
