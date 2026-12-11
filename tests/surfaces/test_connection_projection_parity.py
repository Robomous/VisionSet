"""One inference connection, one document, on REST, the CLI and MCP.

Every surface reads a connection through ``visionset.inference.read_connections``:
the family backfill for a ``ready`` row that never recorded its model type, the
latest download and integrity check from the job queue, and the cache. Each
surface here reads its own copy of the same workspace, so each has to do the
backfill itself, and the documents must be equal value for value.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.cli._flow import payload as cli_payload
from tests.inference.test_text_recognition import DETECT, RECOGNIZE, ReaderDriver, install
from tests.mcp._flow import call, payload
from tests.server._api import api_workspace, served_app
from tests.server._jobs import ManualDispatcher

from visionset.inference import fetch_weights
from visionset.inference import weights as weights_module
from visionset.kernel.domain import (
    INTEGRITY_CHECK_JOB_TYPE,
    WEIGHT_DOWNLOAD_JOB_TYPE,
    BackgroundJobSpec,
    ConnectionType,
    DownloadSize,
    connection_job_payload,
)
from visionset.kernel.errors import LocalInferenceUnavailable
from visionset.kernel.services import (
    WORKSPACE_ENV_VAR,
    InferenceConnectionService,
    WorkspaceService,
)

NAME = "older"
FAMILY = "grounding-dino"
#: Rewritten by the backfill's own write, so it is the one value a reading moves.
_VOLATILE = {"updated_at"}


def _no_runtime(*_: Any, **__: Any) -> str:
    raise LocalInferenceUnavailable("'transformers' is not installed here")


@pytest.fixture()
def older(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, str]:
    """A workspace holding a ``ready`` local connection with no recorded family.

    Produced the way a shipped build produces it: a download on a machine that
    could not read the config. A download and a check are queued against it, so
    the runs a projection reads from the queue are not null.
    """
    monkeypatch.setattr(weights_module, "download", lambda *_, **__: tmp_path / "snapshot")
    monkeypatch.setattr(weights_module, "require", lambda: None)
    monkeypatch.setattr(
        weights_module,
        "download_size",
        lambda model_id, model_revision: DownloadSize(
            model_id=model_id, model_revision=model_revision, total_bytes=10, file_count=1
        ),
    )
    monkeypatch.setattr(weights_module, "family_of", _no_runtime)
    base = tmp_path / "base"
    secret = api_workspace(base)
    with WorkspaceService.open(base) as workspace:
        connections = InferenceConnectionService(workspace)
        made = connections.create(
            NAME,
            connection_type=ConnectionType.LOCAL,
            model_id="some/model",
            model_revision="abc123",
            device="cpu",
            precision="fp32",
        )
        fetch_weights(workspace, made.id)
        assert connections.get(made.id).model_family is None
        for job_type in (WEIGHT_DOWNLOAD_JOB_TYPE, INTEGRITY_CHECK_JOB_TYPE):
            workspace.job_queue.enqueue(
                BackgroundJobSpec(
                    type=job_type, payload=connection_job_payload(made.id), idempotent=True
                )
            )
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: FAMILY)
    monkeypatch.setenv(WORKSPACE_ENV_VAR, "")
    return base, secret


def _copy(base: Path, surface: str) -> Path:
    root = base.parent / surface
    shutil.copytree(base, root)
    return root


def _rest(root: Path, secret: str, read: Callable[[TestClient], Any]) -> Any:
    app = served_app(root, dispatcher=ManualDispatcher())
    with TestClient(app, headers={"Authorization": f"Bearer {secret}"}) as client:
        return read(client)


def _rest_json(response: Any) -> Any:
    assert response.status_code == 200, response.text
    return response.json()


def _stable(document: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in document.items() if key not in _VOLATILE}


def _readings(
    base: Path, secret: str, monkeypatch: pytest.MonkeyPatch, verb: str
) -> dict[str, dict[str, Any]]:
    """The one connection as each surface answers ``verb`` on its own copy."""
    rest_root, cli_root, mcp_root = (_copy(base, one) for one in ("rest", "cli", "mcp"))
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(mcp_root))
    if verb == "list":
        rest = _rest(
            rest_root,
            secret,
            lambda client: _rest_json(client.get("/inference/connections"))["items"][0],
        )
        cli = cli_payload(cli_root, "inference", "list")["items"][0]
        mcp = payload(call("list_inference_connections"))["items"][0]
    elif verb == "show":
        rest = _rest(
            rest_root,
            secret,
            lambda client: _rest_json(
                client.get(
                    "/inference/connections/"
                    + _rest_json(client.get("/inference/connections"))["items"][0]["id"]
                )
            ),
        )
        cli = cli_payload(cli_root, "inference", "show", NAME)
        mcp = payload(call("list_inference_connections"))["items"][0]
    else:
        rest = _rest(
            rest_root,
            secret,
            lambda client: _rest_json(
                client.patch(
                    "/inference/connections/"
                    + _rest_json(client.get("/inference/connections"))["items"][0]["id"],
                    json={"name": "renamed"},
                )
            ),
        )
        cli = cli_payload(cli_root, "inference", "update", NAME, "--name", "renamed")
        mcp = payload(call("update_inference_connection", connection=NAME, name="renamed"))
    return {"rest": rest, "cli": cli, "mcp": mcp}


@pytest.mark.parametrize("verb", ["list", "show"])
def test_an_older_ready_connection_reads_the_same_on_every_surface(
    older: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    base, secret = older
    readings = _readings(base, secret, monkeypatch, verb)

    assert readings["rest"]["capabilities"] == ["text_detect"]
    assert readings["rest"]["offers"] != []
    assert _stable(readings["cli"]) == _stable(readings["rest"])
    assert _stable(readings["mcp"]) == _stable(readings["rest"])


@pytest.mark.parametrize("verb", ["list", "show"])
def test_an_unadmitted_recognizer_is_offered_on_no_surface(
    older: tuple[Path, str], monkeypatch: pytest.MonkeyPatch, verb: str
) -> None:
    base, secret = older
    install(monkeypatch, ReaderDriver(with_evidence=False, offers=(RECOGNIZE, DETECT)))
    monkeypatch.setattr(weights_module, "family_of", lambda *_, **__: "acme_reader")

    readings = _readings(base, secret, monkeypatch, verb)

    for reading in readings.values():
        assert [offer["task"] for offer in reading["offers"]] == ["detect"]
        assert reading["capabilities"] == ["text_detect"]
    assert _stable(readings["cli"]) == _stable(readings["rest"])
    assert _stable(readings["mcp"]) == _stable(readings["rest"])


def test_an_update_answers_the_runs_and_the_backfill_on_every_surface(
    older: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """An edit returns what the listing would: the queued runs and the capabilities."""
    base, secret = older
    readings = _readings(base, secret, monkeypatch, "update")

    rest = readings["rest"]
    assert rest["name"] == "renamed"
    assert rest["download"]["state"] == "queued"
    assert rest["integrity_check"]["state"] == "queued"
    assert rest["capabilities"] == ["text_detect"]
    assert _stable(readings["cli"]) == _stable(rest)
    assert _stable(readings["mcp"]) == _stable(rest)


def test_the_backfill_is_the_documented_one_time_write_and_nothing_else(
    older: tuple[Path, str],
) -> None:
    """A read records the family the download would have, once; nothing else changes.

    What a surface derives from it (capabilities, offers, produces) and what it
    reads beside it (runs, cache) has no column and stays derived on every read.
    """
    base, _ = older
    root = _copy(base, "cli")
    with WorkspaceService.open(root) as workspace:
        before = InferenceConnectionService(workspace).get_by_name(NAME)

    cli_payload(root, "inference", "show", NAME)

    with WorkspaceService.open(root) as workspace:
        after = InferenceConnectionService(workspace).get_by_name(NAME)
    assert before.model_family is None
    assert after.model_family == FAMILY
    assert after.model_copy(update={"model_family": None, "updated_at": before.updated_at}) == (
        before
    )
