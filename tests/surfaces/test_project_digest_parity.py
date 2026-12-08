"""A project listing carries the same digest at every door that lists projects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import World, build

from visionset.kernel.services import TokenService, WorkspaceService


def _rest(world: World) -> dict[str, Any]:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create("parity").secret
    finally:
        workspace.close()
    with TestClient(
        served_app(world.root), headers={"Authorization": f"Bearer {secret}"}
    ) as client:
        page: dict[str, Any] = client.get("/projects").json()
    return page


def _cli(world: World) -> dict[str, Any]:
    result = cli_run(world.root, "project", "list", "--json")
    assert result.exit_code == 0, result.output
    page: dict[str, Any] = json.loads(result.stdout)
    return page


def _mcp(world: World) -> dict[str, Any]:
    result = call("list_projects")
    assert not result.is_error
    assert result.structured_content is not None
    return result.structured_content


@pytest.mark.parametrize("stage", ["schema", "open", "released"])
def test_every_door_lists_the_digest_rest_does(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    world = build(tmp_path / "ws", stage)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    digests = {
        door: [item["digest"] for item in listing(world)["items"]]
        for door, listing in {"rest": _rest, "cli": _cli, "mcp": _mcp}.items()
    }

    assert len(digests["rest"]) == 1
    assert digests["cli"] == digests["rest"]
    assert digests["mcp"] == digests["rest"]
