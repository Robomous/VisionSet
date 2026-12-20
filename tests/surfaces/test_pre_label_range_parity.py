"""A ranged and a resumed pre-label run of one job, met alike at REST, the CLI and MCP (#1758)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.server._jobs import InlineDispatcher
from tests.surfaces._world import World, _open, build

import visionset.inference.readiness as readiness_module
from visionset.inference import PreLabelParameters, prepare_job_launch, run_launch
from visionset.inference import prelabel as prelabel_module
from visionset.kernel.domain import (
    AssetPrediction,
    BboxGeometry,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelCapability,
    PredictedRegion,
    ServedFamily,
)
from visionset.kernel.services import (
    AnnotationService,
    JobService,
    SchemaService,
    TokenService,
    WorkspaceService,
)

Asked = dict[str, Any]
Outcome = tuple[str | None, list[int]]
"""The refusal's code, if any, and how many labels each of the job's assets holds, in order."""


class _Pool:
    def get(self, connection: object, *, workspace_root: Path) -> _Pool:
        return self

    def served(self, connection: object, *, workspace_root: Path) -> ServedFamily:
        return ServedFamily(
            capability=ModelCapability.TEXT_DETECT, produces=frozenset({GeometryType.BBOX})
        )

    def predict(self, request: Any) -> Any:
        region = PredictedRegion(
            label="sign", confidence=0.9, geometry=BboxGeometry(x=1.0, y=2.0, width=3.0, height=4.0)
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


@pytest.fixture()
def connection(world: World) -> UUID:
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


def _labels(world: World) -> list[int]:
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        order = list(JobService(workspace).get(world.job_id).progress)
        service = AnnotationService(workspace)
        return [len(service.for_asset(world.job_id, asset)) for asset in order]


def _cli(world: World, connection: UUID, asked: Asked) -> Outcome:
    options = [f"--range-{key}={value}" for key, value in asked.get("asset_range", {}).items()]
    if "minimum_confidence" in asked:
        options.append(f"--minimum-confidence={asked['minimum_confidence']}")
    result = cli_run(
        world.root, "job", "pre-label", str(world.job_id), str(connection), *options, "--json"
    )
    if result.exit_code != 0:
        return json.loads(result.stdout)["error"]["code"], _labels(world)
    return None, _labels(world)


def _mcp(world: World, connection: UUID, asked: Asked) -> Outcome:
    result = call("pre_label_job", job_id=str(world.job_id), connection=str(connection), **asked)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    document = result.structured_content
    return (document["error"]["code"] if "error" in document else None), _labels(world)


def _rest(world: World, connection: UUID, asked: Asked) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create(f"parity-{uuid4().hex[:8]}").secret
    with TestClient(
        served_app(world.root, dispatcher=InlineDispatcher()),
        headers={"Authorization": f"Bearer {secret}"},
    ) as client:
        response = client.post(
            f"/jobs/{world.job_id}/pre-label", json={"connection_id": str(connection), **asked}
        )
    if response.status_code != 202:
        return response.json()["code"], _labels(world)
    return None, _labels(world)


DOORS: dict[str, Callable[[World, UUID, Asked], Outcome]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


@pytest.mark.parametrize("door", DOORS)
def test_a_ranged_run_labels_only_its_window(door: str, world: World, connection: UUID) -> None:
    asked = {"asset_range": {"start": 1, "count": 1}}

    assert DOORS[door](world, connection, asked) == (None, [0, 1, 0])


@pytest.mark.parametrize("door", DOORS)
@pytest.mark.parametrize("window", [{"start": 3, "count": 1}, {"start": 0, "count": 1001}])
def test_a_range_the_job_cannot_hold_is_refused_and_writes_nothing(
    door: str, window: dict[str, int], world: World, connection: UUID
) -> None:
    assert DOORS[door](world, connection, {"asset_range": window}) == (
        "INVALID_PRE_LABEL_RANGE",
        [0, 0, 0],
    )


def test_half_a_range_in_the_terminal_is_refused(world: World, connection: UUID) -> None:
    result = cli_run(
        world.root,
        "job",
        "pre-label",
        str(world.job_id),
        str(connection),
        "--range-start=1",
        "--json",
    )

    assert json.loads(result.stdout)["error"]["code"] == "INVALID_PRE_LABEL_RANGE"


@pytest.mark.parametrize("door", DOORS)
def test_resuming_a_stopped_run_under_another_floor_is_refused_and_as_asked_finishes_it(
    door: str, world: World, connection: UUID
) -> None:
    assert world.job_id is not None
    asked_once: list[bool] = []
    with WorkspaceService.open(world.root) as workspace:
        launch = prepare_job_launch(workspace, world.job_id, PreLabelParameters(connection))
        run_launch(
            workspace,
            launch,
            on_progress=lambda _batch, done, _total: asked_once.append(done > 0),
            should_stop=lambda: any(asked_once),
        )
    assert _labels(world) == [1, 0, 0]

    assert DOORS[door](world, connection, {"minimum_confidence": 0.5}) == (
        "PRE_LABEL_INPUTS_STALE",
        [1, 0, 0],
    )
    assert DOORS[door](world, connection, {}) == (None, [1, 1, 1])
