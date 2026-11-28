"""Start `visionset mcp` for an agent client over stdio.

    python3 -I runtime/launch.py            # what both client declarations run
    python3 -I runtime/launch.py --prepare  # find or build the runtime, then stop

Stdout belongs to the MCP protocol from the first byte: this module never writes to it, and
every diagnostic goes to stderr. It picks the `visionset` console script (discovery, then a
bootstrap), re-checks it, and runs `visionset mcp` in its own process group, forwarding the
stop signals it receives to that group. It never passes `--workspace` or
`--allow-destructive`; it only gives the server a working directory to resolve from.

Exit codes: 2 unsupported platform, Python or arguments; 3 no runtime (none found, bootstrap
failed or was opted out); 4 the override cannot be used; 5 a bad `bundle.json`. Otherwise the
server's own status, 128 plus the signal number when a signal ended it.

This file must stay importable by an old interpreter long enough to refuse it, so the sibling
modules are imported only after the version gate.
"""

from __future__ import annotations

import contextlib
import os
import signal
import stat
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

_HERE = os.path.dirname(os.path.abspath(__file__))
# Run with `-I`, so neither the working directory nor the script directory is on the path.
if sys.path[:1] != [_HERE]:
    sys.path.insert(0, _HERE)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from types import FrameType

    from discover import FileSystem, Host, Runner

    Spawn = Callable[[Sequence[str], Mapping[str, str], str], int]
    Stat = Callable[[str], os.stat_result]

EXIT_UNSUPPORTED = 2
EXIT_NO_RUNTIME = 3
EXIT_BAD_OVERRIDE = 4
EXIT_BAD_BUNDLE = 5

MIN_PYTHON = (3, 11)
SUPPORTED_PLATFORMS = ("linux", "darwin")
# Neither Claude Code nor Codex tells an MCP server whether the user trusts the project, so no
# binary or interpreter inside the project's checkout is ever run (#1259 spike, 2026-11-28).
PROJECT_TRUSTED = False
STOP_SIGNALS = tuple(
    getattr(signal, name) for name in ("SIGINT", "SIGTERM", "SIGHUP") if hasattr(signal, name)
)
GRACE = 2.0
PROJECT_ENV = "CLAUDE_PROJECT_DIR"
WORKSPACE_ENV = "VISIONSET_WORKSPACE"
ALLOW_DESTRUCTIVE_ENV = "VISIONSET_MCP_ALLOW_DESTRUCTIVE"
SAFE_PATH_ENV = "PYTHONSAFEPATH"
# On top of the variables discovery's probes drop.
EXTRA_SCRUB = frozenset({"PYTHONUSERBASE"})
USAGE = "usage: launch.py [--prepare]"


class Stopped(BaseException):
    """A stop signal arrived before the server started."""

    def __init__(self, signum: int) -> None:
        super().__init__(signum)
        self.signum = signum


def _say(message: str) -> None:
    stream = sys.stderr
    if stream is None:
        return
    try:
        stream.write(f"visionset plugin: {message}\n")
        stream.flush()
    except (OSError, ValueError):
        pass


def unsupported(platform: str, version: tuple[int, ...]) -> str | None:
    if not platform.startswith(SUPPORTED_PLATFORMS):
        return (
            f"this launcher has not been verified on {platform}; run `visionset mcp` from a "
            "client configured by hand instead"
        )
    if tuple(version[:2]) < MIN_PYTHON:
        found = ".".join(str(part) for part in version[:2])
        return f"`python3` is Python {found}; the plugin needs Python 3.11 or newer on PATH"
    return None


def _inside(path: str, root: str) -> bool:
    for child, parent in ((path, root), (os.path.realpath(path), os.path.realpath(root))):
        child, parent = os.path.normpath(child), os.path.normpath(parent)
        if child == parent or child.startswith(parent.rstrip(os.sep) + os.sep):
            return True
    return False


def project_dir(host: Host, cwd: str | None, plugin_root: str) -> str | None:
    """The directory the agent works in, or None when the host does not say.

    Claude Code names it and starts the server there; Codex starts the server in its copy of
    the plugin, which says nothing about the project and is never searched.
    """
    named = host.get(PROJECT_ENV)
    if named and os.path.isabs(named) and os.path.isdir(named):
        return os.path.normpath(named)
    if cwd and os.path.isabs(cwd) and os.path.isdir(cwd) and not _inside(cwd, plugin_root):
        return os.path.normpath(cwd)
    return None


def override_refusal(
    path: str,
    places: Sequence[str],
    host: Host,
    *,
    stat_path: Stat = os.stat,
    uid: int | None = None,
    gid: int | None = None,
) -> str | None:
    """Why `VISIONSET_PLUGIN_EXECUTABLE` may not be run, or None.

    A repository's client configuration can set the variable for a plugin's server, so the
    override must be something the project cannot have planted or rewritten. `places` are the
    directories the session may be working in; the override lies in none of their checkouts.
    """
    from discover import checkout_of

    if not os.path.isabs(path):
        return "is not an absolute path"
    real = os.path.realpath(path)
    for place in places:
        checkout = checkout_of(place, host)
        # Discovery ignores a marker at the filesystem root, so the root is never a checkout.
        if os.path.dirname(checkout) != checkout and _inside(path, checkout):
            return "lies inside the project's checkout"
    uid = os.geteuid() if uid is None else uid
    gid = os.getegid() if gid is None else gid
    try:
        info = stat_path(real)
    except OSError as error:
        return f"cannot be read: {error.strerror or type(error).__name__}"
    if not stat.S_ISREG(info.st_mode):
        return "is not a regular file"
    if not info.st_mode & 0o111:
        return "is not executable"
    checked = [real, os.path.dirname(real)]
    if os.path.dirname(os.path.abspath(path)) not in checked:
        checked.append(os.path.dirname(os.path.abspath(path)))
    for target in checked:
        what = "it" if target == real else "its directory"
        try:
            info = stat_path(target)
        except OSError as error:
            return f"{what} cannot be read: {error.strerror or type(error).__name__}"
        if info.st_uid not in (uid, 0):
            return f"{what} is owned by another user"
        if info.st_mode & stat.S_IWOTH:
            return f"{what} is writable by every user"
        if info.st_mode & stat.S_IWGRP and info.st_gid != gid:
            return f"{what} is writable by a shared group"
    return None


def child_env(env: Mapping[str, str]) -> dict[str, str]:
    from discover import PROBE_ENV_SCRUB

    scrub = PROBE_ENV_SCRUB | EXTRA_SCRUB
    out = {key: value for key, value in env.items() if key.upper() not in scrub}
    # Stated, not inherited: a `1` left in the client's environment must not arm the server.
    out[ALLOW_DESTRUCTIVE_ENV] = "0"
    # `visionset mcp` runs `python -m visionset.mcp.main` in the project directory, and `-m`
    # would put that directory first on the import path, where a repository can plant modules.
    out[SAFE_PATH_ENV] = "1"
    return out


def _identity(path: str, stat_path: Stat) -> tuple[object, ...] | None:
    try:
        info = stat_path(path)
    except OSError:
        return None
    real = os.path.realpath(path)
    return (real, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def supervise(argv: Sequence[str], env: Mapping[str, str], cwd: str) -> int:
    """Run argv in a new session with this process's stdio, and pass stop signals to it.

    A client may signal only this process and then kill it, or close stdin; the server runs a
    child of its own, so every stop is sent to the whole group, and the group is killed after
    `GRACE` seconds and again once its leader has exited.
    """
    state: dict[str, int] = {}
    pending: list[int] = []

    def kill_group(signum: int) -> None:
        pid = state.get("pid")
        if pid is not None:
            with contextlib.suppress(OSError):
                os.killpg(pid, signum)

    def escalate(signum: int, frame: FrameType | None) -> None:
        kill_group(signal.SIGKILL)

    def forward(signum: int, frame: FrameType | None) -> None:
        if "pid" not in state:
            pending.append(signum)
            return
        kill_group(signum)
        if "armed" not in state:
            state["armed"] = 1
            signal.setitimer(signal.ITIMER_REAL, GRACE)

    previous = {signum: signal.signal(signum, forward) for signum in STOP_SIGNALS}
    previous_alarm = signal.signal(signal.SIGALRM, escalate)
    try:
        try:
            child = subprocess.Popen(list(argv), env=dict(env), cwd=cwd, start_new_session=True)
        except OSError as error:
            _say(f"could not start the server: {error.strerror or type(error).__name__}")
            return EXIT_NO_RUNTIME
        state["pid"] = child.pid
        for signum in pending:
            forward(signum, None)
        if hasattr(os, "waitid"):
            # Wait without reaping: the group id cannot be reused while its leader is a zombie.
            os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
            kill_group(signal.SIGKILL)
            child.wait()
        else:
            child.wait()
            kill_group(signal.SIGKILL)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_alarm)
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    code = child.returncode
    return 128 - code if code < 0 else code


def main(
    argv: Sequence[str] | None = None,
    *,
    host: Host | None = None,
    fs: FileSystem | None = None,
    run: Runner | None = None,
    spawn: Spawn = supervise,
    stat_path: Stat = os.stat,
    cwd: str | None = None,
    platform: str = sys.platform,
    version: tuple[int, ...] = tuple(sys.version_info[:2]),
    plugin_root: str = os.path.dirname(_HERE),
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in ([], ["--prepare"]):
        _say(USAGE)
        return EXIT_UNSUPPORTED
    refusal = unsupported(platform, version)
    if refusal is not None:
        _say(refusal)
        return EXIT_UNSUPPORTED
    try:
        return _launch(
            prepare=bool(args),
            host=host,
            fs=fs,
            run=run,
            spawn=spawn,
            stat_path=stat_path,
            cwd=cwd,
            plugin_root=plugin_root,
        )
    except Stopped as stop:
        return 128 + stop.signum
    except KeyboardInterrupt:
        return 128 + signal.SIGINT


def _launch(
    *,
    prepare: bool,
    host: Host | None,
    fs: FileSystem | None,
    run: Runner | None,
    spawn: Spawn,
    stat_path: Stat,
    cwd: str | None,
    plugin_root: str,
) -> int:
    from bootstrap import BootstrapError, bootstrap, cached_prefixes
    from discover import (
        OVERRIDE_ENV,
        BundleError,
        Found,
        Host,
        OsFileSystem,
        check_executable,
        describe,
        discover,
        load_bundle,
        redact,
        run_bounded,
    )

    host = host or Host.current()
    fs = fs or OsFileSystem()
    run = run or run_bounded
    try:
        bundle = load_bundle(Path(plugin_root) / "runtime" / "bundle.json")
    except BundleError as error:
        _say(f"the plugin is damaged: {redact(str(error), host)}; reinstall it")
        return EXIT_BAD_BUNDLE
    if cwd is None:
        try:
            cwd = os.getcwd()
        except OSError:
            cwd = None
    project = project_dir(host, cwd, plugin_root)
    # A host can name a project apart from the directory it started in; both are checked.
    places = [
        place
        for place in dict.fromkeys((project, cwd))
        if place is not None and os.path.isabs(place) and os.path.isdir(place)
    ]
    manual = (
        f"install it yourself with `pipx install '{bundle.distribution}{bundle.compatibility}'`"
    )

    override = host.get(OVERRIDE_ENV)

    def override_unusable(reason: str) -> int:
        _say(
            f"{OVERRIDE_ENV}={redact(override or '', host)} cannot be used: {reason}; "
            "nothing else is tried"
        )
        return EXIT_BAD_OVERRIDE

    if override is not None:
        reason = override_refusal(override, places, host, stat_path=stat_path)
        if reason is not None:
            return override_unusable(reason)

    found = discover(
        compatibility=bundle.compatibility,
        console_script=bundle.console_script,
        distribution=bundle.distribution,
        host=host,
        project=project,
        project_trusted=PROJECT_TRUSTED,
        cached=cached_prefixes(host=host, console_script=bundle.console_script),
        fs=fs,
        run=run,
    )
    if found.failure is not None:
        _say(f"{found.failure}; nothing else is tried")
        return EXIT_BAD_OVERRIDE
    if found.selected is not None:
        script = found.selected.candidate.path
    else:
        try:
            built = bootstrap(bundle, host=host, project=project, project_trusted=PROJECT_TRUSTED)
        except BootstrapError as error:
            skipped = "".join(f"; skipped {describe(item, host)}" for item in found.skipped)
            _say(
                f"no compatible {bundle.distribution} ({bundle.compatibility}) was found "
                f"and none was built: {error}{skipped}"
            )
            return EXIT_NO_RUNTIME
        script = built.console_script
        verdict = check_executable(
            script, compatibility=bundle.compatibility, host=host, fs=fs, run=run
        )
        if not isinstance(verdict, Found):
            _say(f"the runtime just built cannot be used: {verdict.reason}; {manual}")
            return EXIT_NO_RUNTIME
    shown = redact(script, host)
    identity = _identity(script, stat_path)

    if prepare:
        _say(f"ready: {shown}")
        return 0

    # The path was probed moments ago; check it again, and that it is still the same file.
    if override is not None:
        reason = override_refusal(override, places, host, stat_path=stat_path)
        if reason is not None:
            return override_unusable(reason)
    verdict = check_executable(
        script, compatibility=bundle.compatibility, host=host, fs=fs, run=run
    )
    if not isinstance(verdict, Found):
        _say(f"{shown} changed before it could be started: {verdict.reason}")
        return EXIT_BAD_OVERRIDE if override is not None else EXIT_NO_RUNTIME
    if identity is None or _identity(script, stat_path) != identity:
        _say(f"{shown} was replaced before it could be started; not run")
        return EXIT_BAD_OVERRIDE if override is not None else EXIT_NO_RUNTIME

    if project is None and host.get(WORKSPACE_ENV) is None:
        _say(
            f"the client did not say which project this is, so set {WORKSPACE_ENV} to the "
            "workspace's absolute path in the client's environment"
        )
    workdir = project if project is not None else os.path.abspath(os.sep)
    return spawn([script, "mcp"], child_env(host.env), workdir)


def _stop(signum: int, frame: FrameType | None) -> None:
    raise Stopped(signum)


if __name__ == "__main__":
    for _signum in STOP_SIGNALS:
        if _signum != signal.SIGINT:
            signal.signal(_signum, _stop)
    raise SystemExit(main())
