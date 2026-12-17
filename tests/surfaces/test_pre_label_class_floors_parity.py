"""Per-class confidence floors on a pre-label run, met alike at REST, the CLI and MCP (#1757)."""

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
from tests.server._jobs import InlineDispatcher
from tests.surfaces._world import World, _open, build

import visionset.inference.readiness as readiness_module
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
from visionset.kernel.services import (
    AnnotationService,
    SchemaService,
    TokenService,
    WorkspaceService,
)

SCORE = 0.9
Outcome = tuple[str | None, int | None, set[float | None]]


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
            confidence=SCORE,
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
    monkeypatch.setattr(readiness_module, "require_local_inference", lambda: None)
    built = build(tmp_path / "ws", "project")
    assert built.project_id is not None
    with WorkspaceService.open(built.root) as workspace:
        SchemaService(workspace).create_version(
            built.project_id, [LabelClass(name="sign", geometries=["bbox"])]
        )
        _open(workspace, built)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(built.root))
    return built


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


def _stored(world: World) -> set[float | None]:
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        service = AnnotationService(workspace)
        return {
            None if one.inference is None else one.inference.minimum_confidence
            for asset in world.assets
            for one in service.for_asset(world.job_id, asset)
        }


def _live_run(world: World, connection: UUID, floors: dict[str, float] | None) -> UUID:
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
                    prepared.minimum_confidence,
                    class_minimum_confidence=floors,
                ),
            )
        )
    assert row is not None
    return row.id


def _cli(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    options = [f"--class-minimum-confidence={name}={floor}" for name, floor in floors.items()]
    result = cli_run(
        world.root, "job", "pre-label", str(world.job_id), str(connection), *options, "--json"
    )
    document = json.loads(result.stdout)
    if result.exit_code != 0:
        return document["error"]["code"], None, _stored(world)
    (item,) = document["items"]
    return None, item["outcome"]["annotations_written"], _stored(world)


def _mcp(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    result = call(
        "pre_label_job",
        job_id=str(world.job_id),
        connection=str(connection),
        class_minimum_confidence=floors,
    )
    if result.is_error:
        text = "".join(getattr(part, "text", "") for part in result.content)
        assert "class_minimum_confidence" in text and "less than or equal to 1" in text, text
        return "REJECTED", None, _stored(world)
    assert result.structured_content is not None
    document = result.structured_content
    if "error" in document:
        return document["error"]["code"], None, _stored(world)
    return None, document["annotations_written"], _stored(world)


def _rest(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    with TestClient(
        served_app(world.root, dispatcher=InlineDispatcher()),
        headers={"Authorization": f"Bearer {secret}"},
    ) as client:
        response = client.post(
            f"/jobs/{world.job_id}/pre-label",
            json={"connection_id": str(connection), "class_minimum_confidence": floors},
        )
        if response.status_code != 202:
            return response.json()["code"], None, _stored(world)
        run = client.get(f"/background-jobs/{response.json()['id']}").json()
    return None, run["result"]["annotations_written"], _stored(world)


def _rest_fan_out(route: str) -> Callable[[World, UUID, dict[str, float]], Outcome]:
    def launch(world: World, connection: UUID, floors: dict[str, float]) -> Outcome:
        path = {
            "batch": f"/batches/{world.batch_id}/pre-label",
            "project": f"/projects/{world.project_id}/batches/pre-label",
        }[route]
        with WorkspaceService.open(world.root) as workspace:
            secret = TokenService(workspace).create("parity").secret
        with TestClient(
            served_app(world.root, dispatcher=InlineDispatcher()),
            headers={"Authorization": f"Bearer {secret}"},
        ) as client:
            response = client.post(
                path,
                json={"connection_id": str(connection), "class_minimum_confidence": floors},
            )
            if response.status_code != 202:
                return response.json()["code"], None, _stored(world)
            runs = [
                client.get(f"/background-jobs/{item['job']['id']}").json()
                for item in response.json()["items"]
            ]
        written = sum(run["result"]["annotations_written"] for run in runs)
        return None, written, _stored(world)

    return launch


FAN_OUT_DOORS = {"batch": _rest_fan_out("batch"), "project": _rest_fan_out("project")}


DOORS: dict[str, Callable[[World, UUID, dict[str, float]], Outcome]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


@pytest.mark.parametrize("door", DOORS)
def test_a_score_equal_to_the_class_floor_is_written_and_records_that_floor(
    door: str, world: World
) -> None:
    refused, written, floors = DOORS[door](world, _connection(world), {"sign": SCORE})

    assert (refused, floors) == (None, {SCORE})
    assert written == len(world.assets) > 0


@pytest.mark.parametrize("door", DOORS)
def test_a_score_below_the_class_floor_writes_nothing_and_is_not_an_error(
    door: str, world: World
) -> None:
    assert DOORS[door](world, _connection(world), {"sign": 0.91}) == (None, 0, set())


@pytest.mark.parametrize("door", DOORS)
def test_a_class_the_schema_lacks_is_refused_before_anything_is_written(
    door: str, world: World
) -> None:
    assert DOORS[door](world, _connection(world), {"plane": 0.5}) == (
        "LABEL_CLASS_NOT_IN_SCHEMA",
        None,
        set(),
    )


def test_a_floor_outside_the_unit_range_is_refused_at_every_door(world: World) -> None:
    connection = _connection(world)
    assert _cli(world, connection, {"sign": 1.5}) == ("INVALID_CONFIDENCE_FLOOR", None, set())
    assert _cli(world, connection, {"sign": float("nan")}) == (
        "INVALID_CONFIDENCE_FLOOR",
        None,
        set(),
    )
    assert _rest(world, connection, {"sign": 1.5}) == ("INVALID_CONFIDENCE_FLOOR", None, set())
    assert _mcp(world, connection, {"sign": 1.5}) == ("REJECTED", None, set())


@pytest.mark.parametrize("door", DOORS)
def test_floors_differing_from_a_live_run_are_a_conflict(door: str, world: World) -> None:
    connection = _connection(world)
    _live_run(world, connection, None)

    assert DOORS[door](world, connection, {"sign": 0.5}) == ("PRE_LABEL_RUN_CONFLICT", None, set())


@pytest.mark.parametrize("route", FAN_OUT_DOORS)
def test_a_fan_out_route_keeps_a_score_equal_to_the_class_floor(route: str, world: World) -> None:
    refused, written, floors = FAN_OUT_DOORS[route](world, _connection(world), {"sign": SCORE})

    assert (refused, floors) == (None, {SCORE})
    assert written == len(world.assets) > 0


@pytest.mark.parametrize("route", FAN_OUT_DOORS)
def test_a_fan_out_route_writes_nothing_below_the_class_floor(route: str, world: World) -> None:
    assert FAN_OUT_DOORS[route](world, _connection(world), {"sign": 0.91}) == (None, 0, set())


@pytest.mark.parametrize("route", FAN_OUT_DOORS)
def test_a_fan_out_route_refuses_a_class_the_schema_lacks(route: str, world: World) -> None:
    assert FAN_OUT_DOORS[route](world, _connection(world), {"plane": 0.5}) == (
        "LABEL_CLASS_NOT_IN_SCHEMA",
        None,
        set(),
    )


@pytest.mark.parametrize("route", FAN_OUT_DOORS)
def test_a_fan_out_route_refuses_a_floor_outside_the_unit_range(route: str, world: World) -> None:
    assert FAN_OUT_DOORS[route](world, _connection(world), {"sign": 1.5}) == (
        "INVALID_CONFIDENCE_FLOOR",
        None,
        set(),
    )


@pytest.mark.parametrize("route", FAN_OUT_DOORS)
def test_a_fan_out_route_conflicts_with_a_live_run_on_other_floors(
    route: str, world: World
) -> None:
    connection = _connection(world)
    _live_run(world, connection, None)

    assert FAN_OUT_DOORS[route](world, connection, {"sign": 0.5}) == (
        "PRE_LABEL_RUN_CONFLICT",
        None,
        set(),
    )
