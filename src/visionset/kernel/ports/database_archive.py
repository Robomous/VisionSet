# usage: from visionset.kernel.ports import DatabaseArchive
"""The metadata store's file, as a backup reads and copies it."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from visionset.kernel.domain import WorkspaceOutcome
from visionset.kernel.errors import VisionSetError


@dataclass(frozen=True)
class DatabaseRecovery:
    """What bringing a copy of a database to this build's format found and did.

    ``refusal`` is why an ordinary open refuses it, also when the recovery succeeded.
    """

    outcome: WorkspaceOutcome
    format_version: int | None
    refusal: VisionSetError | None = None
    differences: tuple[str, ...] = ()
    repairs: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    #: Every blob a ``RECOVERABLE`` database names.
    blobs: frozenset[str] = frozenset()


@runtime_checkable
class DatabaseArchive(Protocol):
    """What a backup needs from the metadata store's file, without opening a workspace.

    Nothing here migrates, stamps or re-journals the file, except ``recover``, which is
    only ever given a private copy. The inspecting reads
    (``format_version``, ``integrity``, ``referenced_blobs``, ``preview_blobs``) write
    nothing at all;
    ``snapshot`` and ``capture`` take SQLite's locks and may create the WAL sidecars.
    """

    @property
    def latest_format_version(self) -> int:
        """The generation this build writes, which an older file is migrated to."""
        ...

    def format_version(self, db_path: Path) -> int | None:
        """The generation stamped in the file, or ``None`` when it carries none."""
        ...

    def snapshot(
        self,
        db_path: Path,
        target: Path,
        *,
        where: str,
        outside: bool,
    ) -> None:
        """Write a consistent copy of a possibly live database to a new file ``target``.

        The copy is self-contained: no write-ahead log or shared-memory file
        beside it. ``where`` and ``outside`` name the target in a full-disk or
        permission error, as ``storage_faults`` does.
        """
        ...

    def capture(self, db_path: Path, target: Path, *, where: str, action: str) -> None:
        """:meth:`snapshot` for a database that must not change at all.

        A write-ahead log is not folded into the file, an interrupted transaction's
        rollback journal is replayed on the copy only, and a directory that cannot be
        written is no obstacle. At most ``-shm`` appears beside it.

        Raises:
            WorkspaceBusy: it is locked, or changed while its files were being copied.
            WorkspaceCorrupt: it cannot be read.
            WorkspaceDiskFull, WorkspaceNotWritable: ``target`` could not be written.
        """
        ...

    def recover(self, db_path: Path, *, named: Path) -> DatabaseRecovery:
        """Bring a private copy to this build's format, repairing it where that is allowed.

        First what opening it would do; only if that refuses a drifted legacy schema, the
        recovery. A ``REFUSED`` copy keeps the data and markers it had. ``named`` is the
        file the copy was taken from, which the messages name instead.
        """
        ...

    def integrity(self, db_path: Path, *, quick: bool = False) -> str:
        """``"ok"``, or what the database's own integrity check found wrong.

        ``quick`` runs SQLite's cheaper ``quick_check`` instead.
        """
        ...

    def referenced_blobs(self, db_path: Path) -> frozenset[str]:
        """Every blob digest a row of the database names."""
        ...

    def preview_blobs(self, db_path: Path) -> frozenset[str]:
        """The referenced blobs that only a preview names, so they can be rendered again."""
        ...
