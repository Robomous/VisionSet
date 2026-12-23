"""A label naming the connection that suggested it is recorded the same way at every door."""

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

from visionset.inference import STUB_MODEL_ID
from visionset.kernel.domain import ConnectionType, InferenceConnection
from visionset.kernel.services import AnnotationService, TokenService, WorkspaceService

RECORD = {
    "model_id": STUB_MODEL_ID,
    "model_revision": "stub",
    "task": "detect",
    "prompt": "point_suggest",
    "runtime": "stub",
    "minimum_confidence": None,
    "components": [],
}

Outcome = tuple[str | None, dict[str, Any] | None]


def _connection(world: World, name: str = "stub") -> UUID:
    now = datetime(2026, 12, 1, tzinfo=UTC)
    workspace = WorkspaceService.open(world.root)
    try:
        with workspace.unit_of_work() as uow:
            return uow.inference_connections.add(
                InferenceConnection(
                    name=name,
                    connection_type=ConnectionType.LOCAL,
                    model_id=STUB_MODEL_ID,
                    model_revision="stub",
                    device="cpu",
                    precision="fp32",
                    model_family="visionset_stub",
                    provider_id="stub",
                    created_at=now,
                    updated_at=now,
                )
            ).id
    finally:
        workspace.close()


def _label(world: World, connection_id: UUID, model_ref: str) -> dict[str, Any]:
    return {
        "asset_id": str(world.assets[0]),
        "label_class": "sign",
        "geometry": {"type": "bbox", "x": 1, "y": 2, "width": 3, "height": 4},
        "attributes": {"occluded": False},
        "provenance": "model",
        "model_ref": model_ref,
        "confidence": 0.7,
        "suggested_by": {"connection_id": str(connection_id), "prompt": "point_suggest"},
    }


def _rest(world: World, body: list[dict[str, Any]], tmp_path: Path) -> Outcome:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create("parity").secret
    finally:
        workspace.close()
    headers = {"Authorization": f"Bearer {secret}"}
    with TestClient(served_app(world.root), headers=headers) as client:
        answer = client.post(f"/jobs/{world.job_id}/annotations", json=body)
    if answer.status_code != 201:
        return answer.json()["code"], None
    return None, answer.json()["items"][0]["inference"]


def _cli(world: World, body: list[dict[str, Any]], tmp_path: Path) -> Outcome:
    payload = tmp_path / "labels.json"
    payload.write_text(json.dumps(body))
    result = cli_run(world.root, "annotation", "add", str(world.job_id), str(payload), "--json")
    document = json.loads(result.stdout)
    if result.exit_code != 0:
        return document["error"]["code"], None
    return None, document["items"][0]["inference"]


def _mcp(world: World, body: list[dict[str, Any]], tmp_path: Path) -> Outcome:
    result = call("add_annotations", job_id=str(world.job_id), annotations=body)
    assert not result.is_error
    assert result.structured_content is not None
    if "error" in result.structured_content:
        return result.structured_content["error"]["code"], None
    return None, result.structured_content["items"][0]["inference"]


DOORS: dict[str, Callable[[World, list[dict[str, Any]], Path], Outcome]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


def _stored(world: World) -> list[Any]:
    workspace = WorkspaceService.open(world.root)
    try:
        return AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
    finally:
        workspace.close()


@pytest.mark.parametrize("door", DOORS)
def test_every_door_records_the_connection_s_model_not_the_client_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    connection_id = _connection(world)

    refusal, inference = DOORS[door](
        world, [_label(world, connection_id, f"{STUB_MODEL_ID}@stub")], tmp_path
    )

    assert (refusal, inference) == (None, RECORD)
    (stored,) = _stored(world)
    assert stored.inference is not None
    assert stored.inference.model_dump(mode="json") == RECORD


@pytest.mark.parametrize("door", DOORS)
def test_every_door_refuses_a_label_naming_another_model_and_stores_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    connection_id = _connection(world)

    refusal, _ = DOORS[door](world, [_label(world, connection_id, "acme/other@1")], tmp_path)

    assert refusal == "INVALID_ANNOTATION"
    assert _stored(world) == []


def test_no_door_takes_a_record_from_the_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``inference`` is not an input field anywhere: a forged record is refused unread."""
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    forged = {
        **_label(world, _connection(world), f"{STUB_MODEL_ID}@stub"),
        "inference": {**RECORD, "model_id": "acme/forged"},
    }
    payload = tmp_path / "forged.json"
    payload.write_text(json.dumps([forged]))

    assert _rest(world, [forged], tmp_path) == ("VALIDATION_ERROR", None)
    cli = cli_run(world.root, "annotation", "add", str(world.job_id), str(payload))
    assert cli.exit_code == 2
    assert "inference" in cli.output
    assert call("add_annotations", job_id=str(world.job_id), annotations=[forged]).is_error
    assert _stored(world) == []


def _browser_label(world: World, model_ref: str = "acme/sam@abc") -> dict[str, Any]:
    label = _label(world, UUID(int=1), model_ref)
    del label["suggested_by"]
    label["suggested_in_browser"] = {"prompt": "point_suggest", "task": "detect"}
    return label


@pytest.mark.parametrize("door", DOORS)
def test_every_door_records_a_browser_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    refusal, inference = DOORS[door](world, [_browser_label(world)], tmp_path)

    expected = {**RECORD, "model_id": "acme/sam", "model_revision": "abc", "runtime": "browser"}
    assert (refusal, inference) == (None, expected)
    (stored,) = _stored(world)
    assert stored.model_ref == "acme/sam@abc"
    assert stored.inference is not None
    assert stored.inference.model_dump(mode="json") == expected


@pytest.mark.parametrize("case", ["both claims", "no revision"])
@pytest.mark.parametrize("door", DOORS)
def test_every_door_refuses_a_browser_claim_it_cannot_record(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str, case: str
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    if case == "both claims":
        label = _label(world, _connection(world), f"{STUB_MODEL_ID}@stub")
        label["suggested_in_browser"] = {"prompt": "point_suggest"}
    else:
        label = _browser_label(world, "acme/sam")

    refusal, _ = DOORS[door](world, [label], tmp_path)

    assert refusal == "INVALID_ANNOTATION"
    assert _stored(world) == []


@pytest.mark.parametrize(
    "claim",
    [
        {"prompt": "telepathy"},
        {"prompt": "point_suggest", "task": "guess"},
        {"prompt": "point_suggest", "device": "gpu"},
    ],
)
def test_no_door_takes_a_malformed_browser_claim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, claim: dict[str, str]
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    label = {**_browser_label(world), "suggested_in_browser": claim}
    payload = tmp_path / "malformed.json"
    payload.write_text(json.dumps([label]))

    assert _rest(world, [label], tmp_path) == ("VALIDATION_ERROR", None)
    assert cli_run(world.root, "annotation", "add", str(world.job_id), str(payload)).exit_code == 2
    assert call("add_annotations", job_id=str(world.job_id), annotations=[label]).is_error
    assert _stored(world) == []


def _stage(connection_id: UUID, role: str, **component: Any) -> dict[str, Any]:
    return {
        "connection_id": str(connection_id),
        "component": {
            "role": role,
            "model_id": STUB_MODEL_ID,
            "model_revision": "stub",
            "runtime": "stub",
            **component,
        },
    }


@pytest.mark.parametrize("door", DOORS)
def test_every_door_records_a_pipeline_claim_with_both_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    detector, segmenter = _connection(world, "detector"), _connection(world, "segmenter")
    stages = [
        _stage(detector, "detector", task="detect", prompt="text_detect"),
        _stage(segmenter, "segmenter", parameters={"minimum_confidence": 0.5}),
    ]
    label = _label(world, segmenter, f"{STUB_MODEL_ID}@stub")
    label["suggested_by"]["components"] = stages

    refusal, inference = DOORS[door](world, [label], tmp_path)

    components = [stage["component"] for stage in stages]
    expected = {
        **RECORD,
        "components": [
            {"task": None, "prompt": None, "parameters": {}, **one} for one in components
        ],
    }
    assert (refusal, inference) == (None, expected)
    (stored,) = _stored(world)
    assert stored.inference is not None
    assert stored.inference.model_dump(mode="json") == expected
