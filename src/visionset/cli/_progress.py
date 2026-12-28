# usage: from visionset.cli._progress import Progress
"""One progress line for a long run over many images, never one line per asset.

On a terminal the line is rewritten in place; anywhere else (a pipe, a file, CI)
only milestones are written, so a log of ten thousand assets stays readable.
Everything goes to stderr: stdout stays the command's data.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from types import TracebackType
from typing import ParamSpec, TextIO

P = ParamSpec("P")

CLEAR_LINE = "\r\x1b[2K"
MILESTONE_PERCENT = 10
MILESTONE_SECONDS = 2.0


class Progress:
    """Context manager that ends the line it draws, however the run ends."""

    def __init__(
        self,
        stream: TextIO | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        interactive: bool | None = None,
        doing: str = "Pre-labeling",
        unit: str = "asset(s)",
    ) -> None:
        self._doing = doing
        self._unit = unit
        self._stream = stream
        self._clock = clock
        self._interactive = interactive
        self._open = False
        self._label: str | None = None
        self._last_percent = -MILESTONE_PERCENT
        self._last_at: float | None = None

    def __enter__(self) -> Progress:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.interrupt()

    @property
    def _out(self) -> TextIO:
        return self._stream if self._stream is not None else sys.stderr

    def _is_interactive(self) -> bool:
        if self._interactive is not None:
            return self._interactive
        isatty = getattr(self._out, "isatty", None)
        return bool(isatty and isatty())

    def update(self, label: str | None, done: int, total: int) -> None:
        """Report ``done`` of ``total`` assets; ``label`` names the batch when there are several."""
        if label != self._label:
            self.interrupt()
            self._label = label
            self._last_percent = -MILESTONE_PERCENT
            self._last_at = None
        prefix = f"{label!r}: " if label else ""
        percent = done * 100 // total if total else 100
        text = f"{self._doing} {prefix}{done}/{total} {self._unit} ({percent}%)"
        if self._is_interactive():
            self._out.write(f"{CLEAR_LINE}{text}")
            self._out.flush()
            self._open = True
            return
        now = self._clock()
        final = done >= total
        due = percent - self._last_percent >= MILESTONE_PERCENT and (
            self._last_at is None or now - self._last_at >= MILESTONE_SECONDS
        )
        if final or due:
            self._out.write(f"{text}\n")
            self._out.flush()
            self._last_percent = percent
            self._last_at = now

    def interrupt(self) -> None:
        """End a line being redrawn, so the next message starts on its own line."""
        if self._open:
            self._out.write("\n")
            self._out.flush()
            self._open = False

    def interrupting(self, callback: Callable[P, None]) -> Callable[P, None]:
        """Wrap a message-printing callback so it starts on a line of its own."""

        def wrapped(*args: P.args, **kwargs: P.kwargs) -> None:
            self.interrupt()
            callback(*args, **kwargs)

        return wrapped
