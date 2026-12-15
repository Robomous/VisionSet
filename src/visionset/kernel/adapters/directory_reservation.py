"""An exclusive reservation of a directory, held as advisory locks on the directory itself.

The lock is ``flock(2)`` on a descriptor for the directory, so it is keyed by the
directory's identity rather than by any spelling of its path, it conflicts between
two threads of one process as well as between processes, and the operating system
releases it when the holder exits or is killed: a crash never leaves a stale
reservation, and nothing is written into or beside the directory to hold it.

The directory is locked exclusively and each of its ancestors shared, so two
reservations conflict when either directory contains the other, and sibling
directories can be reserved at once.
"""

from __future__ import annotations

import errno
import logging
import os
from pathlib import Path
from types import TracebackType

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows has no flock
    fcntl = None  # type: ignore[assignment]

_logger = logging.getLogger(__name__)

# What a file system that cannot lock a directory answers: NFS refuses an
# exclusive lock on a read-only descriptor, and some FUSE mounts refuse locks.
_UNLOCKABLE: frozenset[int] = frozenset(
    {errno.ENOLCK, errno.EBADF, errno.EINVAL, errno.EOPNOTSUPP, errno.ENOTSUP, errno.ENOSYS}
)
_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_CLOEXEC


class DirectoryInUse(OSError):
    """Another holder has the directory, or a directory containing or inside it, reserved."""


class DirectoryReservation:
    """Held until :meth:`release`, or the end of a ``with`` block."""

    def __init__(self, fds: list[int]) -> None:
        self._fds = fds

    def release(self) -> None:
        fds, self._fds = self._fds, []
        for fd in fds:
            os.close(fd)

    def __enter__(self) -> DirectoryReservation:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.release()


def reserve(directory: Path) -> DirectoryReservation:
    """Reserve ``directory`` without waiting.

    Where the platform or file system cannot lock ``directory``, the reservation is
    returned unheld and a warning is logged: the caller proceeds as it did before
    reservations existed. An ancestor that cannot be opened or locked is skipped.

    Raises:
        DirectoryInUse: another reservation holds it, an ancestor, or a descendant.
        FileNotFoundError: ``directory`` is gone, or was replaced while it was being
            locked, so the lock taken is not on what the path now names.
        OSError: it cannot be opened, or is not a directory.
    """
    if fcntl is None:  # pragma: no cover - Windows
        _logger.warning("cannot reserve %s: this platform has no directory locks", directory)
        return DirectoryReservation([])
    held = DirectoryReservation([])
    try:
        fd = _locked(directory, exclusive=True)
        if fd is None:
            return held
        held._fds.append(fd)
        if not os.path.samestat(os.fstat(fd), os.stat(directory)):
            raise FileNotFoundError(errno.ENOENT, f"{directory} was replaced", str(directory))
        for ancestor in directory.resolve().parents:
            try:
                shared = _locked(ancestor, exclusive=False)
            except DirectoryInUse:
                raise
            except OSError:
                continue
            if shared is not None:
                held._fds.append(shared)
    except BaseException:
        held.release()
        raise
    return held


def hold_alone(directory: Path) -> DirectoryReservation:
    """Lock ``directory`` exclusively without waiting, and none of its ancestors.

    Conflicts with a reservation of the directory or of anything inside it, whose
    ancestors are held shared, and with another hold of it. Unheld, with a warning,
    where the platform or file system cannot lock a directory.

    Raises:
        DirectoryInUse: another holder has it, or a reservation inside it.
        OSError: it cannot be opened, or is not a directory.
    """
    if fcntl is None:  # pragma: no cover - Windows
        _logger.warning("cannot lock %s: this platform has no directory locks", directory)
        return DirectoryReservation([])
    fd = _locked(directory, exclusive=True)
    return DirectoryReservation([] if fd is None else [fd])


def _locked(directory: Path, *, exclusive: bool) -> int | None:
    fd = os.open(directory, _DIRECTORY_FLAGS)
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        os.close(fd)
        raise DirectoryInUse(exc.errno, f"{directory} is reserved by another holder") from exc
    except OSError as exc:
        os.close(fd)
        if exc.errno not in _UNLOCKABLE:
            raise
        if exclusive:
            _logger.warning("cannot reserve %s: %s", directory, exc.strerror or exc)
        return None
    return fd
