"""A platform with no published runtime keeps every connection readable on every surface.

Only running a local model is refused there, with the platform's own code, and
the refusal writes nothing: no job row, no change to the connection.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from tests.cli._flow import ok as cli_ok
from tests.cli._flow import run as cli_run
from tests.cli._flow import workspace as cli_workspace
from tests.mcp._flow import call, error, payload
from tests.mcp._flow import workspace as mcp_workspace
from tests.server._api import api_client

from visionset.inference.runtime import RuntimeProfile
from visionset.kernel.domain import ConnectionSetupState
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    InferenceConnectionService,
    WorkspaceService,
)

CODE = "UNSUPPORTED_PLATFORM"

LOCAL: dict[str, Any] = {
    "name": "local-gd",
    "connection_type": "local",
    "model_id": "some/model",
    "model_revision": "abc123",
    "device": "cpu",
    "precision": "fp32",
}

HTTP: dict[str, Any] = {
    "name": "remote",
    "connection_type": "http",
    "model_id": "some/model",
    "model_revision": "abc123",
    "endpoint_url": "https://example.invalid/predict",
}


def _untouched(root: Path) -> None:
    with WorkspaceService.open(root) as workspace:
        service = InferenceConnectionService(workspace)
        local = service.resolve("local-gd")
        assert local.setup_state is ConnectionSetupState.NOT_SET_UP
        assert service.live_job(local.id, job_type="weight_download") is None
        assert workspace.job_queue.list() == []


def test_rest_lists_and_shows_connections_and_refuses_a_local_run(
    tmp_path: Path, unpublished_platform: RuntimeProfile
) -> None:
    root = tmp_path / "ws"
    with api_client(root) as client:
        made = client.post("/inference/connections", json=LOCAL)
        assert made.status_code == 201, made.text
        assert made.json()["weights_cache"] is None
        remote = client.post("/inference/connections", json=HTTP)
        assert remote.status_code == 201, remote.text

        listed = client.get("/inference/connections")
        assert listed.status_code == 200, listed.text
        assert {one["name"] for one in listed.json()["items"]} == {"local-gd", "remote"}
        shown = client.get(f"/inference/connections/{made.json()['id']}")
        assert shown.status_code == 200, shown.text

        refused = client.post(f"/inference/connections/{made.json()['id']}/download")
        assert refused.status_code == 500, refused.text
        assert refused.json()["code"] == CODE
    _untouched(root)


def test_cli_lists_and_shows_connections_and_refuses_a_local_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unpublished_platform: RuntimeProfile
) -> None:
    monkeypatch.delenv(WORKSPACE_ENV_VAR, raising=False)
    root = cli_workspace(tmp_path)
    cli_ok(
        root,
        "inference",
        "create",
        "local-gd",
        "--type",
        "local",
        "--model",
        "some/model",
        "--revision",
        "abc123",
        "--device",
        "cpu",
        "--precision",
        "fp32",
        "--json",
    )
    cli_ok(
        root,
        "inference",
        "create",
        "remote",
        "--type",
        "http",
        "--model",
        "some/model",
        "--revision",
        "abc123",
        "--endpoint",
        "https://example.invalid/predict",
    )

    listed = json.loads(cli_ok(root, "inference", "list", "--json"))
    assert {one["name"] for one in listed["items"]} == {"local-gd", "remote"}
    shown = json.loads(cli_ok(root, "inference", "show", "local-gd", "--json"))
    assert shown["weights_cache"] is None

    refused = cli_run(root, "inference", "download", "local-gd", "--json")
    assert refused.exit_code == 1, refused.output
    assert json.loads(refused.stdout)["error"]["code"] == CODE
    assert "Traceback" not in refused.stderr
    _untouched(root)


def test_mcp_lists_connections_and_refuses_a_local_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, unpublished_platform: RuntimeProfile
) -> None:
    root = mcp_workspace(monkeypatch, tmp_path)
    assert payload(call("create_inference_connection", **LOCAL))["weights_cache"] is None
    payload(call("create_inference_connection", **HTTP))

    listed = payload(call("list_inference_connections"))
    assert {one["name"] for one in listed["items"]} == {"local-gd", "remote"}

    refused = error(call("download_connection_weights", connection="local-gd"))
    assert refused["code"] == CODE
    _untouched(root)
