"""Behaviours REST, the CLI and MCP must answer identically, compared across the three.

A default, an inverted range, an origin that was never proposed and a draft nobody
started: each is one operation with one outcome, and what differs per surface is
only the transport (HTTP status, exit code, envelope).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import typer.main
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call as mcp_call
from tests.mcp._flow import tool_schemas
from tests.server._api import served_app
from tests.surfaces import _world as world_

from visionset.cli.main import app
from visionset.kernel.services import WORKSPACE_ENV_VAR, TokenService, WorkspaceService
from visionset.kernel.services.job_service import NEXT_PENDING_DEFAULT


@pytest.fixture()
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> world_.World:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    built = world_.build(tmp_path / "ws", "open")
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(built.root))
    return built


@pytest.fixture()
def client(world: world_.World) -> TestClient:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create("parity").secret
    finally:
        workspace.close()
    return TestClient(served_app(world.root), headers={"Authorization": f"Bearer {secret}"})


def _mcp_code(result: Any) -> str | None:
    assert not result.is_error, result.content
    body = result.structured_content
    assert body is not None
    return body["error"]["code"] if "error" in body else None


def _cli_code(result: Any) -> str | None:
    if result.exit_code == 0:
        return None
    return json.loads(result.stdout)["error"]["code"]


def test_the_next_assets_default_is_the_kernel_s_on_every_surface(
    world: world_.World, client: TestClient
) -> None:
    openapi = client.get("/openapi.json").json()
    parameters = openapi["paths"]["/jobs/{job_id}/next"]["get"]["parameters"]
    rest = next(one for one in parameters if one["name"] == "n")["schema"]["default"]

    mcp = tool_schemas()["next_pending_assets"].input_schema["properties"]["count"]["default"]

    root = typer.main.get_command(app)
    option = root.commands["job"].commands["next"].params  # type: ignore[attr-defined]
    cli = next(one for one in option if one.name == "count").default

    assert rest == mcp == cli == NEXT_PENDING_DEFAULT


def test_an_unspecified_count_hands_out_the_same_number_on_every_surface(
    world: world_.World, client: TestClient
) -> None:
    job = str(world.job_id)
    expected = min(NEXT_PENDING_DEFAULT, len(world.assets))
    rest = client.get(f"/jobs/{job}/next").json()["items"]
    cli = json.loads(cli_run(world.root, "job", "next", job, "--json").stdout)["items"]
    mcp = mcp_call("next_pending_assets", job_id=job).structured_content["items"]  # type: ignore[index]
    assert [a["id"] for a in rest] == [a["id"] for a in cli] == [a["id"] for a in mcp]
    assert len(rest) == expected


def test_an_inverted_sequence_range_is_the_same_coded_refusal(
    world: world_.World, client: TestClient
) -> None:
    job, source, connection = str(world.job_id), str(uuid4()), str(uuid4())
    answer = client.post(
        f"/jobs/{job}/track-proposals",
        json={"connection_id": connection, "source_id": source, "start": 5, "end": 4},
    )
    cli = cli_run(
        world.root,
        *("track", "propose", job, "--connection", connection, "--source", source),
        *("--start", "5", "--end", "4", "--json"),
    )
    mcp = mcp_call(
        "propose_tracks", job_id=job, connection=connection, source_id=source, start=5, end=4
    )

    assert answer.status_code == 422
    assert cli.exit_code == 1
    assert (answer.json()["code"], _cli_code(cli), _mcp_code(mcp)) == (
        "INVALID_SEQUENCE_RANGE",
    ) * 3


def _origin(world: world_.World, prompt: str) -> dict[str, Any]:
    return {
        "job_id": str(world.job_id),
        "asset_id": str(world.assets[0]),
        "content_hash": "0" * 64,
        "schema_version": 1,
        "connection_id": str(uuid4()),
        "model_id": "m",
        "model_revision": "r",
        "model_ref": "m@r",
        "prompt": prompt,
        "task": None,
        "runtime": None,
        "components": [],
    }


def _proposal() -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "label_class": "sign",
        "confidence": 0.5,
        "geometry": {"type": "bbox", "x": 1, "y": 2, "width": 3, "height": 4},
        "task": None,
    }


def test_an_origin_that_was_never_proposed_is_proposal_mismatch_everywhere(
    world: world_.World, client: TestClient, tmp_path: Path
) -> None:
    job, asset = str(world.job_id), str(world.assets[0])
    origin, proposal = _origin(world, "no_such_prompt"), _proposal()
    answer = client.post(
        f"/jobs/{job}/assets/{asset}/proposals/accept",
        json={"origin": origin, "proposals": [proposal]},
    )
    document = tmp_path / "proposed.json"
    document.write_text(json.dumps({"origin": origin, "proposals": [proposal]}))
    cli = cli_run(world.root, "inference", "accept", str(document), "--json")
    mcp = mcp_call("accept_proposals", job_id=job, origin=origin, proposals=[proposal])

    assert answer.status_code == 422
    assert cli.exit_code == 1
    assert (answer.json()["code"], _cli_code(cli), _mcp_code(mcp)) == ("PROPOSAL_MISMATCH",) * 3


def test_a_project_with_no_draft_is_the_same_typed_refusal(
    world: world_.World, client: TestClient
) -> None:
    answer = client.get(f"/projects/{world.project_id}/schema/drafts/curated")
    cli = cli_run(world.root, "schema", "draft", "show", "-p", world_.PROJECT, "--json")
    mcp = mcp_call("get_schema_draft", project=world_.PROJECT)

    assert answer.status_code == 404
    assert cli.exit_code == 1
    assert (answer.json()["code"], _cli_code(cli), _mcp_code(mcp)) == (
        "SCHEMA_DRAFT_NOT_FOUND",
    ) * 3
