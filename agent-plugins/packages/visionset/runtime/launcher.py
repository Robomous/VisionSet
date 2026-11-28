"""Start `visionset mcp` for an agent client over stdio; `launch.py` runs this after its gate.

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

A normal start gives up, with exit 3, after `start_deadline()` seconds, before the host's own
startup timeout (`host_startup_timeout()`, which the generator writes into the Codex
declaration) can kill it with no chance to stop a running pip.
"""

from __future__ import annotations

import contextlib
import errno
import functools
import math
import os
import signal
import stat
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from bootstrap import (
    INSTALL_TIMEOUT,
    LOCK_TIMEOUT,
    MIN_PYTHON,
    NEWEST_MINOR,
    VALIDATION_TIMEOUT,
)
from discover import PROBE_TIMEOUT

_HERE = os.path.dirname(os.path.abspath(__file__))

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from types import FrameType

    from discover import FileSystem, Host, Runner

    Spawn = Callable[[Sequence[str], Mapping[str, str], str], int]
    Stat = Callable[[str], os.stat_result]

EXIT_UNSUPPORTED = 2
EXIT_NO_RUNTIME = 3
EXIT_BAD_OVERRIDE = 4
EXIT_BAD_BUNDLE = 5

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
# How long a start waits for another start's build before failing with LOCK_TIMEOUT.
LOCK_WAIT = 300.0
# Opening the workspace and answering `initialize`, once the server has started.
SERVER_START = 60.0
TIMEOUT_STEP = 300
# Discovery candidates budgeted for: the override or a user install, a project install, and
# two published runtimes. A start that probes more is stopped by the deadline.
BUDGETED_CANDIDATES = 4
# Published runtimes bootstrap may re-validate before and again after the lock. Each takes two
# checks, each tried twice. Bootstrap allows up to MAX_GENERATIONS; the deadline stops the rest.
BUDGETED_REVALIDATIONS = 1


def start_deadline() -> float:
    """The longest a start may take before the launcher gives up, from the runtime's bounds.

    Discovery's probes of `BUDGETED_CANDIDATES`, a probe of every interpreter bootstrap may try,
    `BUDGETED_REVALIDATIONS` published runtimes re-validated before and after the lock, the lock
    wait, the install deadline (venv and pip, with its retry), `pip --version` and `pip config
    list`, the two validation probes, and the launcher's check of a new runtime and its re-check.
    """
    interpreters = (NEWEST_MINOR - MIN_PYTHON[1] + 1) + 3
    revalidation = BUDGETED_REVALIDATIONS * 2 * 2 * VALIDATION_TIMEOUT
    return (
        BUDGETED_CANDIDATES * 2 * PROBE_TIMEOUT
        + interpreters * PROBE_TIMEOUT
        + revalidation
        + LOCK_WAIT
        + revalidation
        + INSTALL_TIMEOUT
        + 2 * PROBE_TIMEOUT
        + 2 * VALIDATION_TIMEOUT
        + 4 * PROBE_TIMEOUT
    )


def host_startup_timeout() -> int:
    """What a host should wait for the server: the start deadline and the server's own start,
    rounded up to whole five minutes."""
    return int(math.ceil((start_deadline() + SERVER_START) / TIMEOUT_STEP) * TIMEOUT_STEP)


class Stopped(BaseException):
    """A stop signal arrived before the server started."""

    def __init__(self, signum: int) -> None:
        super().__init__(signum)
        self.signum = signum


class OutOfTime(BaseException):
    """The start deadline passed before the server started."""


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
    lstat_path: Stat = os.lstat,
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
    if info.st_uid not in (uid, 0):
        return "it is owned by another user"
    reason = _writable_by_others("it", real, info, gid, sticky_ok=False)
    if reason is not None:
        return reason
    given = os.path.abspath(path)
    reason = _foreign_link("it", given, lstat_path, uid)
    if reason is not None:
        return reason
    for start in dict.fromkeys((os.path.dirname(real), os.path.dirname(given))):
        reason = _unsafe_chain(start, stat_path, lstat_path, uid, gid)
        if reason is not None:
            return reason
    return None


def _foreign_link(what: str, path: str, lstat_path: Stat, uid: int) -> str | None:
    """A symbolic link whose owner is neither the user nor root could be pointed elsewhere."""
    try:
        info = lstat_path(path)
    except OSError as error:
        return f"{what} cannot be read: {error.strerror or type(error).__name__}"
    if stat.S_ISLNK(info.st_mode) and info.st_uid not in (uid, 0):
        return f"{what} is a link owned by another user"
    return None


def _writable_by_others(
    what: str, path: str, info: os.stat_result, gid: int, *, sticky_ok: bool
) -> str | None:
    if not (sticky_ok and info.st_mode & stat.S_ISVTX):
        if info.st_mode & stat.S_IWOTH:
            return f"{what} is writable by every user"
        if info.st_mode & stat.S_IWGRP and not (info.st_gid == gid and _private_group(gid)):
            return f"{what} is writable by a group other users belong to"
    acl = _has_acl(path)
    if acl is None:
        return f"{what} has an access list that cannot be read"
    if acl:
        # An access list's mask shows as the group bits, so the mode alone says nothing.
        return f"{what} has an access list, which the plugin does not evaluate"
    return None


def _has_acl(path: str) -> bool | None:
    """Whether a POSIX access ACL is set; False where the system cannot report one (macOS)."""
    listxattr = getattr(os, "listxattr", None)
    if listxattr is None:
        return False
    try:
        names = listxattr(path)
    except OSError as error:
        if error.errno in (errno.ENOTSUP, errno.EOPNOTSUPP):
            return False
        return None
    return "system.posix_acl_access" in names


@functools.cache
def _private_group(gid: int) -> bool:
    """Whether the group is the user's alone: no listed member but the user, and no other
    account with it as its primary group, as with the per-user groups of a `002` umask."""
    try:
        import grp
        import pwd

        me = pwd.getpwuid(os.geteuid()).pw_name
        members = set(grp.getgrgid(gid).gr_mem) - {me}
        others = [entry for entry in pwd.getpwall() if entry.pw_gid == gid and entry.pw_name != me]
    except (ImportError, KeyError, OSError):
        return False
    return not members and not others


def _unsafe_chain(
    directory: str, stat_path: Stat, lstat_path: Stat, uid: int, gid: int
) -> str | None:
    """Why someone other than the user or root could replace an entry in this directory or in
    any directory above it, or None.

    A sticky directory (`/tmp`) is accepted: nobody but an entry's owner, the directory's owner
    or root can rename or remove that entry, and every entry below it is checked in turn.
    """
    first = True
    while True:
        what = "its directory" if first else f"the directory {directory} above it"
        try:
            info = stat_path(directory)
        except OSError as error:
            return f"{what} cannot be read: {error.strerror or type(error).__name__}"
        if info.st_uid not in (uid, 0):
            return f"{what} is owned by another user"
        reason = _writable_by_others(what, directory, info, gid, sticky_ok=True)
        if reason is None:
            reason = _foreign_link(what, directory, lstat_path, uid)
        if reason is not None:
            return reason
        parent = os.path.dirname(directory)
        if parent == directory:
            return None
        directory, first = parent, False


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
    deadline: float | None = None,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in ([], ["--prepare"]):
        _say(USAGE)
        return EXIT_UNSUPPORTED
    refusal = unsupported(platform, version)
    if refusal is not None:
        _say(refusal)
        return EXIT_UNSUPPORTED
    deadline = start_deadline() if deadline is None else deadline
    try:
        return _launch(
            prepare=bool(args),
            deadline=None if args else deadline,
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
    except OutOfTime:
        _say(
            f"no runtime was ready within {deadline:g} s, so the launcher stopped before the "
            "client's startup timeout could; run `python3 -I runtime/launch.py --prepare` once "
            "outside the client"
        )
        return EXIT_NO_RUNTIME


def _launch(
    *,
    prepare: bool,
    deadline: float | None,
    host: Host | None,
    fs: FileSystem | None,
    run: Runner | None,
    spawn: Spawn,
    stat_path: Stat,
    cwd: str | None,
    plugin_root: str,
) -> int:
    if deadline is None:
        return _resolve_and_start(prepare, host, fs, run, spawn, stat_path, cwd, plugin_root)
    previous = signal.signal(signal.SIGALRM, _out_of_time)
    signal.setitimer(signal.ITIMER_REAL, deadline)
    try:
        return _resolve_and_start(
            prepare, host, fs, run, spawn, stat_path, cwd, plugin_root, disarm=_disarm
        )
    finally:
        _disarm()
        signal.signal(signal.SIGALRM, previous)


def _out_of_time(signum: int, frame: FrameType | None) -> None:
    raise OutOfTime()


def _disarm() -> None:
    signal.setitimer(signal.ITIMER_REAL, 0)


def _resolve_and_start(
    prepare: bool,
    host: Host | None,
    fs: FileSystem | None,
    run: Runner | None,
    spawn: Spawn,
    stat_path: Stat,
    cwd: str | None,
    plugin_root: str,
    disarm: Callable[[], None] = lambda: None,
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
            f"{OVERRIDE_ENV}={redact(override or '', host)} cannot be used: "
            f"{redact(reason, host)}; "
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
            built = bootstrap(
                bundle,
                host=host,
                project=project,
                project_trusted=PROJECT_TRUSTED,
                lock_timeout=LOCK_TIMEOUT if prepare else LOCK_WAIT,
            )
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
    disarm()
    return spawn([script, "mcp"], child_env(host.env), workdir)


def _stop(signum: int, frame: FrameType | None) -> None:
    raise Stopped(signum)


def run() -> int:
    """The process entry point: a stop signal before the server starts ends the start cleanly."""
    for signum in STOP_SIGNALS:
        if signum != signal.SIGINT:
            signal.signal(signum, _stop)
    return main()
