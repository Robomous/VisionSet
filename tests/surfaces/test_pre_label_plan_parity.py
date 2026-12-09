"""One pre-label plan, read the same way at every door, for a draft as for a pinned batch."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.server._jobs import ManualDispatcher
from tests.surfaces._world import World, _open, build

from visionset import wire
from visionset.inference import planned
from visionset.inference import prelabel as prelabel_module
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    ServedFamily,
)
from visionset.kernel.services import BatchService, SchemaService, TokenService, WorkspaceService
from visionset.server.routes import _prelabel as prelabel_routes

Answer = tuple[str | None, dict[str, Any] | None]
NOT_IN_ANNOTATION = "BATCH_NOT_IN_ANNOTATION"


class _Pool:
    def served(self, connection: object, *, workspace_root: Path) -> ServedFamily:
        return ServedFamily(
            capability=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
        )

    def get(self, connection: object, *, workspace_root: Path) -> object:
        raise AssertionError("planning must never build a model")


def _connection(world: World) -> UUID:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        return uow.inference_connections.add(
            InferenceConnection(
                name="detector",
                connection_type=ConnectionType.LOCAL,
                model_id="acme/detector",
                model_revision="abc123",
                device="cpu",
                precision="fp32",
                created_at=now,
                updated_at=now,
            )
        ).id


def _batches(world: World) -> dict[str, UUID]:
    assert world.project_id is not None and world.batch_id is not None
    with WorkspaceService.open(world.root) as workspace:
        batches = BatchService(workspace)
        draft = batches.create(world.project_id, "draft", world.assets[:1]).id
        approved = batches.create(world.project_id, "approved", world.assets[1:]).id
        batches.approve(approved)
    return {"draft": draft, "approved": approved, "in_annotation": world.batch_id}


def _sdk(world: World, batch: UUID, connection: UUID) -> Answer:
    with WorkspaceService.open(world.root) as workspace:
        plan = planned(workspace, batch_id=batch, connection_id=connection)
    return None, dict(wire.pre_label_plan(plan))


def _rest(world: World, batch: UUID, connection: UUID) -> Answer:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    app = served_app(world.root, dispatcher=ManualDispatcher())
    with TestClient(app, headers={"Authorization": f"Bearer {secret}"}) as client:
        answer = client.get(
            f"/batches/{batch}/pre-label", params={"connection_id": str(connection)}
        )
    body: dict[str, Any] = answer.json()
    return (body["code"], None) if answer.status_code != 200 else (None, body)


def _cli(world: World, batch: UUID, connection: UUID) -> Answer:
    result = cli_run(world.root, "inference", "plan", str(batch), str(connection), "--json")
    document = json.loads(result.stdout)
    return (document["error"]["code"], None) if result.exit_code != 0 else (None, document)


def _mcp(world: World, batch: UUID, connection: UUID) -> Answer:
    result = call("get_pre_label_plan", batch_id=str(batch), connection=str(connection))
    assert not result.is_error and result.structured_content is not None
    document = result.structured_content
    return (document["error"]["code"], None) if "error" in document else (None, document)


PLANS: dict[str, Callable[[World, UUID, UUID], Answer]] = {
    "sdk": _sdk,
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


def _launch_rest(world: World, batch: UUID, connection: UUID) -> str | None:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("launch").secret
    app = served_app(world.root, dispatcher=ManualDispatcher())
    with TestClient(app, headers={"Authorization": f"Bearer {secret}"}) as client:
        answer = client.post(f"/batches/{batch}/pre-label", json={"connection_id": str(connection)})
    return None if answer.status_code == 202 else answer.json()["code"]


def _launch_cli(world: World, batch: UUID, connection: UUID) -> str | None:
    result = cli_run(world.root, "batch", "pre-label", str(batch), str(connection), "--json")
    document = json.loads(result.stdout)
    if "error" in document:
        return str(document["error"]["code"])
    codes = {item["error"]["code"] for item in document["items"] if item["error"]}
    return codes.pop() if codes else None


def _launch_mcp(world: World, batch: UUID, connection: UUID) -> str | None:
    result = call("pre_label_batch", batch_id=str(batch), connection=str(connection))
    assert result.structured_content is not None
    document = result.structured_content
    return document["error"]["code"] if "error" in document else None


LAUNCHES: dict[str, Callable[[World, UUID, UUID], str | None]] = {
    "rest": _launch_rest,
    "cli": _launch_cli,
    "mcp": _launch_mcp,
}


@pytest.fixture()
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    monkeypatch.setattr(prelabel_module, "resident", lambda: _Pool())
    monkeypatch.setattr(prelabel_routes, "require_local_inference", lambda: None)
    built = build(tmp_path / "ws", "project")
    assert built.project_id is not None
    with WorkspaceService.open(built.root) as workspace:
        sign = LabelClass(name="sign", geometries=["bbox"])
        SchemaService(workspace).create_version(built.project_id, [sign])
        _open(workspace, built)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(built.root))
    return built


@pytest.mark.parametrize("state", ["draft", "approved", "in_annotation"])
def test_every_door_answers_the_same_plan(state: str, world: World) -> None:
    connection = _connection(world)
    batch = _batches(world)[state]

    answers = {door: plan(world, batch, connection) for door, plan in PLANS.items()}

    expected = answers["sdk"]
    assert expected[1] is not None
    assert expected[1]["asked_classes"] == ["sign"]
    assert expected[1]["schema_pinned"] is (state != "draft")
    assert answers == dict.fromkeys(PLANS, expected)


@pytest.mark.parametrize("door", LAUNCHES)
def test_every_door_refuses_to_pre_label_a_draft(door: str, world: World) -> None:
    connection = _connection(world)
    draft = _batches(world)["draft"]

    refused = LAUNCHES[door](world, draft, connection)

    assert refused == NOT_IN_ANNOTATION
    with WorkspaceService.open(world.root) as workspace:
        assert BatchService(workspace).get(draft).state.value == "draft"
        assert not [row for row in workspace.job_queue.list() if row.type == PRE_LABEL_JOB_TYPE]
