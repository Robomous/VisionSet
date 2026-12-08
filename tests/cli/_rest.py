# usage: from tests.cli._rest import rest_get
"""The REST answer for a workspace, so a CLI document can be compared with it."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.server._api import served_app

from visionset.kernel.services import TokenService, WorkspaceService


def rest_get(root: Path, path: str, **params: Any) -> Any:
    with WorkspaceService.open(root) as service:
        secret = TokenService(service).create(f"cli-{uuid4().hex}").secret
    with TestClient(served_app(root), headers={"Authorization": f"Bearer {secret}"}) as client:
        response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()
