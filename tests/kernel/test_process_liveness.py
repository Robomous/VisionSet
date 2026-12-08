"""What can be proven about a row's owner process: alive, gone, or unknown — never guessed dead.

The Windows half runs here on any platform: the raw ``kernel32`` calls sit behind
private seams that these tests replace, so what is exercised is the decision, not
Windows itself.
"""

from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4

import pytest

from visionset.kernel.adapters import process_owner
from visionset.kernel.adapters.process_owner import is_gone, liveness, machine_id, owner_tag
from visionset.kernel.domain import Liveness

ERROR_ACCESS_DENIED = 5
ERROR_INVALID_PARAMETER = 87
STILL_ACTIVE = 259
HANDLE = 4242


def _dead_pid() -> int:
    """A reaped child's pid, re-drawn should another process have taken it already."""
    for _ in range(20):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        try:
            os.kill(child.pid, 0)
        except ProcessLookupError:
            return child.pid
        except PermissionError:
            continue
    raise AssertionError("every reaped pid was reused at once")


def _tag(pid: int, start: str = "", machine: str | None = None) -> str:
    return f"inline:somehost:{pid}:{start}:{machine or machine_id()}"


def test_this_process_is_alive_and_a_reaped_child_is_gone() -> None:
    assert liveness(owner_tag("inline")) is Liveness.ALIVE
    assert liveness(_tag(_dead_pid())) is Liveness.GONE
    assert is_gone(_tag(_dead_pid()))


@pytest.mark.parametrize(
    "worker",
    [
        None,
        "dispatcher",
        "inline:host:notapid::machine",
        "inline:host:12:soon:machine",
        "inline:host:12:",
    ],
)
def test_a_worker_naming_no_process_is_unknown_and_never_gone(worker: str | None) -> None:
    assert liveness(worker) is Liveness.UNKNOWN
    assert not is_gone(worker)


def test_a_running_pid_with_no_recorded_start_is_unknown_not_alive() -> None:
    """Without a start time the pid may have been reused, so nothing proves it is the owner."""
    assert liveness(_tag(os.getpid())) is Liveness.UNKNOWN
    assert not is_gone(_tag(os.getpid()))


def test_another_machines_process_is_unknown_even_when_its_pid_is_free_here() -> None:
    elsewhere = _tag(_dead_pid(), machine=f"another-machine-{uuid4().hex}")

    assert liveness(elsewhere) is Liveness.UNKNOWN
    assert not is_gone(elsewhere)


def test_a_process_this_user_may_not_signal_is_judged_by_its_start_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(_pid: int, _signal: int) -> None:
        raise PermissionError("not yours")

    monkeypatch.setattr(process_owner, "_on_windows", lambda: False)
    monkeypatch.setattr(os, "kill", refused)
    monkeypatch.setattr(process_owner, "_start_ticks", lambda _pid: "100")

    assert liveness(_tag(1, "100")) is Liveness.ALIVE
    assert liveness(_tag(1, "99")) is Liveness.GONE
    assert liveness(_tag(1)) is Liveness.UNKNOWN
    monkeypatch.setattr(process_owner, "_start_ticks", lambda _pid: None)
    assert liveness(_tag(1, "100")) is Liveness.UNKNOWN


def test_a_signal_probe_failing_otherwise_is_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_pid: int, _signal: int) -> None:
        raise OSError("something else")

    monkeypatch.setattr(process_owner, "_on_windows", lambda: False)
    monkeypatch.setattr(os, "kill", broken)

    assert liveness(_tag(1, "100")) is Liveness.UNKNOWN


# --- Windows, through the seams -------------------------------------------------


class FakeKernel32:
    """The three answers ``OpenProcess``, ``GetExitCodeProcess`` and ``GetProcessTimes`` give."""

    def __init__(
        self,
        *,
        open_error: int = 0,
        exit_code: int | None = STILL_ACTIVE,
        created: str | None = "133000000000000000",
    ) -> None:
        self.open_error = open_error
        self.exit_code = exit_code
        self.created = created
        self.closed: list[int] = []

    def open(self, _pid: int) -> tuple[int | None, int]:
        return (None, self.open_error) if self.open_error else (HANDLE, 0)


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> FakeKernel32:
    fake = FakeKernel32()

    def never(_pid: int, _signal: int) -> None:
        raise AssertionError("os.kill sends CTRL_C_EVENT on Windows and must never be called")

    monkeypatch.setattr(process_owner, "_on_windows", lambda: True)
    monkeypatch.setattr(os, "kill", never)
    monkeypatch.setattr(process_owner, "_win_open", fake.open)
    monkeypatch.setattr(process_owner, "_win_exit_code", lambda _handle: fake.exit_code)
    monkeypatch.setattr(process_owner, "_win_creation_time", lambda _handle: fake.created)
    monkeypatch.setattr(process_owner, "_win_close", fake.closed.append)
    return fake


def test_windows_no_such_pid_is_gone(windows: FakeKernel32) -> None:
    windows.open_error = ERROR_INVALID_PARAMETER

    assert liveness(_tag(77, "1")) is Liveness.GONE


def test_windows_a_refused_open_is_unknown(windows: FakeKernel32) -> None:
    windows.open_error = ERROR_ACCESS_DENIED

    assert liveness(_tag(77, "1")) is Liveness.UNKNOWN


def test_windows_an_exited_process_is_gone(windows: FakeKernel32) -> None:
    windows.exit_code = 0

    assert liveness(_tag(77, windows.created or "")) is Liveness.GONE
    assert windows.closed == [HANDLE]


def test_windows_a_running_process_with_its_creation_time_is_alive(windows: FakeKernel32) -> None:
    assert liveness(_tag(77, windows.created or "")) is Liveness.ALIVE
    assert windows.closed == [HANDLE]


def test_windows_a_reused_pid_is_gone(windows: FakeKernel32) -> None:
    assert liveness(_tag(77, "132999999999999999")) is Liveness.GONE


def test_windows_with_no_recorded_start_a_running_pid_is_unknown(windows: FakeKernel32) -> None:
    assert liveness(_tag(77)) is Liveness.UNKNOWN


def test_windows_unreadable_exit_code_or_creation_time_is_unknown(windows: FakeKernel32) -> None:
    windows.created = None
    assert liveness(_tag(77, "1")) is Liveness.UNKNOWN
    windows.exit_code = None
    assert liveness(_tag(77, "1")) is Liveness.UNKNOWN


def test_windows_a_probe_that_raises_is_unknown(
    windows: FakeKernel32, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_pid: int) -> tuple[int | None, int]:
        raise OSError("no kernel32")

    monkeypatch.setattr(process_owner, "_win_open", broken)

    assert liveness(_tag(77, "1")) is Liveness.UNKNOWN


def test_windows_tags_record_the_creation_time(windows: FakeKernel32) -> None:
    _kind, _host, pid, start, _machine = owner_tag("inline").split(":")

    assert (int(pid), start) == (os.getpid(), windows.created)
    assert liveness(owner_tag("inline")) is Liveness.ALIVE


class FakeCall:
    argtypes: tuple[object, ...] | None = None
    restype: object = None


class FakeDll:
    def __init__(self) -> None:
        self.OpenProcess = FakeCall()
        self.GetExitCodeProcess = FakeCall()
        self.GetProcessTimes = FakeCall()
        self.CloseHandle = FakeCall()


def test_every_kernel32_call_has_its_signature_declared() -> None:
    from ctypes import wintypes

    dll = process_owner._declared(FakeDll())  # noqa: SLF001

    assert dll.OpenProcess.restype is wintypes.HANDLE
    assert dll.OpenProcess.argtypes == (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    for name in ("GetExitCodeProcess", "GetProcessTimes", "CloseHandle"):
        call = getattr(dll, name)
        assert call.restype is wintypes.BOOL, name
        assert call.argtypes is not None and call.argtypes[0] is wintypes.HANDLE, name
    assert len(dll.GetProcessTimes.argtypes) == 5


@pytest.mark.skipif(sys.platform == "win32", reason="kernel32 exists there")
def test_kernel32_is_refused_off_windows() -> None:
    with pytest.raises(OSError, match="only on Windows"):
        process_owner._kernel32()  # noqa: SLF001
