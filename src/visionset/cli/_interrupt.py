# usage: from visionset.cli._interrupt import interrupt_cancels
"""Ctrl-C as a cancellation: the first one asks a run to stop, the second interrupts it."""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from visionset.cli._output import note


@contextmanager
def interrupt_cancels(message: str) -> Iterator[Callable[[], bool]]:
    """``should_stop`` that turns the first Ctrl-C into a cancellation, saying ``message``.

    The second Ctrl-C gets the handler that was there before, so a run that will
    not stop can still be interrupted.
    """
    asked = threading.Event()
    if threading.current_thread() is not threading.main_thread():
        yield asked.is_set
        return
    previous = signal.getsignal(signal.SIGINT)

    def cancel(signum: int, frame: object) -> None:
        asked.set()
        note(message)
        signal.signal(signal.SIGINT, previous)

    signal.signal(signal.SIGINT, cancel)
    try:
        yield asked.is_set
    finally:
        signal.signal(signal.SIGINT, previous)
