"""A coordinate that is NaN or infinite is refused at every door and stores nothing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from tests.mcp._flow import call
from tests.server._api import served_app
from tests.surfaces._world import World, build

from visionset.kernel.services import AnnotationService, TokenService, WorkspaceService
from visionset.mcp.annotations import AnnotationEdit, AnnotationInput

TOKENS = ["NaN", "Infinity", "-Infinity"]


def _stored(world: World) -> int:
    workspace = WorkspaceService.open(world.root)
    try:
        return sum(
            len(AnnotationService(workspace).for_asset(world.job_id, asset))
            for asset in world.assets
        )
    finally:
        workspace.close()


def _client(world: World) -> TestClient:
    workspace = WorkspaceService.open(world.root)
    try:
        secret = TokenService(workspace).create("parity").secret
    finally:
        workspace.close()
    return TestClient(served_app(world.root), headers={"Authorization": f"Bearer {secret}"})


def _label(world: World, geometry: dict[str, Any]) -> dict[str, Any]:
    return {
        "asset_id": str(world.assets[0]),
        "label_class": "sign",
        "geometry": geometry,
        "attributes": {"occluded": False},
        "provenance": "human",
    }


def test_rest_answers_the_standard_422_and_stores_nothing(tmp_path: Path) -> None:
    world = build(tmp_path / "ws", "open")
    raw = json.dumps([_label(world, {"type": "bbox", "x": 0, "y": 1, "width": 2, "height": 2})])
    suggest = json.dumps(
        {
            "project_id": str(world.project_id),
            "asset_id": str(world.assets[0]),
            "connection_id": str(uuid4()),
            "positive": [{"x": 0, "y": 1}],
            "allowed_geometries": ["bbox"],
        }
    )
    draft = json.dumps(
        {"classes": [{"name": "sign", "attributes": [{"name": "score", "default": 0.5}]}]}
    )
    drafts = f"/projects/{world.project_id}/schema/drafts/curated"

    with _client(world) as client:
        for token in TOKENS:
            headers = {"content-type": "application/json"}
            add = client.post(
                f"/jobs/{world.job_id}/annotations",
                content=raw.replace('"x": 0', f'"x": {token}'),
                headers=headers,
            )
            prompt = client.post(
                "/inference/suggest",
                content=suggest.replace('"x": 0', f'"x": {token}'),
                headers=headers,
            )
            put = client.put(drafts, content=draft.replace("0.5", token), headers=headers)

            for refused in (add, prompt):
                assert refused.status_code == 422, token
                assert refused.json()["code"] == "VALIDATION_ERROR"
                assert refused.json()["detail"]["errors"][0]["type"] == "finite_number"
            assert put.status_code == 422, token
            assert put.json()["code"] == "VALIDATION_ERROR"
        assert client.get(drafts).status_code == 404
    assert _stored(world) == 0


def test_mcp_refuses_the_call_and_its_input_models_refuse_the_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = build(tmp_path / "ws", "open")
    monkeypatch.setenv("VISIONSET_WORKSPACE", str(world.root))
    nan = float("nan")
    geometry = {"type": "bbox", "x": nan, "y": 1, "width": 2, "height": 2}

    result = call(
        "add_annotations", job_id=str(world.job_id), annotations=[_label(world, geometry)]
    )

    assert result.is_error
    assert _stored(world) == 0
    with pytest.raises(ValidationError, match="finite"):
        AnnotationInput.model_validate(_label(world, geometry))
    edit = {
        "id": str(uuid4()),
        **{k: v for k, v in _label(world, geometry).items() if k != "asset_id"},
    }
    with pytest.raises(ValidationError, match="finite"):
        AnnotationEdit.model_validate(edit)
