"""What a terminal call answers when another call reaches the same import session.

The sibling of `test_video_import_concurrency.py`, which covers the appends.
The same invariant holds: **the answer a caller receives is the one the contract
promises**, not a database error that names a table.

`commit` is idempotent by state (`COMMITTED` answers the batch it already made)
and `abort` refuses a committed session with `VideoImportNotOpen`. Both rules are
read from the session row, so the interesting interleaving is the one where both
callers read it while it is still open and then both write.

Two workspace handles over one file, never one shared. Sequenced on
`threading.Barrier`, never on sleeps; every thread joined with a timeout.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from tests.kernel.test_video_import_concurrency import (
    PER_WRITER,
    TIMEOUT_SECONDS,
    WRITERS,
    Fixture,
    _frame,
)

from visionset.kernel.adapters import _mappers as m
from visionset.kernel.adapters.sqlite_metadata_store import SqlRepository
from visionset.kernel.domain import Batch, VideoImportState, VideoMetadata
from visionset.kernel.errors import ConstraintViolated, VideoImportNotFound, VideoImportNotOpen
from visionset.kernel.services import VideoImportService
from visionset.kernel.services.video_import_service import ABANDONED_AFTER


@pytest.fixture()
def full(tmp_path: Path) -> Iterator[Fixture]:
    """A session that holds every frame it declared, so a commit is legal."""
    made = Fixture(tmp_path)
    VideoImportService(made.workspace).append_frames(
        made.import_id, [_frame(ordinal) for ordinal in range(WRITERS * PER_WRITER)]
    )
    yield made
    made.close()


def _gate_on_the_session_row(monkeypatch: pytest.MonkeyPatch, barrier: threading.Barrier) -> None:
    """Hold each caller just after it has read the session as still open.

    Both then decide from a row that predates the other's write, every run —
    the one interleaving whose answer the contract has to survive. Only each
    caller's **first** read is held: a loser re-reads the row on its retry, and
    a second wait on a two-party barrier nobody else is coming to is a timeout.
    """
    original = SqlRepository.get
    lock = threading.Lock()
    waited = 0

    def gated(self: SqlRepository[Any], entity_id: UUID) -> Any:
        nonlocal waited
        row = original(self, entity_id)
        if self._mapping is m.VIDEO_IMPORTS:  # noqa: SLF001
            with lock:
                first = waited < WRITERS
                waited += 1
            if first:
                barrier.wait()
        return row

    monkeypatch.setattr(SqlRepository, "get", gated)


Outcome = tuple[str, object]


def _call(name: str, work: Callable[[], object], outcomes: list[Outcome]) -> Callable[[], None]:
    """`work`, with what it returned or raised kept for the assertions.

    A thread that dies on an exception still joins, so a test that only joins
    cannot tell a refusal from a success.
    """

    def run() -> None:
        try:
            outcomes.append((name, work()))
        except BaseException as exc:  # noqa: BLE001 - the assertion is what it was
            outcomes.append((name, exc))

    return run


def _run(*work: Callable[[], None]) -> None:
    threads = [threading.Thread(target=one) for one in work]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)
        assert not thread.is_alive(), "a terminal call never returned"


def test_two_concurrent_commits_answer_one_batch(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retried commit that overlaps its original must not be a 500."""
    _gate_on_the_session_row(monkeypatch, threading.Barrier(WRITERS, timeout=TIMEOUT_SECONDS))
    here, there = full.writers()
    outcomes: list[Outcome] = []

    _run(
        _call("here", lambda: here.commit(full.import_id), outcomes),
        _call("there", lambda: there.commit(full.import_id), outcomes),
    )

    monkeypatch.undo()
    failures = [value for _, value in outcomes if isinstance(value, BaseException)]
    assert failures == []
    batch_ids = {value.id for _, value in outcomes}  # type: ignore[attr-defined]
    assert len(batch_ids) == 1
    session = VideoImportService(full.workspace).get(full.import_id)
    assert session.state is VideoImportState.COMMITTED
    assert session.batch_id in batch_ids


def test_a_commit_racing_an_abort_gets_a_typed_answer(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One of the two wins; the loser is refused by the session's own rule."""
    _gate_on_the_session_row(monkeypatch, threading.Barrier(WRITERS, timeout=TIMEOUT_SECONDS))
    here, there = full.writers()
    outcomes: list[Outcome] = []

    _run(
        _call("commit", lambda: here.commit(full.import_id), outcomes),
        _call("abort", lambda: there.abort(full.import_id), outcomes),
    )

    monkeypatch.undo()
    by_name = dict(outcomes)
    failures = [value for value in by_name.values() if isinstance(value, BaseException)]
    assert not any(isinstance(exc, ConstraintViolated) for exc in failures)
    assert all(isinstance(exc, VideoImportNotOpen) for exc in failures), failures
    # Exactly one terminal transition took effect, and the stored state says which.
    assert len(failures) == 1
    session = VideoImportService(full.workspace).get(full.import_id)
    if isinstance(by_name["abort"], BaseException):
        assert session.state is VideoImportState.COMMITTED
        assert session.batch_id == by_name["commit"].id  # type: ignore[attr-defined]
    else:
        assert session.state is VideoImportState.ABORTED
        assert session.batch_id is None


def _after_the_first_read(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    work: Callable[[], object],
    *,
    of: object = m.VIDEO_IMPORTS,
) -> None:
    """Run `work` to completion right after the next `method` read of `of`.

    The caller under test then acts on a row that is already out of date.
    """
    original = getattr(SqlRepository, method)
    pending = [work]

    def gated(self: SqlRepository[Any], *args: Any) -> Any:
        found = original(self, *args)
        if self._mapping is of and pending:  # noqa: SLF001
            pending.pop()()
        return found

    monkeypatch.setattr(SqlRepository, method, gated)


def _age(full: Fixture) -> None:
    with full.workspace.unit_of_work() as uow:
        session = uow.video_imports.get(full.import_id)
        assert session is not None
        session.updated_at = datetime.now(UTC) - ABANDONED_AFTER - timedelta(minutes=1)
        uow.video_imports.update(session)


def _start_another(full: Fixture, service: VideoImportService) -> None:
    service.start(
        VideoImportService(full.workspace).get(full.import_id).project_id,
        display_name="next.webm",
        metadata=VideoMetadata(width=16, height=12, fps=30.0, duration_seconds=2.0, codec="vp9"),
        extraction_fps=1.0,
    )


def _assert_committed_with_its_provenance(full: Fixture, batch_id: UUID) -> None:
    session = VideoImportService(full.workspace).get(full.import_id)
    assert session.state is VideoImportState.COMMITTED
    assert session.batch_id == batch_id
    with full.workspace.unit_of_work() as uow:
        assert uow.sources.get(session.source_id) is not None
        assert len(uow.frame_occurrences.list(session.source_id)) == WRITERS * PER_WRITER


def test_an_abort_that_read_the_session_open_cannot_undo_a_finished_commit(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The commit's batch stands, and the next day's sweep leaves its source alone."""
    here, there = full.writers()
    batches: list[Batch] = []
    _after_the_first_read(monkeypatch, "get", lambda: batches.append(here.commit(full.import_id)))

    with pytest.raises(VideoImportNotOpen):
        there.abort(full.import_id)

    monkeypatch.undo()
    _age(full)
    _start_another(full, here)
    _assert_committed_with_its_provenance(full, batches[0].id)


def test_a_sweep_that_listed_the_session_open_cannot_delete_a_finished_commit(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    here, there = full.writers()
    _age(full)
    batches: list[Batch] = []
    _after_the_first_read(monkeypatch, "list", lambda: batches.append(here.commit(full.import_id)))

    _start_another(full, there)

    monkeypatch.undo()
    _assert_committed_with_its_provenance(full, batches[0].id)


def test_a_sweep_that_listed_the_session_stale_leaves_one_an_append_just_revived(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial = Fixture(tmp_path)
    here, there = partial.writers()
    here.append_frames(partial.import_id, [_frame(0)])
    _age(partial)
    rest = [_frame(ordinal) for ordinal in range(1, WRITERS * PER_WRITER)]
    _after_the_first_read(monkeypatch, "list", lambda: here.append_frames(partial.import_id, rest))

    _start_another(partial, there)

    monkeypatch.undo()
    batch = here.commit(partial.import_id)
    _assert_committed_with_its_provenance(partial, batch.id)
    partial.close()


def test_an_abort_of_a_session_swept_meanwhile_answers_not_found(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    here, there = full.writers()
    _age(full)
    _after_the_first_read(monkeypatch, "get", lambda: _start_another(full, here))

    with pytest.raises(VideoImportNotFound):
        there.abort(full.import_id)


@pytest.mark.parametrize("read", [m.VIDEO_IMPORTS, m.SOURCES], ids=["session", "source"])
def test_a_commit_of_a_session_swept_meanwhile_answers_not_found(
    full: Fixture, monkeypatch: pytest.MonkeyPatch, read: object
) -> None:
    here, there = full.writers()
    project_id = here.get(full.import_id).project_id
    _age(full)
    _after_the_first_read(monkeypatch, "get", lambda: _start_another(full, here), of=read)

    with pytest.raises(VideoImportNotFound):
        there.commit(full.import_id)

    monkeypatch.undo()
    with full.workspace.unit_of_work() as uow:
        assert uow.batches.list(project_id) == []


@pytest.mark.parametrize(
    ("method", "read"),
    [("get", m.VIDEO_IMPORTS), ("get", m.SOURCES), ("list", m.VIDEO_IMPORT_FRAMES)],
    ids=["session", "source", "staged-frames"],
)
def test_an_append_to_a_session_swept_meanwhile_answers_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str, read: object
) -> None:
    partial = Fixture(tmp_path)
    here, there = partial.writers()
    _age(partial)
    _after_the_first_read(monkeypatch, method, lambda: _start_another(partial, here), of=read)

    with pytest.raises(VideoImportNotFound):
        there.append_frames(partial.import_id, [_frame(0)])

    partial.close()


@pytest.mark.parametrize("ending", ["commit", "abort"])
def test_an_append_that_read_the_session_open_writes_nothing_into_a_finished_one(
    full: Fixture, monkeypatch: pytest.MonkeyPatch, ending: str
) -> None:
    here, there = full.writers()

    def settle() -> None:
        getattr(here, ending)(full.import_id)

    def settle_at_the_next_read() -> None:
        _after_the_first_read(monkeypatch, "get", settle)

    # The first session read belongs to the check before decoding; the second is
    # the writing transaction's own.
    _after_the_first_read(monkeypatch, "get", settle_at_the_next_read)

    with pytest.raises(VideoImportNotOpen):
        there.append_frames(full.import_id, [_frame(0)])

    monkeypatch.undo()
    session = here.get(full.import_id)
    committed = ending == "commit"
    assert session.state is (VideoImportState.COMMITTED if committed else VideoImportState.ABORTED)
    assert session.received_frame_count == (WRITERS * PER_WRITER if committed else 0)
    with full.workspace.unit_of_work() as uow:
        assert uow.video_import_frames.list(full.import_id) == []


def test_two_sweeps_of_one_abandoned_session_both_open_their_import(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    here, there = full.writers()
    project_id = here.get(full.import_id).project_id
    _age(full)
    _after_the_first_read(monkeypatch, "list", lambda: _start_another(full, here))

    _start_another(full, there)

    monkeypatch.undo()
    with full.workspace.unit_of_work() as uow:
        sessions = uow.video_imports.list(project_id)
    assert full.import_id not in {session.id for session in sessions}
    assert len(sessions) == 2


def test_a_commit_that_read_the_session_open_cannot_outlive_a_winner_that_already_finished(
    full: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The window the asset index does not cover.

    Both callers read the session open. The first then commits completely. The
    second only now reaches its assets, finds every one already stored (so no
    insert, and no constraint to refuse it) and would hang a second batch off
    them. It must answer the first batch instead.
    """
    original = SqlRepository.get
    arrived = threading.Barrier(WRITERS, timeout=TIMEOUT_SECONDS)
    winner_done = threading.Event()
    me = threading.local()

    def gated(self: SqlRepository[Any], entity_id: UUID) -> Any:
        row = original(self, entity_id)
        if self._mapping is m.VIDEO_IMPORTS and not getattr(me, "held", False):  # noqa: SLF001
            me.held = True
            arrived.wait()
            # The late caller is named by the test, not by arrival order: whichever
            # thread got here second would otherwise be free to be the winner,
            # waiting on its own finish.
            if getattr(me, "late", False):
                assert winner_done.wait(TIMEOUT_SECONDS), "the winner never finished"
        return row

    monkeypatch.setattr(SqlRepository, "get", gated)
    here, there = full.writers()
    outcomes: list[Outcome] = []

    def winner() -> object:
        try:
            return here.commit(full.import_id)
        finally:
            winner_done.set()

    def late() -> object:
        me.late = True
        return there.commit(full.import_id)

    _run(
        _call("here", winner, outcomes),
        _call("there", late, outcomes),
    )

    monkeypatch.undo()
    failures = [value for _, value in outcomes if isinstance(value, BaseException)]
    assert failures == []
    assert len({value.id for _, value in outcomes}) == 1  # type: ignore[attr-defined]
