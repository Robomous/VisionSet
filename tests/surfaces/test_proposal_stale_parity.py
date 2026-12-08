"""A proposal the connection moved on from is PROPOSAL_STALE and writes nothing at every door."""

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
from tests.surfaces._world import World, build

from visionset import wire
from visionset.inference import STUB_MODEL_ID, STUB_MULTI_FAMILY, STUB_MULTI_REVISION, propose
from visionset.kernel.domain import (
    AssetProgress,
    Attribute,
    ConnectionSetupState,
    ConnectionType,
    GeometryType,
    InferenceConnection,
    LabelClass,
    ModelOrigin,
    Precision,
    Task,
)
from visionset.kernel.services import (
    AnnotationService,
    BatchService,
    JobService,
    SchemaService,
    TokenService,
    WorkspaceService,
)

Document = dict[str, Any]
Outcome = tuple[str | None, Document | None]


def _proposed(world: World) -> tuple[Document, UUID]:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        with workspace.unit_of_work() as uow:
            connection = uow.inference_connections.add(
                InferenceConnection(
                    name="multi",
                    connection_type=ConnectionType.LOCAL,
                    model_id=STUB_MODEL_ID,
                    model_revision=STUB_MULTI_REVISION,
                    device="cpu",
                    precision=Precision.FP32,
                    model_family=STUB_MULTI_FAMILY,
                    setup_state=ConnectionSetupState.READY,
                    origin=ModelOrigin.CUSTOM,
                    created_at=now,
                    updated_at=now,
                )
            )
        proposed = propose(
            workspace,
            job_id=world.job_id,
            asset_id=world.assets[0],
            connection_id=connection.id,
            task=Task.DETECT,
        )
    document: Document = json.loads(json.dumps(wire.proposal_set(proposed)))
    assert document["proposals"]
    return document, connection.id


def _revise(world: World, connection_id: UUID) -> None:
    with WorkspaceService.open(world.root) as workspace, workspace.unit_of_work() as uow:
        connection = uow.inference_connections.get(connection_id)
        assert connection is not None
        uow.inference_connections.update(connection.model_copy(update={"model_revision": "moved"}))


def _rest(world: World, document: Document, tmp_path: Path) -> Outcome:
    with WorkspaceService.open(world.root) as workspace:
        secret = TokenService(workspace).create("parity").secret
    headers = {"Authorization": f"Bearer {secret}"}
    url = f"/jobs/{world.job_id}/assets/{world.assets[0]}/proposals/accept"
    with TestClient(served_app(world.root), headers=headers) as client:
        answer = client.post(
            url, json={"origin": document["origin"], "proposals": document["proposals"]}
        )
    if answer.status_code != 200:
        return answer.json()["code"], None
    return None, answer.json()


def _cli(world: World, document: Document, tmp_path: Path) -> Outcome:
    path = tmp_path / "proposed.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    result = cli_run(world.root, "inference", "accept", str(path), "--json")
    parsed = json.loads(result.stdout)
    if result.exit_code != 0:
        return parsed["error"]["code"], None
    return None, parsed


def _mcp(world: World, document: Document, tmp_path: Path) -> Outcome:
    result = call(
        "accept_proposals",
        job_id=str(world.job_id),
        origin=document["origin"],
        proposals=document["proposals"],
    )
    assert not result.is_error
    assert result.structured_content is not None
    if "error" in result.structured_content:
        return result.structured_content["error"]["code"], None
    return None, result.structured_content


DOORS: dict[str, Callable[[World, Document, Path], Outcome]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


def _written(world: World) -> tuple[list[Any], AssetProgress]:
    assert world.job_id is not None
    with WorkspaceService.open(world.root) as workspace:
        stored = AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
        return stored, JobService(workspace).get(world.job_id).progress[world.assets[0]]


@pytest.fixture
def opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    world = build(tmp_path / "ws", "open")
    assert world.project_id is not None and world.batch_id is not None
    with WorkspaceService.open(world.root) as workspace:
        SchemaService(workspace).create_version(
            world.project_id,
            [
                LabelClass(
                    name="sign",
                    geometries=(GeometryType.BBOX,),
                    attributes=(Attribute(name="occluded", kind="boolean"),),
                )
            ],
        )
        BatchService(workspace).repin(world.batch_id)
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    return world


@pytest.mark.parametrize("door", DOORS)
def test_every_door_stores_a_current_proposal(opened: World, tmp_path: Path, door: str) -> None:
    document, _ = _proposed(opened)

    refusal, accepted = DOORS[door](opened, document, tmp_path)

    assert refusal is None
    assert accepted is not None
    stored, _ = _written(opened)
    assert [str(one.id) for one in stored] == [one["id"] for one in document["proposals"]]


@pytest.mark.parametrize("door", DOORS)
def test_every_door_refuses_a_proposal_the_connection_moved_on_from_and_writes_nothing(
    opened: World, tmp_path: Path, door: str
) -> None:
    document, connection_id = _proposed(opened)
    before = _written(opened)
    _revise(opened, connection_id)

    refusal, accepted = DOORS[door](opened, document, tmp_path)

    assert (refusal, accepted) == ("PROPOSAL_STALE", None)
    assert _written(opened) == before
    assert before == ([], AssetProgress.UNANNOTATED)
