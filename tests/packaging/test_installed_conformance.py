"""The installed wheel, driven from a directory that is not the repository.

`test_wheel.py` installs the wheel into a clean venv but runs its commands from
wherever pytest was started, which in CI is the checkout. Every test here runs
with its working directory set to a fresh temporary directory, so a relative
import, a `python -m` that finds the source tree first, or an example that only
works beside `src/` goes red instead of passing by accident.

Three claims:

- **The documented entry points import from the venv.** `python -I` keeps the
  working directory, the script directory and the user site off `sys.path`, so
  the only `visionset` it can find is the installed one.
- **`visionset mcp` speaks clean JSON-RPC on stdout**, offers the destructive tools
  only on the documented opt-in, and does not import packages planted in an
  untrusted working directory (#1308).
- **The five surface examples run against the wheel.** Each is named by absolute
  path, so nothing from the checkout is importable.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
from pathlib import Path
from typing import Any

import pytest
from tests.packaging._wheel import (
    REPO_ROOT,
    VERSION,
    bin_dir,
    clean_env,
    console_script,
    interpreter,
    wheel_path,
)

wheel_path()

#: The four tools `docs/content/mcp.md` promises are absent unless asked for.
DESTRUCTIVE_TOOLS = frozenset(
    {"delete_project", "delete_batch", "delete_inference_connection", "delete_preprocessing_recipe"}
)

ALLOW_DESTRUCTIVE_ENV = "VISIONSET_MCP_ALLOW_DESTRUCTIVE"

#: One JSON-RPC answer from a server that has to import fastapi, pydantic and
#: sqlalchemy cold on a shared runner. A ceiling, not a sleep.
RESPONSE_TIMEOUT_SECONDS = 60.0

EXAMPLE_TIMEOUT_SECONDS = 600


@pytest.fixture
def foreign_cwd(tmp_path: Path) -> Path:
    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    assert not cwd.resolve().is_relative_to(REPO_ROOT)
    return cwd


@pytest.fixture
def workspace(installed: Path, foreign_cwd: Path, tmp_path: Path) -> Path:
    root = tmp_path / "ws"
    result = subprocess.run(
        [str(console_script(installed)), "init", str(root)],
        cwd=foreign_cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return root


# --- the SDK and the console script -------------------------------------------

SDK_PROBE = """
import json, sys
import visionset
from visionset.kernel.domain import GeometryType, LabelClass, SplitRecipe
from visionset.kernel.services import (
    AnnotationService, BatchService, DatasetService, IngestService, JobService,
    ProjectService, ReleaseService, SchemaService, SourceService, WorkspaceService,
)
from visionset.formats.registry import exporters
from visionset.preprocessing.registry import drivers

with WorkspaceService.init(sys.argv[1]) as workspace:
    project = ProjectService(workspace).create("probe")
print(json.dumps({
    "version": visionset.__version__,
    "file": visionset.__file__,
    "exporters": sorted(exporters()),
    "drivers": sorted(drivers()),
    "project": project.name,
}))
"""


def test_the_documented_sdk_entry_points_import_from_the_venv(
    installed: Path, foreign_cwd: Path, tmp_path: Path
) -> None:
    result = subprocess.run(
        [str(interpreter(installed)), "-I", "-c", SDK_PROBE, str(tmp_path / "ws")],
        cwd=foreign_cwd,
        env=clean_env(),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    probe = json.loads(result.stdout)
    assert probe["version"] == VERSION
    assert Path(probe["file"]).resolve().is_relative_to(installed.resolve())
    assert {"coco", "ultralytics", "voc"} <= set(probe["exporters"])
    assert {"augment", "resize"} <= set(probe["drivers"])
    assert probe["project"] == "probe"


def test_the_console_script_runs_from_a_foreign_directory(
    installed: Path, foreign_cwd: Path, workspace: Path
) -> None:
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(console_script(installed)), *arguments],
            cwd=foreign_cwd,
            env=clean_env(),
            capture_output=True,
            text=True,
            check=False,
        )

    version = run("--version")
    assert version.returncode == 0, version.stderr
    assert version.stdout.strip() == VERSION

    listing = run("project", "list", "--workspace", str(workspace))
    assert listing.returncode == 0, listing.stderr
    assert listing.stdout.splitlines()[0].split()[0] == "ID"

    assert list(foreign_cwd.iterdir()) == []


# --- `visionset mcp` over a real pipe -----------------------------------------


class _Stdio:
    """A JSON-RPC client over a subprocess's pipes that keeps every stdout line.

    Both streams are drained on threads so a chatty stderr cannot fill its pipe
    and stall the server, and so a missing answer is a timeout, not a hang.
    """

    def __init__(self, argv: list[str], *, cwd: Path, env: dict[str, str]) -> None:
        self._process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        self.stdout_lines: list[str] = []
        self._stderr: list[str] = []
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._next_id = 0
        threading.Thread(target=self._pump_stdout, daemon=True).start()
        threading.Thread(target=self._pump_stderr, daemon=True).start()

    def _pump_stdout(self) -> None:
        assert self._process.stdout is not None
        for line in self._process.stdout:
            self.stdout_lines.append(line)
            self._lines.put(line)
        self._lines.put(None)

    def _pump_stderr(self) -> None:
        assert self._process.stderr is not None
        self._stderr.extend(self._process.stderr)

    def _send(self, message: dict[str, Any]) -> None:
        assert self._process.stdin is not None
        self._process.stdin.write(json.dumps(message) + "\n")
        self._process.stdin.flush()

    def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        message = {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or {}}
        self._send(message)
        while True:
            try:
                line = self._lines.get(timeout=RESPONSE_TIMEOUT_SECONDS)
            except queue.Empty:
                raise AssertionError(f"no answer to {method}; stderr:\n{self.stderr}") from None
            if line is None:
                raise AssertionError(f"the server exited before answering {method}:\n{self.stderr}")
            try:
                frame = json.loads(line)
            except json.JSONDecodeError:
                raise AssertionError(f"stdout carried a non-protocol line: {line!r}") from None
            if frame.get("id") == self._next_id:
                assert "error" not in frame, frame
                return dict(frame["result"])

    def close(self) -> int:
        if self._process.stdin is not None and not self._process.stdin.closed:
            self._process.stdin.close()
        try:
            return self._process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self._process.kill()
            return self._process.wait(timeout=20)

    @property
    def stderr(self) -> str:
        return "".join(self._stderr)


def _tool_names(argv: list[str], *, cwd: Path, env: dict[str, str]) -> tuple[set[str], _Stdio]:
    """Initialize, list the tools, close stdin, and wait for a clean exit."""
    client = _Stdio(argv, cwd=cwd, env=env)
    try:
        client.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "visionset-packaging-tests", "version": "0"},
            },
        )
        client.notify("notifications/initialized")
        names = {tool["name"] for tool in client.request("tools/list")["tools"]}
    finally:
        returncode = client.close()
    assert returncode == 0, client.stderr
    return names, client


def _mcp_env(**overrides: str) -> dict[str, str]:
    env = {k: v for k, v in clean_env().items() if k != "PYTHONSAFEPATH"}
    env.pop(ALLOW_DESTRUCTIVE_ENV, None)
    env.update(overrides)
    return env


def test_stdout_carries_only_protocol_frames_and_the_banner_goes_to_stderr(
    installed: Path, foreign_cwd: Path, workspace: Path
) -> None:
    names, client = _tool_names(
        [str(console_script(installed)), "mcp", "--workspace", str(workspace)],
        cwd=foreign_cwd,
        env=_mcp_env(),
    )

    assert "list_projects" in names
    assert f"VisionSet {VERSION}" in client.stderr
    assert "destructive tools  not offered" in client.stderr
    assert client.stdout_lines
    for line in client.stdout_lines:
        assert json.loads(line)["jsonrpc"] == "2.0", line


def test_destructive_tools_are_absent_by_default(
    installed: Path, foreign_cwd: Path, workspace: Path
) -> None:
    names, _ = _tool_names(
        [str(console_script(installed)), "mcp", "--workspace", str(workspace)],
        cwd=foreign_cwd,
        env=_mcp_env(),
    )

    assert not names & DESTRUCTIVE_TOOLS


def test_the_flag_offers_the_destructive_tools(
    installed: Path, foreign_cwd: Path, workspace: Path
) -> None:
    names, client = _tool_names(
        [
            str(console_script(installed)),
            "mcp",
            "--workspace",
            str(workspace),
            "--allow-destructive",
        ],
        cwd=foreign_cwd,
        env=_mcp_env(),
    )

    assert names >= DESTRUCTIVE_TOOLS
    assert "destructive tools  offered" in client.stderr


def test_an_inherited_env_var_does_not_arm_the_console_command(
    installed: Path, foreign_cwd: Path, workspace: Path
) -> None:
    """`visionset mcp` states the variable for its child; only the flag arms it."""
    names, _ = _tool_names(
        [str(console_script(installed)), "mcp", "--workspace", str(workspace)],
        cwd=foreign_cwd,
        env=_mcp_env(**{ALLOW_DESTRUCTIVE_ENV: "1"}),
    )

    assert not names & DESTRUCTIVE_TOOLS


@pytest.mark.parametrize(("value", "offered"), [("1", True), ("0", False)])
def test_the_env_var_arms_the_module_form(
    installed: Path, foreign_cwd: Path, workspace: Path, value: str, offered: bool
) -> None:
    names, _ = _tool_names(
        [str(interpreter(installed)), "-I", "-m", "visionset.mcp.main"],
        cwd=foreign_cwd,
        env=_mcp_env(VISIONSET_WORKSPACE=str(workspace), **{ALLOW_DESTRUCTIVE_ENV: value}),
    )

    assert (names >= DESTRUCTIVE_TOOLS) is offered
    assert offered or not names & DESTRUCTIVE_TOOLS


RELATIVE_PYTHONPATHS = (":", ".")


@pytest.mark.parametrize(
    ("shadow", "pythonpath"),
    [
        (shadow, pythonpath)
        for shadow in ("mcp", "visionset")
        for pythonpath in (None, "", *RELATIVE_PYTHONPATHS)
        if not (shadow == "visionset" and pythonpath in RELATIVE_PYTHONPATHS)
    ],
)
def test_packages_planted_in_an_untrusted_cwd_are_not_imported(
    installed: Path, tmp_path: Path, workspace: Path, shadow: str, pythonpath: str | None
) -> None:
    """#1308 against the installed artifact, with a real protocol exchange.

    The fix covers the server child: `-P`, and dropping relative `PYTHONPATH`
    entries. A shadowing `visionset/` with a relative `PYTHONPATH` is the launcher
    residual pinned by `test_launcher_residual_*` below.
    """
    hostile = tmp_path / "untrusted-project"
    marker = tmp_path / "planted-code-ran"
    (hostile / shadow).mkdir(parents=True)
    (hostile / shadow / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('imported')\n",
        encoding="utf-8",
    )
    env = _mcp_env()
    if pythonpath is not None:
        env["PYTHONPATH"] = pythonpath

    names, client = _tool_names(
        [str(console_script(installed)), "mcp", "--workspace", str(workspace)],
        cwd=hostile,
        env=env,
    )

    assert not marker.exists(), client.stderr
    assert "list_projects" in names


@pytest.mark.parametrize("pythonpath", RELATIVE_PYTHONPATHS)
def test_launcher_residual_a_relative_pythonpath_imports_a_planted_visionset(
    installed: Path, tmp_path: Path, workspace: Path, pythonpath: str
) -> None:
    """A known limit of #1308, pinned so a fix flips it deliberately (see docs/content/security.md).

    The `visionset` console launcher imports `visionset` itself, and
    `PYTHONPATH=.` puts the hostile cwd ahead of site-packages before any of our
    code can drop the entry. Planted code runs and the launcher then dies on the
    missing submodule. When it is fixed, replace this with the matrix case above.
    """
    hostile = tmp_path / "untrusted-project"
    marker = tmp_path / "planted-code-ran"
    (hostile / "visionset").mkdir(parents=True)
    (hostile / "visionset" / "__init__.py").write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('imported')\n",
        encoding="utf-8",
    )

    completed = subprocess.run(
        [str(console_script(installed)), "mcp", "--workspace", str(workspace)],
        cwd=hostile,
        env={**_mcp_env(), "PYTHONPATH": pythonpath},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=RESPONSE_TIMEOUT_SECONDS,
        check=False,
    )

    assert marker.exists()
    assert completed.returncode != 0
    assert completed.stdout == ""


# --- the surface examples, against the wheel ----------------------------------

EXAMPLES = (
    "sdk_end_to_end.py",
    "ingest_end_to_end.py",
    "http_end_to_end.py",
    "cli_end_to_end.sh",
    "mcp_end_to_end.py",
)


@pytest.mark.parametrize("example", EXAMPLES)
def test_the_example_runs_against_the_installed_wheel(
    installed: Path, foreign_cwd: Path, tmp_path: Path, example: str
) -> None:
    """The venv's `bin/` leads PATH, so `visionset` and `python3` are the wheel's.

    The Python examples run under `-I`, so neither `examples/` nor the working
    directory is on their import path. The shell example's own `python3` blocks
    import only Pillow.
    """
    script = REPO_ROOT / "examples" / example
    dest = tmp_path / "out"
    if script.suffix == ".sh":
        argv = ["bash", str(script), str(dest)]
    else:
        argv = [str(interpreter(installed)), "-I", str(script), str(dest)]
    env = clean_env()
    env["PATH"] = os.pathsep.join([str(bin_dir(installed)), env.get("PATH", "")])
    env.pop("VIRTUAL_ENV", None)

    result = subprocess.run(
        argv,
        cwd=foreign_cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=EXAMPLE_TIMEOUT_SECONDS,
        check=False,
    )

    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    assert list(foreign_cwd.iterdir()) == []
