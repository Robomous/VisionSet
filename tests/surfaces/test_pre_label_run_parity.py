"""One live pre-label run per annotation job, met the same way at every door (#1623)."""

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

from visionset.inference import PreLabelParameters, prepare_connection
from visionset.inference import prelabel as prelabel_module
from visionset.kernel.domain import (
    PRE_LABEL_JOB_TYPE,
    AssetPrediction,
    BackgroundJob,
    BboxGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    PredictedRegion,
    ServedFamily,
    pre_label_job_payload,
)
from visionset.kernel.services import SchemaService, TokenService, WorkspaceService
from visionset.server.routes import _prelabel as prelabel_routes

CONFLICT = "PRE_LABEL_RUN_CONFLICT"
Outcome = tuple[str | None, str | None]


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


def _live_run(world: World, connection: UUID, floor: float | None) -> UUID:
    assert world.job_id is not None and world.batch_id is not None
    with WorkspaceService.open(world.root) as workspace:
        prepared = prepare_connection(workspace, PreLabelParameters(connection))
        row = workspace.job_queue.add_live(
            BackgroundJob(
                type=PRE_LABEL_JOB_TYPE,
                payload=pre_label_job_payload(
                    world.job_id,
                    world.batch_id,
                    connection,
                    prepared.minimum_confidence if floor is None else floor,
                ),
            )
        )
    assert row is not None
    return row.id


def _rows(world: World) -> int:
    with WorkspaceService.open(world.root) as workspace:
        return sum(1 for row in workspace.job_queue.list() if row.type == PRE_LABEL_JOB_TYPE)


def _rest(world: World, connection: UUID) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    manual = ManualDispatcher()
    app = served_app(world.root, dispatcher=manual)
    with TestClient(app, headers={"Authorization": f"Bearer {secret}"}) as client:
        answer = client.post(
            f"/jobs/{world.job_id}/pre-label", json={"connection_id": str(connection)}
        )
    body: dict[str, Any] = answer.json()
    if answer.status_code != 202:
        return body["code"], None
    return None, body["id"]


def _cli(world: World, connection: UUID) -> Outcome:
    result = cli_run(world.root, "job", "pre-label", str(world.job_id), str(connection), "--json")
    document = json.loads(result.stdout)
    if result.exit_code != 0:
        return document["error"]["code"], None
    (item,) = document["items"]
    assert item["joined"] is True
    return None, item["run_id"]


def _mcp(world: World, connection: UUID) -> Outcome:
    result = call("pre_label_job", job_id=str(world.job_id), connection=str(connection))
    assert not result.is_error and result.structured_content is not None
    document = result.structured_content
    if "error" in document:
        return document["error"]["code"], None
    assert document["joined"] is True
    return None, document["run_id"]


DOORS: dict[str, Callable[[World, UUID], Outcome]] = {"rest": _rest, "cli": _cli, "mcp": _mcp}


class _Pool:
    def get(self, connection: object, *, workspace_root: Path) -> _Pool:
        return self

    def served(self, connection: object, *, workspace_root: Path) -> ServedFamily:
        return ServedFamily(
            capability=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
        )

    def predict(self, request: Any) -> Any:
        region = PredictedRegion(
            label="sign",
            confidence=0.9,
            geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0),
        )
        return (
            AssetPrediction(
                asset_id=target.asset_id, model_ref="acme/detector@abc123", regions=(region,)
            )
            for target in request.targets
        )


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


@pytest.mark.parametrize("door", DOORS)
def test_an_equivalent_request_observes_the_one_live_run(door: str, world: World) -> None:
    connection = _connection(world)
    live = _live_run(world, connection, None)

    refused, run_id = DOORS[door](world, connection)

    assert refused is None
    assert run_id == str(live)
    assert _rows(world) == 1


@pytest.mark.parametrize("door", DOORS)
def test_a_conflicting_request_is_refused_and_leaves_the_run_alone(door: str, world: World) -> None:
    connection = _connection(world)
    _live_run(world, connection, 0.9)

    refused, run_id = DOORS[door](world, connection)

    assert (refused, run_id) == (CONFLICT, None)
    assert _rows(world) == 1
