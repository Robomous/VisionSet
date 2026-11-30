"""Turn the operating system's refusal to write into an error someone can act on.

A full disk and a missing permission are the two failures of a write that the
person running VisionSet can fix, and each has a different fix. A raw ``OSError``
carries neither the remedy nor a path that is safe to publish, so the seams that
write into a workspace pass through :func:`storage_faults` and raise the kernel's
own error instead. Everything else is left to propagate untouched.
"""

from __future__ import annotations

import errno
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Final

from visionset.kernel.errors import VisionSetError, WorkspaceDiskFull, WorkspaceNotWritable

_FULL: Final = frozenset({errno.ENOSPC, errno.EDQUOT})
_DENIED: Final = frozenset({errno.EACCES, errno.EPERM, errno.EROFS})


def disk_full(action: str, *, disk: str = "the workspace") -> WorkspaceDiskFull:
    return WorkspaceDiskFull(
        f"The disk holding {disk} is full while {action}. Free up space on that "
        f"disk, then try again. The attempt was abandoned and nothing it was writing "
        f"was published."
    )


def not_writable(action: str, where: str, *, outside: bool = False) -> WorkspaceNotWritable:
    if outside:
        subject, directory = f"The {where}", f"the {where}"
    else:
        subject, directory = f"The workspace's {where}", "the workspace directory"
    return WorkspaceNotWritable(
        f"{subject} could not be written while {action}: permission denied "
        f"or the file system is read-only. Make sure the user running VisionSet can write "
        f"to {directory}, then try again."
    )


def translate(
    exc: OSError, action: str, where: str, *, outside: bool = False
) -> VisionSetError | None:
    """The kernel error for ``exc``, or ``None`` when it is neither full nor refused.

    ``outside`` is for a write that lands outside any workspace (a backup's or a
    restore's destination), so the message names ``where`` instead of the workspace.
    """
    if exc.errno in _FULL:
        return disk_full(action, disk=f"the {where}" if outside else "the workspace")
    if exc.errno in _DENIED:
        return not_writable(action, where, outside=outside)
    return None


@contextmanager
def storage_faults(action: str, where: str, *, outside: bool = False) -> Iterator[None]:
    """Re-raise a full-disk or permission ``OSError`` as its kernel error.

    ``action`` completes "while ..." and ``where`` names the workspace part
    (``blob store``, ``exports directory``), so the message says what was being
    written without naming a path.
    """
    try:
        yield
    except OSError as exc:
        translated = translate(exc, action, where, outside=outside)
        if translated is None:
            raise
        raise translated from exc
