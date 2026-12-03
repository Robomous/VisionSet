"""A revision with no safetensors weights is one refusal on every surface.

The code, reason and details are the same value on REST, the CLI and MCP, and the
remedy each surface prints says the machine is fine and the model choice is not.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from tests.cli._flow import runner
from tests.mcp._flow import call, error
from tests.server._api import api_client

from visionset.cli.main import app
from visionset.inference import weights as weights_module

MODEL = "acme/pickled"
REVISION = "r1"
PICKLED = [SimpleNamespace(rfilename="pytorch_model.bin", size=10)]


@pytest.fixture()
def pickled_hub(monkeypatch: pytest.MonkeyPatch) -> None:
    hub = SimpleNamespace(model_info=lambda *_, **__: SimpleNamespace(siblings=PICKLED))
    monkeypatch.setattr(weights_module, "imported", lambda _name: hub)
    weights_module.known_sizes().clear()


def _rest(tmp_path: Path) -> dict[str, Any]:
    with api_client(tmp_path / "ws") as client:
        response = client.get(
            "/inference/download-size", params={"model_id": MODEL, "model_revision": REVISION}
        )
    body = response.json()
    detail = {key: value for key, value in body["detail"].items() if key != "incident_id"}
    return {"code": body["code"], "detail": detail}


def _cli() -> tuple[dict[str, Any], str]:
    result = runner.invoke(app, ["inference", "size", MODEL, "--revision", REVISION, "--json"])
    assert result.exit_code == 1, result.output
    refusal = json.loads(result.stdout)["error"]
    return {"code": refusal["code"], "detail": refusal["detail"]}, result.stderr


def _mcp() -> tuple[dict[str, Any], str]:
    refusal = error(call("model_download_size", model_id=MODEL, model_revision=REVISION))
    return {"code": refusal["code"], "detail": refusal["detail"]}, refusal["hint"]


@pytest.mark.usefixtures("pickled_hub")
def test_every_surface_publishes_one_code_and_one_detail_and_a_model_choice_remedy(
    tmp_path: Path,
) -> None:
    rest = _rest(tmp_path)
    cli, cli_remedy = _cli()
    mcp, mcp_remedy = _mcp()

    assert rest["code"] == "INFERENCE_SECURITY_RESTRICTED"
    assert rest["detail"]["reason"] == "safetensors_required"
    assert rest == cli == mcp
    for remedy in (cli_remedy, mcp_remedy):
        assert "other local models can still run" in remedy
        assert "No local model can run" not in remedy
