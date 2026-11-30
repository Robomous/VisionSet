# usage: from visionset.kernel.ports import DatabaseArchive
"""The metadata store's file, as a backup reads and copies it."""

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class DatabaseArchive(Protocol):
    """What a backup needs from the metadata store's file, without opening a workspace.

    Every read leaves the file as it found it: nothing is migrated, stamped or
    switched to another journal mode.
    """

    @property
    def latest_format_version(self) -> int:
        """The generation this build writes, which an older file is migrated to."""
        ...

    def format_version(self, db_path: Path) -> int | None:
        """The generation stamped in the file, or ``None`` when it carries none."""
        ...

    def snapshot(self, db_path: Path, target: Path) -> None:
        """Write a consistent copy of a possibly live database to a new file ``target``.

        The copy is self-contained: no write-ahead log or shared-memory file
        beside it.
        """
        ...

    def integrity(self, db_path: Path) -> str:
        """``"ok"``, or what the database's own integrity check found wrong."""
        ...

    def referenced_blobs(self, db_path: Path) -> frozenset[str]:
        """Every blob digest a row of the database names."""
        ...
