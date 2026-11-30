"""Default BlobStore adapter: content-addressed files under a workspace directory."""

from __future__ import annotations

import hashlib
import re
import tempfile
import time
from pathlib import Path
from typing import BinaryIO, Final

from visionset.kernel.adapters.storage_faults import storage_faults

_CHUNK = 1024 * 1024

TEMP_PREFIX: Final = ".put-"
"""What a blob's temp file is called while it is being written."""

_TEMP_NAME: Final = re.compile(r"^(?:\.put-|tmp)[a-z0-9_]{8}$")
"""``TEMP_PREFIX`` plus ``tempfile``'s eight characters, or the bare ``tmp`` form earlier
builds left. Final blobs live two directories down, so nothing else in the root matches."""


class FilesystemBlobStore:
    """Stores blobs as ``<root>/<hash[:2]>/<hash[2:4]>/<hash>`` (path-sharded).

    Blobs are immutable: `put` of existing content is a no-op that returns the
    same hash. Writes go through a temp file + atomic rename, so a crashed
    `put` never leaves a partial blob at its final path. A failed `put` also
    removes its own temp file, so nothing lingers in the blob root.
    """

    def __init__(self, root: Path) -> None:
        self._root = root
        self._root.mkdir(parents=True, exist_ok=True)

    def _path_for(self, content_hash: str) -> Path:
        return self._root / content_hash[:2] / content_hash[2:4] / content_hash

    def put(self, content: BinaryIO) -> str:
        with storage_faults("storing an asset", "blob store"):
            return self._put(content)

    def _put(self, content: BinaryIO) -> str:
        digest = hashlib.sha256()
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self._root, prefix=TEMP_PREFIX, delete=False
            ) as tmp:
                tmp_path = Path(tmp.name)
                while chunk := content.read(_CHUNK):
                    digest.update(chunk)
                    tmp.write(chunk)
            content_hash = digest.hexdigest()
            final = self._path_for(content_hash)
            if not final.exists():
                final.parent.mkdir(parents=True, exist_ok=True)
                tmp_path.replace(final)
            return content_hash
        finally:
            # The temp name is unique to this call, so after a successful
            # rename this is a no-op and can never touch a concurrent put.
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)

    def get(self, content_hash: str) -> BinaryIO:
        path = self._path_for(content_hash)
        if not path.is_file():
            raise FileNotFoundError(f"no blob with hash {content_hash!r}")
        return path.open("rb")

    def exists(self, content_hash: str) -> bool:
        return self._path_for(content_hash).is_file()

    def sweep_stale_temporaries(self, older_than_s: float, *, now: float | None = None) -> int:
        """Remove temp files a killed ``put`` left in the root; return how many.

        Only plain files in the root whose name is exactly a temp name and whose
        last write is older than ``older_than_s``: a live ``put`` keeps writing to
        its file, so its modification time is recent.
        """
        cutoff = (time.time() if now is None else now) - older_than_s
        removed = 0
        for entry in self._root.iterdir():
            if not _TEMP_NAME.match(entry.name) or entry.is_symlink() or not entry.is_file():
                continue
            try:
                if entry.stat().st_mtime < cutoff:
                    entry.unlink()
                    removed += 1
            except FileNotFoundError:
                continue
        return removed
