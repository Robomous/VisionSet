"""Workspaces written by published VisionSet betas, rebuilt from text.

Each fixture under ``tests/fixtures/workspaces/`` is the SQL dump of a workspace the
tagged release's own code created, plus an expectations file. No blob is committed:
the images were drawn by :func:`png`, which is pure standard library, so the test
draws them again and checks they still hash to what the old build stored. The README
beside the fixtures says how they were made.

Stdlib only, on purpose: the generator imports :func:`png` while running a tagged
release's ``src`` and must not pull this checkout's ``visionset`` in beside it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "workspaces"
SPLIT_FIXTURES = FIXTURES / "split"

IMAGE_SIZE = (16, 12)


def png(seed: int, size: tuple[int, int] = IMAGE_SIZE) -> bytes:
    """An RGB PNG whose bytes depend only on ``seed`` and ``size``.

    Compression level 0 writes stored deflate blocks, so the bytes do not depend on
    which zlib build is installed.
    """
    width, height = size
    rows = b"".join(
        b"\x00"
        + bytes(
            channel
            for x in range(width)
            for channel in ((x * 16 + seed * 37) % 256, (y * 20 + seed * 71) % 256, seed % 256)
        )
        for y in range(height)
    )

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows, 0))
        + chunk(b"IEND", b"")
    )


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class ReleasedWorkspace:
    """One fixture: which beta wrote it, and what it has to read back as."""

    tag: str
    expected: dict[str, Any]
    folder: Path = FIXTURES

    @property
    def format_version(self) -> int:
        return int(self.expected["format_version"])

    @property
    def dump(self) -> Path:
        return self.folder / f"{self.tag}.sql"

    def blobs(self) -> dict[str, bytes]:
        """Every blob the workspace stored, keyed by digest, drawn again."""
        drawn = {sha256(png(seed)): png(seed) for seed in self.expected["image_seeds"]}
        texts = {
            digest: text.encode("utf-8") for digest, text in self.expected["text_blobs"].items()
        }
        return drawn | texts

    def materialize(self, root: Path, *, wal: bool = False) -> Path:
        """Write the workspace into ``root``, which must not exist yet.

        ``wal`` leaves the rows in an uncheckpointed ``visionset.db-wal`` beside a
        WAL-mode database, as a workspace killed while open would be.
        """
        root.mkdir(parents=True)
        build = root.parent / f".{root.name}-build" if wal else root
        build.mkdir(exist_ok=True)
        connection = sqlite3.connect(build / "visionset.db")
        try:
            if wal:
                connection.execute("PRAGMA journal_mode = WAL")
                connection.execute("PRAGMA wal_autocheckpoint = 0")
            connection.executescript(self.dump.read_text(encoding="utf-8"))
            if wal:
                for name in ("visionset.db", "visionset.db-wal"):
                    shutil.copyfile(build / name, root / name)
        finally:
            connection.close()
            if wal:
                shutil.rmtree(build)
        for digest, content in self.blobs().items():
            path = root / "blobs" / digest[:2] / digest[2:4] / digest
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return root


DRIFTED_INDEX = "uq_source_project_kind_path_fps_ranges_scale"


def drift(root: Path) -> Path:
    """Leave a workspace as an unreleased build did: one empty column, and an index over it."""
    connection = sqlite3.connect(root / "visionset.db")
    try:
        connection.executescript(
            f"""
            ALTER TABLE source ADD COLUMN image_scales JSON;
            DROP INDEX {DRIFTED_INDEX};
            CREATE UNIQUE INDEX {DRIFTED_INDEX} ON source (
                project_id, kind, path,
                coalesce(json_extract(video, '$.extraction_fps'), 0),
                coalesce(json_extract(video, '$.ranges'), ''),
                coalesce(json_extract(video, '$.scale_percent'), 0),
                coalesce(image_scales, '')
            );
            """
        )
    finally:
        connection.close()
    return root


def _written_in(folder: Path) -> list[ReleasedWorkspace]:
    return [
        ReleasedWorkspace(
            path.name.removesuffix(".json"), json.loads(path.read_text("utf-8")), folder
        )
        for path in sorted(folder.glob("*.json"))
    ]


def released_workspaces() -> list[ReleasedWorkspace]:
    return _written_in(FIXTURES)


def split_workspaces() -> list[ReleasedWorkspace]:
    """The larger workspaces whose releases are split; ``releases`` records each asset's fold."""
    return _written_in(SPLIT_FIXTURES)
