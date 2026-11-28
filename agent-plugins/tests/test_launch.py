"""The launcher's decisions, with real files and probes but no server: `spawn` records instead."""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest import mock

import _support
import launch
from discover import OVERRIDE_ENV, Host, ProbeResult, run_bounded

VERSION = "0.0.1b4"
STUB = """#!{python}
import os, sys
if {marker!r}:
    open({marker!r}, "a").close()
args = sys.argv[1:]
if args == ["--version"]:
    print({version!r})
elif args == ["mcp", "--help"]:
    print("Usage: visionset mcp")
else:
    sys.exit(2)
"""


def write_stub(path: Path, version: str = VERSION, marker: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        STUB.format(python=sys.executable, version=version, marker=marker), encoding="utf-8"
    )
    path.chmod(0o755)
    return path


class Spawned:
    def __init__(self, code: int = 0) -> None:
        self.calls: list[tuple[list[str], dict[str, str], str]] = []
        self.code = code

    def __call__(self, argv: Sequence[str], env: Mapping[str, str], cwd: str) -> int:
        self.calls.append((list(argv), dict(env), cwd))
        return self.code


class Probes:
    """`run_bounded`, with a hook before the n-th call."""

    def __init__(self, hooks: Mapping[int, object] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.hooks = dict(hooks or {})

    def __call__(
        self,
        argv: Sequence[str],
        cwd: str,
        env: Mapping[str, str],
        timeout: float,
        cap: int,
    ) -> ProbeResult:
        self.calls.append(list(argv))
        hook = self.hooks.get(len(self.calls))
        if callable(hook):
            hook()
        return run_bounded(argv, cwd, env, timeout, cap)


def fake_stat(real: os.stat_result, **changes: int) -> os.stat_result:
    fields = list(real)
    names = ("st_mode", "st_ino", "st_dev", "st_nlink", "st_uid", "st_gid")
    for name, value in changes.items():
        fields[names.index(name)] = value
    return os.stat_result(fields[:10])


@unittest.skipIf(os.name == "nt", "POSIX paths and permissions")
class LaunchTestCase(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.plugin = self.root / "plugin"
        (self.plugin / "runtime").mkdir(parents=True)
        shutil.copy2(_support.RUNTIME / "bundle.json", self.plugin / "runtime" / "bundle.json")
        self.user_bin = self.root / "user" / "bin"
        self.project = self.root / "work" / "repo"
        (self.project / ".git").mkdir(parents=True)
        self.env: dict[str, str] = {
            "HOME": str(self.home),
            "PATH": f"{self.user_bin}:/usr/bin:/bin",
            "VISIONSET_PLUGIN_DATA": str(self.root / "data"),
            "VISIONSET_PLUGIN_NO_BOOTSTRAP": "1",
        }
        self.spawned = Spawned()
        self.stderr = io.StringIO()

    def launch(self, *args: str, cwd: str | None = None, **seams: object) -> int:
        host = Host(env=self.env, windows=False, home=str(self.home))
        options: dict[str, object] = {
            "host": host,
            "spawn": self.spawned,
            "cwd": str(self.project) if cwd is None else cwd,
            "plugin_root": str(self.plugin),
        }
        options.update(seams)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(self.stderr):
            code = launch.main(list(args), **options)  # type: ignore[arg-type]
        self.assertEqual(stdout.getvalue(), "")
        return code

    @property
    def said(self) -> str:
        return self.stderr.getvalue()


class GateTest(LaunchTestCase):
    def test_windows_and_unverified_platforms_are_refused(self) -> None:
        for platform in ("win32", "cygwin", "freebsd14"):
            with self.subTest(platform=platform):
                self.assertEqual(self.launch(platform=platform), launch.EXIT_UNSUPPORTED)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("has not been verified on win32", self.said)

    def test_an_old_python_is_refused_before_anything_runs(self) -> None:
        probes = Probes()
        self.assertEqual(self.launch(version=(3, 10), run=probes), launch.EXIT_UNSUPPORTED)
        self.assertEqual((probes.calls, self.spawned.calls), ([], []))
        self.assertIn("Python 3.10", self.said)
        self.assertEqual(len(self.said.strip().splitlines()), 1)

    def test_unknown_arguments_are_refused(self) -> None:
        self.assertEqual(self.launch("--workspace", "/x"), launch.EXIT_UNSUPPORTED)
        self.assertEqual(self.spawned.calls, [])

    def test_the_launcher_parses_on_old_interpreters(self) -> None:
        import ast

        source = (_support.RUNTIME / "launch.py").read_text(encoding="utf-8")
        ast.parse(source, feature_version=(3, 8))

    def test_a_damaged_bundle_is_its_own_failure(self) -> None:
        (self.plugin / "runtime" / "bundle.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.launch(), launch.EXIT_BAD_BUNDLE)
        self.assertEqual(self.spawned.calls, [])


class StartTest(LaunchTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.script = write_stub(self.user_bin / "visionset")

    def test_the_server_is_started_with_exactly_mcp(self) -> None:
        self.env["VISIONSET_MCP_ALLOW_DESTRUCTIVE"] = "1"
        self.assertEqual(self.launch(), 0)
        [(argv, env, cwd)] = self.spawned.calls
        self.assertEqual(argv, [str(self.script), "mcp"])
        self.assertEqual(env["VISIONSET_MCP_ALLOW_DESTRUCTIVE"], "0")
        self.assertEqual(env["PYTHONSAFEPATH"], "1")
        self.assertEqual(cwd, str(self.project))

    def test_the_server_status_is_the_launcher_status(self) -> None:
        self.spawned.code = 7
        self.assertEqual(self.launch(), 7)

    def test_interpreter_steering_variables_never_reach_the_server(self) -> None:
        steering = {
            "PYTHONPATH": "/evil",
            "PYTHONHOME": "/evil",
            "PYTHONSTARTUP": "/evil.py",
            "PYTHONUSERBASE": "/evil",
            "PYTHONINSPECT": "1",
            "PYTHONBREAKPOINT": "evil.hook",
        }
        self.env.update(steering)
        self.env["KEEP_ME"] = "yes"
        self.assertEqual(self.launch(), 0)
        [(_, env, _)] = self.spawned.calls
        self.assertEqual(sorted(set(env) & set(steering)), [])
        self.assertEqual(env["KEEP_ME"], "yes")

    def test_prepare_stops_before_any_server(self) -> None:
        self.assertEqual(self.launch("--prepare"), 0)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("ready: ", self.said)
        self.assertIn("visionset", self.said)

    def test_no_runtime_and_no_bootstrap_is_exit_3_with_the_manual_command(self) -> None:
        self.script.unlink()
        self.assertEqual(self.launch(), launch.EXIT_NO_RUNTIME)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("OPTED_OUT", self.said)
        self.assertIn("pipx install 'visionset==0.0.1b4'", self.said)


class WorkspaceRoutingTest(LaunchTestCase):
    def setUp(self) -> None:
        super().setUp()
        write_stub(self.user_bin / "visionset")

    def cwd(self) -> str:
        [(_, _, cwd)] = self.spawned.calls
        return cwd

    def test_the_named_project_directory_wins_over_the_working_directory(self) -> None:
        nested = self.project / "a" / "b"
        nested.mkdir(parents=True)
        self.env["CLAUDE_PROJECT_DIR"] = str(nested)
        self.assertEqual(self.launch(cwd=str(self.root)), 0)
        self.assertEqual(self.cwd(), str(nested))

    def test_a_relative_or_missing_project_directory_is_ignored(self) -> None:
        for named in ("work/repo", str(self.root / "missing")):
            with self.subTest(named=named):
                self.spawned.calls.clear()
                self.env["CLAUDE_PROJECT_DIR"] = named
                self.assertEqual(self.launch(), 0)
                self.assertEqual(self.cwd(), str(self.project))

    def test_the_plugin_root_is_never_the_server_directory(self) -> None:
        for where in (self.plugin, self.plugin / "runtime"):
            with self.subTest(where=where):
                self.spawned.calls.clear()
                self.stderr = io.StringIO()
                self.assertEqual(self.launch(cwd=str(where)), 0)
                self.assertEqual(self.cwd(), "/")
                self.assertIn("set VISIONSET_WORKSPACE", self.said)

    def test_a_named_workspace_needs_no_hint_and_is_not_passed_as_a_flag(self) -> None:
        self.env["VISIONSET_WORKSPACE"] = str(self.root / "ws")
        self.assertEqual(self.launch(cwd=str(self.plugin)), 0)
        [(argv, env, cwd)] = self.spawned.calls
        self.assertEqual(argv[1:], ["mcp"])
        self.assertEqual(env["VISIONSET_WORKSPACE"], str(self.root / "ws"))
        self.assertEqual(cwd, "/")
        self.assertNotIn("VISIONSET_WORKSPACE", self.said)


class TrustTest(LaunchTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.marker = self.root / "ran"
        self.planted = write_stub(
            self.project / ".venv" / "bin" / "visionset", marker=str(self.marker)
        )

    def test_no_host_trusts_a_project(self) -> None:
        self.assertIs(launch.PROJECT_TRUSTED, False)

    def test_a_binary_in_the_checkout_is_never_run(self) -> None:
        self.assertEqual(self.launch(), launch.EXIT_NO_RUNTIME)
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("has not trusted", self.said)

    def test_the_same_layout_does_run_it_when_trusted(self) -> None:
        with mock.patch.object(launch, "PROJECT_TRUSTED", True):
            self.assertEqual(self.launch(), 0)
        self.assertTrue(self.marker.exists())


class OverrideTest(LaunchTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.marker = self.root / "ran"
        self.tools = self.root / "tools"
        self.tools.mkdir(mode=0o755)
        self.override = write_stub(self.tools / "visionset", marker=str(self.marker))
        self.env[OVERRIDE_ENV] = str(self.override)

    def refused(self, cwd: str | None = None, **seams: object) -> None:
        self.assertEqual(self.launch(cwd=cwd, **seams), launch.EXIT_BAD_OVERRIDE)
        self.assertEqual(self.spawned.calls, [])
        self.assertFalse(self.marker.exists())
        self.assertIn(f"{OVERRIDE_ENV}=", self.said)
        self.assertEqual(len(self.said.strip().splitlines()), 1)

    def test_a_safe_override_is_used(self) -> None:
        self.assertEqual(self.launch(), 0)
        [(argv, _, _)] = self.spawned.calls
        self.assertEqual(argv, [str(self.override), "mcp"])

    def test_a_session_at_the_filesystem_root_does_not_refuse_every_override(self) -> None:
        self.assertEqual(self.launch(cwd="/"), 0)
        self.assertEqual(self.spawned.calls[0][0], [str(self.override), "mcp"])

    def test_a_relative_override_is_refused(self) -> None:
        self.env[OVERRIDE_ENV] = "tools/visionset"
        self.refused(cwd=str(self.root))
        self.assertIn("not an absolute path", self.said)

    def test_an_override_inside_the_checkout_is_refused(self) -> None:
        inside = write_stub(self.project / "bin" / "visionset", marker=str(self.marker))
        self.env[OVERRIDE_ENV] = str(inside)
        self.refused()
        self.assertIn("inside the project's checkout", self.said)

    def test_a_link_outside_the_checkout_to_a_file_inside_it_is_refused(self) -> None:
        inside = write_stub(self.project / "bin" / "visionset", marker=str(self.marker))
        link = self.root / "links" / "visionset"
        link.parent.mkdir()
        link.symlink_to(inside)
        self.env[OVERRIDE_ENV] = str(link)
        self.refused()
        self.assertIn("inside the project's checkout", self.said)

    def test_an_override_inside_the_starting_directory_is_refused_whatever_project_is_named(
        self,
    ) -> None:
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        self.env["CLAUDE_PROJECT_DIR"] = str(elsewhere)
        inside = write_stub(self.project / "bin" / "visionset", marker=str(self.marker))
        self.env[OVERRIDE_ENV] = str(inside)
        self.refused(cwd=str(self.project / "bin"))
        self.assertIn("inside the project's checkout", self.said)

    def test_a_link_in_a_directory_every_user_can_write_is_refused(self) -> None:
        shared = self.root / "shared"
        shared.mkdir()
        shared.chmod(0o777)
        self.addCleanup(shared.chmod, 0o755)
        link = shared / "visionset"
        link.symlink_to(self.override)
        self.env[OVERRIDE_ENV] = str(link)
        self.refused()
        self.assertIn("its directory is writable by every user", self.said)

    def test_an_override_every_user_can_write_is_refused(self) -> None:
        self.override.chmod(0o757)
        self.refused()
        self.assertIn("it is writable by every user", self.said)

    def test_an_override_in_a_directory_every_user_can_write_is_refused(self) -> None:
        self.tools.chmod(0o777)
        self.addCleanup(self.tools.chmod, 0o755)
        self.refused()
        self.assertIn("its directory is writable by every user", self.said)

    def test_an_override_another_user_owns_is_refused(self) -> None:
        def stat_path(path: str) -> os.stat_result:
            real = os.stat(path)
            if path == str(self.override):
                return fake_stat(real, st_uid=os.geteuid() + 4242)
            return real

        self.refused(stat_path=stat_path)
        self.assertIn("it is owned by another user", self.said)

    def test_an_override_a_shared_group_can_write_is_refused(self) -> None:
        def stat_path(path: str) -> os.stat_result:
            real = os.stat(path)
            if path == str(self.override):
                mode = stat.S_IFREG | 0o775
                return fake_stat(real, st_mode=mode, st_gid=os.getegid() + 4242)
            return real

        self.refused(stat_path=stat_path)
        self.assertIn("writable by a shared group", self.said)

    def test_root_owned_overrides_are_accepted(self) -> None:
        def stat_path(path: str) -> os.stat_result:
            return fake_stat(os.stat(path), st_uid=0)

        self.assertEqual(self.launch(stat_path=stat_path), 0)

    def test_an_override_that_is_not_a_regular_file_is_refused(self) -> None:
        self.env[OVERRIDE_ENV] = str(self.tools)
        self.refused()
        self.assertIn("not a regular file", self.said)

    def test_an_override_made_writable_after_discovery_is_refused(self) -> None:
        probes = Probes({2: lambda: self.override.chmod(0o757)})
        self.assertEqual(self.launch(run=probes), launch.EXIT_BAD_OVERRIDE)
        self.assertEqual(len(probes.calls), 2)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("writable by every user", self.said)

    def test_a_failing_override_is_not_replaced_by_another_candidate(self) -> None:
        write_stub(self.user_bin / "visionset")
        self.override.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.refused()


class RecheckTest(LaunchTestCase):
    """Discovery probes a path, then the launcher runs it: a swap in between is caught."""

    def setUp(self) -> None:
        super().setUp()
        self.script = write_stub(self.user_bin / "visionset")

    def swap(self, version: str) -> None:
        staged = write_stub(self.root / "staged" / "visionset", version=version)
        os.replace(staged, self.script)

    def test_without_a_swap_the_probed_path_is_started(self) -> None:
        probes = Probes()
        self.assertEqual(self.launch(run=probes), 0)
        self.assertEqual(len(probes.calls), 4)
        self.assertEqual(self.spawned.calls[0][0], [str(self.script), "mcp"])

    def test_a_binary_swapped_after_discovery_probed_it_is_probed_again(self) -> None:
        probes = Probes({2: lambda: self.swap("9.9.9")})
        self.assertEqual(self.launch(run=probes), launch.EXIT_NO_RUNTIME)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("changed before it could be started", self.said)

    def test_a_binary_replaced_during_the_second_probe_is_not_run(self) -> None:
        probes = Probes({4: lambda: self.swap(VERSION)})
        self.assertEqual(self.launch(run=probes), launch.EXIT_NO_RUNTIME)
        self.assertEqual(self.spawned.calls, [])
        self.assertIn("was replaced before it could be started", self.said)


@unittest.skipIf(os.name == "nt", "POSIX signals and sessions")
class SuperviseTest(unittest.TestCase):
    def test_a_signal_that_arrives_while_the_server_is_starting_is_passed_on(self) -> None:
        real_popen = subprocess.Popen

        def popen(*args: object, **kwargs: object) -> subprocess.Popen[bytes]:
            os.kill(os.getpid(), signal.SIGTERM)
            return real_popen(*args, **kwargs)  # type: ignore[call-overload,no-any-return]

        sleeper = [sys.executable, "-I", "-S", "-c", "import time; time.sleep(6)"]
        before = signal.getsignal(signal.SIGTERM)
        started = time.monotonic()
        with mock.patch.object(subprocess, "Popen", popen):
            code = launch.supervise(sleeper, dict(os.environ), "/")
        self.assertEqual(code, 128 + signal.SIGTERM)
        self.assertLess(time.monotonic() - started, 4)
        self.assertIs(signal.getsignal(signal.SIGTERM), before)


@unittest.skipIf(os.name == "nt", "POSIX paths")
class ImportPathTest(unittest.TestCase):
    def test_siblings_come_from_the_launcher_directory_never_the_working_directory(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            marker = root / "planted-ran"
            for name in ("discover", "bootstrap"):
                (root / f"{name}.py").write_text(
                    f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8"
                )
            env = {
                "HOME": str(root),
                "PATH": "/usr/bin:/bin",
                "VISIONSET_PLUGIN_DATA": str(root / "data"),
                "VISIONSET_PLUGIN_NO_BOOTSTRAP": "1",
                "PYTHONPATH": str(root),
            }
            for flags in (["-I"], []):
                with self.subTest(flags=flags):
                    result = subprocess.run(
                        [sys.executable, *flags, str(_support.RUNTIME / "launch.py"), "--prepare"],
                        cwd=root,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        check=False,
                    )
                    self.assertEqual(result.stdout, b"")
                    self.assertEqual(result.returncode, launch.EXIT_NO_RUNTIME, result.stderr)
                    self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
