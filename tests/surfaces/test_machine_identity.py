"""The machine family's comparisons can tell one entity, token or workspace from another (#1627)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.surfaces import _world as world_
from tests.surfaces._scenario import Scenario
from tests.surfaces._surfaces import Names, scrub
from tests.surfaces.families import machine
from tests.surfaces.test_cross_surface_parity import run_scenario

from visionset.kernel.services import TokenService, WorkspaceService

_BY_NAME = {scenario.name: scenario for scenario in machine.SCENARIOS}


def _sdk(scenario: Scenario, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict:
    tmp_path.mkdir()
    only = Scenario(**{**scenario.__dict__, "surfaces": ("sdk",)})
    return run_scenario(only, tmp_path, monkeypatch)["sdk"]


def test_an_inspected_plan_names_the_project_it_was_read_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _sdk(_BY_NAME["machine-inspect-lossless"], tmp_path / "run", monkeypatch)["ok"]
    other = "00000000-0000-4000-8000-000000000001"

    assert plan["project_id"] == "<project>"
    assert scrub({"project_id": other}, Names({}))["project_id"] != plan["project_id"]


def test_revoking_one_token_is_not_revoking_another(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    revoke = _BY_NAME["machine-token-revoke"]
    ci = _sdk(revoke, tmp_path / "a", monkeypatch)
    ops = _sdk(
        Scenario(**{**revoke.__dict__, "arguments": {"name": "ops", "confirm": True}}),
        tmp_path / "b",
        monkeypatch,
    )

    assert ci != ops
    assert ci["ok"]["token"]["name"] == "ci"
    assert [t["revoked"] for t in ci["ok"]["tokens"]] == [True, True]
    assert [t["revoked"] for t in ops["ok"]["tokens"]] == [False, True]


def test_an_unconfirmed_revoke_leaves_every_token_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outcome = _sdk(
        _BY_NAME["machine-token-revoke-without-confirmation"], tmp_path / "run", monkeypatch
    )

    assert outcome["refused"]["code"] == "CONFIRMATION_REQUIRED"
    assert outcome["after"] == [
        {"name": "ci", "revoked": False},
        {"name": "ops", "revoked": True},
    ]


def test_a_restored_workspace_reads_back_what_the_backup_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    restore = _BY_NAME["machine-restore-a-backup"]
    full = _sdk(restore, tmp_path / "full", monkeypatch)
    bare = _sdk(Scenario(**{**restore.__dict__, "stage": "empty"}), tmp_path / "bare", monkeypatch)

    assert full["ok"]["projects"] == ["road-signs"]
    assert bare["ok"]["projects"] == []
    assert full != bare


def test_a_backup_lists_the_blobs_it_holds_by_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup = _BY_NAME["machine-backup-writes-a-verifiable-copy"]
    full = _sdk(backup, tmp_path / "full", monkeypatch)["ok"]
    bare = _sdk(Scenario(**{**backup.__dict__, "stage": "empty"}), tmp_path / "bare", monkeypatch)[
        "ok"
    ]

    assert len([e for e in full["entries"] if e.startswith("blobs/")]) >= world_.IMAGES
    assert bare["entries"] != full["entries"]


@pytest.mark.parametrize("kind", ["occupied", "existing"])
def test_the_cli_refuses_init_with_the_message_the_sdk_raises(tmp_path: Path, kind: str) -> None:
    world = world_.build(tmp_path / "ws", "empty")
    target = machine._init_target(world, tmp_path, kind)

    with pytest.raises(Exception) as raised:
        WorkspaceService.init(target)
    result = machine._invoke("init", str(target))

    assert result.exit_code == 1
    assert f"Error: {raised.value}" in result.stderr


def test_the_cli_refuses_an_unknown_token_with_the_message_the_sdk_raises(tmp_path: Path) -> None:
    world = world_.build(tmp_path / "ws", "empty")
    with machine._workspace(world.root) as workspace, pytest.raises(Exception) as raised:
        TokenService(workspace).get_by_name("ghost")

    result = machine._invoke("token", "revoke", "ghost", "--yes", "--workspace", str(world.root))

    assert result.exit_code == 1
    assert str(raised.value) in result.stderr
