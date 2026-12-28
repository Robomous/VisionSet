"""What overlapping edits to one batch do to each other: membership, then the name.

The sibling of `tests/server/test_concurrent_progress.py`, on the same mechanism
and with the same invariant: **a call that returned is a call whose effect is in
the stored state.** Not "was attempted", not "was legal when it was sent".

`Repository.update` replaces a whole entity and a `Batch` carries every member,
so without a narrow write two callers adding *different* assets to one draft both write the
same row set — and the second deleted the first one's row before re-inserting the
membership it had read. Neither was refused. The defect was unreachable only
because `add_assets` and `remove_assets` had no route in front of them; putting
one there is what makes it live, which is why the fix landed first.

Two workspace handles over one file, never one shared: two engines with no shared
cache is what two *processes* look like to SQLite, and an in-process lock would
prove something about this test rather than about the code. Sequenced on
`threading.Barrier` and `threading.Event`, never on sleeps; every thread joined
with a timeout and then asserted dead.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest

from visionset.kernel import BatchNotFound
from visionset.kernel.adapters.sqlite_metadata_store import SqlRepository
from visionset.kernel.domain import Asset, Batch, BatchState, GeometryType, LabelClass
from visionset.kernel.services import (
    BatchService,
    ProjectService,
    SchemaService,
    WorkspaceService,
)

#: Long enough that a loaded runner does not trip it, short enough that a genuine
#: deadlock fails the suite instead of stalling it. The kernel's other threaded
#: file uses the same number for the same reason.
TIMEOUT_SECONDS = 30.0


class Fixture:
    """One workspace, opened twice: four assets and a draft holding the first two."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "ws"
        self.workspace = WorkspaceService.init(self.root)
        self.project = ProjectService(self.workspace).create("membership")
        SchemaService(self.workspace).create_version(
            self.project.id, [LabelClass(name="sign", geometries=(GeometryType.BBOX,))]
        )
        self.assets = [self._asset(index) for index in range(4)]
        self.batch = BatchService(self.workspace).create(self.project.id, "draft", self.assets[:2])
        #: The second connection. A separate `WorkspaceService.open`, so the two
        #: writers share nothing but the file on disk.
        self.other = WorkspaceService.open(self.root)

    def _asset(self, index: int) -> UUID:
        content_hash = self.workspace.blob_store.put(BytesIO(f"a{index}".encode()))
        with self.workspace.unit_of_work() as uow:
            return uow.assets.add(
                Asset(
                    project_id=self.project.id,
                    content_hash=content_hash,
                    uri=f"/a{index}.png",
                )
            ).id

    def here(self) -> BatchService:
        return BatchService(self.workspace)

    def there(self) -> BatchService:
        return BatchService(self.other)

    def membership(self) -> list[UUID]:
        return self.here().get(self.batch.id).asset_ids

    def close(self) -> None:
        self.other.close()
        self.workspace.close()


@pytest.fixture()
def fixture(tmp_path: Path) -> Iterator[Fixture]:
    made = Fixture(tmp_path)
    yield made
    made.close()


def _run(*work: Callable[[], None]) -> None:
    """Run every callable in its own thread and insist all of them finish."""
    threads = [threading.Thread(target=one) for one in work]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(TIMEOUT_SECONDS)
        assert not thread.is_alive(), "a membership write never returned"


def _gate_on(monkeypatch: pytest.MonkeyPatch, method: str, barrier: threading.Barrier) -> None:
    """Hold every caller of `method` until as many have read as the barrier wants.

    The gate sits on the *last read either writer makes before it decides*, which
    is what turns "two threads, hopefully overlapping" into one exact
    interleaving: each writer is holding a membership that predates the other's
    write, every run.
    """
    original = getattr(BatchService, method)

    def gated(self: BatchService, uow: object, batch_id: UUID) -> Batch:
        read: Batch = original(self, uow, batch_id)
        barrier.wait()
        return read

    monkeypatch.setattr(BatchService, method, gated)


def test_two_concurrent_adds_to_one_draft_both_land(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The defect, held still: two writers, two different assets, both must survive."""
    _gate_on(monkeypatch, "require_draft", threading.Barrier(2, timeout=TIMEOUT_SECONDS))
    third, fourth = fixture.assets[2], fixture.assets[3]

    _run(
        lambda: fixture.here().add_assets(fixture.batch.id, [third]),
        lambda: fixture.there().add_assets(fixture.batch.id, [fourth]),
    )

    stored = fixture.membership()
    assert third in stored, "the first writer's asset was clobbered by the second"
    assert fourth in stored, "the second writer's asset was clobbered by the first"
    assert len(stored) == 4


def test_two_concurrent_removals_from_one_draft_both_land(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same clobber in the other direction, which insert-if-absent would miss.

    A half-fix that stopped deleting and only inserted would let a stale writer
    *resurrect* the member the other one just removed. Same gate, opposite
    operation — so this fails against that half-fix as well as against the
    original, which is why both directions are worth a test rather than one.
    """
    _gate_on(monkeypatch, "require_draft", threading.Barrier(2, timeout=TIMEOUT_SECONDS))
    first, second = fixture.assets[0], fixture.assets[1]

    _run(
        lambda: fixture.here().remove_assets(fixture.batch.id, [first]),
        lambda: fixture.there().remove_assets(fixture.batch.id, [second]),
    )

    assert fixture.membership() == []


def test_a_state_transition_does_not_put_back_a_concurrent_membership_edit(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The case with no race between two membership writers at all.

    `approve` reads a whole batch, sets `state`, and saves it. While membership
    rode along on that write, an add landing between the read and the save was
    silently undone — one writer, one editor, nothing contending for the same
    field. The batch's version of the `JobService.complete` finding, and the
    reason the fix is "updates stop touching membership" rather than "membership
    writes take a lock".

    Ordered rather than raced: the add is allowed to finish before the approval
    saves, which is exactly the interleaving that used to lose it.
    """
    approval_has_read = threading.Event()
    add_has_landed = threading.Event()
    original = BatchService.require_batch

    def gated(self: BatchService, uow: object, batch_id: UUID) -> Batch:
        read: Batch = original(self, uow, batch_id)
        # Only the approval waits. The add reaches this too — `require_draft`
        # calls it — and by then the event is set, so it passes straight through.
        if not approval_has_read.is_set():
            approval_has_read.set()
            assert add_has_landed.wait(TIMEOUT_SECONDS), "the add never finished"
        return read

    monkeypatch.setattr(BatchService, "require_batch", gated)
    third = fixture.assets[2]

    def add() -> None:
        assert approval_has_read.wait(TIMEOUT_SECONDS), "the approval never read"
        fixture.there().add_assets(fixture.batch.id, [third])
        add_has_landed.set()

    _run(lambda: fixture.here().approve(fixture.batch.id), add)

    assert third in fixture.membership()


# --- the name against everything else that writes the batch row ---------------

SIGN = LabelClass(name="sign", geometries=(GeometryType.BBOX,))
LANE = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))


def _approve(workspace: WorkspaceService, batch: Batch) -> Batch:
    return BatchService(workspace).approve(batch.id)


def _start(workspace: WorkspaceService, batch: Batch) -> Batch:
    return BatchService(workspace).start(batch.id)


def _repin(workspace: WorkspaceService, batch: Batch) -> Batch:
    return BatchService(workspace).repin(batch.id, allow_destructive=True)


def _publish(workspace: WorkspaceService, batch: Batch) -> Batch:
    SchemaService(workspace).create_version(batch.project_id, [SIGN, LANE])
    return BatchService(workspace).get(batch.id)


def _lag(fixture: Fixture) -> None:
    fixture.here().approve(fixture.batch.id)
    SchemaService(fixture.workspace).create_version(
        fixture.project.id, [LANE], allow_destructive=True
    )


Write = Callable[[WorkspaceService, Batch], Batch]

#: Each write, what the batch needs first, and the state and pin it leaves.
WRITES: dict[str, tuple[Write, Callable[[Fixture], object], tuple[BatchState, int]]] = {
    "approve": (_approve, lambda _: None, (BatchState.APPROVED, 1)),
    "start": (_start, lambda f: f.here().approve(f.batch.id), (BatchState.IN_ANNOTATION, 1)),
    "repin": (_repin, _lag, (BatchState.APPROVED, 2)),
    "publish": (_publish, lambda f: f.here().approve(f.batch.id), (BatchState.APPROVED, 2)),
}


def _after_first_read(
    monkeypatch: pytest.MonkeyPatch, owner: type, method: str, land: Callable[[], object]
) -> None:
    """Commit ``land`` from the other handle right after ``method`` first returns."""
    original = getattr(owner, method)
    landed: list[bool] = []

    def read_then_land(*args: object, **kwargs: object) -> object:
        found = original(*args, **kwargs)
        if not landed:
            landed.append(True)
            land()
        return found

    monkeypatch.setattr(owner, method, read_then_land)


@pytest.mark.parametrize("name", WRITES)
def test_a_rename_keeps_what_landed_after_it_read_the_batch(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    write, prepare, expected = WRITES[name]
    prepare(fixture)
    _after_first_read(
        monkeypatch,
        BatchService,
        "require_batch_head",
        lambda: write(fixture.other, fixture.batch),
    )

    renamed = fixture.here().rename(fixture.batch.id, "renamed")

    assert (renamed.name, renamed.state, renamed.schema_version) == ("renamed", *expected)
    assert fixture.here().get(fixture.batch.id) == renamed


@pytest.mark.parametrize("name", WRITES)
def test_a_rename_that_lands_inside_another_write_is_kept(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    write, prepare, expected = WRITES[name]
    prepare(fixture)
    owner, method = (
        (SchemaService, "active") if name == "publish" else (BatchService, "require_batch")
    )
    _after_first_read(
        monkeypatch, owner, method, lambda: fixture.there().rename(fixture.batch.id, "renamed")
    )

    answered = write(fixture.workspace, fixture.batch)

    assert (answered.name, answered.state, answered.schema_version) == ("renamed", *expected)
    assert fixture.here().get(fixture.batch.id) == answered


@pytest.mark.parametrize("name", ["approve", "publish"])
def test_a_pin_written_from_an_old_read_does_not_put_the_old_name_back(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """Every read of the batch answers as it was before the rename: only the write may save it."""
    write, prepare, expected = WRITES[name]
    prepare(fixture)
    old = fixture.here().get(fixture.batch.id)
    fixture.there().rename(old.id, "renamed")

    get, listed = SqlRepository.get, SqlRepository.list
    with monkeypatch.context() as stale:
        stale.setattr(
            SqlRepository, "get", lambda self, one: old if one == old.id else get(self, one)
        )
        stale.setattr(
            SqlRepository,
            "list",
            lambda self, parent=None: [
                old if one.id == old.id else one for one in listed(self, parent)
            ],
        )
        write(fixture.workspace, old)

    stored = fixture.here().get(old.id)
    assert (stored.name, stored.state, stored.schema_version) == ("renamed", *expected)


def test_a_batch_deleted_under_a_rename_is_not_found(
    fixture: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    _after_first_read(
        monkeypatch,
        BatchService,
        "require_batch_head",
        lambda: fixture.there().delete(fixture.batch.id, confirm=True),
    )
    with pytest.raises(BatchNotFound):
        fixture.here().rename(fixture.batch.id, "renamed")
