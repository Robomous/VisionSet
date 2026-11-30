import errno
import hashlib
import io
import os
import time
from pathlib import Path

import pytest

from visionset.kernel import WorkspaceDiskFull, WorkspaceNotWritable
from visionset.kernel.adapters import FilesystemBlobStore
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


class _Failing(io.BytesIO):
    def __init__(self, error: OSError) -> None:
        super().__init__()
        self._error = error

    def read(self, size: int | None = -1) -> bytes:
        raise self._error


def test_a_full_disk_while_storing_is_a_disk_full_error_and_leaves_nothing(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)

    with pytest.raises(WorkspaceDiskFull, match="Free up space") as caught:
        store.put(_Failing(OSError(errno.ENOSPC, "No space left on device")))

    assert str(tmp_path) not in str(caught.value)
    assert list(root.iterdir()) == []


@pytest.mark.parametrize("code", [errno.EACCES, errno.EPERM, errno.EROFS])
def test_a_refused_write_while_storing_is_a_not_writable_error(tmp_path: Path, code: int) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")

    with pytest.raises(WorkspaceNotWritable, match="blob store"):
        store.put(_Failing(OSError(code, "refused")))


def test_another_os_error_while_storing_propagates_unchanged(tmp_path: Path) -> None:
    store = FilesystemBlobStore(tmp_path / "blobs")

    with pytest.raises(OSError, match="I/O") as caught:
        store.put(_Failing(OSError(errno.EIO, "I/O error")))

    assert not isinstance(caught.value, WorkspaceDiskFull)


def _age(path: Path, seconds: float) -> None:
    moment = time.time() - seconds
    os.utime(path, (moment, moment))


def test_the_sweep_removes_only_stale_temp_files_in_the_blob_root(tmp_path: Path) -> None:
    root = tmp_path / "blobs"
    store = FilesystemBlobStore(root)
    kept = store.put(io.BytesIO(b"final object"))
    final = root / kept[:2] / kept[2:4] / kept
    _age(final, 5 * 86400)
    stale = root / f"{TEMP_PREFIX}abcd1234"
    legacy = root / "tmpabcd1234"
    fresh = root / f"{TEMP_PREFIX}wxyz9876"
    stranger = root / "notes.txt"
    for path in (stale, legacy, fresh, stranger):
        path.write_bytes(b"x")
    for path in (stale, legacy, stranger):
        _age(path, 5 * 86400)

    removed = store.sweep_stale_temporaries(86400)

    assert removed == 2
    assert not stale.exists()
    assert not legacy.exists()
    assert fresh.exists()
    assert stranger.exists()
    assert final.is_file()
