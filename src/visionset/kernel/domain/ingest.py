# usage: from visionset.kernel.domain import IngestJob
"""One ingestion run: the record of it, and the report it hands back.

Two shapes live here and they are not the same kind of thing. ``IngestJob`` is a
**row** — it outlives the call, carries the run's state machine, its progress
counters and its per-file report. ``IngestResult`` is a **return value** — it
exists for the caller of ``IngestService.ingest`` and is never stored. The two
overlap on purpose: the row is what a *poller* reads while the run is in flight
or long after it, and the result is what the caller who waited already has in
hand.

Summary counts on ``IngestResult`` stay derived properties, the way batch
completion and per-asset progress are derived elsewhere in this domain. The
job's counters are a different thing: a running total written to a row *while*
the work is happening, which a summary of a finished object cannot serve.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from visionset.kernel.domain.asset import Asset, GroupLabel
from visionset.kernel.domain.names import displayable


class IngestState(StrEnum):
    """Lifecycle: pending -> running -> (completed | failed) -> running.

    ``IngestService`` owns the moves; ``INGEST_TRANSITIONS`` below is the whole
    of what is legal.
    """

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


INGEST_TRANSITIONS: Final[Mapping[IngestState, frozenset[IngestState]]] = {
    IngestState.PENDING: frozenset({IngestState.RUNNING, IngestState.FAILED}),
    IngestState.RUNNING: frozenset({IngestState.COMPLETED, IngestState.FAILED}),
    IngestState.COMPLETED: frozenset(),
    IngestState.FAILED: frozenset({IngestState.RUNNING}),
}
"""Every move a run may make. Anything absent raises ``InvalidTransition``.

A table rather than guards inside the service, the shape ``BATCH_TRANSITIONS``
established: "which moves are legal" is one readable fact, and the test for it
sweeps the whole ``IngestState`` column against this dict instead of restating
it.

``failed -> running`` is **the first backward edge in this kernel**, and the
argument against reopening a batch does not transfer. A batch pins a schema
version at approval and its jobs are already partitioned against that pin, so
un-freezing one would invalidate work already done. Nothing is pinned against an
ingest run: it is a record of work, not an artifact with dependents. Resuming is
therefore the same unit of work continuing, and a second row per attempt would
fork ``batch_id`` and fill ``IngestService.list`` with retries.

``running -> running`` is deliberately **absent**, which means a run stuck at
``running`` cannot be resumed. That state is a process that died without
reporting anything (a kill, a power cut), not a failure somebody can read — and
the remedy already exists: ingest the source again, which content addressing
makes create nothing. Letting a resume overwrite the row would erase the only
evidence the crash left. An *interruption* the process can see — Ctrl-C, a
``SystemExit`` — is not that case: the run settles its own row to ``failed``
before the exception leaves, so ``resume`` takes it.
"""


def require_one_batch_target(batch_id: object | None, batch_name: str | None) -> None:
    """Refuse a run that names both an existing batch and a new one.

    ``batch_id`` fills a batch that exists and ``batch_name`` names one the run
    creates; a request giving both says two different things, and picking one
    silently is how somebody's assets end up in a batch they did not choose.
    Every surface and every entry point that places a run — a folder ingest, a
    video import — calls this before it has done anything.

    Raises:
        ValueError: both were given.
    """
    if batch_id is not None and batch_name is not None:
        raise ValueError(
            "batch_id fills an existing batch and batch_name names a new one; give one, not both"
        )


class IngestFailureKind(StrEnum):
    """What became of one item the run could not simply read, split by remedy.

    An enum rather than a plain ``str``, on exactly ``SourceKind``'s terms: the
    set is closed, no writer outside this build produces a value, and the kernel
    branches on it. What makes it worth a type at all is that a report has to be
    **grouped**, not read — ``CorruptMedia``'s docstring is explicit that a
    report unable to separate the kinds would bury real data loss under ordinary
    operator noise, and a reason sentence cannot be grouped on.

    There is no partial read: a run reads one file at a time and a file either
    decoded or did not. The kind that used to say "some of this clip reached your
    batch" went with server-side video decoding — a clip is materialized by a
    client now, and a materialization that stops halfway leaves an uncommitted
    ``VideoImport`` rather than a half-filled batch.
    """

    #: Intact, and not something VisionSet accepts. Operator noise, usually.
    UNSUPPORTED = "unsupported"
    #: A format we do accept, whose bytes will not decode. Data loss.
    CORRUPT = "corrupt"
    #: The operating system refused to open it — permissions, usually.
    UNREADABLE = "unreadable"
    #: Not a regular file: a subdirectory, a broken link, a pipe or a device.
    SKIPPED = "skipped"


class IngestFailure(BaseModel):
    """What became of one item an ingest run could not simply read.

    ``name`` is the run's own name for the item — a filename for a file on disk,
    ``clip.gif#frame=42`` for a frame of a decomposed animation — and never the
    exception's, which ``MediaError`` documents as reporting rather than
    identity. ``reason`` never repeats the name, which is what lets a report be a
    table instead of a list of sentences. It is built by ``report_name`` below,
    which is what keeps a server path out of it.

    Three fields and no counts. An entry means the item did not become an asset
    at all, so there is nothing to count: it is groupable on its kind, and the
    kind is the whole of what a reader has to branch on.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    kind: IngestFailureKind
    reason: str


def report_name(item: Path | str, *, root: Path | None = None) -> str:
    """What a report calls one item, with the server's own layout left out.

    ``Source.locator`` and ``Asset.uri`` are deliberately unpublished — an absolute
    path is useless to a client and needlessly disclosive, which is why
    ``SourceOut.name`` carries a basename and reaching bytes goes through a
    route keyed on an asset id. ``IngestFailure.name`` used to carry one anyway,
    by accident: it was whatever the run's own loop happened to be holding, so a
    directory ingest published one path spelling and a clip published another.

    ``root`` is the directory the run was reading, when it has one. The answer
    is then the path **relative to** it, so a file stays distinguishable from a
    namesake in a sibling directory without naming the machine either lives on.
    With no root — a clip, or an asset whose source is no longer in hand — the
    answer is the basename, which is the rule every neighbouring decision makes.

    A frame's ``clip.mp4#frame=42`` survives either branch: the fragment holds no
    separator, so it belongs to the basename rather than going with the path.

    A name that is not UTF-8 is reported as :func:`displayable` shows it.
    """
    path = Path(item)
    if root is not None:
        try:
            relative = path.relative_to(root)
        except ValueError:
            # Not under that root after all. Nothing to report about the
            # mismatch — the basename below is still an honest answer.
            pass
        else:
            if relative != Path("."):
                return displayable(str(relative))
    return displayable(path.name)


class IngestJob(BaseModel):
    """Tracks one ingestion run of a Source into a Project's asset pool.

    Declared after ``IngestFailure`` because it holds a tuple of them, and
    pydantic resolves that annotation when the class is created rather than when
    it is first used.

    Field order here mirrors ``IngestJobRow``'s column order, which is pinned by
    the ordering rule in ``adapters/_tables.py``: SQLite appends a column added
    by ``ALTER TABLE``, so the tail of that table is not free to be rearranged.
    """

    id: UUID = Field(default_factory=uuid4)
    source_id: UUID
    state: IngestState = IngestState.PENDING
    #: The fatal cause that stopped the run, as opposed to the per-file report
    #: below. One broken machine is not five thousand broken files.
    error: str | None = None
    #: The batch this run materialized into, NULL until it has reached one.
    batch_id: UUID | None = None
    #: The name a batch this run creates will take, decided before the decode so
    #: that resuming a run which never reached a batch still lands where the
    #: first attempt meant it to. NULL when the caller named no batch.
    batch_name: str | None = None
    #: Items read so far — decoded, hashed and stored, or reported as unreadable.
    #: Written while the run is in flight, which is what makes it pollable.
    processed: int = Field(default=0, ge=0)
    #: Items the source offered, or NULL when that is not knowable in advance.
    #: A directory can be listed, so a run over one states it before the first
    #: decode; the column stays nullable because the row exists from the moment
    #: the run is enqueued, which is before anything has been counted.
    total: int | None = Field(default=None, ge=0)
    #: The per-file report of the **current** attempt. A resumed run starts a
    #: fresh one rather than accumulating across attempts.
    #:
    #: It holds every item that could not be read. An item read whole is absent:
    #: silence is the ok-state, and a run that reported one line per healthy file
    #: would be five thousand lines of nothing on a directory ingest.
    failures: tuple[IngestFailure, ...] = ()
    #: The capture group the caller declared for this run, written onto every
    #: asset the run creates. On the row because a resumed or queued run has no
    #: caller to hold it. NULL when none was declared.
    group_label: GroupLabel | None = None


class IngestResult(BaseModel):
    """What one call to ``IngestService.ingest`` did.

    The caller's copy of what the run's own row records, handed back so that
    waiting for a synchronous run does not then require reading it. ``assets``
    carries whole models rather than ids because there is no door that reads an
    ``Asset`` back — a caller that has just ingested should not have to reach
    into a repository to learn what it got, and that is the one part of this
    that the row cannot hold.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    job_id: UUID
    project_id: UUID
    source_id: UUID
    #: NULL when the run created no batch: nothing new was read and no batch
    #: was named or targeted, or nothing was read at all.
    batch_id: UUID | None
    #: Everything this run put in the batch, in ingest order.
    assets: tuple[Asset, ...] = ()
    #: The subset of ``assets`` that was new to the project.
    created_asset_ids: tuple[UUID, ...] = ()
    failures: tuple[IngestFailure, ...] = ()
    #: Items read whole, a repeat of one already read in this run included.
    read: int = Field(ge=0)
    #: The capture group this run declared, or NULL.
    group_label: GroupLabel | None = None

    @property
    def asset_ids(self) -> tuple[UUID, ...]:
        """Every asset in the batch after this run, in ingest order."""
        return tuple(asset.id for asset in self.assets)

    @property
    def created(self) -> int:
        """How many assets did not exist in this project before the run."""
        return len(self.created_asset_ids)

    @property
    def deduplicated(self) -> int:
        """How many items resolved to content the project, or this run, already held."""
        return self.read - len(self.created_asset_ids)

    @property
    def failed(self) -> int:
        """How many items could not be read."""
        return len(self.failures)

    @property
    def kept_other_label(self) -> int:
        """Already-known assets that keep a group other than the one this run declared.

        A label is provenance written at first arrival, so a duplicate keeps
        whatever group it had, none included. Zero when the run declared none.
        """
        if self.group_label is None:
            return 0
        created = set(self.created_asset_ids)
        return sum(
            1
            for asset in self.assets
            if asset.id not in created and asset.group_label != self.group_label
        )


class ThumbnailBackfill(BaseModel):
    """What one pass of ``IngestService.backfill_thumbnails`` found and repaired.

    A report rather than a count or an exception, on ``ReleaseVerification``'s
    terms: someone running a repair over a damaged workspace needs the list and
    not the verdict, and one asset nobody can render must not abort the other
    five thousand.

    ``missing`` and ``unreadable`` are different faults with different remedies
    and are never merged. A content blob that is gone is workspace damage a
    thumbnail pass cannot repair and must not hide; a blob that is present and
    will not decode is an asset that will simply never have a preview.

    That ``unreadable`` reuses ``IngestFailure`` is deliberate — the
    ``UNSUPPORTED``/``CORRUPT`` split says exactly the right thing about stored
    bytes, and the remedy is identical. That ``missing`` does **not** is equally
    deliberate: ``IngestFailureKind`` answers "what is wrong with this file",
    and a blob that is not there is not a file. Nothing here is a
    ``WorkspaceCorrupt``, because raising would abandon the repair of every
    healthy asset over one bad row.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    project_id: UUID
    #: Assets that now have a preview they did not have before this pass.
    filled: tuple[UUID, ...] = ()
    #: Assets whose content blob is gone from the store.
    missing: tuple[UUID, ...] = ()
    #: Assets whose stored bytes are present and will not render.
    unreadable: tuple[IngestFailure, ...] = ()

    @property
    def examined(self) -> int:
        """How many assets this pass found without a preview.

        Derived rather than stored, so it cannot disagree with the three lists
        it counts — the rule ``IngestResult.created`` already follows.
        """
        return len(self.filled) + len(self.missing) + len(self.unreadable)
