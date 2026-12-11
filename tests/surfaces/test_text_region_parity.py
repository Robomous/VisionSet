"""A text region's reading is written and read the same at every door."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import run as cli_run
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import World, build

from visionset.kernel.domain import TextReading, read_text_region
from visionset.kernel.services import (
    AnnotationService,
    SchemaService,
    TokenService,
    WorkspaceService,
)

WORD = {
    "name": "word",
    "geometries": ["obb"],
    "attributes": [
        {"name": "text", "kind": "string"},
        {"name": "legible", "kind": "boolean"},
        {"name": "order", "kind": "number"},
    ],
    "text": {"transcription": "text", "legibility": "legible", "reading_order": "order"},
}
BOX = {"type": "obb", "cx": 20, "cy": 10, "width": 12, "height": 6, "angle": 0.3}

Outcome = tuple[str | None, list[dict[str, Any]]]

READ = TextReading(transcription="STOP", legible=True, reading_order=1.0)
EMPTY = TextReading(transcription="", legible=True, reading_order=2.0)
UNREADABLE = TextReading(transcription=None, legible=False, reading_order=3.0)
UNREAD = TextReading(transcription=None, legible=None, reading_order=None)


def _label(world: World, attributes: dict[str, Any]) -> dict[str, Any]:
    return {
        "asset_id": str(world.assets[0]),
        "label_class": "word",
        "geometry": BOX,
        "attributes": attributes,
        "provenance": "human",
        "model_ref": None,
        "confidence": None,
    }


def _edit(stored: Any, attributes: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(stored.id),
        "label_class": "word",
        "geometry": BOX,
        "attributes": attributes,
        "provenance": "human",
        "model_ref": None,
        "confidence": None,
    }


def _rest(world: World, verb: str, body: list[dict[str, Any]], tmp_path: Path) -> str | None:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create(f"parity-{uuid4()}").secret
    finally:
        workspace.close()
    headers = {"Authorization": f"Bearer {secret}"}
    with TestClient(served_app(world.root), headers=headers) as client:
        answer = client.request(
            "POST" if verb == "add" else "PATCH", f"/jobs/{world.job_id}/annotations", json=body
        )
    return None if answer.status_code in (200, 201) else answer.json()["code"]


def _cli(world: World, verb: str, body: list[dict[str, Any]], tmp_path: Path) -> str | None:
    payload = tmp_path / f"{verb}.json"
    payload.write_text(json.dumps(body))
    result = cli_run(world.root, "annotation", verb, str(world.job_id), str(payload), "--json")
    return None if result.exit_code == 0 else json.loads(result.stdout)["error"]["code"]


def _mcp(world: World, verb: str, body: list[dict[str, Any]], tmp_path: Path) -> str | None:
    result = call(f"{verb}_annotations", job_id=str(world.job_id), annotations=body)
    assert not result.is_error
    assert result.structured_content is not None
    return result.structured_content.get("error", {}).get("code")


DOORS: dict[str, Callable[[World, str, list[dict[str, Any]], Path], str | None]] = {
    "rest": _rest,
    "cli": _cli,
    "mcp": _mcp,
}


def _readings(world: World) -> list[TextReading | None]:
    workspace = WorkspaceService.open(world.root)
    try:
        assert world.job_id is not None and world.project_id is not None
        stored = AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
        word = next(
            one
            for one in SchemaService(workspace).get(world.project_id, 1).classes
            if one.name == "word"
        )
        return [read_text_region(word, one.attributes) for one in stored]
    finally:
        workspace.close()


@pytest.mark.parametrize("door", DOORS)
def test_every_door_keeps_empty_unread_and_unreadable_apart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open", (WORD,))
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    labels = [
        _label(world, {"text": "STOP", "legible": True, "order": 1}),
        _label(world, {"text": "", "legible": True, "order": 2}),
        _label(world, {"legible": False, "order": 3}),
        _label(world, {}),
    ]

    assert DOORS[door](world, "add", labels, tmp_path) is None

    assert _readings(world) == [READ, EMPTY, UNREADABLE, UNREAD]


@pytest.mark.parametrize("door", DOORS)
def test_every_door_corrects_a_reading_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open", (WORD,))
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    assert DOORS[door](world, "add", [_label(world, {})], tmp_path) is None
    workspace = WorkspaceService.open(world.root)
    try:
        assert world.job_id is not None
        (stored,) = AnnotationService(workspace).for_asset(world.job_id, world.assets[0])
    finally:
        workspace.close()

    assert DOORS[door](world, "update", [_edit(stored, {"text": ""})], tmp_path) is None
    assert _readings(world) == [TextReading("", None, None)]

    assert DOORS[door](world, "update", [_edit(stored, {"legible": False})], tmp_path) is None
    assert _readings(world) == [TextReading(None, False, None)]


@pytest.mark.parametrize("door", DOORS)
def test_every_door_refuses_a_transcription_that_is_not_a_string(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, door: str
) -> None:
    world = build(tmp_path / "ws", "open", (WORD,))
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))

    refusal = DOORS[door](world, "add", [_label(world, {"text": 7})], tmp_path)

    assert refusal == "INVALID_ATTRIBUTE_VALUE"
    assert _readings(world) == []
