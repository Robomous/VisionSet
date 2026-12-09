from __future__ import annotations

import io

from visionset.cli._progress import CLEAR_LINE, Progress


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_a_terminal_redraws_one_line_and_ends_it_on_exit() -> None:
    stream = io.StringIO()
    with Progress(stream, interactive=True) as progress:
        progress.update(None, 1, 4)
        progress.update(None, 4, 4)
    assert stream.getvalue() == (
        f"{CLEAR_LINE}Pre-labeling 1/4 asset(s) (25%){CLEAR_LINE}Pre-labeling 4/4 asset(s) (100%)\n"
    )


def test_a_terminal_line_is_ended_when_the_run_raises() -> None:
    stream = io.StringIO()
    try:
        with Progress(stream, interactive=True) as progress:
            progress.update(None, 1, 4)
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    assert stream.getvalue().endswith("(25%)\n")


def test_a_pipe_gets_no_control_sequences_and_far_fewer_lines_than_assets() -> None:
    stream = io.StringIO()
    clock = _Clock()
    with Progress(stream, clock=clock, interactive=False) as progress:
        for done in range(1, 1001):
            clock.now += 0.01
            progress.update(None, done, 1000)
    text = stream.getvalue()
    lines = text.splitlines()
    assert "\x1b" not in text and "\r" not in text
    assert len(lines) <= 6
    assert lines[-1] == "Pre-labeling 1000/1000 asset(s) (100%)"


def test_milestones_wait_for_the_clock_but_the_last_line_never_does() -> None:
    stream = io.StringIO()
    clock = _Clock()
    with Progress(stream, clock=clock, interactive=False) as progress:
        progress.update(None, 1, 10)
        progress.update(None, 5, 10)
        clock.now = 2.5
        progress.update(None, 6, 10)
        progress.update(None, 10, 10)
    assert stream.getvalue().splitlines() == [
        "Pre-labeling 1/10 asset(s) (10%)",
        "Pre-labeling 6/10 asset(s) (60%)",
        "Pre-labeling 10/10 asset(s) (100%)",
    ]


def test_a_second_batch_gets_its_own_prefixed_line() -> None:
    stream = io.StringIO()
    with Progress(stream, interactive=True) as progress:
        progress.update("stills", 2, 2)
        progress.update("more", 1, 2)
    assert stream.getvalue() == (
        f"{CLEAR_LINE}Pre-labeling 'stills': 2/2 asset(s) (100%)\n"
        f"{CLEAR_LINE}Pre-labeling 'more': 1/2 asset(s) (50%)\n"
    )


def test_a_message_between_updates_starts_on_its_own_line() -> None:
    stream = io.StringIO()
    with Progress(stream, interactive=True) as progress:
        progress.update(None, 1, 2)
        progress.interrupting(lambda: stream.write("joined\n"))()
        progress.update(None, 2, 2)
    assert stream.getvalue().split("\n")[1] == "joined"
    assert stream.getvalue().count("\n") == 3


def test_nothing_is_written_when_no_asset_was_reported() -> None:
    stream = io.StringIO()
    with Progress(stream, interactive=True):
        pass
    assert stream.getvalue() == ""
