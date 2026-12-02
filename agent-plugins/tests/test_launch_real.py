"""The launcher as a client runs it: a real process, real pipes, real signals, a real server.

`RealServerTest` installs this checkout's own wheel through the launcher's bootstrap, offline,
and speaks MCP to it. `StubServerTest` stands a small script in for `visionset` through the
override, for what the real server cannot be made to do (ignore a signal, exit 7, leave a
straggler). Every process a test starts carries a tag in its environment, so a survivor is
found by scanning `/proc` even after it has been re-parented.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import _support
import launcher
from bootstrap import DATA_ENV, cached_prefixes
from discover import OVERRIDE_ENV, Host, load_bundle
from test_bootstrap_real import (
    _normal,
    alive,
    pip_installing,
    processes_using,
    repack_installed,
    stalling_index,
    wait_for,
)

LAUNCHER = _support.RUNTIME / "launch.py"
TAG = "VISIONSET_LAUNCH_TEST_TAG"
REPO_PYTHON = _support.REPO / ".venv" / "bin" / "python"
STEERING = {"PYTHONPATH": "/nonexistent", "PYTHONSTARTUP": "/nonexistent.py"}


def tagged(tag: str) -> list[int]:
    needle = f"{TAG}={tag}".encode()
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            environ = (entry / "environ").read_bytes().split(b"\0")
        except OSError:
            continue
        if needle in environ and alive(int(entry.name)):
            found.append(int(entry.name))
    return found


def survivors(tag: str, seconds: float = 8.0) -> list[int]:
    deadline = time.monotonic() + seconds
    while True:
        left = tagged(tag)
        if not left or time.monotonic() > deadline:
            return left
        time.sleep(0.05)


_SESSIONS: list[Session] = []


def release_sessions() -> None:
    while _SESSIONS:
        session = _SESSIONS.pop()
        process = session.process
        if process.poll() is None:
            process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(10)
        for reader in session.readers:
            reader.join(10)
        if any(reader.is_alive() for reader in session.readers):
            # A survivor still holds a pipe; closing it under a blocked reader would hang.
            continue
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                with contextlib.suppress(OSError):
                    stream.close()


def kill_tagged(tag: str) -> None:
    for pid in tagged(tag):
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)


def repository_site_packages() -> Path:
    """The synced repository environment the offline wheels come from, or a skip."""
    if shutil.which("uv") is None or not REPO_PYTHON.is_file():
        raise unittest.SkipTest("needs uv and a synced repository environment")
    site = next((_support.REPO / ".venv" / "lib").glob("python3*/site-packages"), None)
    if site is None:
        raise unittest.SkipTest("no site-packages in the repository environment")
    return site


def offline_runtime_env(root: Path, site: Path) -> dict[str, str]:
    """Build this checkout's wheel beside its locked dependencies, for an offline bootstrap.

    The environment returned gives the launcher a private home and data root under `root` and
    points pip at the wheel directory with the index switched off.
    """
    uv = shutil.which("uv")
    assert uv is not None
    wheels = root / "wheels"
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    build = [uv, "build", "--wheel", "--out-dir", str(wheels), str(_support.REPO)]
    subprocess.run(build, env=env, capture_output=True, check=True, timeout=300)
    exported = subprocess.run(
        [uv, "export", "--frozen", "--no-dev", "--no-hashes", "--no-emit-project"],
        env=env,
        cwd=_support.REPO,
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    ).stdout
    names = {
        _normal(match.group(1))
        for match in re.finditer(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", exported, re.M)
    }
    repack_installed(site, names, wheels)
    home = root / "home"
    home.mkdir()
    return {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        DATA_ENV: str(root / "plugin data"),
        "PIP_NO_INDEX": "1",
        "PIP_FIND_LINKS": str(wheels),
    }


class Session:
    """The launcher with piped stdio, read on threads so a full pipe never stalls it."""

    def __init__(
        self,
        python: str,
        launcher: Path,
        env: Mapping[str, str],
        cwd: Path,
        *args: str,
        command: list[str] | None = None,
    ) -> None:
        self.process = subprocess.Popen(
            command or [python, "-I", str(launcher), *args],
            env=dict(env),
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        self.stdout: list[bytes] = []
        self.stderr = bytearray()
        self.messages: queue.Queue[dict[str, Any]] = queue.Queue()
        _SESSIONS.append(self)
        self.readers = [
            threading.Thread(target=self._read_stdout, daemon=True),
            threading.Thread(target=self._read_stderr, daemon=True),
        ]
        for reader in self.readers:
            reader.start()

    def _read_stdout(self) -> None:
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.stdout.append(line)
            with contextlib.suppress(ValueError):
                self.messages.put(json.loads(line))

    def _read_stderr(self) -> None:
        stream = self.process.stderr
        assert stream is not None
        for chunk in iter(lambda: os.read(stream.fileno(), 65536), b""):
            self.stderr.extend(chunk)

    def send(self, message: dict[str, Any]) -> None:
        assert self.process.stdin is not None
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, ident: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                message = self.messages.get(timeout=1)
            except queue.Empty:
                if self.process.poll() is not None:
                    break
                continue
            if message.get("id") == ident:
                return message
        raise AssertionError(f"no answer to {method}; stderr: {self.stderr.decode()[-2000:]}")

    def handshake(self) -> dict[str, Any]:
        answer = self.request(
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "launch-test", "version": "0"},
            },
        )
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return answer

    def tools(self) -> list[str]:
        answer = self.request(2, "tools/list", {})
        return sorted(tool["name"] for tool in answer["result"]["tools"])

    def call(self, name: str) -> dict[str, Any]:
        answer = self.request(4, "tools/call", {"name": name, "arguments": {}})
        result: dict[str, Any] = answer["result"]
        return result

    def projects(self) -> list[str]:
        answer = self.request(3, "tools/call", {"name": "list_projects", "arguments": {}})
        result = answer["result"]
        assert not result.get("isError"), result
        document = result.get("structuredContent") or json.loads(result["content"][0]["text"])
        return sorted(project["name"] for project in document["items"])

    def close_stdin(self) -> None:
        assert self.process.stdin is not None
        with contextlib.suppress(OSError):
            self.process.stdin.close()

    def wait(self, seconds: float = 60) -> int:
        return self.process.wait(seconds)

    def protocol_only(self) -> list[dict[str, Any]]:
        documents = [json.loads(line) for line in self.stdout]
        for document in documents:
            assert document.get("jsonrpc") == "2.0", document
        return documents


class TaggedTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tag = uuid.uuid4().hex
        # Cleanups run last-in first-out: every tagged writer dies before a pipe is closed.
        self.addCleanup(release_sessions)
        self.addCleanup(kill_tagged, self.tag)

    def assertNoSurvivors(self) -> None:
        self.assertEqual(survivors(self.tag), [])


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
class RealServerTest(TaggedTestCase):
    _scratch: tempfile.TemporaryDirectory[str]
    root: Path
    base_env: dict[str, str]
    first: Session
    first_tag: str
    first_code: int
    first_tools: list[str]
    first_projects: list[str]

    @classmethod
    def setUpClass(cls) -> None:
        site = repository_site_packages()
        cls._scratch = tempfile.TemporaryDirectory()
        cls.root = Path(cls._scratch.name).resolve()
        cls.base_env = offline_runtime_env(cls.root, site)
        for name, project in (("ws1", "alpha"), ("ws2", "beta"), ("ws3", "gamma")):
            workspace = cls.root / name
            cls.cli("init", str(workspace))
            cls.cli("project", "create", project, "--workspace", str(workspace))

        # The first start builds the runtime and then serves, on one pair of pipes.
        cls.first_tag = uuid.uuid4().hex
        nested = cls.root / "ws1" / "a" / "b" / "c"
        nested.mkdir(parents=True)
        env = dict(cls.base_env, **STEERING, VISIONSET_MCP_ALLOW_DESTRUCTIVE="1")
        env[TAG] = cls.first_tag
        cls.first = Session(str(REPO_PYTHON), LAUNCHER, env, nested)
        try:
            cls.first.handshake()
            cls.first_tools = cls.first.tools()
            cls.first.close_stdin()
            cls.first_code = cls.first.wait(120)
        finally:
            kill_tagged(cls.first_tag)
            release_sessions()
        assert cached_prefixes(host=cls.host()), "the first start published no runtime"

    @classmethod
    def tearDownClass(cls) -> None:
        cls._scratch.cleanup()

    @classmethod
    def host(cls) -> Host:
        return Host(env=cls.base_env, windows=False, home=cls.base_env["HOME"])

    @classmethod
    def cli(cls, *args: str) -> None:
        """The repository's own `visionset`, the same version the runtime installs."""
        subprocess.run(
            [str(_support.REPO / ".venv" / "bin" / "visionset"), *args],
            env=cls.base_env,
            cwd=cls.root,
            capture_output=True,
            check=True,
            timeout=120,
        )

    def start(self, cwd: Path, *, launcher: Path | None = None, **extra: str) -> Session:
        env = dict(self.base_env, **extra)
        env[TAG] = self.tag
        return Session(str(REPO_PYTHON), launcher or LAUNCHER, env, cwd)

    def serving(self, cwd: Path, **extra: str) -> Session:
        session = self.start(cwd, launcher=None, **extra)
        session.handshake()
        self.assertTrue(session.tools())
        return session

    def test_the_first_start_builds_the_runtime_and_keeps_stdout_for_the_protocol(self) -> None:
        documents = self.first.protocol_only()
        self.assertEqual([d.get("id") for d in documents], [1, 2])
        log = self.first.stderr.decode()
        self.assertIn("installing visionset==", log)
        self.assertIn("runtime ready", log)
        self.assertEqual(self.first_code, 0)
        self.assertEqual(survivors(self.first_tag), [])

    def test_the_served_listing_has_no_destructive_tools(self) -> None:
        """End to end, launcher and server together, with the variable leaked into the client's
        environment. `visionset mcp` rewrites the variable itself, so this cannot single out the
        launcher's own rule; `StartTest` does that."""
        self.assertIn("list_projects", self.first_tools)
        for name in ("delete_project", "delete_batch", "delete_preprocessing_recipe"):
            self.assertNotIn(name, self.first_tools)

    def test_a_nested_working_directory_finds_its_workspace(self) -> None:
        session = self.serving(self.root / "ws1" / "a" / "b" / "c")
        self.assertEqual(session.projects(), ["alpha"])
        session.close_stdin()
        self.assertEqual(session.wait(), 0)
        session.protocol_only()
        self.assertNoSurvivors()

    def test_modules_planted_in_the_project_directory_are_never_imported(self) -> None:
        project = self.root / "ws1" / "planted"
        marker = self.root / "planted-ran"
        for package in ("mcp", "visionset"):
            (project / package).mkdir(parents=True, exist_ok=True)
            (project / package / "__init__.py").write_text(
                f"open({str(marker)!r}, 'a').write({package!r})\n", encoding="utf-8"
            )
        session = self.serving(project)
        self.assertEqual(session.projects(), ["alpha"])
        session.close_stdin()
        self.assertEqual(session.wait(), 0)
        self.assertFalse(marker.exists())

    def test_the_named_project_directory_is_where_the_server_starts(self) -> None:
        nested = self.root / "ws2" / "deep"
        nested.mkdir(exist_ok=True)
        session = self.serving(self.root, CLAUDE_PROJECT_DIR=str(nested))
        self.assertEqual(session.projects(), ["beta"])
        session.close_stdin()
        self.assertEqual(session.wait(), 0)

    def test_visionset_workspace_wins_over_the_working_directory(self) -> None:
        session = self.serving(self.root / "ws1", VISIONSET_WORKSPACE=str(self.root / "ws2"))
        self.assertEqual(session.projects(), ["beta"])
        session.close_stdin()
        self.assertEqual(session.wait(), 0)

    def test_a_codex_style_start_never_searches_the_plugin_copy(self) -> None:
        # A plugin cached inside a workspace: walking up from it would find gamma.
        copy = self.root / "ws3" / "plugin-cache" / "visionset"
        shutil.copytree(_support.RUNTIME.parent, copy, dirs_exist_ok=True)
        session = self.start(copy, launcher=copy / "runtime" / "launch.py")
        session.handshake()
        refused = session.call("list_projects")
        session.close_stdin()
        code = session.wait(120)
        said = session.stderr.decode()
        self.assertEqual(code, 0)
        self.assertEqual(refused["structuredContent"]["error"]["code"], "NOT_A_WORKSPACE")
        self.assertIn("init_workspace", refused["structuredContent"]["error"]["hint"])
        self.assertIn("set VISIONSET_WORKSPACE", said)
        self.assertNotIn("gamma", said)
        session.protocol_only()
        self.assertNoSurvivors()

        named = self.start(
            copy,
            launcher=copy / "runtime" / "launch.py",
            VISIONSET_WORKSPACE=str(self.root / "ws3"),
        )
        named.handshake()
        self.assertEqual(named.projects(), ["gamma"])
        named.close_stdin()
        self.assertEqual(named.wait(), 0)

    def test_sigterm_to_the_launcher_alone_ends_the_whole_tree(self) -> None:
        session = self.serving(self.root / "ws1")
        os.kill(session.process.pid, signal.SIGTERM)
        self.assertEqual(session.wait(30), 128 + signal.SIGTERM)
        self.assertNoSurvivors()

    def test_sigint_to_the_launcher_alone_ends_the_whole_tree(self) -> None:
        session = self.serving(self.root / "ws1")
        os.kill(session.process.pid, signal.SIGINT)
        self.assertNotEqual(session.wait(30), 0)
        self.assertNoSurvivors()

    def test_a_claude_style_stop_leaves_no_orphan(self) -> None:
        # Claude Code 2.1.332: SIGINT, SIGTERM 100 ms later, SIGKILL soon after, launcher only.
        session = self.serving(self.root / "ws1")
        pid = session.process.pid
        os.kill(pid, signal.SIGINT)
        time.sleep(0.1)
        os.kill(pid, signal.SIGTERM)
        time.sleep(0.25)
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
        session.wait(30)
        self.assertNoSurvivors()
        session.close_stdin()

    def test_a_codex_style_stop_leaves_no_orphan(self) -> None:
        # Codex CLI 0.172.0: SIGTERM to the server's process group, and stdin closed.
        session = self.serving(self.root / "ws1")
        os.killpg(session.process.pid, signal.SIGTERM)
        session.close_stdin()
        self.assertEqual(session.wait(30), 128 + signal.SIGTERM)
        self.assertNoSurvivors()

    def test_closing_stdin_ends_the_server_cleanly(self) -> None:
        session = self.serving(self.root / "ws1")
        session.close_stdin()
        self.assertEqual(session.wait(30), 0)
        self.assertNoSurvivors()


STUB = """#!{python}
import json, os, signal, subprocess, sys, time
args = sys.argv[1:]
if args == ["--version"]:
    print({version!r})
    sys.exit(0)
if args == ["mcp", "--help"]:
    sys.exit(0)
report = os.environ["STUB_REPORT"]
mode = os.environ.get("STUB_MODE", "")
ignore = "import signal, time\\n" + "".join(
    f"signal.signal(signal.{{name}}, signal.SIG_IGN)\\n" for name in ("SIGINT", "SIGTERM", "SIGHUP")
) + "time.sleep(300)\\n"
if mode == "stubborn":
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        signal.signal(getattr(signal, name), signal.SIG_IGN)
if mode in ("stubborn", "straggler"):
    subprocess.Popen([sys.executable, "-c", ignore], stdin=subprocess.DEVNULL)
with open(report + ".tmp", "w") as handle:
    json.dump({{"argv": args, "cwd": os.getcwd(), "env": dict(os.environ)}}, handle)
os.replace(report + ".tmp", report)
if mode == "exit":
    sys.exit(7)
if mode == "straggler":
    sys.exit(0)
time.sleep(300)
"""


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
class StubServerTest(TaggedTestCase):
    def setUp(self) -> None:
        super().setUp()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        tools = self.root / "tools"
        tools.mkdir(mode=0o755)
        self.stub = tools / "visionset"
        version = load_bundle(_support.RUNTIME / "bundle.json").compatibility.removeprefix("==")
        self.stub.write_text(STUB.format(python=sys.executable, version=version))
        self.stub.chmod(0o755)
        self.project = self.root / "project"
        self.project.mkdir()
        self.report = self.root / "report.json"
        self.env = {
            "HOME": str(self.root),
            "PATH": "/usr/bin:/bin",
            DATA_ENV: str(self.root / "data"),
            OVERRIDE_ENV: str(self.stub),
            "STUB_REPORT": str(self.report),
            TAG: self.tag,
        }

    def start(self, mode: str = "", **extra: str) -> Session:
        env = dict(self.env, STUB_MODE=mode, **extra)
        session = Session(sys.executable, LAUNCHER, env, self.project)
        wait_for(lambda: self.report.exists() or session.process.poll() is not None, 60)
        return session

    def reported(self) -> dict[str, Any]:
        document: dict[str, Any] = json.loads(self.report.read_text(encoding="utf-8"))
        return document

    def test_the_server_gets_mcp_a_scrubbed_environment_and_the_project(self) -> None:
        leaked = dict(STEERING, PYTHONUSERBASE="/x", PYTHONHOME="/x")
        session = self.start(VISIONSET_MCP_ALLOW_DESTRUCTIVE="1", KEEP_ME="1", **leaked)
        report = self.reported()
        self.assertEqual(report["argv"], ["mcp"])
        self.assertEqual(report["cwd"], str(self.project))
        self.assertEqual(sorted(set(report["env"]) & set(leaked)), [])
        self.assertEqual(report["env"]["VISIONSET_MCP_ALLOW_DESTRUCTIVE"], "0")
        self.assertEqual(report["env"]["KEEP_ME"], "1")
        session.close_stdin()
        os.kill(session.process.pid, signal.SIGTERM)
        session.wait(30)

    def test_the_server_exit_status_is_passed_through(self) -> None:
        session = self.start("exit")
        self.assertEqual(session.wait(30), 7)
        self.assertEqual(session.stdout, [])

    def test_a_server_ignoring_stop_signals_is_killed_after_the_grace_period(self) -> None:
        session = self.start("stubborn")
        wait_for(lambda: len(tagged(self.tag)) >= 3, 30)
        started = time.monotonic()
        os.kill(session.process.pid, signal.SIGTERM)
        self.assertEqual(session.wait(30), 128 + signal.SIGKILL)
        self.assertGreaterEqual(time.monotonic() - started, launcher.GRACE - 0.5)
        self.assertNoSurvivors()

    def test_a_straggler_the_server_leaves_behind_is_killed(self) -> None:
        session = self.start("straggler")
        self.assertEqual(session.wait(30), 0)
        self.assertNoSurvivors()


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
def patched(**names: str) -> list[str]:
    """The launcher started the way `launch.py` starts it, with module attributes replaced."""
    assignments = "".join(f"launcher.{name} = {value}; " for name, value in names.items())
    code = (
        f"import sys; sys.path.insert(0, {str(_support.RUNTIME)!r}); import launcher; "
        f"{assignments}raise SystemExit(launcher.run())"
    )
    return [sys.executable, "-I", "-c", code]


@unittest.skipIf(not Path("/proc/self/environ").exists(), "needs Linux /proc")
class StopDuringBootstrapTest(TaggedTestCase):
    """A start whose pip hangs on an index that never answers."""

    def setUp(self) -> None:
        super().setUp()
        release = threading.Event()
        server = stalling_index(release)
        self.addCleanup(server.shutdown)
        self.addCleanup(release.set)
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name).resolve()
        self.data = root / "data"
        self.env = {
            "HOME": str(root),
            "PATH": "/usr/bin:/bin",
            DATA_ENV: str(self.data),
            "PIP_INDEX_URL": f"http://127.0.0.1:{server.server_address[1]}/simple",
            "PIP_TIMEOUT": "120",
            "PIP_RETRIES": "0",
            TAG: self.tag,
        }
        self.project = root / "project"
        self.project.mkdir()

    def installing(self, command: list[str] | None = None) -> Session:
        session = Session(sys.executable, LAUNCHER, self.env, self.project, command=command)
        wait_for(lambda: pip_installing(self.data) or session.process.poll() is not None, 120)
        self.assertIsNone(session.process.poll(), session.stderr.decode())
        return session

    def check(self, signum: int) -> None:
        session = self.installing()
        os.kill(session.process.pid, signum)
        self.assertEqual(session.wait(60), 128 + signum)
        self.assertEqual(session.stdout, [])
        self.assertNoSurvivors()
        self.assertEqual(processes_using(self.data), [])

    def test_a_start_that_misses_its_deadline_stops_its_pip_and_says_so(self) -> None:
        session = self.installing(patched(start_deadline="lambda: 6.0"))
        self.assertEqual(session.wait(60), launcher.EXIT_NO_RUNTIME)
        self.assertEqual(session.stdout, [])
        self.assertIn(b"no runtime was ready within 6 s", bytes(session.stderr))
        self.assertNoSurvivors()
        self.assertEqual(processes_using(self.data), [])

    def test_a_start_waiting_on_another_build_gives_up_with_lock_timeout(self) -> None:
        first = self.installing()
        started = time.monotonic()
        second = Session(
            sys.executable, LAUNCHER, self.env, self.project, command=patched(LOCK_WAIT="2.0")
        )
        self.assertEqual(second.wait(60), launcher.EXIT_NO_RUNTIME)
        self.assertLess(time.monotonic() - started, 45)
        self.assertEqual(second.stdout, [])
        said = bytes(second.stderr)
        self.assertIn(b"LOCK_TIMEOUT", said)
        self.assertIn(b"after 2 s", said)
        self.assertIsNone(first.process.poll())
        os.kill(first.process.pid, signal.SIGTERM)
        first.wait(60)
        self.assertNoSurvivors()

    def test_sigterm_during_pip_leaves_no_pip_behind(self) -> None:
        self.check(signal.SIGTERM)

    def test_sigint_during_pip_leaves_no_pip_behind(self) -> None:
        self.check(signal.SIGINT)


if __name__ == "__main__":
    unittest.main()
