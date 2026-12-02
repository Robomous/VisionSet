"""`visionset server` on a port it cannot have: one sentence and exit 1, before uvicorn (#1453).

Left to uvicorn, a failed bind is ``sys.exit`` raised inside ``asyncio.run``, which
CPython 3.14.4 answers with SIGSEGV — exit 139 instead of 1. The subprocess test is
the one that saw it; the in-process ones pin that uvicorn is never reached.
"""

import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from visionset.cli.main import app
from visionset.kernel.services import WORKSPACE_ENV_VAR, WorkspaceService

runner = CliRunner()


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(WORKSPACE_ENV_VAR, "")


@pytest.fixture()
def workspace_root(tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    return root


@pytest.fixture()
def busy_port() -> Iterator[int]:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        yield holder.getsockname()[1]


@pytest.fixture()
def uvicorn_calls(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    calls: list[object] = []
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: calls.append(args))
    return calls


def test_a_busy_port_is_refused_before_uvicorn_is_started(
    workspace_root: Path, busy_port: int, uvicorn_calls: list[object]
) -> None:
    result = runner.invoke(
        app, ["server", "--port", str(busy_port), "--workspace", str(workspace_root)]
    )
    assert result.exit_code == 1
    assert uvicorn_calls == []
    assert f"port {busy_port} on 127.0.0.1 is already in use; pass --port" in result.stderr


def test_a_busy_port_prints_no_banner_that_claims_a_url(
    workspace_root: Path, busy_port: int, uvicorn_calls: list[object]
) -> None:
    result = runner.invoke(
        app, ["server", "--port", str(busy_port), "--workspace", str(workspace_root)]
    )
    assert "UI and API" not in result.stderr


def test_an_address_this_host_does_not_have_is_refused_with_the_reason(
    workspace_root: Path, uvicorn_calls: list[object]
) -> None:
    result = runner.invoke(
        app, ["server", "--host", "192.0.2.1", "--port", "8765", "--workspace", str(workspace_root)]
    )
    assert result.exit_code == 1
    assert uvicorn_calls == []
    assert "cannot bind 192.0.2.1 port 8765" in result.stderr


def test_a_free_port_reaches_uvicorn(workspace_root: Path, uvicorn_calls: list[object]) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free = probe.getsockname()[1]
    result = runner.invoke(app, ["server", "--port", str(free), "--workspace", str(workspace_root)])
    assert result.exit_code == 0
    assert len(uvicorn_calls) == 1


def test_the_installed_command_exits_one_on_a_busy_port(
    workspace_root: Path, busy_port: int
) -> None:
    completed = subprocess.run(
        [str(Path(sys.executable).parent / "visionset"), "server", "--port", str(busy_port)],
        cwd=workspace_root,
        env={**os.environ, WORKSPACE_ENV_VAR: str(workspace_root)},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert completed.returncode == 1, completed.stderr
    assert "already in use; pass --port" in completed.stderr


def test_a_host_uvicorn_cannot_resolve_is_refused_before_uvicorn_is_started(
    workspace_root: Path, uvicorn_calls: list[object]
) -> None:
    result = runner.invoke(
        app, ["server", "--host", "[::1]", "--port", "8765", "--workspace", str(workspace_root)]
    )
    assert result.exit_code == 1
    assert uvicorn_calls == []
    assert "cannot bind [::1] port 8765" in result.stderr
