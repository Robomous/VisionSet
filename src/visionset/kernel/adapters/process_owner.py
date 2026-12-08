# usage: from visionset.kernel.adapters.process_owner import owner_tag, liveness, is_gone
"""Which process holds a ``running`` job row, and what can be proven about it.

A row an inline caller (the CLI, MCP) runs is ``running`` from the moment it is
written, and a row a server's dispatcher claims is ``running`` from the claim, so
a crash leaves either ``running`` with nobody behind it. So a row names its owner
in ``worker``: ``<kind>:<host>:<pid>:<start>:<machine>``. ``start`` identifies
the process instance where the platform says: its start time in clock ticks
(``/proc`` on Linux) or its creation time in 100 ns units (Windows), and empty
otherwise. ``host`` is for a person reading the row; ``machine`` is what
liveness is judged by.

**Machine means a pid space, not a hostname.** On Linux it is the kernel's boot
id with the pid namespace's inode: two containers on one kernel share a boot id
and may share a hostname, yet a pid means something else in each, so a pid is
only asked about where both match. Where either cannot be read, it falls back to
the hostname, which errs toward never judging a row gone.

**Liveness has three answers, and each needs its proof.** ``gone`` needs the pid
to be free or to name a process started at another time; ``alive`` needs the pid
running with the start time the tag recorded. Everything else is ``unknown`` —
another machine, a worker spelled any other way (the bare ``dispatcher`` of
earlier builds), a probe the platform refused, or a tag recorded with no start
time (no ``/proc``, as on macOS), whose running pid may have been reused.
``unknown`` is never settled automatically, except a dispatcher's row by the
start-up sweep (see ``SqliteJobQueue.sweep_orphans``), and a person may abandon
it. Windows is asked through ``OpenProcess`` and never through ``os.kill``,
whose signal 0 there sends ``CTRL_C_EVENT``.
"""

from __future__ import annotations

import ctypes
import functools
import os
import socket
import sys
from typing import Any, Final

from visionset.kernel.domain import Liveness

DISPATCHER_KIND: Final = "dispatcher"
"""The kind a server dispatcher's claim names in ``worker``."""

_FIELDS: Final = 5
_BOOT_ID: Final = "/proc/sys/kernel/random/boot_id"
_PID_NAMESPACE: Final = "/proc/self/ns/pid"

_PROCESS_QUERY_LIMITED_INFORMATION: Final = 0x1000
_ERROR_INVALID_PARAMETER: Final = 87
_STILL_ACTIVE: Final = 259


def _on_windows() -> bool:
    return os.name == "nt"


def _start_ticks(pid: int) -> str | None:
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as handle:
            stat = handle.read()
    except OSError:
        return None
    # The command name is parenthesised and may hold spaces; field 22 counts from
    # after its closing parenthesis as field 3.
    fields = stat.rpartition(")")[2].split()
    return fields[19] if len(fields) > 19 else None


@functools.cache
def _kernel32() -> Any:
    if sys.platform != "win32":
        raise OSError("kernel32 exists only on Windows")
    return _declared(ctypes.WinDLL("kernel32", use_last_error=True))


def _declared(kernel32: Any) -> Any:
    """``kernel32`` with its four calls' signatures declared: a 64-bit handle stays whole."""
    from ctypes import wintypes

    filetime = ctypes.POINTER(wintypes.FILETIME)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.GetProcessTimes.argtypes = (wintypes.HANDLE, filetime, filetime, filetime, filetime)
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


def _last_error() -> int:
    if sys.platform != "win32":
        return 0
    return ctypes.get_last_error()


def _win_open(pid: int) -> tuple[int | None, int]:
    """A query handle on ``pid``, or ``None`` with the error ``OpenProcess`` set."""
    handle = _kernel32().OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None, _last_error()
    return int(handle), 0


def _win_exit_code(handle: int) -> int | None:
    from ctypes import wintypes

    code = wintypes.DWORD()
    if not _kernel32().GetExitCodeProcess(handle, ctypes.byref(code)):
        return None
    return int(code.value)


def _win_creation_time(handle: int) -> str | None:
    from ctypes import wintypes

    times = [wintypes.FILETIME() for _ in range(4)]
    if not _kernel32().GetProcessTimes(handle, *(ctypes.byref(one) for one in times)):
        return None
    created = times[0]
    return str((created.dwHighDateTime << 32) | created.dwLowDateTime)


def _win_close(handle: int) -> None:
    _kernel32().CloseHandle(handle)


def _win_liveness(pid: int, start: str) -> Liveness:
    try:
        handle, error = _win_open(pid)
        if handle is None:
            return Liveness.GONE if error == _ERROR_INVALID_PARAMETER else Liveness.UNKNOWN
        try:
            code = _win_exit_code(handle)
            if code is None:
                return Liveness.UNKNOWN
            if code != _STILL_ACTIVE:
                return Liveness.GONE
            if not start:
                return Liveness.UNKNOWN
            created = _win_creation_time(handle)
        finally:
            _win_close(handle)
    except OSError:
        return Liveness.UNKNOWN
    if created is None:
        return Liveness.UNKNOWN
    return Liveness.ALIVE if created == start else Liveness.GONE


def _win_start(pid: int) -> str | None:
    try:
        handle, _error = _win_open(pid)
        if handle is None:
            return None
        try:
            return _win_creation_time(handle)
        finally:
            _win_close(handle)
    except OSError:
        return None


def _start_of(pid: int) -> str | None:
    return _win_start(pid) if _on_windows() else _start_ticks(pid)


def _posix_liveness(pid: int, start: str) -> Liveness:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return Liveness.GONE
    except PermissionError:
        pass
    except OSError:
        return Liveness.UNKNOWN
    if not start:
        return Liveness.UNKNOWN
    now = _start_ticks(pid)
    if now is None:
        return Liveness.UNKNOWN
    return Liveness.ALIVE if now == start else Liveness.GONE


def machine_id() -> str:
    """This process's pid space: boot id and pid namespace, or the hostname where unknown."""
    try:
        with open(_BOOT_ID, encoding="ascii") as handle:
            boot = handle.read().strip()
        namespace = os.readlink(_PID_NAMESPACE)
    except OSError:
        return socket.gethostname()
    inode = "".join(ch for ch in namespace if ch.isdigit())
    if not boot or not inode or ":" in boot:
        return socket.gethostname()
    return f"{boot}/{inode}"


def owner_tag(kind: str) -> str:
    """The ``worker`` a row this process runs names."""
    pid = os.getpid()
    return f"{kind}:{socket.gethostname()}:{pid}:{_start_of(pid) or ''}:{machine_id()}"


def is_owned(worker: str | None) -> bool:
    """Whether ``worker`` is spelled by :func:`owner_tag` at all."""
    if worker is None:
        return False
    parts = worker.split(":")
    return (
        len(parts) == _FIELDS
        and parts[2].isdigit()
        and (not parts[3] or parts[3].isdigit())
        and bool(parts[4])
    )


def owner_kind(worker: str | None) -> str | None:
    """The kind an owned ``worker`` names first — ``inline``, ``dispatcher`` — or ``None``."""
    return worker.split(":", 1)[0] if worker is not None and is_owned(worker) else None


def describe_owner(worker: str | None) -> str:
    """Who holds a row, for a person: the process and host, or what the worker says."""
    if worker is None:
        return "no process yet (queued for a server's dispatcher)"
    if worker == DISPATCHER_KIND:
        return "a server's dispatcher"
    if not is_owned(worker):
        return f"worker {worker!r}"
    kind, host, pid, _start, _machine = worker.split(":")
    return f"{kind} process {pid} on {host}"


def liveness(worker: str | None) -> Liveness:
    """What can be proven about the process ``worker`` names, from this machine."""
    if worker is None or not is_owned(worker):
        return Liveness.UNKNOWN
    _, _host, pid_text, start, machine = worker.split(":")
    if machine != machine_id():
        return Liveness.UNKNOWN
    pid = int(pid_text)
    if _on_windows():
        return _win_liveness(pid, start)
    return _posix_liveness(pid, start)


def is_gone(worker: str | None) -> bool:
    """Whether the process ``worker`` names is provably no longer running on this machine."""
    return liveness(worker) is Liveness.GONE
