# usage: from visionset.kernel.adapters.process_owner import owner_tag, is_gone
"""Which process holds a ``running`` job row, and whether that process is provably gone.

A row an inline caller (the CLI, MCP) runs is ``running`` from the moment it is
written, so a crash leaves it ``running`` with nobody behind it. The server's
orphan sweep settles rows like that, but only when a server starts, and only by
assuming every ``running`` row is an orphan — which is false for a live CLI run
sharing the workspace. So an inline row names its owner in ``worker``:
``<kind>:<host>:<pid>:<start>:<machine>``. ``start`` is the process's start time
in clock ticks when the platform says (``/proc`` on Linux) and empty otherwise.
``host`` is for a person reading the row; ``machine`` is what liveness is judged
by.

**Machine means a pid space, not a hostname.** On Linux it is the kernel's boot
id with the pid namespace's inode: two containers on one kernel share a boot id
and may share a hostname, yet a pid means something else in each, so a pid is
only asked about where both match. Where either cannot be read, it falls back to
the hostname, which errs toward never judging a row gone.

**Gone means provably gone, and only on this machine.** A row naming another
machine, a worker spelled any other way (``dispatcher``), or a platform where
liveness cannot be asked without side effects (Windows, where ``os.kill`` with
signal 0 sends ``CTRL_C_EVENT``) is never judged gone. A reused pid is caught
by the start time where there is one; without it a reused pid reads alive, which
errs toward never running twice rather than toward recovering a stale row.
"""

from __future__ import annotations

import os
import socket
from typing import Final

_FIELDS: Final = 5
_BOOT_ID: Final = "/proc/sys/kernel/random/boot_id"
_PID_NAMESPACE: Final = "/proc/self/ns/pid"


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
    return f"{kind}:{socket.gethostname()}:{pid}:{_start_ticks(pid) or ''}:{machine_id()}"


def _alive(pid: int) -> bool:
    if os.name == "nt":
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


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


def describe_owner(worker: str | None) -> str:
    """Who holds a row, for a person: the process and host, or what the worker says."""
    if worker is None:
        return "no process yet (queued for a server's dispatcher)"
    if worker == "dispatcher":
        return "a server's dispatcher"
    if not is_owned(worker):
        return f"worker {worker!r}"
    kind, host, pid, _start, _machine = worker.split(":")
    return f"{kind} process {pid} on {host}"


def is_gone(worker: str | None) -> bool:
    """Whether the process ``worker`` names is provably no longer running on this machine."""
    if worker is None or not is_owned(worker):
        return False
    _, _host, pid_text, start, machine = worker.split(":")
    if machine != machine_id():
        return False
    pid = int(pid_text)
    if not _alive(pid):
        return True
    if not start:
        return False
    now = _start_ticks(pid)
    return now is not None and now != start
