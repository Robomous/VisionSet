"""``visionset mcp`` — resolving the workspace, then handing stdio to the child.

The command itself is four lines of real work, and all four are worth pinning:
the workspace is resolved with the full precedence, stated in the environment
*before* the child starts, refused at a terminal when it is not a workspace, and
the child is spawned rather than imported.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from visionset.cli import mcp as mcp_module
from visionset.cli.main import app
from visionset.cli.mcp import ALLOW_DESTRUCTIVE_ENV
from visionset.kernel.domain import BACKUP_MANIFEST_FILENAME
from visionset.kernel.services import DB_FILENAME, WORKSPACE_ENV_VAR, WorkspaceService

runner = CliRunner()


class Spawn:
    """Records the one subprocess call, with the environment as it stood *inside* it.

    Snapshotting ``os.environ`` here rather than after the command returns is the
    whole point: asserting afterwards would only prove the variable was set at
    some point, and the claim worth making is that it was set before the server
    started.
    """

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.argv: list[str] | None = None
        self.env: dict[str, str] = {}

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[bytes]:
        self.argv = argv
        self.env = dict(os.environ)
        return subprocess.CompletedProcess(argv, self.returncode)


@pytest.fixture(autouse=True)
def _no_ambient_workspace(monkeypatch: pytest.MonkeyPatch) -> None:
    # The destructive switch is written by this command too and is read in-process by
    # `visionset.mcp`, so a leaked `1` changes what later MCP tests are told.
    monkeypatch.setenv(ALLOW_DESTRUCTIVE_ENV, "")
    # `setenv(..., "")`, never `delenv(..., raising=False)` — the latter records no
    # undo when the variable was already absent, and this command *writes* the
    # variable, so it would leak into every module collected after this one. An
    # empty value is what `resolve_workspace_root` and a shell both read as unset.
    monkeypatch.setenv(WORKSPACE_ENV_VAR, "")


@pytest.fixture
def spawn(monkeypatch: pytest.MonkeyPatch) -> Spawn:
    recorder = Spawn()
    # `subprocess.run` is patched directly: it is a documented public entry point,
    # so no seam had to be invented to make this testable.
    monkeypatch.setattr(subprocess, "run", recorder)
    return recorder


def _workspace(tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    WorkspaceService.init(root).close()
    return root


def test_the_flag_names_the_workspace_and_the_child_is_told_before_it_starts(
    tmp_path: Path, spawn: Spawn
) -> None:
    root = _workspace(tmp_path)
    result = runner.invoke(app, ["mcp", "--workspace", str(root)])
    assert result.exit_code == 0
    assert spawn.env[WORKSPACE_ENV_VAR] == str(root)


def test_the_child_is_this_interpreter_running_the_server_module(
    tmp_path: Path, spawn: Spawn
) -> None:
    # Named rather than imported: import-linter forbids `visionset.cli` importing
    # `visionset.mcp`, and stdio has to be inherited by a real process anyway.
    root = _workspace(tmp_path)
    runner.invoke(app, ["mcp", "--workspace", str(root)])
    assert spawn.argv == [sys.executable, "-P", "-m", "visionset.mcp.main"]


def test_the_environment_variable_is_used_when_no_flag_is_given(
    tmp_path: Path, spawn: Spawn, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _workspace(tmp_path)
    monkeypatch.setenv(WORKSPACE_ENV_VAR, str(root))
    assert runner.invoke(app, ["mcp"]).exit_code == 0
    assert spawn.env[WORKSPACE_ENV_VAR] == str(root)


def test_the_working_directory_is_walked_upward_when_nobody_said(
    tmp_path: Path, spawn: Spawn, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _workspace(tmp_path)
    below = root / "deeper" / "still"
    below.mkdir(parents=True)
    monkeypatch.chdir(below)
    assert runner.invoke(app, ["mcp"]).exit_code == 0
    # The command applies the full precedence and then *states* it, so the child's
    # own resolver stops at branch 2 and the two cannot disagree.
    assert spawn.env[WORKSPACE_ENV_VAR] == str(root)


def test_the_flag_pointed_below_a_workspace_does_not_walk_up_to_it(
    tmp_path: Path, spawn: Spawn
) -> None:
    # This branch's own walk-negative, the sibling of `visionset server`'s and of the
    # kernel's. A stated directory is somebody saying which workspace, and trading
    # it for its parent is how an agent is pointed at the wrong one.
    root = _workspace(tmp_path)
    below = root / "deeper"
    below.mkdir()
    result = runner.invoke(app, ["mcp", "--workspace", str(below)])
    assert result.exit_code == 0
    assert spawn.env[WORKSPACE_ENV_VAR] == str(below)


def test_a_directory_with_no_workspace_still_starts_the_server(
    tmp_path: Path, spawn: Spawn
) -> None:
    # A client reports a server that exits as failed and remembers the failure, so the
    # server must start and let its tools say what is missing.
    result = runner.invoke(app, ["mcp", "--workspace", str(tmp_path)])
    assert result.exit_code == 0
    assert spawn.argv is not None
    assert spawn.env[WORKSPACE_ENV_VAR] == str(tmp_path)
    assert "init_workspace" in result.stderr


def test_a_workspace_that_does_not_exist_yet_still_starts_the_server(
    tmp_path: Path, spawn: Spawn
) -> None:
    missing = tmp_path / "later"
    result = runner.invoke(app, ["mcp", "--workspace", str(missing)])
    assert result.exit_code == 0
    assert spawn.env[WORKSPACE_ENV_VAR] == str(missing)
    assert not missing.exists()


def test_the_server_starts_from_a_working_directory_with_no_workspace_above_it(
    tmp_path: Path, spawn: Spawn, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["mcp"])
    assert result.exit_code == 0
    assert spawn.env[WORKSPACE_ENV_VAR] == str(tmp_path.resolve())


def test_a_file_is_still_refused_before_anything_spawns(tmp_path: Path, spawn: Spawn) -> None:
    target = tmp_path / "file"
    target.write_text("x")
    result = runner.invoke(app, ["mcp", "--workspace", str(target)])
    assert result.exit_code == 1
    assert "Error:" in result.stderr
    assert spawn.argv is None


def test_a_backup_is_still_refused_before_anything_spawns(tmp_path: Path, spawn: Spawn) -> None:
    (tmp_path / BACKUP_MANIFEST_FILENAME).write_text("{}")
    result = runner.invoke(app, ["mcp", "--workspace", str(tmp_path)])
    assert result.exit_code == 1
    assert spawn.argv is None


def test_a_damaged_workspace_is_still_refused_before_anything_spawns(
    tmp_path: Path, spawn: Spawn
) -> None:
    (tmp_path / DB_FILENAME).write_text("not a database")
    result = runner.invoke(app, ["mcp", "--workspace", str(tmp_path)])
    assert result.exit_code == 1
    assert spawn.argv is None


def test_a_real_server_with_no_workspace_answers_the_handshake_and_a_tool_call(
    tmp_path: Path,
) -> None:
    """The reported failure: `visionset mcp` exited 1 here, so a client saw no server at all."""
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "t", "version": "0"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "list_projects", "arguments": {}},
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "init_workspace", "arguments": {}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "list_projects", "arguments": {}},
        },
    ]
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", WORKSPACE_ENV_VAR}}
    workdir = tmp_path / "project"
    workdir.mkdir()
    server = subprocess.Popen(
        [str(Path(sys.executable).parent / "visionset"), "mcp"],
        cwd=workdir,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    answers: dict[int, Any] = {}
    try:
        assert server.stdin is not None and server.stdout is not None
        for request in requests:
            server.stdin.write(json.dumps(request).encode() + b"\n")
            server.stdin.flush()
            if "id" in request:
                answers[request["id"]] = json.loads(server.stdout.readline())["result"]
        server.stdin.close()
        assert server.wait(timeout=60) == 0
    finally:
        server.kill()
        server.communicate()
    refused = answers[2]["structuredContent"]["error"]
    assert refused["code"] == "NOT_A_WORKSPACE"
    assert "init_workspace" in refused["hint"]
    assert answers[3]["structuredContent"]["path"] == str(workdir.resolve())
    assert answers[4]["structuredContent"]["items"] == []
    assert (workdir / DB_FILENAME).is_file()


def test_the_banner_goes_to_stderr_because_stdout_is_the_protocol(
    tmp_path: Path, spawn: Spawn
) -> None:
    # A single stray line on stdout would corrupt the JSON-RPC stream before the
    # first message. This is the assertion that keeps it that way.
    root = _workspace(tmp_path)
    result = runner.invoke(app, ["mcp", "--workspace", str(root)])
    assert result.stdout == ""
    assert str(root) in result.stderr


def test_the_childs_exit_code_is_this_commands_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _workspace(tmp_path)
    monkeypatch.setattr(subprocess, "run", Spawn(returncode=3))
    assert runner.invoke(app, ["mcp", "--workspace", str(root)]).exit_code == 3


def test_no_workspace_sidecar_is_left_behind_for_the_child_to_recover(
    tmp_path: Path, spawn: Spawn
) -> None:
    # The pre-flight open closes again, which checkpoints the WAL. The child is
    # about to open the same file.
    root = _workspace(tmp_path)
    runner.invoke(app, ["mcp", "--workspace", str(root)])
    assert not (root / "visionset.db-wal").exists()


def test_the_command_is_listed_in_the_help() -> None:
    assert "mcp" in runner.invoke(app, ["--help"]).stdout


def test_the_cli_does_not_import_the_mcp_package() -> None:
    # The independence contract in prose, asserted where a reader will see it.
    # import-linter enforces it in CI; this fails at the point of the mistake.
    source = Path(mcp_module.__file__).read_text()
    assert "import visionset.mcp" not in source
    assert "from visionset.mcp" not in source


# --- the destructive posture --------------------------------------------------


def test_the_destructive_tools_are_off_unless_the_flag_is_passed(
    tmp_path: Path, spawn: Spawn
) -> None:
    """The default, and it is a `0` rather than an absence.

    Stated in both directions on purpose: a `1` left in the parent environment —
    by a shell profile, by a client's config, by an earlier run — must not
    quietly re-arm a server somebody started *without* the flag.
    """
    root = _workspace(tmp_path)
    runner.invoke(app, ["mcp", "--workspace", str(root)])

    assert spawn.env[ALLOW_DESTRUCTIVE_ENV] == "0"


def test_an_inherited_one_does_not_survive_a_run_without_the_flag(
    tmp_path: Path, spawn: Spawn, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(ALLOW_DESTRUCTIVE_ENV, "1")
    root = _workspace(tmp_path)

    runner.invoke(app, ["mcp", "--workspace", str(root)])

    assert spawn.env[ALLOW_DESTRUCTIVE_ENV] == "0"


def test_the_flag_arms_them(tmp_path: Path, spawn: Spawn) -> None:
    root = _workspace(tmp_path)
    result = runner.invoke(app, ["mcp", "--workspace", str(root), "--allow-destructive"])

    assert result.exit_code == 0
    assert spawn.env[ALLOW_DESTRUCTIVE_ENV] == "1"


def test_the_banner_says_which_posture_this_server_has(tmp_path: Path, spawn: Spawn) -> None:
    """On stderr with the rest of it, because stdout is the protocol.

    Worth printing: an operator wiring up a client has no other way to see which
    of the two servers they started, and the difference is whether an agent can
    delete a project.
    """
    root = _workspace(tmp_path)

    quiet = runner.invoke(app, ["mcp", "--workspace", str(root)])
    armed = runner.invoke(app, ["mcp", "--workspace", str(root), "--allow-destructive"])

    assert "destructive tools  not offered" in quiet.stderr
    assert "destructive tools  offered" in armed.stderr


def test_the_two_packages_spell_the_variable_the_same_way() -> None:
    """The one place the duplication can be checked.

    `cli/mcp.py` names the variable as a literal because import-linter forbids
    `visionset.cli` importing `visionset.mcp` at all — the same reason
    `SERVER_MODULE` is a string. A test is outside both packages and may import
    each, which is what keeps the two spellings from drifting.
    """
    from visionset.mcp.main import ALLOW_DESTRUCTIVE_ENV as SERVER_SIDE

    assert ALLOW_DESTRUCTIVE_ENV == SERVER_SIDE


@pytest.mark.parametrize(
    ("shadow", "pythonpath"),
    [
        ("mcp", None),
        ("mcp", ""),
        ("mcp", ":"),
        ("mcp", "."),
        ("visionset", None),
        ("visionset", ""),
    ],
)
def test_a_package_planted_in_the_working_directory_is_not_imported(
    tmp_path: Path, shadow: str, pythonpath: str | None
) -> None:
    root = _workspace(tmp_path)
    hostile = tmp_path / "project"
    marker = tmp_path / "ran"
    (hostile / shadow).mkdir(parents=True)
    (hostile / shadow / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('imported')\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONSAFEPATH"}}
    if pythonpath is not None:
        env["PYTHONPATH"] = pythonpath
    completed = subprocess.run(
        [str(Path(sys.executable).parent / "visionset"), "mcp", "--workspace", str(root)],
        cwd=hostile,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert b"MCP server on stdio" in completed.stderr
    assert not marker.exists()


@pytest.mark.parametrize("pythonpath", [":", "."])
def test_launcher_residual_a_relative_pythonpath_imports_a_planted_visionset(
    tmp_path: Path, pythonpath: str
) -> None:
    """A known limit of #1308, pinned so a fix flips it deliberately (see docs/content/security.md).

    The launcher imports `visionset` before our code can drop the relative entry,
    so planted code runs and the launcher dies on the missing submodule.
    """
    root = _workspace(tmp_path)
    hostile = tmp_path / "project"
    marker = tmp_path / "ran"
    (hostile / "visionset").mkdir(parents=True)
    (hostile / "visionset" / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('imported')\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"}
    env["PYTHONPATH"] = pythonpath
    completed = subprocess.run(
        [str(Path(sys.executable).parent / "visionset"), "mcp", "--workspace", str(root)],
        cwd=hostile,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=60,
        check=False,
    )
    assert marker.exists()
    assert completed.returncode != 0
    assert completed.stdout == b""
