"""An export is published whole or not at all, and concurrent exports do not clobber.

The handler is driven directly against the workspace a client built, so a failure can be
injected between the exporter and the swap.
"""

from __future__ import annotations

import errno
import os
import threading
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tests.server._api import api_client
from tests.server._exports import WritingExporter, reset_exporters, with_exporters
from tests.server._flow import promoted_dataset
from tests.server._jobs import InlineDispatcher

from visionset.jobs import export as export_job
from visionset.kernel import WorkspaceDiskFull, WorkspaceNotWritable


class _Reporter:
    def report(self, *, processed: int, total: int | None = None, failures: Any = ()) -> None:
        pass

    def is_cancelled(self) -> bool:
        return False


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    with api_client(tmp_path / "ws", dispatcher=InlineDispatcher()) as made:
        yield made
    reset_exporters()


@pytest.fixture()
def release(client: TestClient, tmp_path: Path) -> str:
    dataset = promoted_dataset(client, InlineDispatcher(), tmp_path)
    return str(client.post(f"/datasets/{dataset}/releases", json={"tag": "v1"}).json()["id"])


def _run(root: Path, release: str) -> dict[str, Any]:
    payload = export_job.payload_for(UUID(release), "writing", target=None, allow_lossy=False)
    return export_job.run(root, payload, _Reporter())  # type: ignore[return-value]


def _paths(root: Path, release: str) -> tuple[Path, Path]:
    return (
        root / "exports" / release / "writing",
        export_job.archive_path(root, UUID(release), "writing"),
    )


def _tree(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in directory.rglob("*")
        if path.is_file()
    }


def _zipped(archive: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(archive) as opened:
        return {name: opened.read(name) for name in opened.namelist() if not name.endswith("/")}


def _leftovers(root: Path, release: str) -> list[str]:
    return sorted(
        path.name
        for path in (root / "exports" / release).iterdir()
        if path.name.startswith(export_job.TEMP_PREFIX)
    )


class _Tagged(WritingExporter):
    """Writes a token that differs per run, so previous and new output can be told apart."""

    def __init__(self, token: str) -> None:
        self.token = token

    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any) -> None:
        super().export(release, manifest, dest, content=content)
        (dest / "run.txt").write_text(self.token)


class _Exploding(WritingExporter):
    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any) -> None:
        (dest / "partial.txt").write_text("half")
        raise RuntimeError("the exporter died")


class _Watching(WritingExporter):
    def __init__(self) -> None:
        self.seen: list[tuple[bool, bool]] = []

    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any) -> None:
        root = dest.parent.parent.parent
        final, archive = _paths(root, dest.parent.name)
        self.seen.append((final.exists(), archive.exists()))
        super().export(release, manifest, dest, content=content)


class _Meeting(WritingExporter):
    """Holds each exporter at the same point so both runs are mid-write together."""

    def __init__(self, tag: str) -> None:
        self.barrier = threading.Barrier(2, timeout=30)
        self.tag = tag

    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any) -> None:
        super().export(release, manifest, dest, content=content)
        self.barrier.wait()


def test_nothing_is_published_until_the_export_is_complete(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    watcher = _Watching()
    with_exporters(client.app, watcher)

    _run(tmp_path / "ws", release)

    assert watcher.seen == [(False, False)]
    final, archive = _paths(tmp_path / "ws", release)
    assert final.is_dir()
    assert _zipped(archive) == _tree(final)
    assert _leftovers(tmp_path / "ws", release) == []


def test_a_failed_exporter_leaves_the_previous_export_untouched(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, archive = _paths(root, release)
    before_tree, before_zip = _tree(final), archive.read_bytes()
    assert before_tree["run.txt"] == b"previous"

    with_exporters(client.app, _Exploding())
    with pytest.raises(RuntimeError, match="exporter died"):
        _run(root, release)

    assert _tree(final) == before_tree
    assert archive.read_bytes() == before_zip
    assert _leftovers(root, release) == []


@pytest.mark.parametrize("failing", ["make_archive", "replace"])
def test_a_failure_while_publishing_leaves_the_previous_export_untouched(
    client: TestClient,
    tmp_path: Path,
    release: str,
    monkeypatch: pytest.MonkeyPatch,
    failing: str,
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, archive = _paths(root, release)
    before_tree, before_zip = _tree(final), archive.read_bytes()
    with_exporters(client.app, _Tagged("new"))

    def boom(*args: Any, **kwargs: Any) -> None:
        raise OSError("disk full")

    target = export_job.shutil if failing == "make_archive" else export_job.os
    monkeypatch.setattr(target, failing, boom)
    with pytest.raises(OSError, match="disk full"):
        _run(root, release)
    monkeypatch.undo()

    assert _tree(final) == before_tree
    assert _tree(final)["run.txt"] == b"previous"
    assert archive.read_bytes() == before_zip
    assert _zipped(archive)["run.txt"] == b"previous"
    assert _leftovers(root, release) == []


def test_a_permission_error_moving_the_new_directory_in_restores_the_previous_export(
    client: TestClient, tmp_path: Path, release: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, archive = _paths(root, release)
    before_tree, before_zip = _tree(final), archive.read_bytes()
    with_exporters(client.app, _Tagged("new"))
    real = os.replace

    def refuse_the_move_in(src: Any, dst: Any) -> None:
        if Path(dst) == final and not str(src).endswith(".zip"):
            if Path(src).name.endswith(".old"):
                return real(src, dst)
            raise PermissionError(13, "denied")
        return real(src, dst)

    monkeypatch.setattr(export_job.os, "replace", refuse_the_move_in)
    with pytest.raises(WorkspaceNotWritable):
        _run(root, release)
    monkeypatch.undo()

    assert _tree(final) == before_tree
    assert archive.read_bytes() == before_zip
    assert _leftovers(root, release) == []


def test_a_rival_directory_appearing_between_the_two_renames_is_retried(
    client: TestClient, tmp_path: Path, release: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, archive = _paths(root, release)
    with_exporters(client.app, _Tagged("new"))
    real = os.replace
    raced: list[bool] = []

    def rival_arrives(src: Any, dst: Any) -> None:
        if Path(dst) == final and not raced and Path(src).name.startswith(export_job.TEMP_PREFIX):
            raced.append(True)
            final.mkdir()
            (final / "rival.txt").write_text("rival")
        return real(src, dst)

    monkeypatch.setattr(export_job.os, "replace", rival_arrives)
    _run(root, release)
    monkeypatch.undo()

    assert raced == [True]
    assert _tree(final)["run.txt"] == b"new"
    assert "rival.txt" not in _tree(final)
    assert _zipped(archive) == _tree(final)
    assert _leftovers(root, release) == []


def test_a_killed_export_leaves_nothing_at_the_published_paths_and_the_next_run_succeeds(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    dead = root / "exports" / release / f"{export_job.TEMP_PREFIX}writing-dead"
    dead.mkdir(parents=True)
    (dead / "partial.txt").write_text("half")
    final, archive = _paths(root, release)
    assert not final.exists()
    assert not archive.exists()

    with_exporters(client.app, WritingExporter())
    result = _run(root, release)

    assert "partial.txt" not in _tree(final)
    assert "partial.txt" not in _zipped(archive)
    assert result["archive"] == archive.relative_to(root).as_posix()
    assert _leftovers(root, release) == [dead.name]


def test_two_exports_of_one_release_and_format_both_leave_a_complete_export(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Meeting("both"))
    errors: list[BaseException] = []

    def work() -> None:
        try:
            _run(root, release)
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert errors == []
    final, archive = _paths(root, release)
    assert "manifest.json" in _tree(final)
    assert _zipped(archive) == _tree(final)
    assert _leftovers(root, release) == []


class _NoSpace(WritingExporter):
    def export(self, release: Any, manifest: Any, dest: Path, *, content: Any) -> None:
        (dest / "partial.txt").write_text("half")
        raise OSError(errno.ENOSPC, "No space left on device", str(dest / "partial.txt"))


def test_a_full_disk_while_exporting_is_a_disk_full_error_and_keeps_the_previous_export(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, archive = _paths(root, release)
    before_tree, before_zip = _tree(final), archive.read_bytes()

    with_exporters(client.app, _NoSpace())
    with pytest.raises(WorkspaceDiskFull, match="Free up space") as caught:
        _run(root, release)

    assert str(tmp_path) not in str(caught.value)
    assert _tree(final) == before_tree
    assert archive.read_bytes() == before_zip
    assert _leftovers(root, release) == []


@pytest.mark.parametrize("code", [errno.EACCES, errno.EPERM, errno.EROFS])
def test_a_refused_write_while_publishing_is_a_not_writable_error(
    client: TestClient,
    tmp_path: Path,
    release: str,
    monkeypatch: pytest.MonkeyPatch,
    code: int,
) -> None:
    with_exporters(client.app, _Tagged("new"))

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise PermissionError(code, "refused", str(tmp_path))

    monkeypatch.setattr(export_job.shutil, "make_archive", refuse)
    with pytest.raises(WorkspaceNotWritable, match="exports directory") as caught:
        _run(tmp_path / "ws", release)

    assert str(tmp_path) not in str(caught.value)
    assert _leftovers(tmp_path / "ws", release) == []


def test_a_job_that_runs_out_of_disk_settles_failed_with_a_readable_reason(
    client: TestClient, release: str
) -> None:
    with_exporters(client.app, _NoSpace())

    launched = client.post(f"/releases/{release}/export", params={"format": "writing"})
    settled = client.get(f"/background-jobs/{launched.json()['id']}").json()

    assert settled["state"] == "failed"
    assert settled["error_code"] == "WORKSPACE_DISK_FULL"
    assert "Free up space" in settled["error"]
    assert "Errno" not in settled["error"]


LATER = time.time() + 5 * 86400
"""The sweep's clock; see ``tests/kernel/test_blob_store.py``. A change time cannot be
set backwards, so entries are swept at a time well after they were made."""


def _touch_at(path: Path, moment: float) -> None:
    for inside in (*path.rglob("*"), path):
        os.utime(inside, (moment, moment), follow_symlinks=False)


def test_the_sweep_removes_only_stale_export_temporaries(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("kept"))
    _run(root, release)
    final, archive = _paths(root, release)
    release_dir = final.parent
    token = "a" * 32
    old_dir = release_dir / f"{export_job.TEMP_PREFIX}writing-{token}"
    old_dir.mkdir()
    (old_dir / "half.txt").write_text("x")
    old_zip = release_dir / f"{export_job.TEMP_PREFIX}writing-{token}.zip"
    old_zip.write_bytes(b"x")
    old_retired = release_dir / f"{export_job.TEMP_PREFIX}writing-{token}.old"
    old_retired.mkdir()
    fresh = release_dir / f"{export_job.TEMP_PREFIX}writing-{'b' * 32}"
    fresh.mkdir()
    busy = release_dir / f"{export_job.TEMP_PREFIX}writing-{'c' * 32}"
    (busy / "deep").mkdir(parents=True)
    (busy / "deep" / "now.txt").write_text("being written")
    lookalike = release_dir / ".tmp-notours"
    lookalike.mkdir()
    uploads = root / "uploads" / ".staging-old"
    uploads.mkdir(parents=True)
    _touch_at(fresh, LATER)
    os.utime(busy / "deep" / "now.txt", (LATER, LATER))

    removed = export_job.sweep_stale_temporaries(root, 86400, now=LATER)

    assert removed == 3
    assert not old_dir.exists()
    assert not old_zip.exists()
    assert not old_retired.exists()
    assert fresh.exists()
    assert busy.exists()
    assert lookalike.exists()
    assert uploads.exists()
    assert _tree(final)["run.txt"] == b"kept"
    assert _zipped(archive) == _tree(final)


def _killed_between_the_renames(
    client: TestClient, root: Path, release: str
) -> tuple[Path, Path, dict[str, bytes]]:
    """The state a kill leaves between the swap's two renames: the old export only as ``.old``."""
    with_exporters(client.app, _Tagged("previous"))
    _run(root, release)
    final, _ = _paths(root, release)
    before = _tree(final)
    for inside in (*final.rglob("*"), final):
        os.utime(inside, (1_000_000_000, 1_000_000_000))
    retired = final.with_name(f"{export_job.TEMP_PREFIX}writing-{'d' * 32}.old")
    final.rename(retired)
    return final, retired, before


def test_a_retired_export_directory_is_restored_not_swept(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    final, retired, before = _killed_between_the_renames(client, root, release)

    removed = export_job.sweep_stale_temporaries(root, 86400, now=LATER)

    assert removed == 0
    assert not retired.exists()
    assert _tree(final) == before


def test_a_retired_export_directory_is_not_restored_over_a_published_one(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    final, retired, _ = _killed_between_the_renames(client, root, release)
    final.mkdir()
    (final / "run.txt").write_text("newer")

    export_job.sweep_stale_temporaries(root, 86400, now=LATER)

    assert (final / "run.txt").read_text() == "newer"
    assert not retired.exists()


def test_a_renamed_directory_with_old_contents_is_fresh_to_the_sweep(
    client: TestClient, tmp_path: Path, release: str
) -> None:
    root = tmp_path / "ws"
    final, retired, _ = _killed_between_the_renames(client, root, release)
    final.mkdir()

    assert export_job.sweep_stale_temporaries(root, 86400) == 0
    assert retired.is_dir()


def test_one_entry_that_cannot_be_removed_does_not_stop_the_export_sweep(
    client: TestClient, tmp_path: Path, release: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ws"
    with_exporters(client.app, _Tagged("kept"))
    _run(root, release)
    release_dir = _paths(root, release)[0].parent
    stuck = release_dir / f"{export_job.TEMP_PREFIX}writing-{'e' * 32}"
    other = release_dir / f"{export_job.TEMP_PREFIX}writing-{'f' * 32}.zip"
    stuck.mkdir()
    other.write_bytes(b"x")
    real = export_job.shutil.rmtree

    def rmtree(path: Any, *args: Any, **kwargs: Any) -> None:
        if Path(path) == stuck:
            raise PermissionError(errno.EACCES, "denied")
        real(path, *args, **kwargs)

    monkeypatch.setattr(export_job.shutil, "rmtree", rmtree)

    assert export_job.sweep_stale_temporaries(root, 86400, now=LATER) == 1
    assert stuck.exists()
    assert not other.exists()
