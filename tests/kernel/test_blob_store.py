import errno
import hashlib
import io
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import pytest

from visionset.kernel import WorkspaceDiskFull, WorkspaceNotWritable
from visionset.kernel.adapters import FilesystemBlobStore
from visionset.kernel.adapters import filesystem_blob_store as blob_store_module
from visionset.kernel.adapters.filesystem_blob_store import TEMP_PREFIX


def test_put_get_exists_roundtrip(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    payload = b"visionset" * 1000
    expected = hashlib.sha256(payload).hexdigest()

    content_hash = store.put(io.BytesIO(payload))
    assert content_hash == expected
    assert store.exists(content_hash)
    with store.get(content_hash) as fh:
        assert fh.read() == payload


def test_paths_are_sharded_by_hash_prefix(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    h = store.put(io.BytesIO(b"shard me"))
    assert (root / h[:2] / h[2:4] / h).is_file()


def test_put_is_idempotent_for_same_content(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    h1 = store.put(io.BytesIO(b"same bytes"))
    h2 = store.put(io.BytesIO(b"same bytes"))
    assert h1 == h2


def test_get_missing_blob_raises(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    with pytest.raises(FileNotFoundError):
        store.get("0" * 64)


class _TornStream(io.RawIOBase):
    """A stream that yields one chunk and then fails, like a torn upload."""

    def __init__(self) -> None:
        self._reads = 0

    def read(self, size: int = -1) -> bytes:
        self._reads += 1
        if self._reads > 1:
            raise OSError("torn stream")
        return b"first chunk"


def test_a_failed_read_leaves_no_temp_file_in_the_blob_root(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    with pytest.raises(OSError, match="torn stream"):
        store.put(_TornStream())
    assert list(root.iterdir()) == []


def test_a_failed_rename_leaves_no_temp_file_in_the_blob_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)

    def refuse(self: Path, target: object) -> Path:
        raise OSError("no space left on device")

    monkeypatch.setattr(Path, "replace", refuse)
    with pytest.raises(OSError, match="no space"):
        store.put(io.BytesIO(b"doomed"))
    assert not [p for p in root.rglob("*") if p.is_file()]


class _Source(io.BytesIO):
    def __init__(self, error: OSError) -> None:
        super().__init__()
        self._error = error

    def read(self, size: int | None = -1) -> bytes:
        raise self._error


def _failing_temp_file(monkeypatch: pytest.MonkeyPatch, error: OSError, *, at: str) -> None:
    real = tempfile.NamedTemporaryFile

    def factory(*args: Any, **kwargs: Any) -> Any:
        if at == "create":
            raise error
        handle = real(*args, **kwargs)

        def refuse(data: bytes) -> int:
            raise error

        handle.write = refuse  # type: ignore[method-assign]
        return handle

    monkeypatch.setattr(blob_store_module.tempfile, "NamedTemporaryFile", factory)


@pytest.mark.parametrize("at", ["create", "write"])
def test_a_full_disk_while_storing_is_a_disk_full_error_and_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    _failing_temp_file(monkeypatch, OSError(errno.ENOSPC, "No space left on device"), at=at)

    with pytest.raises(WorkspaceDiskFull, match="Free up space") as caught:
        store.put(io.BytesIO(b"payload"))

    assert str(tmp_path) not in str(caught.value)
    assert list(root.iterdir()) == []


def test_a_refused_write_while_storing_is_a_not_writable_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    for code in (
        errno.EACCES,
        errno.EPERM,
        errno.EROFS,
    ):
        _failing_temp_file(monkeypatch, OSError(code, "refused"), at="create")

        with pytest.raises(WorkspaceNotWritable, match="blob store"):
            store.put(io.BytesIO(b"payload"))
            pytest.fail(f"{code!r} was accepted")


def test_an_error_reading_the_callers_content_propagates_untranslated(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    for code in (
        errno.ENOSPC,
        errno.EACCES,
        errno.EPERM,
    ):
        with pytest.raises(OSError, match="source") as caught:
            store.put(_Source(OSError(code, "source unreadable")))
            pytest.fail(f"{code!r} was accepted")

        assert caught.value.errno == code, code
        assert not isinstance(caught.value, WorkspaceDiskFull | WorkspaceNotWritable), code
        assert list(root.iterdir()) == [], code


def test_another_os_error_while_storing_propagates_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    _failing_temp_file(monkeypatch, OSError(errno.EIO, "I/O error"), at="write")

    with pytest.raises(OSError, match="I/O") as caught:
        store.put(io.BytesIO(b"payload"))

    assert type(caught.value) is OSError


LATER = time.time() + 5 * 86400
"""The sweep's clock. A file's change time cannot be set backwards, so instead of aging
entries the sweep is run at a time well after they were made, and an entry meant to be
fresh is given a modification time at that moment."""


def _touch_at(path: Path, moment: float) -> None:
    os.utime(path, (moment, moment))


def test_the_sweep_removes_only_stale_temp_files_in_the_blob_root(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    kept = store.put(io.BytesIO(b"final object"))
    final = root / kept[:2] / kept[2:4] / kept
    stale = root / f"{TEMP_PREFIX}abcd1234"
    legacy = root / "tmpabcd1234"
    fresh = root / f"{TEMP_PREFIX}wxyz9876"
    stranger = root / "notes.txt"
    for path in (stale, legacy, fresh, stranger):
        path.write_bytes(b"x")
    _touch_at(fresh, LATER)

    removed = store.sweep_stale_temporaries(86400, now=LATER)

    assert removed == 2
    assert not stale.exists()
    assert not legacy.exists()
    assert fresh.exists()
    assert stranger.exists()
    assert final.is_file()


def test_a_temp_file_that_cannot_be_removed_does_not_stop_the_sweep(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    first = root / f"{TEMP_PREFIX}aaaaaaaa"
    second = root / f"{TEMP_PREFIX}bbbbbbbb"
    for path in (first, second):
        path.write_bytes(b"x")
    real_unlink = Path.unlink

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self == first:
            raise PermissionError(errno.EACCES, "denied")
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)

    assert store.sweep_stale_temporaries(86400, now=LATER) == 1
    assert first.exists()
    assert not second.exists()


def test_a_missing_blob_root_sweeps_nothing(tmp_path: Path) -> None:
    assert blob_store_module.sweep_stale_temporaries(tmp_path / "absent", 86400) == 0


def test_size_is_the_stored_byte_count_and_a_missing_blob_raises(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")
    content_hash = store.put(io.BytesIO(b"x" * 1234))

    assert store.size(content_hash) == 1234
    with pytest.raises(FileNotFoundError):
        store.size("0" * 64)
