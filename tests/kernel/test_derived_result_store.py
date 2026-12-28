"""The derived-result key, and the SQLite store that keeps answers under it."""

from __future__ import annotations

import hashlib
import multiprocessing
import os
import resource
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from pydantic import ValidationError
from tests.kernel.test_annotation_conformance import Fixture, _valid

from visionset.kernel.adapters import SqliteDerivedResultStore
from visionset.kernel.adapters import sqlite_derived_result_store as module
from visionset.kernel.domain import (
    AnalyticsMetric,
    AnalyticsQuery,
    AnalyticsResult,
    AnalyticsScopeKind,
    AnalyticsScopeRef,
    DerivedResultKey,
    PublishOutcome,
)
from visionset.kernel.ports import DerivedResultStore
from visionset.kernel.services import AnalyticsService, WorkspaceService

STORED = PublishOutcome.STORED
UNAVAILABLE = PublishOutcome.UNAVAILABLE
WORKSPACE = UUID("00000000-0000-4000-8000-000000000001")
PROJECT = UUID("00000000-0000-4000-8000-000000000002")
ANOTHER = UUID("00000000-0000-4000-8000-000000000003")

BASE: dict[str, Any] = {
    "workspace_id": WORKSPACE,
    "project_id": PROJECT,
    "subject_kind": "dataset",
    "subject_id": "d1",
    "revisions": {"evidence": "r1", "vectors": "v1"},
    "params_hash": "0" * 64,
    "algorithm": "class_counts",
    "algorithm_version": 1,
    "model": "org/model@rev",
}


def _key(subject: str = "d1", **changes: Any) -> DerivedResultKey:
    return DerivedResultKey.model_validate({**BASE, "subject_id": subject, **changes})


def _current() -> bool:
    return True


def _put(store: SqliteDerivedResultStore, key: DerivedResultKey, payload: bytes) -> PublishOutcome:
    return store.publish(key, payload, still_current=_current)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    made = tmp_path / "ws"
    made.mkdir()
    return made


@pytest.fixture
def store(root: Path) -> SqliteDerivedResultStore:
    return SqliteDerivedResultStore(root / "derived")


def _file(root: Path) -> Path:
    return root / "derived" / "results.sqlite"


def _snapshot(root: Path) -> dict[str, tuple[int, int, bytes]]:
    """Every entry's mtime, size and content, the directories' own mtimes included."""
    found = {}
    for path in [root, *sorted(root.rglob("*"))]:
        stat = path.stat()
        content = path.read_bytes() if path.is_file() else b""
        found[str(path)] = (stat.st_mtime_ns, stat.st_size, content)
    return found


def _execute(path: Path, statement: str, *values: Any) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(statement, values)


# --- the key ------------------------------------------------------------------


@pytest.mark.parametrize(
    "change",
    [
        {"workspace_id": ANOTHER},
        {"project_id": ANOTHER},
        {"subject_kind": "release"},
        {"subject_id": "d2"},
        {"revisions": {"evidence": "r2", "vectors": "v1"}},
        {"revisions": {"evidence": "r1"}},
        {"revisions": {"evidence": "v1", "vectors": "r1"}},
        {"params_hash": "1" * 64},
        {"algorithm": "diversity"},
        {"algorithm_version": 2},
        {"model": "org/model@other"},
        {"model": None},
    ],
    ids=str,
)
def test_every_part_of_the_key_changes_its_digest(change: dict[str, Any]) -> None:
    assert _key(**change).digest != _key().digest


def test_a_key_does_not_depend_on_the_order_of_its_revisions_and_cannot_be_changed() -> None:
    revisions = {"vectors": "v1", "evidence": "r1"}
    key = _key(revisions=revisions)
    assert (key, key.digest, hash(key)) == (_key(), _key().digest, hash(_key()))
    assert key.digest == hashlib.sha256(key.canonical_json.encode()).hexdigest()

    revisions["evidence"] = "moved"
    assert key == _key()
    with pytest.raises(ValidationError):
        key.subject_id = "d2"  # type: ignore[misc]
    with pytest.raises(TypeError):
        key.revisions[0] = ("evidence", "moved")  # type: ignore[index]


@pytest.mark.parametrize(
    "change",
    [
        {"revisions": {}},
        {"revisions": {"evidence": ""}},
        {"revisions": {"": "r1"}},
        {"revisions": (("evidence", "r1"), ("evidence", "r2"))},
        {"subject_id": ""},
        {"subject_kind": ""},
        {"algorithm": ""},
        {"algorithm_version": 0},
        {"model": ""},
        {"params_hash": "A" * 64},
        {"params_hash": "0" * 64 + "\n"},
        {"clock": 1},
    ],
    ids=str,
)
def test_a_key_that_identifies_nothing_is_refused(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _key(**change)


# --- reading and publishing ---------------------------------------------------


def test_a_published_answer_is_read_back_and_replaced_whole(
    store: SqliteDerivedResultStore,
) -> None:
    assert isinstance(store, DerivedResultStore)
    assert store.get(_key()) is None
    assert _put(store, _key(), b"") is STORED
    assert store.get(_key()) == b""
    big = os.urandom(300_000)
    assert _put(store, _key(), big) is STORED
    assert store.get(_key()) == big
    assert store.usage().entries == 1


@pytest.mark.parametrize(
    "change",
    [
        {"revisions": {"evidence": "r2", "vectors": "v1"}},
        {"project_id": ANOTHER},
        # What a workspace made again in the same directory asks with.
        {"workspace_id": ANOTHER},
    ],
    ids=["moved revision", "another project", "another workspace"],
)
def test_an_answer_is_never_served_for_another_key(
    store: SqliteDerivedResultStore, change: dict[str, Any]
) -> None:
    _put(store, _key(), b"answer")
    assert store.get(_key(**change)) is None
    assert store.get(_key()) == b"answer"


def test_evidence_that_moved_stores_nothing(store: SqliteDerivedResultStore, root: Path) -> None:
    assert store.publish(_key(), b"x", still_current=lambda: False) is PublishOutcome.SUPERSEDED
    assert list(root.iterdir()) == []


def test_a_cancelled_publish_propagates_and_keeps_the_earlier_answer(
    store: SqliteDerivedResultStore, root: Path
) -> None:
    class Cancelled(BaseException):
        pass

    def cancelled() -> bool:
        raise Cancelled

    with pytest.raises(Cancelled):
        store.publish(_key(), b"new", still_current=cancelled)
    assert list(root.iterdir()) == []

    _put(store, _key(), b"old")
    before = _snapshot(root)
    with pytest.raises(Cancelled):
        store.publish(_key(), b"new", still_current=cancelled)
    assert _snapshot(root) == before


def test_the_evidence_is_read_again_without_holding_the_write_lock(
    store: SqliteDerivedResultStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_WRITE_TIMEOUT", 0.0)
    _put(store, _key("first"), b"first")

    def publishes_too() -> bool:
        return _put(store, _key("inner"), b"inner") is STORED

    assert store.publish(_key(), b"outer", still_current=publishes_too) is STORED
    assert store.get(_key("inner")) == b"inner"


# --- a read never writes ------------------------------------------------------


def _absent(path: Path) -> None:
    shutil.rmtree(path.parent)


def _empty(path: Path) -> None:
    path.write_bytes(b"")
    path.with_name(path.name + "-journal").write_bytes(b"left by a kill")


def _garbage(path: Path) -> None:
    path.write_bytes(b"not a database, whatever its name says" * 500)


def _truncated(path: Path) -> None:
    os.truncate(path, path.stat().st_size // 2)


def _flipped(path: Path) -> None:
    data = path.read_bytes()
    at = data.index(b"\xa5" * 64)
    path.write_bytes(data[:at] + b"\x5a" + data[at + 1 :])


def _other_format(path: Path) -> None:
    _execute(path, "PRAGMA user_version = 99")


def _wrong_tables(path: Path) -> None:
    _execute(path, "ALTER TABLE results RENAME TO something_else")


def _swapped(path: Path) -> None:
    """The other entry's payload and checksum, under this entry's key."""
    _execute(
        path,
        "UPDATE results SET (checksum, payload) = "
        "(SELECT checksum, payload FROM results WHERE digest = ?) WHERE digest = ?",
        _key("other").digest,
        _key().digest,
    )


def _rekeyed(path: Path) -> None:
    """The other entry, whole, found under this entry's digest."""
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DELETE FROM results WHERE digest = ?", (_key().digest,))
        connection.execute("UPDATE results SET digest = ?", (_key().digest,))


def _undecodable_table(path: Path) -> None:
    data = path.read_bytes()
    path.write_bytes(data.replace(b"AUTOINCREMENT", b"AUTOIN\xffREMENT", 1))


def _write_ahead_log(path: Path) -> None:
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("PRAGMA journal_mode = WAL").fetchone() == ("wal",)


def _text_payload(path: Path) -> None:
    _execute(path, "UPDATE results SET payload = 'text'")


DAMAGE = [
    _absent,
    _empty,
    _garbage,
    _truncated,
    _flipped,
    _other_format,
    _wrong_tables,
    _swapped,
    _rekeyed,
    _text_payload,
    _undecodable_table,
    _write_ahead_log,
]


@pytest.mark.parametrize("damage", DAMAGE, ids=lambda one: one.__name__.strip("_"))
def test_damage_is_a_miss_that_a_read_leaves_alone_and_a_publish_rebuilds(
    store: SqliteDerivedResultStore, root: Path, damage: Callable[[Path], None]
) -> None:
    payload = b"\xa5" * 100_000
    _put(store, _key("other"), b"other" * 20_000)
    _put(store, _key(), payload)
    damage(_file(root))

    before = _snapshot(root)
    assert store.get(_key()) is None
    store.usage()
    assert _snapshot(root) == before

    assert _put(store, _key(), payload) is STORED
    assert store.get(_key()) == payload
    assert [path.name for path in (root / "derived").iterdir()] == ["results.sqlite"]


def _later_version(path: Path) -> None:
    """SQLite opens a file whose write version it does not know, but only for reading."""
    data = bytearray(path.read_bytes())
    data[18] = 3
    path.write_bytes(data)


def _trailing_bytes(path: Path) -> None:
    with path.open("ab") as file:
        file.write(bytes(100_000))


def _never_shrinks(path: Path) -> None:
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        connection.execute("PRAGMA auto_vacuum = NONE")
        connection.execute("VACUUM")


def _orphaned_pages(path: Path) -> None:
    """Pages no entry accounts for, so evicting every entry does not free them."""
    _execute(path, "CREATE TABLE orphaned AS SELECT zeroblob(450000)")


@pytest.mark.parametrize(
    "damage",
    [_later_version, _trailing_bytes, _never_shrinks, _orphaned_pages],
    ids=lambda one: one.__name__.strip("_"),
)
def test_a_file_that_reads_but_cannot_be_kept_is_replaced_by_the_next_publish(
    root: Path, damage: Callable[[Path], None]
) -> None:
    budget = 600_000
    store = SqliteDerivedResultStore(root / "derived", max_bytes=budget)
    _put(store, _key("other"), b"other")
    damage(_file(root))
    before = _snapshot(root)
    store.get(_key("other"))
    store.usage()
    assert _snapshot(root) == before

    payload = b"x" * 200_000
    assert _put(store, _key(), payload) is STORED
    assert store.get(_key()) == payload
    assert store.get(_key("other")) is None
    assert _file(root).stat().st_size <= budget


def test_a_loop_of_links_is_a_miss_until_the_store_is_cleared(
    store: SqliteDerivedResultStore, root: Path
) -> None:
    (root / "derived").mkdir()
    _file(root).symlink_to("results.sqlite")
    assert store.get(_key()) is None
    assert store.usage().entries == 0
    assert _put(store, _key(), b"x") is UNAVAILABLE
    assert store.clear() is True
    assert _put(store, _key(), b"x") is STORED


def test_a_hit_and_a_miss_leave_the_workspace_as_it_was(
    store: SqliteDerivedResultStore, root: Path
) -> None:
    before = _snapshot(root)
    assert store.get(_key()) is None
    assert store.usage().entries == 0
    assert _snapshot(root) == before

    _put(store, _key(), b"answer")
    before = _snapshot(root)
    assert store.get(_key()) == b"answer"
    assert store.get(_key("other")) is None
    assert _snapshot(root) == before


def test_a_store_another_process_holds_is_a_miss_and_refuses_a_publish(
    store: SqliteDerivedResultStore, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_READ_TIMEOUT", 0.01)
    monkeypatch.setattr(module, "_WRITE_TIMEOUT", 0.01)
    _put(store, _key(), b"answer")
    with closing(sqlite3.connect(_file(root), isolation_level=None)) as holder:
        holder.execute("BEGIN EXCLUSIVE")
        before = _snapshot(root)
        assert store.get(_key()) is None
        assert _snapshot(root) == before
        assert _put(store, _key(), b"new") is UNAVAILABLE
        assert _snapshot(root) == before
    assert store.get(_key()) == b"answer"


# --- crashes ------------------------------------------------------------------

_KILLED = """
import os, signal, sqlite3, sys
from pathlib import Path
from visionset.kernel.adapters import SqliteDerivedResultStore, sqlite_derived_result_store
from visionset.kernel.domain import DerivedResultKey

class Dies(sqlite3.Connection):
    def execute(self, sql, *args):
        if sql == "COMMIT":
            os.kill(os.getpid(), signal.SIGKILL)
        return super().execute(sql, *args)

connect = sqlite3.connect
sqlite_derived_result_store.sqlite3.connect = lambda *a, **k: connect(*a, factory=Dies, **k)
store = SqliteDerivedResultStore(Path(sys.argv[1]))
key = DerivedResultKey.model_validate_json(sys.argv[2])
store.publish(key, b"n" * 8_000_000, still_current=lambda: True)
"""


@pytest.mark.parametrize("earlier", [True, False], ids=["replacing", "creating"])
def test_a_publish_killed_before_it_commits_costs_nothing_but_itself(
    store: SqliteDerivedResultStore, root: Path, earlier: bool
) -> None:
    if earlier:
        _put(store, _key(), b"old")
    key = _key()
    document = key.model_dump_json()
    ended = subprocess.run([sys.executable, "-c", _KILLED, str(root / "derived"), document])
    assert ended.returncode == -signal.SIGKILL
    journal = _file(root).with_name("results.sqlite-journal")
    assert journal.stat().st_size > 0
    assert _file(root).stat().st_size > 1_000_000

    before = _snapshot(root)
    assert store.get(key) is None
    store.usage()
    assert _snapshot(root) == before

    assert _put(store, _key("later"), b"later") is STORED
    assert store.get(key) == (b"old" if earlier else None)
    assert store.get(_key("later")) == b"later"
    assert not journal.exists()


# --- concurrency --------------------------------------------------------------


def _payload(name: str, turn: int) -> bytes:
    return f"{name}:{turn}:".encode() + name.encode() * (20_000 + turn)


def _churn(directory: str, seed: int, turns: int, vandal: bool) -> list[str]:
    """Publish and read over shared keys; every hit must be a payload published under its key."""
    store = SqliteDerivedResultStore(Path(directory), max_bytes=1 << 20)
    wrong = []
    for turn in range(turns):
        name = f"k{(seed + turn) % 5}"
        _put(store, _key(name), _payload(name, turn))
        for wanted in (f"k{(seed * 3 + turn) % 5}", name):
            found = store.get(_key(wanted))
            if found is not None:
                asked, number, _ = found.split(b":", 2)
                if asked.decode() != wanted or found != _payload(wanted, int(number)):
                    wrong.append(wanted)
        if vandal and turn % 7 == 3:
            Path(directory, "results.sqlite").write_bytes(b"garbage" * 2000)
    return wrong


def _churn_and_report(queue: Any, *args: Any) -> None:
    try:
        queue.put(_churn(*args))
    except BaseException as exc:
        queue.put([repr(exc)])


@pytest.mark.parametrize("vandal", [False, True], ids=["sound", "damaged under them"])
def test_threads_and_processes_never_read_a_wrong_answer(
    store: SqliteDerivedResultStore, root: Path, vandal: bool
) -> None:
    directory = str(root / "derived")
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    processes = [
        context.Process(
            target=_churn_and_report, args=(queue, directory, seed, 40, vandal and seed == 0)
        )
        for seed in range(2)
    ]
    for process in processes:
        process.start()
    found: list[list[str]] = []
    threads = [
        threading.Thread(target=lambda seed=seed: found.append(_churn(directory, seed, 40, False)))
        for seed in range(2, 5)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    found += [queue.get(timeout=60) for _ in processes]
    for process in processes:
        process.join()

    assert found == [[]] * 5
    assert _put(store, _key(), b"after") is STORED
    assert store.get(_key()) == b"after"


def test_threads_that_create_the_store_at_once_all_publish(root: Path) -> None:
    start = threading.Barrier(6)
    outcomes: list[PublishOutcome] = []

    def create(number: int) -> None:
        store = SqliteDerivedResultStore(root / "derived")
        start.wait()
        outcomes.append(_put(store, _key(f"k{number}"), b"x" * number))

    threads = [threading.Thread(target=create, args=(number,)) for number in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert outcomes == [STORED] * 6
    store = SqliteDerivedResultStore(root / "derived")
    assert [store.get(_key(f"k{number}")) for number in range(6)] == [b"x" * n for n in range(6)]


# --- the budget ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "count"), [(10, 1500), (150_000, 12)], ids=["many small", "several large"]
)
def test_the_file_stays_within_its_budget_and_the_oldest_go_first(
    root: Path, size: int, count: int
) -> None:
    budget = 600_000
    store = SqliteDerivedResultStore(root / "derived", max_bytes=budget)
    for number in range(count):
        assert _put(store, _key(f"k{number}"), b"x" * size) is STORED
        assert _file(root).stat().st_size <= budget
    kept = [store.get(_key(f"k{number}")) is not None for number in range(count)]
    survivors = sum(kept)
    assert 0 < survivors < count
    assert kept == [False] * (count - survivors) + [True] * survivors
    usage = store.usage()
    assert (usage.entries, usage.bytes) == (survivors, _file(root).stat().st_size)
    assert usage.bytes > budget // 2


def test_a_read_does_not_save_an_entry_but_publishing_it_again_does(root: Path) -> None:
    store = SqliteDerivedResultStore(root / "derived", max_bytes=600_000)
    for name in ("a", "b", "c"):
        _put(store, _key(name), b"x" * 150_000)
    store.get(_key("b"))
    _put(store, _key("a"), b"x" * 150_000)
    _put(store, _key("d"), b"x" * 150_000)
    held = {name for name in "abcd" if store.get(_key(name))}
    assert held == {"a", "c", "d"}


def test_a_lower_budget_shrinks_the_file_at_the_next_publish(root: Path) -> None:
    wide = SqliteDerivedResultStore(root / "derived")
    for number in range(10):
        _put(wide, _key(f"k{number}"), b"x" * 100_000)
    assert _file(root).stat().st_size > 1_000_000
    narrow = SqliteDerivedResultStore(root / "derived", max_bytes=300_000)
    assert _put(narrow, _key("new"), b"new") is STORED
    assert _file(root).stat().st_size <= 300_000
    assert narrow.get(_key("k9")) is not None


def test_a_file_that_outgrew_its_budget_is_replaced_rather_than_kept(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Damaged page counts can hide what the file holds, so its size on disk has the last word."""
    store = SqliteDerivedResultStore(root / "derived", max_bytes=600_000)
    for number in range(4):
        _put(store, _key(f"k{number}"), b"x" * 130_000)
    monkeypatch.setattr(module, "_used_pages", lambda connection: 0)
    assert _put(store, _key(), b"x" * 250_000) is STORED
    assert _file(root).stat().st_size <= 600_000
    assert store.get(_key()) == b"x" * 250_000


def test_the_largest_answer_the_budget_allows_replaces_everything(root: Path) -> None:
    store = SqliteDerivedResultStore(root / "derived", max_bytes=100 * 4096)
    # 21 pages are the empty file and the splits; the rest hold the key and the payload.
    largest = (100 - 21) * 4092 - len(_key().canonical_json)
    for number in range(200):
        _put(store, _key(f"k{number}"), b"x" * 3000)
    before = _file(root).stat().st_ino
    assert _put(store, _key(), b"x" * largest) is STORED
    assert _file(root).stat().st_ino == before
    assert _put(store, _key(), b"x" * (largest + 1)) is PublishOutcome.TOO_LARGE


def test_an_answer_over_a_limit_is_refused_before_the_evidence_is_read_again(root: Path) -> None:
    def unread() -> bool:
        raise AssertionError("the evidence was read for an answer that cannot be kept")

    by_entry = SqliteDerivedResultStore(root / "derived", max_entry_bytes=10)
    by_budget = SqliteDerivedResultStore(root / "derived", max_bytes=200_000)
    for store, size in ((by_entry, 11), (by_budget, 200_000)):
        too_large = store.publish(_key(), b"x" * size, still_current=unread)
        assert too_large is PublishOutcome.TOO_LARGE
    assert list(root.iterdir()) == []
    assert _put(by_entry, _key(), b"x" * 10) is STORED


# --- refusals of the file system ----------------------------------------------


@pytest.fixture
def small_files_only() -> Iterator[None]:
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (100_000, hard))
    yield
    resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


def test_a_write_the_system_refuses_midway_keeps_the_earlier_answer(
    store: SqliteDerivedResultStore, small_files_only: None
) -> None:
    _put(store, _key(), b"old")
    assert _put(store, _key(), b"n" * 5_000_000) is UNAVAILABLE
    assert store.get(_key()) == b"old"


def test_a_full_database_keeps_the_earlier_answer(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite's own page limit answers SQLITE_FULL, the code a full disk gives."""
    store = SqliteDerivedResultStore(root / "derived")
    _put(store, _key(), b"old")
    connect = store._connect

    def limited(mode: str, timeout: float) -> sqlite3.Connection:
        connection = connect(mode, timeout)
        if mode == "rwc":
            connection.execute("PRAGMA max_page_count = 50")
        return connection

    monkeypatch.setattr(store, "_connect", limited)
    assert _put(store, _key(), b"n" * 400_000) is UNAVAILABLE
    assert store.get(_key()) == b"old"


@pytest.mark.skipif(os.geteuid() == 0, reason="root is refused nothing")
@pytest.mark.parametrize("published", [True, False], ids=["existing", "fresh"])
def test_a_workspace_that_cannot_be_written_is_unavailable(
    store: SqliteDerivedResultStore, root: Path, published: bool
) -> None:
    if published:
        _put(store, _key(), b"old")
    locked = [_file(root), root / "derived"] if published else [root]
    modes = [path.stat().st_mode for path in locked]
    for path in locked:
        path.chmod(0o500 if path.is_dir() else 0o400)
    try:
        assert _put(store, _key(), b"new") is UNAVAILABLE
        assert store.get(_key()) == (b"old" if published else None)
        assert store.clear() is not published
    finally:
        for path, mode in zip(locked, modes, strict=True):
            path.chmod(mode)


def test_a_removed_workspace_is_not_brought_back(
    store: SqliteDerivedResultStore, root: Path
) -> None:
    _put(store, _key(), b"answer")

    def removed_meanwhile() -> bool:
        shutil.rmtree(root)
        return True

    assert store.publish(_key(), b"new", still_current=removed_meanwhile) is UNAVAILABLE
    assert not root.exists()
    assert store.get(_key()) is None
    assert store.clear() is True
    assert not root.exists()


# --- clearing and paths -------------------------------------------------------


def test_clearing_needs_neither_the_lock_nor_free_space(
    store: SqliteDerivedResultStore, root: Path
) -> None:
    _put(store, _key(), b"answer")
    with closing(sqlite3.connect(_file(root), isolation_level=None)) as holder:
        holder.execute("BEGIN IMMEDIATE")
        holder.execute("DELETE FROM results")
        assert store.clear() is True
        assert list((root / "derived").iterdir()) == []
        assert _put(store, _key("new"), b"new") is STORED
    assert store.get(_key("new")) == b"new"
    assert store.get(_key()) is None


@pytest.mark.parametrize(
    "damage", [None, _garbage, _other_format], ids=["sound", "garbage", "other format"]
)
def test_clearing_empties_a_sound_or_damaged_store(
    store: SqliteDerivedResultStore, root: Path, damage: Callable[[Path], None] | None
) -> None:
    assert store.clear() is True
    assert list(root.iterdir()) == []

    _put(store, _key(), b"x" * 500_000)
    if damage is not None:
        damage(_file(root))
    assert store.clear() is True
    assert store.get(_key()) is None
    assert (store.usage().entries, store.usage().bytes) == (0, 0)
    assert _put(store, _key(), b"again") is STORED
    assert store.get(_key()) == b"again"


@pytest.mark.parametrize("name", ["a space", "ha#sh", "que?mode=rw", "per%20cent%"])
def test_a_path_with_url_punctuation_is_the_path_used(tmp_path: Path, name: str) -> None:
    root = tmp_path / name
    root.mkdir()
    store = SqliteDerivedResultStore(root / "derived")
    assert _put(store, _key(), b"answer") is STORED
    assert store.get(_key()) == b"answer"
    assert _file(root).is_file()
    assert [entry.name for entry in tmp_path.iterdir()] == [name]


# --- in a workspace -----------------------------------------------------------


def _derived_key(workspace: WorkspaceService, project: UUID, result: AnalyticsResult) -> Any:
    assert result.provenance is not None
    return DerivedResultKey(
        workspace_id=workspace.workspace_id,
        project_id=project,
        subject_kind=str(result.scope.kind),
        subject_id=str(result.scope.id),
        revisions=(("evidence", result.scope.evidence_revision),),
        params_hash=result.provenance.params_hash,
        algorithm=result.provenance.algorithm,
        algorithm_version=result.provenance.version,
    )


def test_an_edited_dataset_is_not_answered_from_before_the_edit(tmp_path: Path) -> None:
    fixture = Fixture(tmp_path, images=2)
    job = fixture.working()
    fixture.annotations.add(job.id, [_valid(one, "sign") for one in fixture.assets])
    fixture.close_out(job)
    workspace, project = fixture.workspace, fixture.project.id
    analytics = AnalyticsService(workspace)
    query = AnalyticsQuery(
        scope=AnalyticsScopeRef(kind=AnalyticsScopeKind.DATASET, id=fixture.dataset_id),
        metric=AnalyticsMetric.CLASS_COUNTS,
    )
    assert not (fixture.root / "derived").exists()

    first = analytics.query(query)
    key = _derived_key(workspace, project, first)

    def still_current() -> bool:
        return bool(_derived_key(workspace, project, analytics.query(query)) == key)

    payload = first.model_dump_json().encode()
    store = workspace.derived_results
    assert store.publish(key, payload, still_current=still_current) is STORED
    unchanged = _derived_key(workspace, project, analytics.query(query))
    assert store.get(unchanged) == payload

    with workspace.unit_of_work() as uow:
        label = uow.annotations.list(fixture.assets[0])[0]
        uow.annotations.delete(label.id)
    edited = analytics.query(query)
    assert store.get(_derived_key(workspace, project, edited)) is None
    assert store.publish(key, payload, still_current=still_current) is PublishOutcome.SUPERSEDED
    fixture.close()


def test_opening_a_workspace_makes_no_store_and_a_backup_leaves_it_out(tmp_path: Path) -> None:
    root = tmp_path / "ws"
    with WorkspaceService.init(root) as workspace:
        assert not (root / "derived").exists()
        key = _key(workspace_id=workspace.workspace_id)
        assert workspace.derived_results.publish(key, b"x", still_current=_current) is STORED
    with WorkspaceService.open(root) as workspace:
        assert workspace.derived_results.get(key) == b"x"

    backups = WorkspaceService.backups()
    backups.backup(root, tmp_path / "backup")
    _garbage(_file(root))
    assert backups.verify(root).ok
    backups.restore(tmp_path / "backup", tmp_path / "restored")
    assert not (tmp_path / "backup" / "derived").exists()
    with WorkspaceService.open(tmp_path / "restored") as restored:
        assert not (tmp_path / "restored" / "derived").exists()
        assert restored.derived_results.get(key) is None
